import { Routes, Route, NavLink, useNavigate } from 'react-router-dom'
import { useState, useEffect } from 'react'
import Dashboard    from './components/Dashboard'
import RepoReport   from './components/RepoReport'
import ReviewPanel  from './components/ReviewPanel'
import Progress     from './components/Progress'
import MasterReport from './components/MasterReport'
import CodexAgent  from './components/CodexAgent'

const REPOS = [
  { id: 'kr_autonomous_flight-master-2', short: 'kr_autonomous_flight', priority: 'P1' },
  { id: 'kr_mav_control-master',         short: 'kr_mav_control',       priority: 'P0' },
  { id: 'msckf_vio-master',              short: 'msckf_vio',            priority: 'P3' },
  { id: 'ublox-master',                  short: 'ublox',                priority: 'P0' },
]

export default function App() {
  const [summary,        setSummary]        = useState(null)
  const [analysisStatus, setAnalysisStatus] = useState({ running: false })
  const navigate = useNavigate()

  useEffect(() => {
    fetchSummary()
    const id = setInterval(fetchSummary, 8000)
    return () => clearInterval(id)
  }, [])

  // Poll analysis status separately
  useEffect(() => {
    if (!analysisStatus.running) return
    const id = setInterval(async () => {
      const r = await fetch('/api/analyze/status')
      const d = await r.json()
      setAnalysisStatus(d)
      if (!d.running) { clearInterval(id); fetchSummary() }
    }, 2000)
    return () => clearInterval(id)
  }, [analysisStatus.running])

  async function fetchSummary() {
    try {
      const r = await fetch('/api/summary')
      setSummary(await r.json())
    } catch {}
  }

  async function triggerAnalysis() {
    setAnalysisStatus({ running: true, step: 'Starting…' })
    await fetch('/api/analyze', { method: 'POST' })
  }

  const navItem = (to, icon, label, end) => (
    <NavLink to={to} end={end}
      className={({isActive}) =>
        `flex items-center gap-2 px-3 py-2 rounded-lg text-sm transition-colors ${
          isActive ? 'bg-indigo-50 text-indigo-700 font-medium' : 'text-gray-600 hover:bg-gray-50'}`}>
      <span className="text-base leading-none">{icon}</span> {label}
    </NavLink>
  )

  return (
    <div className="flex h-screen overflow-hidden bg-gray-50">
      {/* Sidebar */}
      <aside className="w-64 bg-white border-r border-gray-200 flex flex-col shrink-0">
        <div className="px-5 py-4 border-b border-gray-100">
          <div className="text-sm font-semibold text-gray-800">ROS1 → ROS2</div>
          <div className="text-xs text-gray-400 mt-0.5">Migration Agent · dronomy.io</div>
        </div>

        <nav className="flex-1 overflow-y-auto py-3 px-2 space-y-0.5">
          {navItem('/',        '⬡', 'Dashboard', true)}
          {navItem('/master',  '⊞', 'Master reports')}
          {navItem('/codex',   '⚡', 'Codex agent')}
          {navItem('/progress','◎', 'Progress tracker')}

          <div className="pt-3 pb-1 px-3 text-xs font-medium text-gray-400 uppercase tracking-wider">
            Repositories
          </div>

          {REPOS.map(r => {
            const s = summary?.repos?.find(x => x.repo === r.id)
            const evalReady = s?.reports_available?.evaluation
            const hasData   = s?.report_ready
            return (
              <NavLink key={r.id} to={`/repo/${r.id}`}
                className={({isActive}) =>
                  `flex items-center justify-between px-3 py-2 rounded-lg text-sm transition-colors ${
                    isActive ? 'bg-indigo-50 text-indigo-700 font-medium' : 'text-gray-600 hover:bg-gray-50'}`}>
                <div className="flex items-center gap-1.5 min-w-0">
                  <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                    evalReady ? 'bg-green-400' : hasData ? 'bg-amber-400' : 'bg-gray-300'}`} />
                  <span className="truncate">{r.short}</span>
                </div>
                <span className={`text-xs px-1.5 py-0.5 rounded font-mono shrink-0 ml-1 ${
                  r.priority==='P0' ? 'bg-red-50 text-red-600' :
                  r.priority==='P1' ? 'bg-amber-50 text-amber-600' :
                  'bg-gray-100 text-gray-500'}`}>
                  {r.priority}
                </span>
              </NavLink>
            )
          })}

          <div className="pt-3 pb-1 px-3 text-xs font-medium text-gray-400 uppercase tracking-wider">
            Review
          </div>
          {navItem('/review', '✎', 'Human review queue')}
        </nav>

        {/* Legend */}
        <div className="px-4 py-2 border-t border-gray-100">
          <div className="flex gap-3 text-xs text-gray-400 mb-3">
            <span className="flex items-center gap-1"><span className="w-1.5 h-1.5 rounded-full bg-green-400 inline-block"/>Full eval</span>
            <span className="flex items-center gap-1"><span className="w-1.5 h-1.5 rounded-full bg-amber-400 inline-block"/>ROS1 scan</span>
            <span className="flex items-center gap-1"><span className="w-1.5 h-1.5 rounded-full bg-gray-300 inline-block"/>Not run</span>
          </div>
        </div>

        {/* Analysis button */}
        <div className="p-3 border-t border-gray-100">
          <button onClick={triggerAnalysis} disabled={analysisStatus.running}
            className="w-full btn-primary text-center flex items-center justify-center gap-2">
            {analysisStatus.running
              ? <><span className="animate-spin inline-block">⟳</span> {analysisStatus.step || 'Running…'}</>
              : <><span>▶</span> Run full analysis</>}
          </button>
          {analysisStatus.last_run && (
            <div className="text-xs text-gray-400 mt-1.5 text-center">
              Last: {new Date(analysisStatus.last_run).toLocaleTimeString()}
            </div>
          )}
          {analysisStatus.error && (
            <div className="text-xs text-red-500 mt-1 break-all">{analysisStatus.error}</div>
          )}
          <div className="text-xs text-gray-300 mt-2 text-center">
            Runs ROS1 scan + modern evaluation
          </div>
        </div>
      </aside>

      {/* Main */}
      <main className="flex-1 overflow-y-auto">
        <Routes>
          <Route path="/"           element={<Dashboard summary={summary} repos={REPOS} />} />
          <Route path="/repo/:id"   element={<RepoReport repos={REPOS} />} />
          <Route path="/review"     element={<ReviewPanel repos={REPOS} />} />
          <Route path="/progress"   element={<Progress repos={REPOS} />} />
          <Route path="/master"     element={<MasterReport />} />
          <Route path="/codex"      element={<CodexAgent />} />
        </Routes>
      </main>
    </div>
  )
}
