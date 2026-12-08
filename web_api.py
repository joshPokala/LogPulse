"""Small HTTP adapter for the existing LogPulse pipeline and artifact store."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pandas as pd

from logpulse.agents.advisor import ask
from logpulse.graph import run_pipeline
from logpulse.store import Store
from logpulse.upload import MAX_LINES, parse


ROOT = os.getenv("LOGPULSE_ARTIFACTS", "artifacts")
HOST = os.getenv("LOGPULSE_API_HOST", "127.0.0.1")
PORT = int(os.getenv("LOGPULSE_API_PORT", "8000"))


def json_safe(value):
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [json_safe(v) for v in value]
    if hasattr(value, "item"):
        return value.item()
    return value


class Handler(BaseHTTPRequestHandler):
    server_version = "LogPulseAPI/1.0"

    def send_json(self, status, payload):
        body = json.dumps(json_safe(payload), ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "http://localhost:5173")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_json(200, {"ok": True})

    def do_GET(self):
        parsed = urlparse(self.path)
        store = Store(ROOT)
        if parsed.path == "/api/health":
            return self.send_json(200, {"ok": True})
        if parsed.path != "/api/bootstrap":
            return self.send_json(404, {"error": "Not found"})

        datasets = store.datasets()
        if not datasets:
            return self.send_json(503, {"error": f"No artifact bundle found in '{ROOT}'."})
        query = parse_qs(parsed.query)
        dataset = query.get("dataset", [datasets[0]])[0]
        if dataset not in datasets:
            return self.send_json(400, {"error": "Unknown dataset."})
        scenarios = store.json(dataset, "scenarios", [])
        forecaster = store.json(dataset, "forecaster")
        if dataset == "BGL" and forecaster and not forecaster.get("validated"):
            scenarios = [s for s in scenarios if s["id"] in ("known_failure", "normal_spike")]
        return self.send_json(200, {
            "datasets": datasets,
            "dataset": dataset,
            "scenarios": scenarios,
            "overview": store.json(dataset, "overview", {}),
            "all_overviews": [store.json(name, "overview", {}) for name in datasets],
            "metrics": store.json(dataset, "metrics", {}),
            "manifest": store.manifest(),
            "detector": store.json(dataset, "detector", {}),
        })

    def do_POST(self):
        if not self.path.startswith("/api/"):
            return self.send_json(404, {"error": "Not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 15_000_000:
                return self.send_json(413, {"error": "Request too large (15 MB limit)."})
            payload = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/replay":
                return self.replay(payload)
            if self.path == "/api/advisor":
                state = payload.get("run")
                question = str(payload.get("question", "")).strip()
                if not state or not question:
                    return self.send_json(400, {"error": "A replay and a question are required."})
                return self.send_json(200, ask(state, question))
            return self.send_json(404, {"error": "Not found"})
        except (ValueError, KeyError) as exc:
            return self.send_json(400, {"error": str(exc)})
        except Exception as exc:
            return self.send_json(500, {"error": f"{type(exc).__name__}: {exc}"})

    def replay(self, payload):
        store = Store(ROOT)
        dataset = payload.get("dataset")
        if dataset not in store.datasets():
            return self.send_json(400, {"error": "Unknown dataset."})

        upload_text = payload.get("upload_text")
        if upload_text is not None:
            if len(upload_text.splitlines()) > MAX_LINES:
                return self.send_json(413, {"error": f"Uploads are limited to {MAX_LINES:,} lines."})
            events, report = parse(dataset, [(payload.get("filename") or "uploaded.log", upload_text)], store)
            if not events:
                return self.send_json(400, {"error": f"No valid {dataset} log lines were found."})
            as_of = max(e["session_id"] for e in events) if dataset == "BGL" else None
            run = run_pipeline(ROOT, dataset, "upload", as_of, events)
            event_rows = pd.DataFrame(events)
            source = upload_text.splitlines()
            event_rows["raw"] = [source[n - 1] for n in event_rows.line_no]
            scenario = {"id": "upload", "title": "Uploaded logs", "how_selected": "User-provided log file"}
            upload_report = report
        else:
            scenario_id = payload.get("scenario")
            scenarios = store.json(dataset, "scenarios", [])
            scenario = next((s for s in scenarios if s["id"] == scenario_id), None)
            if not scenario:
                return self.send_json(400, {"error": "Unknown scenario."})
            run = run_pipeline(ROOT, dataset, scenario_id, scenario.get("as_of"))
            event_rows = store.events(dataset, scenario_id)
            if scenario.get("as_of"):
                event_rows = event_rows[event_rows.session_id <= scenario["as_of"]]
            upload_report = None

        columns = ["scope", "dataset", "session_id", "timestamp", "last_timestamp", "component",
                   "level", "event_id", "resource_id", "message", "count", "line_no", "raw"]
        event_rows = event_rows.reindex(columns=columns).fillna("")
        events = event_rows.to_dict(orient="records")
        return self.send_json(200, {
            "run": run,
            "events": events,
            "scenario": scenario,
            "upload_report": upload_report,
            "source": {
                "kind": "upload" if upload_text is not None else "prepared",
                "name": payload.get("filename") if upload_text is not None else None,
                "event_store": os.path.normpath(os.path.join(ROOT, dataset, "events.csv.gz")),
            },
            "overview": store.json(dataset, "overview", {}),
            "metrics": store.json(dataset, "metrics", {}),
        })

    def log_message(self, fmt, *args):
        print(f"[LogPulse API] {fmt % args}", flush=True)


if __name__ == "__main__":
    print(f"LogPulse API listening on http://{HOST}:{PORT} (artifacts: {ROOT})", flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
