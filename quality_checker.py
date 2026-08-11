"""
quality_checker.py

A lightweight, dependency-minimal Data Quality Checker.

Scans a dataset for the four most common real-world data quality
problems and produces:
  1. A console summary (quick pass/fail overview)
  2. An Excel report with one sheet per issue type, listing the
     exact flagged rows, so problems can be traced back to source.

Checks performed:
  - Missing values          (per column, count + %)
  - Duplicate rows           (exact duplicate records)
  - Out-of-range values      (rule-based, e.g. quantity > 0)
  - Wrong / inconsistent data types (e.g. text in a numeric column)

Usage:
    python quality_checker.py --input data/raw_sales_data.csv --output reports/quality_report.xlsx

Author: Shrushti Panchdhane
"""

import argparse
import pandas as pd
import numpy as np
import os
from datetime import datetime


class DataQualityChecker:
    """
    Runs a configurable set of data quality checks on a pandas DataFrame
    and collects the results so they can be reported or exported.
    """

    def __init__(self, df: pd.DataFrame, rules: dict = None):
        self.df = df.copy()
        self.original_row_count = len(df)
        # rules: dict of {column: {"type": expected dtype, "min": x, "max": y}}
        self.rules = rules or {}
        self.results = {}

    # ---------- Individual checks ----------

    def check_missing_values(self):
        missing_counts = self.df.isnull().sum()
        missing_pct = (missing_counts / self.original_row_count * 100).round(2)
        summary = pd.DataFrame({
            "column": missing_counts.index,
            "missing_count": missing_counts.values,
            "missing_pct": missing_pct.values,
        })
        summary = summary[summary["missing_count"] > 0].sort_values(
            "missing_count", ascending=False
        )
        self.results["missing_values"] = summary
        return summary

    def check_duplicate_rows(self):
        dup_mask = self.df.duplicated(keep=False)
        duplicates = self.df[dup_mask].sort_values(by=list(self.df.columns))
        self.results["duplicate_rows"] = duplicates
        return duplicates

    def check_out_of_range(self):
        """Flags values outside a defined min/max per column, using self.rules."""
        flagged_rows = []
        for col, rule in self.rules.items():
            if col not in self.df.columns or ("min" not in rule and "max" not in rule):
                continue
            numeric_col = pd.to_numeric(self.df[col], errors="coerce")
            mask = pd.Series(False, index=self.df.index)
            if "min" in rule:
                mask |= numeric_col < rule["min"]
            if "max" in rule:
                mask |= numeric_col > rule["max"]
            bad_rows = self.df[mask].copy()
            if not bad_rows.empty:
                bad_rows["failed_column"] = col
                bad_rows["issue"] = f"Value outside allowed range {rule}"
                flagged_rows.append(bad_rows)

        result = pd.concat(flagged_rows) if flagged_rows else pd.DataFrame()
        self.results["out_of_range"] = result
        return result

    def check_data_types(self):
        """Flags values that don't match the expected type defined in self.rules."""
        flagged_rows = []
        for col, rule in self.rules.items():
            expected_type = rule.get("type")
            if not expected_type or col not in self.df.columns:
                continue

            if expected_type == "numeric":
                coerced = pd.to_numeric(self.df[col], errors="coerce")
                mask = coerced.isna() & self.df[col].notna()  # was a value, but not numeric
            elif expected_type == "date":
                coerced = pd.to_datetime(self.df[col], errors="coerce")
                mask = coerced.isna() & self.df[col].notna()
            else:
                continue

            bad_rows = self.df[mask].copy()
            if not bad_rows.empty:
                bad_rows["failed_column"] = col
                bad_rows["issue"] = f"Expected type '{expected_type}'"
                flagged_rows.append(bad_rows)

        result = pd.concat(flagged_rows) if flagged_rows else pd.DataFrame()
        self.results["wrong_data_types"] = result
        return result

    # ---------- Orchestration ----------

    def run_all_checks(self):
        self.check_missing_values()
        self.check_duplicate_rows()
        self.check_out_of_range()
        self.check_data_types()
        return self.results

    def print_summary(self):
        print("=" * 55)
        print("DATA QUALITY REPORT SUMMARY")
        print("=" * 55)
        print(f"Total rows scanned: {self.original_row_count}")
        print(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("-" * 55)

        missing = self.results.get("missing_values", pd.DataFrame())
        print(f"Missing values found in {len(missing)} column(s):")
        if not missing.empty:
            for _, row in missing.iterrows():
                print(f"   - {row['column']}: {row['missing_count']} missing ({row['missing_pct']}%)")

        dup = self.results.get("duplicate_rows", pd.DataFrame())
        print(f"\nDuplicate rows found: {len(dup)}")

        oor = self.results.get("out_of_range", pd.DataFrame())
        print(f"\nOut-of-range values found: {len(oor)}")
        if not oor.empty:
            print(oor["failed_column"].value_counts().to_string())

        wdt = self.results.get("wrong_data_types", pd.DataFrame())
        print(f"\nWrong data type values found: {len(wdt)}")
        if not wdt.empty:
            print(wdt["failed_column"].value_counts().to_string())

        total_issues = len(dup) + len(oor) + len(wdt) + int(missing["missing_count"].sum() if not missing.empty else 0)
        print("-" * 55)
        print(f"TOTAL FLAGGED ISSUES: {total_issues}")
        print("=" * 55)

    def export_excel_report(self, output_path: str):
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        missing = self.results.get("missing_values", pd.DataFrame())
        dup = self.results.get("duplicate_rows", pd.DataFrame())
        oor = self.results.get("out_of_range", pd.DataFrame())
        wdt = self.results.get("wrong_data_types", pd.DataFrame())

        overview = pd.DataFrame({
            "Metric": [
                "Total rows scanned",
                "Columns with missing values",
                "Total missing values",
                "Duplicate rows",
                "Out-of-range values",
                "Wrong data type values",
                "Report generated",
            ],
            "Value": [
                self.original_row_count,
                len(missing),
                int(missing["missing_count"].sum()) if not missing.empty else 0,
                len(dup),
                len(oor),
                len(wdt),
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ],
        })

        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            overview.to_excel(writer, sheet_name="Overview", index=False)
            missing.to_excel(writer, sheet_name="Missing Values", index=False)
            dup.to_excel(writer, sheet_name="Duplicate Rows", index=False)
            oor.to_excel(writer, sheet_name="Out of Range", index=False)
            wdt.to_excel(writer, sheet_name="Wrong Data Types", index=False)

        print(f"\nExcel report saved to: {output_path}")


def load_rules():
    """
    Defines the validation rules for the sales dataset.
    Edit this to match whatever dataset you're checking.
    """
    return {
        "quantity": {"type": "numeric", "min": 1, "max": 1000},
        "unit_price": {"type": "numeric", "min": 0.01, "max": 100000},
        "order_date": {"type": "date"},
    }


def main():
    parser = argparse.ArgumentParser(description="Run a data quality check on a CSV dataset.")
    parser.add_argument("--input", default="data/raw_sales_data.csv", help="Path to input CSV file")
    parser.add_argument("--output", default="reports/quality_report.xlsx", help="Path to output Excel report")
    args = parser.parse_args()

    df = pd.read_csv(args.input)
    rules = load_rules()

    checker = DataQualityChecker(df, rules=rules)
    checker.run_all_checks()
    checker.print_summary()
    checker.export_excel_report(args.output)


if __name__ == "__main__":
    main()
