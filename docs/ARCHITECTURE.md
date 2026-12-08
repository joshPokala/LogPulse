# Architecture and decisions

## Data flow
```mermaid
flowchart LR
  RAW[Loghub raw logs] --> BUILD[build.py: parse, train, evaluate] --> ART[(artifacts: JSON models, metrics, demo events)]
  ART --> ING[ingest]
  subgraph LangGraph shared state
  ING -->|events| A1[1 Anomaly]
  ING -->|no data| REP[report]
  A1 -->|alerts| A2[2 Correlation]
  A1 -->|no alerts| A3[3 Prediction]
  A2 --> A3
  A3 -->|incident or elevated risk| A4[4 Recommendation]
  A3 -->|quiet| REP
  A4 --> REP
  end
  REP --> UI[Streamlit dashboard]
  UI <--> A5[5 Advisor graph: route, retrieve, compose]
```
Prediction runs even when nothing is flagged. That is the point of prediction.

## Framework: LangGraph
| Need | LangGraph | CrewAI | AutoGen | Plain Python |
|---|---|---|---|---|
| Deterministic ML nodes with no LLM | native | built around LLM role-play agents | conversation-centred | yes |
| Typed shared state | `TypedDict` + reducers | task outputs | message history | hand-made |
| Conditional routing | explicit edges, visible | possible via flows | via chat control | if statements, not inspectable |
| Trace and graph for judges | graph object we render | logs | transcripts | hand-made |
| Works offline | yes | core use needs an LLM | core use needs an LLM | yes |

Honest note for judges: our pipeline is mostly deterministic. We use LangGraph for explicit state, routing, failure isolation and traceability, not to pretend rules are autonomous LLM agents.

## Agents
| Agent | Input → Output | Tools and logic | Depends on | Failure handling | Independent check |
|---|---|---|---|---|---|
| 1 Anomaly | event rows → `Anomaly[]` | logistic regression on event counts (BGL, HDFS); novelty rule (Hadoop, OpenStack) | ingest | node records error, run marked degraded | held-out precision/recall; parity check |
| 2 Correlation | alerts + events → `Incident[]` | union-find on dataset-specific link rules; KB pattern match | 1 | unlinked alert stays a single-session incident; no match → UNKNOWN | read `correlation_basis` against raw lines |
| 3 Prediction | events up to now → `Prediction[]` | BGL 6h forecaster; HDFS first-k classifier; rules elsewhere | ingest (2 only for IDs) | `insufficient_data`, never an invented score | held-out vs baseline |
| 4 Recommendation | incidents + predictions → `Recommendation[]` | curated knowledge base | 2, 3 | safe fallback: escalate | each action cites a rule id and evidence |
| 5 Advisor | question + state → answer | intent router, read-only tools, optional LLM wording | all | deterministic fallback; rejects LLM numbers not in facts | compare answer with tabs |

## Schemas and state
Contracts are Pydantic models in `schemas.py`: normalised event row, `Anomaly`, `Incident`, `Prediction`, `Recommendation`. Session ML features are built in `features.py`.

The Day 1 notebook did **not** implement the eight-column schema (it kept only session, template and a bad-level flag). The new event row is: scope, dataset, session_id, timestamp, last_timestamp, component, level, event_id, resource_id, message, count, line_no. Missing values stay empty. Labels and split never appear in it.

Shared state (`graph.State`): artifacts, dataset, scope, as_of, n_events, anomalies, incidents, predictions, recommendations, status, trace (appended), errors (appended). Agents communicate only through this state.

## Model choices
**Detector:** your Day 1 results show supervised models far ahead on BGL (PR-AUC 0.90 to 0.92 vs 0.57) and HDFS (1.00 vs 0.76). We take logistic regression over gradient boosting: nearly equal, better BGL F1 (0.79 vs 0.76), per-event contributions give real evidence, and it exports as JSON. The novelty signal is kept beside it because a supervised model cannot recognise failures it never saw. Isolation Forest and the stacked model are dropped at runtime (weaker). Those Day 1 numbers used the old split; the build re-measures.

One model per system, no shared model: event vocabularies do not overlap.

**Scores:** `model_score` is an uncalibrated ranking score. High = at or above the threshold chosen on the validation slice. Medium = above the level that still catches about 90% of validation failures. "Confidence" is the observed share of held-out cases in that band that really failed.

## Prediction definitions
| | BGL forecast | HDFS early classification |
|---|---|---|
| Incident | any alert-tagged line | block labelled Anomaly |
| Observation | previous 24 hours | first k events (k from 6, 8, 10, 12 by validation) |
| Horizon | next 6 hours | before the block's sequence ends (no time estimate) |
| Features | line, warning, fatal, new-template and distinct counts over 1/6/24h, trends, hours since fatal | counts of early events, elapsed time |
| Split | chronological 60/10/30 with a 6h embargo | by first timestamp of each block |
| Baseline | fatal count in last 6h | unseen event in the prefix |
| Leakage guard | features use hours ≤ t (tested); labels never features | only blocks longer than k; later events never read |

The BGL build also reports "onset only" results: hours with no failure in the previous 6h. This is the true early-warning number and may be much lower than the headline.

## Correlation rules (never across datasets)
| System | Link when | Strength |
|---|---|---|
| Hadoop | same application id | strong |
| BGL | alert hours ≤ 2h apart, plus shared node or same event type | moderate (time only: weak) |
| HDFS | shared DataNode IP, ≤ 10 min apart, event mix ≥ 50% similar | moderate |
| OpenStack | none (one VM per session) | single-session |

An incident's strength is the weakest link used. 

**Context enrichment** (`logpulse/context.py`, `context_catalog.json`): each incident gets services, environment and version, and each value names its source. Component names are mapped to services, with roles and dependencies taken from product documentation. Environment comes from the Loghub dataset description, or from the user for uploaded logs. Version comes from the user, or from the log text where it is written (Hadoop JAR names); otherwise it is shown as unknown.

## Other choices
**Streamlit** over Gradio (weaker for multi-tab dashboards) and FastAPI + frontend (too much work for the deadline). **Knowledge base** over free LLM remediation: auditable and offline. **Storage:** flat JSON and CSV; no database needed for replay.
