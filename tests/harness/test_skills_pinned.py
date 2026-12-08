"""Pinned validator findings for targeted breakages of a synthetic skill catalog.

The golden file was produced by `validate` before it was split into helpers; the findings and
their text must not change (sorted, because catalog folders are visited in filesystem order). Regenerate it only for a deliberate change of the rules:
`python -m tests.harness.test_skills_pinned`.
"""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from scripts.validate_skills import validate

GOLDEN = Path(__file__).with_name("skills_pinned.json")
GOOD = '---\nname: api-example\ndescription: "Exercise a fixture workflow."\n---\n\nRead [contract](../../../AGENTS.md).\n'
META = 'metadata:\n  owner: someone\n  last-reviewed: "2026-11-14"\n  version: "1.0.0"\n'


def build(root: Path) -> None:
    (root / "AGENTS.md").write_text("Canonical operating contract.\n")
    (root / "CLAUDE.md").write_text("@AGENTS.md\n")
    skill = root / ".agents/skills/api-example"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(GOOD)
    (root / ".claude/skills").mkdir(parents=True)
    (root / ".claude/skills/api-example").symlink_to("../../.agents/skills/api-example")


def skill_md(root: Path) -> Path:
    return root / ".agents/skills/api-example/SKILL.md"


def rewrite(text):
    return lambda root: skill_md(root).write_text(text)


def append(text):
    return lambda root: skill_md(root).write_text(GOOD + text)


def add_skill(name, front, body="Body.\n", link=True):
    def apply(root: Path) -> None:
        folder = root / ".agents/skills" / name
        folder.mkdir()
        (folder / "SKILL.md").write_text(f"---\n{front}---\n\n{body}")
        if link:
            (root / ".claude/skills" / name).symlink_to(f"../../.agents/skills/{name}")

    return apply


def write_in_skill(relative, content, mode=None):
    def apply(root: Path) -> None:
        target = root / ".agents/skills/api-example" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        if mode is not None:
            target.chmod(mode)

    return apply


def mutations():
    return {
        "good": lambda root: None,
        "no-front-matter": rewrite("Body only.\n"),
        "empty-body": rewrite('---\nname: api-example\ndescription: "x"\n---\n\n'),
        "missing-description": rewrite("---\nname: api-example\n---\n\nBody.\n"),
        "extra-key": rewrite(
            '---\nname: api-example\ndescription: "x"\ncolor: red\n---\n\nBody.\n'
        ),
        "duplicate-key": rewrite(
            '---\nname: api-example\nname: api-example\ndescription: "x"\n---\n\nBody.\n'
        ),
        "name-mismatch": rewrite('---\nname: api-other\ndescription: "x"\n---\n\nBody.\n'),
        "name-uppercase": rewrite('---\nname: Api-Example\ndescription: "x"\n---\n\nBody.\n'),
        "name-not-string": rewrite('---\nname: 7\ndescription: "x"\n---\n\nBody.\n'),
        "description-blank": rewrite('---\nname: api-example\ndescription: "  "\n---\n\nBody.\n'),
        "description-long": rewrite(
            '---\nname: api-example\ndescription: "' + "d" * 1025 + '"\n---\n\nBody.\n'
        ),
        "metadata-not-dict": rewrite(
            '---\nname: api-example\ndescription: "x"\nmetadata: text\n---\n\nBody.\n'
        ),
        "metadata-missing-key": rewrite(
            '---\nname: api-example\ndescription: "x"\nmetadata:\n  owner: a\n---\n\nBody.\n'
        ),
        "metadata-complete": rewrite(
            f'---\nname: api-example\ndescription: "x"\n{META}---\n\nBody.\n'
        ),
        "metadata-empty-value": rewrite(
            '---\nname: api-example\ndescription: "x"\nmetadata:\n  owner: ""\n  last-reviewed: a\n  version: b\n---\n\nBody.\n'
        ),
        "invalid-yaml": rewrite("---\nname: [unclosed\ndescription: x\n---\n\nBody.\n"),
        "unlisted-name": add_skill("unlisted", 'name: unlisted\ndescription: "x"\n'),
        "shared-name": add_skill("write-adr", 'name: write-adr\ndescription: "x"\n'),
        "duplicate-name": add_skill("api-other", 'name: api-example\ndescription: "x"\n'),
        "folder-without-skill": lambda root: (root / ".agents/skills/empty").mkdir(),
        "folder-is-file": lambda root: (root / ".agents/skills/stray.txt").write_text("x"),
        "empty-catalog": lambda root: (
            shutil.rmtree(root / ".agents/skills"),
            (root / ".agents/skills").mkdir(),
        ),
        "missing-canonical": lambda root: shutil.rmtree(root / ".agents"),
        "missing-discovery": lambda root: shutil.rmtree(root / ".claude"),
        "todo": append("\nTODO: finish\n"),
        "fixme-word-only": append("\nthe todos list\n"),
        "private-path": append("\n/home/" + "someone/file\n"),
        "windows-path": append("\nC:" + "\\Users\\x\n"),
        "missing-link": append("\n[x](references/absent.md)\n"),
        "escaping-link": append("\n[x](../../../../../../etc/passwd)\n"),
        "scheme-link": append("\n[x](ftp://host/file)\n"),
        "https-link": append("\n[x](https://example.com/a)\n"),
        "mail-link": append("\n[x](mailto:a@b.c)\n"),
        "anchor-link": append("\n[x](#section)\n"),
        "encoded-link": append("\n[x](../../../AGENTS%2Emd)\n"),
        "missing-command": append("\nuv run python -m scripts.absent\n"),
        "secret": append("\nsk-" + "x" * 40 + "\n"),
        "secret-in-resource": write_in_skill("notes.txt", "ghp_" + "A" * 36),
        "nested-skill": write_in_skill("sub/SKILL.md", GOOD),
        "empty-dir": lambda root: (root / ".agents/skills/api-example/empty").mkdir(),
        "resource-symlink": lambda root: (root / ".agents/skills/api-example/link").symlink_to(
            "SKILL.md"
        ),
        "shell-not-executable": lambda root: (
            write_in_skill("run.sh", "#!/bin/sh\n", 0o644)(root),
            append("\n[run](run.sh)\n")(root),
        ),
        "shell-executable": lambda root: (
            write_in_skill("run.sh", "#!/bin/sh\n", 0o755)(root),
            append("\n[run](run.sh)\n")(root),
        ),
        "client-disabled": write_in_skill(
            "agents/openai.yaml", "policy:\n  allow_implicit_invocation: false\n"
        ),
        "client-enabled": write_in_skill(
            "agents/openai.yaml", "policy:\n  allow_implicit_invocation: true\n"
        ),
        "client-list": write_in_skill("agents/openai.yaml", "[]"),
        "client-broken": write_in_skill("agents/openai.yaml", "policy: [x"),
        "client-policy-list": write_in_skill("agents/openai.yaml", "policy: []"),
        "discovery-missing-entry": lambda root: (root / ".claude/skills/api-example").unlink(),
        "discovery-wrong-target": lambda root: (
            (root / ".claude/skills/api-example").unlink(),
            (root / ".claude/skills/api-example").symlink_to("../../.agents/skills/other"),
        ),
        "discovery-extra": lambda root: (root / ".claude/skills/extra").symlink_to(
            "../../.agents/skills/api-example"
        ),
        "discovery-not-link": lambda root: (
            (root / ".claude/skills/api-example").unlink(),
            (root / ".claude/skills/api-example").mkdir(),
        ),
        "command-duplicate": lambda root: (
            (root / ".claude/commands").mkdir(),
            (root / ".claude/commands/api-example.md").write_text("x"),
        ),
        "command-other": lambda root: (
            (root / ".claude/commands").mkdir(),
            (root / ".claude/commands/other.md").write_text("x"),
        ),
        "agents-missing": lambda root: (root / "AGENTS.md").unlink(),
        "claude-missing": lambda root: (root / "CLAUDE.md").unlink(),
        "agents-secret": lambda root: (root / "AGENTS.md").write_text("sk-" + "y" * 40),
        "agents-private-path": lambda root: (root / "AGENTS.md").write_text("see /Users/" + "me/x"),
        "claude-no-import": lambda root: (root / "CLAUDE.md").write_text("no import\n"),
        "claude-secret": lambda root: (root / "CLAUDE.md").write_text("@AGENTS.md sk-" + "z" * 40),
        "two-skills-both-bad": lambda root: (
            add_skill("api-two", 'name: api-two\ndescription: "x"\n', "TODO\n")(root),
            append("\n/home/" + "x/y\n")(root),
        ),
    }


def compute() -> dict[str, list[str]]:
    results = {}
    for name, mutate in mutations().items():
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            build(root)
            mutate(root)
            # Sorted: the catalog folders are visited in filesystem order.
            results[name] = sorted(validate(root))
    return results


def test_findings_match_the_pinned_golden():
    assert compute() == json.loads(GOLDEN.read_text())


def test_the_good_catalog_is_clean_and_every_other_mutation_is_reported():
    clean = {name for name, found in compute().items() if not found}
    assert clean == {
        "good",
        "fixme-word-only",
        "https-link",
        "anchor-link",
        "encoded-link",
        "metadata-complete",
        "shared-name",
        "shell-executable",
        "client-enabled",
        "command-other",
    }


if __name__ == "__main__":
    GOLDEN.write_text(json.dumps(compute(), indent=1, sort_keys=True) + "\n")
    sys.stdout.write(f"wrote {GOLDEN}\n")
    os._exit(0)
