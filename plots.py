from __future__ import annotations

import re
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def _safe_filename_component(
    value: str,
) -> str:
    cleaned = re.sub(
        r"[^A-Za-z0-9_.-]+",
        "_",
        value,
    ).strip("._")

    return cleaned or "symbol"


def _mark_colors(
    flow: pd.DataFrame,
) -> dict[
    str,
    tuple[
        float,
        float,
        float,
        float,
    ],
]:
    marks = sorted(flow["mark"].unique())

    colors = plt.cm.tab20(
        np.linspace(
            0,
            1,
            max(
                len(marks),
                1,
            ),
        )
    )

    return {mark: colors[index % len(colors)] for index, mark in enumerate(marks)}


def plot_tactics_per_symbol(
    flow: pd.DataFrame,
    prices: pd.DataFrame,
    out_dir: Path,
    min_trades: int,
) -> list[Path]:
    if flow.empty:
        return []

    colors = _mark_colors(flow)

    written: list[Path] = []

    for symbol in sorted(flow["symbol"].unique()):
        subset = flow[flow["symbol"] == symbol]

        if subset.empty:
            continue

        fig, ax = plt.subplots(figsize=(12, 5.5))

        if not prices.empty:
            price_subset = prices[prices["product"].astype(str) == symbol][
                [
                    "t_global",
                    "mid_price",
                ]
            ].dropna()

            if not price_subset.empty:
                ax.plot(
                    price_subset["t_global"],
                    price_subset["mid_price"],
                    color="grey",
                    linewidth=0.8,
                    alpha=0.65,
                    label="mid",
                )

        for (
            mark,
            mark_flow,
        ) in subset.groupby(
            "mark",
            sort=True,
        ):
            buys = mark_flow[mark_flow["side"] == 1]

            sells = mark_flow[mark_flow["side"] == -1]

            color = colors[str(mark)]

            if not buys.empty:
                ax.scatter(
                    buys["t_global"],
                    buys["price"],
                    color=[color],
                    marker="^",
                    s=24,
                    label=(f"{mark} BUY"),
                    edgecolor="black",
                    linewidth=0.2,
                )

            if not sells.empty:
                ax.scatter(
                    sells["t_global"],
                    sells["price"],
                    color=[color],
                    marker="v",
                    s=24,
                    label=(f"{mark} SELL"),
                    edgecolor="black",
                    linewidth=0.2,
                )

        ax.set_title(f"Observed Mark flow on {symbol} (>= {min_trades} trades)")

        ax.set_xlabel("Global timestamp")

        ax.set_ylabel("Price")

        ax.grid(alpha=0.3)

        ax.legend(
            fontsize=7,
            loc="center left",
            bbox_to_anchor=(
                1.01,
                0.5,
            ),
        )

        fig.tight_layout()

        path = out_dir / ("mark_tactics_" + _safe_filename_component(str(symbol)) + ".png")

        fig.savefig(
            path,
            dpi=130,
            bbox_inches="tight",
        )

        plt.close(fig)

        written.append(path)

    return written


def plot_net_quantity(
    summary: pd.DataFrame,
    out_dir: Path,
) -> Path | None:
    if summary.empty:
        return None

    pivot = summary.pivot_table(
        index="mark",
        columns="symbol",
        values="net_qty",
        fill_value=0,
    )

    if pivot.empty:
        return None

    fig, ax = plt.subplots(figsize=(13, 5))

    vmax = max(
        float(np.abs(pivot.to_numpy(dtype=float)).max()),
        1.0,
    )

    image = ax.imshow(
        pivot.values,
        cmap="RdBu_r",
        aspect="auto",
        vmin=-vmax,
        vmax=vmax,
    )

    ax.set_xticks(range(len(pivot.columns)))

    ax.set_xticklabels(
        pivot.columns,
        rotation=45,
        ha="right",
    )

    ax.set_yticks(range(len(pivot.index)))

    ax.set_yticklabels(pivot.index)

    for row_index in range(pivot.shape[0]):
        for column_index in range(pivot.shape[1]):
            value = float(
                pivot.values[
                    row_index,
                    column_index,
                ]
            )

            if value == 0:
                continue

            ax.text(
                column_index,
                row_index,
                f"{value:g}",
                ha="center",
                va="center",
                fontsize=7,
                color=("white" if abs(value) > vmax * 0.5 else "black"),
            )

    ax.set_title("Observed net quantity per Mark x Symbol (Buy - Sell)")

    fig.colorbar(
        image,
        ax=ax,
        label=("Net observed quantity"),
    )

    fig.tight_layout()

    path = out_dir / "mark_net_position.png"

    fig.savefig(
        path,
        dpi=130,
        bbox_inches="tight",
    )

    plt.close(fig)

    return path


def plot_cumulative_quantity(
    flow: pd.DataFrame,
    out_dir: Path,
) -> Path | None:
    if flow.empty:
        return None

    colors = _mark_colors(flow)

    fig, ax = plt.subplots(figsize=(12, 5.5))

    for (
        mark,
        mark_flow,
    ) in flow.sort_values("t_global").groupby(
        "mark",
        sort=True,
    ):
        mark_flow = mark_flow.copy()

        mark_flow["cum"] = mark_flow["signed_qty"].cumsum()

        ax.plot(
            mark_flow["t_global"],
            mark_flow["cum"],
            label=mark,
            color=colors[str(mark)],
            linewidth=1.1,
        )

    ax.axhline(
        0,
        color="black",
        linewidth=0.5,
    )

    ax.grid(alpha=0.3)

    ax.set_title("Cumulative observed signed quantity per Mark")

    ax.set_xlabel("Global timestamp")

    ax.set_ylabel("Cumulative signed quantity")

    ax.legend(
        fontsize=8,
        loc="center left",
        bbox_to_anchor=(
            1.01,
            0.5,
        ),
    )

    fig.tight_layout()

    path = out_dir / "mark_cum_position.png"

    fig.savefig(
        path,
        dpi=130,
        bbox_inches="tight",
    )

    plt.close(fig)

    return path


def write_static_plots(
    flow: pd.DataFrame,
    summary: pd.DataFrame,
    prices: pd.DataFrame,
    out_dir: Path,
    min_trades: int,
) -> list[Path]:
    written = plot_tactics_per_symbol(
        flow,
        prices,
        out_dir,
        min_trades,
    )

    net_path = plot_net_quantity(
        summary,
        out_dir,
    )

    if net_path is not None:
        written.append(net_path)

    cumulative_path = plot_cumulative_quantity(
        flow,
        out_dir,
    )

    if cumulative_path is not None:
        written.append(cumulative_path)

    return written
