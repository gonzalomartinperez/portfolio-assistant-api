"""Fetch CI artifacts bound to a commit and write the scorecard inputs plus `receipts.json`.

The nightly scorecard does not re-run coverage, integration tests, image builds or mutation: those
lanes already ran in `CI` and `Weekly mutation tests`. This script downloads their artifacts through
`gh`, converts them into the files `scorecard collect` reads, and records for each file the workflow
run and commit that produced it. A `CI` artifact is accepted only from a successful run whose head
commit is exactly `--sha`; anything else leaves the input absent, so the metric stays unmeasured
instead of borrowing a number from another commit. The weekly mutation run is the latest successful
one, kept with its own commit so the table can say which revision it measured.

Usage: python -m scripts.ci_receipts --repo OWNER/REPO --sha SHA --out artifacts [--wait-minutes N]
"""

import argparse
import json
import math
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

CI_WORKFLOW = "ci.yml"
MUTATION_WORKFLOW = "mutation-weekly.yml"
CI_ARTIFACTS = ("coverage-combined", "coverage-integration", "image-sizes")
Gh = Callable[[Sequence[str]], str]


def run_gh(arguments: Sequence[str]) -> str:
    """Run one `gh` command and return its standard output."""
    return subprocess.run(["gh", *arguments], check=True, capture_output=True, text=True).stdout


def find_run(
    gh: Gh, repo: str, workflow: str, sha: str | None, *, sleep: Callable[[float], None], waits: int
) -> dict[str, Any] | None:
    """Return the newest successful run of a workflow, for `sha` when one is given.

    With a commit, a run that has not finished yet is waited for (`waits` polls of 60 s); a run
    that finished unsuccessfully ends the search because its artifacts are not evidence.
    """
    query = f"repos/{repo}/actions/workflows/{workflow}/runs?per_page=20"
    query += f"&head_sha={sha}" if sha else "&status=success"
    for attempt in range(waits + 1):
        runs = json.loads(
            gh(
                [
                    "api",
                    query,
                    "--jq",
                    "[.workflow_runs[] | {id, head_sha, status, conclusion, html_url, event}]",
                ]
            )
        )
        runs = [run for run in runs if not sha or run["head_sha"] == sha]
        done = [run for run in runs if run["status"] == "completed"]
        passed = [run for run in done if run["conclusion"] == "success"]
        if passed:
            return dict(passed[0])
        pending = (sha and not runs) or any(run["status"] != "completed" for run in runs)
        if not (pending and attempt < waits):
            return None
        sleep(60)
    return None


def download(gh: Gh, repo: str, run_id: int, name: str, target: Path) -> Path | None:
    """Download one named artifact of a run into `target`; None when it is not there."""
    try:
        gh(["run", "download", str(run_id), "-R", repo, "-n", name, "-D", str(target)])
    except subprocess.CalledProcessError, OSError:
        return None
    return target


def mutation_score(stats: dict[str, Any]) -> float | None:
    """Killed share of all generated mutants, in percent, as `mutation_gate` ratchets it."""
    total = stats.get("total")
    killed = stats.get("killed")
    if not isinstance(total, int) or not isinstance(killed, int) or total <= 0:
        return None
    return math.floor(10000 * killed / total) / 100  # truncated like the ratchets


def receipt(run: dict[str, Any], artifact: str, produced: Sequence[str]) -> dict[str, object]:
    """One receipt: the run, commit and artifact that produced the listed input files."""
    return {
        "sha": run["head_sha"],
        "run": run["html_url"],
        "artifact": artifact,
        "files": list(produced),
    }


def fetch(
    gh: Gh,
    repo: str,
    sha: str,
    out: Path,
    *,
    wait_minutes: int = 0,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, dict[str, object]]:
    """Download what exists, write the scorecard inputs under `out`, return the receipts."""
    out.mkdir(parents=True, exist_ok=True)
    receipts: dict[str, dict[str, object]] = {}
    ci_run = find_run(gh, repo, CI_WORKFLOW, sha, sleep=sleep, waits=wait_minutes)
    with tempfile.TemporaryDirectory() as scratch:
        base = Path(scratch)
        if ci_run:
            run_id = int(ci_run["id"])
            coverage = download(gh, repo, run_id, "coverage-combined", base / "cov")
            if coverage and (coverage / "coverage.xml").is_file():
                (out / "coverage.xml").write_bytes((coverage / "coverage.xml").read_bytes())
                receipts["coverage.xml"] = receipt(ci_run, "coverage-combined", ["coverage.xml"])
            integration = download(gh, repo, run_id, "coverage-integration", base / "int")
            if integration and (integration / "integration.xml").is_file():
                (out / "integration.xml").write_bytes(
                    (integration / "integration.xml").read_bytes()
                )
                receipts["integration.xml"] = receipt(
                    ci_run, "coverage-integration", ["integration.xml"]
                )
            sizes = download(gh, repo, run_id, "image-sizes", base / "img")
            if sizes and (sizes / "image-sizes.json").is_file():
                (out / "image-sizes.json").write_bytes((sizes / "image-sizes.json").read_bytes())
                receipts["image-sizes.json"] = receipt(ci_run, "image-sizes", ["image-sizes.json"])
        weekly = find_run(gh, repo, MUTATION_WORKFLOW, None, sleep=sleep, waits=0)
        if weekly:
            folder = download(gh, repo, int(weekly["id"]), "mutation-results", base / "mut")
            stats_path = folder / "mutants" / "mutmut-cicd-stats.json" if folder else None
            if stats_path and stats_path.is_file():
                try:
                    score = mutation_score(json.loads(stats_path.read_text()))
                except ValueError:
                    score = None
                if score is not None:
                    (out / "mutation.json").write_text(json.dumps({"score": score}) + "\n")
                    receipts["mutation.json"] = receipt(
                        weekly, "mutation-results", ["mutation.json"]
                    )
    (out / "receipts.json").write_text(json.dumps(receipts, indent=2, sort_keys=True) + "\n")
    return receipts


def main(argv: Sequence[str] | None = None) -> int:
    """Write the inputs; a missing artifact is reported and leaves its metric unmeasured."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--wait-minutes", type=int, default=0)
    args = parser.parse_args(argv)
    try:
        receipts = fetch(run_gh, args.repo, args.sha, args.out, wait_minutes=args.wait_minutes)
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError) as error:
        print(f"ci receipts unavailable: {type(error).__name__}", file=sys.stderr)
        return 0
    print(f"ci receipts: {', '.join(sorted(receipts)) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
