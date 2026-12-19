import { useState, useCallback } from 'react'
import {
  BarChart, Bar, LineChart, Line, XAxis, YAxis, Tooltip,
  ResponsiveContainer, Cell, CartesianGrid,
} from 'recharts'
import type { Trade, KPIs, TradeFormData } from '../lib/types'
import { inr, inrSigned, pctSigned, shortDate } from '../lib/fmt'
import { addTrade } from '../lib/api'
import Modal from '../components/Modal'

// ─── helpers ────────────────────────────────────────────────────────────────

const SETUPS = ['breakout_20d','breakout_52w','ema_crossover','nr7_breakout','pullback_ema20','orb_15min','other']
const SECTORS = ['IT','Pharma','FMCG','Banking','Auto','Energy','Infra','Paints','Chemicals','Agrochem','Footwear','Jewellery','Healthcare','other']
const OUTCOMES: Array<TradeFormData['outcome']> = ['tp','sl','manual','timeout']

const OUTCOME_STYLE: Record<string, string> = {
  tp:      'bg-brand-500/15 text-brand-500 border-brand-500/20',
  sl:      'bg-red-500/15 text-red-400 border-red-500/20',
  manual:  'bg-slate-700/50 text-slate-400 border-slate-600',
  timeout: 'bg-yellow-500/15 text-yellow-400 border-yellow-500/20',
}
const OUTCOME_LABEL: Record<string, string> = {
  tp: 'Target hit', sl: 'Stop loss', manual: 'Manual exit', timeout: 'Time exit',
}

function emptyForm(): TradeFormData {
  const today = new Date().toISOString().slice(0, 10)
  return {
    symbol: '', setup: 'breakout_20d', entry_price: '', exit_price: '',
    stop_loss: '', target: '', volume: '1', outcome: 'tp',
    sector: '', notes: '', entry_date: today, exit_date: today,
  }
}

// ─── Add Trade modal ─────────────────────────────────────────────────────────

function AddTradeModal({ onClose, onSaved }: { onClose: () => void; onSaved: (t: Trade) => void }) {
  const [form, setForm] = useState<TradeFormData>(emptyForm())
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const set = (k: keyof TradeFormData, v: string) =>
    setForm(f => ({ ...f, [k]: v }))

  // Live P&L preview
  const ep  = parseFloat(form.entry_price) || 0
  const xp  = parseFloat(form.exit_price)  || 0
  const vol = parseFloat(form.volume)      || 1
  const pnlPreview = ep > 0 && xp > 0 ? (xp - ep) * vol : null

  async function handleSave() {
    if (!form.symbol.trim())          return setError('Symbol is required')
    if (!parseFloat(form.entry_price)) return setError('Entry price is required')
    if (!parseFloat(form.exit_price))  return setError('Exit price is required')
    setSaving(true); setError('')
    const result = await addTrade(form, onSaved)
    setSaving(false)
    if (result.ok) onClose()
    else setError(result.message ?? 'Could not save trade')
  }

  const Field = ({ label, name, type = 'text', placeholder = '' }: {
    label: string; name: keyof TradeFormData; type?: string; placeholder?: string
  }) => (
    <div>
      <label className="block text-xs text-slate-400 mb-1">{label}</label>
      <input
        type={type}
        value={form[name] as string}
        onChange={e => set(name, e.target.value)}
        placeholder={placeholder}
        className="w-full bg-surface-900 border border-surface-600 text-slate-200 text-sm px-3 py-2 rounded-lg focus:outline-none focus:border-brand-500 transition-colors placeholder-slate-600"
      />
    </div>
  )

  return (
    <Modal title="Add Trade" onClose={onClose} wide>
      <div className="space-y-4">

        {/* Row 1: Symbol + Setup */}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Symbol *" name="symbol" placeholder="RELIANCE" />
          <div>
            <label className="block text-xs text-slate-400 mb-1">Setup *</label>
            <select value={form.setup} onChange={e => set('setup', e.target.value)}
              className="w-full bg-surface-900 border border-surface-600 text-slate-200 text-sm px-3 py-2 rounded-lg focus:outline-none focus:border-brand-500">
              {SETUPS.map(s => <option key={s} value={s}>{s.replace(/_/g, ' ')}</option>)}
            </select>
          </div>
        </div>

        {/* Row 2: Entry + Exit */}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Entry Price *" name="entry_price" type="number" placeholder="1227.80" />
          <Field label="Exit Price *"  name="exit_price"  type="number" placeholder="1255.30" />
        </div>

        {/* Row 3: Stop + Target */}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Stop Loss" name="stop_loss" type="number" placeholder="1215.30" />
          <Field label="Target"    name="target"    type="number" placeholder="1252.80" />
        </div>

        {/* Row 4: Volume + Outcome */}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Shares / Volume" name="volume" type="number" placeholder="8" />
          <div>
            <label className="block text-xs text-slate-400 mb-1">Outcome *</label>
            <div className="flex gap-1.5 flex-wrap">
              {OUTCOMES.map(o => (
                <button key={o} onClick={() => set('outcome', o)}
                  className={`px-3 py-1.5 text-xs rounded-lg border transition-colors ${
                    form.outcome === o
                      ? OUTCOME_STYLE[o]
                      : 'bg-transparent border-surface-600 text-slate-500 hover:text-slate-300'
                  }`}>
                  {OUTCOME_LABEL[o]}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Row 5: Dates */}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Entry Date" name="entry_date" type="date" />
          <Field label="Exit Date"  name="exit_date"  type="date" />
        </div>

        {/* Row 6: Sector + Notes */}
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs text-slate-400 mb-1">Sector</label>
            <select value={form.sector} onChange={e => set('sector', e.target.value)}
              className="w-full bg-surface-900 border border-surface-600 text-slate-200 text-sm px-3 py-2 rounded-lg focus:outline-none focus:border-brand-500">
              <option value="">—</option>
              {SECTORS.map(s => <option key={s} value={s}>{s}</option>)}
            </select>
          </div>
          <Field label="Notes" name="notes" placeholder="Why this trade?" />
        </div>

        {/* P&L preview */}
        {pnlPreview !== null && (
          <div className={`rounded-lg px-4 py-3 text-sm font-medium border ${
            pnlPreview >= 0
              ? 'bg-brand-500/10 border-brand-500/20 text-brand-500'
              : 'bg-red-500/10 border-red-500/20 text-red-400'
          }`}>
            P&L preview: {inrSigned(pnlPreview)} ({vol} shares × {inrSigned(xp - ep)} per share)
          </div>
        )}

        {error && <div className="text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded-lg px-3 py-2">{error}</div>}

        {/* Actions */}
        <div className="flex justify-end gap-3 pt-2">
          <button onClick={onClose}
            className="px-4 py-2 text-sm text-slate-400 hover:text-slate-200 transition-colors">
            Cancel
          </button>
          <button onClick={handleSave} disabled={saving}
            className="px-5 py-2 bg-brand-500 hover:bg-brand-600 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors">
            {saving ? 'Saving…' : 'Save Trade'}
          </button>
        </div>
      </div>
    </Modal>
  )
}

// ─── Trade detail modal ───────────────────────────────────────────────────────

function TradeDetail({ t, onClose }: { t: Trade; onClose: () => void }) {
  const rr = t.stop_loss && t.target && t.entry_price
    ? Math.abs((t.target - t.entry_price) / (t.entry_price - t.stop_loss))
    : null
  return (
    <Modal title={`${t.symbol} · ${t.setup?.replace(/_/g, ' ')}`} onClose={onClose}>
      <div className="space-y-4">
        {/* PnL hero */}
        <div className={`rounded-xl p-4 text-center border ${
          t.pnl_inr >= 0 ? 'bg-brand-500/10 border-brand-500/20' : 'bg-red-500/10 border-red-500/20'
        }`}>
          <div className={`text-3xl font-bold tabular-nums ${t.pnl_inr >= 0 ? 'text-brand-500' : 'text-red-400'}`}>
            {inrSigned(t.pnl_inr)}
          </div>
          <div className="text-sm text-slate-400 mt-1">{pctSigned(t.pnl_pct ?? 0)}  ·  {OUTCOME_LABEL[t.outcome]}</div>
        </div>

        {/* Price levels */}
        <div className="grid grid-cols-3 gap-2 text-center text-xs">
          {[
            { label: 'Entry',  val: t.entry_price, c: 'text-slate-200' },
            { label: 'Stop',   val: t.stop_loss,   c: 'text-red-400' },
            { label: 'Target', val: t.target,      c: 'text-brand-500' },
          ].map(r => (
            <div key={r.label} className="bg-surface-900 rounded-lg p-2">
              <div className="text-slate-500 mb-0.5">{r.label}</div>
              <div className={`font-medium ${r.c}`}>₹{r.val?.toFixed(2)}</div>
            </div>
          ))}
        </div>

        {/* Details grid */}
        <div className="space-y-1.5 text-xs">
          {[
            ['Exit Price',    `₹${t.exit_price?.toFixed(2)}`],
            ['Volume',        `${t.volume} shares`],
            ['R:R',           rr ? `1:${rr.toFixed(2)}` : '—'],
            ['Entry',         shortDate(t.entry_time)],
            ['Exit',          shortDate(t.exit_time)],
            ['Held',          t.holding_days != null ? `${t.holding_days} day${t.holding_days !== 1 ? 's' : ''}` : '—'],
            ['Sector',        t.sector ?? '—'],
            ['Market',        t.market_regime ?? '—'],
          ].map(([k, v]) => (
            <div key={k} className="flex justify-between py-1 border-b border-surface-700/40 last:border-0">
              <span className="text-slate-500">{k}</span>
              <span className="text-slate-200">{v}</span>
            </div>
          ))}
        </div>

        {t.notes && (
          <div className="bg-surface-900 rounded-lg p-3 text-xs text-slate-400 leading-relaxed italic">
            "{t.notes}"
          </div>
        )}
      </div>
    </Modal>
  )
}

// ─── Journal main view ───────────────────────────────────────────────────────

type SortCol = 'exit_time' | 'symbol' | 'pnl_inr' | 'setup'

export default function Journal({
  trades: initialTrades,
  kpis,
  onTradeAdded,
}: { trades: Trade[]; kpis: KPIs; onTradeAdded?: (t: Trade) => void }) {
  const [trades, setTrades]         = useState<Trade[]>(initialTrades)
  const [showAddModal, setShowAdd]  = useState(false)
  const [selectedTrade, setSelected] = useState<Trade | null>(null)
  const [sortCol, setSortCol]       = useState<SortCol>('exit_time')
  const [sortDir, setSortDir]       = useState<'asc' | 'desc'>('desc')
  const [outcomeFilter, setOutcomeFilter] = useState<string>('all')
  const [setupFilter, setSetupFilter]     = useState<string>('all')

  const handleMockAdd = useCallback((t: Trade) => {
    setTrades(prev => [t, ...prev])
    onTradeAdded?.(t)
  }, [onTradeAdded])

  function handleSort(col: SortCol) {
    if (col === sortCol) setSortDir(d => d === 'desc' ? 'asc' : 'desc')
    else { setSortCol(col); setSortDir('desc') }
  }

  const activeTrades = trades.length > 0 ? trades : initialTrades

  // Setup breakdown for bar chart
  const bySetup: Record<string, { pnl: number; count: number; wins: number }> = {}
  activeTrades.forEach(t => {
    const s = t.setup?.replace(/_/g, ' ') || 'unknown'
    if (!bySetup[s]) bySetup[s] = { pnl: 0, count: 0, wins: 0 }
    bySetup[s].pnl   += t.pnl_inr
    bySetup[s].count += 1
    if (t.pnl_inr > 0) bySetup[s].wins += 1
  })
  const setupChart = Object.entries(bySetup)
    .map(([setup, d]) => ({ setup, pnl: Math.round(d.pnl), count: d.count, wr: Math.round(d.wins / d.count * 100) }))
    .sort((a, b) => b.pnl - a.pnl)

  // Cumulative equity chart
  const equityChart = (() => {
    const sorted = [...activeTrades].sort((a, b) => a.exit_time.localeCompare(b.exit_time))
    let eq = 25000
    return sorted.map(t => {
      eq += t.pnl_inr
      return { date: shortDate(t.exit_time), equity: Math.round(eq) }
    })
  })()

  // Filtered + sorted trade list
  const filteredTrades = activeTrades
    .filter(t => {
      if (outcomeFilter !== 'all' && t.outcome !== outcomeFilter) return false
      if (setupFilter   !== 'all' && (t.setup ?? '') !== setupFilter) return false
      return true
    })
    .slice()
    .sort((a, b) => {
      let va: string | number = a[sortCol] ?? ''
      let vb: string | number = b[sortCol] ?? ''
      if (typeof va === 'string' && typeof vb === 'string')
        return sortDir === 'desc' ? vb.localeCompare(va) : va.localeCompare(vb)
      return sortDir === 'desc' ? (vb as number) - (va as number) : (va as number) - (vb as number)
    })

  const allSetups = [...new Set(activeTrades.map(t => t.setup ?? ''))]

  // ── empty state ──────────────────────────────────────────────────────────────
  if (activeTrades.length === 0) {
    return (
      <div className="space-y-4">
        <div className="flex justify-end">
          <button onClick={() => setShowAdd(true)}
            className="px-4 py-2 bg-brand-500 hover:bg-brand-600 text-white text-sm font-medium rounded-lg transition-colors">
            + Add Trade
          </button>
        </div>
        <div className="bg-surface-800 rounded-xl border border-surface-700 p-10 text-center">
          <div className="text-5xl mb-4">📒</div>
          <div className="text-slate-300 font-medium mb-2">No trades recorded yet</div>
          <div className="text-slate-500 text-sm mb-5">Log your first trade using the button above, or from the terminal</div>
          <code className="text-xs bg-surface-900 text-brand-500 px-4 py-2.5 rounded-lg border border-surface-700 block">
            python tools/journal_review.py --add-trade
          </code>
        </div>
        {showAddModal && <AddTradeModal onClose={() => setShowAdd(false)} onSaved={handleMockAdd} />}
      </div>
    )
  }

  // ── full journal ─────────────────────────────────────────────────────────────
  return (
    <div className="space-y-5">

      {/* Top bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-3 text-sm">
          <span className="text-brand-500 font-medium">{kpis.wins}W</span>
          <span className="text-red-400">{kpis.losses}L</span>
          <span className="text-slate-500">Win rate {kpis.win_rate_pct.toFixed(1)}%</span>
          <span className="text-slate-500 hidden sm:inline">·</span>
          <span className="text-slate-300 hidden sm:inline">P.F. {kpis.profit_factor.toFixed(2)}</span>
        </div>
        <button onClick={() => setShowAdd(true)}
          className="px-4 py-2 bg-brand-500 hover:bg-brand-600 text-white text-sm font-medium rounded-lg transition-colors">
          + Add Trade
        </button>
      </div>

      {/* KPI strip */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[
          { label: 'Total P&L',     value: inrSigned(kpis.total_pnl_inr),         color: kpis.total_pnl_inr >= 0 ? 'text-brand-500' : 'text-red-400' },
          { label: 'Win Rate',      value: `${kpis.win_rate_pct.toFixed(1)}%`,     color: kpis.win_rate_pct >= 50 ? 'text-brand-500' : 'text-yellow-400' },
          { label: 'Profit Factor', value: kpis.profit_factor.toFixed(2),          color: kpis.profit_factor >= 1.5 ? 'text-brand-500' : 'text-yellow-400' },
          { label: 'Max Drawdown',  value: inr(kpis.drawdown_pct > 0 ? -kpis.drawdown_pct * 250 : 0), color: 'text-slate-200' },
        ].map(c => (
          <div key={c.label} className="bg-surface-800 rounded-xl border border-surface-700 p-3">
            <div className="text-xs text-slate-400 mb-1">{c.label}</div>
            <div className={`text-xl font-semibold tabular-nums ${c.color}`}>{c.value}</div>
          </div>
        ))}
      </div>

      {/* Charts row */}
      <div className="grid lg:grid-cols-2 gap-5">
        {/* Cumulative equity */}
        {equityChart.length > 1 && (
          <div className="bg-surface-800 rounded-xl border border-surface-700 p-4">
            <div className="text-sm font-medium text-slate-200 mb-4">Cumulative P&L</div>
            <ResponsiveContainer width="100%" height={160}>
              <LineChart data={equityChart} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
                <XAxis dataKey="date" tick={{ fontSize: 10, fill: '#64748b' }} tickLine={false} axisLine={false} interval="preserveStartEnd" />
                <YAxis tick={{ fontSize: 10, fill: '#64748b' }} tickLine={false} axisLine={false}
                  tickFormatter={v => `₹${(v/1000).toFixed(0)}k`} domain={['auto','auto']} width={40} />
                <Tooltip
                  contentStyle={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 8, fontSize: 12 }}
                  formatter={(v: number) => [inr(v), 'Equity']}
                />
                <Line type="monotone" dataKey="equity" stroke="#10b981" strokeWidth={2} dot={{ r: 3, fill: '#10b981' }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}

        {/* P&L by setup */}
        {setupChart.length > 0 && (
          <div className="bg-surface-800 rounded-xl border border-surface-700 p-4">
            <div className="text-sm font-medium text-slate-200 mb-4">P&L by Setup</div>
            <ResponsiveContainer width="100%" height={160}>
              <BarChart data={setupChart} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
                <XAxis dataKey="setup" tick={{ fontSize: 9, fill: '#64748b' }} tickLine={false} axisLine={false} />
                <YAxis tick={{ fontSize: 10, fill: '#64748b' }} tickLine={false} axisLine={false}
                  tickFormatter={v => `₹${v}`} width={40} />
                <Tooltip
                  contentStyle={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 8, fontSize: 12 }}
                  formatter={(v: number, _: string, entry: { payload?: { count?: number; wr?: number } }) => [
                    `${inrSigned(v)} · ${entry.payload?.count ?? 0} trades · WR ${entry.payload?.wr ?? 0}%`, 'Setup'
                  ]}
                />
                <Bar dataKey="pnl" radius={[4, 4, 0, 0]}>
                  {setupChart.map((d, i) => (
                    <Cell key={i} fill={d.pnl >= 0 ? '#10b981' : '#f87171'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* Trade table */}
      <div className="bg-surface-800 rounded-xl border border-surface-700">
        {/* Table controls */}
        <div className="flex flex-wrap items-center gap-3 px-4 py-3 border-b border-surface-700">
          <span className="text-sm font-medium text-slate-200">{filteredTrades.length} trades</span>

          {/* Outcome filter */}
          <div className="flex gap-1">
            {(['all','tp','sl','manual','timeout'] as const).map(o => (
              <button key={o} onClick={() => setOutcomeFilter(o)}
                className={`px-2.5 py-1 text-xs rounded-lg transition-colors ${
                  outcomeFilter === o
                    ? o === 'all' ? 'bg-slate-600 text-white' : OUTCOME_STYLE[o]
                    : 'text-slate-500 hover:text-slate-300'
                }`}>
                {o === 'all' ? 'All' : OUTCOME_LABEL[o]}
              </button>
            ))}
          </div>

          {/* Setup filter */}
          <select value={setupFilter} onChange={e => setSetupFilter(e.target.value)}
            className="bg-surface-900 border border-surface-700 text-xs text-slate-300 px-2.5 py-1 rounded-lg focus:outline-none ml-auto">
            <option value="all">All setups</option>
            {allSetups.map(s => <option key={s} value={s}>{s.replace(/_/g, ' ')}</option>)}
          </select>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[680px]">
            <thead>
              <tr className="text-xs text-slate-400">
                {([
                  ['exit_time', 'Date'],
                  ['symbol',    'Symbol'],
                  ['setup',     'Setup'],
                  [null,        'Entry'],
                  [null,        'Exit'],
                  [null,        'Size'],
                  ['pnl_inr',   'P&L'],
                  [null,        'Outcome'],
                ] as [SortCol | null, string][]).map(([col, label]) => (
                  <th key={label}
                    className={`px-4 py-3 text-left font-medium ${col ? 'cursor-pointer hover:text-slate-200' : ''}`}
                    onClick={col ? () => handleSort(col) : undefined}
                  >
                    {label}
                    {col === sortCol && <span className="ml-1 text-slate-600">{sortDir === 'desc' ? '↓' : '↑'}</span>}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-700/40">
              {filteredTrades.map(t => (
                <tr
                  key={t.id}
                  className="hover:bg-surface-700/30 cursor-pointer transition-colors"
                  onClick={() => setSelected(t)}
                >
                  <td className="px-4 py-3 text-xs text-slate-400 whitespace-nowrap">{shortDate(t.exit_time)}</td>
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-100">{t.symbol}</div>
                    {t.sector && <div className="text-xs text-slate-500">{t.sector}</div>}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-400">{t.setup?.replace(/_/g, ' ')}</td>
                  <td className="px-4 py-3 text-right tabular-nums text-slate-300">₹{t.entry_price?.toFixed(2)}</td>
                  <td className="px-4 py-3 text-right tabular-nums text-slate-300">₹{t.exit_price?.toFixed(2)}</td>
                  <td className="px-4 py-3 text-right tabular-nums text-slate-400 text-xs">{t.volume} sh</td>
                  <td className={`px-4 py-3 text-right tabular-nums font-semibold ${t.pnl_inr >= 0 ? 'text-brand-500' : 'text-red-400'}`}>
                    {inrSigned(t.pnl_inr)}
                    <div className="text-xs font-normal opacity-70">{pctSigned(t.pnl_pct ?? 0)}</div>
                  </td>
                  <td className="px-4 py-3">
                    <span className={`text-xs px-2 py-0.5 rounded-full border ${OUTCOME_STYLE[t.outcome]}`}>
                      {OUTCOME_LABEL[t.outcome]}
                    </span>
                    {t.holding_days != null && (
                      <div className="text-xs text-slate-600 mt-0.5">{t.holding_days}d</div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Modals */}
      {showAddModal  && <AddTradeModal onClose={() => setShowAdd(false)} onSaved={handleMockAdd} />}
      {selectedTrade && <TradeDetail t={selectedTrade} onClose={() => setSelected(null)} />}
    </div>
  )
}
