"""
app.py — FinOpsFlow 4-Tab Interactive Streamlit Dashboard

Run:
    streamlit run app.py
"""

from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from src.metrics import (
    compute_commitment_waste,
    compute_daily_unit_economics,
    compute_executive_kpis,
    compute_monthly_unit_economics,
    compute_resource_efficiency,
    compute_spend_breakdown,
    compute_team_allocation,
    load_processed_data,
)
from src.models import (
    detect_spend_anomalies,
    forecast_daily_spend,
    generate_recommendations,
)

st.set_page_config(
    page_title="FinOpsFlow | Cloud Cost Intelligence & Unit Economics",
    page_icon="☁️",
    layout="wide",
    initial_sidebar_state="expanded",
)

PROCESSED_DIR = Path("data/processed")


@st.cache_data
def load_cached_data():
    focus_df, orders_df = load_processed_data(PROCESSED_DIR)
    val_path = PROCESSED_DIR / "validation_report.csv"
    val_df = pd.read_csv(val_path) if val_path.exists() else pd.DataFrame()
    return focus_df, orders_df, val_df


def main() -> None:
    if not (PROCESSED_DIR / "focus_cleaned.parquet").exists():
        st.error(
            "Processed Parquet files not found in `data/processed/`. "
            "Run `python src/generate_data.py` and `python src/etl.py` first."
        )
        st.stop()

    focus_df, orders_df, val_df = load_cached_data()

    # --- Sidebar Filters ---
    st.sidebar.title("☁️ FinOpsFlow")
    st.sidebar.caption("FOCUS-Conformant Multi-Cloud Analytics")

    min_date = focus_df["ChargeDate"].min().date()
    max_date = focus_df["ChargeDate"].max().date()
    date_range = st.sidebar.date_input(
        "Billing Date Range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
    )

    if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
        start_dt, end_dt = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1])
    else:
        start_dt, end_dt = pd.Timestamp(min_date), pd.Timestamp(max_date)

    all_providers = sorted(focus_df["ProviderName"].dropna().unique().tolist())
    selected_providers = st.sidebar.multiselect(
        "Cloud Providers",
        options=all_providers,
        default=all_providers,
    )

    team_series = focus_df["tag_team"].fillna("Untagged").astype(str)
    all_teams = sorted(team_series.unique().tolist())
    selected_teams = st.sidebar.multiselect(
        "Teams (Tags.team)",
        options=all_teams,
        default=all_teams,
    )

    filtered_focus = focus_df[
        (focus_df["ChargeDate"] >= start_dt)
        & (focus_df["ChargeDate"] <= end_dt)
        & (focus_df["ProviderName"].isin(selected_providers))
        & (team_series.isin(selected_teams))
    ].copy()

    filtered_orders = orders_df[
        (orders_df["order_date"] >= start_dt) & (orders_df["order_date"] <= end_dt)
    ].copy()

    if len(filtered_focus) == 0 or len(filtered_orders) == 0:
        st.warning("No data matches the selected filters. Please widen your date range or provider selection.")
        st.stop()

    if not val_df.empty:
        passed = int((val_df["status"] == "PASS").sum())
        total = len(val_df)
        st.sidebar.divider()
        st.sidebar.metric("FOCUS Quality Checks", f"{passed}/{total} PASSED")

    st.title("FinOpsFlow: Cloud Cost Intelligence & Unit Economics")
    st.markdown(
        "Unified **FOCUS** multi-cloud billing analytics pairing amortized `EffectiveCost` with daily business demand (`orders.csv`)."
    )

    tab1, tab2, tab3, tab4 = st.tabs([
        "1. Executive Overview & Unit Economics",
        "2. Multi-Cloud & Allocation",
        "3. Anomaly & Waste Tracker",
        "4. Forecasting & Recommendations",
    ])

    # =========================================================================
    # TAB 1: EXECUTIVE OVERVIEW & UNIT ECONOMICS
    # =========================================================================
    with tab1:
        kpis = compute_executive_kpis(filtered_focus, filtered_orders)
        eff_stats = compute_resource_efficiency(filtered_focus)
        daily_ue = compute_daily_unit_economics(filtered_focus, filtered_orders)
        monthly_ue = compute_monthly_unit_economics(filtered_focus, filtered_orders)

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Total BilledCost (Cash)", f"${kpis['total_billed_cost']:,.0f}")
        c2.metric("Total EffectiveCost (Amortized)", f"${kpis['total_effective_cost']:,.0f}")
        c3.metric("Total Orders", f"{kpis['total_orders']:,}")
        c4.metric(
            "Cost / 1K Orders (Effective)",
            f"${kpis['cost_per_1k_orders_all']:.2f}",
            help="All ChargeCategories EffectiveCost per 1,000 customer orders",
        )
        c5.metric(
            "Cost / 1K Orders (Usage-Only)",
            f"${kpis['cost_per_1k_orders_usage']:.2f}",
            help="Excludes one-off Tax, Credit, and Adjustment items",
        )

        st.divider()

        col_left, col_right = st.columns(2)
        with col_left:
            st.subheader("BilledCost vs. EffectiveCost (Why Amortization Matters)")
            fig_cash_vs_eff = make_subplots(
                rows=2,
                cols=1,
                shared_xaxes=True,
                vertical_spacing=0.08,
                subplot_titles=(
                    "Daily BilledCost (Spikes on Upfront Purchases & Taxes)",
                    "Daily EffectiveCost (Smooth Amortized Recognition)",
                ),
            )
            fig_cash_vs_eff.add_trace(
                go.Bar(
                    x=daily_ue["ChargeDate"],
                    y=daily_ue["billed_cost"],
                    name="BilledCost",
                    marker_color="#EF553B",
                ),
                row=1,
                col=1,
            )
            fig_cash_vs_eff.add_trace(
                go.Scatter(
                    x=daily_ue["ChargeDate"],
                    y=daily_ue["effective_cost"],
                    name="Total EffectiveCost",
                    line=dict(color="#636EFA", width=2),
                ),
                row=2,
                col=1,
            )
            fig_cash_vs_eff.add_trace(
                go.Scatter(
                    x=daily_ue["ChargeDate"],
                    y=daily_ue["usage_effective_cost"],
                    name="Usage EffectiveCost",
                    line=dict(color="#00CC96", width=2, dash="dot"),
                ),
                row=2,
                col=1,
            )
            fig_cash_vs_eff.update_layout(height=430, margin=dict(t=40, b=20, l=20, r=20), legend=dict(orientation="h", y=-0.12))
            st.plotly_chart(fig_cash_vs_eff, width="stretch")

        with col_right:
            st.subheader("Monthly Cost per 1,000 Orders Trend")
            fig_ue = go.Figure()
            fig_ue.add_trace(
                go.Bar(
                    x=monthly_ue["ChargeMonth"],
                    y=monthly_ue["orders"],
                    name="Monthly Orders",
                    yaxis="y2",
                    opacity=0.25,
                    marker_color="#AB63FA",
                )
            )
            fig_ue.add_trace(
                go.Scatter(
                    x=monthly_ue["ChargeMonth"],
                    y=monthly_ue["cost_per_1k_orders"],
                    name="All EffectiveCost / 1K Orders",
                    mode="lines+markers",
                    line=dict(color="#636EFA", width=2.5),
                )
            )
            fig_ue.add_trace(
                go.Scatter(
                    x=monthly_ue["ChargeMonth"],
                    y=monthly_ue["usage_cost_per_1k_orders"],
                    name="Usage-Only EffectiveCost / 1K Orders",
                    mode="lines+markers",
                    line=dict(color="#00CC96", width=2.5),
                )
            )
            fig_ue.update_layout(
                height=430,
                margin=dict(t=40, b=20, l=20, r=20),
                yaxis=dict(title="Cost per 1,000 Orders ($)"),
                yaxis2=dict(title="Orders", overlaying="y", side="right", showgrid=False),
                legend=dict(orientation="h", y=-0.15),
            )
            st.plotly_chart(fig_ue, width="stretch")

        r1, r2, r3 = st.columns(3)
        r1.metric("Storage Cost per GB-Day", f"${eff_stats['cost_per_gb_stored']:.5f}")
        r2.metric("AI Cost per 1M Tokens", f"${eff_stats['cost_per_1m_tokens']:.4f}")
        r3.metric("Billed vs. Effective Delta", f"${kpis['billed_vs_effective_delta']:,.2f}")

        with st.expander("View Monthly Unit Economics Table & Export CSV", expanded=False):
            st.dataframe(
                monthly_ue.assign(
                    billed_cost=lambda d: d["billed_cost"].map(lambda v: f"${v:,.2f}"),
                    effective_cost=lambda d: d["effective_cost"].map(lambda v: f"${v:,.2f}"),
                    usage_effective_cost=lambda d: d["usage_effective_cost"].map(lambda v: f"${v:,.2f}"),
                    orders=lambda d: d["orders"].map(lambda v: f"{int(v):,}"),
                    cost_per_1k_orders=lambda d: d["cost_per_1k_orders"].map(lambda v: f"${v:.2f}"),
                    usage_cost_per_1k_orders=lambda d: d["usage_cost_per_1k_orders"].map(lambda v: f"${v:.2f}"),
                ),
                width="stretch",
                hide_index=True,
            )
            st.download_button(
                label="Download Monthly Unit Economics (CSV)",
                data=monthly_ue.to_csv(index=False).encode("utf-8"),
                file_name="finopsflow_monthly_unit_economics.csv",
                mime="text/csv",
            )

    # =========================================================================
    # TAB 2: MULTI-CLOUD & ALLOCATION
    # =========================================================================
    with tab2:
        by_provider, by_category, by_service = compute_spend_breakdown(filtered_focus)
        by_team = compute_team_allocation(filtered_focus)
        kpis = compute_executive_kpis(filtered_focus, filtered_orders)

        col_p, col_g = st.columns([2, 1])
        with col_p:
            st.subheader("Usage EffectiveCost by Cloud Provider & Service Category")
            fig_cat = px.bar(
                by_category,
                x="ProviderName",
                y="effective_cost",
                color="ServiceCategory",
                barmode="stack",
                text_auto=".2s",
                labels={"effective_cost": "Usage EffectiveCost ($)", "ProviderName": "Cloud Provider"},
            )
            fig_cat.update_layout(height=390, margin=dict(t=20, b=20))
            st.plotly_chart(fig_cat, width="stretch")

        with col_g:
            st.subheader("Tagging Governance Coverage")
            fig_gauge = go.Figure(
                go.Indicator(
                    mode="gauge+number+delta",
                    value=kpis["tag_coverage_pct"],
                    number={"suffix": "%"},
                    delta={"reference": 100.0, "valueformat": ".2f"},
                    title={"text": "Tagged Usage EffectiveCost %"},
                    gauge={
                        "axis": {"range": [0, 100]},
                        "bar": {"color": "#00CC96"},
                        "steps": [
                            {"range": [0, 80], "color": "#FADBD8"},
                            {"range": [80, 95], "color": "#FCF3CF"},
                            {"range": [95, 100], "color": "#D4EFDF"},
                        ],
                        "threshold": {"line": {"color": "red", "width": 3}, "thickness": 0.75, "value": 98},
                    },
                )
            )
            fig_gauge.update_layout(height=300, margin=dict(t=40, b=10, l=20, r=20))
            st.plotly_chart(fig_gauge, width="stretch")
            st.caption(
                f"Untagged Usage Spend: **${kpis['untagged_usage_effective_cost']:,.2f}** "
                f"out of **${kpis['usage_effective_cost']:,.2f}**"
            )

        col_t1, col_t2 = st.columns(2)
        with col_t1:
            st.subheader("Spend Allocation by Team Tag (`Tags.team`)")
            fig_team = px.bar(
                by_team,
                x="effective_cost",
                y="team_label",
                orientation="h",
                color="team_label",
                text=by_team["share_pct"].map(lambda x: f"{x:.1f}%"),
                labels={"effective_cost": "Usage EffectiveCost ($)", "team_label": "Team"},
            )
            fig_team.update_layout(showlegend=False, height=340, yaxis=dict(categoryorder="total ascending"))
            st.plotly_chart(fig_team, width="stretch")

        with col_t2:
            st.subheader("Top Services by Usage EffectiveCost")
            st.dataframe(
                by_service.assign(
                    effective_cost=lambda d: d["effective_cost"].map(lambda v: f"${v:,.2f}"),
                    billed_cost=lambda d: d["billed_cost"].map(lambda v: f"${v:,.2f}"),
                    share_pct=lambda d: d["share_pct"].map(lambda v: f"{v:.2f}%"),
                ),
                width="stretch",
                hide_index=True,
                height=340,
            )

        if not val_df.empty:
            with st.expander("View Automated FOCUS Accounting Validation Report (9 Checks)", expanded=False):
                st.dataframe(val_df, width="stretch", hide_index=True)

    # =========================================================================
    # TAB 3: ANOMALY & WASTE TRACKER
    # =========================================================================
    with tab3:
        z_thresh = st.slider("Z-Score Anomaly Threshold", min_value=2.0, max_value=5.0, value=3.0, step=0.25)
        daily_sub, anomalies_df = detect_spend_anomalies(filtered_focus, window_days=7, z_threshold=z_thresh)
        comm_daily, comm_summary = compute_commitment_waste(filtered_focus)

        st.subheader("SubAccount Daily Spend & Trailing 7-Day Z-Score Anomalies")
        subaccounts = sorted(daily_sub["SubAccountId"].unique().tolist())
        selected_sub = st.selectbox("Inspect SubAccountId", options=["All SubAccounts"] + subaccounts)

        plot_sub = daily_sub if selected_sub == "All SubAccounts" else daily_sub[daily_sub["SubAccountId"] == selected_sub]
        fig_anom = px.line(
            plot_sub,
            x="ChargeDate",
            y="daily_cost",
            color="SubAccountName",
            labels={"daily_cost": "Daily Usage EffectiveCost ($)"},
        )
        anom_pts = plot_sub[plot_sub["is_anomaly"]]
        if len(anom_pts) > 0:
            fig_anom.add_trace(
                go.Scatter(
                    x=anom_pts["ChargeDate"],
                    y=anom_pts["daily_cost"],
                    mode="markers",
                    name=f"Anomaly (Z >= {z_thresh})",
                    marker=dict(color="red", size=11, symbol="diamond"),
                )
            )
        fig_anom.update_layout(height=380, margin=dict(t=20, b=20))
        st.plotly_chart(fig_anom, width="stretch")

        st.subheader(f"Flagged Anomalies & Tag Root-Cause Attribution ({len(anomalies_df)} found)")
        if len(anomalies_df) > 0:
            disp_cols = [
                "ChargeDate",
                "severity",
                "ProviderName",
                "SubAccountId",
                "SubAccountName",
                "daily_cost",
                "trailing_mean",
                "z_score",
                "excess_spend",
                "driver_team",
                "driver_job",
                "top_service",
                "top_resource",
            ]
            st.dataframe(
                anomalies_df[disp_cols].assign(
                    ChargeDate=lambda d: d["ChargeDate"].dt.strftime("%Y-%m-%d"),
                    daily_cost=lambda d: d["daily_cost"].map(lambda v: f"${v:,.2f}"),
                    trailing_mean=lambda d: d["trailing_mean"].map(lambda v: f"${v:,.2f}"),
                    z_score=lambda d: d["z_score"].map(lambda v: f"{v:.2f}"),
                    excess_spend=lambda d: d["excess_spend"].map(lambda v: f"${v:,.2f}"),
                ),
                width="stretch",
                hide_index=True,
            )
            st.download_button(
                label="Download Flagged Anomalies (CSV)",
                data=anomalies_df[disp_cols].to_csv(index=False).encode("utf-8"),
                file_name="finopsflow_anomalies.csv",
                mime="text/csv",
            )
        else:
            st.info("No anomalies exceed the selected Z-score threshold.")

        st.divider()
        st.subheader("Commitment Utilization & Unused Capacity Waste")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Overall Commitment Utilization", f"{comm_summary['overall_utilization_pct']:.2f}%")
        m2.metric("Total Unused Waste (Observed)", f"${comm_summary['unused_effective_cost']:,.2f}")
        m3.metric("Post-Downsize Daily Waste", f"${comm_summary['avg_daily_waste_usd']:.2f}/day")
        m4.metric("Annualized Waste Run-Rate", f"${comm_summary['annualized_waste_run_rate_usd']:,.2f}/yr")

        comm_agg = (
            comm_daily.groupby("ChargeDate", as_index=False)
            .agg(Used=("Used", "sum"), Unused=("Unused", "sum"))
        )
        fig_comm = go.Figure()
        fig_comm.add_trace(go.Scatter(x=comm_agg["ChargeDate"], y=comm_agg["Used"], stackgroup="one", name="Used Commitment", line=dict(color="#00CC96")))
        fig_comm.add_trace(go.Scatter(x=comm_agg["ChargeDate"], y=comm_agg["Unused"], stackgroup="one", name="Unused Waste", line=dict(color="#EF553B")))
        fig_comm.update_layout(height=340, yaxis_title="Daily Amortized Cost ($)", margin=dict(t=20, b=20))
        st.plotly_chart(fig_comm, width="stretch")

    # =========================================================================
    # TAB 4: FORECASTING & RECOMMENDATIONS
    # =========================================================================
    with tab4:
        col_s1, col_s2 = st.columns(2)
        with col_s1:
            test_days = st.slider("Holdout Evaluation Window (Days)", min_value=30, max_value=120, value=60, step=15)
        with col_s2:
            horizon_days = st.slider("Forward Forecast Horizon (Days)", min_value=14, max_value=90, value=30, step=7)

        usage_days = int(
            filtered_focus.loc[filtered_focus["ChargeCategory"] == "Usage", "ChargeDate"].nunique()
        )
        if usage_days < max(35, test_days + 14):
            st.info(
                f"Selected filters contain only {usage_days} day(s) of Usage spend. "
                "Widen the date range, provider, or team filters to run holdout forecasting."
            )
        else:
            eval_df, holdout_df, future_df = forecast_daily_spend(
                filtered_focus, test_days=test_days, horizon_days=horizon_days
            )
            recs = generate_recommendations(filtered_focus, filtered_orders)

            st.subheader("Daily Usage EffectiveCost: Actual vs. Holdout & Forward Forecast")
            fig_fc = go.Figure()
            fig_fc.add_trace(
                go.Scatter(
                    x=holdout_df["ChargeDate"],
                    y=holdout_df["actual_spend"],
                    name="Actual Usage Spend",
                    line=dict(color="#636EFA", width=1.8),
                )
            )
            holdout_only = holdout_df[holdout_df["split"] == "Holdout"]
            fig_fc.add_trace(
                go.Scatter(
                    x=holdout_only["ChargeDate"],
                    y=holdout_only["best_forecast"],
                    name=f"Holdout Prediction ({holdout_only['best_model_name'].iloc[0]})",
                    line=dict(color="#FFA15A", width=2.2, dash="dash"),
                )
            )
            fig_fc.add_trace(
                go.Scatter(
                    x=future_df["ChargeDate"],
                    y=future_df["forecast_spend"],
                    name=f"{horizon_days}-Day Forward Forecast",
                    line=dict(color="#00CC96", width=2.5),
                )
            )
            fig_fc.add_trace(
                go.Scatter(
                    x=pd.concat([future_df["ChargeDate"], future_df["ChargeDate"][::-1]]),
                    y=pd.concat([future_df["upper_95"], future_df["lower_95"][::-1]]),
                    fill="toself",
                    fillcolor="rgba(0, 204, 150, 0.15)",
                    line=dict(color="rgba(255,255,255,0)"),
                    hoverinfo="skip",
                    name="95% Prediction Band",
                )
            )
            fig_fc.update_layout(height=400, yaxis_title="Daily Usage EffectiveCost ($)", margin=dict(t=20, b=20))
            st.plotly_chart(fig_fc, width="stretch")

            st.subheader("Model Evaluation Results (Holdout Window)")
            st.dataframe(
                eval_df.assign(
                    mae=lambda d: d["mae"].map(lambda v: f"${v:,.2f}"),
                    rmse=lambda d: d["rmse"].map(lambda v: f"${v:,.2f}"),
                    mape_pct=lambda d: d["mape_pct"].map(lambda v: f"{v:.2f}%"),
                    forecast_variance_rate_pct=lambda d: d["forecast_variance_rate_pct"].map(lambda v: f"{v:+.2f}%"),
                    forecast_accuracy_pct=lambda d: d["forecast_accuracy_pct"].map(lambda v: f"{v:.2f}%"),
                    holdout_actual_total=lambda d: d["holdout_actual_total"].map(lambda v: f"${v:,.2f}"),
                    holdout_forecast_total=lambda d: d["holdout_forecast_total"].map(lambda v: f"${v:,.2f}"),
                ),
                width="stretch",
                hide_index=True,
            )
            st.download_button(
                label="Download Forward Spend Forecast (CSV)",
                data=future_df.to_csv(index=False).encode("utf-8"),
                file_name="finopsflow_forecast.csv",
                mime="text/csv",
            )

            st.divider()
            st.subheader("Quantified FinOps Optimization Recommendations")
            for rec in recs:
                with st.container(border=True):
                    st.markdown(f"**[{rec['priority']} Priority · {rec['category']}] {rec['title']}**")
                    st.write(rec["finding"])
                    st.caption(
                        f"**Estimated Financial Impact:** ${rec['estimated_annual_impact_usd']:,.2f} · "
                        f"**Recommended Action:** {rec['action']}"
                    )


if __name__ == "__main__":
    main()
