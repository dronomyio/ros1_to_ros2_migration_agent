import { useState, useEffect, useRef, useCallback } from 'react'
import ReactMarkdown from 'react-markdown'

const PHASE_NAMES = {
  0: 'Message packages',
  1: 'Drivers & estimation',
  2: 'Hardware interfaces',
  3: 'Controllers & trackers',
  4: 'Managers',
  5: 'Application layer',
}

const STATUS_STYLE = {
  'CLEAN':      'bg-green-50 text-green-700 border-green-200',
  'PARTIAL':    'bg-amber-50 text-amber-700 border-amber-200',
  'UNCHANGED':  'bg-red-50 text-red-700 border-red-200',
  'running':    'bg-indigo-50 text-indigo-700 border-indigo-200 animate-pulse',
  'waiting':    'bg-gray-50 text-gray-400 border-gray-200',
}

export default function CodexAgent() {
  const [agentStatus,  setAgentStatus]  = useState({ running: false, events: [] })
  const [report,       setReport]       = useState(null)
  const [activeTab,    setActiveTab]    = useState('dashboard')  // dashboard|report|fixes
  const [manualFixes,  setManualFixes]  = useState({})          // pkg -> fix text
  const [fixSaved,     setFixSaved]     = useState({})
  const [dryRun,       setDryRun]       = useState(false)
  const [markdown,     setMarkdown]     = useState('')
  const [selectedPkg,  setSelectedPkg]  = useState(null)
  const logRef = useRef(null)

  // Poll status
  useEffect(() => {
    fetchStatus()
    fetchReport()
    const id = setInterval(() => {
      fetchStatus()
      if (agentStatus.running) fetchReport()
    }, 2000)
    return () => clearInterval(id)
  }, [agentStatus.running])

  // Auto-scroll log
  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight
  }, [agentStatus.events])

  async function fetchStatus() {
    try {
      const r = await fetch('/api/codex/status')
      setAgentStatus(await r.json())
    } catch {}
  }

  async function fetchReport() {
    try {
      const r = await fetch('/api/codex/report/latest')
      if (r.ok) {
        const d = await r.json()
        setReport(d)
        if (d.markdown) setMarkdown(d.markdown)
      }
    } catch {}
  }

  async function startRun() {
    await fetch(`/api/codex/run?dry_run=${dryRun}`, { method: 'POST' })
    fetchStatus()
  }

  async function saveManualFix(pkg, file, line, desc) {
    await fetch('/api/codex/manual_fix', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ package: pkg, file, line, fix_description: desc, status: 'human_fixed' }),
    })
    setFixSaved(prev => ({ ...prev, [`${pkg}:${file}:${line}`]: true }))
    setTimeout(() => setFixSaved(prev => ({ ...prev, [`${pkg}:${file}:${line}`]: false })), 2000)
  }

  // Build package status map from events
  const pkgStatus = {}
  for (const evt of agentStatus.events || []) {
    if (evt.type === 'pkg_start') pkgStatus[evt.pkg] = { status: 'running', phase: evt.data?.phase }
    if (evt.type === 'pkg_done')  pkgStatus[evt.pkg] = { status: evt.data?.status || 'done', ...evt.data }
  }

  const packages = report?.packages || []
  const cleanCount   = packages.filter(p => p.final_errors === 0).length
  const partialCount = packages.filter(p => p.final_errors > 0 && p.final_errors < p.initial_errors).length
  const failedCount  = packages.filter(p => p.final_errors >= p.initial_errors && p.initial_errors > 0).length

  // Group packages by phase
  const byPhase = {}
  for (const pkg of packages) {
    byPhase[pkg.phase] = byPhase[pkg.phase] || []
    byPhase[pkg.phase].push(pkg)
  }

  const TABS = [
    { id: 'dashboard', label: 'Live dashboard' },
    { id: 'report',    label: 'Evaluation report' },
    { id: 'fixes',     label: `Human fixes${packages.filter(p=>p.final_errors>0).length > 0 ? ` (${packages.filter(p=>p.final_errors>0).length})` : ''}` },
  ]

  return (
    <div className="flex h-full overflow-hidden">
      <div className="flex-1 overflow-y-auto">
        <div className="p-6">

          {/* Header */}
          <div className="flex items-start justify-between mb-5">
            <div>
              <h1 className="text-lg font-semibold text-gray-900">Codex Migration Agent</h1>
              <p className="text-xs text-gray-400 mt-0.5">
                Reads approved annotations → applies Codex patches → builds → fixes errors → repeats
              </p>
            </div>
            <div className="flex items-center gap-3">
              <label className="flex items-center gap-1.5 text-xs text-gray-500 cursor-pointer">
                <input type="checkbox" checked={dryRun} onChange={e => setDryRun(e.target.checked)}
                  className="rounded border-gray-300" />
                Dry run
              </label>
              <button onClick={startRun} disabled={agentStatus.running}
                className={`px-4 py-2 rounded-lg text-sm font-medium text-white transition-all ${
                  agentStatus.running
                    ? 'bg-indigo-400 cursor-not-allowed'
                    : 'bg-indigo-600 hover:bg-indigo-700'}`}>
                {agentStatus.running
                  ? <span className="flex items-center gap-2">
                      <span className="animate-spin">⟳</span>
                      Running phase {agentStatus.phase ?? '…'}
                    </span>
                  : '▶ Run Codex agent'}
              </button>
            </div>
          </div>

          {/* Tabs */}
          <div className="flex gap-1 mb-5 border-b border-gray-200">
            {TABS.map(t => (
              <button key={t.id} onClick={() => setActiveTab(t.id)}
                className={`px-4 py-2 text-sm transition-colors ${
                  activeTab === t.id
                    ? 'border-b-2 border-indigo-600 text-indigo-600 font-medium -mb-px'
                    : 'text-gray-500 hover:text-gray-700'}`}>
                {t.label}
              </button>
            ))}
          </div>

          {/* ── DASHBOARD TAB ── */}
          {activeTab === 'dashboard' && (
            <div className="space-y-5">

              {/* Summary cards */}
              {packages.length > 0 && (
                <div className="grid grid-cols-3 gap-3">
                  <div className="card text-center">
                    <div className="text-2xl font-bold text-green-600">{cleanCount}</div>
                    <div className="text-xs text-gray-500 mt-1">✅ Clean builds</div>
                  </div>
                  <div className="card text-center">
                    <div className="text-2xl font-bold text-amber-600">{partialCount}</div>
                    <div className="text-xs text-gray-500 mt-1">⚠️ Partial</div>
                  </div>
                  <div className="card text-center">
                    <div className="text-2xl font-bold text-red-600">{failedCount}</div>
                    <div className="text-xs text-gray-500 mt-1">❌ Failed</div>
                  </div>
                </div>
              )}

              {/* Phase pipeline */}
              <div>
                <h2 className="text-sm font-semibold text-gray-700 mb-3">Build pipeline</h2>
                <div className="space-y-3">
                  {Object.entries(PHASE_NAMES).map(([phaseNum, phaseName]) => {
                    const phasePkgs = byPhase[phaseNum] || []
                    const isActive = agentStatus.running && String(agentStatus.phase) === phaseNum

                    return (
                      <div key={phaseNum}
                        className={`border rounded-xl p-3 transition-all ${
                          isActive ? 'border-indigo-300 bg-indigo-50' : 'border-gray-200 bg-white'}`}>
                        <div className="flex items-center gap-2 mb-2">
                          <span className={`w-5 h-5 rounded-full text-xs flex items-center justify-center font-bold ${
                            isActive ? 'bg-indigo-600 text-white animate-pulse' : 'bg-gray-200 text-gray-600'}`}>
                            {phaseNum}
                          </span>
                          <span className="text-xs font-medium text-gray-700">{phaseName}</span>
                          {isActive && (
                            <span className="text-xs text-indigo-600 animate-pulse ml-auto">
                              Working on {agentStatus.current_package}…
                            </span>
                          )}
                        </div>

                        <div className="flex flex-wrap gap-2">
                          {/* Show packages from report if available */}
                          {phasePkgs.length > 0 ? phasePkgs.map(pkg => {
                            const isRunningNow = agentStatus.current_package === pkg.package
                            const icon = pkg.final_errors === 0 ? '✅' :
                                         pkg.final_errors < pkg.initial_errors ? '⚠️' : '❌'
                            return (
                              <button key={pkg.package}
                                onClick={() => setSelectedPkg(selectedPkg === pkg.package ? null : pkg.package)}
                                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-xs font-mono transition-all ${
                                  isRunningNow ? 'border-indigo-400 bg-indigo-100 animate-pulse' :
                                  selectedPkg === pkg.package ? 'border-indigo-400 bg-indigo-50' :
                                  pkg.final_errors === 0 ? 'border-green-200 bg-green-50 text-green-700' :
                                  pkg.final_errors < pkg.initial_errors ? 'border-amber-200 bg-amber-50 text-amber-700' :
                                  'border-red-200 bg-red-50 text-red-700'}`}>
                                {isRunningNow
                                  ? <span className="animate-spin inline-block">⟳</span>
                                  : icon}
                                {pkg.package}
                                {pkg.final_errors > 0 && (
                                  <span className="bg-white rounded px-1 text-red-600 font-bold">
                                    {pkg.final_errors}
                                  </span>
                                )}
                              </button>
                            )
                          }) : (
                            // Placeholder if no report yet
                            <span className="text-xs text-gray-400 italic">
                              {isActive ? 'running…' : 'pending'}
                            </span>
                          )}
                        </div>

                        {/* Expanded package detail */}
                        {selectedPkg && phasePkgs.find(p => p.package === selectedPkg) && (() => {
                          const pkg = phasePkgs.find(p => p.package === selectedPkg)
                          return (
                            <div className="mt-3 pt-3 border-t border-gray-200">
                              <div className="flex gap-4 text-xs text-gray-600 mb-2">
                                <span>Initial errors: <b>{pkg.initial_errors}</b></span>
                                <span>Final errors: <b className={pkg.final_errors===0?'text-green-600':'text-red-600'}>{pkg.final_errors}</b></span>
                                <span>Iterations: <b>{pkg.iterations}</b></span>
                              </div>
                              {pkg.remaining_errors?.length > 0 && (
                                <div className="space-y-1">
                                  <div className="text-xs font-medium text-gray-500 mb-1">Remaining errors:</div>
                                  {pkg.remaining_errors.map((e, i) => (
                                    <div key={i} className="font-mono text-xs text-red-600 bg-red-50 rounded px-2 py-1 truncate">
                                      {e}
                                    </div>
                                  ))}
                                </div>
                              )}
                            </div>
                          )
                        })()}
                      </div>
                    )
                  })}
                </div>
              </div>

              {/* Live event log */}
              <div>
                <h2 className="text-sm font-semibold text-gray-700 mb-2">Agent log</h2>
                <div ref={logRef}
                  className="bg-gray-950 rounded-xl p-3 h-48 overflow-y-auto font-mono text-xs space-y-0.5">
                  {(agentStatus.events || []).length === 0 ? (
                    <div className="text-gray-600">No events yet. Click "Run Codex agent" to start.</div>
                  ) : (agentStatus.events || []).slice(-60).map((evt, i) => {
                    const color =
                      evt.type === 'complete'   ? 'text-green-400' :
                      evt.type === 'error'      ? 'text-red-400' :
                      evt.type === 'pkg_done' && evt.data?.final_errors === 0 ? 'text-green-300' :
                      evt.type === 'pkg_done'   ? 'text-amber-300' :
                      evt.type === 'pkg_start'  ? 'text-indigo-300' :
                      evt.type === 'phase_start'? 'text-blue-300' :
                      'text-gray-400'
                    const ts = evt.ts ? evt.ts.split('T')[1].split('.')[0] : ''
                    return (
                      <div key={i} className={`${color} leading-relaxed`}>
                        <span className="text-gray-600">[{ts}]</span>{' '}
                        {evt.pkg && <span className="text-gray-500">[{evt.pkg}]</span>}{' '}
                        {evt.msg}
                      </div>
                    )
                  })}
                  {agentStatus.running && (
                    <div className="text-indigo-400 animate-pulse">▌</div>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* ── REPORT TAB ── */}
          {activeTab === 'report' && (
            <div>
              {!markdown ? (
                <div className="text-sm text-gray-400 py-12 text-center">
                  No report yet. Run the Codex agent first.
                </div>
              ) : (
                <div className="prose prose-sm max-w-none
                  prose-headings:font-semibold prose-headings:text-gray-800
                  prose-h1:text-xl prose-h2:text-lg prose-h3:text-base
                  prose-code:bg-gray-100 prose-code:px-1.5 prose-code:py-0.5
                  prose-code:rounded prose-code:text-xs prose-code:font-mono
                  prose-table:text-xs prose-th:bg-gray-50 prose-th:font-semibold
                  prose-td:align-top prose-blockquote:border-indigo-300
                  prose-a:text-indigo-600">
                  <ReactMarkdown>{markdown}</ReactMarkdown>
                </div>
              )}
            </div>
          )}

          {/* ── HUMAN FIXES TAB ── */}
          {activeTab === 'fixes' && (
            <div className="space-y-4">
              <div className="text-sm text-gray-500 bg-amber-50 border border-amber-200 rounded-xl p-3">
                These packages have remaining errors after the Codex agent ran.
                Describe the fix and save — this feeds into the next agent run.
              </div>

              {packages.filter(p => p.final_errors > 0).length === 0 ? (
                <div className="text-sm text-gray-400 py-12 text-center">
                  {packages.length === 0
                    ? 'No report yet. Run the Codex agent first.'
                    : '🎉 All packages clean — no human fixes needed!'}
                </div>
              ) : packages.filter(p => p.final_errors > 0).map(pkg => (
                <div key={pkg.package} className="card">
                  <div className="flex items-center justify-between mb-3">
                    <div>
                      <span className="font-medium text-gray-800 text-sm font-mono">{pkg.package}</span>
                      <span className="ml-2 text-xs text-gray-400">{pkg.repo}</span>
                    </div>
                    <div className="flex gap-2 text-xs">
                      <span className="text-gray-400">{pkg.initial_errors} → {pkg.final_errors} errors</span>
                      <span className="text-gray-400">{pkg.iterations} iterations</span>
                    </div>
                  </div>

                  {/* Remaining errors */}
                  {(pkg.remaining_errors || []).map((err, i) => {
                    const fixKey = `${pkg.package}:${err}`
                    const saved  = fixSaved[fixKey]
                    return (
                      <div key={i} className="mb-3 border border-gray-200 rounded-lg overflow-hidden">
                        <div className="bg-red-50 px-3 py-2 font-mono text-xs text-red-700 border-b border-red-100">
                          {err}
                        </div>
                        <div className="p-2 flex gap-2">
                          <textarea
                            placeholder="Describe the fix or paste the corrected code…"
                            value={manualFixes[fixKey] || ''}
                            onChange={e => setManualFixes(prev => ({...prev, [fixKey]: e.target.value}))}
                            rows={2}
                            className="flex-1 text-xs border border-gray-200 rounded-lg px-2 py-1.5 font-mono resize-none" />
                          <button
                            onClick={() => {
                              const [f, l] = err.split(':')
                              saveManualFix(pkg.package, f, parseInt(l) || null, manualFixes[fixKey] || '')
                            }}
                            disabled={!manualFixes[fixKey]}
                            className={`px-3 py-1 rounded-lg text-xs font-medium shrink-0 transition-all ${
                              saved ? 'bg-green-100 text-green-700' :
                              'bg-indigo-600 text-white hover:bg-indigo-700 disabled:opacity-40'}`}>
                            {saved ? '✓ Saved' : 'Save fix'}
                          </button>
                        </div>
                      </div>
                    )
                  })}

                  {/* Re-run button for this package */}
                  <button
                    onClick={async () => {
                      await fetch(`/api/codex/run?dry_run=false`, { method: 'POST' })
                      setActiveTab('dashboard')
                      fetchStatus()
                    }}
                    className="text-xs px-3 py-1.5 rounded-lg border border-indigo-200 text-indigo-600 hover:bg-indigo-50 transition-colors">
                    ⟳ Re-run agent on {pkg.package}
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
