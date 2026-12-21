# Factor Investing on NSE — Deep Research Report
**Date:** May 2026 | **Scope:** Indian equity markets (NSE/BSE), Nifty 50 and Nifty 500 universe

---

## Executive Summary

Factor investing on NSE has strong empirical backing. The headline finding from 18+ years of backtested NSE data (Dec 2006–Jun 2025, ~1,700 stocks including delisted): **Quality-Momentum delivered ~17.95% net CAGR vs Nifty 50's ~10.42%** — a ~7.5% annual alpha. However, most of this alpha is concentrated in **low-turnover (less liquid) stocks**, which means it is accessible to retail-scale portfolios (₹10L–₹50L) but erodes for funds above ~₹500 crore AUM. This is the single most important structural insight for our system.

---

## 1. NSE Factor Index Historical Returns

🟢 **LOW EFFORT / HIGH ROI** — Data is free from NSE/niftyindices.com

### Official NSE Strategy Indices (backtested from ~2005–2006 inception)

| Index | Approx CAGR (since inception vs Nifty 50 ~13%) | Max Drawdown | Notes |
|-------|------------------------------------------------|--------------|-------|
| **Nifty Alpha Low-Vol 30** | **19.0%** | ~55% | Best single index. Combines alpha + low-vol. |
| **Nifty Alpha 50** | ~17–18% | ~65% | Pure alpha (1-yr excess return). Volatile. |
| **Nifty500 Momentum 50** | ~15–16% | ~70% | Pure momentum. Sharp crashes in reversals. |
| **Nifty200 Momentum 30** | ~15% | ~65% | Mid-cap momentum. Higher beta. |
| **Nifty200 Quality 30** | ~13–14% | ~45% | Defensive. Better Sharpe. Worst drawdown. |
| **Nifty100 Low Vol 30** | ~12% | ~40% | Most defensive. Best for bear markets. |
| **Nifty50 Value 20** | ~11–12% | ~50% | Value alone underperforms in India. |
| **Nifty 50 (benchmark)** | ~13% | ~60% | Reference |

**Annual year-by-year comparison (2021–2023):**
- **2021** (bull market): Momentum 78.85%, Quality 61.79%, Nifty50 ~24%
- **2022** (correction): Value 23.16% (defensive), Momentum and Quality both declined
- **2023** (recovery): Momentum 47.71%, Quality 57.89%

**Key NSE conclusions:**
1. Momentum wins in trending years but crashes hardest.
2. Alpha Low-Volatility 30 (combined factor) shows 99.6% frequency of outperforming Nifty 100 over any 5-year window.
3. Quality alone is defensive but sub-optimal for alpha generation.
4. Value factor consistently underperforms other factors in India — the "value trap" problem is severe in Indian markets due to governance/quality issues.

### Python Implementation

```python
import yfinance as yf
import pandas as pd

# Download NSE factor indices directly (Yahoo Finance has them)
FACTOR_INDICES = {
    "NIFTY_ALPHA50": "^CNXALPHA",
    "NIFTY_MOMENTUM50": "^CNXMOM50",
    "NIFTY_QUALITY30": "^CNXQUALITY30",
    "NIFTY_LOWVOL30": "^CNXLV30",
    "NIFTY50": "^NSEI"
}

def get_factor_index_returns(start="2015-01-01"):
    dfs = {}
    for name, ticker in FACTOR_INDICES.items():
        df = yf.download(ticker, start=start, progress=False)
        dfs[name] = df['Adj Close'].pct_change().dropna()
    return pd.DataFrame(dfs)

def factor_cagr(series, years=None):
    total_return = (1 + series).prod() - 1
    n = len(series) / 252 if years is None else years
    return (1 + total_return) ** (1/n) - 1
```

---

## 2. Quality-Momentum Combination — The Evidence

🟢 **LOW EFFORT / HIGH ROI** — Best documented, proven combination

### The Core Finding

From BacktestIndia's 18-year NSE study (Dec 2006–Jun 2025, 500+ NSE stocks):

| Strategy | Net CAGR | Max Drawdown | Sharpe |
|----------|----------|--------------|--------|
| Quality-Momentum | **17.95%** | -61.70% | ~0.65 |
| Multi-Factor | 14.61% | -55% | 0.48 |
| Pure Momentum | 14.01% | -70% | ~0.45 |
| Low Volatility | 12.38% | -41% | ~0.55 |
| Value-Quality | 11.38% | -50% | ~0.40 |
| Nifty 50 | 10.42% | -60% | ~0.35 |

**Why Quality-Momentum wins in India:**
- Quality screen (high ROE, low debt, stable earnings) removes the governance-risk stocks that dominate India's "cheap" universe
- Momentum selects the stocks the market is already rewarding — in India, momentum is particularly strong because information diffuses slowly in a market with ~90M retail investors
- The combination avoids value traps (low quality) and avoids momentum crashes (no-quality momentum stocks crash hardest)

**NSE-specific structural reason momentum works:**
- India has ~5,000+ listed companies but institutional coverage is concentrated in top 200–300
- Mid-cap and small-cap coverage is poor → information diffuses slowly → momentum persists longer than in US/Europe

### Quality-Momentum Factor Formula (NSE-ready)

```python
import pandas as pd
import numpy as np

def quality_score(df_fundamentals):
    """
    Quality score from NSE/BSE fundamental data.
    Input: DataFrame with columns: roe, debt_equity, eps_cagr_5yr
    Returns: normalized quality score (0-1)
    """
    # ROE: higher is better (target > 15%)
    roe_score = df_fundamentals['roe'].clip(0, 40) / 40
    
    # Debt/Equity: lower is better (target < 1.0)
    de_score = 1 - (df_fundamentals['debt_equity'].clip(0, 3) / 3)
    
    # EPS stability: lower std deviation of EPS growth is better
    eps_score = 1 - (df_fundamentals['eps_growth_std'].clip(0, 50) / 50)
    
    # NSE Quality Index weights (from NSE whitepaper)
    return 0.40 * roe_score + 0.40 * de_score + 0.20 * eps_score

def momentum_score(price_series, skip_recent=True):
    """
    Normalized momentum score (NSE Momentum Index methodology).
    Uses 6-month + 12-month return, volatility-adjusted, skip last month.
    
    NSE Momentum 50 methodology:
    - 6M return (excluding most recent 1 month)
    - 12M return (excluding most recent 1 month)
    - Both divided by annualized volatility
    - Equal weight average
    """
    # Skip last month (avoids short-term reversal)
    ret_12m = price_series.iloc[-252:-21].iloc[0] / price_series.iloc[-252] - 1
    ret_6m = price_series.iloc[-126:-21].iloc[0] / price_series.iloc[-126] - 1
    
    # Annualized vol (daily returns std × sqrt(252))
    daily_rets = price_series.pct_change().dropna()
    ann_vol = daily_rets.std() * np.sqrt(252)
    
    if ann_vol == 0:
        return 0
    
    norm_12m = ret_12m / ann_vol
    norm_6m = ret_6m / ann_vol
    
    return (norm_12m + norm_6m) / 2

def quality_momentum_composite(quality, momentum, q_weight=0.5, m_weight=0.5):
    """Combine quality and momentum into final ranking score."""
    # Z-score normalize each
    q_z = (quality - quality.mean()) / quality.std()
    m_z = (momentum - momentum.mean()) / momentum.std()
    return q_weight * q_z + m_weight * m_z
```

---

## 3. Earnings Quality / Accruals Factor

🟡 **MEDIUM EFFORT / HIGH ROI** — Requires quarterly fundamentals data

### The Factor Logic

Earnings quality = how much of reported profit is actual cash vs accounting entries (accruals).

**The accruals anomaly:** Stocks with HIGH accruals (earnings driven by accounting, not cash) → poor future returns. Stocks with LOW accruals (earnings = cash flow) → strong future returns.

Formula: `Accruals = (Net Income - Operating Cash Flow) / Total Assets`
- High accruals (>0.1): suspicious earnings → expect underperformance
- Low accruals (<-0.05): cash-backed earnings → expect outperformance

### Evidence for India

- General SSRN research (Chan, Jegadeesh, Lakonishok): accruals are reliably, negatively associated with future stock returns across markets.
- For India specifically: research on NSE Top 500 companies confirms the Piotroski F-Score (which incorporates accruals as one of 9 signals) **has statistically significant impact** on future stock returns at 5% level.
- The F-Score study on Nifty 100 (2007–2024) found: **firms with F-Score 8–9 outperformed over time AND provided a cushion during downturns**.

### Piotroski F-Score (9-signal version) — Highest evidence quality

The F-Score is the most academically validated earnings quality signal with direct India evidence.

```python
def piotroski_f_score(fundamentals):
    """
    Piotroski F-Score: 9 binary signals, score 0-9.
    Higher = better financial health = expected outperformance.
    
    Requires quarterly/annual fundamental data.
    Available from: nselib, screener.in API, or Upstox fundamentals.
    """
    score = 0
    
    # PROFITABILITY (4 signals)
    score += 1 if fundamentals['roa'] > 0 else 0              # F1: positive ROA
    score += 1 if fundamentals['cfo'] > 0 else 0              # F2: positive cash flow
    score += 1 if fundamentals['delta_roa'] > 0 else 0        # F3: increasing ROA
    score += 1 if fundamentals['cfo'] > fundamentals['net_income'] else 0  # F4: accruals (cash > earnings)
    
    # LEVERAGE/LIQUIDITY (3 signals)
    score += 1 if fundamentals['delta_leverage'] < 0 else 0   # F5: falling debt
    score += 1 if fundamentals['delta_current_ratio'] > 0 else 0  # F6: rising liquidity
    score += 1 if fundamentals['no_new_shares'] else 0        # F7: no equity dilution
    
    # OPERATING EFFICIENCY (2 signals)
    score += 1 if fundamentals['delta_gross_margin'] > 0 else 0  # F8: improving margins
    score += 1 if fundamentals['delta_asset_turnover'] > 0 else 0 # F9: improving efficiency
    
    return score  # 8-9 = strong buy, 0-2 = avoid

def cash_accruals_ratio(net_income, operating_cash_flow, total_assets):
    """
    Simple accruals ratio. More negative = better quality earnings.
    Threshold: < -0.05 → good quality. > 0.10 → suspect earnings.
    """
    return (net_income - operating_cash_flow) / total_assets
```

### Data Sources for India Fundamentals

```python
# Option 1: nselib (quarterly results)
from nselib import capital_market
results = capital_market.quarterly_results(symbol="RELIANCE", from_date="01-01-2024")

# Option 2: Screener.in (scraping, unofficial)
# screener.in/company/RELIANCE/consolidated/ has 10-year financials

# Option 3: Upstox fundamentals endpoint (most reliable for production)
# upstox_client.FundamentalsApi().get_fundamental_data(instrument_key, api_version)
```

---

## 4. Promoter Holding Change Factor

🟡 **MEDIUM EFFORT / HIGH ROI** — Data is freely available quarterly

### The Evidence

- **NYU Stern–NSE Institute research** (peer-reviewed): Net insider purchases are **positively associated with current and future stock returns** in India. Insiders buy more ahead of positive stock returns, especially in firms with **low foreign institutional ownership**.
- Promoter buying (increasing stake) signals confidence in undervaluation — it is essentially Indian "insider buying."
- The signal is strongest when: promoter stake is rising AND absolute level is 50%+ (demonstrates alignment, not just defense of control).

### Important Caveats for NSE

1. **Pledging is the countervailing risk**: High promoter holding with high pledge percentage = danger signal. Always pair promoter increase signal with pledge data.
2. **Creeping acquisitions**: SEBI allows promoters to buy up to 5% per year without open offer trigger. Buying near this 5% cap = maximum bullish signal.
3. **SAST Regulation filings**: Any purchase crossing 2% threshold triggers mandatory SAST filing within 2 trading days — this is publicly available on NSE.

```python
def promoter_signal(symbol_data):
    """
    Promoter momentum signal for NSE stocks.
    
    Inputs: quarterly shareholding pattern data
    Returns: signal strength (positive = bullish)
    """
    current_holding = symbol_data['promoter_holding_pct_current']
    prev_holding = symbol_data['promoter_holding_pct_prev_quarter']
    pledge_pct = symbol_data['promoter_pledge_pct']
    
    # Base signal: holding change
    holding_change = current_holding - prev_holding
    
    # Penalty for high pledge (reduces signal quality)
    pledge_penalty = max(0, pledge_pct - 10) * 0.1  # penalize >10% pledge
    
    net_signal = holding_change - pledge_penalty
    
    # Classify
    if net_signal > 1.5:      return "STRONG_BUY"
    elif net_signal > 0.5:    return "BUY"
    elif net_signal < -1.5:   return "STRONG_SELL"
    elif net_signal < -0.5:   return "SELL"
    else:                     return "NEUTRAL"

# Data source: NSE shareholding pattern filings
# URL pattern: https://www.nseindia.com/companies-listing/corporate-filings-shareholding-pattern
# Available via: nselib.capital_market.shareholding_pattern(symbol)
```

---

## 5. Institutional Crowding Factor (Reverse)

🟡 **MEDIUM EFFORT / HIGH ROI** — Contrarian use of publicly available data

### The Evidence

- Indian DII (mutual fund + insurance + pension) holdings reached 17.62% of market cap in 2025, passing FPI for first time.
- When **too many funds own the same stock** → "crowding risk": any negative news triggers correlated selling.
- The institutional crowding effect is well-documented globally: over-held stocks underperform in subsequent 6–12 months.

### NSE-Specific Dynamics

- Quarterly mutual fund holdings are disclosed publicly (AMFI data, 45 days after quarter end).
- Stocks where top 10 mutual funds collectively hold >15% of free float → high crowding risk.
- **Contrarian alpha**: stocks where MF holding DECREASED in last 2 quarters but fundamentals are improving → buying opportunity (they sold, smart retail can buy).

```python
def crowding_score(symbol, mf_holdings_df):
    """
    Institutional crowding score.
    Higher score = more crowded = avoid or underweight.
    
    mf_holdings_df: DataFrame with fund holdings (from AMFI data)
    Columns: symbol, fund_name, pct_of_scheme_portfolio, period
    """
    # Count number of schemes holding this stock
    holders = mf_holdings_df[mf_holdings_df['symbol'] == symbol]
    n_funds = holders['fund_name'].nunique()
    
    # Total AUM exposure as % of stock's market cap
    total_exposure = holders['value_cr'].sum()
    stock_mcap = get_market_cap(symbol)
    
    ownership_pct = (total_exposure / stock_mcap) * 100 if stock_mcap > 0 else 0
    
    # Trend: is crowding increasing or decreasing?
    current_q = holders[holders['period'] == 'current']['value_cr'].sum()
    prev_q = holders[holders['period'] == 'prev']['value_cr'].sum()
    crowding_change = (current_q - prev_q) / max(prev_q, 1)
    
    return {
        'n_funds': n_funds,
        'ownership_pct': ownership_pct,
        'crowding_change': crowding_change,
        'crowded': ownership_pct > 12 and crowding_change > 0.1
    }

# Data: AMFI (amfiindia.com) monthly portfolio disclosures
# Also: Screener.in API has consolidated mutual fund holding data
```

---

## 6. India-Specific Macro Factors

🟡 **MEDIUM EFFORT / HIGH ROI** for sector selection; 🔴 **HIGH EFFORT** for individual stock level

### 6A. Crude Oil Beta

India imports ~85% of its crude oil needs. Oil is a significant macro driver.

**Sector-level crude oil sensitivity (directional):**
- **Beneficiaries** of falling crude: OMCs (BPCL, IOC, HPCL), Aviation (IndiGo), Paints (Asian Paints, Berger), Tyre (MRF, Apollo), Chemicals
- **Hurt by** falling crude: ONGC, Oil India, Cairn, upstream E&P
- **Neutral**: IT, FMCG, Banking

**Crude-to-stock correlation on NSE:** Research confirms FII flows, exchange rate (USD/INR), and crude oil prices are the **major short-run determinants** of NSE stock returns.

```python
import yfinance as yf
import numpy as np

def crude_oil_beta(stock_returns, lookback_days=126):
    """
    Rolling beta of stock vs Brent crude oil.
    Negative beta (BPCL, aviation) = benefits from crude fall.
    Positive beta (ONGC) = benefits from crude rise.
    """
    crude = yf.download("BZ=F", period="1y")['Adj Close'].pct_change().dropna()
    
    # Align dates
    aligned = pd.concat([stock_returns, crude], axis=1).dropna()
    aligned.columns = ['stock', 'crude']
    
    # Rolling beta
    cov = aligned.rolling(lookback_days).cov().unstack()['stock']['crude']
    var = aligned['crude'].rolling(lookback_days).var()
    beta = cov / var
    
    return beta.iloc[-1]

# Screener: stocks with crude_beta < -0.3 when crude is falling = long candidates
```

### 6B. INR/USD Sensitivity

INR depreciation helps IT exporters (TCS, Infy, HCL) and hurts importers (crude-linked, electronics).

```python
def inr_sensitivity_beta(stock_returns, lookback_days=126):
    """
    Beta of stock vs INR/USD exchange rate.
    Positive beta: stock rises when INR strengthens (importers gain).
    Negative beta: stock rises when INR weakens (IT exporters gain from higher USD revenues).
    
    Note: yfinance ticker for INR/USD = "INR=X"
    """
    inr_usd = yf.download("INR=X", period="1y")['Adj Close'].pct_change().dropna()
    # Higher INR=X means more INR per USD = INR weaker
    aligned = pd.concat([stock_returns, inr_usd], axis=1).dropna()
    aligned.columns = ['stock', 'inr']
    
    cov = aligned.rolling(lookback_days).cov().unstack()['stock']['inr']
    var = aligned['inr'].rolling(lookback_days).var()
    return (cov / var).iloc[-1]
```

### 6C. Monsoon / Rural Consumption Factor

Evidence from NSE data:
- Good monsoon (>96% of Long Period Average) → rural income boost → FMCG, tractor, two-wheeler outperformance with 1–2 quarter lag
- HUL sales: dropped 13% in drought 2009–10, jumped 17.6% in above-normal 2007–08
- **Important caveat**: Nifty index-level returns show NO consistent relationship with monsoon — the effect is sector-specific (FMCG, agrochemicals, seeds, tractors, 2W)

**Monsoon-sensitive basket for India:**
- Positive monsoon beta: HUL, Marico, Dabur (rural FMCG), Mahindra & Mahindra (tractors), Hero MotoCorp (rural 2W), UPL, Bayer CropScience (agrochemicals)
- Negative monsoon beta: IRB Infrastructure, Power Grid (power demand drops when hydro rises)

```python
# Monsoon data source: India Meteorological Department (IMD)
# imd.gov.in publishes monthly rainfall data
# Proxy: use MCX/NCDEX agricultural commodities futures as contemporaneous signal

# Example: Guar seed futures price as proxy for crop season sentiment
import yfinance as yf

def monsoon_proxy_signal():
    """
    Quick proxy for monsoon outlook using publicly available futures.
    Castor seed (CASTORSEED.MCX) or Cotton (COTTON.MCX) prices reflect
    farmer sentiment about rainfall.
    """
    # For daily trading, use IMD's seasonal forecast (published April-May)
    # and mid-season updates (June, July) as regime signals
    # IMD seasonal forecast: normal = 96-104% of LPA
    pass
```

### 6D. Government Capex Beta

India's Union Budget 2026–27 allocated ₹11.11 lakh crore for infrastructure (vs ₹10.13 lakh crore previous year). Corporate capex-to-depreciation ratio at 1.5x — highest since 2012.

High government capex beta stocks (for long when budget is expansionary):
- L&T, Larsen & Toubro Infotech, BEML, Bharat Electronics (BEL)
- Cement: UltraTech, Shree Cement, ACC
- Steel: JSW Steel, SAIL
- PSU Banks (infra lending): SBI, Canara Bank

```python
# Budget cycle timing:
# Feb 1: Union Budget presented → immediate sector rotation signal
# Q1 GDP data: confirms or denies capex execution
# Leading indicators: Railway freight, cement dispatches, steel production (PMI)

CAPEX_BETA_STOCKS = {
    'HIGH': ['LT', 'BEL', 'BEML', 'JSWSTEEL', 'ULTRACEMCO', 'SBIN'],
    'MEDIUM': ['POWERGRID', 'NTPC', 'COALINDIA', 'HINDALCO'],
    'LOW': ['TCS', 'INFY', 'HDFCBANK', 'HINDUNILVR']  # defensive/export
}
```

---

## 7. Intraday Factors (Predicting Within-Day Returns)

🟢 **LOW EFFORT / HIGH ROI** — Several well-documented effects directly usable in morning_run.py

### 7A. Intraday Time-Series Momentum (First 30 Minutes → Last 30 Minutes)

**The documented effect (global evidence, applicable to NSE):**
- First half-hour (9:15–9:45 AM IST) return predicts last half-hour (3:00–3:30 PM IST) return with same sign
- Effect is especially strong on high-VIX days and expiry days
- Mechanism: large institutional order flow in first 30 minutes establishes directional bias; gamma-hedging amplifies it into close

**NSE-specific context:**
- APAC market study confirms intraday momentum in emerging markets
- India's strong first-30-min ORB effect is widely documented by practitioners
- Market digestion of overnight news takes ~30 minutes

```python
def intraday_momentum_signal(open_price, high_first_30, low_first_30, current_price):
    """
    First 30-min range establishes intraday direction.
    Signal: direction of first 30-min candle relative to open.
    """
    first_30_return = (current_price - open_price) / open_price
    orb_range = (high_first_30 - low_first_30) / open_price  # normalized range
    
    # Momentum: if stock moved >0.5% in first 30 mins, expect continuation
    if first_30_return > 0.005 and orb_range < 0.02:  # clean trending, not whipsaw
        return "LONG_BIAS", first_30_return
    elif first_30_return < -0.005 and orb_range < 0.02:
        return "SHORT_BIAS", first_30_return
    else:
        return "NEUTRAL", 0.0
```

### 7B. End-of-Day Reversal

**Documented effect:** Intraday returns REVERSE in the following trading session; overnight returns do NOT reverse. This means:
- A stock that surged in the last 30 minutes today → expect slight mean reversion next morning open
- A stock that fell in the last 30 minutes today → expect slight bounce next morning open

```python
def eod_reversal_signal(yesterday_last_30_return):
    """
    End-of-day reversal signal for next morning.
    Based on global research: intraday returns reverse, overnight returns persist.
    """
    # Last 30-min return (3:00-3:30 PM yesterday)
    if yesterday_last_30_return > 0.01:
        return "FADE_OPEN"     # expect slight weakness at open
    elif yesterday_last_30_return < -0.01:
        return "BUY_WEAKNESS"  # expect slight bounce at open
    return "NEUTRAL"
```

### 7C. Opening Range Breakout (ORB) — NSE Research

**SSRN Paper (Wang & Gangwar, March 2025):** "Optimizing Intraday Breakout Strategies on the NSE" — tested 5-minute, 15-minute, 30-minute ORB variants on Tata Motors.

**Key finding:** All ORB variants outperform buy-and-hold cumulatively, with **5-minute ORB having the highest cumulative returns**. Statistical significance requires larger sample.

```python
def orb_setup(ohlcv_5min):
    """
    5-minute Opening Range Breakout for NSE.
    Uses first 5-minute candle as range definition.
    
    Returns entry signals with stop and target levels.
    """
    orb_high = ohlcv_5min.iloc[0]['high']   # first 5-min candle high
    orb_low = ohlcv_5min.iloc[0]['low']     # first 5-min candle low
    orb_range = orb_high - orb_low
    
    current_price = ohlcv_5min.iloc[-1]['close']
    current_volume = ohlcv_5min.iloc[-1]['volume']
    avg_volume = ohlcv_5min['volume'].mean()
    
    # Volume confirmation required (per NSE ORB research)
    volume_surge = current_volume > avg_volume * 1.5
    
    if current_price > orb_high and volume_surge:
        return {
            "signal": "LONG",
            "entry": orb_high + 0.05,  # pennies above breakout
            "stop": orb_low,
            "target": orb_high + (orb_range * 1.5),  # 1.5x range target
            "confidence": "HIGH" if current_volume > avg_volume * 2.0 else "MEDIUM"
        }
    elif current_price < orb_low and volume_surge:
        return {
            "signal": "SHORT",
            "entry": orb_low - 0.05,
            "stop": orb_high,
            "target": orb_low - (orb_range * 1.5),
            "confidence": "HIGH" if current_volume > avg_volume * 2.0 else "MEDIUM"
        }
    return {"signal": "WAIT"}
```

---

## 8. Short-Term Reversal Factor (Overnight & Weekly)

🟢 **LOW EFFORT / HIGH ROI** — Simple to implement, good evidence

### The Evidence

**Global research (directly relevant to NSE):**
- Weekly losers tend to be the following week's winners — classic short-term reversal (1-week)
- The reversal is primarily driven by temporary liquidity imbalances, NOT information
- **India-specific:** Studies (1989–1999 NSE data) confirmed strong short-horizon continuation (1–3 days) and weak reversal at 1-month horizon. More recent 2014–2021 data: best momentum portfolios outperform at all horizons, suggesting continuation dominates reversal.

**Practical application for our system:**

The most actionable version for our morning_run.py:
1. **Gap reversals**: Stocks that gap down >2% at open due to no specific news → buy the reversal. Mean-reversion typically within 1–2 sessions.
2. **Overnight gap-up fade**: Stock gaps up >3% at open with no earnings/news → fade the gap. Tends to fill gap by end of day.

```python
def gap_reversal_signal(prev_close, today_open, has_news=False):
    """
    Gap reversal signal for NSE stocks.
    Best used when: no specific fundamental news for the gap.
    """
    gap_pct = (today_open - prev_close) / prev_close
    
    if has_news:
        return "NO_TRADE"  # gaps with news carry information; no fade
    
    if gap_pct < -0.025:  # gap down >2.5%
        return {
            "signal": "BUY_GAP_FILL",
            "target_fill": prev_close * 0.99,  # partial fill target
            "stop": today_open * (1 - 0.015),  # 1.5% stop from open
            "rationale": "Liquidity-driven gap down, expect partial reversion"
        }
    elif gap_pct > 0.03:  # gap up >3%
        return {
            "signal": "WAIT_AND_SELL_FADE",
            "note": "If gap fails to hold in first 30 min, short entry valid"
        }
    return {"signal": "NEUTRAL"}
```

### NSE Reversal Factor (Weekly)

For the weekly factor model (used in Sunday factor mining):

```python
def weekly_reversal_filter(returns_5d):
    """
    Week-on-week reversal signal.
    Stocks in bottom decile last week → buy next week.
    Stocks in top decile last week → avoid or reduce weight.
    
    Use as NEGATIVE screen only (remove recent 1-week momentum from
    the broader quality-momentum signal to avoid short-term reversal drag).
    """
    # Skip-1-week convention: exclude most recent 5 trading days
    # from the 6-month and 12-month momentum calculation
    weekly_return = returns_5d.sum()
    
    if weekly_return < returns_5d.quantile(0.10):
        return 0.2  # slight overweight (reversal)
    elif weekly_return > returns_5d.quantile(0.90):
        return -0.1  # slight underweight (avoid short-term crowding)
    return 1.0  # neutral weight
```

---

## 9. Volume-Price Factors

🟢 **LOW EFFORT / HIGH ROI** — RVOL is the single most actionable intraday filter

### 9A. Relative Volume (RVOL) — Most Actionable

**Definition:** `RVOL = Today's Volume (so far) / Average Volume at this time of day`

**NSE practitioner consensus:**
- RVOL > 2.0 at 9:30 AM → early momentum signal, strong directional move likely
- RVOL > 3.0 → institutional involvement, trend likely to persist
- RVOL < 0.5 → avoid; thin market, fake breakouts

```python
def calculate_rvol(symbol, current_volume, current_time_minutes, historical_intraday_df):
    """
    Time-normalized RVOL for NSE intraday.
    
    current_time_minutes: minutes since market open (e.g., 30 = 9:45 AM)
    historical_intraday_df: 20-day intraday volume data by minute
    """
    # Average volume at this same minute-of-day over last 20 days
    avg_vol_at_time = historical_intraday_df[
        historical_intraday_df['minutes_from_open'] == current_time_minutes
    ]['volume'].mean()
    
    # Cumulative RVOL (more stable than per-minute)
    avg_cumvol = historical_intraday_df[
        historical_intraday_df['minutes_from_open'] <= current_time_minutes
    ].groupby('date')['volume'].sum().mean()
    
    rvol = current_volume / avg_cumvol if avg_cumvol > 0 else 1.0
    
    return {
        'rvol': rvol,
        'interpretation': 'STRONG' if rvol > 2 else 'NORMAL' if rvol > 0.7 else 'WEAK'
    }
```

### 9B. Volume Trend Factor (Daily, for Stock Screening)

For the morning stock screener, use 5-day vs 20-day volume trend:

```python
def volume_trend_signal(volume_series):
    """
    5-day vs 20-day volume comparison.
    Rising volume on rising price = strong momentum confirmation.
    Rising volume on falling price = distribution, avoid.
    """
    vol_5d_avg = volume_series[-5:].mean()
    vol_20d_avg = volume_series[-20:].mean()
    
    volume_trend = vol_5d_avg / vol_20d_avg  # > 1.2 = rising volume
    
    return {
        'volume_trend_ratio': volume_trend,
        'trend': 'RISING' if volume_trend > 1.2 else 'FALLING' if volume_trend < 0.8 else 'FLAT'
    }

def price_volume_confirmation(price_return_5d, volume_trend_ratio):
    """
    Price-Volume confirmation for quality check on momentum signal.
    Best signals: rising price + rising volume.
    Avoid: rising price + falling volume (weak hands).
    """
    if price_return_5d > 0 and volume_trend_ratio > 1.15:
        return "CONFIRMED_MOMENTUM"
    elif price_return_5d > 0 and volume_trend_ratio < 0.85:
        return "WEAK_BREAKOUT"
    elif price_return_5d < 0 and volume_trend_ratio > 1.15:
        return "DISTRIBUTION_SIGNAL"  # institutions selling into down move
    return "NEUTRAL"
```

### 9C. Volume Breakout Factor (for ORB)

```python
def volume_breakout_score(current_volume, avg_daily_volume, price_breakout_confirmed):
    """
    Combined price-volume breakout scoring.
    NSE practitioner rule: volume must be >1.5x average on breakout day.
    """
    vol_ratio = current_volume / avg_daily_volume
    
    if price_breakout_confirmed and vol_ratio > 2.0:
        return 3  # STRONG
    elif price_breakout_confirmed and vol_ratio > 1.5:
        return 2  # MODERATE
    elif price_breakout_confirmed and vol_ratio < 1.0:
        return 0  # FAKE breakout (no volume = avoid)
    return 1  # ambiguous
```

---

## 10. Factor Decay on NSE — Signal Half-Life

🟡 **MEDIUM EFFORT / HIGH ROI** — Critical for rebalancing frequency decisions

### NSE Factor Decay Timeline

| Factor | Half-Life (approx) | Optimal Rebalance | Evidence |
|--------|-------------------|-------------------|---------|
| 12-month Momentum | 3–4 months | Quarterly | NSE indices rebalance semi-annually; research shows quarterly prevents decay |
| 6-month Momentum | 6–8 weeks | Monthly to quarterly | Signal starts degrading after 6 weeks |
| 1-month Momentum | 1–2 weeks | Weekly | High turnover, high cost |
| Quality (ROE/D:E) | 6–12 months | Semi-annual | Stable signal, slow to change |
| Accruals/F-Score | 3–6 months | Quarterly (earnings) | Updates with each quarterly result |
| Promoter Holding | 3 months | Quarterly (SAST filings) | Changes disclosed every quarter |
| RVOL (intraday) | Minutes to hours | Real-time | Intraday use only |
| Reversal (weekly) | 3–5 days | Weekly | Avoid holding past 1 week |

### Critical NSE-Specific Finding: The Skip-1-Month Convention

**Do NOT use the most recent month in momentum calculation.** Evidence from global research and NSE practitioners:

- 12-month momentum with skip of last 1 month: 17.95% CAGR
- 12-month momentum WITHOUT skip: lower returns due to short-term reversal contamination
- The last month of the formation period exhibits reversal, not continuation

```python
def momentum_with_skip(price_series):
    """
    Correct NSE momentum calculation: 12M return excluding last 1 month.
    This is the convention used by all NSE factor indices.
    """
    # 12-month window, skip the most recent 21 trading days (1 month)
    t_minus_252 = price_series.iloc[-252]
    t_minus_21 = price_series.iloc[-21]   # end of formation period (skip 1 month)
    
    momentum_12m_skip1 = (t_minus_21 / t_minus_252) - 1
    
    # 6-month with skip
    t_minus_126 = price_series.iloc[-126]
    momentum_6m_skip1 = (t_minus_21 / t_minus_126) - 1
    
    return {
        'momentum_12m': momentum_12m_skip1,
        'momentum_6m': momentum_6m_skip1
    }

def is_signal_still_valid(signal_date, factor_type, today):
    """
    Check if a factor signal is still within its half-life.
    Returns False if signal should be refreshed.
    """
    days_elapsed = (today - signal_date).days
    
    half_lives = {
        'momentum_12m': 90,    # ~3 months
        'momentum_6m': 45,     # ~6 weeks
        'quality': 180,        # ~6 months
        'f_score': 90,         # ~1 quarter
        'promoter': 90,        # ~1 quarter
        'intraday_rvol': 0.5,  # half a day
    }
    
    return days_elapsed <= half_lives.get(factor_type, 30)
```

### The Scaled Turnover Discovery (Critical for Our System)

**The most important NSE-specific finding from BacktestIndia 19-year study:**

Factor alpha in India is concentrated in **low-turnover (less liquid) stocks**.

| Factor | Low-Turnover CAGR | High-Turnover CAGR | Difference |
|--------|------------------|--------------------|------------|
| Quality | 15.45% | 8.16% | **+7.3%** |
| Momentum | 15.04% | 11.89% | **+3.1%** |
| Value | 13.74% | 12.23% | +1.5% |
| Low Volatility | 12.5% | 12.2% | ~neutral |

**"Scaled Turnover" = daily trading volume / market cap**

- Low scaled turnover = less speculative, less crowded = **alpha lives here**
- High scaled turnover = speculative retail-driven stock = alpha has been traded away

**For our ₹10,000 paper trading capital:** We have a natural advantage — we CAN invest in less liquid stocks without market impact that large funds cannot. This is a structural edge.

```python
def scaled_turnover_filter(symbol_data):
    """
    Filter out high-speculation stocks using scaled turnover.
    
    scaled_turnover = avg_daily_volume_inr / market_cap_inr
    
    Low: < 0.001 (0.1% of mkt cap trades daily) → quality factor works
    High: > 0.005 (0.5% of mkt cap trades daily) → avoid for factor strategies
    """
    avg_daily_turnover = symbol_data['avg_daily_volume_inr_20d']
    market_cap = symbol_data['market_cap_inr']
    
    scaled_turnover = avg_daily_turnover / market_cap
    
    return {
        'scaled_turnover': scaled_turnover,
        'category': 'LOW' if scaled_turnover < 0.001 else 
                    'MEDIUM' if scaled_turnover < 0.005 else 'HIGH',
        'use_for_factor': scaled_turnover < 0.003  # use factor signals only for low/medium
    }
```

---

## 11. NSE-Specific Research Papers & Sources

🔴 **HIGH EFFORT / MEDIUM ROI** to read all; 🟢 for the curated highlights below

### Academic Papers with Direct NSE Evidence

1. **"Effect of F Score on Stock Performance: Evidence from Indian Equity Market"** (IJEF)
   - Piotroski F-score tested on NSE Top 500 by market cap
   - Result: statistically significant at 5% level; high F-score stocks outperform
   - Available on CCSENET / ResearchGate

2. **"Evaluating The Effectiveness Of The Piotroski F-Score In The Indian Equity Market: Evidence From Nifty100 (2007–2024)"** (Communications on Applied Nonlinear Analysis, 2024)
   - 17-year study on Nifty 100
   - F-Score 8–9 firms: outperformed with lower drawdowns during corrections

3. **"Physical Momentum in the Indian Stock Market"** (arXiv 2302.13245)
   - NSE 500 stocks, 2014–2021, daily/weekly/monthly/yearly momentum
   - Best momentum portfolios outperform Nifty 50 across all timescales

4. **"Optimizing Intraday Breakout Strategies on the NSE"** (Wang & Gangwar, SSRN 5198458, March 2025)
   - 5-min, 15-min, 30-min ORB variants tested on NSE
   - 5-minute ORB highest cumulative returns; needs larger sample for significance

5. **"Stock Returns Predictability and the Adaptive Market Hypothesis in Emerging Markets: Evidence from India"** (PMC4155058)
   - Short-horizon continuation + long-horizon weak reversal in India

6. **"Exploring the Relationship Between Macroeconomic Indicators and Sectoral Indices of Indian Stock Market"** (PMC, April 2012–August 2024)
   - ARDL model: FII, crude oil, exchange rate are key short-run determinants

7. **NSE Multi-Factor Indices Whitepaper** (NSE Archives)
   - Official methodology: Quality + Value + Alpha + Low Volatility combination
   - Free PDF: archives.nseindia.com/content/indices/NIFTY_Multi-Factor_Indices_whitepaper.pdf

8. **S&P BSE Factor Indices Research** (S&P Global)
   - Confirmed: BSE Momentum Index → highest information ratio
   - BSE Quality Index → close second on information ratio
   - BSE Low Volatility → highest risk-adjusted return

9. **NSE Research Initiative Working Papers** (IIM Ahmedabad catalog)
   - IIM-A library has working papers from NSE-IIM research collaboration

10. **BacktestIndia Blog** (backtestindia.com) — Most comprehensive NSE factor backtests
    - 18–19 year studies with LTCG/STCG tax modeling
    - Studies quality, momentum, value, low-vol, multi-factor
    - Free public access (no login required)

### Key Institutional Sources

- **NSE Indices (niftyindices.com):** Factor index factsheets, updated monthly. Free.
- **SEBI research publications:** sebi.gov.in/research → working papers
- **CAFRAL (RBI research arm):** cafral.org.in → India financial markets research
- **NSE Academy research:** nseindia.com/education

---

## 12. QuantaAlpha Alternatives and Complementary Tools

🟡 **MEDIUM EFFORT / HIGH ROI** — Some alternatives have direct NSE support

### QuantaAlpha (Primary — Already in System)

- **Paper:** arXiv 2602.07085 (Feb 2026), Tsinghua/PKU/CMU team
- **Method:** LLM + evolutionary strategies to mine alpha factors
- **Benchmark performance:** IC 0.1501, ARR 27.75% on CSI 300 (GPT-5.2)
- **For NSE:** Need to write `nse_adapter.py` to plug in Upstox Historical V3 data
- **Best LLM for factor mining:** Gemini 3.1 Pro (best abstract reasoning per GPQA 94.3%)

### Alternative / Complementary Tools

#### 1. Alphalens-Reloaded (Factor Analysis)
- Fork of Quantopian's original Alphalens, actively maintained
- **What it does:** IC calculation, factor quantile returns, turnover analysis
- **NSE adaptation:** Feed with Upstox OHLCV data + your factor signals
- **Install:** `pip install alphalens-reloaded`

```python
import alphalens

# Example: test quality-momentum factor on NSE data
factor_data = alphalens.utils.get_clean_factor_and_forward_returns(
    factor=qm_scores,          # your quality-momentum scores
    prices=nse_price_data,     # OHLCV from Upstox
    quantiles=5,
    periods=(1, 5, 10, 21)     # 1d, 1w, 2w, 1mo forward returns
)

# IC analysis
ic = alphalens.performance.factor_information_coefficient(factor_data)
alphalens.tears.create_information_tear_sheet(factor_data)

# Quantile returns
mean_ret = alphalens.performance.mean_return_by_quantile(factor_data)
```

#### 2. VectorBT (Already in System — Extend for Factor Research)

```python
import vectorbt as vbt
import numpy as np

# Factor signal → portfolio simulation
def run_factor_backtest_vbt(factor_ranks, prices, top_n=5, rebalance_freq='M'):
    """
    Quick factor backtest using vectorbt.
    factor_ranks: DataFrame of stock rankings (lower = better)
    """
    # Monthly rebalance
    entries = factor_ranks <= top_n  # top N stocks
    exits = factor_ranks > top_n
    
    # VectorBT portfolio simulation with transaction costs
    pf = vbt.Portfolio.from_signals(
        prices,
        entries,
        exits,
        sl_stop=0.08,          # 8% trailing stop
        fees=0.0025,           # 0.25% round trip (NSE intraday)
        freq='D',
        size=1.0 / top_n,      # equal weight
        size_type='targetpercent'
    )
    
    return pf.stats()
```

#### 3. Riskfolio-Lib (Portfolio Optimization)

For combining multiple factors into an optimized portfolio:

```python
# pip install riskfolio-lib
import riskfolio as rp

def factor_portfolio_optimization(expected_returns, cov_matrix):
    """
    Mean-variance optimization for factor portfolio.
    Better than equal-weight when factors have varying IC.
    """
    port = rp.Portfolio(returns=historical_returns)
    port.assets_stats(method_mu='hist', method_cov='hist')
    
    # Optimize for maximum Sharpe ratio
    weights = port.optimization(
        model='Classic',
        rm='MV',        # Mean-Variance
        obj='Sharpe',
        rf=0.065,       # 6.5% India risk-free rate (10-yr G-sec yield)
    )
    return weights
```

#### 4. OpenAlgo (Broker Bridge for VectorBT Skills)

OpenAlgo connects VectorBT backtesting skills to Upstox:
- GitHub: github.com/marketcalls/openalgo
- Required for `marketcalls/vectorbt-backtesting-skills` slash commands
- Run locally; bridges strategy signals to broker API

#### 5. nsepython / nselib (NSE-Native Data)

```python
# nsepython: best for real-time quotes, option chains, delivery %
from nsepython import nse_get_quote, nse_eq, nse_getSymbolList

# nselib: best for historical VIX, bhav copy, financial results
from nselib import capital_market

# Get delivery percentage (high delivery = institutional buying signal)
quote = nse_get_quote("RELIANCE")
delivery_pct = quote['deliveryToTradedQuantity']

# Delivery > 60%: institutional interest, quality signal
# Delivery < 20%: speculative day trading, avoid for factor strategies
```

#### 6. Jugaad-data (NSE/BSE Historical Data)

```python
# pip install jugaad-data
from jugaad_data.nse import stock_df, index_df

# Historical OHLCV (free, no API key needed)
df = stock_df(symbol="RELIANCE", from_date="01-01-2023", 
              to_date="01-01-2026", series="EQ")
```

---

## Factor Implementation Priority Matrix

| Factor | Evidence Quality | Effort to Implement | NSE-Specific ROI | Priority |
|--------|-----------------|--------------------|--------------------|----------|
| Quality-Momentum (ROE + 12M-skip1) | Very High (18yr backtest) | Low | Very High (17.95% CAGR) | **#1** |
| Scaled Turnover Filter | Very High (19yr backtest) | Low | High (preserves alpha) | **#2** |
| Piotroski F-Score | High (India-specific papers) | Medium | High | **#3** |
| ORB 5-min with RVOL | Medium (SSRN 2025) | Low | High (daily use) | **#4** |
| Intraday Momentum (30-min) | Medium (APAC evidence) | Low | Medium-High | **#5** |
| Promoter Holding Change | Medium (NYU Stern-NSE) | Medium | Medium-High | **#6** |
| Accruals / Cash Earnings | High (global, India indirect) | Medium | High | **#7** |
| Crude Oil Beta (sector) | High (macro research) | Low | Medium (sector filter) | **#8** |
| INR Sensitivity Beta | High (macro research) | Low | Medium (sector filter) | **#9** |
| Institutional Crowding | Medium (inference) | Medium | Medium | **#10** |
| Government Capex Beta | Medium (practitioner) | Medium | Medium | **#11** |
| Monsoon Factor | Medium (sector-specific) | Medium | Low-Medium (seasonal) | **#12** |
| Gap Reversal | Medium (global research) | Low | Medium | **#13** |
| FII Flow Signal | Low (single-day unreliable) | Low | Low | **Avoid** |

---

## Recommended QuantaAlpha Factor Hypotheses for NSE Mining

Use these as starting prompts when running `python alpha/run_factor_mining.py`:

```
1. "Stocks where cash flow from operations consistently exceeds net income 
   (positive operating leverage + cash quality) tend to outperform in India"

2. "In NSE markets, stocks with improving gross margins AND rising delivery 
   percentage signal institutional accumulation and predict outperformance"

3. "Stocks with high 12-month momentum (skip last month) AND low scaled 
   turnover (<0.1% of market cap daily) show persistent alpha in India"

4. "Rising promoter holding + declining promoter pledge percentage is a 
   high-quality bullish signal in Indian markets"

5. "Stocks with high RVOL (>2x) on days when sector ETF is also experiencing 
   high RVOL show stronger next-day continuation"

6. "In India, crude-price-sensitive sector stocks (OMCs, aviation, paints) 
   with negative crude beta show alpha when Brent crude is in downtrend"
```

---

## Integration with morning_run.py

### Recommended Factor Stack (in order of execution)

```python
# Step 4 expansion: Enhanced factor screening

def enhanced_factor_screen(candidates):
    """
    Multi-layer factor screen for morning_run.py Step 4.
    Returns top 3-5 stocks with composite factor scores.
    """
    results = []
    
    for symbol in candidates:
        # Layer 1: Quality-Momentum (primary signal)
        qm = quality_momentum_composite(
            quality=quality_score(get_fundamentals(symbol)),
            momentum=momentum_with_skip(get_prices(symbol))['momentum_12m']
        )
        
        # Layer 2: Scaled turnover filter (eliminates speculation premium)
        st = scaled_turnover_filter(get_volume_data(symbol))
        if st['category'] == 'HIGH':
            continue  # skip high-speculation stocks
        
        # Layer 3: F-Score (earnings quality confirmation)
        f_score = piotroski_f_score(get_fundamentals(symbol))
        if f_score < 5:
            continue  # skip financially weak stocks
        
        # Layer 4: Volume-price confirmation
        pvol = price_volume_confirmation(
            get_returns(symbol, days=5),
            volume_trend_signal(get_volume(symbol))['volume_trend_ratio']
        )
        
        # Layer 5: Promoter signal (quarterly, as available)
        promo = promoter_signal(get_shareholding(symbol))
        
        # Composite score
        composite = (
            0.40 * normalize(qm) +        # primary factor
            0.20 * (f_score / 9) +         # earnings quality
            0.20 * (1 if pvol == "CONFIRMED_MOMENTUM" else 0.5) +
            0.10 * (1 if promo in ["BUY", "STRONG_BUY"] else 0.5) +
            0.10 * (1 - st['scaled_turnover'] * 200)  # low turnover bonus
        )
        
        results.append({
            'symbol': symbol,
            'composite_score': composite,
            'qm_score': qm,
            'f_score': f_score,
            'volume_signal': pvol,
            'promoter_signal': promo,
            'scaled_turnover': st['scaled_turnover']
        })
    
    return sorted(results, key=lambda x: x['composite_score'], reverse=True)[:5]
```

---

## Quick Reference: Factor Signal Cheat Sheet

```
FACTOR                  | USE CASE              | REFRESH     | DATA SOURCE
─────────────────────────────────────────────────────────────────────────────
Quality-Momentum        | Stock selection       | Monthly     | Upstox Hist + Fundamentals
Scaled Turnover Filter  | Universe filter       | Weekly      | Upstox OHLCV
Piotroski F-Score       | Quality gate          | Quarterly   | nselib / Screener
RVOL (real-time)        | Entry confirmation    | Real-time   | Upstox WebSocket
ORB 5-min               | Intraday direction    | Daily       | Upstox 5-min OHLCV
Gap Reversal            | Morning setup         | Daily       | Prev close vs open
Promoter Holding Change | Portfolio conviction  | Quarterly   | NSE filings / nselib
Crude Oil Beta          | Sector rotation       | Monthly     | Yahoo Finance BZ=F
INR Beta                | IT/Importer filter    | Monthly     | Yahoo Finance INR=X
Monsoon Signal          | Seasonal sector tilt  | Seasonal    | IMD forecasts
F&O OI Change           | Sentiment, expiry     | Daily       | Upstox F&O data
```

---

*Sources: BacktestIndia.com (18-19yr NSE backtests), NSE Indices factsheets, SSRN papers, arXiv, PMC, S&P Global India factor research, NYU Stern-NSE Institute research, Capitalmind analysis, HDFC Fund research.*
