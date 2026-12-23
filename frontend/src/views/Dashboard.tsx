import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine, CartesianGrid } from 'recharts'
import type { AppState } from '../lib/types'
import { inr, inrSigned, pctSigned, relTime } from '../lib/fmt'

const SETUP_COLORS: Record<string, string> = {
  breakout_20d:   'bg-blue-500/20 text-blue-400 border-blue-500/30',
  breakout_52w:   'bg-purple-500/20 text-purple-400 border-purple-500/30',
  ema_crossover:  'bg-yellow-500/20 text-yellow-400 border-yellow-500/30',
  nr7_breakout:   'bg-orange-500/20 text-orange-400 border-orange-500/30',
  pullback_ema20: 'bg-brand-500/20 text-brand-500 border-brand-500/30',
}

function KPICard({
  label, value, sub, color = 'text-slate-100', border = '',
}: { label: string; value: string; sub?: string; color?: string; border?: string }) {
  return (
    <div className={`bg-surface-800 rounded-xl p-4 border ${border || 'border-surface-700'}`}>
      <div className="text-xs text-slate-400 mb-1">{label}</div>
      <div className={`text-2xl font-semibold tabular-nums ${color}`}>{value}</div>
      {sub && <div className="text-xs text-slate-500 mt-1">{sub}</div>}
    </div>
  )
}

function StatRow({ label, value, accent }: { label: string; value: string; accent?: boolean }) {
  return (
    <div className="flex justify-between items-center py-1.5 border-b border-surface-700/50 last:border-0">
      <span className="text-xs text-slate-400">{label}</span>
      <span className={`text-sm font-medium tabular-nums ${accent ? 'text-brand-500' : 'text-slate-200'}`}>{value}</span>
    </div>
  )
}

export default function Dashboard({ state, onRefresh }: { state: AppState; onRefresh: () => void }) {
  const { kpis, equity_curve, signals } = state

  const chartData = equity_curve.map(p => ({
    date: new Date(p.time * 1000).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' }),
    equity: Math.round(p.equity),
  }))

  const startEquity = equity_curve[0]?.equity ?? 25000
  const totalReturn = kpis.equity - startEquity
  const totalReturnPct = startEquity > 0 ? (totalReturn / startEquity) * 100 : 0

  const pnlColor   = kpis.today_pnl  >= 0 ? 'text-brand-500' : 'text-red-400'
  const totalColor = totalReturn      >= 0 ? 'text-brand-500' : 'text-red-400'
  const ddBorder   = kpis.drawdown_pct > kpis.dd_limit_pct * 0.75 ? 'border-red-500/40' : ''

  return (
    <div className="space-y-5">

      {/* ── KPI row ── */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <KPICard
          label="Portfolio Value"
          value={inr(kpis.equity)}
          sub={`Cash ${inr(kpis.balance)}`}
        />
        <KPICard
          label="Today P&L"
          value={inrSigned(kpis.today_pnl)}
          sub={pctSigned(kpis.today_pnl_pct)}
          color={pnlColor}
        />
        <KPICard
          label="Total Return"
          value={inrSigned(totalReturn)}
          sub={`${totalReturnPct >= 0 ? '+' : ''}${totalReturnPct.toFixed(2)}% since start`}
          color={totalColor}
        />
        <KPICard
          label="Drawdown"
          value={`${kpis.drawdown_pct.toFixed(2)}%`}
          sub={`Kill limit ${kpis.dd_limit_pct}%`}
          color={kpis.drawdown_pct > kpis.dd_limit_pct * 0.75 ? 'text-red-400' : 'text-slate-100'}
          border={ddBorder}
        />
      </div>

      {/* ── Main 2-col layout ── */}
      <div className="grid lg:grid-cols-3 gap-5">

        {/* Equity curve — 2/3 width */}
        <div className="lg:col-span-2 bg-surface-800 rounded-xl border border-surface-700 p-4">
          <div className="flex items-center justify-between mb-4">
            <span className="text-sm font-medium text-slate-200">Equity Curve</span>
            <span className="text-xs text-slate-500">{chartData.length} days</span>
          </div>
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={chartData} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
              <XAxis
                dataKey="date"
                tick={{ fontSize: 10, fill: '#64748b' }}
                tickLine={false} axisLine={false}
                interval={Math.floor(chartData.length / 6)}
              />
              <YAxis
                tick={{ fontSize: 10, fill: '#64748b' }}
                tickLine={false} axisLine={false}
                tickFormatter={v => `₹${(v / 1000).toFixed(0)}k`}
                domain={['auto', 'auto']}
                width={44}
              />
              <Tooltip
                contentStyle={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 8, fontSize: 12 }}
                formatter={(v: number) => [inr(v), 'Equity']}
                labelStyle={{ color: '#94a3b8' }}
              />
              <ReferenceLine y={startEquity} stroke="#334155" strokeDasharray="4 2" />
              <Line
                type="monotone" dataKey="equity"
                stroke="#10b981" strokeWidth={2}
                dot={false} activeDot={{ r: 4, fill: '#10b981' }}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>

        {/* Stats sidebar — 1/3 width */}
        <div className="space-y-3">
          <div className="bg-surface-800 rounded-xl border border-surface-700 p-4">
            <div className="text-xs font-medium text-slate-400 mb-3 uppercase tracking-wide">Performance</div>
            <StatRow label="Win Rate"      value={`${kpis.win_rate_pct.toFixed(1)}%`} accent />
            <StatRow label="Profit Factor" value={kpis.profit_factor.toFixed(2)} accent />
            <StatRow label="Avg Trade"     value={inrSigned(kpis.avg_pnl_inr)} />
            <StatRow label="Total Trades"  value={`${kpis.trades} (${kpis.wins}W / ${kpis.losses}L)`} />
            <StatRow label="Best Setup"    value={kpis.best_setup?.replace(/_/g, ' ') ?? '—'} />
          </div>

          <div className="bg-surface-800 rounded-xl border border-surface-700 p-4">
            <div className="text-xs font-medium text-slate-400 mb-3 uppercase tracking-wide">Status</div>
            <StatRow label="Mode"       value={state.mode} />
            <StatRow label="Signals"    value={`${signals.length} today`} />
            <StatRow
              label="Last Scan"
              value={state.last_scan ? relTime(state.last_scan) : '—'}
            />
            {state.last_daily_run && (
              <StatRow
                label="Last daily run"
                value={`${state.last_daily_run.opened} opened · ${state.last_daily_run.closed} closed`}
              />
            )}
          </div>
        </div>
      </div>

      {/* ── Open paper positions ── */}
      {(state.positions?.length ?? 0) > 0 && (
        <div className="bg-surface-800 rounded-xl border border-surface-700">
          <div className="flex items-center justify-between px-4 py-3 border-b border-surface-700">
            <span className="text-sm font-medium text-slate-200">Open Paper Positions</span>
            <span className="text-xs text-slate-500">{state.positions.length} holding</span>
          </div>
          <div className="divide-y divide-surface-700/50">
            {state.positions.map((p, i) => {
              const heldDays = Math.max(0, Math.floor((Date.now() - new Date(p.opened_at).getTime()) / 86400000))
              return (
                <div key={i} className="flex items-center justify-between px-4 py-3 hover:bg-surface-700/30 transition-colors">
                  <div className="flex items-center gap-3">
                    <span className="font-medium text-slate-100">{p.symbol}</span>
                    <span className="text-xs bg-brand-500/15 text-brand-500 px-2 py-0.5 rounded">
                      {p.setup.replace(/_/g, ' ')}
                    </span>
                  </div>
                  <div className="flex items-center gap-6 text-right text-xs">
                    <div><div className="text-slate-500">Entry</div><div className="text-slate-200">₹{p.entry_price.toFixed(2)}</div></div>
                    <div><div className="text-slate-500">Stop</div><div className="text-red-400">₹{p.stop_loss.toFixed(2)}</div></div>
                    <div><div className="text-slate-500">Target</div><div className="text-brand-500">₹{p.target.toFixed(2)}</div></div>
                    <div className="hidden sm:block"><div className="text-slate-500">Size</div><div className="text-slate-200">{p.volume} sh</div></div>
                    <div className="hidden md:block"><div className="text-slate-500">Held</div><div className="text-slate-200">{heldDays}d / {p.max_holding_days}d</div></div>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {/* ── Today's signals ── */}
      <div className="bg-surface-800 rounded-xl border border-surface-700">
        <div className="flex items-center justify-between px-4 py-3 border-b border-surface-700">
          <span className="text-sm font-medium text-slate-200">Today's Signals</span>
          {signals.length > 0 && (
            <span className="text-xs text-slate-500">{signals.length} setup{signals.length !== 1 ? 's' : ''}</span>
          )}
        </div>

        {signals.length === 0 ? (
          <div className="p-8 text-center">
            <div className="text-slate-500 text-sm mb-3">No signals yet today</div>
            <button
              onClick={onRefresh}
              className="px-4 py-2 bg-brand-500 text-white text-xs font-medium rounded-lg hover:bg-brand-600 transition-colors"
            >
              Refresh
            </button>
          </div>
        ) : (
          <div className="divide-y divide-surface-700/50">
            {signals.map((s, i) => (
              <div key={i} className="flex items-center justify-between px-4 py-3 hover:bg-surface-700/30 transition-colors">
                <div className="flex items-center gap-3">
                  <div>
                    <span className="font-medium text-slate-100">{s.symbol}</span>
                    <span className="ml-1.5 text-xs text-slate-500">{s.exchange}</span>
                  </div>
                  <span className={`text-xs px-2 py-0.5 rounded border font-medium ${SETUP_COLORS[s.setup] ?? 'bg-slate-700/50 text-slate-400 border-slate-600'}`}>
                    {s.setup.replace(/_/g, ' ')}
                  </span>
                </div>
                <div className="flex items-center gap-6 text-right">
                  {s.volume_x && (
                    <div className="hidden sm:block">
                      <div className="text-xs text-slate-500">Volume</div>
                      <div className="text-sm text-slate-200">{s.volume_x}×</div>
                    </div>
                  )}
                  <div>
                    <div className="text-xs text-slate-500">Close</div>
                    <div className="text-sm font-medium text-slate-100">₹{s.close.toFixed(2)}</div>
                  </div>
                  <div className="hidden md:block text-xs text-slate-600 w-16">
                    {relTime(s.scanned_at)}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

    </div>
  )
}
