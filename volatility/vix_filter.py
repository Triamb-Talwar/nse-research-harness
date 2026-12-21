"""
India VIX rule engine. Maps VIX + Kronos regime → strategy selection.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from typing import Literal
from config import VIX_NO_TRADE_THRESHOLD, VIX_LOW_THRESHOLD, VIX_ELEVATED_WARNING


Strategy = Literal["A_QUALITY_MOMENTUM", "B_ORB", "C_OPTIONS_SELLING", "NO_TRADE"]


def select_strategy(
    vix: float,
    kronos_regime: str,   # "HIGH", "NORMAL", "LOW"
    is_expiry_day: bool = False,
) -> tuple[Strategy, str]:
    """
    Map market regime to trading strategy.

    Returns:
        (strategy_code, human_readable_reason)
    """
    # Hard block
    if vix >= VIX_NO_TRADE_THRESHOLD:
        return "NO_TRADE", f"VIX {vix:.1f} ≥ {VIX_NO_TRADE_THRESHOLD} — no new trades today"

    # Expiry day override → ORB wins when markets are trending
    if is_expiry_day and kronos_regime in ("HIGH", "NORMAL"):
        return "B_ORB", f"Expiry day + Kronos {kronos_regime} — ORB preferred"

    # High vol regime → directional only
    if kronos_regime == "HIGH" or vix >= VIX_ELEVATED_WARNING:
        return "B_ORB", (
            f"Kronos HIGH vol (VIX {vix:.1f}) — directional ORB strategy"
        )

    # Low VIX + low Kronos → options selling
    if vix < VIX_LOW_THRESHOLD and kronos_regime == "LOW":
        return "C_OPTIONS_SELLING", (
            f"VIX {vix:.1f} < {VIX_LOW_THRESHOLD} + Kronos LOW — options selling"
        )

    # Default: quality-momentum factor
    return "A_QUALITY_MOMENTUM", (
        f"Normal regime (VIX {vix:.1f}, Kronos {kronos_regime}) — quality-momentum"
    )


def get_size_multiplier(vix: float) -> float:
    """
    Position size multiplier based on VIX.
    VIX 16-20: reduce to 50% size. Below 16: full size.
    """
    if vix >= VIX_NO_TRADE_THRESHOLD:
        return 0.0
    if vix >= VIX_ELEVATED_WARNING:
        return 0.5
    return 1.0
