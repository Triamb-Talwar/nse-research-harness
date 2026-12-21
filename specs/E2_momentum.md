# SPEC E2 — NSE 12-1 Residual Sector-Neutral Momentum

**Status:** research-verified, deployment-ready at ≥₹1,00,000 (paper harness already live)
**Evidence:** `research/FINDINGS.md` §3 · `backtest/momentum_verify.py` · `backtest/momentum_null.py`
**Verified:** 2026-08-25 · Nifty 500 (457 symbols) · 10 years · 104 monthly periods

---

## 1. What the strategy is

Buy the stocks that have gone up most over the past year — but measured carefully:

- **12-1**: trailing 12-month return, **skipping the most recent month** (the skip avoids
  short-term reversal contaminating the signal)
- **residual**: subtract the portion explained by market beta, so it is genuine stock selection
  rather than a disguised market bet
- **sector-neutral**: rank within NSE industry, so it is not a disguised sector bet
  *(the sector-neutral version tests STRONGER than the raw one — this is what proves it is
  stock selection)*

Hold the top decile, equal weight, rebalance monthly.

## 2. Exact configuration

```
universe        NIFTY 500, ADV >= Rs25 Cr/day
signal          12-1 residual momentum, sector-neutralised within NSE industry
selection       top decile
rebalance       monthly (21 trading days)
execution       rank on bar t, BUY AT THE OPEN of t+1
sizing          equal weight
```

### Capital-dependent parameters — RANK BY t-STAT, NEVER BY RETURN
```
Rs   50,000  ->  NOTHING VIABLE (best t=1.68). Do not deploy.
Rs 1,00,000  ->  N=10, --price-cap 3000, ann +12.91%, t=2.02, MDD -25.7%
Rs 2,00,000  ->  N=20, no price cap,     ann +10.09%, t=2.36, MDD ~-13%   <- preferred
```
**The price cap is capital-dependent and must not be copied across sizes:** at ₹1L/N=10 a ₹3,000
cap improves everything (t 2.02→2.11, weight drift 8.3%→2.8%). At ₹2L/N=20 **no cap wins**
(t 2.36 vs 2.20) because picking 20 names needs the wider pool.

**Why ranking by return is a trap:** it selects N=3 at +19-20%/yr with **t=1.50**, and N=5 has a
**negative median**. A high return at t=1.5 is a coin flip with a big number attached.

## 3. Measured performance

```
net  n=104 months  t=2.82  median +93.9 bps  hit 58%  ann +10.89%  Sharpe 0.96  MDD -12.6%
```
Note: **+10.89% is EXCESS over the eligible universe, not total return.** If the market does
+12%, expect ~+22%. If it does −10%, expect ~0%.

## 4. Why it is believed

| Check | Result |
|---|---|
| Calibrated nulls | p ≈ 0.024 on **both** gross plain-random and turnover-matched nulls |
| Engine soundness | gross null centres at **t=−0.03** → no lookahead bug |
| Jackknife | **10 of 10** year-drops pass |
| Sector-neutral | *stronger* than raw → genuine stock selection |
| Decile width | degrades smoothly 5/10/20/30% → 2.49/2.49/2.50/2.12 |
| Cost sensitivity | survives to 100 bps |
| Replacement attempts | **7 independent attempts failed to beat it** (combination, reversal, buffers, ML, basket cointegration, pairs, delivery data) |

## 5. Known limits

### 5.1 Recent half is not independently significant (t ≈ 1.07)
Established as **variance, not decay**: rolling 36-month t troughs at 0.16 in early 2023 then
**recovers to 1.72**, never going negative; and in the liquidity × half grid, H2 **beats** H1 at
the ₹100 Cr and ₹200 Cr floors — the opposite of what a dying factor does.
**Cannot be resolved by forward testing** — see §5.2.

### 5.2 Forward paper testing cannot confirm this edge
Monthly sd is 363 bps against an +84 bps expected mean.
```
 4 months -> 95% CI [-272, +440] bps    uninformative
12 months -> 95% CI [-121, +290] bps    uninformative
60 months -> 95% CI [  -8, +176] bps    STILL includes zero
~72 months (6 years) needed to confirm at 95%
```
**The deploy decision rests on the backtest, not on forward data.** Forward testing is a
*sanity check* (catches implementation bugs and gross regime breaks), not verification.
Consequence: **reaching ₹2L sooner is strictly better than waiting** — same evidence, better
config, more compounding.

### 5.3 Share-rounding drag (not in the backtest)
```
Rs1,00,000 / 10 (Rs10,000 positions): mean weight drift 10.3%, 8.5% of capital idle in cash
Rs5,00,000 / 10 (Rs50,000 positions): mean weight drift  1.8%, 1.7% idle
```
Roughly a 1pp haircut at ₹1L. The `--price-cap 3000` mitigation cuts drift to 2.8%.

### 5.4 Survivorship bias
Today's Nifty 500 excludes delisted names. **+10.89% is an optimistic ceiling, not a forecast.**
Excess-vs-universe is far more robust to this than absolute return, but not immune.

## 6. Live harness (already running)

`momentum_monthly.py` — run once a month, same date.
```
.venv/Scripts/python.exe momentum_monthly.py --names 10 --capital 100000 --price-cap 3000
.venv/Scripts/python.exe momentum_monthly.py --names 20 --capital 200000
```
Ranks using only data available that day, logs picks + reference prices to
`paper_momentum_log.json`, and scores the previous month against the equal-weight benchmark.
First entry logged 2026-08-25.
