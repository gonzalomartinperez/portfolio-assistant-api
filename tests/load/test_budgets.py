import json
import math
import statistics
import subprocess
import sys

import pytest

from tests.load.run_load import BUDGET_KEYS, HERE, load_budgets, metrics, verdict
from tests.load.sse_timing import timing_rows

ROWS = {
    "stream": {"Request Count": "2000", "Failure Count": "0"},
    "ttfe": {"95%": "120"},
    "gap": {"95%": "40"},
}
BUDGETS = {
    "ttfe_p95_ms": 1500,
    "gap_p95_ms": 500,
    "error_rate": 0.005,
    "rss_growth": 0.2,
}


def test_within_budget_passes():
    assert verdict(metrics(ROWS, 100, 110), BUDGETS, {}, 900, 30) == {}


def test_over_budget_fails_unless_baselined():
    rows = {**ROWS, "ttfe": {"95%": "2000"}}
    measured = metrics(rows, 100, 150)
    assert set(verdict(measured, BUDGETS, {}, 900)) == {"ttfe_p95_ms", "rss_growth"}
    assert set(verdict(measured, BUDGETS, {"ttfe_p95_ms": 2500}, 900)) == {"rss_growth"}


def test_rss_growth_only_applies_to_a_soak():
    assert verdict(metrics(ROWS, 100, 300), BUDGETS, {}, 20) == {}


def test_missing_rows_and_too_few_streams_fail():
    empty = verdict(metrics({}, 100, 100), BUDGETS, {}, 900, 30)
    assert {"ttfe_p95_ms", "gap_p95_ms", "streams"} <= set(empty)
    few = {**ROWS, "stream": {"Request Count": "3", "Failure Count": "0"}}
    assert set(verdict(metrics(few, 100, 100), BUDGETS, {}, 900, 30)) == {"streams"}


def test_setup_failures_count_as_errors_once():
    rows = {**ROWS, "setup": {"Failure Count": "50"}}
    assert metrics(rows, 100, 100)["error_rate"] == pytest.approx(50 / 2050)


def test_stream_failures_are_counted_once_in_the_denominator():
    rows = {**ROWS, "stream": {"Request Count": "2000", "Failure Count": "10"}}
    measured = metrics(rows, 100, 100)
    assert measured["error_rate"] == pytest.approx(10 / 2000)
    assert measured["streams"] == 1990


def test_ttfe_is_the_first_delta_not_the_first_event():
    events = [
        ("run.started", 0.001),
        ("message.delta", 0.9),
        ("message.delta", 0.92),
        ("run.completed", 0.95),
    ]
    rows = timing_rows(events, 0.0)
    assert dict(rows)["ttfe"] == pytest.approx(0.9)
    assert [name for name, _ in rows].count("ttfe") == 1
    assert [name for name, _ in rows].count("gap") == 3


def test_instant_run_started_with_a_delayed_delta_fails_the_first_delta_budget():
    config = load_budgets()
    ttfe_ms = (
        dict(timing_rows([("run.started", 0.001), ("message.delta", 2.0)], 0.0))["ttfe"] * 1000
    )
    # A gap inside the seeded baseline isolates the first-delta failure.
    rows = {**ROWS, "gap": {"95%": "20"}, "ttfe": {"95%": str(ttfe_ms)}}
    over = verdict(metrics(rows, 100, 100), config["budgets"], config["baseline"], 20, 1)
    assert set(over) == {"ttfe_p95_ms"}


def test_a_tenfold_ttfe_regression_fails_the_budget():
    config = load_budgets()
    rows = {**ROWS, "ttfe": {"95%": str(config["budgets"]["ttfe_p95_ms"] * 10)}}
    over = verdict(metrics(rows, 100, 100), config["budgets"], config["baseline"], 20, 1)
    assert "ttfe_p95_ms" in over


def test_seeded_baseline_only_tightens_and_keeps_headroom():
    config = load_budgets()
    reference = json.loads((HERE / "reference.json").read_text())
    for key, value in config["baseline"].items():
        assert value <= config["budgets"][key]  # never looser than the budget (ADR 024)
    assert set(config["baseline"]) == {"ttfe_p95_ms", "gap_p95_ms", "error_rate", "rss_growth"}
    for key in ("error_rate", "rss_growth"):
        assert config["baseline"][key] >= max(run[key] for run in reference["runs"]) * 1.5


def test_first_delta_baseline_follows_the_recorded_rule():
    """Baseline = ceil(1.5 x median p95), at least ceil(1.2 x worst p95), at most the budget."""
    config = load_budgets()
    first_delta = json.loads((HERE / "reference.json").read_text())["first_delta"]
    assert len(first_delta["runs"]) >= 3
    for key in ("ttfe_p95_ms", "gap_p95_ms"):
        values = [run[key] for run in first_delta["runs"]]
        median = statistics.median(values)
        assert first_delta["median_p95_ms"][key] == median
        expected = max(math.ceil(1.5 * median), math.ceil(1.2 * max(values)))
        assert config["baseline"][key] == min(expected, config["budgets"][key])
        assert max(values) <= config["baseline"][key]  # observed runs all pass


def test_locustfile_imports_from_any_working_directory(tmp_path):
    pytest.importorskip("locust")
    code = (
        "import importlib.util, sys;"
        f"spec = importlib.util.spec_from_file_location('lf', {str(HERE / 'locustfile.py')!r});"
        "module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module);"
        "assert module.StreamingUser"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


def test_seeded_reference_is_consistent_and_inside_the_budgets():
    reference = json.loads((HERE / "reference.json").read_text())
    budgets = load_budgets()["budgets"]
    assert reference["profile"] == "full"
    assert (reference["users"], reference["duration_s"]) == (30, 900)
    assert len(reference["runs"]) >= 3
    for run in reference["runs"]:
        assert set(BUDGET_KEYS) <= set(run)  # every budgeted metric is recorded
        assert all(isinstance(run[key], int | float) for key in (*BUDGET_KEYS, "streams"))
        assert all(run[key] <= budgets[key] for key in BUDGET_KEYS)
        assert run["streams"] >= reference["users"] * reference["duration_s"] // 20
