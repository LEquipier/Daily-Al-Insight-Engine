# Free Interface and Data Policy

## Admission Test

Before adding any external dependency, verify its current official documentation and answer all of these questions:

1. Is normal MVP use free without a credit card, paid subscription, or expiring trial?
2. Does the source permit the intended automated or manual access?
3. Are required fields available without scraping protected full text?
4. Are rate limits compatible with a daily 15–20 item report?
5. Can an offline fixture reproduce tests and report rendering?
6. Can failures be isolated without blocking the full pipeline?

Reject the source if any answer is no or materially uncertain. Record the review date, official terms/docs URL, access method, limits, content basis, and fallback in `config/sources.yaml` or source documentation.

## Approved MVP Sources

Use these as the initial free source set, subject to periodic re-verification:

| Source | Role | Access | Notes |
|---|---|---|---|
| arXiv API | Research signals | Public Atom API | Cache daily results and space requests by at least three seconds |
| GitHub Releases | Open-source release facts | Public REST API | Prefer unauthenticated access within limits; an optional free token may raise limits |
| Google Blog RSS | Official product/company facts | Public RSS | Filter broad feed through configured AI taxonomy |
| TechCrunch RSS | English industry/media context | Public RSS | Store source-provided summary and short evidence, not full article text |
| The Verge Atom | English product/policy context | Public Atom | Store source-provided summary and short evidence |
| Hacker News API | Community attention | Public Firebase API | Treat score/comments as attention, never as factual corroboration by themselves |
| Manual Chinese snapshot | Chinese coverage | Audited JSONL import | Use source URL, title, time, author, short summary, collection time, and rights note |

For manual Chinese coverage, prefer public pages from established AI media such as 机器之心 or 量子位. Do not bypass blocked or retired feeds; record the manual method transparently.

## Conditional Source

Treat GDELT DOC 2.0 as optional discovery only. Keep it disabled by default because shared environments can receive persistent rate-limit responses and its article list does not guarantee a usable summary. Cache responses, serialize calls, and never make it necessary for the committed example.

## Disallowed MVP Dependencies

- NewsAPI free developer access: delayed, development-only, and no full content.
- X API: usage-billed access.
- Paid Reddit, enterprise news, market-data, or social-listening products.
- Google News endpoints without a documented supported API contract.
- Any service that requires a billing method, promotional credit, expiring trial, or paid upgrade for the documented workflow.
- Any scraper that bypasses a login, paywall, anti-bot response, CAPTCHA, or explicit access restriction.

## Free AI Execution

- Prefer a local open model through a local interface such as Ollama or llama.cpp when AI inference is part of the runnable project.
- Keep the provider behind an adapter and make structured output validation provider-independent.
- Allow an optional remote free tier only after documenting that no billing method is required and after providing equivalent offline fixtures.
- Never run default tests against a remote model.
- Commit validated example structured data and reports so reviewers can inspect and render the project with zero API spend.

## Content Rights

- Store arXiv abstracts, public release notes, source-provided RSS summaries, and manually written short summaries with provenance.
- Store only short evidence spans required to support claims.
- Link to original articles and retain rights notes.
- Do not redistribute full copyrighted media articles merely because a feed exposes a full-content field.
