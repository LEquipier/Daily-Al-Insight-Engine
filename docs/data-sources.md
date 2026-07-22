# 免费数据源说明

评估日期：2026-07-21。系统目标是每天选出 15–20 条 AI 相关信息，其中中文占 25–40%，并覆盖至少三种来源类型。每个来源的限制和回退策略同时记录在 `config/sources.yaml` 中，下面说明选择依据。

| 来源 | 官方入口或文档 | 访问方式与预期请求量 | 可获得的数据 | 故障隔离方式 |
|---|---|---|---|---|
| Google Blog | https://blog.google/rss/ | 公开 RSS；每天 1 次 | 官方标题、时间、短摘要 | 跳过并标记官方来源覆盖下降 |
| TechCrunch RSS | https://techcrunch.com/tag/rss/ | 公开 RSS；每天 1 次 | 媒体标题、时间、来源摘要 | 由其他媒体或一手来源补足 |
| The Verge Atom | https://www.theverge.com/rss/index.xml | 公开 Atom；每天 1 次 | 媒体标题、时间、来源摘要 | 记录失败并继续处理其他来源 |
| arXiv API | https://info.arxiv.org/help/api/index.html | 1 个有界 Atom 查询；重复调用至少间隔 3 秒 | 摘要、作者、分类、提交时间 | 保留离线样例或缓存研究记录 |
| GitHub Releases | https://docs.github.com/en/rest/releases/releases | 未认证 REST；3 个仓库，每个最多 2 个版本 | 标签、时间、公开发布说明 | 按仓库隔离，达到限额时跳过 |
| Hacker News API | https://github.com/HackerNews/API | `newstories` 加最多 40 个条目 | 标题、链接、分数和评论数 | 关注度回退为中性值，不影响事实 |
| 人工中文记录 | 本仓库 JSONL 合同 | 不发起自动远程请求 | 人工短摘要、原始链接、时间 | 在报告中说明中文覆盖不足 |

## 接入条件

- 上述新闻和研究数据不需要信用卡、付费订阅或试用额度。
- 只调用公开 feed、API 或导入人工记录，不绕过认证、付费墙、robots、CAPTCHA 或反爬限制。
- 标题、URL、发布时间和摘要都能从接口或人工快照取得，不抓取受保护的全文。
- 请求量适合每日运行一次；遇到 HTTP 429 或 5xx 时最多进行两次指数退避重试，并遵守较短的 `Retry-After`。
- 所有适配器都有合成的离线样例；默认测试不访问远程来源。
- 任一来源异常只记录在运行清单中，不阻断其余阶段。

Google News 搜索 RSS 没有被采用，因为它不是本项目能够依赖的官方支持 API。X、付费 Reddit、NewsAPI、商业舆情与行情数据，以及需要计费方式的接口，都不在当前数据方案内。

## 人工中文记录格式

`data/manual/chinese_sources.jsonl` 每行应包含：

```json
{"title":"...","url":"https://原始公开页面","summary":"人工撰写短摘要","published_at":"2026-07-21T08:00:00+08:00","source_name":"机器之心","authors":[]}
```

人工录入者负责核对时间、原始链接、摘要准确性和转载权利。系统不会自动抓取该 URL 的全文。
