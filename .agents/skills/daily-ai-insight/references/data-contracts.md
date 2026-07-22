# 数据与阶段合同

## 阶段产物

记录集合使用逐行 JSON，聚合产物使用 JSON。

| 阶段 | 读取 | 写入 | 质量门槛 |
|---|---|---|---|
| 采集 | 来源 API、RSS、人工输入 | `data/raw/<date>.jsonl` | 原始 Schema 有效，来源信息完整 |
| 规范化 | 原始 JSONL | `data/normalized/<date>.jsonl` | 规范化 Schema 和去重元数据有效 |
| 抽取 | 规范化 JSONL | `data/structured/<date>.jsonl` | 结构化 Schema、证据检查与中文解释字段检查通过 |
| 分析 | 结构化 JSONL | `data/events/<date>.json`、报告数据 JSON | 事件与报告 Schema 通过 |
| 渲染 | 已验证的报告数据 JSON | `data/reports/` 下的 Markdown 和 HTML | 链接、图表和汇总数与 JSON 一致 |

任何阶段都不能静默读取后续阶段的产物，也不能覆盖自己的输入。

## `RawDocument`

至少要求以下字段：

- `document_id`：由来源原生 ID 或规范 URL 生成的稳定 ID。
- `source_id/source_name/source_type/source_tier`：描述来源身份、类型和层级。
- `url/title/published_at/collected_at/language`：保存基本内容与时间。
- `summary`：来源摘要；如果为空，必须有明确记录。
- `authors/content_type/content_basis`：说明作者、内容类型和内容依据。
- `raw_metadata`：限制长度后、重建过程所需的来源原生元数据。
- `engagement`：可选的来源原生关注度指标。
- `fetch_status/rights_note/content_hash`：获取状态、权利说明和内容哈希。

`published_at` 是来源数据，`collected_at` 是系统数据，两者不能相互替代。

## `NormalizedDocument`

保留全部原始来源信息，并增加：

- `canonical_url`：移除跟踪参数和只影响展示的 URL 变体。
- `normalized_title/normalized_text`：规范化标题和正文。
- `published_at_utc/detected_language`：统一发布时间和检测语言。
- `is_ai_candidate/filter_reasons`：记录确定性候选判断及原因。
- `duplicate_group_id/is_representative/dedupe_reasons`：记录重复组、代表记录和原因。
- `quality_flags/usable_characters/content_basis`：记录质量标志、可用字符数和内容依据。

不能丢弃重复关系；下游事件分析可能需要用它判断来源多样性。

## `InsightRecord`

模型派生字段必须与来源字段分开：

- `document_id/schema_version/prompt_version/provider/model`。
- `is_ai_related`、相关度分数及理由。
- 来自配置枚举的 `event_type`、主要主题和次要主题。
- 实体名称、类型、规范名称和角色。
- 关键事实的主语、谓语、宾语、可选数值与单位、置信度及证据 ID。
- 声明文本、声明类型、置信度、证据片段及来源文档 ID。
- 技术、应用、政策和资本四个维度的影响。
- 风险、机会、时间范围和地理范围。
- `validation_status` 与质量标志。

每段证据必须简短，并能在规范化输入中逐字匹配。不能接受模型编造的引文。

## `EventCluster`

必须包含：

- 稳定的 `event_id`、规范标题、事件类型、主题、实体和时间范围。
- 成员文档 ID 和代表文档 ID。
- 独立来源数和来源类型数。
- 已确认事实、争议事实、矛盾和未决问题。
- 相关度、影响、来源权威性、交叉佐证、时效性、关注度和最终重要性分数。
- 足以重新计算排名的评分说明。

同一规范文章或转载副本不能被计为独立佐证。

## `DailyReport`

必须包含：

- 运行元数据、报告日期、时间窗口、时区和覆盖摘要。
- 三至五个重要事件，以及来源链接和证据 ID。
- 事件背景、已确认事实、影响分析和置信度。
- 技术、应用、政策和资本趋势。
- 明确标记为推断的风险与机会。
- 数据源失败、排除记录、限制和分析方法。
- 从同一批已验证事件记录生成的可视化数据集。
- 面向读者的标题、摘要、事实陈述、影响、趋势、风险、机会、质量说明、方法和引用标题均使用中文；逐字证据和机器字段保留原始形式。
- 结构化抽取中的相关性理由、实体角色、事实与声明、四维影响、风险和机会必须包含中文；专有名称和逐字证据不受此限制。

## `RunManifest`

记录：

- 运行 ID 与时间戳。
- 输入、配置、提示词和 Schema 的哈希或版本。
- 来源尝试、成功、失败、重试，以及各阶段记录数。
- 模型提供方或本地推理的详情与用量。
- 输出路径与哈希。
- 降级模式或扩窗标志。

运行清单不得记录密钥、完整授权请求头或用户私有数据。
