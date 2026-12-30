# FinOpsFlow: Cloud Cost Intelligence & Unit Economics Engine

## Overview

FinOpsFlow is a multi-cloud financial analytics and unit economics platform built on the **FinOps Open Cost and Usage Specification (FOCUS)**. It ingests normalized cloud billing data across AWS, Microsoft Azure, and Google Cloud, pairs amortized spend with business demand telemetry (`orders.csv`), detects cost anomalies, evaluates spend forecasts, and surfaces optimization insights in an interactive Streamlit dashboard.

## Project Structure

```text
finopsflow/
├── data/
│   ├── raw/                  # Raw FOCUS CSV & orders.csv
│   └── processed/            # Cleaned Parquet files & validation_report.csv
├── docs/
│   ├── data_dictionary.md       # FOCUS & business metric definitions
│   ├── week1_etl_summary.md     # ETL validation & tag governance summary
│   ├── week2_unit_economics.md  # Monthly unit economics & commitment waste
│   ├── week2_model_eval.md      # Anomaly attribution & forecast holdout results
│   ├── dashboard_guide.md       # 4-tab Streamlit UI & CSV export guide
│   └── project_report.md        # Final analytical report
├── src/
│   ├── __init__.py
│   ├── generate_data.py         # 365-day synthetic FOCUS + orders.csv generator
│   ├── etl.py                   # Cleaning, JSON tag parsing & FOCUS validation checks
│   ├── metrics.py               # Unit economics, commitment waste & allocation
│   └── models.py                # Z-score anomaly detection & spend forecasting
├── tests/
│   ├── test_week1_etl.py        # Week 1 generator & 9-check ETL validation tests
│   ├── test_week2_models.py     # Week 2 metrics, anomaly & forecasting tests
│   └── test_app.py              # Week 3 Streamlit AppTest dashboard suite
├── app.py                       # 4-tab interactive Streamlit dashboard
├── requirements.txt
└── README.md
```

## Architecture & Pipeline

1. **Data Generation / Ingestion (`src/generate_data.py`):** Produces a 365-day FOCUS-conformant multi-cloud billing dataset and paired daily business orders, with realistic commitment amortization, an August 15 fleet downsizing (unused Savings Plan capacity), and a 5-day September S3 replication spike.
2. **ETL & Validation (`src/etl.py`):** Normalizes empty strings to `NULL`, parses UTC timestamps and JSON `Tags`, runs 9 automated FOCUS accounting validation checks, and computes Tag Coverage %.
3. **FinOps & Unit Economics Engine (`src/metrics.py`):** Calculates Cost per 1,000 Orders (on `EffectiveCost` and `Usage`-only `EffectiveCost`), `Used` vs. `Unused` commitment waste, resource efficiency metrics (Cost per GB Stored, Cost per 1M Tokens), and multi-cloud spend breakdowns.
4. **Modeling (`src/models.py`):** Implements trailing 7-day Z-score anomaly detection (`z >= 3`) on `Usage` `EffectiveCost` and time-series spend forecasting evaluated via MAE, RMSE, MAPE, and Forecast Accuracy Rate.
5. **Interactive Dashboard (`app.py`):** 4-tab Streamlit UI for Executive Unit Economics, Multi-Cloud Allocation & Tag Governance, Anomaly & Waste Tracking, and Forecasting, with date/provider/team filters and CSV exports.

## Quick Start

```bash
python -m venv .venv
# On Windows PowerShell: .venv\Scripts\Activate.ps1
# On macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

python src/generate_data.py --output-dir data/raw
python src/etl.py --focus-csv data/raw/focus_billing_2026.csv --orders-csv data/raw/orders.csv --output-dir data/processed
streamlit run app.py
```

## Running Tests

```bash
python -m unittest discover -s tests -v
```
