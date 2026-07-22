from pathlib import Path

from daily_ai_insight.config import REPO_ROOT, load_taxonomy
from daily_ai_insight.io import read_jsonl
from daily_ai_insight.models import RawDocument
from daily_ai_insight.normalize import (
    canonicalize_url,
    clean_text,
    extraction_candidates,
    normalize_documents,
    select_for_extraction,
)


FIXTURE = REPO_ROOT / "tests" / "fixtures" / "raw_sample.jsonl"


def test_canonical_url_removes_tracking_parameters() -> None:
    assert canonicalize_url("https://Example.com/story/?utm_source=x&b=2&a=1#section") == "https://example.com/story?a=1&b=2"


def test_text_cleaning_normalizes_unicode_and_markup() -> None:
    assert clean_text("<p>ＡＩ&nbsp;  模型</p>") == "AI 模型"


def test_filter_dedupe_and_balanced_selection() -> None:
    documents = normalize_documents(read_jsonl(FIXTURE, RawDocument), load_taxonomy())
    duplicate = next(item for item in documents if item.document_id == "doc_fixture_duplicate")
    unrelated = next(item for item in documents if item.document_id == "doc_fixture_unrelated")
    assert duplicate.is_representative is False
    assert duplicate.dedupe_reasons
    assert unrelated.is_ai_candidate is False
    assert all(item.published_at_utc is not None for item in documents)
    selected = select_for_extraction(documents, limit=8, min_chinese_share=0.25, max_domain_share=0.30)
    assert len(selected) == 8
    assert sum(item.detected_language in ("zh", "mixed") for item in selected) >= 2
    assert all(item.source_tier != "attention" for item in extraction_candidates(documents))


def test_fuzzy_title_duplicate_boundary() -> None:
    raw = read_jsonl(FIXTURE, RawDocument)[:1]
    similar = RawDocument.model_validate(
        {
            **raw[0].model_dump(),
            "document_id": "doc_similar",
            "url": "https://different.example.com/openai-model",
            "title": "OpenAI releases a new multimodal AI model for developer",
            "content_hash": "different",
        }
    )
    documents = normalize_documents([raw[0], similar], load_taxonomy())
    assert documents[1].is_representative is False
    assert documents[1].dedupe_reasons == ["fuzzy_title"]
