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
