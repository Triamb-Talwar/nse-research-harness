# T2 — Paper-trading harness for funding carry
**Priority: P1 — after T1. Depends on T1's margin policy.**

## Context
`momentum_monthly.py` is the working template: it ranks using only data available today, logs
picks with reference prices, and scores the previous period against a benchmark. E1 needs the
same thing so a live track record accumulates while the liquidation question is settled.

## Goal
`carry_weekly.py` in the repo root — run once a week, same day.

## What to build
1. **Rank**: pull current funding rates (`backtest/funding_alpha.load_funding_panel`), compute the
   trailing 7-day mean, select the top 10 coins per `specs/E1_funding_carry.md` §2.
2. **Print an execution sheet**: for each coin, the spot notional to buy, the perp notional to
   short, and the margin to post (use the buffer T1 recommends).
3. **Log** to `paper_carry_log.json`: date, picks, funding rates at selection, reference spot and
   perp prices, and the margin policy used.
4. **Score the previous week**: realised funding collected per coin, minus modelled costs, versus
   what the backtest expected. Maintain a running track record.
5. **Flag regime risk**: if the universe-median funding rate is negative for 3+ consecutive days,
   print a prominent warning — that is the 2022/2026 condition where the strategy lost money.

## Acceptance criteria
- [ ] `.venv/Scripts/python.exe carry_weekly.py` runs clean, no API key needed
- [ ] Idempotent: re-running on the same day overwrites that day's entry, never duplicates
- [ ] Prints per-coin spot notional, perp notional, and required margin
- [ ] Scores the prior week and prints a cumulative track record with expected-vs-realised
- [ ] Negative-funding regime warning implemented and tested
- [ ] Records the margin buffer used, so entries stay comparable if the policy changes

## Do NOT
- Do not place any real orders. This prints and logs only.
- Do not silently change the selection rule.
