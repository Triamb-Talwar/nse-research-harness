"""
Do disclosed bulk deals predict returns? And does knowing WHO bought help? (2026-08-25)

THE DATASET
    SEBI requires public disclosure of any trade above 0.5% of a company's shares, INCLUDING the
    counterparty's name. 121,687 deals, 2019-2026, 3,205 symbols, 13,290 distinct clients.
    Nothing equivalent is in a global vendor feed.

THE IMMEDIATE COMPLICATION, VISIBLE IN THE DATA
    The most active "clients" are HFT market-makers — Graviton (13,376 deals), HRT (6,308),
    Tower Research, XTX Markets. They trade both sides constantly and carry no directional view.
    A naive "do bulk buys outperform?" test drowns in their flow. So clients are split by
    behaviour, not reputation:

        DIRECTIONAL  buy/sell imbalance is lopsided and deal count is modest  -> plausibly informed
        MARKET MAKER roughly balanced two-way flow, very high deal count      -> liquidity, not info

THREE TESTS, IN ORDER OF INTEREST
    T1 NAIVE       every BUY vs every SELL. Weak prior, but it is the baseline everything else
                   must beat.
    T2 FILTERED    directional clients only, market-makers excluded.
    T3 SMART MONEY the real question. Using ONLY a training window, rank clients by how their
                   past buys performed; then follow the top-ranked clients' FUTURE buys.
                   Walk-forward, so it is not a hindsight list of famous investors.

NO LOOKAHEAD
    A deal on day t is disclosed after that day's close, so the earliest tradeable moment is the
    OPEN of t+1. All forward returns start there and are measured against the equal-weight
    universe over the same window.

WHAT WOULD FALSIFY A POSITIVE RESULT
    - the naive test already explains it (then "who" adds nothing)
    - the smart-money list does not persist out of sample (then it is hindsight)
    - a random-client control matches it (then it is not about the client at all)
"""
import sys, os, math, statistics
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd

from data.bulk_deals import fetch_bulk_deals
from data.delivery_history import fetch_range

HORIZONS = (5, 10, 21, 63)
MIN_TURNOVER_CR = 1.0          # skip untradeably thin names
MM_MIN_DEALS = 200             # a client this active is almost certainly a market maker
MM_BALANCE = 0.35              # ...and with buy-share this close to 50/50, definitively so


def build_prices():
    panels = fetch_range(years=6.5)
    closes, opens = panels["CLOSE_PRICE"], panels["OPEN_PRICE"]
    turn_cr = panels["TURNOVER_LACS"] / 100.0
    liq = turn_cr.rolling(20).mean()
    return opens, closes, liq


def window_benchmark(opens, closes, liq, pos, h, min_turnover_cr=MIN_TURNOVER_CR):
    """
    Benchmark computed EXACTLY the way the stock's own return is computed:
    the cross-sectional MEDIAN of (close[pos+h] / open[pos] - 1) over eligible names.

    Two earlier attempts were both wrong and both inflated the benchmark so that every cell —
    buys AND sells — came out equally negative, which was the tell:
      1. equal-weight mean over all 3,355 symbols: bid-ask bounce on sub-rupee micro-caps
         produces enormous fake daily returns.
      2. equal-weight mean over liquid names, compounded daily: still ~36%/yr, because
         compounding a cross-sectional MEAN of volatile assets is upward-biased (Jensen).

    Computing the benchmark over the same window, with the same formula, and taking the MEDIAN
    removes both problems. No compounding, no outlier sensitivity.
    """
    j = pos + h
    if j >= len(closes):
        return None
    o = opens.iloc[pos]
    c = closes.iloc[j]
    ok = liq.iloc[pos] >= min_turnover_cr
    o = o.where(ok & (o > 0))
    r = (c / o - 1.0).replace([np.inf, -np.inf], np.nan).dropna()
    if len(r) < 50:
        return None
    return float(r.median())


def forward_excess(deals, opens, closes, liq, horizons=HORIZONS, side="BUY", tag=""):
    """
    For each deal: buy at the open AFTER the disclosure date (the earliest tradeable moment),
    hold `h` days, and measure the return minus the cross-sectional median over the same window.
    """
    idx = closes.index
    bench_cache = {}
    out = {h: [] for h in horizons}
    used = 0
    for _, d in deals.iterrows():
        if side and d["side"] != side:
            continue
        sym = d["symbol"]
        if sym not in closes.columns:
            continue
        pos = idx.searchsorted(pd.Timestamp(d["date"]), side="right")
        if pos >= len(idx) - max(horizons) - 1:
            continue
        try:
            if liq.iloc[pos].get(sym, 0) < MIN_TURNOVER_CR:
                continue
            entry = opens.iloc[pos].get(sym)
        except Exception:
            continue
        if not entry or entry != entry or entry <= 0:
            continue
        used += 1
        for h in horizons:
            j = pos + h
            if j >= len(idx):
                continue
            px = closes.iloc[j].get(sym)
            if not px or px != px:
                continue
            key = (pos, h)
            if key not in bench_cache:
                bench_cache[key] = window_benchmark(opens, closes, liq, pos, h)
            b = bench_cache[key]
            if b is None:
                continue
            out[h].append(((px / entry - 1.0) - b) * 10_000)
    res = {"tag": tag, "n_deals": used, "h": {}}
    for h, v in out.items():
        if len(v) < 100:
            res["h"][h] = None
            continue
        n = len(v); m = statistics.mean(v); sd = statistics.pstdev(v) or 1e-9
        res["h"][h] = {"n": n, "mean": m, "median": statistics.median(v),
                       "t": m / (sd / math.sqrt(n)),
                       "hit": sum(1 for x in v if x > 0) / n * 100}
    return res


def show(res):
    print(f"  {res['tag']:<34} deals={res['n_deals']:>6}")
    for h, s in res["h"].items():
        if not s:
            print(f"      {h:>3}d   too few")
            continue
        flag = "  <-- significant" if abs(s["t"]) > 2 else ""
        print(f"      {h:>3}d   n={s['n']:>6}  mean {s['mean']:>7.1f}  MED {s['median']:>7.1f}  "
              f"t={s['t']:>6.2f}  hit {s['hit']:>5.1f}%{flag}")


def classify_clients(deals):
    """Split clients into likely market-makers vs directional participants."""
    g = deals.groupby("client_norm")["side"]
    counts = g.count()
    buyshare = deals.assign(b=(deals["side"] == "BUY").astype(int)).groupby("client_norm")["b"].mean()
    mm = set(counts[(counts >= MM_MIN_DEALS) &
                    (buyshare.reindex(counts.index).sub(0.5).abs() <= MM_BALANCE)].index)
    return mm, counts, buyshare


def main():
    print("loading bulk deals + price panel...", flush=True)
    deals = fetch_bulk_deals()
    opens, closes, liq = build_prices()
    deals = deals[deals["date"] >= closes.index[0]]
    print(f"deals in price window: {len(deals):,}  |  price panel {closes.shape[1]} symbols "
          f"({closes.index[0].date()} -> {closes.index[-1].date()})\n")

    mm, counts, buyshare = classify_clients(deals)
    print(f"classified {len(mm)} clients as market-makers "
          f"(>={MM_MIN_DEALS} deals AND buy-share within {MM_BALANCE:.0%} of 50/50)")
    print(f"  e.g. {', '.join(list(mm)[:6])}")
    mm_deals = deals["client_norm"].isin(mm).sum()
    print(f"  they account for {mm_deals:,} of {len(deals):,} deals ({mm_deals/len(deals)*100:.0f}%)\n")

    print("=" * 104)
    print("TEST 1 — NAIVE: all bulk deals, no client conditioning")
    print("=" * 104)
    show(forward_excess(deals, opens, closes, liq, side="BUY", tag="all BUY deals"))
    show(forward_excess(deals, opens, closes, liq, side="SELL", tag="all SELL deals"))

    print("\n" + "=" * 104)
    print("TEST 2 — FILTERED: directional clients only (market-makers removed)")
    print("=" * 104)
    dir_deals = deals[~deals["client_norm"].isin(mm)]
    show(forward_excess(dir_deals, opens, closes, liq, side="BUY", tag="directional BUY"))
    show(forward_excess(dir_deals, opens, closes, liq, side="SELL", tag="directional SELL"))

    print("\n" + "=" * 104)
    print("TEST 3 — SMART MONEY (walk-forward): rank clients on the PAST, follow them FORWARD")
    print("=" * 104)
    split = closes.index[int(len(closes) * 0.55)]
    print(f"  train: {closes.index[0].date()} -> {split.date()}   "
          f"test: {split.date()} -> {closes.index[-1].date()}")
    train = dir_deals[dir_deals["date"] < split]
    test = dir_deals[dir_deals["date"] >= split]

    # score each client on TRAIN buys only
    scores, tallies = {}, defaultdict(list)
    r = forward_excess(train, opens, closes, liq, horizons=(21,), side="BUY", tag="_train")
    # recompute per-client (the helper aggregates, so redo the loop cheaply per client)
    idx = closes.index
    for _, d in train[train["side"] == "BUY"].iterrows():
        sym = d["symbol"]
        if sym not in closes.columns:
            continue
        pos = idx.searchsorted(pd.Timestamp(d["date"]), side="right")
        j = pos + 21
        if j >= len(idx):
            continue
        try:
            if liq.iloc[pos].get(sym, 0) < MIN_TURNOVER_CR:
                continue
            entry, px = opens.iloc[pos].get(sym), closes.iloc[j].get(sym)
        except Exception:
            continue
        if not entry or entry != entry or entry <= 0 or not px or px != px:
            continue
        b = window_benchmark(opens, closes, liq, pos, 21)
        if b is None:
            continue
        tallies[d["client_norm"]].append(((px / entry - 1.0) - b) * 10_000)

    MIN_TRAIN_TRADES = 15
    for c, v in tallies.items():
        if len(v) >= MIN_TRAIN_TRADES:
            scores[c] = statistics.mean(v)
    print(f"  clients with >= {MIN_TRAIN_TRADES} training buys: {len(scores):,}")
    if len(scores) < 40:
        print("  too few clients to form a smart-money list. Stopping.")
        return
    ranked = sorted(scores, key=lambda c: -scores[c])
    n_top = max(20, len(ranked) // 10)
    smart, dumb = set(ranked[:n_top]), set(ranked[-n_top:])
    print(f"  top decile ({n_top} clients) mean train excess: "
          f"{statistics.mean([scores[c] for c in smart]):+.0f} bps")
    print(f"  bottom decile mean train excess: "
          f"{statistics.mean([scores[c] for c in dumb]):+.0f} bps\n")

    show(forward_excess(test[test["client_norm"].isin(smart)], opens, closes, liq,
                        side="BUY", tag="SMART clients, OOS buys"))
    show(forward_excess(test[test["client_norm"].isin(dumb)], opens, closes, liq,
                        side="BUY", tag="BOTTOM clients, OOS buys"))
    show(forward_excess(test, opens, closes, liq, side="BUY", tag="ALL directional, OOS (control)"))

    print("\n" + "=" * 104)
    print("READ")
    print("=" * 104)
    print("  If SMART >> ALL >> BOTTOM out of sample, client identity carries information and the")
    print("  ranking persists. If SMART ~= ALL, the client name adds nothing over the deal itself.")
    print("  If nothing beats zero, disclosed bulk deals do not predict returns at all.")


if __name__ == "__main__":
    main()
