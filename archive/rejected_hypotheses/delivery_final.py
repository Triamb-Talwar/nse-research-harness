"""
Final verification of the delivery-percentage signal on the EXTENDED history (2026-08-25).

WHAT CHANGED FROM delivery_verify.py
    That run used 3 years / 30 monthly periods and the binding constraint was POWER, not signal:
        rank-IC t = 3.60 (strongest measured anywhere in this project)
        net t = 1.61, gross t = 2.12, quarterly rebalance t = 2.44 (hit 80%, MDD -4.57%)
        beats a turnover-matched null at p ~ 0.032
    NSE delivery data goes back to ~2020, so this re-runs on ~6.5 years — roughly doubling the
    sample. If the signal is real, the t-stats should firm up rather than collapse.

PRIMARY CONFIG
    Quarterly (63-day) rebalance, which clearly beat monthly on the short sample. Lower turnover
    matters because delivery % is a persistent characteristic, so trading it monthly mostly pays
    cost for churn between names that are all similarly high-delivery.

STILL CHECKED
    - both properly-calibrated nulls (a null that does not centre at zero means a broken harness)
    - year by year and sub-period split
    - decile width and cost sensitivity
    - correlation and combination with price momentum (they measured -0.003 on the short sample,
      which is the whole reason this signal is worth having alongside momentum)
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.delivery_history import fetch_range, derived
from backtest.delivery_alpha import run_backtest, stat, fmt, eligible_mask, rank_ic
from backtest.delivery_verify import persistent_random

YEARS = 6.5
REBAL = 63          # quarterly — best on the short sample
N_DRAWS = 30


def main():
    panels = fetch_range(years=YEARS)
    d = derived(panels)
    closes = panels["CLOSE_PRICE"]
    elig = eligible_mask(panels)
    mask = elig & closes.notna()
    ppy = 252 / REBAL

    print(f"panel {closes.shape[1]} symbols x {closes.shape[0]} days "
          f"({closes.index[0].date()} -> {closes.index[-1].date()})")
    print(f"config: 21d mean delivery %, long top decile, {REBAL}d rebalance\n")

    sig = d["deliv_pct"].rolling(21).mean().where(mask)

    ic = rank_ic(sig, closes, horizon=REBAL)
    if ic:
        print(f"rank-IC vs next {REBAL}d return: IC={ic['ic']:.4f}  t={ic['t']:.2f}  n={ic['n']}")

    real = run_backtest(panels, sig, elig, rebal=REBAL)
    rn, rg = stat(real, ppy=ppy), stat(real, net=False, ppy=ppy)
    print()
    print(fmt("  net", rn))
    print(fmt("  gross", rg))
    print(f"  turnover {rn['turnover']*100:.0f}% per rebalance")

    # ── nulls ──────────────────────────────────────────────────────────────
    print("\n" + "=" * 104)
    print("NULL A — plain random, GROSS. Must centre at ~0 or the harness is broken.")
    print("=" * 104)
    gts = []
    for i in range(N_DRAWS):
        rnd = pd.DataFrame(np.random.default_rng(1100 + i).standard_normal(closes.shape),
                           index=closes.index, columns=closes.columns).where(mask)
        st = stat(run_backtest(panels, rnd, elig, rebal=REBAL), net=False, ppy=ppy)
        if st:
            gts.append(st["t"])
    if gts:
        print(f"  random GROSS t: min {min(gts):+.2f}  median {statistics.median(gts):+.2f}  "
              f"max {max(gts):+.2f}")
        print(f"  centred? {'YES — sound' if abs(statistics.median(gts)) < 1.0 else 'NO'}")
        beat = sum(1 for t in gts if t >= rg["t"])
        print(f"  REAL gross t={rg['t']:+.2f} -> beaten {beat}/{len(gts)} -> "
              f"p ~ {(beat+1)/(len(gts)+1):.3f}")

    print("\n" + "=" * 104)
    print("NULL B — turnover-matched random, NET")
    print("=" * 104)
    target = rn["turnover"]
    best_rho, gap = 0.99, 9e9
    for rho in (0.95, 0.98, 0.99, 0.995, 0.999):
        rnd = persistent_random(closes.shape, closes.index, closes.columns, mask, rho, 5)
        st = stat(run_backtest(panels, rnd, elig, rebal=REBAL), ppy=ppy)
        if st and abs(st["turnover"] - target) < gap:
            best_rho, gap = rho, abs(st["turnover"] - target)
    nts = []
    for i in range(N_DRAWS):
        rnd = persistent_random(closes.shape, closes.index, closes.columns, mask,
                                best_rho, 1300 + i)
        st = stat(run_backtest(panels, rnd, elig, rebal=REBAL), ppy=ppy)
        if st:
            nts.append(st["t"])
    if nts:
        print(f"  rho={best_rho}  matched-null NET t: min {min(nts):+.2f}  "
              f"median {statistics.median(nts):+.2f}  max {max(nts):+.2f}")
        beat = sum(1 for t in nts if t >= rn["t"])
        print(f"  REAL net t={rn['t']:+.2f} -> beaten {beat}/{len(nts)} -> "
              f"p ~ {(beat+1)/(len(nts)+1):.3f}")

    # ── stress ─────────────────────────────────────────────────────────────
    print("\n" + "=" * 104)
    print("STRESS")
    print("=" * 104)
    mid = len(real) // 2
    print(fmt("  first half", stat(real[:mid], ppy=ppy)))
    print(fmt("  second half", stat(real[mid:], ppy=ppy)))
    print("  by year:")
    for yr in sorted({r["year"] for r in real}):
        print(fmt(f"    {yr}", stat([r for r in real if r["year"] == yr], ppy=ppy)))
    print("  jackknife (drop one year):")
    for yr in sorted({r["year"] for r in real}):
        print(fmt(f"    ex-{yr}", stat([r for r in real if r["year"] != yr], ppy=ppy)))
    print("  decile width:")
    for dec in (0.05, 0.10, 0.20, 0.30):
        print(fmt(f"    top {dec:.0%}",
                  stat(run_backtest(panels, sig, elig, decile=dec, rebal=REBAL), ppy=ppy)))
    print("  rebalance:")
    for rb in (21, 42, 63, 126):
        print(fmt(f"    {rb}d", stat(run_backtest(panels, sig, elig, rebal=rb),
                                     ppy=252 / rb)))
    print("  cost sensitivity:")
    for c in (52, 100, 150, 200):
        print(fmt(f"    {c} bps",
                  stat(run_backtest(panels, sig, elig, rebal=REBAL, cost_bps=c), ppy=ppy)))

    # ── combination ────────────────────────────────────────────────────────
    print("\n" + "=" * 104)
    print("COMBINATION WITH PRICE MOMENTUM (independent data sources)")
    print("=" * 104)
    mom = (closes.shift(21) / closes.shift(252) - 1.0).where(mask)
    a, b = sig.iloc[-800:].stack(), mom.iloc[-800:].stack()
    ca, cb = a.align(b, join="inner")
    print(f"  corr(delivery, momentum) = {ca.corr(cb):+.3f}")

    def z(df):
        mu, sd = df.mean(axis=1), df.std(axis=1).replace(0, np.nan)
        return df.sub(mu, axis=0).div(sd, axis=0)

    mrecs = run_backtest(panels, mom, elig, rebal=REBAL)
    print()
    print(fmt("  momentum alone", stat(mrecs, ppy=ppy)))
    print(fmt("  delivery alone", rn))
    best_c = None
    for w in (0.3, 0.5, 0.7):
        comp = z(mom) * (1 - w) + z(sig) * w
        st = stat(run_backtest(panels, comp, elig, rebal=REBAL), ppy=ppy)
        print(fmt(f"  {int((1-w)*100)}mom/{int(w*100)}deliv", st))
        if st and (best_c is None or st["t"] > best_c[1]["t"]):
            best_c = (w, st)

    print("\n" + "=" * 104)
    print("VERDICT")
    print("=" * 104)
    if rn and rn["t"] > 2 and rn["median"] > 0:
        print(f"  DELIVERY SIGNAL VERIFIED: net t={rn['t']:.2f}, median {rn['median']:+.1f}, "
              f"ann {rn['ann']:+.2f}%, MDD {rn['mdd']:.2f}%")
    elif rn:
        print(f"  Delivery signal NOT verified at t>2 (net t={rn['t']:.2f}, "
              f"median {rn['median']:+.1f}).")
    if best_c:
        w, st = best_c
        print(f"  best composite: {int((1-w)*100)}% momentum / {int(w*100)}% delivery -> "
              f"t={st['t']:.2f}, ann {st['ann']:+.2f}%, MDD {st['mdd']:.2f}%")


if __name__ == "__main__":
    main()
