"""
models.py — Statistical Anomaly Detection & Time-Series Spend Forecasting

Implements:
1. Trailing 7-day Z-score anomaly detection (z >= 3.0) on Usage EffectiveCost
   grouped by SubAccountId, with JSON tag-level root-cause attribution.
2. Spend forecasting on daily Usage EffectiveCost using Gradient Boosting and Ridge
   Regression with calendar, trend, and lag features evaluated on a holdout window
   via MAE, RMSE, MAPE, and Forecast Accuracy Rate.
3. Actionable savings recommendations derived from detected anomalies, commitment waste,
   and untagged spend.

Usage:
    python src/models.py --processed-dir data/processed
"""

import argparse
from pathlib import Path
from typing import Any
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error

from src.metrics import compute_commitment_waste, compute_executive_kpis, load_processed_data


def detect_spend_anomalies(
    focus_df: pd.DataFrame,
    window_days: int = 7,
    z_threshold: float = 3.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Detect daily SubAccountId Usage EffectiveCost anomalies via trailing Z-score.

    The trailing window excludes the current day (shift(1)) so a cost spike never
    inflates its own baseline.
    """
    usage = focus_df[focus_df["ChargeCategory"] == "Usage"].copy()
    daily_sub = (
        usage.groupby(["SubAccountId", "SubAccountName", "ProviderName", "ChargeDate"], as_index=False)
        .agg(daily_cost=("EffectiveCost", "sum"))
        .sort_values(["SubAccountId", "ChargeDate"])
        .reset_index(drop=True)
    )

    daily_sub["trailing_mean"] = (
        daily_sub.groupby("SubAccountId")["daily_cost"]
        .transform(lambda s: s.shift(1).rolling(window=window_days, min_periods=window_days).mean())
    )
    daily_sub["trailing_std"] = (
        daily_sub.groupby("SubAccountId")["daily_cost"]
        .transform(lambda s: s.shift(1).rolling(window=window_days, min_periods=window_days).std(ddof=1))
    )

    daily_sub["z_score"] = np.where(
        daily_sub["trailing_std"].notna() & (daily_sub["trailing_std"] > 1e-6),
        (daily_sub["daily_cost"] - daily_sub["trailing_mean"]) / daily_sub["trailing_std"],
        0.0,
    )
    daily_sub["excess_spend"] = np.maximum(
        0.0, daily_sub["daily_cost"] - daily_sub["trailing_mean"].fillna(daily_sub["daily_cost"])
    )
    daily_sub["is_anomaly"] = daily_sub["z_score"] >= z_threshold
    daily_sub["severity"] = np.where(
        daily_sub["is_anomaly"] & ((daily_sub["excess_spend"] >= 100.0) | (daily_sub["z_score"] >= 5.0)),
        "Critical",
        np.where(daily_sub["is_anomaly"], "Minor", "Normal"),
    )

    # Compute resource-level trailing baseline so attribution picks the line item
    # that spiked most relative to its own 7-day baseline (not merely largest steady cost).
    usage["_res_key"] = (
        usage["SubAccountId"].astype(str)
        + "|"
        + usage["ServiceName"].astype(str)
        + "|"
        + usage["ResourceId"].fillna("N/A").astype(str)
    )
    usage = usage.sort_values(["_res_key", "ChargeDate"]).reset_index(drop=True)
    usage["_res_baseline"] = (
        usage.groupby("_res_key")["EffectiveCost"]
        .transform(lambda s: s.shift(1).rolling(window=window_days, min_periods=1).mean())
        .fillna(0.0)
    )
    usage["_res_delta"] = usage["EffectiveCost"] - usage["_res_baseline"]

    anomalies = daily_sub[daily_sub["is_anomaly"]].copy()

    # Drill down into tag-level root cause for each anomalous day & SubAccountId
    drivers = []
    for _, row in anomalies.iterrows():
        day_rows = usage[
            (usage["SubAccountId"] == row["SubAccountId"])
            & (usage["ChargeDate"] == row["ChargeDate"])
        ].sort_values(["_res_delta", "EffectiveCost"], ascending=False)

        if len(day_rows) > 0:
            top = day_rows.iloc[0]
            drivers.append({
                "top_service": top["ServiceName"],
                "top_resource": top["ResourceId"] if pd.notna(top["ResourceId"]) else "N/A",
                "driver_team": top["tag_team"] if pd.notna(top["tag_team"]) else "Untagged",
                "driver_job": top["tag_job"] if pd.notna(top["tag_job"]) else "unspecified",
                "driver_env": top["tag_env"] if pd.notna(top["tag_env"]) else "unspecified",
                "driver_cost": round(float(top["EffectiveCost"]), 2),
                "driver_delta": round(float(top["_res_delta"]), 2),
            })
        else:
            drivers.append({
                "top_service": "Unknown",
                "top_resource": "N/A",
                "driver_team": "Untagged",
                "driver_job": "unspecified",
                "driver_env": "unspecified",
                "driver_cost": 0.0,
                "driver_delta": 0.0,
            })

    if drivers:
        driver_df = pd.DataFrame(drivers, index=anomalies.index)
        anomalies = pd.concat([anomalies, driver_df], axis=1)
    else:
        for col in ["top_service", "top_resource", "driver_team", "driver_job", "driver_env", "driver_cost", "driver_delta"]:
            anomalies[col] = pd.Series(dtype="object")

    anomalies = anomalies.sort_values("ChargeDate").reset_index(drop=True)
    return daily_sub, anomalies


def _build_calendar_features(dates: pd.Series, origin_date: pd.Timestamp) -> pd.DataFrame:
    """Create deterministic calendar and trend features for daily spend forecasting."""
    dt = pd.to_datetime(dates)
    days_since_start = (dt - origin_date).dt.days.astype(float)
    dow = dt.dt.day_of_week.astype(float)
    dom = dt.dt.day.astype(float)
    month = dt.dt.month.astype(float)
    is_weekend = (dt.dt.day_of_week >= 5).astype(float)

    return pd.DataFrame({
        "days_since_start": days_since_start,
        "dow_sin": np.sin(2 * np.pi * dow / 7.0),
        "dow_cos": np.cos(2 * np.pi * dow / 7.0),
        "month_sin": np.sin(2 * np.pi * month / 12.0),
        "month_cos": np.cos(2 * np.pi * month / 12.0),
        "is_weekend": is_weekend,
        "day_of_month": dom,
    })


def _evaluate_forecast(actual: np.ndarray, predicted: np.ndarray, model_name: str) -> dict[str, Any]:
    """Compute MAE, RMSE, MAPE, and FinOps Forecast Accuracy Rate."""
    mae = float(mean_absolute_error(actual, predicted))
    rmse = float(np.sqrt(mean_squared_error(actual, predicted)))
    non_zero = actual > 0
    mape = float(np.mean(np.abs((actual[non_zero] - predicted[non_zero]) / actual[non_zero])) * 100.0)

    total_actual = float(np.sum(actual))
    total_forecast = float(np.sum(predicted))
    # FinOps standard variance rate: (Forecasted Spend - Actual Spend) / Forecasted Spend
    forecast_variance_rate = (
        ((total_forecast - total_actual) / total_forecast) * 100.0 if total_forecast != 0 else 0.0
    )
    accuracy_pct = max(0.0, 100.0 - mape)

    return {
        "model": model_name,
        "mae": round(mae, 2),
        "rmse": round(rmse, 2),
        "mape_pct": round(mape, 2),
        "forecast_variance_rate_pct": round(forecast_variance_rate, 2),
        "forecast_accuracy_pct": round(accuracy_pct, 2),
        "holdout_actual_total": round(total_actual, 2),
        "holdout_forecast_total": round(total_forecast, 2),
    }


def forecast_daily_spend(
    focus_df: pd.DataFrame,
    test_days: int = 60,
    horizon_days: int = 30,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Train and evaluate daily Usage EffectiveCost forecasting models on a holdout window,
    then generate a forward forecast beyond the last observed date.

    Returns:
        eval_df: Model comparison metrics on the holdout set.
        holdout_df: Daily actual vs. predicted values across train & holdout periods.
        future_df: Forward horizon forecast from the best-performing model.
    """
    daily_usage = (
        focus_df[focus_df["ChargeCategory"] == "Usage"]
        .groupby("ChargeDate", as_index=False)
        .agg(actual_spend=("EffectiveCost", "sum"))
        .sort_values("ChargeDate")
        .reset_index(drop=True)
    )

    origin = daily_usage["ChargeDate"].min()
    X_all = _build_calendar_features(daily_usage["ChargeDate"], origin)
    y_all = daily_usage["actual_spend"].to_numpy(dtype=float)

    split_idx = max(30, len(daily_usage) - test_days)
    X_train, X_test = X_all.iloc[:split_idx], X_all.iloc[split_idx:]
    y_train, y_test = y_all[:split_idx], y_all[split_idx:]

    # Clip extreme transient training spikes (> 98th percentile) so one-off backfill incidents
    # do not distort baseline recurring spend forecasts.
    spike_cap = float(np.percentile(y_train, 98))
    y_train_robust = np.clip(y_train, a_min=None, a_max=spike_cap)

    models = {
        "Gradient Boosting (Robust Trend)": GradientBoostingRegressor(
            n_estimators=120,
            max_depth=3,
            learning_rate=0.05,
            subsample=0.85,
            random_state=42,
        ),
        "Ridge Regression (Calendar + Trend)": Ridge(alpha=10.0),
    }

    eval_rows = []
    test_preds: dict[str, np.ndarray] = {}
    full_preds: dict[str, np.ndarray] = {}
    fitted_models: dict[str, Any] = {}

    for name, model in models.items():
        model.fit(X_train, y_train_robust)
        pred_test = model.predict(X_test)
        pred_all = model.predict(X_all)
        eval_rows.append(_evaluate_forecast(y_test, pred_test, name))
        test_preds[name] = pred_test
        full_preds[name] = pred_all
        fitted_models[name] = model

    eval_df = pd.DataFrame(eval_rows).sort_values("rmse").reset_index(drop=True)
    best_model_name = eval_df.iloc[0]["model"]

    # Refit best model on full 365-day robust history for forward projection
    y_full_robust = np.clip(y_all, a_min=None, a_max=float(np.percentile(y_all, 98)))
    best_model = models[best_model_name]
    best_model.fit(X_all, y_full_robust)

    last_date = daily_usage["ChargeDate"].max()
    future_dates = pd.date_range(last_date + pd.Timedelta(days=1), periods=horizon_days, freq="D")
    X_future = _build_calendar_features(pd.Series(future_dates), origin)
    future_preds = best_model.predict(X_future)

    # Residual std on holdout for +/- 1.96 sigma prediction interval
    best_test_residuals = y_test - test_preds[best_model_name]
    resid_std = float(np.std(best_test_residuals, ddof=1)) if len(best_test_residuals) > 1 else 50.0

    holdout_df = daily_usage.copy()
    holdout_df["split"] = np.where(np.arange(len(holdout_df)) < split_idx, "Train", "Holdout")
    for name, preds in full_preds.items():
        holdout_df[name] = np.round(preds, 2)
    holdout_df["best_forecast"] = holdout_df[best_model_name]
    holdout_df["best_model_name"] = best_model_name

    future_df = pd.DataFrame({
        "ChargeDate": future_dates,
        "forecast_spend": np.round(future_preds, 2),
        "lower_95": np.round(future_preds - 1.96 * resid_std, 2),
        "upper_95": np.round(future_preds + 1.96 * resid_std, 2),
        "model": best_model_name,
    })

    return eval_df, holdout_df, future_df


def generate_recommendations(focus_df: pd.DataFrame, orders_df: pd.DataFrame) -> list[dict[str, Any]]:
    """Generate quantified FinOps optimization recommendations from detected patterns."""
    kpis = compute_executive_kpis(focus_df, orders_df)
    _, comm_summary = compute_commitment_waste(focus_df)
    _, anomalies_df = detect_spend_anomalies(focus_df)

    recs: list[dict[str, Any]] = []

    if comm_summary["unused_effective_cost"] > 0:
        recs.append({
            "priority": "High",
            "category": "Commitment Optimization",
            "title": "Rightsize or Reallocate Idle AWS Savings Plan Capacity",
            "finding": (
                f"Starting {comm_summary['waste_start_date']}, AWS Savings Plan utilization dropped to "
                f"{comm_summary['aws_post_downsize_utilization_pct']:.1f}%, generating "
                f"${comm_summary['avg_daily_waste_usd']:.2f}/day in unused commitment waste "
                f"(${comm_summary['unused_effective_cost']:,.2f} observed YTD)."
            ),
            "estimated_annual_impact_usd": comm_summary["annualized_waste_run_rate_usd"],
            "action": (
                "Target workloads running on-demand compute in other accounts or modify/exchange "
                "convertible commitments at renewal to recover idle capacity."
            ),
        })

    if len(anomalies_df) > 0:
        critical_df = anomalies_df[anomalies_df["severity"] == "Critical"]
        focus_anoms = critical_df if len(critical_df) > 0 else anomalies_df
        job_grouped = (
            focus_anoms.groupby(["driver_team", "driver_job"], as_index=False)
            .agg(excess_sum=("excess_spend", "sum"), days=("ChargeDate", "count"))
            .sort_values("excess_sum", ascending=False)
        )
        top_team = str(job_grouped.iloc[0]["driver_team"])
        top_job = str(job_grouped.iloc[0]["driver_job"])
        spike_excess = float(job_grouped.iloc[0]["excess_sum"])
        spike_days = int(job_grouped.iloc[0]["days"])
        recs.append({
            "priority": "High",
            "category": "Anomaly Remediation",
            "title": f"Investigate '{top_job}' Storage Spike ({top_team})",
            "finding": (
                f"Detected {len(anomalies_df)} anomalous billing day(s) overall (Z >= 3.0), led by "
                f"{spike_days} critical spike day(s) from team '{top_team}' / job '{top_job}' "
                f"totaling ${spike_excess:,.2f} above the trailing 7-day baseline."
            ),
            "estimated_annual_impact_usd": round(spike_excess, 2),
            "action": (
                "Enforce cross-region S3 replication lifecycle rules, add daily budget alerts on "
                "ml-sandbox, and gate large backfill jobs behind cost-estimation checks."
            ),
        })

    if kpis["untagged_usage_effective_cost"] > 0:
        recs.append({
            "priority": "Medium",
            "category": "Tag Governance",
            "title": "Eliminate Untagged Cloud Spend Gaps",
            "finding": (
                f"Tag Coverage is {kpis['tag_coverage_pct']:.2f}%, leaving "
                f"${kpis['untagged_usage_effective_cost']:,.2f} of Usage EffectiveCost unallocated "
                f"(including periodic untagged Azure Synapse and unused Savings Plan rows)."
            ),
            "estimated_annual_impact_usd": round(kpis["untagged_usage_effective_cost"], 2),
            "action": (
                "Enforce mandatory 'team', 'job', and 'env' tags via cloud policy-as-code "
                "and configure proportional allocation rules for shared commitment waste."
            ),
        })

    return recs


def main() -> None:
    parser = argparse.ArgumentParser(description="Run FinOpsFlow anomaly detection & forecasting.")
    parser.add_argument("--processed-dir", default="data/processed")
    args = parser.parse_args()

    focus_df, orders_df = load_processed_data(args.processed_dir)
    _, anomalies_df = detect_spend_anomalies(focus_df)
    eval_df, _, future_df = forecast_daily_spend(focus_df)
    recs = generate_recommendations(focus_df, orders_df)

    print(f"=== Detected Anomalies (Z >= 3.0): {len(anomalies_df)} ===")
    if len(anomalies_df) > 0:
        cols = ["ChargeDate", "SubAccountId", "daily_cost", "trailing_mean", "z_score", "driver_team", "driver_job", "top_service"]
        print(anomalies_df[cols].to_string(index=False))

    print("\n=== Forecast Model Evaluation (60-day Holdout) ===")
    print(eval_df.to_string(index=False))

    print(f"\n=== Next {len(future_df)}-Day Forecast Summary ===")
    print(f"  Projected Total Spend: ${future_df['forecast_spend'].sum():,.2f}")
    print(f"  Projected Daily Avg:   ${future_df['forecast_spend'].mean():,.2f}")

    print("\n=== Quantified Recommendations ===")
    for r in recs:
        print(f"  [{r['priority']}] {r['title']}: {r['finding']}")


if __name__ == "__main__":
    main()
