"""Opt-in benchmark guards do not acquire clients before prerequisite validation."""

import subprocess
import sys
from types import SimpleNamespace

import pytest

from scripts import benchmark_database_queries as benchmark


def test_benchmark_requires_explicit_fixture_mutation_flag(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.benchmark_database_queries",
            "--output",
            str(tmp_path / "report.json"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert "--seed-owned-fixtures is required" in result.stderr
    assert not (tmp_path / "report.json").exists()


@pytest.mark.parametrize(
    "changes",
    [
        {"ai_provider": "openai"},
        {"embeddings_provider": "openai"},
        {"allow_paid_ai": True},
    ],
)
def test_paid_configuration_never_reaches_owned_target_or_database(monkeypatch, tmp_path, changes):
    def forbidden(*args):
        pytest.fail("invalid benchmark configuration reached target/client validation")

    monkeypatch.setattr(benchmark, "validate_targets", forbidden)
    values = {
        "ai_provider": "fixture",
        "embeddings_provider": "fixture",
        "allow_paid_ai": False,
    } | changes
    with pytest.raises(ValueError, match="fixture-only"):
        benchmark.benchmark(SimpleNamespace(**values), tmp_path / "report.json")
    assert not (tmp_path / "report.json").exists()


class Rows:
    """Cursor stand-in returning one canned row."""

    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self):
        self.statements = []
        self.spend = 0

    def execute(self, sql, params=()):
        self.statements.append(sql.split("(")[0].split()[0] if sql.startswith("EXPLAIN") else sql)
        if sql.startswith("EXPLAIN (ANALYZE,BUFFERS,WAL,FORMAT JSON) INSERT"):
            self.spend += 1
            return Rows({"QUERY PLAN": [{"Execution Time": 10.0 + self.spend, "Plan": "write"}]})
        if sql.startswith("EXPLAIN"):
            self.spend += 1
            return Rows({"QUERY PLAN": [{"Execution Time": 1.0 + self.spend, "Plan": "read"}]})
        if "pg_indexes_size" in sql:
            return Rows({"bytes": 8192})
        if sql == benchmark.MONTHLY_SPEND_SQL:
            return Rows({"amount": 12.5})
        return Rows(None)


def test_pg_measure_reports_timings_plans_and_amount_after_the_warmups():
    connection = FakeConnection()
    report = benchmark.pg_measure(connection)
    assert report["index_bytes"] == 8192
    assert report["amount"] == "12.5"
    assert report["read_plan"]["Plan"] == "read"
    assert report["write_plan"]["Plan"] == "write"
    assert len(report["read"]["samples_ms"]) == benchmark.REPEATS
    assert len(report["write_1000"]["samples_ms"]) == benchmark.REPEATS
    assert report["read"]["min_ms"] == min(report["read"]["samples_ms"])
    assert connection.statements.count("SAVEPOINT benchmark_write") == (
        benchmark.WARMUPS + benchmark.REPEATS
    )
    assert connection.statements.count("ROLLBACK TO SAVEPOINT benchmark_write") == (
        benchmark.WARMUPS + benchmark.REPEATS
    )


def test_statistics_use_the_median_and_a_nearest_rank_p95():
    stats = benchmark.statistics_ms([5.0, 1.0, 3.0, 2.0, 4.0])
    assert (stats["median_ms"], stats["p95_ms"], stats["min_ms"], stats["max_ms"]) == (
        3.0,
        5.0,
        1.0,
        5.0,
    )
    assert benchmark.statistics_ms(list(map(float, range(1, 21))))["p95_ms"] == 19.0


def test_graph_hits_sums_nested_profiles():
    profile = {"dbHits": 1, "children": [{"dbHits": 2, "children": [{"dbHits": 4}]}, {"dbHits": 8}]}
    assert benchmark.graph_hits(profile) == 15
    assert benchmark.graph_hits({"dbHits": 3}) == 3


class FakeResult:
    def __init__(self, ids, profile):
        self.ids = ids
        self.profile = profile

    def __iter__(self):
        return iter([{"id": value} for value in self.ids])

    def consume(self):
        return type("Summary", (), {"profile": self.profile})()


class FakeGraph:
    def __init__(self, ids=("a", "b"), drift=False):
        self.calls = []
        self.ids = ids
        self.drift = drift

    def run(self, query, parameters=None, **kwargs):
        merged = {**(parameters or {}), **kwargs}
        self.calls.append((str(query.text)[:7], query.timeout, merged))
        ids = list(self.ids)
        if self.drift and len(self.calls) == 9:
            ids.append("c")
        return FakeResult(ids, {"dbHits": 5, "children": [{"dbHits": 2}]})


def test_graph_measure_plans_once_then_warms_up_and_samples_with_a_short_timeout():
    graph = FakeGraph()
    report = benchmark.graph_measure(graph)
    assert report["ids"] == ["a", "b"]
    assert report["db_hits"] == 7
    assert len(report["read"]["samples_ms"]) == benchmark.REPEATS
    assert len(report["diagnostic_warmup_ms"]) == benchmark.WARMUPS
    assert report["profile"] == {"dbHits": 5, "children": [{"dbHits": 2}]}
    assert graph.calls[0][:2] == ("EXPLAIN", 30)
    assert [call[1] for call in graph.calls[1:]] == [30] * benchmark.WARMUPS + [
        2
    ] * benchmark.REPEATS
    assert {call[0] for call in graph.calls[1:]} == {"PROFILE"}
    assert all(
        call[2]
        == {
            "version": "benchmark-v099",
            "names": ["entity-3", "entity-8", "entity-13", "entity-25", "entity-42"],
            "prefix": "src/content/en/",
            "root_prefix": "content/en/",
        }
        for call in graph.calls
    )


def test_graph_results_must_not_change_between_samples():
    with pytest.raises(ValueError, match="graph results changed between samples"):
        benchmark.graph_measure(FakeGraph(drift=True))


def test_execute_graph_runs_with_a_timeout_and_the_parameters():
    graph = FakeGraph()
    benchmark.execute_graph(graph, "RETURN $x", x=1)
    assert graph.calls == [("RETURN ", 60, {"x": 1})]
