#!/usr/bin/env python3
"""Paper position book for swing signals, persisted in the journal KV store.

Long-only, whole shares, fixed stop/target geometry per open:
    stop   = entry x (1 - stop_pct/100)
    target = entry x (1 + target_pct/100)      # 2:1 when target_pct = 2 x stop_pct
Exits are evaluated on daily bars: stop first (conservative), then target,
then timeout after max_holding_days. Closed trades land in the journal's
trades table exactly like manual entries, so every view and metric already
built keeps working.

Educational paper simulation only. Fills are assumed at the signal close and
the stop/target prices themselves: no slippage, no partial fills, no queue.
"""
from __future__ import annotations

import datetime
from typing import Optional

from core.journal import Journal
from core.tick import lot_size

KV_KEY = "paper_positions"

# Geometry mirrors tools/backtest.py defaults so paper and backtest stay comparable.
STOP_PCT = 2.5
TARGET_PCT = 5.0
MAX_HOLDING_DAYS = 20


def _now_iso() -> str:
    return datetime.datetime.utcnow().isoformat()


def load(journal: Journal) -> list[dict]:
    raw = journal.kv_get(KV_KEY, [])
    return raw if isinstance(raw, list) else []


def save(journal: Journal, positions: list[dict]) -> None:
    journal.kv_set(KV_KEY, positions)


def _days_held(opened_at: str) -> int:
    try:
        opened = datetime.datetime.fromisoformat(opened_at[:10])
    except (ValueError, TypeError):
        return 0
    return max(0, (datetime.datetime.utcnow() - opened).days)


def open_position(journal: Journal, signal: dict, cfg: dict) -> tuple[Optional[dict], str]:
    """Try to open one paper position from a scanner signal.
    Returns (position_or_None, reason) and persists on success."""
    positions = load(journal)
    account = cfg.get("account", {})
    risk_cfg = cfg.get("risk", {})

    symbol = str(signal.get("symbol", "")).upper()
    entry = round(float(signal.get("close") or 0), 2)
    if not symbol or entry <= 0:
        return None, "signal has no usable price"

    if any(p["symbol"] == symbol for p in positions):
        return None, "already holding this symbol"

    max_open = int(account.get("max_open_positions", 4))
    if len(positions) >= max_open:
        return None, f"max open positions reached ({max_open})"

    budget = float(account.get("budget_inr", 25000))
    closed = journal.trades(limit=1000)
    equity = budget + sum(t.get("pnl_inr") or 0 for t in closed)

    risk_pct = min(float(risk_cfg.get("risk_per_trade_pct", 1.0)),
                   float(risk_cfg.get("max_risk_per_trade_pct", 1.5)))
    stop = round(entry * (1 - STOP_PCT / 100), 2)
    target = round(entry * (1 + TARGET_PCT / 100), 2)

    shares, risk_amt = lot_size(equity, risk_pct, entry, stop)
    if shares < 1:
        return None, "stop too wide for one share at this risk"
    cap_val = budget * float(account.get("max_position_pct", 40)) / 100
    capped = int(cap_val // entry)
    if capped >= 1:
        shares = min(shares, capped)
    else:
        return None, "position cap too small for one share"

    pos = {
        "symbol":       symbol,
        "exchange":     signal.get("exchange", "NSE"),
        "setup":        signal.get("setup", ""),
        "signal_id":    signal.get("signal_id") or f"{symbol}:{signal.get('setup','')}:{signal.get('scanned_at','')}",
        "entry_price":  entry,
        "stop_loss":    stop,
        "target":       target,
        "volume":       shares,
        "opened_at":    _now_iso(),
        "stop_pct":     STOP_PCT,
        "target_pct":   TARGET_PCT,
        "max_holding_days": MAX_HOLDING_DAYS,
        "risk_inr":     risk_amt,
    }
    positions.append(pos)
    save(journal, positions)
    return pos, f"opened {shares} sh @ {entry} (risk Rs {risk_amt:.0f})"


def apply_bar(journal: Journal, symbol: str, bar: dict) -> list[dict]:
    """Manage held positions of `symbol` against one completed daily bar.
    Closes stop-first (conservative), then target, then timeout at close.
    Returns the close-event dicts recorded into the trades table."""
    positions = load(journal)
    keep: list[dict] = []
    closed: list[dict] = []
    sym = symbol.upper()

    for p in positions:
        if p.get("symbol", "").upper() != sym:
            keep.append(p)
            continue

        entry = float(p["entry_price"])
        stop = float(p["stop_loss"])
        target = float(p["target"])
        volume = float(p["volume"])

        exit_price: Optional[float] = None
        outcome: Optional[str] = None
        if float(bar.get("l", entry)) <= stop:
            exit_price, outcome = stop, "sl"
        elif float(bar.get("h", entry)) >= target:
            exit_price, outcome = target, "tp"
        elif _days_held(p.get("opened_at", "")) >= int(p.get("max_holding_days", MAX_HOLDING_DAYS)):
            exit_price, outcome = float(bar.get("c", entry)), "timeout"

        if outcome is None:
            keep.append(p)
            continue

        pnl = round((exit_price - entry) * volume, 2)
        trade = {
            "id":           f"paper-{p.get('signal_id', sym)}",
            "symbol":       sym,
            "exchange":     p.get("exchange", "NSE"),
            "direction":    "LONG",
            "setup":        p.get("setup", ""),
            "entry_price":  entry,
            "exit_price":   exit_price,
            "stop_loss":    stop,
            "target":       target,
            "volume":       volume,
            "pnl_inr":      pnl,
            "pnl_pct":      round(pnl / (entry * volume) * 100, 3) if entry and volume else 0,
            "outcome":      outcome,
            "entry_time":   p.get("opened_at", _now_iso()),
            "exit_time":    _now_iso(),
            "holding_days": _days_held(p.get("opened_at", "")),
            "sector":       None,
            "notes":        "paper book auto-trade",
            "strategy_ver": "paper-1.0",
        }
        journal.record_trade(trade)
        closed.append(trade)

    save(journal, keep)
    return closed


def close_all(journal: Journal, price_lookup) -> list[dict]:
    """Close every open paper position at the latest known price (kill switch)."""
    positions = load(journal)
    closed: list[dict] = []
    for p in positions:
        px = price_lookup(p["symbol"]) or float(p["entry_price"])
        entry = float(p["entry_price"])
        volume = float(p["volume"])
        pnl = round((px - entry) * volume, 2)
        trade = {
            "id":           f"paper-close-{p.get('signal_id', p['symbol'])}",
            "symbol":       p["symbol"],
            "exchange":     p.get("exchange", "NSE"),
            "direction":    "LONG",
            "setup":        p.get("setup", ""),
            "entry_price":  entry,
            "exit_price":   px,
            "stop_loss":    p.get("stop_loss"),
            "target":       p.get("target"),
            "volume":       volume,
            "pnl_inr":      pnl,
            "pnl_pct":      round(pnl / (entry * volume) * 100, 3) if entry and volume else 0,
            "outcome":      "manual",
            "entry_time":   p.get("opened_at", _now_iso()),
            "exit_time":   _now_iso(),
            "holding_days": _days_held(p.get("opened_at", "")),
            "sector":       None,
            "notes":        "paper book flatten-all",
            "strategy_ver": "paper-1.0",
        }
        journal.record_trade(trade)
        closed.append(trade)
    save(journal, [])
    return closed
