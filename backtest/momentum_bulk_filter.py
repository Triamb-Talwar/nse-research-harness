"""
Does excluding recent bulk-deal stocks improve E2 momentum? (2026-08-25)

THE FINDING THIS BUILDS ON (`backtest/bulk_deal_alpha.py`)
    Disclosed bulk deals mark UNDERPERFORMANCE, and the direction of the deal is irrelevant:
        all BUY  deals, 63d:  -418.6 bps  (t=-25.29)
        all SELL deals, 63d:  -415.7 bps  (t=-25.27)
    Buys and sells being statistically identical means the deal's SIDE carries no information —
    only its OCCURRENCE does. (The smart-money hypothesis failed separately: top-decile clients
    scored +297 bps in training and -92 bps out of sample. Hindsight, not skill.)

    A signal that reliably marks losers is not directly tradeable when you cannot short Indian
    small caps overnight. But it IS usable as an EXCLUSION FILTER on a long-only strategy.

THE TEST
    E2 momentum, unchanged, except: drop any name with a disclosed bulk deal in the trailing
    `lookback` days at ranking time. If bulk-deal stocks underperform, removing them from the
    top decile should improve the portfolio.

DISCIPLINE — RUN THE ERA SPLIT IMMEDIATELY, NOT AFTER CELEBRATING
    E1 funding carry looked like a t=6.00 edge for hours before the fixed-config walk-forward
    revealed it was one 2020-21 regime. That happened because the robustness gate came AFTER the
    discovery. So this module reports the era split and the fold breakdown in the same output as
    the headline number. No result here is quotable without them.
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.nse_universe import get_nifty500, load_panel
from data.bulk_deals import fetch_bulk_deals
from backtest.factor_engine import sector_neutralize, backtest, summarize, fmt
from backtest.momentum_improve import residual_momentum

ADV_FLOOR = 25.0
REBAL = 21


def bulk_flag_panel(deals, closes, lookback_days):
    """True where a symbol had ANY disclosed bulk deal in the trailing `lookback_days`."""
    flag = pd.DataFrame(False, index=closes.index, columns=closes.columns)
    d = deals[deals["symbol"].isin(closes.columns)]
    for sym, grp in d.groupby("symbol"):
        col = flag.columns.get_loc(sym)
        for dt in grp["date"].unique():
            pos = closes.index.searchsorted(pd.Timestamp(dt), side="right")
            if pos >= len(closes.index):
                continue
            end = min(pos + lookback_days, len(closes.index))
            flag.iloc[pos:end, col] = True
    return flag


def era_report(recs, label):
    """Fold + era breakdown, printed alongside the headline so it cannot be skipped."""
    if not recs:
        print(f"    {label}: no periods")
        return
    years = sorted({r["year"] for r in recs})
    mid = len(recs) // 2
    h1, h2 = summarize(recs[:mid]), summarize(recs[mid:])
    print(f"    {label} halves:  H1 t={h1['t']:>5.2f} ann {h1['ann_bps']/100:>+6.2f}%   "
          f"H2 t={h2['t']:>5.2f} ann {h2['ann_bps']/100:>+6.2f}%")
    # fixed-config fold test — the gate that caught E1
    size = max(1, len(recs) // 4)
    fold_means = []
    for i in range(4):
        chunk = recs[i * size:(i + 1) * size]
        s = summarize(chunk)
        if s:
            fold_means.append(s["mean"])
    if len(fold_means) >= 2:
        later = fold_means[1:]
        pos = sum(1 for m in later if m > 0)
        print(f"    {label} folds :  " + "  ".join(f"{m:>+7.1f}" for m in fold_means) +
              f"   ({pos}/{len(later)} later folds positive)")


def main():
    syms, industry = get_nifty500()
    opens, closes, vols = load_panel(syms, years=10)
    deals = fetch_bulk_deals()
    deals = deals[deals["date"] >= closes.index[0]]
    print(f"panel {closes.shape[1]} symbols x {closes.shape[0]} days | "
          f"{len(deals):,} bulk deals in window\n")

    score = sector_neutralize(residual_momentum(closes), industry)
    base = backtest(opens, closes, vols, score, decile=0.10, rebal_days=REBAL, adv_floor=ADV_FLOOR)
    bs = summarize(base)

    print("=" * 116)
    print("BASELINE — E2 momentum, unfiltered")
    print("=" * 116)
    print(fmt("  baseline", bs))
    era_report(base, "baseline")

    print("\n" + "=" * 116)
    print("WITH BULK-DEAL EXCLUSION — drop names with a disclosed deal in the trailing N days")
    print("=" * 116)
    results = {}
    for lb in (21, 63, 126, 252):
        flag = bulk_flag_panel(deals, closes, lb)
        filtered = score.where(~flag)
        recs = backtest(opens, closes, vols, filtered, decile=0.10,
                        rebal_days=REBAL, adv_floor=ADV_FLOOR)
        s = summarize(recs)
        results[lb] = (s, recs)
        excl = float(flag.iloc[-500:].mean().mean() * 100)
        print(fmt(f"  exclude {lb}d (~{excl:.0f}% of names)", s), flush=True)
        era_report(recs, f"  {lb}d")
        print()

    print("=" * 116)
    print("VERDICT")
    print("=" * 116)
    best = max(results, key=lambda k: (results[k][0] or {"t": -9})["t"])
    s, recs = results[best]
    improved = s["t"] > bs["t"] and s["median"] > 0
    print(f"  baseline           t={bs['t']:.2f}  median {bs['median']:+.1f}  "
          f"ann {bs['ann_bps']/100:+.2f}%  MDD {bs['mdd']/100:.2f}%")
    print(f"  best filter ({best}d)  t={s['t']:.2f}  median {s['median']:+.1f}  "
          f"ann {s['ann_bps']/100:+.2f}%  MDD {s['mdd']/100:.2f}%")
    if improved:
        print(f"\n  -> FILTER HELPS: t {bs['t']:.2f} -> {s['t']:.2f}, "
              f"ann {bs['ann_bps']/100:+.2f}% -> {s['ann_bps']/100:+.2f}%")
        print("     Check the era/fold lines above BEFORE treating this as real. A filter that")
        print("     only works in one regime is the E1 failure mode repeating.")
    else:
        print("\n  -> Filter does NOT improve the strategy. Bulk-deal stocks underperform the")
        print("     median stock, but they are evidently not the ones momentum was selecting.")


if __name__ == "__main__":
    main()
