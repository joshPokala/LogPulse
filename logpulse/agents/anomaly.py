"""Agent 1: Log Analysis and Anomaly Detection (tools: trained detector, novelty table)."""
import numpy as np
from ..config import BAD_LEVELS
from ..features import novelty_score, session_vector
from ..models import sigmoid
from ..schemas import Anomaly, Evidence

def ref(ds, row):
    return f"{ds}:{row.session_id}:L{row.line_no}"

def analyse_session(ds, model, sid, g):
    counts = g.groupby("event_id")["count"].sum().to_dict()
    total = int(g["count"].sum())
    has_level = model.get("uses_severity") and g.level.ne("").any()
    bad = float(g.loc[g.level.isin(BAD_LEVELS), "count"].sum() / total) if g.level.ne("").any() else None
    nov = novelty_score(model, counts)
    never = int(sum(c for e, c in counts.items() if e not in model["novelty"]["counts"]))
    if model["kind"] == "logistic_regression":
        w = dict(zip(model["linear"]["features"], model["linear"]["coef"]))
        x = session_vector(model, counts, total, bad if has_level else 0.0)
        score = float(sigmoid(model["linear"]["intercept"] + sum(w.get(k, 0) * v for k, v in x.items())))
        contrib = {e: w.get("ev:" + e, 0) * np.log1p(c) for e, c in counts.items()}
    else:
        score = nov
        contrib = {e: novelty_score(model, [e]) for e in counts}
    ranked = sorted(counts, key=lambda e: (e not in model["novelty"]["counts"], contrib[e]), reverse=True)
    evidence = []
    for e in ranked[:6]:
        if contrib[e] <= 0 and e in model["novelty"]["counts"]: continue
        row = g[g.event_id == e].sort_values(["timestamp", "line_no"]).iloc[0]
        evidence.append(Evidence(ref=ref(ds, row), event_id=e, message=row.message, count=int(counts[e]),
                                 weight=round(float(contrib[e]), 3), never_seen=e not in model["novelty"]["counts"]))
    high, med = model["threshold"], model["medium"]
    vol = model["normal_volume"]
    size = "above the normal 95th percentile" if total > vol["p95"] else "within the normal range"
    note = f"{total} log lines, {size} (normal median {vol['median']:.0f}, p95 {vol['p95']:.0f})"
    ts = g.timestamp[g.timestamp != ""]
    return Anomaly(dataset=ds, session_id=sid, start=ts.min() if len(ts) else None,
                   end=g.last_timestamp.max() or None, total_logs=total, unique_events=len(counts),
                   bad_level_ratio=bad, never_seen_events=never, novelty_score=round(nov, 3),
                   model_score=round(score, 4),
                   risk_percentile=round(float(np.searchsorted(model["train_quantiles"], score, "right") / 101), 3),
                   threshold=round(high, 4), alert=score >= high,
                   risk_level="High" if score >= high else "Medium" if score >= med else "Low",
                   model_id=model["model_id"], volume_note=note, evidence=evidence)

def run(ds, store, events):
    model = store.json(ds, "detector")
    out = [analyse_session(ds, model, sid, g) for sid, g in events.groupby("session_id", sort=False)]
    return sorted(out, key=lambda a: -a.model_score)
