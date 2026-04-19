import { useState, useEffect } from 'react'

function ProgressBar({ done, skip, total, color = 'bg-green-500' }) {
  const pct = total > 0 ? Math.round(((done + skip) / total) * 100) : 0
  const donePct = total > 0 ? Math.round((done / total) * 100) : 0
  const skipPct = total > 0 ? Math.round((skip / total) * 100) : 0
  return (
    <div>
      <div className="h-3 bg-gray-100 rounded-full overflow-hidden flex">
        <div className="bg-green-500 h-full transition-all" style={{ width: `${donePct}%` }} />
        <div className="bg-gray-300 h-full transition-all" style={{ width: `${skipPct}%` }} />
      </div>
      <div className="flex justify-between text-xs text-gray-400 mt-1">
        <span>{done} done · {skip} skipped · {total - done - skip} remaining</span>
        <span className="font-medium text-gray-600">{pct}%</span>
      </div>
    </div>
  )
}

const PHASES = [
  { id: 'msgs',       label: 'Phase 1 — Message packages',      repos: ['ublox-master', 'kr_mav_control-master'], note: 'Migrate first — transitive deps' },
  { id: 'interfaces', label: 'Phase 2 — Hardware interfaces',   repos: ['ublox-master'], note: 'After msgs' },
  { id: 'control',    label: 'Phase 3 — Control stack',         repos: ['kr_mav_control-master'], note: '6–8 weeks' },
  { id: 'estimation', label: 'Phase 4 — Estimation/perception', repos: ['msckf_vio-master', 'kr_autonomous_flight-master-2'], note: '8–14 weeks' },
  { id: 'autonomy',   label: 'Phase 5 — Autonomy/planning',     repos: ['kr_autonomous_flight-master-2'], note: 'Highest risk — SMACH' },
]

export default function Progress({ repos }) {
  const [progress, setProgress] = useState({})
  const [summary,  setSummary]  = useState({})

  useEffect(() => {
    fetch('/api/progress').then(r => r.json()).then(setProgress)
    fetch('/api/summary').then(r => r.json()).then(d => {
      const m = {}
      d.repos?.forEach(r => { m[r.repo] = r })
      setSummary(m)
    })
  }, [])

  const totals = Object.values(progress).reduce(
    (acc, p) => ({ done: acc.done + p.done, skip: acc.skip + p.skip, total: acc.total + p.total }),
    { done: 0, skip: 0, total: 0 }
  )

  return (
    <div className="p-6 max-w-4xl mx-auto">
      <h1 className="text-lg font-semibold text-gray-900 mb-1">Migration progress</h1>
      <p className="text-sm text-gray-400 mb-6">Track review completion across all repositories</p>

      {/* Overall */}
      <div className="card mb-6">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold text-gray-700">Overall review progress</h2>
          <span className="text-xs text-gray-400">{totals.total.toLocaleString()} total findings</span>
        </div>
        <ProgressBar done={totals.done} skip={totals.skip} total={totals.total} />
      </div>

      {/* Per-repo */}
      <h2 className="text-sm font-semibold text-gray-700 mb-3">Per-repository</h2>
      <div className="space-y-3 mb-6">
        {repos.map(repo => {
          const p = progress[repo.id] || { done: 0, skip: 0, total: 0 }
          const s = summary[repo.id] || {}
          return (
            <div key={repo.id} className="card">
              <div className="flex items-center justify-between mb-3">
                <div>
                  <div className="font-medium text-gray-800 text-sm">{repo.short}</div>
                  <div className="text-xs text-gray-400 mt-0.5">{s.effort?.split('—')[0]?.trim()}</div>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs text-gray-500">{s.high || 0} HIGH · {s.medium || 0} MEDIUM</span>
                  <span className={`text-xs px-2 py-0.5 rounded font-mono ${
                    repo.priority === 'P0' ? 'bg-red-50 text-red-600' :
                    repo.priority === 'P1' ? 'bg-amber-50 text-amber-600' :
                    'bg-gray-100 text-gray-500'}`}>{repo.priority}</span>
                </div>
              </div>
              <ProgressBar done={p.done} skip={p.skip} total={p.total} />
            </div>
          )
        })}
      </div>

      {/* Migration phases */}
      <h2 className="text-sm font-semibold text-gray-700 mb-3">Migration phases</h2>
      <div className="space-y-2">
        {PHASES.map((phase, i) => (
          <div key={phase.id} className="card flex items-center gap-4">
            <div className="w-7 h-7 rounded-full bg-gray-100 text-gray-500 text-xs font-semibold flex items-center justify-center shrink-0">
              {i + 1}
            </div>
            <div className="flex-1">
              <div className="text-sm font-medium text-gray-800">{phase.label}</div>
              <div className="text-xs text-gray-400 mt-0.5">{phase.note}</div>
            </div>
            <div className="flex gap-1">
              {phase.repos.map(r => {
                const short = repos.find(x => x.id === r)?.short || r
                return <span key={r} className="text-xs bg-gray-100 text-gray-600 px-2 py-0.5 rounded font-mono">{short}</span>
              })}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
