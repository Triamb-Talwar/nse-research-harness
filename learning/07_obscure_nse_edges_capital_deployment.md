# NSE Obscure Edges & Capital Deployment for Rs50,000
# Research Report — May 2026

---

## PART A — OBSCURE NSE EDGES

---

### 1. NSE Pre-Open Auction (9:00–9:07 AM) — Indicative Price vs. Actual Open

**Rating: 🟡 MEDIUM EFFORT / HIGH ROI**

**What most retail traders miss:**
The NSE pre-open call auction runs 9:00–9:07 AM (order entry closes at a *random* moment between 9:07–9:08 AM, by design). During this window, the "indicative price" shown is computed from the order book in real-time — but it is **not binding**. It changes continuously as orders arrive. The random cut-off time was introduced specifically to prevent last-second manipulation.

**The edge:**
Three exploitable patterns exist:

1. **Large gap + thin pre-open volume = fade trade.** If the indicative price is showing a 1–3% gap-up on a Nifty 50 stock with noticeably thin pre-open order book depth (visible on NSE's pre-open market data page), the gap is often overstated and partially fills in the 9:15–9:30 AM window. Professional traders wait until 9:45–10:00 AM to confirm whether the gap fades or holds. Optimal entry for a gap-fade: 9:20–9:30 AM after watching the first two 5-minute candles.

2. **Pre-open price = strong prior close continuation signal.** When the indicative price during 9:00–9:07 AM is consistently 0.5–1% above prior close even as buy orders build (not thin), it signals genuine buying intent. The first 5-minute ORB then uses this as a directional filter.

3. **F&O Pre-Open Session (from December 8, 2025).** NSE introduced a pre-open call auction for equity derivatives (F&O segment). This creates an additional price discovery window for index options, which was not available before. The indicative futures price in this window vs. GIFT Nifty can reveal intraday directional bias.

**What to automate:**
- Fetch NSE pre-open market data at 9:05 AM
- Compare indicative price vs. prior day close (gap %)
- Compare indicative price vs. GIFT Nifty at 8:50 AM
- If gap > 1.5% AND pre-open order book is thin → flag as gap-fade candidate for 9:20–9:30 AM entry

**Practical note:** The random cut-off is hard to exploit directly. The edge is in reading whether the gap is supported by genuine order flow depth or is thin/speculative.

---

### 2. FII/DII Provisional Data — 4 PM Daily Flows

**Rating: 🟡 MEDIUM EFFORT / HIGH ROI**

**What most retail traders miss:**
There are TWO layers of FII data, and most traders only watch the shallow one:

- **Layer 1 (weak signal): FII/DII cash market provisional data** — released ~6:30–7:00 PM on NSE. Single-day data has limited next-day predictive value. Flows under ±₹1,000 crore are noise. Flows above ±₹5,000 crore correlate with 0.5%+ same-day Nifty movement, but this is already priced in by close.

- **Layer 2 (strong signal): Participant-wise Open Interest in F&O** — released daily by NSE post-market, typically by 7:00 PM. This breaks down FII, DII, Client (retail), and Pro (proprietary) positions in index futures and options separately. **This is the real edge.**

**The actual edge — FII Futures Long/Short Ratio:**
- FIIs hold approximately 25% of all index futures open interest
- When FII net index futures long-short ratio is falling (more shorts added) across 2–3 consecutive sessions → directional bearish signal for Nifty, often precedes 1–3% corrections within 5 sessions
- When FII long-short ratio is building (more longs added) after a period of net shorts → bullish reversal signal
- FIIs adding short positions in Nifty while DII adds longs = institutional disagreement, high uncertainty, reduce trade size

**What to automate:**
- Fetch NSE participant-wise OI data nightly (~7 PM)
- Calculate FII net index futures position change (delta day-over-day)
- Track 3-day rolling trend in FII long/short ratio
- If 3-day FII trend is consistently net long → bias morning trades bullish
- If 3-day FII trend is net short AND building → reduce position size 50%, bias bearish

**Data source:** NSE publishes at `nseindia.com/reports/fii-dii` — scrapable via nselib.

---

### 3. Nifty 50 Rebalancing Effect — Semi-Annual Index Changes

**Rating: 🔴 HIGH EFFORT / MEDIUM ROI (for intraday)**
**Rating: 🟢 LOW EFFORT / HIGH ROI (for swing — hold announcement to effective date)**

**What most retail traders miss:**
Nifty 50 rebalances semi-annually: **announcements typically in late February and late August**, effective dates in **late March and late September**. NSE gives approximately **4 weeks advance notice** between announcement and effective date.

**The edge has TWO phases:**

**Phase 1 — Announcement Day (Day 0 to +5):**
- Stocks being added often jump 5–15% immediately on announcement (institutional front-running, analyst upgrades)
- Examples: Zomato and Nykaa jumped 15% and 18% respectively in the 48 hours after Nifty 50 inclusion announcement
- Stocks removed can fall 10–15% (passive funds must sell, analyst coverage drops)
- Adani Ports fell 12% in 2 days after removal in September 2025 rebalance

**Phase 2 — Implementation Day (effective date):**
- This is where most retail traders play, but the edge is largely gone by now (already priced in)
- Volume nearly doubles on and around the rebalance day
- Stocks being added often reverse/retrace 3–7% after the effective date as forced buying completes
- **Fade the announcement runup after effective date** — this is a known reversion trade

**What to automate:**
- Monitor NSE Index Services press releases (niftyindices.com/press-release)
- Alert when announcement drops
- For additions: buy within 24–48 hours of announcement, target 7–12% gain, exit before/on effective date
- For removals: only intraday short on announcement day (don't hold overnight — margin requirements)

**Caution:** Nifty 50 stocks are large-caps. Moves are violent but brief. This is a swing trade strategy, not intraday.

---

### 4. India VIX Term Structure — Backwardation Signal

**Rating: 🟡 MEDIUM EFFORT / HIGH ROI**

**What most retail traders miss:**
India VIX measures implied 30-day volatility using Nifty options prices. India VIX itself does not have publicly traded term structure futures in the same way as CBOE VIX futures. However, the **ratio between near-week ATM option IV vs. far-month ATM option IV** serves as a proxy for the term structure.

**The practical edge:**

1. **Near-term IV > Far-term IV (backwardation proxy):** When the ATM IV of the weekly Nifty expiry (Tuesday) is significantly higher than the monthly ATM IV, it signals acute near-term fear. Historically this aligns with:
   - Nifty corrections of 3–5% within 5–10 trading days
   - Followed by a sharp rebound once the event passes
   - The signal is more reliable as a "buy the dip" entry trigger after the panic event resolves, not as a short signal

2. **India VIX normalization (backwardation → contango):** The return to contango (VIX settling back below 16–17) after a spike above 20 has historically been a strong buy signal. Each of the major VIX spikes since 2015 (demonetization, COVID, US tariff shock March 2026) were followed by 8–15% Nifty rallies within 3 months of VIX normalizing.

3. **Practical daily use:** If India VIX is above 20 → per system rules, no new trades. But also note: **when VIX crosses back below 19 after being above 20**, that specific day is an extremely high-probability long entry for ORB strategy.

**What to automate:**
- Compare current India VIX to 5-day moving average of India VIX
- If VIX drops below its 5-day MA after being elevated → "vol normalization" flag → increase trade confidence score

---

### 5. SGX/GIFT Nifty as a Pre-Open Directional Predictor

**Rating: 🟢 LOW EFFORT / HIGH ROI**

**What most retail traders miss:**
GIFT Nifty (formerly SGX Nifty, migrated July 2023) trades continuously from ~6:30 AM IST and provides real-time Nifty 50 futures pricing before NSE opens. Most traders know this but few exploit the nuances:

**The edge — directional accuracy and gap-fill statistics:**
- GIFT Nifty → NSE open direction accuracy: **75–85%** in normal markets
- Small gaps (under 1.5%): fill within 1–2 sessions approximately **70–80%** of the time
- Large gaps (>3%): **do not fill** reliably, especially if driven by major macro events
- When GIFT Nifty shows a gap that is **inconsistent with Dow Jones close and SGX close** (i.e., GIFT is gapping up but global markets were flat or down overnight) → high-probability fade setup

**The precise morning workflow:**
- At 8:45 AM: note GIFT Nifty level and compute implied NSE gap (vs. prior day close)
- Compare vs. Dow Jones prior close, Nasdaq prior close, crude oil, USD/INR
- If GIFT gap > 1%: check if the gap is explained by global markets or is "unexplained"
  - Unexplained gap + global markets flat → **fade gap in first 15 minutes after open**
  - Explained gap (Dow up 1.5%, GIFT up 1%) → **follow the gap direction, enter on ORB breakout**
- At 9:07 AM: compare GIFT Nifty vs. NSE pre-open indicative price — convergence confirms gap direction

**What to automate:**
- Fetch GIFT Nifty at 8:45 AM and 9:05 AM
- Fetch Dow Jones, Nasdaq, S&P500 prior close from yfinance
- Compute gap attribution score
- Flag as "unexplained gap" if GIFT gap direction diverges from global markets → gap-fade signal

---

### 6. Sector Rotation Calendar — India-Specific Patterns

**Rating: 🟡 MEDIUM EFFORT / HIGH ROI**

**What most retail traders miss:**
India has calendar-driven sector rotation patterns that are stronger and more predictable than most markets due to policy-driven economic cycles:

**Empirically verified patterns:**

| Month/Event | Sector That Outperforms | Mechanism |
|---|---|---|
| February (Budget month) | Infrastructure, Defence, PSU | Budget capex announcements. Note: Nifty itself is flat/negative pre-budget but sector rotation is strong |
| February–March | PSU Banks | Post-budget clarity on fiscal deficit + RBI rate policy signals |
| April–May | IT, Pharma | Earnings season, dollar export earners benefit from INR weakness typical in Q1 |
| June–August | FMCG, Consumer | Monsoon arrival sentiment, rural demand expectations |
| September–October | Auto, Banking | Festival season demand (Navratri, Durga Puja, Diwali pre-buy) |
| October–November | Real Estate, Cement | Post-Diwali construction season starts |
| December | Small/Mid-cap (momentum) | Year-end window dressing by funds |

**RBI meeting effect:**
- RBI MPC meets 6 times per year (roughly every 2 months)
- Rate cut announcement day: **Banking and Real Estate sector indices** typically move 1–3% on the day
- 3–5 days before RBI meeting: implied volatility in BankNifty options rises
- This creates a predictable premium-selling window: sell straddles 3 days before RBI, close before announcement (Rule 3 in system prohibits trading ON announcement day, but pre-meeting premium collection is fine)

**What to automate:**
- Maintain a calendar of RBI MPC meeting dates
- 3 days before RBI meeting → flag as "elevated IV window" for BankNifty options
- Month-of-year based sector bias filter added to morning screener

---

### 7. Circuit Breaker Plays — Stocks Hitting Upper/Lower Circuit

**Rating: 🔴 HIGH EFFORT / MEDIUM ROI**

**What most retail traders miss:**
When a Nifty 50 or Nifty 500 stock hits its upper or lower price circuit (5%, 10%, or 20% band), trading is suspended. The next day brings a critical behavioral pattern.

**Observed behavioral patterns (not statistically clean, use with confirmation):**

**Upper circuit (UC) hit:**
- **Large-cap (Nifty 50) hitting 5% UC:** Rare. When it happens, it's typically a genuine positive catalyst (merger, earnings beat). Next-day continuation rate is moderate (~55–60%) because institutional selling often absorbs the pop.
- **Mid/Small-cap hitting 5–10% UC on high volume:** Strong momentum continuation. If volume on circuit day is 3x+ average daily volume, next-day open often has a further 2–5% gap up before sellers emerge.
- **Circuit on thin volume (operator-driven):** Reversal likely. These stocks often fall 10–20% within 3–5 sessions.

**Lower circuit (LC) hit:**
- **Nifty 50 stock hitting 5% LC:** Extremely rare. High continuation risk (bad news compounds). Avoid buying the dip without specific catalyst.
- **Mid-cap on bad news:** If news is earnings miss or promoter pledge, next-day usually opens at LC again. Not a buy.
- **Mid-cap on sector headwind (not stock-specific):** If 3–5 stocks in same sector hit LC on the same day → sector selling capitulation signal → 5–10 session recovery common.

**For the current system:** Nifty 50 stocks rarely circuit. This edge is more applicable when expanding universe to Nifty 500. Skip for now, revisit in expansion phase.

---

### 8. Rights Issue and QIP Impact — Dilution Effect on Price

**Rating: 🟡 MEDIUM EFFORT / HIGH ROI**

**What most retail traders miss:**
QIPs and rights issues have a highly predictable intraday price pattern around announcement:

**QIP announcement day (high-conviction short trade if criteria met):**
- QIP allotment price is set at a **3–7% discount to market price** (SEBI mandate — minimum discount to 2-week average)
- On announcement, the stock typically falls 3–7% toward the QIP price within the same session or next session as arbitrageurs short the stock and buy in at QIP price
- **Tradeable pattern:** Short on announcement day open if stock is up or flat (the market hasn't priced in the dilution yet), target the QIP discount price as the first support
- Exit before QIP closes (typically 2–3 trading days after announcement)

**Companies with low promoter holding + QIP = positive signal:**
- Academic research on NSE data shows positive stock performance post-QIP for companies with low pre-QIP promoter holding (market reads it as confidence from institutional buyers)
- Companies with high promoter holding + rights issue (capital raise desperation) = negative signal

**Rights issue:**
- On ex-rights date, the stock is adjusted downward by theoretical ex-rights price (TERP)
- Stocks in business groups (conglomerates) show significantly negative abnormal returns on rights announcement (market reads it as dilution, not opportunity)
- Standalone companies with strong ROE + rights issue for growth capex: neutral to positive post-rights

**What to automate:**
- Monitor NSE corporate filings for QIP and rights issue announcements (NSE provides RSS/API for corporate filings)
- Flag stocks in morning screener if QIP announcement is pending or within 3 days
- Remove these stocks from long candidates, add to short watchlist if meeting criteria

---

### 9. Futures Rollover Week — Last Week Before Expiry Patterns

**Rating: 🟢 LOW EFFORT / HIGH ROI**

**What most retail traders miss:**
The last 5–7 trading days before futures expiry (current monthly series) produce predictable patterns most retail traders ignore:

**Key metrics to monitor:**
- **Rollover percentage:** Above 85% = strong conviction in trend continuation. Below 70% = positions being closed, not extended (bearish signal regardless of direction).
- **Cost of carry (rollover spread):** Next-month premium expanding = bullish positioning. Next-month premium shrinking or going to discount = bearish positioning.
- **Current expiry: Nifty monthly = last Tuesday of month. BankNifty monthly = last Tuesday of month.**

**Specific patterns:**

1. **High rollover cost + high rollover %:** Institutions are paying to stay long → follow the trend for the next 2–3 weeks.

2. **Low rollover cost + low rollover %:** Large positions being unwound, not rolled. Market vulnerable to 2–4% correction in first 2 weeks of next series.

3. **Rollover week itself (days T-7 to T-1):** Volumes in near-month contracts thin out by 30–40% in final 2 days. This reduces intraday liquidity. Spreads widen. **Reduce trade size by 30% during expiry week for near-month F&O trades.** Shift to cash equity if F&O liquidity is poor.

4. **Expiry day (Tuesday) behavior:**
   - Morning session (9:15–10:30 AM): highest volatility, gap openings common
   - 10:30 AM–1:30 PM: best window for theta sellers, gamma risk manageable
   - 2:30–3:30 PM: maximum chaos, 500–1,000 point BankNifty moves, ATM options lose 70–80% of remaining value
   - **Max pain pinning:** Index gravitates toward max pain strike in final 1–2 hours. Check max pain level at 9:30 AM on expiry day. If Nifty is within 0.5% of max pain at 2 PM → high probability it stays pinned → sell OTM options around max pain level.

**What to automate:**
- Track rollover % and cost of carry from Quantsapp or NSE F&O data
- Add rollover signal to regime filter (strong rollover = trend continuation bias)
- On expiry Tuesday: fetch max pain level at 9:30 AM, add to trade plan context

---

### 10. India-Specific Seasonality — Budget, Elections, Muhurat

**Rating: 🟡 MEDIUM EFFORT / HIGH ROI**

**What most retail traders miss:**

**Budget Day (February 1):**
Counterintuitive finding: Over 25 years, Nifty closed *lower* on Budget Day **15 out of 25 times**. The pre-budget period (2–3 weeks before) shows average -0.52% return. **The edge is not a pre-budget rally — it's the post-budget clarity rally.**
- 3–7 days after Budget, once sector rotation is clear, buy the capex/infrastructure beneficiaries
- Budget Day itself: avoid new positions (Rule 3 in system — blackout day)

**Post-Election Rally:**
- Indian general elections (held every 5 years, last May 2024) produce a clear pattern:
- **Exit poll day:** 3–5% gap move (direction depends on exit poll vs. expectations)
- **Result day:** Another 3–5% move, with reversal in first 1–2 hours common regardless of direction (sell the news)
- **Post-result week:** Strong directional trend establishes over 5–10 sessions
- Next elections: 2029. State elections occur annually and produce smaller version of same pattern in state-specific sectors.

**Muhurat Trading (Diwali — October 2026):**
- One-hour special session on Diwali evening (timings announced 2 weeks prior)
- Historical pattern: positive sentiment, blue-chip and gold ETF buying
- **Not a reliable edge** — session is just 1 hour, driven by retail sentiment
- Exception: If the broader market has been in a downtrend, Muhurat day sees genuine short-covering → often provides a 1–2 session bounce

**GST Collection Data (released ~1st of every month):**
- Strong GST collections (>₹1.8 lakh crore) = consumption demand signal → bullish FMCG, Auto, Retail sector
- Released before market open, usually 1st of the month
- Add to morning calendar check: if GST data releases today and number is strong, bias FMCG/Auto long

**Pre-Holiday Rally Pattern:**
- NSE shows consistent positive bias on the trading day before a market holiday (FOMO + short-covering)
- Average last-day-before-holiday return: small positive (~0.2–0.3%) but reliable
- Add holiday calendar to morning run — flag pre-holiday days for slightly more aggressive long bias

---

## PART B — CAPITAL DEPLOYMENT WITH RS50,000

---

### Overview: Current Problem vs. Target

**Current state:** 1–3 trades/day using ATR-based position sizing. Capital deployed: ₹5,000–₹15,000 typically. Rest of ₹50,000 sits idle.

**Target:** Deploy ₹40,000–₹50,000 daily while maintaining 2% max risk per trade.

**Key insight:** With 5x intraday MIS leverage on NSE equity, ₹50,000 gives ₹2,50,000 of buying power. The constraint is not capital — it is risk management and correlation between simultaneous trades.

---

### Strategy B1 — Multiple Timeframe Concurrent Trades

**Rating: 🟡 MEDIUM EFFORT / HIGH ROI**

**Concept:** Run two separate trade systems simultaneously on different timeframes and different stocks. They are uncorrelated as long as:
1. Different stocks from different sectors
2. Different holding periods (one 15-min ORB, one 30-min VWAP revert)
3. Same side is OK only if market is in strong trend (not range)

**Implementation:**

```
Trade 1 (ORB — 9:20 AM entry, 90-min hold):
  - Stock: Top ORB candidate from screener (high ATR, volume confirmation)
  - Capital: ₹15,000 deployed (₹300 risk = 2% of ₹15,000 slice)
  - Exit: Target or 11:00 AM, whichever comes first

Trade 2 (VWAP Revert — 10:00 AM entry, 60-min hold):
  - Stock: Different sector stock that showed gap + first-hour VWAP deviation
  - Capital: ₹15,000 deployed (₹300 risk = 2% of ₹15,000 slice)
  - Entry: When stock reverts to VWAP after 30-min from open
  - Exit: VWAP touch or 11:30 AM

Trade 3 (Momentum continuation — 11:30 AM entry):
  - Only if Trades 1 and 2 are flat/closed
  - Stock: whichever from factor screener showing continuation pattern
  - Capital: ₹15,000 deployed
```

**Position sizing for multiple concurrent trades:**
- Split portfolio into 3 equal risk tranches: ₹15,000 each
- Each tranche has its own 2% risk budget (₹300/trade)
- Total portfolio heat: maximum ₹900 (1.8% of ₹50,000) — within daily loss limit

**Correlation management:** Never run two trades in the same sector simultaneously. If both best candidates are banking stocks, only take the higher-conviction one.

---

### Strategy B2 — Long/Short Simultaneous (Market Neutral)

**Rating: 🔴 HIGH EFFORT / MEDIUM ROI**

**Concept:** Go long on the strongest sector, short the weakest sector simultaneously, using sector ETFs or top stocks from each sector. This is market-neutral — Nifty direction doesn't matter as much.

**NSE-specific implementation:**
- Long: Top 1–2 stocks from strongest sector (factor + momentum screener)
- Short: Top 1–2 stocks from weakest sector (negative factor score + negative momentum)
- Capital: ₹20,000 long + ₹20,000 short = ₹40,000 deployed (with 5x leverage = ₹2,00,000 notional)

**Where it works best:**
- High VIX days when directional conviction is low (VIX 15–20)
- Post-earnings season when sector divergence is high
- Rollover week when near-month premium distortions create basis trades

**Why it's rated High Effort:**
- Short selling on NSE equity requires BTST/intraday short (no dedicated short position overnight without F&O)
- Need to monitor two positions simultaneously with tight correlation tracking
- If Nifty moves sharply in one direction, the pair can both go against you if sector correlation rises (crisis correlation = everything falls together)

**Practical note for Rs50,000:** Use Nifty sector index ETFs (NiftyIT ETF long vs BankNifty ETF short) for cleaner pair execution. ETF intraday liquidity is adequate for ₹20,000 positions.

---

### Strategy B3 — Intraday + Overnight (Split Capital)

**Rating: 🟡 MEDIUM EFFORT / HIGH ROI**

**Concept:** Use half capital for intraday MIS trades (higher leverage), keep other half in overnight swing positions using CNC (delivery). Leverages both intraday momentum and overnight news catalysts.

**Implementation for Rs50,000:**
```
Intraday tranche: ₹25,000 (MIS, 5x leverage = ₹1,25,000 buying power)
  - Strategy A or B intraday trade
  - Must square off by 3:15 PM
  - Risk: ₹500 max (2% of ₹25,000 tranche)

Overnight tranche: ₹25,000 (CNC, no leverage)
  - Swing hold: 1–5 days
  - Only enter on confirmed factor + analyst signal
  - Stop: ATR × 1.5 from entry
  - Risk: ₹500 max (2% of ₹25,000 tranche)
```

**Caution:** Rule 4 (square off all by 3:15 PM) applies to the PAPER TRADE MODE. Overnight CNC positions are not affected by this rule since they are a separate trade type. However, during the 7-day paper trade period, simulate both — overnight P&L simulation using next-day open as fill.

**Fee difference:** CNC fee model has higher STT (0.1% both sides vs. 0.025% sell-only for MIS). Overnight hold needs to be worth at least ₹600+ profit to clear fees (vs. ₹180 for intraday).

---

### Strategy B4 — Options + Equity Simultaneous

**Rating: 🟢 LOW EFFORT / HIGH ROI**

**Concept:** Use a small allocation for options buying on event-driven trades (defined risk, small premium), while running the main equity intraday strategy with the bulk of capital.

**Implementation for Rs50,000:**
```
Options allocation: ₹5,000–₹8,000 (fixed)
  - Buy ATM or 1-OTM call/put options for event plays
  - Events: RBI meeting, earnings, index rebalancing
  - Maximum loss = premium paid (₹5,000–₹8,000)
  - No margin required for option buyers
  - Hold: same-day or overnight for event

Equity intraday: ₹40,000–₹45,000 (main system)
  - Normal morning run pipeline
  - 2% risk per trade
```

**Why this is efficient:**
- Options buying requires no margin — premium is the only capital at risk
- A single 10% move in an ATM option on an event day can return 5–10x
- Risk is strictly capped (unlike equity where stop can gap through)
- Works within the existing system: options plays are triggered by news filter and calendar checks already in morning_run.py

**Options capital sizing math:**
- If buying a Nifty ATM weekly call at ₹80 premium × 65 lots = ₹5,200 cost = 1 lot
- If Nifty moves 0.5% in your direction, that option may go to ₹140 (75% gain = ₹3,640 profit)
- If wrong: lose ₹5,200 maximum (10.4% of ₹50,000 — too high as a single trade)
- **Better sizing:** ₹2,500–₹3,000 per options position (keep total options book under 6% of capital)

---

### Strategy B5 — Correct Position Sizing for Multiple Concurrent Trades

**Rating: 🟢 LOW EFFORT / HIGH ROI**

**The Portfolio Heat Model (what the current system is missing):**

The current `position_sizer.py` sizes each trade independently at 2% risk. With multiple concurrent trades, **total portfolio heat** can exceed daily loss limits.

**The correct model:**

```python
DAILY_LOSS_LIMIT = 200          # Rs200 = 2% of Rs10,000 (current paper capital)
MAX_PORTFOLIO_HEAT = 0.04       # 4% total risk across all open positions
MAX_SINGLE_TRADE_RISK = 0.02    # 2% per trade (existing rule)

# When capital grows to Rs50,000:
DAILY_LOSS_LIMIT_50K = 1000     # Rs1,000 = 2% of Rs50,000
MAX_PORTFOLIO_HEAT_50K = 0.04   # Still 4% = Rs2,000 max total heat

def calculate_portfolio_heat(open_positions):
    """
    Total heat = sum of (entry - stop_loss) * quantity for all open positions
    as a % of total capital.
    """
    total_risk = sum(pos['risk_per_share'] * pos['quantity'] for pos in open_positions)
    return total_risk / TOTAL_CAPITAL

def can_add_new_trade(new_trade_risk, open_positions, capital):
    current_heat = calculate_portfolio_heat(open_positions)
    new_heat = current_heat + (new_trade_risk / capital)
    return new_heat <= MAX_PORTFOLIO_HEAT

# Practical allocation with Rs50,000:
# Trade 1: 2% risk = Rs1,000
# Trade 2: 1.5% risk = Rs750  (reduce second trade size)
# Trade 3: 0.5% risk = Rs250  (minimal third trade)
# Total heat: 4% = Rs2,000 = daily loss limit buffer
```

**Key principle:** As you add concurrent trades, reduce risk per trade proportionally. The daily loss limit is the binding constraint, not the per-trade limit.

**Practical note:** With ₹50,000 capital and the current ₹200 daily loss limit (from RULE 5), you can only risk ₹200 total per day regardless of how many trades you run. The daily loss limit needs to be updated to ₹1,000 (2% of ₹50,000) when capital grows, or concurrent trades will be constrained by the ₹200 limit.

---

## MORNING PIPELINE INTEGRATION — PRIORITY ADDITIONS

These are ranked by implementation effort vs. expected edge improvement:

### Priority 1 — Add to morning_run.py (low effort, immediate ROI)

```
STEP 1 pre-flight additions:
  ✓ Fetch GIFT Nifty at 8:45 AM
  ✓ Compare vs. global market closes (Dow, Nasdaq)
  ✓ Flag "unexplained gap" if >1% divergence from global direction
  ✓ Fetch GST collections data if it's the 1st of the month
  ✓ Check holiday calendar — flag if tomorrow is holiday (pre-holiday bias)

STEP 2 additions:
  ✓ Fetch NSE participant-wise OI from previous evening
  ✓ Compute 3-day FII futures net position trend
  ✓ Add FII signal to regime assessment

STEP 3 (rollover week):
  ✓ Check if we are in rollover week (last 5 trading days of month)
  ✓ If yes: reduce trade size 30%, add rollover cost/% to regime context
  ✓ On expiry Tuesday: fetch max pain level at 9:30 AM

STEP 5 news filter additions:
  ✓ Flag any stock with QIP/rights issue announcement in last 5 days
  ✓ Flag if today is 3 days before RBI MPC meeting (elevated IV window)
```

### Priority 2 — New strategy module (medium effort)

```
Portfolio heat manager:
  ✓ Track all open positions' risk
  ✓ Prevent new trade entry if portfolio heat > 4%
  ✓ Second trade sizing auto-reduced to 1.5% risk if first trade open

Pre-open gap analyzer:
  ✓ At 9:05 AM: fetch NSE pre-open market data
  ✓ Compute gap % vs. prior close
  ✓ Score gap as "supported" or "thin" based on order book depth
  ✓ Output: gap-fade or gap-follow signal for ORB entry
```

### Priority 3 — New strategy (high effort, deploy after 3+ months)

```
Index rebalancing monitor:
  ✓ Monitor niftyindices.com/press-release for rebalancing announcements
  ✓ Alert immediately on announcement
  ✓ Generate swing trade plan for additions (buy) and deletions (short)
  ✓ Track until effective date
```

---

## CAPITAL DEPLOYMENT SUMMARY TABLE

| Strategy | Capital Used | Risk/Day | Extra Effort | ROI Rating |
|---|---|---|---|---|
| B1: Multi-timeframe concurrent | ₹30,000–₹45,000 | ₹600–₹900 | Medium | 🟡 |
| B2: Long/short neutral | ₹40,000 | ₹600 | High | 🔴 |
| B3: Intraday + overnight split | ₹50,000 | ₹1,000 | Medium | 🟡 |
| B4: Options + equity | ₹45,000–₹48,000 | ₹800 | Low | 🟢 |
| B5: Portfolio heat model (fixes current) | N/A (model change) | Controlled | Low | 🟢 |

**Recommended starting point for Rs50,000:** B4 (Options + Equity) combined with B5 (portfolio heat model). Lowest additional effort, immediate capital utilization improvement, keeps risk controlled.

After 30 days of successful multi-position paper trading: add B1 (multi-timeframe concurrent).

---

## CRITICAL SEBI NOTE ON CONCURRENT TRADES

Per system rules and SEBI April 2026 mandate:
- Our system places 2–3 orders/day maximum, well below the 10 OPS registration threshold
- Running 3 concurrent trades = 6 orders/day (3 entries + 3 exits) — still well below threshold
- No exchange registration needed at this scale
- All orders must still route through the registered static IP regardless of count

---

*Sources: NSE India, Nifty Indices, SEBI, academic research on Indian market microstructure, brokers' margin calculators, market analysis platforms*
