#!/usr/bin/env python3
"""Daily runner: one command for the whole swing desk (no notifications).

Each run:
  1. optionally refreshes the fundamental screen (--screen, ~20 min online)
  2. runs the swing scan over the screened universe and writes watchlist.json
  3. records every detected signal into the journal's signals table
  4. opens paper positions from fresh signals under the risk rules
  5. manages existing paper positions against today's completed daily bars,
     recording closed trades into the journal
  6. appends a summary to logs/daily_run.log

Usage:
    python tools/daily_run.py                     # scan + paper manage
    python tools/daily_run.py --screen             # also refresh the universe
    python tools/daily_run.py --symbols TCS INFY   # scan a subset instead
    python tools/daily_run.py --scan-only         # skip paper trading
    python tools/daily_run.py --flatten            # close all paper positions
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.config import load as load_cfg          # noqa: E402
from core.journal import Journal                  # noqa: E402
from core import paper as paperbook               # noqa: E402

LOG_PATH = ROOT / "logs" / "daily_run.log"


def log(line: str) -> None:
    stamp = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%SZ")
    entry = f"[{stamp}] {line}"
    print(entry, flush=True)
    try:
        LOG_PATH.parent.mkdir(exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(entry + "\n")
    except OSError:
        pass


def _run_tool(args: list[str]) -> int:
    res = subprocess.run([sys.executable, *args], cwd=str(ROOT))
    return res.returncode


def _load_json(path: Path):
    if not path.exists():
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _bar_for(symbol: str, exch: str) -> dict | None:
    """Latest COMPLETED daily bar for a held symbol (drops today's partial bar)."""
    try:
        from tools.swing_scan import fetch_daily, market_closed_today
        chart = fetch_daily(symbol, exch)
        bars = chart.get("bars") or []
        if not bars:
            return None
        if not market_closed_today() and chart.get("data_time"):
            # bars only change on close; last entry is today's forming bar
            return bars[-2] if len(bars) >= 2 else bars[-1]
        return bars[-1]
    except Exception as exc:  # noqa: BLE001 — a held symbol must not kill the run
        log(f"  ! bar fetch failed for {symbol}: {exc}")
        return None


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass

    ap = argparse.ArgumentParser(description="IEITS daily runner")
    ap.add_argument("--screen", action="store_true", help="refresh the fundamental screen first")
    ap.add_argument("--symbols", nargs="+", metavar="SYM", help="scan only these symbols")
    ap.add_argument("--scan-only", action="store_true", help="do not touch the paper book")
    ap.add_argument("--flatten", action="store_true", help="close all open paper positions and exit")
    args = ap.parse_args()

    cfg = load_cfg()
    journal = Journal(cfg.get("paths", {}).get("journal_db", str(ROOT / "journal" / "trades.db")))
    watchlist_path = ROOT / "trader-in" / "watchlist.json"

    log("daily run started")

    # ── optional universe refresh ────────────────────────────────────────────
    if args.screen:
        log("refreshing fundamental screen (online, ~20 min)…")
        screen_args = ["tools/fundamental_screen.py", "--universe",
                       cfg.get("strategy", {}).get("universe", "nifty500")]
        if not cfg.get("filters", {}).get("halal_screen", True):
            screen_args.append("--no-halal")
        code = _run_tool(screen_args)
        log(f"screen refresh exit={code}")

    # ── flatten mode ────────────────────────────────────────────────────────
    if args.flatten:
        held = paperbook.load(journal)
        syms = {p["symbol"] for p in held}
        prices: dict[str, float] = {}
        for sym in syms:
            bar = _bar_for(sym, "NSE")
            if bar:
                prices[sym] = float(bar["c"])
        closed = paperbook.close_all(journal, lambda s: prices.get(s))
        log(f"flatten: closed {len(closed)} position(s) "
            f"(pnl Rs {sum(t['pnl_inr'] for t in closed):.2f})")
        journal.close()
        return

    # ── scan ─────────────────────────────────────────────────────────────────
    universe_path = ROOT / "screens" / "screened_universe.txt"
    if args.symbols:
        log(f"scanning symbols: {', '.join(args.symbols)}")
        code = _run_tool(["tools/swing_scan.py", "--write", "--quiet",
                          "--symbol", *args.symbols])
    elif universe_path.exists():
        log("scanning screened universe…")
        code = _run_tool(["tools/swing_scan.py", "--write", "--quiet"])
    else:
        log("no screened universe found — run tools/fundamental_screen.py first")
        journal.close()
        return
    log(f"scan exit={code}")

    watch = _load_json(watchlist_path) or {}
    signals = watch.get("setups") or []
    log(f"scan found {len(signals)} signal(s)")

    if args.scan_only:
        journal.close()
        return

    # ── record signals ──────────────────────────────────────────────────────
    for s in signals:
        journal.record_signal({
            "id":           f"{s.get('symbol')}:{s.get('setup')}:{s.get('scanned_at','')}",
            "symbol":       s.get("symbol", ""),
            "exchange":     s.get("exchange", "NSE"),
            "setup":        s.get("setup", ""),
            "detected_at":  s.get("scanned_at") or datetime.datetime.utcnow().isoformat(),
            "close_price":  s.get("close"),
            "volume":       s.get("volume"),
            "traded":       0,
        })

    # ── paper opens from fresh signals ──────────────────────────────────────
    opened = 0
    for s in signals:
        pos, why = paperbook.open_position(journal, s, cfg)
        if pos:
            opened += 1
            log(f"  + paper {pos['symbol']} {pos['setup']}: {why}")
            journal.record_signal({
                "id":           f"{s.get('symbol')}:{s.get('setup')}:{s.get('scanned_at','')}",
                "symbol":       s.get("symbol", ""),
                "exchange":     s.get("exchange", "NSE"),
                "setup":        s.get("setup", ""),
                "detected_at":  s.get("scanned_at") or datetime.datetime.utcnow().isoformat(),
                "close_price":  s.get("close"),
                "volume":       s.get("volume"),
                "traded":       1,
                "trade_id":     f"paper-{pos['signal_id']}",
            })
        else:
            log(f"  · skipped {s.get('symbol')} — {why}")
    log(f"paper opens this run: {opened}")

    # ── manage existing positions on completed bars ─────────────────────────
    held = paperbook.load(journal)
    closes = []
    for p in held:
        bar = _bar_for(p["symbol"], p.get("exchange", "NSE"))
        if not bar:
            continue
        for ev in paperbook.apply_bar(journal, p["symbol"], bar):
            closes.append(ev)
            log(f"  - closed {ev['symbol']} ({ev['outcome']}) pnl Rs {ev['pnl_inr']:.2f}")
    log(f"paper closes this run: {len(closes)}")

    still_open = paperbook.load(journal)
    kpis = journal.kpis(since_days=365)
    log(f"summary: signals={len(signals)} opened={opened} closed={len(closes)} "
        f"open_positions={len(still_open)} total_trades={kpis.get('trades', 0)} "
        f"win_rate={kpis.get('win_rate_pct', 0)}% total_pnl=Rs {kpis.get('total_pnl_inr', 0):.2f}")
    journal.kv_set("last_daily_run", {
        "at": datetime.datetime.utcnow().isoformat(),
        "signals": len(signals),
        "opened": opened,
        "closed": len(closes),
        "open_positions": len(still_open),
    })
    journal.close()
    log("daily run finished")


if __name__ == "__main__":
    main()
