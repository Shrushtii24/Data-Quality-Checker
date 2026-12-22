# Tabular Guardrails

**Check CSV exports before they reach a dashboard, ETL job, or management report.**

Exports from ERP, sales and inventory systems often look usable but contain
duplicate order lines, malformed dates, unexpected columns or invalid
quantities. Tabular Guardrails lets an analyst describe the expected shape
of their file in a simple JSON contract, then validates each export locally.

This is a small, early-stage Python project with no third-party runtime
dependencies. It is designed for lightweight, repeatable checks where a
full data-quality platform would be unnecessary.

## Features

- Detect missing, unexpected, blank and duplicate headers.
- Validate strings, integers, finite decimals, ISO dates and booleans.
- Check nullability, numeric limits, permitted values and regular expressions.
- Detect duplicate composite keys (for example, a site + order + line ID).
- Produce text or JSON reports with counts and capped record references.
- Preserve the source file and avoid including raw cell values in reports.
- Return nonzero exit codes for a pipeline or CI job to gate bad inputs.

## Install and run

Requires Python 3.10 or newer. From the repository directory:

```shell
python -m pip install .
tabular-guardrails examples/orders-good.csv --contract examples/order-contract.json
```

Expected result:

```text
PASS
Records scanned: 3; issues: 0
```

Try the deliberately invalid fictional data:

```shell
tabular-guardrails examples/orders-bad.csv --contract examples/order-contract.json
```

Example output:

```text
FAIL
Records scanned: 4; issues: 6
- duplicate_key (site, order_id, line_id): 1; example records: 3
- invalid_type (order_date): 1; example records: 4
- not_allowed (status): 1; example records: 4
- below_minimum (quantity): 1; example records: 4
- invalid_type (unit_price): 1; example records: 4
- missing_value (order_id): 1; example records: 5
```

To retain a report separately for auditing:

```shell
tabular-guardrails export.csv --contract contract.json --format json --output report.json
```

Rows in a report refer to **logical CSV records**, beginning at record 2
after the header. A quoted multiline cell does not increase the record
number. Reports contain header/column names, issue categories, counts and
record numbers, not raw cell values. Review even those metadata fields
before sharing a report outside your organization.

## Write a contract

```json
{
  "columns": {
    "site": {"type": "string", "pattern": "[A-Z]{3}"},
    "order_id": {"type": "string"},
    "line_id": {"type": "integer", "min": 1},
    "amount": {"type": "decimal", "min": 0},
    "status": {"type": "string", "allowed": ["OPEN", "SHIPPED"]}
  },
  "unique_keys": [["site", "order_id", "line_id"]],
  "allow_extra_columns": false
}
```

| Option | Behavior |
|---|---|
| `columns` | Required object mapping expected header names to rules. |
| `type` | `string` (default), `integer`, `decimal`, `date` (YYYY-MM-DD), or `boolean` (true/false, case-insensitive). |
| `nullable` | Defaults to false. True allows a blank or whitespace-only cell, not a missing header. |
| `min`, `max` | Inclusive numeric limits. |
| `allowed` | Nonempty list of accepted string spellings after trimming whitespace; case-sensitive. |
| `pattern` | Python regex matched against the whole trimmed cell. Use trusted contracts only. |
| `unique_keys` | Arrays of nonnullable column names; additional occurrences of a valid typed key are flagged. |
| `allow_extra_columns` | Defaults to false; true allows additional CSV columns. |
| `delimiter` | Defaults to comma; another single character, such as semicolon or tab, is supported. |

All declared columns must exist even when nullable. Surrounding whitespace
in values is ignored; header names are matched exactly. Empty data files
without headers are rejected; a file containing only a valid header
contains zero records and passes the schema check. Use a separate business
volume check if empty daily exports are unexpected.

### Python API

```python
import json
from tabular_guardrails import validate_csv

with open("examples/order-contract.json") as f:
    contract = json.load(f)

report = validate_csv("examples/orders-good.csv", contract)
assert report.passed
print(report.as_dict())
```

### Exit codes

- `0`: contract passed.
- `1`: data quality violations.
- `2`: invalid configuration, unreadable or malformed input, or output error.

### Scope and limitations

This tool validates files; it does not connect to an ERP, database or
Power BI, modify rows, certify report totals, or infer a business's
definitions. Use it only against data you are permitted to access.
The examples are fabricated, not employer data. For large files, scalar
checks stream one record at a time, but uniqueness checks retain distinct
keys in memory. Contracts are explicit checks, not a substitute for
reconciliation against a source system.

## Development

```shell
python -m pip install -e .
python -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to report problems or submit
improvements. The code is MIT-licensed. This project is in an initial
release stage; no claims about downloads, adoption or external usage are
made. Development was AI-assisted; maintainers should review and test
changes before release.
