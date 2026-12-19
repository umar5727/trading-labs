import { useState } from 'react'
import type { Signal } from '../lib/types'
import { relTime } from '../lib/fmt'

const SETUP_META: Record<string, { color: string; desc: string }> = {
  breakout_20d:   { color: 'bg-blue-500/20 text-blue-400 border-blue-500/30',    desc: 'Price closed above its 20-day high with volume confirmation.' },
  breakout_52w:   { color: 'bg-purple-500/20 text-purple-400 border-purple-500/30', desc: 'New 52-week closing high — strong momentum signal.' },
  ema_crossover:  { color: 'bg-yellow-500/20 text-yellow-400 border-yellow-500/30', desc: 'Fast EMA crossed above slow EMA; price above both.' },
  nr7_breakout:   { color: 'bg-orange-500/20 text-orange-400 border-orange-500/30', desc: 'Narrowest range in 7 days, then closed above yesterday\'s high.' },
  pullback_ema20: { color: 'bg-brand-500/20 text-brand-500 border-brand-500/30',  desc: 'Uptrend with a pullback to EMA20, then reclaimed.' },
}

const ALL_SETUPS = Object.keys(SETUP_META)

function SignalCard({ s, onSelect }: { s: Signal; onSelect: (s: Signal) => void }) {
  const meta = SETUP_META[s.setup] ?? { color: 'bg-slate-700/50 text-slate-400 border-slate-600', desc: '' }
  return (
    <div
      className="bg-surface-800 border border-surface-700 rounded-xl p-4 hover:border-surface-600 cursor-pointer transition-all hover:shadow-lg hover:shadow-black/20"
      onClick={() => onSelect(s)}
    >
      {/* Top row */}
      <div className="flex items-start justify-between mb-3">
        <div>
          <div className="text-lg font-semibold text-slate-100">{s.symbol}</div>
          <div className="text-xs text-slate-500">{s.exchange} · {relTime(s.scanned_at)}</div>
        </div>
        <span className={`text-xs px-2 py-0.5 rounded border font-medium ${meta.color}`}>
          {s.setup.replace(/_/g, ' ')}
        </span>
      </div>

      {/* Price */}
      <div className="text-2xl font-semibold tabular-nums text-slate-100 mb-3">
        ₹{s.close.toFixed(2)}
      </div>

      {/* Detail metrics */}
      <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs mb-3">
        {s.volume_x     && <><span className="text-slate-500">Volume</span><span className="text-slate-200 text-right">{s.volume_x}× avg</span></>}
        {s.prior_high   && <><span className="text-slate-500">Prior 20d high</span><span className="text-slate-200 text-right">₹{s.prior_high}</span></>}
        {s.prior_52w_high && <><span className="text-slate-500">Prior 52w high</span><span className="text-slate-200 text-right">₹{s.prior_52w_high}</span></>}
        {s.ema20        && <><span className="text-slate-500">EMA 20</span><span className="text-slate-200 text-right">₹{s.ema20}</span></>}
        {s.ema50        && <><span className="text-slate-500">EMA 50</span><span className="text-slate-200 text-right">₹{s.ema50}</span></>}
        {s.just_crossed !== undefined && <><span className="text-slate-500">Crossover</span><span className={s.just_crossed ? 'text-brand-500 text-right' : 'text-slate-400 text-right'}>{s.just_crossed ? 'Fresh' : 'Recent'}</span></>}
      </div>

      {/* Footer */}
      <div className="pt-2 border-t border-surface-700 text-xs text-slate-500 leading-relaxed">
        {meta.desc}
      </div>
    </div>
  )
}

function DetailModal({ s, onClose }: { s: Signal; onClose: () => void }) {
  const meta = SETUP_META[s.setup] ?? { color: '', desc: '' }

  // Rough stop/target suggestion (ATR proxy: 2% stop, 2× target for swing)
  const stopPct  = 0.025
  const sugStop   = +(s.close * (1 - stopPct)).toFixed(2)
  const risk      = s.close - sugStop
  const sugTarget = +(s.close + risk * 2).toFixed(2)

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm"
      onClick={e => { if (e.target === e.currentTarget) onClose() }}
    >
      <div className="bg-surface-800 border border-surface-700 rounded-xl shadow-2xl w-full max-w-lg max-h-[90vh] overflow-y-auto">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-surface-700">
          <div>
            <span className="text-lg font-semibold text-slate-100">{s.symbol}</span>
            <span className={`ml-2 text-xs px-2 py-0.5 rounded border font-medium ${meta.color}`}>
              {s.setup.replace(/_/g, ' ')}
            </span>
          </div>
          <button onClick={onClose} className="text-slate-500 hover:text-slate-200 text-xl leading-none">×</button>
        </div>

        <div className="p-5 space-y-5">
          {/* Price summary */}
          <div className="grid grid-cols-2 gap-3">
            <div className="bg-surface-900 rounded-lg p-3">
              <div className="text-xs text-slate-500 mb-1">Last Close</div>
              <div className="text-xl font-semibold text-slate-100">₹{s.close.toFixed(2)}</div>
            </div>
            <div className="bg-surface-900 rounded-lg p-3">
              <div className="text-xs text-slate-500 mb-1">Scanned</div>
              <div className="text-sm text-slate-200">{relTime(s.scanned_at)}</div>
            </div>
          </div>

          {/* Setup info */}
          <div>
            <div className="text-xs font-medium text-slate-400 uppercase tracking-wide mb-2">Setup Details</div>
            <div className="bg-surface-900 rounded-lg p-3 text-xs space-y-2">
              <p className="text-slate-300 leading-relaxed">{meta.desc}</p>
              <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 pt-2 border-t border-surface-700">
                {s.volume_x      && <><span className="text-slate-500">Volume ratio</span><span className="text-slate-200">{s.volume_x}× 20-day avg</span></>}
                {s.prior_high    && <><span className="text-slate-500">Broken level</span><span className="text-slate-200">₹{s.prior_high} (20d high)</span></>}
                {s.prior_52w_high && <><span className="text-slate-500">Broken level</span><span className="text-slate-200">₹{s.prior_52w_high} (52w high)</span></>}
                {s.ema20         && <><span className="text-slate-500">EMA 20</span><span className="text-slate-200">₹{s.ema20}</span></>}
                {s.ema50         && <><span className="text-slate-500">EMA 50</span><span className="text-slate-200">₹{s.ema50}</span></>}
              </div>
            </div>
          </div>

          {/* Suggested trade plan */}
          <div>
            <div className="text-xs font-medium text-slate-400 uppercase tracking-wide mb-2">
              Suggested Plan <span className="text-slate-600 normal-case">(illustrative — verify with exit planner)</span>
            </div>
            <div className="bg-surface-900 rounded-lg p-3 grid grid-cols-3 gap-3 text-center text-xs">
              <div>
                <div className="text-slate-500 mb-1">Entry</div>
                <div className="text-slate-200 font-medium">₹{s.close.toFixed(2)}</div>
                <div className="text-slate-600">at close</div>
              </div>
              <div>
                <div className="text-red-400 mb-1">Stop</div>
                <div className="text-red-400 font-medium">₹{sugStop}</div>
                <div className="text-slate-600">−2.5%</div>
              </div>
              <div>
                <div className="text-brand-500 mb-1">Target</div>
                <div className="text-brand-500 font-medium">₹{sugTarget}</div>
                <div className="text-slate-600">1:2 R/R</div>
              </div>
            </div>
          </div>

          {/* CLI command */}
          <div>
            <div className="text-xs font-medium text-slate-400 uppercase tracking-wide mb-2">Plan This Trade</div>
            <div className="bg-surface-900 rounded-lg p-3 font-mono text-xs text-brand-500 leading-relaxed break-all">
              python india-exit/exit.py plan --symbol {s.symbol} --entry {s.close.toFixed(2)} --stop pct:2.5 --target 2R --write
            </div>
          </div>

          <p className="text-xs text-slate-600 italic">
            Not financial advice. A signal is not a buy recommendation. Always confirm with the exit planner and risk check.
          </p>
        </div>
      </div>
    </div>
  )
}

export default function Signals({ signals }: { signals: Signal[] }) {
  const [setupFilter, setSetupFilter] = useState<string>('all')
  const [selected, setSelected] = useState<Signal | null>(null)
  const [sort, setSort] = useState<'time' | 'symbol' | 'setup'>('time')

  const filtered = signals
    .filter(s => setupFilter === 'all' || s.setup === setupFilter)
    .slice()
    .sort((a, b) => {
      if (sort === 'symbol') return a.symbol.localeCompare(b.symbol)
      if (sort === 'setup')  return a.setup.localeCompare(b.setup)
      return new Date(b.scanned_at).getTime() - new Date(a.scanned_at).getTime()
    })

  const activeSetsups = [...new Set(signals.map(s => s.setup))]

  if (signals.length === 0) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="text-center">
          <div className="text-5xl mb-4">📊</div>
          <div className="text-slate-300 font-medium mb-1">No signals yet today</div>
          <div className="text-slate-500 text-sm mb-4">Run the swing scanner to find setups</div>
          <code className="block text-xs bg-surface-800 text-brand-500 px-4 py-2.5 rounded-lg border border-surface-700">
            python tools/swing_scan.py --write
          </code>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {/* Controls */}
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-sm text-slate-400">{filtered.length} of {signals.length} signal{signals.length !== 1 ? 's' : ''}</span>

        {/* Setup filter chips */}
        <div className="flex flex-wrap gap-1.5">
          <button
            onClick={() => setSetupFilter('all')}
            className={`px-3 py-1 text-xs rounded-full border transition-colors ${
              setupFilter === 'all'
                ? 'bg-brand-500 border-brand-500 text-white'
                : 'bg-transparent border-surface-600 text-slate-400 hover:text-slate-200'
            }`}
          >All</button>
          {activeSetsups.map(s => {
            const meta = SETUP_META[s]
            return (
              <button key={s}
                onClick={() => setSetupFilter(setupFilter === s ? 'all' : s)}
                className={`px-3 py-1 text-xs rounded-full border transition-colors ${
                  setupFilter === s ? (meta?.color ?? 'bg-slate-600 text-white border-slate-500') : 'bg-transparent border-surface-600 text-slate-400 hover:text-slate-200'
                }`}
              >
                {s.replace(/_/g, ' ')}
              </button>
            )
          })}
        </div>

        {/* Sort */}
        <div className="ml-auto flex items-center gap-1.5">
          <span className="text-xs text-slate-500">Sort:</span>
          {(['time', 'symbol', 'setup'] as const).map(o => (
            <button key={o}
              onClick={() => setSort(o)}
              className={`px-2.5 py-1 text-xs rounded transition-colors ${sort === o ? 'bg-surface-700 text-slate-200' : 'text-slate-500 hover:text-slate-300'}`}
            >{o}</button>
          ))}
        </div>
      </div>

      {/* Grid */}
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {filtered.map((s, i) => (
          <SignalCard key={i} s={s} onSelect={setSelected} />
        ))}
      </div>

      {/* Detail modal */}
      {selected && <DetailModal s={selected} onClose={() => setSelected(null)} />}
    </div>
  )
}
