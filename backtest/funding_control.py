"""
The decisive controls for the funding-carry result (2026-08-25).

THE RESULT BEING CHECKED
    Long-spot/short-perp on the top-10 trailing-funding coins, weekly:
        t = 6.00, Sharpe 2.35, MDD -4.5%, hit 71.1%, ann +11.4%, median +6.0 bps
    That is the strongest t-stat of the whole project. Before believing it, three things must
    be ruled out.

CONTROL 1 — DOES SELECTION MATTER, OR IS FUNDING JUST POSITIVE EVERYWHERE?
    If randomly chosen coins earn the same, this is not a "strategy" — it is simply the market-
    wide funding premium, and the ranking adds nothing. That would still be a real risk premium,
    but it changes what it is and how it should be sized and described. Compare:
        top-funding selection   vs   random selection   vs   BOTTOM-funding selection
    Bottom-funding should be clearly WORSE if the ranking carries information.

CONTROL 2 — IS IT AN ARTIFACT OF COINS THAT LATER DIED?
    LUNAUSDT shows the highest average funding in the sample (+22%/yr) and LUNA went to zero.
    In theory delta-neutrality protects against that (spot -100%, short perp +100%, they cancel),
    but in a real collapse the basis blows out, liquidity vanishes and shorts get force-closed.
    So: re-run excluding the coins with the worst drawdowns and see whether the carry survives.

CONTROL 3 — IS THE FUNDING ACCOUNTING RIGHT?
    Funding pays ~3x/day and is summed to daily, then summed over the holding period. A sanity
    check against a simple buy-and-hold-the-short-funding calculation makes sure the aggregation
    is not double-counting.

If the carry survives all three, it is real — subject to the risks that CANNOT be modelled from
this data: liquidation of the short leg, basis blowouts, and exchange/counterparty failure.
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.crypto_universe import load_panel
from backtest.funding_alpha import load_funding_panel
from backtest.funding_carry import carry_backtest, stat, fmt, LEG_COST_BPS, REBAL


def selection_backtest(fund, closes, mode="top", n_names=10, rebal=REBAL,
                       lookback=7, leg_cost_bps=LEG_COST_BPS, start=200, seed=0):
    """Same engine, but pick top / bottom / random coins."""
    rng = np.random.default_rng(seed)
    dates = fund.index
    recs, prev = [], set()
    for i in range(start, len(dates) - rebal - 1, rebal):
        trail = fund.iloc[i - lookback:i].mean().dropna()
        elig = [c for c in trail.index
                if c in closes.columns and closes.iloc[i].get(c) == closes.iloc[i].get(c)]
        if len(elig) < n_names * 2:
            continue
        srt = trail[elig].sort_values(ascending=False)
        if mode == "top":
            picks = list(srt.head(n_names).index)
        elif mode == "bottom":
            picks = list(srt.tail(n_names).index)
        else:
            picks = list(rng.choice(elig, size=min(n_names, len(elig)), replace=False))
        realised = fund.iloc[i + 1:i + 1 + rebal][picks]
        if realised.empty:
            continue
        gross = float(realised.sum(axis=0, skipna=True).mean()) * 10_000
        turn = len(set(picks) - prev) / max(1, len(picks))
        prev = set(picks)
        recs.append({"date": dates[i], "year": dates[i].year,
                     "gross_bps": gross, "net_bps": gross - turn * leg_cost_bps * 2,
                     "cost_bps": turn * leg_cost_bps * 2, "turnover": turn, "k": n_names})
    return recs


def main():
    panels = load_panel()
    closes = panels["close"]
    fund = load_funding_panel(list(closes.columns))
    common = [c for c in fund.columns if c in closes.columns]
    fund = fund[common].reindex(closes.index).ffill(limit=3)
    print(f"{len(common)} coins with spot + funding\n")

    # ── CONTROL 1 ─────────────────────────────────────────────────────────
    print("=" * 122)
    print("CONTROL 1 — does the RANKING do work, or is funding positive everywhere?")
    print("=" * 122)
    top = selection_backtest(fund, closes, "top")
    bot = selection_backtest(fund, closes, "bottom")
    print(fmt("TOP-funding (real)", stat(top)))
    print(fmt("BOTTOM-funding", stat(bot)))
    rnd_t = []
    for i in range(20):
        r = stat(selection_backtest(fund, closes, "random", seed=100 + i))
        if r:
            rnd_t.append(r["t"])
            if i < 3:
                print(fmt(f"random draw {i+1}", r))
    if rnd_t:
        print(f"\n  random selection t: min {min(rnd_t):+.2f}  median {statistics.median(rnd_t):+.2f}  "
              f"max {max(rnd_t):+.2f}  (n={len(rnd_t)} draws)")
        ts = stat(top)
        beat = sum(1 for t in rnd_t if t >= ts["t"])
        print(f"  TOP t={ts['t']:.2f} -> beaten by {beat}/{len(rnd_t)} random draws")
        bs = stat(bot)
        print(f"\n  READ: if random ~= top, the ranking adds nothing and this is just the market-wide")
        print(f"  funding premium. Bottom-funding t={bs['t']:.2f} vs top t={ts['t']:.2f}: "
              f"{'ranking MATTERS' if ts['t'] > bs['t'] + 1 else 'ranking adds little'}")

    # ── CONTROL 2 ─────────────────────────────────────────────────────────
    print("\n" + "=" * 122)
    print("CONTROL 2 — is it an artifact of coins that later collapsed?")
    print("=" * 122)
    dd = {}
    for c in common:
        px = closes[c].dropna()
        if len(px) < 200:
            continue
        dd[c] = float(px.iloc[-1] / px.cummax().iloc[-1] - 1.0)
    ser = pd.Series(dd).sort_values()
    worst = list(ser.head(30).index)
    print(f"  30 worst-drawdown coins (e.g. {', '.join(worst[:5])})")
    keep = [c for c in common if c not in worst]
    f2 = fund[keep]
    print(fmt("  excluding 30 worst", stat(selection_backtest(f2, closes, "top"))))
    worst60 = list(ser.head(60).index)
    f3 = fund[[c for c in common if c not in worst60]]
    print(fmt("  excluding 60 worst", stat(selection_backtest(f3, closes, "top"))))

    # ── CONTROL 3 ─────────────────────────────────────────────────────────
    print("\n" + "=" * 122)
    print("CONTROL 3 — funding accounting sanity check")
    print("=" * 122)
    daily = fund.stack()
    print(f"  raw daily funding: median {daily.median()*10000:+.3f} bps, "
          f"mean {daily.mean()*10000:+.3f} bps, n={len(daily):,}")
    print(f"  a 7-day hold at the MEDIAN rate would earn ~{daily.median()*7*10000:.1f} bps gross")
    tg = stat(top, key="gross_bps")
    print(f"  measured top-10 gross per 7d period: {tg['mean']:.1f} bps mean, "
          f"{tg['median']:.1f} bps median")
    print(f"  ratio to naive median estimate: {tg['median']/(daily.median()*7*10000):.1f}x")
    print("  (selecting the top decile of funding SHOULD exceed the universe median — a ratio")
    print("   of roughly 2-6x is sensible; a huge ratio would suggest double-counting.)")

    print("\n" + "=" * 122)
    print("VERDICT")
    print("=" * 122)
    ts = stat(top)
    ok1 = rnd_t and ts["t"] > statistics.median(rnd_t) + 1
    ok2 = (stat(selection_backtest(f3, closes, "top")) or {"t": 0})["t"] > 2
    print(f"  C1 ranking matters      : {'PASS' if ok1 else 'FAIL / marginal'}")
    print(f"  C2 survives excl. blowups: {'PASS' if ok2 else 'FAIL'}")
    print(f"  C3 accounting sane      : see ratio above")
    if ok1 and ok2:
        print("\n  -> FUNDING CARRY SURVIVES THE CONTROLS.")
        print("     Remaining risks are ones this data CANNOT measure: liquidation of the short")
        print("     leg, basis blowouts in a crash, and exchange/counterparty failure (FTX).")
    else:
        print("\n  -> Does not survive cleanly; treat as the market-wide funding premium rather")
        print("     than a selection strategy.")


if __name__ == "__main__":
    main()
