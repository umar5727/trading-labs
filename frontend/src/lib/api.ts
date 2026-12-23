/// <reference types="vite/client" />
import type { AppState, Signal, Trade, TradeFormData, BacktestPayload } from './types'
import { MOCK_STATE } from './mock'

const BASE = '/api'
// Live mode: the FastAPI backend (backend/main.py) runs on port 8766, and
// Vite proxies /api to it (see vite.config.ts). Flip to true only for offline
// mock development.
const USE_MOCK = false

async function get<T>(path: string, fallback: T): Promise<T> {
  if (USE_MOCK) return fallback
  try {
    const r = await fetch(BASE + path)
    if (!r.ok) throw new Error(`HTTP ${r.status}`)
    return await r.json()
  } catch {
    return fallback
  }
}

async function post<T>(path: string, body: unknown, fallback: T): Promise<T> {
  if (USE_MOCK) return fallback
  try {
    const r = await fetch(BASE + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    if (!r.ok) throw new Error(`HTTP ${r.status}`)
    return await r.json()
  } catch {
    return fallback
  }
}

export async function fetchState(): Promise<AppState> {
  return get('/state', MOCK_STATE)
}

export async function fetchSignals(): Promise<Signal[]> {
  return get('/signals', MOCK_STATE.signals)
}

export async function runScan(): Promise<{ ok: boolean; message?: string }> {
  return post('/scan', {}, { ok: true, message: 'Scan started' })
}

export async function runScreener(): Promise<{ ok: boolean; message?: string }> {
  return post('/screen', {}, { ok: true, message: 'Screener started' })
}

export async function fetchBacktest(): Promise<BacktestPayload> {
  return get('/backtest/latest', { ok: false })
}

export async function startBacktest(
  setup: string,
  days: number,
): Promise<{ ok: boolean; message?: string }> {
  return post('/backtest', { setup, days }, { ok: false, message: 'Backend not connected' })
}

export async function startDailyRun(
  screen: boolean,
): Promise<{ ok: boolean; message?: string }> {
  return post('/daily-run', { screen }, { ok: false, message: 'Backend not connected' })
}

interface AddTradeResponse { ok: boolean; message?: string; trade?: Trade }

/** Save a manually-entered trade. Appends locally on success so the UI updates. */
export async function addTrade(
  form: TradeFormData,
  onMockAdd: (t: Trade) => void
): Promise<AddTradeResponse> {
  if (USE_MOCK) {
    const ep = parseFloat(form.entry_price) || 0
    const xp = parseFloat(form.exit_price)  || 0
    const vol = parseFloat(form.volume)     || 1
    const pnl = (xp - ep) * vol
    const trade: Trade = {
      id: `manual-${Date.now()}`,
      symbol:      form.symbol.toUpperCase(),
      exchange:    'NSE',
      setup:       form.setup,
      entry_price: ep,
      exit_price:  xp,
      stop_loss:   parseFloat(form.stop_loss) || 0,
      target:      parseFloat(form.target)    || 0,
      volume:      vol,
      pnl_inr:     Math.round(pnl * 100) / 100,
      pnl_pct:     ep > 0 ? Math.round(pnl / ep / vol * 10000) / 100 : 0,
      outcome:     form.outcome,
      sector:      form.sector || undefined,
      notes:       form.notes  || undefined,
      entry_time:  form.entry_date ? new Date(form.entry_date).toISOString() : new Date().toISOString(),
      exit_time:   form.exit_date  ? new Date(form.exit_date).toISOString()  : new Date().toISOString(),
      holding_days: form.entry_date && form.exit_date
        ? Math.max(0, Math.round((new Date(form.exit_date).getTime() - new Date(form.entry_date).getTime()) / 86400000))
        : 0,
    }
    onMockAdd(trade)
    return { ok: true, message: 'Trade saved (mock)' }
  }
  // Live path: POST to the backend, then surface the saved trade locally so
  // the Journal view and KPIs update without waiting for the next poll.
  const res = await post<AddTradeResponse>(
    '/trades', form, { ok: false, message: 'Backend not connected' })
  if (res.ok && res.trade) onMockAdd(res.trade)
  return res
}
