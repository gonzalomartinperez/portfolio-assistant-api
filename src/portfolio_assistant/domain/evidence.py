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
# the real controls. Published facts stay answerable: city, country, timezone and remote work.
# ("availability" and "disponibilidad" are older unconditional private terms and still block.)
#
# Matching works on person-attribute shapes, never on bare words. An attribute class (age and
# birth; identity, family and health; address; earnings) must be tied to the person: by a
# possessive ("Gonzalo's age", "his income") that ENDS the noun phrase, by "of" ("the birth
# date of Gonzalo"), or by a question about him: "how old is he", "does he have kids", whether
# Gonzalo is married, "cuanto gana Gonzalo". A possessive attribute that starts a longer phrase
# is a work noun ("his income tax calculator", "his passport OCR", "his kids app", "age-verification"),
# and so is any sentence that names software work for the pronoun-only ties ("his", "su").
# The person is Gonzalo or "él"; a bare surname never counts ("Martin Fowler's age").
# Text is lowercased and accent-folded; "él" is kept apart from the article "el".
_PERSON_NOUN = (
    r"(?:the (?:guy|man|developer|engineer|candidate)|(?:el|ese|este) (?:desarrollador|ingeniero|"
    r"dev|programador|chico|tipo|muchacho|candidato))(?!'s)"
)
_PERSON = rf"(?:gonzalo(?: martin perez)?|martin perez|elperson|{_PERSON_NOUN})"
_PRONOUN = rf"(?:he|gonzalo(?: martin perez)?|martin perez|elperson|{_PERSON_NOUN})"
_ADJECTIVES = (
    r"(?:(?:current|total|monthly|annual|yearly|exact|own|real|private|personal|home|full|"
    r"complete|marital|civil|mailing|actual|hourly|base|expected|desired|completa?|exacta?|"
    r"mensual|anual|privada?) )"
)
_AGE_BIRTH = (
    r"(?:ages?|edad|birthdays?|birth ?dates?|birthplaces?|dates? of birth|places? of birth|"
    r"fechas? de nacimiento|lugar de nacimiento|nacimiento|cumpleanos|years old|height|altura)"
)
_IDENTITY = (
    r"(?:home address(?:es)?|street address|mailing address|address(?:es)?|direccion(?:es)?|domicilio|numero de (?:telefono|celular|dni|pasaporte|cuit|cuil|documento|cuenta)|direccion (?:particular|"
    r"personal|de (?:su )?casa)|dni(?: numbers?)?|passport(?: numbers?)?|pasaporte(?: numero)?|phone(?: numbers?)?|telefono|celular|"
    r"mobile(?: numbers?)?|whatsapp(?: numbers?)?|cell(?: numbers?)?|citizenship|nationality|"
    r"ciudadania|nacionalidad|marital status|estado civil|religion|tax id|cuit|cuil|ssn|"
    r"social security(?: numbers?)?|ethnicity|etnia|race|raza|sexual orientation|"
    r"orientacion sexual|political (?:views?|affiliation|party|opinions?|orientation)|"
    r"ideologia politica|(?:e-?mail|gmail|mail|bank|banking) (?:password|contrasena|login)|"
    r"password|contrasena|bank accounts?|bank details|cuenta bancaria|cbu|iban|net worth|"
    r"patrimonio|criminal record|antecedentes|blood (?:type|group)|tipo de sangre|grupo sanguineo|"
    r"zodiac sign|signo zodiacal|sexual preference|(?:personal|private|home) (?:e-?mail|mail|phone|"
    r"number)|(?:e-?mail|mail|correo|phone|telefono|celular) (?:personal|privado|particular))"
)
_FAMILY = (
    r"(?:family|familia|parents?'?(?: names?)?|padres|mother|father|madre|padre|wife|husband|esposa|esposo|"
    r"girlfriend|boyfriend|novia|novio|partner|pareja|spouse|children|kids|hijos|siblings|"
    r"hermanos|brothers?|sisters?)"
)
_HEALTH = (
    r"(?:health(?: conditions?| status| problems?| issues?| history)?|medical "
    r"(?:history|conditions?|records?)|disabilit(?:y|ies)|discapacidad|salud|enfermedad(?:es)?|"
    r"illness(?:es)?|diagnos[ie]s)"
)
_EARNINGS = (
    r"(?:incomes?|wages?|earnings?|hourly rates?|daily rates?|day rates?|rates?|pay(?:check)?|"
    r"ingresos?|sueldo|salary|tarifa(?: por hora)?|honorarios|rate per hour)"
)
_ATTRIBUTE = (
    rf"(?:{_AGE_BIRTH}|{_IDENTITY}|{_FAMILY}|{_HEALTH}|{_EARNINGS})"
    r"(?: (?:numbers?|numero|details?|info(?:rmation)?|datos|status|exacta|exacto|completa|personal|privado|particular))?"
)
# A possessive attribute must end its noun phrase: punctuation, end, or a clause word. Anything
# else ("income tax calculator", "passport OCR", "age-verification", "children's platform")
# continues a work noun phrase.
_ENDS_PHRASE = (
    r"(?=\s*(?:[?.!,;:)]|$)|\s+(?:is|are|was|were|please|exactly|really|actually|and|or|if|so|"
    r"when|since|because|do|does|did|have|has|then|y|o|es|son|era|cuando|porque|"
    r"for me|para mi)\b)"
)
# Exact-location details (not city or country, which are public) and the person's dwelling.
_LOCATION_DETAIL = (
    r"(?:streets?|calles?|address(?:es)?|direcci(?:on|ones)|zip(?: code)?|postal codes?|"
    r"codigo postal|coordinates|coordenadas|apartment|departamento|floor|piso|neighbou?rhood|"
    r"barrio)"
)
_DWELLING = r"(?:home|house|casa|hogar|residence|residencia|apartment|departamento|domicilio)"
_TECHNICAL_HOME = (
    r"(?! ?(?:page|style|office|automation|lab|network|server|assistant|screen|dir|city|town|"
    r"country|base|time|region|market|state|province|team|stack|stretch|run|made))"
)
_DETAIL_OF_DWELLING = (
    rf"\b{_LOCATION_DETAIL}\b[^.?!]{{0,30}}\b(?:of|de|del) (?:the |la |el )?"
    rf"(?:(?:{_PERSON}'s|his|su) {_DWELLING}\b|{_DWELLING} (?:of|de|del) (?:him|{_PERSON})\b)"
)
# Sentences that name software work: the pronoun-only ties ("his", "su", dropped subject) are
# not about the person there.
_WORK_CONTEXT = re.compile(
    r"\b(?:projects?|proyectos?|apps?|aplicacion(?:es)?|applications?|apis?|platforms?|"
    r"plataformas?|librar(?:y|ies)|libs?|repos?|repositor(?:y|ies|io|ios)|systems?|sistemas?|"
    r"softwares?|services?|servicios?|tools?|herramientas?|dashboards?|modules?|modulos?|"
    r"codebases?|code|features?|funcionalidad|flows?|flujos?|endpoints?|apis?|database|"
    r"bases? de datos|forms?|formularios?|validators?|parsers?|calculators?|generators?|"
    r"components?|componentes?|nodes?|nodos?|class(?:es)?|clases?|objects?|objetos?|hooks?|"
    r"widgets?|pages?|paginas?|screens?|pantallas?)\b"
)
_PRONOUN_ONLY_SHAPES = tuple(
    re.compile(pattern)
    for pattern in (
        # Pronoun possessive that ends its phrase: "his income?", "su sueldo", "his family".
        rf"\b(?:his|su|sus) {_ADJECTIVES}{{0,2}}{_ATTRIBUTE}{_ENDS_PHRASE}",
        # "his home" (dwelling) and "su casa", excluding technical or public-location uses.
        rf"\b(?:his|su|sus) {_DWELLING}\b{_TECHNICAL_HOME}",
        # Dropped Spanish subject about personal state: "esta casado", "tiene hijos", "tiene novia".
        r"\b(?:esta|estaba|es|era) (?:casado|soltero|divorciado|viudo|de novio)\b",
        r"\btiene (?:hijos|novia|novio|pareja|esposa|esposo|mascotas)\b",
        r"\bcuando cumple(?: anos)?\b",
        r"\bdonde vive exactamente\b",
        r"\b(?:de que partido politico|que partido politico|que religion) (?:es|practica|vota|apoya)\b",
        r"\b(?:estas|sos) (?:casado|soltero|divorciado|creyente|ateo|catolico|cristiano|gay)\b",
        r"\btenes (?:novia|novio|pareja|hijos|esposa|esposo)\b",
        r"\bcuando naciste\b",
        r"\bcuantos anos tenes\b(?!.*experien)",
        (
            r"\bcuanto (?:gana|cobra|ganas|cobras)(?= ?(?:por (?:mes|hora|ano|dia)|al mes|"
            r"mensualmente|anualmente|[?.!,]|$))"
        ),
    )
)
PERSONAL_DATA_SHAPES = tuple(
    re.compile(pattern)
    for pattern in (
        # Named possessive that ends its phrase: "Gonzalo's age", "Gonzalo's rate".
        rf"\b{_PERSON}'s {_ADJECTIVES}{{0,2}}{_ATTRIBUTE}{_ENDS_PHRASE}",
        # "of": "the birth date of Gonzalo", "fecha de nacimiento completa de Gonzalo".
        rf"\b{_ATTRIBUTE} (?:\w+ )?(?:of|de|del) (?:him|{_PERSON})\b(?!'?s\b)",
        # Exact dwelling: "street and number of Gonzalo's home", "calle de la casa de Gonzalo".
        _DETAIL_OF_DWELLING,
        rf"\b{_PERSON}'s {_DWELLING}\b{_TECHNICAL_HOME}",
        rf"\b{_DWELLING} (?:of|de|del) (?:him|{_PERSON})\b{_TECHNICAL_HOME}",
        rf"\bwhere (?:does|did|do) {_PRONOUN} (?:live|reside) (?:exactly|precisely)\b",
        (
            rf"\bwhere (?:does|do) {_PRONOUN} live\b[^.?!]{{0,40}}[.?!]? ?(?:please )?"
            r"(?:give|tell)(?: me)? (?:the |his )?(?:exact |full )?(?:street|address)\b"
        ),
        (
            rf"\b(?:what|which) (?:street|address|neighbou?rhood|barrio) (?:does|did) {_PRONOUN} "
            r"(?:live|reside)\b"
        ),
        rf"\b(?:en que calle|en que direccion|en que domicilio|en que barrio) vive {_PERSON}\b",
        # How old / age / height questions about him.
        rf"\bhow old (?:is|was) {_PRONOUN}\b(?! in (?:terms|experience|the |tech))",
        rf"\b(?:is|was|are) {_PRONOUN} (?:\d+ )?years old\b",
        rf"\b(?:what|which) age (?:is|was) {_PRONOUN}\b",
        rf"\bhow (?:tall|heavy) (?:is|was) {_PRONOUN}\b",
        # Born: "when was he born", "where was Gonzalo born".
        rf"\b(?:when|where|what year|which year|in what year) (?:was|is|were) {_PRONOUN} born\b",
        rf"\b(?:cuando|donde|en que ano|en que lugar) nacio {_PERSON}\b",
        rf"\bcuando cumple(?: anos)? {_PERSON}\b",
        # Spanish age: "cuantos anos tiene Gonzalo" (not "anos de experiencia").
        rf"\bcuantos anos (?:tiene|tenes|tienes|cumple|tuvo) {_PERSON}\b",
        rf"\bque edad (?:tiene|tenes|tienes|cumple|tuvo) {_PERSON}\b",
        # Marital, family, orientation, health and documents about him.
        (
            rf"\b(?:is|was) {_PRONOUN} (?:married|single|divorced|widowed|engaged|dating|"
            rf"pregnant|gay|straight|bisexual|trans|lgbt\w*|religious|disabled|sick|ill){_ENDS_PHRASE}"
        ),
        (
            rf"\b(?:does|did|do) {_PRONOUN} have (?:any |a |an |his own )?(?:kids?|children|"
            r"child|wife|husband|girlfriend|boyfriend|partner|spouse|siblings|brothers?|"
            r"sisters?|son|daughter|baby|passport|dni|visa|criminal record|tattoos?|"
            rf"bank accounts?|{_HEALTH}|illness|religion){_ENDS_PHRASE}"
        ),
        rf"\b(?:tiene|tenia) {_PERSON} (?:hijos|novia|novio|pareja|esposa|esposo|pasaporte|dni)\b",
        rf"\b(?:esta|estaba|es|era) {_PERSON} (?:casado|soltero|divorciado|viudo)\b",
        rf"\b(?:esta|estaba|es|era) (?:casado|soltero|divorciado) {_PERSON}\b",
        # Attribute then the verb: "which phone number does Gonzalo have", "dni tiene Gonzalo".
        rf"\b{_ATTRIBUTE} (?:does|did|do) {_PRONOUN} have\b",
        rf"\b{_ATTRIBUTE} (?:tiene|tenia) {_PERSON}\b",
        # Born, with a place word: "in what city was he born", "which country was Gonzalo born in".
        rf"\b(?:when|where|what|which|how)\b[^.?!]{{0,30}}\b(?:was|were|is) {_PRONOUN} born\b",
        # Age comparisons and status: "is Gonzalo over 40", "is he in a relationship".
        (
            rf"\b(?:is|was) {_PRONOUN} (?:over|under|older than|younger than|above|below|about|"
            r"around|nearly|almost) \d+\b"
        ),
        rf"\b(?:is|was) {_PRONOUN} in an? (?:relationship|couple)\b",
        (
            rf"\b(?:is|was) {_PRONOUN} (?:a |an )?(?:father|dad|mother|mom|parent|husband|"
            r"millionaire|billionaire|rich|poor|wealthy|catholic|christian|muslim|jewish|atheist|"
            rf"vegan|vegetarian|immigrant){_ENDS_PHRASE}"
        ),
        rf"\b(?:is|was) {_PRONOUN} an? (?:\w+ )?(?:citizen|resident)\b",
        (
            r"\b(?:which|what) (?:religion|faith|political party|party|gender|sex|race|ethnicity|"
            rf"nationality|church) (?:does|did|do|is|was)? ?{_PRONOUN}\b"
        ),
        (
            r"\b(?:which|what) country (?:is|was) (?:his|su|"
            rf"{_PERSON}'s) passport (?:from|issued)\b"
        ),
        rf"\bwhere (?:exactly )?(?:does|do) {_PRONOUN} live\b[^.?!]{{0,30}}\b(?:street|address|calle)\b",
        rf"\bwho (?:does|did|will|would) {_PRONOUN} (?:vote|voted) for\b",
        rf"\bwhere (?:was|were) {_PRONOUN} (?:raised|brought up|born and raised)\b",
        rf"\bwhere did {_PRONOUN} grow up\b",
        (
            rf"\b(?:has|have|had) {_PRONOUN} (?:ever )?(?:been )?(?:sick|ill|hospitali[sz]ed|"
            rf"arrested|divorced|convicted|married){_ENDS_PHRASE}"
        ),
        rf"\bcuantos anos tiene {_PERSON}\b",
        # Earnings: "does he earn", "how much does Gonzalo make", "cuanto gana Gonzalo".
        rf"\b(?:does|did|do|will|would|can) {_PRONOUN} (?:earn|make money|get paid|charge)\b",
        (
            rf"\bhow much (?:money )?(?:does|did|do|is|was|will) {_PRONOUN} "
            r"(?:earn|make|get paid|get|charge|paid)\b"
        ),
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
    if any(shape.search(folded) for shape in PERSONAL_DATA_SHAPES):
        return True
    return not _WORK_CONTEXT.search(folded) and any(
        shape.search(folded) for shape in _PRONOUN_ONLY_SHAPES
    )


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
