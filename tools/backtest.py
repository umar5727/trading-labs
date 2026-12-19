#!/usr/bin/env python3
"""Walk-forward backtester for IEITS swing strategies.

Replays the swing scanner day-by-day over historical daily bars from Yahoo
Finance and simulates paper trades: entry at next-day open, exit at the
stop or target, or after max_holding_days.

Usage:
    python tools/backtest.py --setup breakout_20d --days 365
    python tools/backtest.py --setup pullback_ema20 --universe screens/screened_universe.txt
    python tools/backtest.py --symbol TCS INFY NESTLEIND --days 180
    python tools/backtest.py --all-setups --days 365
    python tools/backtest.py --all-setups --days 365 --json

Output:
    backtest/result_<setup>_<date>.json   full per-trade detail + summary metrics
    stdout: summary table

How it works:
    1. Fetch 15 months of daily OHLCV bars per symbol (Yahoo Finance).
    2. For each day d in the backtest window (oldest first):
         a. Run the setup detector on bars[0:d] (no future data).
         b. If a signal fires, simulate a trade:
              entry  = open of day d+1
              stop   = entry * (1 - stop_pct/100)         [configurable]
              target = entry * (1 + target_pct/100)       [configurable; default 2× stop_pct]
         c. Walk forward day by day: if low ≤ stop → loss;
            if high ≥ target → win; after max_holding_days → exit at close.
    3. Aggregate metrics: win rate, profit factor, avg winner, avg loser,
       max drawdown, Sharpe ratio, expectancy per trade (in R).
    4. Write results to backtest/result_<setup>_<YYYYMMDD>.json.

Assumptions / limitations:
    - Fills at next-day open (optimistic — real fills may be worse).
    - No slippage or transaction costs in the base run (shown separately in output).
    - Charges added for a realistic net-of-cost view (Zerodha CNC: STT 0.1%, exchange
      0.00297%, SEBI 0.000001%, stamp 0.015%, GST 18% on brokerage+exchange+SEBI).
    - Only one open position per symbol at a time.
    - Long-only.

Standard library + the project's own swing detector (no extra pip installs).
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

UA = "Mozilla/5.0 (compatible; IEITS-backtest/1.0)"
PAUSE = 0.4
BACKOFF = 8.0
HOSTS = ("query1", "query2")

IST_OFFSET = datetime.timedelta(hours=5, minutes=30)

# ── Setup detector imports (reuse the live scanner logic) ────────────────────
from tools.swing_scan import (
    DETECTORS,
    load_config as _load_cfg,
)


# ── Yahoo fetch (same as swing_scan.py, duplicated to keep this file standalone) ──

def _yahoo_get(path: str) -> str:
    last = "no answer"
    for host in HOSTS:
        url = f"https://{host}.finance.yahoo.com{path}"
        for attempt in range(2):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=25) as r:
                    return r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                code = e.code
                try:
                    body = e.read().decode() if code == 404 else ""
                except Exception:
                    body = ""
                finally:
                    e.close()
                if code == 404:
                    return body or '{"chart":{"result":null,"error":{"code":"Not Found"}}}'
                last = f"HTTP {code}"
                if code == 429 and attempt == 0:
                    time.sleep(BACKOFF)
                    continue
                if code >= 500:
                    break
                break
            except (urllib.error.URLError, OSError) as e:
                last = str(e)
                break
    raise RuntimeError(f"Yahoo failed: {last}")


def _fetch_bars(sym: str, exch: str = "NSE", months: int = 16) -> list[dict]:
    """Fetch daily OHLCV bars. Returns list of {t,o,h,l,c,v} dicts."""
    suffix = ".BO" if exch == "BSE" else ".NS"
    ysym = urllib.parse.quote(sym, safe="-") + suffix
    path = f"/v8/finance/chart/{ysym}?range={months}mo&interval=1d"
    text = _yahoo_get(path)
    try:
        data = json.loads(text)
        res = data["chart"]["result"]
    except (ValueError, KeyError, TypeError):
        return []
    if not res:
        return []
    r = res[0]
    q = ((r.get("indicators") or {}).get("quote") or [{}])[0] or {}
    bars = []
    for i, ts in enumerate(r.get("timestamp") or []):
        c = (q.get("close") or [])[i] if i < len(q.get("close") or []) else None
        if ts is None or c is None:
            continue
        o  = (q.get("open")   or [])[i] if i < len(q.get("open")   or []) else c
        h  = (q.get("high")   or [])[i] if i < len(q.get("high")   or []) else c
        lo = (q.get("low")    or [])[i] if i < len(q.get("low")    or []) else c
        v  = (q.get("volume") or [])[i] if i < len(q.get("volume") or []) else 0
        bars.append({"t": int(ts), "o": float(o or c), "h": float(h or c),
                     "l": float(lo or c), "c": float(c), "v": int(v or 0)})
    return bars


# ── charges (Zerodha CNC) ──────────────────────────────────────────────────

def _charges_cnc(buy_val: float, sell_val: float) -> float:
    tv = buy_val + sell_val
    stt       = 0.001 * tv
    exch_fee  = 0.0000297 * tv
    sebi      = 0.000001 * tv
    stamp     = 0.00015 * buy_val
    gst       = 0.18 * (exch_fee + sebi)
    return round(stt + exch_fee + sebi + stamp + gst, 2)


# ── trade simulation ──────────────────────────────────────────────────────────

def _simulate_trade(
    bars: list[dict],
    signal_idx: int,
    stop_pct: float,
    target_pct: float,
    max_holding: int,
) -> Optional[dict]:
    """Simulate a trade entered at open of bar signal_idx+1.
    Returns a result dict or None if there are not enough bars.
    """
    entry_idx = signal_idx + 1
    if entry_idx >= len(bars):
        return None

    entry_bar  = bars[entry_idx]
    entry      = entry_bar["o"]
    if entry <= 0:
        return None

    stop_price   = round(entry * (1 - stop_pct / 100), 2)
    target_price = round(entry * (1 + target_pct / 100), 2)
    risk_per_share = entry - stop_price

    outcome   = "timeout"
    exit_price = None
    exit_idx   = entry_idx

    for j in range(entry_idx, min(entry_idx + max_holding, len(bars))):
        bar = bars[j]
        # Conservative: stop assumed hit before target on same candle
        if bar["l"] <= stop_price:
            outcome    = "sl"
            exit_price = stop_price
            exit_idx   = j
            break
        if bar["h"] >= target_price:
            outcome    = "tp"
            exit_price = target_price
            exit_idx   = j
            break
        # Last bar in holding window → exit at close
        if j == entry_idx + max_holding - 1:
            outcome    = "timeout"
            exit_price = bar["c"]
            exit_idx   = j
            break

    if exit_price is None:
        exit_price = bars[min(exit_idx, len(bars) - 1)]["c"]

    pnl_per_share = exit_price - entry
    holding_days  = exit_idx - entry_idx

    return {
        "entry":        entry,
        "exit":         exit_price,
        "stop":         stop_price,
        "target":       target_price,
        "outcome":      outcome,
        "pnl_per_share": round(pnl_per_share, 4),
        "r":            round(pnl_per_share / risk_per_share, 3) if risk_per_share > 0 else 0,
        "holding_days": holding_days,
        "entry_ts":     bars[entry_idx]["t"],
        "exit_ts":      bars[exit_idx]["t"],
    }


# ── metrics ───────────────────────────────────────────────────────────────────

def _metrics(trades: list[dict], budget: float = 25000.0) -> dict:
    if not trades:
        return {"total": 0}

    pnls = [t["pnl_per_share"] for t in trades]
    wins  = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]

    gross_win  = sum(wins)
    gross_loss = abs(sum(losses))

    # Profit factor
    pf = round(gross_win / gross_loss, 3) if gross_loss > 0 else 0.0

    # Expectancy in R
    rs = [t["r"] for t in trades]
    avg_r = round(sum(rs) / len(rs), 3) if rs else 0

    # Max drawdown (R units)
    eq, peak, max_dd_r = 0.0, 0.0, 0.0
    for r in rs:
        eq += r
        if eq > peak:
            peak = eq
        dd = peak - eq
        if dd > max_dd_r:
            max_dd_r = dd

    # Sharpe (annualised, assuming 252 trading days, using R returns)
    if len(rs) > 1:
        mean_r = sum(rs) / len(rs)
        variance = sum((r - mean_r) ** 2 for r in rs) / (len(rs) - 1)
        std_r = variance ** 0.5
        sharpe = round((mean_r / std_r) * (252 ** 0.5), 2) if std_r > 0 else 0.0
    else:
        sharpe = 0.0

    # Rough cost estimate: assume 1 share each, ₹500 avg price
    avg_price = 500.0
    total_charges = sum(_charges_cnc(avg_price, avg_price) for _ in trades)

    return {
        "total":           len(trades),
        "wins":            len(wins),
        "losses":          len(losses),
        "win_rate_pct":    round(len(wins) / len(trades) * 100, 1),
        "profit_factor":   pf,
        "avg_r":           avg_r,
        "avg_winner_r":    round(sum(t["r"] for t in trades if t["r"] > 0) / len(wins), 3) if wins else 0,
        "avg_loser_r":     round(sum(t["r"] for t in trades if t["r"] <= 0) / len(losses), 3) if losses else 0,
        "max_dd_r":        round(max_dd_r, 3),
        "sharpe":          sharpe,
        "total_r":         round(sum(rs), 3),
        "est_charges_inr": round(total_charges, 2),
        "outcomes": {
            "tp":      sum(1 for t in trades if t["outcome"] == "tp"),
            "sl":      sum(1 for t in trades if t["outcome"] == "sl"),
            "timeout": sum(1 for t in trades if t["outcome"] == "timeout"),
        },
        "avg_holding_days": round(sum(t["holding_days"] for t in trades) / len(trades), 1),
    }


# ── per-symbol backtest ────────────────────────────────────────────────────────

def _backtest_symbol(
    sym: str,
    exch: str,
    setup_name: str,
    setup_cfg: dict,
    backtest_days: int,
    stop_pct: float,
    target_pct: float,
    max_holding: int,
) -> dict:
    """Run the backtest for one symbol. Returns {symbol, trades, signals, errors}."""
    bars = _fetch_bars(sym, exch)
    if len(bars) < 60:
        return {"symbol": sym, "error": "not enough bars", "trades": [], "signals": 0}

    # Determine the start index for the backtest window
    cutoff_ts = int(time.time()) - backtest_days * 86400
    start_idx = next((i for i, b in enumerate(bars) if b["t"] >= cutoff_ts), len(bars) - 1)
    start_idx = max(start_idx, 60)   # need at least 60 bars of history for indicators

    detector = DETECTORS[setup_name]
    all_trades: list[dict] = []
    signal_count = 0
    open_until = -1   # bar index until which we're in a trade (no overlap)

    for i in range(start_idx, len(bars) - 1):
        if i <= open_until:
            continue
        result = detector(bars[:i+1], setup_cfg)
        if result is None:
            continue
        signal_count += 1
        trade = _simulate_trade(bars, i, stop_pct, target_pct, max_holding)
        if trade is None:
            continue
        trade["symbol"] = sym
        trade["setup"]  = setup_name
        all_trades.append(trade)
        open_until = i + trade["holding_days"]

    return {"symbol": sym, "trades": all_trades, "signals": signal_count}


# ── universe loading ──────────────────────────────────────────────────────────

def _load_universe(path: str) -> list[tuple[str, str]]:
    syms: list[tuple[str, str]] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            sym = line.split("|")[0].strip().upper()
            if sym:
                syms.append((sym, "NSE"))
    return syms


# ── main ─────────────────────────────────────────────────────────────────────

def run_backtest(
    setup_names: list[str],
    symbols: list[tuple[str, str]],
    backtest_days: int,
    stop_pct: float,
    target_pct: float,
    max_holding: int,
    cfg: dict,
    quiet: bool = False,
    json_output: bool = False,
) -> dict:
    all_results: dict[str, dict] = {}

    for setup_name in setup_names:
        setup_cfg = cfg.get("swing_strategies", {}).get(setup_name, {})
        setup_trades: list[dict] = []
        setup_signals = 0

        if not quiet and not json_output:
            print(f"\n── {setup_name} ──  ({len(symbols)} symbols, {backtest_days} days)")

        for i, (sym, exch) in enumerate(symbols, 1):
            if not quiet and not json_output:
                print(f"  [{i:>4}/{len(symbols)}] {sym:<15}", end=" ", flush=True)
            try:
                res = _backtest_symbol(sym, exch, setup_name, setup_cfg,
                                       backtest_days, stop_pct, target_pct, max_holding)
                if res.get("error"):
                    if not quiet and not json_output:
                        print(f"skip ({res['error']})")
                    continue
                n = len(res["trades"])
                setup_trades.extend(res["trades"])
                setup_signals += res["signals"]
                if not quiet and not json_output:
                    print(f"{n} trades  ({res['signals']} signals)")
            except Exception as e:
                if not quiet and not json_output:
                    print(f"ERROR: {e}")
            time.sleep(PAUSE)

        m = _metrics(setup_trades)
        all_results[setup_name] = {
            "setup":          setup_name,
            "params":         {"stop_pct": stop_pct, "target_pct": target_pct, "max_holding_days": max_holding},
            "backtest_days":  backtest_days,
            "symbols_tested": len(symbols),
            "total_signals":  setup_signals,
            "metrics":        m,
            "trades":         setup_trades,
        }

        if not quiet and not json_output:
            m = all_results[setup_name]["metrics"]
            print(f"\n  Signals: {setup_signals}  Trades: {m.get('total',0)}  "
                  f"WR: {m.get('win_rate_pct',0):.1f}%  "
                  f"PF: {m.get('profit_factor',0):.2f}  "
                  f"Avg R: {m.get('avg_r',0):+.3f}  "
                  f"Sharpe: {m.get('sharpe',0):.2f}  "
                  f"MaxDD: {m.get('max_dd_r',0):.2f}R")

    return all_results


def _save_results(results: dict, setup_tag: str) -> Path:
    bt_dir = ROOT / "backtest"
    bt_dir.mkdir(exist_ok=True)
    today = datetime.date.today().strftime("%Y%m%d")
    fname = bt_dir / f"result_{setup_tag}_{today}.json"
    with open(fname, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    return fname


def main() -> None:
    ap = argparse.ArgumentParser(description="Walk-forward backtester for IEITS swing strategies")
    ap.add_argument("--setup", default="breakout_20d",
                    choices=list(DETECTORS.keys()),
                    help="Strategy to backtest")
    ap.add_argument("--all-setups", action="store_true",
                    help="Backtest all five strategies")
    ap.add_argument("--symbol", nargs="+", metavar="SYM",
                    help="Symbols to test (default: screened universe)")
    ap.add_argument("--universe", default=None,
                    help="Universe file (default: screens/screened_universe.txt)")
    ap.add_argument("--days", type=int, default=365,
                    help="Backtest window in calendar days (default: 365)")
    ap.add_argument("--stop-pct", type=float, default=2.5,
                    help="Stop loss %% below entry (default: 2.5)")
    ap.add_argument("--target-pct", type=float, default=5.0,
                    help="Target %% above entry (default: 5.0 = 2:1 R/R)")
    ap.add_argument("--max-holding", type=int, default=20,
                    help="Max holding days (default: 20)")
    ap.add_argument("--json", dest="json_output", action="store_true")
    ap.add_argument("--quiet", "-q", action="store_true")
    ap.add_argument("--no-save", action="store_true",
                    help="Do not save results to backtest/")
    args = ap.parse_args()

    cfg = _load_cfg()

    # Build symbol list
    if args.symbol:
        symbols = [(s.upper(), "NSE") for s in args.symbol]
    else:
        universe_path = args.universe
        if not universe_path:
            screened = ROOT / "screens" / "screened_universe.txt"
            fallback = ROOT / "trader-in" / "universe.txt"
            universe_path = str(screened) if screened.exists() else str(fallback)
        if not os.path.exists(universe_path):
            print(f"No universe file at {universe_path}. Run the screener first.", file=sys.stderr)
            sys.exit(1)
        symbols = _load_universe(universe_path)

    setup_names = list(DETECTORS.keys()) if args.all_setups else [args.setup]

    if not args.quiet and not args.json_output:
        print(f"Backtest: {setup_names}  |  {len(symbols)} symbols  |  {args.days} days")
        print(f"Stop: {args.stop_pct}%  Target: {args.target_pct}%  MaxHold: {args.max_holding}d")

    results = run_backtest(
        setup_names=setup_names,
        symbols=symbols,
        backtest_days=args.days,
        stop_pct=args.stop_pct,
        target_pct=args.target_pct,
        max_holding=args.max_holding,
        cfg=cfg,
        quiet=args.quiet,
        json_output=args.json_output,
    )

    if not args.no_save:
        tag = "all" if args.all_setups else args.setup
        path = _save_results(results, tag)
        if not args.quiet and not args.json_output:
            print(f"\nSaved → {path}")

    if args.json_output:
        print(json.dumps(results, indent=2))
    elif not args.quiet:
        # Summary table
        print("\n" + "═" * 70)
        print(f"{'Setup':<20} {'Trades':>7} {'WR%':>6} {'PF':>6} {'AvgR':>7} {'Sharpe':>7} {'MaxDD R':>8}")
        print("─" * 70)
        for name, r in results.items():
            m = r.get("metrics", {})
            print(
                f"{name:<20} {m.get('total',0):>7} {m.get('win_rate_pct',0):>5.1f}% "
                f"{m.get('profit_factor',0):>6.2f} {m.get('avg_r',0):>+7.3f} "
                f"{m.get('sharpe',0):>7.2f} {m.get('max_dd_r',0):>7.2f}R"
            )
        print("═" * 70)
        print("Gross figures. Deduct charges for net performance.")
        print("Past results on historical data do not predict future returns.")


if __name__ == "__main__":
    main()
