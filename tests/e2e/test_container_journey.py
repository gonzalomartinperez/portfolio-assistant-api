"""Black-box journeys against the built API image (set E2E_IMAGE; CI runs this in the container job; E2E_BASE_URL targets a running API instead).

The container uses the fixture provider and the job's isolated PostgreSQL and Neo4j services, so this proves the
packaged image serves the public contract, not the in-process app. Skipped when E2E_IMAGE is unset.
"""

import json
import os
import socket
import subprocess
import time
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

pytestmark = pytest.mark.container_e2e  # not `e2e`: that marker stays offline-only

IMAGE = os.environ.get("E2E_IMAGE")
BASE_URL = os.environ.get("E2E_BASE_URL")  # an already running API (local debugging)
ORIGIN = "http://localhost:3000"
PROBLEM = "application/problem+json"
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://assistant:assistant@127.0.0.1:5433/assistant"
)
NEO4J_URI = os.environ.get("NEO4J_URI", "bolt://127.0.0.1:7688")
REVISION = "0123456789abcdef0123456789abcdef01234567"  # injected as OPS_API_COMMIT

if not (IMAGE or BASE_URL):
    pytest.skip("E2E_IMAGE is not set", allow_module_level=True)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="module")
def base_url():
    if BASE_URL:
        yield BASE_URL
        return
    name = "assistant-e2e-" + uuid4().hex[:10]
    port = free_port()
    started = subprocess.run(
        [
            "docker", "run", "-d", "--name", name, "--network", "host", "--read-only",
            "--tmpfs", "/tmp", "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "-e", f"DATABASE_URL={DATABASE_URL}", "-e", f"NEO4J_URI={NEO4J_URI}",
            "-e", "AI_PROVIDER=fixture", "-e", "ALLOW_PAID_AI=false",
            "-e", f"OPS_API_COMMIT={REVISION}",
            IMAGE, "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port),
            "--no-access-log",
        ],
        check=False,
        capture_output=True,
        text=True,
    )  # fmt: skip
    if started.returncode != 0:
        raise RuntimeError(f"docker run failed: {started.stderr.strip()}")
    url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 60
        while True:
            try:
                if httpx.get(url + "/readyz", timeout=5).status_code == 200:
                    break
            except httpx.TransportError:
                pass
            if time.monotonic() >= deadline:
                raise RuntimeError("container readiness timed out")
            time.sleep(0.3)
        yield url
    finally:
        logs = subprocess.run(
            ["docker", "logs", "--tail", "80", name], capture_output=True, text=True, check=False
        )
        Path("artifacts").mkdir(exist_ok=True)
        Path(f"artifacts/{name}.log").write_text(logs.stdout + logs.stderr)
        subprocess.run(["docker", "rm", "-f", name], check=False, capture_output=True)


@pytest.fixture
def anonymous(base_url):
    with httpx.Client(base_url=base_url, timeout=30, headers={"Origin": ORIGIN}) as client:
        yield client


@pytest.fixture
def visitor(anonymous):
    # The bootstrap is limited to 20 per hour per client, so a persistent local database allows only a
    # few runs of this module per hour; CI starts from an empty fixture database.
    response = anonymous.post("/api/v1/session", json={}, headers={"X-Session-Bootstrap": "1"})
    assert response.status_code == 200, response.text
    anonymous.headers["X-CSRF-Token"] = response.json()["csrf_token"]
    yield anonymous
    anonymous.delete("/api/v1/session")


def events_of(response):
    return [
        (block.split("\n")[0][7:], json.loads(block.split("\n")[1][6:]))
        for block in response.text.split("\n\n")
        if block.startswith("event:")
    ]


def ask(client, conversation_id, key=None, **headers):
    return client.post(
        f"/api/v1/conversations/{conversation_id}/messages/stream",
        json={"content": "What is Filomena?", "locale": "en"},
        headers={"Idempotency-Key": key or uuid4().hex, **headers},
    )


def test_probes_report_liveness_readiness_and_the_source_revision(anonymous):
    health = anonymous.get("/healthz")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["version"]
    if IMAGE:  # an already running API has an unknown revision
        assert health.json()["version"] == REVISION
    ready = anonymous.get("/readyz")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ok"
    assert anonymous.get("/health/live").status_code == 200
    assert anonymous.get("/health/ready").status_code == 200


def test_the_openapi_contract_is_served_and_versioned(anonymous):
    document = anonymous.get("/openapi.json").json()
    assert document["openapi"].startswith("3.")
    assert document["info"]["version"].count(".") == 2
    assert "/api/v1/conversations" in document["paths"]
    assert "ErrorBody" in document["components"]["schemas"]


def test_a_visitor_streams_an_answer_to_run_completed(visitor):
    conversation = visitor.post("/api/v1/conversations", json={})
    assert conversation.status_code in (200, 201)
    response = ask(visitor, conversation.json()["id"])
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["x-run-id"]
    events = events_of(response)
    names = [name for name, _ in events]
    assert names[0] == "run.started"
    assert names[-2:] == ["message.completed", "run.completed"]
    assert "message.delta" in names
    assert [event["sequence"] for _, event in events] == list(range(len(events)))
    assert all(event["schema_version"] == "1" for _, event in events)


def test_progress_events_are_opt_in(visitor):
    conversation = visitor.post("/api/v1/conversations", json={}).json()["id"]
    plain = [name for name, _ in events_of(ask(visitor, conversation))]
    progress = [
        name for name, _ in events_of(ask(visitor, conversation, **{"X-Assistant-Progress": "1"}))
    ]
    assert "run.progress" not in plain
    assert progress.count("run.progress") == 3


def test_a_finished_run_is_readable_and_cancel_is_idempotent(visitor):
    conversation = visitor.post("/api/v1/conversations", json={}).json()["id"]
    response = ask(visitor, conversation)
    run_id = response.headers["x-run-id"]
    assert visitor.get(f"/api/v1/runs/{run_id}").json()["state"] == "completed"
    for _ in range(2):
        cancelled = visitor.post(f"/api/v1/runs/{run_id}/cancel")
        assert cancelled.status_code == 200
        assert cancelled.json()["state"] == "completed"


def test_an_idempotent_retry_does_not_start_a_second_run(visitor):
    conversation = visitor.post("/api/v1/conversations", json={}).json()["id"]
    key = uuid4().hex
    first = ask(visitor, conversation, key=key)
    again = ask(visitor, conversation, key=key)
    assert first.status_code == 200
    assert again.status_code == 409
    assert again.json()["code"] == "run_already_exists"
    history = visitor.get(f"/api/v1/conversations/{conversation}/messages").json()
    roles = [item["role"] for item in history["items"]]
    assert roles.count("user") == 1
    assert roles.count("assistant") == 1


def test_conversation_history_rename_and_delete(visitor):
    conversation = visitor.post("/api/v1/conversations", json={}).json()["id"]
    ask(visitor, conversation)
    assert len(visitor.get(f"/api/v1/conversations/{conversation}/messages").json()["items"]) >= 2
    renamed = visitor.patch(f"/api/v1/conversations/{conversation}", json={"title": "Filomena"})
    assert renamed.json()["title"] == "Filomena"
    assert visitor.delete(f"/api/v1/conversations/{conversation}").status_code == 204
    assert visitor.get(f"/api/v1/conversations/{conversation}/messages").status_code == 404


def test_errors_are_problem_documents_with_content_negotiation(visitor):
    missing = visitor.get("/api/v1/runs/" + str(uuid4()), headers={"Accept": PROBLEM})
    assert missing.status_code == 404
    assert missing.headers["content-type"].startswith(PROBLEM)
    body = missing.json()
    assert body["code"] == "not_found"
    assert body["type"].endswith(":not_found")
    assert body["messages"]["en"]
    assert body["messages"]["es"]
    legacy = visitor.get("/api/v1/runs/" + str(uuid4()))
    assert legacy.headers["content-type"].startswith("application/json")
    assert legacy.json() == {**body, "request_id": legacy.json()["request_id"],
                             "instance": legacy.json()["instance"]}  # fmt: skip
    assert "accept" in missing.headers["vary"].lower()


def test_a_request_without_a_session_gets_a_problem_document(anonymous):
    response = anonymous.get("/api/v1/session", headers={"Accept": PROBLEM})
    assert response.status_code == 401
    assert response.json()["code"] == "session_required"
    assert response.headers["x-request-id"] == response.json()["request_id"]
    no_origin = httpx.post(
        str(anonymous.base_url) + "/api/v1/conversations", json={}, headers={"Accept": PROBLEM}
    )
    assert no_origin.status_code == 403
    assert no_origin.json()["code"] == "origin_denied"


def test_validation_errors_never_echo_input_and_carry_both_languages(visitor):
    response = visitor.post(
        "/api/v1/conversations/not-a-uuid/messages/stream",
        json={"content": "secret-canary"},
        headers={"Accept": PROBLEM, "Idempotency-Key": uuid4().hex},
    )
    assert response.status_code == 422
    assert "secret-canary" not in response.text
    assert response.json()["code"] == "invalid_request"
    assert response.json()["messages"]["es"]


def test_the_conversation_limit_is_a_429_problem_document(visitor):
    for _ in range(100):
        assert visitor.post("/api/v1/conversations", json={}).status_code in (200, 201)
    limited = visitor.post("/api/v1/conversations", json={}, headers={"Accept": PROBLEM})
    assert limited.status_code == 429
    assert limited.json()["code"] == "conversation_limit"
    assert limited.json()["retryable"] is False


def test_malformed_json_is_a_validation_problem_document(visitor):
    response = visitor.post(
        "/api/v1/conversations",
        content=b"{not json",
        headers={"Content-Type": "application/json", "Accept": PROBLEM},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"
    assert "not json" not in response.text
