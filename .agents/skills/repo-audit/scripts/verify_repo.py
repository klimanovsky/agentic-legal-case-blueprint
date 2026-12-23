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
  4. Every `(<DOC_ID>, p. N)` citation in `cards/` and `drafts/` resolves to an existing
     document and physical page, and quoted text next to it is on that page word for word.
     Paraphrases cannot be checked. Text the script had to skip is reported as a warning.
  5. `registry.csv` and `TIMELINE.md` are exactly what `build_index.py` generates.
  6. `facts.yaml`: every statement has a valid source, and contradictions point to real entries.
  7. Transcriptions checked against the PDF (`*.check.json`) have not changed since that check.
  8. No case binaries, `inbox/` files (at any depth), or secrets in tracked Git files (`--check-git`).

Uses PyYAML when installed, with a built-in zero-dependency stdlib fallback.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import re
import subprocess
import sys
import unicodedata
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
    "summary",
    "related_ids",
    "topics",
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
    "minutes",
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

FACT_STATUSES = {"open", "disputed", "admitted", "decided"}
PAGE_CHECK_STATUSES = {"unverified", "cross-checked", "human-verified"}
CONFIRMED_STATUSES = PAGE_CHECK_STATUSES - {"unverified"}
EMPTY_FILE_SHA256 = hashlib.sha256(b"").hexdigest()

SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
PAGE_ANCHOR_RE = re.compile(r"^<!--\s*page:\s*(\d+)\s*-->$", re.MULTILINE)


def _strip_quotes(val: str) -> str:
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] == '"':
        return re.sub(r'\\(["\\/])', r"\1", val[1:-1])
    if len(val) >= 2 and val[0] == val[-1] == "'":
        return val[1:-1].replace("''", "'")
    return val


def _strip_inline_comment(val: str) -> str:
    in_single = False
    in_double = False
    quoted = val.lstrip()[:1] in ("'", '"', "[")  # elsewhere a quote is just a character
    for idx, ch in enumerate(val):
        if not quoted and ch != "#":
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            before = val[:idx]
            if in_double and (len(before) - len(before.rstrip("\\"))) % 2:
                continue  # an escaped quotation mark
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
        return _strip_quotes(val)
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

    for raw in lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if not raw.startswith((" ", "\t")):
            section = None

            if ":" in stripped:
                key, _, rest = stripped.partition(":")
                key = key.strip()
                cleaned = _strip_inline_comment(rest)
                if cleaned == "":
                    if key in ("related_ids", "topics", "illegible_pages"):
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

    return data


def _iso_dates(value: Any) -> Any:
    """PyYAML reads an unquoted 2026-01-15 as a date object; keep dates as text."""
    if isinstance(value, dict):
        return {k: _iso_dates(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_iso_dates(v) for v in value]
    if isinstance(value, dt.date) and not isinstance(value, dt.datetime):
        return value.isoformat()
    return value


def _parse_list_item(raw: str) -> Any:
    """Scalar or one-line list for `_fallback_parse_records`, with commas inside quotes kept."""
    val = _strip_inline_comment(raw)
    if not (val.startswith("[") and val.endswith("]")):
        if val[:1] in ("[", "{", "|", ">", "&", "*", "!"):
            raise ValueError(f"unsupported YAML syntax: {val[:40]!r}")
        return _parse_scalar(raw)
    parts = re.findall(r"""\s*("(?:\\.|[^"\\])*"|'[^']*'|[^,"']+)\s*(?:,|$)""", val[1:-1])
    return [_strip_quotes(part.strip()) for part in parts if part.strip()]


def _fallback_parse_records(text: str, key: str) -> list[dict[str, Any]]:
    """Read `key:` followed by a list of flat records, without PyYAML.

    Supports plain values, one-line lists and `- item` lists. Anything else raises ValueError,
    so that content is never skipped silently.
    """
    records: list[dict[str, Any]] = []
    open_list: str | None = None
    item_indent = -1
    seen_key = False
    for num, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or stripped == "---":
            continue
        indent = len(raw) - len(raw.lstrip())
        if not seen_key:
            name, _, rest = stripped.partition(":")
            if indent or name != key or _strip_inline_comment(rest) not in ("", "[]"):
                raise ValueError(f"line {num}: expected `{key}:`")
            seen_key = True
            continue
        if stripped.startswith("- ") and (item_indent == -1 or indent == item_indent):
            item_indent = indent
            records.append({})
            open_list = None
            stripped = stripped[2:].strip()
        elif stripped.startswith("- ") and open_list and indent > item_indent:
            records[-1][open_list].append(_parse_list_item(stripped[2:]))
            continue
        elif not records or indent <= item_indent:
            raise ValueError(f"line {num}: cannot read this without PyYAML")
        m = re.match(r"([A-Za-z_]\w*):(?:\s+(.*))?$", stripped)
        if not m:
            raise ValueError(f"line {num}: cannot read this without PyYAML")
        value = _strip_inline_comment(m.group(2) or "")
        open_list = None if value else m.group(1)
        records[-1][m.group(1)] = _parse_list_item(value) if value else []
    return records


def load_records(path: Path, key: str) -> list[dict[str, Any]]:
    """Load `facts.yaml` or `events.yaml`. Raises ValueError if it is not a list of records."""
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8")
    if yaml is None:
        return _fallback_parse_records(text, key)
    try:
        data = _iso_dates(yaml.safe_load(text))
    except yaml.YAMLError as exc:
        raise ValueError(f"invalid YAML: {' '.join(str(exc).split())}") from exc
    records = data.get(key) if isinstance(data, dict) and set(data) == {key} else None
    if records is None and isinstance(data, dict) and set(data) == {key}:
        records = []
    if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
        raise ValueError(f"expected `{key}:` with a list of records")
    return records


def split_frontmatter(text: str) -> tuple[dict[str, Any] | None, str]:
    if not text.startswith("---"):
        return None, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return None, text
    fm_text = parts[1]
    body = parts[2]
    if yaml is not None:
        try:
            parsed = _iso_dates(yaml.safe_load(fm_text))
        except yaml.YAMLError:
            return None, body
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


# --- Citations and quotes -------------------------------------------------------------

DASHES = "\\-\u2010\u2011\u2012\u2013\u2014\u2212"
# Invisible direction marks that word processors insert into Hebrew text.
BIDI_MARKS_RE = re.compile("[\u200b\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)

CITATION_ITEM_RE = re.compile(
    r"(?:(?P<slug>[\w.\-]+)\s*:\s*)?"
    r"(?P<doc>[^\s,;:()\[\]]+)\s*,\s*pp?\.\s*(?P<start>\d+)"
    rf"(?:\s*[{DASHES}]\s*(?P<end>\d+))?"
)
PAREN_RE = re.compile(r"\(([^()]*)\)")
# A page reference in any wording, including Hebrew and Russian, or an unfilled `p. X`.
_PAGE_WORD = r"(?:pp?\b\.?|pages?\b|pgs?\b\.?|עמודים|עמוד|עמ['׳]?|стр\b\.?|с\.)"
PAGE_REF_RE = re.compile(rf"(?<!\w){_PAGE_WORD}\s*(?:\d|[XYN?](?!\w))", re.IGNORECASE)
DOC_ID_LIKE = r"(?<!\w)[A-Z]{1,3}\d{1,4}(?!\w)"
LOOSE_CITATION_RE = re.compile(
    rf"{DOC_ID_LIKE}[\s,|:]{{1,4}}{_PAGE_WORD}\s*(?:\d+|[XYN?](?!\w))"
)
ELLIPSIS_RE = re.compile(r"\[\s*(?:\.{3}|…)\s*\]|\.{3,}|…")
TRANSLATION_LABEL = "working translation"
VERBATIM_SECTION = "Verbatim Quotes"

QUOTE_CHARS_TO_STRAIGHT = str.maketrans(
    {c: '"' for c in "“”„‟«»״"} | {c: "'" for c in "‘’‚‛׳"} | {c: "-" for c in "‐‑‒–—−"}
)
# One-letter Hebrew prefixes that may be attached before an opening quotation mark.
HEBREW_PREFIXES = set("ומשהכלב")


def _is_hebrew(ch: str) -> bool:
    return "\u05d0" <= ch <= "\u05ea"


def normalize_wording(text: str) -> str:
    """Drop differences that are not wording: spacing, Markdown emphasis, quote/dash glyphs."""
    text = BIDI_MARKS_RE.sub("", unicodedata.normalize("NFC", text))
    text = text.replace('\\"', '"').translate(QUOTE_CHARS_TO_STRAIGHT)
    text = re.sub(r"\*+|__+|`", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _page_wording(page_text: str) -> str:
    """Page text without the `###### [ID | p. N]` anchor line and `---` separators."""
    kept = [
        ln
        for ln in page_text.splitlines()
        if not re.match(r"^\s*(?:######\s*\[[^\]]*\|\s*p\.\s*\d+\]|-{3,})\s*$", ln)
    ]
    return normalize_wording("\n".join(kept))


def _find_wording(needle: str, haystack: str, start: int = 0) -> int:
    """Index just past `needle` in `haystack`, matching whole words and numbers only.

    Without this, a quote of "4 days" would match inside "14 days", and "$14" inside "$14,500".
    """
    if not needle:
        return -1
    pos = haystack.find(needle, start)
    while pos != -1:
        end = pos + len(needle)
        before, after = haystack[:pos][-2:], haystack[end : end + 2]
        first, last = needle[0], needle[-1]
        ok = True
        if first.isalnum() and not _is_hebrew(first) and before:
            ok = not before[-1].isalnum() and not (
                first.isdigit() and len(before) == 2 and before[1] in ".,"
                and before[0].isdigit()
            )
        if ok and last.isalnum() and after:
            ok = not after[0].isalnum() and not (
                last.isdigit() and len(after) == 2 and after[0] in ".,"
                and after[1].isdigit()
            )
        if ok:
            return end
        pos = haystack.find(needle, pos + 1)
    return -1


def quote_is_on_pages(
    quote: str, page_map: dict[int, str], pages: list[int], lenient: bool = False
) -> bool:
    """`lenient` also accepts a marked omission (`...`) and closing punctuation of the draft."""
    target = normalize_wording(" ".join(_page_wording(page_map[p]) for p in pages))
    wording = normalize_wording(quote)
    if _find_wording(wording, target) != -1:
        return True
    if not lenient:
        return False
    pos = 0
    fragments = [f.strip(" ,.;:") for f in ELLIPSIS_RE.split(wording)]
    fragments = [f for f in fragments if f]
    for fragment in fragments:
        pos = _find_wording(fragment, target, pos)
        if pos == -1:
            return False
    return bool(fragments)


def locate_quote(quote: str, page_map: dict[int, str]) -> str:
    pages = sorted(page_map)
    found = [p for p in pages if quote_is_on_pages(quote, page_map, [p])]
    if found:
        return f" (found on physical page(s) {found} instead)"
    for a, b in zip(pages, pages[1:]):
        if quote_is_on_pages(quote, page_map, [a, b]):
            return f" (found across physical pages {a}-{b}; cite both)"
    return " (not found verbatim anywhere in source)"


def parse_citation_group(inner: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse the inside of `(...)`. Returns (citations, page references it could not parse)."""
    citations: list[dict[str, Any]] = []
    unparsed: list[str] = []
    for item in re.split(r";", inner):
        item = re.sub(r"[*`]", "", item).strip()
        m = CITATION_ITEM_RE.fullmatch(item)
        if m:
            start = int(m["start"])
            citations.append(
                {
                    "slug": m["slug"],
                    "doc_id": m["doc"],
                    "start": start,
                    "end": int(m["end"]) if m["end"] else start,
                    "text": item,
                }
            )
        elif PAGE_REF_RE.search(item):
            unparsed.append(item)
    return citations, unparsed


def find_quote_spans(text: str) -> tuple[list[tuple[int, int]], bool]:
    """Spans of quoted text including the marks, plus True if a mark is left unclosed.

    A straight `"` or Hebrew gershayim inside a word (`עו"ד`) is not a quotation mark. One
    after a Hebrew prefix (`ה"חוזה"`) is.
    """
    paired = {"“": "”", "„": "“”", "«": "»"}
    spans: list[tuple[int, int]] = []
    i, n = 0, len(text)
    unclosed = False
    while i < n:
        ch = text[i]
        if ch in paired:
            ends = [e for e in (text.find(c, i + 1) for c in paired[ch]) if e != -1]
            if not ends:
                unclosed = True
                i += 1
                continue
            end = min(ends)
            spans.append((i, end + 1))
            i = end + 1
            continue
        if ch in '"״' and _opens_quote(text, i):
            end = i + 1
            while end < n and not (text[end] in '"״”' and _closes_quote(text, end)):
                end += 1
            if end >= n:
                unclosed = True
                i += 1
                continue
            spans.append((i, end + 1))
            i = end + 1
            continue
        i += 1
    return spans, unclosed


def _opens_quote(text: str, i: int) -> bool:
    if i > 0 and text[i - 1] == "\\":
        return False
    if i + 1 >= len(text) or text[i + 1].isspace():
        return False
    if i == 0 or not text[i - 1].isalnum():
        return True
    if not _is_hebrew(text[i - 1]):
        return False
    j = i
    while j > 0 and text[j - 1].isalnum():
        j -= 1
    prefix = text[j:i]
    k = i + 1
    while k < len(text) and text[k].isalnum():
        k += 1
    return set(prefix) <= HEBREW_PREFIXES and k - i - 1 >= 2


def _closes_quote(text: str, i: int) -> bool:
    if text[i - 1] == "\\" or text[i - 1].isspace():
        return False
    return i + 1 >= len(text) or not text[i + 1].isalnum()


def strip_outer_quotes(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] in '"“„«״' and text[-1] in '"”“»״':
        return text[1:-1].strip()
    return text


def parse_block_quote(lines: list[str]) -> tuple[str, list[dict[str, Any]], list[str]] | None:
    """Split a `>` block into (quote, citations on its attribution line, bad references).

    Returns None for a labelled Working Translation that carries no attribution line.
    """
    quote_parts: list[str] = []
    citations: list[dict[str, Any]] = []
    bad: list[str] = []
    translation = False
    for raw in lines:
        stripped = re.sub(r"^\s*>\s?", "", raw).strip()
        if not stripped:
            continue
        if stripped.lstrip("*_ ").lower().startswith(TRANSLATION_LABEL):
            translation = True
            continue
        groups = [parse_citation_group(m.group(1)) for m in PAREN_RE.finditer(stripped)]
        only_citation = not re.sub(r"[\s*_.]", "", PAREN_RE.sub("", stripped))
        if any(c or b for c, b in groups) and (
            re.match(rf"[{DASHES}]", stripped) or only_citation
        ):
            for c, b in groups:
                citations += c
                bad += b
        else:
            quote_parts.append(stripped)
    if translation and not citations:
        return None
    return strip_outer_quotes(" ".join(quote_parts)), citations, bad


def iter_blocks(body: str) -> list[dict[str, Any]]:
    """Split Markdown into paragraphs, list items, table rows, headings and `>` blocks."""
    blocks: list[dict[str, Any]] = []
    section = ""
    current: dict[str, Any] | None = None
    for num, line in enumerate(body.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            current = None
            continue
        heading = re.match(r"^#{1,6}\s+(.*)", stripped)
        if heading:
            if re.match(r"^##?\s", stripped):
                section = heading.group(1).strip()
            blocks.append(
                {"kind": "text", "line": num, "lines": [stripped], "section": section}
            )
            current = None
            continue
        kind = "quote" if stripped.startswith(">") else "text"
        starts_new = (
            current is None
            or current["kind"] != kind
            or (kind == "text" and re.match(r"(?:[-*+]|\d+[.)])\s|\|", stripped))
        )
        if starts_new:
            current = {"kind": kind, "line": num, "lines": [], "section": section}
            blocks.append(current)
        current["lines"].append(line)
    return blocks


class CitationChecker:
    """Checks every `(<DOC_ID>, p. N)` citation and the quotes next to it in one case."""

    def __init__(
        self,
        case_dir: Path,
        pages_by_id: dict[str, dict[int, str]],
        errors: list[str],
        warnings: list[str],
    ) -> None:
        self.case_dir = case_dir
        self.pages_by_id = pages_by_id
        self.errors = errors
        self.warnings = warnings
        self.other_cases: dict[str, dict[str, dict[int, str]] | None] = {}
        self.confirmed: dict[Path, dict[str, set[int]]] = {}
        self.cited_unconfirmed: set[tuple[str, int]] = set()
        self.citations_checked = 0
        self.quotes_checked = 0

    def _pages_for(self, cite: dict[str, Any]) -> tuple[dict[int, str] | None, str]:
        slug = cite["slug"]
        if not slug or slug == self.case_dir.resolve().name:
            pages = self.pages_by_id.get(cite["doc_id"])
            return pages, f"unknown doc_id '{cite['doc_id']}'"
        if slug not in self.other_cases:
            other = self.case_dir.resolve().parent / slug
            known = not slug.startswith((".", "_")) and other.is_dir()
            self.other_cases[slug] = load_source_pages(other / "sources_md") if known else None
        docs = self.other_cases[slug]
        if docs is None:
            return None, f"unknown case '{slug}'"
        return docs.get(cite["doc_id"]), f"unknown doc_id '{cite['doc_id']}' in case '{slug}'"

    def _resolve(self, cite: dict[str, Any], tag: str, what: str) -> None:
        """Fill `cite['pages']`; report a document or page that does not exist."""
        self.citations_checked += 1
        cite["pages"], cite["page_map"] = [], {}
        page_map, problem = self._pages_for(cite)
        if page_map is None:
            self.errors.append(f"{tag} {what} cites {problem}: ({cite['text']})")
            return
        wanted = range(cite["start"], cite["end"] + 1)
        if not wanted or cite["start"] < 1 or cite["end"] > max(page_map, default=0) or any(
            p not in page_map for p in wanted
        ):
            self.errors.append(
                f"{tag} {what} cites non-existent physical page(s) "
                f"{cite['start']}-{cite['end']} in {cite['doc_id']}: ({cite['text']})"
            )
            return
        cite["pages"], cite["page_map"] = list(wanted), page_map
        case = self.case_dir.resolve()
        slug = cite["slug"] if cite["slug"] and cite["slug"] != case.name else ""
        sources = (case.parent / slug if slug else case) / "sources_md"
        if sources not in self.confirmed:
            self.confirmed[sources] = load_confirmed_pages(sources)
        confirmed = self.confirmed[sources].get(cite["doc_id"], set())
        label = f"{slug}: {cite['doc_id']}" if slug else cite["doc_id"]
        self.cited_unconfirmed |= {(label, p) for p in wanted if p not in confirmed}

    def _check_quote(
        self, quote: str, cites: list[dict[str, Any]], tag: str, lenient: bool, soft: bool = False
    ) -> bool:
        usable = [c for c in cites if c["pages"]]
        if not usable:
            return False  # the citation itself is already reported
        self.quotes_checked += 1
        if any(quote_is_on_pages(quote, c["page_map"], c["pages"], lenient) for c in usable):
            return True
        first = usable[0]
        message = (
            f"{tag} Verbatim quote mismatch for ({first['text']}): {quote[:65]!r}"
            f"{locate_quote(quote, first['page_map'])}"
        )
        (self.warnings if soft else self.errors).append(message)
        return False

    def check(self, body: str, tag: str, first_line: int | None = None) -> int:
        """Check one card body or draft. Returns the number of quotes verified."""
        verified = 0
        translations = 0
        body = BIDI_MARKS_RE.sub("", body)
        body = HTML_COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), body)
        blocks = iter_blocks(body)
        for idx, block in enumerate(blocks):
            where = tag
            if first_line is not None:
                where = f"{tag[:-1]}:{first_line + block['line'] - 1}]"
            if block["kind"] == "quote":
                strict = block["section"] == VERBATIM_SECTION
                parsed = parse_block_quote(block["lines"])
                if parsed is None:
                    translations += 1
                    continue
                quote, cites, bad = parsed
                if quote and not cites and not bad and not strict and idx + 1 < len(blocks):
                    # Attribution written as its own paragraph under the block quote.
                    following = " ".join(blocks[idx + 1]["lines"]).strip()
                    m = re.fullmatch(rf"[{DASHES}\s*_]*\(([^()]*)\)[\s*_.]*", following)
                    if m:
                        cites = parse_citation_group(m.group(1))[0]
                if cites or bad or strict:
                    if not quote and not cites and not bad:
                        continue
                    self._report_unparsed(bad, where)
                    for c in cites:
                        self._resolve(c, where, "Verbatim quote")
                    if not cites and not bad:
                        self.errors.append(
                            f"{where} Verbatim quote missing `(<DOC_ID>, p. N)` citation: {quote[:60]!r}"
                        )
                    elif quote and self._check_quote(quote, cites, where, lenient=not strict):
                        verified += 1
                    continue
            text = " ".join(re.sub(r"^\s*>\s?", "", ln).strip() for ln in block["lines"])
            ok, skipped = self._check_text(text, where, block["kind"] == "quote")
            verified += ok
            translations += skipped
        if translations:
            self.warnings.append(
                f"{tag} {translations} block(s) labelled Working Translation: "
                "the translated wording was not checked"
            )
        return verified

    def _report_unparsed(self, items: list[str], tag: str) -> None:
        for item in items:
            if re.search(DOC_ID_LIKE, item) or any(
                re.search(rf"(?<!\w){re.escape(d)}(?!\w)", item) for d in self.pages_by_id
            ):
                self.errors.append(
                    f"{tag} Unrecognized citation ({item}); use `(<DOC_ID>, p. N)` "
                    "or `(<DOC_ID>, pp. N-M)`, several separated by `;`"
                )
            else:
                self.warnings.append(
                    f"{tag} Page reference does not name a case document and was not checked: ({item})"
                )

    def _check_text(self, text: str, tag: str, in_block_quote: bool) -> tuple[int, int]:
        text = re.sub(r"\*+|__+", "", text)
        spans, unclosed = find_quote_spans(text)
        groups: list[dict[str, Any]] = []
        for m in PAREN_RE.finditer(text):
            cites, bad = parse_citation_group(m.group(1))
            if cites or bad:
                groups.append({"start": m.start(), "end": m.end(), "cites": cites, "bad": bad})

        def inside(group: dict[str, Any]) -> bool:
            return any(s < group["start"] and group["end"] < e for s, e in spans)

        outer = [g for g in groups if not inside(g)]
        for g in outer:
            self._report_unparsed(g["bad"], tag)
            for c in g["cites"]:
                self._resolve(c, tag, "Text")
        outer_cited = [g for g in outer if g["cites"]]

        # Page references written without the required parentheses would escape the check.
        rest = list(text)
        for s, e in spans + [(g["start"], g["end"]) for g in outer]:
            rest[s:e] = " " * (e - s)
        for m in LOOSE_CITATION_RE.finditer("".join(rest)):
            self._report_unparsed([m.group(0)], tag)

        for m in re.finditer(rf"\(\s*({DOC_ID_LIKE})\s*\)", "".join(rest)):
            self.warnings.append(
                f"{tag} Document reference has no page and was not checked: ({m.group(1)})"
            )

        translation = TRANSLATION_LABEL in text.lower()
        verified = 0
        for s, e in spans:
            quote = text[s + 1 : e - 1].strip()
            cites: list[dict[str, Any]] = []
            direct = False
            # A citation placed inside the closing quotation mark belongs to the quote.
            tail = re.search(r"\(([^()]*)\)[\s.]*$", quote)
            if tail and parse_citation_group(tail.group(1))[0]:
                cites = parse_citation_group(tail.group(1))[0]
                following = [g for g in outer_cited if g["start"] >= e]
                whole_on_page = any(
                    quote_is_on_pages(quote, c["page_map"], c["pages"], True)
                    for g in following
                    for c in g["cites"]
                    if c["pages"]
                )
                if whole_on_page:
                    cites = []  # the source itself contains this reference
                else:
                    quote = quote[: tail.start()].strip()
                    direct = True
                    for c in cites:
                        self._resolve(c, tag, "Text")
            if not cites:
                after = next((g for g in outer_cited if g["start"] >= e), None)
                before = next((g for g in reversed(outer_cited) if g["end"] <= s), None)
                if after and not re.search(r"\w", text[e : after["start"]]):
                    cites, direct = after["cites"], True
                else:
                    cites = [c for g in (after, before) if g for c in g["cites"]]
            if not re.search(r"\w", quote):
                continue
            words = len(quote.split())
            if translation:
                continue
            if not cites:
                if words >= 4:
                    self.warnings.append(
                        f"{tag} Quoted text has no page citation and was not checked: {quote[:65]!r}"
                    )
                continue
            # Short quoted terms away from the citation are often not quotations at all.
            soft = not direct and words <= 2 and not re.search(r"\d", quote)
            verified += self._check_quote(quote, cites, tag, lenient=True, soft=soft)

        if unclosed and outer_cited:
            self.warnings.append(
                f"{tag} Quotation mark is never closed, the quote was not checked: {text[:65]!r}"
            )
        if in_block_quote and outer_cited and not spans:
            self.warnings.append(
                f"{tag} Block quote has a citation but no quotation marks or `— (<DOC_ID>, p. N)` "
                f"line, its wording was not checked: {text[:65]!r}"
            )
        return verified, int(translation and bool(spans))


def load_source_pages(sources_dir: Path) -> dict[str, dict[int, str]]:
    """Map doc_id to its pages for every transcription, with or without a card."""
    pages: dict[str, dict[int, str]] = {}
    if sources_dir.is_dir():
        for full_file in sorted(sources_dir.glob("*.full.md")):
            meta, body = split_frontmatter(full_file.read_text(encoding="utf-8"))
            doc_id = str((meta or {}).get("doc_id") or "").strip()
            if doc_id:
                pages.setdefault(doc_id, parse_full_md_pages(body)[1])
    return pages


def page_text_sha256(page_text: str) -> str:
    return hashlib.sha256(page_text.strip().encode("utf-8")).hexdigest()


def check_file_for(full_md: Path) -> Path:
    return full_md.with_name(full_md.name[: -len(".full.md")] + ".check.json")


def read_page_checks(full_md: Path) -> tuple[dict[int, dict[str, Any]], list[str]]:
    """Read `<stem>.check.json` written by `cross_check.py`. Returns (pages, problems).

    A page whose text or source PDF changed after the check is left out and reported.
    """
    path = check_file_for(full_md)
    if not path.is_file():
        return {}, []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = {int(e["page"]): e for e in data["pages"]}
        sha = data["source_sha256"]
    except (ValueError, KeyError, TypeError) as exc:
        return {}, [f"{path.name} is damaged ({exc!r}), run cross_check.py again"]
    meta, body = split_frontmatter(full_md.read_text(encoding="utf-8"))
    if sha != (meta or {}).get("source_sha256"):
        return {}, [f"{path.name} belongs to another version of the PDF, run cross_check.py again"]
    page_map = parse_full_md_pages(body)[1]
    problems: list[str] = []
    valid: dict[int, dict[str, Any]] = {}
    for num, entry in sorted(entries.items()):
        if entry.get("status") not in PAGE_CHECK_STATUSES:
            problems.append(f"{path.name}: page {num} has unknown status {entry.get('status')!r}")
        elif num not in page_map or entry.get("text_sha256") != page_text_sha256(page_map[num]):
            problems.append(
                f"{full_md.name}: page {num} was changed after its check against the PDF, "
                "run cross_check.py again"
            )
        else:
            valid[num] = entry
    return valid, problems


def load_confirmed_pages(sources_dir: Path) -> dict[str, set[int]]:
    """doc_id -> pages that were cross-checked with the PDF or confirmed by a human."""
    confirmed: dict[str, set[int]] = {}
    if sources_dir.is_dir():
        for full_md in sorted(sources_dir.glob("*.full.md")):
            meta, _ = split_frontmatter(full_md.read_text(encoding="utf-8"))
            doc_id = str((meta or {}).get("doc_id") or "").strip()
            pages, _ = read_page_checks(full_md)
            confirmed.setdefault(
                doc_id, {n for n, e in pages.items() if e["status"] in CONFIRMED_STATUSES}
            )
    return confirmed


def verify_transcription_checks(
    sources_dir: Path, pfx: str, errors: list[str], warnings: list[str]
) -> None:
    if not sources_dir.is_dir():
        return
    for full_md in sorted(sources_dir.glob("*.full.md")):
        meta, body = split_frontmatter(full_md.read_text(encoding="utf-8"))
        doc_id = str((meta or {}).get("doc_id") or "").strip() or full_md.name
        tag = f"[{pfx}{doc_id}]"
        pages, problems = read_page_checks(full_md)
        errors.extend(f"{tag} {p}" for p in problems)
        if problems:
            continue
        if not check_file_for(full_md).is_file():
            warnings.append(f"{tag} Transcription was never compared with the PDF (cross_check.py)")
            continue
        open_pages = [
            n
            for n in parse_full_md_pages(body)[0]
            if pages.get(n, {}).get("status") not in CONFIRMED_STATUSES
        ]
        if open_pages:
            warnings.append(
                f"{tag} Compare with the PDF by hand, page(s): " + ", ".join(map(str, open_pages))
            )


def _as_list(value: Any) -> list[str]:
    if value in (None, ""):
        return []
    return [str(v).strip() for v in value] if isinstance(value, list) else [str(value).strip()]


def verify_facts(
    path: Path, checker: CitationChecker, pfx: str, errors: list[str]
) -> list[dict[str, Any]]:
    """Check `facts.yaml` and return its records with `contradicts` always a list."""
    try:
        facts = load_records(path, "facts")
    except ValueError as exc:
        errors.append(f"[{pfx}{path.name}] {exc}")
        return []
    ids = [str(f.get("id") or "").strip() for f in facts]
    for idx, fact in enumerate(facts):
        fid = ids[idx]
        tag = f"[{pfx}{path.name}:{fid or f'entry {idx + 1}'}]"
        if not fid:
            errors.append(f"{tag} Missing `id`")
        elif ids.count(fid) > 1 and ids.index(fid) == idx:
            errors.append(f"{tag} Duplicate `id`")
        claim = str(fact.get("claim") or "").strip()
        if not claim:
            errors.append(f"{tag} Missing `claim`")
        if fact.get("by") not in ALLOWED_PARTIES:
            errors.append(f"{tag} `by` must be one of {sorted(ALLOWED_PARTIES)}")
        if fact.get("status") not in FACT_STATUSES:
            errors.append(f"{tag} `status` must be one of {sorted(FACT_STATUSES)}")
        unknown = set(fact) - {
            "id", "claim", "by", "source", "supported_by", "contradicts", "status", "note"
        }
        if unknown:
            errors.append(f"{tag} Unknown field(s): {', '.join(sorted(map(str, unknown)))}")
        sources = _as_list(fact.get("source"))
        if len(sources) != 1:
            errors.append(f"{tag} `source` must be one citation, e.g. \"(M42, p. 3)\"")
        for field in ("source", "supported_by", "contradicts"):
            for ref in _as_list(fact.get(field)):
                if field == "contradicts" and ref in ids:
                    if ref == fid:
                        errors.append(f"{tag} `contradicts` points to itself")
                    continue
                if not is_citation(ref):
                    kind = "a fact id or a citation" if field == "contradicts" else "a citation"
                    errors.append(f"{tag} `{field}` is not {kind}: {ref!r}")
                elif field != "source":
                    checker.check(ref, tag)
        if len(sources) == 1 and is_citation(sources[0]):
            checker.check(f"{claim} {sources[0]}", tag)
        if fact.get("note"):
            checker.check(str(fact["note"]), tag)
    return facts


def is_citation(text: str) -> bool:
    m = PAREN_RE.fullmatch(text)
    if not m:
        return False
    citations, unparsed = parse_citation_group(m.group(1))
    return bool(citations) and not unparsed


def _one_line(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def collect_index_rows(case_dir: Path, cards_dir: Path, sources_dir: Path) -> list[dict[str, str]]:
    """One row per document: from its card, or from its transcription if it has no card."""
    rows: list[dict[str, str]] = []
    with_card: set[str] = set()
    for card in sorted(cards_dir.glob("*.md")) if cards_dir.is_dir() else []:
        meta, _ = split_frontmatter(card.read_text(encoding="utf-8"))
        if not meta or not str(meta.get("doc_id") or "").strip():
            continue
        row = {k: _one_line(meta.get(k)) for k in REGISTRY_HEADER + ["summary"]}
        row["card_path"] = card.relative_to(case_dir).as_posix()
        row["full_md_path"] = _one_line(meta.get("full_text_md"))
        with_card.add(Path(row["full_md_path"]).name)
        rows.append(row)
    for full_md in sorted(sources_dir.glob("*.full.md")) if sources_dir.is_dir() else []:
        meta, _ = split_frontmatter(full_md.read_text(encoding="utf-8"))
        if full_md.name in with_card or not meta or not str(meta.get("doc_id") or "").strip():
            continue
        row = dict.fromkeys(REGISTRY_HEADER + ["summary"], "")
        m = re.match(r"(\d{4}-\d{2}-\d{2})_[^_]+_(.+)\.full\.md$", full_md.name)
        row["date"], row["title"] = (m[1], m[2].replace("_", " ")) if m else ("", full_md.name)
        row["doc_id"] = _one_line(meta["doc_id"])
        row["drive_url"] = _one_line(meta.get("drive_url"))
        row["full_md_path"] = full_md.relative_to(case_dir).as_posix()
        rows.append(row)
    return sorted(rows, key=lambda r: (r["date"], r["doc_id"]))


def render_registry(rows: list[dict[str, str]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(REGISTRY_HEADER)
    writer.writerows([r[k] for k in REGISTRY_HEADER] for r in rows)
    return out.getvalue()


def render_timeline(rows: list[dict[str, str]], events: list[dict[str, Any]]) -> str:
    """Cards plus events without a document. Transcriptions without a card stay in the registry."""
    entries: list[tuple[str, int, str]] = []
    for r in rows:
        if r["card_path"]:
            pdf = f" [PDF]({r['drive_url']})" if r["drive_url"] else ""
            entries.append(
                (
                    r["date"],
                    0,
                    f"- **{r['date']}** | **{r['doc_id']}** (`{r['type']}`, {r['party']}) — "
                    f"[{r['title']}]({r['card_path']}). {r['summary']}{pdf}",
                )
            )
    for e in events:
        note = _one_line(e.get("note"))
        line = f"- **{_one_line(e.get('date'))}** | Event — {_one_line(e.get('title'))}."
        entries.append((_one_line(e.get("date")), 1, f"{line} {note}".rstrip()))
    lines = [
        "# Case Timeline",
        "",
        "<!-- Generated by build_index.py from cards/ and events.yaml. Do not edit by hand. -->",
        "",
    ]
    lines += [text.rstrip() for _, _, text in sorted(entries)] or ["No documents or events yet."]
    return "\n".join(lines) + "\n"


def verify_events(
    path: Path, checker: CitationChecker, pfx: str, errors: list[str]
) -> list[dict[str, Any]]:
    try:
        events = load_records(path, "events")
    except ValueError as exc:
        errors.append(f"[{pfx}{path.name}] {exc}")
        return []
    for idx, event in enumerate(events, start=1):
        tag = f"[{pfx}{path.name}:entry {idx}]"
        if not is_valid_iso_date(event.get("date")):
            errors.append(f"{tag} Invalid ISO date in `date`: {event.get('date')!r}")
        if not _one_line(event.get("title")):
            errors.append(f"{tag} Missing `title`")
        unknown = set(event) - {"date", "title", "note"}
        if unknown:
            errors.append(f"{tag} Unknown field(s): {', '.join(sorted(map(str, unknown)))}")
        checker.check(f"{_one_line(event.get('title'))}. {_one_line(event.get('note'))}", tag)
    return events


def split_draft_frontmatter(text: str) -> tuple[int, str]:
    """Return (line number where the body starts, body). A draft needs no frontmatter."""
    m = re.match(r"---[ \t]*\n(?=[\w-]+:).*?\n---[ \t]*(?:\n|\Z)", text, re.DOTALL)
    if not m:
        return 1, text
    return m.group(0).count("\n") + 1, text[m.end() :]


def check_drafts(
    drafts_dir: Path, checker: CitationChecker, pfx: str, errors: list[str], warnings: list[str]
) -> int:
    if not drafts_dir.is_dir():
        return 0
    checked = 0
    for path in sorted(p for p in drafts_dir.rglob("*") if p.is_file()):
        rel = path.relative_to(drafts_dir.parent).as_posix()
        if path.name.startswith("."):
            continue
        if path.suffix.lower() != ".md":
            warnings.append(f"[{pfx}{rel}] Not a Markdown file, citations were not checked")
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            errors.append(f"[{pfx}{rel}] Draft is not valid UTF-8, citations cannot be checked")
            continue
        first_line, body = split_draft_frontmatter(text)
        checker.cited_unconfirmed = set()
        checker.check(body, f"[{pfx}{rel}]", first_line)
        if checker.cited_unconfirmed:
            listed = ", ".join(f"({d}, p. {p})" for d, p in sorted(checker.cited_unconfirmed))
            warnings.append(
                f"[{pfx}{rel}] Cites pages whose transcription is not confirmed against the PDF: {listed}"
            )
        checked += 1
    return checked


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


def check_git_tracked_files(root: Path, errors: list[str]) -> int:
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            check=True,
            capture_output=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        errors.append(f"[git] Failed to inspect tracked files via `git ls-files`: {exc}")
        return 0

    # -z keeps non-ASCII names (Hebrew, Russian) as they are instead of quoting them.
    names = proc.stdout.decode("utf-8", errors="surrogateescape").split("\0")
    tracked = [name for name in names if name]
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
        return {
            "cards_checked": 0,
            "drafts_checked": 0,
            "citations_checked": 0,
            "quotes_checked": 0,
            "facts_checked": 0,
        }

    card_files = sorted(cards_dir.glob("*.md"))
    cards_by_id: dict[str, dict[str, Any]] = {}
    full_pages_by_id: dict[str, dict[int, str]] = {}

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
            errors.append(
                f"[{pfx}{card_path.name}] Duplicate doc_id '{doc_id}': give each document its own "
                "id and link them with `related_ids`"
            )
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
        elif sha.lower() == EMPTY_FILE_SHA256:
            errors.append(f"{tag} `source_sha256` is the hash of an empty file")
        if not _one_line(meta.get("summary")):
            errors.append(f"{tag} `summary` is empty (one sentence, used in TIMELINE.md)")

        total_pages = meta.get("total_pages")
        if not isinstance(total_pages, int) or total_pages < 1:
            errors.append(
                f"{tag} `total_pages` must be an integer >= 1, got {total_pages!r}"
            )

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
    orphan_ids: set[str] = set()
    if sources_dir.is_dir():
        referenced_full = {
            c["full_md_path"].resolve()
            for c in cards_by_id.values()
            if c["full_md_path"] is not None and c["full_md_path"].exists()
        }
        for full_file in sorted(sources_dir.glob("*.full.md")):
            if full_file.resolve() not in referenced_full:
                full_meta, _ = split_frontmatter(full_file.read_text(encoding="utf-8"))
                orphan_id = str((full_meta or {}).get("doc_id") or "").strip()
                if not orphan_id:
                    errors.append(f"[{pfx}{full_file.name}] Missing doc_id in YAML frontmatter")
                elif orphan_id in cards_by_id or orphan_id in orphan_ids:
                    errors.append(f"[{pfx}{full_file.name}] Duplicate doc_id '{orphan_id}'")
                orphan_ids.add(orphan_id)
                warnings.append(
                    f"[{pfx}sources_md] Transcription without a card (enough for a minor document): {full_file.name}"
                )

    # Pass 2: Verify citations, quotes & related_ids across all cards and drafts in this case.
    # A document that has a transcription but no card can still be cited.
    checker = CitationChecker(
        case_dir, {**load_source_pages(sources_dir), **full_pages_by_id}, errors, warnings
    )
    for doc_id, card in cards_by_id.items():
        tag = f"[{pfx}{doc_id}]"
        for rel_id in card["meta"].get("related_ids") or []:
            if str(rel_id) not in cards_by_id:
                warnings.append(
                    f"{tag} `related_ids` references unknown doc_id '{rel_id}'"
                )
        if checker.check(card["body"], tag) == 0:
            warnings.append(f"{tag} Card has no verified quote")
        illegible = card["meta"].get("illegible_pages") or []
        if isinstance(illegible, list) and illegible:
            warnings.append(
                f"{tag} Check by hand against the original PDF, illegible text on page(s): "
                + ", ".join(str(p) for p in illegible)
            )
    drafts_checked = check_drafts(case_dir / "drafts", checker, pfx, errors, warnings)

    facts = verify_facts(case_dir / "facts.yaml", checker, pfx, errors)
    events = verify_events(case_dir / "events.yaml", checker, pfx, errors)
    verify_transcription_checks(sources_dir, pfx, errors, warnings)

    # Pass 3: The registry and the timeline are generated, so they must match their sources.
    rows = collect_index_rows(case_dir, cards_dir, sources_dir)
    for path, expected in (
        (registry_path, render_registry(rows)),
        (timeline_path, render_timeline(rows, events)),
    ):
        if not path.is_file():
            errors.append(f"[{pfx}{path.name}] File not found, run build_index.py")
        elif path.read_text(encoding="utf-8") != expected:
            errors.append(
                f"[{pfx}{path.name}] Does not match the cards and events.yaml. "
                "Do not edit it by hand, run build_index.py"
            )

    return {
        "cards_checked": len(cards_by_id),
        "drafts_checked": drafts_checked,
        "citations_checked": checker.citations_checked,
        "quotes_checked": checker.quotes_checked,
        "facts_checked": len(facts),
    }


def verify_repository(
    root: Path = Path("."),
    cases_root: Path | None = Path("cases"),
    case_dir: Path | None = None,
    docs_dir: Path | None = None,
    sources_dir: Path | None = None,
    registry_path: Path | None = None,
    timeline_path: Path | None = None,
    check_git: bool = False,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    cases_checked = 0
    totals = dict.fromkeys(
        ("cards_checked", "drafts_checked", "citations_checked", "quotes_checked", "facts_checked"),
        0,
    )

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
            for key in totals:
                totals[key] += stats[key]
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
        for key in totals:
            totals[key] += stats[key]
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
            for key in totals:
                totals[key] += stats[key]

    tracked_count = 0
    if check_git:
        tracked_count = check_git_tracked_files(root, errors)

    return {
        "errors": errors,
        "warnings": warnings,
        "stats": {
            "cases_checked": cases_checked,
            **totals,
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
        help="Verify tracked Git files contain no binaries, inbox/ files, or secrets",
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
    )

    stats = result["stats"]
    errors = result["errors"]
    warnings = result["warnings"]

    print("# Repository Integrity Audit")
    print(
        f"- Cases checked: {stats.get('cases_checked', 0)} | "
        f"Cards checked: {stats.get('cards_checked', 0)} | "
        f"Drafts checked: {stats.get('drafts_checked', 0)} | "
        f"Citations checked: {stats.get('citations_checked', 0)} | "
        f"Quotes checked: {stats.get('quotes_checked', 0)} | "
        f"Facts checked: {stats.get('facts_checked', 0)} | "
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
