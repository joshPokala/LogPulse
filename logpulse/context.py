"""Context enrichment: service, environment, version. Every value carries its source; nothing is guessed."""
import json, os, re
from .schemas import ContextItem, ServiceContext

with open(os.path.join(os.path.dirname(__file__), "context_catalog.json"), encoding="utf-8") as f:
    CATALOG = json.load(f)

def services(ds, components):
    """Groups raw component names under catalog services. Unlisted components are shown as unmapped."""
    found, unmapped = {}, []
    for c in components:
        entry = next((s for s in CATALOG[ds]["services"] if re.fullmatch(s["components"], c)), None)
        if entry:
            found.setdefault(entry["service"], (entry, []))[1].append(c)
        else:
            unmapped.append(c)
    out = [ServiceContext(service=n, role=e["role"], depends_on=e["depends_on"], components=cs) for n, (e, cs) in found.items()]
    if unmapped:
        out.append(ServiceContext(service="unmapped", role="not in the catalog", depends_on="unknown", components=unmapped))
    return out

def versions_in_logs(ds, events):
    """{version: line reference} for versions written in the log text itself."""
    pattern = CATALOG[ds]["version_pattern"]
    found = {}
    if pattern:
        for row in events.itertuples():
            m = re.search(pattern, row.message)
            if m:
                found.setdefault(m.group(1), f"{ds}:{row.session_id}:{row.line_no}")
    return found

def enrich(ds, events, user=None, uploaded=False):
    """events: rows belonging to the incident's application/sessions. Returns [environment, version].
    The catalog environment describes the Loghub datasets, so it is never applied to uploaded logs."""
    user = {k: v.strip() for k, v in (user or {}).items() if v and v.strip()}
    cat, logged = CATALOG[ds], versions_in_logs(ds, events)

    if "environment" in user:
        env = ContextItem(field="environment", value=user["environment"], source="user provided")
    elif not uploaded:
        env = ContextItem(field="environment", value=cat["environment"], source=cat["environment_source"])
    else:
        env = ContextItem(field="environment", value="unknown", source="not provided")

    seen = ", ".join(logged)
    if "version" in user:
        note = f" (the logs say {seen})" if logged and user["version"] not in logged else ""
        ver = ContextItem(field="version", value=user["version"] + note, source="user provided")
    elif logged:
        ver = ContextItem(field="version", value=seen, source="logs: " + ", ".join(logged.values()))
    else:
        ver = ContextItem(field="version", value="unknown", source="not found in logs, not provided")
    return [env, ver]
