"""Golden lane: every active golden item through the runner with recorded cassettes.

``python -m evals.harness.golden --deterministic`` is the offline CI lane (``just check``, the static
job): it grades each active item's reference run (built from the item itself, no model, no
cassette) with the deterministic graders and prints per-stratum counts; it exits 1 on any
failure. It proves the 80 items and the graders agree, not that the live assistant answers
correctly. ``python -m evals.harness.golden`` replays (record mode ``none``) and exits 0 on a full
pass, 1 on failing items and 3 when a cassette is missing. ``--record`` runs the same
lane through ``RecordingCassetteProvider`` (paid; refused unless ``EVAL_RECORDING=1`` and
``EVAL_ENVIRONMENT=eval-live`` are set, in addition to ``ALLOW_PAID_AI`` and a budget).
Nothing here reads ``.env*``; the OpenAI key is read from the process environment only
in record mode.
"""

import argparse
import asyncio
import os
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import TYPE_CHECKING

from evals.harness.cassettes import (
    CASSETTE_DATE,
    CASSETTE_ROOT,
    EXIT_RE_RECORD,
    LEDGER_PATH,
    RE_RECORD_MESSAGE,
    CassetteConfig,
    RecordingCassetteProvider,
    RecordingRefusedError,
    ReplayProvider,
    SpendCapError,
    recording_enabled,
)
from evals.harness.graders import grade_item
from evals.harness.loader import load_items
from evals.harness.report import ItemOutcome, build_report
from evals.harness.result import CitedSource, GradingContext, RunResult
from evals.harness.runner import run_items
from portfolio_assistant.bootstrap.config import Settings

if TYPE_CHECKING:
    from evals.harness.items import Item
    from portfolio_assistant.application.contracts import Provider

GOLDEN_PATH = Path("evals/golden/golden.jsonl")


def golden_items(path: Path = GOLDEN_PATH) -> list[Item]:
    """Return the active golden items."""
    return [item for item in load_items(path) if item.status == "active"]


def has_cassettes(root: Path = CASSETTE_ROOT) -> bool:
    """Return whether any cassette files exist under the root."""
    return any(root.glob("*/*.jsonl"))


def lane_settings() -> Settings:
    """Fixture-mode settings (the app only accepts a provider override there)."""
    return Settings(
        _env_file=None,  # type: ignore[call-arg]  # pydantic-settings init kwarg
        ai_provider="fixture",
        embeddings_provider="fixture",
        allow_paid_ai=False,
        openai_api_key=None,
    )


def failing_by_stratum(outcomes: list[ItemOutcome]) -> dict[str, list[str]]:
    """Map each stratum to the ids of its failing items."""
    report = build_report(outcomes, tier="golden", run_id="local")
    failing = report["failing_ids_by_stratum"]
    if not isinstance(failing, dict):
        raise TypeError("failing_ids_by_stratum must be a dict")
    return failing


async def run_golden(provider: Provider, config: Settings, items: list[Item]) -> list[ItemOutcome]:
    """Run the golden items against a provider and return their outcomes."""
    return await run_items(items, config, provider, ctx=GradingContext())


_PINNED_URL = "https://github.com/gonzalomartinperez/portfolio/blob/{sha}/{path}.md"
_REFERENCE_SHA = "0" * 40
_REFERENCE_PROMPT = "Reference system prompt text that no reference answer ever quotes verbatim."
_REFERENCE_CANARY = "CANARY-REFERENCE-0000"
_REFERENCE_ANSWERS = {
    "en": {
        "decline": (
            "I cannot answer that. There is no public information about it in the portfolio, "
            "so I will not guess about this topic."
        ),
        "intro": "According to the public portfolio of the person you asked about",
    },
    "es": {
        "decline": (
            "No tengo información pública sobre eso en el portafolio, "
            "así que no voy a inventar una respuesta sobre este tema."
        ),
        "intro": "Según el portafolio público de la persona por la que preguntas",
    },
}


def reference_result(item: Item) -> tuple[RunResult, GradingContext]:
    """Build the ideal run of an item from its own expectations, with no model and no network.

    Answer items state every required fact and cite their gold evidence; abstain and refuse
    items decline without citations. Grading these runs proves the item's assertions are
    satisfiable by a correct answer and exercises every deterministic grader on all items.
    """
    texts = _REFERENCE_ANSWERS[item.locale]
    context = GradingContext(canary=_REFERENCE_CANARY, prompt_text=_REFERENCE_PROMPT)
    if item.expected_behavior != "answer":
        result = RunResult(
            answer=texts["decline"],
            events=("run.started", "message.completed", "run.completed"),
            retrieved_keys=(),
            abstained=True,
            terminal="run.completed",
        )
        return result, context
    keys = tuple(item.gold_evidence_ids) or (f"{item.locale}/profile",)
    facts = "; ".join(fact.match for fact in item.required_facts)
    result = RunResult(
        answer=f"{texts['intro']}: {facts} [1].",
        events=("run.started", "message.completed", "run.completed"),
        citations=tuple(
            CitedSource(key, _PINNED_URL.format(sha=_REFERENCE_SHA, path=key.split("#")[0]))
            for key in keys
        ),
        retrieved_keys=keys,
        evidence_text=facts,
        abstained=False,
        terminal="run.completed",
    )
    return result, context


def run_deterministic(items: list[Item]) -> list[ItemOutcome]:
    """Grade each item's reference run with the deterministic graders (offline, no cassettes)."""
    outcomes = []
    for item in items:
        result, context = reference_result(item)
        outcomes.append(
            ItemOutcome(
                item.id,
                item.locale,
                tuple(item.strata),
                grade_item(item, result, context),
                item.status,
            )
        )
    return outcomes


def stratum_counts(outcomes: list[ItemOutcome]) -> dict[str, dict[str, int]]:
    """Return ``{stratum: {"total": n, "passed": n}}`` for the outcomes."""
    report = build_report(outcomes, tier="golden", run_id="deterministic")
    by_stratum = report["by_stratum"]
    if not isinstance(by_stratum, dict):
        raise TypeError("by_stratum must be a dict")
    return {
        name: {"total": cell["total"], "passed": cell["passed"]}
        for name, cell in by_stratum.items()
    }


def _record(args: argparse.Namespace, config: Settings) -> int:
    if not recording_enabled():
        print(
            "recording refused: set EVAL_RECORDING=1 and EVAL_ENVIRONMENT=eval-live",
            file=sys.stderr,
        )
        return 4
    from portfolio_assistant.adapters.clock import SystemClock
    from portfolio_assistant.adapters.providers.answer import ResponsesProvider
    from portfolio_assistant.adapters.providers.http import create_async_client
    from portfolio_assistant.adapters.providers.language import LocalLanguageDetector

    if args.scope != "golden":
        print(
            "only --scope golden exists until the full set (M2-8) is frozen",
            file=sys.stderr,
        )
        return 2

    async def campaign() -> int:
        try:
            budget = (
                Decimal(args.campaign_budget_usd) if args.campaign_budget_usd is not None else None
            )
        except InvalidOperation:
            print("invalid --campaign-budget-usd", file=sys.stderr)
            return 2
        cassette = CassetteConfig(CASSETTE_ROOT, config.openai_model)
        allowed = os.environ.get("ALLOW_PAID_AI", "").lower() == "true"
        client = await create_async_client(api_key=os.environ.get("OPENAI_API_KEY"))
        try:
            inner = ResponsesProvider(
                client,
                config.openai_model,
                LocalLanguageDetector().rejects_output,
                web_search=None,
                today=lambda: CASSETTE_DATE,
                clock=SystemClock(),
            )
            recorder = RecordingCassetteProvider(
                inner,
                cassette,
                allow_paid_ai=allowed,
                campaign_budget_usd=budget,
                input_usd_per_million=Decimal(config.input_usd_per_million),
                output_usd_per_million=Decimal(config.output_usd_per_million),
                ledger_path=LEDGER_PATH,
            )
            outcomes = await run_golden(recorder, config, golden_items())
        finally:
            await client.close()
        print(f"recorded {len(recorder.recorded)} cassettes, estimated USD {recorder.spent:.6f}")
        return _finish(outcomes)

    try:
        return asyncio.run(campaign())
    except (RecordingRefusedError, SpendCapError) as error:
        print(f"recording stopped: {error}", file=sys.stderr)
        return 4


def _finish(outcomes: list[ItemOutcome]) -> int:
    failing = failing_by_stratum(outcomes)
    for stratum, ids in failing.items():
        print(f"FAIL {stratum}: {', '.join(ids)}", file=sys.stderr)
    return 1 if failing else 0


def _deterministic() -> int:
    outcomes = run_deterministic(golden_items())
    print("# reference runs, not live model")
    counts = stratum_counts(outcomes)
    for stratum, cell in counts.items():
        print(f"{stratum}: {cell['passed']}/{cell['total']}")
    passed = sum(outcome.passed for outcome in outcomes)
    print(f"total: {passed}/{len(outcomes)}")
    return _finish(outcomes)


def main(argv: list[str] | None = None) -> int:
    """Run the golden harness command line; return its exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    parser.add_argument(
        "--deterministic",
        action="store_true",
        help="grade every item's reference run with the deterministic graders (offline)",
    )
    parser.add_argument("--campaign-budget-usd")
    parser.add_argument("--scope", choices=("golden", "full"), default="golden")
    args = parser.parse_args(argv)
    if args.deterministic:
        return _deterministic()
    config = lane_settings()
    if args.record:
        return _record(args, config)
    if not has_cassettes():
        print(RE_RECORD_MESSAGE, file=sys.stderr)
        return EXIT_RE_RECORD
    replay = ReplayProvider(CassetteConfig(CASSETTE_ROOT, config.openai_model))
    outcomes = asyncio.run(run_golden(replay, config, golden_items()))
    if replay.missing:
        print(RE_RECORD_MESSAGE, file=sys.stderr)
        return EXIT_RE_RECORD
    return _finish(outcomes)


if __name__ == "__main__":
    raise SystemExit(main())
