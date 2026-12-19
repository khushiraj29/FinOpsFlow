"""Unit tests for Week 2 unit economics engine, anomaly detection, and spend forecasting."""

import unittest
import pandas as pd

from src.etl import clean_focus_dataframe, clean_orders_dataframe
from src.generate_data import generate_finops_data
from src.metrics import (
    compute_commitment_waste,
    compute_daily_unit_economics,
    compute_executive_kpis,
    compute_monthly_unit_economics,
    compute_resource_efficiency,
    compute_spend_breakdown,
    compute_team_allocation,
)
from src.models import (
    detect_spend_anomalies,
    forecast_daily_spend,
    generate_recommendations,
)


class TestWeek2MetricsAndModels(unittest.TestCase):
    """Verify unit economics, commitment waste, anomaly attribution, and forecasting."""

    @classmethod
    def setUpClass(cls) -> None:
        raw_focus, raw_orders = generate_finops_data()
        cls.focus_df = clean_focus_dataframe(raw_focus)
        cls.orders_df = clean_orders_dataframe(raw_orders)

    def test_executive_kpis_and_unit_economics(self) -> None:
        kpis = compute_executive_kpis(self.focus_df, self.orders_df)
        self.assertGreater(kpis["total_billed_cost"], kpis["total_effective_cost"])
        self.assertGreater(kpis["cost_per_1k_orders_all"], kpis["cost_per_1k_orders_usage"])
        self.assertAlmostEqual(kpis["tag_coverage_pct"], 96.87, places=2)

        daily_ue = compute_daily_unit_economics(self.focus_df, self.orders_df)
        monthly_ue = compute_monthly_unit_economics(self.focus_df, self.orders_df)
        self.assertEqual(len(daily_ue), 365)
        self.assertEqual(len(monthly_ue), 12)
        self.assertTrue((daily_ue["usage_cost_per_1k_orders"] > 0).all())

    def test_resource_efficiency_and_commitment_waste(self) -> None:
        eff = compute_resource_efficiency(self.focus_df)
        self.assertGreater(eff["cost_per_gb_stored"], 0.0)
        self.assertGreater(eff["cost_per_1m_tokens"], 0.0)
        self.assertEqual(len(eff["daily_storage_df"]), 365)

        daily_comm, summary = compute_commitment_waste(self.focus_df)
        self.assertFalse(daily_comm.empty)
        self.assertEqual(summary["waste_start_date"], "2026-08-15")
        self.assertEqual(summary["unused_days_count"], 139)
        self.assertAlmostEqual(summary["aws_post_downsize_utilization_pct"], 79.67, places=2)
        self.assertAlmostEqual(summary["avg_daily_waste_usd"], 83.34, places=2)

    def test_spend_breakdown_and_team_allocation(self) -> None:
        by_provider, by_category, by_service = compute_spend_breakdown(self.focus_df)
        by_team = compute_team_allocation(self.focus_df)
        self.assertEqual(set(by_provider["ProviderName"]), {"AWS", "Microsoft", "Google Cloud"})
        self.assertAlmostEqual(float(by_provider["share_pct"].sum()), 100.0, places=2)
        self.assertFalse(by_category.empty)
        self.assertFalse(by_service.empty)
        self.assertAlmostEqual(float(by_team["share_pct"].sum()), 100.0, places=2)
        self.assertIn("Untagged", set(by_team["team_label"]))

    def test_anomaly_detection_identifies_september_backfill_spike(self) -> None:
        daily_sub, anomalies = detect_spend_anomalies(self.focus_df, window_days=7, z_threshold=3.0)
        self.assertFalse(daily_sub.empty)
        self.assertGreaterEqual(len(anomalies), 5)

        sept_spike = anomalies[
            (anomalies["ChargeDate"] >= pd.Timestamp("2026-09-14"))
            & (anomalies["ChargeDate"] <= pd.Timestamp("2026-09-18"))
            & (anomalies["SubAccountId"] == "100000000102")
        ]
        self.assertEqual(len(sept_spike), 5)
        self.assertTrue((sept_spike["severity"] == "Critical").all())
        self.assertTrue((sept_spike["driver_team"] == "ml-research").all())
        self.assertTrue((sept_spike["driver_job"] == "embedding-backfill").all())
        self.assertTrue((sept_spike["top_service"] == "Amazon S3").all())

    def test_forecasting_evaluation_and_recommendations(self) -> None:
        eval_df, holdout_df, future_df = forecast_daily_spend(
            self.focus_df, test_days=60, horizon_days=30
        )
        self.assertEqual(len(eval_df), 2)
        self.assertTrue((eval_df["forecast_accuracy_pct"] > 95.0).all())
        self.assertEqual(len(holdout_df), 365)
        self.assertEqual(len(future_df), 30)
        self.assertTrue((future_df["upper_95"] >= future_df["forecast_spend"]).all())
        self.assertTrue((future_df["forecast_spend"] >= future_df["lower_95"]).all())

        recs = generate_recommendations(self.focus_df, self.orders_df)
        self.assertEqual(len(recs), 3)
        categories = {r["category"] for r in recs}
        self.assertEqual(
            categories,
            {"Commitment Optimization", "Anomaly Remediation", "Tag Governance"},
        )


if __name__ == "__main__":
    unittest.main()
