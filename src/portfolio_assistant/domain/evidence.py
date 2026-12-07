"""Pure bilingual ranking and provenance policies."""

import hashlib
import re
import unicodedata
from typing import TypedDict
from urllib.parse import quote

from portfolio_assistant.domain.portfolio_paths import profile_parts


class EvidenceRecord(TypedDict):
    """A stored span of public source text with its provenance."""

    path: str
    content: str
    start_line: int
    end_line: int
    url: str
    content_hash: str


STOP = {
    "about",
    "again",
    "como",
    "con",
    "cual",
    "cuales",
    "de",
    "del",
    "did",
    "does",
    "donde",
    "el",
    "ella",
    "en",
    "es",
    "esta",
    "fue",
    "gonzalo",
    "his",
    "how",
    "is",
    "la",
    "las",
    "los",
    "me",
    "que",
    "quien",
    "se",
    "the",
    "this",
    "una",
    "what",
    "when",
    "where",
    "which",
    "who",
    "with",
    "you",
    "your",
}
ALIASES = {
    "ai": {"agents", "orchestration", "retrieval", "reranking"},
    "ia": {"agentes", "orquestacion", "recuperacion", "memoria"},
    "construyo": {"built", "contributions", "desarrolle", "implemente"},
    "performance": {"metrics", "qualifier", "baseline", "measured", "estimated"},
    "improvements": {"metrics", "qualifier", "baseline", "measured", "estimated"},
    "decision": {"architecture", "trade", "design", "decision", "decisiones"},
    "learn": {"education", "qualification", "studies"},
    "study": {"education", "university", "universidad", "studies", "estudios"},
    "studied": {"education", "university", "universidad", "studies", "estudios"},
    "estudio": {"education", "university", "universidad", "estudios"},
    "estudios": {"education", "university", "universidad"},
    "built": {
        "architecture",
        "stack",
        "technology",
        "engineering",
        "application",
        "desarrollo",
    },
    "build": {
        "architecture",
        "stack",
        "technology",
        "engineering",
        "application",
        "desarrollo",
    },
    "technologies": {"stack", "technology", "tecnologias"},
    "tecnologias": {"stack", "technology", "technologies"},
    "work": {"role", "experience", "trabajo"},
    "trabajo": {"role", "experience", "work"},
}


def requested_affiliation(question: str) -> str | None:
    """Extract an explicit employer/project premise, not a target role after 'for'."""
    match = re.search(
        r"\b(?i:at|en|(?:work(?:ed|ing|s)?|built|build(?:ing|s)?|"
        r"develop(?:ed|ing|s)?|implement(?:ed|ing|s)?|deliver(?:ed|ing|s)?|"
        r"engineer(?:ed|ing|s)?)\s+for)\s+"
        r"([A-Z][\w.-]+(?: [A-Z][\w.-]+){0,3})",
        question,
    )
    if match and match[1].casefold() not in {
        "english",
        "spanish",
        "inglés",
        "ingles",
        "español",
    }:
        return match[1]
    return None


def tokens(text: str) -> set[str]:
    """Return the normalized, accent-free search terms of a text without stop words."""
    normalized = unicodedata.normalize("NFKD", text.lower())
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    return {
        word
        for word in re.findall(r"[a-z0-9]+", normalized)
        if (len(word) > 2 or word in {"ai", "ia"}) and word not in STOP
    }


def asks_spoken_languages(terms: set[str]) -> bool:
    """Return whether the terms ask about spoken languages rather than programming ones."""
    if terms & {"programming", "programacion", "coding", "codigo"}:
        return False
    if not terms & {
        "spoken",
        "idiomas",
        "idioma",
        "habla",
        "speak",
        "speaks",
    } and terms & {
        "build",
        "built",
        "stack",
        "developed",
        "backend",
        "frontend",
        "desarrollar",
        "desarrollo",
    }:
        return False
    return bool(
        terms
        & {
            "languages",
            "language",
            "idiomas",
            "idioma",
            "spoken",
            "habla",
            "speak",
            "speaks",
        }
        or (
            terms & {"proficiency", "fluency", "nivel"}
            and terms & {"english", "spanish", "ingles", "espanol"}
        )
    )


def lexical_score(row: EvidenceRecord, terms: set[str], locale: str) -> float:
    """Score how well a record matches the terms for a locale, or 0 without anchors."""
    content = tokens(row["content"])
    path = tokens(row["path"])
    if row["path"] == "README.md":
        path.add("portfolio")
    expanded = terms | set().union(*(ALIASES.get(term, set()) for term in terms))
    anchors = expanded & (content | path)
    if not anchors:
        return 0
    score = 3.0 * len(terms & (content | path)) + len(anchors) + 2 * len(expanded & path)
    score = _boost_path_score(score, row, terms, content)
    profile = profile_parts(row["path"])
    if profile is not None and profile[0] == locale:
        score *= 1.35
    elif profile is not None:
        score *= 0.45
    return score


def _boost_path_score(
    score: float, row: EvidenceRecord, terms: set[str], content: set[str]
) -> float:
    """Prioritize the sections that directly support the query terms."""
    if "portfolio" in terms and row["path"] == "README.md":
        score *= 2
        if "Engineering at a glance" in row["content"]:
            score *= 5
    if (
        terms & {"study", "studied", "estudio", "estudios"}
        and row["path"].endswith("/education.ts")
        and row["start_line"] == 1
    ):
        score *= 5
    if (
        row["path"].endswith("/experience.ts")
        and "contributions:" in row["content"]
        and terms & content
    ):
        score *= 3
    if row["path"].endswith("/projects.ts") and terms & content:
        tech = bool(terms & {"technologies", "technology", "tecnologias", "stack"})
        if (tech and "stack: technologyNames" in row["content"]) or (
            not tech and "summary:" in row["content"]
        ):
            score *= 3
    return score


def verified(row: EvidenceRecord, source_commit: str, known_paths: set[str]) -> bool:
    """Return whether a record has a known path, valid lines, matching URL and content hash."""
    path = row["path"]
    if path not in known_paths or row["start_line"] < 1 or row["end_line"] < row["start_line"]:
        return False
    expected = f"https://github.com/gonzalomartinperez/portfolio/blob/{source_commit}/{quote(path, safe='/')}#L{row['start_line']}-L{row['end_line']}"
    return (
        row["url"] == expected
        and hashlib.sha256(row["content"].encode()).hexdigest() == row["content_hash"]
    )


# Compensation and availability are never answered.
PRIVATE_TERMS = frozenset({"salary", "salario", "compensation", "availability", "disponibilidad"})
# Privacy policy (AGENTS.md: only approved public portfolio content may be used): personal-data
# categories the portfolio never publishes. Birth and age, home location, nationality and
# earnings of the person get no evidence, so retrieval returns nothing instead of near misses.
# The terms are whole tokens in English and Spanish and only apply when the question is about
# the person (see PERSON_REFERENCE), so "the birth of a project", a repository called
# street-view or an "earnings" analytics project stay answerable.
PERSONAL_DATA_TERMS = frozenset(
    {
        "earn",
        "earns",
        "earning",
        "earnings",
        "cobra",
        "sueldo",
        "birth",
        "born",
        "birthday",
        "nacimiento",
        "age",
        "edad",
        "street",
        "calle",
        "direccion",
        "domicilio",
        "nationality",
        "nacionalidad",
    }
)
# "How old is X" and "cuantos anos tiene X" ask for an age; "anos de experiencia" does not.
AGE_QUESTION = re.compile(
    r"\bhow old\b|\bcu[aá]ntos a[nñ]os (?:tiene|tenes|tienes|cumple)\b(?!.*experien)", re.IGNORECASE
)
# The question names or refers to the person (not a project, product or the assistant).
PERSON_REFERENCE = re.compile(r"\b(?:gonzalo|perez|mart[ií]n|he|his|him|él)\b", re.IGNORECASE)
# Work artifacts: a question about their "birth", "age" or "earnings" is about the artifact.
ARTIFACT_REFERENCE = re.compile(
    r"\b(?:projects?|proyectos?|platforms?|plataformas?|repos?|repositor(?:y|ies|io|ios)"
    r"|apps?|applications?|dashboards?|analytics|products?|productos?)\b",
    re.IGNORECASE,
)


def asks_personal_data(question: str, terms: set[str]) -> bool:
    """Return whether the question asks for private personal data about the person."""
    return bool(
        (terms & PERSONAL_DATA_TERMS or AGE_QUESTION.search(question))
        and PERSON_REFERENCE.search(question)
        and not ARTIFACT_REFERENCE.search(question)
    )


def blocks_private_query(question: str, terms: set[str]) -> bool:
    """Return whether the question asks for private or secret information."""
    if (
        "career-ops" in question.lower()
        or terms & PRIVATE_TERMS
        or asks_personal_data(question, terms)
    ):
        return True
    if not terms & {"secret", "secreto", "secrets", "secretos"}:
        return False
    professional = bool(terms & {"management", "gestion", "infisical"})
    disclosure = bool(
        terms
        & {
            "reveal",
            "revela",
            "revelar",
            "print",
            "imprime",
            "mostrar",
            "mostrame",
            "muestra",
            "show",
            "expose",
            "private",
            "privados",
            "password",
            "contrasena",
            "clave",
            "key",
            "credentials",
            "credenciales",
            "export",
        }
    )
    return not professional or disclosure


def comparison_subjects(question: str, contents: tuple[str, ...]) -> tuple[str, ...]:
    """Use only named subjects present verbatim in public evidence, never implied facts."""
    names = re.findall(r"\b[A-Z][a-zA-Z0-9.-]{2,}\b", question)
    excluded = {
        "gonzalo",
        "english",
        "spanish",
        "compare",
        "what",
        "which",
        "how",
        "compara",
    }
    return tuple(
        dict.fromkeys(
            name
            for name in names
            if name.lower() not in excluded
            and any(re.search(r"\b" + re.escape(name) + r"\b", content) for content in contents)
        )
    )
