#!/usr/bin/env python3
"""NSE trading calendar helpers: holidays, session times, IST utilities.
Standard library only. Shared by all tools in the pack.
"""
from __future__ import annotations

import datetime
import json
import os
import time
import urllib.error
import urllib.request

IST_OFFSET = datetime.timedelta(hours=5, minutes=30)
EPOCH = datetime.datetime(1970, 1, 1)
OPEN = datetime.time(9, 15)
CLOSE_NORMAL = datetime.time(15, 30)
CLOSE_CAS = datetime.time(15, 15)       # F&O stocks: closing auction starts at 15:15
CAS_START = datetime.date(2026, 8, 3)   # CAS session started for F&O stocks

BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
)
HOLIDAY_URL = "https://www.nseindia.com/api/holiday-master?type=trading"
COOKIE_PAGE = "https://www.nseindia.com/companies-listing/corporate-filings-insider-trading"
HOLIDAY_MAX_AGE_DAYS = 7

# NSE capital-market holidays 2026 (built-in fallback)
_HOLIDAYS_2026: dict[str, str] = {
    "2026-01-15": "Municipal Corporation Election",
    "2026-01-26": "Republic Day",
    "2026-02-15": "Mahashivratri",
    "2026-03-03": "Holi",
    "2026-03-21": "Id-Ul-Fitr",
    "2026-03-26": "Shri Ram Navami",
    "2026-03-31": "Shri Mahavir Jayanti",
    "2026-04-03": "Good Friday",
    "2026-04-14": "Dr. Baba Saheb Ambedkar Jayanti",
    "2026-05-01": "Maharashtra Day",
    "2026-05-28": "Bakri Id",
    "2026-06-26": "Muharram",
    "2026-08-15": "Independence Day",
    "2026-09-14": "Ganesh Chaturthi",
    "2026-10-02": "Mahatma Gandhi Jayanti",
    "2026-10-20": "Dussehra",
    "2026-11-08": "Diwali Laxmi Pujan",
    "2026-11-10": "Diwali-Balipratipada",
    "2026-11-24": "Prakash Gurpurb Sri Guru Nanak Dev",
    "2026-12-25": "Christmas",
}

_holidays: dict[str, str] = dict(_HOLIDAYS_2026)
_known_years: set[int] = {2026}


# ---------------------------------------------------------------- IST time helpers

def utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0, tzinfo=None)


def to_ist(utc: datetime.datetime) -> datetime.datetime:
    return utc.replace(tzinfo=None) + IST_OFFSET


def ist_now() -> datetime.datetime:
    return to_ist(utc_now())


def ist_to_utc(ist: datetime.datetime) -> datetime.datetime:
    return ist.replace(tzinfo=None) - IST_OFFSET


def ts_to_ist(ts: int | float) -> datetime.datetime:
    return EPOCH + datetime.timedelta(seconds=int(ts)) + IST_OFFSET


def date_ist() -> datetime.date:
    return to_ist(utc_now()).date()


# ---------------------------------------------------------------- holiday list

def _parse_nse_holidays(doc: dict | list) -> dict[str, str]:
    """NSE holiday-master JSON -> {YYYY-MM-DD: name}."""
    out: dict[str, str] = {}
    items = doc
    if isinstance(doc, dict):
        items = doc.get("CM") or doc.get("holidays") or []
    if isinstance(items, dict):
        items = [{"date": k, "name": v} for k, v in items.items()]
    for it in items or []:
        raw = ""
        name = "NSE trading holiday"
        if isinstance(it, str):
            raw = it
        elif isinstance(it, dict):
            raw = it.get("tradingDate") or it.get("date") or ""
            name = it.get("description") or it.get("name") or name
        for fmt in ("%d-%b-%Y", "%Y-%m-%d"):
            try:
                d = datetime.datetime.strptime(raw.strip(), fmt).date().isoformat()
                out[d] = name
                break
            except ValueError:
                pass
    return out


def _fetch_nse_holidays() -> dict[str, str]:
    """Fetch the live holiday list from NSE (needs a cookie first)."""
    import http.cookiejar
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    hdr = {"User-Agent": BROWSER_UA, "Accept": "text/html"}
    try:
        opener.open(urllib.request.Request(COOKIE_PAGE, headers=hdr), timeout=15).read()
    except urllib.error.HTTPError:
        pass
    time.sleep(1.0)
    req = urllib.request.Request(
        HOLIDAY_URL,
        headers={**hdr, "Accept": "application/json", "Referer": "https://www.nseindia.com/"},
    )
    with opener.open(req, timeout=20) as r:
        return _parse_nse_holidays(json.loads(r.read().decode("utf-8", "replace")))


def load_holidays(cache_path: str = "trader-in/holidays.json", fetch: bool = True) -> str:
    """Merge cached and (optionally) live NSE holidays into the global table.
    Returns a warning string or empty string.
    """
    global _holidays, _known_years
    cached: dict[str, str] = {}
    cache_age_days = None
    if cache_path and os.path.exists(cache_path):
        try:
            with open(cache_path, encoding="utf-8") as fh:
                cached = _parse_nse_holidays(json.load(fh))
            age_s = time.time() - os.path.getmtime(cache_path)
            cache_age_days = age_s / 86400
        except (OSError, ValueError):
            cached = {}

    if fetch and (not cached or cache_age_days is None or cache_age_days > HOLIDAY_MAX_AGE_DAYS):
        try:
            live = _fetch_nse_holidays()
            if live:
                cached = live
                if cache_path:
                    os.makedirs(os.path.dirname(cache_path) or ".", exist_ok=True)
                    with open(cache_path, "w", encoding="utf-8") as fh:
                        json.dump({"source": HOLIDAY_URL, "holidays": live}, fh, indent=2)
        except Exception:
            pass

    _holidays.update(cached)
    for d in cached:
        _known_years.add(int(d[:4]))
    return ""


def is_trading_day(d: datetime.date) -> tuple[bool, str]:
    """(is_trading, reason_if_not)."""
    if d.weekday() >= 5:
        return False, "weekend"
    name = _holidays.get(d.isoformat())
    if name:
        return False, f"NSE holiday: {name}"
    return True, ""


def next_trading_day(d: datetime.date | None = None) -> datetime.date:
    d = (d or date_ist()) + datetime.timedelta(days=1)
    for _ in range(15):
        if is_trading_day(d)[0]:
            return d
        d += datetime.timedelta(days=1)
    raise RuntimeError("no trading day found in the next 15 days")


# ---------------------------------------------------------------- session rules

def session_rules(cas: bool | None, day: datetime.date) -> dict:
    """Session timing for one stock on one day.
    cas=True: F&O stock (closing auction at 15:15).
    cas=None: unknown — use the stricter CAS rules.
    cas=False: non-CAS stock, trades to 15:30.
    """
    strict = cas is not False and day >= CAS_START
    return {
        "open": "09:15",
        "close": "15:15" if strict else "15:30",
        "square_off": "15:12" if strict else "15:25",
        "flat_by_default": "15:00" if strict else "15:10",
        "no_entries_after": "14:45",
        "bars_5m": 72 if strict else 75,
        "cas": cas,
        "strict": strict,
    }


def market_open_now() -> bool:
    """True during the continuous trading session (9:15–15:30 IST on trading days)."""
    now_ist = ist_now()
    ok, _ = is_trading_day(now_ist.date())
    if not ok:
        return False
    t = now_ist.time()
    return OPEN <= t < CLOSE_NORMAL
