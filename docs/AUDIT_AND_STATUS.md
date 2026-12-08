# Day 1 audit, requirement mapping and status

## Audit of the Day 1 notebook
| Finding | Impact | Fix |
|---|---|---|
| `anomalies_all.csv` is written in cell 20, before the improved models in cell 21; those models were never saved | Day 2 would silently use the weaker v1 output | build.py trains and saves the chosen model; the old CSV is not consumed |
| HDFS "time" split is the row order of `Event_traces.csv` | not shown to be chronological | order blocks by first timestamp in HDFS.log |
| Pattern score min-max, risk percentile and alert quantile are computed over train and test together | test information leaks into scores | thresholds from validation, percentiles from training only |
| `risk` is a percentile rank | not a failure probability | renamed and documented |
| Supervised thresholds picked on in-sample training predictions | optimistic | separate validation slice |
| Stacked model trains on base signals fitted on the same rows | mild optimism | stacked model not used |
| Early-warning lift uses all labels including test, on completed sessions | shows co-occurrence, not pre-failure warning | not used as input; real early warning is evaluated separately |
| HDFS level hard-coded to INFO | "0% errors" is false | severity unused for HDFS training; unknown stays empty |
| Evidence lists the most frequent events | not the reason for the alert | rank by model contribution |
| Hadoop session id contains the failure type (the label) | leaks into evidence and UI | removed from the id |
| HDFS template names not loaded (output shows bare E-codes) | evidence unreadable | read `HDFS.log_templates.csv`, else learn the mapping |
| Class imbalance (`class_weight="balanced"`) and dense GB matrix | acceptable at this size | no change needed |

HDFS PR-AUC of 1.00 is for classifying **finished** blocks. Do not call it prediction.

## Real results (full Loghub build, held-out test data)
| Model | Precision | Recall | PR-AUC | Verdict |
|---|---|---|---|---|
| HDFS detector (finished blocks) | 0.998 | 0.996 | 0.998 | strong |
| BGL detector | 0.95 | 0.70 | 0.93 | good; severity rule F1 is close (0.79 vs 0.81) |
| Hadoop detector | 0.96 | 0.15 | 0.89 (base rate 0.88) | no real skill |
| OpenStack detector | 0.00 | 0.00 | 0.003 | cannot detect |
| HDFS early, first 12 events | 0.54 | 0.18 | 0.20 (baseline 0.11) | modest, real |
| BGL 6h forecast | 0.42 | 0.92 | 0.48 (baseline 0.45) | failed |

HDFS early covers only blocks longer than 12 events (60% of failed test blocks).

Display rules added after seeing these results: a risk level is shown as a warning only if its held-out hit rate is at least twice the overall rate (this removes HDFS "Medium", right about 1% of the time), and a model that fails its baseline is "not rated". These are presentation filters chosen after looking at test data; metrics above are unchanged. Live-vs-training parity was checked for detectors, not for the HDFS early classifier.

## Bosch requirement mapping
| Requirement | Where | State |
|---|---|---|
| Correlate across services and time | `agents/correlation.py` | done, within each system |
| Enrich with context | `context.py`, Incidents tab | done: service and environment from a catalog; version from logs (Hadoop) or user input, else unknown |
| Event timeline | Incidents tab | done |
| Predict incidents | `agents/prediction.py` | HDFS early prediction works modestly; BGL forecast failed |
| High / Medium / Low risk | all outputs | done |
| Recommendations with benefit and confidence | `agents/recommendation.py` | done; recovery time "unknown" |
| Advisor with evidence | `agents/advisor.py` | done (intent-based, not free-form) |
| Multi-agent workflow | `graph.py`, Agent workflow tab | done |
| Dashboard | `app.py` | done |
| ≤ 5 minute presentation | `DEMO_AND_QA.md` | script ready, slides not made |

## Verification state
**Verified:** automated tests; full-data build on Kaggle; detector live-vs-training parity; dashboard scenarios on the real artifacts render without errors.

**Not verified:** the optional LLM call; knowledge-base actions by a system expert.

## Limitations
Separate historical systems, so no cross-system incidents. No CPU, memory or latency metrics. No time-to-failure. Forecast says "an alert event", not which kind. Hadoop and OpenStack are heuristic only. Knowledge-base actions are our own engineering suggestions and have not been reviewed by system experts. Demo scenarios are curated from the test period using labels, including false alarms and misses; headline metrics cover the whole test set.

## Validation and suggested test cases
1. Known failure: BGL and HDFS `known_failure`; use "Reveal what actually happened".
2. Normal spike: `normal_spike` should show healthy and skip correlation.
3. Early prediction: HDFS `early_warning`; judged from the first 12 events.
4. Honest failure: `false_alarm` and HDFS `missed`.
5. Unknown incident: an evidence line matching no rule gives the UNKNOWN escalate action.
6. Recommendation review: have a teammate score 10 actions for "specific, safe, verifiable".
7. Correlation review: for 3 incidents confirm the shared node or IP in the raw lines.

## Next steps and stretch goals
First: add the Llama advisor wording, review knowledge-base matches, make slides. Then: tune horizon (1, 6, 24h), nicer risk charts. Stretch: evidence graph, time-to-failure, free-form log queries, service health view.
