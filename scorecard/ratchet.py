"""Ratchet files: per-metric direction, regression check and tighten-only rewrite."""

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    from scorecard.schema import RatchetEntry, RatchetFile, Row, Scorecard

DIRECTIONS = ("lower", "higher")


def load_ratchets(directory: Path) -> dict[Path, RatchetFile]:
    """Load the ratchet JSON files in a directory and validate each metric direction."""
    loaded: dict[Path, RatchetFile] = {
        p: json.loads(p.read_text()) for p in sorted(directory.glob("*.json"))
    }
    for path, ratchets in loaded.items():
        for key, entry in ratchets["metrics"].items():
            if entry.get("direction") not in DIRECTIONS:
                raise ValueError(
                    f'{path}: metric {key!r} direction must be "lower" or "higher", '
                    f"got {entry.get('direction')!r}"
                )
    return loaded


def limit(entry: RatchetEntry, root: Path) -> float | None:
    """Return the ratchet value, resolving a `pointer` into another JSON file."""
    pointer = entry.get("pointer")
    if pointer:
        data: dict[str, float | None] = json.loads((root / pointer["file"]).read_text())
        return data.get(pointer["key"])
    return entry.get("value")


def measured_value(current: Scorecard, key: str) -> float | None:
    """Return a metric's measured value, or None when the scorecard has no such metric."""
    found = current.get("metrics", {}).get(key)
    return found["value"] if found else None


def worse(direction: str, current: float, bound: float) -> bool:
    """Return whether the current value is worse than the bound for the direction."""
    return current > bound if direction == "lower" else current < bound


def check(current: Scorecard, directory: Path, root: Path) -> list[Row]:
    """Compare current metrics with every ratchet and return one status row per metric."""
    rows: list[Row] = []
    for ratchets in load_ratchets(directory).values():
        for key, entry in ratchets["metrics"].items():
            bound = limit(entry, root)
            value = measured_value(current, key)
            if value is None and entry.get("required"):
                status = "regressed"  # a required metric must always be produced
            elif bound is None:
                status = "unseeded"
            elif value is None:
                status = "unmet"
            elif worse(entry["direction"], value, bound):
                status = "regressed"
            else:
                status = "ok"
            rows.append(
                {
                    "metric": key,
                    "direction": entry["direction"],
                    "ratchet": bound,
                    "current": value,
                    "status": status,
                }
            )
    return rows


def format_table(rows: list[Row]) -> str:
    """Render ratchet rows as a fixed-width text table."""
    lines = [f"{'metric':38} {'dir':6} {'ratchet':>12} {'current':>12}  status"]
    lines.extend(
        f"{r['metric']:38} {r['direction']:6} {r['ratchet']!s:>12} "
        f"{r['current']!s:>12}  {r['status']}"
        for r in rows
    )
    return "\n".join(lines)


def tighten(current: Scorecard, directory: Path, root: Path) -> list[str]:  # noqa: ARG001, RUF100 - kept for symmetry with check()
    """Rewrite ratchets only where the measured value is better or newly seeded."""
    changes = []
    for path, ratchets in load_ratchets(directory).items():
        changed = False
        for key, entry in ratchets["metrics"].items():
            if "pointer" in entry:
                continue  # owned by the file it points to
            value = measured_value(current, key)
            bound = entry.get("value")
            if value is None or (bound is not None and not worse(entry["direction"], bound, value)):
                continue
            entry["value"] = value
            changes.append(f"{key}: {bound} -> {value}")
            changed = True
        if changed:
            path.write_text(json.dumps(ratchets, indent=2) + "\n")
    return changes
