"""Search shares the atomic monthly ledger; no unknown usage is treated as free."""

import asyncio
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from portfolio_assistant.adapters.postgres.ledger import MONTHLY_SPEND_SQL
from portfolio_assistant.domain.errors import BudgetExhaustedError

if TYPE_CHECKING:
    from portfolio_assistant.adapters.postgres.db import Connect
    from portfolio_assistant.domain.web_budget import WebBudget


class WebAccounting:
    """Web search reservations and settlements in the shared spend ledger."""

    def __init__(self, connection: Connect, budget: WebBudget) -> None:
        """Store the connection factory and web budget."""
        self.connection = connection
        self.budget = budget

    async def reserve(self) -> UUID:
        """Reserve the maximum search cost and return its ledger id.

        Raises:
            BudgetExhaustedError: If the reservation would exceed the monthly cutoff.
        """

        def operation() -> UUID:
            identifier = uuid4()
            with self.connection() as conn:
                conn.execute("SELECT pg_advisory_xact_lock(472019)")
                spent = conn.execute(MONTHLY_SPEND_SQL).fetchone()["amount"]
                if spent + self.budget.maximum > self.budget.cutoff:
                    raise BudgetExhaustedError()
                conn.execute(
                    "INSERT INTO spend_ledger(id,kind,reserved_usd) VALUES (%s,%s,%s)",
                    (identifier, "web_search", self.budget.maximum),
                )
            return identifier

        return await asyncio.to_thread(operation)

    async def settle(
        self, identifier: UUID, input_tokens: int, output_tokens: int, calls: int
    ) -> None:
        """Record the actual cost of a search from its token usage and call count."""
        cost = self.budget.cost(input_tokens, output_tokens, calls)

        def operation() -> None:
            with self.connection() as conn:
                conn.execute(
                    "UPDATE spend_ledger SET actual_usd=%s,input_tokens=%s,output_tokens=%s WHERE id=%s AND kind='web_search' AND actual_usd IS NULL",
                    (cost, input_tokens, output_tokens, identifier),
                )

        await asyncio.to_thread(operation)
