# Prosperity 4 Mark Analyzer

A small Python analysis tool for exploring **observed counterparty flow** in
IMC Prosperity 4 Round-4 trade logs.

The repository focuses on reproducible descriptive analysis: it parses the
competition CSVs, extracts counterparties whose IDs start with `Mark`, computes
per-counterparty/per-symbol flow statistics, and exposes the same analysis
through a CLI and an interactive Streamlit dashboard.

It does **not** claim that a counterparty is profitable, informed, or running a
specific trading strategy. The behavior labels are transparent heuristics over
historical trade flow.

## Features

- Semicolon-delimited Round-4 CSV parsing with schema and numeric validation
- Robust day extraction from filenames such as `day_2-2.csv`
- Day-aware global timestamps: `day * 1_000_000 + timestamp`
- Shared analysis logic used by both CLI and dashboard
- Per `(Mark, symbol)` statistics:
  - observed trade count
  - buy and sell volume
  - net observed quantity
  - volume-weighted average buy price
  - volume-weighted average sell price
  - average sell-minus-buy price difference when both sides exist
  - first and last observed timestamp
- Explicit heuristic behavior labels
- Static Matplotlib exports
- Interactive Plotly/Streamlit exploration
- Pytest with an enforced domain-logic coverage threshold, Ruff, dependency audit, CI, and Dependabot

## Important Methodological Note

`avg_sell_minus_buy_px` is only the difference between historical
volume-weighted average sell and buy prices for a `(Mark, symbol)` pair.

It is **not** realized P&L, markout, alpha, execution edge, or evidence of
market-making profitability. It ignores inventory valuation, trade ordering,
future prices, transaction costs, and any unobserved activity.

The labels produced by `classify_behavior()` are therefore descriptive
heuristics only.

## Repository Structure

```text
.
├── .github/
│   ├── dependabot.yml
│   └── workflows/
│       └── ci.yml
├── tests/
│   ├── test_analysis.py
│   └── test_cli.py
├── analysis.py
├── dashboard.py
├── mark_analyzer.py
├── plots.py
├── pyproject.toml
├── requirements.txt
├── requirements-dev.txt
├── LICENSE
└── README.md
```

## Requirements

- Python 3.11 or 3.12

Runtime dependencies are pinned in `requirements.txt`. Development and CI
dependencies are pinned in `requirements-dev.txt`.

Create an isolated environment:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

For development and tests:

```bash
python -m pip install -r requirements-dev.txt
```

## Input Data

Place the IMC Prosperity 4 Round-4 files in a directory using the competition
filename convention:

```text
trades_round_4_day_1.csv
trades_round_4_day_2-2.csv
trades_round_4_day_3-6.csv
prices_round_4_day_1.csv
prices_round_4_day_2-2.csv
prices_round_4_day_3-3.csv
```

Trade files must contain:

```text
timestamp;buyer;seller;symbol;price;quantity
```

Price files, when present, must contain at least:

```text
timestamp;product;mid_price
```

Raw CSV files are ignored by Git by default.

## CLI Quickstart

```bash
python mark_analyzer.py --data /path/to/round4-data --out output
```

Use a different activity threshold:

```bash
python mark_analyzer.py \
  --data /path/to/round4-data \
  --out output \
  --min-trades 5
```

Missing trade files, invalid schemas, invalid numeric values, or invalid CLI
thresholds produce a non-zero process exit code.

## CLI Output

The CLI writes:

| File | Description |
|---|---|
| `mark_behavior_summary.csv` | Per `(Mark, symbol)` descriptive statistics and behavior label |
| `mark_tactics_<SYMBOL>.png` | Observed Mark buy/sell events with optional mid-price overlay |
| `mark_net_position.png` | Net observed quantity by Mark and symbol |
| `mark_cum_position.png` | Cumulative observed signed quantity by Mark |

If the trade files are valid but contain no matching Mark counterparties, or no
pair satisfies `--min-trades`, the CLI writes an empty summary and exits
successfully. Plot files are skipped when there is no active Mark flow.

## Interactive Dashboard

```bash
streamlit run dashboard.py
```

The dashboard provides:

- data-directory and minimum-trade controls
- Mark, symbol, and day filters
- observed buy/sell scatter plots
- optional mid-price overlay
- net-quantity heatmap
- cumulative signed-quantity chart
- downloadable summary table

Both interfaces import the same functions from `analysis.py`; parsing,
aggregation, threshold filtering, and classification logic are not duplicated.

## Behavior Labels

The default classifier emits the following descriptive labels.

### `Accumulator (Long-Bias)`

Observed net bought quantity exceeds 60% of total observed volume.

### `Distributor (Short-Bias)`

Observed net sold quantity exceeds 60% of total observed volume.

### `Two-Sided Flow (Positive Avg Sell-Buy)`

Both buy and sell observations exist, directional flow is not dominant, and the
historical volume-weighted average sell-minus-buy price difference is greater
than 1 price unit.

This does **not** imply that the counterparty is a market maker or profitable.

### `Balanced / Opportunistic`

The observations do not meet one of the previous heuristic thresholds.

### `Inactive`

The aggregate contains no observed volume. This label mainly exists to make the
classifier total and explicit; normal summaries exclude empty groups.

Thresholds are intentionally simple and visible in `classify_behavior()`.

## Tests

Run:

```bash
python -m pytest
```

The suite enforces at least 85% statement coverage for `analysis.py` and covers:

- CSV parsing
- filename/day parsing
- required-column validation
- numeric validation
- positive-quantity validation
- global timestamp creation
- Mark-side extraction
- signed quantities
- weighted summary statistics
- one-sided-flow handling
- behavior classifications and precedence
- minimum-trade filtering
- header-only files
- empty/no-Mark datasets
- CLI error exit behavior
- CLI empty-output behavior
- end-to-end CLI generation of summary and static plots

## Code Quality

```bash
python -m ruff format --check .
python -m ruff check .
python -m compileall -q analysis.py plots.py mark_analyzer.py dashboard.py
```

GitHub Actions runs formatting, linting, compile checks, and tests on Python
3.11 and 3.12. The test configuration fails below 85% statement coverage for
`analysis.py`. A separate CI job audits pinned runtime dependencies with
`pip-audit`.

## Known Limitations

- Analysis is descriptive and historical only.
- Counterparty IDs beginning with `Mark` are selected by a naming convention.
- The tool does not reconstruct complete counterparty inventory outside the
  supplied logs.
- `avg_sell_minus_buy_px` is not a P&L or markout measure.
- No out-of-sample predictive evaluation is performed.
- Behavior-label thresholds are heuristic and not statistically calibrated.
- Global timestamps assume the competition's day-separated timestamp format.
- Static plots are intended for exploratory analysis, not benchmark-quality
  performance measurements.
- No live trading or order execution is implemented.

## Roadmap

The Sprint-0 repository cleanup is complete when the documented quickstarts and
CI checks pass.

Potential future research work belongs in a broader quant-research repository
rather than being presented here as validated trading logic:

- markout analysis at explicit future horizons
- out-of-sample counterparty-behavior evaluation
- statistically justified regime detection

## Disclaimer

This repository is an independent analytical tool for the IMC Prosperity 4
competition. It is not affiliated with or endorsed by IMC Trading. Competition
data remains subject to the applicable competition terms.

## License

MIT License. See [`LICENSE`](LICENSE).