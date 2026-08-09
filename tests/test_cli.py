from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pandas as pd


def write_csv(
    path: Path,
    frame: pd.DataFrame,
) -> None:
    frame.to_csv(
        path,
        sep=";",
        index=False,
    )


def test_cli_returns_nonzero_when_trade_files_are_missing(
    tmp_path: Path,
) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "mark_analyzer.py",
            "--data",
            str(tmp_path),
            "--out",
            str(tmp_path / "output"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0

    assert "No trades_round_4_day_*.csv files found" in result.stderr


def test_cli_writes_empty_summary_when_no_mark_counterparties_exist(
    tmp_path: Path,
) -> None:
    trades = pd.DataFrame(
        [
            {
                "timestamp": 1,
                "buyer": "Alice",
                "seller": "Bob",
                "symbol": "VEV_5000",
                "price": 100,
                "quantity": 5,
            }
        ]
    )

    write_csv(
        tmp_path / "trades_round_4_day_1.csv",
        trades,
    )

    out_dir = tmp_path / "output"

    result = subprocess.run(
        [
            sys.executable,
            "mark_analyzer.py",
            "--data",
            str(tmp_path),
            "--out",
            str(out_dir),
            "--min-trades",
            "1",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr

    summary_path = out_dir / "mark_behavior_summary.csv"

    assert summary_path.exists()

    summary = pd.read_csv(summary_path)

    assert summary.empty

    assert "behavior_label" in summary.columns


def test_cli_rejects_invalid_min_trades(
    tmp_path: Path,
) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "mark_analyzer.py",
            "--data",
            str(tmp_path),
            "--min-trades",
            "0",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0

    assert "--min-trades must be at least 1" in result.stderr


def test_cli_writes_summary_and_static_plots_for_active_mark_flow(
    tmp_path: Path,
) -> None:
    trades = pd.DataFrame(
        [
            {
                "timestamp": 1,
                "buyer": "Mark 01",
                "seller": "Alice",
                "symbol": "VEV_5000",
                "price": 100,
                "quantity": 10,
            },
            {
                "timestamp": 2,
                "buyer": "Bob",
                "seller": "Mark 01",
                "symbol": "VEV_5000",
                "price": 103,
                "quantity": 10,
            },
        ]
    )

    prices = pd.DataFrame(
        [
            {
                "timestamp": 1,
                "product": "VEV_5000",
                "mid_price": 101.5,
            },
            {
                "timestamp": 2,
                "product": "VEV_5000",
                "mid_price": 102.0,
            },
        ]
    )

    write_csv(
        tmp_path / "trades_round_4_day_1.csv",
        trades,
    )

    write_csv(
        tmp_path / "prices_round_4_day_1.csv",
        prices,
    )

    out_dir = tmp_path / "output"

    result = subprocess.run(
        [
            sys.executable,
            "mark_analyzer.py",
            "--data",
            str(tmp_path),
            "--out",
            str(out_dir),
            "--min-trades",
            "1",
        ],
        capture_output=True,
        text=True,
        check=False,
        env={
            **os.environ,
            "MPLBACKEND": "Agg",
        },
    )

    assert result.returncode == 0, result.stderr

    assert (out_dir / "mark_behavior_summary.csv").exists()

    assert (out_dir / "mark_tactics_VEV_5000.png").exists()

    assert (out_dir / "mark_net_position.png").exists()

    assert (out_dir / "mark_cum_position.png").exists()
