"""
Is the momentum edge DECAYING, or is the weak second half just noise? (2026-08-25)

THE QUESTION
    At ADV >= Rs50 Cr the sample splits badly:  first half t=2.71, second half t=0.99.
    At ADV >= Rs0 Cr both halves passed:        first half t=3.08, second half t=2.45.
    That is the single biggest risk to the one verified edge this project has. If momentum is
    genuinely decaying in liquid Indian names, the backtest is describing a world that no longer
    exists and the strategy should not be funded. If it is noise at n=53, it is fundable.

HOW TO TELL THEM APART
    1. ROLLING t-STAT — a decaying edge trends down monotonically; noise wanders around a
       positive mean. Plot 36-month rolling mean and t.
    2. SPLIT BY LIQUIDITY *AND* HALF — if only the liquid+recent cell is weak, that points to
       crowding in large caps (a real, documented mechanism) rather than the factor dying.
    3. REBALANCE FREQUENCY IN THE SECOND HALF — the 21d rebalance pays the most cost. If a 63d
       rebalance restores the second half, the problem is cost drag, not signal decay.
    4. GROSS vs NET in the second half — if GROSS holds up and only NET is weak, the signal is
       intact and the issue is purely cost.

    Test 4 is the crux: signal decay and cost drag look identical in net returns and completely
    different in gross ones.
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

from data.nse_universe import get_nifty500, load_panel
from backtest.factor_engine import f_mom, sector_neutralize, backtest, summarize, fmt


def s(recs, net=True, ppy=12):
    return summarize(recs, "long_only_bps", "cost_lo_bps", net=net, periods_per_year=ppy)


def main():
    syms, industry = get_nifty500()
    opens, closes, vols = load_panel(syms, years=10)
    score = sector_neutralize(f_mom(closes, 252, 21), industry)
    print("12-1 momentum, sector-neutral, top decile\n")

    # ── TEST 4 first — it is the crux ──────────────────────────────────────
    print("=" * 118)
    print("TEST 4 (THE CRUX) — GROSS vs NET by half. Signal decay and cost drag look identical")
    print("in net returns and completely different in gross.")
    print("=" * 118)
    for floor in (0, 50, 100):
        recs = backtest(opens, closes, vols, score, rebal_days=21, adv_floor=floor)
        mid = len(recs) // 2
        print(f"\n  ADV >= Rs{floor} Cr   (n={len(recs)})")
        print(fmt("    H1 gross", s(recs[:mid], net=False)))
        print(fmt("    H1 net", s(recs[:mid])))
        print(fmt("    H2 gross", s(recs[mid:], net=False)))
        print(fmt("    H2 net", s(recs[mid:])))

    # ── TEST 3 — does a slower rebalance restore H2? ───────────────────────
    print("\n" + "=" * 118)
    print("TEST 3 — REBALANCE FREQUENCY IN THE SECOND HALF (ADV>=Rs50Cr)")
    print("If a slower rebalance restores H2, the problem was cost drag, not signal decay.")
    print("=" * 118)
    for rb in (21, 42, 63, 126):
        recs = backtest(opens, closes, vols, score, rebal_days=rb, adv_floor=50)
        if len(recs) < 16:
            print(f"  rebal {rb}d: too few periods ({len(recs)})")
            continue
        mid = len(recs) // 2
        ppy = 252 / rb
        print(f"\n  rebalance {rb}d (n={len(recs)}, turnover "
              f"{s(recs, ppy=ppy)['turnover']*100:.0f}%)")
        print(fmt("    H1 net", s(recs[:mid], ppy=ppy)))
        print(fmt("    H2 net", s(recs[mid:], ppy=ppy)))
        print(fmt("    H2 gross", s(recs[mid:], net=False, ppy=ppy)))

    # ── TEST 1 — rolling window ────────────────────────────────────────────
    print("\n" + "=" * 118)
    print("TEST 1 — ROLLING 36-MONTH WINDOW (ADV>=Rs50Cr, 21d rebal, net)")
    print("Monotonic downtrend = decay. Wandering around a positive mean = noise.")
    print("=" * 118)
    recs = backtest(opens, closes, vols, score, rebal_days=21, adv_floor=50)
    vals = [(r["date"], r["long_only_bps"] - r["cost_lo_bps"]) for r in recs]
    gross_vals = [(r["date"], r["long_only_bps"]) for r in recs]
    W = 36
    print(f"  {'window ending':<16}{'net mean':>10}{'net t':>8}{'gross mean':>12}{'gross t':>9}")
    for i in range(W, len(vals) + 1, 6):
        w = [v for _, v in vals[i - W:i]]
        gw = [v for _, v in gross_vals[i - W:i]]
        m, sd = statistics.mean(w), statistics.pstdev(w) or 1e-9
        gm, gsd = statistics.mean(gw), statistics.pstdev(gw) or 1e-9
        print(f"  {str(vals[i-1][0].date()):<16}{m:>10.1f}{m/(sd/math.sqrt(W)):>8.2f}"
              f"{gm:>12.1f}{gm/(gsd/math.sqrt(W)):>9.2f}")

    # ── TEST 2 — liquidity x half grid ─────────────────────────────────────
    print("\n" + "=" * 118)
    print("TEST 2 — LIQUIDITY x HALF (net). Is weakness confined to liquid+recent (crowding)?")
    print("=" * 118)
    print(f"  {'floor':<12}{'H1 t':>8}{'H2 t':>8}{'H1 ann%':>10}{'H2 ann%':>10}")
    for floor in (0, 25, 50, 100, 200):
        recs = backtest(opens, closes, vols, score, rebal_days=21, adv_floor=floor)
        if len(recs) < 24:
            continue
        mid = len(recs) // 2
        a, b = s(recs[:mid]), s(recs[mid:])
        if not a or not b:
            continue
        print(f"  ADV>=Rs{floor:<5}{a['t']:>8.2f}{b['t']:>8.2f}"
              f"{a['ann_bps']/100:>10.2f}{b['ann_bps']/100:>10.2f}")

    print("\nREAD: if H2 GROSS holds up wherever H2 NET is weak, the signal is intact and the")
    print("issue is cost drag -> fixable with a slower rebalance. If H2 GROSS is also weak,")
    print("the factor is genuinely decaying in that universe and should not be funded there.")


if __name__ == "__main__":
    main()
