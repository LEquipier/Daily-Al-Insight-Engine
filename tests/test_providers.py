from daily_ai_insight.config import REPO_ROOT, load_settings, load_taxonomy
from daily_ai_insight.io import read_jsonl
from daily_ai_insight.models import RawDocument
from daily_ai_insight.normalize import normalize_documents
import pytest

from daily_ai_insight.providers import ExtractionError, ProviderRouter, validate_chinese_payload, validate_evidence


def test_offline_provider_is_valid_and_evidence_grounded() -> None:
    raw = read_jsonl(REPO_ROOT / "tests" / "fixtures" / "raw_sample.jsonl", RawDocument)
    document = normalize_documents(raw[:1], load_taxonomy())[0]
    record, failures = ProviderRouter(load_settings(), offline=True).extract(document)
    assert failures == []
    assert record.provider == "heuristic"
    assert record.validation_status == "heuristic"
    validate_evidence(record, document)
    validate_chinese_payload(record)


def test_non_verbatim_evidence_is_rejected() -> None:
    raw = read_jsonl(REPO_ROOT / "tests" / "fixtures" / "raw_sample.jsonl", RawDocument)
    document = normalize_documents(raw[:1], load_taxonomy())[0]
    record, _ = ProviderRouter(load_settings(), offline=True).extract(document)
    bad_fact = record.key_facts[0].model_copy(
        update={"evidence": [record.key_facts[0].evidence[0].model_copy(update={"quote": "invented quote"})]}
    )
    with pytest.raises(ExtractionError):
        validate_evidence(record.model_copy(update={"key_facts": [bad_fact]}), document)


def test_non_chinese_explanatory_fields_are_rejected() -> None:
    raw = read_jsonl(REPO_ROOT / "tests" / "fixtures" / "raw_sample.jsonl", RawDocument)
    document = normalize_documents(raw[:1], load_taxonomy())[0]
    record, _ = ProviderRouter(load_settings(), offline=True).extract(document)
    invalid = record.model_copy(update={"impact_summary": "English only"})
    with pytest.raises(ExtractionError, match="中文校验失败"):
        validate_chinese_payload(invalid)
