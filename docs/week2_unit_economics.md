# Week 2 Unit Economics, Allocation & Commitment Waste Summary

## 1. Executive Unit Economics (Full Year 2026)

Generated from [`src/metrics.py`](../src/metrics.py) over `2,721` FOCUS rows and `17,611,744` customer orders:

- **Total `BilledCost` (Cash Invoiced):** `$816,785.78`
- **Total `EffectiveCost` (Amortized):** `$792,637.19` (`+$24,148.59` billed-vs-effective delta driven by upfront/monthly commitment purchases vs. daily amortization)
- **Usage-Only `EffectiveCost`:** `$772,999.59`
- **Cost per 1,000 Orders (All `EffectiveCost`):** `$45.01` (`$45.0062`)
- **Cost per 1,000 Orders (`Usage`-Only `EffectiveCost`):** `$43.89` (`$43.8911`)
- **Resource Efficiency:**
  - Storage: `$0.02283` per GB-day (`$212,829.43` across `9,323,146.04` GB-days)
  - AI Inference: `$850.00` per 1M tokens (`$135,533.16` across `159,450,750` tokens)

---

## 2. Monthly Unit Economics Trend

| Month | `BilledCost` | `EffectiveCost` | `Usage EffectiveCost` | Orders | All Cost / 1K Orders | Usage Cost / 1K Orders |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `2026-01` | `$208,771.22` | `$69,867.70` | `$63,367.70` | `1,319,538` | `$52.95` | `$48.02` |
| `2026-02` | `$49,471.08` | `$59,076.08` | `$57,626.08` | `1,222,713` | `$48.32` | `$47.13` |
| `2026-03` | `$54,837.37` | `$65,548.80` | `$64,098.80` | `1,370,590` | `$47.83` | `$46.77` |
| `2026-04` | `$53,119.50` | `$63,493.52` | `$62,043.52` | `1,364,761` | `$46.52` | `$45.46` |
| `2026-05` | `$55,314.07` | `$66,003.25` | `$64,553.25` | `1,439,866` | `$45.84` | `$44.83` |
| `2026-06` | `$53,982.73` | `$64,292.17` | `$62,842.17` | `1,434,921` | `$44.81` | `$43.79` |
| `2026-07` | `$56,056.77` | `$66,724.55` | `$65,274.55` | `1,511,622` | `$44.14` | `$43.18` |
| `2026-08` | `$53,924.37` | `$64,551.64` | `$65,601.64` | `1,548,980` | `$41.67` | `$42.35` |
| `2026-09` | `$61,951.31` | `$72,217.24` | `$71,079.64` | `1,532,613` | `$47.12` | `$46.38` |
| `2026-10` | `$56,697.23` | `$67,342.84` | `$65,892.84` | `1,585,348` | `$42.48` | `$41.56` |
| `2026-11` | `$54,994.94` | `$65,244.18` | `$63,794.18` | `1,586,421` | `$41.13` | `$40.21` |
| `2026-12` | `$57,665.19` | `$68,275.22` | `$66,825.22` | `1,694,371` | `$40.30` | `$39.44` |

- `Usage` Cost per 1,000 Orders improved from `$48.02` in January to `$39.44` in December as order volume scaled, interrupted only by the September S3 backfill spike (`$46.38`).

---

## 3. Multi-Cloud Spend, Team Allocation & Commitment Waste

| Cloud Provider | `Usage EffectiveCost` | Share % |
| :--- | ---: | ---: |
| `AWS` | `$499,834.22` | `64.66%` |
| `Microsoft` | `$137,632.21` | `17.80%` |
| `Google Cloud` | `$135,533.16` | `17.53%` |

| Team (`Tags.team`) | `Usage EffectiveCost` | Share % |
| :--- | ---: | ---: |
| `ml-research` | `$348,362.59` | `45.07%` |
| `data-eng` | `$149,399.79` | `19.33%` |
| `checkout` | `$138,065.74` | `17.86%` |
| `bi-analytics` | `$112,967.07` | `14.61%` |
| `Untagged` | `$24,204.40` | `3.13%` |

- **Commitment Reconciliation:** Overall utilization is `92.84%` (`$150,110.74` Used vs. `$11,584.26` Unused across `139` days starting `2026-08-15`). Post-downsizing AWS Savings Plan utilization is `79.67%`, leaving `$83.34/day` (`$30,419.10/yr` annualized run-rate) in idle capacity waste.
