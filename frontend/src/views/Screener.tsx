import { useState } from 'react'
import type { ScreenedStock } from '../lib/types'

export default function Screener({ stocks }: { stocks: ScreenedStock[] }) {
  const [filter, setFilter] = useState<'all' | 'pass' | 'fail'>('pass')
  const [search, setSearch] = useState('')

  const visible = stocks.filter(s => {
    if (filter === 'pass' && !s.passes) return false
    if (filter === 'fail' && s.passes) return false
    if (search && !s.symbol.includes(search.toUpperCase()) && !s.name.toLowerCase().includes(search.toLowerCase())) return false
    return true
  })

  const passed = stocks.filter(s => s.passes).length
  const failed = stocks.filter(s => !s.passes).length

  return (
    <div className="space-y-4">
      {/* Stats */}
      <div className="flex gap-4 text-sm">
        <span className="text-brand-500 font-medium">{passed} passed</span>
        <span className="text-red-400">{failed} failed</span>
        <span className="text-slate-500">{stocks.length} total</span>
      </div>

      {/* Controls */}
      <div className="flex flex-wrap gap-3">
        <input
          type="text"
          placeholder="Search symbol or name…"
          value={search}
          onChange={e => setSearch(e.target.value)}
          className="bg-surface-800 border border-surface-700 text-sm text-slate-200 px-3 py-1.5 rounded-lg w-56 placeholder-slate-500 focus:outline-none focus:border-brand-500"
        />
        <div className="flex gap-1">
          {(['all','pass','fail'] as const).map(f => (
            <button key={f} onClick={() => setFilter(f)}
              className={`px-3 py-1.5 text-xs rounded-lg transition-colors ${
                filter === f ? 'bg-brand-500 text-white' : 'bg-surface-800 text-slate-400 hover:text-slate-200'
              }`}>
              {f.charAt(0).toUpperCase() + f.slice(1)}
            </button>
          ))}
        </div>
      </div>

      {stocks.length === 0 && (
        <div className="bg-surface-800 rounded-lg border border-surface-700 p-8 text-center">
          <div className="text-slate-400 text-sm mb-2">No screener data yet</div>
          <code className="text-xs bg-surface-900 text-brand-500 px-3 py-2 rounded block">
            python tools/fundamental_screen.py --universe nifty500 --no-halal
          </code>
        </div>
      )}

      {/* Table */}
      {visible.length > 0 && (
        <div className="bg-surface-800 rounded-lg border border-surface-700 overflow-auto">
          <table className="w-full text-sm min-w-[640px]">
            <thead>
              <tr className="border-b border-surface-700 text-xs text-slate-400">
                <th className="text-left px-4 py-2.5">Symbol</th>
                <th className="text-left px-4 py-2.5">Industry</th>
                <th className="text-right px-4 py-2.5">ROCE %</th>
                <th className="text-right px-4 py-2.5">D/E</th>
                <th className="text-right px-4 py-2.5">Int. Cov.</th>
                <th className="text-left px-4 py-2.5">Status</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((s, i) => (
                <tr key={i} className="border-b border-surface-700/50 hover:bg-surface-700/30 transition-colors">
                  <td className="px-4 py-2.5">
                    <div className="font-medium text-slate-100">{s.symbol}</div>
                    <div className="text-xs text-slate-500">{s.name}</div>
                  </td>
                  <td className="px-4 py-2.5 text-slate-400 text-xs">{s.industry}</td>
                  <td className="px-4 py-2.5 text-right">
                    <span className={s.roce_pct >= 15 ? 'text-brand-500' : 'text-red-400'}>
                      {s.roce_pct?.toFixed(1)}%
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    <span className={s.debt_equity <= 0.5 ? 'text-brand-500' : 'text-red-400'}>
                      {s.debt_equity?.toFixed(2)}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-right">
                    <span className={!s.interest_coverage || s.interest_coverage >= 3 ? 'text-slate-300' : 'text-red-400'}>
                      {s.interest_coverage?.toFixed(1)}×
                    </span>
                  </td>
                  <td className="px-4 py-2.5">
                    {s.passes
                      ? <span className="text-xs bg-brand-500/15 text-brand-500 px-2 py-0.5 rounded">PASS</span>
                      : <div>
                          <span className="text-xs bg-red-500/15 text-red-400 px-2 py-0.5 rounded">FAIL</span>
                          <div className="text-xs text-slate-500 mt-0.5">{s.fail_reasons[0]}</div>
                        </div>
                    }
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
