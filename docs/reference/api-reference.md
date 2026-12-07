# API reference

> Generated from `contracts/openapi.json` for API version 1.2.0. Regenerate with `python -m scripts.render_api_reference` and check with `python -m scripts.render_api_reference --check`.

## Contents

- [Operations](#operations)
  - [`POST /api/v1/analytics/events`](#post-apiv1analyticsevents)
  - [`GET /api/v1/conversations`](#get-apiv1conversations)
  - [`POST /api/v1/conversations`](#post-apiv1conversations)
  - [`DELETE /api/v1/conversations/{conversation_id}`](#delete-apiv1conversationsconversation_id)
  - [`PATCH /api/v1/conversations/{conversation_id}`](#patch-apiv1conversationsconversation_id)
  - [`GET /api/v1/conversations/{conversation_id}/messages`](#get-apiv1conversationsconversation_idmessages)
  - [`POST /api/v1/conversations/{conversation_id}/messages/stream`](#post-apiv1conversationsconversation_idmessagesstream)
  - [`GET /api/v1/knowledge/suggestions`](#get-apiv1knowledgesuggestions)
  - [`POST /api/v1/messages/{message_id}/feedback`](#post-apiv1messagesmessage_idfeedback)
  - [`GET /api/v1/runs/{run_id}`](#get-apiv1runsrun_id)
  - [`POST /api/v1/runs/{run_id}/cancel`](#post-apiv1runsrun_idcancel)
  - [`DELETE /api/v1/session`](#delete-apiv1session)
  - [`GET /api/v1/session`](#get-apiv1session)
  - [`POST /api/v1/session`](#post-apiv1session)
  - [`GET /health/live`](#get-healthlive)
  - [`GET /health/ready`](#get-healthready)
  - [`GET /healthz`](#get-healthz)
  - [`GET /readyz`](#get-readyz)
- [Schemas](#schemas)
  - [`Citation`](#citation)
  - [`ConversationCreate`](#conversationcreate)
  - [`ConversationUpdate`](#conversationupdate)
  - [`ConversationView`](#conversationview)
  - [`ErrorBody`](#errorbody)
  - [`FeedbackCreate`](#feedbackcreate)
  - [`HealthView`](#healthview)
  - [`MessageContext`](#messagecontext)
  - [`MessagePage`](#messagepage)
  - [`MessageView`](#messageview)
  - [`Page`](#page)
  - [`ProblemMessages`](#problemmessages)
  - [`ProductEventBody`](#producteventbody)
  - [`ProductInteractionBody`](#productinteractionbody)
  - [`ReadinessView`](#readinessview)
  - [`RunView`](#runview)
  - [`SendMessage`](#sendmessage)
  - [`SessionView`](#sessionview)
  - [`StarterPrompt`](#starterprompt)
  - [`SuggestionsView`](#suggestionsview)

## Operations

### `POST /api/v1/analytics/events`

**Operation ID** `recordProductEvent`

**Summary** Record

Record one anonymous product event from the site. Disabled unless product analytics is on; send without credentials.

#### Request body

Required. `application/json` (`ProductEventBody | ProductInteractionBody`)

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `204` | Successful Response | — |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `415` | Unsupported Media Type | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Validation Error | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `GET /api/v1/conversations`

**Operation ID** `listConversations`

**Summary** List Conversations

List owned conversations, most recently updated first. Pass `next_cursor` back, URL-encoded, as `cursor`.

#### Parameters

| Name | In | Required | Type | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `limit` | query | No | `integer` | — | Default `30` | — |
| `cursor` | query | No | `string (date-time) \| null` | — | — | — |

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `200` | Successful Response | `application/json` (`Page`) |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `POST /api/v1/conversations`

**Operation ID** `createConversation`

**Summary** Create Conversation

Create an owned conversation (at most 100 per session).

#### Request body

Required. `application/json` (`ConversationCreate`)

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `200` | Successful Response | `application/json` (`ConversationView`) |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `DELETE /api/v1/conversations/{conversation_id}`

**Operation ID** `deleteConversation`

**Summary** Delete Conversation

Delete an owned conversation with its messages and runs.

#### Parameters

| Name | In | Required | Type | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `conversation_id` | path | Yes | `string (uuid)` | — | — | — |

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `204` | Successful Response | — |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `PATCH /api/v1/conversations/{conversation_id}`

**Operation ID** `renameConversation`

**Summary** Rename Conversation

Rename an owned conversation. Foreign conversations answer 404.

#### Parameters

| Name | In | Required | Type | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `conversation_id` | path | Yes | `string (uuid)` | — | — | — |

#### Request body

Required. `application/json` (`ConversationUpdate`)

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `200` | Successful Response | `application/json` (`ConversationView`) |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `GET /api/v1/conversations/{conversation_id}/messages`

**Operation ID** `listMessages`

**Summary** List Messages

List messages newest first, with citations on assistant messages. Pass `next_cursor` back, URL-encoded, as `cursor`.

#### Parameters

| Name | In | Required | Type | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `conversation_id` | path | Yes | `string (uuid)` | — | — | — |
| `limit` | query | No | `integer` | — | Default `50` | — |
| `cursor` | query | No | `string (date-time) \| null` | — | — | — |

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `200` | Successful Response | `application/json` (`MessagePage`) |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `POST /api/v1/conversations/{conversation_id}/messages/stream`

**Operation ID** `streamMessage`

**Summary** Stream Message

Ask a question and stream the answer as Server-Sent Events (`contracts/sse.schema.json`). Requires an `Idempotency-Key`; a repeated key returns 409 and is never replayed. Keep `X-Run-ID` to read or cancel the run. Send `X-Assistant-Progress: 1` for opt-in `run.progress` events.

#### Parameters

| Name | In | Required | Type | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `conversation_id` | path | Yes | `string (uuid)` | — | — | — |
| `idempotency-key` | header | Yes | `string` | — | — | Min length `8`, max length `128` |
| `x-assistant-progress` | header | No | `string \| null` | — | — | — |

#### Request body

Required. `application/json` (`SendMessage`)

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `200` | Successful Response | `application/json`, `text/event-stream` (`string`) |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `GET /api/v1/knowledge/suggestions`

**Operation ID** `getKnowledgeSuggestions`

**Summary** Get Knowledge Suggestions

Starter questions from the active public corpus for the requested locale (up to five).

#### Parameters

| Name | In | Required | Type | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `locale` | query | No | `string` | Allowed values are `"en"`, `"es"` | Default `"en"` | — |

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `200` | Successful Response | `application/json` (`SuggestionsView`) |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `POST /api/v1/messages/{message_id}/feedback`

**Operation ID** `recordFeedback`

**Summary** Record Feedback

Record up or down feedback on an owned assistant message.

#### Parameters

| Name | In | Required | Type | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `message_id` | path | Yes | `string (uuid)` | — | — | — |

#### Request body

Required. `application/json` (`FeedbackCreate`)

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `204` | Successful Response | — |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `GET /api/v1/runs/{run_id}`

**Operation ID** `getRun`

**Summary** Get Run

Read the state of an owned run, for example after a disconnect.

#### Parameters

| Name | In | Required | Type | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `run_id` | path | Yes | `string (uuid)` | — | — | — |

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `200` | Successful Response | `application/json` (`RunView`) |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `POST /api/v1/runs/{run_id}/cancel`

**Operation ID** `cancelRun`

**Summary** Cancel Run

Cancel a live owned run; idempotent, and a finished run is returned unchanged.

#### Parameters

| Name | In | Required | Type | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `run_id` | path | Yes | `string (uuid)` | — | — | — |

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `200` | Successful Response | `application/json` (`RunView`) |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `DELETE /api/v1/session`

**Operation ID** `deleteSession`

**Summary** Delete Session

Delete the session with its conversations, messages and runs, and clear the cookie.

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `204` | Successful Response | — |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `GET /api/v1/session`

**Operation ID** `getSession`

**Summary** Get Session

Restore the CSRF token and expiry of the current cookie session after a reload.

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `200` | Successful Response | `application/json` (`SessionView`) |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `POST /api/v1/session`

**Operation ID** `createSession`

**Summary** Create Session

Bootstrap an anonymous session. Requires `Content-Type: application/json` (send `{}`), a trusted `Origin` and `X-Session-Bootstrap: 1`; sets the HttpOnly session cookie and returns the CSRF token for later mutations.

#### Parameters

| Name | In | Required | Type | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `x-session-bootstrap` | header | No | `string \| null` | — | — | — |

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `200` | Successful Response | `application/json` (`SessionView`) |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `GET /health/live`

**Operation ID** `healthLive`

**Summary** Live

Liveness probe kept from v1; it performs no dependency I/O. Prefer `/healthz`.

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `200` | Successful Response | `application/json` |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `GET /health/ready`

**Operation ID** `healthReady`

**Summary** Ready

Readiness probe kept from v1: database schema, active corpus and graph. Prefer `/readyz`.

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `200` | Successful Response | `application/json` |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `GET /healthz`

**Operation ID** `healthz`

**Summary** Healthz

Liveness: the process answers, with the deployed source revision.

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `200` | Successful Response | `application/json` (`HealthView`) |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

### `GET /readyz`

**Operation ID** `readyz`

**Summary** Readyz

Readiness: dependencies answer; `schema_version` is the newest applied migration prefix.

#### Responses

| Status | Description | Media types and schemas |
| --- | --- | --- |
| `200` | Successful Response | `application/json` (`ReadinessView`) |
| `400` | Bad Request | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `401` | Unauthorized | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `403` | Forbidden | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `404` | Not Found | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `408` | Request Timeout | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `409` | Conflict | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `422` | Unprocessable Content | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `429` | Too Many Requests | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |
| `503` | Service Unavailable | `application/json` (`ErrorBody`), `application/problem+json` (`ErrorBody`) |

## Schemas

### `Citation`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `commit_sha` | `string \| null` | No | — | — | — | — |
| `end_line` | `integer \| null` | No | — | — | — | — |
| `id` | `string` | Yes | — | — | — | — |
| `label` | `string` | Yes | — | — | — | — |
| `path` | `string \| null` | No | — | — | — | — |
| `source_type` | `string` | Yes | — | Allowed values are `"page"`, `"code"` | — | — |
| `start_line` | `integer \| null` | No | — | — | — | — |
| `url` | `string` | Yes | — | — | — | — |

### `ConversationCreate`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `title` | `string` | No | — | — | Default `"New conversation"` | Max length `80` |

### `ConversationUpdate`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `title` | `string` | Yes | — | — | — | Min length `1`, max length `80` |

### `ConversationView`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `created_at` | `string (date-time)` | Yes | — | — | — | — |
| `id` | `string (uuid)` | Yes | — | — | — | — |
| `title` | `string` | Yes | — | — | — | — |
| `updated_at` | `string (date-time)` | Yes | — | — | — | — |

### `ErrorBody`

RFC 9457 problem details plus the v1 error members (`code`, `message`, `request_id`).

The component keeps its v1 name so generated consumer types stay stable.

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `code` | `string` | Yes | — | Allowed values are `"invalid_request"`, `"malformed_body"`, `"invalid_limit"`, `"invalid_content_type"`, `"invalid_analytics_selection"`, `"analytics_credentials_forbidden"`, `"request_timeout"`, `"session_required"`, `"operations_unauthorized"`, `"csrf_denied"`, `"origin_denied"`, `"bootstrap_denied"`, `"not_found"`, `"analytics_disabled"`, `"feedback_overview_disabled"`, `"method_not_allowed"`, `"run_already_exists"`, `"idempotency_conflict"`, `"run_in_progress"`, `"rate_limited"`, `"analytics_rate_limited"`, `"conversation_limit"`, `"history_limit"`, `"busy"`, `"knowledge_updating"`, `"dependency_unavailable"`, `"operations_unconfigured"`, `"operations_unavailable"` | — | — |
| `detail` | `string` | Yes | — | — | — | — |
| `instance` | `string` | Yes | — | — | — | Pattern `"^urn:request:[0-9a-f]{32}$"` |
| `message` | `string` | Yes | — | — | — | — |
| `messages` | `ProblemMessages` | Yes | — | — | — | — |
| `request_id` | `string` | Yes | — | — | — | Pattern `"^[0-9a-f]{32}$"` |
| `retry_after_s` | `integer \| null` | Yes | — | — | — | `integer`: minimum `1.0` |
| `retryable` | `boolean` | Yes | — | — | — | — |
| `status` | `integer` | Yes | — | — | — | Minimum `400.0`, maximum `599.0` |
| `title` | `string` | Yes | — | — | — | — |
| `type` | `string` | Yes | — | — | — | Pattern `"^urn:portfolio-assistant:error:[a-z_]+$"` |

### `FeedbackCreate`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `rating` | `string` | Yes | — | Allowed values are `"up"`, `"down"` | — | — |

### `HealthView`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `status` | `string` | Yes | — | Constant value `"ok"` | — | — |
| `version` | `string` | Yes | — | — | — | — |

### `MessageContext`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `current_path` | `string` | Yes | — | Allowed values are `"/"`, `"/about"`, `"/work"`, `"/work/filomena"`, `"/education"`, `"/cv"`, `"/contact"`, `"/stack"`, `"/assistant"`, `"/es"`, `"/es/about"`, `"/es/work"`, `"/es/work/filomena"`, `"/es/education"`, `"/es/cv"`, `"/es/contact"`, `"/es/stack"`, `"/es/assistant"` | — | — |
| `opened_path` | `string` | Yes | — | Allowed values are `"/"`, `"/about"`, `"/work"`, `"/work/filomena"`, `"/education"`, `"/cv"`, `"/contact"`, `"/stack"`, `"/assistant"`, `"/es"`, `"/es/about"`, `"/es/work"`, `"/es/work/filomena"`, `"/es/education"`, `"/es/cv"`, `"/es/contact"`, `"/es/stack"`, `"/es/assistant"` | — | — |
| `presentation` | `string` | Yes | — | Allowed values are `"compact"`, `"expanded"`, `"page"` | — | — |
| `theme` | `string` | Yes | — | Allowed values are `"dark"`, `"light"` | — | — |

No additional properties.

### `MessagePage`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `items` | `array<MessageView>` | Yes | — | — | — | — |
| `next_cursor` | `string \| null` | No | — | — | — | — |

### `MessageView`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `citations` | `array<Citation>` | No | — | — | Default `[]` | — |
| `content` | `string` | Yes | — | — | — | — |
| `created_at` | `string (date-time)` | Yes | — | — | — | — |
| `id` | `string (uuid)` | Yes | — | — | — | — |
| `role` | `string` | Yes | — | Allowed values are `"user"`, `"assistant"` | — | — |

### `Page`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `items` | `array<ConversationView>` | Yes | — | — | — | — |
| `next_cursor` | `string \| null` | No | — | — | — | — |

### `ProblemMessages`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `en` | `string` | Yes | — | — | — | Min length `1` |
| `es` | `string` | Yes | — | — | — | Min length `1` |

No additional properties.

### `ProductEventBody`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `event_id` | `string` | Yes | — | — | — | Pattern `"^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$"` |
| `event_name` | `string` | Yes | — | Allowed values are `"page_view"`, `"navigation_click"`, `"section_open"`, `"cv_link_open"`, `"contact_link_open"`, `"company_link_open"` | — | — |
| `locale` | `string` | Yes | — | Allowed values are `"en"`, `"es"` | — | — |
| `project` | `string` | Yes | — | Constant value `"portfolio"` | — | — |
| `schema_version` | `integer` | Yes | — | Constant value `1` | — | — |
| `section` | `string` | Yes | — | Allowed values are `"home"`, `"about"`, `"work"`, `"filomena"`, `"stack"`, `"education"`, `"cv"`, `"contact"` | — | — |
| `source` | `string` | Yes | — | Constant value `"site"` | — | — |
| `target` | `string \| null` | No | — | Allowed values are `"en"`, `"es"`, `"email"`, `"linkedin"`, `"github"`, `"rampy"`, `"teamcubation"`, `"cooperativa-obrera"`, `"independent"` | — | — |

No additional properties.

### `ProductInteractionBody`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `cell_x` | `integer \| null` | No | — | — | — | `integer`: minimum `0.0`, maximum `7.0` |
| `cell_y` | `integer \| null` | No | — | — | — | `integer`: minimum `0.0`, maximum `7.0` |
| `event_id` | `string` | Yes | — | — | — | Pattern `"^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$"` |
| `event_name` | `string` | Yes | — | Allowed values are `"public_click"`, `"section_exposure"` | — | — |
| `layout_revision` | `string` | Yes | — | Constant value `"portfolio-v1"` | — | — |
| `locale` | `string` | Yes | — | Allowed values are `"en"`, `"es"` | — | — |
| `project` | `string` | Yes | — | Constant value `"portfolio"` | — | — |
| `region_id` | `string` | Yes | — | Allowed values are `"site-header"`, `"site-footer"`, `"home-featured"`, `"home-experience"`, `"home-about"`, `"home-education"`, `"home-contact"`, `"about-story"`, `"about-focus"`, `"about-principles"`, `"about-opportunities"`, `"work-rampy"`, `"work-teamcubation"`, `"work-cooperativa"`, `"work-independent"`, `"work-projects"`, `"filomena-problem"`, `"filomena-approach"`, `"filomena-outcomes"`, `"filomena-evidence"`, `"stack-catalogue"`, `"stack-scope"`, `"education-degree"`, `"education-curriculum"`, `"education-credentials"`, `"education-evidence"`, `"cv-downloads"`, `"cv-summary"`, `"contact-channels"`, `"contact-resume"` | — | — |
| `schema_version` | `integer` | Yes | — | Constant value `2` | — | — |
| `section` | `string` | Yes | — | Allowed values are `"home"`, `"about"`, `"work"`, `"filomena"`, `"stack"`, `"education"`, `"cv"`, `"contact"` | — | — |
| `source` | `string` | Yes | — | Constant value `"site"` | — | — |
| `viewport` | `string` | Yes | — | Allowed values are `"mobile"`, `"tablet"`, `"desktop"` | — | — |

No additional properties.

### `ReadinessView`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `schema_version` | `string \| null` | Yes | — | — | — | — |
| `status` | `string` | Yes | — | Constant value `"ok"` | — | — |
| `version` | `string` | Yes | — | — | — | — |

### `RunView`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `conversation_id` | `string (uuid)` | Yes | — | — | — | — |
| `created_at` | `string (date-time)` | Yes | — | — | — | — |
| `error_code` | `string \| null` | No | — | — | — | — |
| `id` | `string (uuid)` | Yes | — | — | — | — |
| `message_id` | `string (uuid) \| null` | No | — | — | — | — |
| `state` | `string` | Yes | — | Allowed values are `"pending"`, `"running"`, `"completed"`, `"failed"`, `"cancelled"`, `"interrupted"` | — | — |
| `updated_at` | `string (date-time)` | Yes | — | — | — | — |

### `SendMessage`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `content` | `string` | Yes | — | — | — | Min length `1`, max length `4000` |
| `context` | `MessageContext \| null` | No | — | — | — | — |
| `locale` | `string` | No | — | Allowed values are `"en"`, `"es"` | Default `"en"` | — |

### `SessionView`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `csrf_token` | `string` | Yes | — | — | — | — |
| `expires_at` | `string (date-time)` | Yes | — | — | — | — |
| `retention_days` | `integer` | No | — | — | Default `7` | — |

### `StarterPrompt`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `id` | `string` | Yes | — | — | — | Pattern `"^[a-z0-9-]{1,80}$"` |
| `question` | `string` | Yes | — | — | — | Min length `1`, max length `500` |
| `topic` | `string` | Yes | — | Allowed values are `"profile"`, `"experience"`, `"projects"`, `"education"`, `"achievement"` | — | — |

### `SuggestionsView`

| Name | Type | Required | Description | Allowed values | Default | Constraints |
| --- | --- | --- | --- | --- | --- | --- |
| `corpus_version` | `string` | Yes | — | — | — | Min length `1`, max length `100` |
| `items` | `array<StarterPrompt>` | Yes | — | — | — | — |
| `source_commit` | `string` | Yes | — | — | — | Pattern `"^[0-9a-f]{40}$"` |
