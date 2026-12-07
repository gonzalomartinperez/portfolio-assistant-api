"""Optional public technical context, separate from career evidence and authority."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from portfolio_assistant.domain.web_policy import WebTopic, approved_web_url, technical_topic

if TYPE_CHECKING:
    from uuid import UUID


class SearchAccounting(Protocol):
    """Port that accounts for the cost of a web search."""

    async def reserve(self) -> UUID:
        """Reserve search fee plus bounded model tokens before network I/O."""
        ...

    async def settle(
        self, identifier: UUID, input_tokens: int, output_tokens: int, calls: int
    ) -> None:
        """Unknown/interrupted usage retains its reservation."""
        ...


@dataclass(frozen=True)
class WebReference:
    """Title and URL of a public web page."""

    title: str
    url: str


@dataclass(frozen=True)
class WebSupplement:
    """Short text from a web search with its references."""

    topic: str
    text: str
    references: tuple[WebReference, ...]


class WebSearch(Protocol):
    """Port that searches the web for one fixed technical topic."""

    async def search(self, topic: WebTopic) -> WebSupplement | None:
        """Read one fixed public query; no visitor data, actions or automatic retry."""
        ...


async def supplement(
    question: str, evidence: str, search: WebSearch | None
) -> WebSupplement | None:
    """Return web context for a technical topic found in the question, if allowed."""
    topic = technical_topic(question, evidence) if search else None
    if not topic or not search:
        return None
    result = await search.search(topic)
    if (
        not result
        or result.topic != topic.name
        or not 1 <= len(result.text) <= 6000
        or not 1 <= len(result.references) <= 4
        or any(
            not 1 <= len(ref.title) <= 160 or not approved_web_url(ref.url, topic)
            for ref in result.references
        )
    ):
        return None
    return result
