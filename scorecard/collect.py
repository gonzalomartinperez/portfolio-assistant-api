"""Collectors: read whatever artifacts exist; an absent input is `missing`, never a pass."""

import json
import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from scorecard.schema import Criterion, Judged, Metric, Scorecard

if TYPE_CHECKING:
    from collections.abc import Callable

# Criteria with no collector yet stay unmet (scorecard.md section 5); never inferred.
PENDING = {
    "D1": ["guard_violations", "negative_fixtures_pass"],
    "D3": ["diff_coverage"],
    "D4": ["single_dependabot_pr", "build_once_digest"],
    "D5": ["pinned_actions", "zizmor_high", "codeql_open_high", "sbom_attested"],
    "D6": ["ttfe_p95_stubbed", "error_rate", "rss_growth", "answer_cost_p95"],
    "D7": ["log_redaction_test", "request_id_propagation_test", "health_contract"],
    "D8": ["readme_headings", "links_ok", "adr_index", "changelog_current"],
    "P1": ["problem_schema_valid"],
    "P2": ["ttft_budget"],
    "P4": ["oasdiff_clean", "schemathesis"],
    "P5": ["consumer_compile"],
    "P6": ["standards_drift"],
}
IMPORT_CONTRACTS_MIN = (
    5  # kept contracts in pyproject.toml [tool.importlinter]; fewer means one vanished
)
PR_P50_MINUTES = 12  # measured 8.5 min on 2026-11-22; tighten, never loosen
PR_P95_MINUTES = 20
BRANCH_FLOOR = 0.85  # rubrics D3 / scorecard.md: 85% branch coverage floor
AXES = (
    "D1",
    "D2",
    "D3",
    "D4",
    "D5",
    "D6",
    "D7",
    "D8",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "P6",
    "Recruiter",
)


def metric(value: float | None, source: str) -> Metric:
    """Build a metric record, marking it missing when there is no value."""
    if value is None:
        return {"value": None, "status": "missing", "source": source}
    return {"value": value, "status": "ok", "source": source}


def number(value: object) -> float | None:
    """Return a JSON number as a float-compatible value, or None for anything else."""
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def usable(receipts: dict[str, object] | None, file: str, sha: str | None) -> bool:
    """Whether a CI-fed input may be read: with receipts present it needs its own receipt.

    `receipts` is None for a local collect (no `receipts.json`), where every input is read as
    before. A CI receipt must also name the commit being collected when one is given; the weekly
    mutation receipt keeps its own commit by design.
    """
    if receipts is None:
        return True
    found = receipts.get(file)
    if not isinstance(found, dict):
        return False
    return file == "mutation.json" or sha is None or found.get("sha") == sha


def with_receipt(record: Metric, receipts: dict[str, object], file: str) -> Metric:
    """Attach the producing commit and run to a metric that came from a CI artifact."""
    found = receipts.get(file)
    if record["status"] == "ok" and isinstance(found, dict):
        record = {**record, "sha": found.get("sha"), "run": found.get("run")}
    return record


def read_json(path: Path) -> object:
    """Return the parsed JSON file, or None when it is unreadable or invalid."""
    try:
        return json.loads(path.read_text())
    except OSError, ValueError:
        return None


def read_text(path: Path) -> str | None:
    """Return the file text (undecodable bytes replaced), or None when it is unreadable."""
    try:
        return path.read_text(errors="replace")
    except OSError:
        return None


def ruff_findings(path: Path) -> float | None:
    """Count the findings in a Ruff JSON report, or None when unavailable."""
    data = read_json(path)
    return len(data) if isinstance(data, list) else None


def mypy_errors(path: Path) -> float | None:
    """Extract the mypy error count from its text output, or None when unavailable."""
    text = read_text(path)
    if text is None:
        return None
    if match := re.search(r"^Found (\d+) errors? in", text, re.MULTILINE):
        return int(match[1])
    return 0 if re.search(r"^Success: no issues found", text, re.MULTILINE) else None


def import_linter_contracts(path: Path) -> tuple[float, float] | None:
    """Return (kept, broken) from `lint-imports` output, or None when it did not finish."""
    text = read_text(path)
    if text is None:
        return None
    if match := re.search(r"^Contracts: (\d+) kept, (\d+) broken\.", text, re.MULTILINE):
        return int(match[1]), int(match[2])
    return None


def vulture_findings(path: Path) -> float | None:
    """Count vulture findings; the file must end with `exit=N` where 0 is clean and 3 is findings."""
    text = read_text(path)
    if text is None:
        return None
    status = re.search(r"^exit=(\d+)\s*$", text, re.MULTILINE)
    if status is None or int(status[1]) not in (0, 3):
        return None
    count = len(re.findall(r"^\S+:\d+: .+\(\d+% confidence\)\s*$", text, re.MULTILINE))
    # Exit 3 means findings and exit 0 means none: a count that disagrees is an unparsed report.
    return count if (count > 0) == (int(status[1]) == 3) else None


def junit_totals(path: Path) -> dict[str, int] | None:
    """Sum test totals from a JUnit XML report, or None when unusable."""
    try:
        root = ET.parse(path).getroot()  # noqa: S314, RUF100 - JUnit XML produced by this repository CI step
    except OSError, ET.ParseError:
        return None
    if root.tag not in ("testsuites", "testsuite"):
        return None
    suites = [root] if root.tag == "testsuite" else list(root)
    totals = {"total": 0, "failures": 0, "skipped": 0}
    try:
        for suite in suites:
            totals["total"] += int(suite.get("tests", 0))
            totals["failures"] += int(suite.get("failures", 0)) + int(suite.get("errors", 0))
            totals["skipped"] += int(suite.get("skipped", 0))
    except ValueError, TypeError:
        return None
    return totals


def coverage_rates(path: Path) -> dict[str, float] | None:
    """Read line and branch coverage rates from a Cobertura XML report."""
    try:
        root = ET.parse(path).getroot()  # noqa: S314, RUF100 - coverage XML produced by this repository CI step
        return {
            "line": float(root.attrib["line-rate"]),
            "branch": float(root.attrib["branch-rate"]),
        }
    except OSError, ET.ParseError, KeyError, ValueError:
        return None


def judged_scores(root: Path) -> tuple[str | None, dict[str, int]]:
    """Read the latest judged score file and return its name and scores."""
    files = sorted((root / "docs/evidence/scores").glob("*.md"))
    if not files:
        return None, {}
    latest = files[-1]
    scores = {}
    for line in latest.read_text().splitlines():
        if match := re.match(r"\|\s*(D[1-8]|P[1-6]|Recruiter)\b[^|]*\|\s*\**(\d+)", line):
            scores[match[1]] = int(match[2])
    return latest.name, scores


Metrics = dict[str, Metric]


def static_metrics(artifacts: Path) -> Metrics:
    """Lint, type-check and ruff backlog measurements."""
    m: Metrics = {
        "static.ruff_findings": metric(
            ruff_findings(artifacts / "ruff.json"), "artifacts/ruff.json"
        ),
        "static.mypy_errors": metric(mypy_errors(artifacts / "mypy.txt"), "artifacts/mypy.txt"),
        "static.mypy_strict_app_errors": metric(
            mypy_errors(artifacts / "mypy-strict-app.txt"), "artifacts/mypy-strict-app.txt"
        ),
    }
    contracts = import_linter_contracts(artifacts / "import-linter.txt")
    m["static.import_linter_kept"] = metric(
        contracts[0] if contracts else None, "artifacts/import-linter.txt"
    )
    m["static.import_linter_broken"] = metric(
        contracts[1] if contracts else None, "artifacts/import-linter.txt"
    )
    m["static.complexity_findings"] = metric(
        ruff_findings(artifacts / "ruff-cc.json"), "artifacts/ruff-cc.json"
    )
    m["static.vulture_findings"] = metric(
        vulture_findings(artifacts / "vulture.txt"), "artifacts/vulture.txt"
    )
    loaded = read_json(artifacts / "ruff-backlog.json")
    backlog = loaded if isinstance(loaded, dict) else {}
    m["static.ruff_backlog_total"] = metric(
        number(backlog.get("total")), "artifacts/ruff-backlog.json"
    )
    families = backlog.get("by_family")
    for name, count in (families if isinstance(families, dict) else {}).items():
        m[f"static.ruff_backlog.{name}"] = metric(number(count), "artifacts/ruff-backlog.json")
    return m


def lane_metrics(
    artifacts: Path, ci_input: Callable[[str], Path], receipts: dict[str, object]
) -> Metrics:
    """Unit and integration junit totals and the integration share."""
    m: Metrics = {}
    lanes: dict[str, dict[str, int] | None] = {}
    for lane in ("unit", "integration"):
        totals = junit_totals(
            ci_input(f"{lane}.xml") if lane == "integration" else artifacts / f"{lane}.xml"
        )
        lanes[lane] = totals
        for field in ("total", "failures", "skipped"):
            m[f"tests.{lane}.{field}"] = with_receipt(
                metric(totals[field] if totals else None, f"artifacts/{lane}.xml"),
                receipts,
                f"{lane}.xml",
            )
    # The unit lane is this run's own junit; the integration lane is the trusted CI input (or the
    # local one), so the share is measured whenever both exist and the gate can actually run.
    unit, integration = lanes["unit"], lanes["integration"]
    share = None
    if unit and integration:
        all_tests = unit["total"] + integration["total"]
        share = integration["total"] / all_tests if all_tests else None
    m["tests.integration_share"] = metric(share, "unit.xml and integration.xml")
    return m


def ci_metrics(
    artifacts: Path, ci_input: Callable[[str], Path], receipts: dict[str, object]
) -> Metrics:
    """Coverage, mutation, flake, duration and image measurements from CI artifacts."""
    m: Metrics = {}
    cov = coverage_rates(ci_input("coverage.xml"))
    source = "coverage.xml (CI artifact coverage-combined)"
    for key, field in (("line_rate", "line"), ("branch_rate", "branch")):
        m[f"coverage.{key}"] = with_receipt(
            metric(cov[field] if cov else None, source), receipts, "coverage.xml"
        )
    mutation = read_json(ci_input("mutation.json"))
    score = number(mutation.get("score")) if isinstance(mutation, dict) else None
    m["mutation.score"] = with_receipt(
        metric(score, "artifacts/mutation.json (weekly mutation run)"), receipts, "mutation.json"
    )
    flaky = read_json(artifacts / "flaky.json")
    report = flaky if isinstance(flaky, dict) else {}
    m["tests.flaky_30d"] = metric(number(report.get("flaky")), "artifacts/flaky.json")
    pr_ci = report.get("pr_ci")
    durations = pr_ci if isinstance(pr_ci, dict) else {}
    m["ci.pr_p50_minutes"] = metric(number(durations.get("p50_minutes")), "artifacts/flaky.json")
    m["ci.pr_p95_minutes"] = metric(number(durations.get("p95_minutes")), "artifacts/flaky.json")
    loaded = read_json(ci_input("image-sizes.json"))
    sizes = loaded if isinstance(loaded, dict) else {}
    for name in ("api", "worker"):
        m[f"image.{name}_bytes"] = with_receipt(
            metric(number(sizes.get(f"{name}_bytes")), "artifacts/image-sizes.json"),
            receipts,
            "image-sizes.json",
        )
    return m


def eval_metrics(artifacts: Path) -> Metrics:
    """Golden replay pass rate."""
    golden = read_json(artifacts / "golden.json")
    rate = None
    if isinstance(golden, dict) and golden.get("total"):
        passed, total = number(golden.get("passed", 0)), number(golden["total"])
        if passed is not None and total:
            rate = passed / total
    return {"eval.golden_pass_rate": metric(rate, "artifacts/golden.json")}


def judged_metrics(source: str | None, scores: dict[str, int]) -> Metrics:
    """One metric per judged axis from the latest score file."""
    return {
        f"judged.{axis}": metric(
            scores.get(axis),
            f"docs/evidence/scores/{source}" if source else "not yet scored",
        )
        for axis in AXES
    }


def criterion(
    axis: str, name: str, value: float | None, ok: Callable[[float], bool], rule: str
) -> tuple[str, Criterion]:
    """Judge one criterion: `unmet` without a value, else `pass` or `fail`."""
    status = "unmet" if value is None else ("pass" if ok(value) else "fail")
    return f"{axis}.{name}", {"axis": axis, "status": status, "value": value, "rule": rule}


def build_criteria(m: Metrics, root: Path) -> dict[str, Criterion]:
    """Evaluate the criteria that have a collector, then list the pending ones as unmet."""

    def val(key: str) -> float | None:
        return m[key]["value"]

    threshold = mutation_target(root)
    image = image_within_cap(root, m)
    image_criterion: Criterion = {
        "axis": "D6",
        "status": "unmet" if image is None else ("pass" if image else "fail"),
        "value": image,
        "rule": "bytes <= infra/docker/app/image.json",
    }
    criteria = dict(
        [
            criterion("D2", "mypy_errors", val("static.mypy_errors"), lambda v: v == 0, "== 0"),
            criterion("D2", "ruff_findings", val("static.ruff_findings"), lambda v: v == 0, "== 0"),
            criterion(
                "D1",
                "import_linter",
                import_linter_ok(m),
                lambda v: v == 1,
                f"0 broken and >= {IMPORT_CONTRACTS_MIN} kept contracts",
            ),
            criterion(
                "D2",
                "max_cc",
                val("static.complexity_findings"),
                lambda v: v == 0,
                "== 0 (C901, 10)",
            ),
            criterion("D2", "dead_code", val("static.vulture_findings"), lambda v: v == 0, "== 0"),
            criterion(
                "D3",
                "mutation_score",
                val("mutation.score") if threshold is not None else None,
                lambda v: v >= (threshold or 0),
                f">= {threshold} (aggregate score vs the strictest group target; per-group floors: tests/mutation-baseline.json)",
            ),
            criterion("D3", "tests_failing", val("tests.unit.failures"), lambda v: v == 0, "== 0"),
            criterion(
                "D3",
                "branch_coverage",
                val("coverage.branch_rate"),
                lambda v: v >= BRANCH_FLOOR,
                f">= {BRANCH_FLOOR}",
            ),
            criterion(
                "D4",
                "pr_p50",
                val("ci.pr_p50_minutes"),
                lambda v: v <= PR_P50_MINUTES,
                f"<= {PR_P50_MINUTES} min",
            ),
            criterion(
                "D4",
                "pr_p95",
                val("ci.pr_p95_minutes"),
                lambda v: v <= PR_P95_MINUTES,
                f"<= {PR_P95_MINUTES} min",
            ),
            criterion("D3", "flaky_30d", val("tests.flaky_30d"), lambda v: v == 0, "== 0"),
            ("D6.image_within_ratchet", image_criterion),
            criterion(
                "P3", "golden_pass", val("eval.golden_pass_rate"), lambda v: v == 1, "== 1.0"
            ),
        ]
    )
    for axis, names in PENDING.items():
        for name in names:
            criteria[f"{axis}.{name}"] = {
                "axis": axis,
                "status": "unmet",
                "value": None,
                "rule": "no collector yet",
            }
    return criteria


def collect(artifacts: Path, root: Path = Path(), sha: str | None = None) -> Scorecard:
    """Aggregate the build artifacts and repository evidence into scorecard metrics."""
    loaded_receipts = read_json(artifacts / "receipts.json")
    # A receipts file that exists but cannot be parsed trusts nothing, never the local mode.
    receipts_present = (artifacts / "receipts.json").exists()
    fed = (
        loaded_receipts if isinstance(loaded_receipts, dict) else ({} if receipts_present else None)
    )
    receipts = fed or {}

    def ci_input(name: str) -> Path:
        """Path of a CI-fed input, or a path that does not exist when it is not trusted."""
        return artifacts / name if usable(fed, name, sha) else artifacts / "untrusted" / name

    source, scores = judged_scores(root)
    m: Metrics = {
        **static_metrics(artifacts),
        **lane_metrics(artifacts, ci_input, receipts),
        **ci_metrics(artifacts, ci_input, receipts),
        **eval_metrics(artifacts),
        **judged_metrics(source, scores),
    }
    judged: Judged = {
        "source": source,
        "scores": scores or None,
        "status": "present" if source else "not yet scored",
    }
    return {
        "schema": 1,
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "sha": sha,
        "receipts": receipts or None,
        "metrics": m,
        "criteria": build_criteria(m, root),
        "judged": judged,
    }


def import_linter_ok(m: Metrics) -> float | None:
    """1.0 when no import contract is broken and enough are kept, 0.0 when not, None if unmeasured."""
    kept, broken = (
        m["static.import_linter_kept"]["value"],
        m["static.import_linter_broken"]["value"],
    )
    if kept is None or broken is None:
        return None
    return 1.0 if broken == 0 and kept >= IMPORT_CONTRACTS_MIN else 0.0


def mutation_target(root: Path) -> float | None:
    """The strictest per-group mutation target committed in the baseline, or None when unreadable."""
    loaded = read_json(root / "tests/mutation-baseline.json")
    groups = loaded.get("groups") if isinstance(loaded, dict) else None
    targets = [
        number(group.get("target"))
        for group in (groups.values() if isinstance(groups, dict) else [])
        if isinstance(group, dict)
    ]
    known = [target for target in targets if target is not None]
    return max(known) if known and len(known) == len(targets) else None


def image_within_cap(root: Path, m: Metrics) -> bool | None:
    """True when every measured image is within the committed size ratchet."""
    loaded = read_json(root / "infra/docker/app/image.json")
    config = loaded if isinstance(loaded, dict) else {}
    checks = []
    for name in ("api", "worker"):
        size, cap = m[f"image.{name}_bytes"]["value"], number(config.get(f"{name}_max_bytes"))
        if size is None or cap is None:
            return None
        checks.append(size <= cap)
    return all(checks)
