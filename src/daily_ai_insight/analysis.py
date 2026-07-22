"""Evidence-grounded event clustering, scoring, trend construction, and report assembly."""

import hashlib
import math
import re
from datetime import date, datetime, time, timedelta, timezone
from difflib import SequenceMatcher
from typing import Dict, Iterable, List, Sequence, Set, Tuple
from zoneinfo import ZoneInfo

from .models import (
    Claim,
    ChartPoint,
    DailyReport,
    Entity,
    EventCluster,
    InsightRecord,
    NormalizedDocument,
    ScoreBreakdown,
    SourceCitation,
    Trend,
    VisualizationData,
)


EVENT_IMPACT = {
    "policy_regulation": 85,
    "security_safety": 82,
    "model_release": 80,
    "infrastructure": 78,
    "funding": 72,
    "product_launch": 70,
    "research": 68,
    "partnership": 65,
    "benchmark": 62,
    "business_strategy": 65,
    "other": 50,
}


def _title_similarity(left: str, right: str) -> float:
    normalize = lambda value: re.sub(r"[^a-z0-9\u3400-\u9fff]+", " ", value.lower()).strip()
    return SequenceMatcher(None, normalize(left), normalize(right)).ratio()


def _entity_key(entities: Iterable[Entity]) -> Set[str]:
    return {entity.normalized_name.casefold() for entity in entities if len(entity.normalized_name.strip()) > 1}


def _same_event(
    left: Tuple[NormalizedDocument, InsightRecord], right: Tuple[NormalizedDocument, InsightRecord]
) -> bool:
    left_doc, left_insight = left
    right_doc, right_insight = right
    if left_insight.event_type != right_insight.event_type:
        return False
    similarity = _title_similarity(left_doc.normalized_title, right_doc.normalized_title)
    entity_overlap = _entity_key(left_insight.entities) & _entity_key(right_insight.entities)
    date_close = True
    if left_doc.published_at and right_doc.published_at:
        date_close = abs((left_doc.published_at - right_doc.published_at).total_seconds()) <= 3 * 86400
    return date_close and (similarity >= 0.68 or (bool(entity_overlap) and similarity >= 0.42))


def _authority(documents: Sequence[NormalizedDocument]) -> float:
    weights = {"primary": 100.0, "secondary": 68.0, "attention": 35.0, "mixed": 55.0}
    return max(weights.get(item.source_tier, 50.0) for item in documents)


def _attention(documents: Sequence[NormalizedDocument]) -> float:
    populated = [sum(item.engagement.values()) for item in documents if item.engagement]
    if not populated:
        return 50.0
    raw = max(populated)
    return min(100.0, 20.0 * math.log1p(max(0.0, raw)))


def _recency(documents: Sequence[NormalizedDocument], now: datetime) -> float:
    published = [item.published_at for item in documents if item.published_at]
    if not published:
        return 35.0
    age_hours = max(0.0, (now - max(published)).total_seconds() / 3600)
    return max(0.0, 100.0 - age_hours * 2.0)


def _score(
    documents: Sequence[NormalizedDocument], insights: Sequence[InsightRecord], now: datetime
) -> ScoreBreakdown:
    impact = min(100.0, EVENT_IMPACT[insights[0].event_type] + max(0, len(documents) - 1) * 3)
    relevance = sum(item.relevance_score for item in insights) / len(insights)
    authority = _authority(documents)
    distinct_sources = len({item.source_id for item in documents})
    corroboration = 30.0 if distinct_sources == 1 else (70.0 if distinct_sources == 2 else 100.0)
    recency = _recency(documents, now)
    attention = _attention(documents)
    total = (
        impact * 0.30
        + relevance * 0.25
        + authority * 0.15
        + corroboration * 0.15
        + recency * 0.10
        + attention * 0.05
    )
    return ScoreBreakdown(
        impact=round(impact, 2),
        relevance=round(relevance, 2),
        authority=round(authority, 2),
        corroboration=round(corroboration, 2),
        recency=round(recency, 2),
        attention=round(attention, 2),
        total=round(total, 2),
    )


def _dedupe_strings(values: Iterable[str], limit: int = 12) -> List[str]:
    result: List[str] = []
    seen: Set[str] = set()
    for value in values:
        key = re.sub(r"\s+", " ", value).strip().casefold()
        if key and key not in seen:
            seen.add(key)
            result.append(value.strip())
        if len(result) >= limit:
            break
    return result


def _detect_contradictions(claims: Sequence[Claim]) -> List[str]:
    positive = [claim.statement for claim in claims if not re.search(r"\b(no|not|denied|false)\b|未|不", claim.statement, re.I)]
    negative = [claim.statement for claim in claims if claim.statement not in positive]
    contradictions: List[str] = []
    for left in positive:
        for right in negative:
            if _title_similarity(left, right) >= 0.55:
                contradictions.append(f"Potential conflict: {left} / {right}")
    return contradictions[:4]


def cluster_events(
    documents: Sequence[NormalizedDocument], insights: Sequence[InsightRecord], now: datetime
) -> List[EventCluster]:
    document_map = {item.document_id: item for item in documents}
    pairs = [
        (document_map[item.document_id], item)
        for item in insights
        if item.document_id in document_map and item.is_ai_related
    ]
    groups: List[List[Tuple[NormalizedDocument, InsightRecord]]] = []
    for pair in pairs:
        for group in groups:
            if any(_same_event(pair, member) for member in group):
                group.append(pair)
                break
        else:
            groups.append([pair])

    events: List[EventCluster] = []
    for group in groups:
        group.sort(
            key=lambda pair: (pair[1].relevance_score, pair[0].source_tier == "primary", pair[0].usable_characters),
            reverse=True,
        )
        representative_doc, representative_insight = group[0]
        group_documents = [pair[0] for pair in group]
        group_insights = [pair[1] for pair in group]
        facts = [fact for insight in group_insights for fact in insight.key_facts]
        claims = [claim for insight in group_insights for claim in insight.claims]
        published = [item.published_at_utc for item in group_documents if item.published_at_utc]
        member_ids = [item.document_id for item in group_documents]
        event_seed = "|".join(sorted(member_ids)).encode("utf-8")
        events.append(
            EventCluster(
                event_id="evt_" + hashlib.sha256(event_seed).hexdigest()[:16],
                title=representative_doc.normalized_title,
                event_type=representative_insight.event_type,
                primary_topic=representative_insight.primary_topic,
                time_start=min(published) if published else None,
                time_end=max(published) if published else None,
                member_document_ids=member_ids,
                representative_document_id=representative_doc.document_id,
                source_count=len({item.source_id for item in group_documents}),
                source_type_count=len({item.source_kind for item in group_documents}),
                primary_source_count=len({item.source_id for item in group_documents if item.source_tier == "primary"}),
                entities=list(
                    {
                        entity.normalized_name: entity
                        for insight in group_insights
                        for entity in insight.entities
                    }.values()
                )[:12],
                facts=facts[:12],
                disputed_facts=[claim for claim in claims if claim.claim_type != "fact"][:6],
                contradictions=_detect_contradictions(claims),
                unresolved_questions=(
                    ["The event has one configured source; seek independent confirmation."]
                    if len({item.source_id for item in group_documents}) == 1
                    else []
                ),
                background="Built from validated source metadata and short summaries within the configured reporting window.",
                impact=representative_insight.impact,
                summary=representative_insight.impact_summary,
                risks=_dedupe_strings((risk for insight in group_insights for risk in insight.risks), limit=6),
                opportunities=_dedupe_strings(
                    (opportunity for insight in group_insights for opportunity in insight.opportunities), limit=6
                ),
                score=_score(group_documents, group_insights, now),
                score_explanation=(
                    "impact×30% + relevance×25% + authority×15% + independent corroboration×15% "
                    "+ recency×10% + attention×5%"
                ),
                confidence=round(sum(item.confidence for item in group_insights) / len(group_insights), 3),
            )
        )
    events.sort(key=lambda item: item.score.total, reverse=True)
    return events


def build_trends(events: Sequence[EventCluster]) -> List[Trend]:
    by_topic: Dict[str, List[EventCluster]] = {}
    for event in events:
        by_topic.setdefault(event.primary_topic, []).append(event)
    trends: List[Trend] = []
    for topic, members in sorted(by_topic.items(), key=lambda item: len(item[1]), reverse=True):
        evidence = [claim.evidence[0] for event in members for claim in event.facts if claim.evidence]
        status = "corroborated" if len(members) >= 2 else "weak_signal"
        trends.append(
            Trend(
                name=topic.replace("_", " ").title(),
                status=status,
                event_ids=[item.event_id for item in members],
                evidence=evidence[:6],
                analysis=(
                    f"{len(members)} distinct events contribute to this topic; treat the pattern as "
                    + ("corroborated across events." if status == "corroborated" else "an early signal pending more evidence.")
                ),
            )
        )
    return trends[:8]


def build_report(
    report_date: date,
    timezone_name: str,
    run_id: str,
    documents: Sequence[NormalizedDocument],
    insights: Sequence[InsightRecord],
    data_quality_notes: Sequence[str],
) -> DailyReport:
    now = datetime.now(timezone.utc)
    report_zone = ZoneInfo(timezone_name)
    window_start = datetime.combine(report_date, time.min, tzinfo=report_zone).astimezone(timezone.utc)
    window_end = (datetime.combine(report_date, time.min, tzinfo=report_zone) + timedelta(days=1)).astimezone(timezone.utc)
    events = cluster_events(documents, insights, now)[:10]
    trends = build_trends(events)
    used_document_ids = {document_id for event in events for document_id in event.member_document_ids}
    citation_documents = [item for item in documents if item.document_id in used_document_ids]
    citation_documents.sort(key=lambda item: (item.published_at or datetime.min.replace(tzinfo=timezone.utc)), reverse=True)
    citations = [
        SourceCitation(
            number=index,
            document_id=item.document_id,
            title=item.normalized_title,
            url=item.canonical_url,
            source_name=item.source_name,
            published_at=item.published_at,
        )
        for index, item in enumerate(citation_documents, start=1)
    ]
    corroborated = sum(1 for item in trends if item.status == "corroborated")
    summary = (
        f"The pipeline identified {len(events)} evidence-backed AI events and {corroborated} corroborated topic trends. "
        "Scores prioritize impact and relevance while retaining source authority, corroboration, recency, and attention as separate signals."
    )
    risks = _dedupe_strings((risk for event in events[:5] for risk in event.risks), limit=8)
    opportunities = _dedupe_strings(
        (opportunity for event in events[:5] for opportunity in event.opportunities), limit=8
    )
    topic_counts: Dict[str, int] = {}
    for event in events[:5]:
        topic_counts[event.primary_topic] = topic_counts.get(event.primary_topic, 0) + 1
    return DailyReport(
        report_date=report_date,
        window_start=window_start,
        window_end=window_end,
        timezone=timezone_name,
        generated_at=now,
        pipeline_run_id=run_id,
        executive_summary=summary,
        coverage_summary=(
            f"{len(documents)} normalized records, {len(insights)} validated insight records, "
            f"{len(events)} ranked events, and {len(citations)} cited source records."
        ),
        top_events=events[:5],
        trends=trends,
        risks=risks,
        opportunities=opportunities,
        methodology_notes=[
            "Only configured free news, release, research, community, and manual-input sources are collected.",
            "Articles are represented by metadata and short source-provided summaries; no paywall bypass or bulk full-text copying is used.",
            "Importance = impact 30% + relevance 25% + authority 15% + corroboration 15% + recency 10% + attention 5%.",
            "Risks, opportunities, and trend interpretations are analytical inferences; factual claims retain verbatim evidence spans.",
        ],
        data_quality_notes=_dedupe_strings(data_quality_notes, limit=20),
        citations=citations,
        visualization_data=VisualizationData(
            topic_counts=topic_counts,
            event_points=[
                ChartPoint(
                    event_id=event.event_id,
                    title=event.title,
                    importance=event.score.total,
                    attention=event.score.attention,
                    authority=event.score.authority,
                )
                for event in events[:5]
            ],
        ),
    )
