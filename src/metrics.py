"""FinOps unit economics and allocation metrics for cleaned FOCUS data."""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd


def _require_columns(frame: pd.DataFrame, columns: Iterable[str]) -> None:
    missing = sorted(set(columns) - set(frame.columns))
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")


def _numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").fillna(0)


def calculate_daily_unit_economics(
    focus: pd.DataFrame,
    orders: pd.DataFrame,
) -> pd.DataFrame:
    """Return daily total/usage spend and cost per 1,000 orders."""
    _require_columns(focus, {"ChargePeriodStart", "ChargeCategory", "EffectiveCost"})
    _require_columns(orders, {"Date", "Orders"})

    charges = focus[["ChargePeriodStart", "ChargeCategory", "EffectiveCost"]].copy().reset_index(drop=True)
    charges["Date"] = pd.to_datetime(charges.pop("ChargePeriodStart"), utc=True, errors="coerce").dt.normalize()
    charges["EffectiveCost"] = _numeric(charges["EffectiveCost"])
    charges = charges.loc[charges["Date"].notna()]
    daily_spend = charges.groupby("Date")["EffectiveCost"].sum().rename("EffectiveCost")
    usage_spend = (
        charges.loc[charges["ChargeCategory"].eq("Usage")]
        .groupby("Date")["EffectiveCost"]
        .sum()
        .rename("UsageEffectiveCost")
    )
    daily_spend = daily_spend.to_frame().join(usage_spend, how="left")

    daily_orders = orders[["Date", "Orders"]].copy()
    daily_orders["Date"] = pd.to_datetime(daily_orders["Date"], utc=True, errors="coerce").dt.normalize()
    daily_orders["Orders"] = pd.to_numeric(daily_orders["Orders"], errors="coerce")
    daily_orders = daily_orders.loc[daily_orders["Date"].notna()]
    daily_orders = daily_orders.groupby("Date", as_index=True)["Orders"].sum(min_count=1)

    result = daily_spend.join(daily_orders.rename("Orders"), how="outer").sort_index()
    result["EffectiveCost"] = result["EffectiveCost"].fillna(0)
    result["UsageEffectiveCost"] = result["UsageEffectiveCost"].fillna(0)
    denominator = result["Orders"].where(result["Orders"] > 0)
    result["CostPer1000Orders"] = result["EffectiveCost"] * 1000 / denominator
    result["UsageCostPer1000Orders"] = result["UsageEffectiveCost"] * 1000 / denominator
    return result.reset_index()


def calculate_cost_per_resource_unit(
    focus: pd.DataFrame,
    service_category: str,
    unit: str,
    *,
    quantity_scale: float = 1.0,
) -> float:
    """Return usage effective cost per requested unit, or NaN with no quantity."""
    _require_columns(
        focus,
        {"ChargeCategory", "ServiceCategory", "Unit", "EffectiveCost", "ConsumedQuantity"},
    )
    if quantity_scale <= 0:
        raise ValueError("quantity_scale must be greater than zero.")

    usage = focus.loc[
        focus["ChargeCategory"].eq("Usage")
        & focus["ServiceCategory"].eq(service_category)
        & focus["Unit"].eq(unit)
    ]
    cost = _numeric(usage["EffectiveCost"]).sum()
    quantity = _numeric(usage["ConsumedQuantity"]).sum()
    if quantity <= 0:
        return float("nan")
    return float(cost * quantity_scale / quantity)


def calculate_commitment_utilization(focus: pd.DataFrame) -> pd.DataFrame:
    """Summarize used/unused amortized cost and utilization per commitment."""
    _require_columns(
        focus,
        {"CommitmentDiscountId", "CommitmentDiscountStatus", "EffectiveCost"},
    )
    rows = focus.loc[
        focus["CommitmentDiscountId"].notna()
        & focus["CommitmentDiscountStatus"].isin({"Used", "Unused"}),
        ["CommitmentDiscountId", "CommitmentDiscountStatus", "EffectiveCost"],
    ].copy()
    rows["EffectiveCost"] = _numeric(rows["EffectiveCost"])
    costs = rows.pivot_table(
        index="CommitmentDiscountId",
        columns="CommitmentDiscountStatus",
        values="EffectiveCost",
        aggfunc="sum",
        fill_value=0,
    )
    for status in ("Used", "Unused"):
        if status not in costs:
            costs[status] = 0.0
    costs = costs[["Used", "Unused"]].rename(
        columns={"Used": "UsedEffectiveCost", "Unused": "UnusedEffectiveCost"}
    )
    total = costs["UsedEffectiveCost"] + costs["UnusedEffectiveCost"]
    costs["UtilizationPercent"] = (
        costs["UsedEffectiveCost"].div(total.where(total > 0)) * 100
    )
    costs["WastePercent"] = costs["UnusedEffectiveCost"].div(total.where(total > 0)) * 100
    return costs.reset_index()


def calculate_provider_allocation(focus: pd.DataFrame) -> pd.DataFrame:
    """Return effective spend and share by cloud provider."""
    _require_columns(focus, {"ServiceProviderName", "EffectiveCost"})
    allocation = (
        focus.assign(EffectiveCost=_numeric(focus["EffectiveCost"]))
        .groupby("ServiceProviderName", dropna=False, as_index=False)["EffectiveCost"]
        .sum()
        .sort_values("EffectiveCost", ascending=False, ignore_index=True)
    )
    total = allocation["EffectiveCost"].sum()
    allocation["SpendPercent"] = (
        allocation["EffectiveCost"].div(total) * 100 if total != 0 else np.nan
    )
    return allocation
