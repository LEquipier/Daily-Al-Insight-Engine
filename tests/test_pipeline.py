from datetime import datetime, timedelta, timezone

from daily_ai_insight.config import REPO_ROOT, load_settings, load_taxonomy
from daily_ai_insight.io import read_jsonl
from daily_ai_insight.models import NormalizedDocument, RawDocument
from daily_ai_insight.normalize import normalize_documents
from daily_ai_insight.pipeline import audit_live_coverage, run_pipeline, select_window_for_extraction


def test_offline_end_to_end_never_requires_api_keys() -> None:
    manifest, report, paths = run_pipeline(load_settings(), offline=True)
    assert manifest.status == "completed"
    assert report.top_events
    assert len(paths) == 3
    assert all(path.exists() for path in paths)
    assert {record.stage for record in manifest.artifacts} >= {
        "collect",
        "normalize",
        "extract",
        "analyze",
        "render_html",
    }


def _window_document(
    base: NormalizedDocument,
    index: int,
    published_at: datetime,
    source_tier: str = "secondary",
    source_kind: str = "rss",
    language: str = "en",
) -> NormalizedDocument:
    return base.model_copy(
        update={
            "document_id": f"window_doc_{index}",
            "source_id": f"source_{index}",
            "source_tier": source_tier,
            "source_kind": source_kind,
            "url": f"https://source-{index}.example/story",
            "canonical_url": f"https://source-{index}.example/story",
            "content_hash": f"hash-{index}",
            "published_at": published_at,
            "published_at_utc": published_at,
            "detected_language": language,
            "is_ai_candidate": True,
            "is_representative": True,
            "usable_characters": 200,
        }
    )


def test_window_expansion_counts_the_same_records_as_extraction() -> None:
    base = normalize_documents(
        read_jsonl(REPO_ROOT / "tests" / "fixtures" / "raw_sample.jsonl", RawDocument), load_taxonomy()
    )[0]
    start = datetime(2026, 7, 21, tzinfo=timezone.utc)
    daily_eligible = [_window_document(base, index, start + timedelta(hours=1)) for index in range(4)]
    daily_attention = [
        _window_document(base, index, start + timedelta(hours=2), source_tier="attention")
        for index in range(4, 10)
    ]
    older_eligible = [
        _window_document(base, index, start - timedelta(days=1)) for index in range(10, 18)
    ]

    selected, daily_count, window_count, expanded = select_window_for_extraction(
        daily_eligible + daily_attention + older_eligible,
        load_settings(),
        start,
        start + timedelta(days=1),
    )

    assert daily_count == 4
    assert window_count == 12
    assert expanded is True
    assert len(selected) == 12
    assert all(item.source_tier != "attention" for item in selected)


def test_live_coverage_warnings_explain_every_missed_target() -> None:
    base = normalize_documents(
        read_jsonl(REPO_ROOT / "tests" / "fixtures" / "raw_sample.jsonl", RawDocument), load_taxonomy()
    )[0]
    published_at = datetime(2026, 7, 21, tzinfo=timezone.utc)
    documents = [
        _window_document(base, index, published_at).model_copy(
            update={
                "url": f"https://dominant.example/story-{index}",
                "canonical_url": f"https://dominant.example/story-{index}",
            }
        )
        for index in range(6)
    ]

    warnings = audit_live_coverage(documents, load_settings())

    assert len(warnings) == 4
    assert any("15-record target" in item for item in warnings)
    assert any("Chinese-language share" in item for item in warnings)
    assert any("source type count" in item for item in warnings)
    assert any("maximum domain share" in item for item in warnings)
