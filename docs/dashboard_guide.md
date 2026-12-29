# Week 3 Interactive Streamlit Dashboard Guide

## 1. Launching the Dashboard

From the `finopsflow/` project root (after generating raw data and running ETL):

```powershell
.venv\Scripts\streamlit.exe run app.py
```

The UI entrypoint in [`app.py`](../app.py) loads `data/processed/focus_cleaned.parquet`, `data/processed/orders_cleaned.parquet`, and `data/processed/validation_report.csv` via `@st.cache_data`.

---

## 2. Sidebar Filters & Governance Status

All four tabs react dynamically to the sidebar controls:
- **Billing Date Range:** Date-range picker (`2026-01-01` to `2026-12-31` by default).
- **Cloud Providers:** Multiselect over `AWS`, `Google Cloud`, and `Microsoft`.
- **Teams (`Tags.team`):** Multiselect over tagged teams (`bi-analytics`, `checkout`, `data-eng`, `ml-research`, `platform`) plus `Untagged`.
- **FOCUS Quality Checks Metric:** Displays live validation status (`9/9 PASSED`) from `validation_report.csv`.
- **Empty-Filter Guard:** Displays an informative warning when a filter combination matches zero billing or order rows.

---

## 3. Four-Tab Dashboard Layout

| Tab | Key Visualizations & Tables | Interactive Controls & Exports |
| :--- | :--- | :--- |
| **1. Executive Overview & Unit Economics** | 5 executive KPI cards (`BilledCost`, `EffectiveCost`, Orders, Cost / 1K Orders all & Usage-only), 3 resource/reconciliation metrics, dual-panel `BilledCost` vs. `EffectiveCost` chart, Monthly Cost per 1K Orders trend | Expandable Monthly Unit Economics table + `finopsflow_monthly_unit_economics.csv` download |
| **2. Multi-Cloud & Allocation** | Stacked `Usage EffectiveCost` bar chart by provider & `ServiceCategory`, Tagging Governance Coverage gauge (`96.87%`), horizontal `Tags.team` allocation chart, Top Services table | Expandable 9-check FOCUS validation report viewer |
| **3. Anomaly & Waste Tracker** | Sub-account daily spend line chart with flagged anomaly markers, root-cause attribution table (`severity`, `driver_team`, `driver_job`, `top_service`, `top_resource`), `Used` vs. `Unused` commitment area chart | Z-score threshold slider (`2.0`–`5.0`), `SubAccountId` selector, `finopsflow_anomalies.csv` download |
| **4. Forecasting & Recommendations** | Actual vs. Holdout & Forward Forecast plot with 95% prediction band, holdout Model Evaluation table (`MAE`, `RMSE`, `MAPE`, Variance Rate, Accuracy), 3 prioritized recommendation cards | Holdout window (`30`–`120` days) & horizon (`14`–`90` days) sliders, insufficient-history guard, `finopsflow_forecast.csv` download |

---

## 4. Automated UI Test Verification

Dashboard layout, sidebar filters, sliders, CSV download buttons, and edge-case guards are verified by the `AppTest` suite in [`tests/test_app.py`](../tests/test_app.py).
