# LogPulse

Log intelligence and predictive incident management, built for the Bosch AI Hackathon.

LogPulse replays historical logs and shows what is abnormal, which events are related, what may fail, and what to do next.

**Flow:** logs → anomaly detection → correlation → prediction → recommendation → AI Advisor → dashboard

**Built with:** Python, scikit-learn, LangGraph, Pydantic, Streamlit

**Data:** HDFS, BGL, Hadoop and OpenStack logs from [Loghub](https://github.com/logpai/loghub)

## Run

Python 3.10 or newer.

```
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The trained results are in `artifacts/`, so nothing needs retraining.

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
