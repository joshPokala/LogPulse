"""Data contracts between agents. Evaluation-only fields (labels, split) are NOT part of any of them."""
from typing import Literal, Optional
from pydantic import BaseModel, Field

# Normalised event row (columns of artifacts/<dataset>/events.csv.gz). Missing values stay empty.
EVENT_COLUMNS = ["scope", "dataset", "session_id", "timestamp", "last_timestamp", "component",
                 "level", "event_id", "resource_id", "message", "count", "line_no"]

class Evidence(BaseModel):
    ref: str                      # dataset:session:line_no
    event_id: str
    message: str
    count: int
    weight: float                 # contribution to the model score (or rarity for heuristics)
    never_seen: bool = False

class Anomaly(BaseModel):
    dataset: str
    session_id: str
    start: Optional[str] = None
    end: Optional[str] = None
    total_logs: int
    unique_events: int
    bad_level_ratio: Optional[float] = None    # None = the source has no severity, not "no errors"
    never_seen_events: int
    novelty_score: float
    model_score: float                         # uncalibrated ranking score, NOT a failure probability
    risk_percentile: float                     # position among training-period sessions
    threshold: float
    alert: bool
    risk_level: Literal["High", "Medium", "Low"]
    model_id: str
    volume_note: str
    evidence: list[Evidence] = Field(default_factory=list)

class TimelineItem(BaseModel):
    timestamp: Optional[str]
    session_id: str
    component: str
    level: str
    message: str
    count: int
    ref: str

class ContextItem(BaseModel):
    field: str
    value: str
    source: str                   # logs / catalog document / user provided / unknown

class ServiceContext(BaseModel):
    service: str
    role: str
    depends_on: str               # from product documentation, not observed in the logs
    components: list[str]

class Incident(BaseModel):
    incident_id: str
    dataset: str
    sessions: list[str]
    components: list[str]
    resources: list[str]
    start: Optional[str]
    end: Optional[str]
    timeline: list[TimelineItem]
    correlation_strength: Literal["strong", "moderate", "weak", "single-session"]
    correlation_basis: list[str]
    pattern: str
    pattern_ids: list[str]
    hypotheses: list[str]
    evidence: list[Evidence]
    context: list[ContextItem]
    services: list[ServiceContext]
    missing_context: list[str]
    max_score: float

class Prediction(BaseModel):
    prediction_id: str
    dataset: str
    resource: str
    incident_id: Optional[str] = None
    kind: Literal["validated_forecast", "early_session_classification",
                  "experimental_model", "heuristic", "insufficient_data"]
    failure_type: str
    horizon: str
    as_of: Optional[str]
    risk_score: Optional[float]
    risk_level: Literal["High", "Medium", "Low", "Unknown"]
    confidence: str               # observed held-out hit rate for this risk level, or why unknown
    factors: list[str]
    evidence: list[str]
    evidence_refs: list[str] = Field(default_factory=list)  # log line behind each evidence entry
    model_id: str

class Recommendation(BaseModel):
    recommendation_id: str
    incident_id: str
    action: str
    priority: Literal["P1", "P2", "P3"]
    reason: str
    confirmed_facts: list[str]
    suspected_cause: str
    evidence_refs: list[str]
    expected_benefit: str
    evidence_strength: Literal["strong", "moderate", "weak"]
    operational_risk: str
    verification: str
    needs_human_approval: bool
    expected_recovery_time: str = "unknown (not measurable from these logs)"
    source: str                   # knowledge-base rule id
