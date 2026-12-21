"""
Deterministic trade validator.

ALL arithmetic is done here. Claude only receives the PASS/FAIL verdict
plus the formatted card and judges news sentiment / thesis quality — not numbers.

Usage:
    result = validate_trade("TECHM", "LONG", entry=1568, stop=1470,
                            target=1680, qty=6, hold_type="SWING")
    print(result.card)           # human-readable check sheet
    if not result.passes: skip   # hard block if any rule fails

Morning run calls validate_trade() before passing candidates to the LLM.
The LLM receives result.card (read-only) and answers only two questions:
  1. Is the news/sentiment acceptable?
  2. Is the underlying thesis still valid today?
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import math
from dataclasses import dataclass, field
from typing import Literal
from config import (
    TOTAL_CAPITAL, RISK_PCT, MAX_POSITION_PCT,
    MIN_RR, MIN_PROFIT_VS_FEES, DAILY_LOSS_LIMIT,
    FEE_INTRADAY, FEE_DELIVERY,
)

# Swing/positional risk cap: tighter than intraday during paper period
SWING_MAX_RISK_RS   = 250.0   # Rule D from 2026-06-08 paper session
POSITIONAL_MAX_RISK_RS = 500.0


@dataclass
class RuleCheck:
    name: str
    passed: bool
    detail: str   # one line, shows computed value vs limit


@dataclass
class ValidationResult:
    symbol: str
    side: Literal["LONG", "SHORT"]
    hold_type: str

    # Computed math
    entry: float
    stop: float
    target: float
    qty: int
    risk_per_share: float
    reward_per_share: float
    rr: float
    max_loss_rs: float
    max_loss_pct: float
    target_profit_rs: float
    estimated_fees_rs: float
    net_target_rs: float
    fees_vs_profit_ratio: float   # target_profit / fees (must be >= 3)

    # Rule verdicts
    checks: list[RuleCheck] = field(default_factory=list)
    passes: bool = True
    fail_reasons: list[str] = field(default_factory=list)

    # Formatted output for LLM
    card: str = ""


def validate_trade(
    symbol: str,
    side: str,
    entry: float,
    stop: float,
    target: float,
    qty: int,
    hold_type: str = "SWING",
    capital: float = TOTAL_CAPITAL,
) -> ValidationResult:
    """
    Validate a proposed trade. All values are caller-supplied (no derivation).
    Returns ValidationResult with .passes and .card filled.

    Rules checked:
      R1  R:R >= MIN_RR (1.5) HARD FAIL
          R:R 1.3–1.49         SOFT FLAG (override allowed if fundamentals justify)
          R:R < 1.3            HARD FAIL (no override)
      R2  Max loss <= 2% capital (Rs1,000)
      R2b Max loss <= SWING_MAX_RISK_RS (Rs250) for SWING / Rs500 for POSITIONAL
      R3  Max loss per trade <= DAILY_LOSS_LIMIT (Rs200) — soft warning, not hard fail
      R4  Position value <= 20% capital (Rs10,000)
      R5  Expected profit >= 3x estimated fees
      R6  stop and target on correct side of entry
    """
    side      = side.upper()
    hold_type = hold_type.upper()

    # ── Core math ─────────────────────────────────────────────────────────────
    if side == "LONG":
        risk_per_share   = entry - stop
        reward_per_share = target - entry
    else:
        risk_per_share   = stop - entry
        reward_per_share = entry - target

    rr = reward_per_share / risk_per_share if risk_per_share > 0 else 0.0

    max_loss_rs     = risk_per_share * qty
    target_pnl_rs   = reward_per_share * qty
    position_value  = entry * qty
    max_loss_pct    = max_loss_rs / capital

    fees = _round_trip_fees(entry, target, qty, hold_type)
    net_target_rs   = target_pnl_rs - fees
    fees_ratio      = target_pnl_rs / fees if fees > 0 else 0.0

    # ── Rule checks ───────────────────────────────────────────────────────────
    checks: list[RuleCheck] = []

    # R6 — geometry (must check first; other checks are meaningless if this fails)
    if risk_per_share <= 0:
        checks.append(RuleCheck("R6_geometry", False,
            f"stop Rs{stop} is on wrong side of entry Rs{entry} for {side}"))
    elif reward_per_share <= 0:
        checks.append(RuleCheck("R6_geometry", False,
            f"target Rs{target} is on wrong side of entry Rs{entry} for {side}"))
    else:
        checks.append(RuleCheck("R6_geometry", True,
            f"stop Rs{stop:.2f} and target Rs{target:.2f} correct for {side}"))

    # R1 — R:R
    checks.append(RuleCheck("R1_rr", rr >= MIN_RR,
        f"R:R = {rr:.2f} (min {MIN_RR})"))

    # R2 — 2% capital rule
    checks.append(RuleCheck("R2_risk_pct", max_loss_pct <= RISK_PCT,
        f"max loss Rs{max_loss_rs:.0f} = {max_loss_pct*100:.2f}% (max 2.00%)"))

    # R2b — swing/positional Rs cap (paper trading tighter limit)
    if hold_type == "SWING":
        cap_rs = SWING_MAX_RISK_RS
        checks.append(RuleCheck("R2b_swing_cap", max_loss_rs <= cap_rs,
            f"max loss Rs{max_loss_rs:.0f} (swing paper cap Rs{cap_rs:.0f})"))
    elif hold_type == "POSITIONAL":
        cap_rs = POSITIONAL_MAX_RISK_RS
        checks.append(RuleCheck("R2b_positional_cap", max_loss_rs <= cap_rs,
            f"max loss Rs{max_loss_rs:.0f} (positional paper cap Rs{cap_rs:.0f})"))

    # R3 — daily loss limit (soft warn — single trade can't exceed daily limit)
    passes_r3 = max_loss_rs <= DAILY_LOSS_LIMIT
    checks.append(RuleCheck("R3_daily_limit", passes_r3,
        f"max loss Rs{max_loss_rs:.0f} vs daily limit Rs{DAILY_LOSS_LIMIT} "
        f"({'OK' if passes_r3 else 'WARN — single trade exceeds daily limit'})"))

    # R4 — concentration
    conc_pct = position_value / capital
    checks.append(RuleCheck("R4_concentration", conc_pct <= MAX_POSITION_PCT,
        f"position Rs{position_value:.0f} = {conc_pct*100:.1f}% (max 20%)"))

    # R5 — profit vs fees
    checks.append(RuleCheck("R5_fees", fees_ratio >= MIN_PROFIT_VS_FEES,
        f"target profit Rs{target_pnl_rs:.0f} = {fees_ratio:.1f}x fees Rs{fees:.0f} (min 3x)"))

    # ── Overall pass/fail ─────────────────────────────────────────────────────
    # R3 is a warning only — don't hard-fail on it if everything else passes
    hard_checks = [c for c in checks if c.name != "R3_daily_limit"]
    fails       = [c for c in hard_checks if not c.passed]
    passes      = len(fails) == 0
    fail_reasons = [c.detail for c in fails]

    # ── Formatted card for LLM ────────────────────────────────────────────────
    verdict = "PASS" if passes else "FAIL"
    lines = [
        f"┌─ TRADE VALIDATOR ── {symbol} [{side}] [{hold_type}] ── {verdict} ─",
        f"│  Entry:       Rs{entry:.2f}",
        f"│  Stop:        Rs{stop:.2f}  (risk Rs{risk_per_share:.2f}/share)",
        f"│  Target:      Rs{target:.2f}  (reward Rs{reward_per_share:.2f}/share)",
        f"│  Qty:         {qty} shares  |  Position value: Rs{position_value:.0f}",
        f"│",
        f"│  R:R:         {rr:.2f}",
        f"│  Max loss:    Rs{max_loss_rs:.0f}  ({max_loss_pct*100:.2f}% capital)",
        f"│  Target P&L:  Rs{target_pnl_rs:.0f} gross  /  Rs{net_target_rs:.0f} net fees",
        f"│  Est. fees:   Rs{fees:.0f} round trip  ({fees_ratio:.1f}x profit-to-fees ratio)",
        f"│",
    ]
    for c in checks:
        icon = "✅" if c.passed else "❌"
        lines.append(f"│  {icon}  {c.name:<22} {c.detail}")
    lines.append(f"│")
    if passes:
        lines.append(f"│  RESULT: PASS — math checks clear. LLM: review news/thesis only.")
    else:
        lines.append(f"│  RESULT: FAIL — blocked by: {', '.join(fail_reasons)}")
    lines.append(f"└{'─' * 65}")
    card = "\n".join(lines)

    return ValidationResult(
        symbol=symbol, side=side, hold_type=hold_type,
        entry=entry, stop=stop, target=target, qty=qty,
        risk_per_share=round(risk_per_share, 2),
        reward_per_share=round(reward_per_share, 2),
        rr=round(rr, 2),
        max_loss_rs=round(max_loss_rs, 2),
        max_loss_pct=round(max_loss_pct, 4),
        target_profit_rs=round(target_pnl_rs, 2),
        estimated_fees_rs=round(fees, 2),
        net_target_rs=round(net_target_rs, 2),
        fees_vs_profit_ratio=round(fees_ratio, 2),
        checks=checks, passes=passes, fail_reasons=fail_reasons, card=card,
    )


def _round_trip_fees(entry: float, target: float, qty: int, hold_type: str) -> float:
    """Deterministic fee estimate. Uses intraday model for INTRADAY, delivery model for swing/pos."""
    # Overnight holds settle as CNC delivery: STT on BOTH sides, 5x stamp duty.
    # (Previously this hardcoded FEE_INTRADAY and understated swing cost by 19-67%.)
    f = FEE_INTRADAY if hold_type.upper() == "INTRADAY" else FEE_DELIVERY
    buy_val  = entry * qty
    sell_val = target * qty

    brokerage = f["brokerage_per_order"] * 2
    stt       = sell_val * f["stt_sell"] + buy_val * f.get("stt_buy", 0.0)
    exchange  = (buy_val + sell_val) * f["exchange_txn"]
    sebi      = (buy_val + sell_val) * f["sebi_charges"]
    stamp     = buy_val * f["stamp_duty_buy"]
    gst       = (brokerage + exchange) * f["gst"]
    slippage  = (buy_val + sell_val) * f["slippage"]

    return round(brokerage + stt + exchange + sebi + stamp + gst + slippage, 2)


def auto_size(
    symbol: str,
    side: str,
    entry: float,
    stop: float,
    target: float,
    hold_type: str = "SWING",
    capital: float = TOTAL_CAPITAL,
) -> ValidationResult:
    """
    Find the largest qty that passes ALL rules, then validate.
    Use this when the system knows entry/stop/target but not qty.
    Returns a ValidationResult with the optimal qty, or passes=False if
    no valid qty exists (e.g. R:R is bad regardless of size).
    """
    side      = side.upper()
    hold_type = hold_type.upper()

    if side == "LONG":
        risk_per_share = entry - stop
    else:
        risk_per_share = stop - entry

    if risk_per_share <= 0:
        return validate_trade(symbol, side, entry, stop, target, 1, hold_type, capital)

    # Determine max qty from each cap, take the minimum
    caps = []
    # 2% rule
    caps.append(int((capital * RISK_PCT) / risk_per_share))
    # 20% concentration
    caps.append(int((capital * MAX_POSITION_PCT) / entry))
    # Paper swing/positional cap
    if hold_type == "SWING":
        caps.append(int(SWING_MAX_RISK_RS / risk_per_share))
    elif hold_type == "POSITIONAL":
        caps.append(int(POSITIONAL_MAX_RISK_RS / risk_per_share))
    # Daily loss limit (hard: single trade can't eat whole daily limit)
    caps.append(int(DAILY_LOSS_LIMIT / risk_per_share))

    qty = max(1, min(caps))
    return validate_trade(symbol, side, entry, stop, target, qty, hold_type, capital)


# ── CLI quick-check ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    # Replay our actual trades to verify the validator gives correct verdicts
    examples = [
        ("TECHM",      "LONG",  1568.0, 1470.0, 1680.0, 6,  "SWING"),
        ("COALINDIA",  "LONG",   471.0,  454.1,  495.0, 21, "SWING"),
        ("NESTLEIND",  "SHORT", 1396.8, 1420.0, 1330.0, 3,  "SWING"),
        ("ITC",        "SHORT",  283.4,  295.0,  255.0, 35, "SWING"),
        ("ADANIPORTS", "LONG",  1809.2, 1700.0, 2100.0, 2,  "POSITIONAL"),
        ("TECHM",      "LONG",  1568.5, 1555.2, 1588.5, 6,  "INTRADAY"),
    ]
    for sym, side, entry, stop, tgt, qty, ht in examples:
        r = validate_trade(sym, side, entry, stop, tgt, qty, ht)
        print(r.card)
        print()

    print("\n── AUTO-SIZE (system picks optimal qty) ──\n")
    auto_examples = [
        ("ITC",        "SHORT", 283.4, 295.0, 255.0, "SWING"),
        ("LAURUSLABS", "LONG",  1440.0, 1400.0, 1500.0, "SWING"),
        ("IRCTC",      "SHORT", 530.0, 550.0, 470.0, "SWING"),
    ]
    for sym, side, entry, stop, tgt, ht in auto_examples:
        r = auto_size(sym, side, entry, stop, tgt, ht)
        print(r.card)
        print()
