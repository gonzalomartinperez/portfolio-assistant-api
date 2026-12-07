"""Collectors: read whatever artifacts exist; an absent input is `missing`, never a pass."""

import json
import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

# Criteria with no collector yet stay unmet (scorecard.md section 5); never inferred.
PENDING = {
    "D1": ["guard_violations", "negative_fixtures_pass", "import_linter"],
    "D2": ["max_cc", "dead_code"],
    "D3": ["diff_coverage", "mutation_score"],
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


def metric(value: float | None, source: str) -> dict:
    """Build a metric record, marking it missing when there is no value."""
    if value is None:
        return {"value": None, "status": "missing", "source": source}
    return {"value": value, "status": "ok", "source": source}


def usable(receipts: dict | None, file: str, sha: str | None) -> bool:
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


def with_receipt(record: dict, receipts: dict, file: str) -> dict:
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


def ruff_findings(path: Path) -> float | None:
    """Count the findings in a Ruff JSON report, or None when unavailable."""
    data = read_json(path)
    return len(data) if isinstance(data, list) else None


def mypy_errors(path: Path) -> float | None:
    """Extract the mypy error count from its text output, or None when unavailable."""
    try:
        text = path.read_text()
    except OSError:
        return None
    if match := re.search(r"^Found (\d+) errors? in", text, re.MULTILINE):
        return int(match[1])
    return 0 if re.search(r"^Success: no issues found", text, re.MULTILINE) else None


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


def collect(artifacts: Path, root: Path = Path(), sha: str | None = None) -> dict:
    """Aggregate the build artifacts and repository evidence into scorecard metrics."""
    m: dict[str, dict] = {}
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

    m["static.ruff_findings"] = metric(
        ruff_findings(artifacts / "ruff.json"), "artifacts/ruff.json"
    )
    m["static.mypy_errors"] = metric(mypy_errors(artifacts / "mypy.txt"), "artifacts/mypy.txt")
    m["static.mypy_strict_app_errors"] = metric(
        mypy_errors(artifacts / "mypy-strict-app.txt"), "artifacts/mypy-strict-app.txt"
    )
    backlog = read_json(artifacts / "ruff-backlog.json")
    backlog = backlog if isinstance(backlog, dict) else {}
    m["static.ruff_backlog_total"] = metric(backlog.get("total"), "artifacts/ruff-backlog.json")
    for name, count in (backlog.get("by_family") or {}).items():
        m[f"static.ruff_backlog.{name}"] = metric(count, "artifacts/ruff-backlog.json")
    lanes = {}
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
    both = lanes["unit"] and lanes["integration"]
    share = None
    if both:
        all_tests = lanes["unit"]["total"] + lanes["integration"]["total"]
        share = lanes["integration"]["total"] / all_tests if all_tests else None
    m["tests.integration_share"] = metric(share, "unit.xml and integration.xml")
    cov = coverage_rates(ci_input("coverage.xml"))
    m["coverage.line_rate"] = with_receipt(
        metric(cov["line"] if cov else None, "coverage.xml (CI artifact coverage-combined)"),
        receipts,
        "coverage.xml",
    )
    m["coverage.branch_rate"] = with_receipt(
        metric(cov["branch"] if cov else None, "coverage.xml (CI artifact coverage-combined)"),
        receipts,
        "coverage.xml",
    )
    mutation = read_json(ci_input("mutation.json"))
    score = mutation.get("score") if isinstance(mutation, dict) else None
    m["mutation.score"] = with_receipt(
        metric(score, "artifacts/mutation.json (weekly mutation run)"), receipts, "mutation.json"
    )
    flaky = read_json(artifacts / "flaky.json")
    flaky_count = flaky.get("flaky") if isinstance(flaky, dict) else None
    m["tests.flaky_30d"] = metric(flaky_count, "artifacts/flaky.json")
    pr_ci = flaky.get("pr_ci") if isinstance(flaky, dict) else None
    pr_ci = pr_ci if isinstance(pr_ci, dict) else {}
    m["ci.pr_p50_minutes"] = metric(pr_ci.get("p50_minutes"), "artifacts/flaky.json")
    m["ci.pr_p95_minutes"] = metric(pr_ci.get("p95_minutes"), "artifacts/flaky.json")
    sizes = read_json(ci_input("image-sizes.json"))
    sizes = sizes if isinstance(sizes, dict) else {}
    for name in ("api", "worker"):
        m[f"image.{name}_bytes"] = with_receipt(
            metric(sizes.get(f"{name}_bytes"), "artifacts/image-sizes.json"),
            receipts,
            "image-sizes.json",
        )
    golden = read_json(artifacts / "golden.json")
    rate = None
    if isinstance(golden, dict) and golden.get("total"):
        rate = golden.get("passed", 0) / golden["total"]
    m["eval.golden_pass_rate"] = metric(rate, "artifacts/golden.json")
    source, scores = judged_scores(root)
    for axis in AXES:
        m[f"judged.{axis}"] = metric(
            scores.get(axis),
            f"docs/evidence/scores/{source}" if source else "not yet scored",
        )

    def val(key: str) -> float | None:
        return m[key]["value"]

    def criterion(
        axis: str, name: str, value: float | None, ok: Callable[[Any], bool], rule: str
    ) -> tuple[str, dict]:
        status = "unmet" if value is None else ("pass" if ok(value) else "fail")
        return f"{axis}.{name}", {
            "axis": axis,
            "status": status,
            "value": value,
            "rule": rule,
        }

    unit_failures = val("tests.unit.failures")
    image = image_within_cap(root, m)
    criteria = dict(
        [
            criterion("D2", "mypy_errors", val("static.mypy_errors"), lambda v: v == 0, "== 0"),
            criterion(
                "D2",
                "ruff_findings",
                val("static.ruff_findings"),
                lambda v: v == 0,
                "== 0",
            ),
            criterion("D3", "tests_failing", unit_failures, lambda v: v == 0, "== 0"),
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
            criterion(
                "D6",
                "image_within_ratchet",
                image,
                lambda v: v,
                "bytes <= infra/docker/app/image.json",
            ),
            criterion(
                "P3",
                "golden_pass",
                val("eval.golden_pass_rate"),
                lambda v: v == 1,
                "== 1.0",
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
    return {
        "schema": 1,
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "sha": sha,
        "receipts": receipts or None,
        "metrics": m,
        "criteria": criteria,
        "judged": {
            "source": source,
            "scores": scores or None,
            "status": "present" if source else "not yet scored",
        },
    }


def image_within_cap(root: Path, m: dict) -> bool | None:
    """True when every measured image is within the committed size ratchet."""
    loaded = read_json(root / "infra/docker/app/image.json")
    config = loaded if isinstance(loaded, dict) else {}
    checks = []
    for name in ("api", "worker"):
        size, cap = m[f"image.{name}_bytes"]["value"], config.get(f"{name}_max_bytes")
        if size is None or cap is None:
            return None
        checks.append(size <= cap)
    return all(checks)
