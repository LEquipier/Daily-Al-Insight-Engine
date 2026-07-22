# 免费数据源审查

审查日期：2026-07-21。目标是每日 15–20 条、25–40% 中文、至少三种来源类型。源级限制和回退也写入 `config/sources.yaml`，以下为选择依据。

| 来源 | 官方入口/文档 | 方式与预期请求 | 数据依据 | 故障隔离 |
|---|---|---|---|---|
| Google Blog | https://blog.google/rss/ | 公开 RSS；每天 1 次 | 官方标题、时间、短摘要 | 跳过并标记官方覆盖下降 |
| TechCrunch RSS | https://techcrunch.com/tag/rss/ | 公开 RSS；每天 1 次 | 媒体标题、时间、源摘要 | 由其他媒体/一手源补足 |
| The Verge Atom | https://www.theverge.com/rss/index.xml | 公开 Atom；每天 1 次 | 媒体标题、时间、源摘要 | 记录失败，继续其他源 |
| arXiv API | https://info.arxiv.org/help/api/index.html | 1 个有界 Atom 查询；重复调用间隔至少 3 秒 | 摘要、作者、分类、提交时间 | 保留 fixture/缓存研究记录 |
| GitHub Releases | https://docs.github.com/en/rest/releases/releases | 未认证 REST；3 repo × 2 release | tag、时间、公开 release notes | repo 逐个隔离，限额时跳过 |
| Hacker News API | https://github.com/HackerNews/API | newstories + 最多 40 item | 标题、链接、score/comments | attention 取中性值，不影响事实 |
| Manual Chinese | 本仓库 JSONL 合同 | 无自动远程请求 | 人工短摘要、原链接、时间 | 报告披露中文覆盖不足 |

## Admission test

- 以上新闻/研究数据无需信用卡、订阅或试用额度。
- 只调用公开 feed/API 或导入人工记录，不绕过认证、付费墙、robots、CAPTCHA 或反爬。
- 所需标题、URL、发布时间和摘要可从接口/人工快照获得，不抓取受保护全文。
- 请求数适合每天一次 MVP；HTTP 429/5xx 最多两次指数退避重试，尊重短 `Retry-After`。
- 所有适配器均有合成离线 fixture；默认测试不访问它们。
- 任一源异常只进入 manifest，不阻断其余阶段。

Google News 搜索 RSS 没有作为源使用，因为它不是本项目可依赖的官方支持 API。X、付费 Reddit、NewsAPI、商业舆情/行情数据以及需要计费方式的接口均不在 MVP 中。

## 人工中文记录格式

`data/manual/chinese_sources.jsonl` 每行应包含：

```json
{"title":"...","url":"https://原始公开页面","summary":"人工撰写短摘要","published_at":"2026-07-21T08:00:00+08:00","source_name":"机器之心","authors":[]}
```

人工录入者负责核对时间、原链接、摘要准确性和转载权利。系统不会自动抓取该 URL 的全文。
