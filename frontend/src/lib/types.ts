export interface KPIs {
  equity: number
  balance: number
  today_pnl: number
  today_pnl_pct: number
  win_rate_pct: number
  profit_factor: number
  trades: number
  wins: number
  losses: number
  avg_pnl_inr: number
  total_pnl_inr: number
  drawdown_pct: number
  dd_limit_pct: number
  best_setup: string | null
  worst_hour: number | null
}

export interface Signal {
  symbol: string
  exchange: string
  setup: string
  label: string
  close: number
  scanned_at: string
  volume_x?: number
  ema20?: number
  ema50?: number
  prior_high?: number
  prior_52w_high?: number
  just_crossed?: boolean
}

export interface Trade {
  id: string
  symbol: string
  exchange: string
  setup: string
  entry_price: number
  exit_price: number
  stop_loss: number
  target: number
  volume: number
  pnl_inr: number
  pnl_pct: number
  outcome: 'tp' | 'sl' | 'manual' | 'timeout'
  entry_time: string
  exit_time: string
  holding_days?: number
  sector?: string
  notes?: string
  market_regime?: 'bullish' | 'bearish' | 'sideways'
}

export interface ScreenedStock {
  symbol: string
  name: string
  industry: string
  roce_pct: number
  debt_equity: number
  interest_coverage: number
  roe_pct?: number
  pe_ratio?: number
  market_cap_cr?: number
  ocf_latest_cr?: number
  passes: boolean
  fail_reasons: string[]
}

export interface EquityPoint {
  time: number
  equity: number
}

export interface PaperPosition {
  symbol: string
  exchange: string
  setup: string
  signal_id: string
  entry_price: number
  stop_loss: number
  target: number
  volume: number
  opened_at: string
  stop_pct: number
  target_pct: number
  max_holding_days: number
  risk_inr: number
}

export interface DailyRunStatus {
  at: string
  signals: number
  opened: number
  closed: number
  open_positions: number
}

export interface AppState {
  kpis: KPIs
  signals: Signal[]
  trades: Trade[]
  screened: ScreenedStock[]
  equity_curve: EquityPoint[]
  connected: boolean
  mode: string
  last_scan: string | null
  positions: PaperPosition[]
  last_daily_run: DailyRunStatus | null
}

// ── Backtest payload shapes (mirror tools/backtest.py output) ──

export interface BacktestTrade {
  symbol: string
  setup: string
  entry: number
  exit: number
  stop: number
  target: number
  outcome: 'tp' | 'sl' | 'timeout'
  pnl_per_share: number
  r: number
  holding_days: number
  entry_ts: number
  exit_ts: number
}

export interface BacktestMetrics {
  total: number
  wins: number
  losses: number
  win_rate_pct: number
  profit_factor: number
  avg_r: number
  avg_winner_r?: number
  avg_loser_r?: number
  max_dd_r: number
  sharpe: number
  total_r: number
  est_charges_inr: number
  outcomes: { tp: number; sl: number; timeout: number }
  avg_holding_days: number
}

export interface BacktestSetupResult {
  setup: string
  params: { stop_pct: number; target_pct: number; max_holding_days: number }
  backtest_days: number
  symbols_tested: number
  total_signals: number
  metrics: BacktestMetrics
  trades: BacktestTrade[]
}

export interface BacktestPayload {
  ok: boolean
  file?: string
  result?: Record<string, BacktestSetupResult>
  message?: string
}

// Form type for adding a trade from the UI
export interface TradeFormData {
  symbol: string
  setup: string
  entry_price: string
  exit_price: string
  stop_loss: string
  target: string
  volume: string
  outcome: 'tp' | 'sl' | 'manual' | 'timeout'
  sector: string
  notes: string
  entry_date: string
  exit_date: string
}
