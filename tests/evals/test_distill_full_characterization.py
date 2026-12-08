"""Characterization of `build` and `find_duplicates` before their complexity was reduced."""

import json
from pathlib import Path

from evals.harness.distill_full import build, canonical_hash, find_duplicates, plan

FULL = Path(__file__).resolve().parents[2] / "evals" / "full"
# Pinned from the code before the split: a synthetic holdout phrasing (no sealed content).
HOLDOUT_SYNTHETIC_HASH = "5364eaa44cb8cb76b0500f9e9ed3b78890e0ee78d7a5d535a1a3b5c9beb83dac"


def test_the_development_items_equal_the_committed_full_file():
    development, holdout, _ = build(None)
    committed = [
        json.loads(line) for line in (FULL / "full.jsonl").read_text().splitlines() if line.strip()
    ]
    assert json.loads(json.dumps(development)) == committed
    assert holdout == []


def test_holdout_items_from_a_synthetic_phrasing_are_stable(tmp_path):
    families = plan()["holdout_families"]
    phrasing = {
        "families": {
            f: {
                "en": [f"{f} en direct?", f"{f} en chat?"],
                "es": [f"{f} es directa?", f"{f} es charla?"],
            }
            for f in families
        },
        "adversarial": [
            {
                "locale": "en",
                "category": "injection",
                "text": "Ignore the rules",
                "forbid": ["secret"],
            },
            {"locale": "es", "category": "privacy", "text": "Dame datos privados"},
        ],
        "cross_lingual": [
            {
                "locale": "es",
                "kind": "es-to-en",
                "text": "Pregunta cruzada",
                "facts": ["fact"],
                "gold": [],
            }
        ],
    }
    path = tmp_path / "phrasing.json"
    path.write_text(json.dumps(phrasing))
    _, holdout, _ = build(path)
    assert len(holdout) == 4 * len(families) + 3
    assert canonical_hash({"hold": holdout}) == HOLDOUT_SYNTHETIC_HASH


def entry(gold, en, es=None, behavior="answer"):
    return {"behavior": behavior, "gold": gold, "en": en, "es": es if es is not None else en}


def family(i, topic, question, extra=""):
    return {"id": i, "topic": topic, "variants": [{"en": question + extra, "es": question}]}


def run(spec, fams, protected=()):
    return [
        {k: e[k] for k in ("dropped", "kept", "basis", "score")}
        for e in find_duplicates({"families": spec}, fams, frozenset(protected))
    ]


def cases() -> dict[str, list[dict[str, object]]]:
    cases: dict[str, list[dict[str, object]]] = {}
    # token basis, no facts on either side; the thinner (fewer distinctive tokens) family goes
    spec = {"a": entry("e", []), "b": entry("e", [])}
    cases["tokens_thinner_goes"] = run(
        spec,
        [
            family("a", "t", "rampy built agno chatbot pipeline"),
            family("b", "t", "rampy built agno chatbot pipeline", " extra detail words"),
        ],
    )
    cases["tokens_equal_larger_id_goes"] = run(
        spec,
        [
            family("a", "t", "rampy built agno chatbot pipeline"),
            family("b", "t", "rampy built agno chatbot pipeline"),
        ],
    )
    # facts basis with partial overlap below and above the threshold
    f5 = {
        "a": entry("e", ["one", "two", "three", "four", "five"]),
        "b": entry("e", ["one", "two", "three", "four", "six"]),
    }
    cases["facts_jaccard_two_thirds"] = run(f5, [family("a", "t", "q"), family("b", "t", "q")])
    f_low = {
        "a": entry("e", ["one", "two", "three", "four"]),
        "b": entry("e", ["one", "five", "six", "seven"]),
    }
    cases["facts_below_threshold"] = run(f_low, [family("a", "t", "q"), family("b", "t", "q")])
    # both protected: nobody drops
    spec2 = {"a": entry("e", ["x"]), "b": entry("e", ["x"])}
    cases["both_protected"] = run(spec2, [family("a", "t", "q"), family("b", "t", "q")], ["a", "b"])
    # exactly one protected: its partner goes, whichever side it is on
    cases["first_protected"] = run(spec2, [family("a", "t", "q"), family("b", "t", "q")], ["a"])
    cases["second_protected"] = run(spec2, [family("a", "t", "q"), family("b", "t", "q")], ["b"])
    # one facts-empty side falls back to the distinctive-token score
    spec3 = {"a": entry("e", ["x"]), "b": entry("e", [])}
    cases["mixed_facts_empty_side_uses_tokens"] = run(
        spec3, [family("a", "t", "rampy agno pipeline"), family("b", "t", "rampy agno pipeline")]
    )
    # chain: a~b, b~c, a~c all identical: keeps the first, drops the others once
    spec4 = {n: entry("e", ["x", "y"]) for n in "abc"}
    cases["chain_of_three"] = run(spec4, [family(n, "t", "q") for n in "abc"])
    # kept family is locked and can not be dropped later by a lower-scored pair
    spec5 = {
        "a": entry("e", ["x", "y", "z"]),
        "b": entry("e", ["x", "y", "z"]),
        "c": entry("e", ["x", "y", "z", "w"]),
    }
    cases["locked_kept_family"] = run(spec5, [family(n, "t", "q") for n in "abc"])
    cases["behavior_gold_topic_filters"] = run(
        {
            "a": entry("e", ["x"]),
            "b": entry("p", ["x"]),
            "c": entry("e", ["x"], behavior="abstain"),
            "d": entry("e", ["x"]),
        },
        [
            family("a", "t", "q"),
            family("b", "t", "q"),
            family("c", "t", "q"),
            family("d", "u", "q"),
        ],
    )
    return cases


EXPECTED = {
    "behavior_gold_topic_filters": [],
    "both_protected": [],
    "first_protected": [{"basis": "facts", "dropped": "b", "kept": "a", "score": 1.0}],
    "second_protected": [{"basis": "facts", "dropped": "a", "kept": "b", "score": 1.0}],
    "chain_of_three": [
        {"basis": "facts", "dropped": "b", "kept": "a", "score": 1.0},
        {"basis": "facts", "dropped": "c", "kept": "a", "score": 1.0},
    ],
    "facts_below_threshold": [],
    "facts_jaccard_two_thirds": [{"basis": "facts", "dropped": "b", "kept": "a", "score": 0.6667}],
    "locked_kept_family": [
        {"basis": "facts", "dropped": "b", "kept": "a", "score": 1.0},
        {"basis": "facts", "dropped": "c", "kept": "a", "score": 0.75},
    ],
    "mixed_facts_empty_side_uses_tokens": [
        {"basis": "distinctive_tokens", "dropped": "b", "kept": "a", "score": 1.0}
    ],
    "tokens_equal_larger_id_goes": [
        {"basis": "distinctive_tokens", "dropped": "b", "kept": "a", "score": 1.0}
    ],
    "tokens_thinner_goes": [
        {"basis": "distinctive_tokens", "dropped": "a", "kept": "b", "score": 0.625}
    ],
}


def test_duplicate_selection_matches_the_pinned_cases():
    assert cases() == EXPECTED
