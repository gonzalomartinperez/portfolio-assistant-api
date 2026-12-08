"""Collectors for import contracts, complexity, dead code and the mutation criterion."""

import json
from pathlib import Path

import pytest

from scorecard.collect import (
    IMPORT_CONTRACTS_MIN,
    collect,
    import_linter_contracts,
    vulture_findings,
)

ROOT = Path(__file__).resolve().parents[2]
CLEAN_LINT = "Application siblings are acyclic KEPT\n\nContracts: 5 kept, 0 broken.\n"
BROKEN_LINT = "Layers BROKEN\n\nContracts: 4 kept, 1 broken.\n"
FINDING = "src/pkg/mod.py:12: unused function 'helper' (60% confidence)\n"


def status(root: Path, criterion: str, artifacts: Path | None = None) -> str:
    result = collect(artifacts or root / "artifacts", root)
    return result["criteria"][criterion]["status"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (CLEAN_LINT, (5, 0)),
        (BROKEN_LINT, (4, 1)),
        ("Contracts: 12 kept, 0 broken.", (12, 0)),
        ("Traceback (most recent call last):\nboom\n", None),
        ("", None),
    ],
)
def test_import_linter_output_is_parsed_or_missing(tmp_path, text, expected):
    path = tmp_path / "import-linter.txt"
    path.write_text(text)

    assert import_linter_contracts(path) == expected
    assert import_linter_contracts(tmp_path / "absent.txt") is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("exit=0\n", 0),
        (FINDING + "exit=3\n", 1),
        (FINDING * 2 + "src/a.py:3: unused import 'os' (90% confidence)\nexit=3\n", 3),
        (FINDING, None),  # no exit line: the tool did not finish
        ("Traceback\nexit=1\n", None),  # a crash is not a finding count
        ("", None),
        ("exit=3\n", None),  # findings reported but none parsed
        (FINDING + "exit=0\n", None),  # clean exit with findings in the text
    ],
)
def test_vulture_output_needs_its_exit_line(tmp_path, text, expected):
    path = tmp_path / "vulture.txt"
    path.write_text(text)

    assert vulture_findings(path) == expected
    assert vulture_findings(tmp_path / "absent.txt") is None


def write(directory: Path, name: str, text: str) -> None:
    directory.mkdir(exist_ok=True)
    (directory / name).write_text(text)


def test_import_linter_criterion_passes_fails_and_stays_unmet(tmp_path):
    art = tmp_path / "artifacts"
    assert status(tmp_path, "D1.import_linter", art) == "unmet"

    write(art, "import-linter.txt", CLEAN_LINT)
    assert status(tmp_path, "D1.import_linter", art) == "pass"

    write(art, "import-linter.txt", BROKEN_LINT)
    assert status(tmp_path, "D1.import_linter", art) == "fail"

    write(art, "import-linter.txt", f"Contracts: {IMPORT_CONTRACTS_MIN - 1} kept, 0 broken.\n")
    assert status(tmp_path, "D1.import_linter", art) == "fail"  # a vanished contract is not a pass


def test_complexity_criterion_counts_ruff_c901_findings(tmp_path):
    art = tmp_path / "artifacts"
    assert status(tmp_path, "D2.max_cc", art) == "unmet"

    write(art, "ruff-cc.json", "[]")
    assert status(tmp_path, "D2.max_cc", art) == "pass"

    write(art, "ruff-cc.json", '[{"code": "C901"}]')
    assert status(tmp_path, "D2.max_cc", art) == "fail"

    write(art, "ruff-cc.json", "not json")
    assert status(tmp_path, "D2.max_cc", art) == "unmet"


def test_dead_code_criterion_follows_vulture(tmp_path):
    art = tmp_path / "artifacts"
    assert status(tmp_path, "D2.dead_code", art) == "unmet"

    write(art, "vulture.txt", "exit=0\n")
    assert status(tmp_path, "D2.dead_code", art) == "pass"

    write(art, "vulture.txt", FINDING + "exit=3\n")
    assert status(tmp_path, "D2.dead_code", art) == "fail"

    write(art, "vulture.txt", FINDING)
    assert status(tmp_path, "D2.dead_code", art) == "unmet"


def baseline(root: Path, targets: dict[str, object]) -> None:
    (root / "tests").mkdir(exist_ok=True)
    groups = {name: {"target": target} for name, target in targets.items()}
    (root / "tests/mutation-baseline.json").write_text(json.dumps({"groups": groups}))


def test_mutation_criterion_compares_the_weekly_score_with_the_strictest_target(tmp_path):
    art = tmp_path / "artifacts"
    baseline(tmp_path, {"domain": 75, "graders": 85})
    assert status(tmp_path, "D3.mutation_score", art) == "unmet"  # no score yet

    write(art, "mutation.json", '{"score": 90.0}')
    assert status(tmp_path, "D3.mutation_score", art) == "pass"

    write(art, "mutation.json", '{"score": 80.0}')  # above 75 but under graders' 85
    assert status(tmp_path, "D3.mutation_score", art) == "fail"

    write(art, "mutation.json", '{"score": 85.0}')
    assert status(tmp_path, "D3.mutation_score", art) == "pass"


@pytest.mark.parametrize("content", [None, "not json", '{"groups": {"a": {"target": "x"}}}', "{}"])
def test_mutation_criterion_without_a_readable_target_is_unmet_not_pass(tmp_path, content):
    write(tmp_path / "artifacts", "mutation.json", '{"score": 99.0}')
    if content is not None:
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests/mutation-baseline.json").write_text(content)

    assert status(tmp_path, "D3.mutation_score") == "unmet"


def test_a_receipt_less_mutation_score_is_not_read_in_ci_mode(tmp_path):
    art = tmp_path / "artifacts"
    baseline(tmp_path, {"domain": 75})
    write(art, "mutation.json", '{"score": 99.0}')
    write(art, "receipts.json", "{}")  # CI mode: an input without a receipt is untrusted

    assert status(tmp_path, "D3.mutation_score", art) == "unmet"


def test_the_committed_baseline_yields_a_threshold_and_the_pending_list_shrank():
    result = collect(ROOT / "no-artifacts", ROOT)

    assert result["criteria"]["D3.mutation_score"]["rule"].startswith(">= 85")
    for key in ("D1.import_linter", "D2.max_cc", "D2.dead_code", "D3.mutation_score"):
        assert result["criteria"][key]["rule"] != "no collector yet"
    assert result["criteria"]["D3.diff_coverage"]["rule"] == "no collector yet"


def test_the_nightly_writes_every_artifact_the_collectors_read():
    workflow = (ROOT / ".github/workflows/nightly.yml").read_text()

    for artifact in ("import-linter.txt", "ruff-cc.json", "vulture.txt"):
        assert f"artifacts/{artifact}" in workflow
    assert workflow.index("artifacts/vulture.txt") < workflow.index("scorecard collect")
    assert "lint.extend-select=[]" in workflow  # only C901 counts, not the whole extended ruleset
    assert "--select C901" in workflow


@pytest.mark.parametrize(
    ("name", "criterion"),
    [
        ("import-linter.txt", "D1.import_linter"),
        ("vulture.txt", "D2.dead_code"),
        ("mypy.txt", "D2.mypy_errors"),
    ],
)
def test_non_utf8_text_inputs_are_unmet_and_never_crash_collect(tmp_path, name, criterion):
    art = tmp_path / "artifacts"
    art.mkdir()
    (art / name).write_bytes(b"\xff\xfe\x00garbage \xfa")

    assert status(tmp_path, criterion, art) == "unmet"


def test_a_valid_report_with_stray_bytes_is_still_parsed(tmp_path):
    path = tmp_path / "import-linter.txt"
    path.write_bytes(b"\xff noise\nContracts: 5 kept, 0 broken.\n")

    assert import_linter_contracts(path) == (5, 0)
