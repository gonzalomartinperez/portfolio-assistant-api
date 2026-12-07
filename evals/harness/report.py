"""Eval reports: counts per stratum and locale; raw answer text never enters a report."""

import json
import os
from collections import defaultdict
from dataclasses import dataclass
from math import sqrt
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from evals.harness.result import GradeResult


@dataclass(frozen=True)
class ItemOutcome:
    """Graded result of one item in a run."""

    item_id: str
    locale: str
    strata: tuple[str, ...]
    grades: tuple[GradeResult, ...]
    status: str = "active"

    @property
    def passed(self) -> bool:
        """Return whether every grade passed."""
        return all(g.passed for g in self.grades)


SEALED_MIN_CELL = 5  # sealed reports hide cells smaller than this


def wilson_interval(passed: int, total: int, z: float = 1.96) -> list[float]:
    """Wilson score 95% interval for a pass rate; ``[0, 1]`` when there is no data."""
    if total == 0:
        return [0.0, 1.0]
    p = passed / total
    denominator = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    margin = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return [round(max(0.0, centre - margin), 4), round(min(1.0, centre + margin), 4)]


def build_report(
    outcomes: Sequence[ItemOutcome],
    *,
    tier: str,
    run_id: str,
    pins: Mapping[str, str] | None = None,
    sealed: bool = False,
) -> dict[str, object]:
    """Pure aggregation over the gate (active items); ``pins`` are recorded when known.

    Retired items are dropped and quarantined items are listed separately, outside
    every count. Each tally carries its pass rate and Wilson 95% interval.

    ``sealed`` (the holdout, assistant-quality.md section 6.2) keeps only aggregates: no item
    id appears anywhere, failures are counted per stratum and per assertion name.
    """

    def tally(rows: Sequence[ItemOutcome]) -> dict[str, object]:
        if sealed and len(rows) < SEALED_MIN_CELL:
            return {"suppressed": f"fewer than {SEALED_MIN_CELL} items"}
        passed = sum(r.passed for r in rows)
        return {
            "total": len(rows),
            "passed": passed,
            "wilson95": wilson_interval(passed, len(rows)),
        }

    quarantined = {o.item_id: o.passed for o in outcomes if o.status == "quarantined"}
    if tier == "holdout" and not sealed:
        raise ValueError("the holdout tier must be reported with sealed=True")
    outcomes = [o for o in outcomes if o.status == "active"]

    by_locale: dict[str, list[ItemOutcome]] = defaultdict(list)
    by_stratum: dict[str, list[ItemOutcome]] = defaultdict(list)
    for outcome in outcomes:
        by_locale[outcome.locale].append(outcome)
        for stratum in outcome.strata:
            by_stratum[stratum].append(outcome)
    failing_counts = {
        stratum: sum(not r.passed for r in rows)
        for stratum, rows in sorted(by_stratum.items())
        if any(not r.passed for r in rows) and (not sealed or len(rows) >= SEALED_MIN_CELL)
    }
    names: dict[str, int] = defaultdict(int)
    for outcome in outcomes:
        for grade in outcome.grades:
            if not grade.passed:
                names[grade.name] += 1
    return {
        "tier": tier,
        "run_id": run_id,
        "pins": dict(pins or {}),
        "quarantined": len(quarantined) if sealed else dict(sorted(quarantined.items())),
        "totals": tally(outcomes),
        "by_locale": {k: tally(v) for k, v in sorted(by_locale.items())},
        "by_stratum": {
            stratum: {
                **tally(rows),
                "by_locale": {
                    loc: tally([r for r in rows if r.locale == loc])
                    for loc in sorted({r.locale for r in rows})
                },
            }
            for stratum, rows in sorted(by_stratum.items())
        },
        "sealed": sealed,
        **(
            {
                "failing_counts_by_stratum": failing_counts,
                "failed_assertion_counts": names,
            }
            if sealed
            else {
                "failing_ids_by_stratum": {
                    stratum: sorted(r.item_id for r in rows if not r.passed)
                    for stratum, rows in sorted(by_stratum.items())
                    if any(not r.passed for r in rows)
                },
                "failed_assertions": {
                    o.item_id: [g.name for g in o.grades if not g.passed]
                    for o in outcomes
                    if not o.passed
                },
            }
        ),
    }


def write_report(report: Mapping[str, object], directory: Path) -> Path:
    """Write ``<tier>-<run_id>.json`` with mode 0600; refuse to overwrite."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{report['tier']}-{report['run_id']}.json"
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as output:
        output.write(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    return path
