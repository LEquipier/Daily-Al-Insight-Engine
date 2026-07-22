"""Free, metadata-first news and research collectors."""

import hashlib
import html
import json
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from xml.etree import ElementTree

import httpx

from ..config import REPO_ROOT, Settings
from ..models import RawDocument


USER_AGENT = "daily-ai-insight/0.1 (+local research pipeline)"


def _get(client: httpx.Client, url: str, **kwargs: Any) -> httpx.Response:
    """Bounded retry for transient free-source failures; honors short Retry-After values."""
    response: Optional[httpx.Response] = None
    for attempt in range(3):
        response = client.get(url, **kwargs)
        if response.status_code not in {429, 500, 502, 503, 504}:
            return response
        if attempt < 2:
            try:
                retry_after = float(response.headers.get("Retry-After", 0))
            except ValueError:
                retry_after = 0
            time.sleep(min(4.0, retry_after if retry_after > 0 else 2**attempt))
    assert response is not None
    return response


def _text(element: ElementTree.Element, names: Iterable[str]) -> str:
    for name in names:
        child = element.find(name)
        if child is not None and child.text:
            return child.text.strip()
    return ""


def _parse_datetime(value: Any) -> Optional[datetime]:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    text = str(value).strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        try:
            parsed = parsedate_to_datetime(text)
        except (TypeError, ValueError, OverflowError):
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _clean_fragment(value: str) -> str:
    text = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _make_document(
    source: Dict[str, Any],
    title: str,
    url: str,
    summary: str = "",
    published_at: Optional[datetime] = None,
    authors: Optional[List[str]] = None,
    metadata: Optional[Dict[str, Any]] = None,
    engagement: Optional[Dict[str, float]] = None,
    content_basis: str = "api",
) -> RawDocument:
    title = _clean_fragment(title)
    summary = _clean_fragment(summary)[:8000]
    identity = f"{source['id']}\n{url}\n{title}".encode("utf-8")
    content = f"{title}\n{summary}".encode("utf-8")
    return RawDocument(
        document_id="doc_" + hashlib.sha256(identity).hexdigest()[:20],
        source_id=source["id"],
        source_name=source.get("name", source["id"]),
        source_kind=source["kind"],
        source_tier=source.get("tier", "secondary"),
        source_language=source.get("language", "unknown"),
        url=url,
        title=title,
        summary=summary,
        authors=authors or [],
        published_at=published_at,
        collected_at=datetime.now(timezone.utc),
        content_type="metadata_and_summary",
        content_basis=content_basis,
        raw_metadata=metadata or {},
        engagement=engagement or {},
        content_hash=hashlib.sha256(content).hexdigest(),
    )


def _collect_rss(client: httpx.Client, source: Dict[str, Any]) -> List[RawDocument]:
    response = _get(client, source["url"])
    response.raise_for_status()
    root = ElementTree.fromstring(response.content)
    entries = root.findall(".//item")
    if not entries:
        entries = root.findall("{http://www.w3.org/2005/Atom}entry")
    documents: List[RawDocument] = []
    atom = "{http://www.w3.org/2005/Atom}"
    for entry in entries[: int(source.get("limit", 20))]:
        title = _text(entry, ["title", atom + "title"])
        link = _text(entry, ["link"])
        if not link:
            link_element = entry.find(atom + "link")
            link = link_element.get("href", "") if link_element is not None else ""
        summary = _text(
            entry,
            ["description", "{http://purl.org/rss/1.0/modules/content/}encoded", atom + "summary", atom + "content"],
        )
        published = _text(entry, ["pubDate", "published", atom + "published", atom + "updated"])
        author = _text(entry, ["author", atom + "author/" + atom + "name"])
        if title and link:
            documents.append(
                _make_document(
                    source,
                    title,
                    link,
                    summary,
                    _parse_datetime(published),
                    [author] if author else [],
                    content_basis="feed",
                )
            )
    return documents


def _collect_arxiv(client: httpx.Client, source: Dict[str, Any]) -> List[RawDocument]:
    response = _get(
        client,
        source["url"],
        params={
            "search_query": "cat:cs.AI OR cat:cs.CL OR cat:cs.LG",
            "start": 0,
            "max_results": int(source.get("limit", 12)),
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        },
    )
    response.raise_for_status()
    root = ElementTree.fromstring(response.content)
    atom = "{http://www.w3.org/2005/Atom}"
    documents: List[RawDocument] = []
    for entry in root.findall(atom + "entry"):
        title = _text(entry, [atom + "title"])
        link = _text(entry, [atom + "id"])
        summary = _text(entry, [atom + "summary"])
        published = _parse_datetime(_text(entry, [atom + "published"]))
        authors = [node.text.strip() for node in entry.findall(atom + "author/" + atom + "name") if node.text]
        categories = [node.get("term", "") for node in entry.findall(atom + "category")]
        if title and link:
            documents.append(_make_document(source, title, link, summary, published, authors, {"categories": categories}))
    return documents


def _collect_github(client: httpx.Client, source: Dict[str, Any]) -> List[RawDocument]:
    documents: List[RawDocument] = []
    failures: List[str] = []
    per_repository = int(source.get("limit", 2))
    for repository in source.get("repositories", []):
        try:
            response = _get(
                client,
                f"https://api.github.com/repos/{repository}/releases",
                params={"per_page": per_repository},
                headers={"Accept": "application/vnd.github+json"},
            )
            response.raise_for_status()
            for release in response.json()[:per_repository]:
                title = release.get("name") or release.get("tag_name")
                url = release.get("html_url")
                if title and url:
                    documents.append(
                        _make_document(
                            source,
                            f"{repository} {title}",
                            url,
                            release.get("body") or "",
                            _parse_datetime(release.get("published_at")),
                            [release.get("author", {}).get("login", "")],
                            {"repository": repository, "tag": release.get("tag_name"), "prerelease": release.get("prerelease", False)},
                        )
                    )
        except Exception as exc:
            failures.append(f"{repository}: {type(exc).__name__}: {exc}")
    if failures and not documents:
        raise RuntimeError("; ".join(failures))
    if failures and documents:
        first = documents[0]
        documents[0] = first.model_copy(
            update={"raw_metadata": {**first.raw_metadata, "collector_warnings": failures}}
        )
    return documents


def _collect_hacker_news(client: httpx.Client, source: Dict[str, Any]) -> List[RawDocument]:
    base = source.get("url", "https://hacker-news.firebaseio.com/v0").rstrip("/")
    response = _get(client, base + "/newstories.json")
    response.raise_for_status()
    story_ids = response.json()[: int(source.get("limit", 40))]
    documents: List[RawDocument] = []
    for story_id in story_ids:
        item_response = _get(client, f"{base}/item/{story_id}.json")
        item_response.raise_for_status()
        item = item_response.json() or {}
        if item.get("type") != "story" or not item.get("title"):
            continue
        url = item.get("url") or f"https://news.ycombinator.com/item?id={story_id}"
        documents.append(
            _make_document(
                source,
                item["title"],
                url,
                item.get("text") or "",
                _parse_datetime(item.get("time")),
                [item.get("by", "")],
                {"hn_item_id": story_id, "comments_url": f"https://news.ycombinator.com/item?id={story_id}"},
                {"score": float(item.get("score", 0)), "comments": float(item.get("descendants", 0))},
            )
        )
    return documents


def _collect_manual(source: Dict[str, Any]) -> List[RawDocument]:
    path = Path(source["path"])
    if not path.is_absolute():
        path = REPO_ROOT / path
    if not path.exists():
        return []
    documents: List[RawDocument] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            item = json.loads(line)
            if "replace-me" in item.get("url", ""):
                continue
            item_source = dict(source)
            item_source["name"] = item.get("source_name", source.get("name", source["id"]))
            documents.append(
                _make_document(
                    item_source,
                    item["title"],
                    item["url"],
                    item.get("summary", ""),
                    _parse_datetime(item.get("published_at")),
                    item.get("authors", []),
                    {"manual_line": line_number},
                    content_basis="manual",
                )
            )
    return documents[: int(source.get("limit", 20))]


def collect_all(sources: List[Dict[str, Any]], settings: Settings) -> Tuple[List[RawDocument], List[str]]:
    collectors = {
        "rss": _collect_rss,
        "arxiv": _collect_arxiv,
        "github_releases": _collect_github,
        "hacker_news": _collect_hacker_news,
    }
    documents: List[RawDocument] = []
    errors: List[str] = []
    with httpx.Client(timeout=settings.http_timeout_seconds, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as client:
        for source in sources:
            try:
                if source["kind"] == "manual_jsonl":
                    batch = _collect_manual(source)
                else:
                    batch = collectors[source["kind"]](client, source)
                documents.extend(batch)
                for warning in {
                    warning
                    for document in batch
                    for warning in document.raw_metadata.get("collector_warnings", [])
                }:
                    errors.append(f"来源 {source.get('id', 'unknown')} 部分失败：{warning}")
            except Exception as exc:
                errors.append(f"来源 {source.get('id', 'unknown')} 采集失败：{type(exc).__name__}: {exc}")
    return documents, errors
