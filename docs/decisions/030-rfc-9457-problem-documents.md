# ADR030: RFC 9457 problem documents as an additive v1.1 error contract

Status: accepted (2026-11-22, master plan task M5-1; decision PAA-D17).

## Context and problem

Every public error was `{"code","message","request_id"}` with an English `message` derived from the code
(`code.replace("_", " ")`). Codes were free strings raised from several layers, framework 404 and 405
answers bypassed the envelope (`{"detail":"Not Found"}`), and clients had no machine-readable retry advice
or Spanish text. The [target state](../master-plan/target-state.md) (section 6) asks for RFC 9457 problem
documents with `code`, `retryable`, `retry_after_s` and EN and ES messages without breaking v1 consumers.
The portfolio site reads `response.json().code` and ignores the content type and other members.

## Decision drivers

- No v1 member, status code or documented media type is removed (`oasdiff breaking --fail-on WARN` stays green).
- A closed code vocabulary: no framework, provider or visitor text can reach an error body.
- Consumers can show a localized message and decide on retry without their own code table.
- Same mapping shape as pequeverso-assistant-api ADR-0013 (`urn:` type, `code` extension) for P6.

## Considered options

1. **A. Additive problem document.** Keep `code`, `message`, `request_id`; add `type`, `title`, `status`,
   `detail`, `instance`, `retryable`, `retry_after_s` and `messages` (`en`, `es`); serve
   `application/problem+json` to clients that ask for it; document both media types.
2. **B. Problem documents only under a new `/v2`.** No v1 change, but two error shapes to maintain and
   the site keeps localizing codes itself.
3. **C. Replace the v1 body.** Breaking; needs `contract-major` and coordinated consumer releases.

## Decision

Choose A. `src/portfolio_assistant/presentation/problems.py` owns the closed `ErrorCode` enum and the
catalog (status, title, English and neutral Latin American Spanish text, retry advice). Every error path
(application `RejectedError`, FastAPI and Starlette `HTTPException` including router 404 and 405,
request validation, the origin guard, the body-limit timeout and size guards, and the unexpected-fault
boundary) goes through `problems.response`. The body is the same for every client; the content type is
negotiated: `application/problem+json` when `Accept` contains it, otherwise the v1 `application/json`,
with `Vary: Accept`. The raised HTTP status is kept (catalog statuses match every raise site). An unknown code is mapped by status to a catalogued code, so
it can never be echoed. `type` is `urn:portfolio-assistant:error:<code>` and `instance` is
`urn:request:<request_id>`; neither needs hosting. `detail` and `message` carry the same English text.
`retry_after_s` is advice and is also sent as `Retry-After`; for `rate_limited` it is the length of the
hourly window (an upper bound), not the exact remaining time.

The OpenAPI component keeps its v1 name `ErrorBody` so generated consumer types stay stable. Every
documented 4xx and 5xx response keeps its `application/json` entry and gains `application/problem+json`
(`document_problem_media`). The public analytics route first kept the stale FastAPI `HTTPValidationError` JSON
entry for 422, because changing it is breaking for oasdiff while the actual body was already the problem
document. The contract phase has now happened (M6 close-out, `document_validation_errors`): every 422
documents `ErrorBody` under both media types and the unused `HTTPValidationError` and `ValidationError`
components are gone. No consumer referenced them (the generated web types never used the default schema),
so the change carries the `contract-major` label for oasdiff and nothing else. `info.version` becomes `1.1.0`; the SSE `schema_version` stays `1` and
in-stream `run.failed` codes are out of scope for problem documents.

## Consequences

- Good: one source for status, retry advice and bilingual copy; the site can render `messages[locale]`.
- Good: v1 clients see the same status and content type as before, only with more members.
- Good: framework 404 and 405 and malformed bodies are now documented problem documents, which removes
  the Schemathesis malformed-body exception.
- Bad: two media types per error response in OpenAPI until the contract phase drops `application/json`
  (a later, labelled major change). The earlier stale 422 schema on the analytics route is gone: every 422
  documents `ErrorBody` (see the paragraph on `document_validation_errors` above).
- Neutral: adding a code means one enum member and one catalog entry; tests fail otherwise.

## Confirmation

`tests/contract/test_problem_documents.py` checks that the catalog equals the enum, that every code raised
in `src` is catalogued (AST scan), bilingual completeness, that each document validates against the
committed `ErrorBody` schema, the 404, 405 (with `Allow`), 422, 403, 401 and 429 (`Retry-After`) wire
shapes, and that every documented error offers `application/problem+json`. `contracts/problem.examples.json`
(generated, one document per code) is validated in `tests/contract/test_schema_examples.py`. Schemathesis
and `scripts.contract_diff` run in the contract job.

## Amendment 2026-11-22: in-stream failures

The `run.failed` payload gains the optional members `retryable` and `messages` (`en`, `es`), always sent
by this server and filled from the same catalog plus three stream-only codes (`generation_failed`,
`provider_unavailable`, `budget_exhausted`); an unlisted code gets the `generation_failed` text with
`retryable: false`. The stream sends no `retry_after_s`, and `messages` is a closed `en`/`es` object, so a
third locale would be a schema change. The
event stays a stream event, not a problem document. The SSE change is additive (no removed event or
required field), and the pinned site parser only requires `payload.code`.
`tests/contract/test_sse_conformance.py::test_run_failed_carries_retry_advice_and_bilingual_messages`
and `tests/resilience/test_dependency_failures.py` confirm it.

## Amendment 2026-12-06: `run.failed` as a problem document (contract v1.2)

The `run.failed` payload gains the optional RFC 9457 members `type`, `title`, `status`, `detail` and
`instance`, always sent by this server and built by `problems.stream_problem` from the same catalog and
stream-only entries as `retryable` and `messages`. `code`, `retryable` and `messages` are unchanged, so every
v1 and v1.1 payload stays valid (`FailedPayload` members are optional; `sse.schema.json` only gains
properties). `type` stays in the closed vocabulary (an unlisted code reports `generation_failed`);
`status` is the catalog's nominal status, not an HTTP status of the stream; `instance` is
`urn:run:<run_id>` because a stream failure has no HTTP request id. The event stays an SSE event, not an
`application/problem+json` response. OpenAPI `info.version` becomes `1.2.0`; the SSE `schema_version`
stays `1`. Consumer steps: pin the new API commit, regenerate types from `contracts/sse.schema.json`, and
optionally prefer `type` and `detail` over a local code table; no consumer change is required.

Tolerant-reader requirement: `FailedPayload` has `additionalProperties: false` in `contracts/sse.schema.json`,
so a consumer that validates strictly against the v1.0 or v1.1 schema rejects the new members. Consumers must
ignore unknown members (and pin the v1.2 schema). Gated owner follow-up G8: confirm that the portfolio and
backoffice stream parsers are tolerant before either pins v1.2; this repository cannot check other repositories.
`status` is nominal (the catalog status, not an HTTP status of the stream) and `instance` (`urn:run:<run_id>`)
exposes nothing the stream does not already carry (`run_id`). `stream_failure` and `stream_problem` share one
resolver, and a test checks every catalog and stream code against the `type` pattern.
