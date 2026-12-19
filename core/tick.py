#!/usr/bin/env python3
"""NSE tick-size arithmetic and Indian charge calculations.
Standard library only. All money in Decimal for exact paise arithmetic.
"""
from __future__ import annotations

import math
from decimal import Decimal, ROUND_FLOOR, ROUND_CEILING, ROUND_HALF_UP, InvalidOperation

PAISA = Decimal("0.01")


def D(x: object) -> Decimal:
    if isinstance(x, Decimal):
        return x
    if isinstance(x, float):
        return Decimal(repr(x))
    try:
        return Decimal(str(x).strip().lstrip("₹").replace(",", "").strip())
    except InvalidOperation as exc:
        raise ValueError(f"not a number: {x!r}") from exc


def tick_size(price: float | Decimal) -> Decimal:
    """NSE equity tick by price band (from April 15 2025; NSE reviews monthly)."""
    p = D(price)
    if p < 250:
        return Decimal("0.01")
    if p < 1000:
        return Decimal("0.05")
    if p < 5000:
        return Decimal("0.10")
    if p < 10000:
        return Decimal("0.50")
    if p < 20000:
        return Decimal("1.00")
    return Decimal("5.00")


def round_tick(price: float | Decimal, mode: str = "nearest", tick: Decimal | None = None) -> Decimal:
    """Round a price to the NSE tick grid. mode: 'nearest', 'down', 'up'."""
    p = D(price)
    t = tick if tick is not None else tick_size(p)
    rounding = {"nearest": ROUND_HALF_UP, "down": ROUND_FLOOR, "up": ROUND_CEILING}[mode]
    return ((p / t).quantize(Decimal("1"), rounding=rounding) * t).quantize(PAISA)


def inr(x: float | Decimal) -> str:
    """Format as ₹1,23,456.78 (Indian digit grouping)."""
    v = D(x).quantize(PAISA, rounding=ROUND_HALF_UP)
    sign = "-" if v < 0 else ""
    whole, frac = f"{abs(v):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts: list[str] = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return f"{sign}₹{whole}.{frac}"


def lot_size(
    equity: float,
    risk_pct: float,
    entry: float,
    stop: float,
    contract_size: float = 1.0,
) -> tuple[int, float]:
    """Whole shares that risk risk_pct% of equity between entry and stop.
    Returns (shares, actual_risk_inr). shares=0 when risk per share is 0 or negative.
    """
    dist = abs(entry - stop)
    if dist <= 0 or equity <= 0 or risk_pct <= 0:
        return 0, 0.0
    risk_inr = equity * risk_pct / 100.0
    risk_per_share = dist * contract_size
    raw = risk_inr / risk_per_share
    shares = max(0, math.floor(raw))
    return shares, round(shares * risk_per_share, 2)


def charges_zerodha(
    buy_value: float,
    sell_value: float,
    product: str = "CNC",
    exchange: str = "NSE",
) -> dict[str, float]:
    """Round-trip charges for a Zerodha trade (as of October 2026).
    product: 'MIS' (intraday) or 'CNC' (delivery).
    """
    intraday = product.upper() == "MIS"
    turnover = buy_value + sell_value
    brokerage = (
        sum(min(20.0, 0.0003 * v) for v in (buy_value, sell_value) if v > 0)
        if intraday
        else 0.0
    )
    stt = 0.00025 * sell_value if intraday else 0.001 * turnover
    exch_fee = (0.0000375 if exchange.upper() == "BSE" else 0.0000297) * turnover
    sebi = 0.000001 * turnover
    stamp = (0.00003 if intraday else 0.00015) * buy_value
    gst = 0.18 * (brokerage + exch_fee + sebi)
    parts = {
        "brokerage": brokerage,
        "stt": stt,
        "exchange": exch_fee,
        "sebi": sebi,
        "stamp": stamp,
        "gst": gst,
    }
    out = {k: round(v, 2) for k, v in parts.items()}
    out["total"] = round(sum(parts.values()), 2)
    return out
