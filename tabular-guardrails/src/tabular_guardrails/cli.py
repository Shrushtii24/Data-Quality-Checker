"""Command-line interface for pre-flight CSV data checks."""

import argparse
import json
import sys
from pathlib import Path

from .core import ContractError, Report, validate_csv


def render_text(report: Report) -> str:
    lines = [
        "PASS" if report.passed else "FAIL",
        f"Records scanned: {report.rows_scanned}; issues: {report.issue_count}",
    ]
    for issue in report.issues:
        cols = f" ({', '.join(issue.columns)})" if issue.columns else ""
        examples = f"; example records: {', '.join(map(str, issue.example_rows))}" if issue.example_rows else ""
        lines.append(f"- {issue.code}{cols}: {issue.count}{examples}")
    return "\n".join(lines) + "\n"


def _no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Duplicate JSON contract key")
        result[key] = value
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="tabular-guardrails",
        description="Validate CSV exports against a local JSON data contract."
    )
    parser.add_argument("csv", type=Path, help="Input CSV")
    parser.add_argument("--contract", required=True, type=Path, help="JSON contract")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--output", type=Path, help="Write report to a file instead of stdout")
    parser.add_argument("--max-examples", type=int, default=5)
    parser.add_argument("--encoding", default="utf-8-sig")
    args = parser.parse_args(argv)
    try:
        if args.output is not None and any(
            args.output.resolve() == original.resolve()
            or (args.output.exists() and original.exists() and args.output.samefile(original))
            for original in (args.csv, args.contract)
        ):
            raise ContractError("Report output must not overwrite the input or contract")
        with args.contract.open(encoding="utf-8-sig") as stream:
            contract = json.load(stream, object_pairs_hook=_no_duplicate_keys)
        result = validate_csv(args.csv, contract, max_examples=args.max_examples, encoding=args.encoding)
        out = (
            json.dumps(result.as_dict(), ensure_ascii=False, indent=2) + "\n"
            if args.format == "json" else render_text(result)
        )
        if args.output is not None:
            args.output.write_text(out, encoding="utf-8")
        else:
            sys.stdout.write(out)
    except (ContractError, OSError, UnicodeError, LookupError, json.JSONDecodeError) as exc:
        # Invalid CSV values are intentionally not printed.
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    return 0 if result.passed else 1
