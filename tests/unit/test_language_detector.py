"""The offline detector: supported-locale routing and unsupported-prose rejection."""

import tomllib
from pathlib import Path

import pytest

from portfolio_assistant.adapters.providers.language import (
    _VOCABULARY,
    LocalLanguageDetector,
    confidence_values,
)

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    ("text", "locale"),
    [
        ("What projects has Gonzalo developed recently?", "en"),
        ("Which technologies did he use at Rampy?", "en"),
        ("¿Qué proyectos desarrolló Gonzalo durante su carrera?", "es"),
        ("Cuéntame qué hizo Gonzalo en Teamcubation durante ese periodo.", "es"),
    ],
)
def test_confident_english_and_spanish_questions_route_to_their_locale(text, locale):
    assert LocalLanguageDetector().supported(text) == locale


@pytest.mark.parametrize(
    "text",
    [
        "Pequeverso",  # a bare name
        "Neo4j PostgreSQL pgvector",  # technical names
        "ok gracias",  # fewer than three words
        "Bonjour, quels projets a développé Gonzalo récemment?",  # a third language
        "Wie lange hat Gonzalo an diesem Projekt gearbeitet und warum?",
        "https://example.test/a/b `code` 12345",  # nothing left after cleaning
        "",
    ],
)
def test_ambiguous_technical_or_unsupported_input_has_no_supported_locale(text):
    assert LocalLanguageDetector().supported(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "Gonzalo trabalhou em projetos de software e desenvolveu ferramentas para empresas e instituições.",
        "Gonzalo a travaillé sur des projets logiciels et développé des outils pour des entreprises et des institutions publiques.",
        "Gonzalo hat an Softwareprojekten gearbeitet und Werkzeuge für Unternehmen und öffentliche Einrichtungen entwickelt.",
        "Gonzalo ha lavorato a progetti software e sviluppato strumenti per aziende e istituzioni pubbliche in Argentina.",
    ],
)
def test_unsupported_third_language_prose_is_rejected(text):
    assert LocalLanguageDetector().rejects_output(text)


@pytest.mark.parametrize(
    "text",
    [
        "Gonzalo worked on software projects and developed tools for businesses and institutions.",
        "Gonzalo trabajó en proyectos de software y desarrolló herramientas para empresas e instituciones.",
        "Neo4j PostgreSQL pgvector",
        "Bonjour tout le monde",  # under eight words
        '```python\nprint("Bonjour tout le monde comment allez vous")\n```',
    ],
)
def test_supported_prose_short_text_and_code_are_not_rejected(text):
    assert not LocalLanguageDetector().rejects_output(text)


def test_confidence_values_rank_the_six_languages_by_function_word_share():
    values = confidence_values("What projects has Gonzalo developed recently and why?")

    assert {lang for lang, _ in values} == {"en", "es", "pt", "fr", "de", "it"}
    assert values[0][0] == "en"
    assert [share for _, share in values] == sorted((share for _, share in values), reverse=True)
    assert all(0.0 <= share <= 1.0 for _, share in values)
    assert confidence_values("") == []


def test_product_names_and_code_carry_no_language_signal():
    detector = LocalLanguageDetector()

    assert detector.supported("Neo4j pgvector LangGraph") is None
    assert detector.supported("`the and of` Neo4j LangGraph PostgreSQL") is None


def test_detection_is_exactly_repeatable_and_order_independent():
    texts = [
        "Tell me sobre el proyecto final de Gonzalo and its grade.",
        "¿Qué proyectos desarrolló Gonzalo durante su carrera?",
        "Gonzalo trabalhou em projetos de software e desenvolveu ferramentas para empresas.",
    ]
    first = [tuple(confidence_values(text)) for text in texts]
    results = {tuple(tuple(confidence_values(text)) for text in texts) for _ in range(200)}
    reversed_ = [tuple(confidence_values(text)) for text in reversed(texts)]

    assert results == {tuple(first)}
    assert reversed_ == first[::-1]


def test_vocabularies_are_lowercase_and_define_the_six_languages():
    assert set(_VOCABULARY) == {"en", "es", "pt", "fr", "de", "it"}
    for words in _VOCABULARY.values():
        assert all(word == word.lower() and word.isalpha() for word in words)


def test_the_dependency_set_has_no_language_detection_package():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    declared = " ".join(project["dependencies"]).lower()

    for name in ("lingua", "langdetect", "langid", "fasttext", "cld"):
        assert name not in declared
