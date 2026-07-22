# Repository Architecture

## Required Layout

Use this layout unless an approved migration updates this reference and the README in the same change:

```text
config/
  sources.yaml
  taxonomy.yaml
data/
  manual/
  raw/
  normalized/
  structured/
  events/
  reports/
docs/
prompts/
schemas/
src/daily_ai_insight/
  collectors/
  pipeline/
  reporting/
  cli.py
  config.py
  models.py
templates/
tests/
  fixtures/
```

Keep generated caches, credentials, virtual environments, and transient logs out of version control. Commit a small, legally safe raw fixture set and at least one complete example output.

## Dependency Direction

Keep dependencies pointed in one direction:

```text
configuration + schemas
          ↓
collectors → domain models → pipeline stages → reporting → CLI
                    ↓              ↓             ↓
                 validation      events       visualizations
```

- Keep collectors independent from reporting and model analysis.
- Keep domain models independent from network clients and templates.
- Keep each pipeline stage callable and testable in isolation.
- Keep report rendering free of network access and external model calls.
- Keep visualization inputs limited to validated report or event data.
- Keep the CLI thin: parse arguments, call stage services, and return explicit exit codes.
- Avoid circular imports and stage-to-stage hidden global state.

## Configuration and Reproducibility

- Register sources in `config/sources.yaml`; do not hide source URLs or limits in collector code.
- Register event and topic enums in `config/taxonomy.yaml` and keep them aligned with schemas.
- Store prompts as versioned files under `prompts/`; do not bury long prompts in business logic.
- Store JSON Schemas under `schemas/` with explicit versions.
- Use UTC internally. Make the report timezone and window explicit configuration.
- Use stable IDs derived from source-native IDs or canonical URLs and hashes.
- Write a run manifest beside each report so a reviewer can reconstruct the inputs and configuration.

## Command Surface

Provide one composable CLI with independently runnable stages:

- `collect`: fetch free sources and import manual records.
- `normalize`: clean, normalize, and deduplicate.
- `extract`: perform structured extraction.
- `analyze`: validate, cluster, score, and build report data.
- `render`: produce Markdown and self-contained HTML without network access.
- `run`: execute the full pipeline with explicit window and timezone.
- `doctor`: report configuration, free-source reachability, fixture availability, schema versions, and optional model availability without exposing secrets.

Support stable machine-readable output for automation. Make offline fixture mode a first-class path.

## Change Rules

- Add a collector only behind the common collector contract and fixture-backed contract tests.
- Add a structured field only by updating the domain model, JSON Schema, fixtures, validation, tests, report behavior, and README.
- Change scoring only with documented weights, boundary tests, and an updated methodology section in generated reports.
- Change a chart only when it clarifies a real relationship; verify the chart values against source JSON.
- Avoid databases, queues, schedulers, web frameworks, and vector stores until the transparent file pipeline is demonstrably insufficient.
