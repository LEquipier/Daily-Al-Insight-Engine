from datetime import datetime, timezone

import pytest

from daily_ai_insight.analysis import build_report
from daily_ai_insight.config import REPO_ROOT, load_settings, load_taxonomy
from daily_ai_insight.io import export_schemas, read_jsonl, validate_against_schema
from daily_ai_insight.models import RawDocument
from daily_ai_insight.normalize import normalize_documents, select_for_extraction
from daily_ai_insight.providers import extract_documents
from daily_ai_insight.reporting import render_report


def test_every_stage_validates_and_renders(tmp_path) -> None:
    export_schemas()
    raw = read_jsonl(REPO_ROOT / "tests" / "fixtures" / "raw_sample.jsonl", RawDocument)
    for record in raw:
        validate_against_schema("raw_document", record)
    normalized = normalize_documents(raw, load_taxonomy())
    for record in normalized:
        validate_against_schema("normalized_document", record)
    insights, _ = extract_documents(select_for_extraction(normalized, 20), load_settings(), offline=True)
    for record in insights:
        validate_against_schema("insight_record", record)
    report = build_report(
        datetime.now(timezone.utc).date(), "Asia/Shanghai", "render-test", normalized, insights, []
    )
    validate_against_schema("daily_report", report)
    json_path, markdown_path, html_path = render_report(report, tmp_path)
    assert json_path.exists()
    markdown = markdown_path.read_text(encoding="utf-8")
    assert "AI 舆情分析日报" in markdown
    assert "安全事件" in markdown
    assert "security_safety" not in markdown
    assert all(any("\u3400" <= character <= "\u9fff" for character in event.title) for event in report.top_events)
    html = html_path.read_text(encoding="utf-8")
    assert "plotly" in html.lower()
    assert "Fixture" in html or "样例" in html


def test_rendering_is_deterministic_and_has_empty_state(tmp_path) -> None:
    report = build_report(datetime.now(timezone.utc).date(), "Asia/Shanghai", "empty", [], [], ["空样例"])
    first = render_report(report, tmp_path / "a")
    second = render_report(report, tmp_path / "b")
    assert first[1].read_bytes() == second[1].read_bytes()
    assert first[2].read_bytes() == second[2].read_bytes()
    assert "没有事件同时满足证据与相关度条件" in first[2].read_text(encoding="utf-8")


def test_rendering_rejects_non_chinese_reader_content(tmp_path) -> None:
    report = build_report(datetime.now(timezone.utc).date(), "Asia/Shanghai", "language", [], [], ["空样例"])
    invalid = report.model_copy(update={"executive_summary": "English only"})

    with pytest.raises(ValueError, match="报告中文校验失败"):
        render_report(invalid, tmp_path)
