"""Minimize outbound context without rejecting normal volunteered information."""

import asyncio
import json
import time

import httpx
import pytest
from openai import AsyncOpenAI

from portfolio_assistant.adapters.providers.answer import ResponsesProvider
from portfolio_assistant.application.conversation_context import (
    Turn,
    bounded_history,
    retrieval_question,
)
from portfolio_assistant.domain.privacy import minimize_visitor_text
from portfolio_assistant.presentation.models import SendMessage
from tests.support import FixedClock


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Contact me at candidate@example.invalid about React.",
            "Contact me at (email) about React.",
        ),
        (
            "Mi número es +54 9 291 555-0134. Quiero hablar de Filomena.",
            "Mi número es (phone). Quiero hablar de Filomena.",
        ),
        ("My number is +1 (202) 555-0134.", "My number is (phone)."),
        (
            "Experience: 2021-2025, 18 projects and +15% improvement.",
            "Experience: 2021-2025, 18 projects and +15% improvement.",
        ),
        ("a@b.co", "(…)"),
        (
            "Explain PostgreSQL 18.6 and Python 3.14.8.",
            "Explain PostgreSQL 18.6 and Python 3.14.8.",
        ),
        ("-a@b.co", "(email)"),
        ("(.@0.AA)", "((…))"),
        ("éuser@example.com", "é(email)"),
        ("日本a@b.com", "日本(email)"),
        ("_u@x.com", "(email)"),
        ("a" * 70 + "@example.com", "(email)"),
        ("a" * 65 + "@example.com", "(email)"),
        ("a" * 200 + "@example.com", "(email)"),
        ("x " + "a" * 3900 + "@example.com", "x (email)"),
    ],
)
def test_common_identifiers_minimize_idempotently_without_increasing_bounds(text, expected):
    result = minimize_visitor_text(text)
    assert result == expected
    assert minimize_visitor_text(result) == result
    assert len(result) <= len(text)
    assert len(result.encode()) <= len(text.encode())


def test_key_patterns_and_followups_are_minimized_but_input_is_not_rejected():
    key = "sk-" + "x" * 40
    content = "I use React; email candidate@example.invalid and " + key
    assert SendMessage(content=content, locale="en").content == content
    minimized = minimize_visitor_text(content)
    assert key not in minimized
    assert "(secret)" in minimized
    assert minimize_visitor_text("Bearer " + "A" * 32) == "(secret)"
    history = bounded_history(
        (Turn("user", content), Turn("assistant", "Public React experience."))
    )
    query = retrieval_question("Can you explain that?", history)
    assert "React" in query
    assert "candidate@example.invalid" not in query
    assert key not in query
    assert sum(len(turn.content) for turn in history) <= 8000


@pytest.mark.parametrize("locale", ["en", "es"])
def test_real_sdk_sends_minimized_context_and_unchanged_public_evidence(locale):
    captured = []
    email = "candidate@example.invalid"
    phone = "+1 (202) 555-0134"
    evidence = "PUBLIC SOURCE [1]: Public contact is public-profile@example.invalid. Documented React experience."

    def handle(request):
        captured.append(json.loads(request.content))
        frames = [
            {
                "type": "response.output_text.delta",
                "sequence_number": 1,
                "item_id": "msg_fixture",
                "output_index": 0,
                "content_index": 0,
                "delta": "Documented profile [1].",
            },
            {
                "type": "response.completed",
                "sequence_number": 2,
                "response": {
                    "id": "resp_fixture",
                    "object": "response",
                    "created_at": 1,
                    "model": "gpt-6-luna",
                    "status": "completed",
                    "output": [],
                    "usage": {
                        "input_tokens": 12,
                        "output_tokens": 8,
                        "total_tokens": 20,
                    },
                },
            },
        ]
        body = "".join("data: " + json.dumps(frame) + "\n\n" for frame in frames)
        return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, content=body)

    async def run():
        async with AsyncOpenAI(
            api_key="synthetic-fixture-only",
            max_retries=0,
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle)),
        ) as client:
            provider = ResponsesProvider(client, "gpt-6-luna", clock=FixedClock())
            output = [
                item
                async for item in provider.stream(
                    f"React role. {email}",
                    evidence,
                    locale,
                    (Turn("user", f"Contact {phone}"),),
                )
            ]
            assert output[0] == "Documented profile [1]."

    asyncio.run(run())
    assert len(captured) == 1
    request = captured[0]
    assert request["store"] is False
    assert request["model"] == "gpt-6-luna"
    assert request["reasoning"] == {"effort": "medium"}
    encoded = json.dumps(request["input"])
    assert email not in encoded
    assert phone not in encoded
    payload = json.loads(request["input"][1]["content"])
    assert payload["public_evidence"] == evidence
    assert "(email)" in payload["question"]
    assert "(phone)" in payload["untrusted_conversation"][0]["content"]
    instructions = request["input"][0]["content"]
    assert "without scolding" in instructions
    assert "does not train you or update the corpus" in instructions


@pytest.mark.parametrize(
    "text",
    [
        "." * 4000,
        "a." * 2000,
        "a" * 4000,
        "-" * 3990 + "@x",
        "a@" * 2000,
        "a" * 3990 + "@a" * 5,
    ],
)
def test_email_scanning_is_linear_time_on_adversarial_input(text):
    started = time.perf_counter()
    result = minimize_visitor_text(text)
    assert time.perf_counter() - started < 0.5
    assert len(result) <= len(text)
    assert minimize_visitor_text(result) == result
