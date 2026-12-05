"""Atomic monthly spend ledger for inference and embedding reservations."""

import asyncio
import json
import logging
from decimal import ROUND_CEILING, Decimal
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from portfolio_assistant.domain.errors import BudgetExhaustedError

if TYPE_CHECKING:
    from portfolio_assistant.adapters.postgres.db import Connect
    from portfolio_assistant.application.contracts import Usage
    from portfolio_assistant.domain.budget import Budget

MONTHLY_SPEND_SQL = (
    "SELECT coalesce(sum(coalesce(actual_usd,reserved_usd)),0) AS amount "
    "FROM spend_ledger WHERE created_at>=date_trunc('month',now(),'UTC')"
)


def reserve(run_id: str, amount: Decimal, *, connection: Connect, cutoff: Decimal) -> None:
    """Reserve an amount for a run unless it would pass the monthly cutoff.

    Raises:
        ValueError: If the amount is not finite and positive.
        BudgetExhaustedError: If the reservation would exceed the cutoff.
    """
    if amount <= 0 or not amount.is_finite():
        raise ValueError("reservation must be finite and positive")
    with connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(472019)")
        spent = conn.execute(MONTHLY_SPEND_SQL).fetchone()["amount"]
        if spent + amount > cutoff:
            raise BudgetExhaustedError()
        conn.execute(
            "INSERT INTO spend_ledger(id,run_id,kind,reserved_usd) VALUES (%s,%s,%s,%s)",
            (uuid4(), UUID(run_id), "inference", amount),
        )


def settle(
    run_id: str,
    input_tokens: int,
    output_tokens: int,
    *,
    connection: Connect,
    input_price: Decimal,
    output_price: Decimal,
    prompt_version: str | None = None,
) -> None:
    """Record a run's actual cost, rounded up, from its token usage.

    Raises:
        ValueError: If a token count is negative.
    """
    if input_tokens < 0 or output_tokens < 0:
        raise ValueError("usage cannot be negative")
    cost = (Decimal(input_tokens) * input_price + Decimal(output_tokens) * output_price) / Decimal(
        1000000
    )
    cost = cost.quantize(Decimal("0.000001"), rounding=ROUND_CEILING)
    with connection() as conn:
        conn.execute(
            "UPDATE spend_ledger SET actual_usd=%s,input_tokens=%s,output_tokens=%s WHERE run_id=%s",
            (cost, input_tokens, output_tokens, UUID(run_id)),
        )
    logging.getLogger("portfolio_assistant").info(
        json.dumps(
            {
                "operation": "usage_settled",
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cost_usd": str(cost),
                "prompt_version": prompt_version,
            }
        )
    )


class PostgresAccounting:
    """Async inference accounting backed by the spend ledger."""

    def __init__(self, connection: Connect, budget: Budget) -> None:
        """Store the connection factory and budget."""
        self.connection = connection
        self.budget = budget

    async def reserve(self, run_id: str) -> None:
        """Reserve the budget's per-run amount for a run."""
        await asyncio.to_thread(
            reserve,
            run_id,
            self.budget.reservation,
            connection=self.connection,
            cutoff=self.budget.cutoff,
        )

    async def settle(self, run_id: str, usage: Usage) -> None:
        """Settle a run's actual usage against its reservation."""
        await asyncio.to_thread(
            settle,
            run_id,
            usage.input_tokens,
            usage.output_tokens,
            connection=self.connection,
            input_price=self.budget.input_price,
            output_price=self.budget.output_price,
            prompt_version=usage.prompt_version,
        )


class EmbeddingAccounting:
    """Independent ledger entries also cover indexing without a conversation run."""

    def __init__(self, connection: Connect, monthly: Decimal, price: Decimal) -> None:
        """Store the connection factory, monthly cutoff and price per million tokens.

        Raises:
            ValueError: If the price is not finite and positive.
        """
        if not price.is_finite() or price <= 0:
            raise ValueError("embedding price must be positive")
        self.connection = connection
        self.monthly = monthly
        self.price = price

    def reserve_embedding(self, maximum_tokens: int, purpose: str) -> UUID:
        """Reserve ledger budget for an embedding of up to maximum_tokens and return its id.

        Raises:
            ValueError: If the purpose or token count is invalid.
            BudgetExhaustedError: If the reservation would exceed the monthly cutoff.
        """
        if purpose not in ("query", "index") or maximum_tokens <= 0:
            raise ValueError("invalid embedding reservation")
        amount = max(Decimal(maximum_tokens) * self.price / Decimal(1000000), Decimal("0.000001"))
        amount = amount.quantize(Decimal("0.000001"), rounding=ROUND_CEILING)
        identifier = uuid4()
        with self.connection() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(472019)")
            spent = conn.execute(MONTHLY_SPEND_SQL).fetchone()["amount"]
            if spent + amount > self.monthly:
                raise BudgetExhaustedError()
            conn.execute(
                "INSERT INTO spend_ledger(id,kind,reserved_usd) VALUES (%s,%s,%s)",
                (identifier, "embedding_" + purpose, amount),
            )
        return identifier

    def settle_embedding(self, identifier: UUID, tokens: int) -> None:
        """Record the actual token usage of an embedding reservation, once.

        Raises:
            ValueError: If tokens is negative.
        """
        if tokens < 0:
            raise ValueError("invalid embedding usage")
        with self.connection() as conn:
            conn.execute(
                "UPDATE spend_ledger SET actual_usd=%s,input_tokens=%s,output_tokens=0 WHERE id=%s AND actual_usd IS NULL",
                (
                    (Decimal(tokens) * self.price / Decimal(1000000)).quantize(
                        Decimal("0.000001"), rounding=ROUND_CEILING
                    ),
                    tokens,
                    identifier,
                ),
            )
