import type { AppState } from './types'

// Deterministic equity curve — realistic paper account from ₹25,000 starting balance
function buildEquityCurve(days: number, seed = 42) {
  let eq = 25000
  let rng = seed
  const next = () => { rng = (rng * 1664525 + 1013904223) & 0xffffffff; return (rng >>> 0) / 0xffffffff }
  return Array.from({ length: days }, (_, i) => {
    const change = (next() - 0.46) * 180   // slight positive drift
    eq = Math.max(23000, eq + change)
    return { time: Date.now() / 1000 - (days - 1 - i) * 86400, equity: Math.round(eq) }
  })
}

export const MOCK_STATE: AppState = {
  mode: 'PAPER',
  connected: false,
  last_scan: new Date(Date.now() - 25 * 60 * 1000).toISOString(),

  kpis: {
    equity: 26340,
    balance: 25920,
    today_pnl: 420,
    today_pnl_pct: 1.62,
    win_rate_pct: 58.3,
    profit_factor: 1.74,
    trades: 12,
    wins: 7,
    losses: 5,
    avg_pnl_inr: 113,
    total_pnl_inr: 1340,
    drawdown_pct: 2.1,
    dd_limit_pct: 8,
    best_setup: 'breakout_20d',
    worst_hour: 9,
  },

  signals: [
    {
      symbol: 'SUNPHARMA', exchange: 'NSE', setup: 'breakout_52w',
      label: '52-week closing-high breakout', close: 2170.80,
      scanned_at: new Date(Date.now() - 18 * 60 * 1000).toISOString(),
      volume_x: 3.46, prior_52w_high: 2148.5,
    },
    {
      symbol: 'BAJFINANCE', exchange: 'NSE', setup: 'pullback_ema20',
      label: 'Pullback to EMA20 in uptrend, reclaimed', close: 1088.0,
      scanned_at: new Date(Date.now() - 22 * 60 * 1000).toISOString(),
      ema20: 1081.93, ema50: 1058.5,
    },
    {
      symbol: 'NESTLEIND', exchange: 'NSE', setup: 'pullback_ema20',
      label: 'Pullback to EMA20 in uptrend, reclaimed', close: 1318.10,
      scanned_at: new Date(Date.now() - 22 * 60 * 1000).toISOString(),
      ema20: 1298.17, ema50: 1303.18,
    },
    {
      symbol: 'TCS', exchange: 'NSE', setup: 'breakout_20d',
      label: '20-day closing-high breakout', close: 4215.0,
      scanned_at: new Date(Date.now() - 30 * 60 * 1000).toISOString(),
      volume_x: 2.1, prior_high: 4190.0,
    },
    {
      symbol: 'DRREDDY', exchange: 'NSE', setup: 'ema_crossover',
      label: 'EMA20/EMA50 crossover', close: 1342.5,
      scanned_at: new Date(Date.now() - 35 * 60 * 1000).toISOString(),
      ema20: 1338.4, ema50: 1335.1, just_crossed: true,
    },
  ],

  trades: [
    {
      id: 't1', symbol: 'TCS', exchange: 'NSE', setup: 'breakout_20d',
      entry_price: 4015.0, exit_price: 4190.0, stop_loss: 3960.0, target: 4190.0,
      volume: 3, pnl_inr: 525, pnl_pct: 4.36,
      outcome: 'tp', sector: 'IT',
      entry_time: new Date(Date.now() - 12 * 86400 * 1000).toISOString(),
      exit_time:  new Date(Date.now() - 9  * 86400 * 1000).toISOString(),
      holding_days: 3, market_regime: 'bullish',
      notes: 'Clean breakout with 2.1× volume. Held 3 days.',
    },
    {
      id: 't2', symbol: 'INFY', exchange: 'NSE', setup: 'ema_crossover',
      entry_price: 1820.0, exit_price: 1780.0, stop_loss: 1780.0, target: 1920.0,
      volume: 5, pnl_inr: -200, pnl_pct: -2.2,
      outcome: 'sl', sector: 'IT',
      entry_time: new Date(Date.now() - 10 * 86400 * 1000).toISOString(),
      exit_time:  new Date(Date.now() - 8  * 86400 * 1000).toISOString(),
      holding_days: 2, market_regime: 'sideways',
      notes: 'Failed crossover — market turned sideways.',
    },
    {
      id: 't3', symbol: 'NESTLEIND', exchange: 'NSE', setup: 'pullback_ema20',
      entry_price: 1290.0, exit_price: 1358.0, stop_loss: 1265.0, target: 1360.0,
      volume: 6, pnl_inr: 408, pnl_pct: 5.27,
      outcome: 'tp', sector: 'FMCG',
      entry_time: new Date(Date.now() - 8 * 86400 * 1000).toISOString(),
      exit_time:  new Date(Date.now() - 4 * 86400 * 1000).toISOString(),
      holding_days: 4, market_regime: 'bullish',
      notes: 'Perfect pullback to EMA20 in strong trend.',
    },
    {
      id: 't4', symbol: 'SUNPHARMA', exchange: 'NSE', setup: 'breakout_52w',
      entry_price: 2050.0, exit_price: 2010.0, stop_loss: 2010.0, target: 2200.0,
      volume: 4, pnl_inr: -160, pnl_pct: -1.95,
      outcome: 'sl', sector: 'Pharma',
      entry_time: new Date(Date.now() - 7 * 86400 * 1000).toISOString(),
      exit_time:  new Date(Date.now() - 6 * 86400 * 1000).toISOString(),
      holding_days: 1, market_regime: 'bearish',
      notes: 'False breakout. Stopped out quickly.',
    },
    {
      id: 't5', symbol: 'DRREDDY', exchange: 'NSE', setup: 'nr7_breakout',
      entry_price: 1295.0, exit_price: 1345.0, stop_loss: 1270.0, target: 1345.0,
      volume: 6, pnl_inr: 300, pnl_pct: 3.86,
      outcome: 'tp', sector: 'Pharma',
      entry_time: new Date(Date.now() - 5 * 86400 * 1000).toISOString(),
      exit_time:  new Date(Date.now() - 3 * 86400 * 1000).toISOString(),
      holding_days: 2, market_regime: 'bullish',
    },
    {
      id: 't6', symbol: 'ASIANPAINT', exchange: 'NSE', setup: 'pullback_ema20',
      entry_price: 2380.0, exit_price: 2510.0, stop_loss: 2320.0, target: 2510.0,
      volume: 2, pnl_inr: 260, pnl_pct: 5.46,
      outcome: 'tp', sector: 'Paints',
      entry_time: new Date(Date.now() - 4 * 86400 * 1000).toISOString(),
      exit_time:  new Date(Date.now() - 1 * 86400 * 1000).toISOString(),
      holding_days: 3, market_regime: 'bullish',
    },
  ],

  screened: [
    { symbol: 'TCS',       name: 'Tata Consultancy Services', industry: 'IT',
      roce_pct: 63.0,  debt_equity: 0.10, interest_coverage: 45.2, roe_pct: 52.1, pe_ratio: 28.4, market_cap_cr: 1480000, ocf_latest_cr: 44000, passes: true,  fail_reasons: [] },
    { symbol: 'INFY',      name: 'Infosys',                   industry: 'IT',
      roce_pct: 40.0,  debt_equity: 0.09, interest_coverage: 38.5, roe_pct: 32.8, pe_ratio: 23.1, market_cap_cr: 760000,  ocf_latest_cr: 22000, passes: true,  fail_reasons: [] },
    { symbol: 'NESTLEIND', name: 'Nestle India',              industry: 'FMCG',
      roce_pct: 85.3,  debt_equity: 0.08, interest_coverage: 92.1, roe_pct: 110.0, pe_ratio: 62.0, market_cap_cr: 125000, ocf_latest_cr: 2800,  passes: true,  fail_reasons: [] },
    { symbol: 'SUNPHARMA', name: 'Sun Pharmaceutical',        industry: 'Pharma',
      roce_pct: 20.5,  debt_equity: 0.04, interest_coverage: 18.3, roe_pct: 16.2, pe_ratio: 42.0, market_cap_cr: 520000,  ocf_latest_cr: 9500,  passes: true,  fail_reasons: [] },
    { symbol: 'DRREDDY',   name: 'Dr Reddy\'s Laboratories',  industry: 'Pharma',
      roce_pct: 22.1,  debt_equity: 0.07, interest_coverage: 21.0, roe_pct: 18.4, pe_ratio: 18.5, market_cap_cr: 88000,   ocf_latest_cr: 5200,  passes: true,  fail_reasons: [] },
    { symbol: 'ASIANPAINT',name: 'Asian Paints',              industry: 'Paints',
      roce_pct: 26.3,  debt_equity: 0.21, interest_coverage: 24.5, roe_pct: 29.8, pe_ratio: 55.0, market_cap_cr: 230000,  ocf_latest_cr: 3900,  passes: true,  fail_reasons: [] },
    { symbol: 'PIIND',     name: 'PI Industries',             industry: 'Agrochem',
      roce_pct: 19.4,  debt_equity: 0.11, interest_coverage: 17.2, roe_pct: 15.8, pe_ratio: 32.0, market_cap_cr: 48000,   ocf_latest_cr: 950,   passes: true,  fail_reasons: [] },
    { symbol: 'RELAXO',    name: 'Relaxo Footwears',          industry: 'Footwear',
      roce_pct: 16.2,  debt_equity: 0.18, interest_coverage: 12.1, roe_pct: 13.4, pe_ratio: 38.0, market_cap_cr: 10200,   ocf_latest_cr: 220,   passes: true,  fail_reasons: [] },
    { symbol: 'RELIANCE',  name: 'Reliance Industries',       industry: 'Oil & Gas',
      roce_pct: 10.3,  debt_equity: 0.44, interest_coverage: 6.5,  roe_pct: 8.9,  pe_ratio: 20.5, market_cap_cr: 1686000, ocf_latest_cr: 192113,passes: false, fail_reasons: ['ROCE 10.3% < 15.0%'] },
    { symbol: 'HDFCBANK',  name: 'HDFC Bank',                 industry: 'Banks',
      roce_pct: 7.0,   debt_equity: 0,    interest_coverage: 0,    roe_pct: 15.1, pe_ratio: 18.2, market_cap_cr: 1200000, ocf_latest_cr: 0,     passes: false, fail_reasons: ['excluded sector: Banks'] },
    { symbol: 'TITAN',     name: 'Titan Company',             industry: 'Jewellery',
      roce_pct: 23.5,  debt_equity: 1.51, interest_coverage: 8.4,  roe_pct: 32.0, pe_ratio: 88.0, market_cap_cr: 282000,  ocf_latest_cr: 5590,  passes: false, fail_reasons: ['debt/equity 1.51 > 0.5'] },
    { symbol: 'ASTERDM',   name: 'Aster DM Healthcare',       industry: 'Healthcare',
      roce_pct: 11.6,  debt_equity: 0.76, interest_coverage: 3.1,  roe_pct: 6.2,  pe_ratio: 42.0, market_cap_cr: 15000,   ocf_latest_cr: 480,   passes: false, fail_reasons: ['debt/equity 0.76 > 0.5', 'ROCE 11.6% < 15.0%'] },
  ],

  equity_curve: buildEquityCurve(45),
  positions: [],
  last_daily_run: null,
}
