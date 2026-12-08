"""LogPulse dashboard:  streamlit run app.py"""
import os
import pandas as pd
import streamlit as st
from logpulse.agents.advisor import ask
from logpulse.graph import build_graph, run_pipeline
from logpulse.store import Store
from logpulse.upload import MAX_LINES, parse

st.set_page_config(page_title="LogPulse", layout="wide")
default = os.getenv("LOGPULSE_ARTIFACTS") or ("artifacts" if os.path.exists("artifacts/manifest.json") else "artifacts_synthetic")
root = st.sidebar.text_input("Artifact folder", default)
store = Store(root)
st.title("LogPulse")
st.caption("Historical log replay: anomaly detection, correlation, prediction, recommendation, advisor")
if not store.datasets():
    st.error(f"No artifact bundle in '{root}'. See README: run logpulse.build, or python tests/make_synthetic.py")
    st.stop()
if store.manifest().get("synthetic"):
    st.error("SYNTHETIC TEST DATA. These logs and metrics are generated to test the software. Do not present them as results.")

ds = st.sidebar.selectbox("System", store.datasets())
source = st.sidebar.radio("Input", ["Prepared example", "My own logs"])
upload = source == "My own logs"
if upload:
    files = st.sidebar.file_uploader(f"Upload {ds} log files", type=["log", "txt"], accept_multiple_files=True)
    pasted = st.sidebar.text_area("or paste log lines", height=180)
    st.sidebar.caption(f"Lines must be in raw {ds} format. Up to {MAX_LINES:,} lines.")
    user_context = {"environment": st.sidebar.text_input("Environment (optional)", placeholder="e.g. staging"),
                    "version": st.sidebar.text_input("Version (optional)", placeholder="e.g. 3.3.6")}
    if st.sidebar.button("Analyse", type="primary"):
        sources = [(f.name, f.getvalue().decode("utf-8", "ignore")) for f in files]
        if pasted.strip(): sources.append(("pasted_log", pasted))
        events, report = parse(ds, sources, store)
        as_of = max(e["session_id"] for e in events) if ds == "BGL" and events else None
        st.session_state.update(key=(root, ds, "upload"), report=report, chat=[],
                                run=run_pipeline(root, ds, "upload", as_of, events, user_context))
    if st.session_state.get("key") != (root, ds, "upload"):
        st.info("Upload or paste log lines in the sidebar, then press Analyse.")
        st.stop()
    sc, as_of = {"id": "upload"}, st.session_state.run.get("as_of")
else:
    scen = store.json(ds, "scenarios", [])
    fc = store.json(ds, "forecaster")
    if ds == "BGL" and fc and not fc["validated"]:      # forecast examples are meaningless if the forecaster failed
        scen = [s for s in scen if s["id"] in ("known_failure", "normal_spike")]
    if not scen:
        st.warning("This dataset has no demo scenarios in the bundle."); st.stop()
    sc = st.sidebar.selectbox("Scenario", scen, format_func=lambda s: s["title"])
    st.sidebar.caption("How this example was picked: " + sc["how_selected"])
    as_of = sc.get("as_of")
    if as_of:
        st.sidebar.caption(f"Picked hour: {as_of}. Other flagged hours in the 24h window also appear.")
    key = (root, ds, sc["id"])
    if st.sidebar.button("Run agents", type="primary") or st.session_state.get("key") != key:
        st.session_state.update(key=key, run=run_pipeline(root, ds, sc["id"], as_of), chat=[])
run = st.session_state.run
if upload:
    r = st.session_state.report
    st.info(f"Your logs: {r['lines']} lines read, {r['sessions']} session(s), {r['skipped']} line(s) not in {ds} format, "
            f"{r['unknown_types']} unrecognised message type(s). The models expect complete sessions; a cut-off one can be misjudged.")
elif as_of:
    st.info(f"Replay: agents see logs only up to the end of the hour starting {as_of}.")
(st.success if run["status"].startswith("healthy") else st.warning)(run["status"])

tabs = st.tabs(["Overview", "Incidents", "Predictions", "Actions", "Advisor", "Agent workflow", "Validation"])

with tabs[0]:
    o = store.json(ds, "overview")
    c = st.columns(4)
    c[0].metric("Log lines analysed (full dataset)", f"{o['lines']:,}")
    c[1].metric(f"Sessions ({o['unit']})", f"{o['sessions']:,}")
    c[2].metric("Flagged sessions", f"{o['alerts']:,}")
    c[3].metric("Alerts in this replay", sum(a["alert"] for a in run["anomalies"]))
    st.subheader("Risk distribution, full dataset")
    st.bar_chart(pd.DataFrame({"sessions": [o["high"], o["medium"], o["low"]]}, index=["High", "Medium", "Low"]), sort=False)
    st.subheader("All systems (independent datasets, not correlated with each other)")
    st.dataframe(pd.DataFrame([store.json(d, "overview") for d in store.datasets()]), hide_index=True)
    st.subheader("Sessions in this replay")
    if run["anomalies"]:
        cols = ["session_id", "risk_level", "alert", "model_score", "total_logs", "never_seen_events", "volume_note"]
        st.dataframe(pd.DataFrame(run["anomalies"])[cols], hide_index=True)

with tabs[1]:
    if not run["incidents"]:
        st.success("No incident: no session in this replay crossed the alert threshold.")
    else:
        inc = st.selectbox("Incident", run["incidents"],
                           format_func=lambda i: f"{i['incident_id']} | {i['pattern']} | {len(i['sessions'])} session(s)")
        c = st.columns(3)
        c[0].metric("Correlation", inc["correlation_strength"])
        c[1].metric("Sessions", len(inc["sessions"]))
        c[2].metric("Top score", inc["max_score"])
        st.subheader("Context")
        st.dataframe(pd.DataFrame(inc["context"]), hide_index=True)
        if inc["services"]:
            st.dataframe(pd.DataFrame(inc["services"]), hide_index=True)
            st.caption("Service roles and dependencies come from product documentation, not from these logs.")
        st.write("**Why linked:** " + "; ".join(inc["correlation_basis"]))
        st.write(f"**Window:** {inc['start']} to {inc['end']}")
        st.write("**Components:** " + (", ".join(inc["components"]) or "unknown"))
        st.write("**Resources:** " + (", ".join(inc["resources"][:12]) or "unknown"))
        st.write("**Hypotheses (unconfirmed):**")
        for h in inc["hypotheses"]: st.write("- " + h)
        st.subheader("Event timeline (first occurrence of each abnormal event)")
        if inc["timeline"]: st.dataframe(pd.DataFrame(inc["timeline"]), hide_index=True)
        st.subheader("Evidence (ranked by contribution to the score)")
        if inc["evidence"]: st.dataframe(pd.DataFrame(inc["evidence"]), hide_index=True)
        with st.expander("Missing information"):
            for m in inc["missing_context"]: st.write("- " + m)

with tabs[2]:
    if ds == "HDFS":
        st.caption("Prediction reads only each block's first few events. Detection (other tabs) reads the finished block.")
    for p in run["predictions"][:6]:
        with st.container(border=True):
            st.subheader(f"{p['risk_level']} risk: {p['resource']}")
            st.write(f"**Method:** {p['kind'].replace('_', ' ')} ({p['model_id']})")
            st.write(f"**What:** {p['failure_type']}  \n**Horizon:** {p['horizon']}")
            st.write(f"**Confidence:** {p['confidence']}")
            if p["risk_score"] is not None: st.write(f"**Model score (not a probability):** {p['risk_score']}")
            for f in p["factors"]: st.write("- " + f)
            if p["evidence"]: st.code("\n".join(p["evidence"]), language=None)
    if not upload and st.toggle("Reveal what actually happened (evaluation labels, never seen by agents)"):
        truth = store.json(ds, "truth_eval_only", {}).get(sc["id"], {})
        rows = [{"session": k, "really failed": v, "after prediction time": bool(as_of and k > as_of)} for k, v in truth.items()]
        st.dataframe(pd.DataFrame(rows), hide_index=True)

with tabs[3]:
    st.caption("Recommendations only. LogPulse never executes commands.")
    if not run["recommendations"]: st.success("No action needed.")
    for r in run["recommendations"][:15]:
        with st.expander(f"{r['priority']} | {r['action']}", expanded=r["priority"] == "P1"):
            st.write(f"**For:** {r['incident_id']}  \n**Reason:** {r['reason']}  \n**Suspected cause:** {r['suspected_cause']}")
            st.write("**Confirmed facts:**")
            for f in r["confirmed_facts"]: st.write("- " + f)
            st.write(f"**Benefit:** {r['expected_benefit']}  \n**Risk:** {r['operational_risk']}  \n**Verify:** {r['verification']}")
            st.write(f"Evidence strength: {r['evidence_strength']} | Human approval: {'required' if r['needs_human_approval'] else 'not required'} | Recovery time: {r['expected_recovery_time']}")
            st.caption("Evidence: " + ", ".join(r["evidence_refs"]) + f" | rule {r['source']}")

with tabs[4]:
    quick = ["What is happening?", "Which system is at highest risk?", "Why was it flagged?", "What failure is predicted?",
             "What should I do next?", "How confident are you?", "Why is this not just a normal spike?"]
    cols = st.columns(4)
    q = None
    for n, text in enumerate(quick):
        if cols[n % 4].button(text): q = text
    q = st.chat_input("Ask about this replay") or q
    if q:
        a = ask(run, q)
        st.session_state.chat.append((q, a["answer"], a["intent"], a["mode"]))
    for question, answer, intent, mode in reversed(st.session_state.chat):
        st.chat_message("user").write(question)
        with st.chat_message("assistant"):
            st.text(answer)
            st.caption(f"tool: {intent} | {mode}")

with tabs[5]:
    st.subheader("Executed path")
    st.write(" → ".join(t["agent"] for t in run["trace"]))
    st.dataframe(pd.DataFrame(run["trace"]), hide_index=True)
    ran = {t["agent"] for t in run["trace"]}
    dot = ["digraph{rankdir=LR; node[shape=box, style=filled];"]
    g = build_graph().get_graph()
    for n in g.nodes:
        dot.append(f'"{n}" [fillcolor="{"#c8e6c9" if n in ran else "#eeeeee"}"];')
    for e in g.edges:
        dot.append(f'"{e.source}" -> "{e.target}" [style={"dashed" if e.conditional else "solid"}];')
    st.graphviz_chart("".join(dot) + "}")
    st.caption("Green = ran in this replay. Dashed = conditional route.")
    with st.expander("Shared state (what agents passed to each other)"):
        st.json({k: (v[:2] if isinstance(v, list) and k != "trace" else v) for k, v in run.items()})

with tabs[6]:
    m = store.json(ds, "metrics", {})
    st.write("Split: " + store.json(ds, "detector")["split_note"])
    def table(keys, src):
        rows = [{"model": k, **src[k]} for k in keys if isinstance(src.get(k), dict)]
        if rows: st.dataframe(pd.DataFrame(rows), hide_index=True)
    if "parity" in m: st.caption(f"Live agent vs training score check: {m['parity']}")
    st.subheader("Anomaly detection (held-out test)")
    table(["detector", "novelty_baseline", "severity_rule"], m)
    for name, title in [("forecast", "Forecasting (held-out test)"), ("early", "Early classification (held-out test)")]:
        if name in m:
            st.subheader(title)
            st.write(m[name].get("verdict") or m[name].get("note"))
            table(["model", "baseline_recent_fatal_count", "gradient_boosting_comparison", "onset_only_model",
                   "onset_only_baseline", "baseline_unseen_event_in_prefix"], m[name])
            st.json({k: m[name][k] for k in ("split", "bands", "prefix_events", "coverage_of_test_anomalies") if k in m[name]})
