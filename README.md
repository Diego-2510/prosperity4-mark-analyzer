# prosperity4-mark-analyzer

Counterparty flow analyzer for **IMC Prosperity 4 – Round 4**.

The Fair Trade Watchdog (FTW) revealed that our trading counterparties are
local neuro-robotics research products, all named **"Mark"** followed by a
number. Their IDs were added to the historical trade logs of the Data Capsule.
This tool loads those logs, isolates every Mark with **≥ 3 trades per product**,
classifies their role, and visualizes their tactics on:

- **HYDROGEL_PACK** (Protein Snackpacks)
- **VELVETFRUIT_EXTRACT**
- **VEV_4000 … VEV_6500** (Velvetfruit Extract Vouchers, TTE = 7 days, strikes 4000–6500)

---

## Features

- Loads `trades_round_4_day_*.csv` and `prices_round_4_day_*.csv` automatically
- Builds a day-aware global timestamp (`day × 1e6 + t`)
- Aggregates, per `(mark, symbol)`: `n_trades`, `buy_vol`, `sell_vol`, `net_qty`,
  `avg_buy_px`, `avg_sell_px`, `edge_per_lot`
- Classifies each Mark's role per product:
  - **MarketMaker** — two-sided flow with positive edge
  - **Accumulator (Long-Bias)** — net long > 60 % of volume
  - **Distributor (Short-Bias)** — net short > 60 % of volume
  - **Opportunistic** — anything else
- Exports a clean CSV summary and publication-ready PNGs

---

## Output

All artifacts are written to `./output/`:

| File | Content |
|---|---|
| `mark_behavior_summary.csv` | One row per `(mark, symbol)` with all stats + role |
| `mark_tactics_<SYMBOL>.png` | Price-vs-time scatter, ▲ buys / ▼ sells, mid-price overlay |
| `mark_net_position.png` | Heatmap of net position (Mark × Symbol, RdBu) |
| `mark_cum_position.png` | Cumulative signed position per Mark across all products |

---

## Installation

Requires **Python ≥ 3.9**.

```bash
git clone https://github.com/<your-user>/prosperity4-mark-analyzer.git
cd prosperity4-mark-analyzer
pip install -r requirements.txt
```

---

## Usage

Place the Round-4 CSVs (from the Prosperity Data Capsule) in the repo root or
any folder, then run:

```bash
# CSVs in current directory, threshold = 3 trades
python mark_analyzer.py

# CSVs elsewhere
python mark_analyzer.py --data /path/to/csvs --out ./output

# Tighter threshold
python mark_analyzer.py --min-trades 5
```

Expected file pattern (numeric suffixes are OK):

```
trades_round_4_day_1.csv
trades_round_4_day_2-2.csv
trades_round_4_day_3-6.csv
prices_round_4_day_1.csv
prices_round_4_day_2-2.csv
prices_round_4_day_3-3.csv
```

---

## Example insights (from the provided logs)

| Mark | Dominant role | Key products | Signal |
|---|---|---|---|
| Mark 01 | Accumulator (Long-Bias) | VEV_5300 … VEV_6500 | Informed OTM-voucher buyer — follow direction |
| Mark 22 | Distributor (Short-Bias) | VEV_5400/5500/6000/6500 | Pure counterparty to Mark 01 — matched-book |
| Mark 14 | MarketMaker | HYDROGEL_PACK, VEV_4000 | Quotes a positive edge; trade only on mispricing |
| Mark 38 | Opportunistic / Liquidity Taker | HYDROGEL_PACK, VEV_4000 | Pays the spread — fade, don't follow |
| Mark 49 | MarketMaker (slight short) | VELVETFRUIT_EXTRACT | Mild bearish hedger |
| Mark 55 | Opportunistic | VELVETFRUIT_EXTRACT | High-volume noise |
| Mark 67 | Accumulator (Long-Bias) | VELVETFRUIT_EXTRACT | Buy-only flow — bullish extract signal |

---

## Interactive Dashboard

For exploration with zoom/pan and on-the-fly filtering, run the
Streamlit app instead of the CLI:

```bash
pip install -r requirements.txt
streamlit run dashboard.py
```

Opens a local web UI at <http://localhost:8501> with:

- **Sidebar filters**: data folder, min. trades, symbols, marks, day range,
  mid-price overlay, log scale
- **Tab 1 – Tactics per symbol**: Plotly scatter with buys (▲) / sells (▼),
  mid-price overlay, click legend to hide/show marks, box-zoom by dragging
- **Tab 2 – Heatmap**: net position per Mark × Symbol
- **Tab 3 – Cumulative position**: per-mark equity-like curves, unified hover
- **Tab 4 – Summary table**: sortable grid with role classification and CSV export

Shortcuts inside every chart:
- **Zoom**: drag a box on the plot area
- **Pan**: hold Shift and drag
- **Reset**: double-click
- **Hide/show series**: click on legend entries

---

## Project structure

```
prosperity4-mark-analyzer/
├── mark_analyzer.py        # main script (CLI)
├── requirements.txt
├── README.md
├── LICENSE
└── output/                 # generated on first run (gitignored)
```

---

## Roadmap

- [ ] IV-smile fit across VEV strikes (à la P3 volcanic vouchers)
- [ ] Counterparty-aware `Trader` class for live submission
- [ ] Rolling-window role detection (intraday regime shifts)
- [ ] Streamlit dashboard

---

## Disclaimer

This repository is an independent analytical tool for the IMC Prosperity 4
competition. It is not affiliated with or endorsed by IMC Trading.
Competition data shared here remains subject to IMC's terms of use.

## License

MIT
