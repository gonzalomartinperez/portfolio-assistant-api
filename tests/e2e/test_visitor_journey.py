"""One visitor's whole journey through the real routers, middleware and run service (fakes only)."""

import pytest

from tests.resilience.test_dependency_failures import frames, session
from tests.support_app import build_app, pin_env

pytestmark = pytest.mark.e2e

CONVERSATIONS = "/api/v1/conversations"


@pytest.fixture
def client(monkeypatch):
    pin_env(monkeypatch)
    return session(build_app())


def ask(client, conversation_id, content="What is Filomena?", key="journey-1", **headers):
    return client.post(
        f"{CONVERSATIONS}/{conversation_id}/messages/stream",
        json={"content": content},
        headers={"Idempotency-Key": key, **headers},
    )


def test_a_visitor_asks_reads_renames_and_erases_their_conversation(client):
    conversation = client.post(CONVERSATIONS, json={}).json()
    response = ask(client, conversation["id"])
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["X-Run-ID"]
    events = frames(response)
    names = [name for name, _ in events]
    assert names[0] == "run.started"
    assert names[-1] == "run.completed"
    assert names.count("run.completed") == 1
    assert [event["sequence"] for _, event in events] == list(range(len(events)))
    assert next(event for name, event in events if name == "message.completed")["payload"][
        "content"
    ]

    history = client.get(f"{CONVERSATIONS}/{conversation['id']}/messages")
    assert history.status_code == 200
    renamed = client.patch(f"{CONVERSATIONS}/{conversation['id']}", json={"title": "Filomena"})
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Filomena"
    assert client.delete(f"{CONVERSATIONS}/{conversation['id']}").status_code == 204
    assert client.delete("/api/v1/session").status_code == 204


def test_progress_is_opt_in_and_the_run_still_ends_once(client):
    conversation = client.post(CONVERSATIONS, json={}).json()
    plain = [name for name, _ in frames(ask(client, conversation["id"], key="plain-key"))]
    progress = [
        name
        for name, _ in frames(
            ask(client, conversation["id"], key="progress-key", **{"X-Assistant-Progress": "1"})
        )
    ]
    assert "run.progress" not in plain
    assert progress.count("run.progress") == 3
    assert plain[-1] == progress[-1] == "run.completed"


def test_the_spanish_visitor_gets_a_spanish_problem_document(client):
    response = client.post(
        f"{CONVERSATIONS}/not-a-uuid/messages/stream",
        json={"content": "hola"},
        headers={"Accept": "application/problem+json", "Idempotency-Key": "es-key-1"},
    )
    problem = response.json()
    assert response.status_code == 422
    assert problem["code"] == "invalid_request"
    assert response.headers["content-type"].startswith("application/problem+json")
    assert problem["code"]
    assert problem["messages"]["es"]
    assert problem["messages"]["en"]


def test_a_request_without_a_session_is_refused_with_a_problem_document(monkeypatch):
    from fastapi.testclient import TestClient

    pin_env(monkeypatch)
    response = TestClient(build_app()).post(
        CONVERSATIONS, json={}, headers={"Accept": "application/problem+json"}
    )
    assert response.status_code == 403
    assert response.json()["code"] == "origin_denied"
    assert response.headers["content-type"].startswith("application/problem+json")
