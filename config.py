"""
Central configuration. Change values here only — never inline elsewhere.
"""
# ═══════════════════════════════════════════════════════════════════════════
# CONSTANT STATUS MAP — updated 2026-08-25 after the full research audit
#
# LIVE — used by the one deployable edge (E2 momentum, see specs/E2_momentum.md):
#   TOTAL_CAPITAL, RISK_PCT, DAILY_LOSS_LIMIT, MAX_POSITION_PCT, MIN_RR,
#   MIN_PROFIT_VS_FEES, FEE_INTRADAY, FEE_DELIVERY, NIFTY_50, TRADING_UNIVERSE,
#   is_tradeable_equity()
#
# REFERENCE — verified data, keep even though nothing imports it yet:
#   EXPIRY_SCHEDULE / EXPIRY_SCHEDULE_VERIFIED   (verified 2026-08-25 against two sources:
#     NIFTY weekly expiry is TUESDAY; BANKNIFTY/FINNIFTY/MIDCPNIFTY have NO weeklies)
#   UPSTOX_*   (needed only if E2 ever goes live through Upstox)
#   NIFTY_NEXT_50 / MIDCAP_DISCOVERY   (consumed internally to build TRADING_UNIVERSE)
#
# ⚠️ DEPRECATED — belong to strategies DISPROVED on 2026-08-25. Do not build on these.
#   ORB_RANGE_MINUTES ................ ORB: zero gross information (~60,000 trades)
#   VWAP_REVERT_RVOL_MIN, VWAP_REVERT_TARGET_R
#                                      VWAP revert: the "71% win rate" was the winner of a
#                                      900-combination sweep; out-of-sample it scored 33.7%
#   OPTIONS_* (MIN_DTE, MAX_DTE, MIN_CREDIT_RR, EXIT_PROFIT_PCT, VIX_STRADDLE_MAX)
#                                      options selling: never testable, no live chain access
#   SWING_HOLD_DAYS, SWING_SIZE_FACTOR, POSITIONAL_HOLD_WEEKS, POSITIONAL_SIZE_FACTOR
#                                      the swing/positional buckets of the deprecated pipeline
#   BACKTEST_MIN_* / BACKTEST_MAX_DRAWDOWN / BACKTEST_LOOKBACK_DAYS / BACKTEST_SKIP_BLOCKS_LIVE
#                                      gates for the old intraday vectorbt flow; the live gates
#                                      are now backtest/robustness_v2.py
#   MORNING_RUN_START, SQUAREOFF_WARN, DATA_STALENESS_MINUTES, VIX_LOW_THRESHOLD,
#   VIX_ELEVATED_WARNING, DISCOVERY_MIN_PRICE, DISCOVERY_MAX_PRICE, ALLOW_AI_SOFT_OVERRIDES
#                                      morning_run.py plumbing — DEPRECATED FOR TRADING
#
# Nothing here is deleted: morning_run.py still imports much of it and its data plumbing is
# sound and reusable. The map exists so nobody mistakes a dead constant for a live one.
# ═══════════════════════════════════════════════════════════════════════════

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")  # loads .env into os.environ

# ── Paths ──────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
JOURNAL_FILE = BASE_DIR / "journal.md"
STATUS_FILE  = BASE_DIR / "STATUS.md"
PORTFOLIO_FILE = BASE_DIR / "execution" / "paper_portfolio.json"
FACTORS_DIR  = BASE_DIR / "alpha" / "factors"
RESULTS_DIR  = BASE_DIR / "backtest" / "results"
RESEARCH_DIR = BASE_DIR / "research"
OPPORTUNITY_DB = RESEARCH_DIR / "opportunities.duckdb"
OPPORTUNITY_JSONL = RESEARCH_DIR / "opportunities.jsonl"
UPSTOX_TOKEN_FILE = BASE_DIR / ".upstox_token"

# ── Capital & Risk ─────────────────────────────────────────────────────────
TOTAL_CAPITAL       = 50_000       # ₹50,000 paper trading capital
RISK_PCT            = 0.02         # 2% max risk per trade
DAILY_LOSS_LIMIT    = int(TOTAL_CAPITAL * 0.02)   # Rule 5: 2% of capital. DERIVED — do not hardcode.
                                   # Was hardcoded 200 (2% of the OLD ₹10k book). At ₹50k that made a
                                   # single full-risk ₹250 swing loss trip the daily halt instantly.
MAX_POSITION_PCT    = 0.20         # 20% max single position
ATR_STOP_MULTIPLIER = 1.5          # stop = entry - (ATR × this)
MIN_RR              = 1.5          # minimum reward:risk ratio
MIN_PROFIT_VS_FEES  = 3.0          # expected profit must exceed 3× fees
GOLD_MIN_PROFIT_VS_FEES = 4.0      # future-live quality gate; paper can still scout at 3x
SCOUT_SIZE_MULTIPLIER   = 0.25     # AI Scout trades are paper data-gathering size
MAX_SCOUT_TRADES_PER_DAY = 1       # minimize no-trade days without turning paper into noise

# ── Trading Mode ───────────────────────────────────────────────────────────
PAPER_TRADE = True   # Strict paper week. Set False only after paper review + Triamb confirms.

# ── AI / Tool Safety Policy ───────────────────────────────────────────────
# Claude/Codex may use judgment to choose trades, but broken tools or missing
# validation must not silently become live orders.
ALLOW_AI_SOFT_OVERRIDES = True       # AI may override soft filters in PAPER mode only
LIVE_REQUIRES_STRICT_TOOLS = True    # live orders require all critical tools to pass
UNKNOWN_NEWS_BLOCKS_LIVE = True      # no news/earnings data => paper-only / no live
TV_ERROR_BLOCKS_LIVE = True          # TradingView fetch errors cannot pass live
LLM_ERROR_BLOCKS_LIVE = True         # analyst failure cannot become a live BUY
BACKTEST_SKIP_BLOCKS_LIVE = True     # skipped/insufficient backtest cannot pass live

# ── Market Regime Thresholds ───────────────────────────────────────────────
VIX_NO_TRADE_THRESHOLD = 20        # VIX ≥ this → no new trades
VIX_LOW_THRESHOLD      = 15        # VIX < this → options selling OK
VIX_ELEVATED_WARNING   = 16        # VIX 16-20 → reduce size 50%

# ── Backtest Minimum Quality Gates ────────────────────────────────────────
BACKTEST_MIN_WIN_RATE    = 0.50
BACKTEST_MIN_PROFIT_FACTOR = 1.2
BACKTEST_MIN_SHARPE      = 0.8
BACKTEST_MAX_DRAWDOWN    = 0.15
BACKTEST_MIN_TRADES      = 50
BACKTEST_LOOKBACK_DAYS   = 90

# ── Trading Agents ─────────────────────────────────────────────────────────
MAX_DEBATE_ROUNDS  = 2
DECISION_MEMORY_FILE = BASE_DIR / "agents" / "decision_memory.json"

# ── Data Freshness ─────────────────────────────────────────────────────────
DATA_STALENESS_MINUTES = 15        # re-fetch if data older than this
ORB_RANGE_MINUTES      = 30        # current high-win VWAP paper setup uses 09:15-09:45
VWAP_REVERT_RVOL_MIN   = 1.5
VWAP_REVERT_TARGET_R   = 0.5

# ── Timing (IST) ──────────────────────────────────────────────────────────
MARKET_OPEN_TIME   = "09:15"
SQUAREOFF_TIME     = "15:15"
SQUAREOFF_WARN     = "15:10"
MORNING_RUN_START  = "08:30"

# ── Lot Sizes (SEBI Dec 2025 revision) ────────────────────────────────────
LOT_SIZES = {"NIFTY": 65, "BANKNIFTY": 30, "FINNIFTY": 60}

# ── Swing / Positional Hold Config ────────────────────────────────────────
SWING_HOLD_DAYS       = 5      # target exit after N trading days
POSITIONAL_HOLD_WEEKS = 8      # target exit after N weeks (review weekly)
SWING_SIZE_FACTOR     = 0.75   # use 75% of normal intraday size (overnight risk)
POSITIONAL_SIZE_FACTOR = 0.50  # use 50% of normal size (scale in over 3 days)

# ── Options Bucket Config ──────────────────────────────────────────────────
# Only active when: VIX < 17 AND Kronos = LOW or NORMAL
OPTIONS_MAX_RISK_PCT    = 0.01   # 1% of capital max loss per options trade
OPTIONS_WING_WIDTH_PCT  = 0.02   # OTM wing is 2% away from spot (iron condor)
OPTIONS_MIN_CREDIT_RR   = 2.0    # credit must be >= 2× wing cost (condor only)
OPTIONS_EXIT_PROFIT_PCT = 0.50   # exit theta trades at 50% of max profit
OPTIONS_VIX_STRADDLE_MAX = 15.0  # pure short straddle only below this VIX
OPTIONS_VIX_CONDOR_MAX   = 17.0  # iron condor OK up to this VIX
# Expiry preference: same-week (closest expiry with >= 1 day remaining)
OPTIONS_MIN_DTE         = 1      # days to expiry minimum
OPTIONS_MAX_DTE         = 5      # days to expiry maximum (weekly options only)

# ── Fee Model — INTRADAY MIS (our default) ─────────────────────────────────
FEE_INTRADAY = {
    "brokerage_per_order": 20,       # ₹20 flat
    "stt_buy":    0.0,               # no STT on intraday buy
    "stt_sell":   0.00025,           # 0.025% on sell side only
    "exchange_txn": 0.0000297,       # NSE transaction charge
    "sebi_charges": 0.000001,
    "gst":        0.18,              # on brokerage + exchange
    "stamp_duty_buy": 0.00003,       # 0.003% on buy
    "slippage":   0.0005,            # 0.05% per side assumed
}

# ── Fee Model — DELIVERY CNC (overnight holds: SWING / POSITIONAL) ─────────
# Swings pay STT on BOTH sides (0.1% each) vs intraday's 0.025% sell-only, plus 5x stamp duty.
# Using FEE_INTRADAY for a swing understates cost by 19-67% depending on position size.
FEE_DELIVERY = {
    "brokerage_per_order": 20,
    "stt_buy":    0.001,             # 0.1% on buy
    "stt_sell":   0.001,             # 0.1% on sell
    "exchange_txn": 0.0000297,
    "sebi_charges": 0.000001,
    "gst":        0.18,
    "stamp_duty_buy": 0.00015,       # 0.015% on buy
    "slippage":   0.0005,
}

# ── Nifty 50 Universe ──────────────────────────────────────────────────────
NIFTY_50 = [
    "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK",
    "HINDUNILVR", "ITC", "SBIN", "BAJFINANCE", "BHARTIARTL",
    "KOTAKBANK", "LT", "ASIANPAINT", "AXISBANK", "MARUTI",
    "SUNPHARMA", "TITAN", "ULTRACEMCO", "NESTLEIND", "WIPRO",
    "POWERGRID", "NTPC", "TECHM", "HCLTECH", "TATASTEEL",
    "JSWSTEEL", "INDUSINDBK", "BAJAJFINSV", "DRREDDY", "CIPLA",
    "DIVISLAB", "APOLLOHOSP", "EICHERMOT", "HEROMOTOCO", "BAJAJ-AUTO",
    "TATACONSUM", "BRITANNIA", "GRASIM", "ADANIENT", "ADANIPORTS",
    "COALINDIA", "ONGC", "BPCL", "IOC", "HINDALCO",
    "TMPV", "M&M", "SHREECEM", "SBILIFE", "HDFCLIFE",
]

# ── Nifty Next 50 additions — sectors not covered in Nifty 50 ───────────────
# Aviation: extreme oil sensitivity (best short when crude spikes)
# Defence: geopolitical beneficiary (wars, border tensions → HAL/BEL spike)
# Renewables: policy/energy transition plays
# Chemicals: China+1 beneficiaries, oil-input plays
# Retail/Consumer: defensive in downturns, DMART especially
# Real Estate: rate-sensitive (RBI cuts → immediate boost)
NIFTY_NEXT_50 = [
    # Aviation (highest oil sensitivity on NSE)
    "INDIGO",
    # Defence (geopolitical event plays — HAL/BEL move 5-10% on defence news)
    "HAL", "BEL", "BDL",
    # Renewables / Power
    "TATAPOWER", "ADANIGREEN", "CESC",
    # Specialty Chemicals (China+1 plays, oil inputs)
    "PIDILITIND", "DEEPAKNTR", "SRF", "AARTIIND",
    # Retail / Consumer Discretionary
    "DMART", "TRENT", "ETERNAL", "NYKAA",
    # Real Estate (RBI rate plays)
    "LODHA", "DLF", "OBEROIRLTY",
    # FMCG / Consumer additions
    "GODREJCP", "MARICO", "COLPAL", "DABUR",
    # Financial Services additions
    "MUTHOOTFIN", "CHOLAFIN", "IRFC",
    # Industrials
    "SIEMENS", "ABB", "HAVELLS",
    # Pharma additions
    "TORNTPHARM", "AUROPHARMA",
    # Telecom/Tech
    "HFCL", "IRCTC",
    # Tata Motors commercial vehicle split listing
    "TMCV",
]

# ── Mid-cap Discovery Universe ─────────────────────────────────────────────
# Stocks with genuine institutional interest, liquidity > 500K shares/day,
# price Rs50-15000. Separate from Nifty names — these are where hidden moves happen.
MIDCAP_DISCOVERY = [
    # IT mid-cap (follow TCS/INFY sympathy, earnings momentum)
    "PERSISTENT", "COFORGE", "LTTS", "MPHASIS", "KPITTECH",
    # Pharma mid-cap (USFDA catalysts, earnings surprises)
    "NATCOPHARM", "LAURUSLABS", "GRANULES", "ALKEM", "GLAND",
    # Chemicals (China+1, specialty)
    "ATUL", "VINATIORGA", "CLEAN", "NOCIL", "DEEPAKFERT",
    # NBFC / Financials
    "MFSL", "CHOLAFIN", "MANAPPURAM", "IIFL",
    # Defence / PSU
    "COCHINSHIP", "MIDHANI", "DATAPATTNS", "PARAS",
    # Auto ancillary
    "MOTHERSON", "BOSCHLTD", "SUNDRMFAST", "SWARAJENG",
    # Consumer / Retail
    "PAGEIND", "VOLTAS", "WHIRLPOOL", "VGUARD",
    # Metals / Mining
    "NMDC", "NATIONALUM", "VEDL", "HINDCOPPER",
    # Real estate / infra mid
    "SOBHA", "PRESTIGE", "BRIGADE", "KNRCON",
    # Small finance banks / niche
    "AUBANK", "EQUITASBNK", "UJJIVANSFB",
    # Textiles / niche manufacturing
    "PAGEIND", "RAYMOND", "WELSPUNLIV",
]

# Full trading universe — Nifty 50 + event-driven Next 50 + mid-cap discovery
TRADING_UNIVERSE = list(dict.fromkeys(NIFTY_50 + NIFTY_NEXT_50 + MIDCAP_DISCOVERY))

# Intraday universe — only liquid large/mid caps (Nifty 200 equivalent)
# Tight spreads, clean ORB, fast fills needed for same-day trades
INTRADAY_UNIVERSE = list(dict.fromkeys(NIFTY_50 + NIFTY_NEXT_50))


# ── Instrument-type guard ──────────────────────────────────────────────────
# 2026-08-25: BANKNIFTY1 and PSUBANK (both ETFs/index products) reached the equity SWING
# bucket as "SHORT" recommendations. ETFs cannot be shorted intraday like equities, carry
# different fees, and have no company fundamentals for the agents to reason about.
# Any symbol that is not a plain equity must never enter an equity bucket.

_ETF_SUFFIXES = ("BEES", "ETF", "IETF", "GSEC", "SDL", "GILT")
_NON_EQUITY_EXACT = {
    "NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX", "BANKEX",
    "PSUBANK", "CPSEETF", "BHARAT22", "MON100", "MOM100", "MOM50",
    "LIQUIDCASE", "LIQUIDBEES", "GOLDBEES", "SILVERBEES",
}


# ── Expiry schedule — SINGLE SOURCE OF TRUTH ───────────────────────────────
# VERIFIED 2026-08-25 against two independent sources (NSE circular coverage + ICICI Direct).
# CLAUDE.md previously stated BankNifty expiry three different ways and all three were WRONG.
#
# What actually changed:
#   - SEBI's Oct-2024 circular limits WEEKLY expiries to ONE benchmark index per exchange.
#     NSE retained NIFTY 50; BANKNIFTY / FINNIFTY / MIDCPNIFTY weeklies were DISCONTINUED.
#   - NIFTY 50 weekly expiry moved THURSDAY -> TUESDAY, effective 2 September 2025.
#   - Monthly expiries are the LAST TUESDAY of the month.
#   - If an expiry day is a trading holiday, expiry moves to the PREVIOUS trading day.
#
# weekday: 0=Mon 1=Tue 2=Wed 3=Thu 4=Fri
EXPIRY_SCHEDULE = {
    "NIFTY":      {"weekly": True,  "weekday": 1, "monthly_last_weekday": 1},  # Tue
    "BANKNIFTY":  {"weekly": False, "weekday": None, "monthly_last_weekday": 1},
    "FINNIFTY":   {"weekly": False, "weekday": None, "monthly_last_weekday": 1},
    "MIDCPNIFTY": {"weekly": False, "weekday": None, "monthly_last_weekday": 1},
}
EXPIRY_SCHEDULE_VERIFIED = True      # verified 2026-08-25; re-check if SEBI revises again


def is_expiry_day(symbol: str, d) -> bool:
    """True if date d is a weekly expiry for `symbol`. Does NOT account for holidays."""
    cfg = EXPIRY_SCHEDULE.get(symbol.upper())
    if not cfg or not cfg.get("weekly"):
        return False
    return d.weekday() == cfg["weekday"]



def is_tradeable_equity(symbol: str) -> bool:
    """False for ETFs, index products, and index-derivative tickers (e.g. BANKNIFTY1)."""
    if not symbol:
        return False
    s = symbol.upper().strip()
    if s in _NON_EQUITY_EXACT:
        return False
    if any(s.endswith(sfx) for sfx in _ETF_SUFFIXES):
        return False
    # Index tickers with a numeric series suffix: BANKNIFTY1, NIFTY24, FINNIFTY2 ...
    base = s.rstrip("0123456789")
    if base != s and base in _NON_EQUITY_EXACT:
        return False
    return True


# Minimum liquidity for discovery stocks (not applied to Nifty 50/Next 50)
DISCOVERY_MIN_AVG_VOLUME  = 500_000   # 500K shares/day minimum
DISCOVERY_MIN_PRICE       = 50.0
DISCOVERY_MAX_PRICE       = 15_000.0

# ── API Keys (from environment — never hardcode) ───────────────────────────
OPENROUTER_API_KEY  = os.getenv("OPENROUTER_API_KEY") or os.getenv("ANTHROPIC_API_KEY", "")
OPENROUTER_BASE_URL = os.getenv("ANTHROPIC_BASE_URL", "https://openrouter.ai/api/v1")
UPSTOX_API_KEY      = os.getenv("UPSTOX_API_KEY", "")
UPSTOX_API_SECRET   = os.getenv("UPSTOX_API_SECRET", "")
UPSTOX_REDIRECT_URI = "http://localhost:8000/callback"
UPSTOX_BASE_URL     = "https://api.upstox.com/v2"

# ── LLM Model IDs ──────────────────────────────────────────────────────────
# DeepSeek = built by High-Flyer Capital (Chinese quant fund).
# It has quantitative finance reasoning baked in — primary for all trading logic.
LLM_HEAVY   = os.getenv("OPENROUTER_HEAVY_MODEL", "deepseek/deepseek-v4-pro")
LLM_DAILY   = os.getenv("OPENROUTER_DAILY_MODEL", "deepseek/deepseek-v4-flash")
LLM_QUICK   = os.getenv("OPENROUTER_QUICK_MODEL", "deepseek/deepseek-v4-flash")

# ── LLM routing ────────────────────────────────────────────────────────────
# "openrouter"   → paid API call (DeepSeek/Gemini). ~Rs17/day = 8.7% annual drag on a Rs50k book.
# "claude_local" → NO API call. The pipeline writes its synthesis prompt to
#                  CLAUDE_SYNTHESIS_REQUEST and reads Claude's answer from
#                  CLAUDE_SYNTHESIS_RESPONSE (written in-session by Claude Code).
#                  Cost Rs0, and removes the JSON-truncation failure mode entirely.
#                  If no fresh response file exists, the deterministic fallback runs —
#                  never a second API call (see feedback_no_extra_api_calls).
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "claude_local")
CLAUDE_SYNTHESIS_REQUEST  = BASE_DIR / "agents" / "claude_synthesis_request.md"
CLAUDE_SYNTHESIS_RESPONSE = BASE_DIR / "agents" / "claude_synthesis_response.json"


# Hard cap on any single OpenRouter call. If DeepSeek/OpenRouter hangs or is
# slow, fail fast into the deterministic fallback rather than blocking the
# whole morning run (was observed hanging 13+ min with no timeout).
LLM_TIMEOUT_SECONDS = int(os.getenv("LLM_TIMEOUT_SECONDS", "60"))
# Claude (this session) handles orchestration, code, and meta-decisions.
