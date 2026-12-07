"""Strict optional portfolio projection: approved facts, not executable source content."""

import re
from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from portfolio_assistant.domain.graph import Fact
from portfolio_assistant.domain.portfolio_paths import PROFILE_PATH_PATTERN


class PublicText(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    en: str = Field(min_length=1, max_length=8000)
    es: str = Field(min_length=1, max_length=8000)


class PublicMetric(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    value: str = Field(min_length=1, max_length=100)
    unit: str = Field(min_length=1, max_length=100)
    qualifier: PublicText
    baseline: PublicText | None = None


class PublicFact(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
    subject: PublicText
    topic: Literal["profile", "experience", "projects", "education", "achievement", "personal"]
    text: PublicText
    verified_on: date
    source_path: str = Field(pattern=PROFILE_PATH_PATTERN)
    start_line: int = Field(ge=1, le=10000)
    end_line: int = Field(ge=1, le=10000)
    technologies: list[str] = Field(default_factory=list, max_length=30)
    attribution: Literal["personal", "team", "context"]
    metric: PublicMetric | None = None

    @model_validator(mode="after")
    def valid_span(self) -> Self:
        """Validate the fact's size bound, source span order and technology labels."""
        if len(self.model_dump_json().encode("utf-8")) > 7000:
            raise ValueError("public fact exceeds embedding input bound")
        if self.end_line < self.start_line:
            raise ValueError("invalid source span")
        if any(
            not re.fullmatch(r"[\w .+#/-]{1,80}", technology) for technology in self.technologies
        ):
            raise ValueError("invalid technology label")
        return self


class PersonalProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    city: str = Field(min_length=1, max_length=100)
    country: str = Field(min_length=1, max_length=100)
    nationality: PublicText | None = None
    age: int | None = Field(default=None, ge=18, le=120)
    age_as_of: date | None = None

    @model_validator(mode="after")
    def age_is_dated(self) -> Self:
        """Require age and age_as_of to be given together."""
        if (self.age is None) != (self.age_as_of is None):
            raise ValueError("age requires its reference date")
        return self


class PublicProjection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    schema_version: Literal["1"]
    facts: list[PublicFact] = Field(min_length=1, max_length=300)
    personal: PersonalProfile | None = None

    @model_validator(mode="after")
    def unique_facts(self) -> Self:
        """Reject duplicate fact ids."""
        if len({fact.id for fact in self.facts}) != len(self.facts):
            raise ValueError("duplicate public fact identity")
        return self


def graph_facts(projection: PublicProjection, documents: dict[str, str]) -> dict[str, list[Fact]]:
    """Map each fact to graph facts keyed by source path, with one USES edge per technology.

    Raises:
        ValueError: If a fact does not reference a span of an approved document.
    """
    result: dict[str, list[Fact]] = {}
    for fact in projection.facts:
        source = documents.get(fact.source_path)
        if source is None or fact.end_line > len(source.splitlines()):
            raise ValueError("public fact must reference a committed approved span")
        kind = {
            "projects": "Project",
            "experience": "Role",
            "education": "Education",
        }.get(fact.topic, "Person")
        edges = [
            Fact(
                kind,
                fact.subject.en,
                "CONTRIBUTED" if fact.attribution == "personal" else "DOCUMENTED_IN",
                "Contribution" if fact.attribution == "personal" else "PublicFact",
                fact.text.en,
                fact.start_line,
                fact.end_line,
            )
        ]
        edges.extend(
            Fact(
                kind,
                fact.subject.en,
                "USES",
                "Technology",
                technology,
                fact.start_line,
                fact.end_line,
            )
            for technology in fact.technologies
        )
        result.setdefault(fact.source_path, []).extend(edges)
    return result
