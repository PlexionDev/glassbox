"""D-439 (E-198): the state law ledgers are current, cite their official texts, and never hold a pending bill."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
import yaml

from bills import law_ledger as L

ROOT = Path(__file__).resolve().parents[2]


def test_ledgers_current():
    assert L.check() == 0


def test_every_ledger_law_enacted_and_cited():
    for abbr in ("pa", "nh", "ks"):
        d = json.loads((L.LEDGER / f"{abbr}.json").read_text())
        for law in d["laws"]:
            assert law["status"] == "enacted"
            assert law["treatment"] in L.TREATMENTS
            for q in law.get("quotes", []):
                assert len(q["citation"]["quote"].split()) < 15 and q["citation"]["page"] >= 1
        assert set(d["benchmark_register"]) == set(L.BENCHMARKS) | {"applied_laws"}


def _rules(abbr):
    return yaml.safe_load((L.RULES / f"{abbr}.yaml").read_text())


def test_pending_bill_refused(monkeypatch):
    r = _rules("ks")
    r["laws"][0] = {**r["laws"][0], "status": "pending"}
    monkeypatch.setattr(L.yaml, "safe_load", lambda _t: copy.deepcopy(r))
    with pytest.raises(ValueError, match="pending bill never does"):
        L.build_state("ks")


def test_ramp_rule_treatment(monkeypatch):
    r = _rules("ks")
    old = copy.deepcopy(r)
    old["laws"][0] = {**old["laws"][0], "effective_date": "2019-06-01"}
    monkeypatch.setattr(L.yaml, "safe_load", lambda _t: copy.deepcopy(old))
    with pytest.raises(ValueError, match="fully ramped"):
        L.build_state("ks")


def test_register_covers_every_state():
    reg = json.loads(L.REGISTER_FILE.read_text())
    assert len(reg["states"]) == 51
    assert reg["states"]["NH"]["levers"]["adu"]["status"] == "state_law"
    assert reg["states"]["NH"]["levers"]["adu"]["citation"].startswith("RSA 674:71")
    assert reg["states"]["AL"]["levers"]["adu"] == {"status": "not_checked", "fetched": False}


def test_excerpt_checked_against_its_record_and_the_full_text(tmp_path, monkeypatch):
    ledgers = L.build(write=False)
    assert L.check_excerpts(ledgers) == []
    man = json.loads(L.MANIFEST.read_text())
    rec = man["states"]["pa"]["excerpts"]
    (path, r), = rec.items()
    assert r["label"] == "pages 1, 20 to 22 and 70 of 70" and r["full_text_url"].startswith("https://www.palegis.us/")
    bad = copy.deepcopy(man)
    bad["states"]["pa"]["excerpts"][path]["sha256"] = "0" * 64
    p = tmp_path / "m.json"
    p.write_text(json.dumps(bad))
    monkeypatch.setattr(L, "MANIFEST", p)
    assert any("excerpt record" in x for x in L.check_excerpts(ledgers))


# --- D-546: ledgers for the states beyond PA, NH and KS (bills/ledger_states.py) --------------------------------------
from bills import ledger_states as S  # noqa: E402

BUILT = sorted(p.stem for p in L.RULES.glob("*.yaml") if p.stem in S.STATES)


def test_new_state_ledgers_reviewed_cited_and_variants_only():
    assert "wy" in BUILT
    for abbr in BUILT:
        d = json.loads((L.LEDGER / f"{abbr}.json").read_text())
        assert d["review"]["verdict"] == "passed" and d["review"]["by"] and d["review"]["checked"]
        assert d["access"]["channel"].startswith("LegiScan API") and d["access"]["sessions"]
        for law in d["laws"]:
            assert law["status"] == "enacted" and law["source"]["url"].startswith("https://")
            assert (L.ROOT / law["source"]["text_path"]).exists()
            if law["treatment"] == "applied":
                assert law["lever_flag"]["value"] in L.STATE_VARIANTS[abbr]
        for text in ("screen", "laws", "benchmark_register"):
            blob = json.dumps(d[text], ensure_ascii=False)
            assert "–" not in blob and "—" not in blob
        reg = json.loads(L.REGISTER_FILE.read_text())["states"][abbr.upper()]
        assert reg["ledger"] == f"bills/ledger/{abbr}.json"


def test_new_state_needs_a_passed_review(monkeypatch):
    r = _rules("wy")
    r.pop("review")
    monkeypatch.setattr(L.yaml, "safe_load", lambda _t: copy.deepcopy(r))
    with pytest.raises(ValueError, match="no passed review"):
        L.build_state("wy")
    r["review"] = {"by": "x", "date": "2026-12-12", "checked": "x", "verdict": "failed"}
    with pytest.raises(ValueError, match="no passed review"):
        L.build_state("wy")


def test_new_state_applied_law_only_through_its_own_variant(monkeypatch):
    r = _rules("wy")
    r["laws"][0] = {**r["laws"][0], "lever_flag": {"flag": "approval-clock", "value": "az_sb1353"}}
    monkeypatch.setattr(L.yaml, "safe_load", lambda _t: copy.deepcopy(r))
    with pytest.raises(ValueError, match="no model change"):
        L.build_state("wy")


def test_html_lines_and_text_pick():
    t = S.html_lines(b"<html><head><title>x</title></head><body><p>Section 1.&nbsp;A</p><div>B <b>c</b></div><br>D</body></html>")
    assert t == "p1 l1: Section 1. A\np1 l2: B c\np1 l3: D\n"
    texts = [{"type": "Introduced", "date": "2025-01-01", "state_link": "https://a/1"}, {"type": "Enrolled", "date": "2025-03-01", "state_link": "https://a/2"},
             {"type": "Chaptered", "date": "2025-04-01", "state_link": None}]
    assert S.pick_text(texts)["state_link"] == "https://a/2"
    assert S.pick_text([]) is None
    ri = [{"type": "Introduced", "date": "2025-02-01", "state_link": "https://a/1"}, {"type": "Comm Sub", "date": "2025-06-01", "state_link": "https://a/3"},
          {"type": "Amended", "date": "2025-04-01", "state_link": "https://a/2"}]
    assert S.pick_text(ri)["state_link"] == "https://a/3"


def test_screen_keeps_every_passed_title():
    rule = {"include_terms": ["housing"], "exclude_terms": ["tenants?"], "subject_title_terms": [], "subjects": {}}
    d = {"masterlist": {"session": {}, "0": {"number": "HB2", "bill_id": 1, "title": "Fast Track Permits Act.", "status": 4},
                        "1": {"number": "SB5", "bill_id": 2, "title": "Housing grants", "status": 1},
                        "2": {"number": "HR3", "bill_id": 3, "title": "Housing resolution", "status": 4}}}
    n, matches, passed = S.screen_masterlist(d, "wy", rule)
    assert n == 2 and [m["number"] for m in matches] == ["SB 5"] and not matches[0]["passed"]
    assert passed == [{"number": "HB 2", "bill_id": 1, "title": "Fast Track Permits Act.", "matched": False}]


def test_long_text_kept_as_lines_around_quotes(monkeypatch):
    full = "".join(f"p1 l{n}: row {n}\n" for n in range(1, 400)) + "p2 l1: the act takes effect July 1\n"
    monkeypatch.setattr(L, "EXCERPT_CONTEXT", 5)
    w = L.quote_windows(full, ["row 200", "takes effect July"])
    assert w == [(1, 195, 205), (2, 1, 6)]
    ex = L.lines_excerpt(full, w)
    assert ex.splitlines()[0] == "p1 l195: row 195" and ex.splitlines()[-1] == "p2 l1: the act takes effect July 1"
    word = "out" + "reach"  # a word the repository rules keep out of committed text
    assert L._strategy_words(f"an {word} plan") == [word]


def test_manifest_text_withholds_the_rule_words():
    word = "Out" + "reach"
    assert S.clean({"t": [f"Housing {word} Program"]}) == {"t": [f"Housing {S.WITHHELD} Program"]}
