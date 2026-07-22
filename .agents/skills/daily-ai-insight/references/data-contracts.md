# Data and Stage Contracts

## Stage Artifacts

Use newline-delimited JSON for record collections and JSON for aggregate artifacts.

| Stage | Reads | Writes | Gate |
|---|---|---|---|
| Ingest | Source APIs, RSS, manual input | `data/raw/<date>.jsonl` | Raw schema and provenance complete |
| Normalize | Raw JSONL | `data/normalized/<date>.jsonl` | Normalized schema and dedupe metadata valid |
| Extract | Normalized JSONL | `data/structured/<date>.jsonl` | Structured schema and evidence checks pass |
| Analyze | Structured JSONL | `data/events/<date>.json`, report-data JSON | Event/report schemas pass |
| Render | Validated report-data JSON | Markdown and HTML under `data/reports/` | Links, charts, and totals agree with JSON |

Never let a stage silently read a later-stage artifact or overwrite its input.

## RawDocument

Require at least:

- `document_id`: stable ID derived from a source-native ID or canonical URL.
- `source_id`, `source_name`, `source_type`, `source_tier`.
- `url`, `title`, `published_at`, `collected_at`, `language`.
- `summary` or a documented empty value.
- `authors`, `content_type`, `content_basis`.
- `raw_metadata`: bounded source-native metadata needed for audit.
- `engagement`: optional source-native attention metrics.
- `fetch_status`, `rights_note`, `content_hash`.

Treat `published_at` as source data and `collected_at` as system data. Do not substitute one for the other.

## NormalizedDocument

Retain all raw provenance and add:

- `canonical_url` with tracking and presentation-only variants removed.
- `normalized_title` and `normalized_text`.
- `published_at_utc` and detected language.
- `is_ai_candidate` plus deterministic filter reasons.
- `duplicate_group_id`, `is_representative`, and dedupe reasons.
- `quality_flags`, usable character count, and content basis.

Do not discard duplicate relationships; downstream event analysis may use source diversity.

## InsightRecord

Require model-derived fields to remain separate from source fields:

- `document_id`, `schema_version`, `prompt_version`, `provider`, `model`.
- `is_ai_related`, relevance score, and reason.
- `event_type`, primary topic, and secondary topics from configured enums.
- `entities` with name, type, normalized name, and role.
- `key_facts` with subject, predicate, object, optional value/unit, confidence, and evidence IDs.
- `claims` with text, claim type, confidence, evidence spans, and source document ID.
- `impact` across technical, application, policy, and capital dimensions.
- `risks`, `opportunities`, time horizon, and geographic scope.
- `validation_status` and quality flags.

Require each evidence span to be short and to match the normalized input. Do not accept invented quotations.

## EventCluster

Require:

- Stable `event_id`, canonical title, event type, topics, entities, and time range.
- Member and representative document IDs.
- Independent source and source-type counts.
- Confirmed facts, disputed facts, contradictions, and unresolved questions.
- Relevance, impact, authority, corroboration, recency, attention, and final importance scores.
- A score explanation sufficient to reproduce the ranking.

Do not count the same canonical article or syndicated copy as independent corroboration.

## DailyReport

Require:

- Run metadata, report date, window, timezone, and coverage summary.
- Top three to five events with source links and evidence IDs.
- Event background, confirmed facts, impact analysis, and confidence.
- Technical, application, policy, and capital trends.
- Risks and opportunities explicitly labeled as inference.
- Data-source failures, excluded records, limitations, and methodology.
- Visualization datasets derived from the same validated event records.

## RunManifest

Record:

- Run ID and timestamps.
- Input, configuration, prompt, and schema hashes or versions.
- Source attempts, successes, failures, retries, and counts by stage.
- Model/provider or local inference details and usage.
- Output paths and hashes.
- Degraded-mode or expanded-window flags.

Never record secrets, full authorization headers, or private user data.
