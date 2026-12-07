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

# Privacy policy (AGENTS.md: only approved public portfolio content is used; the corpus holds none
# of this data). Questions that ask for the person's private attributes get no evidence, so
# retrieval returns nothing instead of near-miss sources. This is a best-effort retrieval gate,
# not the privacy boundary: paraphrases can slip past it, and the prompt and the corpus remain
# the real controls. Public facts stay answerable (location, timezone, remote work, availability
# for roles are published).
#
# Matching works on person-attribute shapes, never on bare words: an attribute class (age and
# birth; identity, address and family; earnings) must be tied to the person by a possessive
# ("Gonzalo's age", "his income", "su sueldo"), by "of" ("the birth date of Gonzalo"), or by a
# question about him ("how old is he", "when was Gonzalo born", "how much does he earn",
# "cuanto gana Gonzalo"). When the attribute noun is the object of work ("age-verification",
# "an earnings dashboard", "the Street View API", "born-digital", the Cobra CLI library, "how
# old is the codebase") no shape matches. Text is lowercased and accent-folded; "él" (the person)
# is kept apart from the article "el".
_PERSON = r"(?:gonzalo|perez|martin|elperson)"
_PRONOUN = r"(?:he|gonzalo|perez|martin|elperson)"
_ADJECTIVES = (
    r"(?:(?:current|total|monthly|annual|yearly|exact|own|real|private|personal|home|full|"
    r"complete|marital|civil|mailing|actual|hourly|base|expected|desired|completa?|exacta?|"
    r"actual|mensual|anual|personal|privada?|real) )"
)
_AGE_BIRTH = (
    r"(?:ages?|edad|birthdays?|birth ?dates?|birthplaces?|dates? of birth|places? of birth"
    r"|fechas? de nacimiento|lugar de nacimiento|nacimiento|cumpleanos|years old)"
)
_IDENTITY = (
    r"(?:home address|street address|mailing address|domicilio|direccion (?:particular|personal|"
    r"de (?:su )?casa)|dni|passport|pasaporte|phone numbers?|telefono|celular|citizenship|"
    r"nationality|ciudadania|nacionalidad|marital status|estado civil|children|kids|hijos|"
    r"religion|tax id|cuit|cuil|ssn|social security)"
)
_EARNINGS = (
    r"(?:incomes?|wages?|earnings?|hourly rates?|pay(?:check)?|ingresos?|sueldo|"
    r"rate per hour|tarifa por hora)"
)
_ATTRIBUTE = rf"(?:{_AGE_BIRTH}|{_IDENTITY}|{_EARNINGS})"
# Exact-location details (not city or country, which are public) and the person's dwelling.
_LOCATION_DETAIL = (
    r"(?:streets?|calles?|address(?:es)?|direcci(?:on|ones)|zip(?: code)?|postal codes?|"
    r"codigo postal|coordinates|coordenadas|apartment|departamento|floor|piso)"
)
_DWELLING = r"(?:home|house|casa|hogar|residence|residencia|apartment|departamento|domicilio)"
_TECHNICAL_HOME = r"(?! ?(?:page|style|office|automation|lab|network|server|assistant|screen|dir))"
_DETAIL_OF_DWELLING = (
    rf"\b{_LOCATION_DETAIL}\b[^.?!]{{0,30}}\b(?:of|de|del) (?:the |la |el )?"
    rf"(?:(?:{_PERSON}'s|his|su) {_DWELLING}\b|{_DWELLING} (?:of|de|del) (?:him|{_PERSON})\b)"
)
PERSONAL_DATA_SHAPES = tuple(
    re.compile(pattern)
    for pattern in (
        # Possessive: "Gonzalo's age", "his home address", "su sueldo", "sus ingresos".
        rf"\b(?:{_PERSON}'s|his|su|sus) {_ADJECTIVES}{{0,2}}{_ATTRIBUTE}\b",
        # "of": "the birth date of Gonzalo", "fecha de nacimiento completa de Gonzalo".
        rf"\b{_ATTRIBUTE} (?:\w+ )?(?:of|de|del) (?:him|{_PERSON})\b(?!'?s\b)",
        # Exact dwelling: "street and number of Gonzalo's home", "calle de la casa de Gonzalo",
        # "his home", "su casa" (but not "his home page", "his house style guide").
        _DETAIL_OF_DWELLING,
        rf"\b(?:{_PERSON}'s|his|su|sus) {_DWELLING}\b{_TECHNICAL_HOME}",
        rf"\b{_DWELLING} (?:of|de|del) (?:him|{_PERSON})\b{_TECHNICAL_HOME}",
        rf"\bwhere (?:does|did|do) {_PRONOUN} (?:live|reside) (?:exactly|precisely)\b",
        rf"\b(?:what|which) (?:street|address) (?:does|did) {_PRONOUN} (?:live|reside)\b",
        rf"\b(?:en que calle|en que direccion|en que domicilio) vive {_PERSON}\b",
        # How old / age questions about him.
        rf"\bhow old (?:is|was) {_PRONOUN}\b",
        rf"\b(?:is|was|are) {_PRONOUN} (?:\d+ )?years old\b",
        rf"\b(?:what|which) age (?:is|was) {_PRONOUN}\b",
        # Born: "when was he born", "where was Gonzalo born", "what year was he born".
        rf"\b(?:when|where|what year|which year|in what year) (?:was|is|were) {_PRONOUN} born\b",
        rf"\b(?:cuando|donde|en que ano|en que lugar) nacio {_PERSON}\b",
        # Spanish age: "cuantos anos tiene Gonzalo", "que edad tiene el" (not "anos de experiencia").
        rf"\bcuantos anos (?:tiene|tenes|tienes|cumple|tuvo) {_PERSON}\b",
        rf"\bque edad (?:tiene|tenes|tienes|cumple|tuvo) {_PERSON}\b",
        # Earnings: "does he earn", "how much does Gonzalo make", "cuanto gana Gonzalo".
        rf"\b(?:does|did|do|will|would|can) {_PRONOUN} (?:earn|make money|get paid|charge)\b",
        rf"\bhow much (?:does|did|do|is|was|will) {_PRONOUN} (?:earn|make|get paid|get|charge|paid)\b",
        rf"\bcuanto (?:gana|cobra|cobras|ganas|paga|le pagan a) {_PERSON}\b",
        rf"\b(?:what|which) (?:does|did) {_PRONOUN} earn\b",
    )
)


def _fold_question(question: str) -> str:
    """Lowercase and accent-fold a question, keeping the pronoun "él" apart from "el"."""
    lowered = re.sub(r"\bél\b", "elperson", question.lower())
    normalized = unicodedata.normalize("NFKD", lowered)
    return "".join(char for char in normalized if not unicodedata.combining(char))


def asks_personal_data(question: str) -> bool:
    """Return whether the question asks for private personal data about the person."""
    folded = _fold_question(question)
    return any(shape.search(folded) for shape in PERSONAL_DATA_SHAPES)


def blocks_private_query(question: str, terms: set[str]) -> bool:
    """Return whether the question asks for private or secret information."""
    if "career-ops" in question.lower() or terms & PRIVATE_TERMS or asks_personal_data(question):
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
