import { useState, useEffect } from 'react'
import InstructionPanel from './InstructionPanel'

export default function ReviewPanel({ repos }) {
  const [items,    setItems]    = useState([])
  const [selected, setSelected] = useState(null)
  const [loading,  setLoading]  = useState(true)
  const [filter,   setFilter]   = useState('needs_review')  // needs_review | pending | all

  async function loadAll() {
    setLoading(true)
    const all = []
    for (const repo of repos) {
      try {
        const params = new URLSearchParams({ page: 1, page_size: 200 })
        if (filter !== 'all') params.set('status', filter)
        const r = await fetch(`/api/reports/${repo.id}/findings?${params}`)
        const d = await r.json()
        ;(d.findings || []).forEach(f => all.push({ ...f, repo: repo.id, repoShort: repo.short }))
      } catch { /* skip */ }
    }
    // Sort: needs_review first, then by severity
    all.sort((a, b) => {
      const sa = a.annotation?.status || 'pending'
      const sb = b.annotation?.status || 'pending'
      if (sa === 'needs_review' && sb !== 'needs_review') return -1
      if (sb === 'needs_review' && sa !== 'needs_review') return 1
      const sevMap = { HIGH: 0, MEDIUM: 1, LOW: 2 }
      return (sevMap[a.severity] || 2) - (sevMap[b.severity] || 2)
    })
    setItems(all)
    setLoading(false)
  }

  useEffect(() => { loadAll() }, [filter])

  const needsReview = items.filter(i => (i.annotation?.status || 'pending') === 'needs_review')
  const withInstr   = items.filter(i => i.annotation?.instruction)

  return (
    <div className="flex h-full overflow-hidden">
      <div className={`flex-1 overflow-y-auto ${selected ? 'max-w-[60%]' : ''}`}>
        <div className="p-6">
          <div className="flex items-start justify-between mb-5">
            <div>
              <h1 className="text-lg font-semibold text-gray-900">Human review queue</h1>
              <p className="text-xs text-gray-400 mt-0.5">
                Review AI-generated migration instructions before finalising
              </p>
            </div>
            <div className="flex gap-2">
              <span className="status-needs_review">{needsReview.length} awaiting review</span>
              <span className="text-xs text-gray-400 border border-gray-200 rounded px-2 py-0.5">
                {withInstr.length} instructions generated
              </span>
            </div>
          </div>

          {/* Filter tabs */}
          <div className="flex gap-1 mb-5 border-b border-gray-200">
            {[
              { id: 'needs_review', label: 'Needs review' },
              { id: 'pending',      label: 'Pending' },
              { id: 'all',          label: 'All' },
            ].map(t => (
              <button key={t.id} onClick={() => setFilter(t.id)}
                className={`px-4 py-2 text-sm transition-colors ${
                  filter === t.id
                    ? 'border-b-2 border-indigo-600 text-indigo-600 font-medium -mb-px'
                    : 'text-gray-500 hover:text-gray-700'}`}>
                {t.label}
              </button>
            ))}
          </div>

          {loading
            ? <div className="text-sm text-gray-400 py-8 text-center">Loading…</div>
            : items.length === 0
              ? <div className="text-sm text-gray-400 py-12 text-center">
                  No items in this queue yet.{' '}
                  <br />Use the "AI ✦" button on any finding to generate instructions.
                </div>
              : (
              <div className="space-y-2">
                {items.map((f, i) => {
                  const status = f.annotation?.status || 'pending'
                  const isSelected = selected?.file === f.file && selected?.line === f.line && selected?.repo === f.repo
                  return (
                    <button key={i} onClick={() => setSelected(isSelected ? null : f)}
                      className={`w-full card text-left hover:border-indigo-200 transition-all ${isSelected ? 'border-indigo-400 bg-indigo-50' : ''}`}>
                      <div className="flex items-start justify-between gap-3">
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2 mb-1">
                            <span className={f.severity === 'HIGH' ? 'sev-high' : 'sev-medium'}>{f.severity}</span>
                            <span className="text-xs font-medium text-gray-700">{f.category}</span>
                            <span className="text-xs text-gray-400 bg-gray-100 px-1.5 py-0.5 rounded">{f.repoShort}</span>
                          </div>
                          <div className="font-mono text-xs text-gray-500 truncate mb-1">
                            {f.file.split('/').slice(-3).join('/')} : {f.line}
                          </div>
                          {f.annotation?.instruction && (
                            <div className="text-xs text-gray-500 line-clamp-2 mt-1 border-l-2 border-indigo-200 pl-2">
                              {f.annotation.instruction.slice(0, 120)}…
                            </div>
                          )}
                          {f.annotation?.note && (
                            <div className="text-xs text-amber-600 mt-1">
                              Note: {f.annotation.note}
                            </div>
                          )}
                        </div>
                        <div className="flex flex-col items-end gap-1 shrink-0">
                          <span className={`status-${status}`}>{status.replace('_', ' ')}</span>
                          {f.annotation?.instruction
                            ? <span className="text-xs text-indigo-400">✦ has instruction</span>
                            : <span className="text-xs text-gray-300">no instruction yet</span>}
                        </div>
                      </div>
                    </button>
                  )
                })}
              </div>
            )}
        </div>
      </div>

      {selected && (
        <InstructionPanel
          finding={selected}
          repo={selected.repo}
          onClose={() => setSelected(null)}
          onSave={() => loadAll()}
        />
      )}
    </div>
  )
}
