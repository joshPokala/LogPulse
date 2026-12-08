import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity, AlertTriangle, ArrowDownRight, ArrowRight, ArrowUpRight, Bot, Check,
  ChevronDown, ChevronLeft, ChevronRight, CircleHelp, Clock3, CloudUpload, Cpu,
  FileText, Gauge, GitBranch, Layers3, Menu, Pause, Play, Radio, Search, Send,
  Shield, ShieldAlert, Sparkles, Terminal, X, Zap,
} from 'lucide-react'
import { LogRefs, LogsSection } from './Logs'
import { citationsByRef } from './logRefs'
import './App.css'

const ActivityChart = lazy(() => import('./Charts').then((module) => ({ default: module.ActivityChart })))
const RiskGauge = lazy(() => import('./Charts').then((module) => ({ default: module.RiskGauge })))
const EvidenceGraph = lazy(() => import('./EvidenceGraph'))
const API = '/api'
const NAV_ITEMS = [
  { id: 'overview', label: 'Overview', icon: Gauge },
  { id: 'logs', label: 'Logs', icon: Terminal },
  { id: 'incidents', label: 'Incidents', icon: ShieldAlert },
  { id: 'explainability', label: 'Explainability', icon: Search },
  { id: 'predictions', label: 'Predictions', icon: Activity },
  { id: 'actions', label: 'Recommendations', icon: Zap },
  { id: 'advisor', label: 'AI Advisor', icon: Bot },
  { id: 'workflow', label: 'Agent workflow', icon: GitBranch },
  { id: 'validation', label: 'Model validation', icon: Layers3 },
]
const COLORS = { High: '#ff647c', Medium: '#f6b94a', Low: '#41d6a3', Normal: '#41d6a3', Anomaly: '#ff647c', Unscored: '#8f9db3' }
const nf = new Intl.NumberFormat('en-US')
const EMPTY_LIST = []

async function request(path, options) {
  const response = await fetch(`${API}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  const data = await response.json()
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`)
  return data
}

function shortTime(value) {
  if (!value) return '—'
  return value.length > 16 ? value.slice(5, 16) : value
}

function scoreLabel(value) {
  const n = Number(value)
  return Number.isFinite(n) ? n.toFixed(3) : '—'
}

function App() {
  const [bootstrap, setBootstrap] = useState(null)
  const [dataset, setDataset] = useState('')
  const [scenarioId, setScenarioId] = useState('')
  const [payload, setPayload] = useState(null)
  const [section, setSection] = useState('overview')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [playerIndex, setPlayerIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [selectedIncidentId, setSelectedIncidentId] = useState('')
  const [focusedSessionId, setFocusedSessionId] = useState('')
  const [focusedReference, setFocusedReference] = useState('')
  const [eventFilter, setEventFilter] = useState('All events')
  const [search, setSearch] = useState('')
  const [advisorQuestion, setAdvisorQuestion] = useState('')
  const [advisorMessages, setAdvisorMessages] = useState([])
  const [advisorLoading, setAdvisorLoading] = useState(false)
  const [uploadOpen, setUploadOpen] = useState(false)
  const [uploadText, setUploadText] = useState('')
  const [uploadName, setUploadName] = useState('uploaded.log')
  const [mobileNav, setMobileNav] = useState(false)
  const [focusRef, setFocusRef] = useState(null)
  const fileInput = useRef(null)

  const loadReplay = useCallback(async (ds, scenario, upload) => {
    if (!ds) return
    setLoading(true)
    setError('')
    setPlaying(false)
    try {
      if (upload) {
        const data = await request('/replay', {
          method: 'POST',
          body: JSON.stringify({ dataset: ds, upload_text: upload.text, filename: upload.name }),
        })
        setPayload(data)
      } else if (scenario) {
        const data = await request('/replay', {
          method: 'POST',
          body: JSON.stringify({ dataset: ds, scenario }),
        })
        setPayload(data)
      }
      setPlayerIndex(0)
      setAdvisorMessages([])
      setFocusRef(null)
    } catch (e) {
      setError(e.message)
      setPayload(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    request('/bootstrap')
      .then((data) => {
        if (!active) return
        setBootstrap(data)
        setDataset(data.dataset)
        const initialScenario = data.scenarios[0]?.id
        setScenarioId(initialScenario || '')
        if (initialScenario) loadReplay(data.dataset, initialScenario)
        else setLoading(false)
      })
      .catch((e) => {
        if (active) {
          setError(e.message)
          setLoading(false)
        }
      })
    return () => { active = false }
  }, [loadReplay])

  const run = payload?.run
  const events = payload?.events || EMPTY_LIST
  const anomalies = run?.anomalies || EMPTY_LIST
  const anomalyBySession = useMemo(() => new Map(anomalies.map((a) => [a.session_id, a])), [anomalies])
  const enrichedEvents = useMemo(() => events.map((e) => ({
    ...e,
    count: Number(e.count) || 1,
    classification: anomalyBySession.has(e.session_id)
      ? (anomalyBySession.get(e.session_id).alert ? 'Anomaly' : 'Normal')
      : 'Unscored',
  })), [events, anomalyBySession])
  const citations = useMemo(() => citationsByRef(run), [run])
  const openLog = (ref) => { setFocusRef(ref); setSection('logs') }
  const stepTime = (delta) => { setPlaying(false); setPlayerIndex((i) => Math.min(Math.max(0, i + delta), Math.max(0, timeline.length - 1))) }
  const timeline = useMemo(() => [...new Set(enrichedEvents.map((e) => e.timestamp).filter(Boolean))].sort(), [enrichedEvents])
  const timelineLength = timeline.length
  useEffect(() => {
    if (!playing) return undefined
    const timer = window.setInterval(() => {
      setPlayerIndex((current) => {
        const last = Math.max(0, timelineLength - 1)
        if (current >= last) {
          setPlaying(false)
          return last
        }
        return current + 1
      })
    }, 850)
    return () => window.clearInterval(timer)
  }, [playing, timelineLength])

  const currentTimestamp = timeline[Math.min(playerIndex, Math.max(0, timeline.length - 1))]
  const currentEvents = useMemo(
    () => enrichedEvents.filter((e) => e.timestamp === currentTimestamp),
    [enrichedEvents, currentTimestamp],
  )
  const trend = useMemo(() => {
    const points = new Map()
    for (const event of enrichedEvents) {
      if (!event.timestamp) continue
      const point = points.get(event.timestamp) || { timestamp: event.timestamp, Normal: 0, Anomaly: 0, Unscored: 0 }
      point[event.classification] += event.count
      points.set(event.timestamp, point)
    }
    return [...points.values()]
  }, [enrichedEvents])
  const filteredEvents = useMemo(() => currentEvents.filter((event) => {
    const matchesStatus = eventFilter === 'All events' || event.classification === eventFilter
    const query = search.toLowerCase()
    const matchesQuery = !query || [event.message, event.component, event.session_id, event.event_id, event.level]
      .some((value) => String(value || '').toLowerCase().includes(query))
    return matchesStatus && matchesQuery
  }), [currentEvents, eventFilter, search])

  const onDatasetChange = async (value) => {
    setLoading(true)
    setError('')
    setPayload(null)
    setPlaying(false)
    try {
      const data = await request(`/bootstrap?dataset=${encodeURIComponent(value)}`)
      setBootstrap(data)
      setDataset(data.dataset)
      setScenarioId(data.scenarios[0]?.id || '')
      if (data.scenarios[0]) await loadReplay(data.dataset, data.scenarios[0].id)
      else setLoading(false)
    } catch (e) {
      setError(e.message)
      setLoading(false)
    }
  }

  const onScenarioChange = (value) => {
    setScenarioId(value)
    loadReplay(dataset, value)
  }

  const locateReference = (reference) => {
    const parts = String(reference || '').split(':')
    if (parts.length < 3) return
    const sessionId = parts.slice(1, -1).join(':')
    const sourceLine = parts[parts.length - 1].replace(/^L/, '')
    const match = events.find((event) => event.session_id === sessionId && String(event.line_no) === sourceLine)
      || events.find((event) => event.session_id === sessionId)
    if (match?.timestamp) {
      const position = timeline.indexOf(match.timestamp)
      if (position >= 0) setPlayerIndex(position)
    }
    setFocusedSessionId(sessionId)
    setFocusedReference(reference)
    setSearch(sessionId)
    setEventFilter('All events')
    setSection('overview')
  }

  const openRecommendationTarget = (recommendation) => {
    const incident = (run?.incidents || []).find((item) => item.incident_id === recommendation.incident_id)
    if (incident) {
      setSelectedIncidentId(incident.incident_id)
      setSection('incidents')
      return
    }
    setSection('predictions')
  }

  const submitUpload = async () => {
    if (!uploadText.trim()) return
    await loadReplay(dataset, null, { text: uploadText, name: uploadName })
    setUploadOpen(false)
  }

  const submitAdvisor = async (question = advisorQuestion) => {
    if (!question.trim() || !run) return
    const asked = question.trim()
    setAdvisorQuestion('')
    setAdvisorMessages((messages) => [...messages, { role: 'user', text: asked }])
    setAdvisorLoading(true)
    try {
      const answer = await request('/advisor', {
        method: 'POST',
        body: JSON.stringify({ run, question: asked }),
      })
      setAdvisorMessages((messages) => [...messages, { role: 'assistant', text: answer.answer, mode: answer.mode }])
    } catch (e) {
      setAdvisorMessages((messages) => [...messages, { role: 'assistant', text: `I couldn't reach the advisor: ${e.message}` }])
    } finally {
      setAdvisorLoading(false)
    }
  }

  const overview = payload?.overview || bootstrap?.overview || {}
  const metrics = payload?.metrics || bootstrap?.metrics || {}
  const alerts = anomalies.filter((a) => a.alert)
  const high = anomalies.filter((a) => a.risk_level === 'High').length
  const medium = anomalies.filter((a) => a.risk_level === 'Medium').length
  const low = anomalies.filter((a) => a.risk_level === 'Low').length
  const riskData = [{ name: 'High', value: high }, { name: 'Medium', value: medium }, { name: 'Low', value: low }]
  const currentScenario = payload?.scenario
  const topStatus = {
    healthy: ['ok', 'SYSTEM HEALTHY'],
    attention: ['attention', 'ATTENTION NEEDED'],
    degraded: ['degraded', 'ANALYSIS DEGRADED'],
  }[run?.status?.split(':')[0]] || ['idle', run?.status === 'no data' ? 'NO DATA' : 'AWAITING DATA']
  const showUpload = () => setUploadOpen(true)

  return (
    <div className="app-shell">
      <aside className={`sidebar ${mobileNav ? 'sidebar-open' : ''}`}>
        <div className="brand">
          <div className="brand-mark"><Activity size={20} strokeWidth={2.6} /></div>
          <div><span className="brand-name">logpulse</span><span className="brand-caption">INTELLIGENCE PLATFORM</span></div>
          <button className="icon-btn mobile-close" onClick={() => setMobileNav(false)} aria-label="Close navigation"><X size={18} /></button>
        </div>

        <div className="workspace-label">WORKSPACE</div>
        <div className="workspace-card">
          <div className="workspace-avatar"><Cpu size={15} /></div>
          <div className="workspace-copy"><strong>Operations</strong><span>Observability workspace</span></div>
          <ChevronDown size={15} className="muted" />
        </div>

        <div className="nav-label">PLATFORM</div>
        <nav className="nav-list" aria-label="Main navigation">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
            <button key={id} className={`nav-item ${section === id ? 'active' : ''}`} onClick={() => { setFocusRef(null); setSection(id); setMobileNav(false) }}>
              <Icon size={17} strokeWidth={1.8} /><span>{label}</span>
              {id === 'incidents' && alerts.length > 0 && <span className="nav-count">{alerts.length}</span>}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="source-card">
            <div className="source-icon"><Radio size={16} /></div>
            <div><strong>Historical replay</strong><span>Offline · Read-only mode</span></div>
            <span className="source-dot" />
          </div>
          <button className="nav-item docs-link" onClick={() => window.open('https://github.com/logpai/loghub', '_blank', 'noopener,noreferrer')}>
            <CircleHelp size={17} /><span>Documentation</span><ArrowUpRight size={14} className="docs-arrow" />
          </button>
          <div className="profile-row">
            <div className="profile-avatar">LP</div>
            <div className="profile-name"><strong>LogPulse Demo</strong><span>Hackathon edition</span></div>
            <span className="profile-dots">···</span>
          </div>
        </div>
      </aside>

      <main className="main-shell">
        <header className="topbar">
          <button className="icon-btn mobile-menu" onClick={() => setMobileNav(true)} aria-label="Open navigation"><Menu size={19} /></button>
          <div className="breadcrumbs"><span>Workspace</span><ChevronRight size={14} /><strong>{NAV_ITEMS.find((item) => item.id === section)?.label || 'Overview'}</strong></div>
          <div className="topbar-right">
            <div className={`live-status ${topStatus[0]}`}><span className="pulse-dot" /> {topStatus[1]}</div>
            <span className="topbar-divider" />
            <button className="avatar-small" aria-label="User profile">LP</button>
          </div>
        </header>

        <div className="page-content">
          <div className="page-heading">
            <div>
              <div className="eyebrow"><span className="eyebrow-line" /> LOG INTELLIGENCE <span className="eyebrow-sep">/</span> {dataset || 'CONNECTING'}</div>
              <h1>{section === 'overview' ? 'Command center' : NAV_ITEMS.find((item) => item.id === section)?.label}</h1>
              <p className="page-subtitle">
                {section === 'overview' ? 'See the signals behind your infrastructure, all in one place.' : 'Explore evidence-backed operational intelligence from this replay.'}
              </p>
            </div>
            <div className="heading-actions">
              <div className="select-wrap">
                <Layers3 size={15} />
                <select aria-label="Select system" value={dataset} onChange={(e) => onDatasetChange(e.target.value)}>
                  {(bootstrap?.datasets || []).map((name) => <option key={name} value={name}>{name}</option>)}
                </select>
                <ChevronDown size={14} className="select-chevron" />
              </div>
              {bootstrap?.scenarios?.length > 0 && (
                <div className="select-wrap scenario-select">
                  <select aria-label="Select scenario" value={scenarioId} onChange={(e) => onScenarioChange(e.target.value)}>
                    {bootstrap.scenarios.map((scenario) => <option key={scenario.id} value={scenario.id}>{scenario.title}</option>)}
                  </select>
                  <ChevronDown size={14} className="select-chevron" />
                </div>
              )}
              <button className="button-primary" onClick={showUpload}><CloudUpload size={16} /> Analyze logs</button>
            </div>
          </div>

          {bootstrap?.manifest?.synthetic && <div className="alert-banner"><AlertTriangle size={17} /> Synthetic test data is active. These generated results are for software testing only.</div>}
          {error && <div className="error-banner"><AlertTriangle size={17} /><span>{error}</span><button onClick={() => setError('')} aria-label="Dismiss error"><X size={15} /></button></div>}

          {loading && !run ? (
            <div className="loading-state"><div className="loader" /><strong>Preparing your replay</strong><span>Running the existing LogPulse analysis pipeline…</span></div>
          ) : !run ? (
            <div className="loading-state"><Shield size={25} /><strong>No replay available</strong><span>Select a scenario or analyze a log file to get started.</span></div>
          ) : (
            <>
              {section === 'overview' && (
                <OverviewSection
                  overview={overview} metrics={metrics} anomalies={anomalies} alerts={alerts}
                  riskData={riskData} trend={trend}
                  playerIndex={playerIndex} setPlayerIndex={setPlayerIndex} currentTimestamp={currentTimestamp}
                  playing={playing} setPlaying={setPlaying} currentEvents={currentEvents} filteredEvents={filteredEvents}
                  eventFilter={eventFilter} setEventFilter={setEventFilter} search={search} setSearch={setSearch}
                  run={run} onSection={setSection} scenario={currentScenario}
                  onExplainSession={(sessionId) => { setFocusedSessionId(sessionId); setSection('explainability') }}
                  focusedReference={focusedReference} dataset={dataset}
                />
              )}
              {section === 'incidents' && (
                <IncidentsSection incidents={run.incidents || []} anomalies={anomalies} events={events}
                  source={payload?.source} selectedIncidentId={selectedIncidentId}
                  onSelectIncident={setSelectedIncidentId} onLocateReference={locateReference} />
              )}
              {section === 'explainability' && (
                <ExplainabilitySection
                  dataset={dataset} anomalies={anomalies} source={payload?.source}
                  selectedSessionId={focusedSessionId} onSelectSession={setFocusedSessionId}
                  onLocateReference={locateReference}
                />
              )}
              {section === 'predictions' && <PredictionsSection predictions={run.predictions || []} dataset={dataset} onOpenLog={openLog} />}
              {section === 'actions' && (
                <ActionsSection recommendations={run.recommendations || []}
                  onOpenLog={openLog} onOpenTarget={openRecommendationTarget} />
              )}
              {section === 'logs' && (
                <LogsSection dataset={dataset} healthyCounts={bootstrap?.detector?.novelty?.counts} events={enrichedEvents} citations={citations} focusRef={focusRef}
                  playbackTime={currentTimestamp} onStep={stepTime} onSection={setSection} />
              )}
              {section === 'advisor' && (
                <AdvisorSection messages={advisorMessages} question={advisorQuestion} setQuestion={setAdvisorQuestion}
                  onSubmit={submitAdvisor} loading={advisorLoading} />
              )}
              {section === 'workflow' && <WorkflowSection run={run} />}
              {section === 'validation' && <ValidationSection metrics={metrics} overview={overview} detector={bootstrap?.detector} />}
              <footer className="page-footer">
                <span><span className="footer-dot" /> ANALYSIS COMPLETE <span className="footer-sep">·</span> {run.status}</span>
                <span>LogPulse Intelligence <span className="footer-sep">·</span> Evidence-led, human-approved</span>
              </footer>
            </>
          )}
        </div>
      </main>

      {uploadOpen && (
        <div className="modal-backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) setUploadOpen(false) }}>
          <div className="upload-modal">
            <div className="modal-header"><div><span className="modal-kicker">BRING YOUR OWN DATA</span><h2>Analyze log files</h2></div><button className="icon-btn" onClick={() => setUploadOpen(false)} aria-label="Close"><X size={18} /></button></div>
            <p className="modal-copy">Run the same LogPulse pipeline on raw {dataset} logs. Files stay local and are limited to 20,000 lines.</p>
            <input ref={fileInput} type="file" accept=".log,.txt" hidden onChange={async (e) => {
              const file = e.target.files?.[0]
              if (!file) return
              setUploadName(file.name)
              setUploadText(await file.text())
            }} />
            <button className={`drop-zone ${uploadText ? 'has-file' : ''}`} onClick={() => fileInput.current?.click()}>
              <div className="drop-icon"><CloudUpload size={21} /></div>
              <strong>{uploadName !== 'uploaded.log' ? uploadName : 'Choose a log file'}</strong>
              <span>{uploadText ? `${uploadText.split(/\r?\n/).filter(Boolean).length.toLocaleString()} lines ready` : 'or paste log lines below · .log and .txt'}</span>
            </button>
            <label className="field-label" htmlFor="log-paste">PASTE LOGS</label>
            <textarea id="log-paste" className="log-textarea" value={uploadText} onChange={(e) => { setUploadText(e.target.value); setUploadName('pasted_log.log') }} placeholder="Paste raw log lines here…" />
            <div className="modal-actions"><span>{nf.format(uploadText.split(/\r?\n/).filter(Boolean).length)} / 20,000 lines</span><button className="button-primary" onClick={submitUpload} disabled={!uploadText.trim() || loading}>{loading ? 'Analyzing…' : <><Sparkles size={15} /> Analyze locally</>}</button></div>
          </div>
        </div>
      )}
    </div>
  )
}

function OverviewSection(props) {
  const { overview, metrics, anomalies, alerts, riskData, trend, playerIndex,
    setPlayerIndex, currentTimestamp, playing, setPlaying, currentEvents, filteredEvents, eventFilter,
    setEventFilter, search, setSearch, run, onSection, scenario, onExplainSession,
    focusedReference, dataset } = props
  const detector = metrics.detector || {}
  const totalLogs = anomalies.reduce((sum, item) => sum + (Number(item.total_logs) || 0), 0)
  const medianScore = anomalies.length ? [...anomalies].sort((a, b) => a.model_score - b.model_score)[Math.floor(anomalies.length / 2)].model_score : null
  const trendCount = trend.length
  const activeIndex = Math.min(playerIndex, Math.max(0, trendCount - 1))
  const selectedPoint = trend[activeIndex]
  const levelCount = currentEvents.reduce((sum, event) => sum + (Number(event.count) || 1), 0)
  const activeAnomalyCount = currentEvents.filter((event) => {
    const current = anomalies.find((item) => item.session_id === event.session_id)
    return current?.alert
  }).reduce((sum, event) => sum + (Number(event.count) || 1), 0)
  const normalCount = Math.max(0, levelCount - activeAnomalyCount)
  const sessions = [...anomalies].sort((a, b) => b.model_score - a.model_score).slice(0, 6)
  const exactReferenceEvent = filteredEvents.find(
    (event) => focusedReference === `${dataset}:${event.session_id}:L${event.line_no}`,
  )
  const displayEvents = [
    ...(exactReferenceEvent ? [exactReferenceEvent] : []),
    ...filteredEvents.filter((event) => event !== exactReferenceEvent),
  ].slice(0, 12)

  return (
    <div className="overview-layout">
      <section className="overview-main">
        <div className="summary-grid">
          <MetricCard label="Total log volume" value={nf.format(overview.lines || totalLogs)} meta="Across the full dataset" icon={FileText} tone="blue" trend="Historical" />
          <MetricCard label="Sessions analyzed" value={nf.format(overview.sessions || anomalies.length)} meta={overview.unit || 'In this replay'} icon={Layers3} tone="violet" trend={`${anomalies.length} in replay`} />
          <MetricCard label="Flagged sessions" value={nf.format(overview.alerts ?? alerts.length)} meta="Detector threshold exceeded" icon={ShieldAlert} tone="red" trend={`${alerts.length} this replay`} />
          <MetricCard label="Median model score" value={scoreLabel(medianScore)} meta="Ranking score · not a probability" icon={Activity} tone="green" trend={detector.f1 ? `F1 ${detector.f1.toFixed(2)}` : 'Score signal'} />
        </div>

        <section className="panel trend-panel">
          <div className="panel-heading">
            <div><div className="section-overline">SIGNAL OVER TIME</div><h2>Log activity</h2><p>Normal and anomalous events across the selected replay.</p></div>
            <div className="panel-heading-right"><span className="range-pill"><Clock3 size={13} /> {trendCount} time points</span><button className="more-button" onClick={() => onSection('incidents')}>View incidents <ArrowRight size={14} /></button></div>
          </div>
          <div className="chart-legend"><span><i className="legend-dot green" /> Normal</span><span><i className="legend-dot red" /> Anomaly</span><span><i className="legend-dot gray" /> Unscored</span></div>
          <div className="activity-chart">
            {trend.length ? <Suspense fallback={<div className="chart-empty">Loading signal graph…</div>}><ActivityChart trend={trend} selectedTimestamp={selectedPoint?.timestamp} /></Suspense> : <div className="chart-empty">No timestamped data in this replay.</div>}
          </div>
          <div className="playback-bar">
            <button className="player-button" onClick={() => {
              if (activeIndex >= trendCount - 1) setPlayerIndex(0)
              setPlaying(!playing)
            }} disabled={!trendCount} aria-label={playing ? 'Pause playback' : 'Play playback'}>
              {playing ? <Pause size={15} fill="currentColor" /> : <Play size={15} fill="currentColor" />}
            </button>
            <button className="skip-button" disabled={activeIndex === 0} onClick={() => { setPlaying(false); setPlayerIndex(Math.max(0, activeIndex - 1)) }} aria-label="Previous timestamp"><ChevronLeft size={17} /></button>
            <button className="skip-button" disabled={activeIndex >= trendCount - 1} onClick={() => { setPlaying(false); setPlayerIndex(Math.min(trendCount - 1, activeIndex + 1)) }} aria-label="Next timestamp"><ChevronRight size={17} /></button>
            <div className="player-track">
              <input aria-label="Timestamp playback position" type="range" min="0" max={Math.max(0, trendCount - 1)} value={activeIndex} onChange={(e) => { setPlaying(false); setPlayerIndex(Number(e.target.value)) }} style={{ '--range-progress': `${trendCount > 1 ? activeIndex / (trendCount - 1) * 100 : 0}%` }} />
            </div>
            <span className="player-time">{shortTime(selectedPoint?.timestamp || currentTimestamp)}</span>
            <span className="player-index">{trendCount ? `${activeIndex + 1} / ${trendCount}` : '0 / 0'}</span>
          </div>
          <div className="timestamp-strip">
            <div className="timestamp-stat"><span className="legend-dot green" /><span>Normal</span><strong>{nf.format(normalCount)}</strong></div>
            <div className="timestamp-stat"><span className="legend-dot red" /><span>Anomaly</span><strong>{nf.format(activeAnomalyCount)}</strong></div>
            <div className="timestamp-stat"><span className="timestamp-mini-icon"><Layers3 size={14} /></span><span>Sessions at this time</span><strong>{new Set(currentEvents.map((event) => event.session_id)).size}</strong></div>
            <span className="timestamp-value">{selectedPoint?.timestamp || currentTimestamp || 'Waiting for events'}</span>
          </div>
        </section>

        <section className="panel event-panel">
          <div className="panel-heading event-heading">
            <div><div className="section-overline">LIVE EVENT STREAM</div><h2>Events at this timestamp <span className="count-badge">{nf.format(currentEvents.length)}</span></h2></div>
            <div className="event-tools">
              <div className="search-field"><Search size={14} /><input placeholder="Search events" value={search} onChange={(e) => setSearch(e.target.value)} /></div>
              <select value={eventFilter} onChange={(e) => setEventFilter(e.target.value)} aria-label="Filter events">
                <option>All events</option><option>Anomaly</option><option>Normal</option><option>Unscored</option>
              </select>
            </div>
          </div>
          <div className="event-table-wrap">
            <table className="data-table">
              <thead><tr><th>SEVERITY</th><th>EVENT</th><th>SESSION / RESOURCE</th><th>TIME</th><th>COUNT</th></tr></thead>
              <tbody>
                {displayEvents.map((event, index) => (
                  <tr key={`${event.session_id}-${event.line_no}-${index}`}
                    className={focusedReference === `${dataset}:${event.session_id}:L${event.line_no}` ? 'focused-event-row' : ''}>
                    <td><span className={`status-tag ${event.classification.toLowerCase()}`}><i />{event.classification}</span></td>
                    <td><div className="event-message"><strong>{event.component || event.event_id || 'System event'}</strong><span>{event.message || 'No message available'}</span></div></td>
                    <td><div className="session-cell"><strong>{event.session_id}</strong><span>{event.resource_id || event.level || '—'}</span></div></td>
                    <td className="mono-cell">{event.timestamp || '—'}</td>
                    <td className="count-cell">{nf.format(event.count)}</td>
                  </tr>
                ))}
                {!displayEvents.length && <tr><td colSpan="5" className="empty-table">No events match this filter.</td></tr>}
              </tbody>
            </table>
          </div>
          {currentEvents.length > displayEvents.length && <div className="table-foot">Showing {displayEvents.length} of {nf.format(filteredEvents.length)} matching events at this timestamp.</div>}
        </section>
      </section>

      <aside className="overview-aside">
        <section className="panel health-panel">
          <div className="aside-panel-title"><div><div className="section-overline">REPLAY STATUS</div><h3>System health</h3></div><span className={`health-pill ${run.status?.startsWith('healthy') ? 'ok' : 'attention'}`}><i />{run.status?.startsWith('healthy') ? 'Healthy' : 'Attention'}</span></div>
          <div className="health-score"><Suspense fallback={<div className="health-gauge gauge-loading" />}><RiskGauge data={riskData} alerts={alerts.length} /></Suspense><div className="health-copy"><strong>{alerts.length ? 'Signals need attention' : 'Looking steady'}</strong><span>{anomalies.length} sessions scored in this replay</span><button onClick={() => onSection('incidents')}>Explore alerts <ArrowRight size={13} /></button></div></div>
          <div className="risk-legend">
            {riskData.map((item) => <div key={item.name}><span><i className="legend-dot" style={{ backgroundColor: COLORS[item.name] }} />{item.name} risk</span><strong>{item.value}</strong></div>)}
          </div>
          <div className="health-divider" />
          <div className="health-fact"><span>Analysis status</span><strong><i className="tiny-check"><Check size={10} /></i> Complete</strong></div>
          <div className="health-fact"><span>Agent steps</span><strong>{(run.trace || []).length} executed</strong></div>
          <div className="health-fact"><span>Events ingested</span><strong>{nf.format(eventsCount(run, currentEvents))}</strong></div>
        </section>

        <section className="panel sessions-panel">
          <div className="aside-panel-title"><div><div className="section-overline">HIGHEST SCORES</div><h3>Sessions to review</h3></div><button className="tiny-link" onClick={() => onSection('incidents')}>All <ArrowRight size={12} /></button></div>
          {sessions.length ? <div className="session-list">{sessions.map((item) => (
            <button className="session-item clickable-session" key={item.session_id}
              onClick={() => onExplainSession(item.session_id)} title="Explain why this session was flagged">
              <span className={`risk-indicator ${item.risk_level.toLowerCase()}`} />
              <div className="session-item-copy"><strong>{item.session_id}</strong><span>{nf.format(item.total_logs)} log lines · {item.unique_events} event types</span></div>
              <div className="session-score"><strong>{scoreLabel(item.model_score)}</strong><span>{item.risk_level}</span></div>
            </button>
          ))}</div> : <div className="aside-empty">No sessions scored yet.</div>}
          <button className="full-width-link" onClick={() => onSection('incidents')}>Review all sessions <ArrowRight size={14} /></button>
        </section>

        <section className="assistant-card">
          <div className="assistant-orb"><Sparkles size={17} /></div>
          <div className="assistant-label">LOGPULSE ADVISOR</div>
          <h3>Need the why<br />behind the signal?</h3>
          <p>Ask questions about incidents, evidence, and recommended next steps.</p>
          <button onClick={() => onSection('advisor')}>Ask the advisor <ArrowRight size={14} /></button>
          <div className="assistant-grid" />
        </section>

        {scenario && <div className="scenario-note"><Clock3 size={13} /><span>{scenario.title}</span></div>}
      </aside>
    </div>
  )
}

function eventsCount(run, currentEvents) {
  const total = run.n_events
  return total || currentEvents.reduce((sum, item) => sum + (Number(item.count) || 1), 0)
}

function MetricCard({ label, value, meta, icon: Icon, tone, trend }) {
  return <div className="metric-card"><div className="metric-top"><span>{label}</span><span className={`metric-icon ${tone}`}><Icon size={16} /></span></div><div className="metric-value">{value}</div><div className="metric-bottom"><span>{meta}</span><span className={`metric-trend ${tone}`}>{tone === 'red' ? <ArrowUpRight size={12} /> : tone === 'green' ? <ArrowDownRight size={12} /> : null}{trend}</span></div></div>
}

function IncidentsSection({ incidents, anomalies, events, source, selectedIncidentId, onSelectIncident, onLocateReference }) {
  const incident = incidents.find((item) => item.incident_id === selectedIncidentId) || incidents[0]
  const rootCauseUnknown = incident?.pattern_ids?.includes('UNKNOWN')
  return (
    <div className="section-layout">
      <div className="section-intro"><div><div className="section-overline">CORRELATED EVENTS & ROOT-CAUSE HYPOTHESES</div><h2>Incident intelligence</h2><p>Explore how the sessions were grouped and which log evidence supports each candidate explanation. Correlation does not prove cause.</p></div><span className="range-pill">{incidents.length} incident{incidents.length === 1 ? '' : 's'} detected</span></div>
      {!incident ? <EmptyState icon={Shield} title="No correlated incidents" text="No session in this replay crossed the alert threshold." /> : (
        <div className="incident-layout">
          <div className="panel incident-list-panel">{incidents.map((item) => <button key={item.incident_id} className={`incident-list-item ${incident.incident_id === item.incident_id ? 'selected' : ''}`} onClick={() => onSelectIncident(item.incident_id)}><span className="incident-list-icon"><AlertTriangle size={16} /></span><span className="incident-list-copy"><strong>{item.pattern}</strong><small>{item.incident_id} · {item.sessions.length} sessions</small></span><ChevronRight size={15} /></button>)}</div>
          <div className="panel incident-detail">
            <div className="incident-title-row"><div><div className="section-overline">{incident.incident_id} · {incident.correlation_strength?.toUpperCase()} CORRELATION</div><h2>{incident.pattern}</h2></div><span className="status-tag anomaly"><i />High signal</span></div>
            <p className="incident-summary">{incident.correlation_basis?.join(' · ') || 'Related sessions in this replay.'}</p>
            <div className="incident-metrics"><MiniFact label="Sessions" value={incident.sessions.length} /><MiniFact label="Components" value={incident.components?.length || '—'} /><MiniFact label="Peak score" value={scoreLabel(incident.max_score)} /></div>
            <section className="root-cause-card">
              <div className="root-cause-heading"><div><div className="section-overline">ROOT-CAUSE ANALYSIS</div><h3>{rootCauseUnknown ? 'Cause unknown' : 'Candidate explanation'}</h3></div><span className={`assessment-pill ${rootCauseUnknown ? 'unknown' : ''}`}><CircleHelp size={12} />{rootCauseUnknown ? 'No matching rule' : 'Unconfirmed hypothesis'}</span></div>
              <p>{rootCauseUnknown ? 'No curated knowledge-base rule matched the detector evidence. This incident is abnormal, but LogPulse has not inferred a specific cause.' : incident.hypotheses?.[0]}</p>
              <div className="root-cause-meta"><span>Matched pattern <b>{incident.pattern}</b></span><span>Rule ID <b>{incident.pattern_ids?.join(', ') || 'UNKNOWN'}</b></span></div>
              {incident.missing_context?.length > 0 && <div className="missing-context"><strong>What is missing to confirm cause</strong><span>{incident.missing_context.join(' · ')}</span></div>}
            </section>
            <div className="detail-block">
              <div className="detail-heading">EVIDENCE GRAPH <span>click a log node to open its source line</span></div>
              <Suspense fallback={<div className="graph-loading">Preparing evidence graph…</div>}>
                <EvidenceGraph incident={incident} anomalies={anomalies} onLocate={onLocateReference} />
              </Suspense>
              <div className="trace-source"><FileText size={13} /><span>{source?.kind === 'upload' ? `Uploaded source: ${source.name || 'log file'} (line numbers refer to the supplied file)` : `Normalized event store: ${source?.event_store || `artifacts/${incident.dataset}/events.csv.gz`}. Evidence references retain dataset session and source line.`}</span></div>
            </div>
            <div className="detail-block">                        <div className="detail-heading">EVIDENCE TIMELINE <span>{incident.timeline?.length || 0} events · select a row to trace it</span></div><div className="timeline-list">{(incident.timeline || []).slice(0, 20).map((item, index) => <button className="timeline-row timeline-row-button" key={`${item.ref}-${index}`} onClick={() => onLocateReference(item.ref)} title={`Open ${item.ref}`}><span className="timeline-marker" /><span className="timeline-time">{shortTime(item.timestamp)}</span><span className="timeline-body"><strong>{item.component || item.event_id}</strong><small>{item.message}</small><small className="timeline-ref">{item.ref}</small></span><span className="timeline-count">×{item.count}</span></button>)}</div></div>
            <div className="detail-block"><div className="detail-heading">RELATED SESSIONS</div><div className="session-chip-list">{incident.sessions.map((id) => { const anomaly = anomalies.find((item) => item.session_id === id); return <button className="session-chip session-chip-button" key={id} onClick={() => onLocateReference(anomaly?.evidence?.[0]?.ref)}><i className={`risk-indicator ${(anomaly?.risk_level || 'low').toLowerCase()}`} />{id}<b>{scoreLabel(anomaly?.model_score)}</b></button> })}</div></div>
            {incident.services?.length > 0 && <div className="detail-block"><div className="detail-heading">SERVICE CONTEXT <span>catalog mapping · not live telemetry</span></div><div className="service-context-list">{incident.services.map((service) => <div key={service.service}><strong>{service.service}</strong><span>{service.role}</span><small>{service.components?.join(', ')}</small></div>)}</div></div>}
            {events.length > 0 && <p className="trace-explainer">Traceback uses the normalized event row's <code>dataset:session_id:Lline_no</code> reference. Prepared examples link to the original source-line number when available; uploaded logs retain line numbers from the supplied file.</p>}
          </div>
        </div>
      )}
    </div>
  )
}

function ExplainabilitySection({ dataset, anomalies, source, selectedSessionId, onSelectSession, onLocateReference }) {
  const flagged = anomalies.filter((item) => item.alert)
  const selected = anomalies.find((item) => item.session_id === selectedSessionId)
    || flagged[0]
    || anomalies[0]
  const detectorFamily = selected?.model_id?.includes('logreg') ? 'Supervised logistic-regression detector' : 'Novelty heuristic detector'
  const parserGuides = {
    BGL: {
      parser: 'parse_bgl',
      unit: 'One hourly window (session ID is the hour)',
      steps: [
        ['Split the raw record', 'Read the timestamp, node, component, severity, and message fields. The leading alert tag is used only as a training/evaluation label; it is not an input feature at replay time.'],
        ['Normalize event type', 'The message is templated into an event ID so changing numbers and IDs do not create a new event type. The original normalized message is retained for evidence.'],
        ['Build the scored session', 'Events in the same hour are counted together, then the detector scores that hourly window.'],
      ],
    },
    HDFS: {
      parser: 'parse_hdfs + template matcher',
      unit: 'One HDFS block ID (session ID)',
      steps: [
        ['Read the log record', 'Extract timestamp, severity, component, message, block IDs, and any DataNode IPs present in the message.'],
        ['Map to an event ID', 'A template matcher maps the message to a known E-id. The block ID becomes the session, and events are counted within that block.'],
        ['Score the completed block', 'The detector scores the block event counts; the separate early predictor uses only a configured event prefix.'],
      ],
    },
    Hadoop: {
      parser: 'parse_hadoop_file',
      unit: 'One container log file (session ID)',
      steps: [
        ['Read each line', 'Structured lines provide timestamp, level, component, and message. Continuation or stack-trace lines are retained as TRACE events.'],
        ['Normalize and identify', 'Message templates form event IDs. The container log is the session and the application ID is the resource.'],
        ['Score the session', 'Events are counted by type inside the container session before anomaly detection.'],
      ],
    },
    OpenStack: {
      parser: 'parse_openstack',
      unit: 'One instance UUID (session ID)',
      steps: [
        ['Extract the instance record', 'Read timestamp, level, component, and message; the instance UUID supplies both session and resource identity.'],
        ['Remove volatile tokens', 'Request and instance tokens are removed from the message before its event template is created.'],
        ['Score the session', 'Event IDs are counted within an instance session and passed to the existing detector.'],
      ],
    },
  }
  const guide = parserGuides[dataset]

  return (
    <div className="section-layout">
      <div className="section-intro">
        <div><div className="section-overline">DATA LINEAGE & DETECTOR EXPLANATION</div><h2>Explainability</h2><p>Follow a record from parsing through scoring, evidence selection, and source-line traceback.</p></div>
        <span className="range-pill"><Search size={13} /> {anomalies.length} scored sessions</span>
      </div>

      <section className="panel parsing-panel">
        <div className="explain-section-heading"><div><div className="section-overline">01 · RAW DATA → NORMALIZED EVENTS</div><h3>How {dataset} logs are parsed</h3></div><code>logpulse/parsing.py · {guide?.parser}</code></div>
        <div className="parsing-unit"><Layers3 size={14} /><span>Detection unit</span><strong>{guide?.unit}</strong></div>
        <div className="parsing-steps">{(guide?.steps || []).map(([title, text], index) => <div className="parsing-step" key={title}><span className="step-number">{String(index + 1).padStart(2, '0')}</span><div><strong>{title}</strong><p>{text}</p></div></div>)}</div>
        <div className="normalized-fields"><strong>Normalized fields retained for inspection</strong><div>{['timestamp', 'session_id', 'component', 'level', 'event_id', 'resource_id', 'message', 'count', 'line_no'].map((field) => <code key={field}>{field}</code>)}</div></div>
        <p className="parsing-caveat">The app displays normalized event rows from the prepared artifact or the uploaded file. Variable values can be masked in event IDs; the retained message and line reference help you validate the record.</p>
      </section>

      <div className="explain-detail-layout">
        <section className="panel scored-sessions">
          <div className="detail-heading">SESSIONS · SELECT TO EXPLAIN</div>
          {anomalies.length ? anomalies.slice().sort((a, b) => b.model_score - a.model_score).map((item) => (
            <button key={item.session_id} className={`scored-session ${selected?.session_id === item.session_id ? 'selected' : ''}`}
              onClick={() => onSelectSession(item.session_id)}>
              <span className={`risk-indicator ${item.risk_level.toLowerCase()}`} />
              <span className="scored-session-copy"><strong>{item.session_id}</strong><small>{item.risk_level} · {item.alert ? 'threshold exceeded' : 'below alert threshold'}</small></span>
              <span className="scored-session-score">{scoreLabel(item.model_score)}</span>
            </button>
          )) : <p className="no-evidence">No sessions were scored in this replay.</p>}
        </section>

        {!selected ? <EmptyState icon={Activity} title="No scored session" text="Select a replay with events to inspect its detector output." /> : (
          <section className="panel detector-explanation">
            <div className="explain-section-heading"><div><div className="section-overline">02 · SESSION-LEVEL DETECTOR RESULT</div><h3>Why this session was {selected.alert ? 'flagged' : 'not flagged'}</h3></div><span className={`status-tag ${selected.alert ? 'anomaly' : 'normal'}`}><i />{selected.alert ? 'Alert' : 'Below threshold'}</span></div>
            <div className="score-comparison">
              <div><span>Model score</span><strong>{scoreLabel(selected.model_score)}</strong></div>
              <div className="score-track"><i style={{ width: `${Math.min(100, Math.max(0, Number(selected.model_score) * 100))}%` }} /><b style={{ left: `${Math.min(100, Math.max(0, Number(selected.threshold) * 100))}%` }} title={`Alert threshold ${selected.threshold}`} /></div>
              <div><span>Alert threshold</span><strong>{scoreLabel(selected.threshold)}</strong></div>
            </div>
            <p className="score-rule">{detectorFamily}. The session is alerted when its score meets or exceeds the detector threshold. <strong>This score is a ranking score, not a probability of failure.</strong></p>
            <div className="detector-facts">
              <MiniFact label="Risk band" value={selected.risk_level} />
              <MiniFact label="Training percentile" value={`${Math.round((Number(selected.risk_percentile) || 0) * 100)}th`} />
              <MiniFact label="Log count" value={nf.format(selected.total_logs)} />
              <MiniFact label="Unique event types" value={nf.format(selected.unique_events)} />
              <MiniFact label="Never-seen events" value={nf.format(selected.never_seen_events)} />
              <MiniFact label="Severity ratio" value={selected.bad_level_ratio == null ? 'Not available' : `${(selected.bad_level_ratio * 100).toFixed(1)}%`} />
            </div>
            <div className="volume-note"><Activity size={14} /><span>{selected.volume_note}</span></div>
            <div className="detail-block">
              <div className="detail-heading">03 · DETECTOR EVIDENCE <span>{selected.evidence?.length || 0} representative event types</span></div>
              <p className="evidence-explainer">These are the highest-ranked evidence events for this session. A weight is the model's event contribution for the logistic-regression detector, or an event-rarity score for the novelty heuristic; it is not a probability and does not by itself equal the session score.</p>
              <div className="evidence-explanation-list">{(selected.evidence || []).map((item) => (
                <article className="evidence-explanation" key={item.ref}>
                  <span className={`evidence-kind-icon ${item.never_seen ? 'novel' : ''}`}><FileText size={14} /></span>
                  <div className="evidence-explanation-main">
                    <strong>{item.event_id || 'Unknown event type'} {item.never_seen && <em>NEVER SEEN IN NORMAL TRAINING DATA</em>}</strong>
                    <p>{item.message}</p>
                    <span>{nf.format(item.count)} occurrence{item.count === 1 ? '' : 's'} · evidence weight {Number(item.weight).toFixed(3)}</span>
                  </div>
                  <button className="trace-button" onClick={() => onLocateReference(item.ref)} title={`Trace ${item.ref}`}><Search size={12} />Trace line</button>
                  <code className="evidence-ref">{item.ref}</code>
                </article>
              ))}</div>
              {!selected.evidence?.length && <p className="no-evidence">No representative evidence rows were emitted for this session.</p>}
            </div>
            <div className="trace-source"><FileText size={13} /><span>{source?.kind === 'upload' ? `Source: uploaded file ${source.name || 'log file'}; L-number refers to the source file's line.` : `Source: ${source?.event_store || `artifacts/${dataset}/events.csv.gz`}. The reference encodes dataset, session ID, and source line number.`}</span></div>
          </section>
        )}
      </div>
    </div>
  )
}

function PredictionsSection({ predictions, dataset, onOpenLog }) {
  return <div className="section-layout"><div className="section-intro"><div><div className="section-overline">FORWARD-LOOKING SIGNALS</div><h2>Risk predictions</h2><p>Predictions are presented with method, horizon, evidence, and confidence context.</p></div><span className="range-pill">{predictions.length} signals</span></div>{dataset === 'HDFS' && <div className="info-banner"><Activity size={16} /> HDFS predictions read each block's early events. Detection uses the completed block.</div>}{predictions.length ? <div className="prediction-grid">{predictions.map((item) => <article className="panel prediction-card" key={item.prediction_id}><div className="prediction-card-top"><span className={`risk-pill ${item.risk_level.toLowerCase()}`}>{item.risk_level} risk</span><span className="prediction-kind">{item.kind?.replaceAll('_', ' ')}</span></div><h3>{item.resource}</h3><div className="prediction-failure">{item.failure_type}</div><div className="prediction-facts"><MiniFact label="Horizon" value={item.horizon} /><MiniFact label="Confidence" value={item.confidence} /></div>{item.risk_score != null && <div className="prediction-score"><span>Model score · not a probability</span><strong>{scoreLabel(item.risk_score)}</strong></div>}{item.factors?.length > 0 && <div className="factor-list">{item.factors.slice(0, 3).map((factor, index) => <div key={index}><span className="factor-dot" />{factor}</div>)}</div>}{item.evidence?.length > 0 && <div className="prediction-evidence"><Terminal size={13} />{item.evidence[0]}</div>}{item.evidence_refs?.length > 0 && <LogRefs refs={item.evidence_refs.slice(0, 3)} onOpen={onOpenLog} />}</article>)}</div> : <EmptyState icon={Activity} title="No prediction signals" text="No prediction was produced for this replay." />}</div>
}

function ActionsSection({ recommendations, onOpenLog, onOpenTarget }) {
  const priorityClass = (value) => value?.toLowerCase() || 'p3'
  return (
    <div className="section-layout">
      <div className="section-intro"><div><div className="section-overline">HUMAN-APPROVED OPERATIONS</div><h2>Recommended actions</h2><p>Evidence-linked guidance only. LogPulse never executes operational commands.</p></div><span className="range-pill">{recommendations.length} recommendations</span></div>
      {recommendations.length ? <div className="action-list">{recommendations.map((item) => (
        <article className="panel action-card" key={item.recommendation_id}>
          <div className={`priority-block ${priorityClass(item.priority)}`}><span>{item.priority}</span><small>PRIORITY</small></div>
          <div className="action-main">
            <div className="action-title-row"><h3>{item.action}</h3><span className="approval-pill"><Shield size={12} />{item.needs_human_approval ? 'Approval required' : 'Review before action'}</span></div>
            <p>{item.reason}</p>
            <div className="action-meta"><span>INCIDENT <b>{item.incident_id}</b></span><span>EVIDENCE <b>{item.evidence_strength}</b></span><span>RECOVERY <b>{item.expected_recovery_time}</b></span></div>
            <div className="action-details"><div><strong>Suspected cause</strong><span>{item.suspected_cause}</span></div><div><strong>Verify</strong><span>{item.verification}</span></div></div>
            <div className="evidence-lines">LOG LINES <LogRefs refs={item.evidence_refs} onOpen={onOpenLog} /></div>
          </div>
          <button className="action-arrow-button" aria-label={`Open evidence for ${item.incident_id}`}
            title="Open linked incident or prediction" onClick={() => onOpenTarget(item)}>
            <ArrowRight size={16} />
          </button>
        </article>
      ))}</div> : <EmptyState icon={Zap} title="No action recommended" text="Nothing is above the action thresholds. Continue monitoring this system." />}
    </div>
  )
}

function AdvisorSection({ messages, question, setQuestion, onSubmit, loading }) {
  const messageEnd = useRef(null)
  useEffect(() => { messageEnd.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, loading])
  const prompts = ['What is happening?', 'Why was it flagged?', 'What should I do next?', 'Is this just a normal spike?']
  return <div className="advisor-layout"><div className="advisor-header"><div className="advisor-mark"><Sparkles size={21} /></div><div><div className="section-overline">EVIDENCE-GROUNDED ASSISTANT</div><h2>Ask LogPulse Advisor</h2><p>Answers are grounded in the current replay. Hypotheses remain clearly marked as unconfirmed.</p></div></div><div className="panel chat-panel">{messages.length === 0 ? <div className="chat-welcome"><div className="chat-welcome-icon"><Bot size={22} /></div><h3>What would you like to understand?</h3><p>Ask about anomalies, related events, model confidence, predictions, or next steps.</p><div className="prompt-grid">{prompts.map((prompt) => <button key={prompt} onClick={() => onSubmit(prompt)}>{prompt}<ArrowRight size={13} /></button>)}</div></div> : <div className="chat-messages">{messages.map((message, index) => <div className={`chat-message ${message.role}`} key={index}><div className="chat-avatar">{message.role === 'assistant' ? <Sparkles size={14} /> : 'You'}</div><div className="chat-bubble"><p>{message.text}</p>{message.mode && <span className="chat-mode">{message.mode}</span>}</div></div>)}{loading && <div className="chat-message assistant"><div className="chat-avatar"><Sparkles size={14} /></div><div className="chat-bubble typing"><i /><i /><i /></div></div>}<div ref={messageEnd} /></div>}<form className="chat-input-row" onSubmit={(e) => { e.preventDefault(); onSubmit() }}><input value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Ask a question about this replay…" /><button type="submit" className="send-button" disabled={!question.trim() || loading}><Send size={16} /></button></form></div><div className="advisor-footnote"><Shield size={13} /> Responses use existing LogPulse analysis. Recommendations require human judgment.</div></div>
}

function WorkflowSection({ run }) {
  const trace = run.trace || []
  const errors = run.errors || []
  return <div className="section-layout"><div className="section-intro"><div><div className="section-overline">LANGGRAPH EXECUTION</div><h2>Agent workflow</h2><p>Follow how LogPulse moves from raw events to operational intelligence.</p></div><span className="range-pill"><GitBranch size={13} /> {trace.length} steps</span></div><div className="workflow-grid"><div className="workflow-rail">{trace.map((step, index) => <div className="workflow-step" key={`${step.agent}-${index}`}><div className={`workflow-node ${step.status === 'failed' ? 'failed' : 'complete'}`}>{step.status === 'failed' ? <X size={15} /> : <Check size={15} />}</div><div className="workflow-connector" /><div className="panel workflow-card"><div className="workflow-card-top"><span>STEP {String(index + 1).padStart(2, '0')}</span><span className={`workflow-status ${step.status}`}>{step.status}</span></div><h3>{step.agent}</h3><p>{step.output}</p><span className="workflow-duration"><Clock3 size={12} /> {step.ms} ms</span></div></div>)}</div><div className="panel state-card"><div className="detail-heading">PIPELINE SUMMARY</div><div className="health-fact"><span>Final status</span><strong>{run.status}</strong></div><div className="health-fact"><span>Sessions analyzed</span><strong>{run.anomalies?.length || 0}</strong></div><div className="health-fact"><span>Incidents correlated</span><strong>{run.incidents?.length || 0}</strong></div><div className="health-fact"><span>Predictions generated</span><strong>{run.predictions?.length || 0}</strong></div><div className="health-fact"><span>Recommendations</span><strong>{run.recommendations?.length || 0}</strong></div>{errors.length > 0 && <div className="error-details">{errors.join('\n')}</div>}</div></div></div>
}

function ValidationSection({ metrics, overview, detector }) {
  const report = metrics.detector || {}
  const splitNote = detector?.split_note || 'Evaluation split details are not available.'
  const rows = [
    ['Precision', report.precision, 'How often alerts were correct'],
    ['Recall', report.recall, 'Share of true anomalies detected'],
    ['F1 score', report.f1, 'Precision / recall balance'],
    ['PR-AUC', report.pr_auc, 'Precision-recall ranking quality'],
  ].filter(([, value]) => value != null)
  return <div className="section-layout"><div className="section-intro"><div><div className="section-overline">TRANSPARENT EVALUATION</div><h2>Model validation</h2><p>Held-out results and evaluation context from the existing artifact bundle.</p></div><span className="range-pill"><Shield size={13} /> Evaluation only</span></div><div className="validation-grid">{rows.map(([label, value, description]) => <div className="panel validation-metric" key={label}><span>{label}</span><strong>{Number(value).toFixed(3)}</strong><small>{description}</small></div>)}</div><div className="panel validation-context"><div className="section-overline">EVALUATION CONTEXT</div><h3>Results with boundaries</h3><p>Metrics come from the held-out evaluation artifact and describe the detector on that dataset. They are not a guarantee of production performance or a failure probability for an individual event.</p><div className="validation-facts"><MiniFact label="System" value={overview.dataset || 'Selected dataset'} /><MiniFact label="Test sessions" value={nf.format(report.n || overview.test_sessions || 0)} /><MiniFact label="True anomalies" value={nf.format(report.positives || 0)} /></div><div className="split-note"><FileText size={15} /><span>{splitNote}</span></div></div>{metrics.parity && <div className="panel parity-panel"><div className="section-overline">PIPELINE PARITY</div><h3>Live scoring consistency</h3><div className="validation-facts"><MiniFact label="Sessions checked" value={metrics.parity.sessions} /><MiniFact label="Maximum score difference" value={scoreLabel(metrics.parity.max_abs_diff)} /><MiniFact label="Mismatches" value={metrics.parity.mismatched} /></div></div>}</div>
}

function MetricFact({ label, value }) { return <div className="mini-fact"><span>{label}</span><strong>{value}</strong></div> }
const MiniFact = MetricFact

function EmptyState({ icon: Icon, title, text }) {
  return <div className="panel empty-state"><span className="empty-icon"><Icon size={21} /></span><h3>{title}</h3><p>{text}</p></div>
}

export default App
