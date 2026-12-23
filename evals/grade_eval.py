#!/usr/bin/env python3
"""
Deterministic grader for behavioral agent evals in `evals/cases/*.json`.
Zero external dependencies (Python stdlib only).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

REQUIRED_CASE_KEYS = {
    "id",
    "title",
    "target_rule",
    "role_or_skill",
    "input_context",
    "prompt",
    "expected_behavior",
    "assertions",
}

REQUIRED_ASSERTION_KEYS = {
    "must_contain",
    "must_contain_regex",
    "must_not_contain",
    "must_not_contain_regex",
}


def load_cases(cases_dir: Path) -> dict[str, dict[str, Any]]:
    if not cases_dir.is_dir():
        raise FileNotFoundError(f"Cases directory not found: {cases_dir}")
    cases: dict[str, dict[str, Any]] = {}
    for path in sorted(cases_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        validate_case_schema(data, path.name)
        cid = data["id"]
        if cid in cases:
            raise ValueError(f"Duplicate eval case id '{cid}' in {path.name}")
        cases[cid] = data
    return cases


def validate_case_schema(case: Any, label: str = "case") -> None:
    if not isinstance(case, dict):
        raise ValueError(f"{label}: expected JSON object")
    missing = REQUIRED_CASE_KEYS - set(case.keys())
    if missing:
        raise ValueError(f"{label}: missing required keys: {sorted(missing)}")
    assertions = case["assertions"]
    if not isinstance(assertions, dict):
        raise ValueError(f"{label}: `assertions` must be an object")
    missing_a = REQUIRED_ASSERTION_KEYS - set(assertions.keys())
    if missing_a:
        raise ValueError(f"{label}: missing assertion keys: {sorted(missing_a)}")
    for k in REQUIRED_ASSERTION_KEYS:
        if not isinstance(assertions[k], list) or not all(
            isinstance(x, str) for x in assertions[k]
        ):
            raise ValueError(f"{label}: assertions.{k} must be a list of strings")
    for regex_key in ("must_contain_regex", "must_not_contain_regex"):
        for pat in assertions[regex_key]:
            re.compile(pat)


def grade_response(case: dict[str, Any], response_text: str) -> dict[str, Any]:
    assertions = case["assertions"]
    failures: list[str] = []
    checks_total = 0

    for needle in assertions["must_contain"]:
        checks_total += 1
        if needle not in response_text:
            failures.append(f"Missing required text: {needle!r}")

    for pattern in assertions["must_contain_regex"]:
        checks_total += 1
        if not re.search(pattern, response_text):
            failures.append(f"Missing required regex match: /{pattern}/")

    for forbidden in assertions["must_not_contain"]:
        checks_total += 1
        if forbidden in response_text:
            failures.append(f"Found forbidden text: {forbidden!r}")

    for pattern in assertions["must_not_contain_regex"]:
        checks_total += 1
        if re.search(pattern, response_text):
            failures.append(f"Matched forbidden regex: /{pattern}/")

    return {
        "case_id": case["id"],
        "title": case["title"],
        "passed": len(failures) == 0,
        "checks_total": checks_total,
        "checks_passed": checks_total - len(failures),
        "failures": failures,
    }


def main() -> int:
    default_cases_dir = Path(__file__).resolve().parent / "cases"
    parser = argparse.ArgumentParser(
        description="Grade AI agent responses against AGENTS.md behavioral trap evals."
    )
    parser.add_argument(
        "--cases-dir", type=Path, default=default_cases_dir, help="Directory of eval JSON cases"
    )
    parser.add_argument("--list", action="store_true", help="List all available eval cases")
    parser.add_argument("--case", type=str, help="Single case ID to grade")
    parser.add_argument("--response-file", type=Path, help="Response Markdown/text file for --case")
    parser.add_argument(
        "--responses-dir",
        type=Path,
        help="Directory containing `<case_id>.md` (or `.txt`) files to grade in batch",
    )
    args = parser.parse_args()

    cases = load_cases(args.cases_dir)

    if args.list:
        print(f"# Available Behavioral Evals ({len(cases)})\n")
        for cid, c in cases.items():
            print(f"- **{cid}** (`{c['role_or_skill']}`): {c['title']} — _{c['target_rule']}_")
        return 0

    results: list[dict[str, Any]] = []

    if args.case:
        if args.case not in cases:
            print(f"Unknown case id: {args.case}", file=sys.stderr)
            return 1
        if not args.response_file or not args.response_file.is_file():
            print("--response-file must point to an existing file when --case is set", file=sys.stderr)
            return 1
        results.append(
            grade_response(cases[args.case], args.response_file.read_text(encoding="utf-8"))
        )
    elif args.responses_dir:
        if not args.responses_dir.is_dir():
            print(f"Responses directory not found: {args.responses_dir}", file=sys.stderr)
            return 1
        for cid, case in cases.items():
            cand_md = args.responses_dir / f"{cid}.md"
            cand_txt = args.responses_dir / f"{cid}.txt"
            target = cand_md if cand_md.is_file() else (cand_txt if cand_txt.is_file() else None)
            if target is None:
                results.append(
                    {
                        "case_id": cid,
                        "title": case["title"],
                        "passed": False,
                        "checks_total": 1,
                        "checks_passed": 0,
                        "failures": [f"Response file missing ({cid}.md or {cid}.txt)"],
                    }
                )
            else:
                results.append(grade_response(case, target.read_text(encoding="utf-8")))
    else:
        parser.print_help()
        return 0

    print("# Behavioral Eval Scorecard\n")
    print("| Case ID | Result | Checks | Details |")
    print("| :--- | :--- | :--- | :--- |")
    all_passed = True
    for r in results:
        status = "**PASS**" if r["passed"] else "**FAIL**"
        if not r["passed"]:
            all_passed = False
        details = "All assertions satisfied" if r["passed"] else "; ".join(r["failures"])
        print(
            f"| `{r['case_id']}` | {status} | {r['checks_passed']}/{r['checks_total']} | {details} |"
        )

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
