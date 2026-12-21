# Pairs Trading / Statistical Arbitrage on Liquid NSE Names — Findings

**Date:** 2026-08-25
**Code:** `backtest/pairs_research.py`
**Raw output:** `backtest/results/pairs_run.log`
**Data:** 125 of 126 `TRADING_UNIVERSE` names (TMCV had no yfinance history), 2473 daily sessions,
2016-08-25 → 2026-08-25, 293,348 bars. 35 walk-forward windows.

---

## 1. VERDICT

# NO — there is no verified edge.

Cointegration-based pairs trading on liquid NSE names is **not merely unprofitable after costs —
it carries no gross information at all.** The spread's forecastable component is
statistically indistinguishable from zero *before* a single rupee of fees is deducted, and
the Engle-Granger screen used to select pairs has **zero out-of-sample forecasting power**.

This is a stronger negative than the previous three results. `gap_fade` and `52w_breakout` at
least had a real gross effect that costs or distribution shape then destroyed. Here there is
nothing to destroy.

---

## 2. THE KEY NUMBERS

### Primary specification
Walk-forward 252d train → 63d trade, rolling. Pairs formed by training-window correlation ≥ 0.50,
OLS log-price hedge ratio, Engle-Granger ADF ≤ -3.34 (5% critical value, N=2), half-life 1–60d.
Entry `|z| > 2`, exit `|z| < 0.5`, stop `|z| > 4`, time stop 20d. Both legs must have ≥ Rs200 Cr
20-day average turnover **on the signal day**. Entry and exit at the **next** open.

All figures in **bps of one leg's Rs50,000 notional**, so `cost = 52 bps/leg × (1+beta)` — the
task brief's ~104 bps bar at beta = 1.

| metric | value |
|---|---|
| n trades | **376** |
| gross mean | **+18.3 bps** |
| gross **median** | **+8.5 bps** |
| gross t-stat | **0.67** ← not significant *before costs* |
| average cost | 94.0 bps |
| **net mean** | **-75.7 bps** |
| **net median** | **-82.9 bps** |
| net t-stat (naive) | -2.78 |
| net t-stat (month-clustered) | -1.29 |
| net t-stat (pair-clustered) | -0.94 |
| hit rate | 37.5% |
| avg hold | ~14 sessions |
| exits | **stop 233 / time 105 / target 38** |

Only **10% of trades ever reached the target**. 62% hit the `|z| > 4` stop. The spread does not
come back.

### Year by year (net of realistic cost)

| year | n | mean bps | median bps | t | hit% |
|---|---|---|---|---|---|
| 2019 | 8 | -183.0 | -161.1 | -0.93 | 25.0 |
| 2020 | 93 | -168.7 | -151.2 | -3.72 | 31.2 |
| 2021 | 121 | -47.4 | -67.7 | -0.81 | 42.1 |
| 2022 | 28 | +42.4 | +0.1 | 0.41 | 50.0 |
| 2023 | 12 | -280.5 | -203.6 | -2.66 | 8.3 |
| 2024 | 47 | -53.2 | -87.6 | -0.89 | 34.0 |
| 2025 | 46 | -45.0 | -78.8 | -0.66 | 41.3 |
| 2026 | 21 | +55.0 | -7.3 | 0.46 | 42.9 |

Negative in 6 of 8 years. The two positive years have n = 28 and n = 21 and a median at or below
zero. There is no regime in which this worked.

### Controls — the placebo is as good as the strategy

| spec | n | gross mean | gross median | gross t | cost | net mean |
|---|---|---|---|---|---|---|
| **COINT** (real strategy) | 376 | +18.3 | +8.5 | 0.67 | 94.0 | **-75.7** |
| **CORR** (cointegration gate removed) | 3,594 | +41.5 | +7.8 | 3.50 | 90.9 | -49.4 |
| **SECTOR** (same sector only) | 144 | +59.3 | +64.0 | 1.37 | 97.3 | -38.0 |
| **RANDOM** (placebo, no filter) | 11,543 | **+19.1** | -17.7 | 2.82 | 88.0 | -68.8 |

**Random pairs have the same gross mean as cointegration-selected pairs (19.1 vs 18.3 bps).**
The entire selection apparatus — correlation filter, OLS hedge ratio, ADF test, half-life
screen — contributes nothing. Removing the cointegration gate (CORR) *increases* gross return.
That is the signature of a filter that is selecting noise.

### Full per-pair distribution (multiple-comparisons check)

30 pairs traded ≥ 5 times. **Only 6 (20%) were profitable.** Median pair mean: **-139 bps.**

| percentile of pair means | p10 | p25 | p50 | p75 | p90 |
|---|---|---|---|---|---|
| net bps | -279 | -242 | -139 | -39 | +194 |

Best: ADANIENT/ADANIGREEN +315 (n=8), HDFCBANK/KOTAKBANK +290 (n=5), LT/M&M +286 (n=5).
Worst: RELIANCE/MARUTI -317 (n=14), NTPC/COALINDIA -314 (n=6), BAJFINANCE/LT -301 (n=6).
Reporting only the best three would have manufactured a "strategy" out of a distribution whose
centre is -139 bps.

---

## 3. WHY IT FAILS — cointegration does not survive out of sample

This is the decisive diagnostic and it explains every other number in this document.

For each pair selected as cointegrated in a training window, the **same ADF test was re-run in the
following out-of-sample quarter** and compared against randomly chosen pairs:

| | selected "cointegrated" pairs | random pairs |
|---|---|---|
| n | 152 | 1,158 |
| median out-of-sample ADF t | -2.19 | -2.03 |
| **still passing ADF ≤ -3.34 out of sample** | **5.9%** | **5.4%** |

**5.9% vs 5.4%.** A pair that cointegrates over the past 12 months is *no more likely* to
cointegrate over the next 3 months than a pair picked at random — and 5.9% is roughly the
false-positive rate you would get from pure noise at a 5% threshold.

Supporting correlations, all effectively zero:

| relationship | correlation |
|---|---|
| ADF t-stat, train → out-of-sample | **+0.046** |
| hedge ratio beta, train → out-of-sample | +0.13 |
| mean-reversion half-life, train → out-of-sample | **+0.019** |

And the spread level itself walks away: out of sample, using frozen training parameters, the
median absolute spread mean drifts **1.38 training-sd** from where it was estimated, and **33% of
pairs drift more than 2 sd**. That is the mechanism behind "233 stops vs 38 targets" — the
z-score is not measuring a deviation that reverts, it is measuring a relationship that has moved.

**The cointegrating relationships are in-sample artifacts.** No entry/exit tuning can fix a
selection step with zero forecasting power.

---

## 4. PARAMETER SENSITIVITY — every variant is net negative

COINT spec, net of realistic cost:

| variant | n | gross mean | gross t | net mean | net median |
|---|---|---|---|---|---|
| entry z=1.5 | 455 | +26.3 | 1.03 | -66.8 | -55.0 |
| entry z=2.5 | 316 | +48.8 | 1.77 | -46.4 | -79.1 |
| entry z=3.0 | 278 | +32.1 | 1.18 | -63.3 | -105.5 |
| exit z=0.0 | 373 | +16.0 | 0.56 | -78.1 | -87.7 |
| exit z=1.0 | 381 | +23.2 | 0.91 | -70.8 | -64.8 |
| max hold 10d | 436 | +5.1 | 0.24 | -89.2 | -87.6 |
| max hold 40d | 346 | +38.4 | 1.07 | -55.7 | -88.3 |
| no stop | 215 | +32.4 | 0.58 | -60.6 | -2.3 |
| rolling causal z (60d) | 215 | +70.4 | 1.42 | -21.5 | **+116.6** |
| liq floor 500 Cr | 156 | +12.2 | 0.32 | -82.6 | -114.4 |
| liq floor 50 Cr | 421 | +13.5 | 0.53 | -80.5 | -88.0 |

**No gross t-stat exceeds 1.8 anywhere in the grid.** Note also that raising the liquidity floor
to Rs500 Cr makes it *worse* and lowering it to Rs50 Cr does not help — so unlike `gap_fade`,
this is not even a hidden illiquidity effect. There is simply nothing there.

### The rolling-z "positive median" is a mechanical artifact

The rolling causal z-score variant flips the median positive (+116.6 bps net, 60.9% hit rate),
which looks like textbook mean reversion. It is not:

| roll-z spec | n | gross mean | gross t | net mean | **net median** | hit% |
|---|---|---|---|---|---|---|
| coint | 215 | +70.4 | 1.42 | -21.5 | +116.6 | 60.9 |
| corr | 2,624 | +21.4 | 1.28 | -70.6 | +85.6 | 55.1 |
| sector | 104 | +155.0 | 2.64 | +62.3 | +130.5 | 67.3 |
| **random (placebo)** | 7,874 | +9.8 | 1.00 | -78.1 | **+78.1** | 53.5 |

**The random placebo has a positive median too.** The positive median is produced entirely by the
entry/exit geometry — many small wins clipped at `|z|<0.5`, a few very large losses at `|z|>4` —
not by pair selection. The mean is what compounds, and the mean is negative everywhere except one
cell.

### That one positive cell (`roll-z sector`, net +62.3 bps) does not survive

It is the single positive result out of roughly 40 specifications tested, which is exactly what
multiple comparisons predicts. Stressing it:

- naive t = 1.06 — **already not significant**
- month-clustered t = 1.18, **pair-clustered t = -0.07** (29 pairs)
- **drop the top 5% of trades (5 of 104) → mean falls to -4.5 bps; drop top 10% → -43.7 bps.**
  Identical lottery-ticket failure to `52w_breakout`.
- year by year: negative in 2019, 2020, 2023. The pooled figure is carried by 2021 (n=40) and
  2026 (**n=3**, +437.8 bps).
- best "pairs": WIPRO/HCLTECH +780.7 (n=4), HDFCBANK/KOTAKBANK +512.0 (n=4) — sample sizes of 4.
- **underpowered:** MDE at t=2 is 117.6 bps, above the 92.7 bps cost bar. This cell could not have
  proved anything even if it were real.

---

## 5. INTRADAY VARIANT — the cleanest kill

Because retail cannot short overnight in the Indian cash market (see §7), the only implementable
version is a same-session pair: enter both legs at the next open on MIS, square off at that
close. This **halves the cost bar** (23 bps/leg, ~46 bps at beta=1) and is the fairest test of
whether any information exists.

| spec | n | gross mean | gross **median** | gross t | cost | net mean |
|---|---|---|---|---|---|---|
| coint | 1,337 | **-1.4** | +1.3 | -0.29 | 41.9 | -43.4 |
| coint roll-z | 690 | +4.8 | +8.0 | 0.65 | 40.9 | -36.1 |
| corr | 16,639 | +1.2 | +2.2 | 0.76 | 40.4 | -39.3 |
| corr roll-z | 8,845 | +2.0 | +4.6 | 0.88 | 40.7 | -38.8 |
| sector | 574 | +13.3 | +12.0 | 2.07 | 42.2 | -28.9 |
| **random (placebo)** | 50,558 | **+3.4** | +2.0 | **3.78** | 38.8 | -35.4 |

Read that last row carefully. **The random placebo has the highest gross t-stat in the table
(3.78) — higher than the cointegrated pairs (-0.29).** The +3.4 bps is a real but economically
meaningless microstructure residual (open-to-close drift on a hedged position), and it is
swamped 11:1 by the 38.8 bps cost.

Intraday CORR year by year (n = 16,639, the largest sample in the study) is **negative in all ten
years**, 2017 through 2026, with t from -1.66 to -12.59. Net mean -39.3 bps against a cost of
-40.4 bps.

**This is the same signature as the five intraday setups tested earlier today: expectancy equals
the fee, almost exactly. We are measuring friction, not skill.**

---

## 6. WAS THE TEST POWERED? (is this a real null or thin data?)

Minimum detectable effect at |t| = 2, given each spec's realised n and per-trade dispersion:

| spec | n | sd bps | MDE(t=2) | cost bar | powered to see the bar? |
|---|---|---|---|---|---|
| COINT frozen-z | 376 | 526 | 54.2 | 94.0 | **YES** |
| CORR frozen-z | 3,594 | 710 | 23.7 | 90.9 | **YES** |
| SECTOR frozen-z | 144 | 519 | 86.5 | 97.3 | YES (marginal) |
| RANDOM frozen-z | 11,543 | 728 | 13.6 | 88.0 | YES |
| COINT roll-z | 215 | 727 | 99.1 | 91.9 | NO — underpowered |
| SECTOR roll-z | 104 | 599 | 117.6 | 92.7 | NO — underpowered |
| COINT intraday | 1,337 | 178 | 9.7 | 41.9 | **YES** |
| CORR intraday | 16,639 | 194 | 3.0 | 40.4 | **YES (13× margin)** |
| RANDOM intraday | 50,558 | 205 | 1.8 | 38.8 | YES |

The specs that matter had ample power. The intraday CORR test could have detected an edge
**one-thirteenth** the size of the cost bar and found +1.2 bps. **This is a real null.** Only the
two rolling-z cells were underpowered — and one of those is the sole positive result, which is
precisely why it should not be believed.

---

## 7. REALITY CHECK — not implementable even if it had worked

Independent of the statistics:

1. **Retail cannot hold a cash-market short overnight in India.** Any multi-day pairs trade needs
   the short leg in stock futures.
2. **SEBI's minimum F&O contract value is ~Rs 15 lakh** (raised Nov 2024). One pair ≈ **Rs 30
   lakh gross notional** in a single trade.
3. Against this account's **Rs 50,000** of capital, that is not a sizing problem — it is
   categorically impossible. It also breaches CLAUDE.md Rule 2 (2% max risk) by orders of magnitude.
4. Only ~180–220 NSE names have stock futures at all, which would further shrink the universe.
5. The intraday variant (§5) sidesteps all of this — MIS permits intraday shorting — and it is the
   most decisively negative test in the study.

---

## 8. WHAT WOULD FALSIFY THIS / WHAT I COULD NOT RULE OUT

Stated honestly, these are the ways this negative result could be wrong:

**Biases that would make the result look BETTER than reality (i.e. reinforce the NO):**
- **Survivorship / selection bias in the universe.** `TRADING_UNIVERSE` is names liquid *today*
  (2026), run back to 2016. Pairs where one leg de-listed or permanently re-rated away are
  systematically absent. The true result is likely *worse* than reported. Fixing this needs a
  point-in-time NSE constituent list, which we do not have.
- **Adjusted-price bias.** yfinance `auto_adjust=True` back-adjusts for splits and dividends, so
  historical log-price levels are not what a trader actually saw. This flatters cointegration
  (adjusted series are smoother). Raw unadjusted prices would likely select even fewer valid pairs.
- **No borrow cost or short availability modelled.** Adding SLB fees makes every number worse.
- **No market-impact model** beyond flat slippage; a Rs50k order in these names is small, so this
  is minor.

**Things that could make it BETTER than tested (what I did NOT rule out):**
- **Intraday-frequency spreads.** Everything here uses daily bars. Genuine stat-arb desks operate
  at minute or sub-minute frequency where mean reversion is stronger. We only have 60 days of 5m
  history, and the earlier intraday work found zero information there too — but a proper test at
  that frequency was not performed.
- **Multivariate / basket cointegration** (Johansen, PCA residual reversion, one stock against a
  sector basket) rather than 2-asset Engle-Granger. Basket hedges are more stable than pairwise
  betas — and beta instability (corr 0.13) is one of the observed failure modes. Not tested.
- **Index-arbitrage or corporate-action pairs** (dual-listed shares, holding-company vs subsidiary
  discounts, merger arb) — structurally cointegrated by a hard mechanism rather than by
  statistical fit. NSE has genuine cases (holdcos, DVRs). These are a *different hypothesis*, not
  a variant of this one, and this study says nothing about them.
- **Shorter re-estimation cycles** (weekly rather than quarterly pair re-formation). Given
  corr(adf_train, adf_oos) = +0.046, unlikely to help, but untested.
- A **longer history** (pre-2016) covering more regimes.

**What would falsify the NO verdict:** a spec showing gross mean > ~95 bps (delivery) or > ~45 bps
(intraday) with a **pair-clustered** t > 2, a **positive median**, positive in a majority of the
10 calendar years, and beating the RANDOM placebo by a clear margin. Nothing in ~40 specifications
came close on even one of those four criteria simultaneously.

---

## 9. REPRODUCE

```bash
cd <repo-root>
set PYTHONIOENCODING=utf-8

# Full study: main specs + controls + year-by-year + per-pair distribution +
# sensitivity grid + rolling-z + intraday + cointegration-persistence + power table.
# ~15 min. First run downloads 10y of daily bars and caches to
# backtest/results/_pairs_daily_cache.pkl; later runs reuse it.
.venv/Scripts/python.exe backtest/pairs_research.py > backtest/results/pairs_run.log 2>&1

# Primary spec + 4 controls only (~2 min)
.venv/Scripts/python.exe backtest/pairs_research.py --quick
```

PowerShell equivalent:
```powershell
$env:PYTHONIOENCODING='utf-8'
.venv\Scripts\python.exe backtest\pairs_research.py > backtest\results\pairs_run.log 2>&1
```

To force a fresh data download, delete `backtest/results/_pairs_daily_cache.pkl`.

**Dependency note:** `statsmodels` is **not** installed in this venv and there is no `pip` in it.
The ADF test and OLS hedge ratio are implemented directly in `pairs_research.py` with numpy.
The ADF implementation was validated against textbook null behaviour: on 400 simulated random
walks it returns mean t = -1.57 with a 5th percentile of -2.93 (published ADF 5% critical value:
-2.86), and its power rises monotonically as the AR(1) coefficient falls (0.795 at phi=0.90,
1.000 at phi=0.80). Residual ADF stats are compared against the **Engle-Granger** critical value
(-3.34 for N=2 with constant), not the plain ADF value, because the cointegrating vector is
estimated from the same data — using -2.86 here would over-reject and manufacture pairs.

---

## 10. BOTTOM LINE

Four hypotheses tested today, four failure modes:

| hypothesis | gross effect real? | why it died |
|---|---|---|
| 5 intraday setups | No (t≈0) | zero information; expectancy = the fee |
| gap_fade | Yes (t=12.3) | illiquidity premium; dies above Rs50 Cr ADV |
| 52w_breakout | Yes (t=4.11) | lottery ticket; median +6 bps vs mean 125 bps |
| **pairs / stat-arb** | **No (t=0.67)** | **selection step has zero out-of-sample power (5.9% vs 5.4% random); random pairs match it exactly** |

Pairs trading was the best-motivated of the four — market-neutral, mean-reverting, multi-day. It
failed harder than any of them. The cointegration screen, which is the entire intellectual content
of the strategy, is indistinguishable from picking pairs with a random number generator.

**Do not paper-trade this. Do not build infrastructure for it.**

The one genuinely useful by-product is `cointegration_persistence()` in `pairs_research.py`: a
cheap, general test of whether *any* pair-selection criterion forecasts itself out of sample. Any
future stat-arb idea should be run through it **before** a backtest is written, because a
selection rule with corr = 0.046 between train and test cannot produce a tradable strategy no
matter how the entries and exits are arranged.
