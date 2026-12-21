"""
Perpetual funding rates as a CROWDING signal (2026-08-25).

WHY THIS IS STRUCTURALLY DIFFERENT FROM EVERYTHING ELSE TESTED TODAY
    Every signal so far — NSE and crypto — was a PRICE PATTERN: some transformation of past
    returns used to forecast future returns. All of them inherited the same pathology: positive
    mean, negative median, a few names carrying everything.

    Funding rate is not a price forecast. It is a MECHANICAL CASH FLOW that reveals POSITIONING:

        perpetual futures have no expiry, so they are tethered to spot by a funding payment
        made every 8 hours. When the perp trades above spot (crowded longs), longs PAY shorts.
        When it trades below (crowded shorts), shorts pay longs.

    So funding is a direct, published measurement of which side of the market is crowded and
    paying for the privilege. That is a different KIND of information from "price went up".

TWO HYPOTHESES
    H1 CROWDING / CONTRARIAN
       Persistently high funding = over-crowded longs = subsequent underperformance.
       Cross-sectional: short (or avoid) high-funding coins, favour low/negative-funding ones.
       This is testable with spot prices alone — no futures execution needed.

    H2 CARRY
       Funding is literally paid to whoever is short the perp. Long spot + short perp is
       market-neutral and collects funding. Return = funding - costs - basis drift.
       Measured here as raw yield, to see whether the cash flow is even large enough to matter.

WHY IT MIGHT SURVIVE WHERE PRICE SIGNALS DID NOT
    A crowding measure should be strongest precisely where price signals are weakest — after a
    speculative run-up, when everyone is already positioned. And carry is a cash flow, not a
    directional bet, so its distribution should be far less skewed than a price-forecast strategy.

NO LOOKAHEAD: funding at time t is observed at t; rank on t, execute at the open of t+1.
"""
import sys, os, math, statistics, time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd
import requests

from data.crypto_universe import load_panel, CACHE, HDRS, FUT
from backtest.crypto_factors import backtest, stat, fmt, COST_BPS

import pickle


def fetch_funding_history(symbol, start="2020-01-01", max_pages=25):
    """Paginated funding history. Binance caps 1000 records/request (~333 days at 3/day)."""
    start_ms = int(pd.Timestamp(start).timestamp() * 1000)
    rows, guard = [], 0
    while guard < max_pages:
        try:
            r = requests.get(f"{FUT}/fapi/v1/fundingRate", headers=HDRS, timeout=25,
                             params={"symbol": symbol, "startTime": start_ms, "limit": 1000})
            if r.status_code == 429:
                time.sleep(5); continue
            j = r.json()
        except Exception:
            break
        if not isinstance(j, list) or not j:
            break
        rows.extend(j)
        if len(j) < 1000:
            break
        start_ms = j[-1]["fundingTime"] + 1
        guard += 1
        time.sleep(0.04)
    if not rows:
        return None
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["fundingTime"], unit="ms").dt.normalize()
    df["rate"] = pd.to_numeric(df["fundingRate"], errors="coerce")
    return df.groupby("date")["rate"].sum()       # ~3 payments/day -> daily total


def load_funding_panel(symbols, force_refresh=False, verbose=True):
    key = CACHE / "crypto_funding.pkl"
    if key.exists() and not force_refresh:
        age_h = (pd.Timestamp.now() - pd.Timestamp(key.stat().st_mtime, unit="s")).total_seconds() / 3600
        if age_h < 24:
            with open(key, "rb") as f:
                return pickle.load(f)
    acc, ok = {}, 0
    for s in symbols:
        f = fetch_funding_history(s)
        if f is not None and len(f) > 200:
            acc[s] = f
            ok += 1
            if verbose and ok % 40 == 0:
                print(f"  [funding] {ok}/{len(symbols)}", flush=True)
        time.sleep(0.03)
    panel = pd.DataFrame(acc).sort_index()
    if verbose:
        print(f"  [funding] panel {panel.shape[1]} symbols x {panel.shape[0]} days "
              f"({panel.index[0].date()} -> {panel.index[-1].date()})")
    with open(key, "wb") as f:
        pickle.dump(panel, f)
    return panel


def main():
    panels = load_panel()
    closes = panels["close"]
    print(f"spot panel: {closes.shape[1]} coins x {closes.shape[0]} days")

    print("\nfetching perpetual funding history (cached after first run)...", flush=True)
    fund = load_funding_panel(list(closes.columns))
    common = [c for c in fund.columns if c in closes.columns]
    fund = fund[common].reindex(closes.index).ffill(limit=3)
    print(f"aligned: {len(common)} coins with both spot and funding\n")

    # ── H2 first: is the cash flow even big enough to matter? ─────────────
    print("=" * 112)
    print("H2 — CARRY: is the funding cash flow large enough to be worth harvesting?")
    print("=" * 112)
    daily = fund.stack()
    print(f"  daily funding: median {daily.median()*10000:+.2f} bps  "
          f"mean {daily.mean()*10000:+.2f} bps")
    print(f"  annualised   : median {daily.median()*365*100:+.1f}%  "
          f"mean {daily.mean()*365*100:+.1f}%")
    pos = (daily > 0).mean() * 100
    print(f"  funding is POSITIVE {pos:.1f}% of the time "
          f"(longs pay shorts -> a short-perp/long-spot carry earns it)")
    top = fund.mean().sort_values(ascending=False)
    print(f"  highest-average-funding coins: "
          f"{', '.join(f'{s} {v*365*100:+.0f}%/yr' for s, v in top.head(5).items())}")

    # ── H1: crowding as a cross-sectional signal ──────────────────────────
    print("\n" + "=" * 112)
    print("H1 — CROWDING: does high funding predict UNDER-performance? (contrarian)")
    print("Signal = -funding, so a HIGH score means LOW/negative funding (uncrowded longs).")
    print("=" * 112)
    sub = {k: v[common] for k, v in panels.items()}
    results = {}
    for win in (1, 3, 7, 14, 30):
        sig = -fund.rolling(win).mean()
        for dec, lbl in ((0.10, "top10%"), (0.30, "top30%")):
            recs = backtest(sub, sig, decile=dec, start=250)
            st = stat(recs)
            results[f"contrarian_{win}d_{lbl}"] = st
            print(fmt(f"-funding {win}d {lbl}", st), flush=True)

    print("\n  and the INVERSE (momentum in funding — favour crowded longs):")
    for win in (7, 30):
        sig = fund.rolling(win).mean()
        st = stat(backtest(sub, sig, decile=0.30, start=250))
        results[f"withflow_{win}d"] = st
        print(fmt(f"+funding {win}d top30%", st))

    # ── null ───────────────────────────────────────────────────────────────
    print("\n" + "=" * 112)
    print("RANDOM NULL (gross) — must centre near zero")
    print("=" * 112)
    ts = []
    for i in range(20):
        rnd = pd.DataFrame(np.random.default_rng(4000 + i).standard_normal((len(closes), len(common))),
                           index=closes.index, columns=common).where(closes[common].notna())
        st = stat(backtest(sub, rnd, decile=0.30, start=250), net=False)
        if st:
            ts.append(st["t"])
    if ts:
        print(f"  random GROSS t: min {min(ts):+.2f}  median {statistics.median(ts):+.2f}  "
              f"max {max(ts):+.2f}")
        print(f"  centred? {'YES — sound' if abs(statistics.median(ts)) < 1.0 else 'NO'}")

    print("\n" + "=" * 112)
    print("VERDICT")
    print("=" * 112)
    good = {k: v for k, v in results.items() if v and v["t"] > 2 and v["median"] > 0}
    if not good:
        print("  No funding-based cross-sectional signal clears t>2 with a positive median.")
        best = max((v for v in results.values() if v), key=lambda x: x["t"], default=None)
        if best:
            k = [kk for kk, vv in results.items() if vv is best][0]
            print(f"  best was {k}: t={best['t']:.2f}, median {best['median']:+.1f}, "
                  f"ann {best['ann']:+.1f}%")
    for k in sorted(good, key=lambda x: -good[x]["t"]):
        v = good[k]
        print(f"  {k}: t={v['t']:.2f}  ann {v['ann']:+.1f}%  median {v['median']:+.1f}  "
              f"Sharpe {v['sharpe']:.2f}  MDD {v['mdd']:.1f}%")


if __name__ == "__main__":
    main()
