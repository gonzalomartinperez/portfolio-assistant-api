# Public API and SSE v1

Authority: this repository. Machine artifacts: [OpenAPI](../../contracts/openapi.json),
[SSE JSON Schema](../../contracts/sse.schema.json), and [stream examples](../../contracts/sse.examples.json).
Regenerate deterministically with `uv run python -m contracts.export`. CI rejects
drift. Every operation has a description and every public request and response schema carries examples
(framework validation shapes excepted); the contract lane
validates each example against its schema (`tests/contract/test_openapi_docs.py`). Schema version remains `1`; the SSE schema now documents existing payloads
more precisely. Frontend consumers import a committed snapshot themselves.

Generate the browsable [API reference](api-reference.md) from `contracts/openapi.json` with
`uv run python -m scripts.render_api_reference`, which CI and `just check` run with `--check` to detect drift.

## Health endpoints

`GET /healthz` (liveness, `{"status","version"}`) and `GET /readyz` (readiness,
adds `schema_version`, the newest applied migration prefix) are the canonical
names. `/health/live` and `/health/ready` remain unchanged until vps-ops confirms
the switch; removal is a later contract phase recorded in an operational ADR.

## Session and browser requests

Use `credentials: 'include'`. Bootstrap `POST /api/v1/session` with JSON `{}`,
`Origin: http://localhost:3000` (or `http://localhost:3001`) and
`X-Session-Bootstrap: 1`. The response sets the anonymous HttpOnly cookie and returns:

```json
{"csrf_token":"<opaque token>","expires_at":"2026-10-04T12:00:00Z","retention_days":7}
```

`GET /api/v1/session` restores CSRF/expiry. Mutations require the exact trusted
Origin and `X-CSRF-Token`. The token is session-specific. The cookie is
`assistant_session_dev` locally, `__Host-assistant_session` in production, host-only,
SameSite=Lax and Secure in production. Use `localhost` consistently in browser URLs;
`127.0.0.1` is a different cookie host. CORS exposes `X-Run-ID` and `X-Request-ID`.

## Operations

| Method/path | Behavior |
| --- | --- |
| POST/GET/DELETE `/api/v1/session` | Bootstrap, restore, delete anonymous ownership |
| POST/GET `/api/v1/conversations` | Create/list owned conversations |
| PATCH/DELETE `/api/v1/conversations/{id}` | Rename/delete owned conversation |
| GET `/api/v1/conversations/{id}/messages` | Newest-first history and cursor |
| POST `/api/v1/conversations/{id}/messages/stream` | Create a bounded run and stream SSE |
| GET `/api/v1/runs/{id}` | Read run state after interruption/reconnect |
| POST `/api/v1/runs/{id}/cancel` | Idempotently cancel a live owned run |
| POST `/api/v1/messages/{id}/feedback` | Up/down feedback on owned assistant message |
| GET `/health/live` | Process responds; no dependency I/O |
| GET `/health/ready` | Database schema, active corpus and graph connectivity |

A stream request body is `{"content":"What is Filomena?","locale":"en"}`;
Spanish uses `"locale":"es"`. Supply an `Idempotency-Key` of 8–128 characters.
Duplicates return 409 (`run_already_exists`, or `idempotency_conflict` for a changed
body). Streams are not replayed. Foreign objects return 404, missing/expired session
401, CSRF/origin failures 403. Input errors use 400/422; rate, storage and concurrency
bounds use 429; dependency availability uses 503. See OpenAPI for exact shapes.

## Errors (contract v1.1, RFC 9457)

Every error response is an RFC 9457 problem document
([ADR 030](../decisions/030-rfc-9457-problem-documents.md)). Send `Accept: application/problem+json` to
receive it with that content type; other clients get the same body as `application/json` (`Vary: Accept`).
The v1 members `code`, `message` and `request_id` are unchanged, so clients that ignore unknown members
need no change.

```json
{
  "type": "urn:portfolio-assistant:error:busy",
  "title": "Assistant busy",
  "status": 429,
  "detail": "The assistant is answering other questions. Try again in a few seconds.",
  "instance": "urn:request:0123456789abcdef0123456789abcdef",
  "code": "busy",
  "message": "The assistant is answering other questions. Try again in a few seconds.",
  "request_id": "0123456789abcdef0123456789abcdef",
  "retryable": true,
  "retry_after_s": 5,
  "messages": {
    "en": "The assistant is answering other questions. Try again in a few seconds.",
    "es": "El asistente está respondiendo otras preguntas. Inténtalo de nuevo en unos segundos."
  }
}
```

- `code` is a closed enum (OpenAPI `ErrorBody.code`); switch on it, never on `title` or text.
- Show `messages[locale]` to visitors. The text never contains request input.
- `retryable` says whether repeating the same request can succeed; `retry_after_s` (also sent as
  `Retry-After`) is advice in seconds, `null` when unknown. For `rate_limited` it is the hourly window.
- `X-Request-ID` equals `request_id`; quote it when reporting a problem. When the immediate peer is in
  `TRUSTED_PROXY_IPS` and sends an `X-Request-ID` of 32 hex digits or a canonical UUID, the API reuses it
  (lowercased, hyphens removed), so proxy and API logs share one ID; any other value or peer gets a fresh ID.
  The ID is a correlation value, not a uniqueness guarantee. The trusted proxy must generate or overwrite
  `X-Request-ID` (never forward a visitor's value), otherwise visitors could choose their own ID.
- In-stream failures stay the `run.failed` SSE event; since v1.1 its payload also carries `retryable`
  and `messages` (`en`, `es`). `retryable` invites an explicit visitor retry, never an automatic resubmit;
  an unlisted code is not retryable. Since v1.2 the payload is also an RFC 9457 problem document:
  `type` (`urn:portfolio-assistant:error:<code>`, closed vocabulary; an unlisted code reports
  `generation_failed`), `title`, `status` (nominal, never an HTTP status of the stream), `detail`
  (English text) and `instance` (`urn:run:<run_id>`). All are optional for older producers and `code`
  is unchanged.

One example per code: [`contracts/problem.examples.json`](../../contracts/problem.examples.json)
(generated by `contracts.export`, validated in the contract lane).

| Code | Status | Retryable | `retry_after_s` |
| --- | --- | --- | --- |
| `invalid_request` | 422 | no |  |
| `malformed_body` | 400 | no |  |
| `invalid_limit` | 400 | no |  |
| `invalid_content_type` | 415 | no |  |
| `invalid_analytics_selection` | 422 | no |  |
| `analytics_credentials_forbidden` | 400 | no |  |
| `request_timeout` | 408 | yes |  |
| `session_required` | 401 | no |  |
| `operations_unauthorized` | 401 | no |  |
| `csrf_denied` | 403 | no |  |
| `origin_denied` | 403 | no |  |
| `bootstrap_denied` | 403 | no |  |
| `not_found` | 404 | no |  |
| `analytics_disabled` | 404 | no |  |
| `feedback_overview_disabled` | 404 | no |  |
| `method_not_allowed` | 405 | no |  |
| `run_already_exists` | 409 | no |  |
| `idempotency_conflict` | 409 | no |  |
| `run_in_progress` | 409 | yes | 5 |
| `rate_limited` | 429 | yes | 3600 |
| `analytics_rate_limited` | 429 | yes | 60 |
| `conversation_limit` | 429 | no |  |
| `history_limit` | 429 | no |  |
| `busy` | 429 | yes | 5 |
| `knowledge_updating` | 503 | yes | 30 |
| `dependency_unavailable` | 503 | yes |  |
| `operations_unconfigured` | 503 | no |  |
| `operations_unavailable` | 503 | yes |  |

## Stream order

Each frame contains `event: <name>` followed by `data: <JSON>` and a blank line.
The envelope has `type`, `schema_version`, UUID run/conversation IDs, monotonically
increasing `sequence` starting at zero, UTC `timestamp` and a typed `payload`.

| Event | Payload | Order |
| --- | --- | --- |
| `run.started` | `{"state":"running"}` | First after successful claim |
| `run.status` | `{"phase":"evidence_found","sources":2}` | Before generation |
| `message.delta` | `{"text":"incremental text"}` | Zero or more |
| `message.completed` | Message ID, full content and citations | Only after atomic persistence |
| `run.completed` | `{"state":"completed"}` | Successful terminal |
| `run.failed` | `{"code":"generation_failed","retryable":true,"messages":{"en":"…","es":"…"},"type":"urn:portfolio-assistant:error:generation_failed","title":"Answer failed","status":502,"detail":"…","instance":"urn:run:<run_id>"}`; `retryable` and `messages` since v1.1, the RFC 9457 members `type`, `title`, `status`, `detail`, `instance` since v1.2 | Failure terminal |
| `run.cancelled` | `{}` | Cancellation terminal; may be first if claim was cancelled |

### Opt-in progress (contract v1.1)

Send `X-Assistant-Progress: 1` on the stream request (other values are ignored) to also receive `run.progress` events
([ADR 020](../decisions/020-opt-in-run-progress.md)); without the header the stream is exactly v1.
The payload is `{"phase":"retrieving"|"reading"|"writing"}`: `retrieving` follows `run.started`,
`reading` follows `run.status` (retrieval completed, even with zero sources), and `writing` comes before the first `message.delta` (or before
`message.completed` when there are no deltas). Progress events take sequence numbers like any other
event, never follow the terminal and carry no internal state. Example:
`opt_in_progress` in [`contracts/sse.examples.json`](../../contracts/sse.examples.json).

Exactly one terminal is sent when delivery is possible. Disconnects cannot receive
a terminal frame. Partial text is transient, not a saved assistant message. Storage
failure may delay persisted interruption until lease recovery. Cancel is checked
while the provider is silent. Requests can time out; clients should keep the run ID
and query state rather than implicitly resubmitting paid work.

Citations contain chunk identity, label, public URL, source kind, immutable source
commit, path and line range. They identify supplied evidence; they do not prove that
every live-model statement is entailed. Fixture output is literal excerpts or a
bilingual abstention. No hidden reasoning, graph state or internal tool payloads
are public progress events. Disable proxy buffering/cache for SSE.

Silent streams emit `: keep-alive` SSE comments every 15 seconds. Comments have
no event name or sequence ID; clients must ignore them while parsing named events.


## Optional native presentation metadata

`SendMessage` accepts the optional `context` object defined in OpenAPI. Keep
`locale` at the request root. Use the exact route/theme/presentation values and
untrusted-data semantics in the [native frontend handoff](frontend-handoff.md#native-portfolio-presentation-context--2026-10-10).
Absent or null context remains compatible; invalid objects return safe 422.
