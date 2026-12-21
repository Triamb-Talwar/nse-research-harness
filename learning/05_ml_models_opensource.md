# ML Models & Open Source Tools for NSE Trading
# Effort/ROI ranked | May 2026 | Agent research

---

## TL;DR for Claude Morning Pipeline

**Use immediately (no training):**
- `ProsusAI/finbert` — news sentiment, plug and play
- `hmmlearn` HMM(3-state) — regime detection, secondary to VIX/Kronos
- `nselib` FII flows + delivery% — free alpha features

**Build in week 3-4:**
- LightGBM direction model on Nifty 50 daily data (2022-2026), walk-forward CV
- 5-signal ensemble meta-learner (LightGBM + FinBERT + HMM + Kronos + PCR)

**Skip entirely:**
- FinRL / full DRL agents (unstable, dangerous for Rs50k)
- Lag-Llama (outclassed by Chronos-2)
- Raw price prediction from any TSFM (barely above coin flip)

---

## 1. Time Series Foundation Models

### 🟡 TimesFM 2.5 (Google) — MEDIUM EFFORT / HIGH ROI (for volatility, not direction)

200M-parameter decoder-only transformer. Pre-trained on 100B time points. #1 on GIFT-Eval zero-shot benchmark.

**Brutal honest truth:** Zero-shot directional accuracy is ~49% — worse than a coin flip on stocks.
But fine-tuned on NSE volatility data it **consistently outperforms GARCH/EGARCH** (May 2025 arXiv).
Use for: volatility magnitude forecasting as complement to Kronos. Not for direction.

```bash
pip install timesfm
```
```python
import timesfm
tfm = timesfm.TimesFm(
    hparams=timesfm.TimesFmHparams(backend="cpu", per_core_batch_size=32, horizon_len=5)
)
tfm.load_from_checkpoint(repo_id="google/timesfm-2.0-500m-pytorch")
```

### 🟡 Moirai 2.0 (Salesforce) — MEDIUM EFFORT / HIGH ROI

Key edge: **multivariate** — forecasts Nifty + VIX + FII flows + stock simultaneously.
96% smaller than Moirai 1.0, 44% faster. Zero-shot directional ~50-51%.
Real value: correlated volatility forecasts across multiple assets.

```bash
pip install uni2ts
```

### 🟡 Chronos-2 (Amazon) — MEDIUM EFFORT / HIGH ROI

120M params, encoder-only, best zero-shot directional accuracy of all TSFMs (~51%).
Multivariate + covariate-informed. Lightweight, runs on CPU alongside Kronos.

```bash
pip install chronos-forecasting
```
HuggingFace: `amazon/chronos-2`

### TSFM Honest Verdict Table

| Model | Best NSE Use | Direction Acc (zero-shot) | Fine-tune needed? |
|-------|-------------|--------------------------|-------------------|
| Kronos (existing) | Vol regime classification | Good | No |
| TimesFM 2.5 | Vol magnitude (fine-tuned) | ~49% raw | Yes |
| Moirai 2.0 | Multi-asset vol + correlation | ~50-51% | Optional |
| Chronos-2 | Probabilistic vol distribution | ~51% | Optional |
| Lag-Llama | Nothing better than above | <50% | Yes |

**Bottom line:** Don't use TSFMs for direction. Use Chronos-2 or Moirai-2 as a second
volatility signal alongside Kronos. Fine-tune TimesFM on NSE OHLCV later.

---

## 2. Sentiment Models

### 🟢 ProsusAI/finbert — LOW EFFORT / HIGH ROI

The production standard. Trained on financial news, earnings calls, analyst reports.
Produces positive/neutral/negative with calibrated probabilities. No fine-tuning needed.
Works directly on NSE English-language news and announcements.

```python
from transformers import pipeline
sentiment = pipeline("text-classification", model="ProsusAI/finbert")
result = sentiment("HFCL reports strong Q4 results, beats estimates")
# [{'label': 'positive', 'score': 0.94}]
```

### 🟢 kdave/FineTuned_Finbert — LOW EFFORT / HIGH ROI

Fine-tuned specifically on **Indian financial news headlines**. GPT-annotated labels.
Smaller dataset (~4,900 samples) but NSE vocabulary is better. Worth A/B testing
against ProsusAI/finbert on your actual morning news feed.

**FinBERT + LSTM ensemble** on Indian stocks showed 87% validation accuracy in academic
studies. Treat with skepticism (in-sample, small dataset) but directionally encouraging.

---

## 3. XGBoost / LightGBM — The Highest-ROI ML Approach Right Now

### 🟢 LightGBM Direction Model — LOW EFFORT / HIGH ROI

**This is the single highest-ROI ML approach for your system.**

2025 paper on NIFTY 50, Nifty Midcap 100, BANKNIFTY (2013-2025, 2973 trading days):
hyperparameter-tuned LightGBM with diverse technical indicators = strong predictive
performance. LightGBM and CatBoost beat all zero-shot TSFMs for directional prediction.

**Features that actually work on NSE:**

```python
# Tier 1 — High signal, validated across studies
features_high = [
    'rsi_14',           # RSI(14)
    'macd_histogram',   # MACD histogram (not just line)
    'atr_14',           # ATR(14) — volatility proxy
    'ema_9_21_cross',   # 9/21 EMA crossover flag
    'volume_ratio',     # today_vol / 20day_avg_vol (RVOL)
    'overnight_gap',    # (open - prev_close) / prev_close
    'day_of_week',      # Mon/Fri effects are real on NSE
]

# Tier 2 — Add when F&O data available
features_medium = [
    'put_call_ratio',   # from nselib option chain
    'iv_atm',           # ATM implied vol
    'oi_change_pct',    # % change in futures OI
    'fii_net_equity',   # FII net buy/sell (daily, nselib)
    'adx_14',           # trend strength
    'bb_position',      # price position within Bollinger Bands
]

# Tier 3 — NSE-specific alpha
features_nse = [
    'delivery_pct',     # from NSE bhav copy (nselib) — conviction buying proxy
    'nifty_return',     # market return as covariate
    'india_vix',        # VIX as feature not just filter
    'sector_return',    # sector ETF return
]
```

```python
from lightgbm import LGBMClassifier
from sklearn.model_selection import TimeSeriesSplit

# Walk-forward validation is mandatory — never random splits on time series
tscv = TimeSeriesSplit(n_splits=5, gap=5)  # gap=5 prevents lookahead

model = LGBMClassifier(
    n_estimators=300,
    max_depth=6,
    learning_rate=0.05,
    subsample=0.8,
    colsample_bytree=0.7,
    min_child_samples=20  # prevents overfitting on NSE dataset size
)
```

**AI-Trader project** (`aaryansinha16/AI-trader` on GitHub): most sophisticated NSE ML
system found. XGBoost + tabular Q-learning RL exit agent, 85 features, walk-forward
validation, reported 71% win rate / +Rs53,715 net over 18 days (Mar-Apr 2026 backtest).
Study this carefully before building your own.

---

## 4. Regime Detection with HMM

### 🟢 hmmlearn GaussianHMM — LOW EFFORT / HIGH ROI

```python
from hmmlearn.hmm import GaussianHMM
import numpy as np

returns = np.log(df['close'] / df['close'].shift(1)).dropna()
daily_range = ((df['high'] - df['low']) / df['close']).dropna()
X = np.column_stack([returns, daily_range])

model = GaussianHMM(n_components=3, covariance_type="full", n_iter=1000)
model.fit(X)
regimes = model.predict(X)
# State with lowest mean + highest variance = bear
# State with highest mean + low variance = bull
# Middle = sideways/transitioning
```

**Honest assessment:** VIX already gives 80% of what HMM gives you and VIX is directly
observable. Real HMM value: when VIX is ambiguous (14-18), HMM detects momentum regime
shifts 1-3 days before they're obvious in VIX.

**Integration:** Use as secondary confirmation when VIX is in the 15-18 gray zone.
When VIX=16 and HMM says bear regime → size down. VIX=16 + HMM says bull → normal size.

Open source implementations:
- `Sakeeb91/market-regime-detection` (GitHub)
- `hidden-regime` (PyPI)
- `KabirUberoi/Market-Regime-detection-using-Hidden-Markov-Models`

---

## 5. Ensemble Architecture (The Full Signal Stack)

### 🟡 5-Signal Ensemble — MEDIUM EFFORT / HIGH ROI

```
Signal Layer (independent weak learners):
├── LightGBM direction model (technical features)    → P(up) [0,1]
├── FinBERT news sentiment (5 headlines)             → score [-1, +1]
├── HMM regime state (3-state on Nifty)              → [0=bear, 1=sideways, 2=bull]
├── Kronos vol forecast (existing)                   → [HIGH/NORMAL/LOW] → [2,1,0]
└── Put-Call Ratio (contrarian)                      → normalized [-1, +1]

Meta-learner (stacking):
└── Logistic Regression (keep simple — only 5 features)
    Input: [lgbm_prob, sentiment, hmm_state, kronos_regime, pcr_score]
    Output: final_confidence [0, 1]
    Training: rolling 90-day window, retrain weekly
```

**Why Logistic Regression as meta-learner:** With 5 features, LR is less likely to
overfit than another XGBoost. Each weak learner must have *independent* signal sources
— stacking two momentum models gives nothing.

---

## 6. Reinforcement Learning

### 🔴 FinRL — HIGH EFFORT / UNCERTAIN ROI — SKIP FOR NOW

FinRL (AI4Finance-Foundation): main open-source RL trading framework, 10k+ GitHub stars.
Trains A2C, DDPG, PPO, TD3, SAC agents.

**Brutal 2025 research verdict:**
- "DRL agents tend to optimize returns without controlling risk" — dangerous for Rs50k
- "Applying DRL to real-life financial markets still faces several challenges"
- No NSE-specific integration — need to wire Upstox data manually
- Survivorship bias endemic in FinRL studies

**The ONE RL component that works:** Tabular Q-learning **exit agent** (not full DRL).
Train on HOLD / EXIT / TIGHTEN decisions after accumulating 200+ paper trade journeys.
AI-Trader project reported ~90% exit success rate with this approach.

**Verdict:** Do not deploy FinRL as a trading agent. Revisit tabular Q-learning for
exit timing after 6+ months of paper trade data.

---

## 7. NSE-Specific Alternative Data (All Free)

### 🟢 nselib — LOW EFFORT / HIGH ROI

```python
from nselib import capital_market, derivatives

# FII/DII net buying (daily) — released ~4 PM
fii_data = capital_market.fii_dii_trading_activity()

# Bhav copy with delivery percentage — conviction buying signal
bhav = capital_market.bhav_copy_with_delivery(trade_date='28-05-2026')

# India VIX historical
vix = capital_market.india_vix_data(from_date='01-01-2026', to_date='28-05-2026')

# Live option chain — PCR, OI, IV
chain = derivatives.nse_live_option_chain(symbol='NIFTY', expiry_date='29-05-2026')

# Participant-wise OI (FII vs Client vs Prop desk)
participant_oi = derivatives.nse_participant_wise_open_interest(trade_date='28-05-2026')
```

GIFT Nifty pre-market: `https://www.nseindia.com/api/allIndices` at 8:30 AM — JSON
response includes GIFT Nifty. Best pre-market gap predictor available for free.

---

## 8. Data Reality Check

You are **not data-constrained** for LightGBM, HMM, or FinBERT.

| Model | Minimum | Available from Upstox |
|-------|---------|----------------------|
| LightGBM daily | 500 rows (2 years) | 4+ years ✅ |
| LightGBM 5m intraday | 5,000 rows (6 months) | 4+ years ✅ |
| HMM 3-state | 250 rows (1 year) | 4+ years ✅ |
| FinBERT | No training needed | N/A ✅ |
| TSFM fine-tuning | 100K+ time points | Borderline |
| Tabular Q-learning exit | 200 paper trades | Build forward |

Upstox Historical V3 gives 5-minute candles from January 2022 = ~80,000 candles
for Nifty index alone. ~40,000-50,000 per Nifty 50 stock.

---

## 9. GitHub Repos Worth Studying

| Repo | What it is |
|------|-----------|
| `aaryansinha16/AI-trader` | NSE ML system: XGBoost + RL exit, 85 features, 71% WR |
| `pkjmesra/PKScreener` | NSE/BSE breakout screener, pandas_ta, Telegram alerts |
| `marketcalls/openchart` | NSE + NFO intraday data without OAuth |
| `RuchiTanmay/nselib` | The data foundation — FII, OI, VIX, bhav copy |
| `AI4Finance-Foundation/FinRL` | RL framework (study, don't deploy yet) |

---

## Implementation Priority

**This week (zero risk, immediate value):**
1. Add FinBERT to `agents/news_filter.py` — replace/augment keyword news filter
2. Add HMM regime as secondary VIX confirmation in `morning_run.py`
3. Start logging FII flows + delivery% daily for future LightGBM training

**Week 3-4:**
4. Train LightGBM on 4 years of Nifty 50 daily data with walk-forward CV
5. Build 5-signal ensemble meta-learner

**Month 2+:**
6. Fine-tune Chronos-2 on NSE vol data
7. Tabular Q-learning exit agent (after 200+ paper trades)

---

Sources: TimesFM GitHub, Moirai 2.0 Blog, Chronos-2 HuggingFace, arXiv 2511.18578
(Re-Visiting TSFMs), arXiv 2505.11163 (TimesFM vol forecasting), Tandfonline 2025
(LightGBM NIFTY), AI-Trader GitHub, NSE Nifty500 Multicap Momentum Quality 50 factsheet,
FinRL arXiv 2504.02281, nselib GitHub, marketcalls/openchart GitHub
