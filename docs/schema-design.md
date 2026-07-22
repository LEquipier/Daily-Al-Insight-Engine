# Schema 设计说明

## 为什么要分层

同一条新闻在系统中包含四种不同语义：来源事实、清洗结果、模型判断和跨来源分析。如果把它们混在一个对象中，就无法判断字段来自哪里，也无法安全地重跑某个阶段。因此，每一层都有独立的版本化 Schema，并统一采用 `extra=forbid` 拒绝未声明字段。

## 核心字段的设计理由

### `RawDocument`

- `document_id/source_id/url`：建立稳定身份并保留来源追踪关系。
- `published_at/collected_at`：严格区分来源发布时间与系统采集时间。
- `content_basis`：说明内容来自 feed、API、人工记录还是离线样例。
- `source_tier`：区分一手事实、二手背景和关注度信号。
- `engagement`：只保存来源原生指标，不与事实权威性混合。
- `rights_note/content_hash`：分别说明内容权利边界，并支持精确重复判断。

### `NormalizedDocument`

- `canonical_url`：移除跟踪参数，支持 URL 去重。
- `published_at_utc/detected_language`：统一时间窗口并支持中英文配额。
- `is_ai_candidate/filter_reasons`：用可解释规则进行前置过滤，避免模型一次处理整批语料。
- `duplicate_group_id/is_representative/dedupe_reasons`：保留重复关系，而不是直接删除可能有用的证据。
- `quality_flags/usable_characters`：阻止仅有元数据的记录进入深度分析。

### `InsightRecord`

- `Entity` 使用 `name/type/normalized_name/role`，便于跨来源合并，同时保留原始名称。
- `KeyFact` 同时包含自然语言陈述和 `subject/predicate/object`，兼顾可读性与可计算性；数值可选用 `value/unit` 表示。
- `Claim` 明确区分事实、观点和推断。
- `EvidenceSpan` 要求文档 ID、字段和逐字引文，防止生成无来源事实。
- `ImpactAssessment` 分为技术、应用、政策和资本四个维度，避免只给出笼统摘要。
- `provider/model/prompt_version/provider_usage` 支持复现运行过程和核对模型用量。

### `EventCluster`

- 时间范围、成员、代表记录、来源数和来源类型数共同描述事件覆盖情况。
- `facts/disputed_facts/contradictions/unresolved_questions` 用来保留分歧，而不是制造共识。
- 六维 `ScoreBreakdown` 与 `score_explanation` 使排名可以被重新计算。
- `confidence` 反映当前证据强度，但不能替代事实证据。

### `DailyReport` 与 `RunManifest`

- `DailyReport` 固化时间窗口、覆盖情况、重要事件、趋势、分析推断、引用和可视化数据；面向读者的自然语言字段必须包含中文。
- `RunManifest` 固化输入输出哈希、配置哈希、版本、阶段计数、模型用量、失败与降级标志。

Schema 文件由 `daily-ai-insight schemas` 生成，位于 `schemas/*.schema.json`。模型响应先经 Pydantic 解析，再经证据语义校验和中文解释字段校验；阶段产物在下游读取前还会使用 JSON Schema 2020-12 重新校验。报告渲染前会再次检查面向读者的字段是否包含中文。
