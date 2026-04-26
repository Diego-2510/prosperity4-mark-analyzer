#!/usr/bin/env python3
"""
IMC Prosperity 4 - Round 4: Mark Counterparty Analyzer
======================================================
Liest trades_round_4_day_*.csv und prices_round_4_day_*.csv aus dem
aktuellen Ordner, findet alle "Mark"-Trader mit >=3 Trades pro Produkt
und erzeugt:
  - mark_behavior_summary.csv
  - mark_tactics_<SYMBOL>.png
  - mark_net_position.png
  - mark_cum_position.png

Aufruf:
    python mark_analyzer.py
    python mark_analyzer.py --data <PFAD>
    python mark_analyzer.py --min-trades 5

Benoetigt: Python >=3.9, pandas, numpy, matplotlib
"""

from __future__ import annotations
import argparse, glob, os, sys
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Mark counterparty tactics analyzer")
    p.add_argument("--data", default=".", help="Ordner mit CSV-Dateien (default: .)")
    p.add_argument("--out",  default="output", help="Output-Ordner (default: ./output)")
    p.add_argument("--min-trades", type=int, default=3, help="Mindestanzahl Trades pro (Mark,Symbol)")
    return p.parse_args()


def load_csvs(data_dir: str):
    trade_files = sorted(glob.glob(os.path.join(data_dir, "trades_round_4_day_*.csv")))
    price_files = sorted(glob.glob(os.path.join(data_dir, "prices_round_4_day_*.csv")))
    if not trade_files:
        sys.exit(f"[FEHLER] Keine trades_round_4_day_*.csv in {os.path.abspath(data_dir)} gefunden.")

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

    trades = _read(trade_files)
    prices = _read(price_files) if price_files else pd.DataFrame()
    print(f"[OK] {len(trade_files)} Trade-Datei(en), {len(price_files)} Price-Datei(en) geladen.")
    return trades, prices


def build_long(trades: pd.DataFrame) -> pd.DataFrame:
    buy  = trades.rename(columns={"buyer":  "mark"}).assign(side=+1)
    sell = trades.rename(columns={"seller": "mark"}).assign(side=-1)
    cols = ["t_global", "day", "timestamp", "mark", "symbol", "price", "quantity", "side"]
    long = pd.concat([buy[cols], sell[cols]], ignore_index=True)
    long = long[long["mark"].astype(str).str.startswith("Mark")].copy()
    long["signed_qty"] = long["side"] * long["quantity"]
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
        "first_ts":     int(g["t_global"].min()),
        "last_ts":      int(g["t_global"].max()),
    })


def classify(row: pd.Series) -> str:
    tot = row["buy_vol"] + row["sell_vol"]
    if tot == 0:
        return "Inactive"
    if row["edge_per_lot"] > 1 and row["buy_vol"] > 0 and row["sell_vol"] > 0:
        return "MarketMaker"
    if row["net_qty"] >  0.6 * tot:
        return "Accumulator (Long-Bias)"
    if row["net_qty"] < -0.6 * tot:
        return "Distributor (Short-Bias)"
    return "Opportunistic"


def plot_tactics_per_symbol(long, active, prices, cmap, out_dir, min_trades):
    for sym in sorted(active["symbol"].unique()):
        sub = long.merge(active[active["symbol"] == sym][["mark", "symbol"]], on=["mark", "symbol"])
        sub = sub[sub["symbol"] == sym]
        if sub.empty: continue
        fig, ax = plt.subplots(figsize=(12, 5.5))
        if not prices.empty and "product" in prices.columns:
            p = prices[prices["product"] == sym][["t_global", "mid_price"]].dropna()
            if not p.empty:
                ax.plot(p["t_global"], p["mid_price"], color="grey", lw=0.6, alpha=0.6, label="mid")
        for m, d in sub.groupby("mark"):
            b, s = d[d["side"] == 1], d[d["side"] == -1]
            ax.scatter(b["t_global"], b["price"], c=[cmap[m]], marker="^", s=22,
                       label=f"{m} BUY",  edgecolor="k", lw=0.2)
            ax.scatter(s["t_global"], s["price"], c=[cmap[m]], marker="v", s=22,
                       label=f"{m} SELL", edgecolor="k", lw=0.2)
        ax.set_title(f"Mark-Taktik auf {sym} (>= {min_trades} Trades)")
        ax.set_xlabel("global timestamp"); ax.set_ylabel("price")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7, ncol=1, loc="center left", bbox_to_anchor=(1.01, 0.5))
        fig.tight_layout()
        fig.savefig(os.path.join(out_dir, f"mark_tactics_{sym}.png"), dpi=130, bbox_inches="tight")
        plt.close(fig)


def plot_net_heatmap(summary, out_dir):
    piv = summary.pivot_table(index="mark", columns="symbol", values="net_qty", fill_value=0)
    fig, ax = plt.subplots(figsize=(13, 5))
    vmax = max(abs(piv.values).max(), 1)
    im = ax.imshow(piv.values, cmap="RdBu_r", aspect="auto", vmin=-vmax, vmax=vmax)
    ax.set_xticks(range(len(piv.columns))); ax.set_xticklabels(piv.columns, rotation=45, ha="right")
    ax.set_yticks(range(len(piv.index)));   ax.set_yticklabels(piv.index)
    for i in range(piv.shape[0]):
        for j in range(piv.shape[1]):
            v = piv.values[i, j]
            if v != 0:
                ax.text(j, i, int(v), ha="center", va="center", fontsize=7,
                        color="white" if abs(v) > vmax * 0.5 else "black")
    ax.set_title("Net-Position pro Mark x Symbol (Buy - Sell)")
    fig.colorbar(im, ax=ax, label="net qty")
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "mark_net_position.png"), dpi=130, bbox_inches="tight")
    plt.close(fig)


def plot_cum_position(long, cmap, out_dir):
    fig, ax = plt.subplots(figsize=(12, 5.5))
    for m, d in long.sort_values("t_global").groupby("mark"):
        d = d.copy(); d["cum"] = d["signed_qty"].cumsum()
        ax.plot(d["t_global"], d["cum"], label=m, color=cmap[m], lw=1.1)
    ax.axhline(0, color="k", lw=0.5); ax.grid(alpha=0.3)
    ax.set_title("Kumulierte Netto-Position pro Mark (alle Produkte)")
    ax.set_xlabel("global timestamp"); ax.set_ylabel("cum signed qty")
    ax.legend(fontsize=8, ncol=1, loc="center left", bbox_to_anchor=(1.01, 0.5))
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "mark_cum_position.png"), dpi=130, bbox_inches="tight")
    plt.close(fig)


def main():
    args = parse_args()
    os.makedirs(args.out, exist_ok=True)

    trades, prices = load_csvs(args.data)
    long = build_long(trades)

    counts = long.groupby(["mark", "symbol"]).size().rename("n_trades").reset_index()
    active = counts[counts["n_trades"] >= args.min_trades]
    print(f"[OK] {len(active)} (Mark,Symbol)-Paare mit >= {args.min_trades} Trades.")

    summary = (long.merge(active[["mark", "symbol"]], on=["mark", "symbol"])
                   .groupby(["mark", "symbol"])
                   .apply(tactic_stats, include_groups=False)
                   .reset_index())
    summary["role"] = summary.apply(classify, axis=1)
    summary = summary.sort_values(["symbol", "n_trades"], ascending=[True, False])

    csv_path = os.path.join(args.out, "mark_behavior_summary.csv")
    summary.to_csv(csv_path, index=False)
    print(f"[OK] Summary -> {csv_path}")

    marks  = sorted(long["mark"].unique())
    colors = plt.cm.tab10(np.linspace(0, 1, max(len(marks), 1)))
    cmap   = {m: colors[i % len(colors)] for i, m in enumerate(marks)}

    plot_tactics_per_symbol(long, active, prices, cmap, args.out, args.min_trades)
    plot_net_heatmap(summary, args.out)
    plot_cum_position(long, cmap, args.out)
    print(f"[OK] PNGs -> {args.out}/")

    print("\n=== TOP INSIGHTS ===")
    with pd.option_context("display.max_rows", 200, "display.width", 160):
        print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
