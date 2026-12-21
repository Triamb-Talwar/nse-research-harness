"""
Basket / multivariate cointegration — the lead the pairs work could not rule out (2026-08-25).

WHY THIS SPECIFIC HYPOTHESIS
    The pairwise stat-arb study returned a well-powered NO: gross t=0.67, random pairs performed
    identically to cointegrated ones (+19.1 vs +18.3 bps), and out-of-sample only 5.9% of selected
    pairs still passed the ADF test versus 5.4% for random pairs — i.e. the noise rate.

    But it flagged ONE observed failure mode that a multivariate approach directly addresses:
    HEDGE-RATIO INSTABILITY. corr(beta_train, beta_oos) was only +0.127. A two-stock spread rests
    entirely on one fragile beta. A basket built from several names within a sector spreads that
    estimation error across many loadings, and the resulting portfolio can be far more stable
    than any single pair. That is a genuinely different hypothesis, not a retry.

    statsmodels is now installed (it was not during the pairs work), so Johansen and a proper
    ADF are available rather than hand-rolled numpy.

METHOD (no lookahead — the pairs work's discipline, kept)
    - Walk forward: fit on a 252-day TRAIN window, trade the next 63 days, roll. Baskets and all
      loadings are estimated ONLY on train data.
    - Within each NSE industry, take the liquid names and run Johansen on the log-price panel.
      Trade the strongest cointegrating vector's spread as a z-score.
    - Entry |z|>2, exit |z|<0.5, stop |z|>4, 20-day time cap. Entry at the NEXT day's open.
    - Cost: every leg pays. A k-name basket costs k times a single leg, which is the main reason
      baskets can look good gross and die net. Budget it explicitly.

CONTROLS (the pairs work showed these are what actually decide it)
    - RANDOM basket control: same machinery, randomly chosen names. If random matches Johansen,
      the selection apparatus contributes nothing and the result is void.
    - PERSISTENCE: re-test the cointegration relation out-of-sample. If selected baskets pass OOS
      at the same rate as random ones, the relation is an in-sample artifact.

PASS BAR: net positive with t>2 AND clearly beating the random-basket control.
"""
import sys, os, math, statistics
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.nse_universe import get_nifty500, load_panel

ADV_FLOOR_CR = 200.0        # pairs/basket trading needs real liquidity on every leg
TRAIN = 252
TRADE = 63
Z_ENTRY, Z_EXIT, Z_STOP = 2.0, 0.5, 4.0
MAX_HOLD = 20
LEG_COST_BPS = 52.0         # per leg, delivery round trip on a Rs50k position


def johansen_vector(logpx: np.ndarray):
    """
    Strongest cointegrating vector via statsmodels' Johansen test.
    Returns (vector, trace_stat, crit_95) or None. logpx is T x k.
    """
    from statsmodels.tsa.vector_ar.vecm import coint_johansen
    try:
        res = coint_johansen(logpx, det_order=0, k_ar_diff=1)
    except Exception:
        return None
    trace, crit = res.lr1, res.cvt[:, 1]      # 95% critical values
    if len(trace) == 0 or trace[0] <= crit[0]:
        return None                            # no cointegration at 95%
    vec = res.evec[:, 0]
    n = np.linalg.norm(vec)
    if not np.isfinite(n) or n == 0:
        return None
    return vec / n, float(trace[0]), float(crit[0])


def adf_stat(x: np.ndarray) -> float:
    from statsmodels.tsa.stattools import adfuller
    try:
        return float(adfuller(x, maxlag=1, autolag=None)[0])
    except Exception:
        return np.nan


def run(data_close, data_open, adv, industry, mode="johansen", basket_k=4, seed=11):
    """Walk-forward basket trading. mode: 'johansen' or 'random' (the control)."""
    rng = np.random.default_rng(seed)
    dates = data_close.index
    trades, persist = [], []

    by_ind = defaultdict(list)
    for s in data_close.columns:
        by_ind[industry.get(s, "unknown")].append(s)

    start = TRAIN
    while start + TRADE < len(dates):
        tr0, tr1 = start - TRAIN, start
        te0, te1 = start, min(start + TRADE, len(dates) - 1)
        liq = adv.iloc[tr1]

        for ind, members in by_ind.items():
            elig = [s for s in members
                    if s in liq.index and liq[s] == liq[s] and liq[s] >= ADV_FLOOR_CR]
            if len(elig) < basket_k:
                continue
            train_px = data_close.iloc[tr0:tr1][elig].dropna(axis=1)
            if train_px.shape[1] < basket_k or train_px.shape[0] < TRAIN * 0.9:
                continue

            if mode == "random":
                names = list(rng.choice(train_px.columns, size=basket_k, replace=False))
                vec = rng.standard_normal(basket_k)
                vec /= np.linalg.norm(vec)
                info = None
            else:
                names = list(train_px.columns[:basket_k])
                lp = np.log(train_px[names].values)
                info = johansen_vector(lp)
                if info is None:
                    continue
                vec = info[0]

            lp_tr = np.log(train_px[names].values)
            spread_tr = lp_tr @ vec
            mu, sd = float(np.mean(spread_tr)), float(np.std(spread_tr))
            if sd <= 1e-9:
                continue

            # persistence probe: does the relation still hold out of sample?
            test_px = data_close.iloc[te0:te1][names].dropna()
            if test_px.shape[0] < 20:
                continue
            spread_te = np.log(test_px.values) @ vec
            persist.append({
                "mode": mode,
                "adf_train": adf_stat(spread_tr),
                "adf_oos": adf_stat(spread_te),
                "drift_sd": abs(float(np.mean(spread_te)) - mu) / sd,
            })

            # trade the z-score out of sample
            z = (spread_te - mu) / sd
            i = 0
            while i < len(z) - 1:
                if abs(z[i]) < Z_ENTRY:
                    i += 1
                    continue
                side = -np.sign(z[i])                  # fade the spread
                entry_i = i + 1
                if entry_i >= len(z):
                    break
                exit_i, reason = None, "time"
                for j in range(entry_i, min(entry_i + MAX_HOLD, len(z))):
                    if abs(z[j]) > Z_STOP:
                        exit_i, reason = j, "stop"; break
                    if abs(z[j]) < Z_EXIT:
                        exit_i, reason = j, "target"; break
                if exit_i is None:
                    exit_i = min(entry_i + MAX_HOLD, len(z) - 1)
                # spread pnl in sd units -> convert to bps of one leg's notional
                pnl_sd = side * (z[entry_i] - z[exit_i])
                gross_bps = pnl_sd * sd * 10_000
                cost = LEG_COST_BPS * basket_k
                trades.append({
                    "mode": mode, "industry": ind, "names": names,
                    "date": str(test_px.index[entry_i].date()),
                    "year": test_px.index[entry_i].year,
                    "gross_bps": gross_bps, "net_bps": gross_bps - cost,
                    "reason": reason, "held": exit_i - entry_i,
                })
                i = exit_i + 1
        start += TRADE
    return trades, persist


def summarize(trades, key="net_bps"):
    if len(trades) < 20:
        return None
    v = [t[key] for t in trades]
    n = len(v); m = statistics.mean(v); sd = statistics.pstdev(v) or 1e-9
    return {"n": n, "mean": m, "median": statistics.median(v),
            "t": m / (sd / math.sqrt(n)),
            "hit": sum(1 for x in v if x > 0) / n * 100}


def fmt(label, s):
    if not s:
        return f"  {label:<22} too few trades"
    return (f"  {label:<22} n={s['n']:>5}  mean {s['mean']:>8.1f}  MED {s['median']:>8.1f}  "
            f"t={s['t']:>6.2f}  hit {s['hit']:>5.1f}%")


def main():
    syms, industry = get_nifty500()
    opens, closes, vols = load_panel(syms, years=10)
    adv = (closes * vols).rolling(20).mean() / 1e7
    print(f"panel {closes.shape[1]} symbols | ADV floor Rs{ADV_FLOOR_CR:.0f}Cr | "
          f"train {TRAIN}d / trade {TRADE}d walk-forward")
    print(f"cost {LEG_COST_BPS:.0f} bps PER LEG -> a k-name basket pays k x that\n")

    for k in (3, 4):
        print("=" * 104)
        print(f"BASKET SIZE k={k}  (cost {LEG_COST_BPS*k:.0f} bps per round trip)")
        print("=" * 104)
        jt, jp = run(closes, opens, adv, industry, "johansen", basket_k=k)
        rt, rp = run(closes, opens, adv, industry, "random", basket_k=k)
        print(fmt("johansen GROSS", summarize(jt, "gross_bps")))
        print(fmt("johansen NET", summarize(jt)))
        print(fmt("RANDOM control GROSS", summarize(rt, "gross_bps")))
        print(fmt("RANDOM control NET", summarize(rt)))

        js, rs = summarize(jt, "gross_bps"), summarize(rt, "gross_bps")
        if js and rs:
            print(f"\n  johansen gross {js['mean']:+.1f} vs random gross {rs['mean']:+.1f} bps "
                  f"-> selection adds {js['mean']-rs['mean']:+.1f} bps")
            if abs(js["mean"] - rs["mean"]) < 20:
                print("  => selection apparatus contributes ~NOTHING (same signature as pairs)")

        if jt:
            reasons = defaultdict(int)
            for t in jt:
                reasons[t["reason"]] += 1
            print(f"  exits: {dict(reasons)}")

        if jp and rp:
            def pass_rate(ps):
                ok = [p for p in ps if p["adf_oos"] == p["adf_oos"]]
                return (sum(1 for p in ok if p["adf_oos"] < -3.34) / len(ok) * 100) if ok else 0
            print(f"\n  PERSISTENCE — relation still cointegrated out of sample?")
            print(f"    johansen-selected: {pass_rate(jp):.1f}%   random: {pass_rate(rp):.1f}%")
            drift = [p["drift_sd"] for p in jp if p["drift_sd"] == p["drift_sd"]]
            if drift:
                print(f"    median spread drift out of sample: {statistics.median(drift):.2f} sd")
        print()

    print("VERDICT RULE: needs net t>2 AND a clear margin over the random control.")
    print("If random matches johansen, the selection adds nothing and this is closed like pairs.")


if __name__ == "__main__":
    main()
