"""
What is the SMALLEST capital that can run the momentum edge, and at what portfolio size?
(2026-08-25)

WHY THIS MATTERS
    The verified edge was reported as needing ~Rs2,00,000 (20 names x Rs10,000). At Rs59,000 plus
    Rs10,000/month that is ~14 months away. But 20 names is not a law of nature: a smaller, more
    concentrated portfolio has BIGGER positions, so the flat brokerage is a smaller percentage.
    The trade-off is more idiosyncratic variance and a lower Sharpe. There is an optimum, and it
    depends on capital.

A COST-MODEL CORRECTION
    Earlier work used a flat "52 bps round trip". That figure assumed a Rs50,000 POSITION. A
    Rs2,00,000 portfolio split 20 ways has Rs10,000 positions, where the flat Rs40 brokerage
    (+18% GST = Rs47.20) is 47 bps by itself. So cost must be modelled as a function of BOTH
    capital and portfolio size:

        cost_bps(N, C) = 472000 * N / C   +   32
                         \__flat part__/     \__variable__/
        flat     : Rs47.20 round-trip brokerage+GST per position, as bps of position C/N
        variable : STT 20 + stamp 1.5 + exchange/SEBI ~0.6 + slippage 10  ~= 32 bps

    Sanity check: C=Rs50,000 with N=1 -> 9.4 + 32 = 41.4 bps, matching the delivery figure used
    earlier for a Rs50k position. Good.

THE OUTPUT
    For each (capital, N): the net annual excess after the TRUE capital-aware cost, so you can
    read off "at my capital, this is the portfolio size, and this is what's left".
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

from data.nse_universe import get_nifty500, load_panel
from backtest.factor_engine import sector_neutralize, backtest, summarize, fmt
from backtest.momentum_improve import residual_momentum

ADV_FLOOR = 25.0
REBAL = 21

FLAT_RT = 47.20        # Rs20 x2 brokerage + 18% GST, per position round trip
VARIABLE_BPS = 32.0    # STT 20 + stamp 1.5 + exch/SEBI 0.6 + slippage 10


def cost_bps(n_names, capital):
    """True round-trip cost in bps of position value, for a capital-C portfolio of N names."""
    position = capital / n_names
    return (FLAT_RT / position) * 10_000 + VARIABLE_BPS


def net_stats(recs, n_names, capital, ppy=12):
    """Recompute net excess using the capital-aware cost instead of the flat model."""
    if len(recs) < 12:
        return None
    c = cost_bps(n_names, capital)
    vals = [r["long_only_bps"] - r["turnover"] * c for r in recs]
    n = len(vals); mean = statistics.mean(vals); sd = statistics.pstdev(vals) or 1e-9
    eq = peak = mdd = 0.0
    for v in vals:
        eq += v; peak = max(peak, eq); mdd = min(mdd, eq - peak)
    return {"n": n, "mean": mean, "median": statistics.median(vals),
            "t": mean / (sd / math.sqrt(n)),
            "hit": sum(1 for v in vals if v > 0) / n * 100,
            "ann": mean * ppy / 100, "sharpe": (mean / sd) * math.sqrt(ppy),
            "mdd": mdd / 100, "cost": c}


def main():
    syms, industry = get_nifty500()
    opens, closes, vols = load_panel(syms, years=10)
    score = sector_neutralize(residual_momentum(closes), industry)
    print("factor: 12-1 RESIDUAL momentum, sector-neutral | ADV>=Rs25Cr | monthly rebalance\n")

    print("=" * 112)
    print("STEP 1 — GROSS edge by portfolio size (before any cost). Does concentration still work?")
    print("Fewer names = more idiosyncratic variance. Find where the signal itself breaks down.")
    print("=" * 112)
    by_n = {}
    for n_names in (3, 5, 8, 10, 15, 20, 30, 45):
        # translate a target name count into a decile fraction, with min_names as the floor
        recs = backtest(opens, closes, vols, score, decile=0.001, rebal_days=REBAL,
                        adv_floor=ADV_FLOOR, min_names=n_names)
        if not recs:
            continue
        k = int(statistics.median([r["k"] for r in recs]))
        g = summarize(recs, net=False)
        by_n[k] = recs
        if g:
            print(f"  N={k:<3} n={g['n']:>3}  gross mean {g['mean']:>7.1f}  MED {g['median']:>7.1f}  "
                  f"t={g['t']:>5.2f}  hit {g['hit']:>5.1f}%  Sh {g['sharpe']:>5.2f}  "
                  f"turnover {g['turnover']*100:>3.0f}%", flush=True)

    print("\n" + "=" * 112)
    print("STEP 2 — TRUE COST by (capital, portfolio size), in bps of position")
    print("=" * 112)
    caps = (50_000, 100_000, 150_000, 200_000, 300_000, 500_000)
    ns = sorted(by_n.keys())
    print(f"  {'capital':>10} | " + "".join(f"N={n:<3}".rjust(9) for n in ns))
    for C in caps:
        print(f"  {C:>10,} | " + "".join(f"{cost_bps(n, C):8.0f} " for n in ns))

    print("\n" + "=" * 112)
    print("STEP 3 — NET ANNUAL EXCESS % after the TRUE capital-aware cost")
    print("This is the table that answers 'what can I actually run today?'")
    print("=" * 112)
    print(f"  {'capital':>10} | " + "".join(f"N={n:<3}".rjust(9) for n in ns))
    best_by_cap = {}
    for C in caps:
        row, best = [], None
        for n in ns:
            st = net_stats(by_n[n], n, C)
            if not st:
                row.append("      -- "); continue
            row.append(f"{st['ann']:+8.2f} ")
            if best is None or st["ann"] > best[1]["ann"]:
                best = (n, st)
        best_by_cap[C] = best
        print(f"  {C:>10,} | " + "".join(row))

    print("\n" + "=" * 112)
    print("STEP 4 — BEST CONFIG PER CAPITAL LEVEL (with significance, not just return)")
    print("=" * 112)
    for C in caps:
        b = best_by_cap.get(C)
        if not b:
            continue
        n, st = b
        verdict = ("VIABLE" if st["ann"] > 0 and st["t"] > 2 else
                   "positive but not significant" if st["ann"] > 0 else "NOT VIABLE")
        print(f"  Rs{C:>9,}: best N={n:<3} position Rs{C/n:>7,.0f}  cost {st['cost']:>5.0f} bps  "
              f"ann {st['ann']:>+6.2f}%  t={st['t']:>5.2f}  MED {st['median']:>6.1f}  "
              f"Sh {st['sharpe']:>5.2f}  -> {verdict}")

    print("\n" + "=" * 112)
    print("STEP 5 — THE HEADLINE QUESTION: can Rs59,000 (today) run this?")
    print("=" * 112)
    for C in (59_000, 79_000, 99_000, 119_000, 159_000, 199_000):
        b = None
        for n in ns:
            st = net_stats(by_n[n], n, C)
            if st and (b is None or st["ann"] > b[1]["ann"]):
                b = (n, st)
        if b:
            n, st = b
            months = max(0, (C - 59_000) // 10_000)
            tag = ("VIABLE" if st["ann"] > 0 and st["t"] > 2 else
                   "marginal" if st["ann"] > 0 else "no")
            print(f"  Rs{C:>7,} (month {months:>2}): N={n:<3} ann {st['ann']:>+6.2f}%  "
                  f"t={st['t']:>5.2f}  cost {st['cost']:>5.0f} bps  -> {tag}")

    print("\nNOTE: concentration raises idiosyncratic variance, so a smaller N with a higher")
    print("point estimate but a lower t is NOT better — it is just noisier. Require t>2.")


if __name__ == "__main__":
    main()
