"""The statute register (D-105) is well formed: verdicts, quote length, hashes, and the table is current."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("statute_register", ROOT / "tools/statute_register.py")
sr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sr)

REG = json.loads((ROOT / "validation/statute_register.json").read_text())


def test_register_valid():
    assert sr.validate(REG["statutes"]) == []


def test_every_entry_has_a_source_or_is_secondary_or_not_found():
    for e in REG["statutes"]:
        if e["overall_verdict"] in ("verified", "corrected", "not enacted"):
            assert any(s.get("sha256_text") or s.get("sha256_raw") for s in e["sources"]), e["id"]


def test_table_is_current():
    assert (ROOT / "docs/STATUTE-REGISTER.md").read_text() == sr.render(REG)


def test_validate_catches_long_quote_and_missing_correction():
    bad = [{"id": "X", "lever": "lihtc", "overall_verdict": "corrected", "sources": [],
            "claims": [{"verdict": "corrected", "quotes": [{"section": "s", "text": " ".join(["w"] * 15)}]}]}]
    errs = sr.validate(bad)
    assert any("quote over" in e for e in errs) and any("without a correction" in e for e in errs)


def test_check_hashes_and_quotes(tmp_path):
    import hashlib
    text = "Sec. 2. (a) A city may not require\n12   a lot larger than 3,000 square feet.\n"
    (tmp_path / "t.txt").write_text(text)
    h = hashlib.sha256(text.encode()).hexdigest()
    entry = {"id": "T", "sources": [{"text_file": "t.txt", "sha256_text": h}],
             "claims": [{"quotes": [{"section": "Sec. 2(a)", "text": "require a lot larger than 3,000 square feet"}]}]}
    assert sr.check([entry], root=tmp_path) == []
    entry["claims"][0]["quotes"].append({"section": "x", "text": "larger than 5,000 square feet"})
    entry["sources"][0]["sha256_text"] = "0" * 64
    errs = sr.check([entry], root=tmp_path)
    assert any("hash differs" in e for e in errs) and any("5,000" in e for e in errs)


def test_overall_verdict_is_worst_claim():
    e = {"id": "W", "lever": "lihtc", "overall_verdict": "verified", "sources": [],
         "claims": [{"verdict": "verified", "quotes": []},
                    {"verdict": "not enacted", "quotes": []},
                    {"verdict": "unverified, secondary only", "estimate": True, "quotes": []}]}
    assert any("worst claim verdict 'not enacted'" in x for x in sr.validate([e]))


def test_fl_sb1730_religious_parcels_are_may_approve_not_by_right():
    """SB 1730 (2025) puts religious-institution parcels in s.125.01055(6) and s.166.04151(6), where the governing
    body 'may approve' affordable housing: a discretionary approval, which the register must not call by right."""
    e = next(x for x in REG["statutes"] if x["id"] == "FL-SB1730-2025")
    notes = e.get("notes", "")
    assert "may approve" in notes and "not a by-right use" in notes
    assert "by-right affordable housing on religious" not in json.dumps(e)
