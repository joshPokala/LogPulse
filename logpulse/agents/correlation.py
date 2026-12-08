"""Agent 2: Correlation and enrichment. Links alerts ONLY inside one dataset, on evidence the data supports."""
import hashlib, re
from datetime import datetime
from ..config import BGL_MERGE_GAP_H, HDFS_LINK_JACCARD, HDFS_LINK_SECONDS
from ..context import enrich, services
from ..knowledge import FALLBACK, RULES
from ..schemas import Incident, TimelineItem
from .anomaly import ref

def _t(s):
    return datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S")

def _resources(g):
    return {r for cell in g.resource_id for r in cell.split(",") if r}

def link(ds, a, b, info):
    """Returns (strength, reason) if two anomalous sessions are related, else None."""
    ga, gb = info[a.session_id], info[b.session_id]
    if not (a.start and b.start): return None
    gap = abs((_t(b.start) - _t(a.start)).total_seconds())
    shared = ga["res"] & gb["res"]
    jac = len(ga["ev"] & gb["ev"]) / max(len(ga["ev"] | gb["ev"]), 1)
    if ds == "Hadoop":
        if shared: return "strong", f"same application id {sorted(shared)[0]}"
    elif ds == "BGL":
        if gap <= BGL_MERGE_GAP_H * 3600:
            if shared: return "moderate", f"{gap/3600:.0f}h apart and {len(shared)} shared node(s)"
            if ga["sig"] & gb["sig"]: return "moderate", f"{gap/3600:.0f}h apart with the same abnormal event type"
            return "weak", f"only close in time ({gap/3600:.0f}h apart)"
    elif ds == "HDFS":
        if gap <= HDFS_LINK_SECONDS and shared and jac >= HDFS_LINK_JACCARD:
            return "moderate", f"shared DataNode IP, {gap:.0f}s apart, event mix similarity {jac:.0%}"
    return None

def match_rules(ds, evidence):
    hits = []
    for r in RULES:
        if r["ds"] != ds: continue
        ev = [e for e in evidence if re.search(r["match"], e.message, re.I)]
        if ev: hits.append((r, sum(e.count for e in ev), sum(max(e.weight, 0) for e in ev)))
    return [h[0] for h in sorted(hits, key=lambda h: (h[2], h[1]), reverse=True)]

def run(ds, anomalies, events, user_context=None, uploaded=False):
    alerts = sorted([a for a in anomalies if a.alert], key=lambda a: a.start or "")
    info = {}
    for a in alerts:
        g = events[events.session_id == a.session_id]
        info[a.session_id] = dict(g=g, res=_resources(g), ev=set(g.event_id),
                                  sig={e.event_id for e in a.evidence})
    parent = list(range(len(alerts)))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    links = []
    for i in range(len(alerts)):
        for j in range(i + 1, len(alerts)):
            r = link(ds, alerts[i], alerts[j], info)
            if r:
                parent[find(j)] = find(i); links.append((i, j, r))
    groups = {}
    for i in range(len(alerts)): groups.setdefault(find(i), []).append(i)

    incidents = []
    for root, members in groups.items():
        sess = [alerts[i] for i in members]
        mine = [r for i, j, r in links if find(i) == root]
        order = ["weak", "moderate", "strong"]
        strength = min((r[0] for r in mine), key=order.index) if mine else "single-session"
        evidence = sorted((e for a in sess for e in a.evidence), key=lambda e: -e.weight)
        timeline = []
        for a in sess:
            g = info[a.session_id]["g"]
            keep = g[g.event_id.isin(info[a.session_id]["sig"])].sort_values(["timestamp", "line_no"])
            for row in keep.drop_duplicates("event_id").itertuples():
                total = int(g.loc[g.event_id == row.event_id, "count"].sum())
                timeline.append(TimelineItem(timestamp=row.timestamp or None, session_id=a.session_id,
                                             component=row.component, level=row.level, message=row.message,
                                             count=total, ref=ref(ds, row)))
        timeline.sort(key=lambda x: x.timestamp or "")
        rules = match_rules(ds, evidence) or [FALLBACK]
        res = sorted(set().union(*(info[a.session_id]["res"] for a in sess)))
        comps = sorted({c for a in sess for c in info[a.session_id]["g"].component if c})
        starts = [a.start for a in sess if a.start]; ends = [a.end for a in sess if a.end]
        # a Hadoop job writes its version in one container, so look across the whole application
        related = events.session_id.isin([a.session_id for a in sess])
        if ds == "Hadoop":
            related |= events.resource_id.isin(res)
        context = enrich(ds, events[related], user_context, uploaded)
        missing = [f"No {c.field} information" for c in context if c.value == "unknown"]
        key = f"{ds}|{'|'.join(sorted(a.session_id for a in sess))}"
        incidents.append(Incident(
            incident_id=f"INC-{ds[:3].upper()}-{hashlib.sha1(key.encode()).hexdigest()[:6]}",
            dataset=ds, sessions=[a.session_id for a in sess], components=comps, resources=res[:30],
            start=min(starts, default=None), end=max(ends, default=None), timeline=timeline[:60],
            correlation_strength=strength,
            correlation_basis=sorted({r[1] for r in mine})[:8] or ["no other flagged session met the linking rules"],
            pattern=rules[0]["name"], pattern_ids=[r["id"] for r in rules[:3]],
            hypotheses=[r["hypothesis"] for r in rules[:3]], evidence=evidence[:8],
            context=context, services=services(ds, comps),
            missing_context=missing + ["No deployment history", "No CPU, memory or latency metrics",
                                       "Correlation is co-occurrence, it does not prove cause"],
            max_score=max(a.model_score for a in sess)))
    return sorted(incidents, key=lambda i: (-i.max_score, -len(i.sessions)))
