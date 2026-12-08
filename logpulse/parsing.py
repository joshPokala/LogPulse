"""Dataset adapters: raw Loghub lines -> normalised event dicts. Templating is reused from Day 1."""
import os, re
from datetime import datetime, timezone
from .config import MAX_TOKENS

DIGIT = re.compile(r"\d")
HEXTOK = re.compile(r"(0x)?[0-9a-fA-F]{6,}[,.:;]?")
MULTI = re.compile(r"(<\*>[\s/:,.=-]*){2,}")
REQ = re.compile(r"\[req-[^\]]*\]\s*")
INSTANCE = re.compile(r"\[instance: ([0-9a-fA-F-]{36})\]\s*")
UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
HADOOP_LINE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),\d{3} (\w+) \[[^\]]*\] (\S+): ?(.*)$")
BLOCK = re.compile(r"blk_-?\d+")
IP = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")

def to_template(msg):
    toks = msg.split()[:MAX_TOKENS]
    t = " ".join("<*>" if (DIGIT.search(w) or HEXTOK.fullmatch(w)) else w for w in toks)
    return MULTI.sub("<*> ", t).strip()

def lines_of(path):
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        yield from f

def index_files(root):
    files = {}
    for dirpath, _, names in os.walk(root):
        for n in names:
            files.setdefault(n, []).append(os.path.join(dirpath, n))
    return {k: sorted(v) for k, v in files.items()}

def parse_bgl(line):
    """Returns (event, is_alert_tagged). The alert tag is the LABEL and never enters the event."""
    p = line.rstrip("\n").split(" ", 9)
    if len(p) < 10 or not p[1].isdigit():
        return None
    epoch = int(p[1])
    ts = datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    return dict(epoch=epoch, timestamp=ts, resource_id=p[3], component=p[7], level=p[8],
                event_id=to_template(p[9]), message=p[9][:240]), p[0] != "-"

def parse_hdfs(line):
    p = line.rstrip("\n").split(" ", 5)
    if len(p) < 6 or not (p[0].isdigit() and p[1].isdigit()):
        return None
    try:
        ts = f"20{p[0][:2]}-{p[0][2:4]}-{p[0][4:6]} {p[1][:2]}:{p[1][2:4]}:{p[1][4:6]}"
    except IndexError:
        return None
    ips = list(dict.fromkeys(IP.findall(p[5])))
    return dict(timestamp=ts, level=p[3], component=p[4].rstrip(":"), message=p[5][:240],
                resource_id=",".join(ips), blocks=list(dict.fromkeys(BLOCK.findall(p[5]))))

def hdfs_matcher(templates):
    """templates: {E-id: text with <*> or [*]}. Returns message -> E-id."""
    compiled = []
    for eid, text in templates.items():
        parts = re.split(r"<\*>|\[\*\]", text)
        compiled.append((eid, re.compile(".*?".join(re.escape(x.strip()) for x in parts if x.strip()))))
    def match(msg):
        for eid, rx in compiled:
            if rx.search(msg):
                return eid
        return "E?"
    return match

def parse_openstack(line):
    m = INSTANCE.search(line)
    p = line.rstrip("\n").split(" ", 6)
    if not m or len(p) < 7:
        return None
    msg = REQ.sub("", INSTANCE.sub("", p[6]))
    return dict(session_id=m.group(1), timestamp=f"{p[1]} {p[2][:8]}", level=p[4], component=p[5],
                resource_id=m.group(1), event_id=to_template(msg), message=msg[:240])

def parse_hadoop_file(path):
    """One container log. The failure label is deliberately not part of the session id."""
    app = re.search(r"application_\d+_\d+", path).group(0)
    session, ts, level, comp = os.path.basename(path)[:-4], "", "INFO", ""
    for n, line in enumerate(lines_of(path)):
        h = HADOOP_LINE.match(line)
        if h:
            ts, level, comp, msg = h.group(1), h.group(2), h.group(3).split(".")[-1], h.group(4)
            eid, lv = to_template(msg), level
        elif line.strip():
            msg, lv = line.strip(), "TRACE"
            eid = "TRACE " + to_template(msg)
        else:
            continue
        yield dict(session_id=session, timestamp=ts, level=lv, component=comp, resource_id=app,
                   event_id=eid, message=msg[:240], line_no=n + 1)
