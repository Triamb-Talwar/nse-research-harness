"""
Stress tests for the 52w-breakout candidate (2026-08-25).

backtest/breakout_test.py found: 20-day hold, ADV>=Rs200 Cr -> +125.0 bps gross, t=4.11,
net +73.3 after a 52 bps cost model. Unlike gap_fade, the edge STRENGTHENS under a liquidity
filter, so it is not an illiquidity artifact.

Three things still make it unproven, and this module tests each:

  1. REGIME CONCENTRATION. 2025 alone printed +439 bps (t=4.58) while 2022 printed -193 bps
     (t=-2.81). A jackknife (drop each year in turn) shows whether one year carries everything.
  2. OUTLIER DEPENDENCE. Hit rate is only 47-50%, so the positive mean comes from a right-skewed
     tail. Compare mean vs winsorized mean vs median; if winsorizing at the 5% tails kills it,
     the "edge" is a handful of lottery tickets, not a repeatable process.
  3. TREND REGIME. Breakouts failing in 2022 (a bear year) is economically sensible, not noise.
     Test an index-above-200DMA filter — a motivated regime gate, not a fitted parameter.

A candidate must survive ALL THREE before it earns a robustness-gate run.
"""
import sys, os, math, statistics
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

from backtest.daily_signals import load_daily
from backtest.breakout_test import build_index, COST_BPS

ADV_FLOOR = 200.0
HORIZON = 20


def collect(data, lookback=252, vol_mult=1.5, horizon=HORIZON):
    """Breakout triggers with the market's 200DMA regime state recorded at entry."""
    i_close, i_open = build_index(data)
    regime_ma = i_close.rolling(200).mean()
    rows = []
    for sym, df in data.items():
        roll_max = df["close"].rolling(lookback).max()
        avg_vol = df["volume"].rolling(20).mean()
        adv = df["close"].mul(df["volume"]).rolling(20).mean()
        hit = (df["close"] >= roll_max) & (df["volume"] > avg_vol * vol_mult)
        opens, closes = df["open"].values, df["close"].values
        idx = df.index
        for i in range(len(df) - 1):
            if not bool(hit.iloc[i]):
                continue
            j0 = i + 1
            j1 = j0 + horizon
            if j1 >= len(df):
                continue
            entry = opens[j0]
            if not entry or entry != entry:
                continue
            try:
                m_entry = float(i_open.loc[idx[j0]])
                m_exit = float(i_close.iloc[j1])
                lvl = float(i_close.iloc[j0 - 1]) if j0 > 0 else float("nan")
                ma = float(regime_ma.iloc[j0 - 1]) if j0 > 0 else float("nan")
            except Exception:
                continue
            if not m_entry or m_entry != m_entry:
                continue
            a = float(adv.iloc[i]) / 1e7 if adv.iloc[i] == adv.iloc[i] else float("nan")
            rows.append({
                "year": idx[j0].year, "symbol": sym, "adv_cr": a,
                "bps": ((closes[j1] / entry - 1.0) - (m_exit / m_entry - 1.0)) * 10_000,
                "uptrend": (lvl > ma) if (lvl == lvl and ma == ma) else None,
            })
    return rows


def _stats(vals):
    if len(vals) < 30:
        return None
    n = len(vals); mean = statistics.mean(vals)
    sd = statistics.pstdev(vals) or 1e-9
    return {"n": n, "mean": mean, "t": mean / (sd / math.sqrt(n)),
            "hit": sum(1 for v in vals if v > 0) / n * 100,
            "median": statistics.median(vals)}


def _winsorize(vals, pct=5):
    s = sorted(vals)
    k = max(1, int(len(s) * pct / 100))
    lo, hi = s[k], s[-k - 1]
    return [min(max(v, lo), hi) for v in vals]


def _fmt(label, s, cost=COST_BPS):
    if not s:
        return f"  {label:<26} n<30 — inconclusive"
    net = s["mean"] - cost
    tag = "EDGE" if (net > 0 and s["t"] > 2) else ("thin" if net > 0 else "no edge")
    return (f"  {label:<26} n={s['n']:>5,}  mean {s['mean']:>7.1f}  med {s['median']:>7.1f}  "
            f"t={s['t']:>6.2f}  hit {s['hit']:>5.1f}%  NET {net:>+7.1f}  {tag}")


def main():
    from config import TRADING_UNIVERSE
    data = load_daily(list(dict.fromkeys(TRADING_UNIVERSE)), years=5)
    rows = [r for r in collect(data)
            if r["adv_cr"] == r["adv_cr"] and r["adv_cr"] >= ADV_FLOOR]
    vals = [r["bps"] for r in rows]
    print(f"52w breakout | {HORIZON}d hold | ADV >= Rs{ADV_FLOOR:.0f} Cr | n={len(rows):,}")
    print(f"cost model {COST_BPS:.0f} bps\n")
    print(_fmt("BASELINE (all years)", _stats(vals)))

    print("\n" + "=" * 92)
    print("TEST 1 — JACKKNIFE: drop each year in turn. Does one year carry the result?")
    print("=" * 92)
    years = sorted({r["year"] for r in rows})
    for yr in years:
        sub = [r["bps"] for r in rows if r["year"] != yr]
        print(_fmt(f"excluding {yr}", _stats(sub)))

    print("\n" + "=" * 92)
    print("TEST 2 — OUTLIER DEPENDENCE. If winsorizing kills it, it's lottery tickets.")
    print("=" * 92)
    print(_fmt("raw", _stats(vals)))
    for pct in (1, 5, 10):
        print(_fmt(f"winsorized {pct}% tails", _stats(_winsorize(vals, pct))))
    top = sorted(vals, reverse=True)
    for k in (5, 10, 25):
        print(_fmt(f"drop top {k} winners", _stats(sorted(vals)[:-k])))

    print("\n" + "=" * 92)
    print("TEST 3 — TREND REGIME (index vs its own 200DMA at entry)")
    print("=" * 92)
    for flag, label in ((True, "market ABOVE 200DMA"), (False, "market BELOW 200DMA")):
        sub = [r["bps"] for r in rows if r["uptrend"] is flag]
        print(_fmt(label, _stats(sub)))

    print("\n" + "=" * 92)
    print("COMBINED: uptrend-only, jackknifed by year")
    print("=" * 92)
    up = [r for r in rows if r["uptrend"] is True]
    print(_fmt("uptrend-only baseline", _stats([r["bps"] for r in up])))
    for yr in sorted({r["year"] for r in up}):
        sub = [r["bps"] for r in up if r["year"] != yr]
        print(_fmt(f"  excluding {yr}", _stats(sub)))

    print("\nPASS = survives all three: no single year carries it, survives winsorizing,")
    print("and the regime split is economically coherent.")


if __name__ == "__main__":
    main()
