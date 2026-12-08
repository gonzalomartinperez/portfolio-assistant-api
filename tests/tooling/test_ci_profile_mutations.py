"""Pinned validator output for single, targeted mutations of the real CI workflow.

The golden file was produced by the validators before they were split into helpers (and an
old-versus-new sweep of about 11,800 mutations found no difference). Regenerate it only for a
deliberate change of the rules: `python -m tests.tooling.test_ci_profile_mutations`.
"""

import copy
import json
import sys
from pathlib import Path

import yaml

from scripts import ci_profile

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = Path(__file__).with_name("ci_profile_mutations.json")
WORKFLOW = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
PROFILE_MAP = json.loads((ROOT / ".github/ci-profile.json").read_text())
STANDALONE = {
    name: yaml.safe_load((ROOT / f".github/workflows/{name}.yml").read_text())
    for name in ("scorecard", "vuln-daily", "nightly")
}


def events(workflow):
    return workflow["on"] if "on" in workflow else workflow[True]


def step(workflow, job, name):
    return next(s for s in workflow["jobs"][job]["steps"] if s.get("name") == name)


def mutations():
    """Name to a function that mutates a deep copy of the workflow in place."""
    return {
        "workflow-name": lambda w: w.update(name="ci"),
        "events-filtered": lambda w: events(w)["push"].update(branches=["main"]),
        "default-permissions": lambda w: w.update(permissions={"contents": "write"}),
        "concurrency": lambda w: w["concurrency"].update({"cancel-in-progress": True}),
        "job-inventory": lambda w: w["jobs"].pop("mutation"),
        "job-name": lambda w: w["jobs"]["static"].update(name="Static"),
        "job-runner": lambda w: w["jobs"]["static"].update({"runs-on": "ubuntu-latest"}),
        "job-timeout": lambda w: w["jobs"]["database"].pop("timeout-minutes"),
        "job-continue": lambda w: w["jobs"]["static"].update({"continue-on-error": True}),
        "job-permissions": lambda w: w["jobs"]["static"].update(permissions={"contents": "write"}),
        "container-shell": lambda w: w["jobs"]["container"]["steps"][0].update({"shell": "sh"}),
        "step-hidden": lambda w: w["jobs"]["static"]["steps"][0].update(
            {"continue-on-error": True}
        ),
        "step-unpinned": lambda w: w["jobs"]["static"]["steps"][0].update(
            uses="actions/checkout@v4"
        ),
        "needs-graph": lambda w: w["jobs"]["database"].update(needs=["classify"]),
        "gate-condition": lambda w: w["jobs"]["static"].update({"if": "true"}),
        "secrets-gated": lambda w: w["jobs"]["secrets"].update({"if": "true"}),
        "mutation-timeout": lambda w: w["jobs"]["mutation"].update({"timeout-minutes": 30}),
        "gate-if": lambda w: w["jobs"]["ci-gate"].update({"if": "success()"}),
        "gate-needs": lambda w: w["jobs"]["ci-gate"].update(needs=["classify"]),
        "gate-step": lambda w: w["jobs"]["ci-gate"]["steps"][0].update({"with": {}}),
        "alias-env": lambda w: w["jobs"]["checks"]["steps"][0].update(env={}),
        "verification-absent": lambda w: w["jobs"]["contract"].update(steps=[]),
        "postgres-scan-bypass": lambda w: step(
            w, "container", "Inventory PostgreSQL and reject critical or fixable high findings"
        ).update(run="trivy --ignore-unfixed"),
        "dockle-widened": lambda w: step(w, "container", "Lint the API image with Dockle").update(
            run="dockle -i CIS-DI-9999 portfolio-assistant-api:ci --exit-code 1 --exit-level warn"
        ),
        "image-check-filtered": lambda w: step(w, "container", "Verify pinned Dockle").update(
            run="curl x || true"
        ),
        "build-not-loaded": lambda w: next(
            s
            for s in w["jobs"]["container"]["steps"]
            if s.get("with", {}).get("target") == "worker" and "outputs" not in s["with"]
        )["with"].update(load=False),
        "worker-cache": lambda w: next(
            s
            for s in w["jobs"]["container"]["steps"]
            if s.get("with", {}).get("target") == "worker" and "outputs" not in s["with"]
        )["with"].update({"cache-to": "type=gha"}),
        "workflow-shell": lambda w: w["defaults"]["run"].update({"shell": "sh"}),
        "pull-request-target": lambda w: events(w).update(pull_request_target={}),
    }


def compute():
    results = {"baseline": ci_profile.profile_errors(WORKFLOW, PROFILE_MAP)}
    for name, mutate in mutations().items():
        workflow = copy.deepcopy(WORKFLOW)
        mutate(workflow)
        results[name] = ci_profile.profile_errors(workflow, PROFILE_MAP)
    broken = copy.deepcopy(PROFILE_MAP)
    broken["required"] = "checks"
    results["profile-map"] = ci_profile.profile_errors(WORKFLOW, broken)
    for name, workflow in STANDALONE.items():
        results[f"standalone-{name}"] = ci_profile.standalone_errors(name, workflow)
        loose = copy.deepcopy(workflow)
        loose["permissions"] = {"contents": "read"}
        events(loose)["pull_request"] = {}
        for job in loose["jobs"].values():
            job.pop("permissions", None)
            for each in job.get("steps", []):
                each["continue-on-error"] = True
        results[f"standalone-{name}-loose"] = ci_profile.standalone_errors(name, loose)
    return results


def test_validator_output_matches_the_pinned_golden():
    assert compute() == json.loads(GOLDEN.read_text())


def test_the_real_workflow_is_clean_and_every_mutation_is_caught():
    results = compute()
    assert results["baseline"] == []
    assert all(results[name] for name in [*mutations(), "profile-map"])


if __name__ == "__main__":
    GOLDEN.write_text(json.dumps(compute(), indent=1, sort_keys=True) + "\n")
    sys.stdout.write(f"wrote {GOLDEN}\n")
