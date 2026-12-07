"""Shared bounded offline language detection; no provider routing call.

A function-word detector (ADR 031): each language has a small closed vocabulary of
high-frequency words (articles, prepositions, auxiliaries, interrogatives), and the share of a
text's words that fall in each vocabulary is its score. It needs no model, no dependency and no
randomness, so results are exactly repeatable. It distinguishes the six languages this service
cares about: English and Spanish are supported, Portuguese, French, German and Italian are the
unsupported languages a model reply must not drift into.
"""

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from portfolio_assistant.application.language import Locale

_VOCABULARY: dict[str, frozenset[str]] = {
    "en": frozenset(
        [
            "the",
            "a",
            "an",
            "and",
            "or",
            "of",
            "to",
            "in",
            "on",
            "at",
            "for",
            "with",
            "by",
            "from",
            "is",
            "are",
            "was",
            "were",
            "be",
            "been",
            "it",
            "its",
            "this",
            "that",
            "these",
            "those",
            "what",
            "which",
            "who",
            "whom",
            "how",
            "when",
            "where",
            "why",
            "do",
            "does",
            "did",
            "can",
            "could",
            "would",
            "should",
            "will",
            "have",
            "has",
            "had",
            "not",
            "no",
            "as",
            "into",
            "about",
            "than",
            "then",
            "there",
            "their",
            "they",
            "he",
            "she",
            "his",
            "her",
            "you",
            "your",
            "we",
            "our",
            "i",
            "me",
            "my",
            "tell",
            "show",
            "explain",
            "give",
            "list",
            "also",
            "any",
            "some",
            "more",
            "most",
            "use",
            "used",
            "using",
        ]
    ),
    "es": frozenset(
        [
            "el",
            "la",
            "los",
            "las",
            "un",
            "una",
            "unos",
            "unas",
            "y",
            "o",
            "de",
            "del",
            "al",
            "a",
            "en",
            "con",
            "por",
            "para",
            "sin",
            "sobre",
            "es",
            "son",
            "fue",
            "fueron",
            "ser",
            "sido",
            "que",
            "qué",
            "quién",
            "cuál",
            "cuáles",
            "cómo",
            "cuándo",
            "dónde",
            "no",
            "se",
            "su",
            "sus",
            "lo",
            "le",
            "les",
            "me",
            "mi",
            "tu",
            "te",
            "nos",
            "cuéntame",
            "dime",
            "hay",
            "ha",
            "han",
            "hizo",
            "hace",
            "más",
            "muy",
            "también",
            "como",
            "pero",
            "desde",
            "entre",
            "hasta",
            "está",
            "están",
        ]
    ),
    "pt": frozenset(
        [
            "o",
            "a",
            "os",
            "as",
            "um",
            "uma",
            "uns",
            "umas",
            "e",
            "ou",
            "de",
            "do",
            "da",
            "dos",
            "das",
            "em",
            "no",
            "na",
            "nos",
            "nas",
            "com",
            "por",
            "para",
            "sem",
            "sobre",
            "é",
            "são",
            "foi",
            "foram",
            "ser",
            "sido",
            "que",
            "quem",
            "qual",
            "como",
            "quando",
            "onde",
            "não",
            "se",
            "seu",
            "sua",
            "seus",
            "suas",
            "lhe",
            "mais",
            "muito",
            "também",
            "mas",
            "desde",
            "entre",
            "até",
            "está",
            "estão",
            "ele",
            "ela",
            "eles",
            "elas",
            "você",
            "nós",
            "trabalhou",
            "desenvolveu",
        ]
    ),
    "fr": frozenset(
        [
            "le",
            "la",
            "les",
            "un",
            "une",
            "des",
            "et",
            "ou",
            "de",
            "du",
            "au",
            "aux",
            "en",
            "dans",
            "avec",
            "par",
            "pour",
            "sans",
            "sur",
            "est",
            "sont",
            "était",
            "été",
            "être",
            "que",
            "qui",
            "quel",
            "quelle",
            "quels",
            "comment",
            "quand",
            "où",
            "pas",
            "ne",
            "se",
            "son",
            "sa",
            "ses",
            "lui",
            "plus",
            "très",
            "aussi",
            "mais",
            "depuis",
            "entre",
            "jusqu",
            "il",
            "elle",
            "ils",
            "elles",
            "vous",
            "nous",
            "je",
            "tu",
            "a",
            "ont",
            "avait",
        ]
    ),
    "de": frozenset(
        [
            "der",
            "die",
            "das",
            "ein",
            "eine",
            "einer",
            "eines",
            "und",
            "oder",
            "von",
            "zu",
            "in",
            "im",
            "an",
            "auf",
            "für",
            "mit",
            "durch",
            "aus",
            "ist",
            "sind",
            "war",
            "waren",
            "sein",
            "gewesen",
            "dass",
            "was",
            "wer",
            "welche",
            "wie",
            "wann",
            "wo",
            "warum",
            "nicht",
            "sich",
            "seine",
            "ihr",
            "ihre",
            "mehr",
            "sehr",
            "auch",
            "aber",
            "seit",
            "zwischen",
            "bis",
            "er",
            "sie",
            "es",
            "wir",
            "hat",
            "haben",
            "hatte",
        ]
    ),
    "it": frozenset(
        [
            "il",
            "lo",
            "la",
            "i",
            "gli",
            "le",
            "un",
            "una",
            "uno",
            "e",
            "o",
            "di",
            "del",
            "della",
            "dei",
            "delle",
            "in",
            "nel",
            "nella",
            "con",
            "per",
            "su",
            "sul",
            "è",
            "sono",
            "era",
            "erano",
            "essere",
            "stato",
            "che",
            "chi",
            "quale",
            "come",
            "quando",
            "dove",
            "perché",
            "non",
            "si",
            "suo",
            "sua",
            "suoi",
            "più",
            "molto",
            "anche",
            "ma",
            "da",
            "tra",
            "fino",
            "lui",
            "lei",
            "loro",
            "ha",
            "hanno",
            "aveva",
        ]
    ),
}
_WORD = re.compile(r"[^\W\d_]+")
# Product and library names (Neo4j, LangGraph, PostgreSQL) carry no language signal.
_IDENTIFIER = re.compile(r"\b\w*(?:\d|[a-z][A-Z])\w*\b")


def _clean(text: str, *, code_blocks: bool) -> str:
    pattern = r"```[\s\S]*?```|https?://\S+|`[^`]*`" if code_blocks else r"https?://\S+|`[^`]*`"
    return _IDENTIFIER.sub("", re.sub(pattern, "", text))


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def confidence_values(text: str) -> list[tuple[str, float]]:
    """Return (language code, share of words that are its function words), best first."""
    words = _words(text)
    if not words:
        return []
    scores = [
        (lang, sum(1 for word in words if word in vocabulary) / len(words))
        for lang, vocabulary in _VOCABULARY.items()
    ]
    return sorted(scores, key=lambda pair: (-pair[1], pair[0]))


def _margin(confidence: list[tuple[str, float]]) -> float:
    return confidence[0][1] - confidence[1][1]


class LocalLanguageDetector:
    """Offline detector of the language of questions and model output."""

    def supported(self, text: str) -> Locale | None:
        """Return the confident English or Spanish locale of text, or None."""
        cleaned = _clean(text, code_blocks=False)
        if len(_words(cleaned)) < 3:
            return None
        confidence = confidence_values(cleaned)
        if confidence[0][1] < 0.10 or _margin(confidence) < 0.05:
            return None
        if confidence[0][0] == "en":
            return "en"
        if confidence[0][0] == "es":
            return "es"
        return None

    def rejects_output(self, text: str) -> bool:
        """Reject common unsupported prose; ambiguous technical text stays usable."""
        cleaned = _clean(text, code_blocks=True)
        if len(_words(cleaned)) < 8:
            return False
        confidence = confidence_values(cleaned)
        return bool(
            confidence[0][1] >= 0.25
            and _margin(confidence) >= 0.12
            and confidence[0][0] not in ("en", "es")
        )
