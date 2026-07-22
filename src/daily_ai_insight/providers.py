"""Structured extraction with OpenAI primary, DeepSeek fallback, and offline heuristics."""

import json
import re
from datetime import datetime, timezone
from typing import List, Tuple

from openai import OpenAI

from .config import REPO_ROOT, Settings
from .models import Claim, Entity, EvidenceSpan, ImpactAssessment, InsightPayload, InsightRecord, KeyFact, NormalizedDocument


class ExtractionError(RuntimeError):
    pass


def _document_prompt(document: NormalizedDocument, repair_feedback: str = "") -> str:
    payload = {
        "document_id": document.document_id,
        "title": document.normalized_title,
        "summary": document.normalized_text[:12000],
        "source_name": document.source_name,
        "source_tier": document.source_tier,
        "published_at": document.published_at.isoformat() if document.published_at else None,
        "url": document.canonical_url,
    }
    repair = f"\n上一次校验失败，请修复以下问题：{repair_feedback}" if repair_feedback else ""
    return "把下面这篇文档抽取为 JSON。\n文档：\n" + json.dumps(payload, ensure_ascii=False) + repair


def _system_prompt() -> str:
    return (REPO_ROOT / "prompts" / "extract_v2_zh.md").read_text(encoding="utf-8")


def validate_evidence(payload: InsightPayload, document: NormalizedDocument) -> None:
    searchable = f"{document.normalized_title}\n{document.normalized_text}"
    errors: List[str] = []
    evidence_items = [(f"key_facts[{index}]", fact.evidence, True) for index, fact in enumerate(payload.key_facts)]
    evidence_items.extend(
        (f"claims[{index}]", claim.evidence, claim.claim_type == "fact") for index, claim in enumerate(payload.claims)
    )
    for label, evidence_list, required in evidence_items:
        if required and not evidence_list:
            errors.append(f"{label} 没有证据")
        for evidence in evidence_list:
            if evidence.source_document_id != document.document_id:
                errors.append(f"{label} 引用了其他文档")
            if evidence.quote not in searchable:
                errors.append(f"{label} 的引文没有逐字匹配")
    if errors:
        raise ExtractionError("; ".join(errors))


def _has_chinese(value: str) -> bool:
    return bool(re.search(r"[\u3400-\u4dbf\u4e00-\u9fff]", value))


def validate_chinese_payload(payload: InsightPayload) -> None:
    """Reject explanatory extraction fields that contain no Chinese text.

    Evidence quotes and proper-name fields deliberately stay outside this gate so
    source text, company names, model names, and other identifiers remain exact.
    """

    fields: List[Tuple[str, str]] = [
        ("relevance_reason", payload.relevance_reason),
        ("impact.technical", payload.impact.technical),
        ("impact.application", payload.impact.application),
        ("impact.policy", payload.impact.policy),
        ("impact.capital", payload.impact.capital),
        ("impact_summary", payload.impact_summary),
    ]
    fields.extend((f"entities[{index}].role", entity.role) for index, entity in enumerate(payload.entities))
    fields.extend(
        (f"key_facts[{index}].statement", fact.statement) for index, fact in enumerate(payload.key_facts)
    )
    fields.extend(
        (f"key_facts[{index}].predicate", fact.predicate) for index, fact in enumerate(payload.key_facts)
    )
    fields.extend((f"claims[{index}].statement", claim.statement) for index, claim in enumerate(payload.claims))
    fields.extend((f"risks[{index}]", value) for index, value in enumerate(payload.risks))
    fields.extend((f"opportunities[{index}]", value) for index, value in enumerate(payload.opportunities))

    invalid = [name for name, value in fields if not _has_chinese(value)]
    if invalid:
        preview = "、".join(invalid[:12])
        suffix = "等字段" if len(invalid) > 12 else ""
        raise ExtractionError(f"结构化抽取中文校验失败：{preview}{suffix}必须使用中文")


class OpenAIProvider:
    name = "openai"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = OpenAI(api_key=settings.openai_api_key, base_url=settings.openai_base_url)
        self.last_usage = {"input_tokens": 0, "output_tokens": 0}

    @property
    def model(self) -> str:
        return self.settings.openai_model

    def extract(self, document: NormalizedDocument, repair_feedback: str = "") -> InsightPayload:
        response = self.client.responses.parse(
            model=self.model,
            input=[
                {"role": "system", "content": _system_prompt()},
                {"role": "user", "content": _document_prompt(document, repair_feedback)},
            ],
            text_format=InsightPayload,
            reasoning={"effort": self.settings.openai_reasoning_effort},
        )
        if response.output_parsed is None:
            raise ExtractionError("OpenAI 没有返回已解析的结构化输出")
        if response.usage:
            self.last_usage = {
                "input_tokens": int(response.usage.input_tokens or 0),
                "output_tokens": int(response.usage.output_tokens or 0),
            }
        return response.output_parsed


class DeepSeekProvider:
    name = "deepseek"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = OpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url)
        self.last_usage = {"input_tokens": 0, "output_tokens": 0}

    @property
    def model(self) -> str:
        return self.settings.deepseek_model

    def extract(self, document: NormalizedDocument, repair_feedback: str = "") -> InsightPayload:
        schema = json.dumps(InsightPayload.model_json_schema(), ensure_ascii=False)
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": _system_prompt()},
                {
                    "role": "user",
                    "content": _document_prompt(document, repair_feedback)
                    + "\n只返回一个与下面 JSON Schema 完全匹配的 JSON 对象：\n"
                    + schema,
                },
            ],
            response_format={"type": "json_object"},
            extra_body={"thinking": {"type": "disabled"}},
        )
        content = response.choices[0].message.content
        if not content:
            raise ExtractionError("DeepSeek 返回了空内容")
        if response.usage:
            self.last_usage = {
                "input_tokens": int(response.usage.prompt_tokens or 0),
                "output_tokens": int(response.usage.completion_tokens or 0),
            }
        return InsightPayload.model_validate_json(content)


class HeuristicProvider:
    """Deterministic zero-cost fallback used by tests and explicit offline runs."""

    name = "heuristic"
    model = "rules-v1"
    last_usage = {"input_tokens": 0, "output_tokens": 0, "local_rule_documents": 1}

    @staticmethod
    def extract(document: NormalizedDocument, repair_feedback: str = "") -> InsightPayload:
        text = document.normalized_text.lower()
        event_type = "other"
        event_rules = [
            ("policy_regulation", ["regulation", "law", "policy", "法案", "监管", "条例"]),
            ("funding", ["funding", "raised", "investment", "融资", "投资"]),
            ("security_safety", ["security", "safety", "vulnerability", "安全", "漏洞"]),
            ("research", ["paper", "study", "arxiv", "research", "论文", "研究"]),
            ("benchmark", ["benchmark", "evaluation", "榜单", "评测"]),
            ("partnership", ["partner", "collaboration", "合作"]),
            ("model_release", ["model", "release", "weights", "模型", "开源"]),
            ("infrastructure", ["chip", "gpu", "compute", "inference", "芯片", "算力", "推理"]),
            ("product_launch", ["launch", "product", "feature", "发布", "产品", "功能"]),
        ]
        for candidate, keywords in event_rules:
            if any(keyword in text for keyword in keywords):
                event_type = candidate
                break
        if document.source_kind == "arxiv" or document.source_id.startswith("arxiv"):
            event_type = "research"
        elif document.source_kind == "github_releases":
            event_type = "model_release"

        topic = "other"
        topic_rules = [
            ("agents", ["agent", "智能体"]),
            ("multimodal", ["multimodal", "多模态"]),
            ("chips_compute", ["chip", "gpu", "compute", "算力", "芯片"]),
            ("policy", ["policy", "regulation", "law", "监管", "法案"]),
            ("safety_security", ["safety", "security", "安全", "漏洞"]),
            ("open_source", ["open source", "open-source", "开源"]),
            ("research", ["arxiv", "paper", "research", "论文", "研究"]),
            ("developer_tools", ["api", "sdk", "developer", "github"]),
            ("enterprise_ai", ["enterprise", "business", "企业"]),
            ("foundation_models", ["model", "llm", "模型", "大语言模型"]),
        ]
        for candidate, keywords in topic_rules:
            if any(keyword in text for keyword in keywords):
                topic = candidate
                break

        known_entities = [
            "OpenAI",
            "DeepSeek",
            "Anthropic",
            "Google",
            "Microsoft",
            "Meta",
            "NVIDIA",
            "Hugging Face",
            "Mistral",
            "阿里巴巴",
            "腾讯",
            "百度",
            "字节跳动",
        ]
        entities = [
            Entity(name=entity, entity_type="company", normalized_name=entity.casefold(), role="出现在来源元数据中")
            for entity in known_entities
            if entity.lower() in text
        ]
        relevance = min(100, 55 + len(document.filter_reasons) * 5 + (10 if document.source_tier == "primary" else 0))
        event_labels = {
            "benchmark": "基准评测",
            "business_strategy": "商业战略事件",
            "funding": "融资事件",
            "infrastructure": "基础设施进展",
            "model_release": "模型发布",
            "other": "AI 行业事件",
            "partnership": "合作事件",
            "policy_regulation": "政策与监管进展",
            "product_launch": "产品发布",
            "research": "研究进展",
            "security_safety": "安全事件",
        }
        topic_labels = {
            "agents": "智能体",
            "chips_compute": "芯片与算力",
            "consumer_ai": "消费级 AI",
            "developer_tools": "开发工具",
            "enterprise_ai": "企业 AI",
            "foundation_models": "基础模型",
            "multimodal": "多模态",
            "open_source": "开源生态",
            "other": "其他主题",
            "policy": "政策",
            "research": "研究",
            "robotics": "机器人",
            "safety_security": "安全与防护",
        }
        subject = entities[0].name if entities else document.source_name
        event_label = event_labels.get(event_type, "AI 行业事件")
        topic_label = topic_labels.get(topic, "AI 行业")
        fact_statement = f"来源记录显示，{subject} 涉及一项{event_label}，主要主题为{topic_label}。"
        evidence = EvidenceSpan(
            source_document_id=document.document_id,
            quote=document.normalized_title[:500],
            field="title",
        )
        fact = KeyFact(
            statement=fact_statement,
            subject=subject,
            predicate=f"涉及{event_label}",
            object=topic_label,
            confidence=0.72 if document.usable_characters >= 100 else 0.55,
            evidence=[evidence],
        )
        claim = Claim(
            statement=fact_statement,
            claim_type="fact",
            confidence=fact.confidence,
            evidence=[evidence],
        )
        return InsightPayload(
            is_ai_related=document.is_ai_candidate,
            relevance_score=relevance if document.is_ai_candidate else 20,
            relevance_reason="内容匹配配置中的 AI 分类规则；离线模式采用保守的规则分类。",
            event_type=event_type,
            primary_topic=topic,
            secondary_topics=[],
            entities=entities,
            key_facts=[fact],
            claims=[claim],
            impact=ImpactAssessment(
                technical="潜在技术意义仍需结合链接中的来源内容复核。",
                application="仅凭元数据无法确认应用层影响。",
                policy="没有明确来源证据时，不对政策影响作出判断。",
                capital="不根据这一条记录单独得出资本市场结论。",
            ),
            impact_summary="该记录可能与 AI 行业有关；采取行动前，应根据引用来源复核细节。",
            risks=["当前证据仅限来源元数据和短摘要。"],
            opportunities=["如果事件涉及跟踪主题，可以继续关注后续一手来源证据。"],
            time_horizon="near_term",
            geographic_scope=[],
            confidence=fact.confidence,
        )


class ProviderRouter:
    def __init__(self, settings: Settings, offline: bool = False) -> None:
        self.settings = settings
        self.offline = offline

    @staticmethod
    def _usable_key(value: str) -> bool:
        return bool(value and not value.lower().startswith(("your_", "replace", "sk-xxx")))

    def _providers(self) -> List[object]:
        if self.offline:
            return [HeuristicProvider()]
        providers: List[object] = []
        for name in self.settings.llm_provider_order:
            if name == "openai" and self._usable_key(self.settings.openai_api_key):
                providers.append(OpenAIProvider(self.settings))
            elif name == "deepseek" and self._usable_key(self.settings.deepseek_api_key):
                providers.append(DeepSeekProvider(self.settings))
        providers.append(HeuristicProvider())
        return providers

    def extract(self, document: NormalizedDocument) -> Tuple[InsightRecord, List[str]]:
        failures: List[str] = []
        for provider in self._providers():
            repair_feedback = ""
            attempts = 1 if provider.name == "heuristic" else 2
            for attempt in range(attempts):
                try:
                    payload = provider.extract(document, repair_feedback)
                    validate_evidence(payload, document)
                    validate_chinese_payload(payload)
                    status = "heuristic" if provider.name == "heuristic" else ("repaired" if attempt else "valid")
                    return (
                        InsightRecord(
                            **payload.model_dump(),
                            document_id=document.document_id,
                            extracted_at=datetime.now(timezone.utc),
                            provider=provider.name,
                            model=provider.model,
                            validation_status=status,
                            quality_flags=document.quality_flags,
                            provider_usage=dict(getattr(provider, "last_usage", {})),
                        ),
                        failures,
                    )
                except Exception as exc:
                    repair_feedback = f"{type(exc).__name__}: {exc}"
                    failures.append(f"{provider.name} 第 {attempt + 1} 次尝试：{repair_feedback}")
        raise ExtractionError("所有提供方均失败：" + " | ".join(failures))


def extract_documents(
    documents: List[NormalizedDocument], settings: Settings, offline: bool = False
) -> Tuple[List[InsightRecord], List[str]]:
    router = ProviderRouter(settings, offline=offline)
    records: List[InsightRecord] = []
    errors: List[str] = []
    for document in documents:
        try:
            record, failures = router.extract(document)
            records.append(record)
            errors.extend([f"{document.document_id}: {failure}" for failure in failures])
        except Exception as exc:
            errors.append(f"{document.document_id}：抽取最终失败：{type(exc).__name__}: {exc}")
    return records, errors
