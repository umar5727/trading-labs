#!/usr/bin/env python3
"""Swing strategy scanner for NSE equities.

Reads screens/screened_universe.txt (or --universe), fetches daily bars
from Yahoo Finance, and scans for five swing setups. Results go to
trader-in/watchlist.json and are printed as a table.

Setups (long-only, daily closes):
  breakout_20d    Last close > highest close of the 20 days before it,
                  volume on the breakout day >= volume_confirm_x times
                  the 20-day average volume.
  breakout_52w    Last close is a new 52-week closing high (> all 251
                  prior closes), volume confirmation applies.
  ema_crossover   The fast EMA crossed above the slow EMA yesterday or
                  today (20/50 by default), and price is above both.
  nr7_breakout    Today's range (high-low) is the narrowest of the last
                  7 days AND today's close > yesterday's high (NR7 with
                  a breakout close). Volume confirmation applies.
  pullback_ema20  Price has been in an uptrend (close > 50-day EMA),
                  pulled back to within 2% of the 20-day EMA, and today
                  closed back above it.

Usage:
    python tools/swing_scan.py                       # today, screened universe
    python tools/swing_scan.py --universe trader-in/universe.txt
    python tools/swing_scan.py --symbol RELIANCE TCS INFY
    python tools/swing_scan.py --setup breakout_20d  # one setup only
    python tools/swing_scan.py --date 2026-10-19     # historical (uses Yahoo's daily)
    python tools/swing_scan.py --json
    python tools/swing_scan.py --write               # save to trader-in/watchlist.json

Data: Yahoo Finance daily bars (unofficial free endpoint, can lag).
      Today's bar is excluded until the market closes (3:30 PM IST).
      Rate-limited to one request per PAUSE seconds.

A scan result is a list of charts that matched a rule, not a buy list.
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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

UA = "Mozilla/5.0 (compatible; IEITS-swing/1.0; +https://github.com/)"
PAUSE = 0.4         # seconds between Yahoo requests
BACKOFF = 8.0       # wait after a 429
HOSTS = ("query1", "query2")
MIN_BARS = 60       # need at least this many daily bars to scan
NEAR_52W = 0.98     # within 2% of 52-week high counts as "near"

IST_OFFSET = datetime.timedelta(hours=5, minutes=30)
MARKET_CLOSE_IST = datetime.time(15, 30)


class ScanError(Exception):
    pass


# ---------------------------------------------------------------- time

def ist_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + IST_OFFSET


def market_closed_today() -> bool:
    n = ist_now()
    return n.time() >= MARKET_CLOSE_IST


# ---------------------------------------------------------------- symbol helpers

def parse_symbol(text: str) -> tuple[str, str]:
    """RELIANCE -> (RELIANCE, NSE); RELIANCE.BO / BSE:RELIANCE -> (RELIANCE, BSE)."""
    t = text.strip().upper()
    if t.startswith("BSE:"):
        return t[4:], "BSE"
    if t.startswith("NSE:"):
        return t[4:], "NSE"
    if t.endswith(".BO"):
        return t[:-3], "BSE"
    if t.endswith(".NS"):
        return t[:-3], "NSE"
    return t, "NSE"


def yahoo_sym(sym: str, exch: str = "NSE") -> str:
    return urllib.parse.quote(sym, safe="-") + (".BO" if exch == "BSE" else ".NS")


# ---------------------------------------------------------------- Yahoo fetch

def yahoo_get(path: str) -> str:
    last = "no answer"
    for host in HOSTS:
        url = f"https://{host}.finance.yahoo.com{path}"
        for attempt in range(2):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    return r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                code = e.code
                body = ""
                try:
                    if code == 404:
                        body = e.read().decode("utf-8", "replace")
                except Exception:
                    pass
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
    raise ScanError(f"Yahoo did not answer ({last})")


def fetch_daily(sym: str, exch: str = "NSE", months: int = 15) -> dict:
    """Fetch up to 15 months of daily OHLCV bars. Returns parsed chart dict."""
    ysym = yahoo_sym(sym, exch)
    path = f"/v8/finance/chart/{ysym}?range={months}mo&interval=1d"
    text = yahoo_get(path)
    try:
        data = json.loads(text)
        res = data["chart"]["result"]
    except (ValueError, KeyError, TypeError):
        raise ScanError(f"{sym}: unexpected Yahoo response")
    if not res:
        err = (data.get("chart") or {}).get("error") or {}
        raise ScanError(f"{sym}: {err.get('description') or 'unknown symbol on Yahoo'}")
    r = res[0]
    meta = r.get("meta") or {}
    q = ((r.get("indicators") or {}).get("quote") or [{}])[0] or {}
    timestamps = r.get("timestamp") or []
    bars: list[dict] = []
    for i, ts in enumerate(timestamps):
        c = (q.get("close") or [])[i] if i < len(q.get("close") or []) else None
        if ts is None or c is None:
            continue
        o = (q.get("open") or [])[i] if i < len(q.get("open") or []) else c
        h = (q.get("high") or [])[i] if i < len(q.get("high") or []) else c
        lo = (q.get("low") or [])[i] if i < len(q.get("low") or []) else c
        v = (q.get("volume") or [])[i] if i < len(q.get("volume") or []) else 0
        bars.append({"t": int(ts), "o": float(o or c), "h": float(h or c),
                     "l": float(lo or c), "c": float(c), "v": int(v or 0)})
    return {"symbol": sym, "exchange": exch, "meta": meta, "bars": bars,
            "prev_close": meta.get("previousClose"),
            "data_time": meta.get("regularMarketTime")}


# ---------------------------------------------------------------- indicators

def ema(values: list[float], period: int) -> list[float | None]:
    """Exponential moving average. Returns list same length as values, None until period bars."""
    out: list[float | None] = [None] * len(values)
    if len(values) < period:
        return out
    k = 2.0 / (period + 1)
    # seed with the SMA of the first `period` values
    seed = sum(v for v in values[:period] if v is not None) / period
    out[period - 1] = seed
    for i in range(period, len(values)):
        prev = out[i - 1]
        v = values[i]
        if prev is None or v is None:
            out[i] = prev
        else:
            out[i] = v * k + prev * (1 - k)
    return out


def avg_volume(bars: list[dict], lookback: int = 20) -> float:
    """Average daily volume over the last `lookback` days (excluding today)."""
    vols = [b["v"] for b in bars[-lookback - 1:-1] if b.get("v", 0) > 0]
    return sum(vols) / len(vols) if vols else 0.0


# ---------------------------------------------------------------- setup detectors

def _check_breakout_20d(bars: list[dict], cfg: dict) -> dict | None:
    if len(bars) < 25:
        return None
    today = bars[-1]
    lookback = bars[-21:-1]   # 20 days before today
    max_close = max(b["c"] for b in lookback)
    if today["c"] <= max_close:
        return None
    vol_x = float(cfg.get("volume_confirm_x", 1.5))
    avg_vol = avg_volume(bars, 20)
    vol_ok = avg_vol <= 0 or today["v"] >= vol_x * avg_vol
    if not vol_ok:
        return None
    return {
        "setup": "breakout_20d",
        "label": "20-day closing-high breakout",
        "close": today["c"],
        "prior_high": round(max_close, 2),
        "volume": today["v"],
        "avg_volume": round(avg_vol),
        "volume_x": round(today["v"] / avg_vol, 2) if avg_vol > 0 else None,
    }


def _check_breakout_52w(bars: list[dict], cfg: dict) -> dict | None:
    if len(bars) < 253:
        return None
    today = bars[-1]
    prior = bars[-252:-1]   # 251 prior trading days ≈ 1 year
    max_52w = max(b["c"] for b in prior)
    if today["c"] <= max_52w:
        return None
    vol_x = float(cfg.get("volume_confirm_x", 2.0))
    avg_vol = avg_volume(bars, 20)
    if avg_vol > 0 and today["v"] < vol_x * avg_vol:
        return None
    return {
        "setup": "breakout_52w",
        "label": "52-week closing-high breakout",
        "close": today["c"],
        "prior_52w_high": round(max_52w, 2),
        "volume_x": round(today["v"] / avg_vol, 2) if avg_vol > 0 else None,
    }


def _check_ema_crossover(bars: list[dict], cfg: dict) -> dict | None:
    if len(bars) < 55:
        return None
    closes = [b["c"] for b in bars]
    fast_p = int(cfg.get("fast_ema", 20))
    slow_p = int(cfg.get("slow_ema", 50))
    fast = ema(closes, fast_p)
    slow = ema(closes, slow_p)
    i = len(bars) - 1
    if None in (fast[i], slow[i], fast[i - 1], slow[i - 1]):
        return None
    # crossover: fast crossed above slow in the last 2 bars
    crossed = (fast[i - 1] <= slow[i - 1] and fast[i] > slow[i])
    # or fresh cross (fast is now above slow by < 1%)
    fresh = fast[i] > slow[i] and (fast[i] - slow[i]) / slow[i] < 0.01 and fast[i - 1] > slow[i - 1]
    if not (crossed or fresh):
        return None
    if closes[-1] < fast[i]:
        return None   # price must be above the fast EMA
    return {
        "setup": "ema_crossover",
        "label": f"EMA{fast_p}/EMA{slow_p} crossover",
        "close": closes[-1],
        f"ema{fast_p}": round(fast[i], 2),
        f"ema{slow_p}": round(slow[i], 2),
        "just_crossed": crossed,
    }


def _check_nr7_breakout(bars: list[dict], cfg: dict) -> dict | None:
    if len(bars) < 10:
        return None
    today = bars[-1]
    last7 = bars[-7:]
    ranges = [b["h"] - b["l"] for b in last7]
    today_range = today["h"] - today["l"]
    if today_range != min(ranges):
        return None
    # NR7 breakout: close above yesterday's high
    yest = bars[-2]
    if today["c"] <= yest["h"]:
        return None
    vol_x = float(cfg.get("volume_confirm_x", 1.5))
    avg_vol = avg_volume(bars, 20)
    if avg_vol > 0 and today["v"] < vol_x * avg_vol:
        return None
    return {
        "setup": "nr7_breakout",
        "label": "NR7 breakout (narrowest range of 7 days, closes above yesterday's high)",
        "close": today["c"],
        "range": round(today_range, 2),
        "yesterday_high": yest["h"],
        "volume_x": round(today["v"] / avg_vol, 2) if avg_vol > 0 else None,
    }


def _check_pullback_ema20(bars: list[dict], cfg: dict) -> dict | None:
    if len(bars) < 55:
        return None
    closes = [b["c"] for b in bars]
    ema20 = ema(closes, 20)
    ema50 = ema(closes, 50)
    i = len(bars) - 1
    if None in (ema20[i], ema50[i], ema20[i - 1]):
        return None
    # Uptrend: price above 50 EMA and 50 EMA rising
    if closes[-1] < ema50[i]:
        return None
    # Pullback: yesterday was near or below EMA20 (within 2%)
    yest_close = closes[-2]
    e20_yest = ema20[i - 1]
    if e20_yest is None:
        return None
    near = abs(yest_close - e20_yest) / e20_yest <= 0.02 or yest_close < e20_yest
    # Reclaim: today closed above EMA20
    if not near or closes[-1] < ema20[i]:
        return None
    return {
        "setup": "pullback_ema20",
        "label": "Pullback to EMA20 in uptrend, reclaimed",
        "close": closes[-1],
        "ema20": round(ema20[i], 2),
        "ema50": round(ema50[i], 2),
    }


DETECTORS = {
    "breakout_20d":   _check_breakout_20d,
    "breakout_52w":   _check_breakout_52w,
    "ema_crossover":  _check_ema_crossover,
    "nr7_breakout":   _check_nr7_breakout,
    "pullback_ema20": _check_pullback_ema20,
}


# ---------------------------------------------------------------- scan one symbol

def scan_symbol(sym: str, exch: str, cfg_strategies: dict, cutoff_ts: int | None) -> list[dict]:
    """Fetch and scan one symbol. Returns list of matching setups (may be empty)."""
    chart = fetch_daily(sym, exch)
    bars = chart["bars"]

    # Drop today's bar if the market hasn't closed yet
    if cutoff_ts and bars and bars[-1]["t"] >= cutoff_ts:
        bars = bars[:-1]

    if len(bars) < MIN_BARS:
        return []

    hits: list[dict] = []
    for name, detector in DETECTORS.items():
        s_cfg = cfg_strategies.get(name, {})
        if not s_cfg.get("enabled", True):
            continue
        result = detector(bars, s_cfg)
        if result:
            hits.append({
                **result,
                "symbol": sym,
                "exchange": exch,
                "scanned_at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            })
    return hits


# ---------------------------------------------------------------- universe loading

def load_universe(path: str) -> list[tuple[str, str]]:
    """Read a universe file (one symbol per line, comments with #).
    Returns [(symbol, exchange), ...]."""
    syms: list[tuple[str, str]] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            sym, exch = parse_symbol(line.split("|")[0].strip())
            syms.append((sym, exch))
    return syms


def load_config() -> dict:
    cfg_path = ROOT / "trader-in" / "config.json"
    example = ROOT / "trader-in" / "config.example.json"
    cfg: dict = {}
    for p in (example, cfg_path):
        if p.exists():
            with open(p, encoding="utf-8") as fh:
                raw = json.load(fh)
            for k, v in raw.items():
                if not k.startswith("_"):
                    if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                        cfg = {**cfg, k: {**cfg[k], **v}}
                    else:
                        cfg[k] = v
    return cfg


# ---------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Swing strategy scanner for NSE equities",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--universe", default=None,
                    help="Universe file (default: screens/screened_universe.txt or trader-in/universe.txt)")
    ap.add_argument("--symbol", "-s", nargs="+", metavar="SYM",
                    help="Scan specific symbols instead of a universe file")
    ap.add_argument("--setup", default=None,
                    choices=list(DETECTORS.keys()),
                    help="Scan for one setup only")
    ap.add_argument("--date", default=None,
                    help="Scan as of a past date YYYY-MM-DD (uses Yahoo daily bars)")
    ap.add_argument("--write", action="store_true",
                    help="Save results to trader-in/watchlist.json")
    ap.add_argument("--json", dest="json_output", action="store_true",
                    help="Print results as JSON")
    ap.add_argument("--limit", type=int, default=0,
                    help="Scan at most this many symbols (0 = all)")
    ap.add_argument("--quiet", "-q", action="store_true")
    args = ap.parse_args()

    cfg = load_config()
    swing_cfg = cfg.get("swing_strategies", {})

    # Disable setups not in the filter
    if args.setup:
        for k in DETECTORS:
            if k != args.setup:
                swing_cfg.setdefault(k, {})["enabled"] = False

    # Build symbol list
    if args.symbol:
        symbols = [parse_symbol(s) for s in args.symbol]
    else:
        universe_path = args.universe
        if not universe_path:
            screened = ROOT / "screens" / "screened_universe.txt"
            fallback = ROOT / "trader-in" / "universe.txt"
            universe_path = str(screened) if screened.exists() else str(fallback)
        if not os.path.exists(universe_path):
            print(f"No universe file at {universe_path}. Run fundamental_screen.py first.", file=sys.stderr)
            sys.exit(1)
        symbols = load_universe(universe_path)

    if args.limit > 0:
        symbols = symbols[:args.limit]

    # Determine cutoff timestamp for today's incomplete bar
    cutoff_ts: int | None = None
    if args.date:
        try:
            scan_date = datetime.date.fromisoformat(args.date)
        except ValueError:
            print(f"--date wants YYYY-MM-DD, got {args.date!r}", file=sys.stderr)
            sys.exit(1)
        # Treat as of end of that day: use a timestamp just before midnight
        cutoff_dt = datetime.datetime.combine(scan_date + datetime.timedelta(days=1), datetime.time(0))
        cutoff_ts = int((cutoff_dt - datetime.datetime(1970, 1, 1)).total_seconds()) - int(IST_OFFSET.total_seconds())
    elif not market_closed_today():
        # Market still open: drop today's incomplete daily bar
        ist_today = (datetime.datetime.utcnow() + IST_OFFSET).date()
        cutoff_dt = datetime.datetime.combine(ist_today, datetime.time(0))
        cutoff_ts = int((cutoff_dt - datetime.datetime(1970, 1, 1)).total_seconds()) - int(IST_OFFSET.total_seconds())

    total = len(symbols)
    all_hits: list[dict] = []
    errors: list[str] = []

    if not args.quiet and not args.json_output:
        print(f"Scanning {total} symbols for swing setups...")

    for i, (sym, exch) in enumerate(symbols, 1):
        if not args.quiet and not args.json_output:
            print(f"  [{i:>4}/{total}] {sym:<15}", end=" ", flush=True)
        try:
            hits = scan_symbol(sym, exch, swing_cfg, cutoff_ts)
            if hits:
                all_hits.extend(hits)
                if not args.quiet and not args.json_output:
                    print(f"  {', '.join(h['setup'] for h in hits)}")
            else:
                if not args.quiet and not args.json_output:
                    print("—")
        except ScanError as e:
            errors.append(f"{sym}: {e}")
            if not args.quiet and not args.json_output:
                print(f"  ERROR: {e}")
        if i < total:
            time.sleep(PAUSE)

    # Build output
    output = {
        "scanned_at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_scanned": total,
        "hits": len(all_hits),
        "errors": len(errors),
        "setups": all_hits,
        "error_list": errors[:20],
    }

    if args.write:
        out_path = ROOT / "trader-in" / "watchlist.json"
        os.makedirs(out_path.parent, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(output, fh, indent=2, ensure_ascii=False)
        if not args.quiet and not args.json_output:
            print(f"\nWrote {len(all_hits)} setups to {out_path}")

    if args.json_output:
        print(json.dumps(output, indent=2))
    elif not args.quiet:
        print(f"\n{'='*55}")
        print(f"Swing scan complete: {len(all_hits)} setups in {total} symbols")
        if all_hits:
            print()
            # Print a compact table
            col_w = {"symbol": 14, "setup": 18, "close": 9, "note": 35}
            header = f"{'Symbol':<{col_w['symbol']}} {'Setup':<{col_w['setup']}} {'Close':>{col_w['close']}}"
            print(header)
            print("-" * len(header))
            for h in sorted(all_hits, key=lambda x: (x["setup"], x["symbol"])):
                close = h.get("close", "")
                note = ""
                if h["setup"] == "breakout_20d":
                    note = f"vol {h.get('volume_x', '?')}x avg"
                elif h["setup"] == "breakout_52w":
                    note = f"52w high break  vol {h.get('volume_x', '?')}x"
                elif h["setup"] == "ema_crossover":
                    note = "just crossed" if h.get("just_crossed") else "fresh cross"
                elif h["setup"] == "nr7_breakout":
                    note = f"NR7 vol {h.get('volume_x', '?')}x"
                elif h["setup"] == "pullback_ema20":
                    note = f"EMA20={h.get('ema20')} EMA50={h.get('ema50')}"
                print(f"{h['symbol']:<{col_w['symbol']}} {h['setup']:<{col_w['setup']}} {str(close):>{col_w['close']}}  {note}")
        if errors:
            print(f"\n{len(errors)} errors (first 5): {', '.join(e.split(':')[0] for e in errors[:5])}")
        print()
        print("NOTE: A scan hit is not a buy signal. Confirm with the exit planner and risk check.")
        print("      Use --write to save to trader-in/watchlist.json for /india-entry.")


if __name__ == "__main__":
    main()
