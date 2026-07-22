# 系统架构与执行决策

## 设计目标

系统首先追求可审计和可复现，其次才是模型能力。原始事实、清洗结果、模型派生字段、事件判断和展示产物必须物理分层，任何阶段均不可静默覆盖输入。

## 阶段边界

| 阶段 | 输入 | 输出 | 失败策略 |
|---|---|---|---|
| Ingest | 配置源/API/手工 JSONL | `RawDocument` JSONL | 单源隔离，保留错误 |
| Normalize | raw JSONL | `NormalizedDocument` JSONL | Schema 失败终止，不修改 raw |
| Deduplicate | normalized records | 重复组与代表标志 | 保留所有成员 |
| Extract | 单个代表文档 | `InsightRecord` JSONL | 修复一次、提供方切换、quarantine |
| Analyze | validated normalized + insight | `EventCluster` 与 `DailyReport` | 确定性聚类/评分 |
| Render | validated report JSON | JSON/Markdown/HTML | 不访问网络或模型 |

CLI 仅解析参数并调用阶段函数；采集器不依赖报告；模型不依赖网络客户端；可视化只读报告图表数据。运行清单包含配置哈希、Schema/Prompt 版本、窗口、提供方、用量、错误和输出哈希。

## 关键取舍

1. 文件管道而非数据库：MVP 数据量小，JSONL 更透明、易评审、易 diff。
2. 单文档抽取而非 corpus one-shot：降低 prompt injection 传播和事实串线风险，也能逐条重试/隔离。
3. Pydantic + JSON Schema 双层合同：代码内类型安全，仓库外也能验证。
4. 确定性排名：模型只提供结构化信号，最终权重由代码计算。
5. 模板报告：模型不直接生成最终 prose，来源、排名和图表保持一致。
6. 离线 fixture 一等公民：测试和审查不依赖网络、账户或模型额度。

## 时间窗口

内部一律 UTC。报告日由 `REPORT_TIMEZONE` 解释。完整运行先选报告日历日；若合格 AI 代表记录少于 10 条，最多向前扩 48 小时，并在 manifest `expanded_window` 与报告 data quality 中披露。缺失发布时间的记录不参与日报排名。

## 信任边界

- 外部标题、摘要和 release notes 都是不可信文本。
- 文本不能改变工具、提供方、Schema 或系统提示。
- 事实证据必须在规范化输入中逐字出现。
- HN 只提供注意力信号，不单独构成事实 corroboration。
- 风险、机会、趋势判断是 inference，不能覆盖源事实。

