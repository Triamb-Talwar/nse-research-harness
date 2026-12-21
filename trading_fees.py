"""Shared fee helpers for paper/backtest intraday equity calculations."""

from config import FEE_INTRADAY


def estimate_intraday_fees(entry: float, exit_price: float, qty: int) -> float:
    """Estimate full round-trip MIS equity fees, taxes, and modeled slippage."""
    buy_value = entry * qty
    sell_value = exit_price * qty
    f = FEE_INTRADAY
    brokerage = f["brokerage_per_order"] * 2
    stt = sell_value * f["stt_sell"]
    exchange = (buy_value + sell_value) * f["exchange_txn"]
    sebi = (buy_value + sell_value) * f["sebi_charges"]
    stamp = buy_value * f["stamp_duty_buy"]
    gst = (brokerage + exchange) * f["gst"]
    slippage = (buy_value + sell_value) * f["slippage"]
    return brokerage + stt + exchange + sebi + stamp + gst + slippage
