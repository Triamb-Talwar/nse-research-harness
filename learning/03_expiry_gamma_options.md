# NSE Expiry Day & Options Strategies
# Effort/ROI ranked | May 2026 | Agent research

---

## CRITICAL UPDATE — Expiry Schedule Changed September 2025
Nifty weekly options now expire **TUESDAY** (not Thursday).
BankNifty weekly options **discontinued November 2024** — monthly only (last Tuesday of month).
CLAUDE.md Rule 3 is outdated — update "expiry eve" to Monday (eve of Tuesday expiry).

---

## TL;DR for Claude Morning Pipeline

**Use immediately:**
- PCR from nselib option chain → direction bias
- Max pain calculation → intraday target level
- OI walls (call wall = resistance, put wall = support) → intraday range
- VIX/HV spread check → only sell premium when VIX > HV by 2%+

**Build next:**
- Iron condor on Friday (3 DTE before Tuesday expiry) when VIX 15-20
- 2 PM momentum play on expiry day (buy ATM directional option)

---

## 🟢 1. Max Pain — LOW EFFORT / HIGH ROI

Nifty pins within 50-80 points of max pain ~60-65% of expiry days.
Works best in low-VIX, range-bound markets. Degrades in trending markets.

```python
def calculate_max_pain(option_chain_df, lot_size=65):
    strikes = option_chain_df['strike'].values
    min_loss, max_pain_strike = float('inf'), None
    for test_strike in strikes:
        ce_loss = sum(max(0, test_strike - k) * row['ce_oi'] * lot_size
                      for k, row in zip(strikes, option_chain_df.itertuples()))
        pe_loss = sum(max(0, k - test_strike) * row['pe_oi'] * lot_size
                      for k, row in zip(strikes, option_chain_df.itertuples()))
        total = ce_loss + pe_loss
        if total < min_loss:
            min_loss, max_pain_strike = total, test_strike
    return max_pain_strike
```

**Trading rule:** After 12:30 PM on expiry day, if Nifty is >100 points above max pain
with 2 hours left → fade toward max pain. Combine with PCR and OI walls.

---

## 🟢 2. PCR Signal — LOW EFFORT / HIGH ROI

| PCR | Signal |
|-----|--------|
| > 1.4 | Strongly BULLISH (extreme fear = contrarian buy) |
| 1.2-1.4 | Mildly bullish |
| 0.8-1.2 | Neutral |
| 0.6-0.8 | Mildly bearish |
| < 0.6 | Strongly BEARISH (extreme greed = contrarian sell) |

Use OI-based PCR (not volume PCR) for next-day directional bias.
Signal is strongest when PCR extreme holds for 2-3 consecutive sessions.

```python
from nselib import derivatives

def get_pcr_signal(symbol="NIFTY", expiry_date="2026-05-27"):
    chain = derivatives.nse_live_option_chain(symbol=symbol, expiry_date=expiry_date)
    pcr = chain['pe_oi'].sum() / chain['ce_oi'].sum()
    if pcr > 1.4: return "STRONGLY_BULLISH", pcr
    elif pcr < 0.6: return "STRONGLY_BEARISH", pcr
    return "NEUTRAL", pcr
```

---

## 🟢 3. OI Walls — LOW EFFORT / HIGH ROI

Strike with highest call OI = resistance (gamma wall upside).
Strike with highest put OI = support (gamma wall downside).
Price oscillates between these intraday.

```python
def find_oi_walls(option_chain_df):
    call_wall = option_chain_df.loc[option_chain_df['ce_oi'].idxmax(), 'strike']
    put_wall  = option_chain_df.loc[option_chain_df['pe_oi'].idxmax(), 'strike']
    return call_wall, put_wall  # resistance, support
```

**OI buildup signal:** If OI spikes >20% in futures without news → big directional
move imminent. Watch participant-wise OI (FII vs retail) for direction.

---

## 🟢 4. Short Straddle Setup — LOW EFFORT / HIGH ROI

Entry: IV Rank > 50%, VIX 15-20, VIX > HV by 2%+
Strike: ATM (nearest 50-point multiple to spot)
Always hedge: buy wings to create iron fly (defines max loss)

```python
def compute_iv_hv_spread(lookback_days=20):
    import yfinance as yf
    import numpy as np
    from nselib import capital_market
    from datetime import date, timedelta
    end = date.today().strftime("%d-%m-%Y")
    start = (date.today()-timedelta(days=30)).strftime("%d-%m-%Y")
    vix_data = capital_market.india_vix_data(from_date=start, to_date=end)
    india_vix = float(vix_data.iloc[-1]['PrevClose'])
    nifty = yf.download("^NSEI", period="60d", interval="1d", progress=False)
    realized_vol = nifty['Close'].pct_change().tail(lookback_days).std() * np.sqrt(252) * 100
    return india_vix, realized_vol, india_vix - realized_vol
    # Spread > +2% → SELL PREMIUM. Spread < 0% → DON'T SELL.
```

---

## 🟡 5. Iron Condor — MEDIUM EFFORT / HIGH ROI

**Best entry: Friday before expiry Tuesday (3 DTE)**
Weekend decay (Fri→Sat→Sun→Mon) = 3 calendar days of theta, 0 trading days.

```
VIX 15-20: sell ATM ±150, buy wings ±300
VIX < 15:  sell ATM ±100, buy wings ±200
VIX > 20:  DO NOT ENTER
Exit:       50% of max credit OR expiry day 2:30 PM
Margin:     ~Rs35-45K for 1 lot Nifty
Max loss:   150 × 65 = Rs9,750 (capped)
```

---

## 🟡 6. 2 PM Expiry Day Momentum — MEDIUM EFFORT / HIGH ROI

After 2 PM on Tuesday expiry, if Nifty is trending, the move **accelerates**.
Dealers unwinding hedges → momentum feeds itself. NEVER fade a 2 PM trend.

```
Setup:   Expiry day, after 2:00 PM
Signal:  Clear break above/below ATM strike with >50pt range from 1:30 PM anchor
Action:  Buy ATM directional option (CE bullish / PE bearish)
Size:    1 lot (65 shares)
Target:  50-75% premium gain
Stop:    25% of premium paid
Exit:    Mandatory by 3:10 PM (options spreads widen to Rs5-8 after 3 PM)
```

---

## 🟡 7. Gamma Flip Level — MEDIUM EFFORT / HIGH ROI

Above gamma flip: market makers are long gamma → stabilizing (buy dips, sell rallies)
Below gamma flip: market makers are short gamma → amplifying (sell dips, buy rallies)

The flip level is where cumulative GEX (Gamma Exposure) crosses zero.
Approximate using call vs put gamma × OI from option chain.

---

## 🟡 8. Expiry Week Pattern — MEDIUM EFFORT / HIGH ROI

| Day | Dynamic |
|-----|---------|
| Friday | Best sell entry (3 DTE), capture all weekend theta |
| Monday | Fast theta decay (1 DTE), premium short edge |
| Tuesday | Expiry day — peak volatility, gamma explosion 2-3 PM |

---

## Open Source Tools

```bash
# Option chain fetcher (NSE public API)
# GitHub: anshuthopsee/nse-oi-visualizer (live at nse-oi-visualizer.pages.dev)
# GitHub: atrybyme/Open-Interest-NSE-Live-Analysis (includes max_pain.py)
# GitHub: VarunS2002/Python-NSE-Option-Chain-Analyzer

def fetch_nse_option_chain(symbol="NIFTY"):
    import requests, pandas as pd
    headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.nseindia.com"}
    session = requests.Session()
    session.get("https://www.nseindia.com", headers=headers, timeout=10)
    url = f"https://www.nseindia.com/api/option-chain-indices?symbol={symbol}"
    data = session.get(url, headers=headers, timeout=10).json()
    rows = [{'strike': x['strikePrice'],
             'ce_oi': x.get('CE',{}).get('openInterest',0),
             'pe_oi': x.get('PE',{}).get('openInterest',0),
             'ce_iv': x.get('CE',{}).get('impliedVolatility',0)}
            for x in data['records']['data']]
    return pd.DataFrame(rows)
```

**Paid tools:** AlgoTest (Rs499/month) for backtesting, Opstra (Rs1,500) for IV surface.

---

## Rs50,000 Capital Allocation for Options

```
Intraday equity trades:    Rs30,000-35,000
Options overlay:           Rs5,000-8,000 (1 lot premium or iron condor margin)
Buffer:                    Rs7,000-10,000

Iron condor margin:        ~Rs35-45K (uses most of capital — pick one or the other)
ATM directional option:    Rs500-1,500 premium (cheap, well-defined risk)
```

---

Sources: Zerodha Varsity (max pain, PCR, calendar spreads), AlgoTest blog (iron condor
backtests), NSE India (OI spurts, expiry schedule changes Sep 2025), NiftyTrader
(expiry day trap), EnrichMoney (gamma blast strategy), TalkOptions (IV rank)
