#!/usr/bin/env python3
"""IEITS FastAPI backend.

Serves the frontend's /api/* endpoints by reading the project's real data files:
  - screens/screened_metrics.json  → /api/state screened list
  - trader-in/watchlist.json       → /api/state signals
  - journal/trades.db              → /api/state trades + KPIs
  - trader-in/config.json          → account config

Also exposes:
  POST /api/scan      → runs swing_scan.py as a subprocess
  POST /api/screen    → runs fundamental_screen.py as a subprocess
  POST /api/trades    → saves a new trade to the journal DB
  GET  /api/backtest  → returns latest backtest result file
  POST /api/backtest  → runs backtest.py as a subprocess

Run from the project root:
    python backend/main.py
    # or: uvicorn backend.main:app --port 8766 --reload

Port 8766 to avoid clash with other services.
"""
from __future__ import annotations

import datetime
import json
import logging
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from core.journal import Journal
from core.config import load as load_cfg
from core import paper as paperbook

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
)
log = logging.getLogger("ieits.api")

app = FastAPI(title="IEITS API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5174", "http://127.0.0.1:5174",
                   "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── helpers ──────────────────────────────────────────────────────────────────

def _cfg() -> dict:
    return load_cfg()


def _journal() -> Journal:
    cfg = _cfg()
    db_path = cfg.get("paths", {}).get("journal_db", str(ROOT / "journal" / "trades.db"))
    return Journal(ROOT / db_path if not Path(db_path).is_absolute() else db_path)


def _read_json(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None


def _screened_stocks() -> list[dict]:
    """Read screened_metrics.json and return a normalised list for the frontend."""
    data = _read_json(ROOT / "screens" / "screened_metrics.json")
    if not data:
        return []
    out: list[dict] = []
    for sym, m in data.items():
        if not isinstance(m, dict):
            continue
        out.append({
            "symbol":           sym,
            "name":             m.get("name", ""),
            "industry":         m.get("industry", ""),
            "roce_pct":         m.get("roce_pct") or 0,
            "debt_equity":      m.get("debt_equity") or 0,
            "interest_coverage": m.get("interest_coverage") or 0,
            "roe_pct":          m.get("roe_pct"),
            "pe_ratio":         m.get("pe_ratio"),
            "market_cap_cr":    m.get("market_cap_cr"),
            "ocf_latest_cr":    m.get("ocf_latest_cr"),
            "passes":           bool(m.get("passes", False)),
            "fail_reasons":     m.get("fail_reasons", []),
        })
    # Passed stocks first, then sorted by ROCE descending
    out.sort(key=lambda x: (not x["passes"], -(x["roce_pct"] or 0)))
    return out


def _signals() -> list[dict]:
    """Read trader-in/watchlist.json and normalise for the frontend."""
    data = _read_json(ROOT / "trader-in" / "watchlist.json")
    if not data or not isinstance(data.get("setups"), list):
        return []
    out: list[dict] = []
    for s in data["setups"]:
        out.append({
            "symbol":       s.get("symbol", ""),
            "exchange":     s.get("exchange", "NSE"),
            "setup":        s.get("setup", ""),
            "label":        s.get("label", ""),
            "close":        s.get("close", 0),
            "scanned_at":   s.get("scanned_at", ""),
            "volume_x":     s.get("volume_x"),
            "ema20":        s.get("ema20"),
            "ema50":        s.get("ema50"),
            "prior_high":   s.get("prior_high"),
            "prior_52w_high": s.get("prior_52w_high"),
            "just_crossed": s.get("just_crossed"),
        })
    return out


def _last_scan_time() -> Optional[str]:
    wl = _read_json(ROOT / "trader-in" / "watchlist.json")
    if wl and wl.get("scanned_at"):
        return wl["scanned_at"]
    return None


def _build_kpis(journal: Journal, cfg: dict) -> dict:
    """Build the KPIs dict from journal data + account config."""
    kpis = journal.kpis(since_days=365)
    account = cfg.get("account", {})
    budget = float(account.get("budget_inr", 25000))
    dd_limit = float(cfg.get("risk", {}).get("max_risk_per_trade_pct", 8.0))

    # equity = budget + total pnl
    total_pnl = kpis.get("total_pnl_inr", 0)
    equity = budget + total_pnl
    today_str = (datetime.datetime.utcnow() + datetime.timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d")

    # today's P&L from trades closed today
    today_trades = journal.trades(limit=100, since_days=1)
    today_pnl = sum(t.get("pnl_inr") or 0 for t in today_trades)
    today_pnl_pct = round(today_pnl / budget * 100, 3) if budget else 0

    # equity curve: one point per day over last 90 days
    all_trades = journal.trades(limit=1000, since_days=90)
    eq_curve = _build_equity_curve(all_trades, budget)

    # drawdown from kpis
    max_dd = kpis.get("max_dd_inr", 0)
    dd_pct = round(max_dd / budget * 100, 2) if budget else 0

    return {
        "equity":         round(equity, 2),
        "balance":        round(budget, 2),
        "today_pnl":      round(today_pnl, 2),
        "today_pnl_pct":  today_pnl_pct,
        "win_rate_pct":   kpis.get("win_rate_pct", 0),
        "profit_factor":  kpis.get("profit_factor", 0),
        "trades":         kpis.get("trades", 0),
        "wins":           kpis.get("wins", 0),
        "losses":         kpis.get("losses", 0),
        "avg_pnl_inr":    kpis.get("avg_pnl_inr", 0),
        "total_pnl_inr":  round(total_pnl, 2),
        "drawdown_pct":   dd_pct,
        "dd_limit_pct":   dd_limit,
        "best_setup":     kpis.get("best_setup"),
        "worst_hour":     kpis.get("worst_hour"),
        "equity_curve":   eq_curve,
    }


def _build_equity_curve(trades: list[dict], start_equity: float) -> list[dict]:
    """Build a daily equity curve from closed trades."""
    if not trades:
        # Return a flat curve for today
        ts = int(time.time())
        return [{"time": ts, "equity": start_equity}]

    sorted_trades = sorted(trades, key=lambda t: t.get("exit_time", ""))
    eq = start_equity
    seen_dates: dict[str, float] = {}
    for t in sorted_trades:
        eq += t.get("pnl_inr") or 0
        date = (t.get("exit_time") or "")[:10]
        if date:
            seen_dates[date] = round(eq, 2)

    # Convert to list of {time, equity}
    curve = []
    for date_str, val in sorted(seen_dates.items()):
        try:
            dt = datetime.datetime.fromisoformat(date_str)
            ts = int((dt - datetime.datetime(1970, 1, 1)).total_seconds())
            curve.append({"time": ts, "equity": val})
        except ValueError:
            pass
    if not curve:
        curve = [{"time": int(time.time()), "equity": start_equity}]
    return curve


def _normalise_trades(raw_trades: list[dict]) -> list[dict]:
    """Normalise journal DB rows to the frontend Trade shape."""
    out = []
    for t in raw_trades:
        out.append({
            "id":           t.get("id", ""),
            "symbol":       t.get("symbol", ""),
            "exchange":     t.get("exchange", "NSE"),
            "setup":        t.get("setup", ""),
            "entry_price":  t.get("entry_price") or 0,
            "exit_price":   t.get("exit_price") or 0,
            "stop_loss":    t.get("stop_loss") or 0,
            "target":       t.get("target") or 0,
            "volume":       t.get("volume") or 0,
            "pnl_inr":      t.get("pnl_inr") or 0,
            "pnl_pct":      t.get("pnl_pct") or 0,
            "outcome":      t.get("outcome") or "manual",
            "entry_time":   t.get("entry_time", ""),
            "exit_time":    t.get("exit_time", ""),
            "holding_days": t.get("holding_days"),
            "sector":       t.get("sector"),
            "notes":        t.get("notes"),
            "market_regime": t.get("market_regime"),
        })
    return out


# ── global exception handler ─────────────────────────────────────────────────

@app.exception_handler(Exception)
async def _error_handler(_: Request, exc: Exception) -> JSONResponse:
    log.exception("Unhandled API error")
    return JSONResponse(status_code=500, content={"ok": False, "message": str(exc)})


# ── read endpoints ────────────────────────────────────────────────────────────

@app.get("/api/health")
async def health() -> dict:
    return {
        "ok": True,
        "time": datetime.datetime.utcnow().isoformat() + "Z",
        "screened": len(_screened_stocks()),
        "signals":  len(_signals()),
    }


@app.get("/api/state")
async def state() -> dict:
    cfg = _cfg()
    j = _journal()
    try:
        all_trades = j.trades(limit=500)
        kpis_data  = _build_kpis(j, cfg)
        equity_curve = kpis_data.pop("equity_curve")
        return {
            "ok":          True,
            "mode":        "PAPER" if cfg.get("broker", {}).get("paper", True) else "LIVE",
            "connected":   False,
            "last_scan":   _last_scan_time(),
            "kpis":        kpis_data,
            "signals":     _signals(),
            "trades":      _normalise_trades(all_trades),
            "screened":    _screened_stocks(),
            "equity_curve": equity_curve,
            "positions":   paperbook.load(j),
            "last_daily_run": j.kv_get("last_daily_run"),
        }
    finally:
        j.close()


@app.get("/api/signals")
async def signals() -> dict:
    return {"ok": True, "signals": _signals()}


@app.get("/api/screened")
async def screened() -> dict:
    return {"ok": True, "stocks": _screened_stocks()}


@app.get("/api/trades")
async def get_trades(limit: int = 200) -> dict:
    j = _journal()
    try:
        return {"ok": True, "trades": _normalise_trades(j.trades(limit=limit))}
    finally:
        j.close()


@app.get("/api/backtest/latest")
async def backtest_latest() -> dict:
    """Return the most recent backtest result."""
    bt_dir = ROOT / "backtest"
    if not bt_dir.exists():
        return {"ok": False, "message": "No backtest results yet. Run a backtest first."}
    files = sorted(bt_dir.glob("result_*.json"), key=lambda f: f.stat().st_mtime, reverse=True)
    if not files:
        return {"ok": False, "message": "No backtest results yet."}
    data = _read_json(files[0])
    return {"ok": True, "result": data, "file": files[0].name}


# ── write endpoints ───────────────────────────────────────────────────────────

class TradeBody(BaseModel):
    symbol: str
    setup: str
    entry_price: float
    exit_price: float
    stop_loss: float = 0
    target: float = 0
    volume: float = 1
    outcome: str = "manual"
    sector: str = ""
    notes: str = ""
    entry_date: str = ""
    exit_date: str = ""


@app.post("/api/trades")
async def add_trade(body: TradeBody) -> dict:
    pnl = round((body.exit_price - body.entry_price) * body.volume, 2)
    pnl_pct = round(pnl / (body.entry_price * body.volume) * 100, 3) if body.entry_price else 0
    now = datetime.datetime.utcnow().isoformat()
    trade = {
        "id":           f"manual-{uuid.uuid4().hex[:10]}",
        "symbol":       body.symbol.upper(),
        "exchange":     "NSE",
        "direction":    "LONG",
        "setup":        body.setup,
        "entry_price":  body.entry_price,
        "exit_price":   body.exit_price,
        "stop_loss":    body.stop_loss or None,
        "target":       body.target or None,
        "volume":       body.volume,
        "pnl_inr":      pnl,
        "pnl_pct":      pnl_pct,
        "outcome":      body.outcome,
        "entry_time":   body.entry_date or now,
        "exit_time":    body.exit_date  or now,
        "sector":       body.sector or None,
        "notes":        body.notes  or None,
        "strategy_ver": "1.0",
    }
    j = _journal()
    try:
        j.record_trade(trade)
    finally:
        j.close()
    log.info("Trade saved: %s %s pnl=%.2f", trade["symbol"], trade["setup"], pnl)
    return {"ok": True, "trade": trade}


class ScanBody(BaseModel):
    symbols: list[str] = []
    setup: Optional[str] = None


@app.post("/api/scan")
async def run_scan(body: ScanBody) -> dict:
    """Run swing_scan.py as a subprocess and return results immediately."""
    cmd = [sys.executable, str(ROOT / "tools" / "swing_scan.py"), "--write", "--json"]
    if body.symbols:
        cmd += ["--symbol"] + body.symbols
    if body.setup:
        cmd += ["--setup", body.setup]
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=300, cwd=str(ROOT)
        )
        if result.returncode not in (0, 1):   # exit 1 = no hits, still OK
            return {"ok": False, "message": result.stderr[:500] or "Scan failed"}
        try:
            data = json.loads(result.stdout)
            return {"ok": True, **data}
        except json.JSONDecodeError:
            return {"ok": True, "message": "Scan complete", "hits": 0}
    except subprocess.TimeoutExpired:
        return {"ok": False, "message": "Scan timed out (>5 min). Try --symbol with a smaller list."}
    except Exception as e:
        return {"ok": False, "message": str(e)}


class ScreenBody(BaseModel):
    universe: str = "nifty500"
    halal: bool = False
    symbols: list[str] = []


@app.post("/api/screen")
async def run_screen(body: ScreenBody) -> dict:
    """Launch fundamental_screen.py as a background process (non-blocking)."""
    cmd = [sys.executable, str(ROOT / "tools" / "fundamental_screen.py"),
           "--universe", body.universe]
    if not body.halal:
        cmd.append("--no-halal")
    if body.symbols:
        cmd += ["--symbol"] + body.symbols
    try:
        # Non-blocking — the screener takes ~20 min for Nifty 500
        subprocess.Popen(
            cmd, cwd=str(ROOT),
            stdout=open(ROOT / "logs" / "screener.log", "w"),
            stderr=subprocess.STDOUT,
        )
        return {"ok": True, "message": f"Screener started for {body.universe}. Check logs/screener.log for progress."}
    except Exception as e:
        return {"ok": False, "message": str(e)}


class BacktestBody(BaseModel):
    setup: str = "breakout_20d"      # a single setup name, or "all"
    symbols: list[str] = []
    days: int = 365
    universe: str = ""


@app.post("/api/backtest")
async def run_backtest_endpoint(body: BacktestBody) -> dict:
    """Launch backtest.py as a background process."""
    bt_script = ROOT / "tools" / "backtest.py"
    if not bt_script.exists():
        return {"ok": False, "message": "Backtest engine not built yet."}
    cmd = [sys.executable, str(bt_script), "--days", str(body.days)]
    if body.setup == "all":
        cmd.append("--all-setups")
    else:
        cmd += ["--setup", body.setup]
    if body.symbols:
        cmd += ["--symbol"] + body.symbols
    elif body.universe:
        cmd += ["--universe", body.universe]
    try:
        subprocess.Popen(
            cmd, cwd=str(ROOT),
            stdout=open(ROOT / "logs" / "backtest.log", "w"),
            stderr=subprocess.STDOUT,
        )
        return {"ok": True, "message": "Backtest started. Check logs/backtest.log for progress."}
    except Exception as e:
        return {"ok": False, "message": str(e)}


class DailyRunBody(BaseModel):
    screen: bool = False
    symbols: list[str] = []
    flatten: bool = False


@app.post("/api/daily-run")
async def run_daily(body: DailyRunBody) -> dict:
    """Launch tools/daily_run.py as a background process (no notifications)."""
    script = ROOT / "tools" / "daily_run.py"
    if not script.exists():
        return {"ok": False, "message": "Daily runner not built yet."}
    cmd = [sys.executable, str(script)]
    if body.screen:
        cmd.append("--screen")
    if body.symbols:
        cmd += ["--symbols"] + body.symbols
    if body.flatten:
        cmd.append("--flatten")
    try:
        subprocess.Popen(
            cmd, cwd=str(ROOT),
            stdout=open(ROOT / "logs" / "daily_run_http.log", "w"),
            stderr=subprocess.STDOUT,
        )
        return {"ok": True, "message": "Daily run started. Check logs/daily_run.log for progress."}
    except Exception as e:
        return {"ok": False, "message": str(e)}


@app.get("/api/paper/positions")
async def paper_positions() -> dict:
    j = _journal()
    try:
        return {"ok": True, "positions": paperbook.load(j)}
    finally:
        j.close()


# ── entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8766, reload=True,
                log_level="info")
