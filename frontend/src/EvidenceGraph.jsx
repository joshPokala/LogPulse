import { AlertTriangle, FileText, GitBranch, Layers3, Search } from 'lucide-react'

function sessionFromRef(ref) {
  const parts = String(ref || '').split(':')
  return parts.length >= 3 ? parts.slice(1, -1).join(':') : ''
}

function EvidenceGraph({ incident, anomalies, onLocate }) {
  const sessions = (incident.sessions || []).slice(0, 6)
  const evidence = incident.evidence || []
  const width = 1200
  const sessionY = 142
  const evidenceY = 244
  const sessionX = (index) => (width / (sessions.length + 1)) * (index + 1)
  const evidenceForSession = (session) => evidence
    .filter((item) => sessionFromRef(item.ref) === session)
    .slice(0, 3)
  const height = evidenceY + Math.max(1, ...sessions.map((session) => evidenceForSession(session).length)) * 80 + 20
  const rootX = width / 2
  const sessionNodes = sessions.map((session, index) => {
    const anomaly = anomalies.find((item) => item.session_id === session)
    return { session, anomaly, x: sessionX(index), evidence: evidenceForSession(session) }
  })

  return (
    <div className="evidence-graph-wrap">
      <div className="evidence-graph-legend">
        <span><i className="graph-key pattern" />Rule-matched pattern</span>
        <span><i className="graph-key session" />Flagged session</span>
        <span><i className="graph-key evidence" />Observed log evidence</span>
      </div>
      <div className="evidence-graph-scroll">
        <svg className="evidence-graph" viewBox={`0 0 ${width} ${height}`} role="img"
          aria-label={`Evidence graph for ${incident.incident_id}`}>
          <defs>
            <marker id="evidence-arrow" viewBox="0 0 8 8" refX="6" refY="4" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
              <path d="M 0 0 L 8 4 L 0 8 z" fill="#627a91" />
            </marker>
          </defs>
          {sessionNodes.map((node) => (
            <line key={`pattern-${node.session}`} x1={rootX} y1="83" x2={node.x} y2={sessionY - 30}
              className="graph-edge pattern-edge" markerEnd="url(#evidence-arrow)" />
          ))}
          {sessionNodes.flatMap((node) => node.evidence.map((item, index) => (
            <line key={`evidence-${item.ref}`} x1={node.x} y1={sessionY + 31} x2={node.x} y2={evidenceY + index * 80 - 27}
              className="graph-edge evidence-edge" markerEnd="url(#evidence-arrow)" />
          )))}

          <g className="graph-pattern-node">
            <rect x={rootX - 160} y="18" width="320" height="66" rx="9" />
            <foreignObject x={rootX - 146} y="27" width="292" height="49">
              <div className="graph-html-node pattern-node-html">
                <span className="graph-node-icon"><GitBranch size={15} /></span>
                <span><small>{incident.pattern_ids?.includes('UNKNOWN') ? 'NO KNOWN RULE · CAUSE UNKNOWN' : 'RULE-MATCHED · HYPOTHESIS ONLY'}</small><strong>{incident.pattern}</strong></span>
              </div>
            </foreignObject>
          </g>

          {sessionNodes.map((node) => (
            <g key={node.session} className="graph-session-node">
              <rect x={node.x - 83} y={sessionY - 31} width="166" height="64" rx="8" />
              <foreignObject x={node.x - 75} y={sessionY - 23} width="150" height="50">
                <div className="graph-html-node session-node-html">
                  <span className={`graph-node-icon ${node.anomaly?.risk_level?.toLowerCase() || 'low'}`}><Layers3 size={14} /></span>
                  <span><small>{node.anomaly?.risk_level || 'FLAGGED'} · SCORE {Number(node.anomaly?.model_score || 0).toFixed(3)}</small><strong>{node.session}</strong></span>
                </div>
              </foreignObject>
            </g>
          ))}

          {sessionNodes.flatMap((node) => node.evidence.map((item, index) => {
            const x = node.x
            const y = evidenceY + index * 80
            return (
              <g key={item.ref} className="graph-evidence-node" role="button" tabIndex="0"
                aria-label={`Open evidence ${item.ref}`} onClick={() => onLocate(item.ref)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault()
                    onLocate(item.ref)
                  }
                }}>
                <rect x={x - 83} y={y - 27} width="166" height="58" rx="7" />
                <foreignObject x={x - 76} y={y - 21} width="152" height="47">
                  <div className="graph-html-node evidence-node-html">
                    <span className="graph-node-icon"><FileText size={13} /></span>
                    <span><small>{item.never_seen ? 'NOVEL EVENT' : `WEIGHT ${Number(item.weight || 0).toFixed(3)}`}</small><strong>{item.event_id || item.message}</strong></span>
                  </div>
                </foreignObject>
              </g>
            )
          }))}
        </svg>
      </div>
      {(incident.sessions || []).length > sessions.length && (
        <p className="graph-truncated">Showing {sessions.length} of {incident.sessions.length} sessions in this graph. All sessions remain listed below.</p>
      )}
      <div className="graph-disclaimer"><AlertTriangle size={13} /> Edges show evidence grouping and rule matches, not proven causation.</div>
      <div className="graph-evidence-links">
        {evidence.slice(0, 8).map((item) => (
          <button key={item.ref} onClick={() => onLocate(item.ref)}>
            <Search size={12} /><span>{item.ref}</span><strong>Open source</strong>
          </button>
        ))}
        {!evidence.length && <span className="graph-empty">No detector evidence was emitted for this incident.</span>}
      </div>
    </div>
  )
}

export default EvidenceGraph
