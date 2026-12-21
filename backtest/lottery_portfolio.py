"""
The "find stocks that shoot" strategy, tested AS A COMPOUNDING PORTFOLIO (2026-08-25).

WHAT I GOT WRONG EARLIER
    52w_breakout was rejected because its MEDIAN trade was negative (-166 bps) even though its
    MEAN was strongly positive (+196 bps, t=4.61 with an ATR trailing exit). That rejection was
    right for a strategy taking ONE trade at a time — but it is the wrong test for the question
    "can I bet on stocks that might shoot?"

    A basket of lottery tickets with positive expectancy compounds fine. That is how venture
    capital works: most bets die, a few pay for everything. The median investment is a loss and
    the fund still returns 3x. What matters is portfolio-level compounding and survivable
    drawdown, NOT the median trade.

    So: same signal, tested properly this time.

THE STRUCTURE BEING TESTED
    - hold MANY small positions simultaneously (5 / 10 / 20 / 40 slots)
    - enter on a 52-week-high breakout with volume confirmation
    - TRAILING exit, so winners are allowed to run (a fixed exit caps exactly the tail you need)
    - equal risk per slot, so no single bet can end the game
    - measure the EQUITY CURVE: CAGR, max drawdown, and whether it beats the index

WHAT WOULD FALSIFY IT
    - portfolio CAGR below buy-and-hold Nifty (then you took huge risk for nothing)
    - drawdown deeper than a human will actually sit through (>40% is where people quit)
    - returns concentrated in one era (the E1 failure mode — era split runs in the same output)

HONEST NOTE ON SURVIVORSHIP
    The universe is today's Nifty 500. Names that went to zero are absent, and a breakout
    strategy is exactly the kind that would have bought some of them. This inflates the result.
    Treat the CAGR as an optimistic ceiling, not a forecast.
"""
import sys, os, math, statistics

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.nse_universe import get_nifty500, load_panel

ADV_FLOOR_CR = 25.0
COST_BPS = 60.0            # round trip incl. slippage, delivery
ATR_MULT = 3.0             # trailing stop distance
MAX_HOLD = 250             # a year — let winners run, but not forever


def atr(closes, opens, window=14):
    """Approximate true range from open/close (the cached panel has no H/L)."""
    hi = pd.concat([closes, opens]).groupby(level=0).max()
    lo = pd.concat([closes, opens]).groupby(level=0).min()
    tr = (hi - lo).abs()
    return tr.rolling(window).mean()


def run_portfolio(opens, closes, vols, n_slots, lookback=252, vol_mult=1.5,
                  atr_mult=ATR_MULT, cost_bps=COST_BPS, adv_floor=ADV_FLOOR_CR):
    """
    Equal-weight slot portfolio. A slot is filled by the next fresh breakout and released when
    the trailing stop is hit or MAX_HOLD elapses. Returns the daily equity curve.
    """
    roll_max = closes.rolling(lookback).max()
    avg_vol = vols.rolling(20).mean()
    adv = (closes * vols).rolling(20).mean() / 1e7
    a = atr(closes, opens)
    breakout = (closes >= roll_max) & (vols > avg_vol * vol_mult) & (adv >= adv_floor)

    dates = closes.index
    equity = [1.0]
    open_pos = {}          # symbol -> dict(entry, peak, days, weight)
    cash_w = 1.0           # fraction of book unallocated

    for i in range(lookback + 1, len(dates)):
        day_ret = 0.0
        # ---- mark and manage existing positions
        for sym in list(open_pos.keys()):
            p = open_pos[sym]
            px = closes.iloc[i].get(sym)
            if px is None or px != px or px <= 0:
                continue
            prev = closes.iloc[i - 1].get(sym)
            if prev and prev == prev and prev > 0:
                day_ret += p["w"] * (px / prev - 1.0)
            p["peak"] = max(p["peak"], px)
            p["days"] += 1
            av = a.iloc[i].get(sym)
            stop = p["peak"] - atr_mult * av if av and av == av else None
            if (stop is not None and px < stop) or p["days"] >= MAX_HOLD:
                day_ret -= p["w"] * cost_bps / 10_000
                cash_w += p["w"]
                del open_pos[sym]

        # ---- fill empty slots with fresh breakouts
        free = n_slots - len(open_pos)
        if free > 0 and i + 1 < len(dates):
            cands = [s for s in closes.columns
                     if bool(breakout.iloc[i].get(s, False)) and s not in open_pos]
            if cands:
                # prefer the strongest 12-month performers among today's breakouts
                mom = (closes.iloc[i] / closes.iloc[i - 252] - 1.0)
                cands.sort(key=lambda s: -(mom.get(s) if mom.get(s) == mom.get(s) else -9))
                for sym in cands[:free]:
                    entry = opens.iloc[i + 1].get(sym)
                    if not entry or entry != entry or entry <= 0:
                        continue
                    w = 1.0 / n_slots
                    if cash_w < w:
                        break
                    cash_w -= w
                    day_ret -= w * cost_bps / 10_000
                    open_pos[sym] = {"entry": entry, "peak": entry, "days": 0, "w": w}
        equity.append(equity[-1] * (1 + day_ret))
    return pd.Series(equity[1:], index=dates[lookback + 1:])


def curve_stats(eq, label):
    if len(eq) < 250:
        return None
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = (eq.iloc[-1] ** (1 / yrs) - 1) * 100
    dd = (eq / eq.cummax() - 1).min() * 100
    rets = eq.pct_change().dropna()
    sharpe = rets.mean() / (rets.std() or 1e-9) * math.sqrt(252)
    return {"label": label, "cagr": cagr, "mdd": dd, "sharpe": sharpe,
            "final": eq.iloc[-1], "yrs": yrs}


def show(s):
    if not s:
        print("    insufficient data")
        return
    print(f"  {s['label']:<26} CAGR {s['cagr']:>+7.2f}%   MDD {s['mdd']:>7.1f}%   "
          f"Sharpe {s['sharpe']:>5.2f}   {s['final']:>5.2f}x over {s['yrs']:.1f}y")


def main():
    syms, industry = get_nifty500()
    opens, closes, vols = load_panel(syms, years=10)
    print(f"panel {closes.shape[1]} symbols x {closes.shape[0]} days\n")

    # benchmark: equal-weight buy and hold of the eligible universe
    adv = (closes * vols).rolling(20).mean() / 1e7
    elig = adv >= ADV_FLOOR_CR
    bench_rets = closes.pct_change(fill_method=None).where(elig).mean(axis=1).fillna(0)
    bench = (1 + bench_rets).cumprod()
    bench = bench.iloc[253:] / bench.iloc[253]

    print("=" * 104)
    print("PORTFOLIO OF BREAKOUT BETS — many small slots, trailing exit, winners run")
    print("=" * 104)
    show(curve_stats(bench, "BUY & HOLD (benchmark)"))
    print()
    curves = {}
    for n in (5, 10, 20, 40):
        eq = run_portfolio(opens, closes, vols, n)
        curves[n] = eq
        show(curve_stats(eq, f"{n} slots"))

    best = max(curves, key=lambda k: (curve_stats(curves[k], "")or{"cagr":-99})["cagr"])
    eq = curves[best]
    bs = curve_stats(eq, f"{best} slots")
    b = curve_stats(bench, "bench")

    print("\n" + "=" * 104)
    print(f"ERA SPLIT on the best config ({best} slots) — run here, not after celebrating")
    print("=" * 104)
    for lbl, sl in (("first half", slice(0, len(eq) // 2)), ("second half", slice(len(eq) // 2, None))):
        sub = eq.iloc[sl]
        sub = sub / sub.iloc[0]
        bsub = bench.iloc[sl]
        bsub = bsub / bsub.iloc[0]
        s, bb = curve_stats(sub, f"  {lbl} strategy"), curve_stats(bsub, f"  {lbl} benchmark")
        show(s); show(bb)

    print("\n" + "=" * 104)
    print("VERDICT")
    print("=" * 104)
    if not bs or not b:
        print("  insufficient data")
        return
    edge = bs["cagr"] - b["cagr"]
    print(f"  best: {best} slots  CAGR {bs['cagr']:+.2f}%  vs benchmark {b['cagr']:+.2f}%  "
          f"-> {edge:+.2f}pp")
    print(f"  drawdown {bs['mdd']:.1f}% vs benchmark {b['mdd']:.1f}%")
    if edge > 2 and bs["mdd"] > -45:
        print("\n  -> THE LOTTERY-PORTFOLIO STRUCTURE WORKS. The median trade is still negative,")
        print("     but the portfolio compounds because the winners are allowed to run.")
        print("     Check the era split above before believing it.")
    elif edge > 2:
        print(f"\n  -> Beats the benchmark but the drawdown ({bs['mdd']:.0f}%) is beyond what most")
        print("     people actually sit through. Positive expectancy you abandon is worth nothing.")
    else:
        print("\n  -> Does NOT beat buy-and-hold. The tail winners do not pay for the losers after")
        print("     costs — so 'bet on stocks that might shoot' is not a system here.")


if __name__ == "__main__":
    main()
