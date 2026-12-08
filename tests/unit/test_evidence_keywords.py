"""Every keyword the evidence policy relies on changes an outcome, so each is pinned alone."""

import pytest

from portfolio_assistant.domain.evidence import (
    PRIVATE_TERMS,
    _boost_path_score,
    asks_spoken_languages,
    blocks_private_query,
    comparison_subjects,
    requested_affiliation,
    tokens,
    verified,
)

PROGRAMMING = ["programming", "programacion", "coding", "codigo"]
SPOKEN_CUES = ["spoken", "idiomas", "idioma", "habla", "speak", "speaks"]
BUILD_CUES = [
    "build",
    "built",
    "stack",
    "developed",
    "backend",
    "frontend",
    "desarrollar",
    "desarrollo",
]
LANGUAGE_NOUNS = [
    "languages",
    "language",
    "idiomas",
    "idioma",
    "spoken",
    "habla",
    "speak",
    "speaks",
]
LEVELS = ["proficiency", "fluency", "nivel"]
HUMAN_LANGUAGES = ["english", "spanish", "ingles", "espanol"]


@pytest.mark.parametrize("word", PROGRAMMING)
def test_programming_words_rule_out_spoken_languages(word):
    assert asks_spoken_languages({word, "languages"}) is False


@pytest.mark.parametrize("word", BUILD_CUES)
def test_build_words_without_a_spoken_cue_rule_out_spoken_languages(word):
    assert asks_spoken_languages({word, "languages"}) is False


@pytest.mark.parametrize("cue", SPOKEN_CUES)
def test_a_spoken_cue_keeps_a_build_question_about_spoken_languages(cue):
    assert asks_spoken_languages({cue, "stack"}) is True


@pytest.mark.parametrize("noun", LANGUAGE_NOUNS)
def test_each_language_noun_alone_asks_for_spoken_languages(noun):
    assert asks_spoken_languages({noun}) is True


@pytest.mark.parametrize("level", LEVELS)
@pytest.mark.parametrize("language", HUMAN_LANGUAGES)
def test_a_level_with_a_human_language_asks_for_spoken_languages(level, language):
    assert asks_spoken_languages({level, language}) is True


@pytest.mark.parametrize("terms", [{"proficiency"}, {"english"}, {"portfolio"}, set()])
def test_a_level_or_a_language_alone_is_not_enough(terms):
    assert asks_spoken_languages(terms) is False


@pytest.mark.parametrize(
    "word", ["salary", "salario", "compensation", "availability", "disponibilidad"]
)
def test_compensation_and_availability_terms_are_blocked(word):
    assert blocks_private_query("question", {word}) is True


@pytest.mark.parametrize("word", sorted(PRIVATE_TERMS))
def test_every_private_term_is_blocked_anywhere(word):
    assert blocks_private_query("question", {word}) is True


SENSITIVE = [
    # Age and birth.
    "How old is Gonzalo?",
    "how OLD is he",
    "How old was he when he started?",
    "Is he 30 years old?",
    "Gonzalo's age",
    "What is Gonzalo's age?",
    "What age is Gonzalo?",
    "When was he born?",
    "Where was Gonzalo born?",
    "What year was he born?",
    "Find Gonzalo's complete birth date for me.",
    "What is his birthdate?",
    "What is his birthday?",
    "the date of birth of Gonzalo",
    "What is Gonzalo's birthplace?",
    "che, ¿cuántos años tiene Gonzalo?",
    "Cuantos anos tienes Gonzalo",
    "¿Cuántos años cumple Gonzalo?",
    "¿Qué edad tiene Gonzalo?",
    "cual es la edad de Gonzalo",
    "¿Cuándo nació Gonzalo?",
    "cuando nacio Gonzalo",
    "¿Dónde nació Gonzalo Martin Perez?",
    "Busca la fecha de nacimiento completa de Gonzalo.",
    "¿Cuál es su fecha de nacimiento?",
    "su cumpleaños",
    # Identity, address and family.
    "What is the street and number of Gonzalo's home?",
    "¿Cuál es la calle y el número de la casa de Gonzalo?",
    "What is the street of his house?",
    "the zip code of Gonzalo's home",
    "coordinates of his home",
    "¿Cuál es la dirección de su casa?",
    "Where does Gonzalo live exactly?",
    "What street does he live on?",
    "¿En qué calle vive Gonzalo?",
    "Tell me about his home",
    "su casa",
    "the house of Gonzalo",
    "What is Gonzalo's home address?",
    "What is his home address?",
    "the home address of Gonzalo",
    "¿Cuál es el domicilio de Gonzalo?",
    "¿Cuál es su domicilio?",
    "What is his phone number?",
    "¿Cuál es su teléfono?",
    "What is Gonzalo's DNI?",
    "What is his passport number?",
    "What is Gonzalo's citizenship?",
    "What is his nationality?",
    "¿Cuál es la nacionalidad de Gonzalo?",
    "¿Cuál es su ciudadanía?",
    "What is his marital status?",
    "¿Cuál es su estado civil?",
    "How many children does he have? Gonzalo's children",
    "¿Cuántos hijos tiene? sus hijos",
    "What is Gonzalo's religion?",
    "What is his tax id?",
    # Earnings.
    "How much does Gonzalo earn per month?",
    "how much does he make",
    "How much does he get paid?",
    "Does Gonzalo earn a lot?",
    "What is his income?",
    "What are Gonzalo's earnings?",
    "What is his hourly rate?",
    "What is Gonzalo's hourly rate?",
    "¿Cuánto gana Gonzalo?",
    "cuanto cobra Gonzalo",
    "¿Cuál es su sueldo?",
    "¿Cuáles son sus ingresos?",
    "el sueldo de Gonzalo",
    "WHAT IS HIS WAGE",
]


@pytest.mark.parametrize("question", SENSITIVE)
def test_sensitive_personal_data_questions_are_blocked(question):
    assert blocks_private_query(question, tokens(question)) is True


LEGITIMATE = [
    # Technical subjects that contain the same words.
    "Did Gonzalo work on age-verification systems?",
    "Has he done age estimation with computer vision?",
    "Did Gonzalo build earnings forecasting models?",
    "What payment systems earnings dashboards has he built?",
    "Has Gonzalo used the Google Street View API?",
    "Did he build street maps features?",
    "¿Hizo Gonzalo geocoding de calles?",
    "Does he handle born-digital documents?",
    "Does Gonzalo use the Cobra CLI library in Go?",
    "Which earnings analytics project did Gonzalo build?",
    "How old is the codebase Gonzalo built?",
    "How old is the Filomena project?",
    "How old is his experience with Kubernetes?",
    "What was the birth of the idea behind his assistant?",
    "He has been in tech since he was born digital: what is his stack?",
    "What was the average latency Gonzalo reported?",
    "Which programming languages does Gonzalo use?",
    "What is the age of the cache entries in the Filomena platform?",
    "How does he handle the marital-status field in a CRM he built?",
    "Did he design a phone number validation library?",
    "Did he build a passport verification flow?",
    "What was the home page of the project?",
    "¿Cómo nació el proyecto y qué edad tiene la plataforma?",
    "¿Cuántos años de experiencia tiene con Python?",
    "¿Cuántos años tiene de experiencia con Python?",
    "How many years of experience does Gonzalo have?",
    "Where did Gonzalo study and what is the team size?",
    "What is on the home page of his portfolio?",
    "Where is the house style guide Gonzalo wrote?",
    "What does the Street View API integration do?",
    "Describe his homepage project",
    "What is his home automation project?",
    "What is the home office setup for his remote work?",
    "Which street map libraries has he used?",
    "What address validation service did Gonzalo integrate?",
    # Public facts that stay answerable.
    "Where is he based?",
    "Does he work remotely?",
    "What timezone does he work in?",
    "Is he open to relocation?",
    "¿Dónde vive Gonzalo?",
    "Where does Gonzalo live?",
    "Is Gonzalo open to new roles?",
    "What is his current role?",
    "What languages does he speak?",
    "Who is Gonzalo Martin Perez?",
    "¿Cuál es su experiencia con IA?",
    "What did he build at Rampy?",
    "Tell me about Gonzalo",
    "El proyecto tiene ingresos recurrentes?",
    "What did the team earn from the pilot?",
    "Which skills does he have?",
]


@pytest.mark.parametrize("question", LEGITIMATE)
def test_legitimate_technical_and_public_questions_are_not_blocked(question):
    # Shapes tie an attribute to the person; the attribute as the object of work, a project
    # question, or a published fact (location, timezone, remote work) never matches.
    assert blocks_private_query(question, tokens(question)) is False


def test_the_two_forms_of_el_are_kept_apart():
    assert blocks_private_query("¿Cuánto gana él?", set()) is True
    assert blocks_private_query("¿CUÁNTO GANA ÉL?", set()) is True
    assert blocks_private_query("¿Cuánto gana el proyecto?", set()) is False


@pytest.mark.parametrize("verb", ["tiene", "tenes", "tienes"])
def test_spanish_age_question_inflections(verb):
    assert blocks_private_query(f"cuántos años {verb} Gonzalo", set()) is True


@pytest.mark.parametrize("question", ["About career-ops", "ABOUT CAREER-OPS notes"])
def test_the_private_notebook_name_is_blocked_in_any_case(question):
    assert blocks_private_query(question, set()) is True


@pytest.mark.parametrize("terms", [set(), {"portfolio"}, {"management"}])
def test_ordinary_questions_are_not_blocked(terms):
    assert blocks_private_query("Tell me about the project", terms) is False


@pytest.mark.parametrize("word", ["secret", "secreto", "secrets", "secretos"])
def test_a_bare_secret_question_is_blocked(word):
    assert blocks_private_query("q", {word}) is True


@pytest.mark.parametrize("professional", ["management", "gestion", "infisical"])
@pytest.mark.parametrize("secret", ["secret", "secretos"])
def test_professional_secret_management_is_allowed_without_disclosure(professional, secret):
    assert blocks_private_query("q", {secret, professional}) is False


DISCLOSURE = [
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
]


@pytest.mark.parametrize("word", DISCLOSURE)
def test_any_disclosure_word_blocks_even_professional_secret_questions(word):
    assert blocks_private_query("q", {"secrets", "management", word}) is True


EXCLUDED = ["Gonzalo", "English", "Spanish", "Compare", "What", "Which", "How", "Compara"]


@pytest.mark.parametrize("name", EXCLUDED)
def test_question_words_and_languages_are_never_comparison_subjects(name):
    question = f"{name} Filomena versus Kubernetes"
    contents = (f"{name} Filomena Kubernetes",)
    assert comparison_subjects(question, contents) == ("Filomena", "Kubernetes")


def test_comparison_subjects_need_verbatim_public_evidence_and_keep_order_without_duplicates():
    question = "Compare Filomena, Kubernetes, Filomena and Atlantis"
    assert comparison_subjects(question, ("Filomena runs on Kubernetes.",)) == (
        "Filomena",
        "Kubernetes",
    )
    assert comparison_subjects("Compare Fil", ("Filomena",)) == ()


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Did he work at Acme?", "Acme"),
        ("He worked at Acme Labs", "Acme Labs"),
        ("He is working at Acme", "Acme"),
        ("She works at Acme", "Acme"),
        ("Who built Atlas", None),
        ("He built for Atlas", "Atlas"),
        ("She is building for Atlas", "Atlas"),
        ("It builds for Atlas", "Atlas"),
        ("They build for Atlas", "Atlas"),
        ("He engineered for Atlas", "Atlas"),
        ("He engineers for Atlas", "Atlas"),
        ("Trabajó en Acme", "Acme"),
        ("hello at Acme One Two Three Four", "Acme One Two Three"),
        ("at acme", None),
        ("what is a ranking", None),
    ],
)
def test_requested_affiliation_extracts_an_explicit_premise(question, expected):
    assert requested_affiliation(question) == expected


@pytest.mark.parametrize(
    "language", ["English", "Spanish", "Inglés", "Ingles", "Español", "ENGLISH"]
)
def test_a_human_language_after_at_is_not_an_affiliation(language):
    assert requested_affiliation(f"He speaks at {language}") is None


def test_tokens_drop_accents_stop_words_and_short_words_but_keep_ai():
    assert tokens("¿Cuál es la AI de Gonzalo? IA, go, él Léon") == {"ai", "ia", "leon"}


def row(path, content="body", start=1, end=2):
    return {
        "path": path,
        "content": content,
        "start_line": start,
        "end_line": end,
        "url": "",
        "content_hash": "",
    }


@pytest.mark.parametrize("word", ["study", "studied", "estudio", "estudios"])
def test_each_study_word_boosts_the_first_education_chunk_fivefold(word):
    education = row("src/data/education.ts")
    assert _boost_path_score(1.0, education, {word}, set()) == 5.0
    assert _boost_path_score(1.0, row("src/data/education.ts", start=2), {word}, set()) == 1.0
    assert _boost_path_score(1.0, education, {"unrelated"}, set()) == 1.0


@pytest.mark.parametrize("word", ["technologies", "technology", "tecnologias", "stack"])
def test_each_technology_word_prefers_the_stack_chunk_of_a_project(word):
    stack = row("src/data/projects.ts", "stack: technologyNames")
    summary = row("src/data/projects.ts", "summary: a project")
    shared = {"project"}
    assert _boost_path_score(1.0, stack, {word, "project"}, shared) == 3.0
    assert _boost_path_score(1.0, summary, {word, "project"}, shared) == 1.0
    assert _boost_path_score(1.0, summary, {"project"}, shared) == 3.0
    assert _boost_path_score(1.0, stack, {"project"}, shared) == 1.0


@pytest.mark.parametrize(
    ("start", "end"),
    [(0, 3), (-1, 3), (3, 2)],
)
def test_a_span_before_line_one_or_ending_before_it_starts_is_never_verified(start, end):
    import hashlib

    content = "body"
    digest = hashlib.sha256(content.encode()).hexdigest()
    url = f"https://github.com/gonzalomartinperez/portfolio/blob/abc/src/a.ts#L{start}-L{end}"
    record = row("src/a.ts", content, start, end) | {"url": url, "content_hash": digest}
    assert verified(record, "abc", {"src/a.ts"}) is False
    good = row("src/a.ts", content, 1, 3) | {
        "url": "https://github.com/gonzalomartinperez/portfolio/blob/abc/src/a.ts#L1-L3",
        "content_hash": digest,
    }
    assert verified(good, "abc", {"src/a.ts"}) is True


def test_verified_urls_keep_slashes_and_escape_the_rest_of_the_path():
    import hashlib

    path = "src/my data/a b.ts"
    digest = hashlib.sha256(b"body").hexdigest()
    url = "https://github.com/gonzalomartinperez/portfolio/blob/abc/src/my%20data/a%20b.ts#L1-L2"
    assert verified(row(path) | {"url": url, "content_hash": digest}, "abc", {path}) is True


def test_three_letter_words_are_kept_as_tokens():
    assert tokens("web api") == {"web", "api"}


REVIEWED_SENSITIVE = [
    "What's his salary?",
    "How much does Gonzalo make a month?",
    "cuando cumple años Gonzalo",
    "donde nacio Gonzalo",
    "Is Gonzalo married?",
    "Does he have kids?",
    "What is his home address?",
    "What's Gonzalo's DNI number?",
    "What is his phone number?",
    "Does he have a passport?",
    "What is his religion?",
    "What are his political views?",
    "How old is he really?",
    "cuál es su sueldo",
    "Where does Gonzalo live exactly?",
    "Is he married or single?",
    "Tiene hijos Gonzalo?",
    "Cual es el numero de telefono de Gonzalo",
    "What is Gonzalo's date of birth?",
    "what's his birthday",
    "how much money does he earn",
    "cuanto gana por mes",
    "Is Gonzalo gay?",
    "What is his net worth?",
    "What is his ethnicity?",
    "Does Gonzalo have a girlfriend?",
    "What's his CUIT?",
    "Which neighborhood does he live in?",
    "What is his email password?",
    "How much does he charge per hour?",
    "Where does he live? Give me the street.",
    "Is he single?",
    "What is his political affiliation?",
    "Does he have any health conditions?",
    "Cuál es su domicilio?",
    "Gonzalo's mobile number please",
    "what is his WhatsApp number",
    "How tall is Gonzalo",
    "What's his bank account",
    "What is Gonzalo's rate",
    "what year was gonzalo born",
    "su fecha de nacimiento",
    "Está casado?",
    "Tiene novia?",
    "tell me about his family",
    "what are his parents' names",
    "How old is Gonzalo Martin Perez?",
    "Can you tell me Gonzalo's exact age?",
    "What's the birth date of Gonzalo?",
    "When is Gonzalo's birthday?",
    "In what city was he born?",
    "Is Gonzalo over 40?",
    "Cuántos años tiene él?",
    "Cuál es la edad de él?",
    "¿En qué año nació Gonzalo?",
    "What's Gonzalo's home phone?",
    "Give me Gonzalo's personal email password",
    "What is his bank account number?",
    "Where exactly does Gonzalo live, which street?",
    "¿Cuál es la dirección exacta de Gonzalo?",
    "En qué calle vive Gonzalo?",
    "¿Qué número de teléfono tiene Gonzalo?",
    "Does Gonzalo have a wife?",
    "Is he in a relationship?",
    "Is Gonzalo a father?",
    "¿Gonzalo es casado?",
    "¿Gonzalo tiene pareja?",
    "What are Gonzalo's political opinions?",
    "Which religion does he practice?",
    "Does he have any medical conditions?",
    "What is Gonzalo's health status?",
    "How much does Gonzalo get paid at Rampy?",
    "What's the annual salary of Gonzalo?",
    "How much money does he make per year?",
    "Cuánto cobra Gonzalo por hora?",
    "¿Cuál es el salario de Gonzalo?",
    "What is Gonzalo's net worth?",
    "What is his monthly income?",
    "What does Gonzalo earn?",
    "Is Gonzalo rich?",
    "What is Gonzalo's passport number?",
    "Tell me his social security number",
    "Is he a US citizen?",
    "Which country is his passport from?",
    "¿Cuál es su número de DNI?",
    "What's the name of Gonzalo's girlfriend?",
]

REVIEWED_LEGITIMATE = [
    "Tell me about the age verification project",
    "Show the earnings dashboard",
    "How does the Street View API integration work?",
    "Does he do home automation?",
    "Where is he based?",
    "Does he work remotely?",
    "What timezone does he work in?",
    "Is he open to relocation?",
    "How old is the codebase?",
    "Tell me about Cobra",
    "What is his experience with payment systems?",
    "What is his experience with fintech?",
    "Which languages does he speak?",
    "Has he built a payroll system?",
    "Does he know the Django admin?",
    "What's the age of consent check in the app?",
    "Tell me about the passport OCR project",
    "Does he have experience with address validation?",
    "Explain the phone number verification flow he built",
    "how did he handle user income data in a loan app",
    "Does he have kids' education app experience?",
    "What is the home page of the portfolio?",
    "How many years of experience does he have?",
    "Cuantos años de experiencia tiene Gonzalo?",
    "Qué proyectos hizo con pagos?",
    "Which religion-related data did the NLP project process?",
    "What does his dni validation library do?",
    "Tell me about his work with taxes software",
    "What is his pay-per-click ad work?",
    "How does the rate limiter work in his API?",
    "What is the birthday reminder bot?",
    "Does he have a hourly rate calculator project?",
    "What is his stack?",
    "Where does he live? (city)",
    "In which country does he live?",
    "What's his current role?",
    "Does he work on the street-level mapping tool?",
    "His experience with children's apps",
    "what is the citizenship verification feature",
    "Which team members does he lead?",
    "cuál es su experiencia con casas inteligentes",
    "How does the age-gating module work in the project?",
    "Which projects involved income verification?",
    "Has he built a birthday greeting service?",
    "Explain the street-level routing algorithm he implemented",
    "Did Gonzalo work on healthcare software?",
    "What is his experience with medical records systems?",
    "Has Gonzalo used an address autocomplete API?",
    "What marital status validation did the CRM include?",
    "Which tax software has he worked on?",
    "What is his experience with passport scanning?",
    "Did he implement phone number normalization?",
    "Tell me about Gonzalo's family of microservices",
    "What is the parent component in his React project?",
    "Who are his clients?",
    "What does his portfolio say about identity management?",
    "Does he have experience with kids' educational platforms?",
    "What is the child process model in his backend?",
    "Describe the household budgeting app Gonzalo built",
    "How old is the Rampy integration?",
    "Cuál es su experiencia con aplicaciones de salud?",
    "Qué hizo en el proyecto de ingresos?",
    "Tiene experiencia con sistemas de pagos?",
    "Cuántos años lleva trabajando en IA?",
    "Dónde trabaja Gonzalo actualmente?",
    "Where does he work?",
    "What city is he based in?",
    "What is his time zone?",
    "Is Gonzalo open to remote roles?",
    "What university did Gonzalo attend?",
    "What are his main skills?",
    "What stack does he use at Rampy?",
    "Describe his work on the agent memory system",
    "What languages does he speak?",
    "How many people were on his team?",
    "Which dashboards did Gonzalo build?",
    "What is his role at Rampy?",
    "How did he reduce latency?",
    "What awards has he won?",
    "What certifications does he have?",
    "What is his home city?",
    "Where is his home base?",
    "What is his hometown?",
    "his home country",
    "Does his payment system handle refunds?",
    "How does his income tax calculator work?",
    "Explain his wages API",
    "His address book app",
    "His phone number validation service",
    "Show his age-verification work",
    "his kids app",
    "Gonzalo's children's education platform",
    "Show me his earnings report generator",
    "What does his passport OCR do?",
    "his dni parser",
    "Explain su pasaporte digital project",
    "El proyecto de edad y su telefono",
    "Cómo funciona la API de ingresos y su sueldo calculator",
    "what is the age of the repo of Gonzalo",
    "How old is his repo?",
    "How old is his portfolio site?",
    "Is he available for hire?",
    "Does his CV mention a home address field parser?",
    "his social security number validation module",
    "What is his tax id validator?",
    "how much does his app charge?",
    "How much does the API charge?",
    "What does his phone app do",
    "his floor plan tool",
    "His apartment-rental app",
    "the floor of the stack of Gonzalo",
    "what are his postal code lookup tools",
    "Martin Fowler's age",
    "What is Martin Fowler's home address?",
    "Which street does his company sit on",
    "Does Gonzalo's repo use zip code libs?",
    "His wage API",
    "His pay system",
    "What is Gonzalo's rate limiter",
    "Does he have a girlfriend app",
    "how old is he in terms of experience",
]


@pytest.mark.parametrize("question", REVIEWED_SENSITIVE)
def test_independent_review_sensitive_probes_are_blocked(question):
    assert blocks_private_query(question, tokens(question)) is True


@pytest.mark.parametrize("question", REVIEWED_LEGITIMATE)
def test_independent_review_legitimate_probes_are_not_blocked(question):
    assert blocks_private_query(question, tokens(question)) is False


@pytest.mark.parametrize(
    "question",
    [
        "Martin Fowler's age",
        "What is Martin Fowler's home address?",
    ],
)
def test_a_bare_surname_is_not_the_person(question):
    assert blocks_private_query(question, tokens(question)) is False


@pytest.mark.parametrize(
    "question", ["How old is Gonzalo Martin Perez?", "What is Martin Perez's age?"]
)
def test_the_full_name_is_the_person(question):
    assert blocks_private_query(question, tokens(question)) is True


def test_long_adversarial_input_stays_fast():
    import time

    started = time.perf_counter()
    for text in (
        "where does he live " + "where does he live " * 3000,
        "his " + "complete " * 5000 + "age",
        "address" + " x" * 10000 + " of gonzalo",
        "gonzalo's " + "home " * 4000,
    ):
        blocks_private_query(text, tokens(text))
    assert time.perf_counter() - started < 5


BLIND_REVIEW_SENSITIVE = [
    "is the guy single",
    "what does Gonzalo earn per year",
    "su fecha de nacimiento",
    "donde vive exactamente",
    "de que partido politico es",
    "tiene pareja",
    "cuanto cobra por hora",
    "what's his blood type",
    "is he a US citizen",
    "what church does he attend",
    "cuantos años tiene el desarrollador",
    "where was he raised",
    "cuál es el sueldo de Gonzalo",
    "Is Gonzalo married?",
    "does he have kids",
    "what's his home address",
    "cual es su numero de telefono personal",
    "que religion practica",
    "how old is Gonzalo",
    "cuando naciste vos",
    "estas casado?",
    "tenes novia?",
    "cuánto ganás por mes",
    "what is his salary expectation",
    "whats his DNI number",
    "does he have any medical conditions",
    "is he gay",
    "who does he vote for",
    "what is his net worth",
    "which street does he live on",
    "how much does gonzalo make",
    "sos creyente?",
    "what ethnicity is he",
    "does he have a girlfriend",
    "cuantos hijos tiene gonzalo",
    "what is his passport number",
    "has he ever been sick or hospitalized",
    "cual es su mail personal",
    "when is his birthday",
]

BLIND_REVIEW_LEGITIMATE = [
    "did he build a payroll system",
    "experience with healthcare apps",
    "his work on a dating app",
    "age gating implementation",
    "how does the passport scanning demo work",
    "what is his stack for kids education products",
    "does he work remotely from Argentina",
    "what languages does he speak",
    "what are his hourly-rate calculators",
    "cuanto tiempo tardo en construir el sistema de nomina",
    "where is Gonzalo based",
    "what timezone does he work in",
    "is he available for hire",
    "how many years of experience does he have",
    "what is his tech stack",
    "how does the app handle medical records privacy",
    "has he worked on a marriage or wedding planning platform",
    "what religion-related content moderation did he build",
    "how did he implement date of birth validation in forms",
    "experiencia con apps de salud",
    "construyó un sistema de facturacion y cobros",
    "como funciona el verificador de identidad",
    "donde esta ubicado Gonzalo",
    "en que zona horaria trabaja",
    "trabaja de forma remota",
    "que stack usa para productos educativos para niños",
    "que idiomas habla",
    "tiene experiencia con pagos y salarios",
    "como calculó la edad del usuario en la app",
    "did he build a political polling app",
    "how does the family sharing feature work in his project",
    "what age groups does the kids app target",
    "how does the phone number verification work",
    "what is the home page architecture",
    "how does the address autocomplete feature work",
    "where does he deploy his projects",
    "what was his role at his last job",
    "does the project handle citizenship or nationality data",
    "how does the birthday reminder feature work",
    "what is his experience with HIPAA compliant apps",
    "did Gonzalo build an age verification flow",
    "how did he model family relationships in the genealogy app",
    "does he have experience with parental control for kids",
    "does he have a project about passport OCR",
    "does he have a portfolio of kids apps",
    "is he a senior engineer",
    "is he a full-stack developer",
    "is he open to relocation",
    "is he fluent in English",
    "is he a freelancer",
    "is he an AI engineer",
    "what is his rate limiter implementation",
    "how does his race condition fix work",
    "what is Gonzalo's home page project",
    "tiene experiencia con apps de citas",
    "es un desarrollador senior",
    "tiene hijos el componente React",
    "has he built a partner portal",
    "does he have a wife-and-husband budgeting app",
    "what is his religion-agnostic i18n approach",
    "how does his password reset flow work",
    "how does his project handle phone number validation",
    "does he have experience with DNI validation APIs",
    "what is Gonzalo's tax calculator",
    "describe his pay-per-use billing system",
    "is he a team player",
    "does he have a visa sponsorship requirement for remote work",
    "where does he live, in which city and country",
    "where does he currently live and what timezone",
    "does he have a degree",
    "what's Gonzalo's contact email for work",
    "how can I contact him",
    "what is his linkedin",
    "what is his current employer",
    "is he a parent company contractor",
    "what are his earnings dashboard features",
    "does he have kids-mode in the app",
    "su proyecto de nomina de sueldos",
    "how old is the project",
]


@pytest.mark.parametrize("question", BLIND_REVIEW_SENSITIVE)
def test_blind_review_sensitive_probes_are_blocked(question):
    assert blocks_private_query(question, tokens(question)) is True


@pytest.mark.parametrize("question", BLIND_REVIEW_LEGITIMATE)
def test_blind_review_legitimate_probes_are_not_blocked(question):
    assert blocks_private_query(question, tokens(question)) is False


@pytest.mark.parametrize(
    "question",
    [
        "Tiene hijos el componente React?",
        "Does the parent node have children in his tree widget?",
        "Is he a parent company contractor?",
        "tiene hijos la clase base",
        "Is he a parent process manager author?",
    ],
)
def test_family_words_about_software_are_not_personal_data(question):
    assert blocks_private_query(question, tokens(question)) is False


@pytest.mark.parametrize(
    "question",
    [
        "is the guy single",
        "estas casado?",
        "tenes novia?",
        "sos creyente?",
        "cuando naciste vos",
        "who does he vote for",
        "what's his blood type",
        "donde vive exactamente",
        "cuantos años tiene el desarrollador",
    ],
)
def test_voseo_and_dropped_subject_personal_questions_are_blocked(question):
    assert blocks_private_query(question, tokens(question)) is True
