"""
Cross-sectional factor engine v2 — NIFTY 500, proper deciles (2026-08-25).

WHAT WAS WRONG WITH v1 (backtest/cross_sectional.py)
    125-name universe, ADV floor Rs200 Cr -> only ~30-40 eligible names per period, so "top 15"
    was the top ~43% of the universe. Cross-sectional factors are top-DECILE effects. A 43% cut
    measures almost nothing. v1's negative results were an artifact of universe size and say
    nothing about whether momentum works. This version uses the real NIFTY 500 so a decile is
    ~35-50 names.

WHAT THIS MEASURES
    LONG-ONLY   top decile vs the equal-weight eligible universe (what a retail account can do)
    LONG-SHORT  top decile minus bottom decile (the pure factor spread, market-neutral;
                not directly tradeable retail in India, but it is the honest test of whether
                the factor carries information at all)
    Sector-neutral variants rank WITHIN each NSE industry, so the result is not just a
    disguised sector bet.

NO LOOKAHEAD (enforced structurally)
    Rank at bar i using data with index <= i. Execute at the OPEN of bar i+1. Exit at the OPEN
    of the next rebalance. No price used for ranking is ever used as an execution price.

PASS BAR
    MEDIAN period excess > 0 AND t > 2, net of turnover cost. A positive mean with a negative
    median is skew, not a process (see feedback_median_not_mean).
"""
import sys, os, math, statistics
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.nse_universe import get_nifty500, load_panel

ROUND_TRIP_BPS = 52.0       # delivery on a Rs50k position + 0.10%/side slippage
ADV_FLOOR_CR = 50.0         # Rs Cr/day; lower than v1 so the decile has enough names


# ── factors ─────────────────────────────────────────────────────────────────
def f_mom(closes, lookback, skip=21):
    """Trailing return, skipping the most recent `skip` bars to avoid short-term reversal."""
    return closes.shift(skip) / closes.shift(lookback) - 1.0


def f_lowvol(closes, window=252):
    return -closes.pct_change(fill_method=None).rolling(window).std()


def f_reversal(closes, window=21):
    """Short-term reversal: last month's LOSERS. Documented as the mirror of momentum."""
    return -(closes / closes.shift(window) - 1.0)


def zscore(df):
    mu, sd = df.mean(axis=1), df.std(axis=1).replace(0, np.nan)
    return df.sub(mu, axis=0).div(sd, axis=0)


def sector_neutralize(score, industry_map):
    """Demean each factor value within its NSE industry, so it is not a sector bet."""
    ind = pd.Series({s: industry_map.get(s, "unknown") for s in score.columns})
    out = score.copy()
    for industry in ind.unique():
        cols = [c for c in score.columns if ind.get(c) == industry]
        if len(cols) < 3:
            continue
        block = score[cols]
        out[cols] = block.sub(block.mean(axis=1), axis=0)
    return out


# ── engine ──────────────────────────────────────────────────────────────────
def backtest(opens, closes, vols, score, decile=0.10, rebal_days=21,
             adv_floor=ADV_FLOOR_CR, cost_bps=ROUND_TRIP_BPS, min_names=20):
    adv = (closes * vols).rolling(20).mean() / 1e7
    dates = closes.index
    recs = []
    prev_long, prev_short = set(), set()

    for i in range(252, len(dates) - rebal_days - 2, rebal_days):
        s = score.iloc[i].dropna()
        liq = adv.iloc[i]
        eligible = [x for x in s.index
                    if x in liq.index and liq[x] == liq[x] and liq[x] >= adv_floor]
        if len(eligible) < min_names * 2:
            continue
        s = s[eligible].sort_values(ascending=False)
        k = max(min_names, int(len(s) * decile))
        longs, shorts = list(s.head(k).index), list(s.tail(k).index)

        j0, j1 = i + 1, min(i + 1 + rebal_days, len(dates) - 1)
        if j1 <= j0:
            continue
        ep, xp = opens.iloc[j0], opens.iloc[j1]

        def pret(names):
            r = [xp[n] / ep[n] - 1.0 for n in names
                 if n in ep.index and ep.get(n) and xp.get(n)
                 and ep[n] == ep[n] and xp[n] == xp[n] and ep[n] > 0]
            return float(np.mean(r)) if r else None

        pl, ps, bench = pret(longs), pret(shorts), pret(eligible)
        if pl is None or ps is None or bench is None:
            continue
        to_l = len(set(longs) - prev_long) / max(1, len(longs))
        to_s = len(set(shorts) - prev_short) / max(1, len(shorts))
        prev_long, prev_short = set(longs), set(shorts)

        recs.append({
            "date": dates[i], "year": dates[i].year, "k": k, "n_elig": len(eligible),
            "long_only_bps": (pl - bench) * 10_000,
            "long_short_bps": (pl - ps) * 10_000,
            "cost_lo_bps": to_l * cost_bps,
            "cost_ls_bps": (to_l + to_s) * cost_bps,
            "turnover": to_l,
        })
    return recs


def summarize(recs, key="long_only_bps", cost_key="cost_lo_bps", net=True, periods_per_year=12):
    if len(recs) < 12:
        return None
    vals = [r[key] - (r[cost_key] if net else 0.0) for r in recs]
    n = len(vals); mean = statistics.mean(vals); sd = statistics.pstdev(vals) or 1e-9
    eq = peak = mdd = 0.0
    for v in vals:
        eq += v; peak = max(peak, eq); mdd = min(mdd, eq - peak)
    return {"n": n, "mean": mean, "median": statistics.median(vals),
            "t": mean / (sd / math.sqrt(n)), "sd": sd,
            "hit": sum(1 for v in vals if v > 0) / n * 100,
            "mdd": mdd, "total": eq,
            "sharpe": (mean / sd) * math.sqrt(periods_per_year),
            "ann_bps": mean * periods_per_year,
            "turnover": statistics.mean([r["turnover"] for r in recs])}


def fmt(label, s):
    if not s:
        return f"  {label:<22} too few periods"
    v = "EDGE" if (s["median"] > 0 and s["t"] > 2) else (
        "skew-only" if s["mean"] > 0 and s["t"] > 2 else "no edge")
    return (f"  {label:<22} n={s['n']:>3}  mean {s['mean']:>7.1f}  MED {s['median']:>7.1f}  "
            f"t={s['t']:>5.2f}  hit {s['hit']:>5.1f}%  Sh {s['sharpe']:>5.2f}  "
            f"ann {s['ann_bps']/100:>6.2f}%  MDD {s['mdd']:>7.0f}  {v}")


def constraints(s, recs, cost_bps=ROUND_TRIP_BPS):
    """
    What capital does this edge actually REQUIRE? This is the question that decides whether a
    statistically real edge is usable by a specific account.

    Rule of thumb: the fixed Rs40 round-trip brokerage should stay under ~0.4% of a position,
    otherwise it swamps the edge. That means a minimum position of about Rs10,000 per name.
    """
    if not s or not recs:
        return "    (no result to constrain)"
    k = int(statistics.median([r["k"] for r in recs]))
    min_pos = 10_000
    min_cap = k * min_pos
    trades_yr = k * s["turnover"] * 12
    ann_pct = s["ann_bps"] / 100
    lines = [
        f"    portfolio size      : {k} names (top decile of ~{int(statistics.median([r['n_elig'] for r in recs]))} eligible)",
        f"    MIN CAPITAL         : ~Rs{min_cap:,.0f}  ({k} names x Rs{min_pos:,} min position)",
        f"                          below this the flat Rs40 brokerage swamps the edge",
        f"    turnover            : {s['turnover']*100:.0f}% per rebalance -> ~{trades_yr:.0f} trades/yr",
        f"    annual gross edge   : {ann_pct:+.2f}% vs the universe (already net of {cost_bps:.0f} bps costs)",
        f"    worst drawdown      : {s['mdd']/100:.2f}% (cumulative excess, in-sample)",
        f"    at Rs50,000         : Rs{min_pos*k/50000:.0f}x too small — only ~Rs{50000/k:,.0f}/name",
        f"    at Rs5,00,000       : {'workable' if min_cap <= 500000 else 'still short'}",
    ]
    return "\n".join(lines)


def main():
    syms, industry = get_nifty500()
    print(f"NIFTY 500 universe: {len(syms)} symbols", flush=True)
    opens, closes, vols = load_panel(syms, years=10)
    print(f"panel: {closes.shape[1]} symbols x {closes.shape[0]} days "
          f"({closes.index[0].date()} -> {closes.index[-1].date()})\n", flush=True)

    factors = {
        "mom_12_1":   f_mom(closes, 252, 21),
        "mom_6_1":    f_mom(closes, 126, 21),
        "mom_3_1":    f_mom(closes, 63, 21),
        "reversal_1m": f_reversal(closes, 21),
        "lowvol":     f_lowvol(closes, 252),
    }
    factors["mom12_lowvol"] = zscore(factors["mom_12_1"]) + zscore(factors["lowvol"])

    print("=" * 122)
    print("LONG-ONLY: top decile vs equal-weight eligible universe  (NET of turnover cost)")
    print("=" * 122)
    all_recs = {}
    for name, sc in factors.items():
        recs = backtest(opens, closes, vols, sc)
        all_recs[name] = recs
        print(fmt(name, summarize(recs)), flush=True)

    print("\n" + "=" * 122)
    print("LONG-SHORT: top decile minus bottom decile — the pure factor spread")
    print("=" * 122)
    for name in factors:
        print(fmt(name, summarize(all_recs[name], "long_short_bps", "cost_ls_bps")), flush=True)

    print("\n" + "=" * 122)
    print("SECTOR-NEUTRAL (ranked within NSE industry) — is it a factor or a sector bet?")
    print("=" * 122)
    sn_recs = {}
    for name in ("mom_12_1", "mom_6_1", "reversal_1m", "lowvol"):
        sc = sector_neutralize(factors[name], industry)
        recs = backtest(opens, closes, vols, sc)
        sn_recs[name] = recs
        print(fmt(name + " (SN,LO)", summarize(recs)), flush=True)
        print(fmt(name + " (SN,LS)", summarize(recs, "long_short_bps", "cost_ls_bps")), flush=True)

    # best long-only by median
    best = max(all_recs, key=lambda k: (summarize(all_recs[k]) or {"median": -9e9})["median"])
    bs = summarize(all_recs[best])
    print("\n" + "=" * 122)
    print(f"BEST LONG-ONLY BY MEDIAN: {best}")
    print("=" * 122)
    print(fmt("gross", summarize(all_recs[best], net=False)))
    print(fmt("net", bs))
    print("\n  CONSTRAINTS:")
    print(constraints(bs, all_recs[best]))

    print("\n  year by year (net):")
    for yr in sorted({r["year"] for r in all_recs[best]}):
        print(fmt(f"  {yr}", summarize([r for r in all_recs[best] if r["year"] == yr])))

    print("\n  jackknife (drop one year, net):")
    for yr in sorted({r["year"] for r in all_recs[best]}):
        print(fmt(f"  ex-{yr}", summarize([r for r in all_recs[best] if r["year"] != yr])))

    print("\n" + "=" * 122)
    print(f"SENSITIVITY — {best}")
    print("=" * 122)
    sc = factors[best]
    for d in (0.05, 0.10, 0.20, 0.30):
        print(fmt(f"decile {d:.0%}", summarize(backtest(opens, closes, vols, sc, decile=d))))
    for rb in (21, 42, 63, 126):
        print(fmt(f"rebal {rb}d", summarize(backtest(opens, closes, vols, sc, rebal_days=rb),
                                            periods_per_year=252 / rb)))
    for fl in (0, 25, 50, 100, 200):
        print(fmt(f"ADV>={fl}Cr", summarize(backtest(opens, closes, vols, sc, adv_floor=fl))))

    print("\nSURVIVORSHIP CAVEAT: this is TODAY's Nifty 500. Delisted/removed names are absent,")
    print("which inflates LONG-ONLY absolute returns. LONG-SHORT and excess-vs-universe numbers")
    print("are far more robust to it, since the bias hits both legs.")


if __name__ == "__main__":
    main()
