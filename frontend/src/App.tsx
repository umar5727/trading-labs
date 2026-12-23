import { useState, useEffect, useCallback } from 'react'
import type { AppState, Trade } from './lib/types'
import { fetchState } from './lib/api'
import { MOCK_STATE } from './lib/mock'
import Dashboard from './views/Dashboard'
import Signals   from './views/Signals'
import Screener  from './views/Screener'
import Journal   from './views/Journal'
import Backtest  from './views/Backtest'

const TABS = ['Dashboard', 'Signals', 'Screener', 'Journal', 'Backtest'] as const
type Tab = typeof TABS[number]

const TAB_ICONS: Record<typeof TABS[number], string> = {
  Dashboard: '◈',
  Signals:   '⬥',
  Screener:  '⬡',
  Journal:   '◉',
  Backtest:  '⬒',
}

export default function App() {
  const [tab, setTab]     = useState<Tab>('Dashboard')
  const [state, setState] = useState<AppState>(MOCK_STATE)
  const [loading, setLoading] = useState(false)

  const refresh = useCallback(async () => {
    setLoading(true)
    const s = await fetchState()
    setState(s)
    setLoading(false)
  }, [])

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, 30_000)
    return () => clearInterval(id)
  }, [refresh])

  // When a trade is added from the Journal mock form, patch it into state
  // so KPIs and charts update without a backend round-trip.
  const handleTradeAdded = useCallback((t: Trade) => {
    setState(prev => {
      const trades = [t, ...prev.trades]
      const wins   = trades.filter(x => x.pnl_inr > 0).length
      const totalP = trades.reduce((a, x) => a + (x.pnl_inr > 0 ? x.pnl_inr : 0), 0)
      const totalL = trades.reduce((a, x) => a + (x.pnl_inr < 0 ? Math.abs(x.pnl_inr) : 0), 0)
      const total  = trades.reduce((a, x) => a + x.pnl_inr, 0)
      return {
        ...prev,
        trades,
        kpis: {
          ...prev.kpis,
          trades:         trades.length,
          wins,
          losses:         trades.length - wins,
          win_rate_pct:   Math.round(wins / trades.length * 1000) / 10,
          profit_factor:  totalL > 0 ? Math.round(totalP / totalL * 100) / 100 : 0,
          total_pnl_inr:  Math.round(total * 100) / 100,
          avg_pnl_inr:    Math.round(total / trades.length * 100) / 100,
          equity:         prev.kpis.balance + total,
        },
      }
    })
  }, [])

  const signalCount = state.signals.length

  return (
    <div className="min-h-screen bg-surface-900 flex flex-col">

      {/* ── Header ── */}
      <header className="bg-surface-800 border-b border-surface-700 px-5 py-3 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <span className="text-brand-500 text-xl">◈</span>
            <span className="font-bold text-slate-100 tracking-tight">IEITS</span>
          </div>
          <span className="text-slate-600 hidden sm:inline">|</span>
          <span className="text-slate-400 text-xs hidden sm:block">Indian Equity Intelligence &amp; Trading System</span>
        </div>
        <div className="flex items-center gap-3">
          <span className={`text-xs px-2.5 py-1 rounded-full font-medium border ${
            state.connected
              ? 'bg-brand-500/15 text-brand-500 border-brand-500/30'
              : 'bg-surface-700 text-slate-400 border-surface-600'
          }`}>
            {state.mode}
          </span>
          <button
            onClick={refresh}
            disabled={loading}
            className="text-xs text-slate-500 hover:text-slate-200 disabled:opacity-40 transition-colors p-1"
            title="Refresh"
          >
            <span className={loading ? 'animate-spin inline-block' : ''}>↻</span>
          </button>
        </div>
      </header>

      {/* ── Nav ── */}
      <nav className="bg-surface-800 border-b border-surface-700 px-5 flex gap-0.5">
        {TABS.map(t => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`relative px-4 py-2.5 text-sm font-medium transition-colors border-b-2 flex items-center gap-1.5 ${
              tab === t
                ? 'border-brand-500 text-brand-500'
                : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            <span className="text-xs opacity-60">{TAB_ICONS[t]}</span>
            {t}
            {/* Badge for signals count */}
            {t === 'Signals' && signalCount > 0 && (
              <span className="ml-0.5 text-xs bg-brand-500 text-white rounded-full w-4 h-4 flex items-center justify-center leading-none">
                {signalCount > 9 ? '9+' : signalCount}
              </span>
            )}
          </button>
        ))}
      </nav>

      {/* ── Content ── */}
      <main className="flex-1 p-4 md:p-6 overflow-auto">
        {tab === 'Dashboard' && <Dashboard state={state} onRefresh={refresh} />}
        {tab === 'Signals'   && <Signals   signals={state.signals} />}
        {tab === 'Screener'  && <Screener  stocks={state.screened} />}
        {tab === 'Journal'   && <Journal   trades={state.trades} kpis={state.kpis} onTradeAdded={handleTradeAdded} />}
        {tab === 'Backtest'  && <Backtest  />}
      </main>

      <footer className="text-center text-xs text-slate-700 py-2 border-t border-surface-800">
        Educational use only · Not financial advice · Capital at risk
      </footer>
    </div>
  )
}
