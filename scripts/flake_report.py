"""Thirty-day flake report from GitHub Actions run history (scorecard criterion D3.flaky_30d).

A run is flaky when it needed a re-run to pass: the final attempt succeeded with `run_attempt`
above one. Runs that failed without a later success are real failures, not flakes. Every flaky
run is listed with its workflow, commit and link, so quarantine decisions have evidence.

Usage: python -m scripts.flake_report --repo OWNER/REPO --out artifacts/flaky.json
"""

import argparse
import json
import subprocess
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

WINDOW_DAYS = 30
SCOPE = ("ci", "nightly", "mutation-weekly", "load-nightly", "cross-repo")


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
        "flaky": len(flaky),
        "flaky_runs": flaky,
    }


def fetch_runs(repo: str, now: datetime) -> list[dict[str, object]]:
    """List workflow runs created inside the window through the GitHub API (needs `gh`)."""
    since = (now - timedelta(days=WINDOW_DAYS)).date().isoformat()
    command = [
        "gh",
        "api",
        "--paginate",
        f"repos/{repo}/actions/runs?per_page=100&created=>={since}",
        "--jq",
        ".workflow_runs[] | {name, head_sha, run_attempt, conclusion, created_at, html_url}",
    ]
    out = subprocess.run(command, check=True, capture_output=True, text=True).stdout
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    now = datetime.now(UTC)
    summary = summarize(fetch_runs(args.repo, now), now)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"flake report: {summary['flaky']} flaky of {summary['runs']} runs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
