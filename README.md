# Indian Equity Intelligence & Trading System (IEITS)

Long-only swing and intraday trading bot for NSE equities.  
**Educational use only. Not financial advice. Capital at risk.**

## Stack
- Python 3.9+ — standard library for all data tools (no pip install needed for core)
- `pandas`, `numpy`, `requests` for the screening and backtesting layer
- SQLite for the trade journal
- Zerodha Kite API (optional) for live execution

## Folder layout
```
MyTradingBot/
  trader-in/            live input files (config, universe, plans, state)
  data/                 cached market data
  logs/                 daily run logs
  screens/              fundamental screener output
  backtest/             backtest results
  journal/              trade journal (SQLite)
  core/                 shared Python modules
  tools/                runnable scripts
  tests/                unit tests
```

## Quick start
```bash
python tools/setup_env.py                    # create trader-in/ and data/ folders
python tools/fundamental_screen.py           # build screened_universe.txt
python tools/swing_scan.py --date today      # daily swing setups
python tools/journal_review.py              # weekly review
```

## Configuration
Edit `trader-in/config.json`. Copy `trader-in/config.example.json` as a starting point.

## Phases
1. ✅ Scaffold and config
2. ⏳ Fundamental screening (debt, ROCE, exclusions)
3. ⏳ Swing strategy scanner (breakout, trend-follow, pullback)
4. ⏳ Trade journal and memory
5. ⏳ Backtesting
6. ⏳ Paper trading with Kite
7. ⏳ Live deployment
