"""Module-level (per-file) C901 ratchet: the offender list outside src/ may only shrink.

The ratchet is per file, not per function: a listed file may not gain new offenders unnoticed, so
refactor and delete the file from the list. Config shape is checked so the list cannot be bypassed.
"""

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
    ignored = {path for path, rules in RUFF["per-file-ignores"].items() if "C901" in rules}
    assert ignored <= FROZEN_OFFENDERS | {"tests/**"}


def test_per_file_keys_are_normalized() -> None:
    for path in RUFF["per-file-ignores"]:
        assert not path.startswith("./"), path
        if "C901" in RUFF["per-file-ignores"][path] and path != "tests/**":
            assert "*" not in path, path


def test_complexity_limit_is_ten_and_not_globally_ignored() -> None:
    assert RUFF["mccabe"]["max-complexity"] <= 10
    assert "C901" not in RUFF.get("ignore", [])
    assert "C901" not in RUFF.get("extend-ignore", [])
    assert "C90" in RUFF["extend-select"]


def test_offenders_exist() -> None:
    for path in FROZEN_OFFENDERS:
        assert (ROOT / path).is_file(), path
