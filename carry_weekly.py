"""
WEEKLY FUNDING-CARRY HARNESS — paper trading for E1.

Run once a week, same day. Prints an execution sheet, logs it, and scores the previous week.

    .venv/Scripts/python.exe carry_weekly.py
    .venv/Scripts/python.exe carry_weekly.py --capital 100000 --buffer 0.50

STRATEGY (full detail in specs/E1_funding_carry.md)
    Long spot + short perpetual, equal notional, on the 10 coins with the highest trailing
    7-day mean funding rate. Delta-neutral: you collect the funding that crowded longs pay
    shorts. Verified t=6.02 after liquidation modelling, +6.9% on total capital, MDD -4.6%.

*** THE ONE RULE THAT MATTERS MOST — specs/E1_funding_carry.md 6.1.1 ***
    IF THE SHORT PERP IS LIQUIDATED, CLOSE THE SPOT LEG IMMEDIATELY.

    At the liquidation price the legs still cancel (the short lost exactly what the spot gained),
    so acting immediately reduces the loss to slippage plus a few days of forgone funding.
    Riding the now-unhedged long instead is catastrophic:

        managed (close spot)   t=6.02   MDD  -4.6%   worst  -127 bps
        unmanaged (ride it)    t=0.89   MDD -42.9%   worst -1759 bps

    Same strategy, same liquidations. The difference is the next few minutes, and it is worth
    5 t-stat points. WHEN THIS GOES LIVE THE RULE MUST BE AUTOMATED, NOT MANUAL.

CAPITAL
    Each coin needs spot notional N plus buffer x N of margin. At the recommended 50% buffer that
    is 1.5x N per coin, so deployable capital per coin = capital / (10 x 1.5).

STATE
    Appends to paper_carry_log.json. Re-running on the same day overwrites that day's entry.
"""
import argparse
import json
import math
import os
import statistics
import sys
from datetime import datetime, date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd

from data.crypto_universe import load_panel
from backtest.funding_alpha import load_funding_panel

BASE = Path(__file__).resolve().parent
LOG = BASE / "paper_carry_log.json"

N_NAMES = 10
LOOKBACK = 7
HOLD_DAYS = 7
DEFAULT_BUFFER = 0.50          # T1 recommendation
LEG_COST_BPS = 12.0
MAINT_MARGIN = 0.005
NEG_FUNDING_WARN_DAYS = 3      # 2022/2026 regime condition
MIN_QUOTE_VOL_USD = 5_000_000  # specs/E1 2.1 — carry gets BETTER in liquid coins; $300k was too thin


def load_log():
    if LOG.exists():
        try:
            return json.loads(LOG.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def save_log(entries):
    LOG.write_text(json.dumps(entries, indent=2, default=str), encoding="utf-8")


def score_previous(entries, fund, closes, highs):
    """Mark unscored entries to market: realised funding, and whether a liquidation would have hit."""
    scored = 0
    for e in entries:
        if e.get("scored") or "picks" not in e:
            continue
        try:
            entry_dt = pd.Timestamp(e["date"])
        except Exception:
            continue
        fut = fund.index[fund.index > entry_dt]
        if len(fut) < HOLD_DAYS:
            continue
        window = fut[:HOLD_DAYS]
        buffer_frac = e.get("buffer", DEFAULT_BUFFER)

        per_coin, liquidated = [], []
        for coin, ref in (e.get("prices") or {}).items():
            if coin not in fund.columns or not ref:
                continue
            f = fund.loc[window, coin].dropna()
            funding_bps = float(f.sum()) * 10_000 if len(f) else 0.0
            p_liq = float(ref) * (1.0 + buffer_frac - MAINT_MARGIN)
            hi = highs.loc[window, coin].dropna() if coin in highs.columns else pd.Series(dtype=float)
            breach = hi[hi >= p_liq]
            if len(breach):
                liquidated.append(coin)
                f_upto = f[f.index <= breach.index[0]]
                partial = float(f_upto.sum()) * 10_000 if len(f_upto) else 0.0
                per_coin.append(partial - 40.0)      # both legs closed, ~20 bps slippage each
            else:
                per_coin.append(funding_bps)
        if not per_coin:
            continue
        turn = e.get("turnover", 1.0)
        cost = turn * LEG_COST_BPS * 2
        e["realised"] = {
            "exit_date": str(window[-1].date()),
            "gross_bps": round(float(statistics.mean(per_coin)), 1),
            "cost_bps": round(cost, 1),
            "net_bps": round(float(statistics.mean(per_coin)) - cost, 1),
            "liquidated": liquidated,
            "n_liquidated": len(liquidated),
        }
        e["scored"] = True
        scored += 1
    return scored


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--capital", type=int, default=100_000, help="total INR deployed to carry")
    ap.add_argument("--names", type=int, default=N_NAMES)
    ap.add_argument("--buffer", type=float, default=DEFAULT_BUFFER,
                    help="margin buffer as a fraction of notional (T1 recommends 0.50)")
    ap.add_argument("--usdinr", type=float, default=88.0)
    ap.add_argument("--min-vol", type=float, default=MIN_QUOTE_VOL_USD,
                    help="30d mean quote volume floor in USD (spec 2.1 recommends 5e6)")
    args = ap.parse_args()

    print(f"WEEKLY FUNDING CARRY — {datetime.now():%Y-%m-%d %H:%M IST}")
    print(f"config: top {args.names} by trailing {LOOKBACK}d funding, {HOLD_DAYS}d hold, "
          f"margin buffer {args.buffer:.0%}\n")

    panels = load_panel()
    closes, highs = panels["close"], panels["high"]
    fund = load_funding_panel(list(closes.columns))
    common = [c for c in fund.columns if c in closes.columns]
    fund = fund[common].reindex(closes.index).ffill(limit=3)
    closes, highs = closes[common], highs[common]
    print(f"universe: {len(common)} coins, latest bar {closes.index[-1].date()}")

    entries = load_log()
    n = score_previous(entries, fund, closes, highs)
    if n:
        print(f"scored {n} previous entr{'y' if n == 1 else 'ies'}")

    # ── regime check ───────────────────────────────────────────────────────
    recent = fund.iloc[-NEG_FUNDING_WARN_DAYS:].median(axis=1)
    if (recent < 0).all():
        print("\n" + "!" * 78)
        print("  WARNING: universe-median funding has been NEGATIVE for "
              f"{NEG_FUNDING_WARN_DAYS}+ consecutive days.")
        print("  This is the 2022/2026 regime in which the strategy LOST money (t=-2.43, -2.07).")
        print("  Consider standing down until funding turns positive.")
        print("!" * 78)

    # ── rank ───────────────────────────────────────────────────────────────
    qv = panels["quote_vol"][common].rolling(30).mean()
    liq_now = qv.iloc[-1]
    trail = fund.iloc[-LOOKBACK:].mean().dropna()
    elig = [c for c in trail.index
            if closes.iloc[-1].get(c) == closes.iloc[-1].get(c)
            and liq_now.get(c) == liq_now.get(c) and liq_now.get(c, 0) >= args.min_vol]
    print(f"eligible after ${args.min_vol/1e6:.0f}M/day volume floor: {len(elig)} coins")
    if len(elig) < args.names * 2:
        print(f"ERROR: only {len(elig)} eligible coins, need {args.names*2}. Aborting.")
        return
    ranked = trail[elig].sort_values(ascending=False)
    picks = list(ranked.head(args.names).index)

    # capital per coin: spot notional N plus buffer*N margin
    per_coin_capital = args.capital / args.names
    notional = per_coin_capital / (1.0 + args.buffer)
    margin = notional * args.buffer
    usd = 1.0 / args.usdinr

    print(f"\ncapital Rs{args.capital:,} over {args.names} coins at {args.buffer:.0%} buffer")
    print(f"  per coin: spot notional Rs{notional:,.0f} (~${notional*usd:,.0f})  "
          f"+ margin Rs{margin:,.0f} (~${margin*usd:,.0f})")
    print(f"  liquidation price = entry x {1+args.buffer-MAINT_MARGIN:.2f}\n")

    print("=" * 96)
    print(f"{'#':>3}  {'COIN':<14}{'funding 7d':>12}{'ann':>9}{'spot Rs':>11}{'margin Rs':>11}"
          f"{'liq px':>12}")
    print("=" * 96)
    for i, coin in enumerate(picks, 1):
        rate = float(ranked[coin])
        px = float(closes.iloc[-1][coin])
        print(f"{i:>3}  {coin:<14}{rate*10000:>11.2f}b{rate*365*100:>8.1f}%"
              f"{notional:>11,.0f}{margin:>11,.0f}{px*(1+args.buffer-MAINT_MARGIN):>12,.4f}")
    print("=" * 96)
    print(f"  expected gross funding this week: "
          f"~{float(ranked.head(args.names).mean())*HOLD_DAYS*10000:.1f} bps")
    print(f"  modelled cost (both legs, full turnover): ~{LEG_COST_BPS*2:.0f} bps")

    prev = [e for e in entries if e.get("picks")]
    turnover = 1.0
    if prev:
        held = set(prev[-1]["picks"])
        new = [p for p in picks if p not in held]
        turnover = len(new) / max(1, len(picks))
        print(f"\n  vs last week: {len(new)} new, {len(held - set(picks))} dropped, "
              f"turnover {turnover*100:.0f}%")
        if new:
            print(f"    enter: {', '.join(new)}")
        if held - set(picks):
            print(f"    exit : {', '.join(sorted(held - set(picks)))}")

    print("\n" + "*" * 96)
    print("  REMINDER — if any short perp is liquidated, CLOSE THAT COIN'S SPOT LEG IMMEDIATELY.")
    print("  Acting at once keeps the legs cancelled. Riding the unhedged long turns a -127 bps")
    print("  worst case into -1759 bps. See specs/E1_funding_carry.md 6.1.1.")
    print("*" * 96)

    today = str(date.today())
    entries = [e for e in entries if e.get("date") != today]
    entries.append({
        "date": today,
        "latest_bar": str(closes.index[-1].date()),
        "names": args.names, "capital": args.capital, "buffer": args.buffer,
        "notional_per_coin": round(notional, 2), "margin_per_coin": round(margin, 2),
        "picks": picks,
        "funding_at_entry": {c: round(float(ranked[c]), 8) for c in picks},
        "prices": {c: round(float(closes.iloc[-1][c]), 8) for c in picks},
        "turnover": round(turnover, 3),
        "scored": False,
    })
    save_log(entries)
    print(f"\nlogged to {LOG.name} ({len(entries)} entries)")

    done = [e for e in entries if e.get("scored") and "realised" in e]
    if done:
        nets = [e["realised"]["net_bps"] for e in done]
        liqs = sum(e["realised"]["n_liquidated"] for e in done)
        print("\n" + "=" * 96)
        print(f"FORWARD TRACK RECORD — {len(done)} scored week(s)")
        print("=" * 96)
        for e in done[-12:]:
            r = e["realised"]
            flag = f"  LIQ: {','.join(r['liquidated'])}" if r["n_liquidated"] else ""
            print(f"  {e['date']} -> {r['exit_date']}  gross {r['gross_bps']:>+7.1f}  "
                  f"net {r['net_bps']:>+7.1f} bps{flag}")
        print(f"  mean net {statistics.mean(nets):>+7.1f} bps/wk   "
              f"{sum(1 for x in nets if x > 0)}/{len(nets)} weeks positive   "
              f"{liqs} liquidation(s) total")
        print(f"  backtest expectation: ~+5.7 bps median/week at a {DEFAULT_BUFFER:.0%} buffer")
    else:
        print("\n(no scored weeks yet — re-run in ~1 week to start the track record)")


if __name__ == "__main__":
    main()
