"""Mutation gates use deterministic evidence, never launch a campaign in tests."""

from collections import Counter
from datetime import date

import pytest

from scripts.mutation_gate import changed_scope, evaluate, parse_modules, parse_results


def baseline(ratchet=70):
    return {
        "break": 60,
        "warn_until": "2026-11-28",
        "groups": {"domain": {"ratchet": ratchet, "target": 75}},
    }


def test_results_group_by_package_and_do_not_credit_timeouts():
    output = """
 portfolio_assistant.domain.budget.x_cost__mutmut_1: killed
 portfolio_assistant.domain.budget.x_cost__mutmut_2: timeout
 portfolio_assistant.application.answer.x_run__mutmut_1: survived
 portfolio_assistant.ai.retrieval.x_search__mutmut_1: no tests
 evals.harness.graders.x_grade__mutmut_1: killed
 portfolio_assistant.domain.privacy.x_clean__mutmut_1: not checked
"""
    groups = parse_results(output)
    assert groups["domain"] == Counter(killed=1, timeout=1)
    assert set(groups) == {"domain", "application", "ai", "graders"}
    messages, failed = evaluate(
        groups={"domain": groups["domain"]},
        baseline=baseline(),
        today=date(2026, 11, 29),
    )
    assert failed
    assert "50.00%" in messages[0]


@pytest.mark.parametrize(
    "output",
    [
        "",
        "garbage",
        "portfolio_assistant.domain.x: new status",
        "tests.x: killed",
        "portfolio_assistant.domain.x: not checked",
        "portfolio_assistant.domain.x: killed\nportfolio_assistant.domain.x: killed",
    ],
)
def test_invalid_or_empty_evidence_fails(output):
    with pytest.raises(
        ValueError,
        match=r"No measured mutation results|Invalid mutation result: 'garbage'|Unknown status or duplicate mutant: portfolio_assistant\.domain\.x|Unscoped mutant: tests\.x",
    ):
        parse_results(output)


@pytest.mark.parametrize(
    ("today", "enforce", "warn", "failed"),
    [
        (date(2026, 11, 14), False, False, False),
        (date(2026, 11, 28), False, True, False),
        (date(2026, 11, 29), False, True, True),
        (date(2026, 11, 14), True, True, True),
    ],
)
def test_warning_expires_and_enforcement_wins(today, enforce, warn, failed):
    messages, result = evaluate(
        {"domain": Counter(killed=6, survived=4)},
        baseline(),
        today,
        enforce=enforce,
        warn=warn,
    )
    assert result is failed
    assert "shortfall 10.00" in messages[0]


@pytest.mark.parametrize(
    ("killed", "ratchet", "failed"),
    [(6, None, False), (5, None, True), (7, 70, False), (6, 70, True)],
)
def test_break_floor_and_measured_ratchet(killed, ratchet, failed):
    _, result = evaluate(
        {"domain": Counter(killed=killed, survived=10 - killed)},
        baseline(ratchet),
        date(2026, 11, 29),
    )
    assert result is failed


def test_warning_period_cannot_be_extended():
    spec = baseline()
    spec["warn_until"] = "2026-11-29"
    with pytest.raises(ValueError, match=r"Warning deadline must be within the 14\-day rollout"):
        evaluate({"domain": Counter(killed=1)}, spec, date(2026, 11, 14))


def test_changed_selection_excludes_tests_unscoped_and_non_python():
    assert changed_scope(
        [
            "tests/unit/test_budget.py",
            "src/portfolio_assistant/domain/budget.py",
            "src/portfolio_assistant/adapters/client.py",
            "README.md",
        ],
        ["src/portfolio_assistant/domain/budget.py"],
    ) == ["src/portfolio_assistant/domain/budget.py"]


def test_changed_files_run_is_held_to_the_break_floor_not_the_ratchet():
    groups = {"domain": Counter(killed=65, survived=35)}
    _, full_failed = evaluate(groups, baseline(ratchet=75), date(2026, 11, 22), enforce=True)
    _, pr_failed = evaluate(
        groups, baseline(ratchet=75), date(2026, 11, 22), enforce=True, changed=True
    )
    assert full_failed
    assert not pr_failed


def test_changed_files_run_still_fails_below_the_break_floor():
    groups = {"domain": Counter(killed=59, survived=41)}
    _, failed = evaluate(groups, baseline(), date(2026, 11, 22), enforce=True, changed=True)
    assert failed


def test_mutation_sandbox_never_copies_the_sealed_holdout():
    import tomllib
    from pathlib import Path

    copied = tomllib.loads(Path("pyproject.toml").read_text())["tool"]["mutmut"]["also_copy"]
    assert "evals" not in copied
    assert not [entry for entry in copied if entry.startswith("evals/full")]
    expected = {
        f"evals/{child.name}"
        for child in Path("evals").iterdir()
        if child.name not in {"full", "__pycache__"}
    }
    assert expected <= set(copied)


def full_baseline():
    base = baseline()
    base["groups"]["application"] = {"ratchet": 70, "target": 75}
    base["module_targets"] = {"src/portfolio_assistant/domain/budget.py": 85}
    return base


def counts(killed, survived=0):
    return Counter(killed=killed, survived=survived)


def test_a_full_run_fails_when_a_baseline_group_is_missing():
    groups = {"domain": counts(10)}
    messages, failed = evaluate(
        groups,
        full_baseline(),
        date(2026, 12, 6),
        enforce=True,
        modules={"portfolio_assistant.domain.budget": counts(10)},
    )
    assert failed
    assert any("application: no measured mutants" in message for message in messages)


def test_a_changed_run_does_not_need_every_group():
    messages, failed = evaluate(
        {"domain": counts(10)},
        full_baseline(),
        date(2026, 12, 6),
        enforce=True,
        changed=True,
    )
    assert not failed, messages


def test_the_budget_module_target_fails_below_85_and_when_missing():
    groups = {"domain": counts(10), "application": counts(10)}
    base = full_baseline()
    today = date(2026, 12, 6)
    low = {"portfolio_assistant.domain.budget": counts(80, 20)}
    _, failed = evaluate(groups, base, today, enforce=True, modules=low)
    assert failed
    ok = {"portfolio_assistant.domain.budget": counts(90, 10)}
    assert not evaluate(groups, base, today, enforce=True, modules=ok)[1]
    assert evaluate(groups, base, today, enforce=True, modules={})[1]
    # A PR run that does not touch the module is not held to it.
    assert not evaluate(groups, base, today, enforce=True, changed=True, modules={})[1]
    # A PR run that touches it below the target fails.
    assert evaluate(groups, base, today, enforce=True, changed=True, modules=low)[1]


def test_modules_are_counted_per_file_without_unchecked_mutants():
    modules = parse_modules(
        """
 portfolio_assistant.domain.budget.x_cost__mutmut_1: killed
 portfolio_assistant.domain.budget.x_cost__mutmut_2: survived
 portfolio_assistant.domain.privacy.x_clean__mutmut_1: not checked
"""
    )
    assert modules == {"portfolio_assistant.domain.budget": Counter(killed=1, survived=1)}


def test_committed_baseline_budget_target_matches_the_documented_85():
    import json

    from tests.support import ROOT

    committed = json.loads((ROOT / "tests/mutation-baseline.json").read_text())
    assert committed["module_targets"]["src/portfolio_assistant/domain/budget.py"] == 85
