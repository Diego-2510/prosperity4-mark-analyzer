#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from analysis import (
    AnalyzerError,
    build_mark_flow,
    compute_summary,
    filter_active_flow,
    load_dataset,
)

st.set_page_config(
    page_title=("Prosperity 4 - Mark Analyzer"),
    page_icon="📈",
    layout="wide",
)


@st.cache_data(show_spinner=("Loading CSVs..."))
def load_dashboard_data(
    data_dir: str,
) -> tuple[
    pd.DataFrame,
    pd.DataFrame,
]:
    dataset = load_dataset(data_dir)

    return (
        build_mark_flow(dataset.trades),
        dataset.prices,
    )


st.sidebar.title("Settings")

data_dir = st.sidebar.text_input(
    "CSV folder",
    value=".",
)

min_trades = st.sidebar.slider(
    "Min. trades per (Mark, Symbol)",
    1,
    50,
    3,
)

try:
    flow, prices = load_dashboard_data(data_dir)
except AnalyzerError as exc:
    st.error(str(exc))

    st.stop()

st.title("Prosperity 4 - Mark Counterparty Analyzer")

st.caption(
    "Descriptive analysis of "
    "observed Round-4 counterparty "
    "flow. Behavior labels are "
    "heuristics, not evidence of "
    "profitability or informed trading."
)

if flow.empty:
    st.warning("Trade files loaded successfully, but no Mark counterparties were found.")

    st.stop()

all_symbols = sorted(flow["symbol"].unique())

all_marks = sorted(flow["mark"].unique())

selected_symbols = st.sidebar.multiselect(
    "Symbols",
    all_symbols,
    default=all_symbols,
)

selected_marks = st.sidebar.multiselect(
    "Marks",
    all_marks,
    default=all_marks,
)

day_min = int(flow["day"].min())

day_max = int(flow["day"].max())

if day_min == day_max:
    day_range = (
        day_min,
        day_max,
    )

    st.sidebar.caption(f"Day: {day_min}")
else:
    day_range = st.sidebar.slider(
        "Days",
        day_min,
        day_max,
        (
            day_min,
            day_max,
        ),
    )

show_mid = st.sidebar.checkbox(
    "Show mid-price overlay",
    value=True,
)

log_y = st.sidebar.checkbox(
    "Logarithmic Y-axis",
    value=False,
)

filtered = flow[
    flow["symbol"].isin(selected_symbols)
    & flow["mark"].isin(selected_marks)
    & flow["day"].between(*day_range)
].copy()

filtered = filter_active_flow(
    filtered,
    min_trades,
)

summary = compute_summary(
    filtered,
    min_trades=1,
)

c1, c2, c3, c4 = st.columns(4)

c1.metric(
    "Observed Mark-side rows",
    f"{len(filtered):,}",
)

c2.metric(
    "Active Marks",
    filtered["mark"].nunique(),
)

c3.metric(
    "Symbols",
    filtered["symbol"].nunique(),
)

c4.metric(
    "Active pairs",
    len(summary),
)

if filtered.empty:
    st.warning("No observations match the current filters.")

    st.stop()

tab1, tab2, tab3, tab4 = st.tabs(
    [
        "Tactics per Symbol",
        "Net Quantity Heatmap",
        "Cumulative Net Quantity",
        "Summary Table",
    ]
)

with tab1:
    symbol = st.selectbox(
        "Select symbol",
        sorted(filtered["symbol"].unique()),
    )

    subset = filtered[filtered["symbol"] == symbol]

    fig = go.Figure()

    if show_mid and not prices.empty:
        price_subset = prices[
            (prices["product"].astype(str) == symbol) & prices["day"].between(*day_range)
        ][
            [
                "t_global",
                "mid_price",
            ]
        ].dropna()

        if not price_subset.empty:
            fig.add_trace(
                go.Scatter(
                    x=price_subset["t_global"],
                    y=price_subset["mid_price"],
                    mode="lines",
                    name="mid",
                    line={
                        "color": "grey",
                        "width": 1,
                    },
                    opacity=0.6,
                    hovertemplate=("t=%{x}<br>mid=%{y}<extra></extra>"),
                )
            )

    palette = px.colors.qualitative.Dark24

    for index, mark in enumerate(sorted(subset["mark"].unique())):
        color = palette[index % len(palette)]

        for (
            side_label,
            marker_symbol,
        ) in (
            (
                "BUY",
                "triangle-up",
            ),
            (
                "SELL",
                "triangle-down",
            ),
        ):
            side_data = subset[(subset["mark"] == mark) & (subset["side_label"] == side_label)]

            if side_data.empty:
                continue

            fig.add_trace(
                go.Scatter(
                    x=side_data["t_global"],
                    y=side_data["price"],
                    mode="markers",
                    name=(f"{mark} {side_label}"),
                    marker={
                        "color": color,
                        "symbol": (marker_symbol),
                        "size": 8,
                        "line": {
                            "color": "black",
                            "width": 0.3,
                        },
                    },
                    customdata=(
                        np.stack(
                            [
                                side_data["quantity"],
                                side_data["day"],
                            ],
                            axis=-1,
                        )
                    ),
                    hovertemplate=(
                        f"{mark} "
                        f"{side_label}"
                        "<br>t=%{x}"
                        "<br>price=%{y}"
                        "<br>qty="
                        "%{customdata[0]}"
                        "<br>day="
                        "%{customdata[1]}"
                        "<extra></extra>"
                    ),
                )
            )

    fig.update_layout(
        title=(f"Observed Mark flow on {symbol}"),
        xaxis_title=("Global timestamp (day x 1e6 + timestamp)"),
        yaxis_title="Price",
        yaxis_type=("log" if log_y else "linear"),
        height=650,
        hovermode="closest",
        legend={
            "orientation": "v",
            "x": 1.02,
            "y": 1,
        },
        dragmode="zoom",
    )

    st.plotly_chart(
        fig,
        use_container_width=True,
    )

with tab2:
    pivot = summary.pivot_table(
        index="mark",
        columns="symbol",
        values="net_qty",
        fill_value=0,
    )

    vmax = max(
        float(np.abs(pivot.values).max()),
        1.0,
    )

    heatmap = px.imshow(
        pivot.values,
        x=list(pivot.columns),
        y=list(pivot.index),
        color_continuous_scale=("RdBu_r"),
        zmin=-vmax,
        zmax=vmax,
        text_auto=True,
        aspect="auto",
        labels={
            "x": "Symbol",
            "y": "Mark",
            "color": ("Net quantity"),
        },
    )

    heatmap.update_layout(
        title=("Observed net quantity (Buy - Sell) per Mark x Symbol"),
        height=max(
            350,
            55 * pivot.shape[0],
        ),
    )

    st.plotly_chart(
        heatmap,
        use_container_width=True,
    )

with tab3:
    per_symbol = st.checkbox(
        "Filter by single symbol",
        value=False,
    )

    if per_symbol:
        selected = st.selectbox(
            "Symbol",
            sorted(filtered["symbol"].unique()),
            key="cumulative_symbol",
        )

        cumulative_source = filtered[filtered["symbol"] == selected].copy()
    else:
        cumulative_source = filtered.copy()

    cumulative_source = cumulative_source.sort_values("t_global")

    cumulative_source["cum"] = cumulative_source.groupby("mark")["signed_qty"].cumsum()

    cumulative = px.line(
        cumulative_source,
        x="t_global",
        y="cum",
        color="mark",
        title=("Cumulative observed net quantity per Mark"),
        labels={
            "t_global": ("Global timestamp"),
            "cum": ("Cumulative signed quantity"),
        },
    )

    cumulative.add_hline(
        y=0,
        line_color="black",
        line_width=0.5,
    )

    cumulative.update_layout(
        height=600,
        hovermode="x unified",
    )

    st.plotly_chart(
        cumulative,
        use_container_width=True,
    )

with tab4:
    role_filter = st.multiselect(
        "Filter by behavior label",
        sorted(summary["behavior_label"].unique()),
        default=sorted(summary["behavior_label"].unique()),
    )

    visible_summary = summary[summary["behavior_label"].isin(role_filter)]

    st.dataframe(
        visible_summary,
        use_container_width=True,
        height=600,
    )

    st.download_button(
        "Download summary as CSV",
        visible_summary.to_csv(index=False).encode("utf-8"),
        file_name=("mark_behavior_summary.csv"),
        mime="text/csv",
    )

st.sidebar.divider()

st.sidebar.caption(f"Data directory: {Path(data_dir).expanduser()}")
