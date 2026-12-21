"""
Proper verification of the delivery-percentage signal (2026-08-25).

WHY A SEPARATE MODULE
    backtest/delivery_alpha.py found deliv_pct with a rank-IC t of 3.60 — the strongest IC
    measured anywhere in this project (12-1 momentum was 2.42). But its random null came out at
    median t = -2.61 instead of 0, so the backtest comparison was invalid.

    This is the SAME turnover-contamination bug already diagnosed for momentum: a random
    portfolio reshuffles ~90% of holdings monthly and pays cost on all of it, while the
    equal-weight benchmark pays nothing. The null is penalised for churn, not for lack of skill.

    Delivery % is a PERSISTENT stock characteristic (a stock that attracts delivery buying keeps
    doing so), so it turns over far less than random. The contaminated comparison therefore
    UNDERSTATES it. Correct calibration matters more here than anywhere.

WHAT THIS RUNS
    1. Gross vs net, and the actual turnover, so the cost story is explicit
    2. NULL A  — plain random, GROSS (must centre at ~0; also proves the harness is sound)
    3. NULL B  — turnover-matched random, NET (AR(1) persistence tuned to match)
    4. Stress  — year by year, sub-period split, decile width, rebalance frequency, cost
    5. THE PRIZE — correlation with price momentum. Delivery data and price data are different
       sources; if the two signals are uncorrelated and both work, the composite is genuinely
       better than either. That is the one combination this project has not been able to test.

PASS BAR: beats BOTH properly-calibrated nulls, positive median, and holds up in stress.
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.delivery_history import fetch_range, derived
from backtest.delivery_alpha import (
    run_backtest, stat, fmt, eligible_mask, rank_ic, REBAL, COST_BPS,
)

N_DRAWS = 30


def persistent_random(shape, index, columns, mask, rho, seed):
    rng = np.random.default_rng(seed)
    out = np.empty(shape)
    prev = rng.standard_normal(shape[1])
    for i in range(shape[0]):
        prev = rho * prev + math.sqrt(max(1e-9, 1 - rho ** 2)) * rng.standard_normal(shape[1])
        out[i] = prev
    return pd.DataFrame(out, index=index, columns=columns).where(mask)


def main():
    panels = fetch_range(years=3)
    d = derived(panels)
    closes = panels["CLOSE_PRICE"]
    elig = eligible_mask(panels)
    mask = elig & closes.notna()

    # the signal: 21-day average delivery percentage
    sig = d["deliv_pct"].rolling(21).mean().where(mask)

    real = run_backtest(panels, sig, elig)
    rn, rg = stat(real), stat(real, net=False)
    print("SIGNAL: 21-day mean delivery %, long top decile, monthly rebalance")
    print(f"panel {closes.shape[1]} symbols x {closes.shape[0]} days "
          f"({closes.index[0].date()} -> {closes.index[-1].date()})\n")
    print(fmt("  net", rn))
    print(fmt("  gross", rg))
    print(f"  turnover: {rn['turnover']*100:.0f}%/month "
          f"(low turnover is exactly why the naive null was misleading)")

    # ── NULL A: gross, plain random ────────────────────────────────────────
    print("\n" + "=" * 104)
    print("NULL A — plain random, GROSS (costs off both sides). Must centre at ~0.")
    print("=" * 104)
    gts, gturn = [], []
    for i in range(N_DRAWS):
        rnd = pd.DataFrame(np.random.default_rng(700 + i).standard_normal(closes.shape),
                           index=closes.index, columns=closes.columns).where(mask)
        st = stat(run_backtest(panels, rnd, elig), net=False)
        if st:
            gts.append(st["t"]); gturn.append(st["turnover"])
    if gts:
        g = sorted(gts)
        print(f"  random GROSS t: min {g[0]:+.2f}  median {statistics.median(g):+.2f}  "
              f"max {g[-1]:+.2f}   turnover {statistics.mean(gturn)*100:.0f}%")
        print(f"  null centred? {'YES — harness sound' if abs(statistics.median(g)) < 1.0 else 'NO'}")
        beat = sum(1 for t in gts if t >= rg["t"])
        print(f"  REAL gross t = {rg['t']:+.2f} -> beaten by {beat}/{len(gts)} "
              f"-> p ~ {(beat+1)/(len(gts)+1):.3f}")

    # ── NULL B: turnover-matched, net ──────────────────────────────────────
    print("\n" + "=" * 104)
    print("NULL B — TURNOVER-MATCHED random, NET")
    print("=" * 104)
    target = rn["turnover"]
    best_rho, gap = None, 9e9
    for rho in (0.95, 0.98, 0.99, 0.995, 0.999, 0.9995):
        rnd = persistent_random(closes.shape, closes.index, closes.columns, mask, rho, 3)
        st = stat(run_backtest(panels, rnd, elig))
        if st:
            print(f"  rho={rho:<7} -> turnover {st['turnover']*100:5.1f}% (target {target*100:.0f}%)")
            if abs(st["turnover"] - target) < gap:
                best_rho, gap = rho, abs(st["turnover"] - target)
    print(f"\n  using rho={best_rho}")
    nts = []
    for i in range(N_DRAWS):
        rnd = persistent_random(closes.shape, closes.index, closes.columns, mask, best_rho, 900 + i)
        st = stat(run_backtest(panels, rnd, elig))
        if st:
            nts.append(st["t"])
    if nts:
        n = sorted(nts)
        print(f"  matched-null NET t: min {n[0]:+.2f}  median {statistics.median(n):+.2f}  "
              f"max {n[-1]:+.2f}")
        beat = sum(1 for t in nts if t >= rn["t"])
        print(f"  REAL net t = {rn['t']:+.2f} -> beaten by {beat}/{len(nts)} "
              f"-> p ~ {(beat+1)/(len(nts)+1):.3f}")

    # ── stress ─────────────────────────────────────────────────────────────
    print("\n" + "=" * 104)
    print("STRESS")
    print("=" * 104)
    mid = len(real) // 2
    print(fmt("  first half", stat(real[:mid])))
    print(fmt("  second half", stat(real[mid:])))
    print("  by year:")
    for yr in sorted({r["year"] for r in real}):
        print(fmt(f"    {yr}", stat([r for r in real if r["year"] == yr])))
    print("  decile width:")
    for dec in (0.05, 0.10, 0.20, 0.30):
        print(fmt(f"    top {dec:.0%}", stat(run_backtest(panels, sig, elig, decile=dec))))
    print("  rebalance:")
    for rb in (21, 42, 63):
        print(fmt(f"    {rb}d", stat(run_backtest(panels, sig, elig, rebal=rb),
                                     ppy=252 / rb)))
    print("  cost sensitivity:")
    for c in (52, 100, 150, 200):
        print(fmt(f"    {c} bps", stat(run_backtest(panels, sig, elig, cost_bps=c))))

    # ── THE PRIZE: correlation with price momentum ─────────────────────────
    print("\n" + "=" * 104)
    print("COMBINATION WITH PRICE MOMENTUM (different data sources — the real prize)")
    print("=" * 104)
    mom = (closes.shift(21) / closes.shift(252) - 1.0).where(mask)
    a = sig.iloc[-400:].stack()
    b = mom.iloc[-400:].stack()
    ca, cb = a.align(b, join="inner")
    corr = ca.corr(cb)
    print(f"  corr(delivery %, 12-1 momentum) = {corr:+.3f}")
    print(f"  {'LOW correlation -> combining should genuinely help' if abs(corr) < 0.3 else 'correlated -> limited benefit'}")

    def z(df):
        mu, sd = df.mean(axis=1), df.std(axis=1).replace(0, np.nan)
        return df.sub(mu, axis=0).div(sd, axis=0)

    print()
    print(fmt("  momentum alone", stat(run_backtest(panels, mom, elig))))
    print(fmt("  delivery alone", rn))
    for w in (0.3, 0.5, 0.7):
        comp = z(mom) * (1 - w) + z(sig) * w
        print(fmt(f"  {int((1-w)*100)}mom/{int(w*100)}deliv", stat(run_backtest(panels, comp, elig))))


if __name__ == "__main__":
    main()
