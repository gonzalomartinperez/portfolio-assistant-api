"""Behavior pins for retrieval rules that mutation testing showed were loosely tested."""

import asyncio
import hashlib
import json
import logging
from dataclasses import replace

import pytest

from portfolio_assistant.ai.retrieval import pipeline as pipeline_module
from portfolio_assistant.ai.retrieval import rules as rules_module
from portfolio_assistant.ai.retrieval import source_shape as shape
from portfolio_assistant.ai.retrieval.candidates import (
    Eligible,
    _company_boost,
    _preferred,
    _score,
    _spoken_languages_boost,
    eligible_chunks,
    lexical_lane,
    unknown_affiliation,
    vector_lane,
)
from portfolio_assistant.ai.retrieval.fusion import fuse
from portfolio_assistant.ai.retrieval.pipeline import PublicRetrieval, _rank
from portfolio_assistant.ai.retrieval.query import build_intent
from portfolio_assistant.ai.retrieval.rerank import (
    RerankContext,
    affiliation_filter,
    exact_name,
    goals_metrics_anchor,
    relationship_anchors,
    technical_topic_anchors,
)
from portfolio_assistant.ai.retrieval.rules import DEFAULT_RULES, parse_rules
from portfolio_assistant.ai.retrieval.select import select_evidence
from portfolio_assistant.application.knowledge import Chunk, Corpus
from portfolio_assistant.application.observability import measurements
from portfolio_assistant.domain.evidence import lexical_score, tokens

COMMIT = "a" * 40
EXPERIENCE = "content/en/experience.ts"
PROJECTS = "content/en/projects.ts"
PROFILE = "content/en/profile.ts"


def make_chunk(key, path, content, start=1, end=None):
    end = start if end is None else end
    url = f"https://github.com/gonzalomartinperez/portfolio/blob/{COMMIT}/{path}#L{start}-L{end}"
    digest = hashlib.sha256(content.encode()).hexdigest()
    return Chunk(key, "t", url, "fixture", path, start, end, content, digest)


def make_corpus(chunks, nearest=(), lexical=(), *, semantic=False, extra_paths=()):
    paths = frozenset({chunk.path for chunk in chunks} | set(extra_paths))
    return Corpus("v", COMMIT, tuple(chunks), paths, tuple(nearest), tuple(lexical), semantic)


def context(question, chunks, scores=None):
    intent = build_intent(question, DEFAULT_RULES)
    assert intent is not None
    eligible = Eligible(dict(chunks), scores or dict.fromkeys(chunks, 1.0))
    return RerankContext(intent, eligible, DEFAULT_RULES)


# rules validation -----------------------------------------------------------------------

_BAD_RULES = [
    (lambda: rules_module._terms("abc"), "^expected a non-empty list of strings"),
    (lambda: rules_module._terms([]), "^expected a non-empty list of strings"),
    (lambda: rules_module._terms([""]), "^expected a non-empty list of non-empty strings"),
    (lambda: rules_module._pattern(5), "^expected a non-empty regular expression string"),
    (lambda: rules_module._pattern(""), "^expected a non-empty regular expression string"),
    (lambda: rules_module._number("x"), "^expected a number"),
    (lambda: rules_module._number(10**400), "^weights must be finite"),
    (lambda: rules_module._number(float("inf")), "^weights must be finite"),
    (lambda: rules_module._number(-1), "^weights must not be negative"),
    (lambda: rules_module._offset(0), "^expected a positive integer"),
    (lambda: rules_module._offset(10_001), "^expected a positive integer"),
    (lambda: rules_module._lanes([1, 2]), "^expected three weights: lexical, vector, graph"),
    (lambda: rules_module._flag(1), "^expected true or false"),
    (lambda: rules_module._disabled("x"), "^expected a list of rule ids"),
    (lambda: rules_module._disabled([1]), "^expected a list of rule ids"),
    (
        lambda: replace(DEFAULT_RULES, disabled=["exact_name"]),
        "^expected a frozenset of rule ids",
    ),
    (
        lambda: replace(DEFAULT_RULES, lexical_weights=[1, 2, 3]),
        "^expected a tuple of three weights",
    ),
    (lambda: parse_rules([]), "^retrieval rules must be a table"),
]


@pytest.mark.parametrize(("call", "message"), _BAD_RULES)
def test_rule_validation_messages_start_with_the_documented_text(call, message):
    with pytest.raises(ValueError, match=message):
        call()


def test_rule_validation_accepts_the_inclusive_boundaries():
    assert rules_module._number(0) == 0.0
    assert rules_module._offset(1) == 1
    assert rules_module._offset(10_000) == 10_000


def test_rule_validation_lists_every_offending_name_in_sorted_order():
    with pytest.raises(ValueError, match="unknown rule ids: a, b; known:"):
        rules_module._known_rule_ids(frozenset({"b", "a"}))
    with pytest.raises(ValueError, match=r"\[fusion\] has unknown keys: x, y"):
        rules_module._section("fusion", {"y": 1, "x": 2}, strict=False)
    with pytest.raises(ValueError, match="missing keys: lexical, offset, relationship_graph_first"):
        rules_module._section("fusion", {}, strict=True)
    with pytest.raises(ValueError, match="unknown sections: a, b"):
        parse_rules({"b": {}, "a": {}})
    with pytest.raises(ValueError, match="missing sections: fusion, rules, vocabulary, weights"):
        parse_rules({}, strict=True)


# source shape ---------------------------------------------------------------------------


def test_metric_entries_need_both_qualifier_and_value():
    assert shape.has_metric_entry('qualifier: "p95", value: 3')
    assert not shape.has_metric_entry('qualifier: "p95"')
    assert not shape.has_metric_entry("value: 3")


def test_started_on_is_matched_case_sensitively():
    assert shape.has_started_on('startedOn: "2020-01-01"')
    assert not shape.has_started_on("startedon:")
    assert not shape.has_started_on("STARTEDON:")


def test_role_text_reads_through_the_adjacent_chunk_and_stops_at_the_next_company():
    first = 'company: "A", startedOn:'
    company = shape.first_company(first)
    assert company is not None
    text = shape.role_text(first, company, '"2020-01-01"')
    assert shape.role_start_date(text) == "2020-01-01"

    crowded = 'company: "A", x: 1, company: "B", startedOn: "2021-01-01", company: "C"'
    company = shape.first_company(crowded)
    assert company is not None
    assert "startedOn" not in shape.role_text(crowded, company, None)


def test_role_start_date_is_none_without_a_date():
    assert shape.role_start_date("no date here") is None


# query ----------------------------------------------------------------------------------


def test_overview_questions_add_the_overview_terms_to_the_search_terms():
    intent = build_intent("Tell me about Gonzalo", DEFAULT_RULES)

    assert intent is not None
    assert intent.overview
    assert {"tell", *DEFAULT_RULES.overview_terms} <= intent.terms


def test_repository_flag_follows_the_repository_vocabulary():
    assert build_intent("Show the repository", DEFAULT_RULES).repository_question is True
    assert build_intent("Latency", DEFAULT_RULES).repository_question is False


# candidates -----------------------------------------------------------------------------


def test_unknown_affiliation_requires_every_token_in_the_corpus():
    corpus = make_corpus([make_chunk("a", PROJECTS, "Acme")])

    assert unknown_affiliation(corpus, None) is False
    assert unknown_affiliation(corpus, "") is False
    assert unknown_affiliation(corpus, "Acme") is False
    assert unknown_affiliation(corpus, "Zzyzx") is True
    assert unknown_affiliation(corpus, "Acme Zzyzx") is True


def test_assistant_knowledge_is_in_scope_but_other_non_profile_files_are_not():
    intent = build_intent("Latency", DEFAULT_RULES)
    chunks = [
        make_chunk("readme", "README.md", "Latency"),
        make_chunk("knowledge", "public/assistant-knowledge.json", "Latency"),
    ]

    eligible = eligible_chunks(make_corpus(chunks), intent, "en", DEFAULT_RULES)

    assert set(eligible.chunks) == {"knowledge"}


def test_an_out_of_scope_chunk_does_not_stop_the_scan():
    intent = build_intent("Latency", DEFAULT_RULES)
    chunks = [make_chunk("readme", "README.md", "Latency"), make_chunk("p", PROJECTS, "Latency")]

    eligible = eligible_chunks(make_corpus(chunks), intent, "en", DEFAULT_RULES)

    assert set(eligible.chunks) == {"p"}


def test_a_profile_in_another_locale_is_preferred_only_without_the_requested_locale():
    spanish = make_chunk("es", "content/es/projects.ts", "x")

    both = make_corpus(
        [spanish], extra_paths=["content/en/projects.ts", "src/content/en/projects.ts"]
    )
    only_spanish = make_corpus([spanish])

    assert _preferred(spanish, both, "en") is False
    assert _preferred(spanish, only_spanish, "en") is True
    assert _preferred(spanish, both, "es") is True


def test_spoken_language_boost_needs_all_three_conditions():
    asking = tokens("What languages does he speak?")
    assert _spoken_languages_boost(make_chunk("a", PROFILE, 'language: "English"'), asking)
    assert not _spoken_languages_boost(make_chunk("b", PROFILE, "no field"), asking)
    assert not _spoken_languages_boost(make_chunk("c", PROJECTS, 'language: "English"'), asking)
    assert not _spoken_languages_boost(
        make_chunk("d", PROFILE, 'language: "English"'), tokens("Latency")
    )


def test_company_boost_needs_experience_company_match_and_contributions():
    terms = tokens("What did he build at Acme?")
    body = 'company: "Acme", contributions: []'
    assert _company_boost(make_chunk("a", EXPERIENCE, body), terms)
    assert not _company_boost(make_chunk("b", PROJECTS, body), terms)
    assert not _company_boost(make_chunk("c", EXPERIENCE, 'company: "Acme"'), terms)
    assert not _company_boost(
        make_chunk("d", EXPERIENCE, 'company: "Beta", contributions: []'), terms
    )
    assert not _company_boost(make_chunk("e", PROJECTS, "contributions: []"), terms)


def _row(chunk):
    return {
        "path": chunk.path,
        "content": chunk.content,
        "start_line": chunk.start_line,
        "end_line": chunk.end_line,
        "url": chunk.url,
        "content_hash": chunk.content_hash,
    }


def test_boosts_add_to_the_lexical_score_instead_of_replacing_it():
    question = "Tell me about Gonzalo, what languages does he speak"
    intent = build_intent(question, DEFAULT_RULES)
    chunk = make_chunk("p", PROFILE, 'language: "English"')
    terms = set(intent.terms)
    base = lexical_score(_row(chunk), terms, "en")
    assert base > 0
    assert _score(chunk, _row(chunk), intent, terms, "en", DEFAULT_RULES) == base + 200

    intent = build_intent("What did he build at Acme?", DEFAULT_RULES)
    chunk = make_chunk("e", EXPERIENCE, 'company: "Acme", contributions: []')
    terms = set(intent.terms)
    base = lexical_score(_row(chunk), terms, "en")
    assert base > 0
    assert _score(chunk, _row(chunk), intent, terms, "en", DEFAULT_RULES) == base + 50


def _eligible(scores):
    return Eligible({key: make_chunk(key, "README.md", "x") for key in scores}, dict(scores))


def test_lexical_lane_orders_by_score_then_id_and_keeps_the_threshold_inclusive():
    corpus = make_corpus([])
    assert lexical_lane(corpus, _eligible({"a": 5, "b": 9, "c": 5})) == ["b", "a", "c"]
    assert lexical_lane(corpus, _eligible({"edge": 3, "low": 2.9})) == ["edge"]


def test_lexical_lane_appends_only_eligible_index_candidates():
    corpus = make_corpus([], lexical=("ghost", "z"))

    assert lexical_lane(corpus, _eligible({"a": 5, "z": 0.0})) == ["a", "z"]


def test_vector_lane_requires_lexical_support_only_for_nonsemantic_corpora():
    eligible = _eligible({"edge": 3, "low": 2})
    plain = make_corpus([], nearest=("edge", "low", "ghost"))
    semantic = make_corpus([], nearest=("edge", "low", "ghost"), semantic=True)

    assert vector_lane(plain, eligible) == ["edge"]
    assert vector_lane(semantic, eligible) == ["edge", "low"]


# fusion ---------------------------------------------------------------------------------


def test_fusion_default_offset_is_ten():
    # a: 1.0 / 10 beats b: 1.095 / 11 only while the offset is exactly 10.
    ranked = fuse([["a"], ["x", "b"]], (1.0, 1.095), {"a": 0, "b": 0, "x": 0})
    assert ranked.index("a") < ranked.index("b")


def test_fusion_rejects_mismatched_lane_and_weight_counts():
    with pytest.raises(ValueError, match="argument"):
        fuse([["a"]], (1.0, 2.0), {"a": 0})


def test_fusion_breaks_rank_ties_by_higher_score_then_id():
    assert fuse([["a"], ["b"]], (1.0, 1.0), {"a": 1, "b": 5}) == ["b", "a"]
    assert fuse([["b"], ["a"]], (1.0, 1.0), {"a": 2, "b": 2}) == ["a", "b"]


# pipeline -------------------------------------------------------------------------------


def test_single_lane_strategies_return_their_own_lane():
    lanes = (["lex"], ["vec"], ["gra"])
    for strategy, expected in (("lexical", ["lex"]), ("vector", ["vec"]), ("graph", ["gra"])):
        assert _rank(strategy, None, None, None, lanes, DEFAULT_RULES) == expected


def test_unsupported_strategy_is_rejected_with_the_documented_message():
    with pytest.raises(ValueError, match=r"^unsupported retrieval strategy"):
        PublicRetrieval(None, "nope")


class Index:
    def __init__(self, corpus, related=()):
        self.corpus, self.related = corpus, related
        self.questions, self.relationship_calls = [], []

    async def candidates(self, question):
        self.questions.append(question)
        return self.corpus

    async def relationships(self, version, terms, locale="en", expand=False):
        self.relationship_calls.append((version, set(terms), locale, expand))
        return self.related


class Ticker:
    def __init__(self, start, step):
        self.now, self.step = start, step

    def perf_counter(self):
        value = self.now
        self.now += self.step
        return value


def search(index, question, strategy="hybrid", locale="en"):
    async def run():
        stages = []
        token = measurements.set(stages)
        try:
            found = await PublicRetrieval(index, strategy).search(question, locale)
        finally:
            measurements.reset(token)
        return found, [stage.name for stage in stages]

    return asyncio.run(run())


def project_corpus():
    chunks = [make_chunk("a", PROJECTS, "Latency analysis"), make_chunk("b", PROJECTS, "Latency")]
    return make_corpus(chunks, nearest=("a",))


def test_search_passes_the_question_locale_and_terms_to_the_index():
    index = Index(project_corpus(), related=("b",))

    found, stages = search(index, "Compare latency", locale="es")

    assert index.questions == ["Compare latency"]
    expected_terms = set(build_intent("Compare latency", DEFAULT_RULES).terms)
    assert index.relationship_calls == [("v", expected_terms, "es", True)]
    assert {"vector_retrieval", "graph_retrieval"} <= set(stages)
    assert found
    assert all(evidence.commit_sha == COMMIT for evidence in found)


def test_graph_strategy_serves_the_graph_lane_without_a_relationship_question():
    index = Index(project_corpus(), related=("b",))

    found, _ = search(index, "Latency", strategy="graph")

    assert [evidence.id for evidence in found] == ["b"]
    assert index.relationship_calls[0][3] is False


def test_hybrid_search_skips_the_graph_lane_for_plain_questions():
    index = Index(project_corpus(), related=("b",))

    _, stages = search(index, "Latency")

    assert index.relationship_calls == []
    assert "graph_retrieval" not in stages


def test_search_returns_nothing_without_a_corpus_or_for_an_unknown_affiliation():
    assert search(Index(None), "Latency")[0] == ()
    assert search(Index(project_corpus()), "Latency analysis")[0]
    assert search(Index(project_corpus()), "Latency analysis at Zzyzx")[0] == ()
    # Without the hybrid re-ranking filter, the corpus check alone must reject the premise.
    assert search(Index(project_corpus()), "Latency analysis at Zzyzx", "lexical")[0] == ()


def test_search_logs_one_structured_line_with_the_measured_duration(caplog, monkeypatch):
    monkeypatch.setattr(pipeline_module, "time", Ticker(1.0, 0.1234567))
    index = Index(project_corpus(), related=("b",))

    with caplog.at_level(logging.INFO, logger="portfolio_assistant"):
        found, _ = search(index, "Compare latency")

    (record,) = [r for r in caplog.records if r.name == "portfolio_assistant"]
    assert json.loads(record.getMessage()) == {
        "operation": "retrieval",
        "strategy": "hybrid",
        "graph_expansion": True,
        "sources": len(found),
        "duration_ms": 123.5,
    }


def test_select_evidence_pins_the_commit_and_drops_the_content_hash():
    chunk = make_chunk("a", PROJECTS, "Latency")

    (evidence,) = select_evidence(["a"], {"a": chunk}, "c" * 40)

    assert evidence.commit_sha == "c" * 40
    assert not hasattr(evidence, "content_hash")


# rerank ---------------------------------------------------------------------------------


def test_affiliation_filter_keeps_exact_mentions_and_promotes_matching_companies():
    ctx = context(
        "What did he do at Acme?",
        {"a": make_chunk("a", PROJECTS, "Acme")},
    )
    assert affiliation_filter(["a"], ctx) == ["a"]

    chunks = {
        "other": make_chunk("other", PROJECTS, 'company: "Beta", Acme was mentioned'),
        "match": make_chunk("match", EXPERIENCE, 'company: "Acme"'),
    }
    ctx = context("What did he do at Acme?", chunks)
    assert affiliation_filter(["other", "match"], ctx) == ["match", "other"]


def test_exact_name_promotes_a_declaration_equal_to_the_query_terms():
    chunks = {
        "other": make_chunk("other", PROJECTS, "General"),
        "widget": make_chunk("widget", PROJECTS, 'name: "Widget"'),
    }
    ctx = context("Widget", chunks)

    assert exact_name(["other", "widget"], ctx) == ["widget", "other"]


def test_relationship_anchors_pick_the_strongest_chunk_for_each_named_subject():
    chunks = {
        "w2": make_chunk("w2", PROJECTS, "Widget plus Widget"),
        "w1": make_chunk("w1", PROJECTS, "Widget"),
        "a1": make_chunk("a1", PROJECTS, "Acme"),
    }
    scores = {"w1": 5.0, "w2": 1.0, "a1": 1.0}
    ctx = context("Compare Widget and Acme", chunks, scores)

    assert relationship_anchors(["w2", "w1", "a1"], ctx) == ["w1", "a1", "w2"]


def _role_chunks():
    return {
        "z1": make_chunk("z1", EXPERIENCE, 'company: "Alpha"', start=1),
        "b1": make_chunk("b1", PROJECTS, 'company: "Beta", startedOn: "2022-05-05"', start=1),
        "a2": make_chunk("a2", EXPERIENCE, 'startedOn: "2020-01-01"', start=2),
        "b2": make_chunk("b2", PROJECTS, "plain", start=2),
        "old": make_chunk("old", PROJECTS, 'company: "Beta", startedOn: "2019-01-01"', start=5),
        "b4": make_chunk("b4", PROJECTS, 'company: "Gamma"', start=7),
    }


def test_role_questions_anchor_the_latest_role_per_company_with_its_companion_chunk():
    ctx = context("Compare roles", _role_chunks())

    ranked = ["old", "z1", "a2", "b1", "b2", "b4"]
    assert relationship_anchors(ranked, ctx) == ["b1", "z1", "a2", "old", "b2", "b4"]


def test_role_anchors_are_not_added_when_subjects_are_named_or_no_role_term_is_present():
    chunks = _role_chunks()
    ranked = list(chunks)

    named = context("Compare Alpha roles", chunks)
    assert relationship_anchors(ranked, named)[0] == "z1"
    assert relationship_anchors(ranked, named) == ["z1", *[k for k in ranked if k != "z1"]]

    plain = context("Compare things", chunks)
    assert relationship_anchors(ranked, plain) == ranked


def test_technical_topic_anchor_prefers_the_highest_scoring_profile_match():
    chunks = {
        "t1": make_chunk("t1", PROJECTS, "LangGraph summary"),
        "t2": make_chunk("t2", PROJECTS, "LangGraph other", start=2),
    }
    ctx = context("How did he use LangGraph?", chunks, {"t1": 1.0, "t2": 9.0})

    assert technical_topic_anchors(["t1", "t2"], ctx) == ["t2", "t1"]


def test_goals_anchor_prefers_the_highest_scoring_goal_chunk():
    chunks = {
        "g2": make_chunk("g2", PROFILE, "Design goal two"),
        "g1": make_chunk("g1", PROFILE, "Design goal one", start=2),
    }
    ctx = context("What were the design goals and measurements?", chunks, {"g1": 9.0, "g2": 1.0})

    assert goals_metrics_anchor(["g2", "g1"], ctx) == ["g1", "g2"]
