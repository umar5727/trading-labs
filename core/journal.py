#!/usr/bin/env python3
"""Trade journal: SQLite-backed memory for every trade and decision.

Schema
------
trades          every closed trade
signals         every setup detected (whether traded or not)
reviews         daily/weekly review text
kv              key-value store for settings and state

Standard library only. The DB path is configured in trader-in/config.json
(paths.journal_db), defaulting to journal/trades.db.
"""
from __future__ import annotations

import datetime
import json
import os
import sqlite3
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "journal" / "trades.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS trades (
    id          TEXT PRIMARY KEY,
    symbol      TEXT NOT NULL,
    exchange    TEXT NOT NULL DEFAULT 'NSE',
    direction   TEXT NOT NULL DEFAULT 'LONG',
    setup       TEXT,
    entry_price REAL,
    exit_price  REAL,
    stop_loss   REAL,
    target      REAL,
    volume      REAL,
    pnl_inr     REAL,
    pnl_pct     REAL,
    outcome     TEXT,          -- 'tp', 'sl', 'manual', 'timeout'
    entry_time  TEXT,
    exit_time   TEXT,
    holding_days INTEGER,
    market_regime TEXT,        -- 'bullish', 'bearish', 'sideways'
    sector      TEXT,
    strategy_ver TEXT,
    notes       TEXT,
    data        TEXT           -- JSON blob for extra fields
);

CREATE TABLE IF NOT EXISTS signals (
    id          TEXT PRIMARY KEY,
    symbol      TEXT NOT NULL,
    exchange    TEXT NOT NULL DEFAULT 'NSE',
    setup       TEXT NOT NULL,
    detected_at TEXT NOT NULL,
    close_price REAL,
    volume      INTEGER,
    traded      INTEGER NOT NULL DEFAULT 0,
    trade_id    TEXT,
    skipped_reason TEXT,
    data        TEXT           -- JSON blob
);

CREATE TABLE IF NOT EXISTS reviews (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    period_type TEXT NOT NULL,  -- 'daily', 'weekly'
    period_key  TEXT NOT NULL,  -- '2026-10-19' or '2026-W42'
    text        TEXT NOT NULL,
    metrics     TEXT,           -- JSON blob
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS kv (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS trades_symbol  ON trades  (symbol);
CREATE INDEX IF NOT EXISTS trades_exit    ON trades  (exit_time);
CREATE INDEX IF NOT EXISTS signals_symbol ON signals (symbol, detected_at);
"""


class Journal:
    def __init__(self, db_path: str | Path | None = None) -> None:
        path = Path(db_path or DEFAULT_DB)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    # ---------------------------------------------------------------- trades

    def record_trade(self, trade: dict) -> None:
        """Insert or replace a closed trade."""
        now = datetime.datetime.utcnow().isoformat()
        entry = trade.get("entry_time") or trade.get("opened_at") or now
        exit_t = trade.get("exit_time") or trade.get("closed_at") or now
        # compute holding days
        try:
            e_dt = datetime.datetime.fromisoformat(entry[:10])
            x_dt = datetime.datetime.fromisoformat(exit_t[:10])
            holding = max(0, (x_dt - e_dt).days)
        except (ValueError, TypeError):
            holding = 0
        # compute pnl_pct
        pnl_pct = None
        ep = trade.get("entry_price")
        cost = ep * trade.get("volume", 0) if ep else None
        if cost and cost > 0:
            pnl_pct = round((trade.get("pnl_inr", 0) or 0) / cost * 100, 3)

        extra: dict[str, Any] = {k: v for k, v in trade.items()
                                  if k not in {"id", "symbol", "exchange", "direction", "setup",
                                               "entry_price", "exit_price", "stop_loss", "target",
                                               "volume", "pnl_inr", "outcome", "entry_time",
                                               "exit_time", "market_regime", "sector", "strategy_ver",
                                               "notes", "pnl_pct"}}
        self._conn.execute(
            """INSERT OR REPLACE INTO trades
               (id, symbol, exchange, direction, setup, entry_price, exit_price,
                stop_loss, target, volume, pnl_inr, pnl_pct, outcome, entry_time,
                exit_time, holding_days, market_regime, sector, strategy_ver, notes, data)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                trade.get("id") or f"{trade.get('symbol','?')}-{exit_t[:19]}",
                trade.get("symbol", ""),
                trade.get("exchange", "NSE"),
                trade.get("direction", "LONG"),
                trade.get("setup"),
                trade.get("entry_price"),
                trade.get("exit_price"),
                trade.get("stop_loss"),
                trade.get("target"),
                trade.get("volume"),
                trade.get("pnl_inr"),
                pnl_pct,
                trade.get("outcome"),
                entry,
                exit_t,
                holding,
                trade.get("market_regime"),
                trade.get("sector"),
                trade.get("strategy_ver"),
                trade.get("notes"),
                json.dumps(extra) if extra else None,
            ),
        )
        self._conn.commit()

    def trades(self, limit: int = 200, symbol: str | None = None,
               since_days: int | None = None) -> list[dict]:
        """Recent closed trades, newest first."""
        where = "1=1"
        params: list[Any] = []
        if symbol:
            where += " AND symbol=?"
            params.append(symbol.upper())
        if since_days is not None:
            since = (datetime.datetime.utcnow() - datetime.timedelta(days=since_days)).isoformat()
            where += " AND exit_time >= ?"
            params.append(since)
        rows = self._conn.execute(
            f"SELECT * FROM trades WHERE {where} ORDER BY exit_time DESC LIMIT ?",
            [*params, limit],
        ).fetchall()
        return [dict(r) for r in rows]

    def kpis(self, since_days: int = 90) -> dict:
        """Win rate, profit factor, average R, max drawdown over the last N days."""
        rows = self.trades(since_days=since_days)
        if not rows:
            return {"trades": 0, "win_rate_pct": 0.0, "profit_factor": 0.0,
                    "avg_pnl_inr": 0.0, "total_pnl_inr": 0.0, "max_dd_inr": 0.0}
        pnls = [r.get("pnl_inr") or 0.0 for r in rows]
        wins = [p for p in pnls if p > 0]
        losses = [p for p in pnls if p < 0]
        gross_win = sum(wins)
        gross_loss = abs(sum(losses))
        # max drawdown: running equity from start
        equity = 0.0
        peak = 0.0
        max_dd = 0.0
        for p in reversed(pnls):   # oldest first
            equity += p
            if equity > peak:
                peak = equity
            dd = peak - equity
            if dd > max_dd:
                max_dd = dd
        return {
            "trades": len(rows),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate_pct": round(len(wins) / len(rows) * 100, 1),
            "profit_factor": round(gross_win / gross_loss, 2) if gross_loss > 0 else 0.0,
            "avg_pnl_inr": round(sum(pnls) / len(pnls), 2),
            "total_pnl_inr": round(sum(pnls), 2),
            "max_dd_inr": round(max_dd, 2),
            "best_setup": _best_setup(rows),
            "worst_hour": _worst_hour(rows),
        }

    # ---------------------------------------------------------------- signals

    def record_signal(self, signal: dict) -> None:
        self._conn.execute(
            """INSERT OR REPLACE INTO signals
               (id, symbol, exchange, setup, detected_at, close_price, volume,
                traded, trade_id, skipped_reason, data)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                signal.get("id") or f"{signal['symbol']}-{signal['setup']}-{signal.get('detected_at','')}",
                signal["symbol"],
                signal.get("exchange", "NSE"),
                signal["setup"],
                signal.get("detected_at") or datetime.datetime.utcnow().isoformat(),
                signal.get("close_price"),
                signal.get("volume"),
                1 if signal.get("traded") else 0,
                signal.get("trade_id"),
                signal.get("skipped_reason"),
                json.dumps({k: v for k, v in signal.items()
                            if k not in {"id","symbol","exchange","setup","detected_at",
                                         "close_price","volume","traded","trade_id","skipped_reason"}})
                if signal else None,
            ),
        )
        self._conn.commit()

    # ---------------------------------------------------------------- reviews

    def save_review(self, period_type: str, period_key: str, text: str, metrics: dict | None = None) -> None:
        self._conn.execute(
            """INSERT INTO reviews (period_type, period_key, text, metrics, created_at)
               VALUES (?,?,?,?,?)""",
            (period_type, period_key, text,
             json.dumps(metrics) if metrics else None,
             datetime.datetime.utcnow().isoformat()),
        )
        self._conn.commit()

    def reviews(self, limit: int = 10) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM reviews ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    # ---------------------------------------------------------------- kv store

    def kv_set(self, key: str, value: Any) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO kv (key, value, updated_at) VALUES (?,?,?)",
            (key, json.dumps(value), datetime.datetime.utcnow().isoformat()),
        )
        self._conn.commit()

    def kv_get(self, key: str, default: Any = None) -> Any:
        row = self._conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row[0])
        except (ValueError, TypeError):
            return row[0]

    def close(self) -> None:
        self._conn.close()


# ---------------------------------------------------------------- helpers

def _best_setup(rows: list[dict]) -> str | None:
    """The setup with the highest average PnL."""
    by_setup: dict[str, list[float]] = {}
    for r in rows:
        s = r.get("setup") or "unknown"
        by_setup.setdefault(s, []).append(r.get("pnl_inr") or 0.0)
    if not by_setup:
        return None
    return max(by_setup, key=lambda s: sum(by_setup[s]) / len(by_setup[s]))


def _worst_hour(rows: list[dict]) -> int | None:
    """Entry hour (IST) with the worst average PnL."""
    by_hour: dict[int, list[float]] = {}
    IST = datetime.timedelta(hours=5, minutes=30)
    for r in rows:
        t = r.get("entry_time")
        if not t:
            continue
        try:
            dt = datetime.datetime.fromisoformat(t[:19]) + IST
            h = dt.hour
        except (ValueError, TypeError):
            continue
        by_hour.setdefault(h, []).append(r.get("pnl_inr") or 0.0)
    if not by_hour:
        return None
    return min(by_hour, key=lambda h: sum(by_hour[h]) / len(by_hour[h]))
