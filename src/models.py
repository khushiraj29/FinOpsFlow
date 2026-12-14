"""Spend anomaly detection and rolling-baseline forecasting."""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd


def _require_columns(frame: pd.DataFrame, columns: Iterable[str]) -> None:
    missing = sorted(set(columns) - set(frame.columns))
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")


def _daily_spend(
    focus: pd.DataFrame,
    *,
    group_column: str | None = None,
) -> pd.DataFrame:
    columns = {"ChargePeriodStart", "ChargeCategory", "EffectiveCost"}
    if group_column is not None:
        columns.add(group_column)
    _require_columns(focus, columns)

    selected = list(columns)
    charges = focus[selected].copy()
    charges["Date"] = pd.to_datetime(
        charges["ChargePeriodStart"], utc=True, errors="coerce"
    ).dt.normalize()
    charges["EffectiveCost"] = pd.to_numeric(
        charges["EffectiveCost"], errors="coerce"
    )
    charges = charges.loc[
        charges["Date"].notna()
        & charges["ChargeCategory"].eq("Usage")
        & charges["EffectiveCost"].notna()
    ]
    group_keys = ["Date"] if group_column is None else [group_column, "Date"]
    return (
        charges.groupby(group_keys, dropna=False, as_index=False)["EffectiveCost"]
        .sum()
        .rename(columns={"EffectiveCost": "UsageEffectiveCost"})
    )


def detect_cost_anomalies(
    focus: pd.DataFrame,
    *,
    window: int = 7,
    threshold: float = 3.0,
) -> pd.DataFrame:
    """Find positive Usage cost spikes against the preceding rolling window per subaccount."""
    if window < 2:
        raise ValueError("window must be at least 2.")
    if threshold <= 0:
        raise ValueError("threshold must be greater than zero.")

    daily = _daily_spend(focus, group_column="SubAccountId")
    if daily.empty:
        return pd.DataFrame(
            columns=[
                "SubAccountId",
                "Date",
                "UsageEffectiveCost",
                "BaselineMean",
                "BaselineStd",
                "ZScore",
            ]
        )

    results: list[pd.DataFrame] = []
    for sub_account, account in daily.groupby("SubAccountId", dropna=False):
        account = account.set_index("Date").sort_index()
        calendar = pd.date_range(account.index.min(), account.index.max(), freq="D", tz="UTC")
        spend = account["UsageEffectiveCost"].reindex(calendar, fill_value=0.0)
        baseline_mean = spend.shift(1).rolling(window=window, min_periods=window).mean()
        baseline_std = spend.shift(1).rolling(window=window, min_periods=window).std(ddof=0)
        delta = spend - baseline_mean
        z_score = delta.div(baseline_std.where(baseline_std > 0))
        z_score = z_score.mask((baseline_std == 0) & (delta > 0), np.inf)
        z_score = z_score.mask((baseline_std == 0) & (delta <= 0), 0.0)
        account_results = pd.DataFrame(
            {
                "SubAccountId": sub_account,
                "Date": calendar,
                "UsageEffectiveCost": spend.to_numpy(),
                "BaselineMean": baseline_mean.to_numpy(),
                "BaselineStd": baseline_std.to_numpy(),
                "ZScore": z_score.to_numpy(),
            }
        )
        results.append(account_results.loc[account_results["ZScore"] >= threshold])

    if not results:
        return pd.DataFrame(
            columns=[
                "SubAccountId",
                "Date",
                "UsageEffectiveCost",
                "BaselineMean",
                "BaselineStd",
                "ZScore",
            ]
        )
    return (
        pd.concat(results, ignore_index=True)
        .sort_values(["Date", "SubAccountId"], ignore_index=True)
    )


def _forecast_metrics(actual: pd.Series, predicted: pd.Series) -> dict[str, float]:
    actual_values = actual.to_numpy(dtype=float)
    predicted_values = predicted.to_numpy(dtype=float)
    errors = predicted_values - actual_values
    absolute_errors = np.abs(errors)
    actual_total = float(np.sum(actual_values))
    forecast_total = float(np.sum(predicted_values))
    nonzero_actual = actual_values != 0
    mape = (
        float(np.mean(absolute_errors[nonzero_actual] / np.abs(actual_values[nonzero_actual])) * 100)
        if nonzero_actual.any()
        else float("nan")
    )
    forecast_accuracy = (
        float(max(0.0, 1.0 - np.sum(absolute_errors) / actual_total))
        if actual_total > 0
        else float("nan")
    )
    forecast_variance = (
        float((forecast_total - actual_total) / forecast_total)
        if forecast_total != 0
        else float("nan")
    )
    return {
        "MAE": float(np.mean(absolute_errors)),
        "RMSE": float(np.sqrt(np.mean(np.square(errors)))),
        "MAPE": mape,
        "ForecastAccuracyRate": forecast_accuracy,
        "ForecastVariance": forecast_variance,
    }


def forecast_daily_spend(
    focus: pd.DataFrame,
    *,
    horizon: int = 30,
    holdout_days: int = 30,
    window: int = 7,
) -> tuple[pd.DataFrame, dict[str, float]]:
    """Forecast daily Usage EffectiveCost using a trailing-mean baseline.

    Holdout metrics use walk-forward one-day predictions: each prediction is
    based only on the preceding `window` observed days. The returned forecast
    covers the days immediately after the final observed billing date.
    """
    if horizon < 1:
        raise ValueError("horizon must be at least 1.")
    if holdout_days < 1:
        raise ValueError("holdout_days must be at least 1.")
    if window < 1:
        raise ValueError("window must be at least 1.")

    daily = _daily_spend(focus)
    if daily.empty:
        raise ValueError("Cannot forecast because no valid Usage spend dates were found.")

    daily = daily.set_index("Date")["UsageEffectiveCost"].sort_index()
    calendar = pd.date_range(daily.index.min(), daily.index.max(), freq="D", tz="UTC")
    daily = daily.reindex(calendar, fill_value=0.0)
    if len(daily) <= holdout_days + window:
        raise ValueError(
            f"Need more than {holdout_days + window} daily observations for the requested holdout and window."
        )

    holdout_actual = daily.iloc[-holdout_days:]
    holdout_predictions = pd.Series(
        [
            daily.iloc[index - window : index].mean()
            for index in range(len(daily) - holdout_days, len(daily))
        ],
        index=holdout_actual.index,
        name="ForecastedSpend",
    )
    metrics = _forecast_metrics(holdout_actual, holdout_predictions)

    next_dates = pd.date_range(
        daily.index[-1] + pd.Timedelta(days=1), periods=horizon, freq="D", tz="UTC"
    )
    future_value = float(daily.iloc[-window:].mean())
    forecast = pd.DataFrame(
        {
            "Date": next_dates,
            "ForecastedSpend": np.full(horizon, future_value),
        }
    )
    return forecast, metrics
