"""Module-level mypy ratchet: the ignore_errors offender list may only shrink.

The ratchet is per module, not per error. Every other non-test module is strictly typed, and the
config shape is checked so errors cannot be hidden another way.
"""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["mypy"]

# Frozen on 2026-12-05 when scripts, scorecard and contracts joined the mypy gate.
# Removing a module here (after fixing its errors) is the only allowed edit.
FROZEN_OFFENDERS = frozenset(
    {
        "scorecard.collect",
        "scorecard.ratchet",
        "scorecard.__main__",
        "scripts.benchmark_database_queries",
        "scripts.ci_profile",
        "scripts.evaluate_assistant",
        "scripts.readme_results",
        "scripts.refresh_corpus",
        "scripts.release_candidate",
        "scripts.skill_activation_eval",
    }
)


def offenders() -> set[str]:
    """Return the modules whose mypy errors are ignored."""
    return {
        module
        for override in CONFIG["overrides"]
        if override.get("ignore_errors")
        for module in override["module"]
    }


def test_offender_list_never_grows() -> None:
    assert offenders() <= FROZEN_OFFENDERS


def test_offenders_are_real_modules() -> None:
    for module in offenders():
        assert (ROOT / (module.replace(".", "/") + ".py")).is_file(), module


def test_mypy_covers_every_non_test_package() -> None:
    assert {"src", "evals", "scripts", "scorecard", "contracts"} <= set(CONFIG["files"])
    assert CONFIG["strict"] is True


def test_no_other_way_to_hide_errors() -> None:
    for key in ("exclude", "disable_error_code", "ignore_errors"):
        assert key not in CONFIG, key
    for override in CONFIG["overrides"]:
        if override.get("ignore_errors"):
            assert set(override) == {"module", "ignore_errors"}
        else:
            assert set(override) - {"module"} == {"ignore_missing_imports"}
            assert override["module"] == ["yaml"]
