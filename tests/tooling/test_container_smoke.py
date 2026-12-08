"""Characterization of the container smoke helpers extracted from `main`, on fakes."""

import json
from pathlib import Path

import httpx
import pytest

from scripts import container_smoke as tool

GOLDEN = json.loads((Path(__file__).parent / "container_smoke_commands.json").read_text())


@pytest.mark.parametrize("slow", [False, True])
def test_run_command_matches_the_command_main_used_to_build(slow):
    # Captured from the inline code before it was extracted (image img:tag, port 58080).
    command = tool.run_command(
        "img:tag",
        58080,
        "assistant-smoke-0123456789",
        "<dir>",
        "postgresql://u:p@127.0.0.1:5433/db",
        "bolt://127.0.0.1:7688",
        slow=slow,
    )
    assert command == GOLDEN["slow" if slow else "fast"]


def test_slow_run_mounts_the_slow_app_and_shortens_graceful_shutdown():
    command = tool.run_command("i", 1, "n", "/d", "db", "g", slow=True)
    assert "/d:/smoke:ro" in command
    assert "smoke_app:app" in command
    assert command[-1] == "1"
    fast = tool.run_command("i", 1, "n", "/d", "db", "g", slow=False)
    assert "/d:/smoke:ro" not in fast
    assert "app.main:app" in fast
    assert fast[-1] == "15"


class Client:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)

    def get(self, path):
        assert path == "/health/ready"
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return httpx.Response(outcome)


def test_readiness_retries_transport_errors_and_non_200(monkeypatch):
    monkeypatch.setattr(tool.time, "sleep", lambda _: None)
    client = Client([httpx.ConnectError("refused"), 503, 200])
    tool.wait_until_ready(client)
    assert client.outcomes == []


def test_readiness_times_out(monkeypatch):
    monkeypatch.setattr(tool.time, "sleep", lambda _: None)
    ticks = iter([0.0, 10.0, 41.0])
    monkeypatch.setattr(tool.time, "monotonic", lambda: next(ticks))
    with pytest.raises(RuntimeError, match="container readiness timed out"):
        tool.wait_until_ready(Client([503, 503]))


def test_runtime_image_checks_run_in_order_and_return_the_uid(monkeypatch):
    calls = []

    def docker(*args):
        calls.append(args)
        return "65532" if args[-2:] == ("id", "-u") else ""

    monkeypatch.setattr(tool, "docker", docker)
    assert tool.check_runtime_image("box") == "65532"
    assert [call[:3] for call in calls] == [
        ("exec", "box", "id"),
        ("exec", "box", "python"),
        ("exec", "box", "python"),
        ("exec", "box", "/usr/local/bin/python"),
        ("exec", "box", "python"),
    ]
    scripts = [call[-1] for call in calls[1:]]
    assert 'startswith("MIT License\\n")' in scripts[0]
    assert "THIRD_PARTY_NOTICES.md" in scripts[0]
    assert 'not shutil.which("git")' in scripts[1]
    assert 'find_spec("ensurepip") is None' in scripts[2]
    assert "5.8.1-1+deb13u2" in scripts[3]


def test_a_non_root_uid_is_required(monkeypatch):
    monkeypatch.setattr(tool, "docker", lambda *a: "0" if a[-2:] == ("id", "-u") else "")
    with pytest.raises(AssertionError):
        tool.check_runtime_image("box")


class Connection:
    def __init__(self, state):
        self.state = state
        self.statements = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, sql, params=()):
        self.statements.append((sql, params))
        return self

    def fetchone(self):
        return None if self.state is None else (self.state,)


def test_an_interrupted_run_is_recorded_then_its_session_is_cleaned_up(monkeypatch):
    connection = Connection("interrupted")
    monkeypatch.setattr(tool.psycopg, "connect", lambda url: connection)
    tool.check_interrupted_run("db", "run-1", "conv-1")
    assert [params for _, params in connection.statements] == [
        ("run-1",),
        ("run-1",),
        ("conv-1",),
    ]
    assert "checkpoint_cleanup" in connection.statements[1][0]
    assert "DELETE FROM sessions" in connection.statements[2][0]


@pytest.mark.parametrize("state", ["completed", None])
def test_a_run_that_was_not_interrupted_fails(monkeypatch, state):
    monkeypatch.setattr(tool.psycopg, "connect", lambda url: Connection(state))
    with pytest.raises(AssertionError):
        tool.check_interrupted_run("db", "run-1", "conv-1")
