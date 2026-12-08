# LogPulse: log intelligence and predictive incident management

Historical logs → anomaly detection → correlation → prediction → recommendations → AI Advisor → dashboard.
Five agents orchestrated with LangGraph.

**Status:** built from the full Loghub datasets on Kaggle. The results are in `artifacts/`, so you can run the app without retraining. See `docs/AUDIT_AND_STATUS.md` for the numbers.

## 1. Run it
Python 3.10+, from this folder.

    python -m venv .venv
    .venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
    pip install -r requirements.txt
    streamlit run app.py              # opens http://localhost:8501

## 2. Rebuild the artifacts on Kaggle (only if you change training)
1. Kaggle → Datasets → New Dataset → upload `logpulse.zip`.
2. New notebook → File → Import `kaggle_build.ipynb` → Add Input: your code dataset and the same Loghub dataset as Day 1.
3. Run All. CPU is enough. I estimate 10 to 20 minutes (not measured; HDFS.log is read twice).
4. Download `logpulse_artifacts.zip` and unzip it in the project root so that `artifacts/manifest.json` exists.
5. `streamlit run app.py`. The app picks `artifacts/` automatically and the red banner disappears.

Full-data mode without Kaggle: `python -m logpulse.build --data /path/to/loghub --out artifacts`
(add `--only BGL` to rebuild one system).

### Check these after the build
| Check | Where | If it fails |
|---|---|---|
| All four systems built | last notebook cells | read the "skipped" message: a file was not found |
| `parity.mismatched` is 0 | metrics.json | live scores differ from training. For HDFS check `demo_template_match.unmatched` |
| `forecast.verdict`, `early.verdict` | metrics.json | if it does not beat the baseline the app labels it "experimental". Say so; do not hide it |
| `early_warning` scenario exists for BGL | scenario list | the forecaster never fired before a quiet-start failure. Report that honestly |

No retraining happens at app start: models are JSON weights in `artifacts/<system>/`.

## 3. Optional LLM wording for the Advisor
Set `LOGPULSE_LLM_URL`, `LOGPULSE_LLM_KEY`, `LOGPULSE_LLM_MODEL` (see `.env.example`). Not tested against a live endpoint. Without them everything works offline.

## 4. Tests

    pytest -q tests
    # optional parser check on real log samples:
    git clone --depth 1 https://github.com/logpai/loghub
    LOGHUB_SAMPLES=loghub pytest -q tests

Test one agent from Python:

    from logpulse.graph import run_pipeline
    r = run_pipeline("artifacts_synthetic", "HDFS", "known_failure")
    r["anomalies"][:1], r["incidents"][:1], r["predictions"][:1], r["recommendations"][:1], r["trace"]

## Project layout
| Path | Purpose |
|---|---|
| `app.py` | Streamlit dashboard |
| `logpulse/config.py` | every threshold, window and horizon |
| `logpulse/schemas.py` | data contracts |
| `logpulse/parsing.py` | dataset adapters and Day 1 templating |
| `logpulse/features.py` | features shared by training and inference |
| `logpulse/models.py` | portable logistic regression, thresholds, metrics |
| `logpulse/build.py` | training, evaluation, scenario export |
| `logpulse/store.py` | reads the artifact bundle |
| `logpulse/graph.py` | LangGraph workflow and shared state |
| `logpulse/agents/` | anomaly, correlation, prediction, recommendation, advisor |
| `logpulse/knowledge.py` | remediation rules |
| `tests/` | synthetic generator and tests |
| `notebooks/` | your Day 1 notebook, unchanged |
| `docs/` | architecture, audit and status, demo and Q&A |
