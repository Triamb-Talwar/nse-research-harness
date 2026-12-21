# Research Findings — Master Record
**Date of full audit: 2026-08-25** · Every number here is reproducible from `backtest/`.

---

## 0. TL;DR

Roughly **50 distinct hypotheses** were tested across two markets and four data types.
**Two survived initial testing. Only ONE survived the robustness gates.**

- **E2 momentum PASSES** walk-forward (WFE 0.82), Monte Carlo (5th pct +4,340 bps), sensitivity.
- **E1 carry FAILS walk-forward.** The mechanism is real but the return decayed after 2021:
  2020-21 gave +40.8%/yr (t=6.00); 2022-26 gives +1.2%/yr (t=1.31). Pooled statistics hid it.
  **This is the single best argument in this document for running the gates on everything.**

| | Edge | t | Sharpe | MDD | Status |
|---|---|---|---|---|---|
| **E1** | Crypto delta-neutral funding carry | 6.00* | 2.35 | −4.5% | ⚠️ **DECAYED — not deployable.** *t is 2020-21 mania; 2022-26 is t=1.31, +1.2%/yr |
| **E2** | NSE 12-1 residual sector-neutral momentum | 2.82 | 0.96 | −12.6% | ✅ **Verified. PASSES all 3 robustness gates.** Capital-constrained |

Everything else is in §4 (rejected) — kept because knowing what does *not* work is most of the value.

---

## 1. THE TWO GENERALISABLE LESSONS

These matter more than either individual edge, because they explain all ~48 failures.

### 1.1 Positive mean + negative median = lottery ticket, not a strategy
Nearly every price-forecast strategy tested showed this shape. Asset returns are violently
right-skewed, so a small basket inherits that skew and a handful of names carry the average.

Examples: 52w_breakout (mean +125, median +6) · crypto mom_14 (mean +74, **median −40**) ·
network momentum (mean +49, **median −2**) · reversal · gap_fade · delivery.

**Rule: judge by MEDIAN, never mean. Run the drop-top-N test.**

### 1.2 Risk premia beat forecasts
A forecast says "this will go up" and must be *right*. A risk premium is a cash flow paid for
bearing a risk, and gets paid regardless of direction.

The two survivors are exactly the two that escaped the skew:
- **E1 funding carry** — not a forecast at all. Paid by crowded longs.
- **E2 momentum** — a *weak* signal (IC 0.03) rescued by **diversification across 20 names**,
  which converts skew into a stable median.

**Demonstrated directly (crypto mom_30, median by portfolio width):**
`top 5%: −88.1 → 10%: −51.9 → 20%: −3.2 → 30%: −0.4 → 50%: +8.1`
and max drawdown `−203% → −37%`. Mean falls, median rises, drawdown collapses.
**The edge is in the diversification structure, not the signal.**

### 1.3 Two corollaries earned the hard way
- **IC ≠ tradeable edge.** Short-term reversal (IC t=2.87) and delivery % (IC t=3.60) both had
  strong cross-sectional information and *no* top-decile edge. IC measures the whole
  cross-section; you only trade the tail. Necessary, not sufficient. Seen twice.
- **US factor research does not transfer to NSE.** lowvol (t=0.76), skewness (0.01), MAX effect
  (1.71), illiquidity (−1.12) — all null. Vol-scaled momentum (Barroso) actively *hurt*.

---

## 2. METHODOLOGY (why these numbers can be trusted)

Every result was produced under the same discipline. This section exists because the project's
prior "71% win rate" was an artifact, and the fixes below are what prevent a repeat.

1. **No lookahead, structurally.** Rank on bar *t*, execute at the **open of t+1**. No price used
   for ranking is ever used as an execution price.
2. **Calibrated nulls.** A random-signal null MUST centre on ~0. If it does not, the harness is
   broken and every number is void.
   *This caught a real bug*: random portfolios churn ~90%/month and pay costs the benchmark does
   not, so the naive null sat at t=−2.94 instead of 0 — penalising churn, not measuring skill.
   Fixed with (a) gross comparison and (b) turnover-matched AR(1) nulls.
   A centred null is also the cheapest proof of no lookahead: a leaky engine produces "edge" from
   random input.
3. **Median, not mean** (§1.1), plus drop-top-N and winsorisation.
4. **Jackknife by year** — drop each year in turn; a real edge survives all of them.
5. **Capital-aware costs.** Flat brokerage amortises differently by position size:
   `cost_bps(N, C) = (47.20 / (C/N)) × 10000 + 32`. A flat "52 bps" assumption silently
   understates a portfolio's cost.
6. **Pre-specified hypotheses** where possible (published literature), so a positive result is
   confirmatory rather than mined.

### Bugs found in our own harness (all fixed — listed so they are not repeated)
- Benchmark evaluating to exactly zero (`mkt_cum[i]/mkt_cum[i] − 1`), so "market-neutral" figures
  were never adjusted. Inflated results ~3×.
- Open→close returns benchmarked against close→close market returns (mismatched windows).
- **Grid misalignment, three times.** A sparse score series whose bar indices did not intersect
  the backtest's rebalance grid silently dropped every period. Always ffill or explicitly align.
- Universe too small for a decile: "top 15 of 35 eligible" is the top 43%, not a decile.

---

## 3. THE TWO VERIFIED EDGES

Full specs live in `specs/`. Summary only here.

### E1 — Crypto delta-neutral funding carry ⚠️ DECAYED, NOT DEPLOYABLE
Long spot + short perpetual on the top-10 trailing-funding coins, weekly rebalance.
Delta-neutral; the return is the funding payment crowded longs make to shorts.

```
274 coins, 9 years (2017-2026), 12 bps/leg
  net    t=6.00   median +6.0 bps   hit 71.1%   ann +11.4%   Sharpe 2.35   MDD  -4.5%
  gross  t=9.76   median +19.8      hit 91.4%   ann +18.4%   Sharpe 3.82   MDD  -1.6%
  halves: 5.48 / 2.85 (both significant) · 5 of 7 years positive
```
**Controls:** TOP t=+6.00 · RANDOM median t=−2.41 (beaten 0/20) · BOTTOM t=−11.20 (perfect
monotonic ordering) · excluding the 30/60 worst-collapse coins *improves* it (6.32 / 6.34).

**Mechanism (subtle, from Control 3):** top-10 earns roughly the universe *median* funding, not
more — but random selection scores −2.41. **The ranking avoids the catastrophic left tail of
negative-funding coins.** All the damage lives there.

**⚠️ THE DECAY — why this is not deployable (found by `backtest/robustness_v2.py`):**
```
2020-2021 (leverage mania)   n= 76   t=6.00   ann +40.8%   Sharpe 4.97
2022-2026 (since)            n=242   t=1.31   ann  +1.2%   Sharpe 0.61
2020 +31.5% | 2021 +45.1% | 2022 -2.8% | 2023 +2.2% | 2024 +10.2% | 2025 -0.8% | 2026 -5.7%
```
**The headline t=6.00 is almost entirely the 2020-21 mania. Four of the last five years are flat
or negative.** The half-split above (5.48/2.85) missed it because the split fell mid-2023.
The FIXED-CONFIG walk-forward gate is what caught it (later folds +2.3 vs first +75.6 bps).

**What remains true:** the mechanism is genuine (the controls are clean), liquidation is
survivable at a 50% buffer (t 6.00 → 6.02), and the carry gets BETTER in liquid coins
(≥$50M/day: Sharpe 3.13) — the opposite of gap_fade. What is NOT true is that the return is
currently available. Funding compresses when leveraged speculation is absent.

**Status: monitored-dormant.** `carry_weekly.py` still logs it. Re-run the gates if funding
widens in a future mania. Do not deploy on the pooled statistics.

**Other risks (if ever revived):** cost dies at 30 bps/leg at the $5M floor · exchange/
counterparty risk · basis risk.

### E2 — NSE 12-1 residual sector-neutral momentum
Long the top decile of 12-month return (skipping the last month, market-beta removed),
sector-neutralised within NSE industry, monthly rebalance, ADV ≥ ₹25 Cr.

```
Nifty 500, 457 symbols x 104 months
  net  t=2.82  median +93.9 bps  hit 58%  ann +10.89%  Sharpe 0.96  MDD -12.6%
  beats both calibrated nulls at p ~ 0.024 · 10/10 jackknife year-drops pass
```
**Binding constraint — CAPITAL.** Rank configs by t, never by return:
```
Rs   50,000 -> NOTHING viable (best t=1.68)
Rs 1,00,000 -> N=10, ann +12.91%, t=2.02, MDD -25.7%   (+ use --price-cap 3000)
Rs 2,00,000 -> N=20, ann +10.09%, t=2.36, MDD ~-13%    (no price cap)
```
Ranking by *return* instead picks N=3 at +19–20%/yr with t=1.50 and a negative median at N=5.

**Open risk:** the recent half is not independently significant (t≈1.07). Shown to be variance,
not decay (rolling t troughs at 0.16 then recovers to 1.72; H2 beats H1 at higher liquidity
floors). Survivorship bias makes +10.89% an optimistic ceiling.

---

## 4. REJECTED HYPOTHESES (the other ~48)

Code archived in `archive/rejected_hypotheses/`. Full detail in `journal.md`.

| Hypothesis | Verdict | Why it failed |
|---|---|---|
| 5 intraday setups (ORB, fakeout, retest, vwap_revert, vwap_trend, gap_momo) | **Dead** | Zero gross information; −₹140/trade *was* the ₹114 fee load |
| gap_fade | Dead | Real (t=12.30) but an **illiquidity** effect; dies above ₹50 Cr ADV |
| 52w_breakout | Dead | 2% of trades carried it; no exit rule fixed the median |
| Short-term reversal | Dead | IC t=2.87 but no top-decile edge; turnover kills it |
| Pairs / stat-arb | Dead | No edge even gross (t=0.67); random pairs matched cointegrated ones. Retail cannot hold overnight cash shorts in India anyway (~₹30 lakh/pair) |
| Basket / Johansen cointegration | Dead | Random control *beat* Johansen at k=4; cost is k×52 bps |
| NSE delivery % (niche) | Dead | 3y looked good (p=0.032); **6.5y killed it** (t=0.43, negative median) |
| Machine learning (GBM, 16 features) | Dead | t=0.64 vs momentum's 2.82; too little data for nonlinear structure |
| Lead-lag network momentum | Dead | t=1.65 best, negative median |
| Crypto momentum / CTREND / vol-managed | Dead | Positive means, negative medians; best t=2.06 with median −39.9 |
| Fundamental factors | **Not testable** | yfinance gives 5 annual periods; NSE blocks nselib |
| Index-rebalance flow | Not testable | Needs scraped NSE circular history |
| Vol-scaling, regime filters (NSE) | Dead | Both *hurt* |

**Still untested, genuinely open:** bulk/block deal data (`cm.bulk_deal_data` works and carries
**ClientName** — a published record of large informed trades *with the buyer's identity*, absent
from every global dataset).

---

## 5. WHAT NOT TO DO AGAIN

1. **Never rank strategies by return.** Rank by t-stat subject to a positive median.
2. **Never trust a parameter sweep.** The original "71% win rate" was the best of **900
   combinations** on 44 days, on a basket selected from the same sweep's winners. Out-of-sample
   it scored 33.7%.
3. **Never trust IC alone.** Twice now it promised an edge that the top-decile backtest denied.
4. **Never assume a US factor transfers.** Test it here.
5. **Always check the null centres on zero** before believing any p-value.
6. **Get more data before celebrating.** 3 years of delivery data said p=0.032; 6.5 years said
   p=0.194. More data kills false positives — that is what it is for.
7. **RUN THE ROBUSTNESS GATES BEFORE BELIEVING A POOLED t-STAT.** E1 showed t=6.00 pooled, passed
   every control (random/bottom/blowup), survived liquidation modelling — and still turned out to
   be a dead 2020-21 regime effect. Only the fixed-config walk-forward revealed it.
   **A pooled t-stat says nothing about WHEN the return happened.**
8. **Beware a half-split that lands in the wrong place.** E1's 50/50 split showed 5.48/2.85 and
   looked healthy; the era split showed 6.00 vs 1.31. Cut by regime, not by row count.
