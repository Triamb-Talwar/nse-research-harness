"""
Multi-signal library + combination engine (2026-08-25).

WHY THIS EXISTS — an oversight in the earlier work
    Phase 1 and 2 tested signals ONE AT A TIME and discarded anything below the cost bar.
    `sector_rel_mom` measured +33 bps at t=3.70 — statistically solid, just under the 41.7 bps
    delivery cost. It was thrown away.

    That is not how quant portfolios are built. The standard construction combines several WEAK,
    LOW-CORRELATION signals into a composite. If three signals each carry ~33 bps and their
    errors are uncorrelated, the composite's signal-to-noise scales roughly with sqrt(k): the
    combined t-stat can clear the bar even though no single component does.

    So this module:
      1. defines a ZOO of cross-sectional signals (price, volume, volatility, liquidity,
         reversal, seasonality, quality-proxy)
      2. measures each one honestly (IC and t) so weak-but-real ones are kept, not binned
      3. measures the CORRELATION MATRIX between them — the thing that decides whether
         combining helps at all
      4. builds composites (equal-weight z, IC-weighted) and tests whether they beat the
         best single signal

METHOD — same no-lookahead discipline as everything else
    Rank at bar i using only data with index <= i. Execute at the OPEN of bar i+1.
    Long top decile vs the equal-weight eligible universe. Costs charged on turnover.

WHAT WOULD FALSIFY A POSITIVE RESULT
    - Composite fails to beat the best single component (then combination adds nothing)
    - Components are highly correlated (then it is one signal wearing several hats)
    - Composite's edge does not survive the same jackknife / null tests momentum passed
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.nse_universe import get_nifty500, load_panel
from backtest.factor_engine import sector_neutralize, backtest, summarize, fmt
from backtest.momentum_improve import residual_momentum

ADV_FLOOR = 25.0
REBAL = 21


# ── the zoo ────────────────────────────────────────────────────────────────
# Every signal must be computable from trailing data only.

def build_signals(closes, opens, highs, lows, vols):
    rets = closes.pct_change(fill_method=None)
    dollar_vol = closes * vols
    sig = {}

    # momentum family
    sig["mom_12_1"] = closes.shift(21) / closes.shift(252) - 1.0
    sig["mom_6_1"] = closes.shift(21) / closes.shift(126) - 1.0
    sig["resid_mom"] = residual_momentum(closes)

    # reversal family (opposite sign to momentum — should be low/negatively correlated)
    sig["rev_1m"] = -(closes / closes.shift(21) - 1.0)
    sig["rev_1w"] = -(closes / closes.shift(5) - 1.0)

    # volatility / risk
    sig["lowvol"] = -rets.rolling(126).std()
    sig["low_skew"] = -rets.rolling(252).skew()          # lottery-stock aversion
    sig["low_maxret"] = -rets.rolling(21).max()          # MAX effect (Bali et al)

    # volume / liquidity
    sig["illiq"] = -(rets.abs() / dollar_vol.replace(0, np.nan)).rolling(21).mean()
    sig["vol_trend"] = dollar_vol.rolling(21).mean() / dollar_vol.rolling(126).mean() - 1.0
    sig["turnover_low"] = -(vols.rolling(21).mean() / vols.rolling(252).mean())

    # trend quality (not just size of move but smoothness of it)
    up = (rets > 0).rolling(126).mean()
    sig["consistency"] = up                              # fraction of up days
    sig["mom_sharpe"] = (rets.rolling(126).mean() /
                         rets.rolling(126).std().replace(0, np.nan))

    # distance-to-high (proximity to 52w high is a documented momentum proxy)
    sig["near_high"] = closes / closes.rolling(252).max()

    # gap behaviour
    gap = opens / closes.shift(1) - 1.0
    sig["gap_calm"] = -gap.abs().rolling(63).mean()

    # range compression (volatility contraction precedes expansion)
    tr = (highs - lows) / closes.replace(0, np.nan)
    sig["range_compress"] = -(tr.rolling(21).mean() / tr.rolling(126).mean())

    return sig


def zscore(df):
    mu, sd = df.mean(axis=1), df.std(axis=1).replace(0, np.nan)
    return df.sub(mu, axis=0).div(sd, axis=0)


def forward_ic(score, closes, horizon=21, min_names=30):
    """Rank-IC: Spearman correlation between the score and the NEXT `horizon` return."""
    fwd = closes.shift(-horizon) / closes - 1.0
    ics = []
    for i in range(252, len(closes) - horizon, horizon):
        s = score.iloc[i].dropna()
        f = fwd.iloc[i].dropna()
        common = s.index.intersection(f.index)
        if len(common) < min_names:
            continue
        ic = s[common].rank().corr(f[common].rank())
        if ic == ic:
            ics.append(ic)
    if len(ics) < 10:
        return None
    m, sd = statistics.mean(ics), statistics.pstdev(ics) or 1e-9
    return {"n": len(ics), "ic": m, "t": m / (sd / math.sqrt(len(ics)))}


def main():
    syms, industry = get_nifty500()
    opens, closes, vols = load_panel(syms, years=10)
    # highs/lows are not in the cached panel; approximate range with |open-close| scaled
    highs = closes.combine(opens, np.maximum)
    lows = closes.combine(opens, np.minimum)

    print(f"panel {closes.shape[1]} symbols x {closes.shape[0]} days")
    print("NOTE: high/low approximated from open/close (cached panel lacks H/L);")
    print("      range-based signals are therefore weaker than they could be.\n")

    raw = build_signals(closes, opens, highs, lows, vols)
    sn = {k: sector_neutralize(v, industry) for k, v in raw.items()}

    # ── individual signal quality ──────────────────────────────────────────
    print("=" * 104)
    print("STEP 1 — EVERY SIGNAL MEASURED (rank-IC vs next 21d return, sector-neutral)")
    print("Weak-but-real signals are KEPT here, not binned. |t|>2 means it carries information.")
    print("=" * 104)
    keep = {}
    print(f"  {'signal':<18}{'n':>5}{'IC':>9}{'t':>8}   verdict")
    for name, s in sn.items():
        r = forward_ic(s, closes)
        if not r:
            print(f"  {name:<18}   -- insufficient")
            continue
        v = "carries info" if abs(r["t"]) > 2 else "weak/none"
        if abs(r["t"]) > 2:
            # orient so that positive IC = good
            keep[name] = s if r["ic"] > 0 else -s
        print(f"  {name:<18}{r['n']:>5}{r['ic']:>9.4f}{r['t']:>8.2f}   {v}")

    print(f"\n  kept {len(keep)} signals with |t|>2: {', '.join(sorted(keep))}")
    if len(keep) < 2:
        print("  Not enough signals to combine. Stopping.")
        return

    # ── correlation: the thing that decides if combining helps ─────────────
    print("\n" + "=" * 104)
    print("STEP 2 — CORRELATION BETWEEN KEPT SIGNALS")
    print("Combination only helps if signals are LOW-correlated. High correlation = one signal")
    print("wearing several hats, and the composite gains nothing.")
    print("=" * 104)
    names = sorted(keep)
    last = {n: keep[n].iloc[-500:].stack() for n in names}
    corr = pd.DataFrame(index=names, columns=names, dtype=float)
    for a in names:
        for b in names:
            ca, cb = last[a].align(last[b], join="inner")
            corr.loc[a, b] = ca.corr(cb) if len(ca) > 100 else np.nan
    print(corr.round(2).to_string())
    off = [corr.loc[a, b] for a in names for b in names if a < b]
    off = [x for x in off if x == x]
    if off:
        print(f"\n  mean |pairwise correlation| = {statistics.mean([abs(x) for x in off]):.2f}")
        print("  (below ~0.3 is genuinely diversifying; above ~0.7 is redundant)")

    # ── build composites ───────────────────────────────────────────────────
    print("\n" + "=" * 104)
    print("STEP 3 — COMPOSITES vs BEST SINGLE SIGNAL (long-only top decile, net of cost)")
    print("=" * 104)
    results = {}
    for n in names:
        recs = backtest(opens, closes, vols, keep[n], rebal_days=REBAL, adv_floor=ADV_FLOOR)
        results[n] = recs
        print(fmt(n, summarize(recs)), flush=True)

    eq = sum(zscore(keep[n]) for n in names) / len(names)
    results["COMPOSITE_eq"] = backtest(opens, closes, vols, eq,
                                       rebal_days=REBAL, adv_floor=ADV_FLOOR)
    print()
    print(fmt("COMPOSITE equal-wt", summarize(results["COMPOSITE_eq"])))

    ics = {n: (forward_ic(keep[n], closes) or {"ic": 0})["ic"] for n in names}
    tot = sum(abs(v) for v in ics.values()) or 1.0
    icw = sum(zscore(keep[n]) * (abs(ics[n]) / tot) for n in names)
    results["COMPOSITE_icw"] = backtest(opens, closes, vols, icw,
                                        rebal_days=REBAL, adv_floor=ADV_FLOOR)
    print(fmt("COMPOSITE IC-wt", summarize(results["COMPOSITE_icw"])))

    # ── verdict ────────────────────────────────────────────────────────────
    print("\n" + "=" * 104)
    print("VERDICT")
    print("=" * 104)
    singles = {n: summarize(results[n]) for n in names}
    singles = {n: v for n, v in singles.items() if v}
    if singles:
        best_single = max(singles, key=lambda n: singles[n]["t"])
        bs = singles[best_single]
        print(f"  best single signal : {best_single}  t={bs['t']:.2f}  "
              f"ann {bs['ann_bps']/100:+.2f}%  MED {bs['median']:+.1f}")
        for cname in ("COMPOSITE_eq", "COMPOSITE_icw"):
            cs = summarize(results[cname])
            if not cs:
                continue
            gain = cs["t"] - bs["t"]
            print(f"  {cname:<19}: t={cs['t']:.2f}  ann {cs['ann_bps']/100:+.2f}%  "
                  f"MED {cs['median']:+.1f}   t-gain vs best single {gain:+.2f}")
        best_c = max(("COMPOSITE_eq", "COMPOSITE_icw"),
                     key=lambda c: (summarize(results[c]) or {"t": -9})["t"])
        cs = summarize(results[best_c])
        if cs and cs["t"] > bs["t"] + 0.2:
            print(f"\n  -> COMBINATION HELPS. {best_c} beats the best single signal.")
        else:
            print(f"\n  -> Combination does NOT beat the best single signal. Either the kept")
            print(f"     signals are too correlated, or one dominates. Stick with the single.")


if __name__ == "__main__":
    main()
