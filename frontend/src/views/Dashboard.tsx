import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine } from 'recharts'
import type { AppState } from '../lib/types'

function KPICard({ label, value, sub, color = 'text-slate-100' }: {
  label: string; value: string; sub?: string; color?: string
}) {
  return (
    <div className="bg-surface-800 rounded-lg p-4 border border-surface-700">
      <div className="text-xs text-slate-400 mb-1">{label}</div>
      <div className={`text-2xl font-semibold ${color}`}>{value}</div>
      {sub && <div className="text-xs text-slate-500 mt-1">{sub}</div>}
    </div>
  )
}

function inr(x: number) {
  const abs = Math.abs(x)
  const s = abs.toLocaleString('en-IN', { minimumFractionDigits: 0, maximumFractionDigits: 0 })
  return (x < 0 ? '−' : '') + '₹' + s
}

export default function Dashboard({ state, onRefresh }: { state: AppState; onRefresh: () => void }) {
  const { kpis, equity_curve, signals } = state

  const chartData = equity_curve.map(p => ({
    time: new Date(p.time * 1000).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' }),
    equity: Math.round(p.equity),
  }))

  const pnlColor = kpis.today_pnl >= 0 ? 'text-brand-500' : 'text-red-400'
  const ddColor  = kpis.drawdown_pct > kpis.dd_limit_pct * 0.75 ? 'text-red-400' : 'text-slate-100'

  return (
    <div className="space-y-6">
      {/* KPI row */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <KPICard label="Equity" value={inr(kpis.equity)} sub={`Balance ${inr(kpis.balance)}`} />
        <KPICard
          label="Today P&L"
          value={`${kpis.today_pnl >= 0 ? '+' : ''}${inr(kpis.today_pnl)}`}
          sub={`${kpis.today_pnl_pct >= 0 ? '+' : ''}${kpis.today_pnl_pct.toFixed(2)}%`}
          color={pnlColor}
        />
        <KPICard
          label="Win Rate"
          value={`${kpis.win_rate_pct.toFixed(1)}%`}
          sub={`${kpis.trades} trades`}
        />
        <KPICard
          label="Drawdown"
          value={`${kpis.drawdown_pct.toFixed(2)}%`}
          sub={`Limit ${kpis.dd_limit_pct}%`}
          color={ddColor}
        />
      </div>

      {/* Equity curve */}
      <div className="bg-surface-800 rounded-lg border border-surface-700 p-4">
        <div className="text-sm font-medium text-slate-300 mb-4">Equity Curve</div>
        <ResponsiveContainer width="100%" height={200}>
          <LineChart data={chartData} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
            <XAxis dataKey="time" tick={{ fontSize: 10, fill: '#94a3b8' }} tickLine={false} axisLine={false} interval="preserveStartEnd" />
            <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} tickLine={false} axisLine={false}
              tickFormatter={v => `₹${(v/1000).toFixed(0)}k`} domain={['auto','auto']} />
            <Tooltip
              contentStyle={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 6, fontSize: 12 }}
              formatter={(v: number) => [inr(v), 'Equity']}
            />
            <ReferenceLine y={25000} stroke="#475569" strokeDasharray="4 2" />
            <Line type="monotone" dataKey="equity" stroke="#10b981" strokeWidth={2} dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>

      {/* Recent signals */}
      {signals.length > 0 && (
        <div className="bg-surface-800 rounded-lg border border-surface-700 p-4">
          <div className="text-sm font-medium text-slate-300 mb-3">Today's Signals</div>
          <div className="space-y-2">
            {signals.slice(0, 5).map((s, i) => (
              <div key={i} className="flex items-center justify-between text-sm py-2 border-b border-surface-700 last:border-0">
                <div>
                  <span className="font-medium text-slate-200">{s.symbol}</span>
                  <span className="ml-2 text-xs bg-brand-500/15 text-brand-500 px-1.5 py-0.5 rounded">{s.setup}</span>
                </div>
                <div className="text-right">
                  <div className="text-slate-200">₹{s.close.toFixed(2)}</div>
                  {s.volume_x && <div className="text-xs text-slate-500">vol {s.volume_x}×</div>}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {signals.length === 0 && (
        <div className="bg-surface-800 rounded-lg border border-surface-700 p-8 text-center">
          <div className="text-slate-400 text-sm">No signals today</div>
          <div className="text-slate-600 text-xs mt-1">Run the swing scan to find setups</div>
          <button onClick={onRefresh} className="mt-3 px-4 py-2 bg-brand-500 text-white text-xs rounded-lg hover:bg-brand-600 transition-colors">
            Scan Now
          </button>
        </div>
      )}
    </div>
  )
}
