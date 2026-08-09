#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from analysis import (
    AnalyzerError,
    build_mark_flow,
    compute_summary,
    filter_active_flow,
    load_dataset,
)
from plots import write_static_plots


def parse_args(
    argv: list[str] | None = None,
) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=("Analyze observed Mark counterparty flow in Prosperity 4 Round-4 logs.")
    )

    parser.add_argument(
        "--data",
        default=".",
        help=("Directory containing Round-4 CSV files (default: current directory)"),
    )

    parser.add_argument(
        "--out",
        default="output",
        help=("Output directory (default: output)"),
    )

    parser.add_argument(
        "--min-trades",
        type=int,
        default=3,
        help=("Minimum observed trades per (Mark, symbol) pair (default: 3)"),
    )

    return parser.parse_args(argv)


def run(
    args: argparse.Namespace,
) -> int:
    if args.min_trades < 1:
        print(
            "error: --min-trades must be at least 1",
            file=sys.stderr,
        )

        return 2

    try:
        dataset = load_dataset(args.data)

        flow = build_mark_flow(dataset.trades)

        active_flow = filter_active_flow(
            flow,
            args.min_trades,
        )

        summary = compute_summary(
            flow,
            args.min_trades,
        )

    except AnalyzerError as exc:
        print(
            f"error: {exc}",
            file=sys.stderr,
        )

        return 2

    out_dir = Path(args.out).expanduser()

    try:
        out_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        summary_path = out_dir / "mark_behavior_summary.csv"

        summary.to_csv(
            summary_path,
            index=False,
        )

        plot_paths = write_static_plots(
            active_flow,
            summary,
            dataset.prices,
            out_dir,
            args.min_trades,
        )

    except OSError as exc:
        print(
            f"error: failed to write output: {exc}",
            file=sys.stderr,
        )

        return 2

    print(
        f"Loaded "
        f"{len(dataset.trade_files)} "
        f"trade file(s) and "
        f"{len(dataset.price_files)} "
        "price file(s)."
    )

    print(f"Observed Mark-side rows: {len(flow)}")

    print(f"Active (Mark, symbol) pairs: {len(summary)}")

    print(f"Summary: {summary_path}")

    if plot_paths:
        print(f"Plots written: {len(plot_paths)}")
    else:
        print("Plots written: 0 (no active Mark flow)")

    if summary.empty:
        print("No (Mark, symbol) pair met the current activity threshold.")

        return 0

    with pd.option_context(
        "display.max_rows",
        200,
        "display.width",
        180,
    ):
        print("\n=== DESCRIPTIVE SUMMARY ===")

        print(summary.to_string(index=False))

    return 0


def main(
    argv: list[str] | None = None,
) -> int:
    return run(parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
