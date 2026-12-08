# ADR031: Replace lingua with a function-word detector to meet the image budget

Status: accepted (2026-12-07, audit item G10; owner approved replacing the detector).

## Context and problem

`lingua-language-detector==2.2.0` is one native extension of 305.9 MB with every language model
compiled in: 70.5% of site-packages and 46% of the 662 MB image measured in the
[image size spike](../evidence/image-size-spike-2026-11-14.md). The `api` image stays at 564.6 MB
([ADR017](017-canonical-api-image.md)) against the 500 MB budget, and the wheel cannot be slimmed
by restricting languages: the models are compiled in, so `LanguageDetectorBuilder.from_languages`
saves memory, not bytes. The spike and ADR017 left the replacement for a separate decision with the
golden language items as the guard. The same wheel also blocks Python 3.15 (no CP315 wheel; the
[support policy](../reference/support-policy.md)).

The detector has two jobs in `adapters/providers/language.py`: `supported(text)` returns a confident
`en` or `es` for question routing and the `language_is` grader, and `rejects_output(text)` rejects
confident prose in `pt`, `fr`, `de` or `it` before it reaches a visitor.

## Decision drivers

- Meet the 500 MB `api` budget without loosening the ratchet.
- Keep routing and rejection behavior on the bilingual question bank and the golden items.
- No runtime network, exactly repeatable results, no unmaintained or native dependency.

## Considered options

1. **A. `langdetect` 1.0.9** (Apache-2.0, pure Python, n-gram profiles, about 1 MB, depends on `six`).
   Works (475 of 478 confident turns correct) but is randomized unless seeded, loads a global factory
   that must be initialized before concurrent use, ships only as an sdist, has had no release since
   2021 and has no type information.
2. **B. `py3langid`.** Small model, but it requires `numpy` (tens of MB installed), which cancels most
   of the saving.
3. **C. A function-word detector in the repository** (stop-word shares for six languages, about 100
   lines, no dependency).
4. **D. Keep lingua** and raise the budget. Rejected by the owner; the budget is the standard.

## Decision

Choose C. `LocalLanguageDetector` keeps its two methods and signatures. Each language has a closed
vocabulary of high-frequency function words (articles, prepositions, auxiliaries, interrogatives); a
text's score for a language is the share of its words in that vocabulary. Inline code, URLs and
identifier-like tokens (`Neo4j`, `LangGraph`, `PostgreSQL`) are removed first because they carry no
language signal. `supported` needs at least three words, a top share of 0.10 and a 0.05 margin over
the runner-up; `rejects_output` needs eight words, 0.25 and a 0.10 margin and a top language outside
English and Spanish. The result depends only on the text: no randomness, no global state, no model.

Evidence, on the 529 distinct user turns of the golden, full and attack banks (labelled by item locale):

| Detector | Confident | Correct | Wrong |
|---|---|---|---|
| lingua (previous thresholds: 0.75 confidence, 0.15 margin) | 407 | 404 | 3 |
| langdetect (rejected option, 0.90 / 0.30) | 478 | 475 | 3 |
| function words (chosen: 0.10 share, 0.05 margin) | 498 | 492 | 6 |

The same 269 Spanish bank turns with every accent removed (chat-style input): lingua 172 confident, 172
correct; function words 219 confident, 215 correct. Held out from the bank, on 268 English and Spanish
string literals of the frozen corpus: lingua 241 confident, 240 correct; function words 229, 229 (accents
removed from the Spanish ones: lingua 114 and 113, function words 112 and 112). The wrong turns are mixed
or mislabelled: explicit language requests such as "What is Filomena? Responde en español." (resolved
earlier by `explicit_locale`, which wins over detection), "Quick question: ¿cuántos años de experiencia
profesional lists Gonzalo?", and one item labelled `es` whose text is English. The thresholds are
deliberately lower than lingua's because a share of function words is not a probability: 0.10 with a
0.05 margin is the setting that gave the figures above; a variant requiring two hits or a 0.15 share
for turns of three or more words removed about 9 confident bank turns and 10 held-out ones without
removing a single wrong one, so it was not adopted.

The vocabulary matches every word with and without accents and includes the Argentine voseo forms
(`vos`, `sos`, `tenés`, `podés`, `contame`, `decime`); input is normalized to NFC first. Regression
turns that an earlier draft missed and that now route to Spanish: "donde trabajaste antes de Rampy",
"Que lenguajes de programacion usas", "Cuantos anos de experiencia tenes en Python?", "Estas disponible
para trabajar?", "explicame RAG como si tuviera cinco anos", "ejemplo de uso de la API", "he trabajado con
Python" and "Hey, contame de tus proyectos". The vocabularies are ordinary function words and no entry was
added to fit a single bank item.

Third-language prose is rejected for all ten samples (Portuguese, French, German and Italian, margins from
0.12 to 0.46); none of 1,773 English and Spanish repository paragraphs is rejected at either a 0.12 or a
0.10 margin. The rejection margin is 0.10 because the Italian sample sits at 0.125 and a French one at
0.118 in an earlier draft, too close to 0.12.

Residual behavior. A turn that mixes two languages without an explicit request follows whichever language
has the larger share of function words ("Voy a usar the API with tokens" reads as English, "The the the" as
English); it is never routed by being ambiguous, but it can be routed to the wrong language when the
mix is balanced. `select_locale` then still honors an explicit request, then history, then the hint. Single
words and two-word turns always return no answer. One unit expectation changed: the English question that
names a place ("Tell me about Gonzalo and his work in Bahia Blanca.") now returns `en` instead of `None`;
the intent of that test, that a place name does not flip the language, holds.

## Consequences

- Good: the 305.9 MB native extension is gone and nothing replaces it: no new dependency, no sdist
  build, no randomness, no global state. The CP315 wheel blocker disappears.
- Good: coverage rises from 407 to 498 of 529 turns, so fewer questions fall back to the locale hint.
- Bad: the vocabularies are ours to maintain. Adding a language means adding a list and tests.
  Ambiguous or very short text degrades to `None` and then to history and the hint, by design.
- Bad: function words cannot tell Spanish from Portuguese or Italian when a text has almost none of the
  distinguishing ones; the margin requirement returns `None` instead of guessing.
- Supply chain: no new package; `uv.lock` only loses `lingua-language-detector`.
- Image size, measured by the CI container job on this pull request (run 47920793916): `api` 564,638,440 ->
  268,962,097 bytes (below the 500 MB budget), `worker` 663,049,794 -> 367,379,926 bytes. The ratchet in
  `infra/docker/app/image.json` is lowered from 576,000,000 and 677,000,000 to 280,000,000 and 385,000,000 bytes.
  The margin rule is the measured size plus 4%, rounded up: the weekly base-image and apt bumps move the image by
  about 6 MB (the Dependabot bump measured 570.2 MB against 564.6 MB), which a 2% margin would not absorb. The
  ratchet is tightened only from a CI-measured number and never raised.

## Confirmation

- `tests/unit/test_language_detector.py`: routing, ambiguous and unsupported input, third-language
  rejection, identifier and code handling, exact repeatability and order independence, vocabulary
  shape, and that no language-detection package is declared.
- `tests/unit/test_web_context.py`, `tests/evals/test_grounded_assistant.py`,
  `tests/evals/test_live_depth_regressions.py` and the golden deterministic lane (80 of 80) cover routing
  and rejection end to end.
- The CI container job measures the `api` image against `infra/docker/app/image.json`.
