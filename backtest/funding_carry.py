"""
DELTA-NEUTRAL FUNDING CARRY — the most promising lead of the session (2026-08-25).

WHAT IT IS
    A perpetual future has no expiry, so it is tethered to spot by a funding payment every
    8 hours. When the perp trades above spot (crowded longs), LONGS PAY SHORTS.

        long spot + short perp, equal size  ->  delta-neutral, collects funding

    Measured across 274 coins over 9 years:
        median daily funding  +2.78 bps  ->  ANNUALISED MEDIAN +10.2%
        funding is POSITIVE   77.1% of the time
        going WITH crowded longs loses significantly (t = -3.27), confirming the mechanism

WHY THIS IS DIFFERENT FROM EVERYTHING ELSE TESTED TODAY
    ~50 hypotheses today were PRICE FORECASTS, and all inherited the same pathology: positive
    mean, negative median, a few names carrying everything. Funding is not a forecast. It is a
    cash flow paid by crowded positioning. Its return does not depend on predicting direction.

THE CATCH, AND WHAT THIS MODULE ACTUALLY TESTS
    Median funding is +10.2%/yr but the MEAN is -0.7%/yr. That gap is the whole story: steady
    small income punctuated by severe negative episodes — picking up pennies in front of a
    steamroller. The question is therefore NOT "is the median positive" (it is) but:

        does DIVERSIFICATION across many coins tame the tail enough to make it tradeable?

    That is exactly the lesson proven twice today: wide baskets convert skew into a stable
    median. Here it is applied to the tail rather than the body.

WHAT IS MODELLED
    Each rebalance, take the N coins with the highest trailing funding, hold long-spot/short-perp
    for the period, and collect realised funding. Charge BOTH legs on entry and exit.
    Delta-neutral, so spot direction cancels — the P&L is funding minus costs minus basis drift.

WHAT IS **NOT** MODELLED (read before believing any number here)
    - LIQUIDATION RISK on the short perp leg. This is the real steamroller: a violent rally can
      liquidate the short before the spot leg can be realised. Unmodelled here.
    - Basis drift between entry and exit (perp and spot need not converge on your schedule).
    - Borrow/margin costs and exchange haircuts.
    - Exchange/counterparty risk, which in crypto is not theoretical.
    Treat the output as an UPPER BOUND on the carry, not an expected return.
"""
import sys, os, math, statistics, pickle

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.crypto_universe import load_panel, CACHE
from backtest.funding_alpha import load_funding_panel

LEG_COST_BPS = 12.0     # per leg round trip (taker both sides); two legs => ~24 bps per rebalance
REBAL = 7


def carry_backtest(fund, closes, n_names=20, rebal=REBAL, lookback=7,
                   leg_cost_bps=LEG_COST_BPS, start=200):
    """
    Long-spot/short-perp on the top-`n_names` trailing-funding coins.
    Return per period = realised funding collected - entry/exit cost on both legs.
    """
    dates = fund.index
    recs, prev = [], set()
    for i in range(start, len(dates) - rebal - 1, rebal):
        trail = fund.iloc[i - lookback:i].mean().dropna()
        live = fund.iloc[i]
        elig = [c for c in trail.index
                if c in closes.columns and closes.iloc[i].get(c) == closes.iloc[i].get(c)]
        if len(elig) < n_names * 2:
            continue
        picks = list(trail[elig].sort_values(ascending=False).head(n_names).index)
        realised = fund.iloc[i + 1:i + 1 + rebal][picks]
        if realised.empty:
            continue
        # funding accrues daily to a short perp; sum over the holding period
        per_coin = realised.sum(axis=0, skipna=True)
        gross_bps = float(per_coin.mean()) * 10_000
        turn = len(set(picks) - prev) / max(1, len(picks))
        prev = set(picks)
        cost = turn * leg_cost_bps * 2          # two legs (spot + perp)
        recs.append({"date": dates[i], "year": dates[i].year,
                     "gross_bps": gross_bps, "net_bps": gross_bps - cost,
                     "cost_bps": cost, "turnover": turn, "k": n_names})
    return recs


def stat(recs, key="net_bps", ppy=52):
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
            "ann": m * ppy / 100, "sharpe": (m / sd) * math.sqrt(ppy), "mdd": mdd / 100,
            "worst": min(v), "p05": sorted(v)[max(0, int(0.05 * n))]}


def fmt(label, s):
    if not s:
        return f"  {label:<22} too few periods"
    v = "EDGE" if (s["t"] > 2 and s["median"] > 0) else ("skew" if s["mean"] > 0 else "no edge")
    return (f"  {label:<22} n={s['n']:>3}  mean {s['mean']:>7.1f}  MED {s['median']:>7.1f}  "
            f"t={s['t']:>5.2f}  hit {s['hit']:>5.1f}%  ann {s['ann']:>+7.1f}%  "
            f"Sh {s['sharpe']:>5.2f}  MDD {s['mdd']:>7.1f}%  worst {s['worst']:>8.0f}  {v}")


def main():
    panels = load_panel()
    closes = panels["close"]
    fund = load_funding_panel(list(closes.columns))
    common = [c for c in fund.columns if c in closes.columns]
    fund = fund[common].reindex(closes.index).ffill(limit=3)
    print(f"{len(common)} coins with spot + funding, {closes.shape[0]} days\n")

    print("=" * 122)
    print("DIVERSIFICATION SWEEP — does a wider basket tame the tail? (the day's proven lesson)")
    print("=" * 122)
    best = None
    for n in (5, 10, 20, 40, 80):
        recs = carry_backtest(fund, closes, n_names=n)
        s = stat(recs)
        if not s:
            print(f"  N={n}: too few periods")
            continue
        print(fmt(f"N={n} coins", s), flush=True)
        if s["t"] > 2 and s["median"] > 0 and (best is None or s["t"] > best[1]["t"]):
            best = (n, s, recs)

    print("\n" + "=" * 122)
    print("GROSS vs NET at the best size, and cost sensitivity")
    print("=" * 122)
    n_use = best[0] if best else 20
    recs = carry_backtest(fund, closes, n_names=n_use)
    print(fmt("gross (no cost)", stat(recs, key="gross_bps")))
    for c in (12, 20, 30, 50):
        print(fmt(f"leg cost {c} bps", stat(carry_backtest(fund, closes, n_names=n_use,
                                                           leg_cost_bps=c))))

    print("\n" + "=" * 122)
    print("REBALANCE FREQUENCY (less trading = less cost, but staler funding ranking)")
    print("=" * 122)
    for rb in (3, 7, 14, 30):
        print(fmt(f"{rb}d rebalance", stat(carry_backtest(fund, closes, n_names=n_use, rebal=rb),
                                           ppy=365 / rb)))

    print("\n" + "=" * 122)
    print("STRESS — the tail is the whole question here")
    print("=" * 122)
    s = stat(recs)
    if s:
        mid = len(recs) // 2
        print(fmt("  first half", stat(recs[:mid])))
        print(fmt("  second half", stat(recs[mid:])))
        print("  by year:")
        for yr in sorted({r["year"] for r in recs}):
            print(fmt(f"    {yr}", stat([r for r in recs if r["year"] == yr])))
        print(f"\n  worst single period : {s['worst']:.0f} bps")
        print(f"  5th percentile      : {s['p05']:.0f} bps")
        print(f"  hit rate            : {s['hit']:.1f}% of periods positive")
        print("  NOTE: liquidation risk on the short perp leg is NOT modelled. A violent rally")
        print("  can close the short before the spot leg is realised. Real tail is WORSE than this.")

    print("\n" + "=" * 122)
    print("VERDICT")
    print("=" * 122)
    if best:
        n, s, _ = best
        print(f"  CARRY VERIFIED at N={n}: t={s['t']:.2f}, median {s['median']:+.1f} bps, "
              f"ann {s['ann']:+.1f}%, Sharpe {s['sharpe']:.2f}, MDD {s['mdd']:.1f}%")
        print("  Caveat: liquidation/basis/counterparty risk unmodelled — this is an UPPER BOUND.")
    else:
        s = stat(recs)
        if s:
            print(f"  Not verified at t>2 with positive median. Best: N={n_use}, t={s['t']:.2f}, "
                  f"median {s['median']:+.1f}, ann {s['ann']:+.1f}%")


if __name__ == "__main__":
    main()
