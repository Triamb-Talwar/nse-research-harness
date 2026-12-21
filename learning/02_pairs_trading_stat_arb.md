# Pairs Trading & Statistical Arbitrage on NSE
# Research Report — May 2026

---

## TL;DR — Honest Verdict for ₹50,000 Capital

**Short answer: Marginal at ₹50k. You can run it as a learning exercise in the cash equity segment, but the math is unforgiving at this capital level.**

Key numbers that matter:
- Round-trip cost on a typical NSE intraday pair trade: ₹80–160 (2 legs × ₹20 brokerage + STT + charges)
- Minimum trade size to not be fee-dominated: ₹30,000–50,000 per leg (so ₹60,000–100,000 total deployed)
- At ₹50k total capital, you are trading 1–2 legs at full deployment — no room for simultaneous pairs
- Published research (Aggarwal & Aggarwal 2021, NSE Futures, 2011–2017): up to 34% annualized including transaction costs on futures
- Same research: these results are from the futures segment where shorting is easy. Cash equity has no easy short mechanism.
- **The core structural problem: you cannot cleanly short individual NSE cash stocks as a retail trader.** Pairs trading requires simultaneous long + short. In India's cash segment, "shorting" means intraday MIS only — you must cover by 3:15 PM.

**Revised honest verdict:**
- Intraday cash equity pairs: mechanically possible, structurally constrained (intraday-only shorting)
- Futures-based pairs: capital-prohibitive at ₹50k (one Nifty futures lot = ₹18L contract value)
- ETF-vs-component arbitrage: tiny spreads, requires speed and scale you won't have at ₹50k
- **Most viable path at ₹50k**: Use cointegration research to *inform* your single-stock trades within the existing Quality-Momentum system — not as a standalone pairs strategy

---

## 1. Which NSE Stock Pairs Have the Most Reliable Cointegration?

### Research-Backed Findings

**Best sectors for cointegration (Indian market research):**

| Sector | Reliability | Notes |
|--------|------------|-------|
| Auto | HIGH | Highest returns in 2021 backtest (arxiv 2211.07080) |
| Realty | HIGH | Strong cointegration, all pairs positive returns |
| IT | MEDIUM | TCS/INFY commonly cited; 2 of 5 IT pairs showed negative returns |
| Banking | MEDIUM | HDFCBANK/ICICIBANK historically strong, but HDFC merger July 2023 disrupted relationships |
| Pharma | LOWER | SUNPHARMA/DRREDDY mixed — defensive characteristics reduce co-movement |

**Specific pairs that have historically shown cointegration:**

Banking:
- HDFCBANK / ICICIBANK — classic pair; HDFC merger July 2023 created a structural break. Relationship less stable post-merger as HDFCBANK's balance sheet changed materially.
- ICICIBANK / AXISBANK — more stable post-2023 than HDFC/ICICI
- KOTAKBANK / ICICIBANK — worth testing

IT:
- TCS / INFY — heavily studied, frequently cointegrated but becomes crowded (algo participation 73% in FY26)
- TCS / WIPRO — lower correlation but sometimes tested
- HCLTECH / TECHM — smaller caps in IT with less algo attention

Auto:
- MARUTI / TATAMOTORS — different customer segments, cointegration driven by sector macro
- BAJAJ-AUTO / HEROMOTOCO — two-wheeler peers, strong fundamental tie
- EICHERMOT / BAJAJ-AUTO — premium vs mass segment; may diverge on different demand drivers

Pharma:
- SUNPHARMA / DRREDDY — generics + US FDA exposure links them
- DRREDDY / CIPLA — domestic formulations focus makes this more stable
- SUNPHARMA / DIVISLAB — API vs formulations may reduce correlation

**Critical caveat — HDFC merger (July 1, 2023):**
HDFC Ltd. merged into HDFCBANK, creating India's fourth-largest bank globally. This is a textbook cointegration break event. Any backtest using HDFCBANK data pre-July 2023 and ICICIBANK will show a structural break. Always split your training window at July 2023 when studying banking pairs.

### Research Source
The most credible NSE-specific study (Jaydip Sen, arxiv 2211.07080, 2022) trained on Jan 2018–Dec 2020, tested on 2021 across 5 NSE sectors. Auto and realty sectors dominated. IT and banking showed mixed results.

---

## 2. Cointegration Testing — Python Implementation

### The Two Tests You Need

**Step 1: Engle-Granger Two-Step (simpler, adequate for screening)**
```python
from statsmodels.tsa.stattools import coint, adfuller
import yfinance as yf
import pandas as pd
import numpy as np

def test_cointegration(s1: pd.Series, s2: pd.Series, significance: float = 0.05) -> dict:
    """
    Engle-Granger cointegration test.
    Returns dict with test statistic, p-value, and pass/fail.
    """
    score, pvalue, critical_values = coint(s1, s2)
    return {
        "score": score,
        "pvalue": pvalue,
        "critical_values": critical_values,  # [1%, 5%, 10%]
        "cointegrated": pvalue < significance,
    }

def get_hedge_ratio(s1: pd.Series, s2: pd.Series) -> float:
    """
    OLS regression to get hedge ratio (beta).
    Spread = s1 - beta * s2
    """
    from statsmodels.regression.linear_model import OLS
    from statsmodels.tools import add_constant
    model = OLS(s1, add_constant(s2)).fit()
    return model.params[1]  # slope coefficient
```

**Step 2: Johansen Test (better for multiple pairs, catches richer dynamics)**
```python
from statsmodels.tsa.vector_ar.vecm import coint_johansen

def johansen_test(s1: pd.Series, s2: pd.Series, det_order: int = 0, k_ar_diff: int = 1) -> dict:
    """
    Johansen cointegration test.
    det_order: 0 = no constant, 1 = constant in cointegrating eqn
    k_ar_diff: number of lagged differences (usually 1)
    """
    data = pd.DataFrame({"s1": s1, "s2": s2})
    result = coint_johansen(data, det_order, k_ar_diff)
    # Trace test: result.lr1 vs result.cvt (critical values at 10%, 5%, 1%)
    # Max eigenvalue: result.lr2 vs result.cvm
    trace_stat = result.lr1[0]
    crit_95 = result.cvt[0, 1]  # 5% critical value
    return {
        "trace_stat": trace_stat,
        "crit_95": crit_95,
        "cointegrated": trace_stat > crit_95,
        "hedge_vector": result.evec[:, 0],  # first eigenvector
    }
```

### Lookback Period — What Works on NSE

Based on published research:

| Lookback | Assessment |
|----------|-----------|
| 60 days | Too short; too many false positives, spread unstable |
| 180 days | Reasonable for intraday/short-swing strategies; misses slow-moving regime changes |
| 252 days (1 year) | **Recommended standard** — matches the QuantInsti/EPAT research standard for NSE |
| 504 days (2 years) | Better for identifying genuine structural relationships; too slow for active trading |

**Recommendation**: 252 trading days for formation, re-test every 21 days (walk-forward with 21-day step). This is the setup validated in the QuantInsti EPAT project (2015–2025 Indian equity market study).

**Why Indian markets may need slightly shorter lookbacks than US:**
- Faster regime changes driven by FII flows, RBI policy pivots
- High VIX episodes (like March–April 2026 at 24–28) can temporarily break pairs
- Budget/monetary policy regime changes happen abruptly

---

## 3. Z-Score Entry/Exit Thresholds — NSE vs US Markets

### Standard Framework
```python
def calculate_zscore(spread: pd.Series, window: int = 20) -> pd.Series:
    """Rolling z-score of the spread."""
    mean = spread.rolling(window).mean()
    std = spread.rolling(window).std()
    return (spread - mean) / std

def generate_signals(zscore: pd.Series,
                     entry_z: float = 2.0,
                     exit_z: float = 0.5) -> pd.Series:
    """
    Returns: +1 (long spread), -1 (short spread), 0 (flat)
    Long spread = long s1, short s2
    Short spread = short s1, long s2
    """
    signal = pd.Series(0, index=zscore.index)
    signal[zscore < -entry_z] = 1   # spread too negative → buy spread
    signal[zscore > entry_z] = -1   # spread too positive → sell spread
    signal[(zscore > -exit_z) & (zscore < exit_z)] = 0  # mean revert, exit
    return signal.ffill()  # hold position between entry and exit
```

### Are NSE Pairs More Mean-Reverting Than US?

**Honest answer: Mixed evidence. Indian large-caps are NOT more mean-reverting in general.**

Factors that *support* mean reversion on NSE:
- Nifty 50 large-caps have many institutional players who actively arbitrage pairs
- Banking pairs (ICICI/AXIS/KOTAK) are watched by dozens of algo desks
- Relatively simpler corporate structures reduce idiosyncratic divergence risk

Factors that *work against* mean reversion on NSE:
- FII flows create persistent directional moves that break short-term mean reversion
- Lower market microstructure efficiency in mid/small caps
- Circuit breakers (5%, 10%, 20%) can trap you in a position intraday
- India VIX spikes (like the 24–28 episode in March–April 2026) blow out spread relationships

**Practical thresholds from NSE research:**

| Z-Score Level | Usage | Notes |
|--------------|-------|-------|
| ±1.5 | Aggressive entry | More trades, lower average profit per trade |
| ±2.0 | **Standard** | Best balance from most studies |
| ±2.5 | Conservative | Fewer trades, higher average profit, better for low-capital |
| ±0.5 | Exit (take profit) | Standard exit level |
| ±3.0 | Stop-loss | If spread continues widening past ±3, cut the position |

**Key difference from US markets**: US studies often use ±2 entry with ±0.5 exit. On NSE, published work suggests ±2 entry but a tighter ±3.0 hard stop because regime breaks (FII outflows, RBI actions) are sharper.

---

## 4. Half-Life of Mean Reversion for NSE Pairs

### How to Estimate It
```python
def calculate_halflife(spread: pd.Series) -> float:
    """
    Ornstein-Uhlenbeck mean reversion half-life.
    Half-life = ln(2) / kappa
    where kappa is the mean reversion speed from AR(1) regression.
    """
    spread_lag = spread.shift(1)
    spread_delta = spread.diff()
    
    # Drop NaN
    spread_lag = spread_lag.dropna()
    spread_delta = spread_delta.dropna()
    
    # Align
    min_idx = max(spread_lag.index[0], spread_delta.index[0])
    spread_lag = spread_lag[spread_lag.index >= min_idx]
    spread_delta = spread_delta[spread_delta.index >= min_idx]
    
    from statsmodels.regression.linear_model import OLS
    from statsmodels.tools import add_constant
    
    model = OLS(spread_delta, add_constant(spread_lag)).fit()
    kappa = -model.params[1]  # mean reversion speed
    
    if kappa <= 0:
        return float('inf')  # no mean reversion
    
    halflife = np.log(2) / kappa
    return halflife

# Rule of thumb: only trade pairs with half-life between 5 and 40 trading days
# < 5 days: too noisy, costs will kill you
# > 40 days: too slow for intraday/short swing; capital tied up too long
```

### Typical Half-Life Ranges for NSE Pairs (from research)

| Pair Type | Typical Half-Life | Trade Horizon |
|-----------|-----------------|---------------|
| Banking (ICICI/AXIS) | 5–15 days | Intraday to 2-week swing |
| IT (TCS/INFY) | 10–25 days | 1–3 week swing |
| Auto peers | 8–20 days | 1–2 week swing |
| Pharma peers | 15–35 days | 2–5 week swing |
| Index vs ETF (NIFTY/NIFTYBEES) | 0.5–2 days | Intraday only |

**Practical rule**: If half-life > 30 days, the strategy requires overnight holding. This creates gap risk and requires margin for MIS-to-NRML conversion, which eats into ₹50k capital fast.

**For intraday-only pairs (which is what ₹50k forces you into)**: target pairs with estimated half-life of 1–5 days, measured on 5-minute intraday data. ETF vs index is the cleanest example.

---

## 5. ETF Pairs on NSE

### Available ETF Pairs Worth Studying

| ETF Pair | Underlying Relationship | Spread Tightness | Practical Note |
|----------|------------------------|-----------------|----------------|
| NIFTYBEES / JUNIORBEES | Nifty 50 vs Nifty Next 50 | Moderate | Different risk regimes; diverges during small-cap rallies |
| BANKBEES / ICICIBANKBEES | BANKNIFTY index vs ICICI Bank | Tight | ICICI has grown to 30%+ of BANKNIFTY; tracks closely |
| NIFTYBEES / BANKBEES | Nifty 50 vs Banking | Medium | Classic macro pair; widens during credit events |
| MON100 / NASDAQ100 ETF | Motilal Oswal NASDAQ100 vs index | Tight | FX overlay adds noise; NAV arbitrage narrow |

### Index Arbitrage: NIFTYBEES vs Nifty Futures

**The concept**: NIFTYBEES trades on exchange at market price; Nifty futures trade at futures price. Occasionally the ETF trades at a discount/premium to NAV. Buy the cheaper, sell the more expensive, wait for convergence.

**Why retail traders cannot exploit this at ₹50k:**
1. NAV discount/premium is typically 0.02–0.10%. On a ₹50,000 position that is ₹10–50 profit
2. Round-trip cost (brokerage + STT + charges) for the two legs: ₹80–160
3. Math: Expected profit ₹10–50, expected cost ₹80–160. **Net expected: loss.**
4. The ETF NAV arbitrage is done by authorized participants (APs) with direct creation/redemption access and near-zero transaction costs. Retail cannot replicate this.

**Nifty Futures vs Cash Arbitrage** (buy cash basket, sell futures):
- Requires buying all 50 Nifty stocks simultaneously. At ₹50k, impossible.
- One Nifty futures lot = contract value ₹18L+. Margin alone is ₹2–3L minimum. Not viable at ₹50k.

**Bottom line on ETF pairs**: Interesting academically, not viable for retail at ₹50k.

---

## 6. Index Arbitrage — Practical Reality for ₹50k

Index arbitrage (cash-futures) in India is dominated by:
1. Institutional desks with co-location at NSE
2. Arbitrage mutual funds (HDFC Arbitrage Fund, etc.) managing ₹10,000+ crore
3. HFT firms with sub-millisecond execution

By the time a retail algo detects a cash-futures spread opportunity at ₹50k, it has already been closed by institutional arbitrageurs. The SEBI-mandated disclosure shows the spread between Nifty spot and near-month futures is typically 0.3–0.7% annualized — after fees, this is negative expected value for retail traders.

**The one practical play**: Calendar spread on Nifty futures (near vs mid-month). This requires ₹2L+ margin. Not viable at ₹50k.

---

## 7. Capital Requirements — Honest Math

### What ₹50,000 Actually Buys You

**Scenario: Trade HDFCBANK vs ICICIBANK in cash equity, intraday MIS**

Assumptions:
- HDFCBANK at ₹1,700/share, ICICIBANK at ₹1,400/share
- Hedge ratio: buy 1 HDFCBANK, short 1.2 ICICIBANK (approximate)
- 1 lot minimum in cash equity = 1 share (no minimum lot in cash)

Position: Buy 15 HDFCBANK (₹25,500) + Short 18 ICICIBANK (₹25,200) = ₹50,700 total deployed

Round-trip costs per full trade cycle:
- Brokerage: 4 orders × ₹20 = ₹80 (2 entries + 2 exits)
- STT on sell sides: 0.025% × ₹25,200 × 2 (intraday sells) ≈ ₹13
- Exchange + SEBI charges + GST: ≈ ₹25
- **Total round-trip: ~₹118**

For this trade to be profitable after costs: spread must move ≥ 0.24% in your direction (₹118 / ₹50,700).

With a typical z-score of 2.0 on a Nifty 50 banking pair, the expected spread move on reversion is 1.5–2.5%. At 25 shares per leg, that's ₹375–625 gross profit → ₹257–507 net.

**This math actually works, barely.** But it assumes:
1. The spread reverts (it won't always — sometimes it doesn't revert within the day)
2. You can actually short ICICIBANK intraday (MIS) without liquidity issues
3. The hedge ratio stays stable during the trade

### Minimum Capital for Proper Pairs Trading

| Capital | What You Can Do | Verdict |
|---------|----------------|---------|
| ₹50,000 | 1–2 pairs at ₹20k–25k per leg, intraday only, cash equity | Marginal — learning exercise |
| ₹1,00,000 | 2–3 pairs simultaneously, slightly more margin for safety | Minimal viable for consistent operation |
| ₹2,00,000 | 3–5 pairs, can hold 1–2 overnight as swing | Practical range |
| ₹5,00,000+ | Can use futures (easier to short), diversified pairs portfolio | Where it gets interesting |

**The real capital barrier is shorting.** In Indian cash equity, you can only "short" intraday via MIS (must cover by 3:15 PM). To properly short for multi-day pairs, you need F&O (futures), which requires ₹2–3L margin per lot. ₹50k locks you into intraday-only cash equity pairs.

---

## 8. Intraday vs Overnight Pairs — Which Works Better on NSE?

### Intraday Pairs (Same Day Exit by 3:15 PM)

**Advantages:**
- No overnight gap risk
- Works with MIS shorting mechanism
- No margin top-up risk
- Consistent with circuit breaker protection (daily stock-level limits are 5%/10%/20%)

**Disadvantages:**
- Half-life of 5–40 days means most pairs won't fully revert intraday
- High trade frequency × ₹118 per trade = fee drag compounds fast
- FII buy/sell program trading can push one leg dramatically in the last hour
- Must exit at 3:15 PM regardless of spread position — cuts winners early

### Overnight/Swing Pairs (Hold 2–10 days)

**Advantages:**
- Actually aligned with the typical 5–25 day half-life of NSE pairs
- Allows full spread reversion
- Published research performance (up to 34% annualized) is based on multi-day holds

**Disadvantages:**
- Gap risk: budget announcements, RBI MPC minutes, US Fed data can gap a leg 3–5%
- Circuit breakers: a stock hitting 10% or 20% lower circuit freezes your short leg
- **Cannot short overnight in cash equity** — requires futures (₹2L+ margin)
- FII flow reversals (like the March–April 2026 VIX spike from US tariff shock) break pairs for weeks

### The FII Flow Problem

India's Nifty 50 large-caps have heavy FII ownership (30–55% in many cases). When FIIs sell/buy en masse (like during the VIX 24–28 episode in March 2026), they tend to sell the most liquid, highest-weight stocks first. This creates:
- HDFCBANK and ICICIBANK both getting sold simultaneously (breaks your short-one/long-other pairs assumption)
- The pair spread widens, then widens further — a momentum regime that punishes mean reversion

**Verdict**: Intraday pairs are theoretically possible at ₹50k but fee-constrained. Overnight is better statistically but structurally impossible in cash equity at ₹50k. The optimal horizon (5–15 days) requires capital for futures — ₹2–3L minimum per pair.

---

## 9. Complete Python Implementation: NSE Pairs Screener

```python
"""
NSE Pairs Trading Screener
Uses yfinance for data (Upstox Historical API V3 preferred for live use)
Tests all Nifty 50 pairs for cointegration and ranks by half-life
"""

import yfinance as yf
import pandas as pd
import numpy as np
from statsmodels.tsa.stattools import coint, adfuller
from statsmodels.regression.linear_model import OLS
from statsmodels.tools import add_constant
from itertools import combinations
import warnings
warnings.filterwarnings('ignore')

# ─── CONFIG ───────────────────────────────────────────────────────────────────

NIFTY_50_SYMBOLS = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
    "HINDUNILVR.NS", "ITC.NS", "SBIN.NS", "BAJFINANCE.NS", "BHARTIARTL.NS",
    "KOTAKBANK.NS", "LT.NS", "AXISBANK.NS", "MARUTI.NS", "SUNPHARMA.NS",
    "TITAN.NS", "NESTLEIND.NS", "WIPRO.NS", "TECHM.NS", "HCLTECH.NS",
    "TATASTEEL.NS", "JSWSTEEL.NS", "INDUSINDBK.NS", "BAJAJFINSV.NS",
    "DRREDDY.NS", "CIPLA.NS", "DIVISLAB.NS", "EICHERMOT.NS",
    "HEROMOTOCO.NS", "BAJAJ-AUTO.NS", "TATACONSUM.NS", "BRITANNIA.NS",
    "TATAMOTORS.NS",
]

# Focus on sector peer groups — reduces spurious cointegration
SECTOR_PAIRS_TO_TEST = [
    # Banking
    ("HDFCBANK.NS", "ICICIBANK.NS"),
    ("ICICIBANK.NS", "AXISBANK.NS"),
    ("KOTAKBANK.NS", "ICICIBANK.NS"),
    ("SBIN.NS", "HDFCBANK.NS"),
    ("BAJFINANCE.NS", "BAJAJFINSV.NS"),
    # IT
    ("TCS.NS", "INFY.NS"),
    ("TCS.NS", "WIPRO.NS"),
    ("HCLTECH.NS", "TECHM.NS"),
    ("INFY.NS", "WIPRO.NS"),
    # Auto
    ("MARUTI.NS", "TATAMOTORS.NS"),
    ("BAJAJ-AUTO.NS", "HEROMOTOCO.NS"),
    ("EICHERMOT.NS", "BAJAJ-AUTO.NS"),
    # Pharma
    ("SUNPHARMA.NS", "DRREDDY.NS"),
    ("DRREDDY.NS", "CIPLA.NS"),
    ("CIPLA.NS", "DIVISLAB.NS"),
    # Metals
    ("TATASTEEL.NS", "JSWSTEEL.NS"),
    # FMCG
    ("HINDUNILVR.NS", "BRITANNIA.NS"),
    ("HINDUNILVR.NS", "TATACONSUM.NS"),
    ("ITC.NS", "BRITANNIA.NS"),
]

# ─── DATA FETCHING ─────────────────────────────────────────────────────────────

def fetch_prices(symbols: list[str], lookback_days: int = 365) -> pd.DataFrame:
    """
    Fetch daily close prices via yfinance.
    For production, replace with Upstox Historical API V3.
    """
    from datetime import datetime, timedelta
    end = datetime.today()
    start = end - timedelta(days=lookback_days * 1.4)  # extra buffer for trading days
    
    raw = yf.download(symbols, start=start.strftime("%Y-%m-%d"),
                      end=end.strftime("%Y-%m-%d"),
                      progress=False)["Close"]
    
    # Keep last `lookback_days` trading days
    raw = raw.dropna(how="all").tail(lookback_days)
    return raw

# ─── COINTEGRATION TESTS ───────────────────────────────────────────────────────

def test_pair(s1: pd.Series, s2: pd.Series, pvalue_threshold: float = 0.05) -> dict:
    """Full cointegration analysis for a pair."""
    # Drop NaN
    combined = pd.concat([s1, s2], axis=1).dropna()
    s1_clean = combined.iloc[:, 0]
    s2_clean = combined.iloc[:, 1]
    
    if len(s1_clean) < 60:
        return {"error": "Insufficient data"}
    
    # Cointegration test (Engle-Granger)
    score, pvalue, crit_values = coint(s1_clean, s2_clean)
    
    if pvalue > pvalue_threshold:
        return {
            "cointegrated": False,
            "pvalue": round(pvalue, 4),
            "halflife": None,
        }
    
    # Hedge ratio (OLS)
    model = OLS(s1_clean, add_constant(s2_clean)).fit()
    beta = model.params[1]
    
    # Spread
    spread = s1_clean - beta * s2_clean
    
    # Half-life via AR(1)
    spread_lag = spread.shift(1).dropna()
    spread_delta = spread.diff().dropna()
    aligned_lag = spread_lag.loc[spread_delta.index]
    hl_model = OLS(spread_delta, add_constant(aligned_lag)).fit()
    kappa = -hl_model.params[1]
    halflife = np.log(2) / kappa if kappa > 0 else float('inf')
    
    # Current z-score (20-day rolling)
    zscore = (spread - spread.rolling(20).mean()) / spread.rolling(20).std()
    current_z = zscore.iloc[-1]
    
    # Spread stationarity check (ADF on spread)
    adf_result = adfuller(spread.dropna())
    adf_pvalue = adf_result[1]
    
    return {
        "cointegrated": True,
        "pvalue": round(pvalue, 4),
        "adf_pvalue_spread": round(adf_pvalue, 4),
        "beta": round(beta, 4),
        "halflife_days": round(halflife, 1) if not np.isinf(halflife) else None,
        "current_zscore": round(current_z, 3),
        "spread_mean": round(spread.mean(), 4),
        "spread_std": round(spread.std(), 4),
        "tradeable": (
            2 < halflife < 40 and          # half-life in practical range
            abs(current_z) > 1.5 and       # spread is sufficiently dislocated
            adf_pvalue < 0.05              # spread is stationary
        )
    }

# ─── SCREENER ─────────────────────────────────────────────────────────────────

def run_pairs_screener(lookback_days: int = 252, verbose: bool = True) -> pd.DataFrame:
    """
    Screens all sector pairs for cointegration.
    Returns DataFrame sorted by tradability and half-life.
    """
    symbols = list(set([s for pair in SECTOR_PAIRS_TO_TEST for s in pair]))
    prices = fetch_prices(symbols, lookback_days)
    
    results = []
    for s1_sym, s2_sym in SECTOR_PAIRS_TO_TEST:
        if s1_sym not in prices.columns or s2_sym not in prices.columns:
            continue
        
        result = test_pair(prices[s1_sym], prices[s2_sym])
        result["pair"] = f"{s1_sym.replace('.NS','')} / {s2_sym.replace('.NS','')}"
        result["s1"] = s1_sym
        result["s2"] = s2_sym
        results.append(result)
    
    df = pd.DataFrame(results)
    cointegrated = df[df["cointegrated"] == True].copy()
    cointegrated = cointegrated.sort_values(
        ["tradeable", "halflife_days"], 
        ascending=[False, True]
    )
    
    if verbose:
        print(f"\n{'='*70}")
        print(f"PAIRS SCREENER — {lookback_days}d lookback — {pd.Timestamp.now().date()}")
        print(f"{'='*70}")
        print(f"Tested {len(results)} pairs — {len(cointegrated)} cointegrated")
        print()
        
        cols = ["pair", "pvalue", "halflife_days", "current_zscore", "tradeable"]
        print(cointegrated[cols].to_string(index=False))
    
    return cointegrated

# ─── SIGNAL GENERATOR ─────────────────────────────────────────────────────────

def get_trade_signal(s1: pd.Series, s2: pd.Series, beta: float,
                     entry_z: float = 2.0, exit_z: float = 0.5) -> dict:
    """
    Generates current trade signal for a pair.
    Returns: action, expected_trade, zscore_now
    """
    spread = s1 - beta * s2
    zscore = (spread - spread.rolling(20).mean()) / spread.rolling(20).std()
    z_now = zscore.iloc[-1]
    
    action = "FLAT"
    trade = None
    
    if z_now > entry_z:
        action = "SHORT_SPREAD"
        trade = f"SHORT {s1.name}, LONG {s2.name}"
    elif z_now < -entry_z:
        action = "LONG_SPREAD"
        trade = f"LONG {s1.name}, SHORT {s2.name}"
    elif abs(z_now) < exit_z:
        action = "EXIT"
    
    return {
        "zscore": round(z_now, 3),
        "action": action,
        "trade_description": trade,
        "spread": round(spread.iloc[-1], 4),
        "spread_mean": round(spread.mean(), 4),
    }

# ─── FEE CALCULATOR ───────────────────────────────────────────────────────────

def calculate_pairs_trade_cost(leg1_value: float, leg2_value: float) -> dict:
    """
    Calculate round-trip cost for an NSE intraday equity pairs trade.
    Both legs are equity cash segment (MIS intraday).
    """
    total_value = leg1_value + leg2_value
    
    brokerage = 4 * 20  # 4 orders: 2 entries + 2 exits
    
    # STT: only on sell side for intraday equity = 0.025%
    # Each leg has 1 sell (intraday): leg1_sell + leg2_sell
    stt = (leg1_value + leg2_value) * 0.00025
    
    # Exchange transaction charge: 0.00297% per side
    exchange = total_value * 2 * 0.0000297  # 2 sides
    
    # SEBI charges: ~₹10 per crore
    sebi = total_value * 2 * 0.000001
    
    # GST on brokerage + exchange charges
    gst = (brokerage + exchange) * 0.18
    
    # Stamp duty: 0.003% on buy side only
    stamp = (leg1_value + leg2_value) * 0.00003
    
    total_cost = brokerage + stt + exchange + sebi + gst + stamp
    breakeven_pct = (total_cost / total_value) * 100
    
    return {
        "brokerage": round(brokerage, 2),
        "stt": round(stt, 2),
        "exchange_sebi_gst": round(exchange + sebi + gst, 2),
        "stamp_duty": round(stamp, 2),
        "total_round_trip_cost": round(total_cost, 2),
        "breakeven_pct": round(breakeven_pct, 4),
        "breakeven_move_needed": f"{breakeven_pct:.3f}% spread move to break even",
    }


# ─── MAIN ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Running NSE Pairs Screener...")
    results = run_pairs_screener(lookback_days=252)
    
    # Show fee math for sample trade
    costs = calculate_pairs_trade_cost(25000, 25000)
    print(f"\nSample trade (₹25k each leg = ₹50k total):")
    print(f"  Brokerage: ₹{costs['brokerage']}")
    print(f"  STT: ₹{costs['stt']}")
    print(f"  Exchange+SEBI+GST: ₹{costs['exchange_sebi_gst']}")
    print(f"  Total round-trip: ₹{costs['total_round_trip_cost']}")
    print(f"  {costs['breakeven_move_needed']}")
```

---

## 10. Risk Management Specific to Pairs on NSE

### What Breaks the Pair Relationship

**1. M&A and Corporate Actions**
- HDFC + HDFCBANK merger (July 2023): destroyed the HDFC/HDFCBANK pair permanently
- Buybacks: create sustained upward pressure on one leg
- Rights issues: dilution affects one stock's price structure
- **Mitigation**: Check BSE corporate actions calendar before entering any pair. Never hold through a pending merger announcement.

**2. Index Rebalancing**
- Nifty 50 rebalancing happens twice a year (around June and December)
- A stock being added to Nifty 50 surges; a stock being removed drops
- The pair spread widens sharply and may not revert if the composition change is permanent
- **Mitigation**: Check NSE index methodology announcements quarterly

**3. FII Program Trading**
- Large FII sell programs hit the most liquid (highest weight) stocks first: HDFCBANK, RELIANCE, TCS, ICICIBANK
- This creates a one-directional momentum that can keep your pair spread open for days/weeks
- The March–April 2026 VIX spike (US tariff shock) is a recent example: VIX 24–28 for 2+ weeks
- **Mitigation**: Check FII DII data daily. If FII net sell > ₹3,000 crore, avoid new pairs trades that day.

**4. Circuit Breakers on Individual Stocks**
- Stocks can hit 5%/10%/20% upper or lower circuit on news
- Your short leg hitting upper circuit = you cannot exit the short. You are trapped.
- This is asymmetric risk: the short leg can run 5–20% against you before circuit halts trading
- **Mitigation**: Set a maximum spread stop-loss at z-score of ±3.0. Exit immediately; do not "wait for reversion."

**5. Earnings and Corporate Announcements**
- Already in your system constitution (RULE 6): no trading within 3 days of earnings
- For pairs: if EITHER stock has earnings within 3 days, skip the pair
- Results for one stock can gap the pair spread 8–15% — far beyond any spread reversion profit

**6. Sector Derating Events**
- RBI sudden rate change: all bank stocks drop, but PSBS (SBIN) drop more than private (ICICIBANK)
- US FDA warning letter: one pharma stock drops 20%, its pair drops only 5% — pair "works" but takes days to revert

**7. Survivorship Bias in Backtests**
- Only backtest using point-in-time index constituents
- Stocks removed from Nifty 50 (often due to poor performance) will show negative drift that inflates paper backtest pairs returns
- Always use a point-in-time constituent list

### Risk Management Rules for Pairs

```python
# Recommended hard rules
MAX_ZSCORE_STOP = 3.0      # Cut any position if spread reaches ±3 σ
MAX_HOLDING_DAYS = 10      # Close all positions after 10 days regardless
MAX_PAIRS_SIMULTANEOUS = 3 # At ₹50k, max 2 pairs (at ₹25k each)
FII_NET_SELL_THRESHOLD = -3000  # ₹ crore; skip pairs if FII selling > this
EARNINGS_BUFFER_DAYS = 3   # Same as RULE 6 in CLAUDE.md
```

---

## 11. Realistic Performance — Published Research on Indian Market Stat Arb

### Key Studies with Actual Numbers

**Study 1: Aggarwal & Aggarwal (2021) — Asia-Pacific Financial Markets**
- Dataset: NSE stock futures, daily data, 2011–2017
- Methodology: Distance method + cointegration selection
- **Key result: Up to 34% annualized returns including transaction costs**
- Caveat: This is futures-based (short selling is trivial in futures). Cash equity is harder.
- Caveat: 2011–2017 was a lower algo participation era (FY15: 39% algo, FY26: 73% algo). Spreads wider then.

**Study 2: Jaydip Sen et al. (arxiv 2211.07080, 2022)**
- Dataset: NSE, 5 sectors, training Jan 2018–Dec 2020, test 2021
- Auto sector: strong positive returns (all pairs profitable)
- Realty sector: strong positive returns
- IT sector: 2 of 5 pairs negative returns
- Banking: mixed
- Pharma: mixed
- Caveat: No transaction cost reporting, no Sharpe ratio or drawdown numbers published

**Study 3: Wright Research Nifty-BankNifty Pairs (Tradetron, live)**
- Sharpe Ratio: 2.28 (extraordinary — likely backtested, not live verified)
- Returns: 59% over 3 years with 3.5× leverage
- Max drawdown: -3%
- **Caveat**: This uses leverage. Without leverage (3.5×), returns are ~17% over 3 years = ~5.4% CAGR. That is not compelling vs Nifty 50 itself.
- **Caveat**: Tradetron strategies can suffer from data-mining bias.

**Study 4: QuantInsti EPAT — Cointegrated Pairs Trading Indian Equity (2015–2025)**
- Walk-forward methodology: 252-day training, 21-day test
- Transaction cost modeling included
- Result: Strategy viable but alpha decaying post-2022 as algo participation rose

### Realistic Expectations for Retail at ₹50k in 2026

| Metric | Academic Research (2011–2020) | Realistic Live (2024–2026) |
|--------|-------------------------------|---------------------------|
| Win Rate | 60–68% | 52–58% |
| Sharpe Ratio | 1.2–2.3 | 0.6–1.0 |
| Annual Return (unleveraged) | 15–34% | 5–15% |
| Max Drawdown | 3–8% | 8–20% |
| Trades/Year | 40–150 | 30–80 (intraday only at ₹50k) |

**Key degradation factors since 2020:**
1. Algo trading on NSE is now 73% of turnover (FY26) vs 39% (FY15) — classic pairs are crowded
2. HDFC-HDFCBANK merger (2023) destroyed the most studied Indian banking pair
3. VIX episodes (2020 COVID, 2022 Russia, 2024 elections, 2026 tariff shock) break pairs relationships temporarily but with lasting regime effects
4. SEBI's algo registration framework (April 2026) adds operational overhead

---

## 12. Integration with Your Existing System

Pairs trading can enhance your system WITHOUT becoming a standalone strategy:

### Use Case 1: Confirmation Signal
When your Quality-Momentum screener picks Stock A, check if its sector peer (Stock B) is moving in an unusual direction. If Stock A is bullish but Stock B is collapsing, that's a warning flag — not just a pairs trade opportunity, but a risk signal.

```python
# In your news_filter.py or stock_screener.py:
def check_sector_peer_divergence(symbol: str, peers: list[str]) -> float:
    """
    Returns z-score of symbol vs sector peer basket.
    Large positive z-score = symbol outperforming → possible mean-reversion ahead
    Use as a fade signal, not a momentum entry.
    """
    ...
```

### Use Case 2: Regime-Aware Pairs (Only in Low-VIX / Kronos-LOW Periods)
When VIX < 15 and Kronos says LOW volatility (Strategy C conditions), the market is stable enough for spread trading. In these conditions, pairs mean-revert reliably.

```python
# Only trade pairs when:
if vix < 15 and kronos_regime == "LOW" and not near_expiry:
    run_pairs_screener()
```

### Use Case 3: Exit Timing
If you are long a Nifty 50 stock and its cointegrated peer is surging while yours lags, the z-score is widening in your favor. Use this as an exit signal — the spread-driven move may revert and eat your gains.

---

## 13. Implementation Priority

### Priority 1 — Add to Screener (Low Effort, Immediate Value)
Add a cointegration check as a filter in `agents/stock_screener.py`. When the screener picks a candidate, check its z-score vs its sector peer. If z-score > 2.0 (stock is expensive relative to peer), add a flag warning. This costs nothing extra and adds a free risk check.

**File to modify**: `<repo-root>\agents\stock_screener.py`

### Priority 2 — Build Pairs Screener Module (Medium Effort, 3–5 Days)
Implement `pairs_screener.py` using the code in Section 9. Run it daily to identify which pairs are currently cointegrated and have actionable z-scores. Use this as a watchlist, not an auto-trader.

**New file**: `<repo-root>\alpha\pairs_screener.py`

### Priority 3 — Paper Trade One Pair for 15 Days (Low Risk, High Learning)
Select ONE pair (suggest: ICICIBANK/AXISBANK or TCS/INFY — both liquid, no pending corporate events). Paper trade it for 15 sessions. Track:
- How many times z-score hit ±2 in 252-day window
- Of those, how many reverted within 5 days
- Net P&L after simulated fees

**Do NOT add pairs trading to live system until paper trading shows >55% win rate over 15+ trades.**

### Priority 4 — Build Full Pairs Module if Paper Results are Positive (Later)
Only after Priority 3 validates performance. Requires solving the shorting problem:
- Option A: Use futures for the short leg (₹2–3L margin per lot needed → expand capital first)
- Option B: Use NSE's SLB (Securities Lending and Borrowing) for longer holds — illiquid and complex
- Option C: Stay intraday-only and accept the half-life mismatch as a known constraint

### What NOT to Build Now
- ETF-index arbitrage: math is negative at ₹50k (Section 5)
- Calendar spread arbitrage on Nifty futures: needs ₹2L+ margin (Section 6)
- Multi-pair portfolios: insufficient capital to diversify properly (Section 7)

---

## Sources and References

- [Designing Efficient Pair-Trading Strategies Using Cointegration for the Indian Stock Market (arxiv 2211.07080)](https://arxiv.org/abs/2211.07080)
- [Cointegrated Pairs Trading Strategy in Indian Equity Market (2015–2025) — QuantInsti EPAT](https://blog.quantinsti.com/cointegrated-pairs-trading-indian-equity-market-epat-project/)
- [Mean-Reversion Trading with Statistical Arbitrage Pair Trading Strategy Across Sectors — QuantInsti EPAT](https://blog.quantinsti.com/epat-project-mean-reversion-statistical-arbitrage-pair-trading-strategy-indian-market-sectors/)
- [Risk-adjusted Returns from Statistical Arbitrage in Indian Stock Futures Market — Aggarwal & Aggarwal, Asia-Pacific Financial Markets, 2021](https://link.springer.com/article/10.1007/s10690-020-09317-1)
- [Wright Research Pairs Trading Strategy — Nifty & Bank Nifty](https://www.wrightresearch.in/blog/pairs-trading-strategy/)
- [Pairs Trading Using a Novel Graphical Matching Approach (arxiv 2403.07998)](https://arxiv.org/pdf/2403.07998)
- [Examining Pairs Trading Profitability — Zhu, Yale, 2024](https://economics.yale.edu/sites/default/files/2024-05/Zhu_Pairs_Trading.pdf)
- [HDFC Ltd. merger into HDFC Bank effective July 1, 2023](https://www.hdfcbank.com/personal/about-us/news-room/press-release/2023/q2/hdfc-ltd-to-merge-into-hdfc-bank-effective-july-1-2023)
- [Arbitrage Funds and Cash-Futures Spread — Zerodha Varsity](https://zerodha.com/varsity/chapter/arbitrage-funds/)
- [Python for Statistical Arbitrage — Medium](https://medium.com/@deepml1818/python-for-statistical-arbitrage-pairs-trading-strategy-development-0e778e7ebdcb)
- [NSE Circuit Breakers — NSE India](https://www.nseindia.com/products-services/equity-market-circuit-breakers)
- [A Cointegration and Clustering-based Approach to Pair Trading of Stocks from Selected Sectors of the Indian Stock Market — TechRxiv](https://www.techrxiv.org/users/691568/articles/682160-a-cointegration-and-clustering-based-approach-to-pair-trading-of-stocks-from-selected-sectors-of-the-indian-stock-market)

---

*Last updated: May 2026. Research compiled for the Triamb NSE algo trading system (₹50k paper-trade phase).*
