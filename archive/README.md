# Archive — rejected hypotheses and deprecated strategies

Nothing here is live. **No module in the working tree imports from this directory**, and none
should. It is retained for one reason: the findings in `research/FINDINGS.md` are only credible
if they can be reproduced, and reproducing them requires the code that produced them.

**Do not delete.** Do not import. Read `research/FINDINGS.md` §4 first — it has the verdicts.

---

## `rejected_hypotheses/` — tested honestly, found not to work

| File | What it tested | Verdict |
|---|---|---|
| `gap_fade_study.py`, `gap_fade_candidate.py`, `gap_fade_liquid.py` | Fading opening gaps on NSE | **Real but illiquidity-only** (t=12.30 pooled). Net edge falls monotonically as an ADV floor rises and is negative above ₹50 Cr/day. Only tradeable in names too thin to trade. |
| `breakout_test.py`, `breakout_stress.py`, `breakout_trail.py` | 52-week-high breakout, multiple exits | **Lottery ticket.** Median trade +6.1 bps vs mean +125. Dropping the top 2% of trades kills it. Trailing exits made the median *worse*. |
| `daily_signals.py` | 5 daily hypotheses incl. gap fade, event drift, sector momentum | Only gap_fade showed anything, and it failed the liquidity filter. |
| `pairs_research.py` | Cointegration pairs / stat-arb | **No edge even gross** (t=0.67). Random pairs matched cointegrated ones (+19.1 vs +18.3). Cointegration does not persist OOS (5.9% vs 5.4% noise rate). Also structurally unreachable: retail cannot hold overnight cash shorts in India. |
| `basket_cointegration.py` | Multivariate / Johansen baskets | Random control **beat** Johansen at k=4. Cost is k×52 bps against ~zero gross edge. |
| `delivery_alpha.py`, `delivery_verify.py`, `delivery_final.py` | NSE daily delivery % (India-specific data) | **3 years said p=0.032; 6.5 years said p=0.194.** Classic small-sample false positive, killed by more data. IC stays real (t=2.70) but there is no top-decile edge. |
| `ml_crosssection.py` | Walk-forward gradient boosting, 16 features | t=0.64 vs momentum's 2.82. Placebo confirmed the pipeline was sound — there simply is no nonlinear structure findable at this data scale. |
| `signal_zoo.py` | 16 cross-sectional signals measured by rank-IC | Only 4 carry information. Most documented US factors are null on NSE (lowvol 0.76, skew 0.01, MAX 1.71, illiquidity −1.12). |
| `reversal_rescue.py` | Can buffers make short-term reversal tradeable? | No. Gross t never exceeded 1.67 despite an IC t of 2.87. **IC ≠ tradeable edge** — the information is mid-distribution, not in the tail. |
| `buffer_by_capital.py` | No-trade bands for momentum, by capital | Marginal, and only at ₹1L. Buys +0.46pp of return for +8pp of drawdown. Not recommended. |
| `crypto_diversify.py` | Does diversification rescue crypto factors? | The *mechanism* confirmed beautifully (median −88 → +8 as the cut widens) but crypto signals are too weak to survive dilution. Best t=1.58. |
| `cross_sectional.py` | First NSE factor attempt | **Invalid — universe too small.** 125 names with a ₹200 Cr floor left ~35 eligible, so "top 15" was the top 43%, not a decile. Superseded by `backtest/factor_engine.py` on the Nifty 500. |

## `deprecated_strategies/` — superseded infrastructure, or actively harmful

| File | Why it is here |
|---|---|
| `strategy_search.py` | **The 900-combination parameter sweep that produced this project's original fake "71% win rate."** Kept as a cautionary artifact. Do not resurrect it. |
| `robustness.py` | The three CLAUDE.md §13 gates, but coupled to `strategy_search.py`. **Ported to `backtest/robustness_v2.py`** — use that. |
| `signal_quality.py` | Intraday gross-edge harness. Served its purpose (proved all 5 intraday setups carry zero information) and is coupled to `strategy_search.py`. |
| `paper_vwap_revert_watch.py` | Watcher for a disproven setup. Also contained a real bug: sized at **100% of capital**, bypassing the 2% rule and the 20% concentration cap, with a 1× fee gate where 3× was required. |
| `historical_sim.py`, `orb_replay.py`, `vectorbt_validate.py` | Intraday-era backtest infrastructure for strategies since disproven. |
| `fetch_fundamentals.py`, `fetch_prices_panel.py` | Superseded by `data/nse_universe.py`. |
| `live_analysis.py` | Stub tied to the deprecated intraday pipeline. |
