"""Approved Git source and database-backed synchronization worker."""

import asyncio
import json
import logging
import re
import subprocess
from typing import TYPE_CHECKING, Any

import psycopg
from neo4j.exceptions import DriverError, Neo4jError
from openai import APIError

from portfolio_assistant.adapters.portfolio.indexing import git
from portfolio_assistant.domain.errors import DependencyUnavailableError

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path
    from threading import Event

    from portfolio_assistant.adapters.postgres.db import Connect

REMOTE = "https://github.com/gonzalomartinperez/portfolio.git"


class PublishedPortfolio:
    """Bare local mirror of the public portfolio repository used to read its latest revision."""

    def __init__(self, repo: Path) -> None:
        """Initialize a bare repository with the public remote as origin."""
        self.repo = repo
        git(repo, "init", "-q", "--bare")
        git(repo, "remote", "add", "origin", REMOTE)

    async def latest(self) -> str:
        """Fetch the main branch at depth one and return its commit.

        Raises:
            DependencyUnavailableError: If the source cannot be fetched or is invalid.
        """

        def read() -> str:
            git(
                self.repo,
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
                "main",
            )
            revision = git(self.repo, "rev-parse", "FETCH_HEAD").decode().strip()
            if not re.fullmatch(r"[0-9a-f]{40}", revision):
                raise ValueError("invalid source revision")
            return revision

        try:
            return await asyncio.to_thread(read)
        except (OSError, subprocess.SubprocessError, ValueError) as error:
            raise DependencyUnavailableError("source_unavailable") from error


class PublicKnowledgePublisher:
    """Records observed source revisions and publishes the knowledge projection for them."""

    def __init__(
        self,
        repo: Path,
        stop: Event | None = None,
        *,
        connection: Connect,
        publish: Callable[..., dict[str, Any]],
    ) -> None:
        """Store the repository, stop event, connection factory and publish callable."""
        self.repo = repo
        self.stop = stop
        self.connection = connection
        self.publish_projection = publish

    async def observe(self, revision: str) -> None:
        """Persist the observed source commit in the knowledge watch row.

        Raises:
            ValueError: If the revision is not a full commit hash.
            DependencyUnavailableError: If storage is unavailable.
        """
        if not re.fullmatch(r"[0-9a-f]{40}", revision):
            raise ValueError("invalid source revision")

        def save() -> None:
            with self.connection() as conn:
                conn.execute(
                    "INSERT INTO knowledge_watch(singleton,observed_commit,checked_at) VALUES (true,%s,now()) "
                    "ON CONFLICT(singleton) DO UPDATE SET observed_commit=excluded.observed_commit,checked_at=now()",
                    (revision,),
                )

        try:
            await asyncio.to_thread(save)
        except psycopg.Error as error:
            raise DependencyUnavailableError("storage_unavailable") from error

    async def publish(self, revision: str) -> bool:
        """Publish the projection for a revision and return False when it was superseded.

        Raises:
            DependencyUnavailableError: If the candidate could not be built.
        """
        try:
            result = await asyncio.to_thread(
                self.publish_projection,
                self.repo,
                revision,
                watched=True,
                stop=self.stop,
            )
        except (
            OSError,
            subprocess.SubprocessError,
            ValueError,
            RuntimeError,
            psycopg.Error,
            Neo4jError,
            DriverError,
            APIError,
        ) as error:
            raise DependencyUnavailableError("candidate_failed") from error
        return not result.get("superseded", False)


def report(status: str) -> None:
    """Log a structured knowledge watch status."""
    logging.getLogger("portfolio_assistant").info(
        json.dumps({"operation": "knowledge_watch", "status": status})
    )
