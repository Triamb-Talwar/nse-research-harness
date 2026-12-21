"""
Focused study of the ONE signal that showed real information (2026-08-25).

Background: backtest/daily_signals.py found gap_fade at +46.2 bps / t=8.23 / n=5,877 over 5y,
with a clean monotonic decay by horizon (46.2 -> 37.8 -> 34.4 -> 34.7 -> 24.7). That decay
pattern is the fingerprint of a genuine mean-reversion effect rather than a mined artifact.

This module asks the four questions that decide whether it is tradeable:

  1. SAME-DAY EXIT. Entering at the gap open and exiting at that day's CLOSE is an intraday
     MIS trade (23 bps), not an overnight delivery trade (41.7 bps). Nearly halving the cost
     bar matters more than any parameter tweak.
  2. THRESHOLD. Does a bigger gap fade harder? (Bigger edge per trade, fewer trades.)
  3. YEAR-BY-YEAR STABILITY. The single most important check. A pooled t-stat can be produced
     entirely by one regime (e.g. a COVID-era volatility spike). A real effect shows up in
     most years independently.
  4. DIRECTION. Do gap-ups and gap-downs behave symmetrically? Shorting has borrow/uptick
     frictions, so a long-only (gap-down fade) variant may be the practical one.

All costs are gross-excess-return based; compare to the printed cost bars.
"""
import sys, os, math, statistics
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

from backtest.daily_signals import load_daily, _market_curve, market_open_close

INTRADAY_BAR_BPS = 23.0     # MIS round trip on a Rs50k position
DELIVERY_BAR_BPS = 41.7     # CNC round trip on a Rs50k position


def _stats(vals):
    if len(vals) < 30:
        return None
    n = len(vals)
    mean = statistics.mean(vals)
    sd = statistics.pstdev(vals) or 1e-9
    return {"n": n, "mean": mean, "t": mean / (sd / math.sqrt(n)),
            "hit": sum(1 for v in vals if v > 0) / n * 100}


def collect(data, threshold=0.02, side_filter=None):
    """
    Yield per-trade excess-return records for gap fades.

    exit_same_day : open[t] -> close[t]      (intraday MIS, 23 bps)
    exit_next_day : open[t] -> close[t+1]    (overnight CNC, 41.7 bps)
    """
    mkt = _market_curve(data).fillna(0)
    mkt_cum = (1 + mkt).cumprod()
    mkt_oc = market_open_close(data)   # same-session open->close benchmark (see below)
    rows = []
    for sym, df in data.items():
        gap = df["open"] / df["close"].shift(1) - 1.0
        opens, closes = df["open"].values, df["close"].values
        for i, (dt, g) in enumerate(zip(df.index, gap.values)):
            if pd.isna(g) or abs(g) < threshold:
                continue
            side = "SHORT" if g > 0 else "LONG"
            if side_filter and side != side_filter:
                continue
            sign = 1.0 if side == "LONG" else -1.0
            entry = opens[i]
            if not entry or pd.isna(entry):
                continue
            try:
                m_i = mkt_cum.iloc[i]
            except Exception:
                continue
            rec = {"date": dt, "symbol": sym, "side": side, "gap": g * 100, "year": dt.year}
            same = (closes[i] / entry - 1.0)
            # BUGFIX 2026-08-25: this previously computed mkt_cum[i]/mkt_cum[i]-1, i.e. exactly
            # zero — the same-day figures were never market-adjusted. An open->close trade must
            # be benchmarked against the universe's open->close move on that same session.
            try:
                mret = float(mkt_oc.loc[dt])
                if mret != mret:
                    mret = 0.0
            except Exception:
                mret = 0.0
            rec["same_day"] = sign * (same - mret) * 10_000
            if i + 1 < len(df):
                nxt = (closes[i + 1] / entry - 1.0)
                # open[t] -> close[t+1] spans this session's open->close plus the next
                # session's close->close, so the benchmark must span the same two legs.
                try:
                    leg1 = float(mkt_oc.loc[dt])
                    leg1 = 0.0 if leg1 != leg1 else leg1
                    leg2 = float(mkt_cum.iloc[i + 1] / mkt_cum.iloc[i] - 1.0)
                    mret2 = (1 + leg1) * (1 + leg2) - 1.0
                except Exception:
                    mret2 = 0.0
                rec["next_day"] = sign * (nxt - mret2) * 10_000
            rows.append(rec)
    return rows


def _line(label, s, bar):
    if not s:
        return f"  {label:<24} insufficient sample"
    net = s["mean"] - bar
    verdict = "TRADEABLE" if (net > 0 and abs(s["t"]) > 2) else ("thin" if net > 0 else "below cost")
    return (f"  {label:<24} n={s['n']:>6,}  {s['mean']:>7.1f} bps  t={s['t']:>6.2f}  "
            f"hit {s['hit']:>5.1f}%  NET {net:>+7.1f}  {verdict}")


def main():
    from config import TRADING_UNIVERSE
    universe = list(dict.fromkeys(TRADING_UNIVERSE))
    print(f"loading {len(universe)} symbols, 5y daily bars...", flush=True)
    data = load_daily(universe, years=5)
    print(f"loaded {len(data)} symbols\n", flush=True)

    # ── Q1 + Q2: same-day vs overnight exit, across gap thresholds ──────────
    print("=" * 96)
    print("Q1/Q2 — EXIT TIMING x GAP THRESHOLD")
    print(f"cost bars:  intraday(same-day exit) {INTRADAY_BAR_BPS} bps   |   "
          f"delivery(overnight) {DELIVERY_BAR_BPS} bps")
    print("=" * 96)
    all_rows = {}
    for thr in (0.02, 0.03, 0.04, 0.05):
        rows = collect(data, threshold=thr)
        all_rows[thr] = rows
        print(f"\ngap >= {thr*100:.0f}%")
        print(_line("same-day exit (MIS)", _stats([r["same_day"] for r in rows]), INTRADAY_BAR_BPS))
        print(_line("overnight exit (CNC)",
                    _stats([r["next_day"] for r in rows if "next_day" in r]), DELIVERY_BAR_BPS))

    # ── Q3: year-by-year stability — the check that matters most ───────────
    print("\n" + "=" * 96)
    print("Q3 — YEAR-BY-YEAR STABILITY (gap>=2%, same-day exit, intraday cost bar)")
    print("A real effect appears in MOST years independently. One dominant year = regime artifact.")
    print("=" * 96)
    by_year = defaultdict(list)
    for r in all_rows[0.02]:
        by_year[r["year"]].append(r["same_day"])
    pos_years = 0
    for yr in sorted(by_year):
        s = _stats(by_year[yr])
        if not s:
            print(f"  {yr}  insufficient sample")
            continue
        net = s["mean"] - INTRADAY_BAR_BPS
        if net > 0:
            pos_years += 1
        print(f"  {yr}  n={s['n']:>5,}  {s['mean']:>7.1f} bps  t={s['t']:>6.2f}  "
              f"hit {s['hit']:>5.1f}%  NET {net:>+7.1f}")
    print(f"\n  -> {pos_years} of {len(by_year)} years net-positive after intraday cost")

    # ── Q4: direction symmetry ─────────────────────────────────────────────
    print("\n" + "=" * 96)
    print("Q4 — DIRECTION (gap>=2%, same-day exit). Shorts carry borrow/uptick friction.")
    print("=" * 96)
    for side, label in (("LONG", "fade gap-DOWN (buy)"), ("SHORT", "fade gap-UP (sell)")):
        rows = [r for r in all_rows[0.02] if r["side"] == side]
        print(_line(label, _stats([r["same_day"] for r in rows]), INTRADAY_BAR_BPS))

    print("\nNOTE: gross excess return vs equal-weight universe, market-neutral, no lookahead.")
    print("Entry is the gap open itself (observable when traded). Next step for any survivor:")
    print("gate it through backtest/robustness.py before any paper forward-test.")


if __name__ == "__main__":
    main()
