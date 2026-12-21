"""
MONTHLY MOMENTUM RANKER — the paper forward-test harness.

WHY THIS EXISTS
    The verified edge (12-1 residual momentum, sector-neutral) has one real weakness: the recent
    half of the backtest is not INDEPENDENTLY significant (t~1.07), though it was shown to be
    variance rather than decay. The only cure for that is out-of-sample evidence.

    This script builds that evidence for free. Run it once a month:
      - it ranks the universe using ONLY data available today
      - logs the top-N picks with reference prices
      - scores the PREVIOUS month's picks against the benchmark
    By the time capital is available, there is a real live track record to check the backtest
    against. If forward results match the backtest, fund it. If they do not, do not.

USAGE
    .venv/Scripts/python.exe momentum_monthly.py              # rank + score previous month
    .venv/Scripts/python.exe momentum_monthly.py --names 20   # portfolio size (default 10)
    .venv/Scripts/python.exe momentum_monthly.py --capital 100000

CONFIG (from backtest/momentum_capital_tstat.py — rank by t, never by return)
    Rs1,00,000 + N=10  -> ann +12.91%  t=2.02  MDD -25.7%   (minimum viable)
    Rs2,00,000 + N=20  -> ann +10.09%  t=2.36  MDD ~-13%    (better risk-adjusted)

STATE
    Appends to paper_momentum_log.json in the repo root. Safe to re-run on the same day —
    it will overwrite that date's entry rather than duplicating it.
"""
import argparse
import json
import os
import sys
from datetime import datetime, date
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd

from data.nse_universe import get_nifty500, load_panel
from backtest.factor_engine import sector_neutralize
from backtest.momentum_improve import residual_momentum

BASE = Path(__file__).resolve().parent
LOG = BASE / "paper_momentum_log.json"
ADV_FLOOR_CR = 25.0
FLAT_RT = 47.20
VARIABLE_BPS = 32.0


def load_log():
    if LOG.exists():
        try:
            return json.loads(LOG.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def save_log(entries):
    LOG.write_text(json.dumps(entries, indent=2, default=str), encoding="utf-8")


def score_previous(entries, closes):
    """Mark the most recent unscored entry to market against its benchmark."""
    scored = 0
    for e in entries:
        if e.get("scored") or "picks" not in e:
            continue
        try:
            entry_dt = pd.Timestamp(e["date"])
        except Exception:
            continue
        future = closes.index[closes.index > entry_dt]
        if len(future) < 18:          # need ~1 month of bars to score
            continue
        exit_dt = future[min(20, len(future) - 1)]

        def ret(sym):
            try:
                a = float(closes.loc[entry_dt, sym]) if entry_dt in closes.index else None
                b = float(closes.loc[exit_dt, sym])
            except Exception:
                return None
            if a is None or a != a or b != b or a <= 0:
                return None
            return b / a - 1.0

        pr = [ret(s) for s in e["picks"]]
        pr = [x for x in pr if x is not None]
        br = [ret(s) for s in e.get("benchmark_universe", [])]
        br = [x for x in br if x is not None]
        if not pr or not br:
            continue
        port = sum(pr) / len(pr)
        bench = sum(br) / len(br)
        e["realised"] = {
            "exit_date": str(exit_dt.date()),
            "portfolio_pct": round(port * 100, 2),
            "benchmark_pct": round(bench * 100, 2),
            "excess_bps": round((port - bench) * 10_000, 1),
            "cost_bps": round(e.get("est_cost_bps", 0) * e.get("assumed_turnover", 0.38), 1),
        }
        e["realised"]["net_excess_bps"] = round(
            e["realised"]["excess_bps"] - e["realised"]["cost_bps"], 1)
        e["scored"] = True
        scored += 1
    return scored


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--names", type=int, default=10, help="portfolio size (10 or 20)")
    ap.add_argument("--capital", type=int, default=100_000)
    ap.add_argument("--adv", type=float, default=ADV_FLOOR_CR)
    ap.add_argument("--price-cap", type=float, default=None,
                    help="exclude shares above this price. Rs3000 helps at N=10/Rs1L "
                         "(t 2.02->2.11, drift 8.3%%->2.8%%); at N=20/Rs2L use NO cap "
                         "(t 2.36 vs 2.20). See backtest/momentum_pricecap.py")
    args = ap.parse_args()

    print(f"MONTHLY MOMENTUM RANKER — {datetime.now():%Y-%m-%d %H:%M IST}")
    cap_txt = f", price cap Rs{args.price_cap:,.0f}" if args.price_cap else ", no price cap"
    print(f"config: 12-1 residual momentum, sector-neutral, top {args.names}, "
          f"ADV>=Rs{args.adv:.0f}Cr, capital Rs{args.capital:,}{cap_txt}\n")

    syms, industry = get_nifty500()
    opens, closes, vols = load_panel(syms, years=10)
    print(f"panel: {closes.shape[1]} symbols, latest bar {closes.index[-1].date()}")

    entries = load_log()
    n_scored = score_previous(entries, closes)
    if n_scored:
        print(f"scored {n_scored} previous entr{'y' if n_scored == 1 else 'ies'}")

    # ── rank today ─────────────────────────────────────────────────────────
    score = sector_neutralize(residual_momentum(closes), industry)
    adv = (closes * vols).rolling(20).mean() / 1e7
    i = len(closes) - 1
    s = score.iloc[i].dropna()
    liq = adv.iloc[i]
    px_now = closes.iloc[i]
    eligible = [x for x in s.index
                if x in liq.index and liq[x] == liq[x] and liq[x] >= args.adv
                and (args.price_cap is None or
                     (px_now.get(x) == px_now.get(x) and px_now.get(x) <= args.price_cap))]
    if len(eligible) < args.names * 2:
        print(f"ERROR: only {len(eligible)} eligible names — need {args.names*2}. Aborting.")
        return
    s = s[eligible].sort_values(ascending=False)
    picks = list(s.head(args.names).index)

    position = args.capital / args.names
    cost = (FLAT_RT / position) * 10_000 + VARIABLE_BPS

    print(f"\neligible universe: {len(eligible)} names at ADV>=Rs{args.adv:.0f}Cr")
    print(f"position size    : Rs{position:,.0f}   est round-trip cost {cost:.0f} bps\n")
    print("=" * 78)
    print(f"{'#':>3}  {'SYMBOL':<14}{'price':>10}{'ADV Cr':>9}{'score':>9}  industry")
    print("=" * 78)
    for rank, sym in enumerate(picks, 1):
        px = float(closes.iloc[i][sym])
        qty = int(position / px) if px > 0 else 0
        print(f"{rank:>3}  {sym:<14}{px:>10.2f}{float(liq[sym]):>9.0f}{float(s[sym]):>9.3f}  "
              f"{industry.get(sym, '?')[:28]}   x{qty}")
    print("=" * 78)

    prev = [e for e in entries if e.get("picks")]
    if prev:
        held = set(prev[-1]["picks"])
        new = [p for p in picks if p not in held]
        drop = [p for p in held if p not in picks]
        print(f"\nvs last run: {len(new)} new ({', '.join(new) if new else '-'})")
        print(f"             {len(drop)} dropped ({', '.join(drop) if drop else '-'})")
        print(f"             turnover {len(new)/max(1,len(picks))*100:.0f}%")

    today = str(date.today())
    entries = [e for e in entries if e.get("date") != today]
    entries.append({
        "date": today,
        "latest_bar": str(closes.index[-1].date()),
        "names": args.names,
        "capital": args.capital,
        "adv_floor_cr": args.adv,
        "price_cap": args.price_cap,
        "est_cost_bps": round(cost, 1),
        "assumed_turnover": 0.38,
        "picks": picks,
        "prices": {sym: round(float(closes.iloc[i][sym]), 2) for sym in picks},
        "benchmark_universe": eligible,
        "scored": False,
    })
    save_log(entries)
    print(f"\nlogged to {LOG.name} ({len(entries)} entries)")

    # ── running track record ───────────────────────────────────────────────
    done = [e for e in entries if e.get("scored") and "realised" in e]
    if done:
        nets = [e["realised"]["net_excess_bps"] for e in done]
        wins = sum(1 for x in nets if x > 0)
        print("\n" + "=" * 78)
        print(f"FORWARD TRACK RECORD — {len(done)} scored month(s)")
        print("=" * 78)
        for e in done:
            r = e["realised"]
            print(f"  {e['date']} -> {r['exit_date']}  port {r['portfolio_pct']:>+6.2f}%  "
                  f"bench {r['benchmark_pct']:>+6.2f}%  net excess {r['net_excess_bps']:>+7.1f} bps")
        print(f"  mean net excess {sum(nets)/len(nets):>+7.1f} bps/mo   "
              f"{wins}/{len(nets)} months positive")
        print(f"  backtest expectation: ~+107 bps/mo median (N=10, Rs1L)")
    else:
        print("\n(no scored months yet — re-run in ~1 month to start the track record)")


if __name__ == "__main__":
    main()
