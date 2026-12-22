import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from tabular_guardrails import ContractError, validate_csv
from tabular_guardrails.cli import main


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.csv = self.root / "data.csv"
        self.contract = {
            "columns": {
                "site": {"pattern": "[A-Z]{3}"},
                "order": {},
                "line": {"type": "integer", "min": 1},
                "price": {"type": "decimal", "min": 0, "max": 1000},
                "date": {"type": "date"},
                "active": {"type": "boolean"},
                "status": {"allowed": ["OPEN", "CLOSED"], "nullable": True}
            },
            "unique_keys": [["site", "order", "line"]]
        }

    def tearDown(self):
        self.directory.cleanup()

    def run_data(self, body, **options):
        self.csv.write_text(body, encoding="utf-8")
        return validate_csv(self.csv, self.contract, **options)

    def basic_header(self):
        return "site,order,line,price,date,active,status\n"

    def codes(self, report):
        return {(v.code, v.columns): v for v in report.issues}

    def test_good_file_and_nullable(self):
        report = self.run_data(self.basic_header() +
                               "NAG,X,1,0.25,2024-02-29,true,\n"
                               "MUM,X,1,1.00,2026-02-01,FALSE,CLOSED\n")
        self.assertTrue(report.passed)
        self.assertEqual(report.rows_scanned, 2)

    def test_each_value_rule(self):
        report = self.run_data(self.basic_header() +
                               "nag,,0,-1,2026-02-30,yes,UNKNOWN\n"
                               "NAG,X,1,1000.01,2026-01-01,true,OPEN\n")
        result = self.codes(report)
        for code, cols in [
            ("pattern_mismatch", ("site",)), ("missing_value", ("order",)),
            ("below_minimum", ("line",)), ("below_minimum", ("price",)),
            ("invalid_type", ("date",)), ("invalid_type", ("active",)),
            ("not_allowed", ("status",)), ("above_maximum", ("price",))
        ]:
            self.assertEqual(result[code, cols].count, 1)
        self.assertEqual(report.issue_count, 8)

    def test_composite_key_numeric_normalization(self):
        report = self.run_data(self.basic_header() +
                               "NAG,X,1,10,2026-01-01,true,OPEN\n"
                               "NAG,X,01,10,2026-01-01,true,OPEN\n"
                               "MUM,X,1,10,2026-01-01,true,OPEN\n")
        issue = self.codes(report)["duplicate_key", ("site", "order", "line")]
        self.assertEqual(issue.count, 1)
        self.assertEqual(issue.example_rows, [3])

    def test_missing_and_extra_columns_and_row_width(self):
        report = self.run_data("site,order,line,price,date,active,extra\n"
                               "NAG,A,1,5,2026-01-01,true\n")
        self.assertEqual(set(self.codes(report)), {
            ("missing_column", ("status",)), ("unexpected_column", ("extra",)), ("row_width", ())
        })
        self.contract["allow_extra_columns"] = True
        report = self.run_data("site,order,line,price,date,active,status,extra\n"
                               "NAG,A,1,5,2026-01-01,true,OPEN,ignored\n")
        self.assertTrue(report.passed)

    def test_empty_or_repeated_header(self):
        for content in ("", "site,site\n", "site,\n"):
            with self.subTest(content=content), self.assertRaises(ContractError):
                self.run_data(content)

    def test_nonfinite_and_invalid_numeric_values(self):
        report = self.run_data(self.basic_header() + "".join(
            f"NAG,A{i},1,{amount},2026-01-01,true,OPEN\n"
            for i, amount in enumerate(["NaN", "Infinity", "1_000", "0xFF", "1.2.3"])
        ))
        self.assertEqual(self.codes(report)["invalid_type", ("price",)].count, 5)

    def test_record_examples_are_capped_and_no_values_in_report(self):
        report = self.run_data(self.basic_header() + "".join(
            f"NAG,SECRET{i},1,SECRET,2026-01-01,true,OPEN\n" for i in range(10)
        ), max_examples=3)
        issue = self.codes(report)["invalid_type", ("price",)]
        self.assertEqual(issue.count, 10)
        self.assertEqual(issue.example_rows, [2, 3, 4])
        self.assertNotIn("SECRET", json.dumps(report.as_dict()))

    def test_quoted_multiline_cell_counts_as_one_record(self):
        report = self.run_data(self.basic_header() +
                               'NAG,"A\nB",1,10,2026-01-01,true,OPEN\n'
                               "NAG,C,2,wrong,2026-01-01,true,OPEN\n")
        self.assertEqual(report.rows_scanned, 2)
        self.assertEqual(self.codes(report)["invalid_type", ("price",)].example_rows, [3])

    def test_bom_and_semicolon_delimiter(self):
        self.contract["delimiter"] = ";"
        report = self.run_data("\ufeffsite;order;line;price;date;active;status\n"
                               "NAG;A;1;10;2026-01-01;true;OPEN\n")
        self.assertTrue(report.passed)

    def test_invalid_contracts(self):
        cases = [
            {"columns": {}},
            {"columns": {"x": {"type": "money"}}},
            {"columns": {"x": {"nullable": "false"}}},
            {"columns": {"x": {"type": "decimal", "min": 10, "max": 0}}},
            {"columns": {"x": {"pattern": "["}}},
            {"columns": {"x": {}}, "unique_keys": [["y"]]},
            {"columns": {"x": {"nullable": True}}, "unique_keys": [["x"]]},
            {"columns": {"x": {}}, "delimiter": "\n"},
            {"columns": {"x": {"min": 0}}},
            {"columns": {"x": {"type": "decimal", "max": "NaN"}}},
            {"columns": {"x": {"misspelled": True}}}
        ]
        self.csv.write_text("x\na\n")
        for contract in cases:
            with self.subTest(contract=contract), self.assertRaises(ContractError):
                validate_csv(self.csv, contract)

    def test_malformed_csv(self):
        with self.assertRaises(ContractError):
            self.run_data(self.basic_header() + 'NAG,"unfinished\n')

    def test_max_examples_zero(self):
        report = self.run_data(self.basic_header() +
                               "NAG,A,1,wrong,2026-01-01,true,OPEN\n", max_examples=0)
        self.assertEqual(self.codes(report)["invalid_type", ("price",)].example_rows, [])

    def test_cli_status_output_and_input_protection(self):
        contract_path = self.root / "contract.json"
        contract_path.write_text(json.dumps(self.contract))
        base = [str(self.csv), "--contract", str(contract_path)]
        self.csv.write_text(self.basic_header() + "NAG,A,1,10,2026-01-01,true,OPEN\n")
        with contextlib.redirect_stdout(io.StringIO()) as capture:
            self.assertEqual(main(base + ["--format", "json"]), 0)
        self.assertTrue(json.loads(capture.getvalue())["passed"])
        original = self.basic_header() + "NAG,A,1,bad,2026-01-01,true,OPEN\n"
        self.csv.write_text(original)
        output = self.root / "result.json"
        self.assertEqual(main(base + ["--format", "json", "--output", str(output)]), 1)
        self.assertEqual(json.loads(output.read_text())["issue_count"], 1)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(base + ["--output", str(self.csv)]), 2)
            self.assertEqual(main(base + ["--output", str(contract_path)]), 2)
            self.assertEqual(main(base + ["--max-examples", "-1"]), 2)
        self.assertEqual(self.csv.read_text(), original)

    def test_cli_rejects_duplicate_contract_keys(self):
        path = self.root / "bad.json"
        path.write_text('{"columns":{"x":{},"x":{}}}')
        self.csv.write_text("x\na\n")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main([str(self.csv), "--contract", str(path)]), 2)


if __name__ == "__main__":
    unittest.main()
