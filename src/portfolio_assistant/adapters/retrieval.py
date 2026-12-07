"""Knowledge retrieval over PostgreSQL chunks and Neo4j relationships."""

import asyncio
import logging
from typing import TYPE_CHECKING, Any

from neo4j import READ_ACCESS, Query
from neo4j.exceptions import Neo4jError, ServiceUnavailable, SessionExpired

from portfolio_assistant.adapters.neo4j.read_queries import (
    DIRECT_RELATIONSHIPS_QUERY,
    READ_TIMEOUT,
    RELATED_RELATIONSHIPS_QUERY,
    probe_reads,
)
from portfolio_assistant.adapters.providers.embedding import FixtureEmbeddings, vector
from portfolio_assistant.application.knowledge import Chunk, Corpus
from portfolio_assistant.domain.errors import RejectedError
from portfolio_assistant.domain.portfolio_paths import corpus_version, profile_paths

if TYPE_CHECKING:
    from portfolio_assistant.adapters.postgres.db import Connect
    from portfolio_assistant.application.embeddings import Embeddings
    from portfolio_assistant.application.language import Locale
    from portfolio_assistant.domain.knowledge import Suggestion


class KnowledgeIndex:
    """Reads the active knowledge version from PostgreSQL and related documents from Neo4j."""

    def __init__(
        self,
        connect: Connect,
        graph: Any,  # noqa: ANN401, RUF100 - neo4j graph handle is untyped
        embeddings: Embeddings | None = None,
        *,
        database: str = "neo4j",
        freshness: int | None = None,
    ) -> None:
        """Store the connection factory, graph driver, embeddings and freshness settings."""
        self.connect = connect
        self.graph = graph
        self.embeddings = embeddings or FixtureEmbeddings()
        self.database = database
        self.freshness = freshness

    async def candidates(self, question: str) -> Corpus | None:
        """Return the active corpus with lexical and vector neighbors for a question, or None.

        Raises:
            RejectedError: If the knowledge version is stale or being updated.
        """

        def read() -> tuple[Any, Any, frozenset[str], tuple[str, ...]] | None:
            with self.connect() as conn:
                version = conn.execute(
                    "SELECT id,source_commit,embedding_provider,embedding_model FROM knowledge_versions WHERE status='active' ORDER BY created_at DESC LIMIT 1"
                ).fetchone()
                if not version:
                    return None
                if version["id"] != corpus_version(
                    version["source_commit"], self.embeddings.provider
                ):
                    raise RejectedError("knowledge_updating", 503)
                if self.freshness is not None:
                    watch = conn.execute(
                        "SELECT observed_commit, checked_at > now() - %s * interval '1 second' AS fresh FROM knowledge_watch WHERE singleton",
                        (self.freshness,),
                    ).fetchone()
                    if (
                        not watch
                        or not watch["fresh"]
                        or watch["observed_commit"] != version["source_commit"]
                    ):
                        raise RejectedError("knowledge_updating", 503)
                if (
                    version["embedding_provider"] != self.embeddings.provider
                    or version["embedding_model"] != self.embeddings.model
                ):
                    raise RejectedError("knowledge_updating", 503)
                rows = conn.execute(
                    "SELECT id,title,url,source_type,path,start_line,end_line,content,content_hash FROM chunks WHERE knowledge_version=%s ORDER BY id LIMIT 500",
                    (version["id"],),
                ).fetchall()
                paths = frozenset(
                    r["path"]
                    for r in conn.execute(
                        "SELECT path FROM source_files WHERE knowledge_version=%s",
                        (version["id"],),
                    ).fetchall()
                )
                lexical = tuple(
                    r["id"]
                    for r in conn.execute(
                        "SELECT id FROM chunks WHERE knowledge_version=%s AND search_document @@ websearch_to_tsquery('simple',%s) ORDER BY ts_rank(search_document,websearch_to_tsquery('simple',%s)) DESC,id LIMIT 12",
                        (version["id"], question, question),
                    ).fetchall()
                )
            return version, rows, paths, lexical

        snapshot = await asyncio.to_thread(read)
        if snapshot is None:
            return None
        version, rows, paths, lexical = snapshot
        encoded = vector(await self.embeddings.query(question))
        column = "semantic_embedding" if self.embeddings.provider == "openai" else "embedding"

        def neighbors() -> tuple[str, ...]:
            with self.connect() as conn:
                return tuple(
                    r["id"]
                    for r in conn.execute(
                        f"SELECT id FROM chunks WHERE knowledge_version=%s AND {column} IS NOT NULL ORDER BY {column} <=> %s::vector,id LIMIT 12",  # noqa: S608, RUF100 - column is one of two constants chosen above; values are bound parameters
                        (version["id"], encoded),
                    ).fetchall()
                )

        nearest = await asyncio.to_thread(neighbors)
        return Corpus(
            version["id"],
            version["source_commit"],
            tuple(Chunk(**row) for row in rows),
            paths,
            nearest,
            lexical,
            self.embeddings.provider == "openai",
        )

    async def relationships(
        self, version: str, terms: set[str], locale: str = "en", expand: bool = False
    ) -> tuple[str, ...]:
        """Return ids of documents related to the terms in the graph, empty when it is unavailable."""

        def read() -> tuple[str, ...]:
            try:
                with self.graph.session(
                    database=self.database,
                    default_access_mode=READ_ACCESS,
                    disable_auto_commit_retries=True,
                ) as graph:
                    direct = graph.run(
                        Query(
                            DIRECT_RELATIONSHIPS_QUERY,
                            timeout=READ_TIMEOUT,
                        ),
                        version=version,
                        names=sorted(terms),
                        prefix=f"src/content/{locale}/",
                        root_prefix=f"content/{locale}/",
                    )
                    ids = tuple(record["id"] for record in direct)
                    if not expand:
                        return ids
                    related = graph.run(
                        Query(
                            RELATED_RELATIONSHIPS_QUERY,
                            timeout=READ_TIMEOUT,
                        ),
                        version=version,
                        names=sorted(terms),
                        prefix=f"src/content/{locale}/",
                        root_prefix=f"content/{locale}/",
                    )
                    neighbors = tuple(record["id"] for record in related)
                    # Keep seed evidence as well as the evidence reached through shared technology.
                    return tuple(dict.fromkeys(ids[:2] + neighbors[:3] + ids[2:] + neighbors[3:]))[
                        :20
                    ]
            except Neo4jError, ServiceUnavailable, SessionExpired:
                logging.getLogger("portfolio_assistant").warning(
                    '{"operation":"graph_retrieval","status":"unavailable"}'
                )
                return ()

        return await asyncio.to_thread(read)

    def verify_ready(self, version: str) -> None:
        """Check that the version has chunks and that its graph reads work.

        Raises:
            ValueError: If the public graph projection is unavailable.
        """
        with self.connect() as conn:
            document = conn.execute(
                "SELECT id FROM chunks WHERE knowledge_version=%s LIMIT 1", (version,)
            ).fetchone()
        if not document:
            raise ValueError("public graph projection unavailable")
        with self.graph.session(
            database=self.database,
            default_access_mode=READ_ACCESS,
            disable_auto_commit_retries=True,
        ) as graph:
            probe_reads(graph, version, document["id"])

    def starter_prompts(self, locale: Locale) -> tuple[str, str, tuple[Suggestion, ...]]:
        """Return the active version, its commit and the starter suggestions for a locale.

        Raises:
            RejectedError: If the knowledge is stale or being updated.
        """
        from portfolio_assistant.domain.knowledge import suggestions

        with self.connect() as conn:
            version = conn.execute(
                "SELECT id,source_commit FROM knowledge_versions WHERE status='active'"
            ).fetchone()
            if not version:
                raise RejectedError("knowledge_updating", 503)
            if version["id"] != corpus_version(version["source_commit"], self.embeddings.provider):
                raise RejectedError("knowledge_updating", 503)
            if self.freshness is not None:
                watch = conn.execute(
                    "SELECT observed_commit, checked_at > now() - %s * interval '1 second' AS fresh FROM knowledge_watch WHERE singleton",
                    (self.freshness,),
                ).fetchone()
                if (
                    not watch
                    or not watch["fresh"]
                    or watch["observed_commit"] != version["source_commit"]
                ):
                    raise RejectedError("knowledge_updating", 503)
            paths = frozenset(
                row["path"]
                for row in conn.execute(
                    "SELECT path FROM source_files WHERE knowledge_version=%s",
                    (version["id"],),
                ).fetchall()
            )
            achievements = bool(
                conn.execute(
                    "SELECT 1 FROM chunks WHERE knowledge_version=%s AND path=ANY(%s) AND content LIKE %s AND content LIKE %s LIMIT 1",
                    (
                        version["id"],
                        [
                            *profile_paths(locale, "experience"),
                            "public/assistant-knowledge.json",
                        ],
                        "%qualifier%",
                        "%value%",
                    ),
                ).fetchone()
            )
        return (
            version["id"],
            version["source_commit"],
            suggestions(paths, locale, achievements=achievements),
        )
