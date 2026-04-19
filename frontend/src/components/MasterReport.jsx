import { useState, useEffect } from 'react'
import ReactMarkdown from 'react-markdown'

export default function MasterReport() {
  const [type,     setType]    = useState('evaluation')
  const [markdown, setMarkdown] = useState('')
  const [loading,  setLoading] = useState(false)
  const [error,    setError]   = useState('')

  useEffect(() => {
    setLoading(true); setError('')
    fetch(`/api/master/${type}`)
      .then(r => r.ok ? r.json() : Promise.reject(r.status))
      .then(d => { setMarkdown(d.content); setLoading(false) })
      .catch(err => {
        setError(err === 404 ? 'Run analysis first to generate this report.' : 'Failed to load.')
        setLoading(false)
      })
  }, [type])

  return (
    <div className="p-6 max-w-5xl mx-auto">
      <div className="flex items-center justify-between mb-5">
        <div>
          <h1 className="text-lg font-semibold text-gray-900">Master reports</h1>
          <p className="text-xs text-gray-400 mt-0.5">Cross-repo evaluation across all 4 repositories</p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => setType('evaluation')}
            className={`btn text-sm ${type==='evaluation' ? 'bg-indigo-50 text-indigo-700 border-indigo-200' : ''}`}>
            Full evaluation
          </button>
          <button onClick={() => setType('feasibility')}
            className={`btn text-sm ${type==='feasibility' ? 'bg-indigo-50 text-indigo-700 border-indigo-200' : ''}`}>
            Feasibility report
          </button>
        </div>
      </div>

      {loading && <div className="text-sm text-gray-400 py-12 text-center animate-pulse">Loading…</div>}
      {error   && <div className="text-sm text-amber-600 bg-amber-50 border border-amber-200 rounded-xl p-4">{error}</div>}

      {!loading && !error && markdown && (
        <div className="prose prose-sm max-w-none
          prose-headings:font-semibold prose-headings:text-gray-800
          prose-h1:text-xl prose-h2:text-lg prose-h3:text-base
          prose-code:bg-gray-100 prose-code:px-1.5 prose-code:py-0.5
          prose-code:rounded prose-code:text-xs prose-code:font-mono
          prose-table:text-xs prose-th:bg-gray-50 prose-th:font-semibold
          prose-td:align-top prose-blockquote:border-indigo-300
          prose-blockquote:text-gray-500 prose-a:text-indigo-600">
          <ReactMarkdown>{markdown}</ReactMarkdown>
        </div>
      )}
    </div>
  )
}
