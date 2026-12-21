"""
ATR-based position sizer. Enforces all risk rules from config.
Supports four hold types: INTRADAY / SWING / POSITIONAL / OPTIONS
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from dataclasses import dataclass
from typing import Optional
from config import (
    TOTAL_CAPITAL, RISK_PCT, MAX_POSITION_PCT,
    ATR_STOP_MULTIPLIER, MIN_RR, FEE_INTRADAY,
    OPTIONS_MAX_RISK_PCT, OPTIONS_WING_WIDTH_PCT,
)


# ── Hold-type config table ────────────────────────────────────────────────────
# stop_mult: stop distance = ATR × this (or range × this for INTRADAY)
# rr:        reward:risk ratio for target
# size_factor: scale position size relative to normal (1.0 = full)
# use_range:  True = use intraday_range instead of ATR for stop
HOLD_TYPE_CONFIG = {
    "INTRADAY":   {"stop_mult": 0.5,  "rr": 1.5, "size_factor": 1.0,  "use_range": True},
    "SWING":      {"stop_mult": 1.5,  "rr": 2.0, "size_factor": 0.75, "use_range": False},
    "POSITIONAL": {"stop_mult": 2.5,  "rr": 3.0, "size_factor": 0.5,  "use_range": False},
    "OPTIONS":    {"stop_mult": None, "rr": None, "size_factor": None, "use_range": False},
}


@dataclass
class SizingResult:
    symbol: str
    shares: int
    entry_price: float
    stop_loss: float
    target: float
    position_value: float
    capital_at_risk: float
    risk_pct: float
    estimated_fees: float
    net_target: float          # target P&L after fees
    viable: bool               # False = skip this trade
    reason: str                # why not viable (empty if viable)
    hold_type: str = "INTRADAY"


@dataclass
class OptionsSizingResult:
    symbol: str                # "NIFTY" / "BANKNIFTY"
    strategy: str              # "SHORT_STRADDLE" / "IRON_CONDOR" / "LONG_STRADDLE"
    lots: int
    max_loss: float            # maximum possible loss (defined risk)
    max_profit: float          # maximum possible profit (credit received)
    capital_required: float    # margin required (estimated)
    viable: bool
    reason: str
    hold_type: str = "OPTIONS"


def calculate_position_size(
    symbol: str,
    entry_price: float,
    atr: float,
    capital: float = TOTAL_CAPITAL,
    risk_pct: float = RISK_PCT,
    intraday_range: float = 0.0,
    direction: str = "LONG",
    hold_type: str = "INTRADAY",
) -> SizingResult:
    """
    Calculate position size for a stock trade.

    hold_type controls stop distance, R:R, and position scale:
      INTRADAY   — range × 0.5 stop, 1.5 R:R, full size, exit same day
      SWING      — ATR × 1.5 stop, 2.0 R:R, 0.75× size, 3-10 day hold
      POSITIONAL — ATR × 2.5 stop, 3.0 R:R, 0.5× size, weeks-months hold
      OPTIONS    — use calculate_options_size() instead

    Rules applied (in order):
    1. 2% capital risk maximum (scaled by size_factor for swing/positional)
    2. 20% position concentration maximum
    3. Must be able to afford at least 2 shares
    4. Expected net profit must exceed 3× total fees
    """
    hold_type = hold_type.upper()
    if hold_type == "OPTIONS":
        return SizingResult(
            symbol=symbol, shares=0, entry_price=entry_price,
            stop_loss=0, target=0, position_value=0,
            capital_at_risk=0, risk_pct=0, estimated_fees=0,
            net_target=0, viable=False,
            reason="Use calculate_options_size() for OPTIONS bucket",
            hold_type="OPTIONS",
        )

    cfg = HOLD_TYPE_CONFIG.get(hold_type, HOLD_TYPE_CONFIG["INTRADAY"])
    direction = direction.upper()

    if cfg["use_range"] and intraday_range > 0:
        stop_distance = intraday_range * cfg["stop_mult"]
    else:
        stop_distance = atr * cfg["stop_mult"]

    rr = cfg["rr"]
    size_factor = cfg["size_factor"]

    if direction == "SHORT":
        stop_loss = round(entry_price + stop_distance, 2)
        target    = round(entry_price - stop_distance * rr, 2)
        risk_per_share = stop_loss - entry_price
    else:
        stop_loss = round(entry_price - stop_distance, 2)
        target    = round(entry_price + stop_distance * rr, 2)
        risk_per_share = entry_price - stop_loss

    if risk_per_share <= 0:
        return SizingResult(
            symbol=symbol, shares=0, entry_price=entry_price,
            stop_loss=stop_loss, target=target, position_value=0,
            capital_at_risk=0, risk_pct=0, estimated_fees=0,
            net_target=0, viable=False,
            reason="Invalid stop distance — check ATR/range",
            hold_type=hold_type,
        )

    # Rule 1: 2% risk cap (scaled by size_factor — swing/positional use smaller size)
    effective_risk_pct = risk_pct * size_factor
    max_risk_rupees    = capital * effective_risk_pct
    shares_by_risk     = int(max_risk_rupees / risk_per_share)

    # Rule 2: 20% concentration cap
    max_position_value = capital * MAX_POSITION_PCT * size_factor
    shares_by_value    = int(max_position_value / entry_price)

    shares = min(shares_by_risk, shares_by_value)

    # Rule 3: At least 2 shares — 1-share positions are unviable (₹40 brokerage alone)
    if shares < 2:
        return SizingResult(
            symbol=symbol, shares=0, entry_price=entry_price,
            stop_loss=stop_loss, target=target, position_value=0,
            capital_at_risk=0, risk_pct=0, estimated_fees=0,
            net_target=0, viable=False,
            reason=f"qty={shares} < 2 min at Rs{entry_price:.0f} ({hold_type} size_factor={size_factor})",
            hold_type=hold_type,
        )

    position_value  = shares * entry_price
    capital_at_risk = shares * risk_per_share
    actual_risk_pct = capital_at_risk / capital

    # Rule 4: Fees check
    fees = _estimate_round_trip_fees(entry_price, target, shares)
    gross_target_pnl = shares * abs(target - entry_price)
    net_target       = gross_target_pnl - fees

    if gross_target_pnl < fees * 3:
        return SizingResult(
            symbol=symbol, shares=shares, entry_price=entry_price,
            stop_loss=stop_loss, target=target,
            position_value=position_value,
            capital_at_risk=capital_at_risk, risk_pct=actual_risk_pct,
            estimated_fees=fees, net_target=net_target,
            viable=False,
            reason=f"Expected profit Rs{gross_target_pnl:.0f} < 3x fees Rs{fees*3:.0f}",
            hold_type=hold_type,
        )

    return SizingResult(
        symbol=symbol, shares=shares, entry_price=entry_price,
        stop_loss=stop_loss, target=target,
        position_value=position_value,
        capital_at_risk=capital_at_risk, risk_pct=actual_risk_pct,
        estimated_fees=fees, net_target=net_target,
        viable=True, reason="",
        hold_type=hold_type,
    )


def calculate_options_size(
    symbol: str,                    # "NIFTY" / "BANKNIFTY"
    strategy: str,                  # "SHORT_STRADDLE" / "IRON_CONDOR" / "LONG_STRADDLE"
    spot_price: float,
    atm_premium: float,             # total premium (call + put) at ATM
    wing_premium: float = 0.0,      # cost of wings (for iron condor hedge)
    capital: float = TOTAL_CAPITAL,
) -> OptionsSizingResult:
    """
    Size an options trade. Defined risk only.

    SHORT_STRADDLE:  sell ATM call + put. Max profit = premium. Max loss = undefined
                     → we treat max_loss as premium × 2 (practical exit at 2× credit)
    IRON_CONDOR:     short straddle hedged with OTM wings. Max loss = wing_width - net_credit.
                     Max profit = net credit received.
    LONG_STRADDLE:   buy ATM call + put. Max loss = debit paid. Max profit = unlimited (capped at 5× debit).
    """
    from config import LOT_SIZES

    lot_size = LOT_SIZES.get(symbol, 50)
    max_risk_rupees = capital * OPTIONS_MAX_RISK_PCT

    if strategy == "SHORT_STRADDLE":
        # Max loss capped at 2× credit for position management
        credit_per_lot = atm_premium * lot_size
        max_loss_per_lot = credit_per_lot * 2
        lots = max(1, int(max_risk_rupees / max_loss_per_lot))
        max_profit = credit_per_lot * lots
        max_loss   = max_loss_per_lot * lots
        capital_req = max_loss  # margin approx

    elif strategy == "IRON_CONDOR":
        # Net credit = atm_premium - wing_premium (both legs)
        net_credit_per_lot = (atm_premium - wing_premium) * lot_size
        wing_width_rupees  = spot_price * OPTIONS_WING_WIDTH_PCT * lot_size
        max_loss_per_lot   = wing_width_rupees - net_credit_per_lot
        if max_loss_per_lot <= 0:
            return OptionsSizingResult(
                symbol=symbol, strategy=strategy, lots=0,
                max_loss=0, max_profit=0, capital_required=0,
                viable=False, reason="Wing premium >= ATM premium — no edge",
            )
        lots = max(1, int(max_risk_rupees / max_loss_per_lot))
        max_profit = net_credit_per_lot * lots
        max_loss   = max_loss_per_lot * lots
        capital_req = max_loss

    elif strategy == "LONG_STRADDLE":
        # Pay debit. Max loss = debit. Use for event plays.
        debit_per_lot = atm_premium * lot_size
        lots = max(1, int(max_risk_rupees / debit_per_lot))
        max_loss   = debit_per_lot * lots
        max_profit = max_loss * 5   # practical exit target
        capital_req = max_loss

    else:
        return OptionsSizingResult(
            symbol=symbol, strategy=strategy, lots=0,
            max_loss=0, max_profit=0, capital_required=0,
            viable=False, reason=f"Unknown strategy: {strategy}",
        )

    if capital_req > capital * 0.25:
        lots = max(1, int(lots * 0.5))
        max_loss   = int(max_loss * 0.5)
        max_profit = int(max_profit * 0.5)
        capital_req = int(capital_req * 0.5)

    return OptionsSizingResult(
        symbol=symbol, strategy=strategy, lots=lots,
        max_loss=round(max_loss, 0),
        max_profit=round(max_profit, 0),
        capital_required=round(capital_req, 0),
        viable=True, reason="",
    )


def _estimate_round_trip_fees(entry: float, exit_price: float, shares: int) -> float:
    """Estimate total round-trip fees for an intraday MIS trade."""
    f = FEE_INTRADAY
    buy_value  = entry * shares
    sell_value = exit_price * shares

    brokerage = f["brokerage_per_order"] * 2
    stt       = sell_value * f["stt_sell"]
    exchange  = (buy_value + sell_value) * f["exchange_txn"]
    sebi      = (buy_value + sell_value) * f["sebi_charges"]
    stamp     = buy_value * f["stamp_duty_buy"]
    gst       = (brokerage + exchange) * f["gst"]
    slippage  = (buy_value + sell_value) * f["slippage"]

    return brokerage + stt + exchange + sebi + stamp + gst + slippage
