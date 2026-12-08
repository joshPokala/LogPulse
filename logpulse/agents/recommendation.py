"""Agent 4: Recommendation. Rules + knowledge base; recommends only, never executes anything."""
from ..knowledge import BY_ID, FALLBACK
from ..schemas import Recommendation
from .correlation import match_rules

def _build(target_id, rule, facts, refs, strength, urgent):
    out = []
    for n, a in enumerate(rule["actions"], 1):
        pr = a["priority"]
        if not urgent and pr == "P1": pr = "P2"
        out.append(Recommendation(
            recommendation_id=f"{target_id}-{rule['id']}-{n}", incident_id=target_id, action=a["action"], priority=pr,
            reason=f"Evidence matches the pattern '{rule['name']}'.", confirmed_facts=facts,
            suspected_cause=rule["hypothesis"], evidence_refs=refs, expected_benefit=a["benefit"],
            evidence_strength=strength, operational_risk=a["risk"], verification=a["verify"],
            needs_human_approval=a["approval"], source=rule["id"]))
    return out

def run(ds, incidents, predictions, max_incidents=8):
    recs = []
    for inc in incidents[:max_incidents]:
        rules = [BY_ID[i] for i in inc.pattern_ids[:2]]
        facts = [f"{len(inc.sessions)} flagged session(s) from {inc.start} to {inc.end}"]
        facts += [f"{e.count} x \"{e.message[:90]}\"" for e in inc.evidence[:3]]
        for r in rules:
            n = sum(1 for e in inc.evidence if r in match_rules(ds, [e]))
            strength = "weak" if r["id"] == "UNKNOWN" else "strong" if n >= 2 else "moderate"
            recs += _build(inc.incident_id, r, facts, [e.ref for e in inc.evidence[:5]], strength,
                           urgent=r["id"] != "UNKNOWN")
    # predicted risk with no detected incident behind it: preventive checks
    for p in [p for p in predictions if p.risk_level in ("High", "Medium") and not p.incident_id][:3]:
        from ..schemas import Evidence
        ev = [Evidence(ref=p.prediction_id, event_id="", message=m, count=1, weight=1) for m in p.evidence]
        rule = (match_rules(ds, ev) or [FALLBACK])[0]
        recs += _build(p.prediction_id, rule, [f"{p.kind}: risk {p.risk_level} for {p.resource}", *p.evidence[:3]],
                       [p.prediction_id], "weak", urgent=False)
    return sorted(recs, key=lambda r: r.priority)
