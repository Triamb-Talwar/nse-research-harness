"""
Can short-term reversal be implemented cheaply enough to turn net-positive? (2026-08-25)

THE LEAD
    backtest/signal_zoo.py measured 16 cross-sectional signals. Short-term reversal had the
    STRONGEST raw predictive power of anything tested:

        rev_1m   rank-IC t = 2.87     net backtest t = -0.46
        rev_1w   rank-IC t = 2.73     net backtest t = -0.16

    The IC is GROSS; the backtest is NET. Reversal's holdings turn over almost completely every
    month (last month's losers are a different set each month), so cost destroys it.

    And crucially, reversal is essentially UNCORRELATED with momentum (-0.02). Momentum is the
    one verified edge. A second, orthogonal edge would improve the combined Sharpe far more than
    any refinement of momentum alone — that is the whole point of diversification.

    So: can turnover be cut enough to keep the signal and lose the cost?

THE MECHANISMS TESTED
    1. BUFFER (a.k.a. no-trade band). Enter the top `enter_q` of the ranking, but do not SELL
       until a name falls out of a wider `exit_q`. Standard practice in index construction; it
       cuts turnover sharply for a small loss of signal purity.
    2. LONGER HOLD. Rebalance less often.
    3. BOTH.

    Then, if reversal turns net-positive, test the momentum+reversal COMPOSITE — the real prize.

PASS BAR: net t>2 with positive median, same as everything else.
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.nse_universe import get_nifty500, load_panel
from backtest.factor_engine import sector_neutralize, summarize, fmt
from backtest.momentum_improve import residual_momentum

ADV_FLOOR = 25.0
COST_BPS = 52.0


def buffered_backtest(opens, closes, vols, score, enter_q=0.10, exit_q=0.10,
                      rebal_days=21, adv_floor=ADV_FLOOR, cost_bps=COST_BPS, min_names=20):
    """
    Long-only top-decile with a BUFFER: hold existing names until they drop out of exit_q.

    exit_q == enter_q reproduces the plain strategy. exit_q > enter_q creates the no-trade band:
    a name enters on strength but is only sold once it decays past a wider threshold.
    """
    adv = (closes * vols).rolling(20).mean() / 1e7
    dates = closes.index
    recs, held = [], []

    for i in range(252, len(dates) - rebal_days - 2, rebal_days):
        s = score.iloc[i].dropna()
        liq = adv.iloc[i]
        elig = [x for x in s.index
                if x in liq.index and liq[x] == liq[x] and liq[x] >= adv_floor]
        if len(elig) < min_names * 2:
            continue
        ranked = s[elig].sort_values(ascending=False)
        k_in = max(min_names, int(len(ranked) * enter_q))
        k_out = max(k_in, int(len(ranked) * exit_q))
        top_in = list(ranked.head(k_in).index)
        top_out = set(ranked.head(k_out).index)

        # keep survivors that are still inside the wider band, then top up from fresh entries
        keep = [h for h in held if h in top_out]
        room = max(0, k_in - len(keep))
        adds = [x for x in top_in if x not in keep][:room]
        new_held = keep + adds

        j0, j1 = i + 1, min(i + 1 + rebal_days, len(dates) - 1)
        if j1 <= j0 or not new_held:
            continue
        ep, xp = opens.iloc[j0], opens.iloc[j1]

        def pret(names):
            r = [xp[n] / ep[n] - 1.0 for n in names
                 if n in ep.index and ep.get(n) and xp.get(n)
                 and ep[n] == ep[n] and xp[n] == xp[n] and ep[n] > 0]
            return float(np.mean(r)) if r else None

        port, bench = pret(new_held), pret(elig)
        if port is None or bench is None:
            continue
        turnover = len(adds) / max(1, len(new_held))
        recs.append({
            "date": dates[i], "year": dates[i].year, "k": len(new_held), "n_elig": len(elig),
            "long_only_bps": (port - bench) * 10_000,
            "long_short_bps": 0.0,
            "cost_lo_bps": turnover * cost_bps,
            "cost_ls_bps": 0.0,
            "turnover": turnover,
        })
        held = new_held
    return recs


def s(recs, net=True, ppy=12):
    return summarize(recs, "long_only_bps", "cost_lo_bps", net=net, periods_per_year=ppy)


def main():
    syms, industry = get_nifty500()
    opens, closes, vols = load_panel(syms, years=10)
    rev = sector_neutralize(-(closes / closes.shift(21) - 1.0), industry)
    mom = sector_neutralize(residual_momentum(closes), industry)
    print("reversal = -(1-month return), sector-neutral | momentum = 12-1 residual, sector-neutral\n")

    print("=" * 112)
    print("STEP 1 — REVERSAL: does a BUFFER cut turnover enough to turn it net-positive?")
    print("=" * 112)
    print(f"  {'enter':>7}{'exit':>7}{'rebal':>7}{'turn%':>8}{'gross t':>10}{'net t':>8}"
          f"{'net ann%':>10}{'median':>9}")
    best = None
    for rb in (21, 42, 63):
        for enter_q, exit_q in ((0.10, 0.10), (0.10, 0.20), (0.10, 0.30), (0.10, 0.50),
                                (0.20, 0.40), (0.20, 0.60)):
            recs = buffered_backtest(opens, closes, vols, rev, enter_q, exit_q, rebal_days=rb)
            st, sg = s(recs, ppy=252/rb), s(recs, net=False, ppy=252/rb)
            if not st:
                continue
            print(f"  {enter_q:>7.0%}{exit_q:>7.0%}{rb:>7}{st['turnover']*100:>8.0f}"
                  f"{sg['t']:>10.2f}{st['t']:>8.2f}{st['ann_bps']/100:>10.2f}{st['median']:>9.1f}",
                  flush=True)
            if st["t"] > 2 and st["median"] > 0 and (best is None or st["t"] > best[1]["t"]):
                best = ((enter_q, exit_q, rb), st, recs)

    if best:
        (eq, xq, rb), st, recs = best
        print(f"\n  -> REVERSAL RESCUED: enter {eq:.0%}/exit {xq:.0%}, rebal {rb}d, "
              f"t={st['t']:.2f}, ann {st['ann_bps']/100:+.2f}%")
    else:
        print("\n  -> Reversal stays net-negative at every buffer/hold tested.")
        print("     Its gross IC is real but turnover cost exceeds it. Cannot be rescued this way.")

    print("\n" + "=" * 112)
    print("STEP 2 — Does the same buffer help MOMENTUM (the verified edge)?")
    print("=" * 112)
    print(f"  {'enter':>7}{'exit':>7}{'rebal':>7}{'turn%':>8}{'gross t':>10}{'net t':>8}"
          f"{'net ann%':>10}{'median':>9}")
    mom_best = None
    for rb in (21, 63):
        for enter_q, exit_q in ((0.10, 0.10), (0.10, 0.20), (0.10, 0.30), (0.10, 0.50)):
            recs = buffered_backtest(opens, closes, vols, mom, enter_q, exit_q, rebal_days=rb)
            st, sg = s(recs, ppy=252/rb), s(recs, net=False, ppy=252/rb)
            if not st:
                continue
            print(f"  {enter_q:>7.0%}{exit_q:>7.0%}{rb:>7}{st['turnover']*100:>8.0f}"
                  f"{sg['t']:>10.2f}{st['t']:>8.2f}{st['ann_bps']/100:>10.2f}{st['median']:>9.1f}",
                  flush=True)
            if mom_best is None or st["t"] > mom_best[1]["t"]:
                mom_best = ((enter_q, exit_q, rb), st, recs)
    if mom_best:
        (eq, xq, rb), st, _ = mom_best
        print(f"\n  -> BEST MOMENTUM CONFIG: enter {eq:.0%}/exit {xq:.0%}, rebal {rb}d, "
              f"t={st['t']:.2f}, ann {st['ann_bps']/100:+.2f}%, turnover {st['turnover']*100:.0f}%")
        print(f"     (baseline no-buffer monthly was t=2.82, ann +10.89%, turnover ~34%)")

    # ── STEP 3: the composite, only if reversal was rescued ────────────────
    print("\n" + "=" * 112)
    print("STEP 3 — MOMENTUM + REVERSAL COMPOSITE (they correlate -0.02, so this is the prize)")
    print("=" * 112)
    if not best:
        print("  Skipped: reversal never turned net-positive, so adding it would only dilute")
        print("  momentum. Combining a winner with a loser makes a smaller winner.")
    else:
        (eq, xq, rb) = best[0]
        def z(df):
            mu, sd = df.mean(axis=1), df.std(axis=1).replace(0, np.nan)
            return df.sub(mu, axis=0).div(sd, axis=0)
        for w in (0.25, 0.5, 0.75):
            comp = z(mom) * (1 - w) + z(rev) * w
            recs = buffered_backtest(opens, closes, vols, comp, eq, xq, rebal_days=rb)
            st = s(recs, ppy=252/rb)
            if st:
                print(fmt(f"  {int((1-w)*100)}% mom / {int(w*100)}% rev", st))
        print(f"\n  compare: momentum alone t=2.82 ann +10.89%")


if __name__ == "__main__":
    main()
