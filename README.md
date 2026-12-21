# NSE research harness

> **Research only. Not investment advice. Paper trading only.** Nothing here places real orders, and no
> result in this repository is a forecast or a recommendation to trade.

**A Python harness for testing trading ideas on Indian equities and crypto funding data, built to catch
its own false positives: of about 50 hypotheses tested, one survived.**

Most backtests flatter you. This one is designed to prove itself wrong: fees that depend on position
size, calibrated random nulls, walk-forward, Monte Carlo and sensitivity gates, and median-over-mean
rules. The most useful result is how many attractive ideas it killed. I directed the research and wrote
the code with Claude Code.

## Results

The full record, including everything that failed, is in [`research/FINDINGS.md`](research/FINDINGS.md).

| | Idea | Verdict |
|---|---|---|
| E2 | NSE 12-1 residual, sector-neutral momentum | **Passes** walk-forward (WFE 0.82), Monte Carlo and sensitivity gates. 104 months, t=2.82, median +93.9 bps, Sharpe 0.96, +10.89%/yr excess over the eligible universe. |
| E1 | Crypto delta-neutral funding carry | **Decayed.** Pooled t=6.00 comes almost entirely from 2020-21 (+40.8%/yr). 2022-26 gives t=1.31 and +1.2%/yr. Not deployable. |
| Intraday | A strategy that showed a "71% win rate" | **Artifact.** It was the best of 900 parameter combinations and scored 33.7% out of sample. |

The single best argument in the findings document is E1: a pooled statistic hid the decay, and only the
fixed-config walk-forward revealed it.

## How it works

- **Leak-free backtests** with a capital-aware NSE fee model (`trading_fees.py`).
- **Judge by t-statistic and median**, not by P&L or mean, with drop-top-N tests. One rejected breakout
  idea was carried by just 2% of its trades.
- **Calibrated nulls** (turnover-matched) so a signal is compared with what luck produces.
- **Gates before belief:** walk-forward, Monte Carlo, jackknife and sensitivity analysis.
- **Paper-trading loops** (`momentum_monthly.py`, `carry_weekly.py`) for the candidate edges, with
  specifications and tickets in `specs/` and `tickets/`.

## Tech stack

Python, pandas, NumPy, SciPy, vectorbt, DuckDB, PyArrow and nselib/yfinance for data. The volatility
experiments use a Hugging Face forecasting model through PyTorch.

## Layout

| Path | What |
|---|---|
| `backtest/` | Factor engine, momentum and funding-carry studies, robustness and null tests |
| `risk/` | Position sizing, trade validation, carry liquidation model |
| `alpha/`, `volatility/` | Factor mining and volatility forecasting experiments |
| `specs/`, `tickets/` | Specifications and work tickets for the two candidate edges |
| `research/FINDINGS.md` | Master record of every hypothesis and its verdict |
| `archive/rejected_hypotheses/` | The ideas that failed, with the code that tested them |
| `learning/` | Study notes |

## How to run

```
pip install -r requirements.txt
```

Fetch your own data (NSE bhavcopy, yfinance, exchange funding-rate history) and point the scripts at it.
The repository ships no market data, no credentials and no live-order code. Put any credentials a data
source needs in a git-ignored `.env`.

## Honest limits

- **Survivorship bias.** Today's Nifty 500 excludes delisted names, so +10.89% is an optimistic ceiling,
  not a forecast.
- **E2 is not independently significant in its recent half** (t≈1.07) and needs enough capital to hold
  the positions, so small accounts are not viable.
- **Paper trading only.** Nothing was ever traded with real money, and forward paper results can't
  verify the edge for years.
- **Not a one-command reproduction.** Data is not included, and a few archived scripts import modules
  that are not in this repository.
- **No test suite is included**; the checks live in the research scripts themselves.

## Disclaimer

This is a personal research project. Backtested and paper-traded results are hypothetical, are subject
to the biases described above, and do not guarantee any future result. I am not a registered investment
adviser and this is not investment advice.
