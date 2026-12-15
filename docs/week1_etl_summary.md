# Week 1 ETL Validation & Tag Governance Summary

## 1. Ingestion & Normalization Overview

Running [`src/etl.py`](../src/etl.py) against the 365-day synthetic FOCUS export (`2026-01-01` to `2026-12-31`) produced:

- **FOCUS Billing Records Processed:** `2,721` rows across `AWS`, `Microsoft`, and `Google Cloud` (`data/processed/focus_cleaned.parquet`)
- **Business Demand Telemetry:** `365` daily order rows (`data/processed/orders_cleaned.parquet`)
- **Normalization Applied:**
  - Whitespace-trimmed string fields with empty strings (`""`) standardized to `NULL` (`pd.NA`)
  - UTC timestamp parsing for `BillingPeriodStart`, `BillingPeriodEnd`, `ChargePeriodStart`, and `ChargePeriodEnd`, deriving `ChargeDate` and `ChargeMonth`
  - Safe JSON unpacking of `Tags` into `tag_team`, `tag_job`, `tag_env`, and boolean `is_tagged`

---

## 2. Automated FOCUS Accounting Validation Results (`9/9 PASSED`)

| Check Name | Rule Verified | Scope Checked | Failed Rows | Status |
| :--- | :--- | :---: | :---: | :---: |
| `required_columns_present` | All 12 mandatory FOCUS columns exist | 12 columns | 0 | PASS |
| `purchase_effective_cost_zero` | `Purchase` rows have `EffectiveCost == 0` | 13 rows | 0 | PASS |
| `tax_credit_adj_billed_equals_effective` | `Tax`, `Credit`, `Adjustment` have `BilledCost == EffectiveCost` | 14 rows | 0 | PASS |
| `commitment_usage_billed_cost_zero` | Commitment-covered `Usage` rows have `BilledCost == 0` | 869 rows | 0 | PASS |
| `commitment_status_valid_domain` | `CommitmentDiscountStatus` is `Used`/`Unused` on commitments, `NULL` otherwise | 2,721 rows | 0 | PASS |
| `usage_effective_cost_non_negative` | `Usage` `EffectiveCost >= 0` | 2,694 rows | 0 | PASS |
| `gcp_credits_reconciled` | Google Cloud `EffectiveCost == BilledCost + x_Credits` | 365 rows | 0 | PASS |
| `charge_period_valid_order` | Valid UTC timestamps with `ChargePeriodEnd > ChargePeriodStart` | 2,721 rows | 0 | PASS |
| `orders_coverage_complete` | Every billing `ChargeDate` has unique positive daily orders | 365 days | 0 | PASS |

---

## 3. Tag Coverage & Governance Readiness

- **Total `Usage` EffectiveCost:** `$772,999.59`
- **Tagged `Usage` EffectiveCost:** `$748,795.19`
- **Untagged `Usage` EffectiveCost:** `$24,204.40`
- **Tag Coverage %:** **`96.87%`**

The `3.13%` untagged gap comes from two intentional FinOps governance cases in the dataset: periodic untagged `Azure Synapse Analytics` rows and post-August-15 `Unused` AWS Savings Plan commitment rows.
