"""
Deep verification of the one surviving candidate: 12-1 MOMENTUM, SECTOR-NEUTRAL (2026-08-25).

WHY THIS FACTOR
    backtest/factor_engine.py on the NIFTY 500 (457 symbols x 2,473 days) found:
        mom_12_1 long-only, top decile   mean 78.7 bps/mo  MEDIAN +50.8  t=2.18  Sharpe 0.74
        mom_12_1 SECTOR-NEUTRAL long-only mean 80.2        MEDIAN +71.2  t=2.49  Sharpe 0.84
        mom_12_1 SECTOR-NEUTRAL long-short mean 105.2      MEDIAN +157.3 t=2.00
    Median positive AND t>2, and the SECTOR-NEUTRAL version is STRONGER than the raw one,
    which means it is genuine stock selection rather than a disguised sector bet.
    Prior plausibility is high: 12-1 momentum (Jegadeesh & Titman 1993) is the most replicated
    cross-sectional anomaly in finance, documented across dozens of markets and decades.

THE OPEN QUESTION THIS MODULE MUST ANSWER
    In the first sensitivity sweep, the momentum edge WEAKENED as the liquidity floor rose
    (ADV>=Rs100 Cr -> t=0.17; ADV>=Rs200 Cr -> negative). That is the exact pattern that killed
    gap_fade, which turned out to be an illiquidity premium and therefore untradeable.
    If momentum only works below the liquidity floor, it dies the same way. This module tests
    that directly and at every reasonable rebalance frequency, because the earlier sweep
    confounded the two (it used a 21-day rebalance where cost drag is heaviest).

TESTS
    1. Liquidity floor x rebalance frequency  — the decisive 2-D grid
    2. Sub-period split (first half vs second half) — a crude out-of-sample check
    3. Year-by-year and jackknife
    4. Cost-assumption sensitivity — how wrong can the cost model be before the edge dies
    5. CONSTRAINTS — what capital this actually requires

PASS BAR: median > 0 AND t > 2, net of cost, AND it must survive a real liquidity floor.
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

from data.nse_universe import get_nifty500, load_panel
from backtest.factor_engine import (
    f_mom, sector_neutralize, backtest, summarize, fmt,
)


def deep_summary(recs, key="long_only_bps", cost_key="cost_lo_bps", ppy=12):
    return summarize(recs, key, cost_key, net=True, periods_per_year=ppy)


def main():
    syms, industry = get_nifty500()
    opens, closes, vols = load_panel(syms, years=10)
    print(f"panel: {closes.shape[1]} symbols x {closes.shape[0]} days "
          f"({closes.index[0].date()} -> {closes.index[-1].date()})")
    raw = f_mom(closes, 252, 21)
    score = sector_neutralize(raw, industry)
    print("factor: 12-1 momentum, sector-neutralised within NSE industry\n")

    # ── TEST 1: the decisive grid ──────────────────────────────────────────
    print("=" * 124)
    print("TEST 1 — LIQUIDITY FLOOR x REBALANCE FREQUENCY (long-only top decile, net of cost)")
    print("Does the edge survive in names you can actually trade? This killed gap_fade.")
    print("=" * 124)
    grid = {}
    for rb in (21, 63, 126):
        print(f"\nrebalance every {rb} trading days (~{rb/21:.0f} month{'s' if rb > 21 else ''})")
        for floor in (0, 25, 50, 100, 200, 400):
            recs = backtest(opens, closes, vols, score, rebal_days=rb, adv_floor=floor)
            s = deep_summary(recs, ppy=252 / rb)
            grid[(rb, floor)] = (recs, s)
            print(fmt(f"  ADV>=Rs{floor}Cr", s), flush=True)

    # pick the best cell that has a real liquidity floor (>=100 Cr) and passes
    passing = {k: v for k, v in grid.items()
               if k[1] >= 100 and v[1] and v[1]["median"] > 0 and v[1]["t"] > 2}
    print("\n  cells with ADV>=Rs100Cr that pass (median>0 and t>2):",
          (", ".join(f"{rb}d/Rs{fl}Cr" for rb, fl in passing) if passing else "NONE"))

    # ── choose a headline config for the remaining tests ───────────────────
    if passing:
        key = max(passing, key=lambda k: passing[k][1]["t"])
    else:
        cands = {k: v for k, v in grid.items() if v[1]}
        key = max(cands, key=lambda k: cands[k][1]["t"])
    rb, floor = key
    recs, s = grid[key]
    ppy = 252 / rb
    print(f"\nHEADLINE CONFIG: rebalance {rb}d, ADV floor Rs{floor} Cr")
    print(fmt("  headline", s))

    # ── TEST 2: sub-period split ───────────────────────────────────────────
    print("\n" + "=" * 124)
    print("TEST 2 — SUB-PERIOD SPLIT (crude out-of-sample: does the 2nd half confirm the 1st?)")
    print("=" * 124)
    mid = len(recs) // 2
    print(fmt("  first half", deep_summary(recs[:mid], ppy=ppy)))
    print(fmt("  second half", deep_summary(recs[mid:], ppy=ppy)))

    # ── TEST 3: year-by-year and jackknife ────────────────────────────────
    print("\n" + "=" * 124)
    print("TEST 3 — YEAR BY YEAR, then JACKKNIFE (drop one year at a time)")
    print("=" * 124)
    years = sorted({r["year"] for r in recs})
    print("  per year:")
    for yr in years:
        print(fmt(f"    {yr}", deep_summary([r for r in recs if r["year"] == yr], ppy=ppy)))
    print("  jackknife:")
    for yr in years:
        print(fmt(f"    ex-{yr}", deep_summary([r for r in recs if r["year"] != yr], ppy=ppy)))

    # ── TEST 4: cost-assumption sensitivity ───────────────────────────────
    print("\n" + "=" * 124)
    print("TEST 4 — COST SENSITIVITY. How wrong can the cost model be before the edge dies?")
    print("=" * 124)
    for cost in (52, 75, 100, 150, 200, 300):
        r2 = backtest(opens, closes, vols, score, rebal_days=rb, adv_floor=floor, cost_bps=cost)
        print(fmt(f"  cost {cost} bps", deep_summary(r2, ppy=ppy)))

    # ── TEST 5: decile width ──────────────────────────────────────────────
    print("\n" + "=" * 124)
    print("TEST 5 — DECILE WIDTH (a real factor degrades smoothly as the cut widens)")
    print("=" * 124)
    for d in (0.05, 0.10, 0.20, 0.30, 0.50):
        r2 = backtest(opens, closes, vols, score, decile=d, rebal_days=rb, adv_floor=floor)
        print(fmt(f"  top {d:.0%}", deep_summary(r2, ppy=ppy)))

    # ── CONSTRAINTS ───────────────────────────────────────────────────────
    print("\n" + "=" * 124)
    print("CONSTRAINTS — what does this edge actually REQUIRE?")
    print("=" * 124)
    if s:
        k = int(statistics.median([r["k"] for r in recs]))
        elig = int(statistics.median([r["n_elig"] for r in recs]))
        turn = s["turnover"]
        rebals_yr = 252 / rb
        trades_yr = k * turn * rebals_yr * 2       # in and out
        print(f"    factor              : 12-1 momentum, sector-neutral, top decile")
        print(f"    rebalance           : every {rb} trading days (~{rb/21:.0f} month(s)) "
              f"-> {rebals_yr:.1f} rebalances/yr")
        print(f"    portfolio size      : {k} names (decile of ~{elig} eligible at ADV>=Rs{floor}Cr)")
        print(f"    turnover            : {turn*100:.0f}%/rebalance -> ~{trades_yr:.0f} order legs/yr")
        print(f"    annual excess       : {s['ann_bps']/100:+.2f}% vs the eligible universe, net of cost")
        print(f"    Sharpe (excess)     : {s['sharpe']:.2f}")
        print(f"    worst drawdown      : {s['mdd']/100:.2f}% cumulative excess (in-sample)")
        print()
        for cap in (50_000, 200_000, 500_000, 1_000_000, 2_500_000):
            per = cap / k
            brok_pct = 40 / per * 100 if per else 999
            ok = "OK" if per >= 10_000 else ("marginal" if per >= 5_000 else "TOO SMALL")
            print(f"    at Rs{cap:>9,}: Rs{per:>8,.0f}/name  flat brokerage = {brok_pct:5.2f}% "
                  f"of position  -> {ok}")
        print()
        print(f"    MINIMUM VIABLE CAPITAL: ~Rs{k*10_000:,} "
              f"(Rs10,000/name keeps flat brokerage under 0.4%)")

    print("\nSURVIVORSHIP CAVEAT: today's Nifty 500; delisted/removed names absent. Excess-vs-")
    print("universe is far more robust to this than absolute return, since both legs share it.")


if __name__ == "__main__":
    main()
