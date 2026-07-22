# Schema 设计说明

## 为什么分层

同一条新闻在系统中有四种不同语义：来源事实、清洗事实、模型判断、跨来源分析。如果混在一个对象中，就无法判断字段来自哪里，也无法安全重跑。因此每层有独立 versioned Schema，且 `extra=forbid`。

## 核心字段 rationale

### RawDocument

- `document_id/source_id/url`：稳定身份和来源追踪。
- `published_at/collected_at`：严格区分来源时间与系统时间。
- `content_basis`：说明依据是 feed、API、人工还是 fixture。
- `source_tier`：区分一手事实、二手背景和 attention。
- `engagement`：只存源生指标，不混入事实权威性。
- `rights_note/content_hash`：内容权利边界和精确重复判断。

### NormalizedDocument

- `canonical_url`：移除 tracking 参数，支持 URL 去重。
- `published_at_utc/detected_language`：统一窗口和中英文配额。
- `is_ai_candidate/filter_reasons`：可解释的前置过滤，不用模型吞整批语料。
- `duplicate_group_id/is_representative/dedupe_reasons`：保留重复关系而不是删除证据。
- `quality_flags/usable_characters`：控制 metadata-only 记录进入深度分析。

### InsightRecord

- `Entity` 使用 name/type/normalized_name/role，方便跨源合并且不丢原名称。
- `KeyFact` 同时含自然语言 statement 与 subject/predicate/object，可读又可计算；数值可选 value/unit。
- `Claim` 显式区分 fact/opinion/inference。
- `EvidenceSpan` 要求 document ID、字段和逐字 quote，阻止无来源事实。
- `ImpactAssessment` 分 technical/application/policy/capital，避免只写泛化 summary。
- `provider/model/prompt_version/provider_usage` 支持复现与成本审计。

### EventCluster

- 时间范围、成员/代表、source/source-type 计数描述事件覆盖。
- facts、disputed_facts、contradictions、unresolved_questions 避免制造共识。
- 六维 `ScoreBreakdown` 与 `score_explanation` 允许重算排名。
- confidence 反映当前证据强度，不替代事实证据。

### DailyReport / RunManifest

- DailyReport 固化窗口、覆盖、Top events、trends、inferences、citations 与 visualization data。
- RunManifest 固化输入输出哈希、配置哈希、版本、阶段计数、用量、失败与降级标志。

Schema 文件由 `daily-ai-insight schemas` 生成，位于 `schemas/*.schema.json`。模型响应先经 Pydantic 解析，再经证据语义校验；阶段产物在下游读取前使用 JSON Schema 2020-12 再校验。

