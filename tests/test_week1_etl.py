"""Unit tests for Week 1 synthetic FOCUS data generation and ETL validation pipeline."""

import unittest
import pandas as pd

from src.etl import (
    clean_focus_dataframe,
    clean_orders_dataframe,
    compute_tag_coverage,
    run_focus_validations,
)
from src.generate_data import generate_finops_data


class TestWeek1GeneratorAndETL(unittest.TestCase):
    """Verify synthetic FOCUS billing generation, cleaning, tag extraction, and validation."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.raw_focus, cls.raw_orders = generate_finops_data()
        cls.clean_focus = clean_focus_dataframe(cls.raw_focus)
        cls.clean_orders = clean_orders_dataframe(cls.raw_orders)
        cls.validation_df = run_focus_validations(cls.clean_focus, cls.clean_orders)

    def test_generated_row_counts_and_providers(self) -> None:
        self.assertEqual(len(self.raw_focus), 2721)
        self.assertEqual(len(self.raw_orders), 365)
        self.assertEqual(
            set(self.clean_focus["ProviderName"].dropna().unique()),
            {"AWS", "Microsoft", "Google Cloud"},
        )

    def test_savings_plan_purchase_and_post_downsize_unused(self) -> None:
        sp_purchase = self.clean_focus[
            (self.clean_focus["ChargeCategory"] == "Purchase")
            & (self.clean_focus["ProviderName"] == "AWS")
        ]
        self.assertEqual(len(sp_purchase), 1)
        self.assertAlmostEqual(float(sp_purchase.iloc[0]["BilledCost"]), 149650.00, places=2)
        self.assertAlmostEqual(float(sp_purchase.iloc[0]["EffectiveCost"]), 0.00, places=2)

        unused_sp = self.clean_focus[self.clean_focus["CommitmentDiscountStatus"] == "Unused"]
        self.assertEqual(len(unused_sp), 139)
        self.assertEqual(unused_sp["ChargeDate"].min(), pd.Timestamp("2026-08-15"))
        self.assertAlmostEqual(float(unused_sp["EffectiveCost"].mean()), 83.34, places=2)

    def test_september_s3_spike_rows_present(self) -> None:
        spike = self.clean_focus[
            (self.clean_focus["ResourceId"] == "s3-ml-embeddings-replica")
            & (self.clean_focus["ChargeDate"] >= "2026-09-14")
            & (self.clean_focus["ChargeDate"] <= "2026-09-18")
        ]
        self.assertEqual(len(spike), 5)
        self.assertTrue((spike["tag_team"] == "ml-research").all())
        self.assertTrue((spike["tag_job"] == "embedding-backfill").all())

    def test_empty_strings_normalized_and_tags_parsed(self) -> None:
        unused_sp = self.clean_focus[self.clean_focus["CommitmentDiscountStatus"] == "Unused"]
        self.assertTrue(unused_sp["Tags"].isna().all())
        self.assertFalse(unused_sp["is_tagged"].any())
        self.assertTrue(unused_sp["tag_team"].isna().all())

        ec2_used = self.clean_focus[self.clean_focus["ServiceName"] == "Amazon EC2"]
        self.assertTrue(ec2_used["is_tagged"].all())
        self.assertTrue((ec2_used["tag_team"] == "checkout").all())
        self.assertTrue((ec2_used["tag_env"] == "prod").all())

    def test_all_nine_focus_validations_pass(self) -> None:
        self.assertEqual(len(self.validation_df), 9)
        self.assertTrue((self.validation_df["status"] == "PASS").all())
        self.assertEqual(int(self.validation_df["failed_rows"].sum()), 0)

    def test_tag_coverage_accounts_for_untagged_usage(self) -> None:
        stats = compute_tag_coverage(self.clean_focus)
        self.assertAlmostEqual(stats["tag_coverage_pct"], 96.87, places=2)
        self.assertGreater(stats["untagged_usage_effective_cost"], 24000.0)


class TestWeek1ETLEdgeAndNegativeCases(unittest.TestCase):
    """Verify edge-case tag parsing and failure detection in FOCUS validation rules."""

    @classmethod
    def setUpClass(cls) -> None:
        raw_focus, raw_orders = generate_finops_data()
        cls.base_focus = clean_focus_dataframe(raw_focus.iloc[:20].copy())
        cls.base_orders = clean_orders_dataframe(raw_orders.iloc[:5].copy())

    def test_whitespace_and_malformed_json_tags_handled_safely(self) -> None:
        raw_focus, _ = generate_finops_data()
        sample = raw_focus.iloc[:3].copy()
        sample.loc[sample.index[0], "Tags"] = "   "
        sample.loc[sample.index[1], "Tags"] = "{malformed_json"
        sample.loc[sample.index[2], "Tags"] = '["not-a-dict"]'

        cleaned = clean_focus_dataframe(sample)
        self.assertTrue(pd.isna(cleaned.iloc[0]["Tags"]))
        self.assertFalse(cleaned["is_tagged"].any())
        self.assertTrue(cleaned["tag_team"].isna().all())

    def test_purchase_nonzero_effective_cost_fails_validation(self) -> None:
        broken = self.base_focus.copy()
        purchase_idx = broken[broken["ChargeCategory"] == "Purchase"].index[0]
        broken.loc[purchase_idx, "EffectiveCost"] = 250.0

        report = run_focus_validations(broken, self.base_orders)
        row = report[report["check_name"] == "purchase_effective_cost_zero"].iloc[0]
        self.assertEqual(row["status"], "FAIL")
        self.assertEqual(int(row["failed_rows"]), 1)

    def test_tax_mismatch_and_gcp_credit_mismatch_fail_validation(self) -> None:
        broken = self.base_focus.copy()
        tax_idx = broken[broken["ChargeCategory"] == "Tax"].index[0]
        broken.loc[tax_idx, "EffectiveCost"] = float(broken.loc[tax_idx, "BilledCost"]) + 10.0

        gcp_idx = broken[broken["ProviderName"] == "Google Cloud"].index[0]
        broken.loc[gcp_idx, "EffectiveCost"] = float(broken.loc[gcp_idx, "EffectiveCost"]) + 5.0

        report = run_focus_validations(broken, self.base_orders)
        tax_row = report[report["check_name"] == "tax_credit_adj_billed_equals_effective"].iloc[0]
        gcp_row = report[report["check_name"] == "gcp_credits_reconciled"].iloc[0]
        self.assertEqual(tax_row["status"], "FAIL")
        self.assertEqual(gcp_row["status"], "FAIL")

    def test_missing_order_date_fails_orders_coverage_check(self) -> None:
        incomplete_orders = self.base_orders.iloc[1:].copy()
        report = run_focus_validations(self.base_focus, incomplete_orders)
        row = report[report["check_name"] == "orders_coverage_complete"].iloc[0]
        self.assertEqual(row["status"], "FAIL")
        self.assertGreaterEqual(int(row["failed_rows"]), 1)


if __name__ == "__main__":
    unittest.main()
