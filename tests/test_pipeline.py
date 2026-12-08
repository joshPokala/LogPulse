import os, sys, glob
import numpy as np
import pytest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
from make_synthetic import generate
from logpulse import build
from logpulse.agents.advisor import ask, grounded
from logpulse.features import forecast_matrix
from logpulse.graph import run_pipeline
from logpulse.parsing import parse_bgl, parse_hdfs, parse_openstack, hdfs_matcher
from logpulse.store import Store

@pytest.fixture(scope="session")
def art(tmp_path_factory):
    data, out = str(tmp_path_factory.mktemp("data")), str(tmp_path_factory.mktemp("art"))
    generate(data)
    sys.argv = ["build", "--data", data, "--out", out]
    build.main()
    return out

def test_bundle_complete(art):
    assert Store(art).datasets() == ["BGL", "HDFS", "Hadoop", "OpenStack"]
    assert Store(art).manifest()["synthetic"]

def test_every_scenario_runs_cleanly(art):
    s = Store(art)
    for ds in s.datasets():
        for sc in s.json(ds, "scenarios"):
            r = run_pipeline(art, ds, sc["id"], sc.get("as_of"))
            assert not r["errors"], (ds, sc["id"], r["errors"])
            assert r["trace"][-1]["agent"] == "report"
            ids = {i["incident_id"] for i in r["incidents"]} | {p["prediction_id"] for p in r["predictions"]}
            assert all(x["incident_id"] in ids and x["evidence_refs"] for x in r["recommendations"])
            for i in r["incidents"]:
                assert i["dataset"] == ds

def test_known_failure_end_to_end(art):
    r = run_pipeline(art, "HDFS", "known_failure")
    assert [t["agent"] for t in r["trace"]] == ["ingest", "anomaly", "correlation", "prediction", "recommendation", "report"]
    assert r["incidents"] and r["recommendations"]
    for q in ["What is happening?", "Which system is at highest risk?", "Why was it flagged?", "related events",
              "What failure is predicted?", "evidence?", "What should I do next?", "How confident?", "normal spike?", "tell me a joke"]:
        a = ask(r, q)
        assert a["answer"] and a["mode"].startswith("deterministic")

def test_replay_never_sees_the_future(art):
    sc = next(s for s in Store(art).json("BGL", "scenarios"))
    r = run_pipeline(art, "BGL", sc["id"], sc["as_of"])
    assert all(a["session_id"] <= sc["as_of"] for a in r["anomalies"])

def test_quiet_input_skips_correlation(art):
    r = run_pipeline(art, "HDFS", "normal_spike")
    assert "correlation" not in [t["agent"] for t in r["trace"]] and not r["incidents"]

def test_missing_scope_is_handled(art):
    r = run_pipeline(art, "HDFS", "does_not_exist")
    assert r["status"] == "no data" and not r["errors"]

def test_unknown_incident_uses_safe_fallback():
    from logpulse.knowledge import FALLBACK
    from logpulse.agents.correlation import match_rules
    from logpulse.schemas import Evidence
    assert not match_rules("BGL", [Evidence(ref="x", event_id="x", message="zzz quux", count=1, weight=1)])
    assert FALLBACK["actions"][0]["approval"] is False

def test_forecast_features_ignore_future():
    H = np.random.default_rng(0).integers(0, 9, (60, 5)).astype(float)
    H2 = H.copy(); H2[40:] = 999
    assert np.allclose(forecast_matrix(H)[:40], forecast_matrix(H2)[:40])

def test_llm_guard_rejects_invented_numbers():
    assert grounded("score 0.9", ["score 0.9"]) and not grounded("97% sure", ["score 0.9"])

def test_hdfs_without_template_file(tmp_path):
    data, out = str(tmp_path / "d"), str(tmp_path / "a")
    os.makedirs(data); generate(data)
    os.remove(f"{data}/HDFS/preprocessed/HDFS.log_templates.csv")
    sys.argv = ["build", "--data", data, "--out", out, "--only", "HDFS"]
    build.main()
    m = Store(out).json("HDFS", "metrics")
    assert m["demo_template_match"]["unmatched"] == 0 and m["parity"]["mismatched"] == 0

def test_live_scores_match_training(art):
    for ds in Store(art).datasets():
        assert Store(art).json(ds, "metrics")["parity"]["mismatched"] == 0

def test_weak_risk_bands_are_not_warnings():
    from logpulse.agents.prediction import usable_level
    bands = {"High": {"n": 727, "hits": 391}, "Medium": {"n": 154016, "hits": 1637}, "Low": {"n": 16279, "hits": 198}}
    assert usable_level(bands, "High") == "High" and usable_level(bands, "Medium") == "Low"

def test_pasted_logs_run_through_the_agents(art):
    from logpulse.upload import parse
    s = Store(art)
    ev = s.events("HDFS", "known_failure")
    sid = ev.session_id.iloc[0]
    text = "\n".join(f"{r.timestamp[2:4]}{r.timestamp[5:7]}{r.timestamp[8:10]} {r.timestamp[11:].replace(':', '')} 1 {r.level} {r.component}: {r.message}"
                     for r in ev[ev.session_id == sid].itertuples())
    events, rep = parse("HDFS", [("x", text + "\nnot a log line")], s)
    assert rep["skipped"] == 1 and rep["unknown_types"] == 0 and rep["sessions"] == 1
    live = run_pipeline(art, "HDFS", "upload", events=events)
    ready = run_pipeline(art, "HDFS", "known_failure")
    score = lambda r: next(a["model_score"] for a in r["anomalies"] if a["session_id"] == sid)
    assert not live["errors"] and score(live) == score(ready)

def test_garbage_input_is_handled(art):
    from logpulse.upload import parse
    for ds in ["BGL", "HDFS", "Hadoop", "OpenStack"]:
        events, _ = parse(ds, [("x", "hello\nworld")], Store(art))
        r = run_pipeline(art, ds, "upload", events=events)
        assert r["status"] == "no data" and not r["errors"]

def test_context_values_carry_their_source():
    import pandas as pd
    from logpulse.context import enrich, services
    ev = pd.DataFrame([dict(session_id="c1", line_no=7,
                            message="Extract jar:file:/D:/hadoop-2.6.0-localbox/share/hadoop/yarn/hadoop-yarn-common-2.6.0.jar")])
    env, ver = enrich("Hadoop", ev)
    assert env.source == "Loghub Hadoop README" and ver.value == "2.6.0" and ver.source == "logs: Hadoop:c1:7"
    env, ver = enrich("Hadoop", ev, uploaded=True)
    assert env.value == "unknown"                       # dataset description must not leak onto user logs
    env, ver = enrich("HDFS", ev, {"environment": "staging", "version": " "}, uploaded=True)
    assert (env.value, env.source, ver.value) == ("staging", "user provided", "unknown")
    assert enrich("Hadoop", ev, {"version": "3.0.0"})[1].value == "3.0.0 (the logs say 2.6.0)"
    assert [s.service for s in services("HDFS", ["dfs.FSNamesystem", "mystery"])] == ["HDFS NameNode", "unmapped"]

SAMPLES = os.getenv("LOGHUB_SAMPLES", "")

@pytest.mark.skipif(not glob.glob(f"{SAMPLES}/*/*_2k.log"), reason="set LOGHUB_SAMPLES to a clone of logpai/loghub")
def test_parsers_on_real_loghub_samples():
    import pandas as pd
    read = lambda p: open(f"{SAMPLES}/{p}", errors="ignore").read().splitlines()
    assert sum(parse_bgl(l) is not None for l in read("BGL/BGL_2k.log")) == 2000
    hd = [parse_hdfs(l) for l in read("HDFS/HDFS_2k.log")]
    assert all(hd)
    t = pd.read_csv(f"{SAMPLES}/HDFS/HDFS_templates.csv")
    match = hdfs_matcher(dict(zip(t.EventId, t.EventTemplate)))
    truth = pd.read_csv(f"{SAMPLES}/HDFS/HDFS_2k.log_structured.csv")
    got = [match(e["message"]) for e in hd]
    assert "E?" not in got, got.count("E?")
    pairs = pd.DataFrame(dict(a=truth.EventTemplate, b=got))
    assert pairs.groupby("a").b.nunique().max() == 1 and pairs.groupby("b").a.nunique().max() == 1
    print("openstack parsed", sum(parse_openstack(l) is not None for l in read("OpenStack/OpenStack_2k.log")))
