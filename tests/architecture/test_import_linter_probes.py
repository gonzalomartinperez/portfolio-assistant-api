"""Exercise the shipped Import Linter contracts against isolated package trees."""

import re

import pytest

from tests.lint_imports_runner import invoke_lint_imports
from tests.support import ROOT

LAYERS = "Application layer direction"
EXTERNAL = "Inner layers avoid third-party and platform I/O imports"
CYCLES = "Application siblings are acyclic"
ADAPTERS = "Only bootstrap and main import adapters"
INDEPENDENT = "Presentation, ai and adapters are independent"


@pytest.fixture
def lint_package(tmp_path, monkeypatch):
    name = "architecture_probe"
    monkeypatch.syspath_prepend(str(tmp_path))
    package = tmp_path / name
    package.mkdir()
    (package / "__init__.py").touch()
    for layer in ("bootstrap", "presentation", "adapters", "ai", "application", "domain"):
        child = package / layer
        child.mkdir()
        (child / "__init__.py").touch()
    for shim in ("main",):
        (package / f"{shim}.py").touch()
    (package / "adapters/postgres").mkdir()
    (package / "application/shared.py").touch()
    (package / "ai/shared.py").touch()
    for leaf in (
        "adapters/postgres/__init__.py",
        "adapters/postgres/db.py",
        "bootstrap/config.py",
        "bootstrap/container.py",
        "presentation/http.py",
    ):
        (package / leaf).touch()
    config = tmp_path / "pyproject.toml"
    config.write_text(
        re.sub(r'"portfolio_assistant(?=[."])', f'"{name}', (ROOT / "pyproject.toml").read_text())
    )

    def run(sources):
        for path, source in sources.items():
            (package / path).write_text(source.replace("portfolio_assistant.", f"{name}."))
        return invoke_lint_imports(["--no-cache", str(config)])

    return run


@pytest.mark.parametrize(
    ("path", "source", "contract"),
    [
        ("domain/example.py", "import portfolio_assistant.adapters", LAYERS),
        ("application/example.py", "import portfolio_assistant.presentation.http", LAYERS),
        ("adapters/example.py", "import portfolio_assistant.presentation", LAYERS),
        ("ai/example.py", "from .. import adapters", LAYERS),
        ("ai/example.py", "from portfolio_assistant.adapters.postgres.db import connect", LAYERS),
        (
            "presentation/example.py",
            "from portfolio_assistant.bootstrap.container import create_app",
            LAYERS,
        ),
        (
            "adapters/example.py",
            "from portfolio_assistant.bootstrap.config import settings",
            LAYERS,
        ),
        ("bootstrap/example.py", "import portfolio_assistant.main", LAYERS),
        ("application/example.py", "import httpx", EXTERNAL),
        ("application/example.py", "from fastapi import Request", EXTERNAL),
        (
            "application/example.py",
            "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from fastapi import Request",
            EXTERNAL,
        ),
        ("domain/example.py", "import os", EXTERNAL),
        ("domain/example.py", "from http import HTTPStatus", EXTERNAL),
        ("application/example.py", "import socket", EXTERNAL),
        ("domain/example.py", "import sqlite3", EXTERNAL),
        ("application/example.py", "import subprocess", EXTERNAL),
        # The three middle layers are independent in both directions.
        ("presentation/example.py", "import portfolio_assistant.ai", LAYERS),
        ("presentation/example.py", "import portfolio_assistant.adapters", LAYERS),
        ("adapters/example.py", "import portfolio_assistant.ai", LAYERS),
        ("ai/example.py", "import portfolio_assistant.presentation", LAYERS),
        # No layer below the shims imports any shim.
        *[
            ("bootstrap/example.py", f"import portfolio_assistant.{shim}", LAYERS)
            for shim in ("main",)
        ],
    ],
)
def test_rejects_illegal_import(lint_package, path, source, contract):
    result = lint_package({path: source})
    assert result.exit_code == 1, result.output
    assert f"{contract} BROKEN" in result.output


@pytest.mark.parametrize(
    ("sources", "contract"),
    [
        ({"domain/example.py": "import portfolio_assistant.adapters"}, ADAPTERS),
        ({"application/example.py": "import portfolio_assistant.adapters.postgres"}, ADAPTERS),
        (
            {"ai/example.py": "from portfolio_assistant.adapters.postgres.db import connect"},
            ADAPTERS,
        ),
        ({"presentation/example.py": "import portfolio_assistant.adapters"}, ADAPTERS),
        # An indirect chain through another module counts: no allow_indirect_imports.
        (
            {
                "application/example.py": "import portfolio_assistant.bootstrap.container",
                "bootstrap/container.py": "import portfolio_assistant.adapters",
            },
            ADAPTERS,
        ),
        ({"presentation/example.py": "import portfolio_assistant.ai"}, INDEPENDENT),
        # EXTERNAL: a chain through a module outside the inner layers still reaches httpx.
        (
            {
                "domain/example.py": "import portfolio_assistant.ai.shared",
                "ai/shared.py": "import httpx",
            },
            EXTERNAL,
        ),
        ({"ai/example.py": "import portfolio_assistant.adapters"}, INDEPENDENT),
        ({"adapters/example.py": "import portfolio_assistant.presentation"}, INDEPENDENT),
        (
            {
                "presentation/example.py": "import portfolio_assistant.application.shared",
                "application/shared.py": "import portfolio_assistant.ai",
            },
            INDEPENDENT,
        ),
    ],
)
def test_rejects_contract_violation_even_indirectly(lint_package, sources, contract):
    result = lint_package(sources)
    assert result.exit_code == 1, result.output
    assert f"{contract} BROKEN" in result.output


@pytest.mark.parametrize("layer", ["domain", "application"])
def test_rejects_sibling_cycle(lint_package, layer):
    result = lint_package(
        {
            f"{layer}/a.py": "from . import b",
            f"{layer}/b.py": "from . import a",
        }
    )
    assert result.exit_code == 1, result.output
    assert f"{CYCLES} BROKEN" in result.output


def test_allows_owned_ports_and_shims(lint_package):
    result = lint_package(
        {
            "domain/evidence.py": "from urllib.parse import urlsplit",
            "domain/example.py": "from . import evidence",
            "application/example.py": "from portfolio_assistant.domain import evidence",
            "adapters/example.py": "from portfolio_assistant.application import example",
            "ai/example.py": "from portfolio_assistant.application import example\nimport portfolio_assistant.domain",
            "presentation/example.py": "import portfolio_assistant.application\nimport portfolio_assistant.domain",
            "bootstrap/example.py": "import portfolio_assistant.ai\nimport portfolio_assistant.adapters\nimport portfolio_assistant.presentation",
            "main.py": "import portfolio_assistant.bootstrap\nimport portfolio_assistant.domain",
        }
    )
    assert result.exit_code == 0, result.output
    for contract in (LAYERS, EXTERNAL, CYCLES, ADAPTERS, INDEPENDENT):
        assert f"{contract} KEPT" in result.output
