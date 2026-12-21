"""
Crypto cross-sectional factors, including the compute-limited lead-lag network idea (2026-08-25).

WHY CRYPTO
    Every NSE strategy died on the cost-to-move ratio. Crypto inverts it:
        median daily |return|  crypto 260 bps  vs  NSE equities ~70 bps
        round-trip cost        ~25 bps (Binance spot 10 bps/side + spread)
    So cost is a few percent of the available move instead of ~46%.

WHAT IS TESTED, AND WHY EACH (all pre-specified from literature — none mined)

  A. PUBLISHED, RECENT
     mom_k        cross-sectional momentum at several lookbacks   (Liu, Tsyvinski & Wu)
     ctrend       aggregated trend across MANY horizons           (Fieberg et al. 2025)
     volmom       volatility-managed momentum                     (Grobys et al. 2025)
                  NOTE: Grobys says vol-management is REQUIRED in crypto because momentum
                  crashes. On NSE, vol-scaling HURT. So this is a genuine test of whether the
                  finding is market-specific, not a re-confirmation.

  B. THE COMPUTE-LIMITED IDEA — LEAD-LAG NETWORK MOMENTUM
     The mathematics (directed lead-lag networks, information flow) has been understood since
     the 1990s. What was infeasible was ESTIMATING it: a directed network over hundreds of
     assets at multiple lags, re-estimated on a rolling basis, is millions of correlations.
     That is seconds now.

     Documented in crypto specifically: "lagged returns of cryptocurrencies serve as significant
     predictors of other cryptocurrencies, consistent with spillover effects and SLOW INFORMATION
     DIFFUSION" (Cross-cryptocurrency Return Predictability, 2024). Crypto is where diffusion is
     slowest — retail-heavy, fragmented across exchanges, 24/7.

     Construction: on a TRAINING window only, estimate L[i][j] = corr(ret_i at t-1, ret_j at t).
     Keep the strongest links. Then a coin's predictor is the recent return of the coins that
     LEAD it, weighted by link strength. Cross-sectionally ranked. Walk-forward, never peeking.

METHOD
    Rank on bar t, execute at the OPEN of t+1, hold to the next rebalance. Long top decile vs
    equal-weight universe. Turnover-costed. Random nulls checked for centring, as always.

SURVIVORSHIP: Binance exchangeInfo lists CURRENTLY trading pairs. Dead coins are absent and
crypto death rates are high, so long-only absolute returns are inflated. Cross-sectional excess
is more robust but not immune.
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.crypto_universe import load_panel

COST_BPS = 25.0          # Binance spot 10 bps/side + ~5 bps spread
REBAL = 7                # weekly — crypto moves faster than equities
DECILE = 0.10
MIN_NAMES = 8


# ── factors ────────────────────────────────────────────────────────────────
def f_mom(closes, lookback, skip=0):
    return closes.shift(skip) / closes.shift(lookback) - 1.0


def f_ctrend(closes, horizons=(7, 14, 21, 30, 60, 90, 120, 180)):
    """Fieberg et al: aggregate normalised trend across many horizons, not one."""
    parts = []
    for h in horizons:
        r = closes / closes.shift(h) - 1.0
        mu, sd = r.mean(axis=1), r.std(axis=1).replace(0, np.nan)
        parts.append(r.sub(mu, axis=0).div(sd, axis=0))
    return sum(parts) / len(parts)


def f_volmom(closes, lookback=30, vol_win=30):
    """Grobys et al: momentum scaled by its own volatility to tame crash risk."""
    mom = closes / closes.shift(lookback) - 1.0
    vol = closes.pct_change(fill_method=None).rolling(vol_win).std()
    return mom / vol.replace(0, np.nan)


def f_network_momentum(closes, train_win=180, rebal=REBAL, top_links=10, min_corr=0.05):
    """
    LEAD-LAG NETWORK MOMENTUM — the compute-limited idea.

    For each rebalance date, using ONLY the preceding `train_win` bars:
        L[i][j] = corr( ret_i shifted by 1 , ret_j )     # does i LEAD j?
    Keep j's strongest `top_links` leaders, then predict j by the weighted recent return of
    those leaders. No future data enters L or the prediction.
    """
    rets = closes.pct_change(fill_method=None)
    out = pd.DataFrame(np.nan, index=closes.index, columns=closes.columns)
    n = len(closes)
    for i in range(train_win + 1, n, rebal):
        win = rets.iloc[i - train_win:i]
        win = win.dropna(axis=1, thresh=int(train_win * 0.8))
        if win.shape[1] < 20:
            continue
        lead = win.shift(1).iloc[1:]                     # leaders at t-1
        follow = win.iloc[1:]                            # followers at t
        L = lead.apply(lambda col: follow.corrwith(col))  # cols=leader, rows=follower
        L = L.replace([np.inf, -np.inf], np.nan).fillna(0.0)
        np.fill_diagonal(L.values, 0.0)                  # a coin cannot lead itself

        recent = rets.iloc[i - 1][L.columns]             # leaders' most recent return
        scores = {}
        for follower in L.index:
            w = L.loc[follower]
            w = w[w.abs() >= min_corr]
            if w.empty:
                continue
            w = w.reindex(w.abs().sort_values(ascending=False).index[:top_links])
            r = recent.reindex(w.index)
            ok = r.notna() & w.notna()
            if ok.sum() < 3:
                continue
            scores[follower] = float((w[ok] * r[ok]).sum() / w[ok].abs().sum())
        for sym, v in scores.items():
            out.iloc[i, out.columns.get_loc(sym)] = v
    # Forward-fill: a score computed at bar i uses only data BEFORE i, so carrying it to
    # subsequent bars leaks nothing. Without this the network's sparse grid (train_win+1+k*rebal)
    # need not intersect backtest()'s grid, and every period silently drops — which is exactly
    # what happened on the first run.
    return out.ffill(limit=rebal)


# ── engine ─────────────────────────────────────────────────────────────────
def backtest(panels, score, rebal=REBAL, decile=DECILE, cost_bps=COST_BPS,
             min_names=MIN_NAMES, start=200):
    opens, closes = panels["open"], panels["close"]
    qv = panels["quote_vol"].rolling(30).mean()
    dates = closes.index
    recs, prev = [], set()
    for i in range(start, len(dates) - rebal - 2, rebal):
        s = score.iloc[i].dropna()
        liq = qv.iloc[i]
        names = [x for x in s.index
                 if x in liq.index and liq[x] == liq[x] and liq[x] > 0
                 and closes.iloc[i].get(x) == closes.iloc[i].get(x)]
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
            for x in nm:
                a, b = ep.get(x), xp.get(x)
                if a and b and a == a and b == b and a > 0:
                    r.append(b / a - 1.0)
            return float(np.mean(r)) if r else None

        port, bench = pret(picks), pret(names)
        if port is None or bench is None:
            continue
        turn = len(set(picks) - prev) / max(1, len(picks))
        prev = set(picks)
        recs.append({"date": dates[i], "year": dates[i].year,
                     "excess_bps": (port - bench) * 10_000,
                     "cost_bps": turn * cost_bps, "turnover": turn, "k": k,
                     "n_elig": len(names)})
    return recs


def stat(recs, net=True, ppy=52):
    if len(recs) < 12:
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
        return f"  {label:<20} too few periods"
    v = "EDGE" if (s["t"] > 2 and s["median"] > 0) else ("skew" if s["mean"] > 0 else "no edge")
    return (f"  {label:<20} n={s['n']:>3}  mean {s['mean']:>7.1f}  MED {s['median']:>7.1f}  "
            f"t={s['t']:>5.2f}  hit {s['hit']:>5.1f}%  ann {s['ann']:>+7.1f}%  "
            f"Sh {s['sharpe']:>5.2f}  MDD {s['mdd']:>7.1f}%  {v}")


def main():
    panels = load_panel()
    closes = panels["close"]
    print(f"crypto panel: {closes.shape[1]} coins x {closes.shape[0]} days "
          f"({closes.index[0].date()} -> {closes.index[-1].date()})")
    print(f"weekly rebalance, top {DECILE:.0%}, cost {COST_BPS:.0f} bps round trip\n")

    factors = {
        "mom_7": f_mom(closes, 7),
        "mom_14": f_mom(closes, 14),
        "mom_30": f_mom(closes, 30),
        "mom_60": f_mom(closes, 60),
        "mom_90": f_mom(closes, 90),
        "rev_7": -f_mom(closes, 7),
        "ctrend": f_ctrend(closes),
        "volmom_30": f_volmom(closes, 30),
    }

    print("=" * 118)
    print("A — PUBLISHED CRYPTO FACTORS (long top decile vs equal-weight universe, net of cost)")
    print("=" * 118)
    results = {}
    for name, sc in factors.items():
        recs = backtest(panels, sc)
        results[name] = recs
        print(fmt(name, stat(recs)), flush=True)

    print("\n" + "=" * 118)
    print("B — LEAD-LAG NETWORK MOMENTUM (the compute-limited idea)")
    print("=" * 118)
    for tw, tl in ((90, 10), (180, 10), (180, 20), (365, 10)):
        sc = f_network_momentum(closes, train_win=tw, top_links=tl)
        recs = backtest(panels, sc, start=max(200, tw + 10))
        results[f"net_{tw}_{tl}"] = recs
        print(fmt(f"network {tw}d/{tl}lnk", stat(recs)), flush=True)

    print("\n" + "=" * 118)
    print("RANDOM NULL — must centre near zero or the harness is broken")
    print("=" * 118)
    ts = []
    for i in range(20):
        rnd = pd.DataFrame(np.random.default_rng(2000 + i).standard_normal(closes.shape),
                           index=closes.index, columns=closes.columns).where(closes.notna())
        st = stat(backtest(panels, rnd), net=False)
        if st:
            ts.append(st["t"])
    if ts:
        print(f"  random GROSS t: min {min(ts):+.2f}  median {statistics.median(ts):+.2f}  "
              f"max {max(ts):+.2f}")
        print(f"  centred? {'YES — sound' if abs(statistics.median(ts)) < 1.0 else 'NO'}")

    print("\n" + "=" * 118)
    print("VERDICT")
    print("=" * 118)
    good = {k: stat(v) for k, v in results.items()}
    good = {k: v for k, v in good.items() if v and v["t"] > 2 and v["median"] > 0}
    if not good:
        print("  Nothing clears t>2 with a positive median.")
    for k in sorted(good, key=lambda x: -good[x]["t"]):
        v = good[k]
        p = f" (beaten by {sum(1 for t in ts if t >= v['t'])}/{len(ts)} random)" if ts else ""
        print(f"  {k}: t={v['t']:.2f}  ann {v['ann']:+.1f}%  median {v['median']:+.1f}  "
              f"Sharpe {v['sharpe']:.2f}  MDD {v['mdd']:.1f}%{p}")


if __name__ == "__main__":
    main()
