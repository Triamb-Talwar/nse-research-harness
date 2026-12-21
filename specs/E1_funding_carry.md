# SPEC E1 — Crypto Delta-Neutral Funding Carry

**Status:** ⚠️ **NOT DEPLOYABLE — EDGE HAS DECAYED.** Mechanism is real; the return is not
currently there. See §0 before reading anything else.
**Evidence:** `research/FINDINGS.md` §3 · `backtest/funding_carry.py` · `backtest/funding_control.py`
**Verified:** 2026-08-25 · 274 coins · 9 years (2017-08 → 2026-08) · 339 weekly periods

---

## 0. ⚠️ STOP — THE EDGE HAS DECAYED (found 2026-08-25 by `backtest/robustness_v2.py`)

The headline t=6.00 in §3 is **almost entirely the 2020-21 crypto leverage mania.**

```
2020-2021 (mania)   n= 76   mean +78.5 bps   t=6.00   ann +40.8%   Sharpe 4.97
2022-2026 (since)   n=242   mean  +2.3 bps   t=1.31   ann  +1.2%   Sharpe 0.61

by year:  2020 +31.5%  2021 +45.1%  2022 -2.8%  2023 +2.2%
          2024 +10.2%  2025 -0.8%   2026 -5.7%
```

**Four of the last five years are flat or negative.** At +1.2%/yr with t=1.31, the recent-era
return does not survive real-world frictions (slippage beyond the modelled 12 bps, funding-schedule
changes, exchange risk).

**How this was missed initially:** the earlier half-split (first 5.48 / second 2.85) put 2021's
tail into "first half" and 2024's strong year into "second half", so both halves looked fine. The
FIXED-CONFIG walk-forward gate caught it: 1/3 later folds positive, later mean +2.3 vs first
+75.6 bps (ratio 0.03). **This is exactly what the CLAUDE.md §13 gates exist for.**

**What is still true:** the mechanism is genuine (controls in §4 are clean — top +6.00 / random
-2.41 / bottom -11.20), and liquidation is survivable (§6.1). What is NOT true is that the return
is currently available. Funding compresses when leveraged speculation is not rampant.

**WHAT TO DO:** treat E1 as a MONITORED, DORMANT strategy. `carry_weekly.py` still runs and logs;
its negative-funding regime warning already flags the dead state. If funding widens materially in
a future mania, re-run `backtest/robustness_v2.py` before committing capital. Do not deploy on the
pooled statistics.

---

## 1. What the strategy is

A perpetual future has no expiry date, so exchanges tether its price to spot via a **funding
payment every 8 hours**. When the perp trades above spot (crowded longs), **longs pay shorts**.

Hold, in equal notional size:
- **LONG spot** of coin X
- **SHORT perpetual** of coin X

The two legs cancel directionally. Whatever X does, you are flat. What you collect is the funding
payment. You are being paid for providing liquidity to leveraged speculators.

## 2. Exact configuration (do not vary without re-running the controls)

```
universe        Binance USDT pairs, 30d mean quote volume >= $5,000,000   <- see 2.1
selection       top 10 coins by TRAILING 7-DAY MEAN funding rate
rebalance       weekly
sizing          equal notional per coin; long spot + short perp, 1:1
cost assumed    12 bps per leg (i.e. ~24 bps per coin per rebalance)
```

**N=10 is not arbitrary** — it is the peak of the diversification sweep:
`N=5 t=5.58 · N=10 t=6.00 · N=20 t=5.43 · N=40 t=2.91 · N=80 t=-1.14`

### 2.1 Liquidity floor — RAISED from $300k to $5M (`backtest/carry_liquidity.py`)
The first live run of `carry_weekly.py` selected SCRT, TST, ICX, NOM, GUN, HEMI — all low-cap
alts. At a $300k/day floor, real spreads could be 20-50 bps/side, and §6.2 shows the strategy
dies at 30 bps/leg. So the floor was tested directly.

**Result: the carry gets BETTER in liquid coins** — the opposite of gap_fade, which was real but
lived entirely below a liquidity floor.
```
ADV floor   eligible   periods    t     ann     Sharpe   MDD     20bps/leg  30bps/leg
  none          88       339    5.76  +11.0%    2.26   -4.5%       3.29       0.24
  >= $5M        57       318    5.32  +10.7%    2.15   -4.5%       2.87      -0.15   <- RECOMMENDED
  >= $25M       20       222    4.63  +11.8%    2.24   -3.7%       2.95       0.85
  >= $50M       10       130    4.95  +18.6%    3.13   -1.5%       3.89       2.56
```
**Use $5M.** It keeps 318 of 339 periods and a 57-coin selection pool.

**Do NOT lean on the $50M row** despite its better headline numbers: only 130 of 339 periods
qualify, because 20+ eligible coins only exist in high-activity markets. That is a bull-market
sample bias.

At ~$76 per position against a $5M/day coin you are 0.0015% of volume — market impact is nil.

## 3. Measured performance

```
net    n=339  t=6.00  median +6.0 bps  hit 71.1%  ann +11.4%  Sharpe 2.35  MDD  -4.5%
gross  n=339  t=9.76  median +19.8     hit 91.4%  ann +18.4%  Sharpe 3.82  MDD  -1.6%

first half t=5.48 | second half t=2.85     (both independently significant)
2020 +4.93 · 2021 +4.83 · 2022 -2.43 · 2023 +1.74 · 2024 +4.53 · 2025 +1.91 · 2026 -2.07
```

## 4. Why it is believed (the controls)

| Control | Result |
|---|---|
| Ranking matters | TOP **t=+6.00** · RANDOM median **−2.41** (beaten 0/20) · BOTTOM **t=−11.20** |
| Not a blowup artifact | Excluding 30/60 worst-collapse coins (LUNA incl.) **improves** it: 6.32 / 6.34 |
| Accounting sane | top-10 gross 19.8 bps/7d vs universe-median estimate 19.5 bps (1.0×) |

**The mechanism is subtle and must be understood before sizing:** top-10 selection earns roughly
the *universe median* funding — barely more than average. But *random* selection scores −2.41.
**The ranking is not harvesting extra funding; it is avoiding the catastrophic left tail of
negative-funding coins.** All the damage lives in that tail. This is why bottom-funding is
violently negative, and why the selection rule must never be relaxed.

## 5. Capital

Crypto fees are **percentage-based**, so unlike NSE momentum there is **no fee-driven capital
floor**. Cost is 0.10% of position at any size.

```
Rs  50,000 / 10 coins -> ~Rs2,500 (~28 USD) spot per coin + equal margin reserve
Rs1,00,000 / 10 coins -> ~Rs5,000 (~57 USD) spot per coin + equal margin reserve
```
Binance minimum order is ~5-10 USD notional, so even ₹50,000 clears it. **The binding constraint
is the liquidation margin buffer (§6.1), not capital efficiency.**

## 6. BLOCKERS — must be resolved before any real money

### 6.1 Liquidation — RESOLVED by T1 (`risk/carry_liquidation.py`)
Modelled explicitly using daily HIGHs, isolated margin, 0.5% maintenance, 20 bps liquidation
slippage. **The edge survives, at a capital cost.**

```
buffer  liq px  % positions liq'd  % periods   net t   ann/notional  ann/CAPITAL
  20%   1.20x        23.6%           77.3%      3.05       +4.1%        +3.4%
  33%   1.33x         9.7%           51.0%      5.61       +8.6%        +6.5%
  50%   1.50x         3.9%           26.8%      6.02      +10.4%        +6.9%   <- RECOMMENDED
 100%   2.00x         0.8%            7.7%      6.03      +11.3%        +5.7%
 200%   3.00x         0.2%            1.8%      6.04      +11.4%        +3.8%
```

**RECOMMENDED: 50% margin buffer.** Capital = 1.5x notional per coin. t=6.02 (baseline was 6.00),
median +5.7 bps, MDD -4.6%, worst period -127 bps. **Return on TOTAL capital: +6.9%/yr.**

#### 6.1.1 THE MANDATORY OPERATIONAL RULE — worth 5 t-stat points
**If the short perp is liquidated, CLOSE THE SPOT LEG IMMEDIATELY.**
The legs still cancel at the liquidation price (short loses P_liq-P0, spot gains exactly that),
so the realised loss collapses to slippage plus forgone funding. Riding the now-unhedged long to
period end instead is catastrophic:

```
                        managed (close spot)   unmanaged (ride it)
  50% buffer   net t         6.02                    0.89
               MDD          -4.6%                  -42.9%
               worst      -127 bps               -1759 bps
```
Same strategy, same liquidations — the only difference is the next few minutes.
**THIS MUST BE AUTOMATED, NOT MANUAL.** It is the single highest-leverage line of code in E1.

### 6.2 Cost sensitivity is severe — the tightest economic constraint
```
at the $5M liquidity floor (recommended config):
  12 bps/leg -> t=5.32   20 bps/leg -> t=2.87   30 bps/leg -> t=-0.15 (dead)
at a $50M floor the margin is wider:
  12 bps/leg -> t=4.95   20 bps/leg -> t=3.89   30 bps/leg -> t=2.56 (still alive)
```
Requires a fee tier at or below ~20 bps/leg; 12 bps is comfortable. Binance spot taker is 10 bps
(7.5 with BNB), so this is achievable — but **verify YOUR actual realised fees before sizing up.**
Raising the liquidity floor buys margin here, at the cost of a smaller selection pool.

### 6.3 Regime risk
Funding flips negative when longs capitulate. 2022 (t=−2.43) and 2026 (t=−2.07) were losing years.

### 6.4 Counterparty risk
Funds must sit on an exchange. FTX was not hypothetical. Never hold more there than can be lost.

### 6.5 Operational
Requires futures account, margin management, and active liquidation monitoring — materially
harder than a monthly equity rebalance.

## 7. Out of scope / explicitly NOT claimed
- No claim about direction of any coin. The strategy is deliberately delta-neutral.
- No claim that returns persist if the fee tier is worse than 12 bps/leg.
- Survivorship: Binance lists currently-trading pairs; dead coins are absent. Control 2 suggests
  this does not drive the result, but it is not fully removable.
