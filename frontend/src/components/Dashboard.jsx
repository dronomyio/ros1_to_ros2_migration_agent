import { useNavigate } from 'react-router-dom'

const LIFECYCLE = [
  { id: 'ideation',      label: 'Ideation',        sub: 'Human specs the work',   color: 'bg-purple-50 border-purple-200 text-purple-800', dot: 'bg-purple-400' },
  { id: 'codegen',       label: 'Code generation',  sub: 'Agent writes all code',  color: 'bg-green-50 border-green-200 text-green-800',   dot: 'bg-green-400' },
  { id: 'review',        label: 'Code review',      sub: 'Agent + human review',   color: 'bg-blue-50 border-blue-200 text-blue-800',     dot: 'bg-blue-400' },
  { id: 'validation',    label: 'Validation',       sub: 'Agents test end-to-end', color: 'bg-green-50 border-green-200 text-green-800',   dot: 'bg-green-400' },
  { id: 'build_fail',    label: 'Build/test fail',  sub: 'Agent diagnoses first',  color: 'bg-green-50 border-green-200 text-green-800',   dot: 'bg-green-400' },
  { id: 'incident',      label: 'Incident response',sub: 'Agent team responds',    color: 'bg-green-50 border-green-200 text-green-800',   dot: 'bg-green-400' },
]

function LifecycleStep({ step, active, onClick }) {
  return (
    <button
      onClick={onClick}
      className={`flex flex-col gap-1 p-3 rounded-xl border text-left transition-all hover:shadow-sm ${step.color} ${active ? 'ring-2 ring-indigo-400' : ''}`}>
      <div className="flex items-center gap-1.5">
        <span className={`w-2 h-2 rounded-full ${step.dot}`} />
        <span className="text-xs font-semibold">{step.label}</span>
      </div>
      <span className="text-xs opacity-70 ml-3.5">{step.sub}</span>
    </button>
  )
}

function StatBar({ label, value, max, color }) {
  const pct = max > 0 ? Math.min(100, (value / max) * 100) : 0
  return (
    <div>
      <div className="flex justify-between text-xs text-gray-500 mb-1">
        <span>{label}</span><span className="font-mono">{value}</span>
      </div>
      <div className="h-1.5 bg-gray-100 rounded-full overflow-hidden">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  )
}

export default function Dashboard({ summary, repos }) {
  const navigate = useNavigate()
  const activeStep = 'review'  // Current lifecycle phase

  const totalHigh   = summary?.repos?.reduce((s, r) => s + (r.high   || 0), 0) || 0
  const totalMedium = summary?.repos?.reduce((s, r) => s + (r.medium || 0), 0) || 0
  const totalLaunch = summary?.repos?.reduce((s, r) => s + (r.launch_files || 0), 0) || 0
  const totalPkgs   = summary?.repos?.reduce((s, r) => s + (r.packages || 0), 0) || 0

  return (
    <div className="p-6 max-w-6xl mx-auto">
      <div className="mb-6">
        <h1 className="text-xl font-semibold text-gray-900">ROS1 → ROS2 Migration Dashboard</h1>
        <p className="text-sm text-gray-500 mt-1">
          AI-Native development lifecycle — KumarRobotics MAV stack
        </p>
      </div>

      {/* Lifecycle diagram */}
      <div className="card mb-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-sm font-semibold text-gray-700">AI-Native development lifecycle</h2>
          <div className="flex items-center gap-3 text-xs text-gray-400">
            <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-purple-400 inline-block"/>Human-led</span>
            <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-green-400 inline-block"/>Agent-driven</span>
            <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-blue-400 inline-block"/>Co-owned</span>
          </div>
        </div>
        <div className="grid grid-cols-3 gap-2 mb-2">
          {LIFECYCLE.slice(0, 3).map(s => (
            <LifecycleStep key={s.id} step={s} active={s.id === activeStep}
              onClick={() => s.id === 'review' && navigate('/review')} />
          ))}
        </div>
        <div className="grid grid-cols-3 gap-2">
          {LIFECYCLE.slice(3).map(s => (
            <LifecycleStep key={s.id} step={s} active={s.id === activeStep}
              onClick={() => {}} />
          ))}
        </div>
        <div className="mt-3 px-3 py-2 bg-gray-50 rounded-lg border border-gray-100">
          <span className="text-xs text-gray-500">
            <span className="font-medium text-gray-700">Current phase:</span>{' '}
            Code Review — review agent findings, annotate, generate migration instructions per finding.
          </span>
        </div>
      </div>

      {/* Summary stats */}
      <div className="grid grid-cols-4 gap-4 mb-6">
        {[
          { label: 'Total packages', value: totalPkgs,   color: 'text-gray-800' },
          { label: 'HIGH findings',  value: totalHigh,   color: 'text-red-600'  },
          { label: 'MEDIUM findings',value: totalMedium, color: 'text-amber-600'},
          { label: 'Launch files',   value: totalLaunch, color: 'text-blue-600' },
        ].map(s => (
          <div key={s.label} className="card">
            <div className="text-xs text-gray-400 mb-1">{s.label}</div>
            <div className={`text-2xl font-semibold ${s.color}`}>{s.value.toLocaleString()}</div>
          </div>
        ))}
      </div>

      {/* Repo cards */}
      <h2 className="text-sm font-semibold text-gray-700 mb-3">Repositories</h2>
      <div className="grid grid-cols-2 gap-4">
        {repos.map(repo => {
          const s = summary?.repos?.find(r => r.repo === repo.id)
          const total = (s?.high || 0) + (s?.medium || 0)
          return (
            <button key={repo.id}
              onClick={() => navigate(`/repo/${repo.id}`)}
              className="card text-left hover:border-indigo-300 hover:shadow-sm transition-all group">
              <div className="flex items-start justify-between mb-3">
                <div>
                  <div className="font-medium text-gray-800 group-hover:text-indigo-700 text-sm">{repo.short}</div>
                  <div className="text-xs text-gray-400 mt-0.5 font-mono">{repo.id}</div>
                </div>
                <span className={`text-xs px-2 py-1 rounded-lg font-mono font-medium ${
                  repo.priority === 'P0' ? 'bg-red-50 text-red-700' :
                  repo.priority === 'P1' ? 'bg-amber-50 text-amber-700' :
                  'bg-gray-100 text-gray-500'}`}>
                  {repo.priority}
                </span>
              </div>

              {s?.report_ready ? (
                <div className="space-y-2">
                  <StatBar label="HIGH" value={s.high || 0} max={total} color="bg-red-400" />
                  <StatBar label="MEDIUM" value={s.medium || 0} max={total} color="bg-amber-400" />
                  <div className="flex items-center justify-between mt-3 pt-3 border-t border-gray-100">
                    <span className="text-xs text-gray-400">{s.packages} packages · {s.launch_files} launch files</span>
                    <span className="text-xs text-indigo-500 font-medium">View report →</span>
                  </div>
                </div>
              ) : (
                <div className="text-xs text-gray-400 italic">No report yet — run analysis</div>
              )}
            </button>
          )
        })}
      </div>
    </div>
  )
}
