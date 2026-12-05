"""Small storage capability for bounded anonymous product counts."""

from typing import TYPE_CHECKING, Literal, Protocol

if TYPE_CHECKING:
    from portfolio_assistant.domain.analytics import ProductEvent
    from portfolio_assistant.domain.analytics_interactions import PublicInteraction
    from portfolio_assistant.domain.analytics_report import AnalyticsQuery, ProductReport


class ProductAnalyticsPort(Protocol):
    """Write port that records product analytics events."""

    def record(
        self, event: ProductEvent | PublicInteraction, country: str = "unknown"
    ) -> Literal["accepted", "duplicate", "limited"]:
        """Record an event for a country; report accepted, duplicate or limited."""


def accept_event(
    port: ProductAnalyticsPort,
    event: ProductEvent | PublicInteraction,
    country: str = "unknown",
) -> None:
    """Record an event, rejecting it when the port reports the rate limit was hit."""
    from portfolio_assistant.domain.errors import RejectedError

    if port.record(event, country) == "limited":
        raise RejectedError("analytics_rate_limited", 429)


class ProductAnalyticsReadPort(Protocol):
    """Read port that builds product analytics reports."""

    def report(self, query: AnalyticsQuery) -> ProductReport:
        """Build the product report for a query."""


def read_product_report(port: ProductAnalyticsReadPort, query: AnalyticsQuery) -> ProductReport:
    """Return the product report that the port builds for a query."""
    return port.report(query)
