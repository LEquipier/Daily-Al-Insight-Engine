# Quality Gates

## Data Quality

- Produce 15–20 final AI-related records for the committed example unless the README documents a smaller fixture-only run.
- Target 25–40% Chinese-language coverage and at least three source types.
- Cap a single domain at 30% of final records unless the report visibly declares degraded coverage.
- Require title, source, URL, and publication time completeness of at least 95% for daily-ranked records.
- Reject exact URL duplicates and obvious duplicate events from final counts.
- Exclude inaccessible, paywalled-without-summary, or metadata-only items from deep analysis.

## Schema and Evidence

- Require 100% JSON Schema validity for artifacts consumed downstream.
- Require 100% citation coverage for top events and trend claims.
- Target at least 90% direct evidence coverage for extracted factual claims.
- Verify evidence spans against the normalized source text.
- Mark unsupported, disputed, or single-source conclusions instead of smoothing them into certainty.
- Require at least two independent events for a trend; label anything weaker `weak_signal`.

## Scoring

Keep event ranking deterministic and documented. Default to these transparent dimensions unless the repository intentionally versions a replacement:

- Impact: 30%.
- AI relevance: 25%.
- Source authority: 15%.
- Independent corroboration: 15%.
- Recency: 10%.
- Community attention: 5%.

Test score boundaries, missing optional signals, ties, and ordering stability. Do not let missing community metrics penalize a primary-source research event below a fixed neutral default.

## Tests

Maintain:

- Unit tests for URL canonicalization, Unicode/text cleaning, timestamp conversion, language handling, hashes, fuzzy dedupe boundaries, scoring, and evidence matching.
- JSON Schema tests with valid and invalid fixtures for every artifact type.
- Collector contract tests using frozen local fixtures; do not require live network access in the default test suite.
- Integration tests for each adjacent pair of stages.
- One offline end-to-end test from committed raw fixtures through report rendering.
- Report tests for citation presence, totals, source links, empty/degraded states, and deterministic rendering.
- Visualization tests that compare plotted values with report-data JSON and verify labels and empty states.

Keep live network smoke tests opt-in and non-destructive. Never make tests depend on a paid API or remote model quota.

## Report and Visualization Review

- Render Markdown and a self-contained HTML report from validated JSON.
- Prefer category distributions, source/topic heatmaps, event impact-versus-attention plots, and score breakdowns when supported by the data.
- Avoid word clouds and decorative charts that do not answer an analytical question.
- Ensure charts use accessible labels, readable colors, tooltips or data tables where useful, and clear no-data states.
- Check that every displayed count, rank, score, and label matches the structured artifact.

## README Contract

Create the root README during initial implementation and update it in the same change whenever behavior changes. Include:

1. Purpose and MVP scope.
2. Architecture and stage diagram.
3. Free data sources, selection rationale, fields, rate limits, and known failures.
4. Installation using free/open-source dependencies.
5. Configuration with no secret values.
6. Commands for each stage, full run, doctor, offline fixtures, tests, and rendering.
7. Data contracts and output directory descriptions.
8. AI usage, prompt stages, JSON Schema validation, repair/quarantine behavior, and prompt-injection defenses.
9. Evidence, clustering, scoring, trend, risk, and opportunity methodology.
10. Visualization description and how to open the HTML output.
11. Reproducibility, licensing/rights notes, limitations, and future work.

Verify every documented command. Do not document features, sources, or outputs that do not exist.

## Completion Report

At handoff, state:

- Pipeline stages changed.
- Schemas and artifacts changed.
- Free sources added or removed and why.
- Tests and rendering checks run.
- Example outputs produced.
- Known source, model, data, or coverage limitations.
