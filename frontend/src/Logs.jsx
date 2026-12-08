import { useEffect, useMemo, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, Search, Terminal } from 'lucide-react'
import { isLineRef, lineLabel, refOf } from './logRefs'
import './Logs.css'

const PAGE_SIZE = 200
const nf = new Intl.NumberFormat('en-US')

export function LogRefs({ refs, onOpen }) {
  const lines = [...new Set(refs || [])].filter(isLineRef)
  if (!lines.length) return null
  return (
    <span className="log-refs">
      {lines.map((ref) => (
        <button type="button" className="log-ref" key={ref} title={`Open ${ref} in Logs`} onClick={() => onOpen(ref)}>
          <Terminal size={10} />{lineLabel(ref)}
        </button>
      ))}
    </span>
  )
}

const isCited = (links) => links?.some((link) => !link.minor)
const recordText = (e) => e.raw || [e.timestamp, e.level, e.component && `${e.component}:`, e.message].filter(Boolean).join(' ')

export function LogsSection({ events, citations, focusRef, playbackTime, onStep, onSection }) {
  const rows = useMemo(() => [...events]
    .sort((a, b) => String(a.timestamp).localeCompare(String(b.timestamp)) || a.line_no - b.line_no)
    .map((e) => ({ ...e, ref: refOf(e) })), [events])
  const focusIndex = rows.findIndex((row) => row.ref === focusRef)

  const [view, setView] = useState('all')
  const [search, setSearch] = useState('')
  const [atTime, setAtTime] = useState(false)
  const [page, setPage] = useState(() => Math.max(0, Math.floor(focusIndex / PAGE_SIZE)))
  const [open, setOpen] = useState(focusRef)
  const focusRow = useRef(null)

  useEffect(() => { focusRow.current?.scrollIntoView({ block: 'center' }) }, [focusRef])

  const query = search.trim().toLowerCase()
  const visible = rows.filter((row) => {
    if (atTime && row.timestamp !== playbackTime) return false
    if (view === 'cited' && !isCited(citations.get(row.ref))) return false
    if (view === 'flagged' && row.classification !== 'Anomaly') return false
    return !query || [recordText(row), row.session_id, row.resource_id, `L${row.line_no}`]
      .some((value) => String(value || '').toLowerCase().includes(query))
  })
  const pages = Math.max(1, Math.ceil(visible.length / PAGE_SIZE))
  const current = Math.min(page, pages - 1)
  const citedCount = rows.filter((row) => isCited(citations.get(row.ref))).length
  const uploaded = rows.some((row) => row.raw)
  const reset = (apply) => (value) => { apply(value); setPage(0) }

  return (
    <div className="section-layout">
      <div className="section-intro">
        <div>
          <div className="section-overline">SOURCE OF EVERY FINDING</div>
          <h2>Log lines in this replay</h2>
          <p>{uploaded
            ? 'The exact text of your file. Line numbers match the file.'
            : 'Stored records from the Loghub files. Line numbers match the original file; messages are cut at 240 characters; a ×N row stands for N repeats and shows the first.'}</p>
        </div>
        <span className="range-pill">{nf.format(rows.length)} rows · {nf.format(citedCount)} cited</span>
      </div>

      {focusRef && focusIndex < 0 && <div className="info-banner">{focusRef} is not part of this replay.</div>}

      <div className="panel log-panel">
        <div className="log-toolbar">
          <div className="log-views">
            {[['all', 'All lines'], ['cited', 'Cited as evidence'], ['flagged', 'In flagged sessions']].map(([id, label]) => (
              <button type="button" key={id} className={view === id ? 'active' : ''} onClick={() => reset(setView)(id)}>{label}</button>
            ))}
          </div>
          <label className="log-time">
            <input type="checkbox" checked={atTime} onChange={(e) => reset(setAtTime)(e.target.checked)} />
            Only playback time
          </label>
          {atTime && (
            <span className="log-step">
              <button type="button" onClick={() => onStep(-1)} aria-label="Previous timestamp"><ChevronLeft size={14} /></button>
              {playbackTime || '—'}
              <button type="button" onClick={() => onStep(1)} aria-label="Next timestamp"><ChevronRight size={14} /></button>
            </span>
          )}
          <div className="search-field"><Search size={14} /><input placeholder="Search text, session, L123" value={search} onChange={(e) => reset(setSearch)(e.target.value)} /></div>
        </div>

        <div className="log-lines">
          {visible.slice(current * PAGE_SIZE, (current + 1) * PAGE_SIZE).map((row) => {
            const links = citations.get(row.ref) || []
            const tone = isCited(links) ? 'cited' : row.classification === 'Anomaly' ? 'flagged' : ''
            return (
              <div key={row.ref} ref={row.ref === focusRef ? focusRow : null} className={`log-line ${tone} ${row.ref === focusRef ? 'focused' : ''}`}>
                <button type="button" className="log-line-main" aria-expanded={open === row.ref} onClick={() => setOpen(open === row.ref ? null : row.ref)}>
                  <span className="log-no">L{row.line_no}</span>
                  <code>{recordText(row)}</code>
                  <span className="log-tags">
                    {row.count > 1 && <i className="repeat">×{nf.format(row.count)}</i>}
                    {links.some((l) => l.kind === 'anomaly') && <i className="anomaly">Anomaly</i>}
                    {links.some((l) => l.kind === 'prediction' && !l.minor) && <i className="prediction">Prediction</i>}
                    {links.some((l) => l.kind === 'action') && <i className="action">Action</i>}
                  </span>
                </button>
                {open === row.ref && (
                  <div className="log-detail">
                    <div className="log-meta">
                      <span>SESSION <b>{row.session_id}</b></span>
                      {row.resource_id && <span>RESOURCE <b>{row.resource_id}</b></span>}
                      {row.count > 1 && <span>REPEATED <b>{nf.format(row.count)} times until {row.last_timestamp}</b></span>}
                      <span>SESSION STATUS <b>{row.classification}</b></span>
                    </div>
                    {links.length ? links.map((link) => (
                      <button type="button" className="log-link" key={link.key} disabled={!link.section} onClick={() => onSection(link.section)}>
                        <i className={link.kind}>{link.label}</i><span>{link.detail}</span>
                      </button>
                    )) : <div className="log-none">No finding cites this line.</div>}
                  </div>
                )}
              </div>
            )
          })}
          {!visible.length && <div className="log-none">No lines match these filters.</div>}
        </div>

        {pages > 1 && (
          <div className="log-pager">
            <button type="button" disabled={current === 0} onClick={() => setPage(current - 1)}><ChevronLeft size={14} /> Previous</button>
            <span>Page {current + 1} of {pages} · {nf.format(visible.length)} rows</span>
            <button type="button" disabled={current >= pages - 1} onClick={() => setPage(current + 1)}>Next <ChevronRight size={14} /></button>
          </div>
        )}
      </div>
    </div>
  )
}
