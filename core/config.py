#!/usr/bin/env python3
"""Central config loader. Reads trader-in/config.json (falls back to config.example.json).
Secrets (broker tokens) are never printed or logged.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge override into base, returning a new dict."""
    result = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = v
    return result


def load(path: str | Path | None = None) -> dict:
    """Load config. User config is merged on top of the example defaults."""
    example = ROOT / "trader-in" / "config.example.json"
    user = path or (ROOT / "trader-in" / "config.json")

    cfg: dict = {}
    if example.exists():
        with open(example, encoding="utf-8") as fh:
            raw = json.load(fh)
            cfg = {k: v for k, v in raw.items() if not k.startswith("_")}

    if Path(user).exists():
        with open(user, encoding="utf-8") as fh:
            override = json.load(fh)
        cfg = _deep_merge(cfg, {k: v for k, v in override.items() if not k.startswith("_")})

    return cfg


def account(cfg: dict) -> dict:
    return cfg.get("account", {})


def risk(cfg: dict) -> dict:
    return cfg.get("risk", {})


def fundamental(cfg: dict) -> dict:
    return cfg.get("fundamental", {})


def filters(cfg: dict) -> dict:
    return cfg.get("filters", {})


def strategy(cfg: dict) -> dict:
    return cfg.get("strategy", {})


def broker(cfg: dict) -> dict:
    b = dict(cfg.get("broker", {}))
    # never expose secrets in repr
    for secret in ("api_key", "api_secret", "access_token"):
        if b.get(secret):
            b[secret] = "***"
    return b


def __repr_safe(cfg: dict) -> str:
    safe = dict(cfg)
    if "broker" in safe:
        safe["broker"] = broker(safe)
    return json.dumps(safe, indent=2)
