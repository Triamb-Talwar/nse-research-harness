"""
The candidate strategy, isolated and stress-tested (2026-08-25).

    FADE GAP-DOWNS >= 4%, BUY AT THE OPEN, EXIT AT THAT DAY'S CLOSE (intraday MIS).

Chosen because, from backtest/gap_fade_study.py:
  - dose-response holds (bigger gap -> bigger fade -> higher hit rate), the fingerprint of a
    real effect rather than a mined one
  - breakeven slippage is 0.553%/side, ~4x realistic opening slippage on liquid names
  - long-only sidesteps borrow cost and uptick rules; the long side also tested stronger
  - ~1 trigger/day across the universe, matching this system's cadence

KNOWN BIAS — READ BEFORE TRUSTING ANY NUMBER HERE
    TRADING_UNIVERSE is TODAY's list of liquid names. Stocks that collapsed or delisted are
    absent. Fading gap-downs in companies that we already know survived is systematically
    easier than fading them in the true historical universe. This inflates the LONG side
    specifically — exactly the side this strategy trades. The liquidity/size split below is a
    partial probe: if the edge is concentrated in the smallest, least liquid names, treat the
    whole result as suspect.
"""
import sys, os, math, statistics
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

from backtest.daily_signals import load_daily, market_open_close

GAP_MIN = 0.04
FIXED_COST_BPS = 13.0          # 23 bps intraday bar minus the 10 bps slippage it assumed


def _stats(vals):
    if len(vals) < 30:
        return None
    n = len(vals); mean = statistics.mean(vals)
    sd = statistics.pstdev(vals) or 1e-9
    return {"n": n, "mean": mean, "t": mean / (sd / math.sqrt(n)),
            "hit": sum(1 for v in vals if v > 0) / n * 100,
            "sd": sd}


def collect(data, gap_min=GAP_MIN):
    mkt_oc = market_open_close(data)      # same-session open->close, the correct benchmark
    rows = []
    for sym, df in data.items():
        gap = df["open"] / df["close"].shift(1) - 1.0
        opens, closes, vols = df["open"].values, df["close"].values, df["volume"].values
        adv = df["close"].mul(df["volume"]).rolling(20).mean().values   # Rs turnover
        for i, g in enumerate(gap.values):
            if pd.isna(g) or g > -gap_min:      # LONG ONLY: fade gap-DOWNS
                continue
            entry = opens[i]
            if not entry or pd.isna(entry):
                continue
            ret = (closes[i] / entry - 1.0)
            # Benchmark: what the average stock did open->close on this SAME session.
            try:
                mret = float(mkt_oc.loc[df.index[i]])
                if mret != mret:
                    mret = 0.0
            except Exception:
                mret = 0.0
            rows.append({
                "date": df.index[i], "symbol": sym, "year": df.index[i].year,
                "gap_pct": g * 100, "excess_bps": (ret - mret) * 10_000,
                "adv": adv[i] if i < len(adv) else float("nan"),
            })
    return rows


def _line(label, s, cost):
    if not s:
        return f"  {label:<28} insufficient sample"
    net = s["mean"] - cost
    return (f"  {label:<28} n={s['n']:>5,}  {s['mean']:>7.1f} bps  t={s['t']:>6.2f}  "
            f"hit {s['hit']:>5.1f}%  NET {net:>+7.1f}")


def main():
    from config import TRADING_UNIVERSE
    universe = list(dict.fromkeys(TRADING_UNIVERSE))
    print(f"loading {len(universe)} symbols, 5y daily bars...", flush=True)
    data = load_daily(universe, years=5)
    rows = collect(data)
    print(f"loaded {len(data)} symbols | {len(rows):,} triggers "
          f"(~{len(rows)/5:.0f}/yr, ~{len(rows)/5/250:.1f}/day)\n", flush=True)

    base_cost = FIXED_COST_BPS + 0.10 * 2 * 100     # assume a pessimistic 0.10%/side at the open
    print("=" * 92)
    print(f"CANDIDATE: fade gap-downs >= {GAP_MIN*100:.0f}%, buy at open, exit same-day close")
    print(f"cost assumption: {FIXED_COST_BPS:.0f} bps fixed + 0.10%/side opening slippage "
          f"= {base_cost:.0f} bps")
    print("=" * 92)
    allv = [r["excess_bps"] for r in rows]
    print(_line("ALL triggers", _stats(allv), base_cost))

    print("\n-- year by year --")
    by_year = defaultdict(list)
    for r in rows:
        by_year[r["year"]].append(r["excess_bps"])
    pos = 0
    for yr in sorted(by_year):
        s = _stats(by_year[yr])
        if not s:
            print(f"  {yr}  n={len(by_year[yr]):>4}  insufficient sample")
            continue
        if s["mean"] - base_cost > 0:
            pos += 1
        print(_line(str(yr), s, base_cost))
    print(f"  -> {pos}/{len([y for y in by_year if _stats(by_year[y])])} years net-positive")

    print("\n-- SURVIVORSHIP PROBE: edge by liquidity quartile --")
    print("   (if the edge lives only in the smallest names, distrust it)")
    liq = [r for r in rows if r["adv"] == r["adv"]]
    liq.sort(key=lambda r: r["adv"])
    q = max(1, len(liq) // 4)
    for i, label in enumerate(["Q1 smallest ADV", "Q2", "Q3", "Q4 largest ADV"]):
        chunk = liq[i * q:(i + 1) * q] if i < 3 else liq[3 * q:]
        s = _stats([r["excess_bps"] for r in chunk])
        med_adv = statistics.median([r["adv"] for r in chunk]) / 1e7 if chunk else 0
        print(_line(f"{label} (~Rs{med_adv:.0f}Cr/d)", s, base_cost))

    print("\n-- gap-size buckets (dose-response check) --")
    for lo, hi in ((4, 5), (5, 7), (7, 10), (10, 100)):
        chunk = [r["excess_bps"] for r in rows if lo <= abs(r["gap_pct"]) < hi]
        print(_line(f"gap {lo}-{hi}%", _stats(chunk), base_cost))

    print("\nNEXT: gate through backtest/robustness.py, then paper forward-test at 2% sizing.")
    print("Do NOT skip the survivorship caveat in this module's docstring.")


if __name__ == "__main__":
    main()
