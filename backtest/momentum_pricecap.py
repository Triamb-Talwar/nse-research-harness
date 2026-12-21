"""
Does a share-price cap reduce rounding drag without costing edge? (2026-08-25)

THE PROBLEM
    At Rs10,000 positions (Rs1L/N=10 or Rs2L/N=20), expensive stocks buy almost no shares.
    In the first live ranking, NETWEB at Rs5,293 bought ONE share -> 5.8% weight against a 10%
    target. Measured across that portfolio: 10.3% mean weight drift, 42% max, and 8.5% of capital
    left idle in cash. The backtest assumes clean equal weight, so this is a real, unmodelled
    haircut of roughly 1pp on the expected return, plus tracking error.

THE PROPOSED FIX
    Exclude names above a price cap at ranking time. Cheaper names buy more shares, so weights
    land closer to target and less cash sits idle.

THE COST OF THE FIX
    You are throwing away genuine momentum names purely because of their share price, which is
    economically arbitrary. If the cap removes edge, it is not worth it.

    So this measures BOTH sides:
      (a) does the factor's t-stat / median survive the cap?
      (b) how much do weight drift and cash drag actually improve?
    A cap only wins if (b) improves materially while (a) barely moves.
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.nse_universe import get_nifty500, load_panel
from backtest.factor_engine import sector_neutralize, backtest, summarize
from backtest.momentum_improve import residual_momentum
from backtest.momentum_capital import net_stats

ADV_FLOOR = 25.0
REBAL = 21
CAPS = (None, 3000, 2000, 1500, 1000, 750, 500)


def apply_price_cap(score, closes, cap):
    """Blank out the factor score for any name priced above `cap` on that bar."""
    if cap is None:
        return score
    return score.where(closes <= cap)


def rounding_metrics(closes, score, adv, cap, n_names, capital, samples=24):
    """
    Simulate the ACTUAL portfolio you could buy at several historical rebalance dates and
    measure weight drift and idle cash. This is the part the backtest never models.
    """
    sc = apply_price_cap(score, closes, cap)
    idx = list(range(252, len(closes) - 25, max(1, (len(closes) - 280) // samples)))
    drifts, cashes = [], []
    for i in idx[:samples]:
        s = sc.iloc[i].dropna()
        liq = adv.iloc[i]
        elig = [x for x in s.index
                if x in liq.index and liq[x] == liq[x] and liq[x] >= ADV_FLOOR]
        if len(elig) < n_names * 2:
            continue
        picks = list(s[elig].sort_values(ascending=False).head(n_names).index)
        pos = capital / n_names
        qty, val = {}, {}
        for p in picks:
            px = float(closes.iloc[i][p])
            if px <= 0 or px != px:
                continue
            qty[p] = int(pos / px)
            val[p] = qty[p] * px
        tot = sum(val.values())
        if tot <= 0:
            continue
        tgt = 1.0 / len(val)
        w = {k: v / tot for k, v in val.items()}
        drifts.append(statistics.mean([abs(w[k] - tgt) / tgt * 100 for k in w]))
        cashes.append((capital - tot) / capital * 100)
    if not drifts:
        return None
    return {"drift": statistics.mean(drifts), "cash": statistics.mean(cashes)}


def main():
    syms, industry = get_nifty500()
    opens, closes, vols = load_panel(syms, years=10)
    adv = (closes * vols).rolling(20).mean() / 1e7
    base = sector_neutralize(residual_momentum(closes), industry)
    print("12-1 residual momentum, sector-neutral | ADV>=Rs25Cr | monthly rebalance\n")

    for n_names, capital in ((10, 100_000), (20, 200_000)):
        print("=" * 112)
        print(f"N={n_names} at Rs{capital:,} (position Rs{capital/n_names:,.0f})")
        print("=" * 112)
        print(f"  {'cap':>8}{'univ%':>8}{'t':>8}{'median':>9}{'ann%':>8}{'Sharpe':>8}"
              f"{'drift%':>9}{'cash%':>8}   verdict")
        rows = []
        for cap in CAPS:
            sc = apply_price_cap(base, closes, cap)
            # how much of the universe survives the cap?
            frac = float((closes.iloc[-1] <= cap).mean() * 100) if cap else 100.0
            recs = backtest(opens, closes, vols, sc, decile=0.001,
                            rebal_days=REBAL, adv_floor=ADV_FLOOR, min_names=n_names)
            if not recs:
                continue
            k = int(statistics.median([r["k"] for r in recs]))
            st = net_stats(recs, k, capital)
            rm = rounding_metrics(closes, base, adv, cap, n_names, capital)
            if not st or not rm:
                continue
            label = f"Rs{cap}" if cap else "none"
            v = "EDGE" if st["t"] > 2 and st["ann"] > 0 else "weak"
            rows.append((cap, st, rm))
            print(f"  {label:>8}{frac:>8.0f}{st['t']:>8.2f}{st['median']:>9.1f}"
                  f"{st['ann']:>8.2f}{st['sharpe']:>8.2f}{rm['drift']:>9.1f}{rm['cash']:>8.1f}   {v}")

        # is any cap a net win?
        nocap = next((r for r in rows if r[0] is None), None)
        if nocap:
            print(f"\n  baseline (no cap): t={nocap[1]['t']:.2f} ann {nocap[1]['ann']:+.2f}% "
                  f"drift {nocap[2]['drift']:.1f}% cash {nocap[2]['cash']:.1f}%")
            wins = [r for r in rows if r[0] is not None
                    and r[1]["t"] >= nocap[1]["t"] - 0.15          # edge broadly preserved
                    and r[2]["drift"] < nocap[2]["drift"] * 0.75   # drift materially better
                    and r[2]["cash"] < nocap[2]["cash"]]
            if wins:
                b = max(wins, key=lambda r: r[1]["t"])
                print(f"  -> BEST CAP: Rs{b[0]}  t={b[1]['t']:.2f} (vs {nocap[1]['t']:.2f})  "
                      f"ann {b[1]['ann']:+.2f}%  drift {b[2]['drift']:.1f}% "
                      f"(vs {nocap[2]['drift']:.1f}%)  cash {b[2]['cash']:.1f}% "
                      f"(vs {nocap[2]['cash']:.1f}%)")
            else:
                print("  -> NO CAP IS A NET WIN: every cap either costs edge or fails to cut")
                print("     drift enough. Keep the full universe and accept the rounding drag.")
        print()

    print("READ: a cap is only worth it if drift/cash improve a lot while t barely moves.")
    print("Excluding names purely by share price is economically arbitrary — it needs to earn its place.")


if __name__ == "__main__":
    main()
