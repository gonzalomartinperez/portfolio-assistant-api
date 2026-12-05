"""Thirty-day run-history report: flaky runs (D3.flaky_30d) and pull request CI duration (D4).

A run is flaky when it needed a re-run to pass: the final attempt succeeded with `run_attempt`
above one. Runs that failed without a later success are real failures, not flakes. Every flaky
run is listed with its workflow, commit and link, so quarantine decisions have evidence.

Usage: python -m scripts.flake_report --repo OWNER/REPO --out artifacts/flaky.json
"""

import argparse
import json
import statistics
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

WINDOW_DAYS = 30
# Workflow `name:` values exactly as GitHub reports them in the runs API.
PR_WORKFLOW = "CI"
SCOPE = (
    PR_WORKFLOW,
    "nightly",
    "Weekly mutation tests",
    "load-nightly",
    "Cross-repository compatibility",
)
# The runs API returns at most 1000 results per query, so the window is fetched in slices.
SLICE_DAYS = 7
API_RESULT_CAP = 1000


def flaky_runs(
    runs: Iterable[Mapping[str, object]], scope: Sequence[str] = SCOPE
) -> list[dict[str, object]]:
    """Return the runs of `scope` workflows that passed only after a re-run."""
    found = []
    for run in runs:
        if run.get("conclusion") != "success" or int(str(run.get("run_attempt") or 1)) < 2:
            continue
        workflow = str(run.get("name"))
        if scope and workflow not in scope:
            continue
        found.append(
            {
                "workflow": workflow,
                "sha": str(run.get("head_sha"))[:7],
                "attempts": run["run_attempt"],
                "url": run.get("html_url"),
            }
        )
    return found


def minutes(run: Mapping[str, object]) -> float | None:
    """Wall-clock minutes of one run, or None when its timestamps are missing."""
    started, ended = run.get("run_started_at"), run.get("updated_at")
    if not started or not ended:
        return None
    delta = datetime.fromisoformat(str(ended)) - datetime.fromisoformat(str(started))
    return delta.total_seconds() / 60


def pull_request_duration(runs: Iterable[Mapping[str, object]]) -> dict[str, object]:
    """Median and 95th percentile of successful pull request `CI` runs, in minutes."""
    values = sorted(
        value
        for run in runs
        if run.get("name") == PR_WORKFLOW
        and run.get("event") == "pull_request"
        and run.get("conclusion") == "success"
        and (value := minutes(run)) is not None
    )
    if not values:
        return {"count": 0, "p50_minutes": None, "p95_minutes": None}
    p95 = (
        statistics.quantiles(values, n=20, method="inclusive")[-1] if len(values) > 1 else values[0]
    )
    return {
        "count": len(values),
        "p50_minutes": round(statistics.median(values), 1),
        "p95_minutes": round(p95, 1),
    }


def summarize(
    runs: Sequence[Mapping[str, object]], now: datetime, scope: Sequence[str] = SCOPE
) -> dict[str, object]:
    """Window the runs, count flakes, and keep the denominators for a rate."""
    since = now - timedelta(days=WINDOW_DAYS)
    window = [run for run in runs if str(run.get("created_at") or "") >= since.isoformat()]
    in_scope = [run for run in window if not scope or run.get("name") in scope]
    flaky = flaky_runs(window, scope)
    return {
        "window_days": WINDOW_DAYS,
        "runs": len(in_scope),
        # No eligible run means nothing was measured: report null, never a passing zero.
        "flaky": len(flaky) if in_scope else None,
        "flaky_runs": flaky,
        "pr_ci": pull_request_duration(window),
    }


def window_slices(now: datetime) -> list[tuple[str, str]]:
    """Disjoint inclusive `(first, last)` ISO dates that together cover the window."""
    first = (now - timedelta(days=WINDOW_DAYS)).date()
    last = now.date()
    slices = []
    while first <= last:
        end = min(first + timedelta(days=SLICE_DAYS - 1), last)
        slices.append((first.isoformat(), end.isoformat()))
        first = end + timedelta(days=1)
    return slices


def fetch_slice(repo: str, first: date, last: date) -> list[dict[str, object]]:
    """Runs created in the inclusive dates; a capped slice is split by day, recursively."""
    command = [
        "gh",
        "api",
        "--paginate",
        f"repos/{repo}/actions/runs?per_page=100&created={first.isoformat()}..{last.isoformat()}",
        "--jq",
        ".workflow_runs[] | {id, name, event, head_sha, run_attempt, conclusion, created_at, run_started_at, updated_at, html_url}",
    ]
    out = subprocess.run(command, check=True, capture_output=True, text=True).stdout
    batch = [json.loads(line) for line in out.splitlines() if line.strip()]
    if len(batch) < API_RESULT_CAP:
        return batch
    if first == last:
        # The API silently truncates here; fail loudly so the scorecard shows "unmeasured".
        raise ValueError(f"day {first} reached the {API_RESULT_CAP}-run API cap")
    middle = first + (last - first) // 2
    return fetch_slice(repo, first, middle) + fetch_slice(repo, middle + timedelta(days=1), last)


def fetch_runs(repo: str, now: datetime) -> list[dict[str, object]]:
    """List workflow runs created inside the window through the GitHub API (needs `gh`)."""
    runs: dict[object, dict[str, object]] = {}
    for first, last in window_slices(now):
        batch = fetch_slice(repo, date.fromisoformat(first), date.fromisoformat(last))
        runs.update({run.get("id", len(runs)): run for run in batch})
    return list(runs.values())


def main(argv: Sequence[str] | None = None) -> int:
    """Write the report; an unreachable API leaves no artifact and still exits zero."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    now = datetime.now(UTC)
    try:
        runs = fetch_runs(args.repo, now)
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        # No artifact means the scorecard reports the criteria as missing, never as a pass.
        print(f"flake report unavailable: {type(error).__name__}", file=sys.stderr)
        return 0
    summary = summarize(runs, now)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"flake report: {summary['flaky']} flaky of {summary['runs']} runs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
