# Tickets — for Codex

## How this works
- **`research/FINDINGS.md`** is the master record. Every number is reproducible from `backtest/`.
- **`specs/`** describes the two verified edges precisely enough to implement.
- **`tickets/`** are the units of work. Each has acceptance criteria that can be checked.
- Claude verifies implementations against the research; Codex writes the code.

## Ground rules — these come from ~50 failed hypotheses, not preference
1. **Judge by MEDIAN, not mean.** Positive mean + negative median = lottery ticket.
2. **Check the null centres on zero** before believing any p-value. A leaky engine produces
   "edge" from random input; a centred null is the cheapest proof there is no lookahead.
3. **Rank by t-stat, never by return.** Ranking by return picks 3-name portfolios at t=1.50.
4. **No lookahead:** rank on bar t, execute at the OPEN of t+1. Never use a ranking price as an
   execution price.
5. **Costs are capital-aware** where a flat fee exists: `(47.20/(C/N))*10000 + 32` bps for NSE.
   Crypto is percentage-based, so no capital floor.
6. **A negative result is a result.** Report it and stop. Do not tune until something passes —
   that is exactly how this project produced a fake 71% win rate.

## Order of work — ALL FOUR COMPLETE (Claude, 2026-08-25)
| # | Ticket | Priority | Blocks |
|---|---|---|---|
| ~~T1~~ | ~~Liquidation & margin model~~ **DONE — E1 survives, 50% buffer, +6.9%/capital** | — | — |
| ~~T2~~ | ~~Carry paper harness~~ **DONE — `carry_weekly.py`, now MONITORING a dormant edge** | — | — |
| ~~T3~~ | ~~Port robustness gates~~ **DONE — E2 PASSES, E1 FAILS (decayed)** | — | — |
| ~~T4~~ | ~~Repo hygiene + archive docs~~ **DONE** | — | — |

## Current state
- **E2 momentum** — deployable at ≥₹1L. Paper harness `momentum_monthly.py` already running,
  first entry logged 2026-08-25. No blocking tickets.
- **E1 funding carry** — ⚠️ **NOT DEPLOYABLE. The edge has decayed.** T3's fixed-config
  walk-forward showed the pooled t=6.00 is almost entirely the 2020-21 leverage mania:
  2020-21 = +40.8%/yr (t=6.00); **2022-26 = +1.2%/yr (t=1.31)**, with four of the last five years
  flat or negative. Mechanism is genuine and liquidation is survivable — the *return* is simply
  not currently there. `carry_weekly.py` remains as a MONITOR; re-run `backtest/robustness_v2.py`
  before ever committing capital.


---

## Session close — 2026-08-25

All four tickets complete. **Net outcome: one deployable edge, not two.**

- **T1** liquidation model → E1 survives liquidation (t 6.00 → 6.02 at a 50% buffer)
- **T2** `carry_weekly.py` → built, and it surfaced that the $300k liquidity floor was far too
  thin. Raised to $5M; the carry gets BETTER in liquid coins (unlike gap_fade).
- **T3** `backtest/robustness_v2.py` → **E2 PASSES all gates. E1 FAILS walk-forward** — its
  pooled t=6.00 is the 2020-21 mania; 2022-26 is t=1.31 / +1.2%/yr. E1 downgraded to dormant.
- **T4** archive READMEs, CLAUDE.md §0PRE rewritten, config.py constant-status map added.

**24/24 live modules import clean. No live module imports from `archive/`.**

### Next work, when you want it
1. **Run `momentum_monthly.py` monthly.** That is the whole live routine.
2. Accumulate toward ₹2L for E2 at N=20.
3. `carry_weekly.py` weekly is optional — it monitors a dormant edge, nothing more.
4. Genuinely untested: bulk/block deal data (`cm.bulk_deal_data` carries **ClientName**).
