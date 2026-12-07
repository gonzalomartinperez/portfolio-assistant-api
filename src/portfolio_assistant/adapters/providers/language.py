"""Shared bounded offline language detection; no provider routing call.

A function-word detector (ADR 031): each language has a small closed vocabulary of
high-frequency words (articles, prepositions, auxiliaries, interrogatives), and the share of a
text's words that fall in each vocabulary is its score. It needs no model, no dependency and no
randomness, so results are exactly repeatable. It distinguishes the six languages this service
cares about: English and Spanish are supported, Portuguese, French, German and Italian are the
unsupported languages a model reply must not drift into.
"""

import re
import unicodedata
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from portfolio_assistant.application.language import Locale

_BASE_VOCABULARY: dict[str, str] = {
    "en": (
        "the a an and or of to in on at for with by from is are was were be been it its this "
        "that these those what which who whom how when where why do does did can could would "
        "should will have has had not no as into about than then there their they he she his "
        "her you your we our i me my tell show explain give also any some more most"
    ),
    "es": (
        "el la los las un una unos unas y o de del al a en con por para sin sobre es son fue "
        "fueron ser sido soy eres sos somos estoy estás estás está están que qué quién quiénes "
        "cuál cuáles cómo cuándo dónde cuánto cuántos cuántas cuánta por qué porque no se su "
        "sus lo le les me mi mis tu tus te nos yo vos tú usted ustedes hay ha han he has hemos "
        "hizo hace hacer hecho más muy también como pero desde entre hasta antes después ahora "
        "ya si sí nada todo todos todas otro otra otros otras ese esa eso esos esas este esta "
        "esto estos estas aquí así aún tengo tiene tienes tenés tienen puedo puede puedes podés "
        "pueden quiero quiere quieres querés cuéntame cuéntanos contame cuenta dime decime "
        "explícame explicame dame dáme mostrame muéstrame ejemplo uso usas usás usa"
    ),
    "pt": (
        "o a os as um uma uns umas e ou de do da dos das em no na nos nas com por para sem "
        "sobre é são foi foram ser sido que quem qual como quando onde não se seu sua seus "
        "suas lhe mais muito também mas desde entre até está estão ele ela eles elas você nós"
    ),
    "fr": (
        "le la les un une des et ou de du au aux en dans avec par pour sans sur est sont était "
        "été être que qui quel quelle quels comment quand où pas ne se son sa ses lui plus très "
        "aussi mais depuis entre il elle ils elles vous nous je tu a ont avait"
    ),
    "de": (
        "der die das ein eine einer eines und oder von zu in im an auf für mit durch aus ist "
        "sind war waren sein gewesen dass was wer welche wie wann wo warum nicht sich seine "
        "ihr ihre mehr sehr auch aber seit zwischen bis er sie es wir hat haben hatte"
    ),
    "it": (
        "il lo la i gli le un una uno e o di del della dei delle in nel nella con per su sul "
        "è sono era erano essere stato che chi quale come quando dove perché non si suo sua "
        "suoi più molto anche ma da tra fino lui lei loro ha hanno aveva"
    ),
}


def _fold(word: str) -> str:
    """Drop accents, so unaccented input (common in chat) still matches."""
    return "".join(c for c in unicodedata.normalize("NFD", word) if not unicodedata.combining(c))


# Every word is matched with and without accents.
_VOCABULARY: dict[str, frozenset[str]] = {
    lang: frozenset(words.split()) | frozenset(_fold(word) for word in words.split())
    for lang, words in _BASE_VOCABULARY.items()
}
_WORD = re.compile(r"[^\W\d_]+")
# Product and library names (Neo4j, LangGraph, PostgreSQL) carry no language signal.
_IDENTIFIER = re.compile(r"\b\w*(?:\d|[a-z][A-Z])\w*\b")


def _clean(text: str, *, code_blocks: bool) -> str:
    pattern = r"```[\s\S]*?```|https?://\S+|`[^`]*`" if code_blocks else r"https?://\S+|`[^`]*`"
    return _IDENTIFIER.sub("", re.sub(pattern, "", text))


def _words(text: str) -> list[str]:
    return _WORD.findall(unicodedata.normalize("NFC", text).lower())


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
            and _margin(confidence) >= 0.10
            and confidence[0][0] not in ("en", "es")
        )
