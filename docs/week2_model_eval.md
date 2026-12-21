# Week 2 Anomaly Attribution & Spend Forecast Evaluation

## 1. Trailing 7-Day Z-Score Anomaly Detection (`z >= 3.0`)

Running [`src/models.py`](../src/models.py) across `Usage` `EffectiveCost` grouped by `SubAccountId` (with a trailing 7-day baseline excluding the current day) flagged **24** statistical anomaly days overall, led by **5 consecutive critical spike days** in AWS sub-account `100000000102` (`ml-sandbox`):

| ChargeDate | SubAccountId | Daily Spend | Trailing 7D Mean | Z-Score | Driver Team | Driver Job | Top Service |
| :--- | :--- | ---: | ---: | ---: | :--- | :--- | :--- |
| `2026-09-14` | `100000000102` | `$943.97` | `$571.28` | `13.27` | `ml-research` | `embedding-backfill` | `Amazon S3` |
| `2026-09-15` | `100000000102` | `$1,277.28` | `$624.83` | `4.55` | `ml-research` | `embedding-backfill` | `Amazon S3` |
| `2026-09-16` | `100000000102` | `$1,698.66` | `$722.96` | `3.45` | `ml-research` | `embedding-backfill` | `Amazon S3` |
| `2026-09-17` | `100000000102` | `$2,535.43` | `$879.39` | `3.63` | `ml-research` | `embedding-backfill` | `Amazon S3` |
| `2026-09-18` | `100000000102` | `$3,855.81` | `$1,165.87` | `3.63` | `ml-research` | `embedding-backfill` | `Amazon S3` |

- **Total Critical Spike Excess Spend (Sept 14–18):** **`$6,346.81`** above the trailing 7-day baseline, attributed via resource-level baseline delta ranking to `s3-ml-embeddings-replica`.

---

## 2. 60-Day Holdout Spend Forecast Evaluation

Both models were trained on daily `Usage` `EffectiveCost` (with 98th-percentile training outlier clipping to prevent transient backfill spikes from skewing recurring baselines) and evaluated on a **60-day holdout window** (`$128,466.07` actual total spend):

| Model | MAE | RMSE | MAPE | Forecast Variance Rate | Forecast Accuracy (`100 - MAPE`) | Holdout Forecast Total |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Ridge Regression (Calendar + Trend)** | `$30.56` | `$37.99` | `1.43%` | `+0.02%` | **`98.57%`** | `$128,492.82` |
| **Gradient Boosting (Robust Trend)** | `$32.49` | `$40.85` | `1.52%` | `-0.18%` | `98.48%` | `$128,237.11` |

- **30-Day Forward Projection (`Ridge Regression (Calendar + Trend)`):** **`$64,623.73`** total (**`$2,154.12/day`** average).

---

## 3. Quantified Optimization Recommendations

1. **[High · Commitment Optimization]** Rightsize or reallocate idle AWS Savings Plan capacity (`79.7%` utilization since `2026-08-15`, **`$83.34/day`** waste; **`$11,584.26`** observed YTD; **`$30,419.10/yr`** annualized run-rate).
2. **[High · Anomaly Remediation]** Investigate `ml-research` / `embedding-backfill` S3 cross-region replication spikes (**`$6,346.81`** excess spend across 5 critical spike days) and enforce lifecycle rules + budget alerts.
3. **[Medium · Tag Governance]** Close the **`$24,204.40`** (`3.13%`) untagged `Usage` gap (`96.87%` current Tag Coverage) via mandatory `team`, `job`, and `env` tagging policies.
