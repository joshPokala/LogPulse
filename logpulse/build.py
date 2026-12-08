"""Train once, export a small bundle the app can run from.

    python -m logpulse.build --data /kaggle/input/.../loghub --out /kaggle/working/artifacts
"""
import argparse, json, os, re, time
from collections import Counter, defaultdict
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score

from . import config as C
from .features import FORECAST_NAMES, HOUR_KEYS, forecast_matrix, hour_stats, novelty_score, session_vector
from .agents.anomaly import analyse_session
from .models import band_stats, best_threshold, fit_linear, medium_cut, metrics, score_linear
from .parsing import (UUID, hdfs_matcher, index_files, lines_of, parse_bgl, parse_hadoop_file,
                      parse_hdfs, parse_openstack,
                      to_template)
from .schemas import EVENT_COLUMNS

def message_shape(msg):
    return to_template(re.sub(r"blk_-?\d+\.?", "<*>", msg))

def log(msg): print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

def dump(obj, path):
    with open(path, "w") as f:
        json.dump(obj, f, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))

def splits(order):
    """order: session indices sorted by start time -> train / val / test masks."""
    n = len(order); a, b = int(n * C.TRAIN_FRAC), int(n * (C.TRAIN_FRAC + C.VAL_FRAC))
    out = np.full(n, "test", dtype=object)
    out[order[:a]] = "train"; out[order[a:b]] = "val"
    return out

# ---------------------------------------------------------------- shared detector
def train_detector(dataset, X, vocab, ids, y, split, bad_ratio, supervised, split_note):
    """X: sparse sessions x events counts."""
    total = np.asarray(X.sum(1)).ravel(); uniq = np.diff(X.indptr)
    train = split == "train"
    normal = train & ~y
    if normal.sum() < 5: normal = train
    counts = np.asarray(X[normal].sum(0)).ravel(); tot = float(counts.sum())
    surprise = -np.log((counts + 0.5) / (tot + 0.5))
    Xb = X.copy(); Xb.data[:] = 1
    nov = np.asarray(Xb.multiply(surprise).max(axis=1).todense()).ravel() / np.log(2 * tot + 1)

    names = ["log_total", "log_unique"] + (["bad_ratio"] if bad_ratio is not None else []) + ["ev:" + e for e in vocab]
    Xl = X.copy(); Xl.data = np.log1p(Xl.data)
    gen = [np.log1p(total), np.log1p(uniq)] + ([bad_ratio] if bad_ratio is not None else [])
    F = sparse.hstack([sparse.csr_matrix(np.column_stack(gen)), Xl]).tocsr()

    model = dict(dataset=dataset, uses_severity=bad_ratio is not None,
                 novelty=dict(counts={e: int(c) for e, c in zip(vocab, counts) if c}, total=tot),
                 normal_volume=dict(median=float(np.median(total[normal])), p95=float(np.quantile(total[normal], .95))),
                 split_note=split_note)
    val, test = split == "val", split == "test"
    if supervised and len(set(y[train])) == 2 and len(set(y[val])) == 2:
        lin = fit_linear(F[train], y[train], names)
        s = score_linear(lin, F)
        thr = best_threshold(y[val], s[val]); med = medium_cut(y[val], s[val], thr)
        model.update(kind="logistic_regression", model_id=f"{dataset}-logreg-counts-v3", linear=lin)
    else:
        s = nov
        thr = float(np.quantile(nov[normal], 0.99)) + 1e-9; med = float(np.quantile(nov[normal], 0.95)) + 1e-9
        model.update(kind="novelty_heuristic", model_id=f"{dataset}-novelty-v1")
    model.update(threshold=thr, medium=med,
                 train_quantiles=np.quantile(s[train], np.linspace(0, 1, 101)).tolist())
    report = {}
    if test.any():
        report["detector"] = metrics(y[test], s[test], thr)
        report["novelty_baseline"] = metrics(y[test], nov[test], float(np.quantile(nov[normal], .99)) + 1e-9)
        if bad_ratio is not None:
            report["severity_rule"] = metrics(y[test], bad_ratio[test], 1e-12)
        report["bands"] = band_stats(y[test], s[test], thr, med)
    return model, report, s

def overview(dataset, lines, y, split, s, model, unit, note):
    alert = s >= model["threshold"]
    return dict(dataset=dataset, unit=unit, lines=int(lines), sessions=int(len(s)), alerts=int(alert.sum()),
                test_sessions=int((split == "test").sum()), test_alerts=int(alert[split == "test"].sum()),
                high=int(alert.sum()), medium=int(((s >= model["medium"]) & ~alert).sum()),
                low=int((s < model["medium"]).sum()), note=note)

def parity(name, model, events, trained):
    """Does the live agent, reading exported rows, reproduce the training-time score? Reported, not assumed."""
    df = pd.DataFrame(events, columns=EVENT_COLUMNS).fillna("")
    diffs = [abs(analyse_session(name, model, sid, g.drop_duplicates(["line_no", "event_id"])).model_score - trained[sid])
             for (scope, sid), g in df.groupby(["scope", "session_id"]) if sid in trained]
    out = dict(sessions=len(diffs), max_abs_diff=float(max(diffs, default=0)),
               mismatched=int(sum(d > 0.01 for d in diffs)))
    log(f"{name}: live-vs-training score check {out}")
    return out

def save_bundle(out, name, model, report, ov, events, scenarios, truth, extra=None):
    d = os.path.join(out, name); os.makedirs(d, exist_ok=True)
    pd.DataFrame(events, columns=EVENT_COLUMNS).to_csv(f"{d}/events.csv.gz", index=False)
    dump(model, f"{d}/detector.json"); dump(report, f"{d}/metrics.json"); dump(ov, f"{d}/overview.json")
    dump(scenarios, f"{d}/scenarios.json"); dump(truth, f"{d}/truth_eval_only.json")
    for k, v in (extra or {}).items(): dump(v, f"{d}/{k}.json")
    log(f"{name}: saved {len(events):,} demo event rows, {len(scenarios)} scenarios")

def group_rows(events, scope, dataset):
    """Compress repeated (session, event) rows; keeps counts exact."""
    g = {}
    for e in events:
        k = (e["session_id"], e["event_id"], e["component"], e["level"])
        r = g.get(k)
        if r is None:
            g[k] = dict(e, scope=scope, dataset=dataset, last_timestamp=e["timestamp"], count=1,
                        _res={e["resource_id"]})
        else:
            r["count"] += 1; r["last_timestamp"] = max(r["last_timestamp"], e["timestamp"])
            if len(r["_res"]) < 20: r["_res"].add(e["resource_id"])
    for r in g.values():
        r["resource_id"] = ",".join(sorted(x for x in r.pop("_res") if x))
    return list(g.values())

def top_examples(idx, s, k):
    return [int(i) for i in idx[np.argsort(-s[idx], kind="stable")][:k]]

# ---------------------------------------------------------------- BGL
def build_bgl(files, out):
    path = files.get("BGL.log")
    if not path: return log("BGL.log not found - skipped")
    path = path[0]; H = C.BGL_HORIZON_H
    vocab, hours_alert, lines = {}, set(), 0
    per_hour = defaultdict(lambda: defaultdict(int))
    for line in lines_of(path):
        p = parse_bgl(line)
        if p is None: continue
        e, alert = p; h = e["epoch"] // 3600; lines += 1
        t = vocab.setdefault(e["event_id"], len(vocab))
        per_hour[h][(t, e["level"])] += 1
        if alert: hours_alert.add(h)
        if lines % 1_000_000 == 0: log(f"BGL {lines:,} lines")
    names = list(vocab)
    hours = np.array(sorted(per_hour))
    data, ri, ci, badratio = [], [], [], []
    for i, h in enumerate(hours):
        agg = defaultdict(int); nb = 0
        for (t, lv), c in per_hour[h].items():
            agg[t] += c; nb += c * (lv in C.BAD_LEVELS)
        for t, c in agg.items(): ri.append(i); ci.append(t); data.append(c)
        badratio.append(nb / sum(agg.values()))
    X = sparse.csr_matrix((np.array(data, float), (ri, ci)), shape=(len(hours), len(names)))
    badratio = np.array(badratio); y = np.array([h in hours_alert for h in hours])
    split = splits(np.arange(len(hours)))
    iso = lambda h: datetime.fromtimestamp(int(h) * 3600, timezone.utc).strftime("%Y-%m-%d %H:00:00")
    ids = np.array([iso(h) for h in hours])
    model, report, s = train_detector("BGL", X, names, ids, y, split, badratio, True,
                                      "chronological by timestamp (60/10/30)")

    # ---- forecaster on a continuous hourly grid (quiet hours are zeros, not skipped)
    log("BGL forecaster")
    grid = np.arange(hours[0], hours[-1] + 1)
    known = set(model["novelty"]["counts"])
    stats = np.zeros((len(grid), len(HOUR_KEYS)))
    for h in hours:
        st = hour_stats([(names[t], lv, c) for (t, lv), c in per_hour[h].items()], known)
        stats[h - hours[0]] = [st[k] for k in HOUR_KEYS]
    F = forecast_matrix(stats)
    alert_grid = np.array([h in hours_alert for h in grid])
    cum = np.concatenate([[0], np.cumsum(alert_grid)])
    n = len(grid)
    target = np.array([cum[min(t + 1 + H, n)] - cum[min(t + 1, n)] > 0 for t in range(n)])
    recent = np.array([cum[t + 1] - cum[max(t + 1 - H, 0)] > 0 for t in range(n)])   # evaluation slicing only
    # boundaries identical in time to the detector split; embargo H hours so targets never cross a boundary
    t_val = hours[split == "val"].min() - hours[0]; t_test = hours[split == "test"].min() - hours[0]
    usable = (stats[:, 0] > 0) & (np.arange(n) >= C.BGL_HISTORY_H) & (np.arange(n) < n - H)
    tr = usable & (np.arange(n) < t_val - H)
    va = usable & (np.arange(n) >= t_val) & (np.arange(n) < t_test - H)
    te = usable & (np.arange(n) >= t_test)
    fc, freport = None, dict(note="not enough positive and negative hours to train a forecaster")
    if all(len(set(target[m])) == 2 for m in (tr, va, te)):
        lin = fit_linear(F[tr], target[tr], FORECAST_NAMES)
        p = score_linear(lin, F)
        thr = best_threshold(target[va], p[va]); med = medium_cut(target[va], p[va], thr)
        base = F[:, FORECAST_NAMES.index("fatal_6h")]
        bthr = best_threshold(target[va], base[va])
        gb = HistGradientBoostingClassifier(max_iter=150, class_weight="balanced", random_state=42).fit(F[tr], target[tr])
        gp = gb.predict_proba(F)[:, 1]
        quiet = te & ~recent
        freport = dict(model=metrics(target[te], p[te], thr),
                       baseline_recent_fatal_count=metrics(target[te], base[te], bthr),
                       gradient_boosting_comparison=metrics(target[te], gp[te], best_threshold(target[va], gp[va])),
                       onset_only_model=metrics(target[quiet], p[quiet], thr) if quiet.any() else None,
                       onset_only_baseline=metrics(target[quiet], base[quiet], bthr) if quiet.any() else None,
                       bands=band_stats(target[te], p[te], thr, med),
                       split=dict(train_hours=int(tr.sum()), val_hours=int(va.sum()), test_hours=int(te.sum()),
                                  embargo_hours=H))
        m, b = freport["model"]["pr_auc"], freport["baseline_recent_fatal_count"]["pr_auc"]
        validated = bool(m > b and m > 1.2 * freport["model"]["base_rate"])
        freport["verdict"] = ("beats the baseline on held-out data" if validated
                              else "does NOT clearly beat the baseline - treat as experimental")
        fc = dict(model_id=f"BGL-forecast-{H}h-logreg-v1", linear=lin, threshold=thr, medium=med,
                  horizon_h=H, history_h=C.BGL_HISTORY_H, validated=validated, bands=freport["bands"])
        log(f"BGL forecast PR-AUC {m:.3f} vs baseline {b:.3f}")
    report["forecast"] = freport

    # ---- demo scenarios (chosen from the TEST period; labels used only to pick examples)
    test_idx = np.where(split == "test")[0]
    alert = s >= model["threshold"]
    picks = []
    def window(key, title, h_as_of, how, before=C.BGL_HISTORY_H):
        picks.append(dict(id=key, title=title, how_selected=how, as_of_hour=int(h_as_of),
                          start_hour=int(h_as_of - before + 1)))
    if len(test_idx):
        pos = test_idx[y[test_idx] & alert[test_idx]]
        if len(pos):
            window("known_failure", "Known failure (alert-tagged hour)", hours[top_examples(pos, s, 1)[0]],
                   "highest detector score among truly failing test hours")
        if fc:
            p = score_linear(fc["linear"], F)
            for key, title, mask, how in [
                ("early_warning", "Early warning before a failure", te & ~recent & target & (p >= fc["threshold"]),
                 "High forecast, no alert-tagged line in previous 6h, failure followed"),
                ("warning_persisting", "Forecast during ongoing trouble", te & recent & target & (p >= fc["threshold"]),
                 "High forecast with failures already in the recent past"),
                ("false_alarm", "False alarm (shown on purpose)", te & ~target & (p >= fc["threshold"]),
                 "High forecast, nothing followed")]:
                if mask.any():
                    c = np.where(mask)[0]
                    window(key, title, grid[c[np.argmax(p[c])]], how)
        neg = test_idx[~y[test_idx] & ~alert[test_idx]]
        if len(neg):
            vol = np.asarray(X.sum(1)).ravel()
            window("normal_spike", "Normal volume spike (should stay quiet)", hours[neg[np.argmax(vol[neg])]],
                   "busiest test hour that is truly normal and not flagged")
    need = {h for p_ in picks for h in range(p_["start_hour"], p_["as_of_hour"] + H + 1)}
    raw = defaultdict(list); ln = 0
    for line in lines_of(path):
        ln += 1
        p = line.split(" ", 2)
        if len(p) > 2 and p[1].isdigit() and int(p[1]) // 3600 in need:
            e, _ = parse_bgl(line)
            h = e.pop("epoch") // 3600
            raw[h].append(dict(e, session_id=iso(h), line_no=ln))
    events, truth, scen = [], {}, []
    for p_ in picks:
        ev = [x for h in range(p_["start_hour"], p_["as_of_hour"] + H + 1) for x in raw.get(h, [])]
        events += group_rows(ev, p_["id"], "BGL")
        scen.append(dict(id=p_["id"], title=p_["title"], how_selected=p_["how_selected"],
                         start=iso(p_["start_hour"]), as_of=iso(p_["as_of_hour"])))
        truth[p_["id"]] = {iso(h): bool(h in hours_alert) for h in range(p_["start_hour"], p_["as_of_hour"] + H + 1)}
    report["parity"] = parity("BGL", model, events, dict(zip(ids, s)))
    ov = overview("BGL", lines, y, split, s, model, "1-hour window", "Hardware/infrastructure logs (BlueGene/L)")
    save_bundle(out, "BGL", model, report, ov, events, scen, truth, {"forecaster": fc} if fc else None)

# ---------------------------------------------------------------- HDFS
def build_hdfs(files, out):
    tr_p, lab_p = files.get("Event_traces.csv"), files.get("anomaly_label.csv")
    log_p = files.get("HDFS.log")
    tpl_p = files.get("HDFS.log_templates.csv") or files.get("HDFS_templates.csv")
    if not (tr_p and lab_p and log_p):
        return log("HDFS needs Event_traces.csv, anomaly_label.csv and HDFS.log - skipped")
    templates = {}
    if tpl_p:
        t = pd.read_csv(tpl_p[0]); templates = dict(zip(t.iloc[:, 0].astype(str), t.iloc[:, 1].astype(str)))
    tr = pd.read_csv(tr_p[0])
    lab = pd.read_csv(lab_p[0])
    labels = dict(zip(lab.iloc[:, 0].astype(str), lab.iloc[:, 1].astype(str).str.lower().eq("anomaly")))
    ids = tr["BlockId"].astype(str).to_numpy()
    seqs = [re.findall(r"E\d+", s) for s in tr["Features"].astype(str)]
    gaps = [[float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", s)] for s in tr["TimeInterval"].astype(str)]
    y = np.array([labels.get(b, False) for b in ids])

    log("HDFS pass 1: first timestamp of every block (real chronological order)")
    first, lines = {}, 0
    rx = re.compile(r"blk_-?\d+")
    sample = {} if templates else {b: [] for b in ids[:: max(1, len(ids) // 5000)]}   # to learn E-ids if no template file
    for line in lines_of(log_p[0]):
        lines += 1
        stamp = line[:13]
        for b in rx.findall(line):
            if b not in first or stamp < first[b]: first[b] = stamp
            if b in sample:
                e = parse_hdfs(line)
                if e: sample[b].append(message_shape(e["message"]))
        if lines % 2_000_000 == 0: log(f"HDFS {lines:,} lines")
    start = np.array([first.get(b, "999999 999999") for b in ids])
    split = splits(np.argsort(start, kind="stable"))

    vocab = sorted({e for s in seqs for e in s}, key=lambda e: int(e[1:]))
    col = {e: i for i, e in enumerate(vocab)}
    def matrix(sequences):
        ri = np.repeat(np.arange(len(sequences)), [len(s) for s in sequences])
        ci = np.fromiter((col[e] for s in sequences for e in s), dtype=np.int32, count=len(ri))
        m = sparse.csr_matrix((np.ones(len(ri)), (ri, ci)), shape=(len(sequences), len(vocab))); m.sum_duplicates()
        return m
    X = matrix(seqs)
    model, report, s = train_detector("HDFS", X, vocab, ids, y, split, None, True,
                                      "chronological by first log timestamp of each block (60/10/30)")

    log("HDFS early classifier (first k events only)")
    length = np.array([len(q) for q in seqs])
    best = None
    for k in C.HDFS_PREFIX_CHOICES:
        el = length > k                                     # only blocks that still have a future after k events
        P = matrix([q[:k] for q in seqs])
        elapsed = np.array([np.log1p(abs(sum(g[:k - 1]))) for g in gaps])
        Pl = P.copy(); Pl.data = np.log1p(Pl.data)
        F = sparse.hstack([sparse.csr_matrix(elapsed[:, None]), Pl]).tocsr()
        a, v, te = (el & (split == x) for x in ("train", "val", "test"))
        if not all(len(set(y[m])) == 2 for m in (a, v, te)): continue
        lin = fit_linear(F[a], y[a], ["log_elapsed"] + ["ev:" + e for e in vocab])
        p = score_linear(lin, F)
        val_ap = average_precision_score(y[v], p[v])
        if best is None or val_ap > best["val_ap"]:
            best = dict(val_ap=val_ap, k=k, lin=lin, p=p, P=P, v=v, te=te, a=a, el=el)
    early, ereport = None, dict(note="not enough data to train an early classifier")
    if best:
        k, p, P, v, te, a, el = (best[x] for x in ("k", "p", "P", "v", "te", "a", "el"))
        thr = best_threshold(y[v], p[v]); med = medium_cut(y[v], p[v], thr)
        seen = np.asarray(P[a & ~y].sum(0)).ravel() > 0
        base = np.asarray(P[:, np.where(~seen)[0]].sum(1)).ravel()
        ereport = dict(prefix_events=k, model=metrics(y[te], p[te], thr),
                       baseline_unseen_event_in_prefix=metrics(y[te], base[te], 0.5),
                       coverage_of_test_anomalies=float(el[(split == "test") & y].mean()),
                       bands=band_stats(y[te], p[te], thr, med))
        m, b = ereport["model"]["pr_auc"], ereport["baseline_unseen_event_in_prefix"]["pr_auc"]
        validated = bool(m > b and m > 1.2 * ereport["model"]["base_rate"])
        ereport["verdict"] = ("beats the baseline on held-out data" if validated
                              else "does NOT clearly beat the baseline - treat as experimental")
        early = dict(model_id=f"HDFS-early{k}-logreg-v1", linear=best["lin"], threshold=thr, medium=med,
                     prefix=k, validated=validated, bands=ereport["bands"])
        log(f"HDFS early(k={k}) PR-AUC {m:.3f} vs baseline {b:.3f}")
    report["early"] = ereport

    # ---- scenarios from test blocks
    alert = s >= model["threshold"]; test = split == "test"
    scen_ids = {}
    idx = np.where(test & alert)[0]
    if len(idx):
        bucket = pd.Series([start[i][:10] for i in idx]).value_counts().index[0]   # busiest ~10-minute bucket
        hot = np.array([i for i in idx if start[i][:10] == bucket])[:30]
        ok = np.where(test & ~alert & np.char.startswith(start.astype(str), bucket))[0][:10]
        scen_ids["failure_burst"] = ("Burst of flagged blocks (known failures)", "busiest 10-minute window of test alerts",
                                     list(hot) + list(ok))
    for key, title, mask, how, rank in [
        ("known_failure", "Known failed blocks", test & y & alert, "highest scoring truly failed test blocks", s),
        ("normal_spike", "Large but normal blocks", test & ~y & ~alert, "longest truly normal, unflagged test blocks", length.astype(float)),
        ("false_alarm", "False alarms (shown on purpose)", test & ~y & alert, "highest scoring normal test blocks", s),
        ("missed", "Missed failures (shown on purpose)", test & y & ~alert, "failed test blocks the detector missed", s)]:
        c = np.where(mask)[0]
        if len(c): scen_ids[key] = (title, how, top_examples(c, rank, 5))
    if early:
        c = np.where(test & y & (length > early["prefix"]) & (best["p"] >= early["threshold"]))[0]
        if len(c): scen_ids["early_warning"] = ("Flagged early, before the block finished",
                                                "failed test blocks rated High from the first k events", top_examples(c, best["p"], 5))
    wanted = {ids[i] for v_ in scen_ids.values() for i in v_[2]}
    log(f"HDFS pass 2: raw lines of {len(wanted)} demo blocks")
    if templates:
        match = hdfs_matcher(templates)
    else:
        log("no HDFS template file: learning message -> E-id from blocks whose line count equals their trace length")
        by_id = dict(zip(ids, seqs)); votes = defaultdict(Counter)
        for b, shapes in sample.items():
            if len(shapes) == len(by_id[b]):
                for shape, eid in zip(shapes, by_id[b]): votes[shape][eid] += 1
        learned = {k: v.most_common(1)[0][0] for k, v in votes.items()}
        match = lambda msg: learned.get(message_shape(msg), "E?")
    raw = defaultdict(list)
    for ln, line in enumerate(lines_of(log_p[0]), 1):
        hit = [b for b in rx.findall(line) if b in wanted]
        if not hit: continue
        e = parse_hdfs(line)
        if e is None: continue
        e.pop("blocks"); eid = match(e["message"])
        for b in dict.fromkeys(hit):
            raw[b].append(dict(e, session_id=b, event_id=eid, line_no=ln, count=1, last_timestamp=e["timestamp"]))
    events, scen, truth = [], [], {}
    for key, (title, how, idxs) in scen_ids.items():
        for i in idxs:
            events += [dict(r, scope=key, dataset="HDFS") for r in raw.get(ids[i], [])]
        scen.append(dict(id=key, title=title, how_selected=how))
        truth[key] = {ids[i]: bool(y[i]) for i in idxs}
    unmatched = sum(e["event_id"] == "E?" for e in events)
    report["demo_template_match"] = dict(rows=len(events), unmatched=unmatched)
    report["parity"] = parity("HDFS", model, events, dict(zip(ids, s)))
    ov = overview("HDFS", lines, y, split, s, model, "data block", "Distributed storage logs")
    save_bundle(out, "HDFS", model, report, ov, events, scen, truth,
                {"early": early, "templates": templates} if early else {"templates": templates})

# ---------------------------------------------------------------- Hadoop / OpenStack (heuristic only)
def build_small(name, sessions, y_of, split_of, unit, note, out, lines):
    """sessions: {session_id: [events]}"""
    ids = sorted(sessions, key=lambda k: sessions[k][0]["timestamp"])
    vocab = {}
    ri, ci = [], []
    for i, k in enumerate(ids):
        for e in sessions[k]:
            ri.append(i); ci.append(vocab.setdefault(e["event_id"], len(vocab)))
    X = sparse.csr_matrix((np.ones(len(ri)), (ri, ci)), shape=(len(ids), len(vocab))); X.sum_duplicates()
    y = np.array([y_of(k) for k in ids]); split = split_of(ids, y)
    bad = np.array([np.mean([e["level"] in C.BAD_LEVELS for e in sessions[k]]) for k in ids])
    model, report, s = train_detector(name, X, list(vocab), np.array(ids), y, split, bad, False,
                                      "see docs: small dataset, indicative only")
    test = np.where(split == "test")[0]
    scen, events, truth = [], [], {}
    def add(key, title, how, idxs):
        if not len(idxs): return
        for i in idxs: events.extend(group_rows(sessions[ids[i]], key, name))
        scen.append(dict(id=key, title=title, how_selected=how)); truth[key] = {ids[i]: bool(y[i]) for i in idxs}
    top = top_examples(test, s, 3)
    if name == "Hadoop":
        apps = [sessions[ids[i]][0]["resource_id"] for i in top]
        sib = [i for i in test if sessions[ids[i]][0]["resource_id"] == apps[0]][:12] if apps else []
        add("one_job", "All containers of the most suspicious job", "job of the highest scoring test container", sib)
    add("top_alerts", "Most unusual sessions", "highest scores in the test set", top_examples(test, s, 6))
    report["parity"] = parity(name, model, events, dict(zip(ids, s)))
    ov = overview(name, lines, y, split, s, model, unit, note)
    save_bundle(out, name, model, report, ov, events, scen, truth)

def build_hadoop(files, out):
    paths = sorted(p for k, v in files.items() if k.startswith("container_") and k.endswith(".log") for p in v)
    if not paths: return log("no Hadoop container logs - skipped")
    sessions, lines = {}, 0
    for p in paths:
        if "application_" not in p: continue
        ev = list(parse_hadoop_file(p))
        if ev: sessions[ev[0]["session_id"]] = ev; lines += len(ev)
    kind, cat = {}, "Normal"
    for line in lines_of(files["abnormal_label.txt"][0]) if "abnormal_label.txt" in files else []:
        st = line.strip()
        if st.endswith(":"): cat = st[:-1]
        for a in re.findall(r"application_\d+_\d+", st): kind[a] = cat
    y_of = lambda k: not kind.get(sessions[k][0]["resource_id"], "Normal").lower().startswith("normal")
    def split_of(ids, y):
        groups = [sessions[k][0]["resource_id"].split("_")[1] for k in ids]
        uniq = list(dict.fromkeys(groups)); cut = set(uniq[:max(1, int(len(uniq) * .7))])
        return np.array(["train" if g in cut else "test" for g in groups], dtype=object)
    build_small("Hadoop", sessions, y_of, split_of, "container log",
                "Job logs; labels are per job and mostly anomalous - side check only", out, lines)

def build_openstack(files, out):
    sessions, lines = defaultdict(list), 0
    for n in ["openstack_normal1.log", "openstack_normal2.log", "openstack_abnormal.log"]:
        for p in files.get(n, [])[:1]:
            for ln, line in enumerate(lines_of(p), 1):
                e = parse_openstack(line)
                if e: lines += 1; sessions[e["session_id"]].append(dict(e, line_no=ln))
    if not sessions: return log("no OpenStack logs - skipped")
    bad_ids = set()
    if "anomaly_labels.txt" in files:
        bad_ids = set(UUID.findall(open(files["anomaly_labels.txt"][0], errors="ignore").read()))
    def split_of(ids, y):
        rng = np.random.default_rng(42)
        return np.where(rng.random(len(ids)) < .7, "train", "test").astype(object)
    build_small("OpenStack", dict(sessions), lambda k: k in bad_ids, split_of, "VM instance",
                "Only 4 labelled anomalies - pipeline check, accuracy cannot be judged", out, lines)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", required=True); ap.add_argument("--out", default="artifacts")
    ap.add_argument("--only", nargs="*", default=C.DATASETS)
    a = ap.parse_args()
    files = index_files(a.data); os.makedirs(a.out, exist_ok=True)
    builders = dict(BGL=build_bgl, HDFS=build_hdfs, Hadoop=build_hadoop, OpenStack=build_openstack)
    for name in a.only:
        builders[name](files, a.out)
    dump(dict(built=time.strftime("%Y-%m-%d %H:%M"), synthetic="SYNTHETIC.txt" in files,
              data_root=a.data), f"{a.out}/manifest.json")
    log("done -> " + a.out)

if __name__ == "__main__":
    main()
