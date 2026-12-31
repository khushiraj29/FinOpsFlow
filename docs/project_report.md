# FinOpsFlow Analytical Project Report

## 1. Executive Summary

FinOpsFlow unifies a **365-day (2026-01-01 to 2026-12-31)** multi-cloud billing dataset (**2,721 FOCUS rows**) across **AWS**, **Microsoft Azure**, and **Google Cloud** with paired daily business demand telemetry (**365 rows** totaling **17,611,744 customer orders**).

Key executive metrics across the full 2026 dataset:
- **Total BilledCost (Cash Invoiced):** `$816,785.78`
- **Total EffectiveCost (Amortized):** `$792,637.19` (`$24,148.59` lower than cash billed due to upfront/monthly commitment purchases vs. daily amortization and non-usage accounting items)
- **Usage-Only EffectiveCost:** `$772,999.59`
- **Unit Economics — Cost per 1,000 Orders:**
  - All Categories (`EffectiveCost`): **`$45.01`** (`45.0062`)
  - Usage-Only (`EffectiveCost`): **`$43.89`** (`43.8911`)
- **Resource Efficiency:**
  - Storage: **`$0.02283` per GB-day**
  - AI Inference: **`$850.00` per 1M tokens**

---

## 2. Data Quality & FOCUS Validation Results

All **9 automated FOCUS accounting and schema validation checks** in [`src/etl.py`](../src/etl.py) passed (`9/9 PASSED`), as recorded locally in `data/processed/validation_report.csv`:

| Check | Scope Checked | Failed Rows | Status |
| :--- | :---: | :---: | :---: |
| `required_columns_present` | 12 columns | 0 | PASS |
| `purchase_effective_cost_zero` | 13 rows | 0 | PASS |
| `tax_credit_adj_billed_equals_effective` | 14 rows | 0 | PASS |
| `commitment_usage_billed_cost_zero` | 869 rows | 0 | PASS |
| `commitment_status_valid_domain` | 2,721 rows | 0 | PASS |
| `usage_effective_cost_non_negative` | 2,694 rows | 0 | PASS |
| `gcp_credits_reconciled` | 365 rows | 0 | PASS |
| `charge_period_valid_order` | 2,721 rows | 0 | PASS |
| `orders_coverage_complete` | 365 days | 0 | PASS |

**Tag Governance:** **Tag Coverage is `96.87%`** (`$748,795.19` tagged out of `$772,999.59` Usage EffectiveCost), leaving **`$24,204.40` (`3.13%`) untagged** across periodic untagged Azure Synapse rows and post-downsizing `Unused` AWS Savings Plan rows.

---

## 3. Multi-Cloud Spend & Team Allocation

### Usage EffectiveCost by Cloud Provider
| Provider | Usage EffectiveCost | Share % |
| :--- | ---: | ---: |
| **AWS** | `$499,834.22` | `64.66%` |
| **Microsoft** | `$137,632.21` | `17.80%` |
| **Google Cloud** | `$135,533.16` | `17.53%` |

### Spend Allocation by `Tags.team`
| Team | Usage EffectiveCost | Share % |
| :--- | ---: | ---: |
| `ml-research` | `$348,362.59` | `45.07%` |
| `data-eng` | `$149,399.79` | `19.33%` |
| `checkout` | `$138,065.74` | `17.86%` |
| `bi-analytics` | `$112,967.07` | `14.61%` |
| `Untagged` | `$24,204.40` | `3.13%` |

---

## 4. Anomaly Detection & Commitment Waste Findings

### A. Trailing 7-Day Z-Score Anomaly Detection (`z >= 3.0`)
- Detected **24** statistical anomaly days across sub-accounts over the year (`z >= 3.0`), led by **5 consecutive critical spike days from September 14–18, 2026** in AWS sub-account `100000000102` (`ml-sandbox`):
  - **2026-09-14:** `$943.97` vs. `$571.28` trailing mean (`z = 13.27`)
  - **2026-09-15:** `$1,277.28` vs. `$624.83` trailing mean (`z = 4.55`)
  - **2026-09-16:** `$1,698.66` vs. `$722.96` trailing mean (`z = 3.45`)
  - **2026-09-17:** `$2,535.43` vs. `$879.39` trailing mean (`z = 3.63`)
  - **2026-09-18:** `$3,855.81` vs. `$1,165.87` trailing mean (`z = 3.63`)
- **Root-Cause Tag Attribution:** Resource-level baseline delta ranking attributes all 5 spike days to `Amazon S3` (`s3-ml-embeddings-replica` in `us-west-2`), tagged **`team=ml-research`**, **`job=embedding-backfill`**, generating **`$6,346.81`** in excess spend above the trailing 7-day baseline.

### B. Commitment Reconciliation (`Used` vs. `Unused`)
- Total Commitment Amortized Spend: **`$161,695.00`** (`$150,110.74` Used / `$11,584.26` Unused)
- Overall Commitment Utilization: **`92.84%`**
- Starting **2026-08-15** (139 days observed through 2026-12-31), the AWS Savings Plan dropped to **`79.67%`** utilization (**`20.33%` unused**), wasting **`$83.34/day`** (`$30,419.10/year` annualized run-rate).

---

## 5. Spend Forecasting Model Evaluation (60-Day Holdout)

Models were trained on daily `Usage` `EffectiveCost` (with 98th-percentile outlier clipping on training data so transient incidents do not distort recurring baselines) and evaluated on a **60-day holdout window** (`$128,466.07` actual total spend):

| Model | MAE | RMSE | MAPE | Forecast Variance Rate | Forecast Accuracy (`100 - MAPE`) | Holdout Forecast Total |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Ridge Regression (Calendar + Trend)** | `$30.56` | `$37.99` | `1.43%` | `+0.02%` | **`98.57%`** | `$128,492.82` |
| **Gradient Boosting (Robust Trend)** | `$32.49` | `$40.85` | `1.52%` | `-0.18%` | `98.48%` | `$128,237.11` |

Using the best-performing model (`Ridge Regression (Calendar + Trend)`) refitted on the full 365-day history, projected spend for the next **30 days** is **`$64,623.73`** (**`$2,154.12/day`** average).

---

## 6. Prioritized FinOps Recommendations

1. **[High · Commitment Optimization]** Rightsize or reallocate idle AWS Savings Plan capacity (`$83.34/day` waste since `2026-08-15`, **`$30,419.10/yr`** annualized run-rate) by shifting eligible on-demand compute into the covered account family or rebalancing convertible commitments at renewal.
2. **[High · Anomaly Remediation]** Remediate `ml-research` / `embedding-backfill` cross-region S3 replication spikes (**`$6,346.81`** excess spend across Sept 14–18) with lifecycle expiration policies, budget alerts on `ml-sandbox`, and pre-run backfill cost checks.
3. **[Medium · Tag Governance]** Close the **`$24,204.40` (`3.13%`)** untagged `Usage` gap by enforcing mandatory `team`, `job`, and `env` tags via cloud policy-as-code and allocating shared unused commitment costs proportionally.
