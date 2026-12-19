import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from 'recharts'
import type { Trade, KPIs } from '../lib/types'

function inr(x: number) {
  const s = Math.abs(x).toLocaleString('en-IN', { minimumFractionDigits: 0, maximumFractionDigits: 0 })
  return (x < 0 ? '−' : '+') + '₹' + s
}

export default function Journal({ trades, kpis }: { trades: Trade[]; kpis: KPIs }) {
  if (trades.length === 0) {
    return (
      <div className="space-y-6">
        <div className="bg-surface-800 rounded-lg border border-surface-700 p-8 text-center">
          <div className="text-slate-400 text-sm mb-2">No trades recorded yet</div>
          <div className="text-slate-500 text-xs mb-3">Log a trade manually from the terminal:</div>
          <code className="text-xs bg-surface-900 text-brand-500 px-3 py-2 rounded block">
            python tools/journal_review.py --add-trade
          </code>
        </div>
        <div className="bg-surface-800 rounded-lg border border-surface-700 p-4">
          <div className="text-sm font-medium text-slate-300 mb-3">Review</div>
          <code className="text-xs text-slate-400 block leading-relaxed">
            python tools/journal_review.py --list<br/>
            python tools/journal_review.py --period weekly<br/>
            python tools/journal_review.py --save
          </code>
        </div>
      </div>
    )
  }

  // Group PnL by setup for the bar chart
  const bySetup: Record<string, number> = {}
  trades.forEach(t => {
    const s = t.setup || 'unknown'
    bySetup[s] = (bySetup[s] || 0) + (t.pnl_inr || 0)
  })
  const chartData = Object.entries(bySetup).map(([setup, pnl]) => ({ setup, pnl: Math.round(pnl) }))

  return (
    <div className="space-y-6">
      {/* KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-center">
        {[
          { label: 'Trades', value: kpis.trades.toString() },
          { label: 'Win Rate', value: `${kpis.win_rate_pct.toFixed(1)}%` },
          { label: 'Total P&L', value: inr(kpis.today_pnl) },
          { label: 'Drawdown', value: `${kpis.drawdown_pct.toFixed(2)}%` },
        ].map(k => (
          <div key={k.label} className="bg-surface-800 rounded-lg border border-surface-700 p-3">
            <div className="text-xs text-slate-400">{k.label}</div>
            <div className="text-xl font-semibold text-slate-100 mt-1">{k.value}</div>
          </div>
        ))}
      </div>

      {/* PnL by setup */}
      {chartData.length > 0 && (
        <div className="bg-surface-800 rounded-lg border border-surface-700 p-4">
          <div className="text-sm font-medium text-slate-300 mb-4">P&amp;L by Setup</div>
          <ResponsiveContainer width="100%" height={160}>
            <BarChart data={chartData} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
              <XAxis dataKey="setup" tick={{ fontSize: 10, fill: '#94a3b8' }} tickLine={false} />
              <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} tickLine={false} axisLine={false}
                tickFormatter={v => `₹${v}`} />
              <Tooltip
                contentStyle={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 6, fontSize: 12 }}
                formatter={(v: number) => [inr(v), 'P&L']}
              />
              <Bar dataKey="pnl" radius={[4, 4, 0, 0]}>
                {chartData.map((d, i) => (
                  <Cell key={i} fill={d.pnl >= 0 ? '#10b981' : '#f87171'} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* Trade table */}
      <div className="bg-surface-800 rounded-lg border border-surface-700 overflow-auto">
        <table className="w-full text-sm min-w-[600px]">
          <thead>
            <tr className="border-b border-surface-700 text-xs text-slate-400">
              <th className="text-left px-4 py-2.5">Symbol</th>
              <th className="text-left px-4 py-2.5">Setup</th>
              <th className="text-right px-4 py-2.5">Entry</th>
              <th className="text-right px-4 py-2.5">Exit</th>
              <th className="text-right px-4 py-2.5">P&amp;L</th>
              <th className="text-left px-4 py-2.5">Outcome</th>
            </tr>
          </thead>
          <tbody>
            {trades.map((t, i) => (
              <tr key={i} className="border-b border-surface-700/50 hover:bg-surface-700/30 transition-colors">
                <td className="px-4 py-2.5 font-medium text-slate-100">{t.symbol}</td>
                <td className="px-4 py-2.5 text-xs text-slate-400">{t.setup}</td>
                <td className="px-4 py-2.5 text-right text-slate-300">₹{t.entry_price?.toFixed(2)}</td>
                <td className="px-4 py-2.5 text-right text-slate-300">₹{t.exit_price?.toFixed(2)}</td>
                <td className={`px-4 py-2.5 text-right font-medium ${(t.pnl_inr ?? 0) >= 0 ? 'text-brand-500' : 'text-red-400'}`}>
                  {inr(t.pnl_inr ?? 0)}
                </td>
                <td className="px-4 py-2.5">
                  <span className={`text-xs px-1.5 py-0.5 rounded ${
                    t.outcome === 'tp' ? 'bg-brand-500/15 text-brand-500' :
                    t.outcome === 'sl' ? 'bg-red-500/15 text-red-400' :
                    'bg-slate-700 text-slate-400'
                  }`}>{t.outcome}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
