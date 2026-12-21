"""
The t-stat grid for (capital x portfolio size) — the table that actually decides deployment.

WHY THIS EXISTS
    momentum_capital.py ranked configurations by ANNUAL RETURN and therefore chose N=3 at every
    capital level (+19-20%/yr). That is a trap. At N=3 the gross t is 1.74 and at N=5 the MEDIAN
    period return is NEGATIVE (-20.8 bps) despite a +123 bps mean. Concentration inflates the
    point estimate and destroys reliability, so ranking by return will always drag you toward a
    portfolio too small to be real.

    Statistical significance peaks at N=20-30 (gross t=3.10 / 3.14), not at N=3.

    This module prints the t-stat for every (capital, N) cell using the TRUE capital-aware cost
    model, and reports only cells that clear BOTH t>2 and a positive return.

COST MODEL (same as momentum_capital.py)
    cost_bps(N, C) = (47.20 / (C/N)) * 10000 + 32
    flat     : Rs20 x2 brokerage + 18% GST = Rs47.20 per position round trip
    variable : STT 20 + stamp 1.5 + exchange/SEBI 0.6 + slippage 10 ~= 32 bps
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data.nse_universe import get_nifty500, load_panel
from backtest.factor_engine import sector_neutralize, backtest, summarize
from backtest.momentum_improve import residual_momentum
from backtest.momentum_capital import cost_bps, net_stats, ADV_FLOOR, REBAL


def main():
    syms, industry = get_nifty500()
    opens, closes, vols = load_panel(syms, years=10)
    score = sector_neutralize(residual_momentum(closes), industry)
    print("factor: 12-1 RESIDUAL momentum, sector-neutral | ADV>=Rs25Cr | monthly rebalance")
    print("cost = flat Rs47.20/position round trip + 32 bps variable\n")

    sizes = (3, 5, 8, 10, 15, 20, 30, 45)
    caps = (50_000, 75_000, 100_000, 150_000, 200_000, 300_000, 500_000, 1_000_000)

    by_n = {}
    for n_names in sizes:
        recs = backtest(opens, closes, vols, score, decile=0.001,
                        rebal_days=REBAL, adv_floor=ADV_FLOOR, min_names=n_names)
        if not recs:
            continue
        k = int(statistics.median([r["k"] for r in recs]))
        by_n[k] = recs
    ns = sorted(by_n)

    print("=" * 108)
    print("GROSS edge by portfolio size (no cost) — where is the SIGNAL reliable?")
    print("=" * 108)
    for n in ns:
        g = summarize(by_n[n], net=False)
        if g:
            flag = "  <- reliable" if g["t"] > 2 and g["median"] > 0 else ""
            print(f"  N={n:<3} gross mean {g['mean']:>7.1f}  MED {g['median']:>7.1f}  "
                  f"t={g['t']:>5.2f}  Sh {g['sharpe']:>5.2f}  turnover {g['turnover']*100:>3.0f}%{flag}")

    print("\n" + "=" * 108)
    print("T-STAT after true capital-aware cost — THE DEPLOYMENT TABLE")
    print("=" * 108)
    print(f"  {'capital':>10} | " + "".join(f"N={n:<3}".rjust(8) for n in ns))
    viable = []
    for C in caps:
        row = []
        for n in ns:
            st = net_stats(by_n[n], n, C)
            if not st:
                row.append("     -- "); continue
            row.append(f"{st['t']:7.2f} ")
            if st["t"] > 2 and st["ann"] > 0:
                viable.append((C, n, st))
        print(f"  {C:>10,} | " + "".join(row))

    print("\n" + "=" * 108)
    print("NET ANNUAL EXCESS % (same grid, for reading alongside the t-stats)")
    print("=" * 108)
    print(f"  {'capital':>10} | " + "".join(f"N={n:<3}".rjust(8) for n in ns))
    for C in caps:
        row = []
        for n in ns:
            st = net_stats(by_n[n], n, C)
            row.append(f"{st['ann']:+7.2f} " if st else "     -- ")
        print(f"  {C:>10,} | " + "".join(row))

    print("\n" + "=" * 108)
    print("VIABLE CELLS — t>2 AND positive return, ranked by annual excess")
    print("=" * 108)
    if not viable:
        print("  NONE at any tested capital level.")
    else:
        for C, n, st in sorted(viable, key=lambda x: -x[2]["ann"])[:12]:
            print(f"  Rs{C:>9,}  N={n:<3} position Rs{C/n:>8,.0f}  cost {st['cost']:>5.0f} bps  "
                  f"ann {st['ann']:>+6.2f}%  t={st['t']:>5.2f}  MED {st['median']:>6.1f}  "
                  f"Sh {st['sharpe']:>5.2f}  MDD {st['mdd']:>6.2f}%")
        cheapest = min(viable, key=lambda x: x[0])
        C, n, st = cheapest
        months = max(0, math.ceil((C - 59_000) / 10_000))
        print(f"\n  LOWEST STATISTICALLY VIABLE CAPITAL: Rs{C:,} with N={n}")
        print(f"    ann {st['ann']:+.2f}%  t={st['t']:.2f}  median {st['median']:+.1f} bps  "
              f"Sharpe {st['sharpe']:.2f}  MDD {st['mdd']:.2f}%")
        print(f"    From Rs59,000 + Rs10,000/month: ~{months} months away.")

    print("\nREAD: pick the cell with the highest t that is positive, NOT the highest return.")
    print("A +19%/yr cell at t=1.5 is a coin flip with a big number attached.")


if __name__ == "__main__":
    main()
