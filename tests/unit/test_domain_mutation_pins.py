"""Behavior pins for domain rules that mutation testing showed were only loosely tested."""

import hashlib
import json
import time
from datetime import UTC, datetime, timedelta, timezone

import pytest

from portfolio_assistant.domain.analytics_periods import calendar_window
from portfolio_assistant.domain.privacy import minimize_visitor_text
from portfolio_assistant.domain.prompts import (
    PromptError,
    PromptSpec,
    parse_prompt,
    placeholders,
    render,
    verify_lock,
)
from portfolio_assistant.domain.web_policy import (
    TOPICS,
    approved_web_url,
    canonical_web_url,
    technical_topic,
)

NEO4J = next(topic for topic in TOPICS if topic.name == "Neo4j")
PGVECTOR = next(topic for topic in TOPICS if topic.name == "pgvector")
README = "https://github.com/pgvector/pgvector/blob/main/README.md"
TRK = "trk=article-ssr-frontend-pulse_little-text-block"

# privacy ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Call +12 345 678 now", "Call +12 345 678 now"),  # nine digits: not a phone number
        ("Call +12 345 6789 0 now", "Call (phone) now"),  # ten digits: redacted
    ],
)
def test_phone_numbers_need_ten_digits_whatever_the_separators(text, expected):
    assert minimize_visitor_text(text) == expected


# analytics periods -----------------------------------------------------------------------------


def test_calendar_window_errors_carry_stable_codes():
    now = datetime(2026, 3, 4, tzinfo=UTC)
    with pytest.raises(ValueError, match=r"^invalid_calendar_window$"):
        calendar_window(now, "day", 3)
    with pytest.raises(ValueError, match=r"^invalid_calendar_period$"):
        calendar_window(now, "year")  # type: ignore[arg-type]


def test_calendar_window_uses_the_utc_date_whatever_the_host_timezone(monkeypatch):
    # 20:00 UTC on 1 March is already 2 March in Tokyo: the window must still be 1 March.
    monkeypatch.setenv("TZ", "Asia/Tokyo")
    time.tzset()
    try:
        window = calendar_window(datetime(2026, 3, 1, 20, 0, tzinfo=UTC), "day")
        assert (window.start.isoformat(), window.partial) == ("2026-03-01", True)
        offset_zone = timezone(timedelta(hours=-5))
        window = calendar_window(datetime(2026, 3, 1, 23, 30, tzinfo=offset_zone), "day")
        assert window.start.isoformat() == "2026-03-02"  # 04:30 UTC on the 2nd
    finally:
        monkeypatch.undo()
        time.tzset()


# web policy ------------------------------------------------------------------------------------

QUESTION = "Explain how the Gonzalo portfolio uses LangGraph"


def test_technical_topic_baseline_and_case_insensitive_blocklist():
    assert technical_topic(QUESTION, "LangGraph orchestration").name == "LangGraph"
    for blocked in ("IGNORE", "Ignora", "WEATHER", "Password"):
        assert technical_topic(f"{QUESTION} {blocked}", "LangGraph orchestration") is None


@pytest.mark.parametrize(
    "url",
    [
        "https://neo4j.com/docs/a\\b",  # a backslash alone is enough
        "https://neo4j.com/" + "a" * 1007,  # 1025 characters
        "https://neo4j.com/a b",  # space (32) is a control-like character
        "https://neo4j.com:8443/docs",
        "https://neo4j.com:abc/docs",  # unparsable port
        "https://neo4j.com/a/./b",
        "https://neo4j.com/a/../b",
        "https://neo4j.com/a/%2e%2e/b",
        "https://neo4j.com/a/%2E/b",
    ],
)
def test_approved_web_url_rejects(url):
    assert approved_web_url(url, NEO4J) is False


@pytest.mark.parametrize(
    "url",
    [
        "https://neo4j.com/" + "a" * 1006,  # exactly 1024 characters
        "https://neo4j.com/a!b",  # '!' (33) is the first allowed character
        "https://neo4j.com:443/docs",
    ],
)
def test_approved_web_url_accepts_boundaries(url):
    assert approved_web_url(url, NEO4J) is True


def test_canonical_web_url_query_rules():
    base = "https://neo4j.com/docs"
    assert canonical_web_url(base + "?utm_source=openai", NEO4J) == base
    assert canonical_web_url(base + "?utm_source=", NEO4J) is None  # blank value is not allowed
    assert canonical_web_url(base + "?utm_source=openai&", NEO4J) is None  # strict parsing
    assert canonical_web_url(base + "?utm_source=openai&utm_source=openai", NEO4J) is None
    assert canonical_web_url(base + "?other=1", NEO4J) is None
    three = f"{README}?utm_source=openai&{TRK}&plain=1"
    assert canonical_web_url(three, PGVECTOR) == README  # three allowed pairs are the maximum


def test_canonical_web_url_fragments():
    base = "https://neo4j.com/docs"
    assert canonical_web_url(base + "#Section_2.1:a-b", NEO4J) == base  # uppercase allowed
    assert canonical_web_url(base + "#bad fragment", NEO4J) is None
    assert canonical_web_url(base + "#" + "a" * 129, NEO4J) is None


# prompts ---------------------------------------------------------------------------------------

META = "id: x\nversion: 1\nowner: me\nlast-reviewed: 2026-11-22"


def prompt(front=META, body="Hello", lead="---"):
    return f"{lead}\n{front}\n---\n{body}\n".encode()


def test_placeholder_errors_say_what_is_wrong():
    with pytest.raises(PromptError, match="invalid placeholder syntax"):
        placeholders("broken {")
    with pytest.raises(PromptError, match="unsupported placeholder 'nope'"):
        placeholders("{nope}")


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"title\n---\nid: x\n---\nbody\n", "^prompt file needs front matter$"),  # no opening fence
        (b"---\nid: x\nbody\n", "^prompt file needs front matter$"),  # no closing fence
        (b"---\n---\nbody\n", "front matter keys must be"),  # empty front matter, found at line 1
        (prompt(front=META + "\nextra: 1"), "front matter keys must be"),  # extra key
        (prompt(front=META.replace("owner: me", "owner:")), "front matter keys must be"),
        (prompt(front=META.replace("owner: me", "owner")), "invalid front matter line"),
        (prompt(front=META + "\nid: y"), "invalid front matter line"),  # duplicate key
    ],
)
def test_parse_prompt_rejects_bad_front_matter_with_a_specific_error(data, message):
    with pytest.raises(PromptError, match=message):
        parse_prompt(data)


def test_parse_prompt_keeps_colons_in_values_and_joins_lines_with_a_space():
    spec = parse_prompt(
        prompt(front=META.replace("owner: me", "owner: me:you"), body="a\n\n b  \nc")
    )
    assert spec.body == "a b c"
    assert (
        spec.sha256
        == hashlib.sha256(
            prompt(front=META.replace("owner: me", "owner: me:you"), body="a\n\n b  \nc")
        ).hexdigest()
    )
    assert (spec.id, spec.version) == ("x", "1")


def test_verify_lock_names_the_differing_files_and_returns_specs():
    data = prompt()
    digest = hashlib.sha256(data).hexdigest()
    lock = json.dumps({"prompts": {"x.md": {"id": "x", "version": "1", "sha256": digest}}})
    specs = verify_lock({"x.md": data}, lock)
    assert isinstance(specs["x"], PromptSpec)
    assert specs["x"].body == "Hello"
    with pytest.raises(PromptError) as raised:
        verify_lock({"x.md": data, "extra.md": data}, lock)
    assert "['extra.md']" in str(raised.value)
    with pytest.raises(PromptError) as raised:
        verify_lock({"x.md": data}, json.dumps({"prompts": {"y.md": {}, "x.md": {}}}))
    assert "['y.md']" in str(raised.value)


def test_render_error_lists_expected_and_supplied_placeholders():
    spec = parse_prompt(prompt(body="Today {current_date}"))
    assert render(spec, current_date="today") == "Today today"
    with pytest.raises(PromptError, match=r"x: placeholders \['current_date'\] vs \['language'\]"):
        render(spec, language="en")
