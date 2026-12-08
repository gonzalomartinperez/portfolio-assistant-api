"""Check both evaluation destinations against explicitly owned local containers."""

import os
import re
import subprocess
from typing import TYPE_CHECKING
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

if TYPE_CHECKING:
    from collections.abc import Callable
    from urllib.parse import ParseResult

    from portfolio_assistant.bootstrap.config import Settings

LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")


class PublishedPort(BaseModel):
    """Docker port binding of a container."""

    model_config = ConfigDict(strict=True)
    host_ip: str = Field(alias="HostIp")
    host_port: str = Field(alias="HostPort")


class ContainerNetwork(BaseModel):
    """Docker network settings of a container."""

    ports: dict[str, list[PublishedPort] | None] = Field(alias="Ports")


class ContainerState(BaseModel):
    """Docker runtime state of a container."""

    model_config = ConfigDict(strict=True)
    running: bool = Field(alias="Running")


class ContainerConfig(BaseModel):
    """Docker image configuration of a container."""

    image: str = Field(alias="Image")
    labels: dict[str, str] | None = Field(alias="Labels")


class EvaluationContainer(BaseModel):
    """Docker inspection data for an evaluation container."""

    identity: str = Field(alias="Id")
    config: ContainerConfig = Field(alias="Config")
    state: ContainerState = Field(alias="State")
    network: ContainerNetwork = Field(alias="NetworkSettings")


def inspect_containers(names: tuple[str, str]) -> list[EvaluationContainer]:
    """Inspect the named docker containers and return their parsed metadata."""
    try:
        result = subprocess.run(
            ["docker", "inspect", "--type", "container", *names],
            capture_output=True,
            timeout=10,
            check=True,
        )
        return TypeAdapter(list[EvaluationContainer]).validate_json(result.stdout)
    except OSError, subprocess.SubprocessError, ValidationError:
        raise ValueError("cannot verify evaluation container identities") from None


def _validate_service(
    name: str,
    container: EvaluationContainer,
    service: str,
    images: tuple[str, ...],
    project: str,
) -> None:
    """Check one container's provenance, declared identity, state, image and Compose project."""
    labels = container.config.labels or {}
    if container.config.image.startswith("portfolio-assistant-postgres:") and (
        labels.get("org.opencontainers.image.source")
        != "https://github.com/gonzalomartinperez/portfolio-assistant-api"
    ):
        raise ValueError("evaluation database image provenance is missing")
    if re.fullmatch(r"[a-f0-9]{64}", name) and name != container.identity:
        raise ValueError("evaluation container does not match the declared ID")
    if not container.state.running or not container.config.image.startswith(images):
        raise ValueError("evaluation service identity is not an active database")
    if project and (
        labels.get("com.docker.compose.project") != project
        or labels.get("com.docker.compose.service") != service
    ):
        raise ValueError("evaluation service belongs to a different Compose project")


def _validate_ports(
    container: EvaluationContainer, endpoint: ParseResult, internal_port: int
) -> None:
    """Require the endpoint to match a loopback publication of the container's service port."""
    ports = container.network.ports.get(f"{internal_port}/tcp") or []
    allowed_bindings = {"127.0.0.1", "::1"}
    if os.environ.get("GITHUB_ACTIONS") == "true":
        allowed_bindings |= {"0.0.0.0", "::"}
    if any(port.host_ip not in allowed_bindings for port in ports) or not any(
        port.host_ip in allowed_bindings and port.host_port == str(endpoint.port or internal_port)
        for port in ports
    ):
        raise ValueError("evaluation endpoint does not match its owned container")


def validate_targets(
    config: Settings,
    *,
    inspect: Callable[[tuple[str, str]], list[EvaluationContainer]] = inspect_containers,
) -> None:
    """Require the configured databases to be owned local containers in a development environment."""
    endpoints = (urlparse(config.database_url), urlparse(config.neo4j_uri))
    if config.environment != "development" or any(
        endpoint.hostname not in LOOPBACK_HOSTS for endpoint in endpoints
    ):
        raise ValueError("evaluation requires local development PostgreSQL and Neo4j")
    project = os.environ.get("COMPOSE_PROJECT_NAME", "")
    names = (
        os.environ.get("EVALUATION_POSTGRES_CONTAINER", f"{project}-postgres-1"),
        os.environ.get("EVALUATION_NEO4J_CONTAINER", f"{project}-neo4j-1"),
    )
    if not project and not all(re.fullmatch(r"[a-f0-9]{64}", name) for name in names):
        raise ValueError("declare an isolated Compose project or exact container IDs")
    if any(not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}", name) for name in names):
        raise ValueError("invalid evaluation container identifiers")
    containers = inspect(names)
    if len(containers) != 2 or containers[0].identity == containers[1].identity:
        raise ValueError("evaluation requires two distinct owned containers")
    for name, endpoint, container, service, internal_port, images in zip(
        names,
        endpoints,
        containers,
        ("postgres", "neo4j"),
        (5432, 7687),
        (
            ("postgres:", "pgvector/pgvector:", "portfolio-assistant-postgres:"),
            ("neo4j:",),
        ),
        strict=True,
    ):
        _validate_service(name, container, service, images, project)
        _validate_ports(container, endpoint, internal_port)
