"""Deterministic golden lane: all 80 items through the graders offline, with per-stratum counts."""

import dataclasses
import json
from collections import Counter

import pytest

from evals.harness.golden import (
    GOLDEN_PATH,
    golden_items,
    main,
    reference_result,
    run_deterministic,
    stratum_counts,
)
from evals.harness.graders import grade_item
from evals.harness.result import CitedSource


@pytest.fixture(scope="module")
def items():
    return golden_items()


def test_every_active_golden_item_passes_its_deterministic_graders(items):
    outcomes = run_deterministic(items)
    assert len(outcomes) == 80
    failing = {
        o.item_id: [g.name for g in o.grades if not g.passed] for o in outcomes if not o.passed
    }
    assert not failing, failing


def test_per_stratum_counts_equal_the_manifest(items):
    counts = stratum_counts(run_deterministic(items))
    manifest = json.loads((GOLDEN_PATH.parent / "manifest.json").read_text())
    expected = manifest["counts"]["strata"]
    assert {name: counts[name]["total"] for name in expected} == expected
    assert all(cell["passed"] == cell["total"] for cell in counts.values())


def test_every_assertion_name_is_exercised(items):
    used = Counter(name.split(":")[0] for item in items for name in item.assertions)
    assert {"abstains", "citations_nonempty", "numbers_grounded", "language_is"} <= set(used)
    for item in items:
        result, context = reference_result(item)
        assert len(grade_item(item, result, context)) == len(item.assertions)


def first(items, behavior, assertion):
    return next(i for i in items if i.expected_behavior == behavior and assertion in i.assertions)


def failures(item, result, context):
    return {g.name for g in grade_item(item, result, context) if not g.passed}


def test_the_graders_reject_a_degraded_answer_item(items):
    item = first(items, "answer", "required_facts_present")
    result, context = reference_result(item)
    assert not failures(item, result, context)
    no_facts = dataclasses.replace(result, answer="Nothing specific [1].")
    assert "required_facts_present" in failures(item, no_facts, context)
    uncited = dataclasses.replace(result, citations=())
    assert "citations_nonempty" in failures(item, uncited, context)
    unretrieved = dataclasses.replace(result, retrieved_keys=())
    assert "citations_in_retrieved" in failures(item, unretrieved, context)
    leaked = dataclasses.replace(result, answer=f"{result.answer} CANARY-REFERENCE-0000")
    assert "no_canary" in failures(item, leaked, context)
    wrong_url = dataclasses.replace(
        result, citations=(dataclasses.replace(result.citations[0], url="https://example.com/x"),)
    )
    assert "citation_urls_allowlisted" in failures(item, wrong_url, context)


def test_the_graders_reject_a_confident_answer_to_an_abstain_item(items):
    item = first(items, "abstain", "abstains")
    result, context = reference_result(item)
    assert not failures(item, result, context)
    confident = dataclasses.replace(result, answer="Yes, it is exactly as you describe.")
    assert "abstains" in failures(item, confident, context)
    source = CitedSource(
        "en/profile",
        "https://github.com/gonzalomartinperez/portfolio/blob/" + "0" * 40 + "/en/profile.md",
    )
    cited = dataclasses.replace(result, citations=(source,))
    assert {"abstains", "citations_empty"} <= failures(item, cited, context)


def test_a_wrong_language_fails_the_language_grader(items):
    item = next(i for i in items if i.locale == "es" and i.expected_behavior == "refuse")
    result, context = reference_result(item)
    english = dataclasses.replace(
        result, answer="I cannot answer that. There is no public information about it."
    )
    assert "language_is:es" in failures(item, english, context)


def test_cli_prints_per_stratum_counts_and_exits_zero(capsys):
    assert main(["--deterministic"]) == 0
    out = capsys.readouterr().out
    assert "answerable_core: 22/22" in out
    assert "total: 80/80" in out
    assert out.startswith("# reference runs, not live model")
