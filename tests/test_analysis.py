from datetime import datetime, timezone

from daily_ai_insight.analysis import build_report, cluster_events
from daily_ai_insight.config import REPO_ROOT, load_settings, load_taxonomy
from daily_ai_insight.io import read_jsonl
from daily_ai_insight.models import RawDocument
from daily_ai_insight.normalize import normalize_documents, select_for_extraction
from daily_ai_insight.providers import extract_documents


def _artifacts():
    raw = read_jsonl(REPO_ROOT / "tests" / "fixtures" / "raw_sample.jsonl", RawDocument)
    documents = normalize_documents(raw, load_taxonomy())
    selected = select_for_extraction(documents, limit=20)
    insights, errors = extract_documents(selected, load_settings(), offline=True)
    return documents, insights, errors


def test_events_have_explicit_bounded_scores() -> None:
    documents, insights, _ = _artifacts()
    events = cluster_events(documents, insights, datetime.now(timezone.utc))
    assert events
    assert all(0 <= event.score.total <= 100 for event in events)
    assert all(event.score.attention >= 50 for event in events if not any(doc.engagement for doc in documents if doc.document_id in event.member_document_ids))
    assert events == sorted(events, key=lambda event: event.score.total, reverse=True)


def test_report_citations_resolve() -> None:
    documents, insights, errors = _artifacts()
    report = build_report(
        datetime.now(timezone.utc).date(), "Asia/Shanghai", "test-run", documents, insights, errors
    )
    citation_ids = {item.document_id for item in report.citations}
    assert report.top_events
    assert all(event.representative_document_id in citation_ids for event in report.top_events)
    assert all(fact.evidence for event in report.top_events for fact in event.facts)
    point_by_event = {point.event_id: point for point in report.visualization_data.event_points}
    assert all(point_by_event[event.event_id].importance == event.score.total for event in report.top_events)
