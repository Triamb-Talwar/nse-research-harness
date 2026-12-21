"""
Cross-sectional factor engine — Phase 2 of the edge hunt (2026-08-25).

WHY THIS EXISTS — the structural mistake in Phase 1
    Every Phase-1 test measured SINGLE TRADES. That is the wrong unit for factor investing.
    52w_breakout died on exactly this: median trade +6.1 bps vs mean 125 bps, with 2% of trades
    carrying everything. A single trade has enormous idiosyncratic variance.

    A cross-sectional factor portfolio holds 12-25 names at once, so idiosyncratic risk largely
    cancels and what remains is the FACTOR SPREAD. The right question is not "does the median
    trade make money" but "does the median REBALANCE PERIOD beat the benchmark". A factor can
    have a negative median trade and a reliably positive median month.

    Phase 1 also only ever tested 20-day momentum. Cross-sectional momentum is documented at
    3-12 MONTH horizons (Jegadeesh & Titman). We never looked there. At a 3-month hold the
    ~52 bps cost is ~7% of the typical move, versus ~46% intraday — by far the most favourable
    cost structure available to a retail book.

METHOD (no lookahead, enforced structurally)
    - At each monthly rebalance date t, rank the universe using ONLY data with index <= t.
    - Buy the top-N names at the NEXT trading day's OPEN. Hold until the next rebalance's open.
    - Benchmark: the equal-weight universe over the IDENTICAL open-to-open window.
    - Excess = portfolio return - benchmark return, per period, in bps.
    - Cost: turnover-based. Each name entering or leaving pays a one-way leg; a full round trip
      is ~52 bps, so cost per period = turnover_fraction * 52 bps.

WHAT WOULD FALSIFY A POSITIVE RESULT
    - Median period excess <= 0 (then it is skew, not a process).
    - Result driven by one or two years (jackknife by year).
    - Edge that only survives with no liquidity floor (then it is an illiquidity premium).
    - Survivorship bias: TRADING_UNIVERSE is TODAY's surviving liquid names. This inflates any
      long-only result. Quantified as best we can, never fully removable with this data source.
"""
import sys, os, math, statistics
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

ROUND_TRIP_BPS = 52.0          # delivery on Rs50k + 0.10%/side slippage
ADV_FLOOR_CR = 200.0


# ── data ────────────────────────────────────────────────────────────────────
def load_panel(symbols, years=10):
    """Wide panels of open/close/volume, aligned on a common date index."""
    import yfinance as yf
    tickers = {s: (s if s.endswith(".NS") else f"{s}.NS") for s in symbols}
    raw = yf.download(list(tickers.values()), period=f"{years}y", interval="1d",
                      progress=False, auto_adjust=True, group_by="ticker", threads=True)
    o, c, v = {}, {}, {}
    for sym, tk in tickers.items():
        try:
            df = raw[tk]
        except Exception:
            continue
        df = df.rename(columns=str.lower)
        if not {"open", "close", "volume"} <= set(df.columns):
            continue
        if df["close"].dropna().shape[0] < 500:
            continue
        o[sym], c[sym], v[sym] = df["open"], df["close"], df["volume"]
    return pd.DataFrame(o), pd.DataFrame(c), pd.DataFrame(v)


# ── factors: each returns a DataFrame of scores aligned to closes ───────────
# All use only trailing data, so a value at row t is knowable at the close of t.

def f_momentum(closes, lookback, skip=21):
    """Return from t-lookback to t-skip. The skip avoids short-term reversal contaminating it."""
    return closes.shift(skip) / closes.shift(lookback) - 1.0


def f_lowvol(closes, window=252):
    """Negative trailing volatility — low-vol is the documented anomaly, so higher score = calmer."""
    return -closes.pct_change().rolling(window).std()


def f_zscore(df):
    """Cross-sectional z-score per row, so factors are comparable before combining."""
    mu = df.mean(axis=1)
    sd = df.std(axis=1).replace(0, np.nan)
    return df.sub(mu, axis=0).div(sd, axis=0)


FACTORS = {
    "mom_12_1":  lambda c: f_momentum(c, 252, 21),
    "mom_6_1":   lambda c: f_momentum(c, 126, 21),
    "mom_3_1":   lambda c: f_momentum(c, 63, 21),
    "mom_12_0":  lambda c: f_momentum(c, 252, 0),
    "mom_1_0":   lambda c: f_momentum(c, 21, 0),       # short-term: expect REVERSAL (negative)
    "lowvol":    lambda c: f_lowvol(c, 252),
}


# ── engine ──────────────────────────────────────────────────────────────────
def backtest(opens, closes, vols, score, top_n=15, rebal_days=21,
             adv_floor=ADV_FLOOR_CR, cost_bps=ROUND_TRIP_BPS):
    """
    Monthly-rebalanced long-only top-N portfolio vs the equal-weight universe.

    Returns per-period records. Entry and exit both use OPEN prices on the day AFTER the
    ranking date, so no price used in ranking is ever used as an execution price.
    """
    adv = (closes * vols).rolling(20).mean() / 1e7        # Rs Cr/day
    dates = closes.index
    # rebalance dates: every rebal_days bars, leaving room for one full holding period
    rebal_idx = list(range(252, len(dates) - rebal_days - 2, rebal_days))
    recs, prev_holdings = [], set()

    for k, i in enumerate(rebal_idx):
        rank_date = dates[i]
        j_entry = i + 1                                   # execute at NEXT open
        j_exit = min(i + 1 + rebal_days, len(dates) - 1)
        if j_exit <= j_entry:
            continue

        s = score.iloc[i].dropna()
        liq = adv.iloc[i]
        eligible = [sym for sym in s.index
                    if sym in liq.index and liq[sym] == liq[sym] and liq[sym] >= adv_floor]
        if len(eligible) < top_n * 2:
            continue
        s = s[eligible].sort_values(ascending=False)
        holdings = list(s.head(top_n).index)

        entry_px = opens.iloc[j_entry]
        exit_px = opens.iloc[j_exit]

        def pret(names):
            r = []
            for sym in names:
                a, b = entry_px.get(sym), exit_px.get(sym)
                if a and b and a == a and b == b and a > 0:
                    r.append(b / a - 1.0)
            return float(np.mean(r)) if r else None

        port = pret(holdings)
        bench = pret(eligible)                            # equal-weight eligible universe
        if port is None or bench is None:
            continue

        turnover = len(set(holdings) - prev_holdings) / max(1, top_n)
        prev_holdings = set(holdings)
        recs.append({
            "date": rank_date, "year": rank_date.year,
            "excess_bps": (port - bench) * 10_000,
            "cost_bps": turnover * cost_bps,
            "port_bps": port * 10_000, "bench_bps": bench * 10_000,
            "turnover": turnover, "n_eligible": len(eligible),
        })
    return recs


def summarize(recs, net=True):
    if len(recs) < 12:
        return None
    vals = [r["excess_bps"] - (r["cost_bps"] if net else 0.0) for r in recs]
    n = len(vals); mean = statistics.mean(vals)
    sd = statistics.pstdev(vals) or 1e-9
    eq = 0.0; peak = 0.0; mdd = 0.0
    for v in vals:
        eq += v; peak = max(peak, eq); mdd = min(mdd, eq - peak)
    return {"n": n, "mean": mean, "median": statistics.median(vals),
            "t": mean / (sd / math.sqrt(n)),
            "hit": sum(1 for v in vals if v > 0) / n * 100,
            "sd": sd, "mdd": mdd, "total": eq,
            "sharpe_ann": (mean / sd) * math.sqrt(12) if sd else 0.0}


def fmt(label, s):
    if not s:
        return f"  {label:<16} too few periods"
    verdict = "EDGE" if (s["median"] > 0 and s["t"] > 2) else (
              "skew-only" if s["mean"] > 0 and s["t"] > 2 else "no edge")
    return (f"  {label:<16} n={s['n']:>3}  mean {s['mean']:>7.1f}  MEDIAN {s['median']:>7.1f}  "
            f"t={s['t']:>5.2f}  hit {s['hit']:>5.1f}%  Sh {s['sharpe_ann']:>5.2f}  "
            f"MDD {s['mdd']:>8.0f}  tot {s['total']:>8.0f}  {verdict}")


def main():
    from config import TRADING_UNIVERSE
    syms = list(dict.fromkeys(TRADING_UNIVERSE))
    print(f"loading {len(syms)} symbols, 10y daily...", flush=True)
    opens, closes, vols = load_panel(syms, years=10)
    print(f"panel: {closes.shape[1]} symbols x {closes.shape[0]} days "
          f"({closes.index[0].date()} -> {closes.index[-1].date()})\n", flush=True)
    print(f"long-only top-N vs equal-weight eligible universe | ADV floor Rs{ADV_FLOOR_CR:.0f} Cr "
          f"| cost {ROUND_TRIP_BPS:.0f} bps round trip, turnover-weighted")
    print("EDGE requires MEDIAN period excess > 0 AND t > 2 (not just a positive mean).\n")

    results = {}
    print("=" * 118)
    print("FACTORS — monthly rebalance, top 15, NET of turnover cost")
    print("=" * 118)
    for name, fn in FACTORS.items():
        score = fn(closes)
        recs = backtest(opens, closes, vols, score)
        results[name] = recs
        print(fmt(name, summarize(recs)), flush=True)

    print("\n" + "=" * 118)
    print("COMBINED: quality-momentum composite (z(mom_12_1) + z(lowvol))")
    print("=" * 118)
    combo = f_zscore(f_momentum(closes, 252, 21)) + f_zscore(f_lowvol(closes, 252))
    recs_combo = backtest(opens, closes, vols, combo)
    results["combo_mom_lowvol"] = recs_combo
    print(fmt("mom+lowvol", summarize(recs_combo)))

    # pick the best by MEDIAN, then stress it
    best_name = max(results, key=lambda k: (summarize(results[k]) or {"median": -9e9})["median"])
    best = results[best_name]
    print(f"\nbest by MEDIAN: {best_name}")

    print("\n" + "=" * 118)
    print(f"STRESS — {best_name}")
    print("=" * 118)
    print(fmt("gross (no cost)", summarize(best, net=False)))
    print(fmt("net", summarize(best)))

    print("\n  jackknife by year (drop one year at a time, net):")
    years = sorted({r["year"] for r in best})
    for yr in years:
        print(fmt(f"  ex-{yr}", summarize([r for r in best if r["year"] != yr])))

    print("\n  year by year (net):")
    for yr in years:
        print(fmt(f"  {yr}", summarize([r for r in best if r["year"] == yr])))

    print("\n" + "=" * 118)
    print(f"PORTFOLIO SIZE sensitivity — {best_name} (net)")
    print("=" * 118)
    score = (f_zscore(f_momentum(closes, 252, 21)) + f_zscore(f_lowvol(closes, 252))
             if best_name == "combo_mom_lowvol" else FACTORS[best_name](closes))
    for n_top in (5, 10, 15, 20, 25):
        print(fmt(f"top {n_top}", summarize(backtest(opens, closes, vols, score, top_n=n_top))))

    print("\n" + "=" * 118)
    print(f"HOLDING PERIOD sensitivity — {best_name} (net)")
    print("=" * 118)
    for rb in (21, 42, 63, 126):
        print(fmt(f"{rb}d rebal", summarize(backtest(opens, closes, vols, score, rebal_days=rb))))

    print("\n" + "=" * 118)
    print(f"LIQUIDITY FLOOR sensitivity — {best_name} (net). Killed gap_fade; does it kill this?")
    print("=" * 118)
    for floor in (0, 100, 200, 400):
        print(fmt(f"ADV>={floor}Cr", summarize(backtest(opens, closes, vols, score, adv_floor=floor))))

    print("\nCAVEAT: TRADING_UNIVERSE is TODAY's surviving liquid names — survivorship bias")
    print("inflates any long-only result here and cannot be removed with this data source.")


if __name__ == "__main__":
    main()
