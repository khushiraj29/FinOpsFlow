"""Clean synthetic FOCUS data and run accounting/schema validation checks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


REQUIRED_COLUMNS = {
    "ServiceProviderName",
    "BillingAccountId",
    "SubAccountId",
    "ChargePeriodStart",
    "ChargePeriodEnd",
    "ChargeCategory",
    "BilledCost",
    "EffectiveCost",
    "CommitmentDiscountId",
    "CommitmentDiscountStatus",
    "x_Credits",
    "Tags",
}
CHARGE_CATEGORIES = {"Usage", "Purchase", "Tax", "Credit", "Adjustment"}
COMMITMENT_STATUSES = {"Used", "Unused"}
NUMERIC_COST_COLUMNS = ["BilledCost", "EffectiveCost", "ListCost", "ContractedCost", "x_Credits"]


def _as_text(value: Any) -> str | None:
    if pd.isna(value):
        return None
    return str(value)


def _parse_tags(value: Any) -> dict[str, Any] | None:
    text = _as_text(value)
    if text is None or not text.strip():
        return None
    parsed = json.loads(text)
    return parsed if isinstance(parsed, dict) else None


def clean_focus_data(frame: pd.DataFrame) -> pd.DataFrame:
    """Normalize strings, timestamps, numeric fields, and derived tag columns."""
    cleaned = frame.copy()
    for column in cleaned.select_dtypes(include=["object", "string"]).columns:
        cleaned[column] = cleaned[column].map(
            lambda value: pd.NA if isinstance(value, str) and not value.strip() else value
        )

    for column in ("ChargePeriodStart", "ChargePeriodEnd", "BillingPeriodStart", "BillingPeriodEnd"):
        if column in cleaned.columns:
            cleaned[column] = pd.to_datetime(cleaned[column], utc=True, errors="coerce")

    for column in NUMERIC_COST_COLUMNS + ["ConsumedQuantity"]:
        if column in cleaned.columns:
            cleaned[column] = pd.to_numeric(cleaned[column], errors="coerce")

    if "Tags" in cleaned.columns:
        parsed_tags: list[dict[str, Any] | None] = []
        invalid_tag_rows: list[int] = []
        for index, value in cleaned["Tags"].items():
            try:
                parsed_tags.append(_parse_tags(value))
            except json.JSONDecodeError:
                parsed_tags.append(None)
                invalid_tag_rows.append(index)
        cleaned["is_tagged"] = [bool(tags) for tags in parsed_tags]
        for key in ("team", "job", "env"):
            cleaned[f"tag_{key}"] = [
                tags.get(key) if tags is not None else pd.NA for tags in parsed_tags
            ]
        cleaned.attrs["invalid_tag_rows"] = invalid_tag_rows
    return cleaned


def validate_focus_data(frame: pd.DataFrame) -> pd.DataFrame:
    """Return exactly nine named checks and their pass/fail details."""
    missing_columns = sorted(REQUIRED_COLUMNS - set(frame.columns))
    checks: list[dict[str, object]] = [
        {
            "check": "required_columns",
            "passed": not missing_columns,
            "details": "All required columns are present." if not missing_columns else f"Missing: {', '.join(missing_columns)}",
        }
    ]

    required_values = REQUIRED_COLUMNS - {"CommitmentDiscountId", "CommitmentDiscountStatus", "Tags"}
    null_count = int(frame[list(required_values & set(frame.columns))].isna().sum().sum()) if required_values & set(frame.columns) else 0
    checks.append(
        {
            "check": "required_values",
            "passed": not missing_columns and len(frame) > 0 and null_count == 0,
            "details": (
                "Dataset is empty."
                if len(frame) == 0
                else f"{null_count} null required values."
                if not missing_columns
                else "Cannot validate values while required columns are missing."
            ),
        }
    )

    valid_period = pd.Series(False, index=frame.index)
    if {"ChargePeriodStart", "ChargePeriodEnd"}.issubset(frame.columns):
        starts = pd.to_datetime(frame["ChargePeriodStart"], utc=True, errors="coerce")
        ends = pd.to_datetime(frame["ChargePeriodEnd"], utc=True, errors="coerce")
        valid_period = starts.notna() & ends.notna() & starts.lt(ends)
    invalid_periods = int((~valid_period).sum())
    checks.append(
        {
            "check": "charge_period_order",
            "passed": invalid_periods == 0,
            "details": f"{invalid_periods} invalid or non-positive charge periods.",
        }
    )

    invalid_categories = int((~frame["ChargeCategory"].isin(CHARGE_CATEGORIES)).sum()) if "ChargeCategory" in frame else len(frame)
    checks.append(
        {
            "check": "charge_category_values",
            "passed": invalid_categories == 0,
            "details": f"{invalid_categories} invalid charge categories.",
        }
    )

    available_costs = [column for column in NUMERIC_COST_COLUMNS if column in frame]
    invalid_cost_rows = pd.Series(False, index=frame.index)
    for column in available_costs:
        values = pd.to_numeric(frame[column], errors="coerce")
        invalid_cost_rows |= ~np.isfinite(values) | ((values < 0) & (column != "x_Credits"))
    if len(available_costs) != len(NUMERIC_COST_COLUMNS):
        invalid_cost_rows[:] = True
    invalid_cost_count = int(invalid_cost_rows.sum())
    checks.append(
        {
            "check": "cost_values",
            "passed": invalid_cost_count == 0,
            "details": f"{invalid_cost_count} rows contain missing, non-finite, or invalid cost values.",
        }
    )

    purchase_rows = frame["ChargeCategory"].eq("Purchase") if "ChargeCategory" in frame else pd.Series(False, index=frame.index)
    purchase_effective = pd.to_numeric(frame["EffectiveCost"], errors="coerce") if "EffectiveCost" in frame else pd.Series(np.nan, index=frame.index)
    bad_purchases = int((purchase_rows & purchase_effective.ne(0)).sum())
    checks.append(
        {
            "check": "purchase_effective_cost",
            "passed": bad_purchases == 0,
            "details": f"{bad_purchases} purchase rows have non-zero EffectiveCost.",
        }
    )

    credit_rows = frame["ServiceProviderName"].eq("Google Cloud") if "ServiceProviderName" in frame else pd.Series(False, index=frame.index)
    if {"BilledCost", "EffectiveCost", "x_Credits"}.issubset(frame.columns):
        expected = (
            pd.to_numeric(frame["BilledCost"], errors="coerce")
            + pd.to_numeric(frame["x_Credits"], errors="coerce")
        )
        actual = pd.to_numeric(frame["EffectiveCost"], errors="coerce")
        bad_credit_math = int((credit_rows & ~np.isclose(actual, expected, rtol=0, atol=0.011, equal_nan=False)).sum())
    else:
        bad_credit_math = int(credit_rows.sum()) or len(frame)
    checks.append(
        {
            "check": "google_cloud_credit_accounting",
            "passed": bad_credit_math == 0,
            "details": f"{bad_credit_math} Google Cloud rows fail EffectiveCost = BilledCost + x_Credits.",
        }
    )

    if {"CommitmentDiscountId", "CommitmentDiscountStatus"}.issubset(frame.columns):
        statuses = frame["CommitmentDiscountStatus"]
        invalid_status = ~statuses.isna() & ~statuses.isin(COMMITMENT_STATUSES)
        missing_ids = statuses.notna() & frame["CommitmentDiscountId"].isna()
        invalid_commitments = int((invalid_status | missing_ids).sum())
    else:
        invalid_commitments = len(frame)
    checks.append(
        {
            "check": "commitment_status_values",
            "passed": invalid_commitments == 0,
            "details": f"{invalid_commitments} invalid commitment status/id rows.",
        }
    )

    invalid_tags = set(frame.attrs.get("invalid_tag_rows", []))
    if "Tags" in frame.columns:
        for index, value in frame["Tags"].items():
            text = _as_text(value)
            if text is None or not text.strip():
                continue
            try:
                if not isinstance(json.loads(text), dict):
                    invalid_tags.add(index)
            except json.JSONDecodeError:
                invalid_tags.add(index)
    else:
        invalid_tags.update(frame.index)
    checks.append(
        {
            "check": "tags_json_objects",
            "passed": not invalid_tags,
            "details": f"{len(invalid_tags)} tag values are not valid JSON objects.",
        }
    )
    return pd.DataFrame(checks)


def clean_orders_data(frame: pd.DataFrame) -> pd.DataFrame:
    """Parse order dates and validate the daily order-count columns."""
    cleaned = frame.copy()
    if "Date" in cleaned:
        cleaned["Date"] = pd.to_datetime(cleaned["Date"], utc=True, errors="coerce")
    if "Orders" in cleaned:
        cleaned["Orders"] = pd.to_numeric(cleaned["Orders"], errors="coerce")
    return cleaned


def tag_coverage_percent(frame: pd.DataFrame) -> float:
    """Calculate tagged share of Usage EffectiveCost, or NaN if no usage cost exists."""
    usage = frame.loc[frame["ChargeCategory"].eq("Usage")]
    effective_cost = pd.to_numeric(usage["EffectiveCost"], errors="coerce").fillna(0)
    total = float(effective_cost.sum())
    if total == 0:
        return float("nan")
    tagged_cost = float(effective_cost.loc[usage["is_tagged"]].sum())
    return tagged_cost / total * 100


def run_etl(focus_csv: str | Path, orders_csv: str | Path, output_dir: str | Path) -> bool:
    """Clean, validate, and write processed Parquet data and a validation report."""
    raw_focus = pd.read_csv(focus_csv, keep_default_na=True)
    focus = clean_focus_data(raw_focus)
    orders = clean_orders_data(pd.read_csv(orders_csv, keep_default_na=True))
    checks = validate_focus_data(focus)
    if "Orders" not in orders or "Date" not in orders:
        raise ValueError("Orders CSV must contain Date and Orders columns.")
    invalid_orders = orders["Date"].isna() | orders["Orders"].isna() | (orders["Orders"] < 0)
    if invalid_orders.any():
        raise ValueError(f"Orders CSV contains {int(invalid_orders.sum())} invalid rows.")

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    checks.to_csv(output_path / "validation_report.csv", index=False)
    if not checks["passed"].all():
        failed = checks.loc[~checks["passed"], "check"].tolist()
        print(f"FOCUS validation failed: {', '.join(failed)}")
        return False

    focus.to_parquet(output_path / "focus_billing_clean.parquet", index=False)
    orders.to_parquet(output_path / "orders_clean.parquet", index=False)
    print(f"FOCUS validation passed all {len(checks)} checks.")
    print(f"Tag Coverage: {tag_coverage_percent(focus):.2f}%")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--focus-csv", required=True)
    parser.add_argument("--orders-csv", required=True)
    parser.add_argument("--output-dir", default="data/processed")
    args = parser.parse_args()
    if not run_etl(args.focus_csv, args.orders_csv, args.output_dir):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
