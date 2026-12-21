"""
Daily-bar signal hunting — Phase 1 of the post-2026-08-25 edge search.

WHY THIS EXISTS
    The intraday work (backtest/signal_quality.py) showed every 5m setup carries ~0 gross
    information against a 23 bps round-trip cost. Two structural reasons to move to daily bars:

      1. COST RATIO. Intraday you must capture ~46% of the available move just to break even.
         At a 20-day hold the cost is 11% of the typical move — a 4x easier problem.
             intraday  23.0 bps cost vs  ~50 bps typical move
             5-day     41.7 bps cost vs  184 bps
             20-day    41.7 bps cost vs  384 bps
      2. SAMPLE SIZE. yfinance gives 60 days of 5m bars but 5+ years of daily bars.
         The intraday conclusions rested on 58 days; here we get n in the tens of thousands.

METHOD (market-neutral, no lookahead)
    Every signal is computed from data strictly at or before bar t, and ENTRY IS AT THE NEXT
    BAR'S OPEN (except gap_fade/gap_follow, where the gap is observable at the open you trade).
    Forward return is measured from the entry price, minus the equal-weight universe return
    over the same window, signed by direction, reported in basis points with a t-stat.

    Fees are EXCLUDED — this measures gross information. Compare the result to COST_BAR_BPS.

PASS BAR
    mean excess > 41.7 bps (delivery round trip) AND |t| > 2.
"""
import sys, os, math, statistics
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

HORIZONS = (1, 3, 5, 10, 20)
COST_BAR_BPS = 41.7          # delivery/CNC round trip on a Rs50k position
INTRADAY_BAR_BPS = 23.0


# ── data ────────────────────────────────────────────────────────────────────
def load_daily(symbols, years=5):
    """Batch-download daily OHLCV. Returns {symbol: DataFrame(open,high,low,close,volume)}."""
    import yfinance as yf
    tickers = {s: (s if s.endswith(".NS") else f"{s}.NS") for s in symbols}
    raw = yf.download(list(tickers.values()), period=f"{years}y", interval="1d",
                      progress=False, auto_adjust=True, group_by="ticker", threads=True)
    out = {}
    for sym, tk in tickers.items():
        try:
            df = raw[tk].dropna()
        except Exception:
            continue
        if len(df) < 300:
            continue
        df = df.rename(columns=str.lower)
        if not {"open", "high", "low", "close", "volume"} <= set(df.columns):
            continue
        out[sym] = df
    return out


def _market_curve(data):
    """Equal-weight mean daily close-to-close return across the universe."""
    return pd.concat([df["close"].pct_change() for df in data.values()], axis=1).mean(axis=1)


def market_open_close(data):
    """
    Equal-weight mean SAME-SESSION open->close return across the universe, per date.

    This is the correct benchmark for any strategy that enters at the open and exits at that
    day's close. Benchmarking an open->close stock return against a close->close market return
    mixes windows and silently credits the strategy with the market's overnight move.
    """
    per = {}
    for sym, df in data.items():
        per[sym] = df["close"] / df["open"] - 1.0
    return pd.DataFrame(per).mean(axis=1)


# ── signal generators: each yields (signal_date, symbol, side, entry_mode) ──
# Entry is the NEXT bar's open unless noted. No value from after the signal bar decides anything.

def sig_gap_fade(data, threshold=0.02):
    """Gap >|threshold| at the open fades back toward the prior close. Entry at that same open."""
    for sym, df in data.items():
        gap = df["open"] / df["close"].shift(1) - 1.0
        for dt, g in gap.items():
            if pd.isna(g) or abs(g) < threshold:
                continue
            yield (dt, sym, "SHORT" if g > 0 else "LONG", "same_open")


def sig_gap_follow(data, threshold=0.02):
    """Inverse of gap_fade — gaps continue. Tested because today's intraday signals were inverted."""
    for sym, df in data.items():
        gap = df["open"] / df["close"].shift(1) - 1.0
        for dt, g in gap.items():
            if pd.isna(g) or abs(g) < threshold:
                continue
            yield (dt, sym, "LONG" if g > 0 else "SHORT", "same_open")


def sig_52w_breakout(data, vol_mult=1.5, lookback=252):
    """Close at a 252-day high on above-average volume. Entry next open."""
    for sym, df in data.items():
        roll_max = df["close"].rolling(lookback).max()
        avg_vol = df["volume"].rolling(20).mean()
        hit = (df["close"] >= roll_max) & (df["volume"] > avg_vol * vol_mult)
        for dt in df.index[hit.fillna(False)]:
            yield (dt, sym, "LONG", "next_open")


def sig_sector_rel_momentum(data, lookback=20, top_frac=0.10):
    """Within each sector, long the top decile of trailing 20d return. Entry next open."""
    try:
        from agents.macro_scanner import SYMBOL_TO_SECTOR
    except Exception:
        SYMBOL_TO_SECTOR = {}
    rets = pd.DataFrame({s: df["close"].pct_change(lookback) for s, df in data.items()})
    sectors = {}
    for s in data:
        sectors.setdefault(SYMBOL_TO_SECTOR.get(s, "unknown"), []).append(s)
    for dt, row in rets.iterrows():
        for sec, syms in sectors.items():
            vals = row[[s for s in syms if s in row.index]].dropna()
            if len(vals) < 5:
                continue
            k = max(1, int(len(vals) * top_frac))
            for sym in vals.nlargest(k).index:
                yield (dt, sym, "LONG", "next_open")


def sig_event_drift_proxy(data, vol_mult=3.0, move=0.03):
    """
    PROXY for post-earnings drift: a >3x volume day with a >3% move is very likely an event day.
    Direction follows the move (drift continuation). Entry next open.
    NOTE: a proxy — true earnings dates are not available in bulk history from yfinance.
    """
    for sym, df in data.items():
        avg_vol = df["volume"].rolling(20).mean()
        chg = df["close"] / df["close"].shift(1) - 1.0
        hit = (df["volume"] > avg_vol * vol_mult) & (chg.abs() > move)
        for dt in df.index[hit.fillna(False)]:
            yield (dt, sym, "LONG" if chg.loc[dt] > 0 else "SHORT", "next_open")


# ── evaluation ──────────────────────────────────────────────────────────────
def evaluate(data, trigger_iter, horizons=HORIZONS, max_triggers=200_000):
    mkt_cum = (1 + _market_curve(data).fillna(0)).cumprod()
    buckets = {h: [] for h in horizons}
    n_trig = 0
    for dt, sym, side, entry_mode in trigger_iter:
        df = data.get(sym)
        if df is None:
            continue
        try:
            i = df.index.get_loc(dt)
        except KeyError:
            continue
        j0 = i if entry_mode == "same_open" else i + 1
        if j0 >= len(df):
            continue
        entry_px = df["open"].iloc[j0]
        if not entry_px or pd.isna(entry_px):
            continue
        n_trig += 1
        if n_trig > max_triggers:
            break
        sign = 1.0 if side == "LONG" else -1.0
        for h in horizons:
            j1 = j0 + h
            if j1 >= len(df):
                continue
            stock = df["close"].iloc[j1] / entry_px - 1.0
            try:
                m0, m1 = mkt_cum.iloc[j0], mkt_cum.iloc[j1]
                mret = (m1 / m0 - 1.0) if m0 else 0.0
            except Exception:
                mret = 0.0
            buckets[h].append(sign * (stock - mret) * 10_000)
    res = {"n_triggers": n_trig, "horizons": {}}
    for h, vals in buckets.items():
        if len(vals) < 100:
            res["horizons"][h] = None
            continue
        n = len(vals)
        mean = statistics.mean(vals)
        sd = statistics.pstdev(vals) or 1e-9
        res["horizons"][h] = {"n": n, "mean_bps": mean, "t": mean / (sd / math.sqrt(n)),
                              "hit": sum(1 for v in vals if v > 0) / n * 100}
    return res


SIGNALS = {
    "gap_fade":          sig_gap_fade,
    "gap_follow":        sig_gap_follow,
    "52w_breakout":      sig_52w_breakout,
    "sector_rel_mom":    sig_sector_rel_momentum,
    "event_drift_proxy": sig_event_drift_proxy,
}


def main():
    from config import TRADING_UNIVERSE
    universe = list(dict.fromkeys(TRADING_UNIVERSE))
    print(f"loading {len(universe)} symbols, 5y daily bars...", flush=True)
    data = load_daily(universe, years=5)
    bars = sum(len(d) for d in data.values())
    print(f"loaded {len(data)} symbols / {bars:,} bars\n", flush=True)
    print(f"PASS BAR: mean excess > {COST_BAR_BPS} bps (delivery round trip) AND |t| > 2")
    print("(gross excess return vs equal-weight universe, fees excluded)\n", flush=True)

    hdr = f"{'signal':<19}{'trig':>7} | " + " | ".join(
        f"{h:>2}d:{'bps':>7}{'t':>6}{'hit%':>6}" for h in HORIZONS)
    print(hdr)
    print("-" * len(hdr))
    winners = []
    for name, fn in SIGNALS.items():
        res = evaluate(data, fn(data))
        cells = []
        for h in HORIZONS:
            d = res["horizons"].get(h)
            if not d:
                cells.append(f"{'--':>7}{'--':>6}{'--':>6}")
                continue
            cells.append(f"{d['mean_bps']:>7.1f}{d['t']:>6.2f}{d['hit']:>6.1f}")
            if d["mean_bps"] > COST_BAR_BPS and abs(d["t"]) > 2:
                winners.append((d["mean_bps"], name, h, d))
        print(f"{name:<19}{res['n_triggers']:>7} | " + " | ".join(cells), flush=True)

    print(f"\n=== CLEARS THE {COST_BAR_BPS} bps COST BAR WITH |t| > 2 ===")
    if not winners:
        print("  NONE.")
    for bps, name, h, d in sorted(winners, reverse=True):
        print(f"  {name} @ {h}d: {bps:+.1f} bps gross, t={d['t']:.2f}, hit {d['hit']:.1f}%, "
              f"n={d['n']:,}  ->  NET {bps - COST_BAR_BPS:+.1f} bps after cost")
    print("\nNOT TESTABLE OFFLINE: index_rebalance_flow — needs historical NSE index-change")
    print("announcements, which are not in yfinance. Would require scraping NSE circulars.")


if __name__ == "__main__":
    main()
