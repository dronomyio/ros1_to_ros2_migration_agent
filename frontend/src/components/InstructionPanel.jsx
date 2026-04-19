import { useState, useRef, useEffect } from 'react'

export default function InstructionPanel({ finding, repo, onClose, onSave }) {
  const [instruction, setInstruction] = useState(finding.annotation?.instruction || '')
  const [note,        setNote]        = useState(finding.annotation?.note || '')
  const [streaming,   setStreaming]   = useState(false)
  const [error,       setError]       = useState('')
  const [contextNote, setContextNote] = useState('')
  const abortRef = useRef(null)

  useEffect(() => {
    setInstruction(finding.annotation?.instruction || '')
    setNote(finding.annotation?.note || '')
    setContextNote('')
    setError('')
  }, [finding.file, finding.line, finding.category])

  async function generate() {
    setStreaming(true)
    setInstruction('')
    setError('')
    abortRef.current = new AbortController()

    try {
      const resp = await fetch('/api/ai/instruct', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        signal: abortRef.current.signal,
        body: JSON.stringify({
          repo,
          file:            finding.file,
          line:            finding.line,
          category:        finding.category,
          pattern:         finding.pattern,
          ros2_equivalent: finding.ros2_equivalent,
          severity:        finding.severity,
          context_note:    contextNote,
        }),
      })

      if (!resp.ok) {
        const err = await resp.json()
        setError(err.detail || 'API error')
        setStreaming(false)
        return
      }

      const reader = resp.body.getReader()
      const decoder = new TextDecoder()
      let buf = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buf += decoder.decode(value, { stream: true })
        const lines = buf.split('\n')
        buf = lines.pop()
        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const payload = line.slice(6).trim()
            if (payload === '[DONE]') break
            try {
              const evt = JSON.parse(payload)
              if (evt.text) setInstruction(prev => prev + evt.text)
            } catch { /* skip */ }
          }
        }
      }
    } catch (e) {
      if (e.name !== 'AbortError') setError(e.message)
    } finally {
      setStreaming(false)
    }
  }

  function stop() {
    abortRef.current?.abort()
    setStreaming(false)
  }

  async function save() {
    await fetch('/api/annotations', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        repo,
        file:        finding.file,
        line:        finding.line,
        category:    finding.category,
        status:      'needs_review',
        instruction,
        note,
      }),
    })
    onSave?.(instruction)
  }

  async function markDone() {
    await fetch('/api/annotations', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        repo,
        file:        finding.file,
        line:        finding.line,
        category:    finding.category,
        status:      'done',
        instruction,
        note,
      }),
    })
    onClose()
  }

  return (
    <div className="w-[40%] min-w-80 border-l border-gray-200 bg-white flex flex-col overflow-hidden">
      {/* Header */}
      <div className="px-4 py-3 border-b border-gray-100 flex items-center justify-between shrink-0">
        <div>
          <div className="text-sm font-semibold text-gray-800">AI Migration Instruction</div>
          <div className="text-xs text-gray-400 mt-0.5 font-mono">{finding.category}</div>
        </div>
        <button onClick={onClose} className="text-gray-400 hover:text-gray-600 text-lg leading-none">×</button>
      </div>

      {/* Finding info */}
      <div className="px-4 py-3 bg-gray-50 border-b border-gray-100 shrink-0">
        <div className="flex items-center gap-2 mb-2">
          <span className={finding.severity === 'HIGH' ? 'sev-high' : 'sev-medium'}>{finding.severity}</span>
          <span className="text-xs text-gray-500 font-medium">{finding.category}</span>
        </div>
        <div className="font-mono text-xs text-gray-600 mb-1">
          {finding.file.split('/').slice(-3).join('/')} : {finding.line}
        </div>
        <div className="flex items-center gap-2 text-xs">
          <span className="text-red-500 font-mono truncate">{finding.pattern?.slice(0, 40)}</span>
          <span className="text-gray-300 shrink-0">→</span>
          <span className="text-green-600 font-mono truncate">{finding.ros2_equivalent?.slice(0, 40)}</span>
        </div>
      </div>

      {/* Context note */}
      <div className="px-4 py-3 border-b border-gray-100 shrink-0">
        <label className="text-xs font-medium text-gray-500 block mb-1">
          Context for Claude (optional)
        </label>
        <input
          value={contextNote}
          onChange={e => setContextNote(e.target.value)}
          placeholder="e.g. This nodelet will be dropped, replaced by nav2"
          className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2"
        />
      </div>

      {/* Generate button */}
      <div className="px-4 py-3 border-b border-gray-100 shrink-0 flex gap-2">
        {streaming
          ? <button onClick={stop} className="btn-danger flex items-center gap-2">
              <span className="animate-spin">⟳</span> Stop
            </button>
          : <button onClick={generate} className="btn-primary flex items-center gap-2">
              <span>✦</span> Generate instruction
            </button>
        }
        {instruction && !streaming && (
          <button onClick={() => setInstruction('')} className="btn text-gray-400">Clear</button>
        )}
      </div>

      {error && (
        <div className="px-4 py-2 text-xs text-red-600 bg-red-50 border-b border-red-100 shrink-0">
          {error}
        </div>
      )}

      {/* Instruction output — editable */}
      <div className="flex-1 overflow-y-auto px-4 py-3">
        <label className="text-xs font-medium text-gray-500 block mb-2">
          Migration instruction {streaming && <span className="text-indigo-400">(streaming…)</span>}
        </label>
        <textarea
          value={instruction}
          onChange={e => setInstruction(e.target.value)}
          placeholder={streaming ? '' : 'Click "Generate instruction" to get AI-powered migration guidance for this specific finding…'}
          className={`w-full h-48 text-sm border border-gray-200 rounded-lg px-3 py-2 font-mono resize-none ${streaming ? 'cursor-blink' : ''}`}
        />

        <label className="text-xs font-medium text-gray-500 block mb-2 mt-4">
          Your notes
        </label>
        <textarea
          value={note}
          onChange={e => setNote(e.target.value)}
          placeholder="Add your own evaluation notes, caveats, or decisions here…"
          className="w-full h-24 text-sm border border-gray-200 rounded-lg px-3 py-2 resize-none"
        />
      </div>

      {/* Save actions */}
      <div className="px-4 py-3 border-t border-gray-100 flex gap-2 shrink-0">
        <button onClick={save} className="btn-primary flex-1">
          Save for review
        </button>
        <button onClick={markDone} className="flex-1 px-3 py-1.5 text-sm rounded-lg bg-green-600 text-white hover:bg-green-700 transition-colors">
          ✓ Mark done
        </button>
      </div>
    </div>
  )
}
