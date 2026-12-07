"""Public v1 stream payloads; framework-private events never cross this boundary."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from portfolio_assistant.presentation.models import Citation
from portfolio_assistant.presentation.problems import ProblemMessages


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StartedPayload(Payload):
    state: Literal["running"]


class StatusPayload(Payload):
    phase: Literal["evidence_found"]
    sources: int = Field(ge=0, le=5)


class ProgressPayload(Payload):
    phase: Literal["retrieving", "reading", "writing"]


class DeltaPayload(Payload):
    text: str


class MessagePayload(Payload):
    message_id: UUID
    content: str
    citations: list[Citation]


class CompletedPayload(Payload):
    state: Literal["completed"]


class FailedPayload(Payload):
    code: str
    # Contract v1.1 (ADR 030): always sent by this server; optional for older producers.
    retryable: bool | None = None
    messages: ProblemMessages | None = None
    # Contract v1.2 (ADR 030 amendment): RFC 9457 members, always sent by this server.
    type: str | None = Field(default=None, pattern=r"^urn:portfolio-assistant:error:[a-z_]+$")
    title: str | None = None
    status: int | None = Field(default=None, ge=400, le=599)
    detail: str | None = None
    instance: str | None = Field(default=None, pattern=r"^urn:run:[0-9a-f-]{36}$")


class Envelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["1"] = "1"
    run_id: UUID
    conversation_id: UUID
    sequence: int = Field(ge=0)
    timestamp: datetime


class Started(Envelope):
    type: Literal["run.started"]
    payload: StartedPayload


class Status(Envelope):
    type: Literal["run.status"]
    payload: StatusPayload


class Progress(Envelope):
    """Opt-in (`X-Assistant-Progress: 1`); never sent to v1 clients (ADR 020)."""

    type: Literal["run.progress"]
    payload: ProgressPayload


class Delta(Envelope):
    type: Literal["message.delta"]
    payload: DeltaPayload


class MessageCompleted(Envelope):
    type: Literal["message.completed"]
    payload: MessagePayload


class Completed(Envelope):
    type: Literal["run.completed"]
    payload: CompletedPayload


class Failed(Envelope):
    type: Literal["run.failed"]
    payload: FailedPayload


class Cancelled(Envelope):
    type: Literal["run.cancelled"]
    payload: Payload


StreamEvent = Annotated[
    Started | Status | Progress | Delta | MessageCompleted | Completed | Failed | Cancelled,
    Field(discriminator="type"),
]
events = TypeAdapter(StreamEvent)
