"""Application-local CI profile; no private operations dependency at execution time."""

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

if TYPE_CHECKING:
    from collections.abc import Iterable

WORKFLOW_PATH = Path(".github/workflows/ci.yml")
SCORECARD_PATH = Path(".github/workflows/scorecard.yml")
VULN_DAILY_PATH = Path(".github/workflows/vuln-daily.yml")
NIGHTLY_PATH = Path(".github/workflows/nightly.yml")
PROFILE_PATH = Path(".github/ci-profile.json")
NAMES = {
    "classify": "classify",
    "workflows": "Workflow validation",
    "secrets": "Secret scan",
    "security": "Security checks",
    "static": "Static checks",
    "database": "Database tests",
    "container": "Container verification",
    "mutation": "Mutation tests",
    "contract": "Contract checks",
    "ci-gate": "ci-gate",
    "checks": "Required checks",
}
# Jobs whose execution classify decides; secrets always runs. `security` is gated but
# belongs to the base profile, so classify always selects it.
GATED = ("workflows", "security", "static", "database", "container", "contract")
# Extra prerequisites that a gated job keeps besides classify.
EXTRA_NEEDS = {
    "workflows": [],
    "security": [],
    "static": [],
    "database": ["static"],
    "container": ["static"],
    "contract": [],
}
PINNED = re.compile(r"[a-zA-Z0-9._/-]+@([a-f0-9]{40})")
IMAGE_SIZE_PATH = "infra/docker/app/image.json"
# Container-job steps that must exist, with the text each must contain. Every release
# download names its checksum and verifies it before the binary is executed.
IMAGE_CHECKS = {
    "Lint Dockerfiles with the pinned hadolint binary": (
        "/hadolint/hadolint/releases/download/v",
        "sha256sum --check",
        "--config .hadolint.yaml",
        "infra/docker/app/Dockerfile",
        "infra/docker/postgres/Dockerfile",
    ),
    "Verify pinned container-structure-test": (
        "/container-structure-test/releases/download/v",
        "sha256sum --check",
    ),
    "Test the API image structure": (
        "container-structure-test test --image portfolio-assistant-api:ci",
        "--config infra/docker/app/container-structure-test.yaml",
    ),
    "Test the worker image structure": (
        "container-structure-test test --image portfolio-assistant-api-worker:ci",
        "--config infra/docker/app/container-structure-test.worker.yaml",
    ),
    "Verify pinned Dockle": (
        "/goodwithtech/dockle/releases/download/v",
        "sha256sum --check",
    ),
    "Lint the API image with Dockle": (
        "--exit-code 1 --exit-level warn",
        "portfolio-assistant-api:ci",
    ),
    "Lint the worker image with Dockle": (
        "--exit-code 1 --exit-level warn",
        "portfolio-assistant-api-worker:ci",
    ),
    "Inventory the worker image and reject critical or fixable high findings": (
        "portfolio-assistant-api-worker:ci",
        "python -m scripts.image_security",
        '--report artifacts/worker-vulnerabilities.json --image-id "$image_id"',
    ),
    "Verify release-candidate digests, SBOM and provenance": (
        "python -m scripts.release_candidate",
        '--digest "$API_DIGEST"',
        '--digest "$WORKER_DIGEST"',
        '--revision "$REVISION"',
    ),
    "Enforce the image size ratchet": (
        IMAGE_SIZE_PATH,
        ".api_max_bytes",
        ".worker_max_bytes",
        "docker image inspect --format '{{.Size}}'",
    ),
}
IMAGE_SCAN_BYPASSES = ("--ignore-unfixed", "--severity ", "|| true")
BUILD_ARGS = ("VERSION=", "REVISION=", "CREATED=")
PROFILE_KEYS = {"base", "required", "profiles"}
PROFILE_NAMES = {
    "docs",
    "harness",
    "workflow",
    "code",
    "deps-weekly",
    "release",
    "hotfix",
}


def as_list(value: str | Iterable[object] | None) -> list:
    """Normalize a missing, single or iterable value to a list."""
    if value is None:
        return []
    return [value] if isinstance(value, str) else list(value)


def gate_references(condition: object, key: str) -> bool:
    """Return whether a job condition gates on the classified job key."""
    expected = f"contains(fromJSON(needs.classify.outputs.jobs), '{key}')"
    return isinstance(condition, str) and condition.strip() in (
        expected,
        "${{ " + expected + " }}",
    )


RC_VERIFY = "Verify release-candidate digests, SBOM and provenance"
RC_STEP_IDS = {"api": "rc-api", "worker": "rc-worker"}


def release_candidate_errors(candidates: list[dict], steps: list[dict]) -> list[str]:
    """Check the release candidates (M6-6).

    OCI archives with a pinned SBOM generator and full provenance, built once per target,
    unconditionally, and verified against the tested image's layers.
    """
    errors = []
    targets = sorted(str(step["with"].get("target")) for step in candidates)
    if targets != ["api", "worker"]:
        return ["container: api and worker release candidates must each be built exactly once"]
    for build in candidates:
        options = build["with"]
        target = options["target"]
        if (
            "if" in build
            or build.get("id") != RC_STEP_IDS[target]
            or options.get("push") is not False
            or "load" in options
            or options.get("outputs")
            != f"type=oci,dest=artifacts/release-candidate/{target}.oci.tar"
            or not re.search(
                r"^generator=[^@\s]+@sha256:[0-9a-f]{64}$", str(options.get("sbom", ""))
            )
            or options.get("provenance") != "mode=max"
            or any(argument not in str(options.get("build-args", "")) for argument in BUILD_ARGS)
        ):
            errors.append(f"container: {target} release candidate options")
    # Public-repository CI publishes no image archive (ci.md privacy boundary, DR-13).
    if any(
        step.get("uses", "").startswith("actions/upload-artifact@")
        and ".oci.tar" in str(step.get("with", {}).get("path", ""))
        for step in steps
    ):
        errors.append("container: release-candidate archives must not be uploaded")
    verifiers = [step for step in steps if step.get("name") == RC_VERIFY]
    expected_env = {
        "API_DIGEST": "${{ steps.rc-api.outputs.digest }}",
        "WORKER_DIGEST": "${{ steps.rc-worker.outputs.digest }}",
        "REVISION": "${{ github.sha }}",
    }
    if len(verifiers) != 1 or "if" in verifiers[0] or verifiers[0].get("env") != expected_env:
        errors.append("container: release-candidate verification must run once, unconditionally")
    else:
        lines = [line.strip() for line in verifiers[0].get("run", "").splitlines()]
        live = [line for line in lines if line and not line.startswith("#")]
        script = "\n".join(live)
        errors.extend(
            f"container: {target} release candidate is not verified"
            for target in ("api", "worker")
            if f"--archive artifacts/release-candidate/{target}.oci.tar" not in script
        )
        if script.count("--tested-layers") != 2:
            errors.append("container: release candidates must be bound to the tested layers")
    return errors


def profile_map_errors(jobs: dict, profile_map: dict) -> list[str]:
    """Return the errors found in the CI profile map for the workflow jobs."""
    errors = []
    if not isinstance(profile_map, dict) or set(profile_map) != PROFILE_KEYS:
        return ["profile map keys"]
    if profile_map["required"] != "ci-gate":
        errors.append("profile map: required check must be ci-gate")
    profiles = profile_map["profiles"]
    if not isinstance(profiles, dict) or set(profiles) != PROFILE_NAMES:
        errors.append("profile map: profile inventory")
        profiles = profiles if isinstance(profiles, dict) else {}
    named = as_list(profile_map["base"])
    for spec in profiles.values():
        named += as_list(spec.get("adds"))
    errors.extend(
        f"profile map: unknown job {name}"
        for name in named
        if name != "all-profiles" and name not in jobs
    )
    errors.extend(
        f"profile map: {name} must run every profile"
        for name in ("deps-weekly", "release", "hotfix")
        if "all-profiles" not in as_list(profiles.get(name, {}).get("adds"))
    )
    errors.extend(
        f"profile map: {name} must always run"
        for name in ("secrets", "security")
        if name not in as_list(profile_map["base"])
    )
    return errors


def profile_errors(workflow: dict, profile_map: dict) -> list[str]:
    """Return the errors found in the CI workflow against its profile map."""
    errors = []
    events = workflow.get("on", workflow.get(True, {}))
    if workflow.get("name") != "CI":
        errors.append("workflow name")
    for event in ("pull_request", "push"):
        expected = {"branches": ["develop", "main"]}
        if event == "pull_request":
            expected["types"] = [
                "opened",
                "synchronize",
                "reopened",
                "edited",
                "ready_for_review",
                "labeled",
                "unlabeled",
            ]
        if events.get(event) != expected:
            errors.append("required events cannot be filtered")
    if workflow.get("permissions") != {"contents": "read"}:
        errors.append("default token permissions")
    if workflow.get("concurrency", {}).get("cancel-in-progress") != (
        "${{ github.event_name == 'pull_request' }}"
    ):
        errors.append("cancel superseded pull request runs only")
    jobs = workflow.get("jobs", {})
    if set(jobs) != set(NAMES):
        errors.append("exact job inventory")
    for key, name in NAMES.items():
        job = jobs.get(key, {})
        reusable = "uses" in job
        if job.get("name") != name:
            errors.append(f"{key}: name")
        if job.get("continue-on-error"):
            errors.append(f"{key}: required work cannot be skipped")
        if not reusable and job.get("runs-on") != "ubuntu-24.04":
            errors.append(f"{key}: isolated hosted runner")
        if not reusable and not isinstance(job.get("timeout-minutes"), int):
            errors.append(f"{key}: timeout")
        if reusable and not PINNED.fullmatch(job["uses"]):
            errors.append(f"{key}: unpinned reusable workflow")
        permissions = job.get("permissions", workflow.get("permissions", {}))
        if any(value != "read" for value in permissions.values()):
            errors.append(f"{key}: elevated permissions")
        if key == "container" and job.get("defaults", {}).get("run", {}).get("shell") not in (
            None,
            "bash",
        ):
            errors.append("container: scan pipelines cannot override bash pipefail")
        for step in job.get("steps", []):
            if key == "container" and step.get("shell") not in (None, "bash"):
                errors.append("container: scan steps cannot override bash pipefail")
            if step.get("continue-on-error"):
                errors.append(f"{key}: step failure hidden")
            if "uses" in step and not PINNED.fullmatch(step["uses"]):
                errors.append(f"{key}: unpinned action")
    if "pull_request_target" in events:
        errors.append("pull_request_target is forbidden")
    for key in GATED:
        job = jobs.get(key, {})
        needs = as_list(job.get("needs"))
        if sorted(needs) != sorted(["classify", *EXTRA_NEEDS[key]]):
            errors.append(f"{key}: dependency graph")
        if not gate_references(job.get("if"), key):
            errors.append(f"{key}: must be gated on its own id in classify jobs")
    if jobs.get("secrets", {}).get("if") or as_list(jobs.get("secrets", {}).get("needs")):
        errors.append("secrets: must run unconditionally")
    if jobs.get("classify", {}).get("needs") or jobs.get("classify", {}).get("if"):
        errors.append("classify: must be the unconditional root job")
    mutation = jobs.get("mutation", {})
    if (
        mutation.get("if") != "github.event_name == 'pull_request'"
        or mutation.get("needs")
        or mutation.get("timeout-minutes") != 30
    ):
        errors.append("mutation: independent PR-only advisory job with 30-minute budget")
    gate = jobs.get("ci-gate", {})
    if gate.get("if") not in ("always()", "${{ always() }}") or gate.get("permissions") != {}:
        errors.append("ci-gate: must always run without permissions")
    if sorted(as_list(gate.get("needs"))) != sorted(
        key for key in jobs if key not in ("checks", "ci-gate", "mutation")
    ):
        errors.append("ci-gate: must need every required job except checks")
    if "ci-gate" in as_list(gate.get("needs")):
        errors.append("ci-gate: cannot need itself")
    gate_steps = gate.get("steps", [])
    gate_uses = gate_steps[0].get("uses", "") if len(gate_steps) == 1 else ""
    if not gate_uses.startswith(
        "gonzalomartinperez/engineering-standards/actions/ci-gate@"
    ) or gate_steps[0].get("with") != {
        "needs": "${{ toJSON(needs) }}",
        "expected": "${{ needs.classify.outputs.jobs }}",
    }:
        errors.append("ci-gate: single shared action step with needs and expected")
    classify_pin = PINNED.fullmatch(jobs.get("classify", {}).get("uses", ""))
    gate_pin = PINNED.fullmatch(gate_uses)
    if not classify_pin or not gate_pin or classify_pin[1] != gate_pin[1]:
        errors.append("classify and ci-gate must pin the same shared SHA")
    checks = jobs.get("checks", {})
    check_steps = checks.get("steps", [])
    if (
        checks.get("if") not in ("always()", "${{ always() }}")
        or checks.get("permissions") != {}
        or as_list(checks.get("needs")) != ["ci-gate"]
    ):
        errors.append("checks: transitional alias must always run and need only ci-gate")
    if (
        len(check_steps) != 1
        or check_steps[0].get("env") != {"CI_GATE_RESULT": "${{ needs.ci-gate.result }}"}
        or "${{" in check_steps[0].get("run", "")
        or "CI_GATE_RESULT" not in check_steps[0].get("run", "")
    ):
        errors.append("checks: must inspect only the ci-gate result through env")
    required = {
        "workflows": "scripts/check_workflows.sh",
        "secrets": "scripts.scan_secrets",
        "static": "pytest -q -m 'not integration'",
        "database": "pytest -q -m integration",
        "container": "scripts.container_smoke",
        "contract": "scripts.contract_diff",
    }
    for key, command in required.items():
        if not any(command in step.get("run", "") for step in jobs.get(key, {}).get("steps", [])):
            errors.append(f"{key}: meaningful application verification absent")
    database_scans = [
        step.get("run", "")
        for step in jobs.get("container", {}).get("steps", [])
        if step.get("name") == "Inventory PostgreSQL and reject critical or fixable high findings"
    ]
    if (
        len(database_scans) != 1
        or any(
            command not in database_scans[0]
            for command in (
                "--list-all-pkgs",
                "--output artifacts/postgres-vulnerabilities.json portfolio-assistant-postgres:18.6",
                "python -m scripts.image_security",
                '--report artifacts/postgres-vulnerabilities.json --image-id "$image_id"',
                "| tee artifacts/postgres-security-summary.json",
            )
        )
        or any(
            bypass in database_scans[0]
            for bypass in (
                "--ignore-unfixed",
                "--severity ",
                "|| true",
                "fixable_critical",
            )
        )
    ):
        errors.append("container: complete PostgreSQL inventory and all-critical gate required")
    errors += image_check_errors(jobs.get("container", {}).get("steps", []))
    if workflow.get("defaults", {}).get("run", {}).get("shell") != "bash":
        errors.append("runtime gates require the explicit bash pipefail shell")
    errors += profile_map_errors(jobs, profile_map)
    return errors


DOCKLE_EXCEPTIONS = {
    "Lint the API image with Dockle": {"CIS-DI-0005", "DKL-DI-0005"},
    "Lint the worker image with Dockle": {"CIS-DI-0005", "CIS-DI-0006", "DKL-DI-0005"},
}
DOCKLE_ACCEPT_FLAGS = (
    "--accept-key",
    "-ak",
    "--accept-file",
    "-af",
    "--accept-file-extension",
    "-ae",
    "--ignore",
)


def image_check_errors(steps: list) -> list[str]:
    """The container job must lint, build, test, scan and size-check both images."""
    errors = []
    by_name = {step.get("name"): step for step in steps}
    for name, allowed in DOCKLE_EXCEPTIONS.items():
        text = by_name.get(name, {}).get("run", "")
        ignored = set(re.findall(r"(?<!\S)-i\s+(\S+)", text))
        if ignored - allowed or any(
            re.search(rf"(?<!\S){re.escape(flag)}(?!\S)", text) for flag in DOCKLE_ACCEPT_FLAGS
        ):
            errors.append(f"container: {name!r} widens the documented Dockle exceptions")
    for name, fragments in IMAGE_CHECKS.items():
        text = by_name.get(name, {}).get("run", "")
        if not text or any(fragment not in text for fragment in fragments):
            errors.append(f"container: image check {name!r} absent or weakened")
        if any(bypass in text for bypass in IMAGE_SCAN_BYPASSES):
            errors.append(f"container: image check {name!r} filters findings")
    app_builds = [
        step
        for step in steps
        if step.get("uses", "").startswith("docker/build-push-action@")
        and step.get("with", {}).get("file") == "infra/docker/app/Dockerfile"
    ]
    builds = {
        step["with"].get("target"): step for step in app_builds if "outputs" not in step["with"]
    }
    candidates = [step for step in app_builds if "outputs" in step["with"]]
    errors += release_candidate_errors(candidates, steps)
    expected_tags = {
        "api": "portfolio-assistant-api:ci",
        "worker": "portfolio-assistant-api-worker:ci",
    }
    if set(builds) != set(expected_tags):
        errors.append("container: api and worker targets must both be built")
    for target, build in builds.items():
        options = build["with"]
        if (
            options.get("tags") != expected_tags.get(target)
            or options.get("load") is not True
            or options.get("push") is not False
            or any(argument not in str(options.get("build-args", "")) for argument in BUILD_ARGS)
        ):
            errors.append(f"container: {target} build options")
        if target == "worker" and "cache-to" in options:
            errors.append("container: worker build cannot export cache")
    for step in steps:
        text = step.get("run", "")
        if "curl" in text and "sha256sum --check" not in text:
            errors.append(f"container: download in {step.get('name')!r} lacks checksum check")
    return errors


def standalone_errors(name: str, workflow: dict) -> list[str]:
    """Scheduled security workflows: pinned, token-less by default, never privileged triggers."""
    errors = []
    events = workflow.get("on", workflow.get(True, {}))
    if workflow.get("name") != name:
        errors.append(f"{name}: workflow name")
    if workflow.get("permissions") != {}:
        errors.append(f"{name}: top-level permissions must be empty")
    if "pull_request_target" in events or "pull_request" in events:
        errors.append(f"{name}: no pull request triggers")
    if "schedule" not in events or "workflow_dispatch" not in events:
        errors.append(f"{name}: schedule and manual dispatch required")
    for key, job in workflow.get("jobs", {}).items():
        if "uses" in job and not PINNED.fullmatch(job["uses"]):
            errors.append(f"{name}.{key}: unpinned reusable workflow")
        if "uses" not in job and job.get("runs-on") != "ubuntu-24.04":
            errors.append(f"{name}.{key}: isolated hosted runner")
        if not isinstance(job.get("permissions"), dict):
            errors.append(f"{name}.{key}: explicit job permissions")
        for step in job.get("steps", []):
            if "uses" in step and not PINNED.fullmatch(step["uses"]):
                errors.append(f"{name}.{key}: unpinned action")
            if step.get("continue-on-error"):
                errors.append(f"{name}.{key}: step failure hidden")
    return errors


def main() -> None:
    """Validate the CI workflow profiles and exit non-zero on any error."""
    errors = profile_errors(
        yaml.safe_load(WORKFLOW_PATH.read_text()),
        json.loads(PROFILE_PATH.read_text()),
    )
    errors += standalone_errors("scorecard", yaml.safe_load(SCORECARD_PATH.read_text()))
    errors += standalone_errors("vuln-daily", yaml.safe_load(VULN_DAILY_PATH.read_text()))
    errors += standalone_errors("nightly", yaml.safe_load(NIGHTLY_PATH.read_text()))
    if errors:
        raise SystemExit("\n".join(errors))
    print("API CI profile: dynamic jobs, ci-gate, trust and dependencies verified.")


if __name__ == "__main__":
    main()
