"""
PAIRS TRADING / STATISTICAL ARBITRAGE — walk-forward research on liquid NSE names.

WHY THIS EXISTS
    Everything else tested on 2026-08-25 failed for one of two reasons:
      * intraday setups (fakeout/retest/vwap_*/gap_momo): ZERO gross information — expectancy
        clustered at -Rs140/trade, which is exactly the Rs114 round-trip fee. We measured friction.
      * gap_fade: real (t=12.30) but an ILLIQUIDITY effect; dies above Rs50 Cr/day ADV.
      * 52w_breakout: real mean (t=4.11) but median +6.1 bps vs mean 125 bps — a lottery ticket.
    Pairs trading is the natural next hypothesis because it is (a) market-neutral, so the
    benchmark question disappears, (b) mean-reverting, so it is NOT a lottery-ticket
    distribution by construction, and (c) multi-day, so the cost/move ratio is better than
    intraday. If it fails, it should fail for a *different* reason than the previous three,
    which makes it an informative test.

THE COST BAR (the thing that kills everything)
    A pair is TWO legs. All numbers below are quoted in bps of ONE leg's notional (Rs 50,000),
    which is the convention in the task brief:
        cost_bps = cost_per_leg_bps * (1 + beta)
    With beta ~ 1 and delivery/CNC round trip at ~52 bps/leg (incl. a realistic 0.10%/side
    slippage), the bar is ~104 bps per round-trip pair trade. Optimistic case (0.05%/side,
    41.7 bps/leg) is ~83 bps. Both are reported.

NO-LOOKAHEAD DISCIPLINE (this is the whole point — pairs backtests lie here more than anywhere)
    1. Pairs are FORMED, hedge ratios ESTIMATED, and cointegration TESTED using only a 252-day
       training window that ENDS BEFORE the 63-day trading window begins.
    2. The z-score normalisation (mu, sigma) is FROZEN from the training window. It is never
       re-estimated using data from the trading window. (A "rolling z-score" variant is also
       run as a sensitivity, but it too is strictly causal.)
    3. The liquidity filter is evaluated as of the SIGNAL day, using a trailing 20-day average.
    4. Entry is at the NEXT day's open after the signal. Exit is at the NEXT day's open after
       the exit condition triggers. Never at the close that generated the decision.
    5. Pair SELECTION never sees the trading window, so selecting "the best cointegrated pairs"
       is legitimate. We then trade ALL selected pairs and report the FULL out-of-sample
       distribution — never just the winners.

CONTROLS (without these, a positive result means nothing)
    * COINT  — the real strategy: correlation filter + Engle-Granger cointegration + half-life.
    * CORR   — same machinery, cointegration filter REMOVED. If CORR == COINT, the
               cointegration test is decorative and we have merely found "correlated things
               mean-revert", which is a much weaker (and more crowded) claim.
    * RANDOM — placebo: random pairs from the liquid universe, no statistical filter at all.
               If RANDOM makes money too, the "edge" is a property of the cost/return accounting
               or of the universe, not of pair selection.
    * SECTOR — pairs restricted to the same sector (a prior-based, non-data-mined selection).

WHAT WOULD FALSIFY A POSITIVE RESULT
    * A positive mean with a non-positive MEDIAN  -> lottery ticket, same failure as 52w_breakout.
    * A pooled t-stat driven by one or two calendar years -> regime artifact, not an edge.
    * RANDOM control performing similarly -> selection does nothing.
    * The edge shrinking as the liquidity floor rises -> it is an illiquidity premium (gap_fade).
    * Net-of-cost mean below zero -> we are measuring friction again.
    * A naive-pooled t-stat that collapses once clustered by month/pair -> overlapping,
      leg-sharing trades were being counted as independent observations.

STRUCTURAL CAVEAT THAT NO BACKTEST CAN FIX (see REALITY CHECK in the findings file)
    In the Indian cash market retail investors CANNOT hold a short position overnight.
    A multi-day pairs trade therefore requires the short leg (in practice both legs) to be in
    stock futures. Since SEBI's Nov-2024 revision the minimum F&O contract value is ~Rs 15 lakh,
    so one pair = ~Rs 30 lakh of gross notional in a single trade. Against this account's
    Rs 50,000 of capital that is not implementable at any level of statistical significance.
    The statistics below are still worth knowing, but read that caveat first.

USAGE
    set PYTHONIOENCODING=utf-8
    .venv/Scripts/python.exe backtest/pairs_research.py            # full study
    .venv/Scripts/python.exe backtest/pairs_research.py --quick    # primary spec only
"""
from __future__ import annotations

import sys, os, math, pickle, argparse, random, itertools, statistics
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

# ── parameters ──────────────────────────────────────────────────────────────
TRAIN_DAYS      = 252      # 12 months to form pairs / estimate hedge ratio
TRADE_DAYS      = 63       # 3 months of out-of-sample trading, then roll
LIQ_FLOOR_CR    = 200.0    # Rs Cr, trailing 20-day average turnover, BOTH legs, at signal time
MIN_CORR        = 0.50     # training-window correlation of daily log returns
ADF_CRIT        = -3.34    # Engle-Granger 5% asymptotic critical value, N=2, with constant
HL_MIN, HL_MAX  = 1.0, 60.0   # mean-reversion half-life in days must be tradable
BETA_MIN, BETA_MAX = 0.25, 4.0  # reject degenerate hedge ratios (capital blows up outside this)
ENTRY_Z         = 2.0
EXIT_Z          = 0.5
STOP_Z          = 4.0
MAX_HOLD        = 20       # trading days

# Costs, per leg, round trip, as bps of THAT leg's notional.
COST_LEG_OPTIMISTIC = 41.7   # delivery CNC, 0.05%/side slippage
COST_LEG_REALISTIC  = 52.0   # delivery CNC, 0.10%/side slippage  <- headline number
COST_LEG_INTRADAY   = 23.0   # MIS round trip (only used by the intraday same-day-exit variant)

CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "_pairs_daily_cache.pkl")


# ── data ────────────────────────────────────────────────────────────────────
def load_panel(years=10, use_cache=True):
    """
    Returns (logP, opens, turn20) aligned DataFrames on one master calendar.
    turn20 is the trailing 20-day average of close*volume in Rs Crore.

    NOTE ON SURVIVORSHIP: TRADING_UNIVERSE is a list of names that are liquid *today* (2026).
    Running it back to 2016 embeds selection bias — a name that de-listed or collapsed never
    enters. For a market-neutral mean-reversion strategy this bias is milder than for long-only
    momentum, but it is NOT zero: the pairs that would have blown up (one leg permanently
    re-rating away) are systematically under-represented. Treat every number as an
    upper bound.
    """
    if use_cache and os.path.exists(CACHE):
        with open(CACHE, "rb") as fh:
            return pickle.load(fh)

    from config import TRADING_UNIVERSE
    from backtest.daily_signals import load_daily

    universe = list(dict.fromkeys(TRADING_UNIVERSE))
    data = load_daily(universe, years=years)

    master = max((df.index for df in data.values()), key=len)
    close, opn, turn = {}, {}, {}
    for sym, df in data.items():
        d = df.reindex(master)
        close[sym] = d["close"]
        opn[sym] = d["open"]
        turn[sym] = (d["close"] * d["volume"]).rolling(20).mean() / 1e7  # Rs Cr

    closes = pd.DataFrame(close)
    logP = np.log(closes)
    opens = pd.DataFrame(opn)
    turn20 = pd.DataFrame(turn)

    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE, "wb") as fh:
        pickle.dump((logP, opens, turn20), fh)
    return logP, opens, turn20


# ── econometrics (statsmodels is not installed in this venv; implemented directly) ──
def adf_tstat(y: np.ndarray, lags: int = 1) -> float:
    """
    Augmented Dickey-Fuller t-statistic on gamma in:
        dy[t] = a + gamma*y[t-1] + sum_l d_l * dy[t-l] + e[t]
    A large-negative value means the series mean-reverts (rejects a unit root).

    We compare it against the ENGLE-GRANGER critical values (ADF_CRIT = -3.34, the 5% value
    for N=2 with a constant), NOT the plain ADF values, because y here is an OLS *residual*
    whose cointegrating vector was estimated from the same data. Using the plain ADF value
    (-2.86) would over-reject and manufacture pairs. This is the single most common way a
    pairs backtest fools itself before it even starts trading.
    """
    y = np.asarray(y, dtype=float)
    T = len(y)
    if T < lags + 20:
        return 0.0
    dy = np.diff(y)                      # length T-1
    Y = dy[lags:]                        # length T-1-lags
    n = len(Y)
    X = np.empty((n, 2 + lags))
    X[:, 0] = 1.0
    X[:, 1] = y[lags:T - 1]              # level term y[t-1]
    for l in range(1, lags + 1):
        X[:, 1 + l] = dy[lags - l:T - 1 - l]
    try:
        beta, *_ = np.linalg.lstsq(X, Y, rcond=None)
    except np.linalg.LinAlgError:
        return 0.0
    resid = Y - X @ beta
    dof = n - X.shape[1]
    if dof <= 0:
        return 0.0
    s2 = float(resid @ resid) / dof
    try:
        xtx_inv = np.linalg.inv(X.T @ X)
    except np.linalg.LinAlgError:
        return 0.0
    se = math.sqrt(max(s2 * xtx_inv[1, 1], 1e-30))
    return float(beta[1] / se)


def half_life(y: np.ndarray) -> float:
    """AR(1) half-life of mean reversion, in days. inf if the series does not revert."""
    y = np.asarray(y, dtype=float)
    lag, cur = y[:-1], y[1:]
    v = lag.var()
    if v <= 0:
        return float("inf")
    phi = float(((lag - lag.mean()) * (cur - cur.mean())).sum() / ((lag - lag.mean()) ** 2).sum())
    if not (0.0 < phi < 1.0):
        return float("inf")
    return -math.log(2.0) / math.log(phi)


# ── pair formation, TRAINING WINDOW ONLY ────────────────────────────────────
def eligible_symbols(logP, turn20, tr0, tr1):
    """Symbols with complete training data and a training-median 20d turnover over the floor."""
    sub = logP.iloc[tr0:tr1]
    ok = sub.notna().all(axis=0)
    liq = turn20.iloc[tr0:tr1].median(axis=0)
    return [s for s in logP.columns if ok.get(s, False) and liq.get(s, 0) >= LIQ_FLOOR_CR]


def form_pairs(logP, tr0, tr1, syms, mode, sector_map=None, rng=None, max_random=400):
    """
    Returns a list of dicts describing selected pairs. Uses ONLY rows [tr0:tr1).

    mode:
      "coint"  correlation >= MIN_CORR, OLS hedge ratio, Engle-Granger ADF <= ADF_CRIT,
               tradable half-life, sane beta.        <- the real strategy
      "corr"   same but the ADF/half-life gates are removed.   <- isolates what cointegration adds
      "sector" same as "coint" but candidates restricted to same-sector pairs.
      "random" random pairs, no statistical gate at all.        <- placebo
    """
    sub = logP.iloc[tr0:tr1][syms]
    arr = sub.to_numpy()
    rets = np.diff(arr, axis=0)
    if rets.shape[0] < 50:
        return []

    if mode == "random":
        rng = rng or random.Random(0)
        allp = list(itertools.combinations(range(len(syms)), 2))
        rng.shuffle(allp)
        cand = allp[:max_random]
    else:
        with np.errstate(invalid="ignore"):
            C = np.corrcoef(rets, rowvar=False)
        iu = np.triu_indices(len(syms), k=1)
        cand = [(int(i), int(j)) for i, j, c in zip(iu[0], iu[1], C[iu])
                if np.isfinite(c) and c >= MIN_CORR]
        if mode == "sector" and sector_map:
            cand = [(i, j) for i, j in cand
                    if sector_map.get(syms[i]) is not None
                    and sector_map.get(syms[i]) == sector_map.get(syms[j])]

    out = []
    for i, j in cand:
        a, b = arr[:, i], arr[:, j]
        vb = b.var()
        if vb <= 0:
            continue
        beta = float(((b - b.mean()) * (a - a.mean())).sum() / ((b - b.mean()) ** 2).sum())
        if not (BETA_MIN <= beta <= BETA_MAX):
            continue
        alpha = float(a.mean() - beta * b.mean())
        spread = a - beta * b - alpha
        sd = float(spread.std(ddof=1))
        if sd <= 1e-6:
            continue
        if mode in ("coint", "sector"):
            if adf_tstat(spread) > ADF_CRIT:
                continue
            hl = half_life(spread)
            if not (HL_MIN <= hl <= HL_MAX):
                continue
        else:
            hl = half_life(spread)
        out.append({"a": syms[i], "b": syms[j], "beta": beta, "alpha": alpha,
                    "mu": 0.0, "sd": sd, "half_life": hl,
                    "n_candidates": len(cand)})
    return out


# ── out-of-sample trading ───────────────────────────────────────────────────
def trade_window(pairs, logP, opens, turn20, td0, td1, entry_z=ENTRY_Z, exit_z=EXIT_Z,
                 stop_z=STOP_Z, max_hold=MAX_HOLD, rolling_z=False, liq_floor=LIQ_FLOOR_CR,
                 intraday=False):
    """
    Trade each pre-selected pair over rows [td0:td1). Signals may only be GENERATED inside the
    window; an open trade is allowed to run past td1 to its natural exit (params stay frozen,
    so this introduces no lookahead) rather than being truncated at an arbitrary boundary.
    One position per pair at a time.

    Returns a list of trade dicts. Return is in bps of leg-A notional:
        ret_bps = (sA*rA + sB*beta*rB) * 1e4
    which pairs with cost_bps = cost_per_leg * (1 + beta) — i.e. beta=1 gives the 104 bps bar.

    intraday=True is the ONLY retail-implementable version of this trade in India: enter both
    legs at the next open on MIS and square off at that same session's close. It matters for two
    independent reasons — (a) cost drops from ~52 to ~23 bps per leg, halving the bar, and (b)
    retail may not hold a cash-market SHORT overnight, so any multi-day pair needs stock futures
    (>= Rs15 lakh/contract) and is unimplementable on this account. The cost is that a ~5-day
    half-life spread is given a single session to revert.
    """
    n = len(logP)
    closes = np.exp(logP)
    trades = []
    for p in pairs:
        A, B, beta, alpha, sd = p["a"], p["b"], p["beta"], p["alpha"], p["sd"]
        la = logP[A].to_numpy(); lb = logP[B].to_numpy()
        oa = opens[A].to_numpy(); ob = opens[B].to_numpy()
        ca = closes[A].to_numpy(); cb = closes[B].to_numpy()
        ta = turn20[A].to_numpy(); tb = turn20[B].to_numpy()
        spread = la - beta * lb - alpha

        t = td0
        while t < min(td1, n - 2):
            s = spread[t]
            if not np.isfinite(s):
                t += 1; continue
            if rolling_z:
                # strictly causal: mean/sd from the trailing 60 sessions up to and incl. t
                w = spread[max(0, t - 59):t + 1]
                w = w[np.isfinite(w)]
                if len(w) < 40:
                    t += 1; continue
                mu_t, sd_t = float(w.mean()), float(w.std(ddof=1))
            else:
                mu_t, sd_t = 0.0, sd
            if sd_t <= 1e-9:
                t += 1; continue
            z = (s - mu_t) / sd_t
            if abs(z) < entry_z:
                t += 1; continue
            # liquidity gate on BOTH legs, evaluated on the signal day
            if not (np.isfinite(ta[t]) and np.isfinite(tb[t]) and ta[t] >= liq_floor and tb[t] >= liq_floor):
                t += 1; continue

            e = t + 1                                  # ENTRY AT NEXT OPEN
            if e >= n or not (np.isfinite(oa[e]) and np.isfinite(ob[e]) and oa[e] > 0 and ob[e] > 0):
                t += 1; continue
            # z > 0 => A rich vs B  => short A, long B
            sA, sB = (-1.0, 1.0) if z > 0 else (1.0, -1.0)

            if intraday:
                # square off at the SAME session's close — MIS, no overnight short needed
                if not (np.isfinite(ca[e]) and np.isfinite(cb[e])):
                    t += 1; continue
                rA = ca[e] / oa[e] - 1.0
                rB = cb[e] / ob[e] - 1.0
                trades.append({
                    "pair": f"{A}/{B}", "a": A, "b": B, "beta": beta,
                    "entry_i": e, "exit_i": e, "hold": 1, "z": z, "reason": "intraday_close",
                    "ret_bps": (sA * rA + sB * beta * rB) * 1e4,
                    "cost_bps_real": COST_LEG_INTRADAY * (1 + beta),
                    "cost_bps_opt": COST_LEG_INTRADAY * (1 + beta),
                    "entry_date": logP.index[e], "half_life": p["half_life"],
                })
                t = e + 1
                continue

            xi, reason = None, "window_end"
            for k in range(1, max_hold + 1):
                c = e + k                              # evaluate condition on close of day c
                if c >= n - 1:
                    xi, reason = None, "ran_out_of_data"
                    break
                sc = spread[c]
                if not np.isfinite(sc):
                    continue
                if rolling_z:
                    w = spread[max(0, c - 59):c + 1]; w = w[np.isfinite(w)]
                    mu_c = float(w.mean()); sd_c = float(w.std(ddof=1)) if len(w) >= 40 else sd_t
                else:
                    mu_c, sd_c = 0.0, sd
                zc = (sc - mu_c) / (sd_c if sd_c > 1e-9 else 1e-9)
                if abs(zc) <= exit_z:
                    xi, reason = c + 1, "target"; break   # EXIT AT NEXT OPEN
                if abs(zc) >= stop_z:
                    xi, reason = c + 1, "stop"; break
            if xi is None and reason != "ran_out_of_data":
                xi, reason = min(e + max_hold + 1, n - 1), "time"
            if xi is None or xi >= n or not (np.isfinite(oa[xi]) and np.isfinite(ob[xi])):
                t += 1; continue

            rA = oa[xi] / oa[e] - 1.0
            rB = ob[xi] / ob[e] - 1.0
            ret_bps = (sA * rA + sB * beta * rB) * 1e4
            trades.append({
                "pair": f"{A}/{B}", "a": A, "b": B, "beta": beta,
                "entry_i": e, "exit_i": xi, "hold": xi - e,
                "z": z, "reason": reason, "ret_bps": ret_bps,
                "cost_bps_real": COST_LEG_REALISTIC * (1 + beta),
                "cost_bps_opt": COST_LEG_OPTIMISTIC * (1 + beta),
                "entry_date": logP.index[e], "half_life": p["half_life"],
            })
            t = xi + 1                                  # no overlapping positions in a pair
    return trades


# ── statistics ──────────────────────────────────────────────────────────────
def tstat(v):
    v = np.asarray(v, dtype=float)
    if len(v) < 3:
        return 0.0
    sd = v.std(ddof=1)
    return float(v.mean() / (sd / math.sqrt(len(v)))) if sd > 0 else 0.0


def clustered_t(trades, key):
    """
    t-stat across cluster means. Pair trades OVERLAP in time and SHARE LEGS, so the naive
    pooled t-stat treats correlated observations as independent and is badly inflated.
    Clustering by entry-month (cross-sectional dependence) and by pair (pair-specific luck)
    is the cheap fix. If the naive t survives but the clustered t does not, there is no edge.
    """
    g = defaultdict(list)
    for tr in trades:
        g[key(tr)].append(tr["net_real"])
    means = [statistics.mean(v) for v in g.values() if len(v) >= 1]
    return tstat(means), len(means)


def summarise(trades, label):
    if not trades:
        return {"label": label, "n": 0}
    for tr in trades:
        tr["net_real"] = tr["ret_bps"] - tr["cost_bps_real"]
        tr["net_opt"] = tr["ret_bps"] - tr["cost_bps_opt"]
    g = np.array([t["ret_bps"] for t in trades])
    nr = np.array([t["net_real"] for t in trades])
    no = np.array([t["net_opt"] for t in trades])
    tm, nm = clustered_t(trades, lambda t: (t["entry_date"].year, t["entry_date"].month))
    tp, np_ = clustered_t(trades, lambda t: t["pair"])
    return {
        "label": label, "n": len(trades),
        "gross_mean": float(g.mean()), "gross_median": float(np.median(g)), "gross_t": tstat(g),
        "net_mean": float(nr.mean()), "net_median": float(np.median(nr)), "net_t": tstat(nr),
        "net_opt_mean": float(no.mean()), "net_opt_median": float(np.median(no)),
        "hit": float((nr > 0).mean() * 100),
        "avg_cost": float(np.mean([t["cost_bps_real"] for t in trades])),
        "avg_hold": float(np.mean([t["hold"] for t in trades])),
        "avg_beta": float(np.mean([t["beta"] for t in trades])),
        "t_month": tm, "n_months": nm, "t_pair": tp, "n_pairs": np_,
        "reasons": {r: sum(1 for t in trades if t["reason"] == r) for r in
                    sorted({t["reason"] for t in trades})},
    }


def by_year(trades):
    g = defaultdict(list)
    for t in trades:
        g[t["entry_date"].year].append(t["ret_bps"] - t["cost_bps_real"])
    rows = []
    for y in sorted(g):
        v = np.array(g[y])
        rows.append({"year": y, "n": len(v), "mean": float(v.mean()),
                     "median": float(np.median(v)), "t": tstat(v),
                     "hit": float((v > 0).mean() * 100)})
    return rows


def per_pair(trades, min_n=5):
    g = defaultdict(list)
    for t in trades:
        g[t["pair"]].append(t["ret_bps"] - t["cost_bps_real"])
    rows = [{"pair": k, "n": len(v), "mean": float(np.mean(v)), "median": float(np.median(v))}
            for k, v in g.items() if len(v) >= min_n]
    return sorted(rows, key=lambda r: -r["mean"])


# ── driver ──────────────────────────────────────────────────────────────────
def run_spec(logP, opens, turn20, mode, sector_map=None, seed=0, **kw):
    """One full walk-forward pass. Returns (trades, diagnostics)."""
    n = len(logP)
    rng = random.Random(seed)
    trades, diag = [], {"windows": 0, "pairs_selected": 0, "cand_total": 0, "elig": []}
    tr0 = 0
    while tr0 + TRAIN_DAYS + TRADE_DAYS <= n:
        tr1 = tr0 + TRAIN_DAYS
        td1 = tr1 + TRADE_DAYS
        syms = eligible_symbols(logP, turn20, tr0, tr1)
        if len(syms) >= 10:
            pairs = form_pairs(logP, tr0, tr1, syms, mode, sector_map, rng)
            diag["pairs_selected"] += len(pairs)
            diag["cand_total"] += pairs[0]["n_candidates"] if pairs else 0
            diag["elig"].append(len(syms))
            trades += trade_window(pairs, logP, opens, turn20, tr1, td1, **kw)
        diag["windows"] += 1
        tr0 += TRADE_DAYS
    return trades, diag


def cointegration_persistence(logP, opens, turn20):
    """
    THE DECISIVE DIAGNOSTIC. Everything else is downstream of this.

    For every pair SELECTED as cointegrated in a training window, re-run the same ADF test
    inside the following (out-of-sample) trading window, and compare against random pairs.
    If a pair that cointegrates in training is no more likely to cointegrate next quarter than
    a randomly chosen pair, then the Engle-Granger screen has zero forecasting power and the
    "selected" pairs are in-sample overfits. No amount of entry/exit tuning can rescue that.
    """
    n = len(logP)
    sel, rnd = [], []
    rng = random.Random(7)
    tr0 = 0
    while tr0 + TRAIN_DAYS + TRADE_DAYS <= n:
        tr1, td1 = tr0 + TRAIN_DAYS, tr0 + TRAIN_DAYS + TRADE_DAYS
        syms = eligible_symbols(logP, turn20, tr0, tr1)
        if len(syms) >= 10:
            for mode, bucket, kw in (("coint", sel, {}), ("random", rnd, {"max_random": 60})):
                for p in form_pairs(logP, tr0, tr1, syms, mode, rng=rng, **kw):
                    la, lb = logP[p["a"]].to_numpy(), logP[p["b"]].to_numpy()
                    a2, b2 = la[tr1:td1], lb[tr1:td1]
                    m = np.isfinite(a2) & np.isfinite(b2)
                    a2, b2 = a2[m], b2[m]
                    if len(a2) < 40:
                        continue
                    beta2 = float(((b2 - b2.mean()) * (a2 - a2.mean())).sum()
                                  / ((b2 - b2.mean()) ** 2).sum())
                    sp2 = a2 - beta2 * b2 - (a2.mean() - beta2 * b2.mean())
                    sp_frozen = (la - p["beta"] * lb - p["alpha"])[tr1:td1]
                    sp_frozen = sp_frozen[np.isfinite(sp_frozen)]
                    bucket.append({
                        "adf_train": adf_tstat(la[tr0:tr1] - p["beta"] * lb[tr0:tr1] - p["alpha"]),
                        "adf_oos": adf_tstat(sp2),
                        "beta_train": p["beta"], "beta_oos": beta2,
                        "hl_train": p["half_life"], "hl_oos": half_life(sp2),
                        "drift": float(abs(sp_frozen.mean()) / p["sd"]) if len(sp_frozen) else np.nan,
                    })
        tr0 += TRADE_DAYS

    d, r = pd.DataFrame(sel), pd.DataFrame(rnd)
    if d.empty:
        return
    pass_sel = (d.adf_oos <= ADF_CRIT).mean() * 100
    pass_rnd = (r.adf_oos <= ADF_CRIT).mean() * 100 if not r.empty else float("nan")
    hl = d[np.isfinite(d.hl_oos)]
    print(f"  selected pairs n={len(d)}   random-baseline pairs n={len(r)}")
    print(f"  ADF re-tested out-of-sample:  selected median {d.adf_oos.median():.2f}   "
          f"random median {r.adf_oos.median():.2f}")
    print(f"  still passing ADF<={ADF_CRIT} OOS:  SELECTED {pass_sel:.1f}%   vs   RANDOM {pass_rnd:.1f}%")
    print(f"  corr(adf_train, adf_oos)  = {d.adf_train.corr(d.adf_oos):+.3f}   <- ~0 => the "
          f"cointegration test does not forecast itself")
    print(f"  corr(beta_train, beta_oos)= {d.beta_train.corr(d.beta_oos):+.3f}   <- hedge ratio "
          f"is not stable out of sample")
    print(f"  corr(hl_train, hl_oos)    = {hl.hl_train.corr(hl.hl_oos):+.3f}   <- half-life does "
          f"not persist")
    print(f"  spread level drift OOS (frozen params): median {d.drift.median():.2f} train-sd; "
          f"{(d.drift > 2).mean()*100:.0f}% of pairs drift >2 sd  <- why stops dominate exits")


def power_table(logP, opens, turn20, sector_map):
    """
    An honest negative needs a power statement: could this test have SEEN an edge of the size
    that matters? MDE = 2*sd/sqrt(n) is the smallest per-trade mean that would register |t|>2.
    If MDE is comfortably below the cost bar, a null result is a real null, not thin data.
    """
    print(f"{'spec':<28}{'n':>7}{'sd bps':>10}{'MDE(t=2)':>11}{'cost bar':>11}   powered to see the bar?")
    for label, mode, kw in [("COINT frozen-z", "coint", {}), ("CORR frozen-z", "corr", {}),
                            ("SECTOR frozen-z", "sector", {}), ("RANDOM frozen-z", "random", {}),
                            ("COINT roll-z", "coint", {"rolling_z": True}),
                            ("SECTOR roll-z", "sector", {"rolling_z": True}),
                            ("COINT intraday", "coint", {"intraday": True}),
                            ("CORR intraday", "corr", {"intraday": True}),
                            ("RANDOM intraday", "random", {"intraday": True})]:
        tr, _ = run_spec(logP, opens, turn20, mode, sector_map, **kw)
        if not tr:
            continue
        g = np.array([x["ret_bps"] for x in tr])
        sd = g.std(ddof=1)
        mde = 2 * sd / math.sqrt(len(g))
        bar = float(np.mean([x["cost_bps_real"] for x in tr]))
        print(f"{label:<28}{len(g):>7}{sd:>10.0f}{mde:>11.1f}{bar:>11.1f}   "
              f"{'YES' if mde < bar else 'NO - underpowered'}")


def fmt(s):
    if not s or s.get("n", 0) == 0:
        return f"{s['label']:<26}  no trades"
    return (f"{s['label']:<26} n={s['n']:>6}  gross {s['gross_mean']:>8.1f} "
            f"(med {s['gross_median']:>7.1f}, t={s['gross_t']:>6.2f})  "
            f"cost {s['avg_cost']:>6.1f}  NET {s['net_mean']:>8.1f} "
            f"(med {s['net_median']:>7.1f}, t={s['net_t']:>6.2f})  hit {s['hit']:>5.1f}%  "
            f"tMth={s['t_month']:>6.2f} tPair={s['t_pair']:>6.2f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="primary spec + controls only")
    ap.add_argument("--years", type=int, default=10)
    args = ap.parse_args()

    print("loading panel...", flush=True)
    logP, opens, turn20 = load_panel(years=args.years)
    print(f"panel: {logP.shape[1]} symbols x {logP.shape[0]} sessions "
          f"({logP.index[0].date()} -> {logP.index[-1].date()})\n", flush=True)

    try:
        from agents.macro_scanner import SYMBOL_TO_SECTOR
    except Exception:
        SYMBOL_TO_SECTOR = {}

    print(f"walk-forward: train {TRAIN_DAYS}d -> trade {TRADE_DAYS}d, rolling")
    print(f"liquidity floor: Rs{LIQ_FLOOR_CR:.0f} Cr/day 20d-avg turnover on BOTH legs at signal")
    print(f"entry |z|>{ENTRY_Z}  exit |z|<{EXIT_Z}  stop |z|>{STOP_Z}  time stop {MAX_HOLD}d")
    print(f"cost bar: {COST_LEG_REALISTIC:.0f} bps/leg x (1+beta) ~ "
          f"{COST_LEG_REALISTIC*2:.0f} bps/trade at beta=1\n", flush=True)

    specs = [("COINT  (real strategy)", "coint", {}),
             ("CORR   (no coint gate)", "corr", {}),
             ("SECTOR (same sector)", "sector", {}),
             ("RANDOM (placebo)", "random", {})]

    results, all_trades = [], {}
    print("=" * 152)
    print("MAIN SPECIFICATIONS  (bps of one leg's Rs50k notional)")
    print("=" * 152)
    for label, mode, kw in specs:
        tr, diag = run_spec(logP, opens, turn20, mode, SYMBOL_TO_SECTOR, **kw)
        s = summarise(tr, label)
        s["diag"] = diag
        results.append(s); all_trades[label] = tr
        print(fmt(s), flush=True)
        if diag["elig"]:
            print(f"{'':28}windows={diag['windows']}  eligible names/window~"
                  f"{np.mean(diag['elig']):.0f}  pairs selected total={diag['pairs_selected']}",
                  flush=True)

    primary = all_trades["COINT  (real strategy)"]

    print("\n" + "=" * 152)
    print("YEAR BY YEAR — COINT, net of realistic cost (a pooled t produced by one year is a regime artifact)")
    print("=" * 152)
    print(f"{'year':<8}{'n':>7}{'mean bps':>12}{'median bps':>13}{'t':>8}{'hit%':>8}")
    for r in by_year(primary):
        print(f"{r['year']:<8}{r['n']:>7}{r['mean']:>12.1f}{r['median']:>13.1f}"
              f"{r['t']:>8.2f}{r['hit']:>8.1f}")

    print("\n" + "=" * 152)
    print("FULL PER-PAIR DISTRIBUTION — COINT (multiple-comparisons check: is it broad or a few pairs?)")
    print("=" * 152)
    pp = per_pair(primary)
    if pp:
        means = np.array([r["mean"] for r in pp])
        print(f"pairs with >=5 trades: {len(pp)}   profitable: {(means>0).sum()} "
              f"({(means>0).mean()*100:.1f}%)   median pair mean: {np.median(means):.1f} bps")
        print(f"pair-mean percentiles  p10 {np.percentile(means,10):.0f} | p25 "
              f"{np.percentile(means,25):.0f} | p50 {np.percentile(means,50):.0f} | p75 "
              f"{np.percentile(means,75):.0f} | p90 {np.percentile(means,90):.0f}")
        print("\n  best 8:  " + ", ".join(f"{r['pair']} {r['mean']:+.0f}({r['n']})" for r in pp[:8]))
        print("  worst 8: " + ", ".join(f"{r['pair']} {r['mean']:+.0f}({r['n']})" for r in pp[-8:]))

    print("\n" + "=" * 152)
    print("TRADE-RETURN DISTRIBUTION — COINT net of cost (lottery-ticket check)")
    print("=" * 152)
    if primary:
        v = np.array([t["ret_bps"] - t["cost_bps_real"] for t in primary])
        qs = [1, 5, 10, 25, 50, 75, 90, 95, 99]
        print("  pct  " + "  ".join(f"p{q}:{np.percentile(v,q):>8.0f}" for q in qs))
        srt = np.sort(v)[::-1]
        for k in (1, 2, 5):
            cut = int(len(srt) * k / 100)
            print(f"  drop top {k}% of trades -> mean {srt[cut:].mean():>8.1f} bps "
                  f"(full mean {v.mean():.1f})")
        print(f"  exit reasons: {summarise(primary,'x')['reasons']}")

    if not args.quick:
        print("\n" + "=" * 152)
        print("SENSITIVITY — does the result survive parameter changes? (COINT, net of realistic cost)")
        print("=" * 152)
        grid = [
            ("entry z=1.5",            {"entry_z": 1.5}),
            ("entry z=2.5",            {"entry_z": 2.5}),
            ("entry z=3.0",            {"entry_z": 3.0}),
            ("exit z=0.0",             {"exit_z": 0.0}),
            ("exit z=1.0",             {"exit_z": 1.0}),
            ("max hold 10d",           {"max_hold": 10}),
            ("max hold 40d",           {"max_hold": 40}),
            ("no stop (stop z=99)",    {"stop_z": 99.0}),
            ("rolling causal z (60d)", {"rolling_z": True}),
            ("liq floor 500 Cr",       {"liq_floor": 500.0}),
            ("liq floor 50 Cr",        {"liq_floor": 50.0}),
        ]
        for label, kw in grid:
            tr, _ = run_spec(logP, opens, turn20, "coint", SYMBOL_TO_SECTOR, **kw)
            print(fmt(summarise(tr, label)), flush=True)

        print("\n" + "=" * 152)
        print("ROLLING CAUSAL Z ACROSS ALL SELECTION MODES")
        print("The frozen-z spec exits 62% of trades on the |z|>4 stop, so also run the adaptive")
        print("(still strictly causal) z. It flips the MEDIAN positive — but check RANDOM: if the")
        print("placebo shows the same positive median, it is entry/exit geometry, not selection.")
        print("=" * 152)
        for mode in ("coint", "corr", "sector", "random"):
            tr, _ = run_spec(logP, opens, turn20, mode, SYMBOL_TO_SECTOR, rolling_z=True)
            print(fmt(summarise(tr, f"roll-z {mode}")), flush=True)

        print("\n" + "=" * 152)
        print(f"INTRADAY SAME-SESSION PAIR — cost {COST_LEG_INTRADAY} bps/leg (~46 bps at beta=1)")
        print("This is the ONLY retail-implementable version: MIS allows intraday shorting, so no")
        print("stock-futures leg is needed. Half the cost bar. Enter next open, square off that close.")
        print("=" * 152)
        for mode in ("coint", "corr", "sector", "random"):
            for rz in (False, True):
                tr, _ = run_spec(logP, opens, turn20, mode, SYMBOL_TO_SECTOR,
                                 intraday=True, rolling_z=rz)
                print(fmt(summarise(tr, f"intraday {mode}{' roll-z' if rz else ''}")), flush=True)

        print("\n" + "=" * 152)
        print("YEAR BY YEAR — intraday CORR (largest sample in the study, n~17k)")
        print("=" * 152)
        tr, _ = run_spec(logP, opens, turn20, "corr", SYMBOL_TO_SECTOR, intraday=True)
        print(f"{'year':<8}{'n':>7}{'mean bps':>12}{'median bps':>13}{'t':>8}{'hit%':>8}")
        for r in by_year(tr):
            print(f"{r['year']:<8}{r['n']:>7}{r['mean']:>12.1f}{r['median']:>13.1f}"
                  f"{r['t']:>8.2f}{r['hit']:>8.1f}")

        print("\n" + "=" * 152)
        print("DOES COINTEGRATION PERSIST OUT OF SAMPLE? (the decisive diagnostic)")
        print("=" * 152)
        cointegration_persistence(logP, opens, turn20)

        print("\n" + "=" * 152)
        print("STATISTICAL POWER — is the null a real null, or just thin data?")
        print("=" * 152)
        power_table(logP, opens, turn20, SYMBOL_TO_SECTOR)

    print("\n" + "=" * 152)
    print("VERDICT INPUTS")
    print("=" * 152)
    s = results[0]
    if s.get("n", 0):
        bar = COST_LEG_REALISTIC * (1 + s["avg_beta"])
        print(f"  gross mean {s['gross_mean']:.1f} bps vs cost bar {bar:.1f} bps  -> "
              f"net {s['net_mean']:+.1f} bps")
        print(f"  MEDIAN net {s['net_median']:+.1f} bps  (a positive mean with a negative median "
              f"is a lottery ticket, not a strategy)")
        print(f"  naive t={s['net_t']:.2f}  month-clustered t={s['t_month']:.2f}  "
              f"pair-clustered t={s['t_pair']:.2f}")
    print("\nREALITY CHECK: retail cannot hold a cash-market short overnight in India. A multi-day")
    print("pair needs stock futures on the short leg; SEBI's minimum F&O contract value is ~Rs15")
    print("lakh, so one pair is ~Rs30 lakh gross. Not implementable on Rs50,000 of capital")
    print("regardless of what the statistics say.")


if __name__ == "__main__":
    main()
