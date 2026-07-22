"""Versioned data contracts shared by every pipeline stage."""

from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


SourceTier = Literal["primary", "secondary", "attention", "mixed"]
EventType = Literal[
    "model_release",
    "product_launch",
    "research",
    "funding",
    "partnership",
    "policy_regulation",
    "security_safety",
    "infrastructure",
    "benchmark",
    "business_strategy",
    "other",
]
Topic = Literal[
    "foundation_models",
    "agents",
    "multimodal",
    "developer_tools",
    "enterprise_ai",
    "chips_compute",
    "robotics",
    "research",
    "policy",
    "safety_security",
    "open_source",
    "consumer_ai",
    "other",
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RawDocument(StrictModel):
    schema_version: str = "1.0.0"
    document_id: str
    source_id: str
    source_name: str
    source_kind: str
    source_tier: SourceTier
    source_language: str = "unknown"
    url: HttpUrl
    title: str = Field(min_length=1)
    summary: str = ""
    authors: List[str] = Field(default_factory=list)
    published_at: Optional[datetime] = None
    collected_at: datetime
    content_type: str = "metadata"
    content_basis: Literal["feed", "api", "manual", "fixture"] = "api"
    raw_metadata: Dict[str, Any] = Field(default_factory=dict)
    engagement: Dict[str, float] = Field(default_factory=dict)
    fetch_status: Literal["ok", "partial", "error"] = "ok"
    rights_note: str = "Metadata and short source-provided summary only."
    content_hash: str


class NormalizedDocument(RawDocument):
    normalized_at: datetime
    published_at_utc: Optional[datetime] = None
    canonical_url: str
    normalized_title: str
    normalized_text: str
    detected_language: Literal["zh", "en", "mixed", "unknown"]
    is_ai_candidate: bool
    filter_reasons: List[str] = Field(default_factory=list)
    duplicate_group_id: Optional[str] = None
    is_representative: bool = True
    dedupe_reasons: List[str] = Field(default_factory=list)
    quality_flags: List[str] = Field(default_factory=list)
    usable_characters: int = 0


class EvidenceSpan(StrictModel):
    source_document_id: str
    quote: str = Field(min_length=1, max_length=500)
    field: Literal["title", "summary", "metadata"] = "summary"


class Claim(StrictModel):
    statement: str = Field(min_length=1)
    claim_type: Literal["fact", "opinion", "inference"]
    confidence: float = Field(ge=0, le=1)
    evidence: List[EvidenceSpan] = Field(default_factory=list)


class Entity(StrictModel):
    name: str = Field(min_length=1)
    entity_type: Literal["company", "model", "product", "person", "organization", "country_region", "other"]
    normalized_name: str = Field(min_length=1)
    role: str


class KeyFact(StrictModel):
    statement: str = Field(min_length=1)
    subject: str = Field(min_length=1)
    predicate: str = Field(min_length=1)
    object: str = Field(min_length=1)
    value: Optional[float] = None
    unit: Optional[str] = None
    confidence: float = Field(ge=0, le=1)
    evidence: List[EvidenceSpan] = Field(default_factory=list)


class ImpactAssessment(StrictModel):
    technical: str
    application: str
    policy: str
    capital: str


class InsightPayload(StrictModel):
    is_ai_related: bool
    relevance_score: int = Field(ge=0, le=100)
    relevance_reason: str
    event_type: EventType
    primary_topic: Topic
    secondary_topics: List[Topic] = Field(default_factory=list, max_length=4)
    entities: List[Entity] = Field(default_factory=list)
    key_facts: List[KeyFact] = Field(default_factory=list)
    claims: List[Claim] = Field(default_factory=list)
    impact: ImpactAssessment
    impact_summary: str
    risks: List[str] = Field(default_factory=list)
    opportunities: List[str] = Field(default_factory=list)
    time_horizon: Literal["immediate", "near_term", "long_term", "unclear"]
    geographic_scope: List[str] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)


class InsightRecord(InsightPayload):
    schema_version: str = "1.0.0"
    document_id: str
    extracted_at: datetime
    provider: str
    model: str
    prompt_version: str = "extract_v2_zh"
    validation_status: Literal["valid", "repaired", "heuristic"]
    quality_flags: List[str] = Field(default_factory=list)
    provider_usage: Dict[str, int] = Field(default_factory=dict)


class ScoreBreakdown(StrictModel):
    impact: float = Field(ge=0, le=100)
    relevance: float = Field(ge=0, le=100)
    authority: float = Field(ge=0, le=100)
    corroboration: float = Field(ge=0, le=100)
    recency: float = Field(ge=0, le=100)
    attention: float = Field(ge=0, le=100)
    total: float = Field(ge=0, le=100)


class EventCluster(StrictModel):
    schema_version: str = "1.0.0"
    event_id: str
    title: str
    event_type: EventType
    primary_topic: Topic
    time_start: Optional[datetime] = None
    time_end: Optional[datetime] = None
    member_document_ids: List[str]
    representative_document_id: str
    source_count: int = Field(ge=1)
    source_type_count: int = Field(ge=1)
    primary_source_count: int = Field(ge=0)
    entities: List[Entity] = Field(default_factory=list)
    facts: List[KeyFact] = Field(default_factory=list)
    disputed_facts: List[Claim] = Field(default_factory=list)
    contradictions: List[str] = Field(default_factory=list)
    unresolved_questions: List[str] = Field(default_factory=list)
    background: str
    impact: ImpactAssessment
    summary: str
    risks: List[str] = Field(default_factory=list)
    opportunities: List[str] = Field(default_factory=list)
    score: ScoreBreakdown
    score_explanation: str
    confidence: float = Field(ge=0, le=1)


class Trend(StrictModel):
    name: str
    status: Literal["corroborated", "weak_signal"]
    event_ids: List[str]
    evidence: List[EvidenceSpan] = Field(default_factory=list)
    analysis: str


class SourceCitation(StrictModel):
    number: int = Field(ge=1)
    document_id: str
    title: str
    url: HttpUrl
    source_name: str
    published_at: Optional[datetime] = None


class ChartPoint(StrictModel):
    event_id: str
    title: str
    importance: float = Field(ge=0, le=100)
    attention: float = Field(ge=0, le=100)
    authority: float = Field(ge=0, le=100)


class VisualizationData(StrictModel):
    topic_counts: Dict[str, int] = Field(default_factory=dict)
    event_points: List[ChartPoint] = Field(default_factory=list)


class DailyReport(StrictModel):
    schema_version: str = "1.0.0"
    report_date: date
    window_start: datetime
    window_end: datetime
    timezone: str
    generated_at: datetime
    pipeline_run_id: str
    executive_summary: str
    coverage_summary: str
    top_events: List[EventCluster]
    trends: List[Trend]
    risks: List[str]
    opportunities: List[str]
    methodology_notes: List[str]
    data_quality_notes: List[str]
    citations: List[SourceCitation]
    visualization_data: VisualizationData


class StageArtifact(StrictModel):
    stage: str
    path: str
    record_count: int = Field(ge=0)
    sha256: str


class ExtractionFailure(StrictModel):
    schema_version: str = "1.0.0"
    document_id: str
    failed_at: datetime
    reason: str
    provider_errors: List[str] = Field(default_factory=list)


class RunManifest(StrictModel):
    schema_version: str = "1.0.0"
    run_id: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    status: Literal["running", "completed", "failed"]
    offline: bool
    provider_order: List[str]
    prompt_version: str
    reporting_window_start: Optional[datetime] = None
    reporting_window_end: Optional[datetime] = None
    configuration_sha256: str = ""
    schema_versions: Dict[str, str] = Field(default_factory=dict)
    usage: Dict[str, int] = Field(default_factory=dict)
    source_stats: Dict[str, int] = Field(default_factory=dict)
    stage_counts: Dict[str, int] = Field(default_factory=dict)
    degraded_mode: bool = False
    expanded_window: bool = False
    artifacts: List[StageArtifact] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)


SCHEMA_MODELS = {
    "raw_document": RawDocument,
    "normalized_document": NormalizedDocument,
    "insight_record": InsightRecord,
    "event_cluster": EventCluster,
    "extraction_failure": ExtractionFailure,
    "daily_report": DailyReport,
    "run_manifest": RunManifest,
}
