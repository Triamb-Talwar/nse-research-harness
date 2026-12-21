"""
Weekly factor mining runner.
Run every Sunday: python alpha/run_factor_mining.py

PRIMARY: Hand-crafted IC-based factor evaluation on NSE data.
         QuantaAlpha (evolutionary LLM search) is NOT usable out-of-box for NSE
         — it is hardcoded for Chinese markets (Qlib/CSI300). It would require
         converting NSE OHLCV → Qlib binary format + data provider changes.
         If you ever do that integration, the correct API is:
             from quantaalpha.pipeline.factor_mining import main as qa_main
             qa_main(direction="NSE momentum factors", step_n=100)
         and it needs OPENAI_API_KEY + OPENAI_BASE_URL env vars set.

WHAT THIS SCRIPT DOES:
  1. Downloads 1 year of daily OHLCV for all Nifty 50 stocks
  2. Evaluates 8 factor expressions on each stock
  3. Computes IC (Information Coefficient) vs 21-day forward return
  4. Keeps factors with IC > 0.05 and positive RankIC
  5. Saves survivors to alpha/factors/ as JSON
  6. The screener loads these every morning to rank stocks

Run time: ~5-10 minutes (data fetch is the bottleneck).
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import argparse
import json
from datetime import date, timedelta
from pathlib import Path
from config import NIFTY_50, FACTORS_DIR, OPENROUTER_API_KEY, LLM_HEAVY


def main():
    parser = argparse.ArgumentParser(description="Run IC-based factor mining on NSE Nifty 50")
    parser.add_argument("--universe", default="nifty50")
    parser.add_argument("--lookback", type=int, default=252, help="Trading days lookback")
    args = parser.parse_args()

    print(f"[factor_mining] Starting NSE factor mining — {date.today()}")
    print(f"  Universe : {args.universe} ({len(NIFTY_50)} symbols)")
    print(f"  Lookback : {args.lookback} trading days (~1 year)")
    print()

    _run_ic_factor_mining(args)


def _run_ic_factor_mining(args):
    """
    Evaluate a set of quant factor expressions on NSE Nifty 50.
    Computes IC vs 21-day forward return, keeps IC > 0.05 + positive RankIC.
    """
    import numpy as np
    from data.fetch_historical import get_historical_ohlcv

    # Factor library: standard quant factors known to work on NSE
    # Expression syntax: Python expressions with these variables available:
    #   close, open, high, low, vol (pandas Series), returns (pct_change), pd, np
    candidate_factors = [
        {
            "name": "momentum_6m_vol_adj",
            "expression": "(close.iloc[-1] / close.iloc[-126] - 1) / (returns.std() * (252**0.5))",
            "description": "6-month return divided by annualised vol (Sharpe-like momentum)",
        },
        {
            "name": "momentum_12m_skip1m",
            "expression": "(close.iloc[-22] / close.iloc[-252] - 1) / (returns.std() * (252**0.5))",
            "description": "12-month momentum skipping last month (avoids short-term reversal)",
        },
        {
            "name": "volume_price_trend",
            "expression": "(vol.tail(5).mean() / vol.tail(20).mean() - 1) * returns.tail(5).mean()",
            "description": "Volume-confirmed short-term price trend",
        },
        {
            "name": "price_range_efficiency",
            "expression": "(close.iloc[-1] - low.tail(20).min()) / (high.tail(20).max() - low.tail(20).min() + 1e-9)",
            "description": "Price position within 20-day high-low range",
        },
        {
            "name": "mean_reversion_short",
            "expression": "-(returns.tail(5).sum())",
            "description": "5-day mean reversion signal (negative = contrarian)",
        },
        {
            "name": "volatility_trend",
            "expression": "-(returns.tail(10).std() / returns.tail(30).std() - 1)",
            "description": "Decreasing short-term vol vs long-term (low vol = rising trend)",
        },
        {
            "name": "ema_crossover_strength",
            "expression": "(close.ewm(span=9,adjust=False).mean().iloc[-1] / close.ewm(span=21,adjust=False).mean().iloc[-1] - 1)",
            "description": "EMA 9/21 crossover strength",
        },
        {
            "name": "high_low_momentum",
            "expression": "(high.tail(5).max() / low.tail(20).min() - 1) * np.sign(returns.tail(5).mean())",
            "description": "Upper breakout relative to recent lows, direction-adjusted",
        },
    ]

    print(f"[factor_mining] Evaluating {len(candidate_factors)} candidate factors on {len(NIFTY_50)} stocks...")
    print("[factor_mining] Fetching OHLCV data (this takes a few minutes)...\n")

    all_scores = {sym: {} for sym in NIFTY_50}
    all_fwd_returns = {}
    fetched = 0

    for sym in NIFTY_50:
        df = get_historical_ohlcv(sym, days=args.lookback + 60, interval="1d")
        if df is None or len(df) < 130:
            print(f"  [skip] {sym}: insufficient data")
            continue

        close = df["close"]
        # 21-trading-day forward return for IC calculation (last available point)
        if len(close) >= 21:
            fwd_return = float(close.iloc[-1] / close.iloc[-22] - 1)
            all_fwd_returns[sym] = fwd_return
        else:
            continue

        ns = {
            "close":   close,
            "open":    df["open"],
            "high":    df["high"],
            "low":     df["low"],
            "vol":     df["volume"],
            "returns": close.pct_change(),
            "pd":      __import__("pandas"),
            "np":      np,
        }
        for factor in candidate_factors:
            try:
                val = eval(factor["expression"], {"__builtins__": {}}, ns)  # noqa: S307
                if isinstance(val, float) and not np.isnan(val) and np.isfinite(val):
                    all_scores[sym][factor["name"]] = val
            except Exception:
                pass

        fetched += 1
        print(f"  ✓ {sym}", end="\r")

    print(f"\n[factor_mining] Fetched data for {fetched}/{len(NIFTY_50)} symbols\n")

    if fetched < 10:
        print("[factor_mining] ERROR: Too few symbols fetched. Check data connection.")
        sys.exit(1)

    # Compute IC for each factor
    surviving = []
    print(f"{'Factor':<36} {'IC':>8}  {'RankIC':>8}  {'N':>4}  Result")
    print("-" * 70)

    for factor in candidate_factors:
        name = factor["name"]
        factor_vals, fwd_rets = [], []

        for sym in all_fwd_returns:
            fv = all_scores[sym].get(name)
            if fv is not None:
                factor_vals.append(fv)
                fwd_rets.append(all_fwd_returns[sym])

        if len(factor_vals) < 10:
            print(f"{name:<36} {'N/A':>8}  {'N/A':>8}  {len(factor_vals):>4}  ✗ not enough data")
            continue

        fv_arr  = np.array(factor_vals)
        fr_arr  = np.array(fwd_rets)
        ic      = float(np.corrcoef(fv_arr, fr_arr)[0, 1])
        rank_ic = float(np.corrcoef(
            np.argsort(np.argsort(fv_arr)),
            np.argsort(np.argsort(fr_arr)),
        )[0, 1])

        passed = ic >= 0.05 and rank_ic > 0
        tag    = "✓ PASS" if passed else "✗ FAIL"
        print(f"{name:<36} {ic:>+8.4f}  {rank_ic:>+8.4f}  {len(factor_vals):>4}  {tag}")

        if passed:
            surviving.append({**factor, "ic": round(ic, 6), "rank_ic": round(rank_ic, 6)})

    _save_factors(surviving)


def _save_factors(factors: list):
    """Save surviving factors to alpha/factors/ directory."""
    FACTORS_DIR.mkdir(parents=True, exist_ok=True)

    for fp in FACTORS_DIR.glob("*.json"):
        fp.unlink()

    today = date.today().isoformat()
    for factor in factors:
        name = factor.get("name", "unnamed")
        fp   = FACTORS_DIR / f"{name}.json"
        with open(fp, "w") as f:
            json.dump({**factor, "mined_on": today}, f, indent=2)

    print(f"\n[factor_mining] {'=' * 50}")
    if factors:
        print(f"[factor_mining] {len(factors)} factor(s) saved to alpha/factors/")
        for f in factors:
            print(f"  ✓ {f.get('name', '?'):<36} IC={f.get('ic', 0):+.4f}")
        print("[factor_mining] Screener will use these factors from tomorrow's morning run.")
    else:
        print("[factor_mining] No factors survived IC threshold.")
        print("  ⚠ Screener will fall back to momentum bootstrap.")
        print("  Consider lowering --lookback or checking data quality.")
    print(f"[factor_mining] {'=' * 50}")


if __name__ == "__main__":
    main()
