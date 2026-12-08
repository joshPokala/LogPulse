"""Turns pasted or uploaded raw log lines into the same event rows the agents read from the bundle."""
import re
from datetime import datetime
import pandas as pd
from .parsing import HADOOP_LINE, hdfs_matcher, parse_bgl, parse_hdfs, parse_openstack, to_template
from .schemas import EVENT_COLUMNS

MAX_LINES = 20_000

def _shape(msg):
    return to_template(re.sub(r"blk_-?\d+\.?", "<*>", msg))

def _hdfs_match(store):
    templates = store.json("HDFS", "templates") or {}
    if templates:
        return hdfs_matcher(templates)
    # no template file at build time: reuse the message -> E-id pairs seen in the bundle
    df = pd.read_csv(f"{store.root}/HDFS/events.csv.gz", dtype=str, keep_default_na=False)
    known = {_shape(m): e for m, e in zip(df.message, df.event_id)}
    return lambda msg: known.get(_shape(msg), "E?")

def _hadoop(name, lines):
    m = re.search(r"container_(\d+)_(\d+)", name)
    app = f"application_{m.group(1)}_{m.group(2)}" if m else "uploaded_job"
    session = re.sub(r"\.(log|txt)$", "", name)
    ts, comp = "", ""
    for n, line in lines:
        h = HADOOP_LINE.match(line)
        if h:
            ts, level, comp, msg = h.group(1), h.group(2), h.group(3).split(".")[-1], h.group(4)
            eid = to_template(msg)
        elif ts and (line.startswith(("\t", " ", "Caused by", "java.", "org."))):
            level, msg = "TRACE", line.strip()
            eid = "TRACE " + to_template(msg)
        else:
            yield None
            continue
        yield dict(session_id=session, timestamp=ts, level=level, component=comp, resource_id=app,
                   event_id=eid, message=msg[:240], line_no=n)

def parse(ds, sources, store):
    """sources: [(name, text)]. Returns (event rows, report). Any label column in the input is ignored."""
    rows, read, skipped, unknown = [], 0, 0, 0
    match = _hdfs_match(store) if ds == "HDFS" else None
    for name, text in sources:
        # keep each line's real position in the file, so a citation points at the right line
        lines = [(n, l) for n, l in enumerate(text.splitlines(), 1) if l.strip()][:MAX_LINES - read]
        read += len(lines)
        if ds == "Hadoop":
            for e in _hadoop(name, lines):
                if e: rows.append(e)
                else: skipped += 1
            continue
        for n, line in lines:
            if ds == "HDFS":
                e = parse_hdfs(line)
                if not e or not e["blocks"]:
                    skipped += 1; continue
                blocks = e.pop("blocks"); eid = match(e["message"]); unknown += eid == "E?"
                rows += [dict(e, session_id=b, event_id=eid, line_no=n) for b in blocks]
            elif ds == "BGL":
                p = parse_bgl(line)
                if not p:
                    skipped += 1; continue
                e = p[0]; hour = e.pop("epoch") // 3600
                e["session_id"] = datetime.utcfromtimestamp(hour * 3600).strftime("%Y-%m-%d %H:00:00")
                rows.append(dict(e, line_no=n))
            else:
                e = parse_openstack(line)
                if not e:
                    skipped += 1; continue
                rows.append(dict(e, line_no=n))
    for r in rows:
        r.update(scope="upload", dataset=ds, count=1, last_timestamp=r["timestamp"])
    events = [{c: r.get(c, "") for c in EVENT_COLUMNS} for r in rows]
    return events, dict(lines=read, skipped=skipped, unknown_types=unknown,
                        sessions=len({e["session_id"] for e in events}))
