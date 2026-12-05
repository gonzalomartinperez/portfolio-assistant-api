"""Current ratings on retained answers, without reading their content or IDs."""

from typing import TYPE_CHECKING

from portfolio_assistant.application.feedback import FeedbackSummary

if TYPE_CHECKING:
    from portfolio_assistant.adapters.postgres.db import Connect
    from portfolio_assistant.application.clock import Clock


class PostgresFeedback:
    """PostgreSQL reader of aggregate answer ratings."""

    def __init__(self, connection: Connect, *, clock: Clock) -> None:
        """Store the connection factory and the clock."""
        self.clock = clock
        self.connection = connection

    def read(self) -> FeedbackSummary:
        """Return the counts of up and down ratings with the current time."""
        with self.connection() as conn:
            conn.execute("SET LOCAL statement_timeout='1000ms'")
            row = conn.execute(
                "SELECT count(*) FILTER (WHERE f.rating='up') AS up,count(*) FILTER (WHERE f.rating='down') AS down FROM feedback f JOIN messages m ON m.id=f.message_id WHERE m.role='assistant' AND m.created_at>=now()-interval '7 days'"
            ).fetchone()
        return FeedbackSummary(self.clock.now().isoformat(), row["up"], row["down"])
