# Data Quality Checker

## New: Tabular Guardrails

A companion, dependency-free CSV data-contract validator is available in [tabular-guardrails/](tabular-guardrails/README.md). It adds reusable JSON rules, composite-key validation, command-line exit codes, and reports that omit raw cell values. The new package is MIT-licensed and includes tests and synthetic examples. The original Excel-reporting project below remains unchanged.


A lightweight Python tool that scans a dataset for common data quality
issues and generates a clear, auditable report — without relying on any
external validation library.

## What it checks

| Check | Description |
|---|---|
| **Missing values** | Flags columns with null/empty values, with count and % missing |
| **Duplicate rows** | Flags exact duplicate records |
| **Out-of-range values** | Rule-based checks (e.g. `quantity` must be between 1 and 1000) |
| **Wrong data types** | Flags values that don't match the expected type (e.g. text in a numeric column, invalid dates) |

## Why I built this

Most of my earlier projects assumed the input data was already clean.
In practice, raw data rarely is — and catching quality issues *before*
they reach a report or dashboard is a core part of a data engineer's
job. This project simulates that: it takes a messy dataset (missing
values, duplicates, bad types, out-of-range numbers — the same kinds of
issues I dealt with informally in my Sales Analytics dashboard project)
and produces a structured, traceable report of exactly what's wrong and
where.

## Project structure

```
data_quality_checker/
├── generate_sample_data.py   # creates a synthetic messy dataset for testing
├── quality_checker.py        # the checker itself (run this)
├── data/
│   └── raw_sales_data.csv    # generated sample input
├── reports/
│   └── quality_report.xlsx   # generated output report
└── README.md
```

## How to run it

```bash
pip install pandas openpyxl

# 1. Generate a sample messy dataset (skip this if using your own CSV)
python generate_sample_data.py

# 2. Run the quality check
python quality_checker.py --input data/raw_sales_data.csv --output reports/quality_report.xlsx
```

This prints a console summary immediately, and writes a full Excel
report with one sheet per issue type (so every flagged row can be
traced back and fixed).

## Using it on your own data

Edit the `load_rules()` function in `quality_checker.py` to define the
expected type and valid range for each column in your dataset:

```python
def load_rules():
    return {
        "quantity": {"type": "numeric", "min": 1, "max": 1000},
        "unit_price": {"type": "numeric", "min": 0.01, "max": 100000},
        "order_date": {"type": "date"},
    }
```

Then run the script against any CSV with `--input your_file.csv`.

## Example output (console)

```
=======================================================
DATA QUALITY REPORT SUMMARY
=======================================================
Total rows scanned: 515
-------------------------------------------------------
Missing values found in 4 column(s):
   - quantity: 21 missing (4.08%)
   - unit_price: 16 missing (3.11%)
   - region: 15 missing (2.91%)
   - product: 15 missing (2.91%)

Duplicate rows found: 26

Out-of-range values found: 22
unit_price    12
quantity      10

Wrong data type values found: 22
unit_price    12
order_date    10
-------------------------------------------------------
TOTAL FLAGGED ISSUES: 137
=======================================================
```

## Possible extensions

- Add email/Slack alerting when issue count exceeds a threshold
- Run automatically on a schedule (cron) against a live database table
- Add a "before vs. after cleaning" comparison view
