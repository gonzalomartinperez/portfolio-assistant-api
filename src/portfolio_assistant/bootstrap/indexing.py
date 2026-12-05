"""Explicit default wiring for the stable public-corpus operator command."""

import argparse
import json
import re
import tempfile
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

from portfolio_assistant.adapters.portfolio.indexing import git
from portfolio_assistant.adapters.portfolio.indexing import sync as sync_projection
from portfolio_assistant.adapters.postgres.db import connect
from portfolio_assistant.bootstrap.config import settings

if TYPE_CHECKING:
    from threading import Event


def sync(
    repo: Path,
    ref: str = "HEAD",
    *,
    watched: bool = False,
    stop: Event | None = None,
    snapshot: bool = False,
) -> dict[str, Any]:
    """Synchronize the knowledge projection from a repository using the settings."""
    config = settings()
    return sync_projection(
        repo,
        ref,
        configuration=config,
        connection=partial(connect, config.database_url),
        watched=watched,
        stop=stop,
        snapshot=snapshot,
    )


def main() -> None:
    """Run the command line interface for local, GitHub or snapshot synchronization."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, help="Git checkout, or the frozen corpus directory")
    parser.add_argument("--source", choices=["local", "github", "snapshot"], default="local")
    parser.add_argument("--ref", help="Local Git ref, or main/develop/full commit SHA for GitHub")
    args = parser.parse_args()
    if args.source == "snapshot":
        if not args.repo:
            parser.error("--repo (the corpus directory) is required for snapshot sync")
        result = sync(args.repo, snapshot=True)
    elif args.source == "local":
        if not args.repo:
            parser.error("--repo is required for local sync")
        result = sync(args.repo, args.ref or "HEAD")
    else:
        ref = args.ref or "main"
        if ref not in ("main", "develop") and not re.fullmatch(r"[0-9a-f]{40}", ref):
            parser.error("GitHub ref must be main, develop or a full commit SHA")
        with tempfile.TemporaryDirectory(prefix="portfolio-public-sync-") as temp:
            repo = Path(temp) / "gonzalomartinperez" / "portfolio"
            repo.mkdir(parents=True)
            git(repo, "init", "-q")
            git(
                repo,
                "remote",
                "add",
                "origin",
                "https://github.com/gonzalomartinperez/portfolio.git",
            )
            git(
                repo,
                "-c",
                "http.followRedirects=false",
                "-c",
                "protocol.allow=never",
                "-c",
                "protocol.https.allow=always",
                "fetch",
                "-q",
                "--depth=1",
                "origin",
                ref,
            )
            result = sync(repo, "FETCH_HEAD")
    print(json.dumps(result, indent=2))
