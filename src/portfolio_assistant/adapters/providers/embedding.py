"""Deterministic fixture embeddings and OpenAI embeddings with ledger accounting."""

import asyncio
import hashlib
import math
import re
from typing import TYPE_CHECKING, Protocol

from openai import APIError, AsyncOpenAI, OpenAI

from portfolio_assistant.domain.errors import ProviderUnavailableError

if TYPE_CHECKING:
    from uuid import UUID


def embed(text: str) -> str:
    """Return a normalized 64-dimension hashed bag-of-words vector as a pgvector literal."""
    values = [0.0] * 64
    for word in re.findall(r"[\w]+", text.lower()):
        digest = hashlib.sha256(word.encode()).digest()
        values[digest[0] % 64] += -1 if digest[1] & 1 else 1
    norm = math.sqrt(sum(value * value for value in values)) or 1
    return "[" + ",".join(str(value / norm) for value in values) + "]"


class FixtureEmbeddings:
    """Deterministic offline embeddings built from hashed words."""

    provider = "fixture"
    model = "hash64-v1"
    dimensions = 64

    def encode(self, text: str, purpose: str) -> tuple[float, ...]:  # noqa: ARG002, RUF100 - embeddings port signature; the fixture ignores the purpose
        """Encode text into the fixture vector; the purpose is ignored."""
        return tuple(float(value) for value in embed(text)[1:-1].split(","))

    async def query(self, text: str) -> tuple[float, ...]:
        """Encode a query text into the fixture vector."""
        return self.encode(text, "query")


class EmbeddingLedger(Protocol):
    """Ledger that reserves and settles embedding spend."""

    def reserve_embedding(self, maximum_tokens: int, purpose: str) -> UUID:
        """Reserve budget for an embedding and return its identifier."""

    def settle_embedding(self, identifier: UUID, tokens: int) -> None:
        """Settle a reservation with the tokens actually used."""


class OpenAIEmbeddings:
    """OpenAI text-embedding-3-small embeddings with spend accounting."""

    provider = "openai"
    model = "text-embedding-3-small"
    dimensions = 1536

    def __init__(
        self,
        client: OpenAI,
        accounting: EmbeddingLedger,
        async_client: AsyncOpenAI | None = None,
    ) -> None:
        """Store the synchronous client, ledger and optional asynchronous client."""
        self.client = client
        self.accounting = accounting
        self.async_client = async_client

    def encode(self, text: str, purpose: str) -> tuple[float, ...]:
        """Embed text synchronously, reserving and settling spend.

        Raises:
            ValueError: If the input is empty, over 8000 bytes or the response is invalid.
            ProviderUnavailableError: If the provider call fails.
        """
        if not text or len(text.encode("utf-8")) > 8000:
            raise ValueError("embedding input must contain at most 8000 bytes")
        identifier = self.accounting.reserve_embedding(len(text.encode("utf-8")), purpose)
        try:
            response = self.client.embeddings.create(
                model=self.model,
                input=text,
                dimensions=self.dimensions,
            )
        except APIError:
            raise ProviderUnavailableError("provider_unavailable") from None
        values = response.data[0].embedding if len(response.data) == 1 else []
        if len(values) != self.dimensions or any(not math.isfinite(v) for v in values):
            raise ValueError("invalid embedding response")
        self.accounting.settle_embedding(identifier, response.usage.total_tokens)
        return tuple(values)

    async def query(self, text: str) -> tuple[float, ...]:
        """Embed a query asynchronously, reserving and settling spend.

        Raises:
            RuntimeError: If no asynchronous client was provided.
            ValueError: If the input is empty, over 8000 bytes or the response is invalid.
            ProviderUnavailableError: If the provider call fails.
        """
        if self.async_client is None:
            raise RuntimeError("query embedding requires an asynchronous client")
        if not text or len(text.encode("utf-8")) > 8000:
            raise ValueError("embedding input must contain at most 8000 bytes")
        identifier = await asyncio.to_thread(
            self.accounting.reserve_embedding, len(text.encode("utf-8")), "query"
        )
        try:
            response = await self.async_client.embeddings.create(
                model=self.model, input=text, dimensions=self.dimensions
            )
        except APIError:
            raise ProviderUnavailableError("provider_unavailable") from None
        values = response.data[0].embedding if len(response.data) == 1 else []
        if len(values) != self.dimensions or any(not math.isfinite(value) for value in values):
            raise ValueError("invalid embedding response")
        await asyncio.to_thread(
            self.accounting.settle_embedding, identifier, response.usage.total_tokens
        )
        return tuple(values)


def vector(values: tuple[float, ...]) -> str:
    """Format finite floats as a pgvector literal.

    Raises:
        ValueError: If any value is not finite.
    """
    if any(not math.isfinite(value) for value in values):
        raise ValueError("vector must be finite")
    return "[" + ",".join(str(value) for value in values) + "]"
