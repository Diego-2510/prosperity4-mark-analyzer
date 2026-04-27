#!/usr/bin/env python3
"""
IMC Prosperity 4 - Round 4: Interactive Mark Counterparty Dashboard
===================================================================
Streamlit UI for exploring Mark trading tactics with zoom/pan.

Start:
    pip install -r requirements.txt
    streamlit run dashboard.py
"""

from __future__ import annotations
import glob, os
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ---------------------------------------------------------------
# Page config
# ---------------------------------------------------------------
st.set_page_config(
    page_title="Prosperity 4 – Mark Analyzer",
    page_icon="📈",
    layout="wide",
)

# ---------------------------------------------------------------
# Data loading (cached)
# ---------------------------------------------------------------
@st.cache_data(show_spinner="Loading CSVs…")
def load_data(data_dir: str):
    trade_files = sorted(glob.glob(os.path.join(data_dir, "trades_round_4_day_*.csv")))
    price_files = sorted(glob.glob(os.path.join(data_dir, "prices_round_4_day_*.csv")))
    if not trade_files:
        return pd.DataFrame(), pd.DataFrame()

    def _read(files):
        frames = []
        for f in files:
            df = pd.read_csv(f, sep=";")
            digits = "".join(ch for ch in os.path.basename(f).split("day_")[1] if ch.isdigit())
            day = int(digits[:1]) if digits else 0
            df["day"] = day
            df["t_global"] = df["day"] * 1_000_000 + df["timestamp"]
            frames.append(df)
        return pd.concat(frames, ignore_index=True).sort_values("t_global")

    return _read(trade_files), (_read(price_files) if price_files else pd.DataFrame())


def build_long(trades: pd.DataFrame) -> pd.DataFrame:
    buy  = trades.rename(columns={"buyer":  "mark"}).assign(side=+1)
    sell = trades.rename(columns={"seller": "mark"}).assign(side=-1)
    cols = ["t_global", "day", "timestamp", "mark", "symbol", "price", "quantity", "side"]
    long = pd.concat([buy[cols], sell[cols]], ignore_index=True)
    long = long[long["mark"].astype(str).str.startswith("Mark")].copy()
    long["signed_qty"] = long["side"] * long["quantity"]
    long["side_label"] = long["side"].map({1: "BUY", -1: "SELL"})
    return long


def tactic_stats(g: pd.DataFrame) -> pd.Series:
    buys, sells = g[g["side"] == 1], g[g["side"] == -1]
    avg_b = (buys ["price"] * buys ["quantity"]).sum() / max(buys ["quantity"].sum(), 1)
    avg_s = (sells["price"] * sells["quantity"]).sum() / max(sells["quantity"].sum(), 1)
    return pd.Series({
        "n_trades":     len(g),
        "buy_vol":      int(buys ["quantity"].sum()),
        "sell_vol":     int(sells["quantity"].sum()),
        "net_qty":      int(g["signed_qty"].sum()),
        "avg_buy_px":   round(float(avg_b), 2),
        "avg_sell_px":  round(float(avg_s), 2),
        "edge_per_lot": round(float(avg_s - avg_b), 2),
    })


def classify(row: pd.Series) -> str:
    tot = row["buy_vol"] + row["sell_vol"]
    if tot == 0: return "Inactive"
    if row["edge_per_lot"] > 1 and row["buy_vol"] > 0 and row["sell_vol"] > 0:
        return "MarketMaker"
    if row["net_qty"] >  0.6 * tot: return "Accumulator (Long-Bias)"
    if row["net_qty"] < -0.6 * tot: return "Distributor (Short-Bias)"
    return "Opportunistic"


# ---------------------------------------------------------------
# Sidebar – Controls
# ---------------------------------------------------------------
st.sidebar.title("⚙️ Settings")

data_dir = st.sidebar.text_input("CSV folder", value=".")
min_trades = st.sidebar.slider("Min. trades per (Mark, Symbol)", 1, 50, 3)

trades, prices = load_data(data_dir)

if trades.empty:
    st.error(f"No `trades_round_4_day_*.csv` files found in `{os.path.abspath(data_dir)}`.")
    st.stop()

long = build_long(trades)

all_symbols = sorted(long["symbol"].unique())
all_marks   = sorted(long["mark"].unique())

selected_symbols = st.sidebar.multiselect(
    "Symbols", all_symbols, default=all_symbols
)
selected_marks = st.sidebar.multiselect(
    "Marks", all_marks, default=all_marks
)

day_min, day_max = int(long["day"].min()), int(long["day"].max())
day_range = st.sidebar.slider("Days", day_min, day_max, (day_min, day_max))

show_mid = st.sidebar.checkbox("Show mid-price overlay", value=True)
log_y    = st.sidebar.checkbox("Logarithmic Y-axis", value=False)

# ---------------------------------------------------------------
# Filter
# ---------------------------------------------------------------
f = long[
    long["symbol"].isin(selected_symbols) &
    long["mark"].isin(selected_marks) &
    long["day"].between(*day_range)
]

counts = f.groupby(["mark", "symbol"]).size().rename("n_trades").reset_index()
active = counts[counts["n_trades"] >= min_trades]
f = f.merge(active[["mark", "symbol"]], on=["mark", "symbol"])

# ---------------------------------------------------------------
# Header / KPIs
# ---------------------------------------------------------------
st.title("📈 Prosperity 4 – Mark Counterparty Dashboard")
st.caption("Round 4 · Protein Snackpacks · Velvetfruit Extract · VEV Vouchers")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Trades (filtered)",          f"{len(f):,}")
c2.metric("Active Marks",               f["mark"].nunique())
c3.metric("Symbols",                    f["symbol"].nunique())
c4.metric("(Mark, Symbol) pairs ≥ min", len(active))

if f.empty:
    st.warning("No trades match the current filters. Adjust Symbols / Marks / Days / Min. trades.")
    st.stop()

# ---------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------
tab1, tab2, tab3, tab4 = st.tabs([
    "📊 Tactics per Symbol",
    "🔥 Net-Position Heatmap",
    "📉 Cumulative Position",
    "📋 Summary Table",
])

# ---- Tab 1: Scatter with Mid-Overlay ----
with tab1:
    sym_for_plot = st.selectbox(
        "Select symbol",
        sorted(f["symbol"].unique()),
        key="sym_tab1",
    )
    sub = f[f["symbol"] == sym_for_plot]

    fig = go.Figure()

    if show_mid and not prices.empty and "product" in prices.columns:
        p = prices[prices["product"] == sym_for_plot][["t_global", "mid_price"]].dropna()
        p = p[p["t_global"].between(
            day_range[0] * 1_000_000,
            (day_range[1] + 1) * 1_000_000 - 1,
        )]
        if not p.empty:
            fig.add_trace(go.Scatter(
                x=p["t_global"], y=p["mid_price"],
                mode="lines", name="mid",
                line=dict(color="grey", width=1), opacity=0.6,
                hovertemplate="t=%{x}<br>mid=%{y}<extra></extra>",
            ))

    palette = px.colors.qualitative.Dark24
    for i, m in enumerate(sorted(sub["mark"].unique())):
        color = palette[i % len(palette)]
        for side, marker_sym in [("BUY", "triangle-up"), ("SELL", "triangle-down")]:
            d = sub[(sub["mark"] == m) & (sub["side_label"] == side)]
            if d.empty: continue
            fig.add_trace(go.Scatter(
                x=d["t_global"], y=d["price"],
                mode="markers",
                name=f"{m} {side}",
                marker=dict(color=color, symbol=marker_sym, size=8,
                            line=dict(color="black", width=0.3)),
                customdata=np.stack([d["quantity"], d["day"]], axis=-1),
                hovertemplate=(
                    f"{m} {side}<br>t=%{{x}}<br>price=%{{y}}"
                    "<br>qty=%{customdata[0]}<br>day=%{customdata[1]}<extra></extra>"
                ),
            ))

    fig.update_layout(
        title=f"Mark tactics on {sym_for_plot}",
        xaxis_title="Global timestamp (day × 1e6 + t)",
        yaxis_title="Price",
        yaxis_type="log" if log_y else "linear",
        height=650, hovermode="closest",
        legend=dict(orientation="v", x=1.02, y=1),
        dragmode="zoom",
    )
    st.plotly_chart(fig, use_container_width=True, theme="streamlit")
    st.caption("🔍 Zoom: drag a box · Pan: Shift+drag · Reset: double-click · Hide/show: click legend")

# ---- Tab 2: Heatmap ----
with tab2:
    summary = (f.groupby(["mark", "symbol"])
                 .apply(tactic_stats, include_groups=False).reset_index())
    if summary.empty:
        st.info("No data available for heatmap.")
    else:
        summary["role"] = summary.apply(classify, axis=1)
        piv = summary.pivot_table(index="mark", columns="symbol",
                                  values="net_qty", fill_value=0)
        vmax = max(abs(piv.values).max(), 1)
        fig_hm = px.imshow(
            piv.values,
            x=list(piv.columns), y=list(piv.index),
            color_continuous_scale="RdBu_r",
            zmin=-vmax, zmax=vmax,
            text_auto=True, aspect="auto",
            labels=dict(x="Symbol", y="Mark", color="Net qty"),
        )
        fig_hm.update_layout(
            title="Net position (Buy − Sell) per Mark × Symbol",
            height=max(350, 55 * piv.shape[0]),
        )
        st.plotly_chart(fig_hm, use_container_width=True)
        st.caption("Red = net short · Blue = net long · White = neutral")

# ---- Tab 3: Cumulative Position ----
with tab3:
    per_symbol = st.checkbox("Filter by single symbol", value=False)
    if per_symbol:
        sym_cum = st.selectbox("Symbol", sorted(f["symbol"].unique()), key="sym_tab3")
        src = f[f["symbol"] == sym_cum].copy()
    else:
        src = f.copy()

    src = src.sort_values("t_global")
    src["cum"] = src.groupby("mark")["signed_qty"].cumsum()

    fig_cum = px.line(
        src, x="t_global", y="cum", color="mark",
        title="Cumulative net position per Mark",
        labels={"t_global": "Global timestamp", "cum": "Cumulative signed qty"},
    )
    fig_cum.add_hline(y=0, line_color="black", line_width=0.5)
    fig_cum.update_layout(height=600, hovermode="x unified")
    st.plotly_chart(fig_cum, use_container_width=True)

# ---- Tab 4: Summary Table ----
with tab4:
    summary = (f.groupby(["mark", "symbol"])
                 .apply(tactic_stats, include_groups=False).reset_index())
    if summary.empty:
        st.info("No data available.")
    else:
        summary["role"] = summary.apply(classify, axis=1)
        summary = summary.sort_values(["symbol", "n_trades"],
                                      ascending=[True, False])

        role_filter = st.multiselect(
            "Filter by role",
            sorted(summary["role"].unique()),
            default=sorted(summary["role"].unique()),
        )
        summary = summary[summary["role"].isin(role_filter)]

        st.dataframe(summary, use_container_width=True, height=600)
        st.download_button(
            "⬇️ Download summary as CSV",
            summary.to_csv(index=False).encode("utf-8"),
            file_name="mark_behavior_summary.csv",
            mime="text/csv",
        )

st.sidebar.divider()
st.sidebar.caption("© 2026 · prosperity4-mark-analyzer")