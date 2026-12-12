"""
generate_data.py — Synthetic Multi-Cloud FOCUS & Business Demand Generator for FinOpsFlow

Usage:
    python src/generate_data.py --output-dir data/raw
"""

import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd


def generate_finops_data(
    start_date: str = "2026-01-01",
    end_date: str = "2026-12-31",
    seed: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate 365-day FOCUS-conformant multi-cloud billing and daily orders datasets."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start=start_date, end=end_date, freq="D")

    rows = []
    order_rows = []

    # One-year all-upfront AWS Savings Plan purchased on 2026-01-01:
    # $149,650.00 / 365 days = $410.00/day recognized evenly as EffectiveCost.
    sp_upfront = 149650.00
    sp_daily_effective = round(sp_upfront / 365.0, 2)
    sp_id = "arn:aws:savingsplans::100000000101:savingsplan/sp-finopsflow-01"
    sp_downsize_date = pd.Timestamp("2026-08-15")

    for i, dt in enumerate(dates):
        date_str = dt.strftime("%Y-%m-%d")
        month_start = dt.replace(day=1)
        month_end = (month_start + pd.offsets.MonthEnd(1)).strftime("%Y-%m-%d")
        billing_start = month_start.strftime("%Y-%m-%d")
        charge_start = f"{date_str}T00:00:00Z"
        charge_end = f"{(dt + pd.Timedelta(days=1)).strftime('%Y-%m-%d')}T00:00:00Z"

        # Business demand: growing daily orders with weekly seasonality
        base_orders = 42000 + i * 35 + 3500 * np.sin(2 * np.pi * dt.day_of_week / 7)
        daily_orders = int(max(1000, rng.normal(base_orders, 1500)))
        order_rows.append({"order_date": date_str, "orders": daily_orders})

        # 1. Purchase rows (BilledCost = cash paid, EffectiveCost = 0.0)
        if i == 0:
            rows.append({
                "ProviderName": "AWS",
                "ServiceProviderName": "AWS",
                "BillingAccountId": "100000000100",
                "SubAccountId": "100000000101",
                "SubAccountName": "prod-platform",
                "BillingPeriodStart": billing_start,
                "BillingPeriodEnd": month_end,
                "ChargePeriodStart": charge_start,
                "ChargePeriodEnd": charge_end,
                "ChargeCategory": "Purchase",
                "ChargeClass": "Regular",
                "ChargeFrequency": "One-Time",
                "ServiceCategory": "Compute",
                "ServiceName": "AWS Savings Plans",
                "ResourceId": "",
                "RegionId": "us-east-1",
                "BilledCost": sp_upfront,
                "EffectiveCost": 0.00,
                "ListCost": sp_upfront,
                "ContractedCost": sp_upfront,
                "ConsumedQuantity": 1.0,
                "ConsumedUnit": "Plan",
                "PricingQuantity": 1.0,
                "PricingUnit": "Plan",
                "CommitmentDiscountId": sp_id,
                "CommitmentDiscountStatus": "",
                "x_Credits": 0.0,
                "Tags": json.dumps({"team": "platform", "env": "prod"}),
            })

        if dt.day == 1:
            rows.append({
                "ProviderName": "Microsoft",
                "ServiceProviderName": "Microsoft",
                "BillingAccountId": "az-acct-001",
                "SubAccountId": "az-sub-reporting",
                "SubAccountName": "bi-reporting",
                "BillingPeriodStart": billing_start,
                "BillingPeriodEnd": month_end,
                "ChargePeriodStart": charge_start,
                "ChargePeriodEnd": charge_end,
                "ChargeCategory": "Purchase",
                "ChargeClass": "Regular",
                "ChargeFrequency": "Recurring",
                "ServiceCategory": "Databases",
                "ServiceName": "Azure SQL Database",
                "ResourceId": "",
                "RegionId": "eastus",
                "BilledCost": 1023.00,
                "EffectiveCost": 0.00,
                "ListCost": 1023.00,
                "ContractedCost": 1023.00,
                "ConsumedQuantity": 1.0,
                "ConsumedUnit": "Reservation",
                "PricingQuantity": 1.0,
                "PricingUnit": "Reservation",
                "CommitmentDiscountId": "az-res-sql-01",
                "CommitmentDiscountStatus": "",
                "x_Credits": 0.0,
                "Tags": json.dumps({"team": "data-eng", "env": "prod"}),
            })

        # 2. AWS Covered Usage + Unused Commitment (Used vs Unused)
        if dt < sp_downsize_date:
            used_eff, unused_eff = sp_daily_effective, 0.00
        else:
            used_eff = round(sp_daily_effective * 0.79673, 2)
            unused_eff = round(sp_daily_effective - used_eff, 2)

        rows.append({
            "ProviderName": "AWS",
            "ServiceProviderName": "AWS",
            "BillingAccountId": "100000000100",
            "SubAccountId": "100000000101",
            "SubAccountName": "prod-platform",
            "BillingPeriodStart": billing_start,
            "BillingPeriodEnd": month_end,
            "ChargePeriodStart": charge_start,
            "ChargePeriodEnd": charge_end,
            "ChargeCategory": "Usage",
            "ChargeClass": "Regular",
            "ChargeFrequency": "Usage-Based",
            "ServiceCategory": "Compute",
            "ServiceName": "Amazon EC2",
            "ResourceId": "i-0a1b2c3d4e5f0001",
            "RegionId": "us-east-1",
            "BilledCost": 0.00,
            "EffectiveCost": used_eff,
            "ListCost": round(used_eff * 1.35, 2),
            "ContractedCost": round(used_eff * 1.25, 2),
            "ConsumedQuantity": round(used_eff / 0.12, 2),
            "ConsumedUnit": "Hours",
            "PricingQuantity": round(used_eff / 0.12, 2),
            "PricingUnit": "Hours",
            "CommitmentDiscountId": sp_id,
            "CommitmentDiscountStatus": "Used",
            "x_Credits": 0.0,
            "Tags": json.dumps({"team": "checkout", "env": "prod"}),
        })

        if unused_eff > 0:
            rows.append({
                "ProviderName": "AWS",
                "ServiceProviderName": "AWS",
                "BillingAccountId": "100000000100",
                "SubAccountId": "100000000101",
                "SubAccountName": "prod-platform",
                "BillingPeriodStart": billing_start,
                "BillingPeriodEnd": month_end,
                "ChargePeriodStart": charge_start,
                "ChargePeriodEnd": charge_end,
                "ChargeCategory": "Usage",
                "ChargeClass": "Regular",
                "ChargeFrequency": "Usage-Based",
                "ServiceCategory": "Compute",
                "ServiceName": "AWS Savings Plans",
                "ResourceId": "",
                "RegionId": "us-east-1",
                "BilledCost": 0.00,
                "EffectiveCost": unused_eff,
                "ListCost": unused_eff,
                "ContractedCost": unused_eff,
                "ConsumedQuantity": 0.0,
                "ConsumedUnit": "Hours",
                "PricingQuantity": 0.0,
                "PricingUnit": "Hours",
                "CommitmentDiscountId": sp_id,
                "CommitmentDiscountStatus": "Unused",
                "x_Credits": 0.0,
                "Tags": "",
            })

        # 3. AWS On-Demand Usage + 5-day S3 replication spike (Sept 14-18)
        analytics_cost = round(float(rng.normal(350 + 0.15 * i, 18)), 2)
        rows.append({
            "ProviderName": "AWS",
            "ServiceProviderName": "AWS",
            "BillingAccountId": "100000000100",
            "SubAccountId": "100000000101",
            "SubAccountName": "prod-platform",
            "BillingPeriodStart": billing_start,
            "BillingPeriodEnd": month_end,
            "ChargePeriodStart": charge_start,
            "ChargePeriodEnd": charge_end,
            "ChargeCategory": "Usage",
            "ChargeClass": "Regular",
            "ChargeFrequency": "Usage-Based",
            "ServiceCategory": "Analytics",
            "ServiceName": "Amazon Redshift",
            "ResourceId": "redshift-cluster-prod-01",
            "RegionId": "us-east-1",
            "BilledCost": analytics_cost,
            "EffectiveCost": analytics_cost,
            "ListCost": round(analytics_cost * 1.10, 2),
            "ContractedCost": analytics_cost,
            "ConsumedQuantity": 24.0,
            "ConsumedUnit": "Hours",
            "PricingQuantity": 24.0,
            "PricingUnit": "Hours",
            "CommitmentDiscountId": "",
            "CommitmentDiscountStatus": "",
            "x_Credits": 0.0,
            "Tags": json.dumps({"team": "data-eng", "env": "prod"}),
        })

        ml_base = round(float(rng.normal(555, 20)), 2)
        rows.append({
            "ProviderName": "AWS",
            "ServiceProviderName": "AWS",
            "BillingAccountId": "100000000100",
            "SubAccountId": "100000000102",
            "SubAccountName": "ml-sandbox",
            "BillingPeriodStart": billing_start,
            "BillingPeriodEnd": month_end,
            "ChargePeriodStart": charge_start,
            "ChargePeriodEnd": charge_end,
            "ChargeCategory": "Usage",
            "ChargeClass": "Regular",
            "ChargeFrequency": "Usage-Based",
            "ServiceCategory": "Storage",
            "ServiceName": "Amazon S3",
            "ResourceId": "s3-ml-feature-store",
            "RegionId": "us-east-1",
            "BilledCost": ml_base,
            "EffectiveCost": ml_base,
            "ListCost": ml_base,
            "ContractedCost": ml_base,
            "ConsumedQuantity": round(ml_base / 0.023, 2),
            "ConsumedUnit": "GB",
            "PricingQuantity": round(ml_base / 0.023, 2),
            "PricingUnit": "GB",
            "CommitmentDiscountId": "",
            "CommitmentDiscountStatus": "",
            "x_Credits": 0.0,
            "Tags": json.dumps({"team": "ml-research", "env": "staging"}),
        })

        spike_map = {
            "2026-09-14": 407.58,
            "2026-09-15": 695.00,
            "2026-09-16": 1175.00,
            "2026-09-17": 1995.00,
            "2026-09-18": 3317.14,
        }
        spike_cost = spike_map.get(date_str, round(float(rng.normal(8.59, 0.8)), 2))
        rows.append({
            "ProviderName": "AWS",
            "ServiceProviderName": "AWS",
            "BillingAccountId": "100000000100",
            "SubAccountId": "100000000102",
            "SubAccountName": "ml-sandbox",
            "BillingPeriodStart": billing_start,
            "BillingPeriodEnd": month_end,
            "ChargePeriodStart": charge_start,
            "ChargePeriodEnd": charge_end,
            "ChargeCategory": "Usage",
            "ChargeClass": "Regular",
            "ChargeFrequency": "Usage-Based",
            "ServiceCategory": "Storage",
            "ServiceName": "Amazon S3",
            "ResourceId": "s3-ml-embeddings-replica",
            "RegionId": "us-west-2",
            "BilledCost": spike_cost,
            "EffectiveCost": spike_cost,
            "ListCost": spike_cost,
            "ContractedCost": spike_cost,
            "ConsumedQuantity": round(spike_cost / 0.02, 2),
            "ConsumedUnit": "GB",
            "PricingQuantity": round(spike_cost / 0.02, 2),
            "PricingUnit": "GB",
            "CommitmentDiscountId": "",
            "CommitmentDiscountStatus": "",
            "x_Credits": 0.0,
            "Tags": json.dumps({"team": "ml-research", "job": "embedding-backfill", "env": "prod"}),
        })

        # 4. Microsoft Azure Usage
        rows.append({
            "ProviderName": "Microsoft",
            "ServiceProviderName": "Microsoft",
            "BillingAccountId": "az-acct-001",
            "SubAccountId": "az-sub-reporting",
            "SubAccountName": "bi-reporting",
            "BillingPeriodStart": billing_start,
            "BillingPeriodEnd": month_end,
            "ChargePeriodStart": charge_start,
            "ChargePeriodEnd": charge_end,
            "ChargeCategory": "Usage",
            "ChargeClass": "Regular",
            "ChargeFrequency": "Usage-Based",
            "ServiceCategory": "Databases",
            "ServiceName": "Azure SQL Database",
            "ResourceId": "/subscriptions/az-sub-reporting/sql-prod-01",
            "RegionId": "eastus",
            "BilledCost": 0.00,
            "EffectiveCost": 33.00,
            "ListCost": 45.00,
            "ContractedCost": 42.00,
            "ConsumedQuantity": 24.0,
            "ConsumedUnit": "Hours",
            "PricingQuantity": 24.0,
            "PricingUnit": "Hours",
            "CommitmentDiscountId": "az-res-sql-01",
            "CommitmentDiscountStatus": "Used",
            "x_Credits": 0.0,
            "Tags": json.dumps({"team": "data-eng", "env": "prod"}),
        })

        az_od = round(float(rng.normal(330 + 0.08 * i, 15)), 2)
        rows.append({
            "ProviderName": "Microsoft",
            "ServiceProviderName": "Microsoft",
            "BillingAccountId": "az-acct-001",
            "SubAccountId": "az-sub-reporting",
            "SubAccountName": "bi-reporting",
            "BillingPeriodStart": billing_start,
            "BillingPeriodEnd": month_end,
            "ChargePeriodStart": charge_start,
            "ChargePeriodEnd": charge_end,
            "ChargeCategory": "Usage",
            "ChargeClass": "Regular",
            "ChargeFrequency": "Usage-Based",
            "ServiceCategory": "Analytics",
            "ServiceName": "Azure Synapse Analytics",
            "ResourceId": "/subscriptions/az-sub-reporting/synapse-01",
            "RegionId": "eastus",
            "BilledCost": az_od,
            "EffectiveCost": az_od,
            "ListCost": az_od,
            "ContractedCost": az_od,
            "ConsumedQuantity": 24.0,
            "ConsumedUnit": "Hours",
            "PricingQuantity": 24.0,
            "PricingUnit": "Hours",
            "CommitmentDiscountId": "",
            "CommitmentDiscountStatus": "",
            "x_Credits": 0.0,
            "Tags": json.dumps({"team": "bi-analytics", "env": "prod"}) if i % 10 != 0 else "",
        })

        # 5. Google Cloud Usage (BilledCost = gross, EffectiveCost = Billed + x_Credits)
        gcp_gross = round(float(rng.normal(420 + 0.10 * i, 18)), 2)
        gcp_credit = round(-0.15 * gcp_gross, 2)
        gcp_eff = round(gcp_gross + gcp_credit, 2)
        rows.append({
            "ProviderName": "Google Cloud",
            "ServiceProviderName": "Google Cloud",
            "BillingAccountId": "gcp-ba-999",
            "SubAccountId": "gcp-proj-ai",
            "SubAccountName": "ai-inference-prod",
            "BillingPeriodStart": billing_start,
            "BillingPeriodEnd": month_end,
            "ChargePeriodStart": charge_start,
            "ChargePeriodEnd": charge_end,
            "ChargeCategory": "Usage",
            "ChargeClass": "Regular",
            "ChargeFrequency": "Usage-Based",
            "ServiceCategory": "AI and Machine Learning",
            "ServiceName": "Vertex AI",
            "ResourceId": "projects/gcp-proj-ai/endpoints/recs-v2",
            "RegionId": "us-central1",
            "BilledCost": gcp_gross,
            "EffectiveCost": gcp_eff,
            "ListCost": gcp_gross,
            "ContractedCost": gcp_gross,
            "ConsumedQuantity": round(gcp_gross * 1000, 0),
            "ConsumedUnit": "Tokens",
            "PricingQuantity": round(gcp_gross * 1000, 0),
            "PricingUnit": "Tokens",
            "CommitmentDiscountId": "",
            "CommitmentDiscountStatus": "",
            "x_Credits": gcp_credit,
            "Tags": json.dumps({"team": "ml-research", "env": "prod"}),
        })

        # 6. Monthly Tax, Credit, and Adjustment rows (BilledCost == EffectiveCost)
        if dt.day == 1:
            tax_amt = 6500.00 if dt.month == 1 else 1450.00
            rows.append({
                "ProviderName": "AWS",
                "ServiceProviderName": "AWS",
                "BillingAccountId": "100000000100",
                "SubAccountId": "100000000101",
                "SubAccountName": "prod-platform",
                "BillingPeriodStart": billing_start,
                "BillingPeriodEnd": month_end,
                "ChargePeriodStart": charge_start,
                "ChargePeriodEnd": charge_end,
                "ChargeCategory": "Tax",
                "ChargeClass": "Regular",
                "ChargeFrequency": "One-Time",
                "ServiceCategory": "Other",
                "ServiceName": "AWS Tax",
                "ResourceId": "",
                "RegionId": "us-east-1",
                "BilledCost": tax_amt,
                "EffectiveCost": tax_amt,
                "ListCost": tax_amt,
                "ContractedCost": tax_amt,
                "ConsumedQuantity": 0.0,
                "ConsumedUnit": "",
                "PricingQuantity": 0.0,
                "PricingUnit": "",
                "CommitmentDiscountId": "",
                "CommitmentDiscountStatus": "",
                "x_Credits": 0.0,
                "Tags": "",
            })

        if date_str == "2026-08-05":
            rows.append({
                "ProviderName": "AWS",
                "ServiceProviderName": "AWS",
                "BillingAccountId": "100000000100",
                "SubAccountId": "100000000101",
                "SubAccountName": "prod-platform",
                "BillingPeriodStart": billing_start,
                "BillingPeriodEnd": month_end,
                "ChargePeriodStart": charge_start,
                "ChargePeriodEnd": charge_end,
                "ChargeCategory": "Credit",
                "ChargeClass": "Regular",
                "ChargeFrequency": "One-Time",
                "ServiceCategory": "Other",
                "ServiceName": "AWS Enterprise Credit",
                "ResourceId": "",
                "RegionId": "us-east-1",
                "BilledCost": -2500.00,
                "EffectiveCost": -2500.00,
                "ListCost": -2500.00,
                "ContractedCost": -2500.00,
                "ConsumedQuantity": 0.0,
                "ConsumedUnit": "",
                "PricingQuantity": 0.0,
                "PricingUnit": "",
                "CommitmentDiscountId": "",
                "CommitmentDiscountStatus": "",
                "x_Credits": 0.0,
                "Tags": "",
            })

        if date_str == "2026-09-10":
            rows.append({
                "ProviderName": "Microsoft",
                "ServiceProviderName": "Microsoft",
                "BillingAccountId": "az-acct-001",
                "SubAccountId": "az-sub-reporting",
                "SubAccountName": "bi-reporting",
                "BillingPeriodStart": billing_start,
                "BillingPeriodEnd": month_end,
                "ChargePeriodStart": charge_start,
                "ChargePeriodEnd": charge_end,
                "ChargeCategory": "Adjustment",
                "ChargeClass": "Correction",
                "ChargeFrequency": "One-Time",
                "ServiceCategory": "Other",
                "ServiceName": "Azure Billing Adjustment",
                "ResourceId": "",
                "RegionId": "eastus",
                "BilledCost": -312.40,
                "EffectiveCost": -312.40,
                "ListCost": -312.40,
                "ContractedCost": -312.40,
                "ConsumedQuantity": 0.0,
                "ConsumedUnit": "",
                "PricingQuantity": 0.0,
                "PricingUnit": "",
                "CommitmentDiscountId": "",
                "CommitmentDiscountStatus": "",
                "x_Credits": 0.0,
                "Tags": "",
            })

    return pd.DataFrame(rows), pd.DataFrame(order_rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic FOCUS & orders datasets.")
    parser.add_argument("--output-dir", default="data/raw", help="Directory to save raw CSVs.")
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    focus_df, orders_df = generate_finops_data()
    focus_df.to_csv(out_dir / "focus_billing_2026.csv", index=False)
    orders_df.to_csv(out_dir / "orders.csv", index=False)

    print(f"Generated {len(focus_df):,} FOCUS rows -> {out_dir / 'focus_billing_2026.csv'}")
    print(f"Generated {len(orders_df):,} daily order rows -> {out_dir / 'orders.csv'}")


if __name__ == "__main__":
    main()
