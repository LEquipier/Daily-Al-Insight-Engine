from datetime import datetime, timezone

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
    assert "Daily AI Insight" in markdown_path.read_text(encoding="utf-8")
    html = html_path.read_text(encoding="utf-8")
    assert "plotly" in html.lower()
    assert "Fixture" in html or "样例" in html


def test_rendering_is_deterministic_and_has_empty_state(tmp_path) -> None:
    report = build_report(datetime.now(timezone.utc).date(), "Asia/Shanghai", "empty", [], [], ["empty fixture"])
    first = render_report(report, tmp_path / "a")
    second = render_report(report, tmp_path / "b")
    assert first[1].read_bytes() == second[1].read_bytes()
    assert first[2].read_bytes() == second[2].read_bytes()
    assert "No validated events" in first[2].read_text(encoding="utf-8")
