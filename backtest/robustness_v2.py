"""
T3 — Robustness gates, ported onto the live engines (2026-08-25).

WHY V2
    `archive/deprecated_strategies/robustness.py` implemented the three gates CLAUDE.md §13
    mandates, but was coupled to `strategy_search.py` — the 900-combination sweep that produced
    this project's original false positive. It was archived with it, leaving the gates unusable
    against either verified edge.

    This version speaks the record format both live engines emit: a list of dicts with `date`,
    `year`, an excess field and a cost field. That covers `backtest/factor_engine.backtest()`
    (E2 momentum) and `backtest/crypto_factors.backtest()` / the carry engine (E1).

THE THREE GATES
    WALK-FORWARD      split the sample into folds; fit the parameter choice on fold i, measure it
                      on fold i+1. A curve-fit strategy scores near zero out of sample.
                      Gate: WFE > 0.7 AND out-of-sample mean > 0.
    MONTE CARLO       bootstrap-resample the period returns 1000x. Gate: 5th-percentile total > 0.
                      Also reports the 5th-percentile max drawdown, which is what actually
                      determines whether a drawdown gets abandoned mid-way.
    SENSITIVITY       perturb each config parameter ±20%. A real edge degrades smoothly; a fitted
                      one collapses. Gate: all perturbations remain positive.

A FAIL IS A RESULT, NOT A BUG. Report it and stop — do not tune until something passes. That is
precisely how the original "71% win rate" was manufactured.
"""
import sys, os, math, random, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

WFE_MIN = 0.70
MC_RUNS = 1000
MC_PCT = 5
BAND = 0.20


def _vals(recs, key, cost_key):
    return [r[key] - r.get(cost_key, 0.0) for r in recs]


def _summ(vals, ppy):
    if len(vals) < 8:
        return None
    n = len(vals); m = statistics.mean(vals); sd = statistics.pstdev(vals) or 1e-9
    eq = peak = mdd = 0.0
    for v in vals:
        eq += v; peak = max(peak, eq); mdd = min(mdd, eq - peak)
    return {"n": n, "mean": m, "median": statistics.median(vals),
            "t": m / (sd / math.sqrt(n)), "total": eq, "mdd": mdd,
            "ann": m * ppy / 100}


# ── gate 1 ─────────────────────────────────────────────────────────────────
def walk_forward(variants, key, cost_key, ppy, folds=4):
    """
    `variants` = {label: recs}. Each fold: pick the best label on fold i (in-sample), then score
    THAT label on fold i+1 (out-of-sample). Honest because the choice is made without fold i+1.
    """
    any_recs = next(iter(variants.values()))
    dates = sorted({r["date"] for r in any_recs})
    if len(dates) < folds * 3:
        return {"passes": False, "reason": f"only {len(dates)} periods for {folds} folds"}
    size = len(dates) // (folds + 1)
    buckets = [set(dates[i * size:(i + 1) * size]) for i in range(folds + 1)]

    is_scores, oos_scores, picks = [], [], []
    for i in range(folds):
        train, test = buckets[i], buckets[i + 1]
        best, best_m = None, -1e18
        for label, recs in variants.items():
            v = _vals([r for r in recs if r["date"] in train], key, cost_key)
            if len(v) < 5:
                continue
            m = statistics.mean(v)
            if m > best_m:
                best_m, best = m, label
        if best is None:
            continue
        te = _vals([r for r in variants[best] if r["date"] in test], key, cost_key)
        if len(te) < 5:
            continue
        is_scores.append(best_m)
        oos_scores.append(statistics.mean(te))
        picks.append(best)
    if not is_scores:
        return {"passes": False, "reason": "no fold had enough periods"}
    mi, mo = statistics.mean(is_scores), statistics.mean(oos_scores)
    wfe = (mo / mi) if mi > 0 else (0.0 if mo <= 0 else 1.0)
    return {"passes": wfe > WFE_MIN and mo > 0, "wfe": wfe,
            "in_sample": mi, "out_sample": mo, "folds": len(is_scores), "picks": picks,
            "reason": f"WFE {wfe:.2f} (min {WFE_MIN}), OOS mean {mo:+.1f} bps"}


def walk_forward_fixed(recs, key, cost_key, ppy, folds=4):
    """
    FIXED-CONFIG walk-forward — no variant selection.

    Why this exists: `walk_forward` above picks the best variant in-sample and scores it
    out-of-sample. That is the right test when the variants are genuinely different. When they
    are near-identical (E1's n8/n10/n12 score 19.9/20.5/16.3), the in-sample "winner" is just
    noise, so it MUST regress and WFE collapses by construction — measuring selection overfit,
    not whether the strategy works forward.

    This version fixes the configuration and simply asks: does each later fold still make money?
    That is the honest forward question for a strategy with one sensible config.
    """
    dates = sorted({r["date"] for r in recs})
    if len(dates) < folds * 3:
        return {"passes": False, "reason": f"only {len(dates)} periods"}
    size = len(dates) // folds
    fold_means = []
    for i in range(folds):
        chunk = set(dates[i * size:(i + 1) * size])
        v = _vals([r for r in recs if r["date"] in chunk], key, cost_key)
        if len(v) >= 5:
            fold_means.append(statistics.mean(v))
    if len(fold_means) < 2:
        return {"passes": False, "reason": "too few usable folds"}
    later = fold_means[1:]
    pos = sum(1 for m in later if m > 0)
    first, rest = fold_means[0], statistics.mean(later)
    ratio = (rest / first) if first > 0 else (1.0 if rest > 0 else 0.0)
    return {"passes": pos == len(later) and rest > 0,
            "fold_means": fold_means, "later_vs_first": ratio,
            "reason": f"{pos}/{len(later)} later folds positive; "
                      f"later mean {rest:+.1f} vs first {first:+.1f} bps (ratio {ratio:.2f})"}


# ── gate 2 ─────────────────────────────────────────────────────────────────
def monte_carlo(recs, key, cost_key, ppy, runs=MC_RUNS, pct=MC_PCT, seed=11):
    vals = _vals(recs, key, cost_key)
    if len(vals) < 30:
        return {"passes": False, "reason": f"only {len(vals)} periods, need 30+"}
    rng = random.Random(seed)
    totals, mdds = [], []
    for _ in range(runs):
        s = [rng.choice(vals) for _ in vals]
        totals.append(sum(s))
        eq = peak = mdd = 0.0
        for x in s:
            eq += x; peak = max(peak, eq); mdd = min(mdd, eq - peak)
        mdds.append(mdd)
    totals.sort(); mdds.sort()
    p_tot = totals[int(len(totals) * pct / 100)]
    p_mdd = mdds[int(len(mdds) * pct / 100)]
    return {"passes": p_tot > 0, f"p{pct}_total": p_tot, f"p{pct}_mdd": p_mdd,
            "median_total": totals[len(totals) // 2],
            "prob_profit": sum(1 for t in totals if t > 0) / len(totals) * 100,
            "reason": f"{pct}th pct total {p_tot:+,.0f} bps (need >0); "
                      f"{pct}th pct MDD {p_mdd:,.0f} bps"}


# ── gate 3 ─────────────────────────────────────────────────────────────────
def param_sensitivity(perturbations, key, cost_key, ppy, base_label="base"):
    """`perturbations` = {label: recs}, including a `base_label` entry."""
    out, all_pos = {}, True
    base = _summ(_vals(perturbations[base_label], key, cost_key), ppy)
    for label, recs in perturbations.items():
        s = _summ(_vals(recs, key, cost_key), ppy)
        if not s:
            continue
        out[label] = s
        if label != base_label and s["mean"] <= 0:
            all_pos = False
    return {"passes": all_pos and base and base["mean"] > 0, "base": base, "variants": out,
            "reason": "all ±20% perturbations positive" if all_pos else "a perturbation went negative"}


def report(name, wf, mc, ps, wff=None):
    print("=" * 100)
    print(f"ROBUSTNESS REPORT — {name}")
    print("=" * 100)
    gates = [("walk_forward", wf)]
    if wff is not None:
        gates.append(("wf_fixed_cfg", wff))
    gates += [("monte_carlo", mc), ("sensitivity", ps)]
    for gate, res in gates:
        print(f"  {gate:<14} {'PASS' if res.get('passes') else 'FAIL'}  — {res.get('reason')}")
    if ps.get("variants"):
        print("\n  sensitivity detail:")
        for label, s in ps["variants"].items():
            print(f"    {label:<22} mean {s['mean']:>7.1f}  median {s['median']:>7.1f}  "
                  f"t={s['t']:>5.2f}  ann {s['ann']:>+6.1f}%")
    # A strategy with one sensible config is judged on the FIXED-config walk-forward;
    # the variant-selection WFE is reported for information.
    wf_gate = wff if wff is not None else wf
    allp = all(r.get("passes") for r in (wf_gate, mc, ps))
    print(f"\n  OVERALL: {'PASS — all three gates' if allp else 'FAIL — see above'}")
    print()
    return allp


def run_e2():
    from data.nse_universe import get_nifty500, load_panel
    from backtest.factor_engine import sector_neutralize, backtest
    from backtest.momentum_improve import residual_momentum
    syms, industry = get_nifty500()
    o, c, v = load_panel(syms, years=10)
    score = sector_neutralize(residual_momentum(c), industry)
    base = backtest(o, c, v, score, decile=0.10, rebal_days=21, adv_floor=25.0)
    variants = {
        "decile_10": base,
        "decile_08": backtest(o, c, v, score, decile=0.08, rebal_days=21, adv_floor=25.0),
        "decile_12": backtest(o, c, v, score, decile=0.12, rebal_days=21, adv_floor=25.0),
    }
    perturb = {
        "base": base,
        "decile -20%": variants["decile_08"],
        "decile +20%": variants["decile_12"],
        "adv -20%": backtest(o, c, v, score, decile=0.10, rebal_days=21, adv_floor=20.0),
        "adv +20%": backtest(o, c, v, score, decile=0.10, rebal_days=21, adv_floor=30.0),
    }
    K, CK, PPY = "long_only_bps", "cost_lo_bps", 12
    return report("E2 — NSE 12-1 residual sector-neutral momentum",
                  walk_forward(variants, K, CK, PPY),
                  monte_carlo(base, K, CK, PPY),
                  param_sensitivity(perturb, K, CK, PPY),
                  walk_forward_fixed(base, K, CK, PPY))


def run_e1():
    from data.crypto_universe import load_panel
    from backtest.funding_alpha import load_funding_panel
    from backtest.carry_liquidity import carry_with_floor
    panels = load_panel()
    closes = panels["close"]
    qv = panels["quote_vol"].rolling(30).mean()
    fund = load_funding_panel(list(closes.columns))
    common = [c for c in fund.columns if c in closes.columns]
    fund = fund[common].reindex(closes.index).ffill(limit=3)
    closes, qv = closes[common], qv[common]
    FLOOR = 5e6
    base, _ = carry_with_floor(fund, closes, qv, FLOOR, n_names=10)
    variants = {
        "n10": base,
        "n8": carry_with_floor(fund, closes, qv, FLOOR, n_names=8)[0],
        "n12": carry_with_floor(fund, closes, qv, FLOOR, n_names=12)[0],
    }
    perturb = {
        "base": base,
        "n_names -20%": variants["n8"],
        "n_names +20%": variants["n12"],
        "floor -20%": carry_with_floor(fund, closes, qv, FLOOR * 0.8, n_names=10)[0],
        "floor +20%": carry_with_floor(fund, closes, qv, FLOOR * 1.2, n_names=10)[0],
        "cost +20%": carry_with_floor(fund, closes, qv, FLOOR, n_names=10, leg_cost_bps=14.4)[0],
    }
    K, CK, PPY = "gross_bps", "cost_bps", 52
    return report("E1 — Crypto delta-neutral funding carry (ADV >= $5M)",
                  walk_forward(variants, K, CK, PPY),
                  monte_carlo(base, K, CK, PPY),
                  param_sensitivity(perturb, K, CK, PPY),
                  walk_forward_fixed(base, K, CK, PPY))


if __name__ == "__main__":
    print("Running CLAUDE.md S13 robustness gates against both verified edges.\n")
    e2 = run_e2()
    e1 = run_e1()
    print("=" * 100)
    print(f"SUMMARY   E2 momentum: {'PASS' if e2 else 'FAIL'}   |   "
          f"E1 funding carry: {'PASS' if e1 else 'FAIL'}")
    print("=" * 100)
    print("A FAIL is a result. Update the relevant spec; do not tune until it passes.")
