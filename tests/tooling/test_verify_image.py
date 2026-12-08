"""Characterization of `verify_image`: the docker calls, env files and failures, on fakes."""

import io
import json
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import verify_project_databases as tool

EXPECTED = json.loads((Path(__file__).parent / "verify_image_events.json").read_text())
FIXTURE = "0123456789abcdef0123456789abcdef"
IMAGE = "portfolio-backoffice:fixture"
IMAGE_ID = "sha256:" + "a" * 64


class FakeTarget:
    fixture = FIXTURE

    def port(self):
        return 5433

    def connection_uri(self, role):
        return f"postgresql://{role}:pw@127.0.0.1:5433/db"


class FakeResponse(io.BytesIO):
    def __init__(self, status=200, body=b'{"status": "ready"}', cache="no-store, max-age=0"):
        super().__init__(body)
        self.status = status
        self.headers = {"Cache-Control": cache}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def metadata(
    user="65532:65532", source="https://github.com/gonzalomartinperez/portfolio-backoffice"
):
    return json.dumps(
        {
            "Id": IMAGE_ID,
            "Config": {"User": user, "Labels": {"org.opencontainers.image.source": source}},
        }
    )


@pytest.fixture
def world(monkeypatch):
    events: list[object] = []
    state = {
        "exit_codes": [b"0\n", b"0\n"],
        "port": b"49152\n",
        "metadata": metadata(),
        "responses": [],
    }

    def docker(*args, **_):
        events.append(("docker", *args))
        if args[:2] == ("image", "inspect"):
            return state["metadata"].encode()
        if args[0] == "create":
            env = Path(args[args.index("--env-file") + 1]).read_text()
            events.append(("env", args[args.index("--name") + 1], env))
            return b""
        if args[:2] == ("inspect", "--format"):
            if "ExitCode" in args[2]:
                return state["exit_codes"].pop(0)
            return state["port"]
        return b""

    class Opener:
        def open(self, url, timeout):
            events.append(("open", url, timeout))
            outcome = state["responses"].pop(0) if state["responses"] else FakeResponse()
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

    monkeypatch.setattr(tool, "docker", docker)
    monkeypatch.setattr(tool, "remove_owned", lambda *a: events.append(("remove", *a)))
    monkeypatch.setattr(tool.urllib.request, "build_opener", lambda *_: Opener())
    monkeypatch.setattr(tool.time, "sleep", lambda _: None)
    return SimpleNamespace(events=events, state=state)


def scrub(events):
    """Make event rows comparable: temp env-file paths vary per run."""
    rows = []
    for row in events:
        if row[0] == "docker" and "--env-file" in row:
            row = tuple("<env>" if str(p).endswith(".env") else p for p in row)
        rows.append(row)
    return rows


def test_success_path_runs_two_migrations_then_the_restricted_runtime(world):
    result = tool.verify_image(FakeTarget(), IMAGE)
    assert result == {
        "image_id": IMAGE_ID,
        "two_migrations_and_restricted_runtime_readiness": True,
        "readiness_cache_control": "no-store, max-age=0",
    }
    kinds = [row[1] if row[0] == "docker" else row[0] for row in world.events]
    assert kinds == [
        "image",
        "create",
        "env",
        "start",
        "inspect",
        "create",
        "env",
        "start",
        "inspect",
        "create",
        "env",
        "start",
        "inspect",
        "open",
        "remove",
        "remove",
        "remove",
    ]
    assert [list(row) for row in scrub(world.events)] == EXPECTED


def test_a_second_migration_attempt_must_also_exit_zero(world):
    world.state["exit_codes"] = [b"0\n", b"1\n"]
    with pytest.raises(ValueError, match="exact backoffice image IAM migration failed"):
        tool.verify_image(FakeTarget(), IMAGE)
    assert any(row[0] == "remove" for row in world.events)  # owned containers are cleaned up


@pytest.mark.parametrize(
    "image",
    [
        "backoffice:latest",
        "portfolio-backoffice:",
        "other/portfolio-backoffice:x",
        "portfolio-backoffice:a b",
    ],
)
def test_only_explicit_local_backoffice_images_are_accepted(world, image):
    with pytest.raises(ValueError, match="explicitly built local backoffice image"):
        tool.verify_image(FakeTarget(), image)
    assert world.events == []


@pytest.mark.parametrize("fault", ["user", "source", "missing-source"])
def test_image_provenance_and_non_root_identity_are_required(world, fault):
    world.state["metadata"] = {
        "user": metadata(user="0:0"),
        "source": metadata(source="https://github.com/someone/else"),
        "missing-source": json.dumps(
            {"Id": IMAGE_ID, "Config": {"User": "65532:65532", "Labels": {}}}
        ),
    }[fault]
    with pytest.raises(ValueError, match="provenance or non-root identity is invalid"):
        tool.verify_image(FakeTarget(), IMAGE)
    assert [row[1] for row in world.events if row[0] == "docker"] == ["image"]


@pytest.mark.parametrize("port", [b"abc\n", b"80\n", b"70000\n", b"\n"])
def test_an_invalid_published_port_is_rejected(world, port):
    world.state["port"] = port
    with pytest.raises(ValueError, match="backoffice fixture port is invalid"):
        tool.verify_image(FakeTarget(), IMAGE)


def test_readiness_retries_until_the_service_answers(world):
    world.state["responses"] = [
        urllib.error.URLError("refused"),
        ConnectionResetError(),
        FakeResponse(),
    ]
    assert (
        tool.verify_image(FakeTarget(), IMAGE)["readiness_cache_control"] == "no-store, max-age=0"
    )
    assert sum(row[0] == "open" for row in world.events) == 3
    assert (
        world.events[[row[0] for row in world.events].index("open")][1]
        == "http://127.0.0.1:49152/api/ready"
    )


def test_readiness_gives_up_after_the_deadline(world, monkeypatch):
    ticks = iter([0.0, 1.0, 31.0, 31.0, 31.0])
    monkeypatch.setattr(tool.time, "monotonic", lambda: next(ticks))
    world.state["responses"] = [urllib.error.URLError("refused")] * 5
    with pytest.raises(ValueError, match="restricted backoffice image did not become ready"):
        tool.verify_image(FakeTarget(), IMAGE)


@pytest.mark.parametrize(
    "response",
    [
        FakeResponse(cache="max-age=60"),
        FakeResponse(body=b'{"status": "starting"}'),
        FakeResponse(status=503),
    ],
    ids=["cacheable", "not-ready", "unavailable"],
)
def test_readiness_must_be_no_store_and_ready(world, response):
    world.state["responses"] = [response]
    with pytest.raises(AssertionError):
        tool.verify_image(FakeTarget(), IMAGE)
