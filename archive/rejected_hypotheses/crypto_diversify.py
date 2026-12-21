"""
Testing the day's central lesson on crypto: is the edge in DIVERSIFICATION, not signal? (2026-08-25)

THE LESSON THIS TESTS
    Across ~50 hypotheses today, one pattern dominated: positive mean, NEGATIVE median. Returns
    are violently right-skewed, so any strategy holding a few names inherits that skew and becomes
    a lottery ticket regardless of how good the signal is.

    The ONE survivor — NSE 12-1 momentum — has an IC of just 0.03. It did not win on signal
    strength. It won because 20 names held monthly converted skew into a stable positive median.

    But in crypto I did the OPPOSITE: took the top decile of only 99 coins (~10 names), in the
    most skewed market measured. I tested the concentrated version of a thing that only works
    diversified. Every crypto factor duly came back with a negative median.

THE FIX, AND THE TEST
    Universe widened 99 -> 296 coins (volume floor $2M -> $300k), so a decile is ~30 names, and
    wider cuts are possible. If the diversification thesis is right, the MEDIAN should turn
    positive as the cut widens, even though the MEAN falls (wider cut = more diluted signal).

    That is the specific, falsifiable prediction:
        narrow cut -> high mean, negative median (lottery)
        wide cut   -> lower mean, POSITIVE median (process)
    If the median stays negative at every width, the thesis is wrong and crypto is simply
    untradeable this way.
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.crypto_universe import load_panel
from backtest.crypto_factors import (
    f_mom, f_ctrend, f_volmom, backtest, stat, fmt,
)


def main():
    panels = load_panel()
    closes = panels["close"]
    print(f"WIDENED crypto panel: {closes.shape[1]} coins x {closes.shape[0]} days "
          f"({closes.index[0].date()} -> {closes.index[-1].date()})\n")

    factors = {
        "mom_30": f_mom(closes, 30),
        "mom_14": f_mom(closes, 14),
        "ctrend": f_ctrend(closes),
        "volmom_30": f_volmom(closes, 30),
    }

    print("=" * 118)
    print("THE DIVERSIFICATION TEST — does the MEDIAN turn positive as the cut widens?")
    print("Prediction: mean falls, median rises. If median stays negative everywhere, thesis dead.")
    print("=" * 118)
    best = None
    for name, sc in factors.items():
        print(f"\n{name}")
        for dec in (0.05, 0.10, 0.20, 0.30, 0.50):
            recs = backtest(panels, sc, decile=dec, min_names=5)
            st = stat(recs)
            if not st:
                print(f"  top {dec:.0%}: too few periods")
                continue
            k = int(statistics.median([r["k"] for r in recs]))
            print(f"  top {dec:>4.0%} ({k:>3} coins)  mean {st['mean']:>7.1f}  "
                  f"MED {st['median']:>7.1f}  t={st['t']:>5.2f}  hit {st['hit']:>5.1f}%  "
                  f"ann {st['ann']:>+7.1f}%  Sh {st['sharpe']:>5.2f}  MDD {st['mdd']:>7.1f}%"
                  f"{'   <- EDGE' if st['t'] > 2 and st['median'] > 0 else ''}", flush=True)
            if st["t"] > 2 and st["median"] > 0 and (best is None or st["t"] > best[2]["t"]):
                best = (name, dec, st, recs)

    print("\n" + "=" * 118)
    print("RANDOM NULL at the wide cut (gross) — must centre near zero")
    print("=" * 118)
    ts = []
    for i in range(20):
        rnd = pd.DataFrame(np.random.default_rng(6000 + i).standard_normal(closes.shape),
                           index=closes.index, columns=closes.columns).where(closes.notna())
        st = stat(backtest(panels, rnd, decile=0.30, min_names=5), net=False)
        if st:
            ts.append(st["t"])
    if ts:
        print(f"  random GROSS t: min {min(ts):+.2f}  median {statistics.median(ts):+.2f}  "
              f"max {max(ts):+.2f}")
        print(f"  centred? {'YES — sound' if abs(statistics.median(ts)) < 1.0 else 'NO'}")

    print("\n" + "=" * 118)
    print("VERDICT")
    print("=" * 118)
    if not best:
        print("  No (factor, width) combination clears t>2 with a positive median.")
        print("  -> The diversification thesis does NOT rescue crypto. Skew there is too extreme")
        print("     even at wide cuts, OR the underlying signals are simply too weak.")
        return
    name, dec, st, recs = best
    print(f"  BEST: {name} at top {dec:.0%}  t={st['t']:.2f}  median {st['median']:+.1f}  "
          f"ann {st['ann']:+.1f}%  Sharpe {st['sharpe']:.2f}  MDD {st['mdd']:.1f}%")
    if ts:
        beat = sum(1 for t in ts if t >= st["t"])
        print(f"  beaten by {beat}/{len(ts)} random draws -> p ~ {(beat+1)/(len(ts)+1):.3f}")

    print("\n  STRESS on the winner:")
    mid = len(recs) // 2
    print(fmt("    first half", stat(recs[:mid])))
    print(fmt("    second half", stat(recs[mid:])))
    print("    by year:")
    for yr in sorted({r["year"] for r in recs}):
        print(fmt(f"      {yr}", stat([r for r in recs if r["year"] == yr])))
    print("    jackknife:")
    for yr in sorted({r["year"] for r in recs}):
        print(fmt(f"      ex-{yr}", stat([r for r in recs if r["year"] != yr])))
    print("    cost sensitivity:")
    for c in (25, 50, 75, 100):
        print(fmt(f"      {c} bps",
                  stat(backtest(panels, factors[name], decile=dec, min_names=5, cost_bps=c))))


if __name__ == "__main__":
    main()
