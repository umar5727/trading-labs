import { useEffect, useMemo, useRef, useState } from 'react'
import type { BacktestPayload, BacktestSetupResult, BacktestTrade } from '../lib/types'
import { fetchBacktest, startBacktest, startDailyRun } from '../lib/api'
import { inr, relTime } from '../lib/fmt'

const SETUP_OPTIONS = ['all', 'breakout_20d', 'breakout_52w', 'ema_crossover', 'nr7_breakout', 'pullback_ema20']

const OUTCOME_STYLE: Record<string, string> = {
  tp:      'bg-brand-500/15 text-brand-500 border-brand-500/20',
  sl:      'bg-red-500/15 text-red-400 border-red-500/20',
  timeout: 'bg-yellow-500/15 text-yellow-400 border-yellow-500/20',
}
const OUTCOME_LABEL: Record<string, string> = { tp: 'Target', sl: 'Stop', timeout: 'Timeout' }

function MetricsRow({ label, value, accent }: { label: string; value: string; accent?: boolean }) {
  return (
    <div className="flex justify-between items-center py-1.5 border-b border-surface-700/50 last:border-0">
      <span className="text-xs text-slate-400">{label}</span>
      <span className={`text-sm font-medium tabular-nums ${accent ? 'text-brand-500' : 'text-slate-200'}`}>{value}</span>
    </div>
  )
}

export default function Backtest() {
  const [payload, setPayload]   = useState<BacktestPayload | null>(null)
  const [setup, setSetup]       = useState<string>('all')
  const [days, setDays]         = useState('365')
  const [running, setRunning]   = useState(false)
  const [runDaily, setRunDaily] = useState(false)
  const [msg, setMsg]           = useState('')
  const baselineFile = useRef<string | null>(null)

  async function load() {
    const p = await fetchBacktest()
    setPayload(p)
    if (p.file) baselineFile.current = p.file
  }

  useEffect(() => { load() }, [])

  // Poll for a fresh result file while a backtest is running
  useEffect(() => {
    if (!running) return
    let tries = 0
    const id = setInterval(async () => {
      tries += 1
      const p = await fetchBacktest()
      if (p.file && baselineFile.current && p.file !== baselineFile.current) {
        setPayload(p)
        setRunning(false)
        setMsg(`Backtest finished: ${p.file}`)
      } else if (tries > 120) {
        setRunning(false)
        setMsg('Still running in the background — refresh later (watch logs/backtest.log).')
      }
    }, 5000)
    return () => clearInterval(id)
  }, [running])

  const setups: BacktestSetupResult[] = useMemo(() => {
    if (!payload?.result) return []
    return Object.values(payload.result)
  }, [payload])

  const trades: BacktestTrade[] = useMemo(
    () => setups.flatMap(s => s.trades ?? []).sort((a, b) => b.exit_ts - a.exit_ts),
    [setups],
  )

  const [filterOutcome, setFilterOutcome] = useState('all')
  const visibleTrades = useMemo(
    () => (filterOutcome === 'all' ? trades : trades.filter(t => t.outcome === filterOutcome)),
    [trades, filterOutcome],
  )

  async function handleStart() {
    setMsg('')
    setRunDaily(true)
    const res = await startBacktest(setup, parseInt(days, 10) || 365)
    setRunDaily(false)
    if (res.ok) {
      setRunning(true)
      setMsg(res.message ?? 'Backtest started.')
    } else {
      setMsg(res.message ?? 'Could not start backtest.')
    }
  }

  async function handleDailyRun() {
    setMsg('')
    setRunDaily(true)
    const res = await startDailyRun(false)
    setRunDaily(false)
    setMsg(res.message ?? '')
  }

  return (
    <div className="space-y-5">

      {/* ── Run controls ── */}
      <div className="bg-surface-800 rounded-xl border border-surface-700 p-4 space-y-3">
        <div className="text-sm font-medium text-slate-200">Run a backtest</div>
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Strategy</label>
            <select value={setup} onChange={e => setSetup(e.target.value)}
              className="bg-surface-900 border border-surface-600 text-slate-200 text-sm px-3 py-2 rounded-lg focus:outline-none focus:border-brand-500">
              {SETUP_OPTIONS.map(s => (
                <option key={s} value={s}>{s === 'all' ? 'All setups' : s.replace(/_/g, ' ')}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">Days</label>
            <input type="number" min={30} max={730} value={days}
              onChange={e => setDays(e.target.value)}
              className="bg-surface-900 border border-surface-600 text-slate-200 text-sm px-3 py-2 rounded-lg w-24 focus:outline-none focus:border-brand-500" />
          </div>
          <button onClick={handleStart} disabled={running || runDaily}
            className="px-5 py-2 bg-brand-500 hover:bg-brand-600 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors">
            {running ? 'Running…' : 'Start Backtest'}
          </button>
          <button onClick={handleDailyRun} disabled={running || runDaily}
            className="px-5 py-2 bg-surface-700 hover:bg-surface-600 disabled:opacity-50 text-slate-100 text-sm font-medium rounded-lg transition-colors"
            title="Scan + paper-book management run (no alerts)">
            Run Daily Desk
          </button>
        </div>
        {msg && <div className="text-xs text-slate-400 bg-surface-900 rounded-lg px-3 py-2 border border-surface-700">{msg}</div>}
        <p className="text-xs text-slate-500 leading-relaxed">
          Runs <code className="text-brand-500">tools/backtest.py</code> in the background over the screened universe;
          this page polls for the new result file. Trade fills assume next-day opens with no slippage — treat
          figures as gross research numbers, not live performance.
        </p>
      </div>

      {/* ── Empty state ── */}
      {!payload?.ok && (
        <div className="bg-surface-800 rounded-xl border border-surface-700 p-10 text-center">
          <div className="text-5xl mb-4">⬒</div>
          <div className="text-slate-300 font-medium mb-2">No backtest result yet</div>
          <div className="text-slate-500 text-sm mb-4">Start one above, or from the terminal:</div>
          <code className="text-xs bg-surface-900 text-brand-500 px-4 py-2.5 rounded-lg border border-surface-700 block">
            python tools/backtest.py --all-setups --days 365
          </code>
        </div>
      )}

      {setups.length > 0 && (
        <>
          {/* ── Per-setup summary ── */}
          <div className="bg-surface-800 rounded-xl border border-surface-700 overflow-x-auto">
            <div className="px-4 py-3 border-b border-surface-700 flex items-center justify-between">
              <span className="text-sm font-medium text-slate-200">Strategy comparison</span>
              <span className="text-xs text-slate-500">
                {setups[0]?.backtest_days ?? ''} days · file {payload?.file}
              </span>
            </div>
            <table className="w-full text-sm min-w-[720px]">
              <thead>
                <tr className="border-b border-surface-700 text-xs text-slate-400">
                  <th className="text-left px-4 py-3">Setup</th>
                  <th className="text-right px-4 py-3">Signals</th>
                  <th className="text-right px-4 py-3">Trades</th>
                  <th className="text-right px-4 py-3">Win rate</th>
                  <th className="text-right px-4 py-3">Profit factor</th>
                  <th className="text-right px-4 py-3">Avg R</th>
                  <th className="text-right px-4 py-3">Total R</th>
                  <th className="text-right px-4 py-3">Sharpe</th>
                  <th className="text-right px-4 py-3">Max DD (R)</th>
                  <th className="text-right px-4 py-3">Avg hold</th>
                </tr>
              </thead>
              <tbody>
                {setups.map(s => {
                  const m = s.metrics ?? ({ total: 0 } as BacktestMetricsLike)
                  return (
                    <tr key={s.setup} className="border-b border-surface-700/40 hover:bg-surface-700/30 transition-colors">
                      <td className="px-4 py-3 font-medium text-slate-100">{s.setup.replace(/_/g, ' ')}</td>
                      <td className="px-4 py-3 text-right tabular-nums text-slate-300">{s.total_signals}</td>
                      <td className="px-4 py-3 text-right tabular-nums text-slate-300">{m.total}</td>
                      <td className={`px-4 py-3 text-right tabular-nums font-medium ${m.win_rate_pct >= 45 ? 'text-brand-500' : 'text-yellow-400'}`}>
                        {m.win_rate_pct?.toFixed?.(1) ?? 0}%
                      </td>
                      <td className={`px-4 py-3 text-right tabular-nums font-medium ${m.profit_factor >= 1.5 ? 'text-brand-500' : 'text-yellow-400'}`}>
                        {m.profit_factor?.toFixed?.(2) ?? 0}
                      </td>
                      <td className={`px-4 py-3 text-right tabular-nums ${(m.avg_r ?? 0) >= 0 ? 'text-brand-500' : 'text-red-400'}`}>
                        {(m.avg_r ?? 0) >= 0 ? '+' : ''}{m.avg_r?.toFixed?.(3) ?? '0.000'}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-slate-300">{(m.total_r ?? 0).toFixed?.(1) ?? 0}</td>
                      <td className="px-4 py-3 text-right tabular-nums text-slate-300">{m.sharpe?.toFixed?.(2) ?? 0}</td>
                      <td className="px-4 py-3 text-right tabular-nums text-red-400/80">{m.max_dd_r?.toFixed?.(1) ?? 0}</td>
                      <td className="px-4 py-3 text-right tabular-nums text-slate-400 text-xs">{m.avg_holding_days ?? '—'}d</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          {/* ── Single-setup detail panel (when only one setup present) ── */}
          {setups.length === 1 && (() => {
            const s = setups[0]
            const m = s.metrics
            return (
              <div className="grid lg:grid-cols-3 gap-4">
                <div className="lg:col-span-1 bg-surface-800 rounded-xl border border-surface-700 p-4">
                  <div className="text-xs font-medium text-slate-400 uppercase tracking-wide mb-3">Metrics · {s.setup.replace(/_/g, ' ')}</div>
                  <MetricsRow label="Trades" value={`${m.total} (${m.wins}W / ${m.losses}L)`} />
                  <MetricsRow label="Win rate" value={`${m.win_rate_pct?.toFixed(1)}%`} accent />
                  <MetricsRow label="Profit factor" value={m.profit_factor?.toFixed(2)} accent />
                  <MetricsRow label="Expectancy" value={`${(m.avg_r ?? 0) >= 0 ? '+' : ''}${m.avg_r?.toFixed(3)} R`} />
                  <MetricsRow label="Avg winner / loser" value={`${m.avg_winner_r?.toFixed(2)}R / ${m.avg_loser_r?.toFixed(2)}R`} />
                  <MetricsRow label="Max drawdown" value={`${m.max_dd_r?.toFixed(1)} R`} />
                  <MetricsRow label="Sharpe (ann.)" value={m.sharpe?.toFixed(2)} />
                  <MetricsRow label="Avg holding" value={`${m.avg_holding_days} days`} />
                  <MetricsRow label="Charges (est.)" value={inr(m.est_charges_inr)} />
                  <MetricsRow label="Exit mix" value={`TP ${m.outcomes?.tp} · SL ${m.outcomes?.sl} · TO ${m.outcomes?.timeout}`} />
                </div>
                <div className="lg:col-span-2 bg-surface-800 rounded-xl border border-surface-700 p-4">
                  <div className="text-xs font-medium text-slate-400 uppercase tracking-wide mb-3">Parameters</div>
                  <MetricsRow label="Stop" value={`${s.params.stop_pct}% below entry`} />
                  <MetricsRow label="Target" value={`${s.params.target_pct}% above entry (${(s.params.target_pct / s.params.stop_pct).toFixed(1)}× stop)`} />
                  <MetricsRow label="Max holding" value={`${s.params.max_holding_days} days`} />
                  <MetricsRow label="Window" value={`${s.backtest_days} days`} />
                  <MetricsRow label="Symbols tested" value={`${s.symbols_tested}`} />
                  <MetricsRow label="Signals fired" value={`${s.total_signals}`} />
                  <MetricsRow label="Result file" value={payload?.file ?? '—'} />
                </div>
              </div>
            )
          })()}

          {/* ── Trades table ── */}
          <div className="bg-surface-800 rounded-xl border border-surface-700">
            <div className="flex flex-wrap items-center gap-3 px-4 py-3 border-b border-surface-700">
              <span className="text-sm font-medium text-slate-200">{visibleTrades.length} simulated trades</span>
              <div className="flex gap-1 ml-auto">
                {(['all', 'tp', 'sl', 'timeout'] as const).map(o => (
                  <button key={o} onClick={() => setFilterOutcome(o)}
                    className={`px-2.5 py-1 text-xs rounded-lg transition-colors ${
                      filterOutcome === o
                        ? o === 'all' ? 'bg-slate-600 text-white' : OUTCOME_STYLE[o]
                        : 'text-slate-500 hover:text-slate-300'
                    }`}>
                    {o === 'all' ? 'All' : OUTCOME_LABEL[o]}
                  </button>
                ))}
              </div>
            </div>
            <div className="overflow-x-auto max-h-[420px] overflow-y-auto">
              <table className="w-full text-sm min-w-[760px]">
                <thead className="sticky top-0 bg-surface-800">
                  <tr className="text-xs text-slate-400 border-b border-surface-700">
                    <th className="text-left px-4 py-2.5">Exit date</th>
                    <th className="text-left px-4 py-2.5">Symbol</th>
                    <th className="text-left px-4 py-2.5">Setup</th>
                    <th className="text-right px-4 py-2.5">Entry</th>
                    <th className="text-right px-4 py-2.5">Stop</th>
                    <th className="text-right px-4 py-2.5">Target</th>
                    <th className="text-right px-4 py-2.5">Exit</th>
                    <th className="text-right px-4 py-2.5">R</th>
                    <th className="text-right px-4 py-2.5">Held</th>
                    <th className="text-left px-4 py-2.5">Outcome</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-surface-700/40">
                  {visibleTrades.map((t, i) => (
                    <tr key={i} className="hover:bg-surface-700/30 transition-colors">
                      <td className="px-4 py-2.5 text-xs text-slate-400 whitespace-nowrap">
                        {relTime(new Date(t.exit_ts * 1000).toISOString())}
                      </td>
                      <td className="px-4 py-2.5 font-medium text-slate-100">{t.symbol}</td>
                      <td className="px-4 py-2.5 text-xs text-slate-400">{t.setup.replace(/_/g, ' ')}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-slate-300">₹{t.entry.toFixed(2)}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-red-400/80">₹{t.stop.toFixed(2)}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-brand-500/80">₹{t.target.toFixed(2)}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-slate-300">₹{t.exit.toFixed(2)}</td>
                      <td className={`px-4 py-2.5 text-right tabular-nums font-semibold ${t.r >= 0 ? 'text-brand-500' : 'text-red-400'}`}>
                        {t.r >= 0 ? '+' : ''}{t.r.toFixed(2)}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-xs text-slate-400">{t.holding_days}d</td>
                      <td className="px-4 py-2.5">
                        <span className={`text-xs px-2 py-0.5 rounded-full border ${OUTCOME_STYLE[t.outcome]}`}>
                          {OUTCOME_LABEL[t.outcome]}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  )
}

// Local structural type so the table renders safely for partial metric payloads
type BacktestMetricsLike = {
  total: number
  wins?: number
  losses?: number
  win_rate_pct?: number
  profit_factor?: number
  avg_r?: number
  total_r?: number
  sharpe?: number
  max_dd_r?: number
  avg_holding_days?: number
  est_charges_inr?: number
  outcomes?: { tp?: number; sl?: number; timeout?: number }
  avg_winner_r?: number
  avg_loser_r?: number
}
