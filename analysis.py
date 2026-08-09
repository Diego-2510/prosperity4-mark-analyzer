from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

TRADE_PATTERN = "trades_round_4_day_*.csv"
PRICE_PATTERN = "prices_round_4_day_*.csv"

TRADE_REQUIRED_COLUMNS = {
    "timestamp",
    "buyer",
    "seller",
    "symbol",
    "price",
    "quantity",
}

PRICE_REQUIRED_COLUMNS = {
    "timestamp",
    "product",
    "mid_price",
}

FLOW_COLUMNS = [
    "t_global",
    "day",
    "timestamp",
    "mark",
    "symbol",
    "price",
    "quantity",
    "side",
    "side_label",
    "signed_qty",
]

SUMMARY_COLUMNS = [
    "mark",
    "symbol",
    "n_trades",
    "buy_vol",
    "sell_vol",
    "net_qty",
    "avg_buy_px",
    "avg_sell_px",
    "avg_sell_minus_buy_px",
    "first_ts",
    "last_ts",
    "behavior_label",
]


class AnalyzerError(RuntimeError):
    """Base exception for expected analyzer failures."""


class DataNotFoundError(AnalyzerError):
    """Raised when the requested Round-4 data cannot be found."""


class DataValidationError(AnalyzerError):
    """Raised when an input CSV does not match the expected schema."""


@dataclass(frozen=True)
class Dataset:
    trades: pd.DataFrame
    prices: pd.DataFrame
    trade_files: tuple[Path, ...]
    price_files: tuple[Path, ...]


def extract_day(path: str | Path) -> int:
    """Extract the competition day from a Round-4 CSV filename."""
    name = Path(path).name

    match = re.search(
        r"day_(-?\d+)(?:-|\.csv$)",
        name,
    )

    if match is None:
        raise DataValidationError(f"Cannot extract day from filename: {name}")

    return int(match.group(1))


def _validate_columns(
    frame: pd.DataFrame,
    required: set[str],
    path: Path,
) -> None:
    missing = sorted(required.difference(frame.columns))

    if missing:
        raise DataValidationError(
            f"{path.name} is missing required column(s): {', '.join(missing)}"
        )


def _coerce_numeric(
    frame: pd.DataFrame,
    columns: Iterable[str],
    path: Path,
) -> None:
    for column in columns:
        try:
            frame[column] = pd.to_numeric(
                frame[column],
                errors="raise",
            )
        except (TypeError, ValueError) as exc:
            raise DataValidationError(f"{path.name} contains non-numeric {column} values") from exc

        values = frame[column].to_numpy(
            dtype=float,
            na_value=np.nan,
        )

        if not np.isfinite(values).all():
            raise DataValidationError(f"{path.name} contains non-finite {column} values")


def _empty_enriched_frame(
    required_columns: set[str],
) -> pd.DataFrame:
    columns = sorted(required_columns | {"day", "t_global"})

    return pd.DataFrame(columns=columns)


def _read_files(
    files: Iterable[Path],
    required_columns: set[str],
    numeric_columns: tuple[str, ...],
) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []

    for path in files:
        try:
            frame = pd.read_csv(
                path,
                sep=";",
            )
        except (
            OSError,
            pd.errors.ParserError,
            pd.errors.EmptyDataError,
        ) as exc:
            raise DataValidationError(f"Failed to read {path}: {exc}") from exc

        _validate_columns(
            frame,
            required_columns,
            path,
        )

        if frame.empty:
            continue

        frame = frame.copy()

        frame["day"] = extract_day(path)

        _coerce_numeric(
            frame,
            numeric_columns,
            path,
        )

        frame["t_global"] = frame["day"] * 1_000_000 + frame["timestamp"]

        frames.append(frame)

    if not frames:
        return _empty_enriched_frame(required_columns)

    return (
        pd.concat(
            frames,
            ignore_index=True,
        )
        .sort_values(
            "t_global",
            kind="stable",
        )
        .reset_index(drop=True)
    )


def load_dataset(
    data_dir: str | Path,
) -> Dataset:
    """Load and validate Round-4 trade and optional price CSV files."""
    directory = Path(data_dir).expanduser().resolve()

    if not directory.exists() or not directory.is_dir():
        raise DataNotFoundError(f"Data directory does not exist: {directory}")

    trade_files = tuple(sorted(directory.glob(TRADE_PATTERN)))

    price_files = tuple(sorted(directory.glob(PRICE_PATTERN)))

    if not trade_files:
        raise DataNotFoundError(f"No {TRADE_PATTERN} files found in {directory}")

    trades = _read_files(
        trade_files,
        TRADE_REQUIRED_COLUMNS,
        (
            "timestamp",
            "price",
            "quantity",
        ),
    )

    prices = _read_files(
        price_files,
        PRICE_REQUIRED_COLUMNS,
        (
            "timestamp",
            "mid_price",
        ),
    )

    if not trades.empty and (trades["quantity"] <= 0).any():
        raise DataValidationError("Trade quantities must be greater than zero")

    return Dataset(
        trades=trades,
        prices=prices,
        trade_files=trade_files,
        price_files=price_files,
    )


def build_mark_flow(
    trades: pd.DataFrame,
) -> pd.DataFrame:
    """Convert trade rows into observed Mark-side flow rows."""
    if trades.empty:
        return pd.DataFrame(columns=FLOW_COLUMNS)

    missing = sorted(TRADE_REQUIRED_COLUMNS.difference(trades.columns))

    if missing:
        raise DataValidationError(f"Trade data is missing required column(s): {', '.join(missing)}")

    required_enriched = {
        "day",
        "t_global",
    }

    missing_enriched = sorted(required_enriched.difference(trades.columns))

    if missing_enriched:
        raise DataValidationError(
            "Trade data must be loaded with load_dataset(); missing: " + ", ".join(missing_enriched)
        )

    buy = trades.rename(columns={"buyer": "mark"}).assign(side=1)

    sell = trades.rename(columns={"seller": "mark"}).assign(side=-1)

    base_columns = [
        "t_global",
        "day",
        "timestamp",
        "mark",
        "symbol",
        "price",
        "quantity",
        "side",
    ]

    flow = pd.concat(
        [
            buy[base_columns],
            sell[base_columns],
        ],
        ignore_index=True,
    )

    flow = flow[flow["mark"].astype(str).str.startswith("Mark")].copy()

    if flow.empty:
        return pd.DataFrame(columns=FLOW_COLUMNS)

    flow["mark"] = flow["mark"].astype(str)

    flow["symbol"] = flow["symbol"].astype(str)

    flow["side_label"] = flow["side"].map(
        {
            1: "BUY",
            -1: "SELL",
        }
    )

    flow["signed_qty"] = flow["side"] * flow["quantity"]

    return (
        flow[FLOW_COLUMNS]
        .sort_values(
            "t_global",
            kind="stable",
        )
        .reset_index(drop=True)
    )


def _weighted_average_price(
    frame: pd.DataFrame,
) -> float:
    if frame.empty:
        return float("nan")

    volume = float(frame["quantity"].sum())

    if volume <= 0:
        return float("nan")

    return float((frame["price"] * frame["quantity"]).sum() / volume)


def summarize_group(
    group: pd.DataFrame,
) -> pd.Series:
    """Calculate descriptive statistics for one (Mark, symbol) group."""
    buys = group[group["side"] == 1]

    sells = group[group["side"] == -1]

    avg_buy = _weighted_average_price(buys)

    avg_sell = _weighted_average_price(sells)

    avg_difference = (
        avg_sell - avg_buy if (np.isfinite(avg_buy) and np.isfinite(avg_sell)) else float("nan")
    )

    return pd.Series(
        {
            "n_trades": len(group),
            "buy_vol": int(buys["quantity"].sum()),
            "sell_vol": int(sells["quantity"].sum()),
            "net_qty": int(group["signed_qty"].sum()),
            "avg_buy_px": (
                round(
                    avg_buy,
                    2,
                )
                if np.isfinite(avg_buy)
                else np.nan
            ),
            "avg_sell_px": (
                round(
                    avg_sell,
                    2,
                )
                if np.isfinite(avg_sell)
                else np.nan
            ),
            "avg_sell_minus_buy_px": (
                round(
                    avg_difference,
                    2,
                )
                if np.isfinite(avg_difference)
                else np.nan
            ),
            "first_ts": int(group["t_global"].min()),
            "last_ts": int(group["t_global"].max()),
        }
    )


def classify_behavior(
    row: pd.Series,
    *,
    two_sided_price_diff_threshold: float = 1.0,
    directional_share_threshold: float = 0.60,
) -> str:
    """Assign a transparent descriptive label to one aggregate row.

    Labels are heuristics over observed historical flow.
    They are not evidence of profitability, information
    advantage, or a specific trading strategy.
    """
    if not (0 < directional_share_threshold <= 1):
        raise ValueError("directional_share_threshold must be in (0, 1]")

    buy_vol = float(row["buy_vol"])

    sell_vol = float(row["sell_vol"])

    total = buy_vol + sell_vol

    if total <= 0:
        return "Inactive"

    net_qty = float(row["net_qty"])

    price_diff = row.get(
        "avg_sell_minus_buy_px",
        np.nan,
    )

    if net_qty > directional_share_threshold * total:
        return "Accumulator (Long-Bias)"

    if net_qty < -directional_share_threshold * total:
        return "Distributor (Short-Bias)"

    if (
        buy_vol > 0
        and sell_vol > 0
        and pd.notna(price_diff)
        and float(price_diff) > two_sided_price_diff_threshold
    ):
        return "Two-Sided Flow (Positive Avg Sell-Buy)"

    return "Balanced / Opportunistic"


def filter_active_flow(
    flow: pd.DataFrame,
    min_trades: int,
) -> pd.DataFrame:
    """Keep only (Mark, symbol) pairs meeting the activity threshold."""
    if min_trades < 1:
        raise ValueError("min_trades must be at least 1")

    if flow.empty:
        return flow.copy()

    counts = (
        flow.groupby(
            [
                "mark",
                "symbol",
            ],
            sort=True,
        )
        .size()
        .rename("n_trades")
        .reset_index()
    )

    active = counts[counts["n_trades"] >= min_trades][
        [
            "mark",
            "symbol",
        ]
    ]

    if active.empty:
        return flow.iloc[0:0].copy()

    return flow.merge(
        active,
        on=[
            "mark",
            "symbol",
        ],
        how="inner",
    )


def compute_summary(
    flow: pd.DataFrame,
    min_trades: int = 3,
) -> pd.DataFrame:
    """Aggregate Mark flow into one row per active (Mark, symbol) pair."""
    if min_trades < 1:
        raise ValueError("min_trades must be at least 1")

    if flow.empty:
        return pd.DataFrame(columns=SUMMARY_COLUMNS)

    filtered = filter_active_flow(
        flow,
        min_trades,
    )

    if filtered.empty:
        return pd.DataFrame(columns=SUMMARY_COLUMNS)

    summary = (
        filtered.groupby(
            [
                "mark",
                "symbol",
            ],
            sort=True,
        )
        .apply(
            summarize_group,
            include_groups=False,
        )
        .reset_index()
    )

    integer_columns = [
        "n_trades",
        "buy_vol",
        "sell_vol",
        "net_qty",
        "first_ts",
        "last_ts",
    ]

    summary[integer_columns] = summary[integer_columns].astype("int64")

    summary["behavior_label"] = summary.apply(
        classify_behavior,
        axis=1,
    )

    return (
        summary[SUMMARY_COLUMNS]
        .sort_values(
            [
                "symbol",
                "n_trades",
                "mark",
            ],
            ascending=[
                True,
                False,
                True,
            ],
        )
        .reset_index(drop=True)
    )
