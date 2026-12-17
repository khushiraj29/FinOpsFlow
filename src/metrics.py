"""
metrics.py — FinOps & Unit Economics Calculation Engine

Computes:
- Executive KPIs (BilledCost vs. EffectiveCost, Cost per 1,000 Orders)
- Daily & Monthly Unit Economics trends
- Resource Efficiency Metrics (Cost per GB Stored, Cost per 1M Tokens)
- Commitment Reconciliation & Idle Waste (Used vs. Unused)
- Multi-Cloud Spend Breakdown & Team Tag Allocation

Usage:
    python src/metrics.py --processed-dir data/processed
"""

import argparse
from pathlib import Path
from typing import Any
import numpy as np
import pandas as pd


def load_processed_data(processed_dir: Path | str = "data/processed") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load cleaned FOCUS billing and orders Parquet datasets."""
    pdir = Path(processed_dir)
    focus_df = pd.read_parquet(pdir / "focus_cleaned.parquet")
    orders_df = pd.read_parquet(pdir / "orders_cleaned.parquet")
    focus_df["ChargeDate"] = pd.to_datetime(focus_df["ChargeDate"])
    orders_df["order_date"] = pd.to_datetime(orders_df["order_date"])
    return focus_df, orders_df


def compute_executive_kpis(focus_df: pd.DataFrame, orders_df: pd.DataFrame) -> dict[str, Any]:
    """Compute top-level FinOps and unit economics KPIs."""
    total_billed = float(focus_df["BilledCost"].sum())
    total_effective = float(focus_df["EffectiveCost"].sum())

    usage_df = focus_df[focus_df["ChargeCategory"] == "Usage"]
    usage_effective = float(usage_df["EffectiveCost"].sum())
    tagged_usage_effective = float(usage_df.loc[usage_df["is_tagged"], "EffectiveCost"].sum())
    tag_coverage_pct = (tagged_usage_effective / usage_effective * 100.0) if usage_effective > 0 else 0.0

    total_orders = int(orders_df["orders"].sum())
    cost_per_1k_all = (total_effective * 1000.0 / total_orders) if total_orders > 0 else 0.0
    cost_per_1k_usage = (usage_effective * 1000.0 / total_orders) if total_orders > 0 else 0.0

    return {
        "total_billed_cost": round(total_billed, 2),
        "total_effective_cost": round(total_effective, 2),
        "usage_effective_cost": round(usage_effective, 2),
        "billed_vs_effective_delta": round(total_billed - total_effective, 2),
        "total_orders": total_orders,
        "cost_per_1k_orders_all": round(cost_per_1k_all, 4),
        "cost_per_1k_orders_usage": round(cost_per_1k_usage, 4),
        "tagged_usage_effective_cost": round(tagged_usage_effective, 2),
        "untagged_usage_effective_cost": round(usage_effective - tagged_usage_effective, 2),
        "tag_coverage_pct": round(tag_coverage_pct, 2),
    }


def compute_daily_unit_economics(focus_df: pd.DataFrame, orders_df: pd.DataFrame) -> pd.DataFrame:
    """Compute daily BilledCost, EffectiveCost, Usage EffectiveCost, Orders, and Cost per 1,000 Orders."""
    all_daily = (
        focus_df.groupby("ChargeDate", as_index=False)
        .agg(
            billed_cost=("BilledCost", "sum"),
            effective_cost=("EffectiveCost", "sum"),
        )
    )
    usage_daily = (
        focus_df[focus_df["ChargeCategory"] == "Usage"]
        .groupby("ChargeDate", as_index=False)
        .agg(usage_effective_cost=("EffectiveCost", "sum"))
    )

    merged = (
        all_daily.merge(usage_daily, on="ChargeDate", how="left")
        .merge(orders_df, left_on="ChargeDate", right_on="order_date", how="left")
        .sort_values("ChargeDate")
        .reset_index(drop=True)
    )
    merged["usage_effective_cost"] = merged["usage_effective_cost"].fillna(0.0)
    merged["orders"] = merged["orders"].astype(float)
    merged["cost_per_1k_orders"] = np.where(
        merged["orders"] > 0, merged["effective_cost"] * 1000.0 / merged["orders"], np.nan
    )
    merged["usage_cost_per_1k_orders"] = np.where(
        merged["orders"] > 0, merged["usage_effective_cost"] * 1000.0 / merged["orders"], np.nan
    )
    merged["ChargeMonth"] = merged["ChargeDate"].dt.to_period("M").astype(str)
    return merged


def compute_monthly_unit_economics(focus_df: pd.DataFrame, orders_df: pd.DataFrame) -> pd.DataFrame:
    """Compute monthly BilledCost, EffectiveCost, Usage EffectiveCost, Orders, and Cost per 1,000 Orders."""
    daily = compute_daily_unit_economics(focus_df, orders_df)
    monthly = (
        daily.groupby("ChargeMonth", as_index=False)
        .agg(
            billed_cost=("billed_cost", "sum"),
            effective_cost=("effective_cost", "sum"),
            usage_effective_cost=("usage_effective_cost", "sum"),
            orders=("orders", "sum"),
        )
        .sort_values("ChargeMonth")
        .reset_index(drop=True)
    )
    monthly["cost_per_1k_orders"] = monthly["effective_cost"] * 1000.0 / monthly["orders"]
    monthly["usage_cost_per_1k_orders"] = monthly["usage_effective_cost"] * 1000.0 / monthly["orders"]
    return monthly


def compute_resource_efficiency(focus_df: pd.DataFrame) -> dict[str, Any]:
    """Compute technical efficiency KPIs: Cost per GB Stored and Cost per 1M AI Tokens."""
    usage = focus_df[focus_df["ChargeCategory"] == "Usage"]

    storage = usage[(usage["ServiceCategory"] == "Storage") & (usage["ConsumedUnit"] == "GB")]
    storage_cost = float(storage["EffectiveCost"].sum())
    storage_gb = float(storage["ConsumedQuantity"].sum())
    cost_per_gb = (storage_cost / storage_gb) if storage_gb > 0 else 0.0

    ai_tokens = usage[usage["ConsumedUnit"] == "Tokens"]
    ai_cost = float(ai_tokens["EffectiveCost"].sum())
    total_tokens = float(ai_tokens["ConsumedQuantity"].sum())
    cost_per_1m_tokens = (ai_cost * 1_000_000.0 / total_tokens) if total_tokens > 0 else 0.0

    daily_storage = (
        storage.groupby("ChargeDate", as_index=False)
        .agg(storage_cost=("EffectiveCost", "sum"), storage_gb=("ConsumedQuantity", "sum"))
        .sort_values("ChargeDate")
    )
    daily_storage["cost_per_gb"] = np.where(
        daily_storage["storage_gb"] > 0, daily_storage["storage_cost"] / daily_storage["storage_gb"], np.nan
    )

    return {
        "storage_effective_cost": round(storage_cost, 2),
        "storage_gb_days": round(storage_gb, 2),
        "cost_per_gb_stored": round(cost_per_gb, 5),
        "ai_effective_cost": round(ai_cost, 2),
        "ai_total_tokens": int(total_tokens),
        "cost_per_1m_tokens": round(cost_per_1m_tokens, 4),
        "daily_storage_df": daily_storage,
    }


def compute_commitment_waste(focus_df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Reconcile Used vs. Unused commitment utilization and quantify daily/total waste."""
    comm = focus_df[
        (focus_df["ChargeCategory"] == "Usage") & focus_df["CommitmentDiscountId"].notna()
    ].copy()

    daily = (
        comm.pivot_table(
            index=["ChargeDate", "ProviderName", "CommitmentDiscountId"],
            columns="CommitmentDiscountStatus",
            values="EffectiveCost",
            aggfunc="sum",
            fill_value=0.0,
        )
        .reset_index()
        .sort_values(["ChargeDate", "ProviderName"])
    )
    if "Used" not in daily.columns:
        daily["Used"] = 0.0
    if "Unused" not in daily.columns:
        daily["Unused"] = 0.0

    daily["TotalCommitmentCost"] = daily["Used"] + daily["Unused"]
    daily["UtilizationPct"] = np.where(
        daily["TotalCommitmentCost"] > 0, daily["Used"] / daily["TotalCommitmentCost"] * 100.0, 0.0
    )

    used_total = float(daily["Used"].sum())
    unused_total = float(daily["Unused"].sum())
    total_comm = used_total + unused_total
    overall_util = (used_total / total_comm * 100.0) if total_comm > 0 else 0.0

    unused_days = daily[daily["Unused"] > 0]
    avg_daily_waste_when_unused = float(unused_days["Unused"].mean()) if len(unused_days) > 0 else 0.0
    waste_start_date = (
        unused_days["ChargeDate"].min().strftime("%Y-%m-%d") if len(unused_days) > 0 else None
    )

    # AWS Savings Plan specific breakdown
    aws_sp = daily[daily["ProviderName"] == "AWS"]
    aws_unused_days = aws_sp[aws_sp["Unused"] > 0]
    aws_post_util = (
        float(aws_unused_days["Used"].sum() / aws_unused_days["TotalCommitmentCost"].sum() * 100.0)
        if len(aws_unused_days) > 0 and aws_unused_days["TotalCommitmentCost"].sum() > 0
        else 100.0
    )

    summary = {
        "used_effective_cost": round(used_total, 2),
        "unused_effective_cost": round(unused_total, 2),
        "total_commitment_effective_cost": round(total_comm, 2),
        "overall_utilization_pct": round(overall_util, 2),
        "unused_days_count": int(len(unused_days)),
        "waste_start_date": waste_start_date,
        "avg_daily_waste_usd": round(avg_daily_waste_when_unused, 2),
        "annualized_waste_run_rate_usd": round(avg_daily_waste_when_unused * 365.0, 2),
        "aws_post_downsize_utilization_pct": round(aws_post_util, 2),
    }
    return daily, summary


def compute_spend_breakdown(focus_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Group Usage spend by ProviderName, ServiceCategory, and ServiceName."""
    usage = focus_df[focus_df["ChargeCategory"] == "Usage"].copy()
    total_usage = float(usage["EffectiveCost"].sum())

    by_provider = (
        usage.groupby("ProviderName", as_index=False)
        .agg(
            effective_cost=("EffectiveCost", "sum"),
            billed_cost=("BilledCost", "sum"),
            list_cost=("ListCost", "sum"),
            row_count=("EffectiveCost", "count"),
        )
        .sort_values("effective_cost", ascending=False)
        .reset_index(drop=True)
    )
    by_provider["share_pct"] = by_provider["effective_cost"] / total_usage * 100.0

    by_category = (
        usage.groupby(["ProviderName", "ServiceCategory"], as_index=False)
        .agg(effective_cost=("EffectiveCost", "sum"))
        .sort_values("effective_cost", ascending=False)
        .reset_index(drop=True)
    )
    by_category["share_pct"] = by_category["effective_cost"] / total_usage * 100.0

    by_service = (
        usage.groupby(["ProviderName", "ServiceCategory", "ServiceName"], as_index=False)
        .agg(effective_cost=("EffectiveCost", "sum"), billed_cost=("BilledCost", "sum"))
        .sort_values("effective_cost", ascending=False)
        .reset_index(drop=True)
    )
    by_service["share_pct"] = by_service["effective_cost"] / total_usage * 100.0

    return by_provider, by_category, by_service


def compute_team_allocation(focus_df: pd.DataFrame) -> pd.DataFrame:
    """Allocate Usage EffectiveCost by parsed tag_team (falling back to 'Untagged')."""
    usage = focus_df[focus_df["ChargeCategory"] == "Usage"].copy()
    usage["team_label"] = usage["tag_team"].fillna("Untagged").astype(str)
    total_usage = float(usage["EffectiveCost"].sum())

    by_team = (
        usage.groupby("team_label", as_index=False)
        .agg(
            effective_cost=("EffectiveCost", "sum"),
            billed_cost=("BilledCost", "sum"),
            resource_rows=("EffectiveCost", "count"),
        )
        .sort_values("effective_cost", ascending=False)
        .reset_index(drop=True)
    )
    by_team["share_pct"] = by_team["effective_cost"] / total_usage * 100.0
    return by_team


def main() -> None:
    parser = argparse.ArgumentParser(description="Compute FinOpsFlow unit economics & commitment metrics.")
    parser.add_argument("--processed-dir", default="data/processed")
    args = parser.parse_args()

    focus_df, orders_df = load_processed_data(args.processed_dir)
    kpis = compute_executive_kpis(focus_df, orders_df)
    _, comm_summary = compute_commitment_waste(focus_df)
    eff_stats = compute_resource_efficiency(focus_df)
    by_provider, _, _ = compute_spend_breakdown(focus_df)
    by_team = compute_team_allocation(focus_df)

    print("=== Executive KPIs ===")
    for k, v in kpis.items():
        print(f"  {k}: {v}")
    print("\n=== Commitment Reconciliation ===")
    for k, v in comm_summary.items():
        print(f"  {k}: {v}")
    print("\n=== Resource Efficiency ===")
    print(f"  cost_per_gb_stored: ${eff_stats['cost_per_gb_stored']:.5f}/GB-day")
    print(f"  cost_per_1m_tokens: ${eff_stats['cost_per_1m_tokens']:.4f}/1M tokens")
    print("\n=== Multi-Cloud Usage Spend ===")
    print(by_provider[["ProviderName", "effective_cost", "share_pct"]].to_string(index=False))
    print("\n=== Team Allocation ===")
    print(by_team[["team_label", "effective_cost", "share_pct"]].to_string(index=False))


if __name__ == "__main__":
    main()
