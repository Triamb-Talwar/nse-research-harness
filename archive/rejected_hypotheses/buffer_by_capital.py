"""
Does a no-trade buffer beat plain rebalancing once costs are capital-realistic? (2026-08-25)

THE OBSERVATION
    backtest/reversal_rescue.py showed a buffer cuts momentum turnover hard for a modest signal
    loss:
        plain  (enter 10% / exit 10%)  turnover 33%   gross t 3.34   net t 2.82  ann +10.89%
        buffer (enter 10% / exit 50%)  turnover 12%   gross t 2.69   net t 2.47  ann + 8.48%
    At the 52 bps cost model, plain wins. But 52 bps assumes a Rs50,000 POSITION.

THE POINT
    A buffer's benefit scales with COST. At Rs1,00,000 with 10 names, positions are Rs10,000 and
    the true round-trip cost is 79 bps, not 52. Cutting turnover from 33% to 12% saves
    (0.33-0.12) x 79 = ~17 bps/month = ~2%/yr — which may exceed the signal lost by buffering.

    Which config wins therefore DEPENDS ON YOUR CAPITAL. That is a deployment decision, not an
    academic one, so this resolves it per capital level.

COST MODEL (capital-aware, as established in momentum_capital.py)
    cost_bps(N, C) = (47.20 / (C/N)) * 10000 + 32
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

from data.nse_universe import get_nifty500, load_panel
from backtest.factor_engine import sector_neutralize
from backtest.momentum_improve import residual_momentum
from backtest.reversal_rescue import buffered_backtest
from backtest.momentum_capital import cost_bps

ADV_FLOOR = 25.0


def restat(recs, n_names, capital, ppy=12):
    """Recompute net stats under the true capital-aware cost."""
    if len(recs) < 12:
        return None
    c = cost_bps(n_names, capital)
    vals = [r["long_only_bps"] - r["turnover"] * c for r in recs]
    n = len(vals); m = statistics.mean(vals); sd = statistics.pstdev(vals) or 1e-9
    eq = peak = mdd = 0.0
    for v in vals:
        eq += v; peak = max(peak, eq); mdd = min(mdd, eq - peak)
    return {"n": n, "mean": m, "median": statistics.median(vals),
            "t": m / (sd / math.sqrt(n)),
            "hit": sum(1 for x in vals if x > 0) / n * 100,
            "ann": m * ppy / 100, "sharpe": (m / sd) * math.sqrt(ppy),
            "mdd": mdd / 100, "cost": c,
            "turnover": statistics.mean([r["turnover"] for r in recs])}


def main():
    syms, industry = get_nifty500()
    opens, closes, vols = load_panel(syms, years=10)
    mom = sector_neutralize(residual_momentum(closes), industry)
    print("12-1 residual momentum, sector-neutral | ADV>=Rs25Cr | monthly rebalance\n")

    configs = [
        ("plain      10/10", 0.10, 0.10),
        ("buffer     10/20", 0.10, 0.20),
        ("buffer     10/30", 0.10, 0.30),
        ("buffer     10/50", 0.10, 0.50),
    ]

    cached = {}
    for label, eq, xq in configs:
        cached[label] = buffered_backtest(opens, closes, vols, mom, eq, xq,
                                          rebal_days=21, adv_floor=ADV_FLOOR, min_names=10)

    for n_names, capital in ((10, 100_000), (20, 200_000), (20, 500_000)):
        c = cost_bps(n_names, capital)
        print("=" * 108)
        print(f"N={n_names} at Rs{capital:,}  (position Rs{capital/n_names:,.0f}, "
              f"true cost {c:.0f} bps)")
        print("=" * 108)
        print(f"  {'config':<20}{'turn%':>7}{'t':>8}{'median':>9}{'ann%':>9}"
              f"{'Sharpe':>8}{'MDD%':>8}")
        rows = []
        for label, eq, xq in configs:
            recs = [r for r in cached[label]]
            if n_names != 10:
                recs = buffered_backtest(opens, closes, vols, mom, eq, xq,
                                         rebal_days=21, adv_floor=ADV_FLOOR, min_names=n_names)
            st = restat(recs, n_names, capital)
            if not st:
                continue
            rows.append((label, st))
            print(f"  {label:<20}{st['turnover']*100:>7.0f}{st['t']:>8.2f}{st['median']:>9.1f}"
                  f"{st['ann']:>9.2f}{st['sharpe']:>8.2f}{st['mdd']:>8.2f}")
        if rows:
            best = max(rows, key=lambda r: r[1]["t"])
            plain = next((r for r in rows if r[0].startswith("plain")), None)
            print(f"\n  best by t: {best[0].strip()}  (t={best[1]['t']:.2f}, "
                  f"ann {best[1]['ann']:+.2f}%)")
            if plain and best[0] != plain[0]:
                print(f"  -> BUFFER WINS at this capital: t {plain[1]['t']:.2f} -> "
                      f"{best[1]['t']:.2f}, ann {plain[1]['ann']:+.2f}% -> {best[1]['ann']:+.2f}%, "
                      f"turnover {plain[1]['turnover']*100:.0f}% -> {best[1]['turnover']*100:.0f}%")
            elif plain:
                print(f"  -> plain rebalancing still wins here; the buffer's cost saving does not")
                print(f"     cover the signal it gives up.")
        print()

    print("READ: the buffer's value rises with cost, so it matters most at SMALL capital.")
    print("Pick the config for the capital you will actually deploy.")


if __name__ == "__main__":
    main()
