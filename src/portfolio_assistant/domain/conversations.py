"""Conversation, message, session and run records."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import datetime
    from uuid import UUID


@dataclass(frozen=True)
class Session:
    """An anonymous visitor session with its CSRF token and expiry."""

    id: UUID
    csrf_token: str
    expires_at: datetime


@dataclass(frozen=True)
class Conversation:
    """A conversation owned by a session."""

    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class Message:
    """A message in a conversation with its citations."""

    id: UUID
    role: str
    content: str
    citations: list[dict[str, object]]
    created_at: datetime


@dataclass(frozen=True)
class Run:
    """The persisted state of one answer run."""

    id: UUID
    conversation_id: UUID
    state: str
    message_id: UUID | None
    error_code: str | None
    created_at: datetime
    updated_at: datetime
