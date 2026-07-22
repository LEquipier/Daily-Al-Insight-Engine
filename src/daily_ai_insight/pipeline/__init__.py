"""Orchestration for durable, independently replayable pipeline stages."""

import hashlib
import json
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional, Sequence, Tuple
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from ..analysis import build_report
from ..collectors import collect_all
from ..config import REPO_ROOT, Settings, load_sources, load_taxonomy
from ..io import export_schemas, read_jsonl, sha256_file, validate_against_schema, write_json, write_jsonl
from ..models import (
    DailyReport,
    ExtractionFailure,
    InsightRecord,
    NormalizedDocument,
    RawDocument,
    RunManifest,
    StageArtifact,
)
from ..normalize import extraction_candidates, normalize_documents, select_for_extraction
from ..providers import extract_documents
from ..reporting import render_report


MIN_DAILY_ELIGIBLE_RECORDS = 10
TARGET_LIVE_RECORDS = 15
TARGET_SOURCE_TYPES = 3


def _run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ_") + uuid.uuid4().hex[:8]


def _relative(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _artifact(stage: str, path: Path, count: int) -> StageArtifact:
    return StageArtifact(stage=stage, path=_relative(path), record_count=count, sha256=sha256_file(path))


def _configuration_hash(settings: Settings) -> str:
    safe_settings = settings.model_dump(exclude={"openai_api_key", "deepseek_api_key"})
    payload = json.dumps(safe_settings, ensure_ascii=False, sort_keys=True).encode("utf-8")
    payload += (REPO_ROOT / "config" / "sources.yaml").read_bytes()
    payload += (REPO_ROOT / "config" / "taxonomy.yaml").read_bytes()
    return hashlib.sha256(payload).hexdigest()


def collect_stage(settings: Settings) -> Tuple[List[RawDocument], List[str]]:
    return collect_all(load_sources(), settings)


def normalize_stage(documents: Sequence[RawDocument]) -> List[NormalizedDocument]:
    return normalize_documents(documents, load_taxonomy())


def extract_stage(
    documents: Sequence[NormalizedDocument], settings: Settings, offline: bool
) -> Tuple[List[InsightRecord], List[str]]:
    selected = select_for_extraction(
        documents,
        limit=settings.max_extraction_documents,
        min_chinese_share=settings.min_chinese_share,
        max_domain_share=settings.max_domain_share,
    )
    return extract_documents(selected, settings, offline=offline)


def select_window_for_extraction(
    documents: Sequence[NormalizedDocument],
    settings: Settings,
    window_start: datetime,
    window_end: datetime,
) -> Tuple[List[NormalizedDocument], int, int, bool]:
    """Select a reporting window using the same eligibility gate as extraction."""

    daily_documents = [
        item for item in documents if item.published_at_utc and window_start <= item.published_at_utc < window_end
    ]
    daily_eligible_count = len(extraction_candidates(daily_documents))
    expansion_threshold = min(MIN_DAILY_ELIGIBLE_RECORDS, settings.max_extraction_documents)
    expanded = daily_eligible_count < expansion_threshold
    if expanded:
        expanded_start = window_start - timedelta(days=2)
        window_documents = [
            item
            for item in documents
            if item.published_at_utc and expanded_start <= item.published_at_utc < window_end
        ]
    else:
        window_documents = daily_documents
    window_eligible_count = len(extraction_candidates(window_documents))
    selected = select_for_extraction(
        window_documents,
        limit=settings.max_extraction_documents,
        min_chinese_share=settings.min_chinese_share,
        max_domain_share=settings.max_domain_share,
    )
    return selected, daily_eligible_count, window_eligible_count, expanded


def audit_live_coverage(documents: Sequence[NormalizedDocument], settings: Settings) -> List[str]:
    """Return explicit warnings for live-output coverage targets that were missed."""

    warnings: List[str] = []
    count = len(documents)
    record_target = min(TARGET_LIVE_RECORDS, settings.max_extraction_documents)
    if count < record_target:
        warnings.append(
            f"Coverage warning: {count} validated AI-related records are below the {record_target}-record target."
        )

    chinese_count = sum(item.detected_language in ("zh", "mixed") for item in documents)
    chinese_share = chinese_count / count if count else 0.0
    if chinese_share < settings.min_chinese_share:
        warnings.append(
            f"Coverage warning: Chinese-language share is {chinese_share:.1%}, below the configured "
            f"{settings.min_chinese_share:.1%} target."
        )

    source_type_count = len({item.source_kind for item in documents})
    if source_type_count < TARGET_SOURCE_TYPES:
        warnings.append(
            f"Coverage warning: source type count is {source_type_count}, below the {TARGET_SOURCE_TYPES}-type target."
        )

    domain_counts: dict[str, int] = {}
    for item in documents:
        domain = urlsplit(item.canonical_url).hostname or "unknown"
        domain_counts[domain] = domain_counts.get(domain, 0) + 1
    if domain_counts and count:
        max_domain, max_count = max(domain_counts.items(), key=lambda item: (item[1], item[0]))
        max_share = max_count / count
        if max_share > settings.max_domain_share:
            warnings.append(
                f"Coverage warning: maximum domain share is {max_share:.1%} ({max_domain}), above the configured "
                f"{settings.max_domain_share:.1%} cap."
            )
    return warnings


def run_pipeline(
    settings: Settings,
    offline: bool = False,
    raw_input: Optional[Path] = None,
    requested_date: Optional[date] = None,
) -> Tuple[RunManifest, DailyReport, Tuple[Path, Path, Path]]:
    export_schemas()
    run_id = _run_id()
    report_zone = ZoneInfo(settings.report_timezone)
    effective_date = requested_date or datetime.now(report_zone).date()
    window_start = datetime.combine(effective_date, datetime.min.time(), tzinfo=report_zone).astimezone(timezone.utc)
    window_end = datetime.combine(
        effective_date + timedelta(days=1), datetime.min.time(), tzinfo=report_zone
    ).astimezone(timezone.utc)
    manifest = RunManifest(
        run_id=run_id,
        started_at=datetime.now(timezone.utc),
        status="running",
        offline=offline,
        provider_order=["heuristic"] if offline else settings.llm_provider_order,
        prompt_version="extract_v1",
        reporting_window_start=window_start,
        reporting_window_end=window_end,
        configuration_sha256=_configuration_hash(settings),
        schema_versions={name: "1.0.0" for name in (
            "raw_document", "normalized_document", "insight_record", "extraction_failure", "event_cluster", "daily_report", "run_manifest"
        )},
    )
    manifest_path = REPO_ROOT / "data" / "reports" / f"{run_id}.manifest.json"
    write_json(manifest_path, manifest)
    errors: List[str] = []
    try:
        if raw_input is not None:
            raw_documents = read_jsonl(raw_input, RawDocument)
            manifest.source_stats = {
                "configured": len(load_sources()),
                "attempted": 0,
                "succeeded": 0,
                "failed": 0,
                "imported_artifacts": 1,
                "records": len(raw_documents),
            }
        elif offline:
            fixture = REPO_ROOT / "tests" / "fixtures" / "raw_sample.jsonl"
            raw_documents = read_jsonl(fixture, RawDocument) if fixture.exists() else []
            if not raw_documents:
                errors.append("Offline fixture was empty; report will contain no events.")
            manifest.source_stats = {
                "configured": len(load_sources()),
                "attempted": 0,
                "succeeded": 0,
                "failed": 0,
                "imported_artifacts": 1,
                "records": len(raw_documents),
            }
        else:
            raw_documents, collection_errors = collect_stage(settings)
            errors.extend(collection_errors)
            configured_sources = len(load_sources())
            failed_sources = len({item.split(":", 1)[0] for item in collection_errors})
            manifest.source_stats = {
                "configured": configured_sources,
                "attempted": configured_sources,
                "succeeded": configured_sources - failed_sources,
                "failed": failed_sources,
                "imported_artifacts": 0,
                "records": len(raw_documents),
            }
        for item in raw_documents:
            validate_against_schema("raw_document", item)
        raw_path = REPO_ROOT / "data" / "raw" / f"{run_id}.jsonl"
        write_jsonl(raw_path, raw_documents)
        manifest.artifacts.append(_artifact("collect", raw_path, len(raw_documents)))
        manifest.stage_counts["collect"] = len(raw_documents)

        normalized = normalize_stage(raw_documents)
        for item in normalized:
            validate_against_schema("normalized_document", item)
        normalized_path = REPO_ROOT / "data" / "normalized" / f"{run_id}.jsonl"
        write_jsonl(normalized_path, normalized)
        manifest.artifacts.append(_artifact("normalize", normalized_path, len(normalized)))
        manifest.stage_counts["normalize"] = len(normalized)

        selected_documents, daily_eligible_count, window_eligible_count, expanded = select_window_for_extraction(
            normalized, settings, window_start, window_end
        )
        manifest.expanded_window = expanded
        manifest.stage_counts["eligible_daily"] = daily_eligible_count
        manifest.stage_counts["eligible_window"] = window_eligible_count
        manifest.stage_counts["selected_for_extraction"] = len(selected_documents)
        insights, extraction_errors = extract_documents(selected_documents, settings, offline=offline)
        errors.extend(extraction_errors)
        for item in insights:
            validate_against_schema("insight_record", item)
        insight_path = REPO_ROOT / "data" / "structured" / f"{run_id}.jsonl"
        write_jsonl(insight_path, insights)
        manifest.artifacts.append(_artifact("extract", insight_path, len(insights)))
        manifest.stage_counts["extract"] = len(insights)
        quarantined = [
            ExtractionFailure(
                document_id=item.split(":", 1)[0],
                failed_at=datetime.now(timezone.utc),
                reason=item,
                provider_errors=[item],
            )
            for item in extraction_errors
            if "terminal extraction failure" in item
        ]
        for item in quarantined:
            validate_against_schema("extraction_failure", item)
        quarantine_path = REPO_ROOT / "data" / "structured" / f"{run_id}.quarantine.jsonl"
        write_jsonl(quarantine_path, quarantined)
        manifest.artifacts.append(_artifact("quarantine", quarantine_path, len(quarantined)))
        manifest.stage_counts["quarantine"] = len(quarantined)
        manifest.usage = {
            "documents": len(insights),
            "input_tokens": sum(item.provider_usage.get("input_tokens", 0) for item in insights),
            "output_tokens": sum(item.provider_usage.get("output_tokens", 0) for item in insights),
            "local_rule_documents": sum(item.provider_usage.get("local_rule_documents", 0) for item in insights),
        }

        candidates = sum(1 for item in normalized if item.is_ai_candidate)
        duplicates = sum(1 for item in normalized if not item.is_representative)
        heuristic_count = sum(1 for item in insights if item.provider == "heuristic")
        ai_related_ids = {item.document_id for item in insights if item.is_ai_related}
        ai_related_documents = [item for item in selected_documents if item.document_id in ai_related_ids]
        manifest.stage_counts["ai_related"] = len(ai_related_documents)
        coverage_warnings = [] if offline else audit_live_coverage(ai_related_documents, settings)
        quality_notes = [
            f"Collected {len(raw_documents)} records; {candidates} passed deterministic AI candidate filtering.",
            f"Retained {len(normalized) - duplicates} duplicate-group representatives and {duplicates} traceable duplicates.",
            f"Structured {len(insights)} records; {len(ai_related_documents)} were validated as AI-related; "
            f"{heuristic_count} used the offline rule-based provider.",
            (
                f"The extraction window expanded by up to 48 hours because {daily_eligible_count} eligible daily "
                f"records were below the {min(MIN_DAILY_ELIGIBLE_RECORDS, settings.max_extraction_documents)}-record threshold."
                if manifest.expanded_window
                else f"The calendar-day window supplied {daily_eligible_count} eligible records and met the "
                f"{min(MIN_DAILY_ELIGIBLE_RECORDS, settings.max_extraction_documents)}-record expansion threshold."
            ),
        ]
        if offline:
            quality_notes.append(
                "This committed offline run uses synthetic fixture records and demonstrates pipeline behavior, not current real-world news."
            )
        quality_notes.extend(coverage_warnings)
        quality_notes.extend(errors)
        report = build_report(
            report_date=effective_date,
            timezone_name=settings.report_timezone,
            run_id=run_id,
            documents=normalized,
            insights=insights,
            data_quality_notes=quality_notes,
        )
        for event in report.top_events:
            validate_against_schema("event_cluster", event)
        event_path = REPO_ROOT / "data" / "events" / f"{run_id}.json"
        write_json(event_path, [event.model_dump(mode="json") for event in report.top_events])
        manifest.artifacts.append(_artifact("analyze", event_path, len(report.top_events)))
        manifest.stage_counts["analyze"] = len(report.top_events)

        report_dir = REPO_ROOT / "data" / "reports" / run_id
        rendered = render_report(report, report_dir)
        manifest.artifacts.extend(
            [
                _artifact("render_json", rendered[0], 1),
                _artifact("render_markdown", rendered[1], 1),
                _artifact("render_html", rendered[2], 1),
            ]
        )
        manifest.status = "completed"
        manifest.degraded_mode = bool(errors or heuristic_count or coverage_warnings)
        manifest.completed_at = datetime.now(timezone.utc)
        manifest.errors = errors + coverage_warnings
        write_json(manifest_path, manifest)
        return manifest, report, rendered
    except Exception as exc:
        manifest.status = "failed"
        manifest.completed_at = datetime.now(timezone.utc)
        manifest.errors = errors + [f"{type(exc).__name__}: {exc}"]
        write_json(manifest_path, manifest)
        raise
