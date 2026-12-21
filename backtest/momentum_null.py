"""
Correctly-calibrated null distribution for the momentum result (2026-08-25).

WHY THIS EXISTS — the bug in the first placebo test
    momentum_verify.py compared the real factor (t=+2.49) against 20 random factors whose
    t-stats ran -4.30 to -1.28, median -2.94, and concluded p~0.048. That comparison is INVALID.

    A random portfolio should centre on ZERO excess return, not -2.94. The bias comes from
    TURNOVER: a random factor reshuffles ~90% of its holdings every month and pays cost on all
    of it, while the benchmark (equal-weight universe) pays nothing. So the placebo was being
    penalised for churn, not for lack of skill, and the real factor's low 34% turnover was
    being credited as if it were alpha.

    This module fixes the null two ways:
      A) GROSS comparison — strip costs from both sides. A random portfolio's gross excess must
         centre on zero. This isolates selection skill from cost drag.
      B) TURNOVER-MATCHED null — build random factors that PERSIST (AR(1) on the score) so their
         realised turnover matches the real factor's ~34%/month. Then costs affect both equally
         and the comparison is apples-to-apples.

    Only if the real factor sits in the tail of BOTH nulls is the edge real.
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.nse_universe import get_nifty500, load_panel
from backtest.factor_engine import f_mom, sector_neutralize, backtest, summarize

ADV_FLOOR = 50.0
REBAL = 21
DECILE = 0.10
N_DRAWS = 40


def stat(recs, net):
    return summarize(recs, "long_only_bps", "cost_lo_bps", net=net, periods_per_year=12)


def persistent_random(shape, index, columns, mask, rho, seed):
    """AR(1) random scores. rho controls persistence, which controls realised turnover."""
    rng = np.random.default_rng(seed)
    out = np.empty(shape)
    prev = rng.standard_normal(shape[1])
    for i in range(shape[0]):
        prev = rho * prev + math.sqrt(max(1e-9, 1 - rho ** 2)) * rng.standard_normal(shape[1])
        out[i] = prev
    df = pd.DataFrame(out, index=index, columns=columns)
    return df.where(mask)


def main():
    syms, industry = get_nifty500()
    opens, closes, vols = load_panel(syms, years=10)
    score = sector_neutralize(f_mom(closes, 252, 21), industry)
    mask = score.notna()

    real = backtest(opens, closes, vols, score, decile=DECILE,
                    rebal_days=REBAL, adv_floor=ADV_FLOOR)
    r_net, r_gross = stat(real, True), stat(real, False)
    real_turn = r_net["turnover"]
    print(f"REAL factor: net t={r_net['t']:+.2f} (ann {r_net['ann_bps']/100:+.2f}%)  |  "
          f"gross t={r_gross['t']:+.2f} (ann {r_gross['ann_bps']/100:+.2f}%)  |  "
          f"turnover {real_turn*100:.0f}%/mo\n")

    # ── NULL A: gross, plain random ────────────────────────────────────────
    print("=" * 100)
    print("NULL A — plain random factors, GROSS (costs stripped from both sides)")
    print("A correct engine puts this null at t ~ 0.")
    print("=" * 100)
    gross_ts, turns = [], []
    for i in range(N_DRAWS):
        rnd = pd.DataFrame(np.random.default_rng(1000 + i).standard_normal(score.shape),
                           index=score.index, columns=score.columns).where(mask)
        recs = backtest(opens, closes, vols, rnd, decile=DECILE,
                        rebal_days=REBAL, adv_floor=ADV_FLOOR)
        st = stat(recs, False)
        if st:
            gross_ts.append(st["t"]); turns.append(st["turnover"])
    if gross_ts:
        g = sorted(gross_ts)
        print(f"  random GROSS t: min {g[0]:+.2f}  p05 {g[int(.05*len(g))]:+.2f}  "
              f"median {statistics.median(g):+.2f}  p95 {g[int(.95*len(g))]:+.2f}  max {g[-1]:+.2f}")
        print(f"  random turnover: {statistics.mean(turns)*100:.0f}%/mo "
              f"(real factor: {real_turn*100:.0f}%)")
        beat = sum(1 for t in gross_ts if t >= r_gross["t"])
        print(f"  REAL gross t = {r_gross['t']:+.2f}  ->  {beat}/{len(gross_ts)} random draws "
              f"match or beat it  ->  empirical p ~ {(beat+1)/(len(gross_ts)+1):.3f}")
        centred = abs(statistics.median(g)) < 1.0
        print(f"  null centred near zero? {'YES — engine sound' if centred else 'NO — investigate'}")

    # ── NULL B: turnover-matched, net ──────────────────────────────────────
    print("\n" + "=" * 100)
    print("NULL B — TURNOVER-MATCHED random factors, NET of cost")
    print("Persistent (AR1) random scores tuned so their churn matches the real factor's.")
    print("=" * 100)
    # calibrate rho so realised turnover ~ real_turn
    best_rho, best_gap = None, 9e9
    for rho in (0.90, 0.95, 0.98, 0.99, 0.995, 0.999):
        rnd = persistent_random(score.shape, score.index, score.columns, mask, rho, 7)
        st = stat(backtest(opens, closes, vols, rnd, decile=DECILE,
                           rebal_days=REBAL, adv_floor=ADV_FLOOR), True)
        if st:
            gap = abs(st["turnover"] - real_turn)
            print(f"  rho={rho:<6} -> turnover {st['turnover']*100:5.1f}%/mo  (target {real_turn*100:.0f}%)")
            if gap < best_gap:
                best_rho, best_gap = rho, gap
    print(f"\n  using rho={best_rho} (closest turnover match)")

    net_ts, net_turns = [], []
    for i in range(N_DRAWS):
        rnd = persistent_random(score.shape, score.index, score.columns, mask, best_rho, 2000 + i)
        st = stat(backtest(opens, closes, vols, rnd, decile=DECILE,
                           rebal_days=REBAL, adv_floor=ADV_FLOOR), True)
        if st:
            net_ts.append(st["t"]); net_turns.append(st["turnover"])
    if net_ts:
        g = sorted(net_ts)
        print(f"  matched-null NET t: min {g[0]:+.2f}  p05 {g[int(.05*len(g))]:+.2f}  "
              f"median {statistics.median(g):+.2f}  p95 {g[int(.95*len(g))]:+.2f}  max {g[-1]:+.2f}")
        print(f"  matched-null turnover: {statistics.mean(net_turns)*100:.0f}%/mo "
              f"(real: {real_turn*100:.0f}%)")
        beat = sum(1 for t in net_ts if t >= r_net["t"])
        print(f"  REAL net t = {r_net['t']:+.2f}  ->  {beat}/{len(net_ts)} matched draws "
              f"match or beat it  ->  empirical p ~ {(beat+1)/(len(net_ts)+1):.3f}")

    print("\n" + "=" * 100)
    print("VERDICT")
    print("=" * 100)
    if gross_ts and net_ts:
        p_gross = (sum(1 for t in gross_ts if t >= r_gross["t"]) + 1) / (len(gross_ts) + 1)
        p_net = (sum(1 for t in net_ts if t >= r_net["t"]) + 1) / (len(net_ts) + 1)
        print(f"  gross-null p          : {p_gross:.3f}")
        print(f"  turnover-matched p    : {p_net:.3f}")
        ok = p_gross < 0.05 and p_net < 0.05
        print(f"  -> {'REAL EDGE: beats both properly-calibrated nulls' if ok else 'NOT ESTABLISHED against a fair null'}")


if __name__ == "__main__":
    main()
