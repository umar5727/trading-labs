#!/usr/bin/env python3
"""One-time setup: create all project folders and copy config.example.json -> config.json
if config.json does not already exist.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DIRS = [
    "trader-in",
    "trader-in/state",
    "data",
    "data/cache",
    "logs",
    "screens",
    "backtest",
    "journal",
    "core",
    "tools",
    "tests",
]


def main() -> None:
    print(f"Setting up IEITS in {ROOT}")
    for d in DIRS:
        (ROOT / d).mkdir(parents=True, exist_ok=True)
        print(f"  ✓ {d}/")

    example = ROOT / "trader-in" / "config.example.json"
    user = ROOT / "trader-in" / "config.json"
    if example.exists() and not user.exists():
        shutil.copy(example, user)
        print(f"  ✓ trader-in/config.json created from example")
    elif user.exists():
        print(f"  · trader-in/config.json already exists — not overwritten")
    else:
        print(f"  ! trader-in/config.example.json not found — run from the project root")

    print()
    print("Next steps:")
    print("  1. Edit trader-in/config.json — set budget_inr, adjust filters")
    print("  2. python tools/fundamental_screen.py  — build screened_universe.txt")
    print("  3. python tools/swing_scan.py          — daily swing setups")
    print("  4. python tools/journal_review.py      — weekly review")
    print()
    print("All good.")


if __name__ == "__main__":
    main()
