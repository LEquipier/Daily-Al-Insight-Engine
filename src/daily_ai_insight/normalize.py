"""Cleaning, relevance filtering, duplicate grouping, and balanced selection."""

import hashlib
import html
import math
import re
import unicodedata
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Any, Dict, List, Sequence
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .models import NormalizedDocument, RawDocument


TRACKING_PARAMETERS = {"fbclid", "gclid", "mc_cid", "mc_eid", "ref", "ref_src"}


def clean_text(value: str) -> str:
    value = re.sub(r"<script\b[^>]*>.*?</script>", " ", value or "", flags=re.I | re.S)
    value = re.sub(r"<style\b[^>]*>.*?</style>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", html.unescape(value))).strip()


def canonicalize_url(value: str) -> str:
    parts = urlsplit(value)
    query = [
        (key, val)
        for key, val in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in TRACKING_PARAMETERS
    ]
    host = (parts.hostname or "").lower()
    if parts.port:
        host = f"{host}:{parts.port}"
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), host, path, urlencode(sorted(query)), ""))


def detect_language(value: str) -> str:
    cjk = len(re.findall(r"[\u3400-\u9fff]", value))
    latin = len(re.findall(r"[A-Za-z]", value))
    total = cjk + latin
    if total == 0:
        return "unknown"
    ratio = cjk / total
    if ratio >= 0.35:
        return "zh"
    if cjk and ratio >= 0.08:
        return "mixed"
    return "en"


def _normalized_for_match(value: str) -> str:
    return re.sub(r"[^a-z0-9\u3400-\u9fff]+", " ", value.lower()).strip()


def _keyword_matches(text: str, taxonomy: Dict[str, Any]) -> List[str]:
    lowered = text.lower()
    matches: List[str] = []
    for language_keywords in taxonomy.get("ai_keywords", {}).values():
        for keyword in language_keywords:
            if keyword.lower() in lowered:
                matches.append(keyword)
    return sorted(set(matches))


def normalize_documents(raw_documents: Sequence[RawDocument], taxonomy: Dict[str, Any]) -> List[NormalizedDocument]:
    now = datetime.now(timezone.utc)
    normalized: List[NormalizedDocument] = []
    for raw in raw_documents:
        title = clean_text(raw.title)
        summary = clean_text(raw.summary)
        combined = f"{title}\n{summary}".strip()
        keyword_matches = _keyword_matches(combined, taxonomy)
        flags: List[str] = []
        if raw.published_at is None:
            flags.append("missing_published_at")
        if len(summary) < 40:
            flags.append("short_summary")
        if len(combined) < 80:
            flags.append("thin_evidence")
        normalized.append(
            NormalizedDocument(
                **raw.model_dump(),
                normalized_at=now,
                published_at_utc=raw.published_at.astimezone(timezone.utc) if raw.published_at else None,
                canonical_url=canonicalize_url(str(raw.url)),
                normalized_title=title,
                normalized_text=combined,
                detected_language=detect_language(combined),
                is_ai_candidate=bool(keyword_matches),
                filter_reasons=[f"keyword:{item}" for item in keyword_matches[:8]] or ["no_ai_keyword"],
                quality_flags=flags,
                usable_characters=len(combined),
            )
        )
    return deduplicate_documents(normalized)


def deduplicate_documents(documents: Sequence[NormalizedDocument], threshold: float = 0.92) -> List[NormalizedDocument]:
    representatives: List[NormalizedDocument] = []
    output: List[NormalizedDocument] = []
    for document in documents:
        duplicate_of = None
        reasons: List[str] = []
        for representative in representatives:
            if document.canonical_url == representative.canonical_url:
                duplicate_of = representative
                reasons.append("canonical_url")
                break
            if document.content_hash == representative.content_hash:
                duplicate_of = representative
                reasons.append("content_hash")
                break
            title_a = _normalized_for_match(document.normalized_title)
            title_b = _normalized_for_match(representative.normalized_title)
            if title_a and title_b and SequenceMatcher(None, title_a, title_b).ratio() >= threshold:
                duplicate_of = representative
                reasons.append("fuzzy_title")
                break
        if duplicate_of is None:
            group_id = "dup_" + hashlib.sha256(document.document_id.encode("utf-8")).hexdigest()[:16]
            updated = document.model_copy(update={"duplicate_group_id": group_id, "is_representative": True})
            representatives.append(updated)
        else:
            updated = document.model_copy(
                update={
                    "duplicate_group_id": duplicate_of.duplicate_group_id,
                    "is_representative": False,
                    "dedupe_reasons": reasons,
                }
            )
        output.append(updated)
    return output


def is_extraction_eligible(document: NormalizedDocument) -> bool:
    """Return whether a normalized record may be sent to deep extraction."""

    minimum_characters = 50 if document.detected_language in ("zh", "mixed") else 80
    return (
        document.is_ai_candidate
        and document.is_representative
        and document.published_at_utc is not None
        and document.source_tier != "attention"
        and document.usable_characters >= minimum_characters
    )


def extraction_candidates(documents: Sequence[NormalizedDocument]) -> List[NormalizedDocument]:
    """Return eligible records in deterministic extraction-priority order."""

    candidates = [item for item in documents if is_extraction_eligible(item)]
    candidates.sort(
        key=lambda item: (
            item.source_tier == "primary",
            item.published_at_utc or datetime.min.replace(tzinfo=timezone.utc),
            item.usable_characters,
        ),
        reverse=True,
    )
    return candidates


def select_for_extraction(
    documents: Sequence[NormalizedDocument],
    limit: int,
    min_chinese_share: float = 0.25,
    max_domain_share: float = 0.30,
) -> List[NormalizedDocument]:
    candidates = extraction_candidates(documents)
    chinese = [item for item in candidates if item.detected_language in ("zh", "mixed")]
    others = [item for item in candidates if item not in chinese]
    selected: List[NormalizedDocument] = []
    domain_counts: Dict[str, int] = {}
    domain_limit = max(1, int(math.ceil(limit * max_domain_share)))

    def add_from(pool: Sequence[NormalizedDocument], target: int) -> None:
        for item in pool:
            if len(selected) >= limit or target <= 0:
                break
            domain = urlsplit(item.canonical_url).hostname or "unknown"
            if domain_counts.get(domain, 0) >= domain_limit:
                continue
            selected.append(item)
            domain_counts[domain] = domain_counts.get(domain, 0) + 1
            target -= 1

    zh_target = min(len(chinese), int(math.ceil(limit * min_chinese_share)))
    add_from(chinese, zh_target)
    remaining = [item for item in candidates if item not in selected]
    add_from(remaining, limit - len(selected))
    if len(selected) < limit:
        for item in others + chinese:
            if item not in selected:
                selected.append(item)
                if len(selected) >= limit:
                    break
    return selected
