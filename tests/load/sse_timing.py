"""Pure SSE timing rules for the load client, importable without Locust."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

FIRST_DELTA = "message.delta"


def timing_rows(events: Iterable[tuple[str, float]], started: float) -> list[tuple[str, float]]:
    """Return `(row, seconds)` pairs for `(event type, timestamp)` pairs.

    `ttfe` is the time from the request to the first `message.delta`, the first byte of
    answer text a visitor sees, not to the first event (`run.started` arrives before any
    retrieval or generation). `gap` is the time between consecutive events.
    """
    rows: list[tuple[str, float]] = []
    last: float | None = None
    seen_delta = False
    for name, now in events:
        if name == FIRST_DELTA and not seen_delta:
            rows.append(("ttfe", now - started))
            seen_delta = True
        if last is not None:
            rows.append(("gap", now - last))
        last = now
    return rows
