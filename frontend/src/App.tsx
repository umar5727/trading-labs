import { useState, useEffect, useCallback } from 'react'
import type { AppState } from './lib/types'
import { fetchState } from './lib/api'
import { MOCK_STATE } from './lib/mock'
import Dashboard from './views/Dashboard'
import Signals from './views/Signals'
import Screener from './views/Screener'
import Journal from './views/Journal'

const TABS = ['Dashboard', 'Signals', 'Screener', 'Journal'] as const
type Tab = typeof TABS[number]

export default function App() {
  const [tab, setTab] = useState<Tab>('Dashboard')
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

  return (
    <div className="min-h-screen bg-surface-900 flex flex-col">
      {/* Header */}
      <header className="bg-surface-800 border-b border-surface-700 px-6 py-3 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <span className="text-brand-500 font-bold text-xl tracking-tight">IEITS</span>
          <span className="text-slate-400 text-sm hidden sm:block">Indian Equity Intelligence &amp; Trading System</span>
        </div>
        <div className="flex items-center gap-4">
          <span className={`text-xs px-2 py-1 rounded font-medium ${
            state.connected ? 'bg-brand-500/20 text-brand-500' : 'bg-slate-700 text-slate-400'
          }`}>
            {state.mode}
          </span>
          <button
            onClick={refresh}
            disabled={loading}
            className="text-xs text-slate-400 hover:text-slate-200 transition-colors"
          >
            {loading ? '↻ Loading…' : '↻ Refresh'}
          </button>
        </div>
      </header>

      {/* Nav */}
      <nav className="bg-surface-800 border-b border-surface-700 px-6 flex gap-1">
        {TABS.map(t => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-4 py-2.5 text-sm font-medium transition-colors border-b-2 ${
              tab === t
                ? 'border-brand-500 text-brand-500'
                : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            {t}
          </button>
        ))}
      </nav>

      {/* Content */}
      <main className="flex-1 p-4 md:p-6 overflow-auto">
        {tab === 'Dashboard' && <Dashboard state={state} onRefresh={refresh} />}
        {tab === 'Signals'   && <Signals   signals={state.signals} />}
        {tab === 'Screener'  && <Screener  stocks={state.screened} />}
        {tab === 'Journal'   && <Journal   trades={state.trades} kpis={state.kpis} />}
      </main>

      <footer className="text-center text-xs text-slate-600 py-2">
        Educational use only. Not financial advice. Capital at risk.
      </footer>
    </div>
  )
}
