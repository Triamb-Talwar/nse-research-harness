# T3 — Port the robustness gates onto the live engine
**Priority: P2**

## Context
`archive/deprecated_strategies/robustness.py` implements the three gates CLAUDE.md §13 mandates —
walk-forward (WFE > 0.7), Monte Carlo (1000 runs, 5th percentile > 0), and ±20% parameter
sensitivity. It was archived because it is coupled to `strategy_search.py`, the 900-combination
sweep that produced the project's original false positive.

The gates themselves are sound and generic. They are currently unusable against either live edge.

## Goal
`backtest/robustness_v2.py` — the same three gates, working against the current engines.

## What to build
Port `walk_forward`, `monte_carlo`, and `param_sensitivity` to accept the record format produced
by `backtest/factor_engine.backtest()` and `backtest/crypto_factors.backtest()` (both return a
list of dicts with `date`, `year`, excess and cost fields).

Then run all three gates against **both** verified edges and report pass/fail:
- E2 momentum: `specs/E2_momentum.md` §2 config
- E1 carry: `specs/E1_funding_carry.md` §2 config

## Acceptance criteria
- [ ] All three gates run against both edges from one entry point
- [ ] Monte Carlo reports 5th-percentile total AND 5th-percentile max drawdown
- [ ] Walk-forward reports the WFE ratio explicitly
- [ ] Parameter sensitivity perturbs the config parameters named in each spec
- [ ] Prints a clear PASS/FAIL per gate per edge, and an overall verdict
- [ ] Does NOT import anything from `archive/`

## Note
A FAIL here is a real result, not a bug to work around. Report it and stop.
