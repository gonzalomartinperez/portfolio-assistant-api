"""`proxy_smoke.main` end to end on fakes (docker, httpx, clock, free ports).

A safety net for refactors of `main`: each scenario fixes the outcome, the docker calls, the
rewritten proxy configuration and the printed report.
"""

import itertools
import json
import re
from pathlib import Path

import httpx
import pytest

from scripts import proxy_smoke as tool

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = Path(__file__).with_name("proxy_smoke_calls.json")


class Response:
    def __init__(self, status=200, data=None, headers=None):
        self.status_code = status
        self.data = data if data is not None else {}
        self.headers = headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("failed", request=None, response=None)

    def json(self):
        return self.data


def install(monkeypatch, scenario, web_image):
    log = []
    ports = itertools.count(10001)
    names = itertools.count()
    monkeypatch.setattr(tool, "port", lambda: next(ports))
    monkeypatch.setattr(
        tool, "uuid4", lambda: type("U", (), {"hex": f"{next(names)}".ljust(32, "a")})()
    )

    def normalize(value):
        return re.sub(r"assistant-proxy-[A-Za-z0-9_]+", "<root>", str(value))

    def docker(*args):
        log.append(("docker", *[normalize(a) for a in args]))
        return "container-log" if args[0] == "logs" else ""

    ticks = {"step": 0.001 if scenario == "buffered" else 0.2, "now": 0.0}

    def monotonic():
        ticks["now"] += ticks["step"]
        return ticks["now"]

    class Stream:
        headers = {"x-run-id": "run-7"}  # noqa: RUF012 - fake class attribute

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def raise_for_status(self):
            pass

        def iter_lines(self):
            for _ in range(3):
                yield 'data: {"type":"message.delta"}'

    class Client:
        def __init__(self, **kwargs):
            log.append(("client", kwargs["base_url"]))
            self.polls = 0

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def get(self, path):
            log.append(("get", path))
            if path == "/health/ready":
                return Response(503 if scenario == "notready" else 200)
            if path == "/":
                return Response(500 if scenario == "root" else 200)
            if path == "/docs":
                return Response(200)
            if path == "/openapi.json":
                paths = {"/api/v1/session": {}}
                if scenario == "doubled-path":
                    paths["/api/api/v1/session"] = {}
                if scenario == "missing-path":
                    paths = {}
                return Response(200, {"paths": paths})
            if path == "/api/api/v1/session":
                return Response(200 if scenario == "doubled-route" else 404)
            if path.startswith("/api/v1/runs/"):
                return Response(
                    200, {"state": "running" if scenario == "running" else "interrupted"}
                )
            raise AssertionError(path)

        def post(self, path, headers=None, json=None):
            log.append(("post", path, tuple(sorted((headers or {}).items()))))
            if path == "/api/v1/session":
                cache = "public" if scenario == "cacheable" else "no-store"
                return Response(200, {"csrf_token": "tok"}, {"cache-control": cache})
            if "X-CSRF-Token" in (headers or {}):
                return Response(200, {"id": "conv-1"})
            return Response(200 if scenario == "no-csrf-check" else 403)

        def options(self, path, headers=None):
            log.append(("options", path, headers["Origin"]))
            if headers["Origin"] == "https://gonzalomartinperez.com":
                allowed = "https://other.example" if scenario == "cors-wrong" else headers["Origin"]
                return Response(200, headers={"access-control-allow-origin": allowed})
            leak = (
                {"access-control-allow-origin": "https://evil.example"}
                if scenario == "cors-leak"
                else {}
            )
            return Response(200, headers=leak)

        def stream(self, method, url, headers=None, json=None):
            log.append(("stream", method, url))
            return Stream()

        def delete(self, path, headers=None):
            log.append(("delete", path))
            return Response()

    monkeypatch.setattr(tool, "docker", docker)
    monkeypatch.setattr(tool.httpx, "Client", Client)
    monkeypatch.setattr(tool.time, "sleep", lambda _: None)
    monkeypatch.setattr(tool.time, "monotonic", monotonic)
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h/db")
    monkeypatch.setenv("NEO4J_URI", "bolt://neo")
    if web_image:
        monkeypatch.setenv("FRONTEND_IMAGE", "web:image")
    else:
        monkeypatch.delenv("FRONTEND_IMAGE", raising=False)
    monkeypatch.setattr("sys.argv", ["proxy", "--image", "api:img"])
    return log


def run(monkeypatch, capsys, scenario="ok", web_image=False):
    log = install(monkeypatch, scenario, web_image)
    try:
        tool.main()
        outcome = "ok"
    except BaseException as error:  # noqa: BLE001, RUF100 - the outcome is the exception itself
        outcome = f"{type(error).__name__}: {error}"
    return log, outcome, capsys.readouterr().out


def calls(log):
    return json.loads(json.dumps([list(row) for row in log]))


@pytest.mark.parametrize("web_image", [False, True], ids=["fixture-web", "committed-web-image"])
def test_a_clean_run_starts_three_containers_checks_routing_and_reports(
    monkeypatch, capsys, web_image
):
    log, outcome, out = run(monkeypatch, capsys, web_image=web_image)
    assert outcome == "ok"
    report = json.loads(out)
    assert report == {
        "passed": True,
        "frontend": "committed image" if web_image else "routing fixture (not frontend acceptance)",
        "paths_preserved": True,
        "portfolio_cors": True,
        "delta_gap_ms": 200.0,
        "disconnect_state": "interrupted",
    }
    golden = json.loads(GOLDEN.read_text())
    assert calls(log) == golden["web-image" if web_image else "fixture-web"]


@pytest.mark.parametrize(
    ("scenario", "outcome"),
    [
        (
            "notready",
            "RuntimeError: proxy/API readiness timeout: container-log\ncontainer-log\ncontainer-log",
        ),
        ("root", "AssertionError: "),
        ("missing-path", "AssertionError: "),
        ("doubled-path", "AssertionError: "),
        ("doubled-route", "AssertionError: "),
        ("cacheable", "AssertionError: "),
        ("no-csrf-check", "AssertionError: "),
        ("cors-wrong", "AssertionError: "),
        ("cors-leak", "AssertionError: "),
        ("buffered", "AssertionError: proxy buffered provider deltas"),
        ("running", "AssertionError: running"),
    ],
)
def test_every_failed_check_stops_the_run_and_still_removes_all_containers(
    monkeypatch, capsys, scenario, outcome
):
    log, got, out = run(monkeypatch, capsys, scenario)
    assert got == outcome
    assert out == ""
    created = [row[row.index("--name") + 1] for row in log if row[:2] == ("docker", "run")]
    removed = [row[-1] for row in log if row[:3] == ("docker", "rm", "-f")]
    assert len(created) == 3
    assert removed == created[::-1]


class KeepDirectory:
    """Stand-in for TemporaryDirectory that leaves the files in place for inspection."""

    path = None

    def __init__(self, prefix=""):
        self.name = str(KeepDirectory.path)

    def __enter__(self):
        return self.name

    def __exit__(self, *_):
        return False


def test_the_proxy_configuration_is_rewritten_for_the_chosen_ports(monkeypatch, capsys, tmp_path):
    KeepDirectory.path = tmp_path
    install_args = {"scenario": "ok", "web_image": False}
    log = install(monkeypatch, **install_args)
    monkeypatch.setattr(tool.tempfile, "TemporaryDirectory", KeepDirectory)
    tool.main()
    capsys.readouterr()
    written = {path.name: path.read_text() for path in tmp_path.iterdir()}
    assert sorted(written) == [
        "api-proxy.conf",
        "local-server.conf",
        "nginx.conf",
        "routes.conf",
        "smoke_app.py",
    ]
    assert "api:8000" not in "".join(written.values())
    assert "web:3000" not in "".join(written.values())
    assert "127.0.0.1:10001" in "".join(written.values())  # the API port
    assert "127.0.0.1:10002" in "".join(written.values())  # the web port
    assert "listen 127.0.0.1:10003;" in written["local-server.conf"]  # the edge port
    assert "sleep(0.15)" in written["smoke_app.py"]
    assert "sleep(2)" not in written["smoke_app.py"]
    assert next(row for row in log if row[0] == "docker")[1] == "run"


if __name__ == "__main__":
    import sys

    from _pytest.monkeypatch import MonkeyPatch

    result = {}
    for key, web_image in (("fixture-web", False), ("web-image", True)):
        patch = MonkeyPatch()

        class Capture:
            def readouterr(self):
                return type("O", (), {"out": ""})()

        log, _, _ = run(patch, Capture(), web_image=web_image)
        patch.undo()
        result[key] = calls(log)
    GOLDEN.write_text(json.dumps(result, indent=1) + "\n")
    sys.stdout.write(f"wrote {GOLDEN}\n")
