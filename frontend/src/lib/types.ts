export interface KPIs {
  equity: number
  balance: number
  today_pnl: number
  today_pnl_pct: number
  win_rate_pct: number
  trades: number
  drawdown_pct: number
  dd_limit_pct: number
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
}

export interface Trade {
  id: string
  symbol: string
  setup: string
  entry_price: number
  exit_price: number
  stop_loss: number
  target: number
  volume: number
  pnl_inr: number
  pnl_pct: number
  outcome: string
  entry_time: string
  exit_time: string
  sector?: string
}

export interface ScreenedStock {
  symbol: string
  name: string
  industry: string
  roce_pct: number
  debt_equity: number
  interest_coverage: number
  passes: boolean
  fail_reasons: string[]
}

export interface EquityPoint {
  time: number
  equity: number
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
}
