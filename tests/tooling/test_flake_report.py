"""The flake report counts only runs that passed after a re-run, inside the window and scope."""

import json
import re
import subprocess
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from pathlib import Path

import pytest

from scripts import flake_report
from scripts.flake_report import (
    flaky_runs,
    pull_request_duration,
    summarize,
    window_slices,
)

NOW = datetime(2026, 12, 5, tzinfo=UTC)


def run(name="CI", conclusion="success", attempt=1, created="2026-12-01T00:00:00+00:00"):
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
    for name in ("nightly", "Weekly mutation tests", "Cross-repository compatibility"):
        assert len(flaky_runs([run(name=name, attempt=2)])) == 1


def test_scope_names_match_the_real_workflow_names():
    import re

    declared = {
        re.search(r"^name:\s*(.+)$", path.read_text(), re.MULTILINE).group(1).strip("\"' ")
        for path in Path(".github/workflows").glob("*.yml")
    }
    assert set(flake_report.SCOPE) <= declared


def test_the_window_excludes_old_runs_and_keeps_the_denominator():
    summary = summarize(
        [run(attempt=2), run(attempt=2, created="2026-10-01T00:00:00+00:00"), run()], NOW
    )
    assert summary["window_days"] == 30
    assert summary["runs"] == 2
    assert summary["flaky"] == 1


def test_no_eligible_runs_is_unmeasured_not_zero():
    assert summarize([], NOW)["flaky"] is None
    assert summarize([run(name="codeql")], NOW)["flaky"] is None
    assert summarize([run()], NOW)["flaky"] == 0


def test_slices_are_disjoint_and_cover_the_window():
    slices = window_slices(NOW)
    assert slices[0][0] == "2026-11-05"
    assert slices[-1][1] == "2026-12-05"
    days = [d for first, last in slices for d in (first, last)]
    assert days == sorted(days)
    for (_, previous_last), (next_first, _) in pairwise(slices):
        assert datetime.fromisoformat(next_first) - datetime.fromisoformat(
            previous_last
        ) == timedelta(days=1)


def fake_gh(batches):
    """Stand-in for `subprocess.run` that serves one JSONL batch per `gh api` call."""
    calls = []

    def runner(command, **_):
        calls.append(command[3])
        lines = "\n".join(json.dumps(item) for item in batches[len(calls) - 1])
        return subprocess.CompletedProcess(command, 0, stdout=lines)

    return runner, calls


def test_fetch_queries_each_slice_and_dedupes(monkeypatch):
    count = len(window_slices(NOW))
    batches = [[{"id": index, "name": "CI"}] for index in range(count)]
    batches[1].append({"id": 0, "name": "CI"})  # repeated id collapses to one run
    runner, calls = fake_gh(batches)
    monkeypatch.setattr(flake_report.subprocess, "run", runner)
    fetched = flake_report.fetch_runs("o/r", NOW)
    assert len(calls) == count
    assert all("created=" in call and ".." in call for call in calls)
    assert len(fetched) == count


def serve_by_range(monkeypatch, runs_for):
    """Fake `gh api` serving `runs_for(first, last)` for the queried `created=` range."""
    calls = []

    def runner(command, **_):
        first, last = re.search(r"created=([\d-]+)\.\.([\d-]+)", command[3]).groups()
        calls.append((first, last))
        batch = runs_for(first, last)
        lines = "\n".join(json.dumps(item) for item in batch)
        return subprocess.CompletedProcess(command, 0, stdout=lines)

    monkeypatch.setattr(flake_report.subprocess, "run", runner)
    return calls


def many(first, last, count):
    return [{"id": f"{first}-{index}", "name": "CI"} for index in range(count)]


def test_a_capped_week_is_split_by_day_and_succeeds(monkeypatch):
    cap = flake_report.API_RESULT_CAP
    first_week = window_slices(NOW)[0]

    def runs_for(first, last):
        # Only the first week is capped when queried whole; any narrower range is small.
        return many(first, last, cap if (first, last) == first_week else 3)

    calls = serve_by_range(monkeypatch, runs_for)
    fetched = flake_report.fetch_runs("o/r", NOW)
    assert first_week in calls
    inside = [
        c for c in calls if first_week[0] <= c[0] and c[1] <= first_week[1] and c != first_week
    ]
    assert len(inside) == 2  # the capped week was split into two halves that fit
    assert len(fetched) == len({run["id"] for run in fetched})
    assert len(fetched) > 3 * (len(window_slices(NOW)) - 1)


def test_a_capped_single_day_fails_loudly(monkeypatch):
    cap = flake_report.API_RESULT_CAP
    serve_by_range(monkeypatch, lambda first, last: many(first, last, cap))
    with pytest.raises(ValueError, match="API cap"):
        flake_report.fetch_runs("o/r", NOW)


def test_just_under_the_cap_is_accepted_without_splitting(monkeypatch):
    cap = flake_report.API_RESULT_CAP
    calls = serve_by_range(monkeypatch, lambda first, last: many(first, last, cap - 1))
    fetched = flake_report.fetch_runs("o/r", NOW)
    assert len(calls) == len(window_slices(NOW))
    assert len(fetched) == (cap - 1) * len(calls)


def test_real_api_sample_shape_is_scored():
    # Shape of `gh api actions/runs` output after the jq projection, with real workflow names.
    sample = [
        {
            "id": 1,
            "name": "CI",
            "event": "pull_request",
            "head_sha": "b" * 40,
            "run_attempt": 1,
            "conclusion": "success",
            "created_at": "2026-12-01T00:00:00Z",
            "run_started_at": "2026-12-01T00:00:00Z",
            "updated_at": "2026-12-01T00:07:00Z",
            "html_url": "https://github.com/o/r/actions/runs/1",
        },
        {
            "id": 2,
            "name": "Weekly mutation tests",
            "event": "schedule",
            "run_attempt": 2,
            "head_sha": "c" * 40,
            "conclusion": "success",
            "created_at": "2026-12-02T00:00:00Z",
            "run_started_at": "2026-12-02T00:00:00Z",
            "updated_at": "2026-12-02T01:00:00Z",
            "html_url": "u",
        },
    ]
    summary = summarize(sample, NOW)
    assert summary["runs"] == 2
    assert summary["flaky"] == 1
    assert summary["pr_ci"] == {"count": 1, "p50_minutes": 7.0, "p95_minutes": 7.0}


def timed(minutes, name="CI", event="pull_request", conclusion="success"):
    return {
        "name": name,
        "event": event,
        "conclusion": conclusion,
        "run_started_at": "2026-12-01T00:00:00+00:00",
        "updated_at": f"2026-12-01T00:{minutes:02d}:00+00:00",
    }


def test_pull_request_duration_uses_only_successful_ci_pull_request_runs():
    runs = [timed(m) for m in (6, 8, 10, 12)] + [
        timed(50, event="push"),
        timed(50, name="nightly"),
        timed(50, conclusion="failure"),
    ]
    assert pull_request_duration(runs) == {"count": 4, "p50_minutes": 9.0, "p95_minutes": 11.7}


def test_pull_request_duration_without_runs_reports_nothing_not_zero():
    assert pull_request_duration([]) == {"count": 0, "p50_minutes": None, "p95_minutes": None}
