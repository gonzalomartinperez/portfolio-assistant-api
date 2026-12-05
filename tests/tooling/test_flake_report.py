"""The flake report counts only runs that passed after a re-run, inside the window and scope."""

from datetime import UTC, datetime

from scripts.flake_report import flaky_runs, summarize

NOW = datetime(2026, 12, 5, tzinfo=UTC)


def run(name="ci", conclusion="success", attempt=1, created="2026-12-01T00:00:00+00:00"):
    return {
        "name": name,
        "conclusion": conclusion,
        "run_attempt": attempt,
        "created_at": created,
        "head_sha": "a" * 40,
        "html_url": "https://example.test/run",
    }


def test_a_rerun_that_passes_is_flaky_and_a_first_attempt_pass_is_not():
    found = flaky_runs([run(attempt=2), run(attempt=1)])
    assert [item["attempts"] for item in found] == [2]
    assert found[0]["sha"] == "aaaaaaa"


def test_a_failure_is_a_failure_not_a_flake():
    assert flaky_runs([run(conclusion="failure", attempt=3)]) == []


def test_only_scoped_workflows_count():
    assert flaky_runs([run(name="codeql", attempt=2)]) == []
    assert len(flaky_runs([run(name="nightly", attempt=2)])) == 1


def test_the_window_excludes_old_runs_and_keeps_the_denominator():
    summary = summarize(
        [run(attempt=2), run(attempt=2, created="2026-10-01T00:00:00+00:00"), run()], NOW
    )
    assert summary["window_days"] == 30
    assert summary["runs"] == 2
    assert summary["flaky"] == 1
