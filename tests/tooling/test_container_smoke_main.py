"""`container_smoke.main` end to end on fakes (docker, httpx, psycopg, subprocess).

A safety net for refactors of `main`: every scenario fixes the outcome and the docker calls it makes.
"""

import itertools
import json
import threading

import httpx
import pytest

from scripts import container_smoke as tool


class World:
    """Scenario switches and the log of everything `main` did against the fakes."""

    def __init__(self, scenario):
        self.scenario = scenario
        self.log = []
        self.gets = 0


class Response:
    def __init__(self, status=200, data=None):
        self.status_code = status
        self.data = data or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("failed", request=None, response=None)

    def json(self):
        return self.data


def install(monkeypatch, tmp_path, scenario):
    world = World(scenario)
    names = itertools.count()
    monkeypatch.setattr(
        tool, "uuid4", lambda: type("U", (), {"hex": f"{next(names)}".ljust(32, "a")})()
    )

    def docker(*args):
        world.log.append(("docker", *args))
        if args[0] == "exec" and args[2:] == ("id", "-u"):
            return "0" if scenario == "uid0" else "65532"
        if args[0] == "inspect":
            return "1" if scenario == "exit1" else "0"
        return ""

    class Stream:
        headers = {"x-run-id": "run-9"}  # noqa: RUF012 - fake class attribute

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def raise_for_status(self):
            pass

        def iter_lines(self):
            if scenario == "transport":
                raise httpx.ConnectError("boom")
            yield 'data: {"type":"run.started"}'
            yield 'data: {"type":"message.delta"}'
            if scenario == "noend":
                yield 'data: {"type":"message.delta"}'
            else:
                yield 'data: {"type":"message.completed"}'
                yield 'data: {"type":"run.completed"}'

    class Client:
        def __init__(self, **kwargs):
            world.log.append(("client", kwargs["base_url"]))

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def get(self, path):
            world.log.append(("get", path))
            world.gets += 1
            if scenario == "notready" and path == "/health/ready":
                return Response(503)
            if scenario == "nolive" and path == "/health/live":
                return Response(500)
            return Response(200)

        def post(self, path, headers=None, json=None):
            world.log.append(("post", path))
            return Response(200, {"csrf_token": "tok", "id": "conv-1"})

        def delete(self, path, headers=None):
            world.log.append(("delete", path))
            return Response()

        def stream(self, method, url, headers=None, json=None):
            world.log.append(("stream", method, url))
            return Stream()

    class Connection:
        def __init__(self, url):
            world.log.append(("pg", url))

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def execute(self, sql, params=()):
            world.log.append(("sql", sql.split()[0], params))
            return self

        def fetchone(self):
            if scenario == "nostate":
                return None
            return ("completed",) if scenario == "notinterrupted" else ("interrupted",)

    class Event(threading.Event):
        def wait(self, timeout=None):
            return super().wait(min(timeout or 1, 1))

    monkeypatch.setattr(tool, "docker", docker)
    monkeypatch.setattr(tool.httpx, "Client", Client)
    monkeypatch.setattr(tool.psycopg, "connect", Connection)
    monkeypatch.setattr(tool.threading, "Event", Event)
    monkeypatch.setattr(tool.time, "sleep", lambda _: None)
    monkeypatch.setattr(
        tool.subprocess,
        "run",
        lambda cmd, **_: (
            world.log.append(("logs", *cmd)) or type("P", (), {"stdout": "o", "stderr": "e"})()
        ),
    )
    if scenario == "notready":
        ticks = itertools.count(0, 15)
        monkeypatch.setattr(tool.time, "monotonic", lambda: next(ticks))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h/db")
    monkeypatch.setenv("NEO4J_URI", "bolt://neo")
    monkeypatch.setattr("sys.argv", ["smoke", "--image", "img:x", "--port", "60001"])
    return world


def run(monkeypatch, tmp_path, scenario, capsys):
    world = install(monkeypatch, tmp_path, scenario)
    try:
        tool.main()
        outcome = "ok"
    except BaseException as error:  # noqa: BLE001, RUF100 - the scenario outcome is the exception itself
        outcome = f"{type(error).__name__}: {error}"
    return world, outcome, capsys.readouterr().out


def kinds(world):
    return [row[1] if row[0] == "docker" else row[0] for row in world.log]


def test_a_clean_run_checks_both_modes_and_reports_them(monkeypatch, tmp_path, capsys):
    world, outcome, out = run(monkeypatch, tmp_path, "ok", capsys)
    assert outcome == "ok"
    report = json.loads(out)
    assert report["image"] == "img:x"
    assert report["checks"] == [
        {"mode": "normal SSE", "uid": "65532", "events": 4, "passed": True},
        {"mode": "active-stream SIGTERM", "uid": "65532", "events": 4, "passed": True},
    ]
    assert kinds(world).count("run") == 2  # both containers started
    assert kinds(world).count("rm") == 2  # and removed
    first, second = [
        row[row.index("--name") + 1] for row in world.log if row[:2] == ("docker", "run")
    ]
    assert first != second
    assert ("docker", "stop", "--time", "20", first) in world.log
    assert ("docker", "stop", "--time", "15", second) in world.log
    assert ("delete", "/api/v1/session") in world.log
    assert [row for row in world.log if row[0] == "sql"] == [
        ("sql", "SELECT", ("run-9",)),
        ("sql", "INSERT", ("run-9",)),
        ("sql", "DELETE", ("conv-1",)),
    ]
    assert sum(row[0] == "logs" for row in world.log) == 2
    assert sorted(path.name for path in (tmp_path / "artifacts").iterdir()) == sorted(
        f"{name}.log" for name in (first, second)
    )


@pytest.mark.parametrize(
    ("scenario", "outcome", "removed", "logged"),
    [
        ("uid0", "AssertionError: ", 1, 1),
        ("notready", "RuntimeError: container readiness timed out", 1, 1),
        ("exit1", "AssertionError: ", 1, 1),
        ("nolive", "AssertionError: ", 1, 1),
        ("transport", "AssertionError: no incremental delta received", 1, 1),
        ("noend", "AssertionError: ", 1, 1),
        # These two fail in the SIGTERM mode, after the normal mode already passed and was cleaned.
        ("nostate", "AssertionError: ", 2, 2),
        ("notinterrupted", "AssertionError: completed", 2, 2),
    ],
)
def test_each_failure_stops_the_run_but_still_collects_logs_and_removes_the_container(
    monkeypatch, tmp_path, capsys, scenario, outcome, removed, logged
):
    world, got, out = run(monkeypatch, tmp_path, scenario, capsys)
    assert got == outcome
    assert out == ""  # no report is printed when a check fails
    assert kinds(world).count("rm") == removed
    assert sum(row[0] == "logs" for row in world.log) == logged
