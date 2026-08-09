from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from analysis import (
    DataNotFoundError,
    DataValidationError,
    build_mark_flow,
    classify_behavior,
    compute_summary,
    extract_day,
    load_dataset,
)


def write_csv(
    path: Path,
    frame: pd.DataFrame,
) -> None:
    frame.to_csv(
        path,
        sep=";",
        index=False,
    )


def trade_frame() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "timestamp": 10,
                "buyer": "Mark 01",
                "seller": "Olivia",
                "symbol": "VEV_5000",
                "price": 100,
                "quantity": 10,
            },
            {
                "timestamp": 20,
                "buyer": "Noah",
                "seller": "Mark 01",
                "symbol": "VEV_5000",
                "price": 104,
                "quantity": 10,
            },
            {
                "timestamp": 30,
                "buyer": "Mark 02",
                "seller": "Emma",
                "symbol": "VEV_5000",
                "price": 101,
                "quantity": 20,
            },
        ]
    )


def test_extract_day_handles_numeric_suffixes() -> None:
    assert extract_day("trades_round_4_day_2-2.csv") == 2

    assert extract_day("prices_round_4_day_12-3.csv") == 12


def test_extract_day_rejects_unexpected_filename() -> None:
    with pytest.raises(DataValidationError):
        extract_day("trades.csv")


def test_load_dataset_parses_semicolon_csv_and_adds_global_time(
    tmp_path: Path,
) -> None:
    trades = trade_frame()

    prices = pd.DataFrame(
        [
            {
                "timestamp": 5,
                "product": "VEV_5000",
                "mid_price": 102,
            }
        ]
    )

    write_csv(
        tmp_path / "trades_round_4_day_2-2.csv",
        trades,
    )

    write_csv(
        tmp_path / "prices_round_4_day_2-2.csv",
        prices,
    )

    dataset = load_dataset(tmp_path)

    assert len(dataset.trades) == 3

    assert dataset.trades["day"].unique().tolist() == [2]

    assert dataset.trades["t_global"].tolist() == [
        2_000_010,
        2_000_020,
        2_000_030,
    ]

    assert (
        dataset.prices.loc[
            0,
            "t_global",
        ]
        == 2_000_005
    )


def test_load_dataset_rejects_missing_trade_files(
    tmp_path: Path,
) -> None:
    with pytest.raises(DataNotFoundError):
        load_dataset(tmp_path)


def test_load_dataset_rejects_missing_required_columns(
    tmp_path: Path,
) -> None:
    invalid = trade_frame().drop(columns=["quantity"])

    write_csv(
        tmp_path / "trades_round_4_day_1.csv",
        invalid,
    )

    with pytest.raises(
        DataValidationError,
        match="quantity",
    ):
        load_dataset(tmp_path)


def test_load_dataset_rejects_non_numeric_quantity(
    tmp_path: Path,
) -> None:
    invalid = trade_frame().astype(
        {
            "quantity": "object",
        }
    )

    invalid.loc[
        0,
        "quantity",
    ] = "ten"

    write_csv(
        tmp_path / "trades_round_4_day_1.csv",
        invalid,
    )

    with pytest.raises(
        DataValidationError,
        match="quantity",
    ):
        load_dataset(tmp_path)


def test_load_dataset_rejects_non_positive_quantity(
    tmp_path: Path,
) -> None:
    invalid = trade_frame()

    invalid.loc[
        0,
        "quantity",
    ] = 0

    write_csv(
        tmp_path / "trades_round_4_day_1.csv",
        invalid,
    )

    with pytest.raises(
        DataValidationError,
        match="greater than zero",
    ):
        load_dataset(tmp_path)


def test_build_mark_flow_keeps_only_mark_counterparties(
    tmp_path: Path,
) -> None:
    write_csv(
        tmp_path / "trades_round_4_day_1.csv",
        trade_frame(),
    )

    flow = build_mark_flow(load_dataset(tmp_path).trades)

    assert flow["mark"].tolist() == [
        "Mark 01",
        "Mark 01",
        "Mark 02",
    ]

    assert flow["side_label"].tolist() == [
        "BUY",
        "SELL",
        "BUY",
    ]

    assert flow["signed_qty"].tolist() == [
        10,
        -10,
        20,
    ]


def test_compute_summary_calculates_weighted_statistics(
    tmp_path: Path,
) -> None:
    write_csv(
        tmp_path / "trades_round_4_day_1.csv",
        trade_frame(),
    )

    flow = build_mark_flow(load_dataset(tmp_path).trades)

    summary = compute_summary(
        flow,
        min_trades=2,
    )

    assert len(summary) == 1

    row = summary.iloc[0]

    assert row["mark"] == "Mark 01"
    assert row["n_trades"] == 2
    assert row["buy_vol"] == 10
    assert row["sell_vol"] == 10
    assert row["net_qty"] == 0
    assert row["avg_buy_px"] == 100
    assert row["avg_sell_px"] == 104

    assert row["avg_sell_minus_buy_px"] == 4

    assert row["behavior_label"] == ("Two-Sided Flow (Positive Avg Sell-Buy)")


def test_one_sided_flow_does_not_invent_average_sell_price(
    tmp_path: Path,
) -> None:
    write_csv(
        tmp_path / "trades_round_4_day_1.csv",
        trade_frame(),
    )

    flow = build_mark_flow(load_dataset(tmp_path).trades)

    summary = compute_summary(
        flow,
        min_trades=1,
    )

    row = summary[summary["mark"] == "Mark 02"].iloc[0]

    assert np.isnan(row["avg_sell_px"])

    assert np.isnan(row["avg_sell_minus_buy_px"])

    assert row["behavior_label"] == ("Accumulator (Long-Bias)")


@pytest.mark.parametrize(
    (
        "row",
        "expected",
    ),
    [
        (
            {
                "buy_vol": 0,
                "sell_vol": 0,
                "net_qty": 0,
                "avg_sell_minus_buy_px": (np.nan),
            },
            "Inactive",
        ),
        (
            {
                "buy_vol": 50,
                "sell_vol": 50,
                "net_qty": 0,
                "avg_sell_minus_buy_px": 2.0,
            },
            ("Two-Sided Flow (Positive Avg Sell-Buy)"),
        ),
        (
            {
                "buy_vol": 90,
                "sell_vol": 10,
                "net_qty": 80,
                "avg_sell_minus_buy_px": -1.0,
            },
            ("Accumulator (Long-Bias)"),
        ),
        (
            {
                "buy_vol": 10,
                "sell_vol": 90,
                "net_qty": -80,
                "avg_sell_minus_buy_px": -1.0,
            },
            ("Distributor (Short-Bias)"),
        ),
        (
            {
                "buy_vol": 50,
                "sell_vol": 50,
                "net_qty": 0,
                "avg_sell_minus_buy_px": -1.0,
            },
            ("Balanced / Opportunistic"),
        ),
    ],
)
def test_classify_behavior(
    row: dict[str, float],
    expected: str,
) -> None:
    assert classify_behavior(pd.Series(row)) == expected


def test_directional_bias_takes_priority_over_two_sided_price_difference() -> None:
    row = pd.Series(
        {
            "buy_vol": 90,
            "sell_vol": 10,
            "net_qty": 80,
            "avg_sell_minus_buy_px": 5.0,
        }
    )

    assert classify_behavior(row) == ("Accumulator (Long-Bias)")


def test_empty_trade_frame_produces_empty_flow_and_summary() -> None:
    flow = build_mark_flow(pd.DataFrame())

    summary = compute_summary(flow)

    assert flow.empty
    assert summary.empty

    assert "behavior_label" in summary.columns


def test_header_only_trade_file_is_handled_as_empty_dataset(
    tmp_path: Path,
) -> None:
    write_csv(
        tmp_path / "trades_round_4_day_1.csv",
        trade_frame().iloc[0:0],
    )

    dataset = load_dataset(tmp_path)

    flow = build_mark_flow(dataset.trades)

    summary = compute_summary(flow)

    assert dataset.trades.empty
    assert flow.empty
    assert summary.empty


def test_no_mark_counterparties_produces_empty_summary(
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

    flow = build_mark_flow(load_dataset(tmp_path).trades)

    summary = compute_summary(flow)

    assert flow.empty
    assert summary.empty


def test_min_trades_must_be_positive() -> None:
    with pytest.raises(ValueError):
        compute_summary(
            pd.DataFrame(),
            min_trades=0,
        )
