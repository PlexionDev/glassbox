"""Economics style guide knowledge base (knowledge/econ-style/, GENERATORS-SPEC Part 1 Agent B, D-291)."""

import datetime as dt
import json

from pipeline import kb_econ_style as K


def test_items_trace_to_two_read_verified_sources():
    checklist, sources = K.load()
    assert K.structure_problems(checklist, sources, today=dt.date(2026, 10, 25)) == []
    assert len(checklist["items"]) >= 40


def test_new_sources_verified_by_doi_record():
    _, sources = K.load()
    new = [s for s in sources["sources"] if s["in_repo"] is None]
    assert len(new) == 11
    for s in new:
        assert s["verified"]["status"] == "verified" and "crossref.org/works/" in s["verified"]["url"], s["id"]


def test_wording_r19_dashes_and_quotes():
    pats = K.r19_patterns()
    for path in (K.CHECKLIST, K.SOURCES, K.GUIDE, K.KB / "REVIEW.md"):
        assert K.wording_problems(path.name, K.file_text(path), pats) == [], path.name


def test_guide_matches_rendering():
    checklist, sources = K.load()
    assert K.GUIDE.read_text() == K.render(checklist, sources)


def test_paraphrase_scores_present_and_unflagged():
    checklist, _ = K.load()
    limit = checklist["paraphrase_method"]["cosine_limit"]
    for it in checklist["items"]:
        p = it["paraphrase"]
        assert not p["flags"], it["id"]
        assert p["max_shared_run_words"] <= K.MAX_SHARED_RUN and p["ngram5_share"] <= K.MAX_SHINGLE_SHARE
        assert p["max_window_cosine"] <= limit


def test_constant_dollar_ruling_reflected():
    checklist, _ = K.load()
    text = " ".join(K.item_text(i) for i in checklist["items"] if i["category"] in ("D", "F"))
    assert "BLS" in text and "base year" in text and "nominal" in text and "D-291" in text


def test_paraphrase_metrics():
    src = K.words("the quick brown fox jumps over the lazy dog near the river bank today")
    assert K.longest_shared_run(K.words("a quick brown fox jumps over a cat"), src) == 5
    assert K.longest_shared_run(K.words("nothing here matches at all"), src) == 0
    assert K.shingle_share(K.words("quick brown fox jumps over"), src) == 1.0
    assert K.flagged({"max_shared_run_words": 8, "ngram5_share": 0.0, "max_window_cosine": 0.1}, 0.6)
    assert not K.flagged({"max_shared_run_words": 7, "ngram5_share": 0.02, "max_window_cosine": 0.6}, 0.6)


def test_wording_check_catches_problems():
    pats = K.r19_patterns()
    assert K.wording_problems("x", "we predict — “hi”", pats)
    assert K.wording_problems("x", "an estimate, 80% range", pats) == []


def test_structure_check_catches_single_source_and_unread_source():
    checklist, sources = K.load()
    bad = json.loads(json.dumps(checklist))
    bad["items"][0]["traces"] = bad["items"][0]["traces"][:1]
    assert any("fewer than two" in p for p in K.structure_problems(bad, sources, today=dt.date(2026, 10, 25)))
    bad = json.loads(json.dumps(checklist))
    bad["items"][0]["traces"][0]["source"] = "L22"  # verified, metadata only
    assert any("was not read" in p for p in K.structure_problems(bad, sources, today=dt.date(2026, 10, 25)))
    assert any("more than 365 days" in p for p in K.structure_problems(checklist, sources, today=dt.date(2027, 11, 1)))


def test_verify_uses_the_citation_gate_offline():
    """The DOI check runs through pipeline/citation_check.py with a stub fetch (no network in tests)."""
    _, sources = K.load()
    one = {"access_sources": sources["access_sources"], "sources": [s for s in sources["sources"] if s["id"] == "L26"]}
    terms_page = ("<html><body>No sign-up is required to use the REST API, and almost none of the metadata is subject to copyright, "
                  "and you may use it for any purpose. Some abstracts contained in the metadata may be subject to copyright by "
                  "publishers or authors. Quick start</body></html>").encode()
    record = json.dumps({"message": {"title": ["What's trending in difference-in-differences?"], "author": [{"family": "Roth"}],
                                     "container-title": ["Journal of Econometrics"]}}).encode()

    def fetch(url):
        if url.endswith("robots.txt"):
            return b""
        return terms_page if "documentation" in url else record
    rec = K.verify(one, fetch=fetch, today="2026-10-25")
    assert [c["matched"] for c in rec["checks"]] == [True]


def test_single_quotes_inside_word_bans_and_dashes():
    pats = K.r19_patterns()
    assert K.wording_problems("x", "the city chose to ‘upzone’ land", pats)
    assert K.wording_problems("x", "a reengineered method", pats)
    assert K.wording_problems("x", "supply -- demand", pats)
    assert K.wording_problems("x", "Glassbox's O'Regan run --frozen", pats) == []


def test_missing_reading_copy_and_stale_scores_fail():
    checklist, sources = K.load()
    today = dt.date(2026, 10, 25)
    bad = json.loads(json.dumps(sources))
    next(s for s in bad["sources"] if s["id"] == "L01")["read"]["cache_files"] = []
    assert any("no reading copy" in p for p in K.structure_problems(checklist, bad, today=today))
    edited = json.loads(json.dumps(checklist))
    edited["items"][0]["rule"] += " Extra words."
    assert any("stale" in p for p in K.structure_problems(edited, sources, today=today))


def test_normalise_joins_ligatures_and_broken_words():
    assert K.words("ﬁnd the treat-\nment") == ["find", "the", "treatment"]
