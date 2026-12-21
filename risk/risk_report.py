"""
End-of-day risk report generator.
Appends summary to journal.md and prints to console.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import json
from datetime import date
from config import TOTAL_CAPITAL, DAILY_LOSS_LIMIT, JOURNAL_FILE, PORTFOLIO_FILE


def generate_eod_report() -> str:
    """Generate end-of-day P&L and risk report. Returns formatted string."""
    today = date.today().isoformat()

    trades_today = _get_todays_trades(today)
    gross_pnl  = sum(t.get("gross_pnl", 0) for t in trades_today)
    total_fees = sum(t.get("fees", 0) for t in trades_today)
    net_pnl    = sum(t.get("net_pnl", 0) for t in trades_today)
    win_trades = [t for t in trades_today if t.get("net_pnl", 0) > 0]
    win_rate   = len(win_trades) / len(trades_today) * 100 if trades_today else 0
    new_capital = TOTAL_CAPITAL + _get_cumulative_pnl()

    report = f"""
{'='*52}
EOD REPORT — {today}
{'='*52}
Trades today      : {len(trades_today)}
Win rate          : {win_rate:.0f}%
Gross P&L         : ₹{gross_pnl:+.2f}
Total fees        : ₹{total_fees:.2f}
Net P&L           : ₹{net_pnl:+.2f}
─────────────────────────────────────────────────────
Starting capital  : ₹{TOTAL_CAPITAL:,.0f}
Current capital   : ₹{new_capital:,.2f}
Daily loss limit  : ₹{DAILY_LOSS_LIMIT}  {'✓ OK' if net_pnl > -DAILY_LOSS_LIMIT else '⚠ LIMIT HIT'}
{'='*52}
"""

    if trades_today:
        report += "\nTrade breakdown:\n"
        for t in trades_today:
            status = "WIN" if t.get("net_pnl", 0) > 0 else "LOSS"
            report += (f"  {t.get('symbol','?'):12s} {t.get('action','?'):4s}  "
                       f"Entry ₹{t.get('entry_price',0):.1f} → "
                       f"Exit ₹{t.get('exit_price',0):.1f}  "
                       f"Net ₹{t.get('net_pnl',0):+.2f}  [{status}]\n")

    print(report)
    _append_to_journal(report, today)
    return report


def _get_todays_trades(today_str: str) -> list[dict]:
    if not PORTFOLIO_FILE.exists():
        return []
    with open(PORTFOLIO_FILE) as f:
        portfolio = json.load(f)
    return [t for t in portfolio.get("closed_trades", []) if t.get("date") == today_str]


def _get_cumulative_pnl() -> float:
    if not PORTFOLIO_FILE.exists():
        return 0.0
    with open(PORTFOLIO_FILE) as f:
        portfolio = json.load(f)
    return sum(t.get("net_pnl", 0) for t in portfolio.get("closed_trades", []))


def _append_to_journal(report: str, today_str: str):
    try:
        with open(JOURNAL_FILE, "a", encoding="utf-8") as f:
            f.write(f"\n## EOD — {today_str}\n```\n{report.strip()}\n```\n---\n")
    except Exception as e:
        print(f"[report] Failed to write journal: {e}")
