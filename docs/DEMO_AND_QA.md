# Five-minute demo

Rehearse on real artifacts and take every number from the Validation tab.

| Time | Show | Say |
|---|---|---|
| 0:00 | title | Operators need to know what is wrong, why, and what next |
| 0:30 | Day 1 charts | Four Loghub systems |
| 1:00 | ARCHITECTURE diagram | Five agents, one shared state, LangGraph routing |
| 1:45 | HDFS "Burst of flagged blocks" → Incidents | Linked blocks, shared DataNodes, timeline, evidence |
| 2:30 | HDFS "Flagged early" → Predictions | Judged from the first 12 events; High is right 54% of the time |
| 3:10 | Actions | Hypothesis, verification, approval flag |
| 3:40 | Advisor | "What should I do next?" "How confident are you?" |
| 4:10 | Hadoop "All containers", then Agent workflow | Containers linked by job id |
| 4:40 | limits | BGL forecasting failed; separate datasets; no metrics data |

# Likely questions
**Why LangGraph?** Typed state, visible conditional routes and per-agent traces with deterministic ML nodes, offline.

**Are these really agents?** Each has its own contract, tools, decision and failure behaviour, and routing depends on their outputs. They are mostly not LLM agents, on purpose.

**Why not an LLM for detection?** Millions of lines, need for repeatable scores and low cost. An LLM only rewords verified facts, optionally.

**How is prediction different from detection?** Detection reads the finished session. Prediction reads only what existed beforehand and is scored on what came later.

**How do you avoid leakage?** Chronological split, embargo, thresholds from validation, features from the past only (with a test), no labels in agent inputs.

**Is the score a probability?** No. Confidence is the observed hit rate of that risk band on held-out data.

**Can you find root cause?** No. We give evidence-matched hypotheses and how to verify them.

**Cross-system correlation?** These datasets come from different systems, so linking them would be invented.

**New kinds of failure?** The novelty signal counts never-seen events and unmatched patterns go to escalation. A supervised score alone could miss them.

**Did BGL forecasting work?** No. PR-AUC 0.48 vs 0.45 baseline, so the app does not rate it.

**Why logistic regression?** Close to boosting on Day 1 results, explainable per event, portable.

**Production?** Not claimed. It would need streaming ingestion, drift monitoring, retraining and expert-reviewed runbooks.
