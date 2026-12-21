"""
Machine learning on the cross-section — letting a model search the signal space (2026-08-25).

WHY THIS, AND WHY IT IS DIFFERENT
    Every test so far used HAND-SPECIFIED signals: I wrote down "12-month momentum" or "low
    volatility" and measured it. That only finds patterns I thought to write down, and only
    LINEAR, univariate ones.

    A gradient-boosted tree searches automatically for NONLINEAR and INTERACTION effects across
    all features at once — e.g. "momentum works, but only when volatility is low AND turnover is
    rising". No human specifies that; the model finds it if it is there. This is closer to what
    real quant funds actually do, and it is the honest version of "treat it as a math problem".

THE DANGER, AND HOW IT IS CONTROLLED
    ML on financial data overfits catastrophically if allowed to. Three hard guards:

    1. STRICT WALK-FORWARD. Train only on data up to time t; predict t+1; roll. The model NEVER
       sees a single future bar. Retrained at every step.
    2. PURGED GAP. A 21-day gap between the end of training and the prediction date, because the
       target is a 21-day forward return — without the gap, training labels overlap the
       prediction window and leak.
    3. A PLACEBO. The identical pipeline run on SHUFFLED targets. If the shuffled version also
       "predicts", the pipeline leaks and every number is void. This is the same check that
       validated the momentum work (its null centred at t=-0.03).

PASS BAR
    Must beat the momentum baseline (t=2.82, ann +10.89%) net of cost, AND the shuffled placebo
    must be flat. Anything else means the model found noise or the pipeline leaks.
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.nse_universe import get_nifty500, load_panel
from backtest.factor_engine import sector_neutralize, backtest, summarize, fmt
from backtest.signal_zoo import build_signals

ADV_FLOOR = 25.0
REBAL = 21
HORIZON = 21
GAP = 21              # purge: target spans 21 days, so hold out 21 days before predicting
MIN_TRAIN = 252 + REBAL * 24   # = 756. MUST sit on backtest()'s rebalance grid
                               # (which steps from 252 by REBAL) or predictions never
                               # land on a rebalance bar and every period is dropped.


def assemble(closes, opens, vols, industry):
    """Feature panel + forward-return target, all sector-neutralised."""
    highs = closes.combine(opens, np.maximum)
    lows = closes.combine(opens, np.minimum)
    raw = build_signals(closes, opens, highs, lows, vols)
    feats = {k: sector_neutralize(v, industry) for k, v in raw.items()}
    target = closes.shift(-HORIZON) / closes - 1.0
    # cross-sectionally demean the target too, so we predict RELATIVE performance
    target = target.sub(target.mean(axis=1), axis=0)
    return feats, target


def build_xy(feats, target, closes, vols, rows, adv_floor=ADV_FLOOR):
    """Stack (date, symbol) rows into a design matrix for the given bar indices."""
    adv = (closes * vols).rolling(20).mean() / 1e7
    names = sorted(feats)
    X, y, meta = [], [], []
    for i in rows:
        liq = adv.iloc[i]
        vals = {n: feats[n].iloc[i] for n in names}
        tgt = target.iloc[i]
        for sym in closes.columns:
            if sym not in liq.index or liq[sym] != liq[sym] or liq[sym] < adv_floor:
                continue
            row = [vals[n].get(sym, np.nan) for n in names]
            if any(v != v for v in row):
                continue
            t = tgt.get(sym, np.nan)
            X.append(row)
            y.append(t)
            meta.append((i, sym))
    return np.array(X), np.array(y), meta, names


def walk_forward_predict(feats, target, closes, vols, shuffle=False, seed=0):
    """
    Retrain at every rebalance on data strictly before (i - GAP), predict bar i.
    Returns a DataFrame of predicted scores aligned to closes.
    """
    from sklearn.ensemble import HistGradientBoostingRegressor
    rng = np.random.default_rng(seed)
    pred = pd.DataFrame(np.nan, index=closes.index, columns=closes.columns)
    steps = list(range(MIN_TRAIN, len(closes) - HORIZON - 2, REBAL))
    for k, i in enumerate(steps):
        train_rows = list(range(252, i - GAP, REBAL))
        if len(train_rows) < 12:
            continue
        Xtr, ytr, _, names = build_xy(feats, target, closes, vols, train_rows)
        ok = ~np.isnan(ytr)
        Xtr, ytr = Xtr[ok], ytr[ok]
        if len(ytr) < 500:
            continue
        if shuffle:
            ytr = rng.permutation(ytr)
        model = HistGradientBoostingRegressor(
            max_depth=3, max_iter=150, learning_rate=0.05,
            min_samples_leaf=50, l2_regularization=1.0, random_state=7)
        model.fit(Xtr, ytr)
        Xte, _, meta, _ = build_xy(feats, target, closes, vols, [i])
        if len(Xte) == 0:
            continue
        p = model.predict(Xte)
        for (row_i, sym), val in zip(meta, p):
            pred.iloc[row_i, pred.columns.get_loc(sym)] = val
        if k % 10 == 0:
            print(f"    ...trained {k+1}/{len(steps)} (bar {closes.index[i].date()}, "
                  f"n_train={len(ytr):,})", flush=True)
    return pred


def main():
    syms, industry = get_nifty500()
    opens, closes, vols = load_panel(syms, years=10)
    print(f"panel {closes.shape[1]} symbols x {closes.shape[0]} days")
    print(f"walk-forward: retrain every {REBAL}d, {GAP}d purge gap, min {MIN_TRAIN} bars\n")

    feats, target = assemble(closes, opens, vols, industry)
    print(f"features: {len(feats)}  target: {HORIZON}d cross-sectionally demeaned return\n")

    print("=" * 104)
    print("REAL MODEL — walk-forward gradient boosting")
    print("=" * 104)
    pred = walk_forward_predict(feats, target, closes, vols, shuffle=False)
    recs = backtest(opens, closes, vols, pred, rebal_days=REBAL, adv_floor=ADV_FLOOR)
    st = summarize(recs)
    print()
    print(fmt("  ML (net)", st))
    print(fmt("  ML (gross)", summarize(recs, net=False)))

    print("\n" + "=" * 104)
    print("PLACEBO — identical pipeline, SHUFFLED targets. Must be flat, or the pipeline leaks.")
    print("=" * 104)
    pred_s = walk_forward_predict(feats, target, closes, vols, shuffle=True, seed=99)
    recs_s = backtest(opens, closes, vols, pred_s, rebal_days=REBAL, adv_floor=ADV_FLOOR)
    ss = summarize(recs_s)
    print()
    print(fmt("  SHUFFLED (net)", ss))

    print("\n" + "=" * 104)
    print("VERDICT vs the momentum baseline (t=2.82, ann +10.89%, median +93.9)")
    print("=" * 104)
    if ss and abs(ss["t"]) > 2:
        print("  !! PLACEBO SHOWS AN EDGE -> the pipeline leaks. All ML numbers here are VOID.")
    elif st:
        print(f"  placebo t = {ss['t']:+.2f} (flat -> pipeline is sound)" if ss else "  placebo: n/a")
        if st["t"] > 2.82 and st["median"] > 0:
            print(f"  -> ML BEATS the hand-specified momentum factor "
                  f"(t={st['t']:.2f} vs 2.82, ann {st['ann_bps']/100:+.2f}% vs +10.89%)")
        else:
            print(f"  -> ML does NOT beat momentum (t={st['t']:.2f} vs 2.82, "
                  f"ann {st['ann_bps']/100:+.2f}% vs +10.89%).")
            print("     With 16 features and ~10 years, there is not enough data for the model to")
            print("     find nonlinear structure beyond what the single momentum factor captures.")


if __name__ == "__main__":
    main()
