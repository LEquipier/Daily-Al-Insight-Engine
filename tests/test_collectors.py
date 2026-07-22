from datetime import timezone
from pathlib import Path

import httpx

from daily_ai_insight.collectors import (
    _collect_arxiv,
    _collect_github,
    _collect_hacker_news,
    _collect_rss,
    _parse_datetime,
)
from daily_ai_insight.config import REPO_ROOT


def test_timestamp_parsing_normalizes_to_utc() -> None:
    parsed = _parse_datetime("2026-07-21T08:00:00+08:00")
    assert parsed is not None
    assert parsed.tzinfo == timezone.utc
    assert parsed.hour == 0


def _source(kind: str):
    return {
        "id": f"fixture_{kind}",
        "name": "Fixture Source",
        "kind": kind,
        "tier": "primary" if kind != "hacker_news" else "attention",
        "language": "en",
        "url": "https://fixture.invalid",
        "limit": 2,
    }


def test_rss_and_arxiv_contracts_use_frozen_xml() -> None:
    rss = (REPO_ROOT / "tests" / "fixtures" / "rss_sample.xml").read_bytes()
    arxiv = (REPO_ROOT / "tests" / "fixtures" / "arxiv_sample.xml").read_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=arxiv if "arxiv" in request.url.path else rss)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        rss_docs = _collect_rss(client, _source("rss"))
        arxiv_source = _source("arxiv")
        arxiv_source["url"] = "https://fixture.invalid/arxiv"
        arxiv_docs = _collect_arxiv(client, arxiv_source)
    assert rss_docs[0].content_basis == "feed"
    assert arxiv_docs[0].raw_metadata["categories"] == ["cs.AI"]


def test_github_and_hacker_news_contracts_use_mock_api() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/releases"):
            return httpx.Response(
                200,
                json=[
                    {
                        "name": "v1.0",
                        "tag_name": "v1.0",
                        "html_url": "https://github.com/example/repo/releases/tag/v1.0",
                        "body": "AI model release notes",
                        "published_at": "2026-07-21T09:00:00Z",
                        "author": {"login": "maintainer"},
                        "prerelease": False,
                    }
                ],
            )
        if path.endswith("/newstories.json"):
            return httpx.Response(200, json=[123])
        return httpx.Response(
            200,
            json={
                "id": 123,
                "type": "story",
                "title": "AI agent fixture",
                "url": "https://example.com/agent",
                "time": 1784624400,
                "by": "reader",
                "score": 12,
                "descendants": 4,
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        github_source = _source("github_releases")
        github_source["repositories"] = ["example/repo"]
        github_docs = _collect_github(client, github_source)
        hn_source = _source("hacker_news")
        hn_source["url"] = "https://fixture.invalid/v0"
        hn_docs = _collect_hacker_news(client, hn_source)
    assert github_docs[0].raw_metadata["tag"] == "v1.0"
    assert hn_docs[0].engagement == {"score": 12.0, "comments": 4.0}
