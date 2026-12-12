import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.etl import clean_focus_data, run_etl, validate_focus_data
from src.generate_data import generate_data


class PipelineTests(unittest.TestCase):
    def test_generator_creates_full_leap_year_and_reproducible_outputs(self):
        with tempfile.TemporaryDirectory() as first_dir, tempfile.TemporaryDirectory() as second_dir:
            first_billing, first_orders = generate_data(first_dir, year=2028, seed=7)
            second_billing, second_orders = generate_data(second_dir, year=2028, seed=7)

            orders = pd.read_csv(first_orders)
            self.assertEqual(len(orders), 366)
            self.assertEqual(orders["Date"].iloc[0], "2028-01-01")
            self.assertEqual(orders["Date"].iloc[-1], "2028-12-31")
            self.assertTrue(pd.read_csv(first_billing).equals(pd.read_csv(second_billing)))
            self.assertTrue(orders.equals(pd.read_csv(second_orders)))

    def test_etl_parses_tags_and_all_nine_checks_pass_for_generated_data(self):
        with tempfile.TemporaryDirectory() as output_dir:
            billing_path, _ = generate_data(output_dir, year=2026, seed=3)
            focus = clean_focus_data(pd.read_csv(billing_path))
            checks = validate_focus_data(focus)

        self.assertEqual(len(checks), 9)
        self.assertTrue(checks["passed"].all(), checks.loc[~checks["passed"]].to_string(index=False))
        self.assertIn("is_tagged", focus)
        self.assertIn("tag_team", focus)
        self.assertTrue(focus.loc[focus["Tags"].notna(), "is_tagged"].all())

    def test_validation_reports_invalid_cost_and_tag_records(self):
        row = {
            "ServiceProviderName": "AWS",
            "BillingAccountId": "account",
            "SubAccountId": "subaccount",
            "ChargePeriodStart": "2026-01-01T00:00:00Z",
            "ChargePeriodEnd": "2026-01-02T00:00:00Z",
            "ChargeCategory": "Usage",
            "BilledCost": -1,
            "EffectiveCost": 1,
            "CommitmentDiscountId": None,
            "CommitmentDiscountStatus": None,
            "x_Credits": 0,
            "Tags": "{invalid",
            "ListCost": 1,
            "ContractedCost": 1,
        }
        focus = clean_focus_data(pd.DataFrame([row]))
        checks = validate_focus_data(focus).set_index("check")

        self.assertFalse(checks.loc["cost_values", "passed"])
        self.assertFalse(checks.loc["tags_json_objects", "passed"])

    def test_etl_writes_clean_parquet_and_validation_report(self):
        with tempfile.TemporaryDirectory() as output_dir:
            raw_dir = Path(output_dir) / "raw"
            processed_dir = Path(output_dir) / "processed"
            billing_path, orders_path = generate_data(raw_dir, year=2026, seed=9)

            self.assertTrue(run_etl(billing_path, orders_path, processed_dir))
            report = pd.read_csv(processed_dir / "validation_report.csv")
            billing = pd.read_parquet(processed_dir / "focus_billing_clean.parquet")
            orders = pd.read_parquet(processed_dir / "orders_clean.parquet")

        self.assertEqual(len(report), 9)
        self.assertTrue(report["passed"].all())
        self.assertIn("tag_team", billing)
        self.assertEqual(len(orders), 365)


if __name__ == "__main__":
    unittest.main()
