# T1 — Liquidation & margin model for funding carry
**STATUS: COMPLETE (Claude, 2026-08-25). Result in `specs/E1_funding_carry.md` §6.1.**
**Outcome: E1 SURVIVES.** 50% buffer -> t=6.02 (baseline 6.00), +6.9% on total capital.
Implementation: `risk/carry_liquidation.py`. Codex: T2 now unblocked.

---

# T1 — Liquidation & margin model for funding carry
**Priority: P0 — BLOCKING. No real capital touches E1 until this is done and reviewed.**

## Context
`specs/E1_funding_carry.md` describes a verified edge (t=6.00, Sharpe 2.35, MDD −4.5%).
That MDD is **not trustworthy** because the backtest models only the funding cash flow. It
assumes both legs are held to the end of each period.

In reality the **short perpetual leg is margined and can be force-liquidated**. A violent rally
closes the short at a loss while the long spot leg is still open — converting a delta-neutral
position into a realised directional loss. This is the single largest unquantified risk in the
project, and the only reason the strategy is not deployment-ready.

## Goal
Quantify how often, and how badly, the carry strategy would have been liquidated over the 9-year
sample — and produce a margin policy that reduces it to an acceptable level.

## What to build
`risk/carry_liquidation.py`

1. **Margin simulation.** For each held position, track the short perp's margin ratio bar by bar
   (daily is acceptable; intraday high/low is better — `data/crypto_universe.py` panels already
   carry `high` and `low`).
   - initial margin = configurable fraction of notional (test 20%, 33%, 50%, 100%)
   - maintenance margin = configurable (default: Binance-like tiered, approximate is fine —
     document the assumption)
   - liquidation triggers when unrealised loss on the short exceeds available margin
2. **Use INTRADAY EXTREMES, not closes.** A position can be liquidated on a wick and still close
   green. Using daily closes will understate liquidations — that would repeat exactly the kind of
   optimistic-assumption error catalogued in `research/FINDINGS.md` §2.
3. **Realistic liquidation handling:** on liquidation, close the short at the trigger price with
   a slippage penalty, keep the (now unhedged) spot leg until the next rebalance, and record the
   realised P&L including the resulting directional exposure.
4. **Re-run the headline backtest** with liquidation enabled and report the same metric set as
   `backtest/funding_carry.py` (n, mean, median, t, hit, ann, Sharpe, MDD, worst period).

## Acceptance criteria
- [ ] Runs as `.venv/Scripts/python.exe risk/carry_liquidation.py`, uses cached panels, no new API keys
- [ ] Reports **liquidation frequency** (% of positions, % of periods with ≥1 liquidation)
- [ ] Reports the metric set **with and without** liquidation, side by side, so the delta is explicit
- [ ] Sweeps the margin buffer (20/33/50/100% of notional) and shows the trade-off:
      thicker buffer = fewer liquidations but more capital tied up per coin
- [ ] Reports **worst single period** and the **5th percentile** period under each buffer
- [ ] Explicitly states every assumption made about the exchange's margin rules
- [ ] Uses intraday high/low, not closes (state clearly if unavailable for some coins)

## Definition of done
A recommended margin buffer with a number attached: *"at X% buffer, liquidations occur in Y% of
periods, and net t falls from 6.00 to Z."* If Z < 2, **E1 is not deployable** and the spec must be
updated to say so.

## Do NOT
- Do not change the selection rule (top-10 trailing 7d funding). It is verified; varying it
  invalidates the controls in `backtest/funding_control.py`.
- Do not report only the favourable buffer. Report the whole sweep.
- Do not use daily closes for the liquidation check.
