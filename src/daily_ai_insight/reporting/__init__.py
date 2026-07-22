"""Render validated reports to JSON, Markdown, and self-contained HTML."""

from pathlib import Path
from typing import Any, Dict, List, Tuple

import plotly.graph_objects as go
from jinja2 import Environment, FileSystemLoader, select_autoescape
from plotly.subplots import make_subplots

from ..config import REPO_ROOT
from ..io import validate_against_schema, write_json
from ..models import DailyReport


TOPIC_LABELS = {
    "foundation_models": "基础模型",
    "agents": "智能体",
    "developer_tools": "开发工具",
    "enterprise_ai": "企业 AI",
    "robotics": "机器人",
    "safety_security": "安全与防护",
    "policy": "政策",
    "research": "研究",
    "hardware": "硬件",
    "capital": "资本",
}


def _event_views(report: DailyReport) -> List[Dict[str, Any]]:
    citation_by_document = {item.document_id: item.number for item in report.citations}
    views: List[Dict[str, Any]] = []
    for event in report.top_events:
        numbers = sorted({citation_by_document[item] for item in event.member_document_ids if item in citation_by_document})
        fact_citations: List[List[str]] = []
        for fact in event.facts:
            fact_numbers = sorted(
                {
                    citation_by_document[evidence.source_document_id]
                    for evidence in fact.evidence
                    if evidence.source_document_id in citation_by_document
                }
            )
            fact_citations.append([f"[{number}]" for number in fact_numbers])
        views.append(
            {
                "event": event,
                "citation_labels": [f"[{number}]" for number in numbers],
                "fact_citations": fact_citations,
            }
        )
    return views


def _trend_views(report: DailyReport) -> List[Dict[str, Any]]:
    citation_by_document = {item.document_id: item.number for item in report.citations}
    return [
        {
            "trend": trend,
            "citation_labels": [
                f"[{number}]"
                for number in sorted(
                    {
                        citation_by_document[evidence.source_document_id]
                        for evidence in trend.evidence
                        if evidence.source_document_id in citation_by_document
                    }
                )
            ],
        }
        for trend in report.trends
    ]


def _chart(report: DailyReport) -> str:
    topics = report.visualization_data.topic_counts
    points = report.visualization_data.event_points
    figure = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=("各主题事件数量", "事件重要性与关注度"),
        specs=[[{"type": "bar"}, {"type": "scatter"}]],
    )
    figure.add_trace(
        go.Bar(x=[TOPIC_LABELS.get(key, key.replace("_", " ")) for key in topics], y=list(topics.values()), marker_color="#3157d5"),
        row=1,
        col=1,
    )
    figure.add_trace(
        go.Scatter(
            x=[point.attention for point in points],
            y=[point.importance for point in points],
            mode="markers+text",
            text=[point.title[:28] for point in points],
            textposition="top center",
            marker={"size": 13, "color": [point.authority for point in points], "colorscale": "Blues"},
            hovertemplate="%{text}<br>关注度=%{x:.1f}<br>重要性=%{y:.1f}<extra></extra>",
        ),
        row=1,
        col=2,
    )
    figure.update_layout(
        height=480,
        margin={"l": 45, "r": 25, "t": 65, "b": 80},
        showlegend=False,
        paper_bgcolor="white",
        plot_bgcolor="white",
        font={"family": "-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif", "color": "#172033"},
    )
    figure.update_yaxes(gridcolor="#e5e7eb")
    if not points:
        figure.add_annotation(text="当前报告窗口没有通过验证的事件", x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False)
    return figure.to_html(
        full_html=False,
        include_plotlyjs="inline",
        div_id="daily-ai-insight-chart",
        config={"displayModeBar": False, "responsive": True},
    )


def render_report(report: DailyReport, output_dir: Path, stem: str = "daily-ai-insight") -> Tuple[Path, Path, Path]:
    validate_against_schema("daily_report", report)
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / f"{stem}.json"
    markdown_path = output_dir / f"{stem}.md"
    html_path = output_dir / f"{stem}.html"
    write_json(json_path, report)

    env = Environment(
        loader=FileSystemLoader(str(REPO_ROOT / "templates")),
        autoescape=select_autoescape(enabled_extensions=("html", "xml"), default_for_string=False),
        trim_blocks=False,
        lstrip_blocks=False,
    )
    context = {"report": report, "event_views": _event_views(report), "trend_views": _trend_views(report)}
    markdown_path.write_text(env.get_template("report.md.j2").render(**context).strip() + "\n", encoding="utf-8")
    html_path.write_text(
        env.get_template("report.html.j2").render(**context, chart_html=_chart(report)), encoding="utf-8"
    )
    return json_path, markdown_path, html_path
