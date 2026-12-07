"""Read-only, content-free signals for human review; no training operation."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class FeedbackSummary:
    """Counts of positive and negative feedback observed at a point in time."""

    observed_at: str
    up: int
    down: int


class FeedbackReadPort(Protocol):
    """Read port for the feedback summary."""

    def read(self) -> FeedbackSummary:
        """Return the current feedback summary."""
