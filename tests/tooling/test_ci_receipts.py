"""CI artifacts become scorecard inputs only when bound to the commit that produced them."""

import json
import subprocess
from pathlib import Path

import pytest

from scorecard.collect import collect
from scripts import ci_receipts

SHA = "a" * 40
OTHER = "b" * 40
RUN_URL = "https://github.com/o/r/actions/runs/7"
WEEKLY_URL = "https://github.com/o/r/actions/runs/9"
COVERAGE = '<coverage line-rate="0.96" branch-rate="0.917"/>'
JUNIT = '<testsuites><testsuite tests="40" failures="0" errors="0" skipped="2"/></testsuites>'


def run_record(run_id, sha, status="completed", conclusion="success", url=RUN_URL):
    return {
        "id": run_id,
        "head_sha": sha,
        "status": status,
        "conclusion": conclusion,
        "html_url": url,
        "event": "push",
    }


class FakeGh:
    """Stand-in for `gh`: serves run lists and writes artifact files on download."""

    def __init__(self, ci_runs, weekly_runs, artifacts):
        self.ci_runs, self.weekly_runs, self.artifacts = ci_runs, weekly_runs, artifacts
        self.polls = 0

    def __call__(self, arguments):
        if arguments[0] == "api":
            if ci_receipts.CI_WORKFLOW in arguments[1]:
                self.polls += 1
                runs = self.ci_runs.pop(0) if len(self.ci_runs) > 1 else self.ci_runs[0]
            else:
                runs = self.weekly_runs
            return json.dumps(runs)
        name, target = arguments[arguments.index("-n") + 1], Path(arguments[-1])
        files = self.artifacts.get((arguments[2], name))
        if files is None:
            raise subprocess.CalledProcessError(1, "gh")
        for relative, text in files.items():
            (target / relative).parent.mkdir(parents=True, exist_ok=True)
            (target / relative).write_text(text)
        return ""


def artifacts():
    return {
        ("7", "coverage-combined"): {"coverage.xml": COVERAGE},
        ("7", "coverage-integration"): {"integration.xml": JUNIT, "coverage-integration.xml": "x"},
        ("7", "image-sizes"): {"image-sizes.json": '{"api_bytes": 5, "worker_bytes": 6}'},
        ("9", "mutation-results"): {
            "mutants/mutmut-cicd-stats.json": '{"killed": 2707, "total": 3206}'
        },
    }


def no_sleep(_):
    pass


def test_artifacts_of_the_exact_commit_become_inputs_with_receipts(tmp_path):
    gh = FakeGh([[run_record(7, SHA)]], [run_record(9, OTHER, url=WEEKLY_URL)], artifacts())
    receipts = ci_receipts.fetch(gh, "o/r", SHA, tmp_path, sleep=no_sleep)
    assert receipts["coverage.xml"]["sha"] == SHA
    assert receipts["image-sizes.json"]["run"] == RUN_URL
    assert receipts["mutation.json"]["sha"] == OTHER  # weekly run keeps its own commit
    assert json.loads((tmp_path / "mutation.json").read_text()) == {"score": 84.43}
    assert json.loads((tmp_path / "receipts.json").read_text()) == receipts


def test_a_run_of_another_commit_is_never_used(tmp_path):
    gh = FakeGh([[run_record(7, OTHER)]], [], artifacts())
    assert ci_receipts.fetch(gh, "o/r", SHA, tmp_path, sleep=no_sleep) == {}
    assert not (tmp_path / "coverage.xml").exists()


def test_a_failed_ci_run_is_not_evidence(tmp_path):
    failed = run_record(7, SHA, conclusion="failure")
    assert ci_receipts.fetch(FakeGh([[failed]], [], artifacts()), "o/r", SHA, tmp_path) == {}


def test_a_run_still_in_progress_is_waited_for(tmp_path):
    running = run_record(7, SHA, status="in_progress", conclusion=None)
    gh = FakeGh([[running], [running], [run_record(7, SHA)]], [], artifacts())
    sleeps = []
    receipts = ci_receipts.fetch(gh, "o/r", SHA, tmp_path, wait_minutes=5, sleep=sleeps.append)
    assert "coverage.xml" in receipts
    assert sleeps == [60, 60]


def test_without_waiting_an_unfinished_run_leaves_inputs_absent(tmp_path):
    running = run_record(7, SHA, status="in_progress", conclusion=None)
    assert ci_receipts.fetch(FakeGh([[running]], [], artifacts()), "o/r", SHA, tmp_path) == {}


def test_a_missing_artifact_only_drops_its_own_input(tmp_path):
    parts = artifacts()
    del parts[("7", "image-sizes")]
    receipts = ci_receipts.fetch(FakeGh([[run_record(7, SHA)]], [], parts), "o/r", SHA, tmp_path)
    assert set(receipts) == {"coverage.xml", "integration.xml"}


@pytest.mark.parametrize(
    ("stats", "expected"),
    [
        ({"killed": 2707, "total": 3206}, 84.43),
        ({"killed": 0, "total": 0}, None),
        ({"total": 5}, None),
        ({"killed": "9", "total": 10}, None),
    ],
)
def test_mutation_score_is_the_killed_share(stats, expected):
    assert ci_receipts.mutation_score(stats) == expected


def test_collect_carries_the_producing_commit_into_each_metric(tmp_path):
    gh = FakeGh([[run_record(7, SHA)]], [run_record(9, OTHER, url=WEEKLY_URL)], artifacts())
    ci_receipts.fetch(gh, "o/r", SHA, tmp_path, sleep=no_sleep)
    result = collect(tmp_path, tmp_path, sha=SHA)
    metrics = result["metrics"]
    assert result["sha"] == SHA
    assert metrics["coverage.branch_rate"]["sha"] == SHA
    assert metrics["coverage.branch_rate"]["value"] == 0.917
    assert metrics["tests.integration.total"]["sha"] == SHA
    assert metrics["image.api_bytes"]["value"] == 5
    assert metrics["mutation.score"]["sha"] == OTHER
    assert metrics["static.ruff_findings"].get("sha") is None
