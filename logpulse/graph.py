"""LangGraph orchestration: shared typed state, conditional routing, execution trace."""
import operator, time
from typing import Annotated, Optional, TypedDict
from langgraph.graph import END, START, StateGraph
from .agents import anomaly, correlation, prediction, recommendation
from .schemas import Anomaly, Incident, Prediction

class State(TypedDict, total=False):
    artifacts: str
    dataset: str
    scope: str
    as_of: Optional[str]
    events: Optional[list[dict]]      # pasted/uploaded rows; None = read the prepared scenario
    user_context: Optional[dict]      # environment / version typed by the user
    n_events: int
    anomalies: list[dict]
    incidents: list[dict]
    predictions: list[dict]
    recommendations: list[dict]
    status: str
    trace: Annotated[list[dict], operator.add]
    errors: Annotated[list[str], operator.add]

def _events(state):
    """Replay guard: agents never see anything after the as-of hour."""
    import pandas as pd
    from .schemas import EVENT_COLUMNS
    from .store import Store
    store = Store(state["artifacts"])
    if state.get("events") is not None:
        ev = pd.DataFrame(state["events"], columns=EVENT_COLUMNS)
    else:
        ev = store.events(state["dataset"], state["scope"])
    if state.get("as_of"):
        ev = ev[ev.session_id <= state["as_of"]]
    return store, ev

def node(name, fn):
    def wrapped(state):
        t = time.perf_counter()
        try:
            update, summary = fn(state)
            status, errors = "ok", []
        except Exception as exc:                # one failing agent must not kill the demo
            update, summary, status = {}, f"{type(exc).__name__}: {exc}", "failed"
            errors = [f"{name}: {summary}"]
        update["trace"] = [dict(agent=name, status=status, ms=round((time.perf_counter() - t) * 1000, 1), output=summary)]
        update["errors"] = errors
        return update
    return wrapped

def ingest(state):
    store, ev = _events(state)
    missing = [c for c in ("timestamp", "component", "level", "resource_id") if len(ev) and not ev[c].ne("").any()]
    return {"n_events": len(ev)}, f"{len(ev)} event rows, {ev.session_id.nunique()} sessions; missing fields: {missing or 'none'}"

def anomaly_node(state):
    store, ev = _events(state)
    res = anomaly.run(state["dataset"], store, ev)
    return {"anomalies": [a.model_dump() for a in res]}, f"{sum(a.alert for a in res)} alert(s) in {len(res)} sessions"

def correlation_node(state):
    store, ev = _events(state)
    inc = correlation.run(state["dataset"], [Anomaly(**a) for a in state["anomalies"]], ev,
                          state.get("user_context"), uploaded=state.get("events") is not None)
    return {"incidents": [i.model_dump() for i in inc]}, f"{len(inc)} incident(s): " + ", ".join(i.incident_id for i in inc[:5])

def prediction_node(state):
    store, ev = _events(state)
    preds = prediction.run(state["dataset"], store, ev, state.get("as_of"),
                           [Incident(**i) for i in state.get("incidents", [])])
    high = sum(p.risk_level == "High" for p in preds)
    return {"predictions": [p.model_dump() for p in preds]}, f"{len(preds)} prediction(s), {high} High, type: {preds[0].kind}"

def recommendation_node(state):
    recs = recommendation.run(state["dataset"], [Incident(**i) for i in state.get("incidents", [])],
                              [Prediction(**p) for p in state.get("predictions", [])])
    return {"recommendations": [r.model_dump() for r in recs]}, f"{len(recs)} action(s)"

def report_node(state):
    inc = len(state.get("incidents", []))
    risky = sum(p["risk_level"] in ("High", "Medium") for p in state.get("predictions", []))
    status = ("degraded: an agent failed" if state.get("errors") else "no data" if not state.get("n_events")
              else f"attention: {inc} incident(s), {risky} elevated prediction(s)" if inc or risky
              else "healthy: nothing above thresholds")
    return {"status": status}, status

def route_after_ingest(state):
    return "anomaly" if state.get("n_events") else "report"

def route_after_anomaly(state):
    return "correlation" if any(a["alert"] for a in state.get("anomalies", [])) else "prediction"

def route_after_prediction(state):
    risky = any(p["risk_level"] in ("High", "Medium") for p in state.get("predictions", []))
    return "recommendation" if state.get("incidents") or risky else "report"

def build_graph():
    g = StateGraph(State)
    for name, fn in [("ingest", ingest), ("anomaly", anomaly_node), ("correlation", correlation_node),
                     ("prediction", prediction_node), ("recommendation", recommendation_node), ("report", report_node)]:
        g.add_node(name, node(name, fn))
    g.add_edge(START, "ingest")
    g.add_conditional_edges("ingest", route_after_ingest, ["anomaly", "report"])
    g.add_conditional_edges("anomaly", route_after_anomaly, ["correlation", "prediction"])
    g.add_edge("correlation", "prediction")
    g.add_conditional_edges("prediction", route_after_prediction, ["recommendation", "report"])
    g.add_edge("recommendation", "report")
    g.add_edge("report", END)
    return g.compile()

def run_pipeline(artifacts, dataset, scope, as_of=None, events=None, user_context=None):
    base = dict(events=events, user_context=user_context,artifacts=artifacts, dataset=dataset, scope=scope, as_of=as_of, anomalies=[], incidents=[],
                predictions=[], recommendations=[], trace=[], errors=[])
    return build_graph().invoke(base)
