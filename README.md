# LogPulse

Log intelligence and predictive incident management, built for the Bosch AI Hackathon.

LogPulse replays historical logs and shows what is abnormal, which events are related, what may fail, and what to do next.

**Flow:** logs → anomaly detection → correlation → prediction → recommendation → AI Advisor → dashboard

**Built with:** Python, scikit-learn, LangGraph, Pydantic, React, Vite

**Data:** HDFS, BGL, Hadoop and OpenStack logs from [Loghub](https://github.com/logpai/loghub)

## Run the React frontend

Python 3.10 or newer.

Start the API adapter from the project root:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python web_api.py
```

In a second terminal, start the frontend:

```powershell
cd frontend
npm install
npm run dev
```

Open the local URL printed by Vite (normally `http://localhost:5173`). The React UI calls the existing Python pipeline through `web_api.py`; it does not change or retrain any models.

The original Streamlit dashboard remains available with `streamlit run app.py`.

The trained results are in `artifacts/`, so nothing needs retraining.

## Explainability and traceability

The React dashboard includes an **Explainability** view showing the selected dataset's parser flow, session score versus alert threshold, representative event evidence, novelty markers, and source references. In **Incidents**, the evidence graph connects the matched knowledge-base pattern to flagged sessions and cited event rows. Select a graph node, timeline item, or evidence reference to jump to that session and timestamp in the event stream. In **Recommendations**, the arrow opens its linked incident (or its prediction view when it is preventive).

Root-cause text is a rule-backed hypothesis, not a confirmed diagnosis. Score weights explain ranked event evidence; the session score is not a failure probability. References use `dataset:session_id:Lline_no`; prepared examples point to the source line where retained, while the artifact itself contains normalized event records rather than a copy of the complete raw Loghub file.

Run tests with `pytest -q tests`.

## Results (held-out test data)

| Task | Result |
|---|---|
| HDFS anomaly detection | precision 0.998, recall 0.996 |
| BGL anomaly detection | precision 0.95, recall 0.70 |
| HDFS early prediction | High is right 54% of the time, catches 18% of eligible failures |
| BGL 6-hour forecast | did not beat its baseline, so it is not rated |

Hadoop and OpenStack are demonstrations only.

## Learn more

[Study guide](docs/STUDY_GUIDE.md) · [Architecture](docs/ARCHITECTURE.md) · [Audit and status](docs/AUDIT_AND_STATUS.md) · [Demo and Q&A](docs/DEMO_AND_QA.md)
