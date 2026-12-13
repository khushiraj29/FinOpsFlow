"""
etl.py — FOCUS Data Ingestion, Cleaning, Tag Extraction & Validation Pipeline

Usage:
    python src/etl.py --focus-csv data/raw/focus_billing_2026.csv \
                      --orders-csv data/raw/orders.csv \
                      --output-dir data/processed
"""

import argparse
import json
from pathlib import Path
from typing import Any
import numpy as np
import pandas as pd

REQUIRED_FOCUS_COLUMNS = [
    "ProviderName",
    "SubAccountId",
    "ChargePeriodStart",
    "ChargePeriodEnd",
    "ChargeCategory",
    "ServiceCategory",
    "ServiceName",
    "BilledCost",
    "EffectiveCost",
    "CommitmentDiscountId",
    "CommitmentDiscountStatus",
    "Tags",
]

STRING_COLUMNS = [
    "ProviderName",
    "ServiceProviderName",
    "BillingAccountId",
    "SubAccountId",
    "SubAccountName",
    "ChargeCategory",
    "ChargeClass",
    "ChargeFrequency",
    "ServiceCategory",
    "ServiceName",
    "ResourceId",
    "RegionId",
    "ConsumedUnit",
    "PricingUnit",
    "CommitmentDiscountId",
    "CommitmentDiscountStatus",
    "Tags",
]

NUMERIC_COLUMNS = [
    "BilledCost",
    "EffectiveCost",
    "ListCost",
    "ContractedCost",
    "ConsumedQuantity",
    "PricingQuantity",
    "x_Credits",
]

TIMESTAMP_COLUMNS = [
    "BillingPeriodStart",
    "BillingPeriodEnd",
    "ChargePeriodStart",
    "ChargePeriodEnd",
]


def _parse_tags_json(raw: Any) -> dict[str, str]:
    """Safely parse a FOCUS JSON Tags string into a flat dictionary."""
    if raw is None or raw is pd.NA or pd.isna(raw):
        return {}
    text = str(raw).strip()
    if not text or text == "<NA>":
        return {}
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return {str(k): str(v) for k, v in parsed.items() if v is not None}
    except (json.JSONDecodeError, TypeError):
        return {}
    return {}


def clean_focus_dataframe(focus_df: pd.DataFrame) -> pd.DataFrame:
    """Normalize empty strings to NULL, parse UTC timestamps, coerce numerics, and unpack Tags."""
    df = focus_df.copy()

    # Standardize empty / whitespace-only strings to pd.NA
    for col in STRING_COLUMNS:
        if col in df.columns:
            series = df[col].astype("string").str.strip()
            df[col] = series.replace("", pd.NA)

    if "ServiceProviderName" not in df.columns and "ProviderName" in df.columns:
        df["ServiceProviderName"] = df["ProviderName"]

    for col in NUMERIC_COLUMNS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    for col in TIMESTAMP_COLUMNS:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")

    df["ChargeDate"] = df["ChargePeriodStart"].dt.tz_convert("UTC").dt.tz_localize(None).dt.normalize()
    df["ChargeMonth"] = df["ChargeDate"].dt.to_period("M").astype(str)

    # Parse JSON Tags via explicit list comprehension to avoid StringDtype NA-skipping quirks
    parsed_tags = [_parse_tags_json(v) for v in df["Tags"].tolist()]
    df["is_tagged"] = pd.Series([len(d) > 0 for d in parsed_tags], index=df.index, dtype="bool")
    df["tag_team"] = pd.Series([d.get("team") for d in parsed_tags], index=df.index, dtype="string")
    df["tag_job"] = pd.Series([d.get("job") for d in parsed_tags], index=df.index, dtype="string")
    df["tag_env"] = pd.Series([d.get("env") for d in parsed_tags], index=df.index, dtype="string")

    return df


def clean_orders_dataframe(orders_df: pd.DataFrame) -> pd.DataFrame:
    """Clean and normalize daily orders telemetry."""
    df = orders_df.copy()
    df["order_date"] = pd.to_datetime(df["order_date"], errors="coerce").dt.normalize()
    df["orders"] = pd.to_numeric(df["orders"], errors="coerce").astype("Int64")
    return df.sort_values("order_date").reset_index(drop=True)


def run_focus_validations(focus_df: pd.DataFrame, orders_df: pd.DataFrame) -> pd.DataFrame:
    """Run 9 automated FOCUS accounting and data-quality validation checks."""
    checks: list[dict[str, Any]] = []
    tol = 1e-4

    def _record(name: str, description: str, failed_count: int, total_checked: int, severity: str = "ERROR") -> None:
        checks.append({
            "check_name": name,
            "description": description,
            "severity": severity,
            "total_checked": int(total_checked),
            "failed_rows": int(failed_count),
            "status": "PASS" if failed_count == 0 else "FAIL",
        })

    # 1. Required FOCUS schema columns present
    missing_cols = [c for c in REQUIRED_FOCUS_COLUMNS if c not in focus_df.columns]
    _record(
        "required_columns_present",
        "All mandatory FOCUS columns exist in billing export",
        len(missing_cols),
        len(REQUIRED_FOCUS_COLUMNS),
    )

    # 2. Purchase rows must have EffectiveCost == 0
    purchases = focus_df[focus_df["ChargeCategory"] == "Purchase"]
    bad_purchases = purchases[purchases["EffectiveCost"].abs() > tol]
    _record(
        "purchase_effective_cost_zero",
        "Purchase rows must have EffectiveCost == 0 (amortized across usage)",
        len(bad_purchases),
        len(purchases),
    )

    # 3. Tax, Credit, Adjustment rows must have BilledCost == EffectiveCost
    non_usage = focus_df[focus_df["ChargeCategory"].isin(["Tax", "Credit", "Adjustment"])]
    bad_non_usage = non_usage[(non_usage["BilledCost"] - non_usage["EffectiveCost"]).abs() > tol]
    _record(
        "tax_credit_adj_billed_equals_effective",
        "Tax, Credit, and Adjustment rows must have BilledCost == EffectiveCost",
        len(bad_non_usage),
        len(non_usage),
    )

    # 4. Commitment-covered Usage rows must have BilledCost == 0
    comm_usage = focus_df[
        (focus_df["ChargeCategory"] == "Usage") & focus_df["CommitmentDiscountId"].notna()
    ]
    bad_comm_usage = comm_usage[comm_usage["BilledCost"].abs() > tol]
    _record(
        "commitment_usage_billed_cost_zero",
        "Commitment-covered Usage rows must have BilledCost == 0",
        len(bad_comm_usage),
        len(comm_usage),
    )

    # 5. CommitmentDiscountStatus domain & completeness on commitment usage
    valid_status = focus_df["CommitmentDiscountStatus"].isna() | focus_df["CommitmentDiscountStatus"].isin(["Used", "Unused"])
    missing_status_on_comm = (
        (focus_df["ChargeCategory"] == "Usage")
        & focus_df["CommitmentDiscountId"].notna()
        & focus_df["CommitmentDiscountStatus"].isna()
    )
    bad_status = focus_df[(~valid_status) | missing_status_on_comm]
    _record(
        "commitment_status_valid_domain",
        "CommitmentDiscountStatus must be Used/Unused on commitment usage and NULL otherwise",
        len(bad_status),
        len(focus_df),
    )

    # 6. Usage EffectiveCost must be non-negative
    usage_rows = focus_df[focus_df["ChargeCategory"] == "Usage"]
    neg_usage = usage_rows[usage_rows["EffectiveCost"] < -tol]
    _record(
        "usage_effective_cost_non_negative",
        "Usage EffectiveCost must be >= 0",
        len(neg_usage),
        len(usage_rows),
    )

    # 7. Google Cloud EffectiveCost == BilledCost + x_Credits
    gcp_usage = usage_rows[usage_rows["ProviderName"] == "Google Cloud"]
    bad_gcp = gcp_usage[
        (gcp_usage["EffectiveCost"] - (gcp_usage["BilledCost"] + gcp_usage["x_Credits"].fillna(0.0))).abs() > tol
    ]
    _record(
        "gcp_credits_reconciled",
        "Google Cloud EffectiveCost must equal BilledCost + x_Credits",
        len(bad_gcp),
        len(gcp_usage),
    )

    # 8. ChargePeriodEnd > ChargePeriodStart and non-null timestamps
    bad_dates = focus_df[
        focus_df["ChargePeriodStart"].isna()
        | focus_df["ChargePeriodEnd"].isna()
        | (focus_df["ChargePeriodEnd"] <= focus_df["ChargePeriodStart"])
    ]
    _record(
        "charge_period_valid_order",
        "ChargePeriodStart and ChargePeriodEnd must be valid UTC timestamps with End > Start",
        len(bad_dates),
        len(focus_df),
    )

    # 9. Orders telemetry covers all billing dates without duplicates or non-positive values
    billing_dates = set(focus_df["ChargeDate"].dropna().unique())
    order_dates = set(orders_df["order_date"].dropna().unique())
    missing_order_dates = billing_dates - order_dates
    dup_orders = int(orders_df["order_date"].duplicated().sum())
    bad_order_vals = int((orders_df["orders"].fillna(0) <= 0).sum())
    _record(
        "orders_coverage_complete",
        "orders.csv covers every billing ChargeDate with unique positive daily orders",
        len(missing_order_dates) + dup_orders + bad_order_vals,
        len(billing_dates),
    )

    return pd.DataFrame(checks)


def compute_tag_coverage(focus_df: pd.DataFrame) -> dict[str, float]:
    """Compute Tag Coverage % across Usage EffectiveCost."""
    usage = focus_df[focus_df["ChargeCategory"] == "Usage"]
    total_eff = float(usage["EffectiveCost"].sum())
    tagged_eff = float(usage.loc[usage["is_tagged"], "EffectiveCost"].sum())
    untagged_eff = total_eff - tagged_eff
    coverage_pct = (tagged_eff / total_eff * 100.0) if total_eff > 0 else 0.0
    return {
        "total_usage_effective_cost": round(total_eff, 2),
        "tagged_usage_effective_cost": round(tagged_eff, 2),
        "untagged_usage_effective_cost": round(untagged_eff, 2),
        "tag_coverage_pct": round(coverage_pct, 2),
    }


def run_etl(focus_csv: Path, orders_csv: Path, output_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Execute full ETL pipeline: load, clean, validate, and write Parquet + validation report."""
    output_dir.mkdir(parents=True, exist_ok=True)

    raw_focus = pd.read_csv(focus_csv)
    raw_orders = pd.read_csv(orders_csv)

    focus_clean = clean_focus_dataframe(raw_focus)
    orders_clean = clean_orders_dataframe(raw_orders)
    validation_df = run_focus_validations(focus_clean, orders_clean)

    focus_clean.to_parquet(output_dir / "focus_cleaned.parquet", index=False)
    orders_clean.to_parquet(output_dir / "orders_cleaned.parquet", index=False)
    validation_df.to_csv(output_dir / "validation_report.csv", index=False)

    return focus_clean, orders_clean, validation_df


def main() -> None:
    parser = argparse.ArgumentParser(description="Run FinOpsFlow ETL & FOCUS validation pipeline.")
    parser.add_argument("--focus-csv", default="data/raw/focus_billing_2026.csv")
    parser.add_argument("--orders-csv", default="data/raw/orders.csv")
    parser.add_argument("--output-dir", default="data/processed")
    args = parser.parse_args()

    focus_clean, orders_clean, validation_df = run_etl(
        Path(args.focus_csv),
        Path(args.orders_csv),
        Path(args.output_dir),
    )
    tag_stats = compute_tag_coverage(focus_clean)
    passed = int((validation_df["status"] == "PASS").sum())
    total = len(validation_df)

    print(f"Processed {len(focus_clean):,} FOCUS rows -> {Path(args.output_dir) / 'focus_cleaned.parquet'}")
    print(f"Processed {len(orders_clean):,} order rows -> {Path(args.output_dir) / 'orders_cleaned.parquet'}")
    print(f"Validation checks: {passed}/{total} PASSED -> {Path(args.output_dir) / 'validation_report.csv'}")
    print(
        f"Tag Coverage: {tag_stats['tag_coverage_pct']:.2f}% "
        f"(${tag_stats['tagged_usage_effective_cost']:,.2f} / ${tag_stats['total_usage_effective_cost']:,.2f})"
    )

    if passed < total:
        failed = validation_df[validation_df["status"] == "FAIL"]
        print("WARNING: Some validation checks failed:\n", failed.to_string(index=False))


if __name__ == "__main__":
    main()
