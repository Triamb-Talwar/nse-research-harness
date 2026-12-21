"""
Delivery-data alpha — testing signals that require India-specific data (2026-08-25).

THE CORE HYPOTHESIS (not testable from OHLCV anywhere else)
    A price rise means two completely different things depending on WHO caused it:

        price up + HIGH delivery %  -> buyers took real ownership. Genuine accumulation.
                                       Should CONTINUE.
        price up + LOW  delivery %  -> intraday speculators churned it and closed out by the
                                       bell. Nothing changed hands. Should REVERT.

    OHLCV cannot distinguish these — both look like "stock went up on volume". NSE publishes
    delivered-quantity daily, so India can separate them. That is the whole reason to be here:
    a signal every global fund can compute is already arbitraged; one they cannot see is not.

SIGNALS TESTED
    deliv_pct    raw delivery %                     (conviction level)
    deliv_z      delivery % vs its own 60d norm     (unusual conviction)
    ats_z        average trade size vs own norm     (institutional footprint)
    accum        21d return x deliv_z               (rise WITH conviction -> continue)
    fake_move    21d return x -deliv_z              (rise WITHOUT conviction -> fade)
    deliv_mom    return of the delivered-value series rather than price

METHOD — same discipline as everything else in this repo
    Delivery data for day t is published AFTER the close of day t, so it is knowable at the
    OPEN of t+1. Rank on bar t, execute at the open of t+1. No lookahead.
    Long top decile vs the equal-weight eligible universe, monthly rebalance, turnover costed.
    Self-contained: OPEN_PRICE/CLOSE_PRICE come from the same bhav copy, so no yfinance needed
    and the universe is the full EQ series, not just Nifty 500.

CONTROLS
    Every signal is measured by rank-IC first, and the whole thing is checked against a random
    null. A null that does not centre on zero means the harness is broken, as established earlier.
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.delivery_history import fetch_range, derived

TURNOVER_FLOOR_CR = 5.0     # Rs Cr/day; delivery universe includes many tiny names
REBAL = 21
COST_BPS = 52.0
DECILE = 0.10
MIN_NAMES = 20


def build_signals(panels, d):
    closes = panels["CLOSE_PRICE"]
    ret21 = closes / closes.shift(21) - 1.0
    sig = {}
    sig["deliv_pct"] = d["deliv_pct"].rolling(21).mean()
    sig["deliv_z"] = d["deliv_z"]
    sig["ats_z"] = d["ats_z"]
    dz = d["deliv_z"]
    sig["accum"] = ret21 * dz                 # rose WITH conviction
    sig["fake_move"] = -(ret21 * dz)          # inverse: rose WITHOUT conviction -> fade
    dv = d["deliv_value"]
    sig["deliv_mom"] = dv.rolling(21).mean() / dv.rolling(126).mean() - 1.0
    sig["deliv_accel"] = (d["deliv_pct"].rolling(5).mean()
                          - d["deliv_pct"].rolling(60).mean())
    return sig


def eligible_mask(panels):
    turn_cr = panels["TURNOVER_LACS"] / 100.0
    return turn_cr.rolling(20).mean() >= TURNOVER_FLOOR_CR


def rank_ic(score, closes, horizon=21, min_names=50):
    fwd = closes.shift(-horizon) / closes - 1.0
    ics = []
    for i in range(126, len(closes) - horizon, horizon):
        s = score.iloc[i].dropna()
        f = fwd.iloc[i].dropna()
        common = s.index.intersection(f.index)
        if len(common) < min_names:
            continue
        ic = s[common].rank().corr(f[common].rank())
        if ic == ic:
            ics.append(ic)
    if len(ics) < 8:
        return None
    m, sd = statistics.mean(ics), statistics.pstdev(ics) or 1e-9
    return {"n": len(ics), "ic": m, "t": m / (sd / math.sqrt(len(ics)))}


def run_backtest(panels, score, elig, decile=DECILE, rebal=REBAL,
                 cost_bps=COST_BPS, min_names=MIN_NAMES):
    opens, closes = panels["OPEN_PRICE"], panels["CLOSE_PRICE"]
    dates = closes.index
    recs, prev = [], set()
    for i in range(126, len(dates) - rebal - 2, rebal):
        s = score.iloc[i].dropna()
        ok = elig.iloc[i]
        names = [x for x in s.index if x in ok.index and bool(ok.get(x, False))]
        if len(names) < min_names * 2:
            continue
        ranked = s[names].sort_values(ascending=False)
        k = max(min_names, int(len(ranked) * decile))
        picks = list(ranked.head(k).index)

        j0, j1 = i + 1, min(i + 1 + rebal, len(dates) - 1)
        if j1 <= j0:
            continue
        ep, xp = opens.iloc[j0], opens.iloc[j1]

        def pret(nm):
            r = []
            for n in nm:
                a, b = ep.get(n), xp.get(n)
                if a and b and a == a and b == b and a > 0:
                    r.append(b / a - 1.0)
            return float(np.mean(r)) if r else None

        port, bench = pret(picks), pret(names)
        if port is None or bench is None:
            continue
        turn = len(set(picks) - prev) / max(1, len(picks))
        prev = set(picks)
        recs.append({"date": dates[i], "year": dates[i].year, "k": k, "n_elig": len(names),
                     "excess_bps": (port - bench) * 10_000,
                     "cost_bps": turn * cost_bps, "turnover": turn})
    return recs


def stat(recs, net=True, ppy=12):
    if len(recs) < 10:
        return None
    v = [r["excess_bps"] - (r["cost_bps"] if net else 0) for r in recs]
    n = len(v); m = statistics.mean(v); sd = statistics.pstdev(v) or 1e-9
    eq = peak = mdd = 0.0
    for x in v:
        eq += x; peak = max(peak, eq); mdd = min(mdd, eq - peak)
    return {"n": n, "mean": m, "median": statistics.median(v),
            "t": m / (sd / math.sqrt(n)),
            "hit": sum(1 for x in v if x > 0) / n * 100,
            "ann": m * ppy / 100, "sharpe": (m / sd) * math.sqrt(ppy), "mdd": mdd / 100,
            "turnover": statistics.mean([r["turnover"] for r in recs])}


def fmt(label, s):
    if not s:
        return f"  {label:<16} too few periods"
    v = "EDGE" if (s["t"] > 2 and s["median"] > 0) else ("skew" if s["mean"] > 0 else "no edge")
    return (f"  {label:<16} n={s['n']:>3}  mean {s['mean']:>7.1f}  MED {s['median']:>7.1f}  "
            f"t={s['t']:>5.2f}  hit {s['hit']:>5.1f}%  ann {s['ann']:>+6.2f}%  "
            f"MDD {s['mdd']:>6.2f}%  {v}")


def main():
    print("fetching NSE delivery history (cached after first run)...", flush=True)
    panels = fetch_range(years=3)
    d = derived(panels)
    closes = panels["CLOSE_PRICE"]
    print(f"panel: {closes.shape[1]} symbols x {closes.shape[0]} days "
          f"({closes.index[0].date()} -> {closes.index[-1].date()})")
    elig = eligible_mask(panels)
    print(f"eligible (turnover >= Rs{TURNOVER_FLOOR_CR:.0f}Cr/day): "
          f"~{int(elig.iloc[-1].sum())} names currently\n")

    sigs = build_signals(panels, d)

    print("=" * 108)
    print("STEP 1 — RANK-IC of each delivery-based signal vs next 21d return")
    print("(IC is necessary but NOT sufficient — reversal taught us that. Backtest follows.)")
    print("=" * 108)
    print(f"  {'signal':<16}{'n':>5}{'IC':>10}{'t':>8}   verdict")
    for name, s in sigs.items():
        r = rank_ic(s.where(elig), closes)
        if not r:
            print(f"  {name:<16}   -- insufficient")
            continue
        print(f"  {name:<16}{r['n']:>5}{r['ic']:>10.4f}{r['t']:>8.2f}   "
              f"{'carries info' if abs(r['t']) > 2 else 'weak/none'}")

    print("\n" + "=" * 108)
    print("STEP 2 — BACKTEST each signal (long top decile vs eligible universe, net of cost)")
    print("=" * 108)
    results = {}
    for name, s in sigs.items():
        recs = run_backtest(panels, s.where(elig), elig)
        results[name] = recs
        print(fmt(name, stat(recs)), flush=True)

    print("\n" + "=" * 108)
    print("STEP 3 — RANDOM NULL (must centre near zero, else the harness is broken)")
    print("=" * 108)
    ts = []
    for i in range(15):
        rnd = pd.DataFrame(
            np.random.default_rng(500 + i).standard_normal(closes.shape),
            index=closes.index, columns=closes.columns).where(elig)
        st = stat(run_backtest(panels, rnd, elig))
        if st:
            ts.append(st["t"])
    if ts:
        print(f"  random t: min {min(ts):+.2f}  median {statistics.median(ts):+.2f}  "
              f"max {max(ts):+.2f}  (n={len(ts)})")
        print(f"  null centred near zero? "
              f"{'YES — harness sound' if abs(statistics.median(ts)) < 1.0 else 'NO — investigate'}")

    print("\n" + "=" * 108)
    print("VERDICT")
    print("=" * 108)
    good = {k: stat(v) for k, v in results.items()}
    good = {k: v for k, v in good.items() if v and v["t"] > 2 and v["median"] > 0}
    if not good:
        print("  No delivery-based signal clears t>2 with a positive median.")
    else:
        for k in sorted(good, key=lambda x: -good[x]["t"]):
            v = good[k]
            beat = "BEATS" if v["t"] > 2.82 else "below"
            print(f"  {k}: t={v['t']:.2f} ann {v['ann']:+.2f}% median {v['median']:+.1f} "
                  f"-> {beat} the momentum baseline (t=2.82, +10.89%)")
        if ts:
            best = max(good, key=lambda x: good[x]["t"])
            beat_n = sum(1 for t in ts if t >= good[best]["t"])
            print(f"\n  best signal '{best}' beaten by {beat_n}/{len(ts)} random draws "
                  f"-> empirical p ~ {(beat_n+1)/(len(ts)+1):.3f}")


if __name__ == "__main__":
    main()
