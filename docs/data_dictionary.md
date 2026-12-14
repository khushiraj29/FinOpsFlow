# FinOpsFlow Data Dictionary

This data dictionary defines the FOCUS billing columns, derived dimensions, and FinOps unit economics & forecasting KPIs used across FinOpsFlow.

| Column / Metric | Type | Source / Formula | Description & FinOps Rule |
| :--- | :--- | :--- | :--- |
| **`ProviderName` / `ServiceProviderName`** | Dimension | FOCUS Billing | Cloud vendor (`AWS`, `Microsoft`, `Google Cloud`); `ServiceProviderName` replaces `ProviderName` in FOCUS 1.3+. |
| **`BillingAccountId`** | Dimension | FOCUS Billing | Top-level cloud billing account identifier. |
| **`SubAccountId`** | Dimension | FOCUS Billing | Cloud account, subscription, or project identifier used as the grouping key for anomaly baselines. |
| **`SubAccountName`** | Dimension | FOCUS Billing | Human-readable name for the cloud account, subscription, or project. |
| **`BillingPeriodStart` / `End`** | Date/Time | FOCUS Billing | Invoice billing period boundaries. |
| **`ChargePeriodStart` / `End`** | Date/Time | FOCUS Billing | Usage time window in UTC; `ChargeDate` is derived from `ChargePeriodStart`. |
| **`ChargeCategory`** | Dimension | FOCUS Billing | `Usage`, `Purchase`, `Tax`, `Credit`, or `Adjustment`. |
| **`ChargeClass`** | Dimension | FOCUS Billing | `Regular` or `Correction`. |
| **`ChargeFrequency`** | Dimension | FOCUS Billing | `One-Time`, `Recurring`, or `Usage-Based`. |
| **`ServiceCategory`** | Dimension | FOCUS Billing | Cross-cloud service rollup (`Compute`, `Storage`, `Analytics`, `Databases`, `AI and Machine Learning`, `Other`). |
| **`ServiceName`** | Dimension | FOCUS Billing | Provider-specific service name (e.g., `Amazon EC2`, `Amazon S3`, `Azure Synapse Analytics`, `Vertex AI`). |
| **`ResourceId`** | Dimension | FOCUS Billing | Unique cloud resource identifier (`NULL` on account-level taxes, credits, or unused commitments). |
| **`RegionId`** | Dimension | FOCUS Billing | Cloud deployment region (e.g., `us-east-1`, `us-west-2`, `eastus`, `us-central1`). |
| **`BilledCost`** | Metric | FOCUS Billing | Cash amount invoiced in the period; used for invoice reconciliation, **not** unit economics trends. |
| **`EffectiveCost`** | Metric | FOCUS Billing | Amortized cost spreading upfront commitments evenly across their term and deducting `x_Credits`; `0` on `Purchase` rows. |
| **`ListCost` / `ContractedCost`** | Metric | FOCUS Billing | Public list price and negotiated contracted price before commitment discounts. |
| **`ConsumedQuantity` / `Unit`** | Metric / Dim | FOCUS Billing | Usage volume and unit (`Hours`, `GB`, `Tokens`, `Plan`, `Reservation`); `Unit` selects denominators for resource efficiency metrics. |
| **`CommitmentDiscountId`** | Dimension | FOCUS Billing | Identifier of the Savings Plan or Reservation covering the row (`NULL` if on-demand). |
| **`CommitmentDiscountStatus`** | Dimension | FOCUS Billing | `Used` or `Unused` for commitment-covered usage; `NULL` on `Purchase`, on-demand, and Google Cloud rows. |
| **`x_Credits`** | Metric | FOCUS Billing | Extended column capturing promotional/committed-use credits applied on Google Cloud rows (`EffectiveCost = BilledCost + x_Credits`). |
| **`Tags`** | JSON | FOCUS Billing | Structured key-value metadata (`team`, `job`, `env`); FOCUS preserves tags without enforcing naming. |
| **`tag_team`, `tag_job`, `tag_env`** | Dimension | Derived (ETL) | Parsed JSON fields extracted from `Tags` in `etl.py`. |
| **`is_tagged`** | Boolean | Derived (ETL) | `True` when `Tags` is non-null and parses into a non-empty JSON object. |
| **`orders`** | Metric | `orders.csv` | Daily completed customer orders used as the business demand denominator. |
| **Cost per 1,000 Orders** | KPI | `(EffectiveCost * 1000) / orders` | Business Unit Metric measuring cloud cost per 1,000 orders; also tracked on `Usage`-only `EffectiveCost` to exclude one-off `Tax`/`Credit`/`Adjustment` items. |
| **Cost per GB Stored** | KPI | `Storage Usage EffectiveCost / Storage ConsumedQuantity` | Technical efficiency metric for usage rows with `ServiceCategory == 'Storage'` and `Unit == 'GB'`. |
| **Cost per 1M Tokens** | KPI | `(AI Usage EffectiveCost * 1,000,000) / AI ConsumedQuantity` | Technical efficiency metric for usage rows with `ServiceCategory == 'AI and Machine Learning'` and `Unit == 'Tokens'`. |
| **Tag Coverage %** | KPI | `(Tagged Usage EffectiveCost / Total Usage EffectiveCost) * 100` | Governance metric tracking cost-allocation readiness. |
| **Commitment Utilization %** | KPI | `(Used EffectiveCost / (Used + Unused EffectiveCost)) * 100` | Share of commitment amortized cost actively utilized vs. idle waste. |
| **Forecast Variance** | KPI | `(Forecasted Spend - Actual Spend) / Forecasted Spend` | Signed forecast bias; positive values indicate over-forecasting, negative values indicate under-forecasting. Report alongside error magnitude. |
| **Forecast Accuracy Rate** | KPI | `max(0, 1 - sum(abs(Forecast - Actual)) / sum(Actual))` | Holdout accuracy based on total absolute error relative to actual spend; zero when absolute error is at least total actual spend. |

`src/metrics.py` provides daily order unit economics, cost per resource unit, commitment utilization, and provider allocation calculations for dashboard and analysis workflows.
