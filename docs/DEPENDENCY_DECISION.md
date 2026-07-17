# Dependency Decision

## Runtime

- Python `>=3.11`, matching the available audit/runtime environment and syntax already present in canonical sources.
- `jsonschema>=4.18,<5` for Draft 2020-12 schema validation.
- Python standard library for HTTP, config JSON, paths, cache, storage, logging, CSV, hashing, and CLI.

## Development

- `pytest>=7` is optional for teams that prefer it, but the canonical Phase 3 suites use `unittest` and require no test framework dependency.

## Rejected Additions

- No Pydantic, database, web framework, YAML dependency, HTTP client framework, or task queue.
- YAML remains a compatibility concern for the Competitor Dataset wrapper rather than a Shared Core requirement.

## Rationale

The Phase 2 contract language already uses JSON Schema. The single runtime dependency is narrow, offline-testable, and language-neutral at the artifact boundary. Everything else uses proven standard-library behavior from the canonical sources.

