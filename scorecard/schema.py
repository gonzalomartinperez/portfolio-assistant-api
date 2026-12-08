"""Typed shapes of the scorecard, its ratchet files and the check rows."""

from typing import NotRequired, TypedDict


class Metric(TypedDict):
    """One measured value; `sha` and `run` are present when a CI artifact produced it."""

    value: float | None
    status: str
    source: str
    sha: NotRequired[str | None]
    run: NotRequired[str | None]


class Criterion(TypedDict):
    """One rubric criterion with its verdict (`pass`, `fail` or `unmet`)."""

    axis: str
    status: str
    value: float | bool | None
    rule: str


class Judged(TypedDict):
    """The latest judged score file, when there is one."""

    source: str | None
    scores: dict[str, int] | None
    status: str


class Scorecard(TypedDict):
    """The document `scorecard collect` writes."""

    schema: int
    generated: str
    sha: str | None
    receipts: dict[str, dict[str, object]] | None
    metrics: dict[str, Metric]
    criteria: dict[str, Criterion]
    judged: Judged


class Pointer(TypedDict):
    """A ratchet whose bound lives in another JSON file."""

    file: str
    key: str


class RatchetEntry(TypedDict):
    """One metric of a ratchet file."""

    direction: str
    value: NotRequired[float | None]
    source: NotRequired[str]
    pointer: NotRequired[Pointer]
    required: NotRequired[bool]


class RatchetFile(TypedDict):
    """A `scorecard/ratchets/*.json` file."""

    schema: int
    metrics: dict[str, RatchetEntry]


class Row(TypedDict):
    """One line of the ratchet check table."""

    metric: str
    direction: str
    ratchet: float | None
    current: float | None
    status: str
