// A log line reference is "<dataset>:<session>:L<line number>", the same string the agents cite.
export const refOf = (event) => `${event.dataset}:${event.session_id}:L${event.line_no}`
export const isLineRef = (ref) => /:L\d+$/.test(ref || '')
export const lineLabel = (ref) => ref.slice(ref.lastIndexOf(':') + 1)

// Which anomalies, incidents, predictions and actions cite each line.
export function citationsByRef(run) {
  const map = new Map()
  const add = (ref, link) => {
    if (!isLineRef(ref)) return
    const links = map.get(ref) || []
    if (!links.some((item) => item.key === link.key)) links.push(link)
    map.set(ref, links)
  }
  for (const a of run?.anomalies || []) {
    if (!a.alert) continue
    for (const e of a.evidence) add(e.ref, { key: 'anomaly', kind: 'anomaly', label: 'Anomaly evidence', detail: `Session score ${Number(a.model_score).toFixed(3)}` })
  }
  for (const inc of run?.incidents || []) {
    for (const item of [...inc.evidence, ...inc.timeline]) add(item.ref, { key: inc.incident_id, kind: 'incident', label: inc.incident_id, detail: inc.pattern, section: 'incidents' })
  }
  for (const p of run?.predictions || []) {
    for (const ref of p.evidence_refs || []) add(ref, { key: p.prediction_id, kind: 'prediction', label: `${p.risk_level} prediction`, detail: p.failure_type, section: 'predictions', minor: p.risk_level === 'Low' })
  }
  for (const r of run?.recommendations || []) {
    for (const ref of r.evidence_refs) add(ref, { key: r.recommendation_id, kind: 'action', label: `${r.priority} action`, detail: r.action, section: 'actions' })
  }
  return map
}
