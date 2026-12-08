"""Agent 3: Prediction. Uses ONLY information available at prediction time; never the detector's full-session score."""
from datetime import datetime, timedelta
import numpy as np
from ..config import BAD_LEVELS
from ..features import HOUR_KEYS, forecast_matrix, hour_stats
from ..models import level, score_linear, sigmoid
from ..schemas import Prediction
from .anomaly import ref

FMT = "%Y-%m-%d %H:%M:%S"

def confidence(bands, lvl):
    b = (bands or {}).get(lvl)
    if not b or not b["n"]: return "unknown - no held-out cases at this risk level"
    return f"in held-out data {b['hits']} of {b['n']} '{lvl}' cases ({b['hits']/b['n']:.0%}) ended in failure"

def usable_level(bands, lvl):
    """A High/Medium band is only a warning if its held-out hit rate is at least twice the overall failure rate."""
    total = sum(b["n"] for b in (bands or {}).values())
    b = (bands or {}).get(lvl)
    if lvl == "Low" or not total or not b or not b["n"]: return lvl
    overall = sum(x["hits"] for x in bands.values()) / total
    return lvl if b["hits"] / b["n"] >= 2 * overall else "Low"

NOT_RATED = "not rated: this model did not beat its simple baseline on held-out data"

def bgl_forecast(store, events, as_of):
    fc = store.json("BGL", "forecaster")
    if not fc or not as_of:
        return [_none("BGL", "system", "no trained forecaster in the bundle")]
    end = datetime.strptime(as_of, FMT)
    hours = [end - timedelta(hours=h) for h in range(fc["history_h"] - 1, -1, -1)]
    if not len(events):
        return [_none("BGL", "system", "no logs in the observation window")]
    known = set(store.json("BGL", "detector")["novelty"]["counts"])
    by_hour = {k: g for k, g in events.groupby("session_id")}
    stats = np.zeros((len(hours), len(HOUR_KEYS)))
    for i, h in enumerate(hours):
        g = by_hour.get(h.strftime(FMT))
        if g is not None:
            st = hour_stats(zip(g.event_id, g.level, g["count"]), known)
            stats[i] = [st[k] for k in HOUR_KEYS]
    if not fc["validated"]:
        p = _none("BGL", "BlueGene/L system", NOT_RATED)
        p.kind, p.model_id = "experimental_model", fc["model_id"]
        return [p]
    F = forecast_matrix(stats)[-1:]
    p = float(score_linear(fc["linear"], F)[0])
    lvl = level(p, fc["threshold"], fc["medium"])
    contrib = sorted(zip(fc["linear"]["features"], np.array(fc["linear"]["coef"]) * F[0], F[0]),
                     key=lambda x: -x[1])[:5]
    factors = []
    for name, c, v in contrib:
        if c <= 0: continue
        shown = np.expm1(v) if name not in ("bad_trend", "volume_trend") else v
        factors.append(f"{name} = {shown:.1f} (pushes score up by {c:.2f})")
    recent = events[(events.session_id <= as_of) & events.level.isin(BAD_LEVELS)]
    top = recent.groupby("message")["count"].sum().sort_values(ascending=False).head(4)
    return [Prediction(
        prediction_id=f"PRED-BGL-{end:%Y%m%d%H}", dataset="BGL", resource="BlueGene/L system",
        kind="validated_forecast" if fc["validated"] else "experimental_model",
        failure_type="at least one hardware/system alert event (type not predicted)",
        horizon=f"next {fc['horizon_h']} hours after {end + timedelta(hours=1):%Y-%m-%d %H:00}",
        as_of=(end + timedelta(hours=1)).strftime(FMT), risk_score=round(p, 4), risk_level=lvl,
        confidence=confidence(fc["bands"], lvl), factors=factors or ["no feature pushes the score up"],
        evidence=[f"{c} x {m}" for m, c in top.items()],
        evidence_refs=[ref("BGL", next(recent[recent.message == m].itertuples())) for m in top.index],
        model_id=fc["model_id"])]

def hdfs_early(store, events):
    early = store.json("HDFS", "early")
    if not early: return [_none("HDFS", "blocks", "no trained early classifier in the bundle")]
    k = early["prefix"]; w = dict(zip(early["linear"]["features"], early["linear"]["coef"]))
    out = []
    for sid, g in events.groupby("session_id", sort=False):
        g = g.sort_values("line_no")
        if len(g) <= k: continue               # too short: nothing left to predict
        pre = g.head(k)
        el = (datetime.strptime(pre.timestamp.iloc[-1], FMT) - datetime.strptime(pre.timestamp.iloc[0], FMT)).total_seconds()
        counts = pre.event_id.value_counts().to_dict()
        x = {"log_elapsed": np.log1p(abs(el)), **{"ev:" + e: np.log1p(c) for e, c in counts.items()}}
        p = float(sigmoid(early["linear"]["intercept"] + sum(w.get(n, 0) * v for n, v in x.items())))
        lvl = usable_level(early["bands"], level(p, early["threshold"], early["medium"]))
        top = sorted(((w.get("ev:" + e, 0) * np.log1p(c), e) for e, c in counts.items()), reverse=True)[:3]
        first = {e: next(pre[pre.event_id == e].itertuples()) for _, e in top}
        out.append(Prediction(
            prediction_id=f"PRED-HDFS-{sid}", dataset="HDFS", resource=sid,
            kind="early_session_classification" if early["validated"] else "experimental_model",
            failure_type="block ends up anomalous (type not predicted)",
            horizon=f"before the block's log sequence finishes (judged after its first {k} events)",
            as_of=pre.timestamp.iloc[-1], risk_score=round(p, 4), risk_level=lvl,
            confidence=confidence(early["bands"], level(p, early["threshold"], early["medium"])),
            factors=[f"{e} x{counts[e]} (weight {c:+.2f})" for c, e in top if c > 0] or ["no early event raises risk"],
            evidence=[first[e].message for c, e in top if c > 0],
            evidence_refs=[ref("HDFS", first[e]) for c, e in top if c > 0], model_id=early["model_id"]))
    if not early["validated"]:
        for p in out: p.risk_level, p.confidence = "Unknown", NOT_RATED
    return sorted(out, key=lambda p: -p.risk_score) or [_none("HDFS", "blocks", f"no block has more than {k} events")]

def heuristic(ds, events):
    """No credible forecasting data: report an explicit rule, with no score and no probability."""
    out = []
    for sid, g in events.groupby("session_id", sort=False):
        g = g.sort_values("line_no")
        bad = int(g.loc[g.level.isin(BAD_LEVELS), "count"].sum())
        retry = g[g.message.str.contains(r"retry|retrying|timed? ?out", case=False, regex=True)]
        n_retry = int(retry["count"].sum())
        if not (bad or n_retry): continue
        lvl = "Medium" if n_retry >= 3 or bad >= 10 else "Low"
        cited = list((retry if len(retry) else g[g.level.isin(BAD_LEVELS)]).head(3).itertuples())
        out.append(Prediction(
            prediction_id=f"PRED-{ds}-{sid}", dataset=ds, resource=sid, kind="heuristic",
            failure_type="possible job/instance degradation", horizon="not defined",
            as_of=g.last_timestamp.max() or None, risk_score=None, risk_level=lvl,
            confidence="unknown - rule based, not validated",
            factors=[f"{bad} warning/error lines", f"{n_retry} retry/timeout lines"],
            evidence=[r.message for r in cited], evidence_refs=[ref(ds, r) for r in cited],
            model_id="rule-retry-severity-v1"))
    out.sort(key=lambda p: p.risk_level != "Medium")
    return out or [_none(ds, "sessions", "no warnings, errors or retries to reason about")]

def _none(ds, resource, why):
    return Prediction(prediction_id=f"PRED-{ds}-none", dataset=ds, resource=resource, kind="insufficient_data",
                      failure_type="none", horizon="not defined", as_of=None, risk_score=None,
                      risk_level="Unknown", confidence=why, factors=[], evidence=[], model_id="none")

def run(ds, store, events, as_of, incidents):
    preds = (bgl_forecast(store, events, as_of) if ds == "BGL" else
             hdfs_early(store, events) if ds == "HDFS" else heuristic(ds, events))
    for p in preds:
        for inc in incidents:
            if p.resource in inc.sessions: p.incident_id = inc.incident_id
    return preds
