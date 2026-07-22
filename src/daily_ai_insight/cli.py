"""Command-line interface for each replayable stage and the complete pipeline."""

import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional

import typer

from .analysis import build_report
from .config import REPO_ROOT, load_settings, load_sources
from .io import export_schemas, read_json, read_jsonl, validate_against_schema, write_json, write_jsonl
from .models import DailyReport, InsightRecord, NormalizedDocument, RawDocument
from .pipeline import collect_stage, extract_stage, normalize_stage, run_pipeline
from .reporting import render_report


app = typer.Typer(
    name="daily-ai-insight",
    help="Evidence-grounded daily AI news pipeline using free data sources.",
    no_args_is_help=True,
)


@app.command()
def schemas() -> None:
    """Generate the checked JSON Schema contracts from Pydantic models."""
    paths = export_schemas()
    typer.echo(f"Generated {len(paths)} schemas in {paths[0].parent}")


@app.command()
def collect(output: Optional[Path] = typer.Option(None, help="Raw JSONL output path.")) -> None:
    """Collect metadata and short summaries from configured free sources."""
    settings = load_settings()
    records, errors = collect_stage(settings)
    path = output or REPO_ROOT / "data" / "raw" / "latest.jsonl"
    write_jsonl(path, records)
    typer.echo(f"Collected {len(records)} records -> {path}")
    for error in errors:
        typer.echo(f"WARNING {error}", err=True)


@app.command()
def normalize(
    input_path: Path = typer.Argument(..., exists=True, readable=True),
    output: Optional[Path] = typer.Option(None, help="Normalized JSONL output path."),
) -> None:
    """Clean, filter, and deduplicate a raw JSONL artifact."""
    records = normalize_stage(read_jsonl(input_path, RawDocument))
    path = output or REPO_ROOT / "data" / "normalized" / "latest.jsonl"
    write_jsonl(path, records)
    typer.echo(f"Normalized {len(records)} records -> {path}")


@app.command()
def extract(
    input_path: Path = typer.Argument(..., exists=True, readable=True),
    output: Optional[Path] = typer.Option(None, help="Structured JSONL output path."),
    offline: bool = typer.Option(False, "--offline", help="Use deterministic rules and make no LLM calls."),
) -> None:
    """Extract schema-valid insight records with provider fallback."""
    settings = load_settings()
    records, errors = extract_stage(read_jsonl(input_path, NormalizedDocument), settings, offline=offline)
    path = output or REPO_ROOT / "data" / "structured" / "latest.jsonl"
    write_jsonl(path, records)
    typer.echo(f"Extracted {len(records)} records -> {path}")
    for error in errors:
        typer.echo(f"WARNING {error}", err=True)


@app.command()
def analyze(
    normalized_path: Path = typer.Argument(..., exists=True, readable=True),
    insights_path: Path = typer.Argument(..., exists=True, readable=True),
    output: Optional[Path] = typer.Option(None, help="Validated report JSON output path."),
) -> None:
    """Cluster events, compute explicit scores, and assemble a report object."""
    settings = load_settings()
    report = build_report(
        report_date=datetime.now(timezone.utc).date(),
        timezone_name=settings.report_timezone,
        run_id="manual-analysis",
        documents=read_jsonl(normalized_path, NormalizedDocument),
        insights=read_jsonl(insights_path, InsightRecord),
        data_quality_notes=["Report assembled through the manual analyze command."],
    )
    validate_against_schema("daily_report", report)
    path = output or REPO_ROOT / "data" / "reports" / "latest.json"
    write_json(path, report)
    typer.echo(f"Analyzed {len(report.top_events)} top events -> {path}")


@app.command()
def render(
    report_path: Path = typer.Argument(..., exists=True, readable=True),
    output_dir: Optional[Path] = typer.Option(None, help="Destination for JSON, Markdown, and HTML."),
) -> None:
    """Render a previously validated report artifact without re-running analysis."""
    report = read_json(report_path, DailyReport)
    paths = render_report(report, output_dir or REPO_ROOT / "data" / "reports" / "rendered")
    typer.echo("Rendered:\n" + "\n".join(str(path) for path in paths))


@app.command("run")
def run_command(
    offline: bool = typer.Option(False, "--offline", help="Use the bundled fixture and never call news or LLM APIs."),
    input_path: Optional[Path] = typer.Option(None, "--input", exists=True, readable=True, help="Optional raw JSONL."),
    report_date: Optional[str] = typer.Option(None, "--date", help="Report date as YYYY-MM-DD."),
) -> None:
    """Run the complete news-to-report pipeline."""
    parsed_date = date.fromisoformat(report_date) if report_date else None
    manifest, report, paths = run_pipeline(
        load_settings(), offline=offline, raw_input=input_path, requested_date=parsed_date
    )
    typer.echo(f"Run {manifest.run_id} completed with {len(report.top_events)} top events.")
    typer.echo("\n".join(str(path) for path in paths))


@app.command()
def doctor() -> None:
    """Check local configuration without printing secrets or making remote calls."""
    settings = load_settings()
    export_schemas()
    checks = {
        "repository": str(REPO_ROOT),
        "source_count": len(load_sources()),
        "openai_key_configured": bool(settings.openai_api_key),
        "openai_model": settings.openai_model,
        "deepseek_key_configured": bool(settings.deepseek_api_key),
        "deepseek_model": settings.deepseek_model,
        "provider_order": settings.llm_provider_order,
        "offline_fixture": (REPO_ROOT / "tests" / "fixtures" / "raw_sample.jsonl").exists(),
        "schemas": len(list((REPO_ROOT / "schemas").glob("*.schema.json"))),
    }
    typer.echo(json.dumps(checks, ensure_ascii=False, indent=2))
