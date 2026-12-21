"""
FINAL VERIFICATION of 12-1 sector-neutral momentum, at the TRADEABLE liquidity floor.

WHY A SEPARATE MODULE
    momentum_deep.py auto-selected ADV>=Rs0 Cr as its headline because that cell had the highest
    t (3.92). That universe includes illiquid micro-caps and is NOT what this account would
    trade. The honest operating config is ADV >= Rs50 Cr/day, where:
      - the edge still passes (t=2.49, +9.63%/yr net) — unlike gap_fade, which DIED at Rs50 Cr
      - a Rs10,000-Rs25,000 position is 0.002%-0.005% of daily turnover, i.e. zero market impact
    Everything here is therefore run at ADV >= Rs50 Cr. Numbers will be lower than momentum_deep's
    headline. That is the point: these are the ones you could actually trade.

THE PLACEBO TESTS (the part that catches lookahead bugs)
    A backtest engine with a subtle lookahead bug will produce an "edge" from ANY input. So:
      PLACEBO 1  random factor scores        -> must show NO edge
      PLACEBO 2  real factor, shifted forward -> must show NO edge (uses only stale information)
      PLACEBO 3  real factor, sign-flipped    -> must show a roughly MIRRORED (negative) result
    If a placebo produces an edge, the engine is broken and every result from it is void.
    If the placebos are flat and the real factor is not, the difference is real signal.

Run:  .venv/Scripts/python.exe -u backtest/momentum_verify.py
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.nse_universe import get_nifty500, load_panel
from backtest.factor_engine import f_mom, sector_neutralize, backtest, summarize, fmt

ADV_FLOOR = 50.0          # Rs Cr/day — tradeable for a retail book, and the edge survives here
REBAL = 21
DECILE = 0.10
SEED = 12345


def s(recs, ppy=12):
    return summarize(recs, "long_only_bps", "cost_lo_bps", net=True, periods_per_year=ppy)


def main():
    syms, industry = get_nifty500()
    opens, closes, vols = load_panel(syms, years=10)
    print(f"panel: {closes.shape[1]} symbols x {closes.shape[0]} days "
          f"({closes.index[0].date()} -> {closes.index[-1].date()})")
    print(f"config: 12-1 momentum, sector-neutral, top {DECILE:.0%}, rebalance {REBAL}d, "
          f"ADV >= Rs{ADV_FLOOR:.0f} Cr\n")

    raw = f_mom(closes, 252, 21)
    score = sector_neutralize(raw, industry)
    real = backtest(opens, closes, vols, score, decile=DECILE,
                    rebal_days=REBAL, adv_floor=ADV_FLOOR)
    rs = s(real)

    print("=" * 124)
    print("REAL FACTOR (long-only top decile vs equal-weight eligible universe, net of cost)")
    print("=" * 124)
    print(fmt("  real", rs))
    print(fmt("  gross (no cost)", summarize(real, net=False)))
    print(fmt("  long-short", summarize(real, "long_short_bps", "cost_ls_bps")))

    # ── PLACEBOS ───────────────────────────────────────────────────────────
    print("\n" + "=" * 124)
    print("PLACEBO TESTS — these MUST be flat. If any shows an edge, the engine has a bug.")
    print("=" * 124)
    rng = np.random.default_rng(SEED)

    rand = pd.DataFrame(rng.standard_normal(score.shape),
                        index=score.index, columns=score.columns)
    rand = rand.where(score.notna())
    print(fmt("  P1 random scores", s(backtest(opens, closes, vols, rand, decile=DECILE,
                                               rebal_days=REBAL, adv_floor=ADV_FLOOR))))

    stale = score.shift(504)      # 2 years stale — information long since priced in
    print(fmt("  P2 factor 2y stale", s(backtest(opens, closes, vols, stale, decile=DECILE,
                                                 rebal_days=REBAL, adv_floor=ADV_FLOOR))))

    flipped = -score
    print(fmt("  P3 sign-flipped", s(backtest(opens, closes, vols, flipped, decile=DECILE,
                                              rebal_days=REBAL, adv_floor=ADV_FLOOR))))

    print("\n  Interpretation: P1/P2 flat + P3 mirroring the real result => engine is sound.")

    # ── multiple random seeds, to see the null distribution ────────────────
    print("\n" + "=" * 124)
    print("NULL DISTRIBUTION — 20 random factors. Where does the real t-stat sit?")
    print("=" * 124)
    ts = []
    for i in range(20):
        r2 = pd.DataFrame(np.random.default_rng(SEED + i).standard_normal(score.shape),
                          index=score.index, columns=score.columns).where(score.notna())
        st = s(backtest(opens, closes, vols, r2, decile=DECILE,
                        rebal_days=REBAL, adv_floor=ADV_FLOOR))
        if st:
            ts.append(st["t"])
    if ts:
        ts_sorted = sorted(ts)
        print(f"  random t-stats: min {ts_sorted[0]:+.2f}  median {statistics.median(ts):+.2f}  "
              f"max {ts_sorted[-1]:+.2f}   (n={len(ts)} draws)")
        print(f"  REAL t-stat   : {rs['t']:+.2f}")
        beat = sum(1 for t in ts if t >= rs["t"])
        print(f"  random draws matching or beating the real factor: {beat}/{len(ts)} "
              f"-> empirical p ~ {(beat+1)/(len(ts)+1):.3f}")

    # ── stress at this floor ───────────────────────────────────────────────
    print("\n" + "=" * 124)
    print(f"STRESS AT ADV >= Rs{ADV_FLOOR:.0f} Cr")
    print("=" * 124)
    mid = len(real) // 2
    print(fmt("  first half", s(real[:mid])))
    print(fmt("  second half", s(real[mid:])))
    print("  jackknife:")
    for yr in sorted({r["year"] for r in real}):
        print(fmt(f"    ex-{yr}", s([r for r in real if r["year"] != yr])))
    print("  cost sensitivity:")
    for cost in (52, 100, 150, 200):
        print(fmt(f"    {cost} bps", s(backtest(opens, closes, vols, score, decile=DECILE,
                                                rebal_days=REBAL, adv_floor=ADV_FLOOR,
                                                cost_bps=cost))))
    print("  decile width:")
    for d in (0.05, 0.10, 0.20, 0.30):
        print(fmt(f"    top {d:.0%}", s(backtest(opens, closes, vols, score, decile=d,
                                                 rebal_days=REBAL, adv_floor=ADV_FLOOR))))

    # ── constraints at this floor ──────────────────────────────────────────
    print("\n" + "=" * 124)
    print("CONSTRAINTS AT THE TRADEABLE FLOOR")
    print("=" * 124)
    if rs:
        k = int(statistics.median([r["k"] for r in real]))
        elig = int(statistics.median([r["n_elig"] for r in real]))
        legs = k * rs["turnover"] * 12 * 2
        print(f"    portfolio        : {k} names (top {DECILE:.0%} of ~{elig} eligible)")
        print(f"    rebalance        : monthly, turnover {rs['turnover']*100:.0f}% "
              f"-> ~{legs:.0f} order legs/yr (~{legs/12:.0f}/month)")
        print(f"    annual excess    : {rs['ann_bps']/100:+.2f}% vs the eligible universe, net")
        print(f"    Sharpe (excess)  : {rs['sharpe']:.2f}   hit rate {rs['hit']:.0f}% of months")
        print(f"    worst drawdown   : {rs['mdd']/100:.2f}% cumulative excess (in-sample)")
        print()
        for cap in (50_000, 200_000, 380_000, 500_000, 1_000_000):
            per = cap / k
            brok = 40 / per * 100
            impact = per / (ADV_FLOOR * 1e7) * 100
            verdict = "OK" if per >= 10_000 else ("marginal" if per >= 5_000 else "TOO SMALL")
            print(f"    Rs{cap:>9,}: Rs{per:>7,.0f}/name  brokerage {brok:>5.2f}% of position  "
                  f"mkt impact {impact:.4f}% of ADV  -> {verdict}")
        print()
        print(f"    MINIMUM VIABLE   : ~Rs{k*10_000:,}")
        print(f"    At Rs59,000 + Rs10,000/month you reach that in "
              f"~{max(0,(k*10_000-59_000))/10_000:.0f} months.")

    print("\nCAVEAT: today's Nifty 500 (survivorship). Excess-vs-universe is far more robust to")
    print("that than absolute return, but it is not zero. Treat +% as an optimistic upper bound.")


if __name__ == "__main__":
    main()
