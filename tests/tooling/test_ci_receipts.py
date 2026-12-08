"""CI artifacts become scorecard inputs only when bound to the commit that produced them."""

import json
import subprocess
from pathlib import Path

import pytest

from scorecard.__main__ import main as scorecard_main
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
        self.queries = []

    def __call__(self, arguments):
        if arguments[0] == "api":
            self.queries.append(arguments[1])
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
            "mutants/mutmut-cicd-stats.json": '{"killed": 3179, "total": 3223}'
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
    assert json.loads((tmp_path / "mutation.json").read_text()) == {"score": 98.63}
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


def test_runs_are_looked_up_by_event_and_branch(tmp_path):
    gh = FakeGh([[run_record(7, SHA)]], [run_record(9, OTHER, url=WEEKLY_URL)], artifacts())
    ci_receipts.fetch(gh, "o/r", SHA, tmp_path, sleep=no_sleep)
    ci_query, weekly_query = gh.queries
    assert f"head_sha={SHA}" in ci_query
    assert "event=push" in ci_query
    assert "status=success" in weekly_query
    assert "branch=develop" in weekly_query
    assert "event=schedule" in weekly_query


def test_a_run_that_never_finishes_gives_up_after_the_waits(tmp_path):
    running = run_record(7, SHA, status="queued", conclusion=None)
    sleeps = []
    gh = FakeGh([[running]], [], artifacts())
    assert ci_receipts.fetch(gh, "o/r", SHA, tmp_path, wait_minutes=3, sleep=sleeps.append) == {}
    assert sleeps == [60, 60, 60]
    assert gh.polls == 4


class ExplodingWeekly(FakeGh):
    def __call__(self, arguments):
        if arguments[0] == "api" and ci_receipts.MUTATION_WORKFLOW in arguments[1]:
            raise subprocess.CalledProcessError(1, "gh")
        return super().__call__(arguments)


def test_a_failing_source_keeps_the_receipts_of_the_other(tmp_path):
    gh = ExplodingWeekly([[run_record(7, SHA)]], [], artifacts())
    receipts = ci_receipts.fetch(gh, "o/r", SHA, tmp_path, sleep=no_sleep)
    assert "coverage.xml" in receipts
    assert "mutation.json" not in receipts
    assert json.loads((tmp_path / "receipts.json").read_text()) == receipts


def test_receipts_json_is_written_even_when_the_first_lookup_fails(tmp_path):
    def broken(_):
        raise OSError("gh missing")

    assert ci_receipts.fetch(broken, "o/r", SHA, tmp_path, sleep=no_sleep) == {}
    assert json.loads((tmp_path / "receipts.json").read_text()) == {}


def test_main_survives_a_mid_fetch_exception(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        ci_receipts, "run_gh", ExplodingWeekly([[run_record(7, SHA)]], [], artifacts())
    )
    code = ci_receipts.main(["--repo", "o/r", "--sha", SHA, "--out", str(tmp_path)])
    assert code == 0
    assert (tmp_path / "receipts.json").is_file()
    assert "skipped" in capsys.readouterr().err


def test_an_input_without_a_receipt_is_not_trusted(tmp_path):
    (tmp_path / "coverage.xml").write_text(COVERAGE)  # stale file, no receipt below
    (tmp_path / "receipts.json").write_text("{}")
    assert collect(tmp_path, tmp_path)["metrics"]["coverage.branch_rate"]["status"] == "missing"


def test_a_ci_receipt_of_another_commit_is_not_trusted(tmp_path):
    gh = FakeGh([[run_record(7, SHA)]], [run_record(9, OTHER, url=WEEKLY_URL)], artifacts())
    ci_receipts.fetch(gh, "o/r", SHA, tmp_path, sleep=no_sleep)
    metrics = collect(tmp_path, tmp_path, sha=OTHER)["metrics"]
    assert metrics["coverage.branch_rate"]["status"] == "missing"
    assert metrics["image.api_bytes"]["status"] == "missing"
    assert metrics["mutation.score"]["status"] == "ok"  # the weekly run keeps its own commit


ROOT = Path(__file__).resolve().parents[2]
UNIT_XML = '<testsuites><testsuite tests="2952" failures="0" errors="0" skipped="6"/></testsuites>'
INTEGRATION_XML = (
    '<testsuites><testsuite tests="54" failures="0" errors="0" skipped="0"/></testsuites>'
)


def test_scorecard_check_passes_on_ci_fed_inputs(tmp_path):
    parts = artifacts()
    parts[("7", "coverage-integration")] = {"integration.xml": INTEGRATION_XML}
    gh = FakeGh([[run_record(7, SHA)]], [run_record(9, OTHER, url=WEEKLY_URL)], parts)
    ci_receipts.fetch(gh, "o/r", SHA, tmp_path, sleep=no_sleep)
    (tmp_path / "unit.xml").write_text(UNIT_XML)
    (tmp_path / "ruff.json").write_text("[]")
    (tmp_path / "mypy.txt").write_text("Success: no issues found in 188 source files\n")
    (tmp_path / "mypy-strict-app.txt").write_text("Success: no issues found in 120 source files\n")
    families = {
        key.removeprefix("static.ruff_backlog."): 0
        for key in json.loads((ROOT / "scorecard/ratchets/static.json").read_text())["metrics"]
        if key.startswith("static.ruff_backlog.")
    }
    (tmp_path / "ruff-backlog.json").write_text(json.dumps({"total": 0, "by_family": families}))
    result = collect(tmp_path, ROOT, sha=SHA)
    # The unit lane is this run's junit and the integration lane is the trusted CI input: the
    # share is measured (informational: it has no ratchet, because unit-test growth dilutes it).
    assert result["metrics"]["tests.integration.total"]["value"] == 54
    assert result["metrics"]["tests.integration_share"]["status"] == "ok"
    assert result["metrics"]["tests.integration_share"]["value"] == pytest.approx(54 / (2952 + 54))
    current = tmp_path / "scorecard.json"
    current.write_text(json.dumps(result))
    argv = ["check", "--current", str(current), "--ratchets", str(ROOT / "scorecard/ratchets")]
    assert scorecard_main([*argv, "--root", str(ROOT)]) == 0


@pytest.mark.parametrize("content", ["not json", "[]", '"text"', "null"])
def test_an_unparsable_receipts_file_trusts_nothing(tmp_path, content):
    (tmp_path / "coverage.xml").write_text(COVERAGE)
    (tmp_path / "receipts.json").write_text(content)
    metrics = collect(tmp_path, tmp_path)["metrics"]
    assert metrics["coverage.branch_rate"]["status"] == "missing"
