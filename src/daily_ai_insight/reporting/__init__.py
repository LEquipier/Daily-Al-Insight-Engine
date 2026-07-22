"""Render validated reports to JSON, Markdown, and self-contained HTML."""

import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

import plotly.graph_objects as go
from jinja2 import Environment, FileSystemLoader, select_autoescape
from plotly.subplots import make_subplots

from ..config import REPO_ROOT
from ..io import validate_against_schema, write_json
from ..models import DailyReport


EVENT_TYPE_LABELS = {
    "benchmark": "基准评测",
    "business_strategy": "商业战略",
    "funding": "融资事件",
    "infrastructure": "基础设施进展",
    "model_release": "模型发布",
    "other": "其他事件",
    "partnership": "合作事件",
    "policy_regulation": "政策与监管",
    "product_launch": "产品发布",
    "research": "研究进展",
    "security_safety": "安全事件",
}

TOPIC_LABELS = {
    "foundation_models": "基础模型",
    "agents": "智能体",
    "chips_compute": "芯片与算力",
    "consumer_ai": "消费级 AI",
    "developer_tools": "开发工具",
    "enterprise_ai": "企业 AI",
    "multimodal": "多模态",
    "open_source": "开源生态",
    "other": "其他主题",
    "robotics": "机器人",
    "safety_security": "安全与防护",
    "policy": "政策",
    "research": "研究",
    "hardware": "硬件",
    "capital": "资本",
}

TREND_STATUS_LABELS = {
    "corroborated": "已得到多个事件佐证",
    "weak_signal": "早期信号",
}


def _has_chinese(value: str) -> bool:
    return bool(re.search(r"[\u3400-\u9fff]", value))


def _validate_chinese_report(report: DailyReport) -> None:
    """拒绝面向读者的主要报告字段缺少中文内容。"""

    fields: List[Tuple[str, str]] = [
        ("executive_summary", report.executive_summary),
        ("coverage_summary", report.coverage_summary),
    ]
    for event_index, event in enumerate(report.top_events):
        prefix = f"top_events[{event_index}]"
        fields.extend(
            [
                (f"{prefix}.title", event.title),
                (f"{prefix}.summary", event.summary),
                (f"{prefix}.background", event.background),
                (f"{prefix}.impact.technical", event.impact.technical),
                (f"{prefix}.impact.application", event.impact.application),
                (f"{prefix}.impact.policy", event.impact.policy),
                (f"{prefix}.impact.capital", event.impact.capital),
                (f"{prefix}.score_explanation", event.score_explanation),
            ]
        )
        fields.extend((f"{prefix}.facts[{index}]", item.statement) for index, item in enumerate(event.facts))
        fields.extend((f"{prefix}.facts[{index}].predicate", item.predicate) for index, item in enumerate(event.facts))
        fields.extend(
            (f"{prefix}.disputed_facts[{index}]", item.statement)
            for index, item in enumerate(event.disputed_facts)
        )
        fields.extend((f"{prefix}.entities[{index}].role", item.role) for index, item in enumerate(event.entities))
        fields.extend((f"{prefix}.risks[{index}]", item) for index, item in enumerate(event.risks))
        fields.extend((f"{prefix}.opportunities[{index}]", item) for index, item in enumerate(event.opportunities))
        fields.extend((f"{prefix}.contradictions[{index}]", item) for index, item in enumerate(event.contradictions))
        fields.extend(
            (f"{prefix}.unresolved_questions[{index}]", item)
            for index, item in enumerate(event.unresolved_questions)
        )
    for trend_index, trend in enumerate(report.trends):
        fields.extend(
            [
                (f"trends[{trend_index}].name", trend.name),
                (f"trends[{trend_index}].analysis", trend.analysis),
            ]
        )
    fields.extend((f"risks[{index}]", item) for index, item in enumerate(report.risks))
    fields.extend((f"opportunities[{index}]", item) for index, item in enumerate(report.opportunities))
    fields.extend((f"methodology_notes[{index}]", item) for index, item in enumerate(report.methodology_notes))
    fields.extend((f"data_quality_notes[{index}]", item) for index, item in enumerate(report.data_quality_notes))
    fields.extend((f"citations[{index}].title", item.title) for index, item in enumerate(report.citations))
    fields.extend(
        (f"visualization_data.event_points[{index}].title", item.title)
        for index, item in enumerate(report.visualization_data.event_points)
    )
    invalid = [name for name, value in fields if value and not _has_chinese(value)]
    if invalid:
        preview = "、".join(invalid[:8])
        raise ValueError(f"报告中文校验失败，以下字段缺少中文内容：{preview}")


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
                "event_type_label": EVENT_TYPE_LABELS.get(event.event_type, event.event_type),
                "topic_label": TOPIC_LABELS.get(event.primary_topic, event.primary_topic),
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
            "status_label": TREND_STATUS_LABELS.get(trend.status, trend.status),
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
    _validate_chinese_report(report)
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
