"""
run_pipeline.py — End-to-End FinOpsFlow Pipeline Orchestrator

Runs data generation, FOCUS ETL & 9 validation checks, unit economics & waste
reconciliation, and anomaly detection & spend forecasting in a single command.

Usage:
    python -m src.run_pipeline --raw-dir data/raw --processed-dir data/processed
"""

import argparse
from pathlib import Path
from typing import Any

from src.etl import compute_tag_coverage, run_etl
from src.generate_data import generate_finops_data
from src.metrics import compute_commitment_waste, compute_executive_kpis
from src.models import (
    detect_spend_anomalies,
    forecast_daily_spend,
    generate_recommendations,
)


def execute_full_pipeline(
    raw_dir: Path | str = "data/raw",
    processed_dir: Path | str = "data/processed",
    seed: int = 42,
    test_days: int = 60,
    horizon_days: int = 30,
) -> dict[str, Any]:
    """Execute generation, ETL validation, unit economics, and modeling end-to-end."""
    raw_path = Path(raw_dir)
    proc_path = Path(processed_dir)
    raw_path.mkdir(parents=True, exist_ok=True)
    proc_path.mkdir(parents=True, exist_ok=True)

    focus_csv = raw_path / "focus_billing_2026.csv"
    orders_csv = raw_path / "orders.csv"

    focus_raw, orders_raw = generate_finops_data(seed=seed)
    focus_raw.to_csv(focus_csv, index=False)
    orders_raw.to_csv(orders_csv, index=False)

    focus_clean, orders_clean, validation_df = run_etl(focus_csv, orders_csv, proc_path)
    failed_checks = validation_df[validation_df["status"] != "PASS"]
    if not failed_checks.empty:
        raise RuntimeError(
            f"FOCUS validation failed for {len(failed_checks)} check(s): "
            f"{failed_checks['check_name'].tolist()}"
        )

    tag_stats = compute_tag_coverage(focus_clean)
    kpis = compute_executive_kpis(focus_clean, orders_clean)
    _, comm_summary = compute_commitment_waste(focus_clean)
    _, anomalies_df = detect_spend_anomalies(focus_clean)
    eval_df, _, future_df = forecast_daily_spend(
        focus_clean, test_days=test_days, horizon_days=horizon_days
    )
    recs = generate_recommendations(focus_clean, orders_clean)

    best_model = eval_df.iloc[0].to_dict()
    return {
        "focus_rows": len(focus_clean),
        "orders_rows": len(orders_clean),
        "validation_passed": int((validation_df["status"] == "PASS").sum()),
        "validation_total": len(validation_df),
        "tag_coverage_pct": tag_stats["tag_coverage_pct"],
        "kpis": kpis,
        "commitment_summary": comm_summary,
        "anomaly_count": len(anomalies_df),
        "best_forecast_model": best_model,
        "projected_horizon_spend": round(float(future_df["forecast_spend"].sum()), 2),
        "recommendations_count": len(recs),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run full FinOpsFlow analytical pipeline.")
    parser.add_argument("--raw-dir", default="data/raw", help="Directory for raw CSV outputs.")
    parser.add_argument("--processed-dir", default="data/processed", help="Directory for Parquet outputs.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for synthetic generator.")
    parser.add_argument("--test-days", type=int, default=60, help="Holdout window length in days.")
    parser.add_argument("--horizon-days", type=int, default=30, help="Forward forecast horizon in days.")
    args = parser.parse_args()

    summary = execute_full_pipeline(
        raw_dir=args.raw_dir,
        processed_dir=args.processed_dir,
        seed=args.seed,
        test_days=args.test_days,
        horizon_days=args.horizon_days,
    )

    kpis = summary["kpis"]
    comm = summary["commitment_summary"]
    best = summary["best_forecast_model"]

    print(
        f"Pipeline Complete: {summary['focus_rows']:,} FOCUS rows, "
        f"{summary['orders_rows']:,} order rows | "
        f"Checks {summary['validation_passed']}/{summary['validation_total']} PASSED | "
        f"Tag Coverage {summary['tag_coverage_pct']:.2f}%"
    )
    print(
        f"Unit Economics: Billed=${kpis['total_billed_cost']:,.2f}, "
        f"Effective=${kpis['total_effective_cost']:,.2f}, "
        f"Usage Cost/1K Orders=${kpis['cost_per_1k_orders_usage']:.2f}"
    )
    print(
        f"Waste & Anomalies: Post-Downsize AWS Util={comm['aws_post_downsize_utilization_pct']:.2f}% "
        f"(${comm['avg_daily_waste_usd']:.2f}/day waste) | "
        f"Anomalies (Z>=3.0)={summary['anomaly_count']}"
    )
    print(
        f"Best Forecast ({best['model']}): Accuracy={best['forecast_accuracy_pct']:.2f}%, "
        f"RMSE=${best['rmse']:.2f}, Next {args.horizon_days}d=${summary['projected_horizon_spend']:,.2f}"
    )


if __name__ == "__main__":
    main()
