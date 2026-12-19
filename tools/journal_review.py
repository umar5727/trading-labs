#!/usr/bin/env python3
"""Trade journal reviewer and daily/weekly summary generator.

Reads the SQLite trade journal (journal/trades.db) and prints a performance
summary. Optionally generates a written review using Claude (if an Anthropic
API key is in trader-in/config.json), or a rule-based summary without one.

Usage:
    python tools/journal_review.py                     # last 30 days
    python tools/journal_review.py --period weekly     # this week
    python tools/journal_review.py --days 90           # last 90 days
    python tools/journal_review.py --save              # save review to journal DB
    python tools/journal_review.py --add-trade         # interactive: log a trade manually
    python tools/journal_review.py --json              # print metrics as JSON
    python tools/journal_review.py --list              # list recent trades table

Standard library only (Claude integration is optional and gated on the API key).
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.journal import Journal


# ---------------------------------------------------------------- formatting helpers

def inr(x: float) -> str:
    """₹1,23,456.78"""
    neg = x < 0
    whole, frac = f"{abs(x):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts: list[str] = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return f"{'−' if neg else ''}₹{whole}.{frac}"


def pct(x: float) -> str:
    return f"{x:+.1f}%"


def _bar(value: float, max_val: float, width: int = 20) -> str:
    if max_val <= 0:
        return ""
    filled = int(round(abs(value) / max_val * width))
    filled = min(filled, width)
    char = "█" if value >= 0 else "░"
    return char * filled


# ---------------------------------------------------------------- rule-based review text

def _regime_note(kpis: dict) -> str:
    wrate = kpis.get("win_rate_pct", 0)
    pf = kpis.get("profit_factor", 0)
    if wrate >= 60 and pf >= 1.5:
        return "The strategy is performing well. Continue current parameters."
    if wrate >= 50 and pf >= 1.2:
        return "Moderate performance. Monitor for deterioration in win rate."
    if wrate < 40 or pf < 1.0:
        return "Win rate or profit factor is below threshold. Review entries and stop placement before next trade."
    return "Mixed results. Run a setup-by-setup breakdown to identify weak setups."


def _setup_breakdown(trades: list[dict]) -> dict[str, dict]:
    """PnL and win rate per setup."""
    by_setup: dict[str, dict] = {}
    for t in trades:
        s = t.get("setup") or "unknown"
        d = by_setup.setdefault(s, {"count": 0, "wins": 0, "total_pnl": 0.0})
        d["count"] += 1
        pnl = t.get("pnl_inr") or 0.0
        d["total_pnl"] += pnl
        if pnl > 0:
            d["wins"] += 1
    for s, d in by_setup.items():
        d["win_rate_pct"] = round(d["wins"] / d["count"] * 100, 1) if d["count"] else 0.0
        d["avg_pnl_inr"] = round(d["total_pnl"] / d["count"], 2) if d["count"] else 0.0
    return by_setup


def _sector_breakdown(trades: list[dict]) -> dict[str, dict]:
    by_sector: dict[str, dict] = {}
    for t in trades:
        sec = t.get("sector") or "unknown"
        d = by_sector.setdefault(sec, {"count": 0, "total_pnl": 0.0})
        d["count"] += 1
        d["total_pnl"] += t.get("pnl_inr") or 0.0
    return by_sector


def rule_based_review(trades: list[dict], kpis: dict, period: str) -> str:
    """Generate a plain-text review without an LLM."""
    lines: list[str] = [
        f"# Trade Review — {period}",
        "",
        f"## Performance ({kpis.get('trades', 0)} trades)",
        f"  Total PnL      : {inr(kpis.get('total_pnl_inr', 0))}",
        f"  Win rate       : {kpis.get('win_rate_pct', 0):.1f}%  "
        f"({kpis.get('wins', 0)}W / {kpis.get('losses', 0)}L)",
        f"  Profit factor  : {kpis.get('profit_factor', 0):.2f}",
        f"  Avg PnL/trade  : {inr(kpis.get('avg_pnl_inr', 0))}",
        f"  Max drawdown   : {inr(kpis.get('max_dd_inr', 0))}",
        "",
    ]

    # Setup breakdown
    setup_bk = _setup_breakdown(trades)
    if setup_bk:
        lines.append("## By Setup")
        max_pnl = max(abs(d["total_pnl"]) for d in setup_bk.values()) or 1.0
        for s, d in sorted(setup_bk.items(), key=lambda x: -x[1]["total_pnl"]):
            bar = _bar(d["total_pnl"], max_pnl, 15)
            lines.append(
                f"  {s:<20}  {d['count']:>3} trades  "
                f"WR {d['win_rate_pct']:>5.1f}%  "
                f"Avg {inr(d['avg_pnl_inr']):>12}  {bar}"
            )
        lines.append("")

    # Sector breakdown
    sec_bk = _sector_breakdown(trades)
    if len(sec_bk) > 1:
        lines.append("## By Sector")
        for sec, d in sorted(sec_bk.items(), key=lambda x: -x[1]["total_pnl"]):
            lines.append(f"  {sec:<30}  {d['count']:>3} trades  {inr(d['total_pnl']):>12}")
        lines.append("")

    # Assessment
    lines += [
        "## Assessment",
        f"  Best setup     : {kpis.get('best_setup') or '—'}",
        f"  Worst entry hr : {kpis.get('worst_hour') or '—'}:00–{(kpis.get('worst_hour') or 0)+1:02d}:00 IST",
        "",
        f"  {_regime_note(kpis)}",
        "",
        "---",
        "Not financial advice. Past results do not predict future performance.",
    ]
    return "\n".join(lines)


def claude_review(trades: list[dict], kpis: dict, period: str, api_key: str, model: str) -> str:
    """Generate a review using Claude. Falls back to rule_based_review on any error."""
    try:
        import anthropic
    except ImportError:
        return rule_based_review(trades, kpis, period)
    prompt = json.dumps({
        "task": "Write a concise trading performance review for the period.",
        "period": period,
        "kpis": kpis,
        "setup_breakdown": _setup_breakdown(trades),
        "sector_breakdown": _sector_breakdown(trades),
        "trade_count": len(trades),
        "instructions": (
            "Be direct. 3-5 bullet points max. "
            "Identify the best-performing setup, the worst-performing setup, "
            "any pattern in losses (sector, time, setup), "
            "and one specific actionable improvement. "
            "Do not give financial advice or predict future results."
        ),
    }, indent=2)
    try:
        client = anthropic.Anthropic(api_key=api_key, timeout=30.0, max_retries=1)
        resp = client.messages.create(
            model=model,
            max_tokens=800,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text")
        return f"# Trade Review — {period} (Claude)\n\n{text}\n\n---\nNot financial advice."
    except Exception as e:
        return rule_based_review(trades, kpis, period) + f"\n\n_(Claude unavailable: {e})_"


# ---------------------------------------------------------------- interactive trade entry

def add_trade_interactive(journal: Journal) -> None:
    """Prompt the user to log a trade manually."""
    print("\n── Add trade to journal ──")
    def ask(prompt: str, default: str = "") -> str:
        val = input(f"  {prompt} [{default}]: ").strip()
        return val if val else default

    sym = ask("Symbol (e.g. RELIANCE)").upper()
    if not sym:
        print("Cancelled.")
        return

    setup = ask("Setup (breakout_20d / ema_crossover / nr7_breakout / pullback_ema20 / orb_15min)")
    entry_p = float(ask("Entry price", "0") or "0")
    exit_p  = float(ask("Exit price", "0") or "0")
    sl      = float(ask("Stop loss", "0") or "0")
    target  = float(ask("Target", "0") or "0")
    volume  = float(ask("Shares", "1") or "1")
    outcome = ask("Outcome (tp/sl/manual/timeout)", "manual")
    sector  = ask("Sector (optional)", "")
    notes   = ask("Notes (optional)", "")
    pnl = round((exit_p - entry_p) * volume, 2)

    trade = {
        "symbol": sym, "exchange": "NSE", "direction": "LONG",
        "setup": setup or None,
        "entry_price": entry_p, "exit_price": exit_p,
        "stop_loss": sl, "target": target, "volume": volume,
        "pnl_inr": pnl, "outcome": outcome,
        "entry_time": datetime.datetime.utcnow().isoformat(),
        "exit_time": datetime.datetime.utcnow().isoformat(),
        "sector": sector or None, "notes": notes or None,
        "strategy_ver": "1.0",
    }
    journal.record_trade(trade)
    sign = "+" if pnl >= 0 else ""
    print(f"  Recorded: {sym}  PnL {sign}₹{pnl:.2f}")


# ---------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description="Trade journal reviewer")
    ap.add_argument("--period", default="daily", choices=["daily", "weekly"],
                    help="Review period type")
    ap.add_argument("--days", type=int, default=30,
                    help="Look back this many days (default: 30)")
    ap.add_argument("--save", action="store_true",
                    help="Save the generated review to the journal DB")
    ap.add_argument("--add-trade", action="store_true",
                    help="Interactively log a trade")
    ap.add_argument("--list", action="store_true",
                    help="List recent trades as a table")
    ap.add_argument("--json", dest="json_output", action="store_true",
                    help="Print KPIs as JSON")
    ap.add_argument("--db", default=None,
                    help="Journal DB path (default: journal/trades.db)")
    args = ap.parse_args()

    # Load config for journal DB path and optional Claude key
    cfg: dict = {}
    for p in (ROOT / "trader-in" / "config.example.json", ROOT / "trader-in" / "config.json"):
        if p.exists():
            with open(p, encoding="utf-8") as fh:
                raw = json.load(fh)
            for k, v in raw.items():
                if not k.startswith("_"):
                    cfg[k] = v

    db_path = args.db or cfg.get("paths", {}).get("journal_db") or str(ROOT / "journal" / "trades.db")
    journal = Journal(db_path)

    if args.add_trade:
        add_trade_interactive(journal)
        return

    # Period label
    now_ist = datetime.datetime.utcnow() + datetime.timedelta(hours=5, minutes=30)
    if args.period == "weekly":
        week = now_ist.isocalendar()
        period_key = f"{week[0]}-W{week[1]:02d}"
        period_label = f"Week {week[1]}, {week[0]}"
        since_days = 7
    else:
        period_key = now_ist.strftime("%Y-%m-%d")
        period_label = now_ist.strftime("%B %d, %Y")
        since_days = args.days

    trades = journal.trades(limit=500, since_days=since_days)
    kpis = journal.kpis(since_days=since_days)

    if args.json_output:
        print(json.dumps({"period": period_label, "kpis": kpis, "trades": trades}, indent=2, default=str))
        return

    if args.list:
        print(f"\n{'Date':<12} {'Symbol':<14} {'Setup':<20} {'Entry':>8} {'Exit':>8} {'PnL':>10} Outcome")
        print("-" * 80)
        for t in trades[:50]:
            date = (t.get("exit_time") or "")[:10]
            pnl_v = t.get("pnl_inr") or 0.0
            sign = "+" if pnl_v >= 0 else ""
            print(
                f"{date:<12} {t.get('symbol',''):<14} {(t.get('setup') or ''):<20}"
                f" {(t.get('entry_price') or ''):>8.2f} {(t.get('exit_price') or ''):>8.2f}"
                f" {sign}₹{abs(pnl_v):>8.2f}  {t.get('outcome') or ''}"
            )
        print(f"\n{len(trades)} trades shown (last {since_days} days)")
        return

    # Generate review
    api_key = os.getenv("ANTHROPIC_API_KEY") or cfg.get("anthropic", {}).get("api_key", "")
    model = os.getenv("ANTHROPIC_MODEL") or cfg.get("anthropic", {}).get("model", "claude-sonnet-4-5")

    if api_key and trades:
        text = claude_review(trades, kpis, period_label, api_key, model)
    else:
        text = rule_based_review(trades, kpis, period_label)

    print(text)

    if args.save:
        journal.save_review(args.period, period_key, text, kpis)
        print(f"\n[Saved to journal: {period_key}]")

    journal.close()


if __name__ == "__main__":
    main()
