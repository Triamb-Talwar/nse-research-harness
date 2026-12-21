"""
Does the funding carry survive in coins liquid enough to actually trade? (2026-08-25)

WHY THIS EXISTS
    carry_weekly.py's first live run selected SCRT, TST, ICX, NOM, THE, SHELL, EDU, STO, GUN,
    HEMI — all low-cap alts. The backtest used a $300k/day quote-volume floor, which is very low.

    That matters enormously because of specs/E1_funding_carry.md 6.2:
        12 bps/leg -> t=6.00     20 bps/leg -> t=3.51 (median already negative)
        30 bps/leg -> t=0.44 (dead)
    Real spreads on a $300k/day coin can be 20-50 bps per side. If the edge only exists in coins
    too thin to trade at 12 bps, it is not deployable — the same trap that killed gap_fade on NSE,
    which was real but lived entirely below a Rs50 Cr liquidity floor.

    This is therefore the decisive practical test, not a refinement.

WHAT IT DOES
    Sweeps the universe liquidity floor (quote volume) against the assumed per-leg cost, and
    reports whether the carry still clears t>2 with a positive median in each cell.

    A high floor shrinks the universe, so it also reports how many coins remain eligible — if a
    floor leaves fewer than ~2x the portfolio size, the selection has nothing to choose from.
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.crypto_universe import load_panel
from backtest.funding_alpha import load_funding_panel
from backtest.funding_carry import stat, fmt

N_NAMES = 10
REBAL = 7
LOOKBACK = 7


def carry_with_floor(fund, closes, qv, floor_usd, n_names=N_NAMES, rebal=REBAL,
                     lookback=LOOKBACK, leg_cost_bps=12.0, start=200):
    """Same carry engine, but only coins whose 30d mean quote volume clears `floor_usd`."""
    dates = fund.index
    recs, prev = [], set()
    elig_counts = []
    for i in range(start, len(dates) - rebal - 1, rebal):
        trail = fund.iloc[i - lookback:i].mean().dropna()
        liq = qv.iloc[i]
        elig = [c for c in trail.index
                if c in closes.columns and closes.iloc[i].get(c) == closes.iloc[i].get(c)
                and c in liq.index and liq[c] == liq[c] and liq[c] >= floor_usd]
        elig_counts.append(len(elig))
        if len(elig) < n_names * 2:
            continue
        picks = list(trail[elig].sort_values(ascending=False).head(n_names).index)
        realised = fund.iloc[i + 1:i + 1 + rebal][picks]
        if realised.empty:
            continue
        gross = float(realised.sum(axis=0, skipna=True).mean()) * 10_000
        turn = len(set(picks) - prev) / max(1, len(picks))
        prev = set(picks)
        recs.append({"date": dates[i], "year": dates[i].year,
                     "gross_bps": gross, "net_bps": gross - turn * leg_cost_bps * 2,
                     "cost_bps": turn * leg_cost_bps * 2, "turnover": turn, "k": n_names})
    return recs, (statistics.median(elig_counts) if elig_counts else 0)


def main():
    panels = load_panel()
    closes = panels["close"]
    qv = panels["quote_vol"].rolling(30).mean()
    fund = load_funding_panel(list(closes.columns))
    common = [c for c in fund.columns if c in closes.columns]
    fund = fund[common].reindex(closes.index).ffill(limit=3)
    closes, qv = closes[common], qv[common]
    print(f"{len(common)} coins | {closes.shape[0]} days\n")

    floors = [0, 1e6, 5e6, 10e6, 25e6, 50e6]
    costs = [12, 20, 30]

    print("=" * 116)
    print("LIQUIDITY FLOOR x PER-LEG COST — net t (needs > 2 with a positive median)")
    print("Thin coins may not be tradeable at 12 bps. Thick coins may not have the edge.")
    print("=" * 116)
    header = f"  {'floor (24h $)':>16}{'coins':>8}   " + "".join(f"{c} bps/leg".rjust(14) for c in costs)
    print(header)
    print("-" * len(header))
    grid = {}
    for fl in floors:
        row, n_elig = [], None
        for c in costs:
            recs, n_elig = carry_with_floor(fund, closes, qv, fl, leg_cost_bps=c)
            s = stat(recs)
            grid[(fl, c)] = (s, recs)
            if not s:
                row.append(f"{'too few':>14}")
            else:
                mark = "*" if (s["t"] > 2 and s["median"] > 0) else " "
                row.append(f"{s['t']:>13.2f}{mark}")
        label = "none" if fl == 0 else f"${fl/1e6:.0f}M"
        print(f"  {label:>16}{n_elig:>8}   " + "".join(row), flush=True)
    print("\n  * = clears t>2 with a positive median")

    print("\n" + "=" * 116)
    print("DETAIL at 12 bps/leg (the assumed cost) as the floor rises")
    print("=" * 116)
    for fl in floors:
        s, _ = grid[(fl, 12)]
        label = "no floor" if fl == 0 else f"ADV >= ${fl/1e6:.0f}M/day"
        print(fmt(label, s))

    print("\n" + "=" * 116)
    print("VERDICT")
    print("=" * 116)
    tradeable = [(fl, c, grid[(fl, c)][0]) for fl in floors for c in costs
                 if grid[(fl, c)][0] and grid[(fl, c)][0]["t"] > 2
                 and grid[(fl, c)][0]["median"] > 0 and fl >= 5e6]
    if not tradeable:
        print("  The carry does NOT survive at a realistic liquidity floor (>= $5M/day).")
        print("  -> Same failure mode as gap_fade on NSE: real, but only in names too thin to")
        print("     trade at the assumed cost. specs/E1_funding_carry.md must be downgraded.")
    else:
        best = max(tradeable, key=lambda x: x[2]["ann"])
        fl, c, s = best
        print(f"  SURVIVES at a realistic floor. Best liquid cell: ADV >= ${fl/1e6:.0f}M/day at "
              f"{c} bps/leg")
        print(f"    t={s['t']:.2f}  median {s['median']:+.1f} bps  ann {s['ann']:+.1f}%  "
              f"Sharpe {s['sharpe']:.2f}  MDD {s['mdd']:.1f}%")
        print(f"  All liquid cells that pass: "
              f"{', '.join(f'${f/1e6:.0f}M@{cc}bps' for f, cc, _ in tradeable)}")


if __name__ == "__main__":
    main()
