"""
The decisive practical test for gap-fade (2026-08-25).

backtest/gap_fade_candidate.py found the edge decays monotonically with liquidity and vanished
in the top ADV quartile (21.7 bps, t=0.62) — but that cell held only n=145, far too small to
conclude anything. If the edge lives only in illiquid names, it is not tradeable: those are
exactly the names where real opening slippage is worst and where survivorship bias bites hardest.

This module settles it by widening the sample: lower gap thresholds (more triggers) crossed with
an explicit ADV floor, so each liquid cell has enough n to be conclusive either way.

Read the ADV floor as "only names I could actually put Rs50k into at the open without moving it".
"""
import sys, os, math, statistics
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

from backtest.daily_signals import load_daily, market_open_close

FIXED_COST_BPS = 13.0          # 23 bps intraday bar minus the 10 bps slippage it assumed
SLIP_PER_SIDE = 0.0010         # pessimistic 0.10%/side at the open
COST_BPS = FIXED_COST_BPS + SLIP_PER_SIDE * 2 * 10_000


def _stats(vals):
    if len(vals) < 30:
        return None
    n = len(vals); mean = statistics.mean(vals)
    sd = statistics.pstdev(vals) or 1e-9
    return {"n": n, "mean": mean, "t": mean / (sd / math.sqrt(n)),
            "hit": sum(1 for v in vals if v > 0) / n * 100}


def collect_all(data):
    """One pass: every gap >=1.5%, tagged with size, direction, ADV and year."""
    mkt_oc = market_open_close(data)
    rows = []
    for sym, df in data.items():
        gap = (df["open"] / df["close"].shift(1) - 1.0).values
        opens, closes = df["open"].values, df["close"].values
        adv = df["close"].mul(df["volume"]).rolling(20).mean().values
        idx = df.index
        for i in range(len(df)):
            g = gap[i]
            if g != g or abs(g) < 0.015:
                continue
            entry = opens[i]
            if not entry or entry != entry:
                continue
            try:
                m = float(mkt_oc.loc[idx[i]])
                m = 0.0 if m != m else m
            except Exception:
                m = 0.0
            sign = 1.0 if g < 0 else -1.0          # fade: buy gap-downs, sell gap-ups
            rows.append({
                "year": idx[i].year, "symbol": sym, "gap": abs(g) * 100,
                "side": "LONG" if g < 0 else "SHORT",
                "adv_cr": (adv[i] / 1e7) if i < len(adv) and adv[i] == adv[i] else float("nan"),
                "bps": sign * ((closes[i] / entry - 1.0) - m) * 10_000,
            })
    return rows


def _fmt(label, s):
    if not s:
        return f"  {label:<30} n<30 — inconclusive"
    net = s["mean"] - COST_BPS
    tag = "EDGE" if (net > 0 and s["t"] > 2) else ("thin" if net > 0 else "no edge")
    return (f"  {label:<30} n={s['n']:>5,}  {s['mean']:>7.1f} bps  t={s['t']:>6.2f}  "
            f"hit {s['hit']:>5.1f}%  NET {net:>+7.1f}  {tag}")


def main():
    from config import TRADING_UNIVERSE
    data = load_daily(list(dict.fromkeys(TRADING_UNIVERSE)), years=5)
    rows = collect_all(data)
    print(f"loaded {len(data)} symbols | {len(rows):,} raw gap events (>=1.5%)")
    print(f"cost model: {FIXED_COST_BPS:.0f} bps fixed + {SLIP_PER_SIDE*100:.2f}%/side "
          f"opening slippage = {COST_BPS:.0f} bps\n")

    print("=" * 100)
    print("LIQUIDITY FLOOR x GAP THRESHOLD  (both directions)")
    print("=" * 100)
    for floor in (0, 50, 100, 200, 400):
        print(f"\nADV >= Rs{floor} Cr/day")
        for thr in (1.5, 2.0, 3.0, 4.0):
            sub = [r["bps"] for r in rows
                   if r["gap"] >= thr and (r["adv_cr"] >= floor if r["adv_cr"] == r["adv_cr"] else False)]
            print(_fmt(f"gap >= {thr}%", _stats(sub)))

    print("\n" + "=" * 100)
    print("LIQUID-ONLY (ADV >= Rs200 Cr/day), BY DIRECTION")
    print("=" * 100)
    for side in ("LONG", "SHORT"):
        for thr in (1.5, 2.0, 3.0):
            sub = [r["bps"] for r in rows if r["side"] == side and r["gap"] >= thr
                   and r["adv_cr"] == r["adv_cr"] and r["adv_cr"] >= 200]
            lbl = ("fade gap-DOWN (buy)" if side == "LONG" else "fade gap-UP (sell)") + f" >={thr}%"
            print(_fmt(lbl, _stats(sub)))

    print("\n" + "=" * 100)
    print("LIQUID-ONLY (ADV >= Rs200 Cr, gap >= 2%), YEAR BY YEAR  — is it decaying?")
    print("=" * 100)
    by_year = defaultdict(list)
    for r in rows:
        if r["gap"] >= 2.0 and r["adv_cr"] == r["adv_cr"] and r["adv_cr"] >= 200:
            by_year[r["year"]].append(r["bps"])
    for yr in sorted(by_year):
        print(_fmt(str(yr), _stats(by_year[yr])))

    print("\nVERDICT RULE: an edge that only exists below the liquidity floor is not tradeable.")


if __name__ == "__main__":
    main()
