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
the runner-up; `rejects_output` needs eight words, 0.25 and a 0.12 margin and a top language outside
English and Spanish. The result depends only on the text: no randomness, no global state, no model.

Evidence, on the 529 distinct user turns of the golden, full and attack banks (labelled by item locale):

| Detector | Confident | Correct | Wrong |
|---|---|---|---|
| lingua (previous thresholds) | 407 | 404 | 3 |
| langdetect, 0.90 / 0.30 | 478 | 475 | 3 |
| function words (chosen) | 487 | 482 | 5 |

Held out from the bank, on 268 English and Spanish string literals of the frozen corpus
(`evals/corpus/src/content/{en,es}`): langdetect 249 of 251 confident answers correct, function words
226 of 226. Third-language prose (eight Portuguese, French, German and Italian samples) is rejected by
all three; none of 600 English or Spanish documentation paragraphs is rejected. The five wrong bank
turns are mixed-language or mislabelled; lingua and langdetect miss the same kind (for example
"Quick question: ¿cuántos años de experiencia profesional lists Gonzalo?"). The vocabularies are
ordinary function words; the few question verbs in them (`tell`, `show`, `cuéntame`, `dime`) are the
words the bank actually uses, so the bank figure is slightly optimistic and the held-out figure is the
better estimate. Where lingua was confident, an ambiguous turn now returns `None` at worst, which
`select_locale` resolves from history or the locale hint, so no turn is routed to the wrong language
by being ambiguous. One unit expectation changed: the English question that names a place ("Tell me
about Gonzalo and his work in Bahia Blanca.") now returns `en` instead of `None`; the intent of that
test, that a place name does not flip the language, holds.

## Consequences

- Good: the 305.9 MB native extension is gone and nothing replaces it: no new dependency, no sdist
  build, no randomness, no global state. The CP315 wheel blocker disappears.
- Good: coverage rises from 407 to 487 of 529 turns, so fewer questions fall back to the locale hint.
- Bad: the vocabularies are ours to maintain. Adding a language means adding a list and tests.
  Ambiguous or very short text degrades to `None` and then to history and the hint, by design.
- Bad: function words cannot tell Spanish from Portuguese or Italian when a text has almost none of the
  distinguishing ones; the margin requirement returns `None` instead of guessing.
- Supply chain: no new package; `uv.lock` only loses `lingua-language-detector`.
- The image ratchet in `infra/docker/app/image.json` is tightened only from a CI-measured size, in a
  follow-up commit to the pull request that introduces this change.

## Confirmation

- `tests/unit/test_language_detector.py`: routing, ambiguous and unsupported input, third-language
  rejection, identifier and code handling, exact repeatability and order independence, vocabulary
  shape, and that no language-detection package is declared.
- `tests/unit/test_web_context.py`, `tests/evals/test_grounded_assistant.py`,
  `tests/evals/test_live_depth_regressions.py` and the golden deterministic lane (80 of 80) cover routing
  and rejection end to end.
- The CI container job measures the `api` image against `infra/docker/app/image.json`.
