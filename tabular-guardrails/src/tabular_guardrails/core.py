"""Data-contract parsing and streaming CSV validation."""

from __future__ import annotations

import csv
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


class ContractError(ValueError):
    """The configuration is invalid or the input is not a usable CSV."""


@dataclass
class Issue:
    code: str
    columns: tuple[str, ...]
    count: int = 0
    example_rows: list[int] = field(default_factory=list)


@dataclass
class Report:
    rows_scanned: int = 0
    header: list[str] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.issues

    @property
    def issue_count(self) -> int:
        return sum(issue.count for issue in self.issues)

    def as_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "rows_scanned": self.rows_scanned,
            "header": self.header,
            "issue_count": self.issue_count,
            "issues": [asdict(issue) for issue in self.issues],
        }


@dataclass(frozen=True)
class Column:
    kind: str = "string"
    nullable: bool = False
    minimum: Decimal | None = None
    maximum: Decimal | None = None
    allowed: frozenset[str] | None = None
    pattern: re.Pattern[str] | None = None


@dataclass(frozen=True)
class Contract:
    columns: dict[str, Column]
    unique_keys: tuple[tuple[str, ...], ...]
    allow_extra_columns: bool
    delimiter: str


def _decimal(value: Any) -> Decimal:
    if value is None or isinstance(value, bool):
        raise ValueError("Not a number")
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("Non-finite number")
    return result


def _bound(rule: dict, key: str, name: str) -> Decimal | None:
    if key not in rule:
        return None
    try:
        return _decimal(rule[key])
    except (InvalidOperation, ValueError):
        raise ContractError(f"Invalid {key} for {name!r}") from None


def _boolean(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise ContractError(f"{name} must be true or false")
    return value


def parse_contract(config: dict) -> Contract:
    """Validate the rule configuration before touching the data."""
    if not isinstance(config, dict):
        raise ContractError("Contract must be a JSON object")
    unknown = set(config) - {"columns", "unique_keys", "allow_extra_columns", "delimiter"}
    if unknown:
        raise ContractError(f"Unknown contract options: {', '.join(sorted(unknown))}")
    raw = config.get("columns")
    if not isinstance(raw, dict) or not raw:
        raise ContractError("Contract must define at least one column")
    columns = {}
    for name, rule in raw.items():
        if not isinstance(name, str) or not name or not isinstance(rule, dict):
            raise ContractError("Column names must be nonempty strings with object rules")
        unknown = set(rule) - {"type", "nullable", "min", "max", "allowed", "pattern"}
        if unknown:
            raise ContractError(f"Unknown rule options for {name!r}")
        kind = rule.get("type", "string")
        if kind not in ("string", "integer", "decimal", "date", "boolean"):
            raise ContractError(f"Unsupported type for {name!r}")
        nullable = _boolean(rule.get("nullable", False), f"{name}.nullable")
        low, high = _bound(rule, "min", name), _bound(rule, "max", name)
        if (low is not None or high is not None) and kind not in ("integer", "decimal"):
            raise ContractError(f"Range checks require a numeric type for {name!r}")
        if low is not None and high is not None and low > high:
            raise ContractError(f"Minimum exceeds maximum for {name!r}")
        allowed = rule.get("allowed")
        if "allowed" in rule and (
            not isinstance(allowed, list) or not allowed
            or not all(isinstance(v, str) for v in allowed)
        ):
            raise ContractError(f"Allowed values for {name!r} must be a nonempty string array")
        pattern = rule.get("pattern")
        if "pattern" in rule:
            if not isinstance(pattern, str):
                raise ContractError(f"Pattern for {name!r} must be a string")
            try:
                pattern = re.compile(pattern)
            except re.error:
                raise ContractError(f"Invalid pattern for {name!r}") from None
        columns[name] = Column(kind, nullable, low, high,
                               frozenset(allowed) if allowed is not None else None, pattern)

    keys = config.get("unique_keys", [])
    if not isinstance(keys, list):
        raise ContractError("unique_keys must be an array of column-name arrays")
    parsed_keys = []
    for key in keys:
        if not isinstance(key, list) or not key or not all(isinstance(v, str) for v in key):
            raise ContractError("Each unique key must be a nonempty array of column names")
        if len(set(key)) != len(key) or any(v not in columns for v in key):
            raise ContractError("Unique key contains unknown or repeated column names")
        if tuple(key) in parsed_keys:
            raise ContractError("Duplicate unique key declaration")
        if any(columns[v].nullable for v in key):
            raise ContractError("Unique key columns must be non-nullable")
        parsed_keys.append(tuple(key))
    delimiter = config.get("delimiter", ",")
    if not isinstance(delimiter, str) or len(delimiter) != 1 or delimiter in ('\r', '\n', '"', '\0'):
        raise ContractError("Delimiter must be a single character other than a quote or newline")
    return Contract(columns, tuple(parsed_keys),
                    _boolean(config.get("allow_extra_columns", False), "allow_extra_columns"),
                    delimiter)


def _typed(value: str, column: Column) -> Any:
    if column.kind == "integer":
        if re.fullmatch(r"[+-]?[0-9]+", value) is None:
            raise ValueError("Not an integer")
        return _decimal(value)
    if column.kind == "decimal":
        # No underscores, hexadecimal, locale separators, NaN or infinity.
        if re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", value) is None:
            raise ValueError("Not a decimal")
        return _decimal(value)
    if column.kind == "date":
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError("Not an ISO date")
        return date.fromisoformat(value)
    if column.kind == "boolean":
        lowered = value.lower()
        if lowered not in {"true", "false"}:
            raise ValueError("Not a boolean")
        return lowered == "true"
    return value


def validate_csv(
    path: str | Path, config: dict, *, max_examples: int = 5,
    encoding: str = "utf-8-sig"
) -> Report:
    """Check a file without editing it or retaining values in the output.

    Duplicate-key checks retain distinct valid keys in memory. All other
    checks stream through the CSV. Example row numbers are logical CSV
    records, with the header as row 1; multi-line cells remain one record.
    """
    if type(max_examples) is not int or max_examples < 0:
        raise ContractError("max_examples must be a nonnegative integer")
    contract = parse_contract(config)
    report = Report()
    buckets = {}

    def add(code: str, cols: tuple[str, ...] = (), row: int | None = None) -> None:
        issue = buckets.get((code, cols))
        if issue is None:
            issue = buckets[(code, cols)] = Issue(code, cols)
            report.issues.append(issue)
        issue.count += 1
        if row is not None and len(issue.example_rows) < max_examples:
            issue.example_rows.append(row)

    with open(path, "r", encoding=encoding, newline="") as source:
        reader = csv.reader(source, delimiter=contract.delimiter, strict=True)
        try:
            header = next(reader, None)
            if not header:
                raise ContractError("CSV file has no header")
            report.header = header
            if any(not name.strip() for name in header):
                raise ContractError("CSV header contains an empty column name")
            if len(set(header)) != len(header):
                raise ContractError("CSV header contains duplicate column names")
            indexes = {name: i for i, name in enumerate(header)}
            for name in contract.columns:
                if name not in indexes:
                    add("missing_column", (name,))
            if not contract.allow_extra_columns:
                for name in header:
                    if name not in contract.columns:
                        add("unexpected_column", (name,))
            seen = {key: set() for key in contract.unique_keys}
            present_columns = [(name, indexes[name], rule)
                               for name, rule in contract.columns.items() if name in indexes]
            for row_number, row in enumerate(reader, start=2):
                report.rows_scanned += 1
                if len(row) != len(header):
                    add("row_width", row=row_number)
                    continue
                normalized = {}
                for name, index, rule in present_columns:
                    value = row[index].strip()
                    if not value:
                        if not rule.nullable:
                            add("missing_value", (name,), row_number)
                        continue
                    try:
                        typed = _typed(value, rule)
                    except (InvalidOperation, ValueError, OverflowError):
                        add("invalid_type", (name,), row_number)
                        continue
                    normalized[name] = typed
                    if rule.minimum is not None and typed < rule.minimum:
                        add("below_minimum", (name,), row_number)
                    if rule.maximum is not None and typed > rule.maximum:
                        add("above_maximum", (name,), row_number)
                    if rule.allowed is not None and value not in rule.allowed:
                        add("not_allowed", (name,), row_number)
                    if rule.pattern is not None and rule.pattern.fullmatch(value) is None:
                        add("pattern_mismatch", (name,), row_number)
                for key, previous in seen.items():
                    if all(name in normalized for name in key):
                        values = tuple(normalized[name] for name in key)
                        if values in previous:
                            add("duplicate_key", key, row_number)
                        else:
                            previous.add(values)
        except csv.Error:
            raise ContractError(f"Malformed CSV near physical line {reader.line_num}") from None
    return report
