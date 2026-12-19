import type { Signal } from '../lib/types'

const SETUP_COLORS: Record<string, string> = {
  breakout_20d:   'bg-blue-500/15 text-blue-400',
  breakout_52w:   'bg-purple-500/15 text-purple-400',
  ema_crossover:  'bg-yellow-500/15 text-yellow-400',
  nr7_breakout:   'bg-orange-500/15 text-orange-400',
  pullback_ema20: 'bg-brand-500/15 text-brand-500',
}

export default function Signals({ signals }: { signals: Signal[] }) {
  if (signals.length === 0) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="text-center text-slate-400">
          <div className="text-4xl mb-2">📊</div>
          <div>No signals yet. Run the swing scan from the terminal:</div>
          <code className="block mt-2 text-xs bg-surface-800 text-brand-500 px-3 py-2 rounded">
            python tools/swing_scan.py --write
          </code>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="text-sm text-slate-400">{signals.length} setup{signals.length !== 1 ? 's' : ''} found</div>
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {signals.map((s, i) => (
          <div key={i} className="bg-surface-800 rounded-lg border border-surface-700 p-4">
            <div className="flex items-start justify-between mb-3">
              <div>
                <div className="font-semibold text-slate-100">{s.symbol}</div>
                <div className="text-xs text-slate-500">{s.exchange}</div>
              </div>
              <span className={`text-xs px-2 py-0.5 rounded font-medium ${SETUP_COLORS[s.setup] ?? 'bg-slate-700 text-slate-300'}`}>
                {s.setup.replace(/_/g, ' ')}
              </span>
            </div>

            <div className="text-xl font-semibold text-slate-100 mb-3">₹{s.close.toFixed(2)}</div>

            <div className="space-y-1 text-xs text-slate-400">
              {s.volume_x && <div>Volume: <span className="text-slate-200">{s.volume_x}× avg</span></div>}
              {s.ema20   && <div>EMA20: <span className="text-slate-200">₹{s.ema20}</span></div>}
              {s.ema50   && <div>EMA50: <span className="text-slate-200">₹{s.ema50}</span></div>}
              <div className="text-slate-500 pt-1">{s.label}</div>
            </div>

            <div className="mt-3 pt-3 border-t border-surface-700 text-xs text-slate-500">
              Scanned {new Date(s.scanned_at).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })} IST
            </div>

            <div className="mt-3 text-xs text-slate-500 italic">
              Confirm with exit planner before trading
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
