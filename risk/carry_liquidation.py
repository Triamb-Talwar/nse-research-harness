"""
T1 — Liquidation & margin model for the funding-carry strategy (2026-08-25).

WHY THIS EXISTS
    backtest/funding_carry.py reports t=6.00, Sharpe 2.35, MDD -4.5%. That MDD models ONLY the
    funding cash flow and assumes both legs are held intact to the end of every period.

    In reality the SHORT PERPETUAL is margined and can be force-liquidated. If a coin rallies hard,
    the exchange closes the short at a loss while the long spot leg is still open. The position
    stops being delta-neutral at the worst possible moment. This is the single largest unquantified
    risk in the project.

THE MECHANICS BEING MODELLED
    Per coin, per period:
        long  spot     notional N at P0
        short perp     notional N at P0, with margin M = buffer x N posted

    The short loses (P/P0 - 1) x N as price rises. The exchange liquidates when that loss eats the
    margin down to the maintenance requirement:

        P_liq = P0 x (1 + buffer - maintenance_margin)

        buffer 100% -> liquidation needs a ~2.0x move    (1x leverage on the short)
        buffer  50% -> ~1.50x
        buffer  33% -> ~1.33x
        buffer  20% -> ~1.20x

    AFTER LIQUIDATION the spot leg is still long and now UNHEDGED until the next rebalance. That is
    the real danger: liquidated near the top, then price falls back, and the round trip is lost.
        short realised:  -(P_liq/P0 - 1) x N   (a loss, plus slippage)
        spot  realised:  (P_end/P0 - 1) x N
        net of the two:  (P_end - P_liq)/P0 x N   -> negative whenever the rally reverses

CRITICAL METHOD CHOICE — INTRADAY HIGHS, NOT CLOSES
    A short can be liquidated on a wick and the bar still closes green. Checking closes would
    systematically understate liquidations, which is precisely the class of optimistic-assumption
    error catalogued in research/FINDINGS.md §2. This uses the daily HIGH.

CAPITAL EFFICIENCY — THE OTHER HALF OF THE ANSWER
    A thicker buffer prevents liquidations but ties up more capital:
        capital per coin = N (spot) + buffer x N (margin) = N x (1 + buffer)
    So a 100% buffer needs 2x the capital and roughly HALVES return-on-capital. Both numbers are
    reported: return on notional, and return on total capital deployed.

ASSUMPTIONS (stated explicitly, per the ticket)
  - maintenance margin 0.5% of notional (Binance-like; approximate, documented)
  - liquidation slippage 20 bps on the short leg
  - isolated margin per position (no cross-margin netting between coins) — CONSERVATIVE
  - liquidation checked once per day against the daily HIGH; true intraday path could be worse
  - no partial liquidations or auto-deleveraging modelled
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.crypto_universe import load_panel
from backtest.funding_alpha import load_funding_panel

MAINT_MARGIN = 0.005        # 0.5% of notional
LIQ_SLIPPAGE_BPS = 20.0
LEG_COST_BPS = 12.0
REBAL = 7
LOOKBACK = 7
N_NAMES = 10


def simulate(fund, closes, highs, buffer_frac, n_names=N_NAMES, rebal=REBAL,
             lookback=LOOKBACK, leg_cost_bps=LEG_COST_BPS, start=200,
             maint=MAINT_MARGIN, liq_slip_bps=LIQ_SLIPPAGE_BPS):
    """
    Returns per-period records with and without liquidation, plus liquidation diagnostics.
    All P&L is expressed in bps of the SPOT NOTIONAL (N), so it is comparable to funding_carry.py.
    """
    dates = fund.index
    recs, prev = [], set()
    liq_events = 0
    positions = 0

    for i in range(start, len(dates) - rebal - 1, rebal):
        trail = fund.iloc[i - lookback:i].mean().dropna()
        elig = [c for c in trail.index
                if c in closes.columns and closes.iloc[i].get(c) == closes.iloc[i].get(c)]
        if len(elig) < n_names * 2:
            continue
        picks = list(trail[elig].sort_values(ascending=False).head(n_names).index)

        window = slice(i + 1, i + 1 + rebal)
        f_win = fund.iloc[window][picks]
        c_win = closes.iloc[window][picks]
        h_win = highs.iloc[window][picks]
        if c_win.empty:
            continue

        per_coin_clean, per_coin_liq, liq_flags = [], [], []
        per_coin_unmanaged = []
        for coin in picks:
            p0 = closes.iloc[i].get(coin)
            if not p0 or p0 != p0 or p0 <= 0:
                continue
            positions += 1
            fseries = f_win[coin].dropna()
            funding_bps = float(fseries.sum()) * 10_000 if len(fseries) else 0.0

            # ---- clean (no liquidation possible): funding only, legs cancel
            per_coin_clean.append(funding_bps)

            # ---- with liquidation
            p_liq = p0 * (1.0 + buffer_frac - maint)
            hi = h_win[coin]
            breach = hi[hi >= p_liq]
            if breach.empty:
                per_coin_liq.append(funding_bps)
                per_coin_unmanaged.append(funding_bps)
                liq_flags.append(False)
                continue

            liq_events += 1
            liq_flags.append(True)
            liq_date = breach.index[0]
            # funding only accrues while the short is open
            f_upto = fseries[fseries.index <= liq_date]
            funding_partial = float(f_upto.sum()) * 10_000 if len(f_upto) else 0.0

            # OPERATIONAL RULE (this is the crux of the whole model):
            #   On liquidation of the short, CLOSE THE SPOT LEG IMMEDIATELY at the same price.
            #   Then the legs still cancel:  short loses (P_liq-P0), spot gains (P_liq-P0).
            #   The realised loss collapses to execution slippage on both legs plus the funding
            #   forgone for the remainder of the period.
            #
            #   The alternative — riding the now-unhedged long to period end — is what an
            #   UNMANAGED position would do, and it is catastrophic. Both are reported so the
            #   value of the discipline is explicit.
            p_end = c_win[coin].dropna()
            p_end = float(p_end.iloc[-1]) if len(p_end) else p_liq

            managed = funding_partial - liq_slip_bps * 2          # close both legs at P_liq
            unmanaged = funding_partial + (p_end - p_liq) / p0 * 10_000 - liq_slip_bps

            per_coin_liq.append(managed)
            per_coin_unmanaged.append(unmanaged)

        if not per_coin_clean:
            continue
        turn = len(set(picks) - prev) / max(1, len(picks))
        prev = set(picks)
        cost = turn * leg_cost_bps * 2

        recs.append({
            "date": dates[i], "year": dates[i].year,
            "clean_bps": float(np.mean(per_coin_clean)) - cost,
            "liq_bps": float(np.mean(per_coin_liq)) - cost,
            "unmanaged_bps": (float(np.mean(per_coin_unmanaged)) - cost
                              if per_coin_unmanaged else float(np.mean(per_coin_liq)) - cost),
            "n_liq": sum(liq_flags), "k": len(per_coin_clean),
        })
    return recs, liq_events, positions


def stat(recs, key, ppy=52):
    if len(recs) < 12:
        return None
    v = [r[key] for r in recs]
    n = len(v); m = statistics.mean(v); sd = statistics.pstdev(v) or 1e-9
    eq = peak = mdd = 0.0
    for x in v:
        eq += x; peak = max(peak, eq); mdd = min(mdd, eq - peak)
    return {"n": n, "mean": m, "median": statistics.median(v),
            "t": m / (sd / math.sqrt(n)),
            "hit": sum(1 for x in v if x > 0) / n * 100,
            "ann": m * ppy / 100, "sharpe": (m / sd) * math.sqrt(ppy),
            "mdd": mdd / 100, "worst": min(v), "p05": sorted(v)[max(0, int(0.05 * n))]}


def line(label, s, cap_mult=1.0):
    """cap_mult scales returns to RETURN ON TOTAL CAPITAL (spot + margin)."""
    if not s:
        return f"  {label:<26} too few periods"
    return (f"  {label:<26} t={s['t']:>5.2f}  MED {s['median']:>7.1f}  hit {s['hit']:>5.1f}%  "
            f"ann/notional {s['ann']:>+6.1f}%  ann/capital {s['ann']/cap_mult:>+6.1f}%  "
            f"Sh {s['sharpe']:>5.2f}  MDD {s['mdd']:>6.1f}%  worst {s['worst']:>7.0f}")


def main():
    panels = load_panel()
    closes, highs = panels["close"], panels["high"]
    fund = load_funding_panel(list(closes.columns))
    common = [c for c in fund.columns if c in closes.columns]
    fund = fund[common].reindex(closes.index).ffill(limit=3)
    closes, highs = closes[common], highs[common]
    print(f"{len(common)} coins | {closes.shape[0]} days | "
          f"{closes.index[0].date()} -> {closes.index[-1].date()}")
    print(f"assumptions: maintenance margin {MAINT_MARGIN*100:.1f}% of notional, "
          f"liquidation slippage {LIQ_SLIPPAGE_BPS:.0f} bps, isolated margin, daily HIGH used\n")

    print("=" * 128)
    print("MARGIN BUFFER SWEEP — liquidation frequency, and the capital cost of avoiding it")
    print("=" * 128)
    print(f"  {'buffer':>8}{'liq px':>9}{'liqs':>7}{'% pos':>8}{'% periods':>11}   "
          f"{'net t':>7}{'ann/notional':>14}{'ann/capital':>13}")
    rows = []
    for buf in (0.20, 0.33, 0.50, 1.00, 2.00):
        recs, liqs, pos = simulate(fund, closes, highs, buf)
        s_liq = stat(recs, "liq_bps")
        if not s_liq:
            continue
        periods_with = sum(1 for r in recs if r["n_liq"] > 0)
        cap_mult = 1.0 + buf
        rows.append((buf, recs, s_liq, liqs, pos, periods_with, cap_mult))
        print(f"  {buf:>7.0%}{1+buf-MAINT_MARGIN:>8.2f}x{liqs:>7}{liqs/max(1,pos)*100:>7.1f}%"
              f"{periods_with/len(recs)*100:>10.1f}%   {s_liq['t']:>7.2f}"
              f"{s_liq['ann']:>13.1f}%{s_liq['ann']/cap_mult:>12.1f}%", flush=True)

    if not rows:
        print("  no rows produced")
        return

    print("\n" + "=" * 128)
    print("SIDE BY SIDE — same periods, with and without liquidation")
    print("(ann/notional = return on the spot leg; ann/capital = return on spot + margin)")
    print("=" * 128)
    for buf, recs, s_liq, liqs, pos, pw, cap_mult in rows:
        s_clean = stat(recs, "clean_bps")
        print(f"\n  buffer {buf:.0%}  (capital = {cap_mult:.1f}x notional per coin)")
        print(line("    no liquidation modelled", s_clean, cap_mult))
        print(line("    liq + CLOSE SPOT (managed)", s_liq, cap_mult))
        print(line("    liq + ride unhedged (BAD)", stat(recs, "unmanaged_bps"), cap_mult))

    print("\n" + "=" * 128)
    print("VERDICT")
    print("=" * 128)
    # best by return on TOTAL capital, subject to still being significant
    viable = [(b, s, cm) for b, _, s, _, _, _, cm in rows if s["t"] > 2 and s["median"] > 0]
    if not viable:
        print("  NO buffer keeps the strategy significant once liquidation is modelled.")
        print("  -> E1 is NOT deployable. specs/E1_funding_carry.md must be updated to say so.")
        return
    best = max(viable, key=lambda x: x[1]["ann"] / x[2])
    buf, s, cm = best
    base_t, base_ann = 6.00, 11.4
    print(f"  RECOMMENDED BUFFER: {buf:.0%}  (capital {cm:.1f}x notional)")
    print(f"    net t   {s['t']:.2f}   (unmodelled baseline was {base_t:.2f})")
    print(f"    ann on notional {s['ann']:+.1f}%   (baseline {base_ann:+.1f}%)")
    print(f"    ann on TOTAL CAPITAL {s['ann']/cm:+.1f}%   <- the number that matters for sizing")
    print(f"    median {s['median']:+.1f} bps   MDD {s['mdd']:.1f}%   worst period {s['worst']:.0f} bps")
    print(f"\n  All buffers that stay significant (t>2, positive median): "
          f"{', '.join(f'{b:.0%}' for b, _, _ in viable)}")
    print("\n  CAVEATS STILL NOT MODELLED: partial liquidation, auto-deleveraging, cross-margin")
    print("  netting (would help), true intraday path (could hurt), exchange outage, funding")
    print("  schedule changes, and counterparty failure.")


if __name__ == "__main__":
    main()
