"""Trap catalog (GENERATORS-SPEC Part 1, Agent C; D-291): schema, fixtures, wording rules and the citation check, offline."""

import json
import re
from pathlib import Path

import pytest
import yaml

from pipeline import citation_access as access
from pipeline import trap_citations, traps

ROOT = Path(__file__).resolve().parents[2]
KB = ROOT / "knowledge" / "traps"
CATALOG = traps.load_catalog()
SOURCES = json.loads((KB / "sources.json").read_text())
FIXTURES = json.loads((KB / "fixtures.json").read_text())["fixtures"]
CHECKS = json.loads((KB / "citation_checks.json").read_text())
BIB = {s["id"]: s for s in SOURCES["sources"]}

STARTING_LIST = ["Capacity mistaken for construction", "Ignoring substitution", "Selection bias in reform places",
                 "Crediting policy for what the economy did", "Ignoring lags between law and building",
                 "Extrapolating beyond the evidence", "Single numbers without uncertainty", "Ignoring private restrictions",
                 "Ignoring financing and code cliffs", "Announced versus implemented policy", "Double counting across policies"]
RULES = yaml.safe_load((ROOT / "tools/rules/config.yaml").read_text())
BANNED = re.compile("|".join(RULES["banned_copy_patterns"]), re.I)
BANNED_CASE = re.compile("|".join(RULES["banned_copy_case_sensitive"]))
DASHES = re.compile("[–—]")


def _strings(obj, skip=("shared_patterns", "signals", "requires", "requires_distinct", "clearers", "patterns", "verify")):
    """Every prose string in a JSON object (regex fields skipped)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k not in skip:
                yield from _strings(v, skip)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v, skip)
    elif isinstance(obj, str):
        yield obj


def test_twenty_one_traps_with_starting_list_first():
    ids = [t["id"] for t in CATALOG["traps"]]
    assert ids == [f"T{i:02d}" for i in range(1, 22)]
    assert [t["name"] for t in CATALOG["traps"][:11]] == STARTING_LIST
    assert len({t["slug"] for t in CATALOG["traps"]}) == 21


def test_every_entry_has_the_schema_fields():
    need = {"id", "slug", "name", "definition", "how_it_shows_up", "applies_to", "detection", "address",
            "glassbox_exposure", "sources", "internal_evidence", "related", "internal_only", "fixtures", "review"}
    for t in CATALOG["traps"]:
        assert need <= set(t), t["id"]
        assert len(t["definition"].split()) <= 60, t["id"]
        assert t["how_it_shows_up"] and t["internal_evidence"], t["id"]
        assert t["detection"]["study"]["check_id"] == f"S-{t['id']}"
        assert t["detection"]["claim"]["check_id"] == f"C-{t['id']}"
        assert t["address"]["study"] and t["address"]["claim"]
        assert set(t["related"]) <= {x["id"] for x in CATALOG["traps"]} - {t["id"]}


def test_study_checks_cover_the_catalog_exactly():
    assert set(traps.STUDY_CHECKS) == {t["detection"]["study"]["check_id"] for t in CATALOG["traps"]}


def test_claim_checks_need_two_signals_d291():
    for t in CATALOG["traps"]:
        assert len(t["detection"]["claim"]["signals"]) >= 2, t["id"]
    spec = {"signals": {"a": r"\balpha\b", "b": r"\bbeta\b"}}
    assert traps.claim_outcome(spec, "alpha beta", {})["outcome"] == traps.APPLIES
    assert traps.claim_outcome(spec, "alpha only", {})["outcome"] == traps.MAY
    assert traps.claim_outcome(spec, "neither", {})["outcome"] == traps.NOT_DETECTED
    spec["clearers"] = [r"\bgamma\b"]
    assert traps.claim_outcome(spec, "alpha beta gamma", {})["outcome"] == traps.NOT_DETECTED


def test_sources_resolve_and_only_t18_is_internal_only():
    for t in CATALOG["traps"]:
        for s in t["sources"]:
            assert s["bib_id"] in BIB, (t["id"], s["bib_id"])
        if t["id"] == "T18":
            assert t["internal_only"] and not t["sources"]
        else:
            assert not t["internal_only"] and t["sources"], t["id"]
    used = {s["bib_id"] for t in CATALOG["traps"] for s in t["sources"]}
    assert used == set(BIB), set(BIB) - used


@pytest.mark.parametrize("fx", FIXTURES, ids=lambda f: f"{f['trap']}-{f['mode']}-{f['polarity']}")
def test_fixture(fx):
    if fx["mode"] == "study":
        got = traps.check_study(fx["run"], fx["text"], fx["context"], CATALOG)[fx["trap"]]
    else:
        got = traps.check_claim(fx["text"], CATALOG)[fx["trap"]]["outcome"]
    assert got == fx["expected"]


def test_each_check_has_one_positive_and_one_negative_example():
    have = {(f["trap"], f["mode"], f["polarity"]) for f in FIXTURES}
    for t in CATALOG["traps"]:
        for mode in ("study", "claim"):
            assert (t["id"], mode, "positive") in have and (t["id"], mode, "negative") in have, (t["id"], mode)
        assert (t["id"], "study", "missing") in have
        assert t["id"] == "T20" or (t["id"], "study", "empty") in have


def test_negative_study_context_clears_every_trap():
    neg = next(f for f in FIXTURES if f["mode"] == "study" and f["polarity"] == "negative" and f["trap"] == "T01")
    assert set(traps.check_study(neg["run"], neg["text"], neg["context"], CATALOG).values()) == {traps.NOT_APPLICABLE}


def test_missing_inputs_fail_closed():
    out = traps.check_study({}, None, {}, CATALOG)
    assert set(out.values()) == {traps.CANNOT}
    ok, open_ = traps.trap_check(out, set())
    assert not ok and len(open_) == 21
    ok, open_ = traps.trap_check(out, {t["id"] for t in CATALOG["traps"]})
    assert ok and not open_


def test_wording_rules_on_catalog_and_sources():
    """R19 (read from the Rules Gate config) and no em or en dashes, on every string generated text can draw on."""
    docs = (CATALOG, SOURCES, CHECKS, {"f": [f.get("text", "") for f in FIXTURES]}, {"h": trap_citations.HOSTS})
    for doc in docs:
        for s in _strings(doc):
            assert not DASHES.search(s), s[:80]
            assert not BANNED.search(s) and not BANNED_CASE.search(s), s[:80]
    for md in ("REVIEW.md", "SPOT-CHECK.md"):
        text = (KB / md).read_text()
        assert not DASHES.search(text) and not BANNED.search(text) and not BANNED_CASE.search(text), md


def test_summaries_own_words_no_quotes_and_basis_matches_access():
    assert SOURCES["sources"]
    for s in SOURCES["sources"]:
        assert len(s["summary"].split()) <= 80, s["id"]
        assert not re.search("[\"“”]", s["summary"]), s["id"]
        assert s["access"] in SOURCES["access_labels"], s["id"]
        if s["access"] == "abstract_only":
            assert s["summary_basis"].startswith("abstract"), s["id"]
            assert s["verify"].get("abstract_from") in ("crossref", "openalex"), s["id"]


def test_every_source_confirmed_by_the_citation_check():
    got = {c["id"]: c for c in CHECKS["checks"]}
    assert set(got) == set(BIB)
    assert all(c["matched"] and not c["missing"] for c in got.values())
    assert {h["id"] for h in CHECKS["hosts"]} == {h["id"] for h in trap_citations.HOSTS}


# ---------------------------------------------------------------- trap_citations offline

CROSSREF_TERMS = ("<html><body><p>The majority of metadata is considered to be ‘facts’ which are not copyrightable and are thus in "
                  "the public domain (CC0). The agreement we have with our members permits us to distribute abstracts, but they "
                  "retain the license under which they were published. We release any Crossref-generated data, including "
                  "aggregations, as public domain material. In summary</p></body></html>")


def _fetch(pages):
    def fetch(url):
        if url.endswith("/robots.txt"):
            return b"User-agent: *\nAllow: /\n"
        return pages[url]
    return fetch


def _mini(volume="9"):
    src = {"sources": [
        {"id": "a1", "doi": "10.1234/x", "verify": {"method": "crossref", "title": "A Title?", "family_names": ["Doe"], "volume": volume, "abstract_from": "crossref"}},
        {"id": "r1", "url": "https://ternercenter.berkeley.edu/r/", "verify": {"method": "landing", "patterns": ["Report Name", "PUBLISHED ON May 1, 2020"]}},
        {"id": "g1", "url": "https://www.govinfo.gov/x.xml", "verify": {"method": "rules_register", "rule_id": "rule_x"}}]}
    rules = {"rules": [{"id": "rule_x", "status": "sourced", "sources": [{"url": "https://www.govinfo.gov/x.xml", "anchor_verified": True, "retrieved": "2026-10-21"}]}]}
    work = {"message": {"title": ["A title?"], "author": [{"family": "Doe"}], "volume": "9", "license": [], "abstract": "<jats:p>Some abstract.</jats:p>"}}
    pages = {"https://www.crossref.org/documentation/retrieve-metadata/": CROSSREF_TERMS.encode(),
             "https://api.crossref.org/works/10.1234/x": json.dumps(work).encode(),
             "https://ternercenter.berkeley.edu/r/": b"<html><body><h1>Report Name</h1> PUBLISHED ON May 1, 2020</body></html>"}
    return src, rules, pages


def test_citation_check_matches_offline(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    src, rules, pages = _mini()
    rec = trap_citations.run(src, rules, fetch=_fetch(pages), today="2026-10-25")
    assert [c["matched"] for c in rec["checks"]] == [True, True, True]
    assert rec["checks"][0]["abstract_available"] is True


def test_citation_check_reports_a_wrong_volume_and_missing_anchor(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    src, rules, pages = _mini(volume="10")
    rules["rules"][0]["sources"][0]["anchor_verified"] = False
    rec = trap_citations.run(src, rules, fetch=_fetch(pages), today="2026-10-25")
    assert not rec["checks"][0]["matched"] and "volume" in rec["checks"][0]["missing"][0]
    assert not rec["checks"][2]["matched"]


def test_citation_check_stops_when_crossref_terms_change(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    src, rules, pages = _mini()
    pages["https://www.crossref.org/documentation/retrieve-metadata/"] = CROSSREF_TERMS.replace("public domain (CC0)", "licensed").encode()
    with pytest.raises(access.TermsChanged):
        trap_citations.run(src, rules, fetch=_fetch(pages), today="2026-10-25")


class _Headers(dict):
    def get_all(self, k):
        return [self[k]] if k in self else []


def test_citation_check_openalex_abstract_path(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    src, rules, pages = _mini()
    src["sources"][0]["verify"]["abstract_from"] = "openalex"
    pages["https://api.openalex.org/works/doi:10.1234/x"] = json.dumps({"abstract_inverted_index": {}}).encode()
    rec = trap_citations.run(src, rules, fetch=_fetch(pages), today="2026-10-25")
    assert not rec["checks"][0]["matched"] and "abstract" in rec["checks"][0]["missing"][-1]


def test_citation_check_refuses_robots_ai_agent_block(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    src, rules, pages = _mini()
    base = _fetch(pages)

    def fetch(url):
        if url == "https://ternercenter.berkeley.edu/robots.txt":
            return b"User-agent: ClaudeBot\nDisallow: /\n"
        return base(url)
    with pytest.raises(PermissionError):
        trap_citations.run(src, rules, fetch=fetch, today="2026-10-25")


def test_citation_check_refuses_ai_signal_in_response(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    src, rules, pages = _mini()
    pages["https://ternercenter.berkeley.edu/r/"] = b'<html><head><meta name="robots" content="noai"></head><body>Report Name PUBLISHED ON May 1, 2020</body></html>'
    with pytest.raises(PermissionError):
        trap_citations.run(src, rules, fetch=_fetch(pages), today="2026-10-25")


def test_citation_check_refuses_uncleared_host_and_bad_doi(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    src, rules, pages = _mini()
    src["sources"][1]["url"] = "https://elsewhere.example.org/r/"
    with pytest.raises(PermissionError):
        trap_citations.run(src, rules, fetch=_fetch(pages), today="2026-10-25")
    src, rules, pages = _mini()
    src["sources"][0]["doi"] = "10.1234/../../x"
    with pytest.raises(ValueError):
        trap_citations.run(src, rules, fetch=_fetch(pages), today="2026-10-25")
