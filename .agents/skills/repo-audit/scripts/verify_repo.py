#!/usr/bin/env python3
"""
Deterministic repository integrity validator (`repo-audit` skill).

Supports:
  - Multi-case validation across `cases/*/` (default, skips `_template` and hidden dirs)
  - Single-case validation via `--case-dir <path>` (e.g., `examples/acme-v-doe`)
  - Legacy explicit directory overrides (`--docs-dir`, `--sources-dir`, `--registry`, `--timeline`)

Verifies:
  1. YAML card schemas, ISO dates, SHA-256 format, and unique doc_ids per case.
  2. Verbatim `.full.md` physical page anchor integrity (1..total_pages).
  3. `[ILLEGIBLE` synchronization between `.full.md` and YAML `illegible_pages`.
  4. Verbatim quote accuracy on the exact cited physical page (`(<DOC_ID>, p. N)`).
  5. Cross-index synchronization across `cards/`, `sources_md/`, `registry.csv`, `TIMELINE.md`.
  6. Zero case binaries, `inbox/` files (at any depth), or secrets in tracked Git files (`--check-git`).

Uses PyYAML when installed, with a built-in zero-dependency stdlib fallback.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    import yaml  # type: ignore
except ImportError:
    yaml = None

REQUIRED_CARD_KEYS = {
    "doc_id",
    "date",
    "received_date",
    "type",
    "party",
    "status",
    "title",
    "related_ids",
    "topics",
    "deadlines",
    "language",
    "total_pages",
    "source_file",
    "source_sha256",
    "full_text_md",
    "drive_url",
    "illegible_pages",
}

ALLOWED_TYPES = {
    "decision",
    "motion",
    "claim",
    "response",
    "protocol",
    "evidence",
    "correspondence",
}

ALLOWED_PARTIES = {"court", "self", "opponent", "expert", "third_party"}
ALLOWED_STATUSES = {"active", "pending", "fulfilled", "appealed", "superseded", "info"}
REGISTRY_HEADER = [
    "doc_id",
    "date",
    "type",
    "party",
    "status",
    "title",
    "card_path",
    "full_md_path",
    "drive_url",
]

FORBIDDEN_BINARY_EXTS = {
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".tif",
    ".tiff",
    ".heic",
    ".mp3",
    ".m4a",
    ".wav",
    ".ogg",
    ".docx",
    ".xlsx",
}

FORBIDDEN_SECRET_NAMES = {
    ".env",
    "credentials.json",
    "token.json",
    ".ds_store",
    "thumbs.db",
}

FORBIDDEN_SECRET_EXTS = {".pem", ".key"}

SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
PAGE_ANCHOR_RE = re.compile(r"^<!--\s*page:\s*(\d+)\s*-->$", re.MULTILINE)
CITATION_RE = re.compile(
    r"\(([^,()]+),\s*(?:pp?\.)\s*(\d+)(?:\s*-\s*(\d+))?\)"
)


def _strip_quotes(val: str) -> str:
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        return val[1:-1]
    return val


def _strip_inline_comment(val: str) -> str:
    in_single = False
    in_double = False
    for idx, ch in enumerate(val):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or val[idx - 1].isspace():
                return val[:idx].strip()
    return val.strip()


def _parse_scalar(raw: str) -> Any:
    val = _strip_inline_comment(raw)
    if not val:
        return ""
    if val in ("[]",):
        return []
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        items = []
        for part in inner.split(","):
            cleaned = _strip_quotes(part.strip())
            if cleaned.isdigit():
                items.append(int(cleaned))
            elif cleaned:
                items.append(cleaned)
        return items
    if (val.startswith('"') and val.endswith('"')) or (
        val.startswith("'") and val.endswith("'")
    ):
        return val[1:-1]
    if val.lower() == "true":
        return True
    if val.lower() == "false":
        return False
    if val.isdigit():
        return int(val)
    return val


def _fallback_parse_frontmatter(fm_text: str) -> dict[str, Any]:
    """Zero-dependency stdlib fallback parser for card and `.full.md` YAML frontmatter."""
    data: dict[str, Any] = {}
    lines = fm_text.splitlines()
    section: str | None = None
    current_dl: dict[str, Any] | None = None

    for raw in lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if not raw.startswith((" ", "\t")):
            if current_dl is not None:
                data.setdefault("deadlines", []).append(current_dl)
                current_dl = None
            section = None

            if ":" in stripped:
                key, _, rest = stripped.partition(":")
                key = key.strip()
                cleaned = _strip_inline_comment(rest)
                if cleaned == "":
                    if key in ("related_ids", "topics", "deadlines", "illegible_pages"):
                        data[key] = []
                        section = key
                    else:
                        data[key] = ""
                else:
                    data[key] = _parse_scalar(rest)
            continue

        if section in ("related_ids", "topics", "illegible_pages"):
            if stripped.startswith("-"):
                item = _parse_scalar(stripped[1:].strip())
                data.setdefault(section, []).append(item)
        elif section == "deadlines":
            if stripped.startswith("-"):
                if current_dl is not None:
                    data.setdefault("deadlines", []).append(current_dl)
                current_dl = {}
                rest = stripped[1:].strip()
                if ":" in rest:
                    k, _, v = rest.partition(":")
                    current_dl[k.strip()] = _parse_scalar(v)
            elif current_dl is not None and ":" in stripped:
                k, _, v = stripped.partition(":")
                current_dl[k.strip()] = _parse_scalar(v)

    if current_dl is not None:
        data.setdefault("deadlines", []).append(current_dl)

    return data


def split_frontmatter(text: str) -> tuple[dict[str, Any] | None, str]:
    if not text.startswith("---"):
        return None, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return None, text
    fm_text = parts[1]
    body = parts[2]
    if yaml is not None:
        parsed = yaml.safe_load(fm_text)
        return (parsed if isinstance(parsed, dict) else None), body
    return _fallback_parse_frontmatter(fm_text), body


def is_valid_iso_date(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", value):
        return False
    try:
        dt.date.fromisoformat(value)
        return True
    except ValueError:
        return False


def parse_full_md_pages(body: str) -> tuple[list[int], dict[int, str]]:
    matches = list(PAGE_ANCHOR_RE.finditer(body))
    page_numbers: list[int] = []
    page_map: dict[int, str] = {}
    for idx, match in enumerate(matches):
        page_num = int(match.group(1))
        page_numbers.append(page_num)
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
        page_map[page_num] = body[start:end]
    return page_numbers, page_map


def extract_section(body: str, heading: str) -> str:
    pattern = re.compile(
        rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s+|\Z)",
        re.MULTILINE | re.DOTALL,
    )
    match = pattern.search(body)
    return match.group(1) if match else ""


def extract_verbatim_quotes(body: str) -> list[dict[str, Any]]:
    section = extract_section(body, "Verbatim Quotes")
    if not section.strip():
        return []

    quotes: list[dict[str, Any]] = []
    block_lines: list[str] = []

    def flush_block(lines: list[str]) -> None:
        if not lines:
            return
        cleaned = [re.sub(r"^>\s?", "", ln).rstrip() for ln in lines]
        joined_lower = "\n".join(cleaned).lower()
        if "working translation" in joined_lower and not any(
            CITATION_RE.search(ln) for ln in cleaned
        ):
            return

        citation_match = None
        quote_parts: list[str] = []
        for ln in cleaned:
            stripped = ln.strip()
            if not stripped:
                continue
            if stripped.startswith(
                ("*Working Translation", "_Working Translation", "Working Translation:")
            ):
                continue
            m = CITATION_RE.search(stripped)
            if m and (
                stripped.startswith("—")
                or stripped.startswith("--")
                or stripped.startswith("-")
            ):
                citation_match = m
            else:
                quote_parts.append(stripped)

        if not quote_parts:
            return

        raw_quote = " ".join(quote_parts).strip()
        if len(raw_quote) >= 2 and raw_quote[0] == '"' and raw_quote[-1] == '"':
            raw_quote = raw_quote[1:-1]
        raw_quote = raw_quote.replace('\\"', '"')

        entry: dict[str, Any] = {
            "quote": raw_quote,
            "doc_id": None,
            "start_page": None,
            "end_page": None,
        }
        if citation_match:
            entry["doc_id"] = citation_match.group(1).strip()
            entry["start_page"] = int(citation_match.group(2))
            entry["end_page"] = (
                int(citation_match.group(3))
                if citation_match.group(3)
                else int(citation_match.group(2))
            )
        quotes.append(entry)

    for line in section.splitlines():
        if line.lstrip().startswith(">"):
            block_lines.append(line)
        else:
            flush_block(block_lines)
            block_lines = []
    flush_block(block_lines)
    return quotes


def normalize_for_multiline_match(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def human_verified_page_in_notes(body: str, page_num: int) -> bool:
    notes = extract_section(body, "Notes, Risks & Potential Contradictions")
    if not notes:
        return False
    pattern = re.compile(
        rf"verified by human[^\n]*\b(?:page|p\.)\s*{page_num}\b",
        re.IGNORECASE,
    )
    return bool(pattern.search(notes))


def resolve_case_relative_path(case_dir: Path, root: Path, raw_path: str) -> Path:
    p = Path(raw_path)
    if p.is_absolute():
        return p
    in_case = case_dir / p
    if in_case.exists():
        return in_case
    in_root = root / p
    if in_root.exists():
        return in_root
    return in_case


def resolve_cards_dir(case_dir: Path) -> Path:
    cards = case_dir / "cards"
    if cards.is_dir():
        return cards
    legacy_docs = case_dir / "docs"
    if legacy_docs.is_dir():
        return legacy_docs
    return cards


def discover_case_dirs(cases_root: Path) -> list[Path]:
    if not cases_root.is_dir():
        return []
    return [
        entry
        for entry in sorted(cases_root.iterdir())
        if entry.is_dir() and not entry.name.startswith((".", "_"))
    ]


def check_git_tracked_files(
    root: Path, allow_template_assets: bool, errors: list[str]
) -> int:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "ls-files"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        errors.append(f"[git] Failed to inspect tracked files via `git ls-files`: {exc}")
        return 0

    tracked = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    for rel in tracked:
        rel_posix = rel.replace("\\", "/")
        p = Path(rel_posix)
        name_lower = p.name.lower()
        ext_lower = p.suffix.lower()

        if "inbox" in p.parts:
            errors.append(f"[git] Tracked file inside inbox/: {rel_posix}")
            continue

        if (
            name_lower in FORBIDDEN_SECRET_NAMES
            or name_lower.startswith(".env.")
            or ext_lower in FORBIDDEN_SECRET_EXTS
        ):
            errors.append(
                f"[git] Forbidden secret or OS artifact tracked in Git: {rel_posix}"
            )
            continue

        if ext_lower in FORBIDDEN_BINARY_EXTS:
            is_allowed_template_asset = allow_template_assets and rel_posix.startswith(
                "assets/"
            )
            if not is_allowed_template_asset:
                errors.append(
                    f"[git] Forbidden binary file tracked in Git: {rel_posix}"
                )

    return len(tracked)


def verify_case(
    case_dir: Path,
    root: Path,
    cards_dir: Path,
    sources_dir: Path,
    registry_path: Path,
    timeline_path: Path,
    errors: list[str],
    warnings: list[str],
    label_prefix: str = "",
) -> dict[str, int]:
    pfx = f"{label_prefix}/" if label_prefix else ""

    if not cards_dir.is_dir():
        errors.append(f"[{pfx}structure] cards directory not found: {cards_dir}")
        return {"cards_checked": 0, "quotes_checked": 0}

    card_files = sorted(cards_dir.glob("*.md"))
    cards_by_id: dict[str, dict[str, Any]] = {}
    full_pages_by_id: dict[str, dict[int, str]] = {}
    quotes_checked = 0

    # Pass 1: Validate card schemas and corresponding .full.md files
    for card_path in card_files:
        text = card_path.read_text(encoding="utf-8")
        meta, body = split_frontmatter(text)
        if meta is None:
            errors.append(f"[{pfx}{card_path.name}] Missing or invalid YAML frontmatter")
            continue

        missing_keys = sorted(REQUIRED_CARD_KEYS - set(meta.keys()))
        if missing_keys:
            errors.append(
                f"[{pfx}{card_path.name}] Missing required YAML keys: {', '.join(missing_keys)}"
            )

        doc_id = str(meta.get("doc_id") or "").strip()
        if not doc_id:
            errors.append(f"[{pfx}{card_path.name}] Empty or missing doc_id")
            continue
        if doc_id in cards_by_id:
            errors.append(f"[{pfx}{card_path.name}] Duplicate doc_id '{doc_id}'")
            continue

        tag = f"[{pfx}{doc_id}]"

        if not is_valid_iso_date(meta.get("date")):
            errors.append(f"{tag} Invalid ISO date in `date`: {meta.get('date')!r}")
        if meta.get("received_date") not in ("", None) and not is_valid_iso_date(
            meta.get("received_date")
        ):
            errors.append(
                f"{tag} Invalid ISO date in `received_date`: {meta.get('received_date')!r}"
            )

        if str(meta.get("type") or "") not in ALLOWED_TYPES:
            errors.append(
                f"{tag} Invalid `type`: {meta.get('type')!r} (allowed: {sorted(ALLOWED_TYPES)})"
            )
        if str(meta.get("party") or "") not in ALLOWED_PARTIES:
            errors.append(
                f"{tag} Invalid `party`: {meta.get('party')!r} (allowed: {sorted(ALLOWED_PARTIES)})"
            )
        if str(meta.get("status") or "") not in ALLOWED_STATUSES:
            errors.append(
                f"{tag} Invalid `status`: {meta.get('status')!r} (allowed: {sorted(ALLOWED_STATUSES)})"
            )

        sha = str(meta.get("source_sha256") or "")
        if not SHA256_RE.match(sha):
            errors.append(
                f"{tag} Invalid `source_sha256` (expected 64 hex chars): {sha!r}"
            )

        total_pages = meta.get("total_pages")
        if not isinstance(total_pages, int) or total_pages < 1:
            errors.append(
                f"{tag} `total_pages` must be an integer >= 1, got {total_pages!r}"
            )

        deadlines = meta.get("deadlines") or []
        if not isinstance(deadlines, list):
            errors.append(f"{tag} `deadlines` must be a list")
        else:
            for idx, dl in enumerate(deadlines):
                if not isinstance(dl, dict):
                    errors.append(f"{tag} deadlines[{idx}] must be a mapping")
                    continue
                if not is_valid_iso_date(dl.get("date")):
                    errors.append(
                        f"{tag} deadlines[{idx}].date is not a valid ISO date: {dl.get('date')!r}"
                    )
                if not str(dl.get("action") or "").strip():
                    errors.append(f"{tag} deadlines[{idx}].action is empty")

        illegible_pages_raw = meta.get("illegible_pages") or []
        if not isinstance(illegible_pages_raw, list):
            errors.append(f"{tag} `illegible_pages` must be a list")
            illegible_pages_set: set[int] = set()
        else:
            illegible_pages_set = set()
            for p_val in illegible_pages_raw:
                if isinstance(p_val, int):
                    illegible_pages_set.add(p_val)
                elif isinstance(p_val, str) and p_val.isdigit():
                    illegible_pages_set.add(int(p_val))
                else:
                    errors.append(
                        f"{tag} Non-integer entry in `illegible_pages`: {p_val!r}"
                    )

        full_text_rel = str(meta.get("full_text_md") or "").strip()
        full_md_path = (
            resolve_case_relative_path(case_dir, root, full_text_rel)
            if full_text_rel
            else None
        )
        if not full_text_rel or full_md_path is None or not full_md_path.is_file():
            errors.append(f"{tag} `full_text_md` file not found: {full_text_rel!r}")
            page_map: dict[int, str] = {}
        else:
            full_text = full_md_path.read_text(encoding="utf-8")
            full_meta, full_body = split_frontmatter(full_text)
            if full_meta is None:
                errors.append(f"{tag} Missing YAML frontmatter in {full_md_path.name}")
            else:
                if str(full_meta.get("doc_id") or "") != doc_id:
                    errors.append(
                        f"{tag} doc_id mismatch in {full_md_path.name}: {full_meta.get('doc_id')!r}"
                    )
                if full_meta.get("total_pages") != total_pages:
                    errors.append(
                        f"{tag} total_pages mismatch between card ({total_pages}) and {full_md_path.name} ({full_meta.get('total_pages')})"
                    )
                if str(full_meta.get("source_sha256") or "") != sha:
                    errors.append(
                        f"{tag} source_sha256 mismatch between card and {full_md_path.name}"
                    )

            page_numbers, page_map = parse_full_md_pages(full_body)
            if isinstance(total_pages, int) and total_pages >= 1:
                expected_pages = list(range(1, total_pages + 1))
                if page_numbers != expected_pages:
                    errors.append(
                        f"{tag} Physical page anchors in {full_md_path.name} are {page_numbers}, expected {expected_pages}"
                    )

            for page_num, page_text in sorted(page_map.items()):
                if "[ILLEGIBLE" in page_text and page_num not in illegible_pages_set:
                    if not human_verified_page_in_notes(body, page_num):
                        errors.append(
                            f"{tag} `[ILLEGIBLE]` found on physical page {page_num} of {full_md_path.name} but missing from card `illegible_pages`"
                        )

        cards_by_id[doc_id] = {
            "path": card_path,
            "meta": meta,
            "body": body,
            "full_md_path": full_md_path,
        }
        full_pages_by_id[doc_id] = page_map

    # Check orphan .full.md files
    if sources_dir.is_dir():
        referenced_full = {
            c["full_md_path"].resolve()
            for c in cards_by_id.values()
            if c["full_md_path"] is not None and c["full_md_path"].exists()
        }
        for full_file in sorted(sources_dir.glob("*.full.md")):
            if full_file.resolve() not in referenced_full:
                warnings.append(
                    f"[{pfx}sources_md] Orphan `.full.md` without matching analytical card: {full_file.name}"
                )

    # Pass 2: Verify verbatim quotes & related_ids across all cards in this case
    for doc_id, card in cards_by_id.items():
        tag = f"[{pfx}{doc_id}]"
        meta = card["meta"]
        body = card["body"]
        for rel_id in meta.get("related_ids") or []:
            if str(rel_id) not in cards_by_id:
                warnings.append(
                    f"{tag} `related_ids` references unknown doc_id '{rel_id}'"
                )

        quotes = extract_verbatim_quotes(body)
        for q in quotes:
            quotes_checked += 1
            cited_id = q["doc_id"]
            start_p = q["start_page"]
            end_p = q["end_page"]
            quote_text = q["quote"]

            if not cited_id or start_p is None or end_p is None:
                errors.append(
                    f"{tag} Verbatim quote missing `(<DOC_ID>, p. N)` citation: {quote_text[:60]!r}"
                )
                continue

            if cited_id not in full_pages_by_id:
                errors.append(f"{tag} Verbatim quote cites unknown doc_id '{cited_id}'")
                continue

            page_map = full_pages_by_id[cited_id]
            if not page_map:
                continue

            if start_p > end_p or any(
                p not in page_map for p in range(start_p, end_p + 1)
            ):
                errors.append(
                    f"{tag} Verbatim quote cites non-existent physical page(s) {start_p}-{end_p} in {cited_id}"
                )
                continue

            combined_target = "\n".join(page_map[p] for p in range(start_p, end_p + 1))
            if quote_text not in combined_target and normalize_for_multiline_match(
                quote_text
            ) not in normalize_for_multiline_match(combined_target):
                found_on = [
                    p
                    for p, p_txt in sorted(page_map.items())
                    if quote_text in p_txt
                    or normalize_for_multiline_match(quote_text)
                    in normalize_for_multiline_match(p_txt)
                ]
                hint = (
                    f" (found on physical page(s) {found_on} instead)"
                    if found_on
                    else " (not found verbatim anywhere in source)"
                )
                errors.append(
                    f"{tag} Verbatim quote mismatch for ({cited_id}, p. {start_p}): {quote_text[:65]!r}{hint}"
                )

    # Pass 3: Verify registry.csv sync
    if not registry_path.is_file():
        errors.append(f"[{pfx}registry] Registry file not found: {registry_path}")
    else:
        with registry_path.open("r", encoding="utf-8", newline="") as f:
            rows = list(csv.reader(f))
        if not rows:
            errors.append(f"[{pfx}registry] Registry CSV is empty: {registry_path}")
        else:
            header = rows[0]
            if header != REGISTRY_HEADER:
                errors.append(
                    f"[{pfx}registry] Invalid header {header}, expected {REGISTRY_HEADER}"
                )
            else:
                reg_by_id: dict[str, dict[str, str]] = {}
                for row_idx, row in enumerate(rows[1:], start=2):
                    if not any(cell.strip() for cell in row):
                        continue
                    if len(row) != len(REGISTRY_HEADER):
                        errors.append(
                            f"[{pfx}registry] Row {row_idx} has {len(row)} columns, expected {len(REGISTRY_HEADER)}"
                        )
                        continue
                    rec = dict(zip(REGISTRY_HEADER, row))
                    r_id = rec["doc_id"].strip()
                    if r_id in reg_by_id:
                        errors.append(
                            f"[{pfx}registry] Duplicate doc_id '{r_id}' in {registry_path}"
                        )
                    reg_by_id[r_id] = rec

                for doc_id, card in cards_by_id.items():
                    if doc_id not in reg_by_id:
                        errors.append(
                            f"[{pfx}registry] Card '{doc_id}' ({card['path'].name}) missing from {registry_path}"
                        )
                    else:
                        rec = reg_by_id[doc_id]
                        if Path(rec["card_path"]).name != card["path"].name:
                            errors.append(
                                f"[{pfx}registry] card_path mismatch for '{doc_id}': {rec['card_path']!r}"
                            )
                        if rec["full_md_path"] != str(
                            card["meta"].get("full_text_md") or ""
                        ):
                            errors.append(
                                f"[{pfx}registry] full_md_path mismatch for '{doc_id}': {rec['full_md_path']!r} != {card['meta'].get('full_text_md')!r}"
                            )

                for r_id in reg_by_id:
                    if r_id not in cards_by_id:
                        errors.append(
                            f"[{pfx}registry] Entry '{r_id}' in {registry_path} has no matching card in {cards_dir}"
                        )

    # Pass 4: Verify TIMELINE.md references every card
    if not timeline_path.is_file():
        errors.append(f"[{pfx}timeline] TIMELINE file not found: {timeline_path}")
    else:
        timeline_text = timeline_path.read_text(encoding="utf-8")
        for doc_id, card in cards_by_id.items():
            if card["path"].name not in timeline_text:
                errors.append(
                    f"[{pfx}timeline] Card '{doc_id}' ({card['path'].name}) is not linked in {timeline_path}"
                )

    return {"cards_checked": len(cards_by_id), "quotes_checked": quotes_checked}


def verify_repository(
    root: Path = Path("."),
    cases_root: Path | None = Path("cases"),
    case_dir: Path | None = None,
    docs_dir: Path | None = None,
    sources_dir: Path | None = None,
    registry_path: Path | None = None,
    timeline_path: Path | None = None,
    check_git: bool = False,
    allow_template_assets: bool = False,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    cases_checked = 0
    total_cards = 0
    total_quotes = 0

    if case_dir is not None:
        resolved_case = case_dir if case_dir.is_absolute() or case_dir.exists() else (root / case_dir)
        if not resolved_case.is_dir():
            errors.append(f"[structure] Case directory not found: {resolved_case}")
        else:
            stats = verify_case(
                case_dir=resolved_case,
                root=root,
                cards_dir=docs_dir or resolve_cards_dir(resolved_case),
                sources_dir=sources_dir or (resolved_case / "sources_md"),
                registry_path=registry_path or (resolved_case / "registry.csv"),
                timeline_path=timeline_path or (resolved_case / "TIMELINE.md"),
                errors=errors,
                warnings=warnings,
                label_prefix=resolved_case.name,
            )
            cases_checked = 1
            total_cards += stats["cards_checked"]
            total_quotes += stats["quotes_checked"]
    elif docs_dir is not None:
        stats = verify_case(
            case_dir=docs_dir.parent,
            root=root,
            cards_dir=docs_dir,
            sources_dir=sources_dir or (docs_dir.parent / "sources_md"),
            registry_path=registry_path or (docs_dir.parent / "registry.csv"),
            timeline_path=timeline_path or (docs_dir.parent / "TIMELINE.md"),
            errors=errors,
            warnings=warnings,
        )
        cases_checked = 1
        total_cards += stats["cards_checked"]
        total_quotes += stats["quotes_checked"]
    else:
        resolved_cases_root = (
            cases_root
            if cases_root is not None and (cases_root.is_absolute() or cases_root.exists())
            else (root / (cases_root or Path("cases")))
        )
        for cdir in discover_case_dirs(resolved_cases_root):
            stats = verify_case(
                case_dir=cdir,
                root=root,
                cards_dir=resolve_cards_dir(cdir),
                sources_dir=cdir / "sources_md",
                registry_path=cdir / "registry.csv",
                timeline_path=cdir / "TIMELINE.md",
                errors=errors,
                warnings=warnings,
                label_prefix=cdir.name,
            )
            cases_checked += 1
            total_cards += stats["cards_checked"]
            total_quotes += stats["quotes_checked"]

    tracked_count = 0
    if check_git:
        tracked_count = check_git_tracked_files(root, allow_template_assets, errors)

    return {
        "errors": errors,
        "warnings": warnings,
        "stats": {
            "cases_checked": cases_checked,
            "cards_checked": total_cards,
            "quotes_checked": total_quotes,
            "git_files_checked": tracked_count,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Deterministically verify legal case repository integrity and guardrails."
    )
    parser.add_argument("--root", type=Path, default=Path("."), help="Repository root directory")
    parser.add_argument(
        "--cases-root",
        type=Path,
        default=Path("cases"),
        help="Root directory containing isolated case folders (default: cases)",
    )
    parser.add_argument(
        "--case-dir",
        type=Path,
        default=None,
        help="Verify a single portable case directory (e.g., cases/main or examples/acme-v-doe)",
    )
    parser.add_argument("--docs-dir", type=Path, default=None, help="Legacy cards/docs directory override")
    parser.add_argument("--sources-dir", type=Path, default=None, help="Legacy sources_md directory override")
    parser.add_argument("--registry", type=Path, default=None, help="Legacy registry.csv override")
    parser.add_argument("--timeline", type=Path, default=None, help="Legacy TIMELINE.md override")
    parser.add_argument(
        "--check-git",
        action="store_true",
        help="Verify tracked Git files contain zero case binaries, inbox/ files, or secrets",
    )
    parser.add_argument(
        "--allow-template-assets",
        action="store_true",
        help="Permit template assets/ when running --check-git (template repo only)",
    )
    args = parser.parse_args()

    result = verify_repository(
        root=args.root,
        cases_root=args.cases_root,
        case_dir=args.case_dir,
        docs_dir=args.docs_dir,
        sources_dir=args.sources_dir,
        registry_path=args.registry,
        timeline_path=args.timeline,
        check_git=args.check_git,
        allow_template_assets=args.allow_template_assets,
    )

    stats = result["stats"]
    errors = result["errors"]
    warnings = result["warnings"]

    print("# Repository Integrity Audit")
    print(
        f"- Cases checked: {stats.get('cases_checked', 0)} | "
        f"Cards checked: {stats.get('cards_checked', 0)} | "
        f"Verbatim quotes verified: {stats.get('quotes_checked', 0)} | "
        f"Git files scanned: {stats.get('git_files_checked', 0)}"
    )

    if warnings:
        print("\n## Warnings")
        for w in warnings:
            print(f"- {w}")

    if errors:
        print("\n## Errors")
        for e in errors:
            print(f"- {e}")
        sys.exit(1)

    print("\nStatus: **PASS** (0 errors)")


if __name__ == "__main__":
    main()
