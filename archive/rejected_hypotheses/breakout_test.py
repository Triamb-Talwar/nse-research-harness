"""
Final Phase-1 candidate: 52-week-high breakout, 20-day hold (2026-08-25).

From backtest/daily_signals.py first pass: +51.0 bps, t=2.32, n=2,340 at a 20-day horizon —
the only survivor besides gap_fade, which has since been closed as an illiquidity effect.

That first-pass number used a mismatched benchmark (stock measured open[j0]->close[j1], market
measured close[j0]->close[j1]), so it silently credited the strategy with one session's market
open->close move. This module re-tests it correctly and applies the liquidity filter that killed
gap_fade.

CORRECT BENCHMARK
    Build an equal-weight index level series I, where
        I[i]      = index level at the CLOSE of day i
        I_open[i] = index level at the OPEN of day i = I[i-1] * (1 + mean market gap on day i)
    Then the benchmark for an open[j0] -> close[j1] trade is exactly  I[j1] / I_open[j0] - 1.

PASS BAR
    20-day hold is an overnight/delivery trade: 41.7 bps round trip on a Rs50k position,
    plus whatever slippage you assume. Must clear that with t > 2 AND survive an ADV floor.
"""
import sys, os, math, statistics
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

from backtest.daily_signals import load_daily

DELIVERY_FIXED_BPS = 31.7      # 41.7 bps delivery bar minus the 10 bps slippage it assumed
SLIP_PER_SIDE = 0.0010         # 0.10%/side; breakouts are entered at a normal open, not a gap
COST_BPS = DELIVERY_FIXED_BPS + SLIP_PER_SIDE * 2 * 10_000


def build_index(data):
    """Equal-weight index levels at each day's close, plus the level at each day's open."""
    closes = pd.DataFrame({s: df["close"] for s, df in data.items()})
    opens = pd.DataFrame({s: df["open"] for s, df in data.items()})
    cc = closes.pct_change().mean(axis=1).fillna(0.0)          # close->close
    gap = (opens / closes.shift(1) - 1.0).mean(axis=1).fillna(0.0)   # prev close->open
    i_close = (1 + cc).cumprod()
    i_open = i_close.shift(1).fillna(1.0) * (1 + gap)
    return i_close, i_open


def collect(data, vol_mult=1.5, lookback=252, horizons=(5, 10, 20, 40)):
    i_close, i_open = build_index(data)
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
            j0 = i + 1                      # enter next open — signal used close[i]
            if j0 >= len(df):
                continue
            entry = opens[j0]
            if not entry or entry != entry:
                continue
            try:
                m_entry = float(i_open.loc[idx[j0]])
            except Exception:
                continue
            if not m_entry or m_entry != m_entry:
                continue
            rec = {"year": idx[j0].year, "symbol": sym,
                   "adv_cr": float(adv.iloc[i]) / 1e7 if adv.iloc[i] == adv.iloc[i] else float("nan")}
            for h in horizons:
                j1 = j0 + h
                if j1 >= len(df):
                    continue
                try:
                    m_exit = float(i_close.iloc[j1])
                except Exception:
                    continue
                stock = closes[j1] / entry - 1.0
                mret = m_exit / m_entry - 1.0
                rec[h] = (stock - mret) * 10_000
            rows.append(rec)
    return rows


def _stats(vals):
    if len(vals) < 30:
        return None
    n = len(vals); mean = statistics.mean(vals)
    sd = statistics.pstdev(vals) or 1e-9
    return {"n": n, "mean": mean, "t": mean / (sd / math.sqrt(n)),
            "hit": sum(1 for v in vals if v > 0) / n * 100}


def _fmt(label, s, cost=COST_BPS):
    if not s:
        return f"  {label:<28} n<30 — inconclusive"
    net = s["mean"] - cost
    tag = "EDGE" if (net > 0 and s["t"] > 2) else ("thin" if net > 0 else "no edge")
    return (f"  {label:<28} n={s['n']:>5,}  {s['mean']:>7.1f} bps  t={s['t']:>6.2f}  "
            f"hit {s['hit']:>5.1f}%  NET {net:>+7.1f}  {tag}")


def main():
    from config import TRADING_UNIVERSE
    data = load_daily(list(dict.fromkeys(TRADING_UNIVERSE)), years=5)
    horizons = (5, 10, 20, 40)
    rows = collect(data, horizons=horizons)
    print(f"loaded {len(data)} symbols | {len(rows):,} breakout triggers "
          f"(~{len(rows)/5:.0f}/yr)")
    print(f"cost model: {DELIVERY_FIXED_BPS:.0f} bps delivery + {SLIP_PER_SIDE*100:.2f}%/side "
          f"= {COST_BPS:.0f} bps\n")

    print("=" * 96)
    print("HORIZON (corrected same-window benchmark, no liquidity floor)")
    print("=" * 96)
    for h in horizons:
        print(_fmt(f"{h}-day hold", _stats([r[h] for r in rows if h in r])))

    print("\n" + "=" * 96)
    print("LIQUIDITY FLOOR x HORIZON  — the filter that killed gap_fade")
    print("=" * 96)
    for floor in (0, 100, 200, 400):
        print(f"\nADV >= Rs{floor} Cr/day")
        for h in horizons:
            sub = [r[h] for r in rows
                   if h in r and r["adv_cr"] == r["adv_cr"] and r["adv_cr"] >= floor]
            print(_fmt(f"{h}-day hold", _stats(sub)))

    print("\n" + "=" * 96)
    print("YEAR BY YEAR (20-day hold, ADV >= Rs200 Cr)")
    print("=" * 96)
    by_year = defaultdict(list)
    for r in rows:
        if 20 in r and r["adv_cr"] == r["adv_cr"] and r["adv_cr"] >= 200:
            by_year[r["year"]].append(r[20])
    for yr in sorted(by_year):
        print(_fmt(str(yr), _stats(by_year[yr])))

    print("\nVERDICT RULE: must clear cost with t>2 AND survive the ADV floor AND hold up")
    print("across most years. gap_fade passed the first, failed the second.")


if __name__ == "__main__":
    main()
