"""Behavior pins for application-layer rules that mutation testing showed were loosely tested."""

import asyncio
import json
import logging
import re
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import pytest

from portfolio_assistant.application import runs as runs_module
from portfolio_assistant.application.answer import generate
from portfolio_assistant.application.contracts import AnswerCommand, Evidence, Usage, WorkflowEvent
from portfolio_assistant.application.conversations import Conversations
from portfolio_assistant.application.observability import measurements, stage_origin
from portfolio_assistant.application.runs import (
    RunService,
    citations,
    referenced_sources,
)
from portfolio_assistant.domain.errors import (
    DependencyUnavailableError,
    ProviderUnavailableError,
    RejectedError,
)
from portfolio_assistant.domain.messages import insufficient_message
from tests.support import FIXED_NOW, FixedClock
from tests.support_app import FakeStore

LOGGER = "portfolio_assistant"
SOURCE = Evidence(
    "id",
    "Public source",
    "https://example.test",
    "page",
    "a" * 40,
    "README.md",
    1,
    2,
    "Public evidence",
)


class Store:
    """In-memory RunStore that stays active unless a test turns it off."""

    def __init__(self):
        self.active = True

    async def start(self, run_id):
        return self.active

    async def history(self, run_id, conversation_id):
        return ()

    async def running(self, run_id):
        return self.active

    async def complete(self, run_id, conversation_id, answer, citations):
        return uuid4() if self.active else None

    async def fail(self, run_id, code):
        return self.active

    async def interrupt(self, run_id):
        return None


def sources(count):
    return tuple(replace(SOURCE, id=str(i), path=f"p{i}.md", title=f"T{i}") for i in range(count))


class StaticWorkflow:
    def __init__(self, *events, error=None):
        self.events, self.error, self.commands = events, error, []

    async def stream(self, command):
        self.commands.append(command)
        self.seen = (measurements.get(), stage_origin.get())
        for event in self.events:
            yield event
        if self.error:
            raise self.error


def service(workflow, **kwargs):
    kwargs.setdefault("fixture", False)
    return RunService(Store(), workflow, clock=FixedClock(), **kwargs)


async def collect(svc):
    return [event async for event in svc.execute(uuid4(), uuid4(), "question", "en")]


# answer.generate -----------------------------------------------------------------------


def test_generate_keeps_streaming_after_a_usage_record():
    class Provider:
        async def stream(self, *args):
            yield Usage(1, 1)
            yield "after usage"

    command = AnswerCommand("run", "question", "en")

    async def run():
        return [piece async for piece in generate(command, (), Provider(), None)]

    assert asyncio.run(run()) == ["after usage"]


# runs.referenced_sources / citations ---------------------------------------------------


def test_invalid_reference_message_is_exact():
    with pytest.raises(ValueError, match=r"^invalid source reference"):
        referenced_sources("claim [9]", 2)


@pytest.mark.parametrize("locale", ["en", "es"])
def test_fixture_mode_insufficient_answers_cite_nothing(locale):
    assert citations(sources(2), insufficient_message(locale), lambda *_: True) == []


def test_fixture_mode_checks_only_two_sources_and_passes_their_paths():
    calls = []

    def support(content, answer, path):
        calls.append((content, answer, path))
        return True

    records = citations(sources(4), "answer", support)

    assert [record["id"] for record in records] == ["0", "1"]
    assert calls == [(SOURCE.content, "answer", "p0.md"), (SOURCE.content, "answer", "p1.md")]


def test_citation_records_rename_title_to_label_and_drop_content():
    (record,) = citations(sources(1), "claim [1]", None)

    assert record["label"] == "T0"
    assert "title" not in record
    assert "content" not in record
    assert record["path"] == "p0.md"


# RunService construction and cleanup ---------------------------------------------------


def test_run_service_defaults_and_collaborators_are_kept():
    support = lambda *_: True  # noqa: E731
    svc = service(StaticWorkflow(), fixture=True, citation_support=support)

    assert svc.fixture is True
    assert svc.citation_support is support
    assert service(StaticWorkflow()).timeout_seconds == 60


def test_fixture_and_citation_support_must_agree():
    with pytest.raises(ValueError, match=r"^fixture mode requires citation_support"):
        service(StaticWorkflow(), fixture=True)


def test_drain_cleanup_interrupts_each_active_run_within_five_seconds(monkeypatch, caplog):
    seen, timeouts = [], []
    release = asyncio.Event()

    class HangingStore(Store):
        async def interrupt(self, run_id):
            seen.append(run_id)
            await release.wait()

    original = asyncio.wait

    async def wait(tasks, timeout=...):  # noqa: ASYNC109
        timeouts.append(timeout)
        return await original(tasks, timeout=0.05)

    # Proxy only the module's own asyncio reference; the global asyncio.wait stays untouched.

    monkeypatch.setattr(runs_module, "asyncio", SimpleNamespace(**{**vars(asyncio), "wait": wait}))
    run_id = uuid4()

    async def run():
        svc = RunService(HangingStore(), StaticWorkflow(), fixture=False, clock=FixedClock())
        svc._active_runs.add(run_id)
        with caplog.at_level(logging.WARNING, logger=LOGGER):
            await svc.drain_cleanup()
        release.set()
        await asyncio.gather(*svc._cleanup_tasks)

    asyncio.run(run())

    assert seen == [run_id]
    assert timeouts == [5]
    (record,) = caplog.records
    assert record.name == LOGGER
    assert json.loads(record.getMessage()) == {
        "operation": "run_cleanup",
        "status": "lease_recovery_pending",
    }


def test_interrupt_failure_is_logged_and_the_task_is_forgotten(caplog):
    class DownStore(Store):
        async def interrupt(self, run_id):
            raise DependencyUnavailableError

    async def run():
        svc = RunService(DownStore(), StaticWorkflow(), fixture=False, clock=FixedClock())
        with caplog.at_level(logging.WARNING, logger=LOGGER):
            task = svc._schedule_interrupt(uuid4())
            await task
            await asyncio.sleep(0)
        return svc

    svc = asyncio.run(run())

    (record,) = caplog.records
    assert record.name == LOGGER
    assert json.loads(record.getMessage()) == {
        "operation": "run_cleanup",
        "status": "lease_recovery_pending",
    }
    assert svc._cleanup_tasks == set()


def test_finished_cleanup_tolerates_a_cancelled_task():
    async def run():
        svc = service(StaticWorkflow())
        task = asyncio.create_task(asyncio.sleep(10))
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        svc._cleanup_finished(task)

    asyncio.run(run())


# RunService.execute --------------------------------------------------------------------


def test_started_run_is_active_only_while_it_streams():
    async def run():
        svc = service(StaticWorkflow(WorkflowEvent("answer", text="done")))
        run_id = uuid4()
        stream = svc._execute(run_id, uuid4(), "q", "en")
        first = await anext(stream)
        assert first.name == "run.started"
        assert first.payload == {"state": "running"}
        assert svc._active_runs == {run_id}
        _ = [event async for event in stream]
        assert svc._active_runs == set()

    asyncio.run(run())


def test_run_cancelled_while_streaming_ends_with_an_empty_payload():
    class SilentWorkflow:
        async def stream(self, command):
            await asyncio.sleep(30)
            yield WorkflowEvent("answer", text="never")

    class CancelledStore(Store):
        async def running(self, run_id):
            return False

    async def run():
        svc = RunService(CancelledStore(), SilentWorkflow(), fixture=False, clock=FixedClock())
        return [event async for event in svc._execute(uuid4(), uuid4(), "q", "en")]

    events = asyncio.run(run())
    assert [(event.name, event.payload) for event in events] == [
        ("run.started", {"state": "running"}),
        ("run.cancelled", {}),
    ]


def test_cancelled_run_event_has_an_empty_payload():
    async def run():
        store = Store()
        store.active = False
        svc = RunService(store, StaticWorkflow(), fixture=False, clock=FixedClock())
        return [event async for event in svc._execute(uuid4(), uuid4(), "q", "en")]

    (event,) = asyncio.run(run())
    assert (event.name, event.payload) == ("run.cancelled", {})


def test_evidence_becomes_a_status_event_with_the_source_count():
    workflow = StaticWorkflow(WorkflowEvent("evidence", sources=sources(3)))
    events = asyncio.run(collect(service(workflow)))

    status = next(event for event in events if event.name == "run.status")
    assert status.payload == {"phase": "evidence_found", "sources": 3}


def test_presentation_context_reaches_the_workflow():
    context = object()
    workflow = StaticWorkflow()

    async def run():
        svc = service(workflow)
        _ = [e async for e in svc.execute(uuid4(), uuid4(), "q", "en", context)]

    asyncio.run(run())
    assert workflow.commands[0].context is context


def test_measurements_are_collected_only_when_an_observer_exists():
    plain = StaticWorkflow()
    asyncio.run(collect(service(plain)))
    assert plain.seen[0] is None
    assert plain.seen[1] is not None

    watched = StaticWorkflow()
    asyncio.run(collect(service(watched, observer=SimpleNamespace(record=lambda _: None))))
    assert isinstance(watched.seen[0], list)


class Ticker:
    """perf_counter replacement that advances one second per call."""

    def __init__(self, step=1.0):
        self.now, self.step = 10.0, step

    def __call__(self):
        value = self.now
        self.now += self.step
        return value


def observed(workflow, monkeypatch, step=1.0):
    records = []
    monkeypatch.setattr(runs_module, "perf_counter", Ticker(step))
    svc = service(workflow, observer=SimpleNamespace(record=records.append))
    events = asyncio.run(collect(svc))
    return events, records


def test_execution_record_measures_first_delta_and_total_duration(monkeypatch):
    workflow = StaticWorkflow(
        WorkflowEvent("evidence", sources=sources(1)),
        WorkflowEvent("delta", text="a"),
        WorkflowEvent("delta", text="b"),
        WorkflowEvent("answer", text="ab"),
    )
    _, (record,) = observed(workflow, monkeypatch)

    assert record.outcome == "completed"
    assert record.first_token_ms == 1000
    assert record.duration_ms == 2000
    assert record.error_code is None
    assert record.started_at == FIXED_NOW
    assert re.fullmatch(r"[0-9a-f]{32}", record.trace_id)


def test_run_without_a_delta_has_no_first_token_and_a_zero_duration(monkeypatch):
    _, (record,) = observed(StaticWorkflow(), monkeypatch, step=0.0)

    assert record.first_token_ms is None
    assert record.duration_ms == 0


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (RejectedError("knowledge_updating"), "knowledge_updating"),
        (RejectedError("dependency_unavailable"), "dependency_unavailable"),
        (RejectedError("budget_exhausted"), "budget_exhausted"),
        (ProviderUnavailableError(), "provider_unavailable"),
        (RuntimeError("boom"), "generation_failed"),
        (RejectedError("something_new"), "other"),
    ],
)
def test_failed_run_records_a_bounded_error_code(monkeypatch, error, code):
    events, (record,) = observed(StaticWorkflow(error=error), monkeypatch)

    assert events[-1].name == "run.failed"
    assert record.outcome == "failed"
    assert record.error_code == code


def test_dropped_observation_is_logged_without_failing_the_run(caplog):
    def broken(_):
        raise RuntimeError("secret detail")

    svc = service(StaticWorkflow(), observer=SimpleNamespace(record=broken))
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        events = asyncio.run(collect(svc))

    assert events[-1].name == "run.completed"
    (record,) = caplog.records
    assert record.name == LOGGER
    assert json.loads(record.getMessage()) == {
        "operation": "observability",
        "status": "record_dropped",
    }


# RunService._wait_for_workflow ---------------------------------------------------------


def wait_args(running):
    store = Store()

    async def check(_):
        await asyncio.sleep(0)
        return running()

    store.running = check
    return RunService(store, StaticWorkflow(), fixture=False, clock=FixedClock())


def test_wait_raises_the_exact_timeout_once_the_deadline_passes():
    async def run():
        svc = wait_args(lambda: True)
        loop = asyncio.get_running_loop()
        pending = asyncio.get_running_loop().create_future()
        with pytest.raises(TimeoutError, match=r"^run deadline exceeded"):
            await asyncio.wait_for(
                svc._wait_for_workflow(uuid4(), pending, loop, loop.time() + 0.05), 2
            )

    asyncio.run(run())


def test_wait_treats_an_exactly_reached_deadline_as_expired():
    async def run():
        svc = wait_args(lambda: True)
        frozen = SimpleNamespace(time=lambda: 5.0)
        pending = asyncio.get_running_loop().create_future()
        with pytest.raises(TimeoutError, match=r"^run deadline exceeded"):
            await asyncio.wait_for(svc._wait_for_workflow(uuid4(), pending, frozen, 5.0), 2)

    asyncio.run(run())


def test_wait_notices_cancellation_while_the_provider_is_silent():
    async def run():
        svc = wait_args(lambda: False)
        loop = asyncio.get_running_loop()
        pending = loop.create_future()
        started = loop.time()
        result = await asyncio.wait_for(
            svc._wait_for_workflow(uuid4(), pending, loop, loop.time() + 30), 2
        )
        return result, loop.time() - started

    result, elapsed = asyncio.run(run())
    assert result is False
    assert elapsed < 0.5


# RunService._finalize ------------------------------------------------------------------


def test_fixture_mode_cites_only_supported_sources():
    workflow = StaticWorkflow(
        WorkflowEvent("evidence", sources=sources(3)),
        WorkflowEvent("answer", text="no markers here"),
    )
    svc = RunService(
        Store(),
        workflow,
        fixture=True,
        citation_support=lambda _content, _answer, path: path == "p1.md",
        clock=FixedClock(),
    )
    events = asyncio.run(collect(svc))

    final = next(event for event in events if event.name == "message.completed")
    assert [c["id"] for c in final.payload["citations"]] == ["1"]
    assert final.payload["content"] == "no markers here"


# Conversations -------------------------------------------------------------------------


def test_bootstrap_secrets_have_the_documented_entropy():
    service_ = Conversations(FakeStore(), 7, "key", clock=FixedClock())

    raw, session = service_.bootstrap("client")

    assert len(raw) == 64  # 48 random bytes, urlsafe base64
    assert len(session.csrf_token) == 43  # 32 random bytes


def test_create_forwards_the_title_to_storage():
    store = FakeStore()
    seen = []
    original = store.create
    store.create = lambda session_id, title: seen.append(title) or original(session_id, title)
    service_ = Conversations(store, 7, "key", clock=FixedClock())
    _, session = service_.bootstrap("client")

    service_.create(session, "My title")

    assert seen == ["My title"]
