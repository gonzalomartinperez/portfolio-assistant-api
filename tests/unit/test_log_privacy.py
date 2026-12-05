"""Structured logs never carry visitor PII: emails, IP addresses or message bodies."""

import io
import json
import logging
import re

import pytest

from portfolio_assistant.bootstrap.logging import RedactedJSON
from tests.resilience.test_dependency_failures import session
from tests.support_app import ORIGIN, build_app, pin_env

EMAIL = "visitor.canary@example.com"
IP = "203.0.113.77"
BODY = "canary-message-body please call me about the Filomena project"
EMAIL_SHAPE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
IPV4_SHAPE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")


@pytest.fixture
def captured():
    """Attach the production formatter to the package logger and collect its output."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(RedactedJSON())
    log = logging.getLogger("portfolio_assistant")
    previous = log.level
    log.addHandler(handler)
    log.setLevel(logging.DEBUG)
    yield stream
    log.removeHandler(handler)
    log.setLevel(previous)


def test_request_logs_contain_no_email_ip_or_message_body(monkeypatch, captured):
    pin_env(monkeypatch)
    client = session(build_app(trusted_proxy_ips="testclient"))
    headers = {
        "Origin": ORIGIN,
        "X-Forwarded-For": IP,
        "X-Real-IP": IP,
        "User-Agent": f"canary-agent {EMAIL}",
        "Referer": f"{ORIGIN}/contact?email={EMAIL}",
    }
    conversation = client.post("/api/v1/conversations", json={}, headers=headers).json()
    client.post(
        f"/api/v1/conversations/{conversation['id']}/messages/stream",
        json={"content": f"{BODY} {EMAIL} from {IP}"},
        headers={"Idempotency-Key": "k" * 8, **headers},
    )
    client.post(  # a validation failure logs too
        f"/api/v1/conversations/{conversation['id']}/messages/stream",
        json={"content": 5, "email": EMAIL},
        headers=headers,
    )
    client.get(f"/api/v1/unknown?email={EMAIL}&ip={IP}", headers=headers)

    output = captured.getvalue()
    lines = [line for line in output.splitlines() if line]
    assert lines, "the request path must emit structured logs"
    for line in lines:
        json.loads(line)  # every line is structured
    for forbidden in (EMAIL, IP, "canary-message-body", "canary-agent", "Filomena"):
        assert forbidden not in output
    assert not EMAIL_SHAPE.search(output)
    assert not IPV4_SHAPE.search(output)


def test_unstructured_log_text_is_replaced_not_forwarded(captured):
    logging.getLogger("portfolio_assistant").error("failure for %s at %s: %s", EMAIL, IP, BODY)
    output = captured.getvalue()
    assert json.loads(output)["operation"] == "unstructured_event"
    assert EMAIL not in output
    assert IP not in output
    assert "canary-message-body" not in output
