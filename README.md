# NSE research harness

> **Research only. Not investment advice. Paper trading only.** Nothing here places real orders, and
> no result in this repository is a forecast or a recommendation to trade.

A Python research harness for testing trading hypotheses on Indian equities (NSE) and crypto funding
data. It was built to try to **falsify** ideas, not to trade them. I directed the research and wrote
the code with Claude Code.

## What the research found

About 50 hypotheses were tested across two markets. Only one survived the robustness gates. The full
record, including everything that failed, is in [`research/FINDINGS.md`](research/FINDINGS.md).

| | Idea | Result |
|---|---|---|
| E2 | NSE 12-1 residual, sector-neutral momentum | Passes walk-forward (WFE 0.82), Monte Carlo and sensitivity gates. 104 months, t=2.82, median +93.9 bps, Sharpe 0.96, +10.89%/yr **excess** over the eligible universe. |
| E1 | Crypto delta-neutral funding carry | **Decayed.** Pooled t=6.00 comes almost entirely from 2020-21 (+40.8%/yr). 2022-26 gives t=1.31 and +1.2%/yr. Not deployable. |

Caveats, from the findings document: survivorship bias makes the E2 figure an optimistic ceiling, the
recent half of E2 is not independently significant (t≈1.07), and E2 needs enough capital to hold the
positions (small accounts are not viable). An early intraday strategy that looked like a "71% win rate"
was the best of 900 parameter combinations and scored 33.7% out of sample. It was an artifact of the
sweep, and the fixes that prevent a repeat are documented.

## Method

- Leak-free backtesting with a **capital-aware NSE fee model** (`trading_fees.py`).
- Judge signals by **t-statistic and median**, not by P&L or mean.
- **Calibrated null** distributions (turnover-matched) so a signal is compared with what luck produces.
- **Walk-forward, Monte Carlo, jackknife and sensitivity gates** before anything is believed.
- Drop-top-N tests: one rejected breakout idea was carried by just 2% of its trades, and no exit rule
  fixed the median.

## Layout

| Path | What |
|---|---|
| `backtest/` | Factor engine, momentum and funding-carry studies, robustness and null tests |
| `risk/` | Position sizing, trade validation, carry liquidation model |
| `alpha/`, `volatility/` | Factor mining and volatility forecasting experiments |
| `momentum_monthly.py`, `carry_weekly.py` | The two paper-trading loops |
| `specs/`, `tickets/` | Specifications and work tickets for the two candidate edges |
| `research/FINDINGS.md` | Master record of every hypothesis and its verdict |
| `archive/rejected_hypotheses/` | The ideas that failed, with the code that tested them |
| `learning/` | Study notes |

## What is not included

Market data, API credentials, any live-order or broker execution code, and the earlier LLM-agent
trading stack I deprecated. Scripts expect you to fetch your own data (NSE bhavcopy, yfinance,
exchange funding-rate history), and a few archived scripts import modules that are not in this
repository. This is a record of the research and its tooling, not a one-command reproduction.

## Setup

```
pip install -r requirements.txt
```

Copy nothing secret into the repository. Credentials, if you need any for a data source, belong in a
local `.env` file that is git-ignored.

## Disclaimer

This is a personal research project. Backtested and paper-traded results are hypothetical, are
subject to the biases described above, and do not guarantee any future result. I am not a registered
investment adviser and this is not investment advice.
