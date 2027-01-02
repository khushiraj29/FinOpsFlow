"""End-to-end integration tests for the FinOpsFlow pipeline orchestrator."""

from pathlib import Path
import tempfile
import unittest

from src.run_pipeline import execute_full_pipeline


class TestEndToEndPipeline(unittest.TestCase):
    """Verify full raw-to-processed-to-modeling execution in an isolated directory."""

    def test_full_pipeline_generates_artifacts_and_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = Path(tmp) / "raw"
            proc_dir = Path(tmp) / "processed"

            summary = execute_full_pipeline(
                raw_dir=raw_dir,
                processed_dir=proc_dir,
                seed=42,
                test_days=60,
                horizon_days=30,
            )

            self.assertTrue((raw_dir / "focus_billing_2026.csv").exists())
            self.assertTrue((raw_dir / "orders.csv").exists())
            self.assertTrue((proc_dir / "focus_cleaned.parquet").exists())
            self.assertTrue((proc_dir / "orders_cleaned.parquet").exists())
            self.assertTrue((proc_dir / "validation_report.csv").exists())

            self.assertEqual(summary["focus_rows"], 2721)
            self.assertEqual(summary["orders_rows"], 365)
            self.assertEqual(summary["validation_passed"], 9)
            self.assertEqual(summary["validation_total"], 9)
            self.assertAlmostEqual(summary["tag_coverage_pct"], 96.87, places=2)
            self.assertGreaterEqual(summary["anomaly_count"], 5)
            self.assertEqual(summary["recommendations_count"], 3)
            self.assertGreater(summary["projected_horizon_spend"], 0.0)

    def test_pipeline_supports_custom_forecast_parameters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            summary = execute_full_pipeline(
                raw_dir=Path(tmp) / "raw",
                processed_dir=Path(tmp) / "processed",
                seed=7,
                test_days=30,
                horizon_days=14,
            )

            best = summary["best_forecast_model"]
            self.assertGreater(best["forecast_accuracy_pct"], 95.0)
            self.assertGreater(summary["projected_horizon_spend"], 0.0)
            self.assertLess(summary["projected_horizon_spend"], 50000.0)


if __name__ == "__main__":
    unittest.main()
