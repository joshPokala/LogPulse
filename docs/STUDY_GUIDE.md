# LogPulse study guide

Read this once from top to bottom and you can explain the whole project.

## 1. The problem

Machines write millions of log lines. Somewhere inside are signs that something is failing, but nobody can read them all. An operator needs four answers: what is wrong, what is connected to it, what may fail, and what to do.

Think of a hospital. One person spots an unusual reading, another connects it with other symptoms, another judges what may happen next, another suggests treatment, and a doctor explains it all to you. LogPulse works the same way with five agents.

## 2. The data

| System | What it is | One "session" means | Lines | Sessions |
|---|---|---|---|---|
| HDFS | distributed file storage | one data block | 11,175,629 | 575,061 |
| BGL | BlueGene/L supercomputer | one hour | 4,713,493 | 3,619 |
| Hadoop | distributed jobs | one container log | 393,433 | 978 |
| OpenStack | cloud virtual machines | one VM | 51,553 | 2,069 |

A session is the unit we judge. These are four unrelated historical systems, so we never link events from one to another.

## 3. What was done on Day 1

We parsed the logs, turned each message into a template (numbers and IDs replaced by `<*>`), counted templates per session, and compared rules, Isolation Forest, a combined "AI agent", logistic regression and gradient boosting.

Before building on it, we found problems and fixed them.

| Problem | Fix |
|---|---|
| The exported CSV held only the older, weaker model | the chosen model is now saved and used |
| HDFS "time split" was only the file's row order | blocks are ordered by their first timestamp |
| Test data influenced scores and thresholds | thresholds come from a separate validation part |
| Hadoop session names contained the failure type | removed, because it gave away the answer |
| "Evidence" showed the most frequent events | it now shows the events that pushed the score up |

The full list is in `AUDIT_AND_STATUS.md`.

## 4. How the data is split

For HDFS and BGL the first 60% in time is used for training, the next 10% to choose thresholds, and the last 30% for testing. The model never learns from the test part. This is like studying old exam papers and being tested on a new one.

Hadoop is split by cluster run (about 70/30). OpenStack is split randomly (about 70/30).

## 5. The two phases

**Build (done once, on Kaggle).** `logpulse/build.py` reads the full logs, trains the models, measures them, picks demo examples and saves everything in `artifacts/`.

**Run (the app).** It loads `artifacts/` and runs the agents live on the demo examples. It does not retrain and does not need the full logs. The totals on the Overview tab come from the build.

## 6. The five agents

### Agent 1: Anomaly detection
**Question:** is this session abnormal?

For HDFS and BGL it uses **logistic regression**. Every event type has a learned weight. The weighted counts are added and turned into a score from 0 to 1. Above the threshold means an alert. The score is for ranking and is not a real probability.

It also counts **never-seen events**, meaning events absent from normal training data.

For Hadoop and OpenStack there is too little reliable labelled data, so it uses only a **novelty rule**: how rare is the rarest event?

**Output:** score, alert or not, risk level, and the evidence lines.

### Agent 2: Correlation
**Question:** which alerts belong to the same problem?

| System | Two alerts are linked when |
|---|---|
| Hadoop | they belong to the same job (strong) |
| HDFS | they share a DataNode IP, start within 10 minutes and have similar events |
| BGL | they are within 2 hours, ideally with the same node or event type |
| OpenStack | not linked |

**Output:** an incident with an ID, its sessions, a timeline, the strength of the link, a suspected pattern and what information is missing. Correlation does not prove cause.

### Agent 3: Prediction
**Question:** what may go wrong, judged only from what was known earlier?

| System | Method | Outcome |
|---|---|---|
| HDFS | looks at only the first 12 events of a block | works modestly |
| BGL | looks at the past 24 hours to forecast the next 6 | failed, shown as "not rated" |
| Hadoop, OpenStack | counts warnings and retries | a rule, not validated |

Detection is like reading a finished report. Prediction is like judging from the first page.

### Agent 4: Recommendation
**Question:** what should the operator do?

It matches the evidence text against a rulebook (`logpulse/knowledge.py`). Each action has a priority, reason, expected benefit, risk, a way to verify it and whether a human must approve. If no rule matches, it says the cause is unknown and asks to escalate. It never runs any command. The rules are engineering suggestions that no system expert has reviewed.

### Agent 5: AI Advisor
**Question:** answers yours.

It matches keywords in your question to a topic, fetches the facts from the other agents' results and shows them. It is not a free chatbot and **no language model is used yet**. There is an optional hook to let a model such as Llama reword the answer; it has not been tested.

## 7. How the agents work together

**LangGraph** runs agents 1 to 4 as steps in a graph. They share one "case file" called the state. Each reads it and adds its results.

```
ingest → anomaly → correlation → prediction → recommendation → report
```

The path changes with the situation. No data goes straight to the report. No alerts skips correlation. No incident and no raised risk skips recommendation. If one agent crashes, the error is recorded and the run is marked degraded.

The Advisor is a small separate graph: route the question, fetch facts, write the answer.

## 8. What the dashboard shows

On the left you choose a **System** and a **Scenario** (a prepared example from the test data), then **Run agents**.

| Tab | What you see | What to say |
|---|---|---|
| Overview | lines, sessions, flagged count, risk chart, all four systems, sessions in this replay | the size of the problem |
| Incidents | grouped alerts, why they are linked, components, timeline, evidence | what is connected |
| Predictions | risk level, method, time horizon, confidence, factors | what may happen |
| Actions | prioritised steps with benefit, risk and verification | what to do |
| Advisor | question buttons and a chat box | explain it simply |
| Agent workflow | which agents ran, time taken, graph, shared state | proof of the multi-agent design |
| Validation | test metrics against simple baselines | why to trust it, and where not to |

"Reveal what actually happened" on the Predictions tab shows the true labels. The agents never see them.

The examples were picked using the true labels so that successes and failures can both be shown. The metrics cover the whole test set.

**Your own logs.** Under **Input**, choose "My own logs", pick the matching system, then paste or upload raw log lines and press **Analyse**. The same agents run on them with the saved models. Try the files in `examples/`. It is not live monitoring and it does not retrain. Lines must match one of the four formats, and a cut-off session can be misjudged.

## 9. Results

**Precision:** of the alarms raised, how many were real. **Recall:** of the real failures, how many were caught. **PR-AUC:** how well failures are ranked above normal cases; compare it with the share of failures, which is what guessing gets.

| Model | Precision | Recall | PR-AUC | Meaning |
|---|---|---|---|---|
| HDFS detection | 0.998 | 0.996 | 0.998 | excellent, on finished blocks |
| BGL detection | 0.95 | 0.70 | 0.93 | good; a simple severity rule is close on F1 (0.79 vs 0.81) |
| Hadoop detection | 0.96 | 0.15 | 0.89 | no real skill, since 88% are failures anyway |
| OpenStack detection | 0.00 | 0.00 | 0.003 | cannot detect (2 failures in test) |
| HDFS early prediction | 0.54 | 0.18 | 0.20 (baseline 0.11) | modest but real |
| BGL forecast | 0.42 | 0.92 | 0.48 (baseline 0.45) | no better than guessing |

HDFS early prediction applies only to blocks longer than 12 events, which covers 60% of failed test blocks.

Two display rules were added after seeing the results: a risk level counts as a warning only if it is right at least twice as often as average, and a model that fails its baseline is not rated.

## 10. Why these choices

| Choice | Why | Not chosen |
|---|---|---|
| Logistic regression | accurate here, fast, shows which events caused the score, saved as plain JSON | gradient boosting (harder to explain), deep learning (not needed) |
| LangGraph | shared state, visible routing, works without an LLM | CrewAI and AutoGen (built around LLM conversations) |
| Rulebook for actions | traceable and safe | free LLM advice, which can invent things |
| Streamlit | a dashboard in pure Python | FastAPI with a frontend (too much work) |
| Pydantic | fixed shapes for what agents exchange | loose dictionaries |

## 11. Where the code is

| File | Purpose |
|---|---|
| `app.py` | the dashboard |
| `logpulse/graph.py` | the LangGraph workflow |
| `logpulse/agents/` | one file per agent |
| `logpulse/build.py` | training and export |
| `logpulse/parsing.py` | reads the four log formats |
| `logpulse/features.py`, `models.py` | model inputs and maths |
| `logpulse/knowledge.py` | the rulebook |
| `logpulse/schemas.py`, `config.py` | data shapes and settings |
| `artifacts/` | trained models, metrics, demo events |
| `tests/` | automated tests with made-up data |
| `notebooks/` | the Day 1 notebook |

## 12. Rebuilding (only if training changes)

Upload the project as a zip to Kaggle as a dataset, import `kaggle_build.ipynb`, attach that dataset and Loghub, and run all. Download `logpulse_artifacts.zip` and replace the `artifacts/` folder.

## 13. Limits and next steps

Limits: historical replay only, no CPU, memory or latency data, no time-to-failure, no link between systems, no proven root cause.

Next: add Llama to the Advisor, have someone review the rulebook, make slides. Later: a better BGL forecast, an evidence graph, free-form log questions.

## 14. Thirty-second summary

"LogPulse replays real system logs. Five agents detect abnormal sessions, group related ones into incidents, judge risk from early events, suggest safe actions and answer questions. LangGraph coordinates them. Detection is strong on HDFS and BGL, early prediction on HDFS is modest, and our BGL forecast did not work, so we do not claim it."
