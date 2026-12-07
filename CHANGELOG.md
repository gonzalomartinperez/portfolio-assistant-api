# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). The version is
`[project].version` in `pyproject.toml`; see CONTRIBUTING.md for the release flow.

## [Unreleased]

### Added

- `/healthz` and `/readyz` health aliases and console-script entry points, alongside the existing forms.
- Separate `api` and `worker` container targets built with `docker-bake.hcl`, with Dockerfile lint, image
  linting, container structure tests and an image size ratchet.
- Aggregate `ci-gate` check with path-based CI profiles, shared security workflows, OpenSSF Scorecard and a
  daily vulnerability scan.
- One weekly grouped dependency pull request, enforced by a guard workflow.
- Community files (support, code of conduct, issue forms), standards drift check and release automation.
- Contract v1.1: every error is an RFC 9457 problem document (`application/problem+json`) with a closed
  `code`, `retryable`, `retry_after_s` and English and Spanish `messages`; the v1 members stay.
- `run.failed` stream events also carry `retryable` and English and Spanish `messages`.
- Contract v1.2: `run.failed` payloads are also RFC 9457 problem documents (`type`, `title`, `status`,
  `detail`, `instance`); `code`, `retryable` and `messages` stay; OpenAPI `info.version` is 1.2.0.
- Contract v1.1: opt-in `run.progress` stream events (`retrieving`, `reading`, `writing`) with
  `X-Assistant-Progress: 1`; streams without the header are unchanged.
- OpenAPI operation descriptions and validated schema examples; the frontend handoff documents the v1.1
  consumer steps.

### Changed

- Error content negotiation follows RFC 9110 `Accept` weights: a client that lists `application/problem+json` at a lower weight than `application/json` or `*/*`, or with `q=0`, now receives `application/json` (the body is unchanged).
- OpenAPI: every 422 documents the real `ErrorBody` problem body; the unused default `HTTPValidationError` and
  `ValidationError` schemas are removed from `contracts/openapi.json` (the wire behavior is unchanged).

### Deprecated

- The `python -m app.migrate`, `app.retention`, `app.knowledge_sync` and `app.knowledge_watch` commands; use the
  `assistant-*` console scripts (now under `app/bootstrap/entrypoints/`). Removal waits for the vps-ops switch.

### Fixed

- Retrieval evidence keys are independent of the portfolio content layout.

## [1.0.0] - 2026-10-18

### Added

- First release of the public bilingual RAG assistant API: grounded answers with citations, PostgreSQL with
  pgvector, a Neo4j relationship projection, an atomic monthly spend cap and the versioned REST and SSE
  contract.

[Unreleased]: https://github.com/gonzalomartinperez/portfolio-assistant-api/compare/v1.0.0...develop
[1.0.0]: https://github.com/gonzalomartinperez/portfolio-assistant-api/releases/tag/v1.0.0
