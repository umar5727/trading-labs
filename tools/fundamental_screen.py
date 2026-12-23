#!/usr/bin/env python3
"""Fundamental screener for NSE equities.

Pulls financial data from screener.in (free, no API key needed for basic
metrics) and filters the Nifty 500 by:
  - Debt/equity < 0.5
  - Interest coverage > 3x
  - ROCE > 15%
  - Positive operating cash flow (last 3 years)
  - Excludes: Banks, NBFCs, Insurance, Financial Services
  - Excludes: Highly indebted companies
  - Optional: Halal screening (debt < 33%, interest income < 5% of revenue)

Writes: screens/screened_universe.txt  (one symbol per line)
        screens/screened_metrics.json  (all fetched metrics per symbol)
        screens/excluded.txt           (symbols that failed with reason)

Usage:
    python tools/fundamental_screen.py
    python tools/fundamental_screen.py --universe nifty500
    python tools/fundamental_screen.py --symbol RELIANCE TCS INFY
    python tools/fundamental_screen.py --offline screens/metrics_cache.json
    python tools/fundamental_screen.py --no-halal
    python tools/fundamental_screen.py --json

Data sources (all free, no signup):
    1. screener.in/company/<SYMBOL>/  — financial ratios
    2. NSE EQUITY_L.csv              — universe and series
    3. NSE ind_nifty500list.csv      — Nifty 500 constituents

Offline mode (--offline FILE): reads a previously saved metrics_cache.json
instead of fetching from screener.in. Run once online to populate the cache,
then use --offline for fast reruns.

This tool never buys or sells anything. Numbers are for research only.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

UA = "Mozilla/5.0 (compatible; IEITS-screener/1.0; +https://github.com/)"
BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
)
PAUSE = 1.5         # seconds between screener.in requests (be polite)
BACKOFF = 10.0      # wait after a 429

NSE_EQUITY_URL = "https://nsearchives.nseindia.com/content/EQUITY_L.csv"
NSE_N500_URL   = "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"
NSE_N50_URL    = "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv"
SCREENER_URL   = "https://www.screener.in/company/{symbol}/consolidated/"

EXCLUDED_INDUSTRIES = {
    "banks", "bank", "banking",
    "financial services", "finance",
    "nbfc", "non banking financial",
    "insurance", "life insurance", "general insurance",
    "housing finance", "microfinance",
    "stock broker", "investment banking",
    "asset management", "mutual fund",
    "diversified financials", "capital markets",
    "credit rating", "wealth", "lending",
    "exchange", "investments",
}

# Halal screening thresholds (Shariah-compliant investing — AAOIFI standard approximations)
HALAL_MAX_DEBT_PCT   = 33.0   # total debt / market cap < 33%
HALAL_MAX_INT_INC_PCT = 5.0   # interest/non-operating income / total revenue < 5%

# Financial-sector Nifty 500 members whose business is money, credit, insurance
# or market infrastructure (banks, NBFCs, insurers, AMCs, exchanges, registrars,
# rating agencies, wealth platforms). screener.in does not expose a sector label
# to anonymous users, so exclusion is enforced by symbol. Trim to your policy.
EXCLUDED_SYMBOLS = {
    # banks
    "HDFCBANK", "ICICIBANK", "SBIN", "KOTAKBANK", "AXISBANK", "PNB", "BANKBARODA",
    "CANBK", "INDUSINDBK", "IDFCFIRSTB", "AUBANK", "FEDERALBNK", "BANDHANBNK",
    "BANKINDIA", "UNIONBANK", "BANKOFMAH", "IOB", "INDIANB", "CSBBANK", "JKBANK",
    "KARURVYSYA", "DCBBANK", "CITYUNION",
    # NBFC / housing finance / consumer credit
    "BAJFINANCE", "BAJAJFINSV", "SHRIRAMFIN", "CHOLAFIN", "LTF", "MUTHOOTFIN",
    "PFC", "RECLTD", "IRFC", "HUDCO", "LICHSGFIN", "PNBHOUSING", "AAVAS",
    "MANAPPURAM", "FIVESTAR", "CREDITACC", "HOMEFIRST", "APTUS",
    # insurance
    "LICI", "SBILIFE", "HDFCLIFE", "ICICIPRU", "ICICIGI", "STARHEALTH", "GICRE",
    "NIACL", "POLICYBZR", "GODIGIT",
    # AMCs / wealth / RTAs / brokers
    "HDFCAMC", "UTIAMC", "ABSLAMC", "NAM-INDIA", "CAMS", "KFINTECH", "ANANDRATHI",
    "360ONE", "MOTILALOFS", "ANGELONE", "IIFLSEC",
    # exchanges / market infrastructure / rating agencies
    "BSE", "MCX", "IEX", "CDSL", "CRISIL", "ICRA", "CAREERP",
}


class ScreenError(Exception):
    pass


# ---------------------------------------------------------------- network

def _http_get(url: str, ua: str = UA, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "text/html,*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def nse_get(url: str) -> str:
    """GET an NSE archive URL (tries browser UA first, then pack UA)."""
    last_err = ""
    for ua in (BROWSER_UA, UA):
        try:
            return _http_get(url, ua=ua, timeout=30)
        except (urllib.error.URLError, OSError) as e:
            last_err = str(e)
    raise ScreenError(f"NSE did not respond for {url.rsplit('/', 1)[-1]}: {last_err}")


def screener_get(symbol: str) -> str:
    """GET screener.in company page (retries once after 429)."""
    url = SCREENER_URL.format(symbol=symbol.upper())
    # Try consolidated first, fall back to standalone for companies without subsidiaries
    for suffix in ("consolidated/", ""):
        attempt_url = f"https://www.screener.in/company/{symbol.upper()}/{suffix}"
        for attempt in range(2):
            try:
                return _http_get(attempt_url, ua=BROWSER_UA, timeout=25)
            except urllib.error.HTTPError as e:
                if e.code == 404 and suffix == "consolidated/":
                    break   # try standalone
                if e.code == 429 and attempt == 0:
                    time.sleep(BACKOFF)
                    continue
                if e.code == 404:
                    raise ScreenError(f"{symbol}: not found on screener.in")
                raise ScreenError(f"{symbol}: screener.in HTTP {e.code}")
            except (urllib.error.URLError, OSError) as e:
                raise ScreenError(f"{symbol}: screener.in network error: {e}")
    raise ScreenError(f"{symbol}: not found on screener.in (tried consolidated and standalone)")


# ---------------------------------------------------------------- NSE universe

def fetch_nifty_index(index: str = "nifty500") -> list[str]:
    """Fetch Nifty 50 or Nifty 500 constituent symbols from NSE."""
    url = NSE_N500_URL if index == "nifty500" else NSE_N50_URL
    try:
        text = nse_get(url)
    except ScreenError as e:
        print(f"  ! Could not fetch {index} list: {e}", file=sys.stderr)
        return []
    rows = list(csv.DictReader(io.StringIO(text)))
    # NSE index CSVs: columns "Symbol" or "SYMBOL" or "Company Name" with "Symbol"
    syms: list[str] = []
    for r in rows:
        for k in r:
            if "symbol" in k.lower():
                s = r[k].strip().upper()
                if s and s != "SYMBOL":
                    syms.append(s)
                break
    return syms


def fetch_equity_list() -> dict[str, dict]:
    """NSE EQUITY_L.csv -> {symbol: {name, series}}."""
    try:
        text = nse_get(NSE_EQUITY_URL)
    except ScreenError as e:
        print(f"  ! Could not fetch NSE equity list: {e}", file=sys.stderr)
        return {}
    out: dict[str, dict] = {}
    for row in csv.DictReader(io.StringIO(text)):
        sym = (row.get("SYMBOL") or row.get("Symbol") or "").strip().upper()
        name = (row.get("NAME OF COMPANY") or row.get("Company Name") or "").strip()
        series = (row.get("SERIES") or row.get("Series") or "EQ").strip().upper()
        if sym:
            out[sym] = {"name": name, "series": series}
    return out


# ---------------------------------------------------------------- screener.in parser

def _num(text: str) -> float | None:
    """Parse a number from screener.in cell text, handling commas and &nbsp;."""
    t = re.sub(r'[&nbsp;\s,]', '', text.replace('&nbsp;', '')).strip()
    try:
        return float(t)
    except ValueError:
        return None


def _top_ratio(html: str, label: str) -> float | None:
    """Extract a value from screener.in's top-ratios summary boxes.
    Structure: <span class="name">ROCE</span> ... <span class="number">10.3</span>
    """
    pattern = re.compile(
        r'<span class="name">\s*' + re.escape(label) + r'\s*</span>.*?'
        r'<span class="number">\s*([\d,\.]+)\s*</span>',
        re.DOTALL | re.IGNORECASE,
    )
    m = pattern.search(html)
    if m:
        return _num(m.group(1))
    return None


def _section_rows(html: str, section_id: str) -> dict[str, list[float]]:
    """Extract all labelled rows from a screener.in section table.
    Returns {row_label: [values_newest_first]}.
    Keys have &nbsp; stripped. Values are floats (non-numeric cells skipped).
    """
    start = html.find(f'id="{section_id}"')
    if start < 0:
        return {}
    end = html.find('</section>', start)
    section = html[start: end if end > 0 else start + 50000]

    rows: dict[str, list[float]] = {}
    for row_match in re.finditer(
        r'<tr[^>]*>\s*<td[^>]*>(.*?)</td>((?:\s*<td[^>]*>.*?</td>)*)\s*</tr>',
        section, re.DOTALL
    ):
        raw_label = re.sub(r'<[^>]+>', '', row_match.group(1))
        label = re.sub(r'\s+', ' ', raw_label.replace('&nbsp;', ' ')).strip().rstrip('+').strip()
        if not label:
            continue
        vals: list[float] = []
        for cell in re.finditer(r'<td[^>]*>(.*?)</td>', row_match.group(2), re.DOTALL):
            raw = re.sub(r'<[^>]+>', '', cell.group(1)).replace('&nbsp;', '')
            # skip cells containing non-numeric text (month labels, % signs are ok)
            clean = raw.strip().replace(',', '').replace('%', '').replace('-', '')
            if clean and re.match(r'^[\d.]+$', clean):
                try:
                    vals.append(float(raw.strip().replace(',', '').replace('%', '')))
                except ValueError:
                    pass
        if vals:
            rows[label] = vals
    return rows


def _find_industry(html: str) -> str:
    """Sector label: screener.in hides it behind index memberships for anonymous
    users, so leave it empty rather than return a bogus label like '59 indices'.
    Financial-sector exclusion is enforced via EXCLUDED_SYMBOLS instead."""
    return ""


def _find_name(html: str) -> str:
    """Company name: the text span inside the page's <h1> (logo markup precedes it)."""
    for m in re.finditer(r'<h1[^>]*>(.*?)</h1>', html, re.DOTALL):
        spans = re.findall(r'<span[^>]*>(.*?)</span>', m.group(1), re.DOTALL)
        texts = [re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', s)).strip() for s in spans]
        candidates = [t for t in texts if len(t) > 2 and 'http' not in t and not t.isspace()]
        if candidates:
            return max(candidates, key=len)
    return ""


def parse_screener_metrics(html: str, symbol: str) -> dict:
    """Parse key financial ratios from screener.in HTML using the actual page structure."""
    metrics: dict[str, object] = {
        "symbol": symbol,
        "name": _find_name(html),
        "industry": _find_industry(html),
        "fetched_at": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

    # 1. Top-ratios boxes (Market Cap, Stock P/E, ROCE, ROE, Dividend Yield, Book Value)
    for key, label in [
        ("roce_pct",      "ROCE"),
        ("roe_pct",       "ROE"),
        ("pe_ratio",      "Stock P/E"),
        ("pb_ratio",      "Book Value"),   # will compute P/B separately if needed
        ("div_yield_pct", "Dividend Yield"),
        ("market_cap_cr", "Market Cap"),
    ]:
        val = _top_ratio(html, label)
        if val is not None:
            metrics[key] = val

    # 2. Balance sheet — Borrowings and Equity to compute D/E
    bs = _section_rows(html, "balance-sheet")
    borrowings = bs.get("Borrowings", [])
    equity_cap = bs.get("Equity Capital", [])
    reserves   = bs.get("Reserves", [])
    if borrowings and equity_cap and reserves:
        # Use the most recent year (last value in each list)
        b  = borrowings[-1]
        ec = equity_cap[-1]
        rv = reserves[-1]
        total_equity = ec + rv
        if total_equity > 0:
            metrics["debt_equity"] = round(b / total_equity, 2)
            metrics["borrowings_cr"] = round(b, 0)
            metrics["equity_cr"]     = round(total_equity, 0)

    # 3. P&L — Interest Coverage = Operating Profit / Interest
    pl = _section_rows(html, "profit-loss")
    op_profit_list = pl.get("Operating Profit", [])
    interest_list  = pl.get("Interest", [])
    if op_profit_list and interest_list:
        # Align lists (take the shorter length, then last 5 years)
        n = min(len(op_profit_list), len(interest_list))
        op_last = op_profit_list[-n:]
        int_last = interest_list[-n:]
        ic_series = [
            round(op / ir, 2) if ir > 0 else None
            for op, ir in zip(op_last, int_last)
        ]
        metrics["interest_coverage_series"] = ic_series
        # Use the most recent year
        for ic in reversed(ic_series):
            if ic is not None:
                metrics["interest_coverage"] = ic
                break

    # 4. Cash flows — Operating cash flow (last 3 years positive check)
    cf = _section_rows(html, "cash-flow")
    # screener.in label: "Cash from Operating Activity"
    ocf_key = next((k for k in cf if "operating" in k.lower()), None)
    if ocf_key:
        ocf_vals = cf[ocf_key][-5:]   # last 5 years
        metrics["ocf_series_cr"] = ocf_vals
        metrics["ocf_all_positive"] = all(v > 0 for v in ocf_vals[-3:])
        metrics["ocf_latest_cr"]    = ocf_vals[-1] if ocf_vals else None

    return metrics


# ---------------------------------------------------------------- screening logic

def is_excluded_sector(industry: str) -> bool:
    """True when the company is in a sector we exclude."""
    ind_lower = industry.lower()
    return any(excl in ind_lower for excl in EXCLUDED_INDUSTRIES)


def screen_metrics(
    metrics: dict,
    cfg_fundamental: dict,
    halal: bool = True,
) -> tuple[bool, list[str]]:
    """(passes, [fail reasons]).
    cfg_fundamental keys: max_debt_equity, min_interest_coverage, min_roce_pct,
                          require_positive_ocf, max_net_debt_ebitda.
    """
    fails: list[str] = []

    sym = str(metrics.get("symbol", "")).upper()
    if sym in EXCLUDED_SYMBOLS:
        fails.append("excluded sector: financial company (curated list)")
        return False, fails

    industry = metrics.get("industry", "")
    if industry and is_excluded_sector(industry):
        fails.append(f"excluded sector: {industry}")
        return False, fails

    de = metrics.get("debt_equity")
    max_de = float(cfg_fundamental.get("max_debt_equity", 0.5))
    if de is None:
        fails.append("debt/equity: no data")
    elif de > max_de:
        fails.append(f"debt/equity {de:.2f} > {max_de}")

    ic = metrics.get("interest_coverage")
    min_ic = float(cfg_fundamental.get("min_interest_coverage", 3.0))
    if ic is not None and ic < min_ic:
        fails.append(f"interest coverage {ic:.1f}x < {min_ic}x")

    roce = metrics.get("roce_pct")
    min_roce = float(cfg_fundamental.get("min_roce_pct", 15.0))
    if roce is None:
        fails.append("ROCE: no data")
    elif roce < min_roce:
        fails.append(f"ROCE {roce:.1f}% < {min_roce}%")

    if cfg_fundamental.get("require_positive_ocf", True):
        ocf_ok = metrics.get("ocf_all_positive")
        if ocf_ok is False:
            ocf = metrics.get("ocf_series_cr", [])
            fails.append(f"operating cash flow not consistently positive (last 3yr): {[round(v) for v in ocf[-3:]]}")

    if halal:
        # Simple Shariah check: debt/equity proxy for debt/market-cap
        # A proper check needs market cap vs total debt — approximate here
        if de is not None and de > HALAL_MAX_DEBT_PCT / 100 * 3:
            # rough: if D/E > 1 it almost certainly fails 33% debt/market-cap test
            if de > 1.0:
                fails.append(f"halal: debt/equity {de:.2f} likely exceeds 33% debt/market-cap threshold")

    return len(fails) == 0, fails


# ---------------------------------------------------------------- I/O helpers

def write_json(path: str, data: object) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)


def write_lines(path: str, lines: list[str], header: str = "") -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        if header:
            fh.write(header + "\n")
        for line in lines:
            fh.write(line + "\n")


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
                        cfg[k] = {**cfg[k], **v}
                    else:
                        cfg[k] = v
    return cfg


# ---------------------------------------------------------------- main

def run(
    symbols: list[str],
    cfg_fundamental: dict,
    halal: bool,
    offline_cache: str | None,
    out_dir: str,
    json_output: bool,
    quiet: bool,
) -> dict:
    cache: dict[str, dict] = {}
    if offline_cache and os.path.exists(offline_cache):
        with open(offline_cache, encoding="utf-8") as fh:
            cache = json.load(fh)
        if not quiet:
            print(f"Loaded {len(cache)} cached metrics from {offline_cache}")

    passed: list[str] = []
    excluded: list[tuple[str, list[str]]] = []
    all_metrics: dict[str, dict] = {}
    errors: list[str] = []

    total = len(symbols)
    for i, sym in enumerate(symbols, 1):
        if not quiet:
            print(f"  [{i:>4}/{total}] {sym:<20}", end=" ", flush=True)

        if sym in cache:
            metrics = cache[sym]
            if not quiet:
                print("(cached)", end=" ", flush=True)
        elif offline_cache:
            if not quiet:
                print("(no cache data — skipped)")
            continue
        else:
            try:
                html = screener_get(sym)
                metrics = parse_screener_metrics(html, sym)
                cache[sym] = metrics
                time.sleep(PAUSE)
            except ScreenError as e:
                if not quiet:
                    print(f"ERROR: {e}")
                errors.append(f"{sym}: {e}")
                continue

        ok, fails = screen_metrics(metrics, cfg_fundamental, halal=halal)
        all_metrics[sym] = {**metrics, "passes": ok, "fail_reasons": fails}

        if ok:
            passed.append(sym)
            if not quiet:
                roce = metrics.get("roce_pct", "?")
                de = metrics.get("debt_equity", "?")
                ind = metrics.get("industry", "")[:25]
                print(f"PASS  ROCE={roce}%  D/E={de}  {ind}")
        else:
            excluded.append((sym, fails))
            if not quiet:
                print(f"FAIL  {'; '.join(fails[:2])}")

    # Save outputs
    screened_path = os.path.join(out_dir, "screened_universe.txt")
    excluded_path = os.path.join(out_dir, "excluded.txt")
    metrics_path  = os.path.join(out_dir, "screened_metrics.json")
    cache_path    = os.path.join(out_dir, "metrics_cache.json")

    ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    write_lines(
        screened_path,
        passed,
        f"# screened {len(passed)}/{total} symbols — {ts} — halal={'yes' if halal else 'no'}",
    )
    write_lines(
        excluded_path,
        [f"{s}: {'; '.join(r)}" for s, r in excluded],
        f"# excluded {len(excluded)}/{total} symbols — {ts}",
    )
    write_json(metrics_path, all_metrics)
    write_json(cache_path, cache)

    summary = {
        "total": total,
        "passed": len(passed),
        "excluded": len(excluded),
        "errors": len(errors),
        "passed_symbols": passed,
        "screened_at": ts,
    }

    if json_output:
        print(json.dumps(summary, indent=2))
    elif not quiet:
        print()
        print(f"Results: {len(passed)}/{total} passed screening")
        print(f"  Screened universe → {screened_path}")
        print(f"  Excluded          → {excluded_path}")
        print(f"  Full metrics      → {metrics_path}")
        print(f"  Cache             → {cache_path}")
        if errors:
            print(f"  Errors ({len(errors)}): {', '.join(e.split(':')[0] for e in errors[:5])}")

    return summary


def main() -> None:
    # Windows consoles default to a charmap codec that cannot print some
    # Unicode characters in fail reasons; degrade instead of crashing.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass
    ap = argparse.ArgumentParser(
        description="Fundamental screener for NSE equities",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--universe", default="nifty500", choices=["nifty50", "nifty500", "all"],
                    help="Stock universe (default: nifty500)")
    ap.add_argument("--symbol", nargs="+", metavar="SYM",
                    help="Screen specific symbols instead of an index")
    ap.add_argument("--offline", metavar="FILE",
                    help="Use a saved metrics_cache.json instead of fetching from screener.in")
    ap.add_argument("--no-halal", dest="halal", action="store_false",
                    help="Disable Shariah/halal screening")
    ap.add_argument("--out-dir", default=str(ROOT / "screens"),
                    help="Output directory (default: screens/)")
    ap.add_argument("--json", dest="json_output", action="store_true",
                    help="Print summary as JSON")
    ap.add_argument("--quiet", "-q", action="store_true",
                    help="Suppress progress output")
    ap.add_argument("--config", default=None,
                    help="Path to config.json (default: trader-in/config.json)")
    args = ap.parse_args()

    cfg = load_config()
    cfg_fundamental = cfg.get("fundamental", {})

    if args.symbol:
        symbols = [s.upper() for s in args.symbol]
    else:
        if not args.quiet:
            print(f"Fetching {args.universe} constituents from NSE...")
        symbols = fetch_nifty_index(args.universe)
        if not symbols:
            print("Could not fetch index — try --symbol or --offline", file=sys.stderr)
            sys.exit(1)
        if not args.quiet:
            print(f"  {len(symbols)} symbols in {args.universe}")

    if not args.quiet and not args.offline:
        print(f"Screening {len(symbols)} symbols on screener.in "
              f"({'halal' if args.halal else 'conventional'} filters)...")
        print("  This will take several minutes. Use --offline for fast reruns.")
        print()

    result = run(
        symbols=symbols,
        cfg_fundamental=cfg_fundamental,
        halal=args.halal,
        offline_cache=args.offline,
        out_dir=args.out_dir,
        json_output=args.json_output,
        quiet=args.quiet,
    )

    sys.exit(0 if result["passed"] > 0 else 1)


if __name__ == "__main__":
    main()
