"""Generate reproducible synthetic multi-cloud FOCUS billing and orders data."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


SERVICES = {
    "AWS": [
        ("Compute", "Amazon EC2", "Hours"),
        ("Storage", "Amazon S3", "GB"),
        ("Analytics", "Amazon Athena", "Hours"),
    ],
    "Microsoft Azure": [
        ("Compute", "Azure Virtual Machines", "Hours"),
        ("Storage", "Azure Blob Storage", "GB"),
        ("Databases", "Azure SQL Database", "Hours"),
    ],
    "Google Cloud": [
        ("Compute", "Compute Engine", "Hours"),
        ("Storage", "Cloud Storage", "GB"),
        ("AI and Machine Learning", "Vertex AI", "Tokens"),
    ],
}

REGIONS = {
    "AWS": "us-east-1",
    "Microsoft Azure": "eastus",
    "Google Cloud": "us-central1",
}


def _tags(rng: np.random.Generator) -> str | None:
    if rng.random() < 0.18:
        return None
    return json.dumps(
        {
            "team": str(rng.choice(["platform", "product", "data"])),
            "job": str(rng.choice(["api", "warehouse", "batch"])),
            "env": str(rng.choice(["prod", "staging"])),
        },
        sort_keys=True,
    )


def generate_data(
    output_dir: str | Path = "data/raw",
    year: int = 2026,
    seed: int = 42,
) -> tuple[Path, Path]:
    """Write one year of daily billing lines and order totals as CSV files."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range(f"{year}-01-01", f"{year + 1}-01-01", inclusive="left", freq="D", tz="UTC")
    billing_rows: list[dict[str, object]] = []
    orders_rows: list[dict[str, object]] = []

    for day_index, start in enumerate(dates):
        end = start + pd.Timedelta(days=1)
        day = start.date()
        daily_orders = max(0, int(rng.normal(12_000, 1_100)))
        orders_rows.append(
            {
                "Date": day.isoformat(),
                "Orders": daily_orders,
            }
        )

        for provider, services in SERVICES.items():
            billing_account = {
                "AWS": "aws-billing-001",
                "Microsoft Azure": "azure-billing-001",
                "Google Cloud": "gcp-billing-001",
            }[provider]
            sub_account = {
                "AWS": "aws-prod-001",
                "Microsoft Azure": "azure-prod-001",
                "Google Cloud": "gcp-prod-001",
            }[provider]
            for category, service, unit in services:
                baseline = {
                    "Compute": 240.0,
                    "Storage": 85.0,
                    "Analytics": 32.0,
                    "Databases": 105.0,
                    "AI and Machine Learning": 60.0,
                }[category]
                if provider == "AWS" and category == "Compute" and start >= pd.Timestamp(year, 8, 15, tz="UTC"):
                    baseline *= 0.65
                billed_cost = max(0.25, float(rng.normal(baseline, baseline * 0.08)))
                if service == "Amazon S3" and pd.Timestamp(year, 9, 10, tz="UTC") <= start < pd.Timestamp(year, 9, 15, tz="UTC"):
                    billed_cost *= 5

                commitment_id = None
                commitment_status = None
                effective_cost = billed_cost
                if provider == "AWS" and category == "Compute":
                    commitment_id = "aws-sp-001"
                    commitment_status = "Used"
                    effective_cost = billed_cost * 0.72
                    if start >= pd.Timestamp(year, 8, 15, tz="UTC"):
                        unused_cost = max(1.0, float(rng.normal(105.0, 8.0)))
                        billing_rows.append(
                            _billing_row(
                                rng,
                                provider=provider,
                                billing_account=billing_account,
                                sub_account=sub_account,
                                start=start,
                                end=end,
                                category="Compute",
                                service="Amazon EC2",
                                unit="Plan",
                                billed_cost=unused_cost,
                                effective_cost=unused_cost,
                                quantity=1.0,
                                charge_category="Usage",
                                commitment_id=commitment_id,
                                commitment_status="Unused",
                            )
                        )

                credit = 0.0
                if provider == "Google Cloud":
                    credit = -round(billed_cost * 0.05, 2)
                    effective_cost = billed_cost + credit

                quantity = max(0.1, float(rng.normal(950.0, 90.0)))
                if unit == "GB":
                    quantity = max(1.0, float(rng.normal(7_500.0, 650.0)))
                elif unit == "Tokens":
                    quantity = max(100.0, float(rng.normal(1_200_000.0, 90_000.0)))

                billing_rows.append(
                    _billing_row(
                        rng,
                        provider=provider,
                        billing_account=billing_account,
                        sub_account=sub_account,
                        start=start,
                        end=end,
                        category=category,
                        service=service,
                        unit=unit,
                        billed_cost=billed_cost,
                        effective_cost=effective_cost,
                        quantity=quantity,
                        charge_category="Usage",
                        commitment_id=commitment_id,
                        commitment_status=commitment_status,
                        credit=credit,
                    )
                )

            if day_index == 0 and provider == "AWS":
                billing_rows.append(
                    _billing_row(
                        rng,
                        provider=provider,
                        billing_account=billing_account,
                        sub_account=sub_account,
                        start=start,
                        end=end,
                        category="Other",
                        service="Savings Plan",
                        unit="Plan",
                        billed_cost=1_800.0,
                        effective_cost=0.0,
                        quantity=1.0,
                        charge_category="Purchase",
                        commitment_id="aws-sp-001",
                        commitment_status=None,
                    )
                )

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    billing_path = output_path / f"focus_billing_{year}.csv"
    orders_path = output_path / "orders.csv"
    pd.DataFrame(billing_rows).to_csv(billing_path, index=False)
    pd.DataFrame(orders_rows).to_csv(orders_path, index=False)
    return billing_path, orders_path


def _billing_row(
    rng: np.random.Generator,
    *,
    provider: str,
    billing_account: str,
    sub_account: str,
    start: pd.Timestamp,
    end: pd.Timestamp,
    category: str,
    service: str,
    unit: str,
    billed_cost: float,
    effective_cost: float,
    quantity: float,
    charge_category: str,
    commitment_id: str | None = None,
    commitment_status: str | None = None,
    credit: float = 0.0,
) -> dict[str, object]:
    contracted_cost = billed_cost * 0.9
    return {
        "ServiceProviderName": provider,
        "BillingAccountId": billing_account,
        "SubAccountId": sub_account,
        "SubAccountName": f"{provider} Production",
        "BillingPeriodStart": start.normalize().replace(day=1).isoformat(),
        "BillingPeriodEnd": (start.normalize().replace(day=1) + pd.offsets.MonthBegin(1)).isoformat(),
        "ChargePeriodStart": start.isoformat(),
        "ChargePeriodEnd": end.isoformat(),
        "ChargeCategory": charge_category,
        "ChargeClass": "Regular",
        "ChargeFrequency": "One-Time" if charge_category == "Purchase" else "Usage-Based",
        "ServiceCategory": category,
        "ServiceName": service,
        "ResourceId": None if charge_category == "Purchase" else f"{provider.lower().replace(' ', '-')}-{service.lower().replace(' ', '-')}",
        "RegionId": REGIONS[provider],
        "BilledCost": round(billed_cost, 2),
        "EffectiveCost": round(effective_cost, 2),
        "ListCost": round(billed_cost * 1.2, 2),
        "ContractedCost": round(contracted_cost, 2),
        "ConsumedQuantity": round(quantity, 2),
        "Unit": unit,
        "CommitmentDiscountId": commitment_id,
        "CommitmentDiscountStatus": commitment_status,
        "x_Credits": round(credit, 2),
        "Tags": _tags(rng),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="data/raw")
    parser.add_argument("--year", type=int, default=2026)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    billing_path, orders_path = generate_data(args.output_dir, args.year, args.seed)
    print(f"Wrote billing data to {billing_path}")
    print(f"Wrote order data to {orders_path}")


if __name__ == "__main__":
    main()
