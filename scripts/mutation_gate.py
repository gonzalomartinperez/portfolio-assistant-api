"""Evaluate mutmut 3.8.1 per-group results and select scoped PR source files."""

import argparse
import json
import os
import re
import subprocess
import tomllib
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

STATUSES = {
    "killed",
    "survived",
    "timeout",
    "no tests",
    "skipped",
    "suspicious",
    "check was interrupted by user",
    "segfault",
    "not checked",
    "caught by type check",
}


def parse_results(output: str) -> dict[str, Counter[str]]:
    """Parse `mutmut results --all true`; never credit inconclusive outcomes."""
    groups: dict[str, Counter[str]] = {}
    seen: set[str] = set()
    for line in output.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"\s*(\S+): ([a-z ]+)\s*", line)
        if not match:
            raise ValueError(f"Invalid mutation result: {line!r}")
        name, status = match.groups()
        if status not in STATUSES or name in seen:
            raise ValueError(f"Unknown status or duplicate mutant: {name}")
        seen.add(name)
        if name.startswith("evals.harness.graders."):
            group = "graders"
        elif name.startswith(
            (
                "portfolio_assistant.domain.",
                "portfolio_assistant.application.",
                "portfolio_assistant.ai.",
            )
        ):
            group = name.split(".")[1]
        else:
            raise ValueError(f"Unscoped mutant: {name}")
        # A restricted run generates unchecked mutants outside the requested names.
        if status != "not checked":
            groups.setdefault(group, Counter())[status] += 1
    if not groups:
        raise ValueError("No measured mutation results")
    return groups


def parse_modules(output: str) -> dict[str, Counter[str]]:
    """Count measured outcomes per mutated module (dotted path without the mutant suffix)."""
    modules: dict[str, Counter[str]] = {}
    for line in output.splitlines():
        match = re.fullmatch(r"\s*(\S+): ([a-z ]+)\s*", line)
        if not match or match.group(2) == "not checked":
            continue
        module = match.group(1).rsplit(".", 1)[0]
        modules.setdefault(module, Counter())[match.group(2)] += 1
    return modules


def module_name(path: str) -> str:
    """Return the dotted module name of a repository path under ``src/`` or the repo root."""
    return path.removeprefix("src/").removesuffix(".py").replace("/", ".")


def evaluate(
    groups: dict[str, Counter[str]],
    baseline: dict[str, Any],
    today: date,
    *,
    warn: bool = False,  # noqa: ARG001, RUF100 - CLI flag kept for workflow compatibility
    enforce: bool = False,
    changed: bool = False,
    modules: dict[str, Counter[str]] | None = None,
) -> tuple[list[str], bool]:
    """Warn only within the committed grace period; --enforce always wins.

    A changed-files (PR) run scores only the touched modules, which differ widely within a
    group, so it is held to the break floor; the full weekly run is held to the group ratchets.
    """
    deadline = date.fromisoformat(baseline["warn_until"])
    if not date(2026, 11, 14) <= deadline <= date(2026, 11, 28):
        raise ValueError("Warning deadline must be within the 14-day rollout")
    advisory = not enforce and today <= deadline
    # Explicit warn documents CI intent but cannot extend the grace period.
    mode = "WARN" if advisory else "FAIL"
    messages = []
    failed = False
    # A full run must measure every configured group: a missing group is a failure, not a pass.
    if not changed:
        for group in sorted(set(baseline["groups"]) - set(groups)):
            messages.append(f"{group}: no measured mutants; FAIL (group missing from the results)")
            failed = True
    for group, counts in sorted(groups.items()):
        spec = baseline["groups"][group]
        score = 100 * (counts["killed"] + counts["caught by type check"]) / sum(counts.values())
        floor = max(60, baseline["break"], 0 if changed else spec["ratchet"] or 0)
        shortfall = max(0.0, floor - score)
        messages.append(
            f"{group}: {score:.2f}% ({dict(counts)}); floor {floor:.2f}, "
            f"target {spec['target']}; {mode if shortfall else 'PASS'} "
            f"shortfall {shortfall:.2f}"
        )
        failed |= bool(shortfall) and not advisory
    for path, target in sorted(baseline.get("module_targets", {}).items()):
        module_counts = (modules or {}).get(module_name(path))
        if module_counts is None:
            if not changed:  # a PR run only measures the files it touched
                messages.append(f"{path}: no measured mutants; FAIL (module missing from results)")
                failed = True
            continue
        score = (
            100
            * (module_counts["killed"] + module_counts["caught by type check"])
            / sum(module_counts.values())
        )
        short = score < target
        messages.append(f"{path}: {score:.2f}% target {target}; {'FAIL' if short else 'PASS'}")
        failed |= short
    return messages, failed


def changed_scope(paths: list[str], configured: list[str]) -> list[str]:
    """Select only existing Python source files explicitly in the mutation scope."""
    return sorted(set(paths) & set(configured))


def select_changed(base: str) -> None:
    """Narrow this disposable CI checkout before mutmut generates any mutants."""
    path = Path("pyproject.toml")
    text = path.read_text()
    configured = tomllib.loads(text)["tool"]["mutmut"]["paths_to_mutate"]
    diff = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=ACMR", "-z", f"{base}...HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    selected = changed_scope(diff.stdout.rstrip("\0").split("\0"), configured)
    if selected:
        text = re.sub(
            r"(?m)^paths_to_mutate = \[.*?\]",
            "paths_to_mutate = " + json.dumps(selected),
            text,
            count=1,
            flags=re.DOTALL,
        )
        path.write_text(text)
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
        output.write(f"has_changes={str(bool(selected)).lower()}\n")
    print(f"Mutation scope: {selected or 'no changed scoped Python files; skipped'}")


def main() -> int:
    """Read results or narrow a CI checkout, without importing mutmut."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("artifacts/mutation-results.txt"))
    parser.add_argument("--baseline", type=Path, default=Path("tests/mutation-baseline.json"))
    parser.add_argument("--warn", action="store_true", default=os.getenv("MUTATION_MODE") == "warn")
    parser.add_argument("--enforce", action="store_true")
    parser.add_argument(
        "--changed",
        action="store_true",
        help="changed-files run: hold each group to the break floor instead of its ratchet",
    )
    parser.add_argument("--select-changed")
    args = parser.parse_args()
    if args.select_changed:
        select_changed(args.select_changed)
        return 0
    try:
        text = args.results.read_text()
        messages, failed = evaluate(
            parse_results(text),
            json.loads(args.baseline.read_text()),
            date.today(),  # noqa: DTZ011, RUF100 - the baseline expiry is a local calendar date
            warn=args.warn,
            enforce=args.enforce,
            changed=args.changed,
            modules=parse_modules(text),
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Mutation evidence invalid: {error}")
        return 1
    print("\n".join(messages))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
