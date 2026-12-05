"""The C901 offender list outside src/ may only shrink."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUFF = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["ruff"]["lint"]

# Frozen on 2026-12-05 when C901 started covering scripts, evals, scorecard and contracts.
FROZEN_OFFENDERS = frozenset(
    {
        "evals/harness/distill_full.py",
        "scorecard/collect.py",
        "scripts/check_architecture.py",
        "scripts/ci_profile.py",
        "scripts/container_smoke.py",
        "scripts/database_security_receipt.py",
        "scripts/evaluation_isolation.py",
        "scripts/proxy_smoke.py",
        "scripts/release_candidate.py",
        "scripts/validate_skills.py",
        "scripts/verify_project_databases.py",
    }
)
TOOLING_ROOTS = ("scripts/", "evals/", "scorecard/", "contracts/")


def test_c901_offender_list_never_grows() -> None:
    ignored = {
        path
        for path, rules in RUFF["per-file-ignores"].items()
        if "C901" in rules and path.startswith(TOOLING_ROOTS) and "*" not in path
    }
    assert ignored <= FROZEN_OFFENDERS


def test_no_blanket_c901_ignore_for_tooling() -> None:
    for path, rules in RUFF["per-file-ignores"].items():
        if path.startswith(TOOLING_ROOTS) and "*" in path:
            assert "C901" not in rules, path


def test_offenders_exist() -> None:
    for path in FROZEN_OFFENDERS:
        assert (ROOT / path).is_file(), path
