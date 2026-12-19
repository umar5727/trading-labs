import { useState } from 'react'
import type { ScreenedStock } from '../lib/types'

type SortKey = 'symbol' | 'roce_pct' | 'debt_equity' | 'interest_coverage' | 'market_cap_cr'
type SortDir = 'asc' | 'desc'

function RoceBadge({ v }: { v: number }) {
  const color = v >= 25 ? 'text-brand-500' : v >= 15 ? 'text-yellow-400' : 'text-red-400'
  return <span className={`font-medium tabular-nums ${color}`}>{v.toFixed(1)}%</span>
}

function DEBadge({ v }: { v: number }) {
  const color = v <= 0.3 ? 'text-brand-500' : v <= 0.5 ? 'text-yellow-400' : 'text-red-400'
  return <span className={`font-medium tabular-nums ${color}`}>{v.toFixed(2)}</span>
}

function ICBadge({ v }: { v: number }) {
  if (!v) return <span className="text-slate-600">—</span>
  const color = v >= 10 ? 'text-brand-500' : v >= 3 ? 'text-yellow-400' : 'text-red-400'
  return <span className={`font-medium tabular-nums ${color}`}>{v.toFixed(1)}×</span>
}

function SortBtn({
  col, current, dir, onSort,
}: { col: SortKey; current: SortKey; dir: SortDir; onSort: (k: SortKey) => void }) {
  const active = col === current
  return (
    <button
      onClick={() => onSort(col)}
      className={`flex items-center gap-0.5 hover:text-slate-200 transition-colors ${active ? 'text-slate-200' : 'text-slate-400'}`}
    >
      {col === 'symbol'           ? 'Symbol'
       : col === 'roce_pct'        ? 'ROCE %'
       : col === 'debt_equity'     ? 'D/E'
       : col === 'interest_coverage' ? 'Int. Cov.'
       : 'Mkt Cap'}
      <span className="text-slate-600 text-xs">
        {active ? (dir === 'desc' ? ' ↓' : ' ↑') : ' ↕'}
      </span>
    </button>
  )
}

export default function Screener({ stocks }: { stocks: ScreenedStock[] }) {
  const [filter, setFilter]   = useState<'all' | 'pass' | 'fail'>('pass')
  const [search, setSearch]   = useState('')
  const [sector, setSector]   = useState('all')
  const [sortKey, setSortKey] = useState<SortKey>('roce_pct')
  const [sortDir, setSortDir] = useState<SortDir>('desc')
  const [expanded, setExpanded] = useState<string | null>(null)

  const industries = ['all', ...Array.from(new Set(stocks.map(s => s.industry))).sort()]

  function handleSort(k: SortKey) {
    if (k === sortKey) setSortDir(d => d === 'desc' ? 'asc' : 'desc')
    else { setSortKey(k); setSortDir('desc') }
  }

  const visible = stocks
    .filter(s => {
      if (filter === 'pass' && !s.passes) return false
      if (filter === 'fail' &&  s.passes) return false
      if (sector !== 'all' && s.industry !== sector) return false
      if (search) {
        const q = search.toUpperCase()
        return s.symbol.includes(q) || s.name.toUpperCase().includes(q) || s.industry.toUpperCase().includes(q)
      }
      return true
    })
    .slice()
    .sort((a, b) => {
      let va = a[sortKey] ?? 0
      let vb = b[sortKey] ?? 0
      if (sortKey === 'symbol') {
        va = a.symbol.charCodeAt(0)
        vb = b.symbol.charCodeAt(0)
      }
      return sortDir === 'desc' ? (vb as number) - (va as number) : (va as number) - (vb as number)
    })

  const passed = stocks.filter(s =>  s.passes).length
  const failed = stocks.filter(s => !s.passes).length

  return (
    <div className="space-y-4">

      {/* Summary strip */}
      <div className="grid grid-cols-3 gap-3">
        {[
          { label: 'Passed', count: passed, color: 'text-brand-500 border-brand-500/30 bg-brand-500/10' },
          { label: 'Failed', count: failed, color: 'text-red-400 border-red-500/30 bg-red-500/10' },
          { label: 'Total',  count: stocks.length, color: 'text-slate-300 border-surface-600 bg-surface-700/50' },
        ].map(c => (
          <div key={c.label} className={`rounded-xl border p-3 text-center ${c.color}`}>
            <div className={`text-2xl font-semibold tabular-nums`}>{c.count}</div>
            <div className="text-xs mt-0.5 opacity-70">{c.label}</div>
          </div>
        ))}
      </div>

      {/* Controls */}
      <div className="flex flex-wrap gap-3 items-center">
        <input
          type="text"
          placeholder="Search symbol, name, sector…"
          value={search}
          onChange={e => setSearch(e.target.value)}
          className="bg-surface-800 border border-surface-700 text-sm text-slate-200 px-3 py-1.5 rounded-lg w-60 placeholder-slate-500 focus:outline-none focus:border-brand-500 transition-colors"
        />

        {/* Pass/Fail filter */}
        <div className="flex gap-1">
          {(['all','pass','fail'] as const).map(f => (
            <button key={f} onClick={() => setFilter(f)}
              className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-colors ${
                filter === f ? 'bg-brand-500 text-white' : 'bg-surface-800 border border-surface-700 text-slate-400 hover:text-slate-200'
              }`}>
              {f.charAt(0).toUpperCase() + f.slice(1)}
            </button>
          ))}
        </div>

        {/* Sector filter */}
        <select
          value={sector}
          onChange={e => setSector(e.target.value)}
          className="bg-surface-800 border border-surface-700 text-sm text-slate-300 px-3 py-1.5 rounded-lg focus:outline-none focus:border-brand-500"
        >
          {industries.map(ind => (
            <option key={ind} value={ind}>{ind === 'all' ? 'All sectors' : ind}</option>
          ))}
        </select>

        <span className="text-xs text-slate-500 ml-auto">{visible.length} shown</span>
      </div>

      {stocks.length === 0 && (
        <div className="bg-surface-800 rounded-xl border border-surface-700 p-10 text-center">
          <div className="text-5xl mb-4">🔍</div>
          <div className="text-slate-300 font-medium mb-2">No screener data yet</div>
          <div className="text-slate-500 text-sm mb-4">Run the fundamental screener to populate this table</div>
          <code className="text-xs bg-surface-900 text-brand-500 px-4 py-2.5 rounded-lg border border-surface-700 block">
            python tools/fundamental_screen.py --universe nifty500 --no-halal
          </code>
        </div>
      )}

      {/* Table */}
      {visible.length > 0 && (
        <div className="bg-surface-800 rounded-xl border border-surface-700 overflow-x-auto">
          <table className="w-full text-sm min-w-[700px]">
            <thead>
              <tr className="border-b border-surface-700 text-xs">
                <th className="text-left px-4 py-3">
                  <SortBtn col="symbol" current={sortKey} dir={sortDir} onSort={handleSort} />
                </th>
                <th className="text-left px-4 py-3 text-slate-400">Sector</th>
                <th className="text-right px-4 py-3">
                  <SortBtn col="roce_pct" current={sortKey} dir={sortDir} onSort={handleSort} />
                </th>
                <th className="text-right px-4 py-3">
                  <SortBtn col="debt_equity" current={sortKey} dir={sortDir} onSort={handleSort} />
                </th>
                <th className="text-right px-4 py-3">
                  <SortBtn col="interest_coverage" current={sortKey} dir={sortDir} onSort={handleSort} />
                </th>
                <th className="text-right px-4 py-3">
                  <SortBtn col="market_cap_cr" current={sortKey} dir={sortDir} onSort={handleSort} />
                </th>
                <th className="text-left px-4 py-3 text-slate-400">Status</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((s) => (
                <>
                  <tr
                    key={s.symbol}
                    className={`border-b border-surface-700/40 hover:bg-surface-700/30 cursor-pointer transition-colors ${expanded === s.symbol ? 'bg-surface-700/20' : ''}`}
                    onClick={() => setExpanded(expanded === s.symbol ? null : s.symbol)}
                  >
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-100">{s.symbol}</div>
                      <div className="text-xs text-slate-500 truncate max-w-[140px]">{s.name}</div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-400">{s.industry}</td>
                    <td className="px-4 py-3 text-right"><RoceBadge v={s.roce_pct} /></td>
                    <td className="px-4 py-3 text-right"><DEBadge   v={s.debt_equity} /></td>
                    <td className="px-4 py-3 text-right"><ICBadge   v={s.interest_coverage} /></td>
                    <td className="px-4 py-3 text-right text-xs text-slate-400">
                      {s.market_cap_cr ? `₹${(s.market_cap_cr / 1000).toFixed(0)}k Cr` : '—'}
                    </td>
                    <td className="px-4 py-3">
                      {s.passes
                        ? <span className="text-xs bg-brand-500/15 text-brand-500 border border-brand-500/20 px-2 py-0.5 rounded-full">✓ PASS</span>
                        : <span className="text-xs bg-red-500/15 text-red-400 border border-red-500/20 px-2 py-0.5 rounded-full">✗ FAIL</span>
                      }
                    </td>
                  </tr>

                  {/* Expanded detail row */}
                  {expanded === s.symbol && (
                    <tr key={`${s.symbol}-detail`} className="bg-surface-900/50">
                      <td colSpan={7} className="px-6 py-4">
                        <div className="grid sm:grid-cols-2 gap-4">
                          <div>
                            <div className="text-xs font-medium text-slate-400 uppercase tracking-wide mb-2">Metrics</div>
                            <div className="space-y-1 text-xs">
                              {s.roe_pct         && <div className="flex justify-between"><span className="text-slate-500">ROE</span><span className="text-slate-200">{s.roe_pct.toFixed(1)}%</span></div>}
                              {s.pe_ratio        && <div className="flex justify-between"><span className="text-slate-500">P/E</span><span className="text-slate-200">{s.pe_ratio.toFixed(1)}×</span></div>}
                              {s.ocf_latest_cr   && <div className="flex justify-between"><span className="text-slate-500">Op. Cash Flow</span><span className="text-slate-200">₹{s.ocf_latest_cr.toLocaleString('en-IN')} Cr</span></div>}
                              {s.market_cap_cr   && <div className="flex justify-between"><span className="text-slate-500">Market Cap</span><span className="text-slate-200">₹{(s.market_cap_cr / 1000).toFixed(0)}k Cr</span></div>}
                            </div>
                          </div>
                          {!s.passes && (
                            <div>
                              <div className="text-xs font-medium text-red-400 uppercase tracking-wide mb-2">Why it failed</div>
                              <ul className="space-y-1">
                                {s.fail_reasons.map((r, i) => (
                                  <li key={i} className="text-xs text-red-300/80 flex gap-1.5">
                                    <span className="text-red-500 mt-0.5">•</span>{r}
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}
                          {s.passes && (
                            <div>
                              <div className="text-xs font-medium text-brand-500 uppercase tracking-wide mb-2">Passed all filters</div>
                              <div className="text-xs text-slate-400 leading-relaxed">
                                ROCE ≥ 15% · D/E ≤ 0.5 · Interest coverage ≥ 3× · Positive operating cash flow · Not a financial company
                              </div>
                            </div>
                          )}
                        </div>
                      </td>
                    </tr>
                  )}
                </>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
