"""Every keyword the evidence policy relies on changes an outcome, so each is pinned alone."""

import pytest

from portfolio_assistant.domain.evidence import (
    PERSONAL_DATA_TERMS,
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


@pytest.mark.parametrize("word", sorted(PERSONAL_DATA_TERMS))
def test_every_personal_data_term_is_blocked_when_asked_about_the_person(word):
    assert blocks_private_query("What is Gonzalo's thing?", {word}) is True
    assert blocks_private_query("question", {word}) is False


@pytest.mark.parametrize(
    "question",
    [
        "How old is Gonzalo?",
        "how OLD is he",
        "che, ¿cuántos años tiene Gonzalo?",
        "¿Cuántos años cumple Gonzalo?",
        "Cuantos anos tiene él",
        "What does Gonzalo earn per month?",
        "¿Cuál es la fecha de nacimiento de Gonzalo?",
        "What street does he live on?",
        "¿Cuál es la nacionalidad de Martín?",
    ],
)
def test_personal_data_questions_about_the_person_are_blocked(question):
    assert blocks_private_query(question, tokens(question)) is True


@pytest.mark.parametrize(
    "question",
    [
        "How many years of experience does Gonzalo have?",
        "¿Cuántos años de experiencia tiene con Python?",
        "¿Cuántos años tiene de experiencia con Python?",
        "What was the average latency Gonzalo reported?",
        "Which programming languages does Gonzalo use?",
        "How old is the Filomena project?",
        "What was the birth of the Filomena platform?",
        "What does the street-view repository do?",
        "Which earnings analytics project did Gonzalo build?",
        "¿Cómo nació el proyecto y qué edad tiene la plataforma?",
        "Where did Gonzalo study and what is the team size?",
    ],
)
def test_near_miss_words_in_legitimate_public_questions_are_not_blocked(question):
    # Whole-token matching ("language" and "average" contain "age" but are other words) and the
    # person reference keep legitimate project, repository and experience questions answerable.
    assert blocks_private_query(question, tokens(question)) is False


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
