"""
Does a TRAILING exit rescue the 52w-breakout candidate? (2026-08-25)

breakout_stress.py verdict: the signal passes jackknife and regime tests but FAILS on outliers —
median trade +6.1 bps vs mean 125.0, and dropping the top 2% of trades kills it. A fixed 20-day
exit cannot harvest a fat tail: it closes winners early and holds losers the full 20 days.

The standard, economically-motivated fix for a positive-skew strategy is to let winners run and
cut losers fast. This module tests three trailing exits against the fixed-20d baseline:

    fixed_20         exit at close of day 20 (the current baseline)
    ema20            exit on first close below the 20-EMA
    atr_trail_3      chandelier: exit when close < (highest close since entry - 3*ATR14)
    atr_trail_2      tighter chandelier, 2*ATR14

THE TEST THAT MATTERS
    Not the mean — the MEDIAN. If a trailing exit lifts the median trade above the cost bar,
    the strategy stops being a lottery ticket and becomes a process. If the median stays below
    cost, close this candidate the way gap_fade was closed.

Exits are evaluated bar-by-bar from data available at that bar. Max hold caps runaway holds.
"""
import sys, os, math, statistics
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

from backtest.daily_signals import load_daily
from backtest.breakout_test import build_index

ADV_FLOOR = 200.0
MAX_HOLD = 60
# Cost: entry+exit delivery on a Rs50k position, plus 0.10%/side slippage.
COST_BPS = 31.7 + 0.0010 * 2 * 10_000


def _atr(df, n=14):
    h, l, c = df["high"], df["low"], df["close"].shift(1)
    tr = pd.concat([h - l, (h - c).abs(), (l - c).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def collect(data, lookback=252, vol_mult=1.5):
    i_close, i_open = build_index(data)
    regime_ma = i_close.rolling(200).mean()
    rows = []
    for sym, df in data.items():
        roll_max = df["close"].rolling(lookback).max()
        avg_vol = df["volume"].rolling(20).mean()
        adv = df["close"].mul(df["volume"]).rolling(20).mean()
        atr = _atr(df)
        ema20 = df["close"].ewm(span=20, adjust=False).mean()
        hit = (df["close"] >= roll_max) & (df["volume"] > avg_vol * vol_mult)
        opens, closes = df["open"].values, df["close"].values
        ema_v, atr_v = ema20.values, atr.values
        idx = df.index
        n = len(df)
        for i in range(n - 1):
            if not bool(hit.iloc[i]):
                continue
            j0 = i + 1
            if j0 >= n:
                continue
            entry = opens[j0]
            if not entry or entry != entry:
                continue
            a = float(adv.iloc[i]) / 1e7 if adv.iloc[i] == adv.iloc[i] else float("nan")
            if a != a or a < ADV_FLOOR:
                continue
            try:
                m_entry = float(i_open.loc[idx[j0]])
                lvl = float(i_close.iloc[j0 - 1]); ma = float(regime_ma.iloc[j0 - 1])
            except Exception:
                continue
            if not m_entry or m_entry != m_entry:
                continue

            rec = {"year": idx[j0].year, "symbol": sym,
                   "uptrend": (lvl > ma) if (lvl == lvl and ma == ma) else None}

            def excess(j1):
                try:
                    return ((closes[j1] / entry - 1.0) -
                            (float(i_close.iloc[j1]) / m_entry - 1.0)) * 10_000
                except Exception:
                    return None

            # fixed 20-day
            if j0 + 20 < n:
                v = excess(j0 + 20)
                if v is not None:
                    rec["fixed_20"] = v

            # trailing variants
            peak = closes[j0]
            exits = {"ema20": None, "atr_trail_3": None, "atr_trail_2": None}
            for k in range(j0, min(j0 + MAX_HOLD, n)):
                c = closes[k]
                peak = max(peak, c)
                if exits["ema20"] is None and k > j0 and ema_v[k] == ema_v[k] and c < ema_v[k]:
                    exits["ema20"] = k
                av = atr_v[k]
                if av == av:
                    if exits["atr_trail_3"] is None and k > j0 and c < peak - 3 * av:
                        exits["atr_trail_3"] = k
                    if exits["atr_trail_2"] is None and k > j0 and c < peak - 2 * av:
                        exits["atr_trail_2"] = k
                if all(v is not None for v in exits.values()):
                    break
            last = min(j0 + MAX_HOLD - 1, n - 1)
            for name, k in exits.items():
                kk = k if k is not None else last
                v = excess(kk)
                if v is not None:
                    rec[name] = v
                    rec[name + "_days"] = kk - j0
            rows.append(rec)
    return rows


def _stats(vals):
    if len(vals) < 30:
        return None
    n = len(vals); mean = statistics.mean(vals)
    sd = statistics.pstdev(vals) or 1e-9
    return {"n": n, "mean": mean, "median": statistics.median(vals),
            "t": mean / (sd / math.sqrt(n)),
            "hit": sum(1 for v in vals if v > 0) / n * 100}


def _fmt(label, s, extra=""):
    if not s:
        return f"  {label:<20} n<30 — inconclusive"
    net_mean = s["mean"] - COST_BPS
    net_med = s["median"] - COST_BPS
    verdict = "PROCESS" if net_med > 0 else ("lottery" if net_mean > 0 else "no edge")
    return (f"  {label:<20} n={s['n']:>5,}  mean {s['mean']:>7.1f} (net {net_mean:>+7.1f})  "
            f"MEDIAN {s['median']:>7.1f} (net {net_med:>+7.1f})  t={s['t']:>5.2f}  "
            f"hit {s['hit']:>5.1f}%{extra}  {verdict}")


def main():
    from config import TRADING_UNIVERSE
    data = load_daily(list(dict.fromkeys(TRADING_UNIVERSE)), years=5)
    rows = collect(data)
    print(f"52w breakout | ADV >= Rs{ADV_FLOOR:.0f} Cr | n={len(rows):,} | cost {COST_BPS:.0f} bps")
    print("KEY QUESTION: does any exit lift the MEDIAN above cost? mean alone = lottery ticket.\n")

    print("=" * 116)
    print("EXIT RULE COMPARISON (all triggers)")
    print("=" * 116)
    for name in ("fixed_20", "ema20", "atr_trail_3", "atr_trail_2"):
        vals = [r[name] for r in rows if name in r]
        days = [r[name + "_days"] for r in rows if name + "_days" in r]
        extra = f"  hold~{statistics.median(days):.0f}d" if days else ""
        print(_fmt(name, _stats(vals), extra))

    print("\n" + "=" * 116)
    print("UPTREND ONLY (index above its 200DMA at entry)")
    print("=" * 116)
    up = [r for r in rows if r["uptrend"] is True]
    for name in ("fixed_20", "ema20", "atr_trail_3", "atr_trail_2"):
        vals = [r[name] for r in up if name in r]
        print(_fmt(name, _stats(vals)))

    print("\n" + "=" * 116)
    print("OUTLIER ROBUSTNESS of the BEST trailing rule — drop top winners")
    print("=" * 116)
    best = max(("ema20", "atr_trail_3", "atr_trail_2"),
               key=lambda nm: (_stats([r[nm] for r in rows if nm in r]) or {"median": -9e9})["median"])
    vals = sorted([r[best] for r in rows if r[best] is not None and best in r])
    print(f"  best-by-median rule: {best}")
    print(_fmt("  raw", _stats(vals)))
    for k in (5, 10, 25):
        print(_fmt(f"  drop top {k}", _stats(vals[:-k])))

    print("\nDECISION RULE: median net > 0 -> real process, proceed to robustness gates.")
    print("median net < 0 but mean net > 0 -> still a lottery ticket; do not trade at Rs50k.")


if __name__ == "__main__":
    main()
