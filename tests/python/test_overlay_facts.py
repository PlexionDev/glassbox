"""D-253 (Paul, 2026-10-21): "facts allowed, settings blocked". Overlays may set case facts only; every model setting
comes from production. Field names and classes only: no overlay value, outcome or sealed note is read here."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from pipeline import override_settings as ov

ROOT = Path(__file__).resolve().parents[2]
CLASSES = json.loads(ov.CLASSES.read_text())
FRESH = [c["id"] for c in json.loads((ROOT / "validation/retrocasts/fresh_cases.json").read_text())["cases"]]


def case_folders() -> list[str]:
    return sorted(p.name for p in (ROOT / "validation/retrocasts").iterdir() if p.is_dir() and ov.overlay_files(p.name))


def test_no_overlay_sets_a_model_setting():
    """Fresh cases and every future retrocast, every refit overlay file: a field that is not a case fact fails; a pending
    field fails unless its overlay is marked pending under D-253 (which blocks pre-registration). The cases scored before
    D-252 (validation/retrocasts/override_settings_labels.json) and the smoke case (never scored) are the only exceptions."""
    assert len(ov.SCORED_BEFORE_D252) == 6
    bad = {}
    for c in case_folders():
        if c in ov.SCORED_BEFORE_D252 | ov.SMOKE:
            continue
        for f in ov.overlay_files(c):
            k = ov.overlay_classes(c, f)
            v = k["setting"] + ([] if ov.overlay_pending_marked(f) else k["pending"])
            if v:
                bad[str(f.relative_to(ROOT))] = v
    assert not bad, f"overlays set model settings (D-253): {bad}"


def test_a_fact_must_read_as_a_rule_value(tmp_path):
    f = tmp_path / "overlay.yaml"
    f.write_text("version: retrocast-refit-x\nparameters:\n  - id: parking_spaces_required_per_unit\n    value: 1.5\n"
                 "    distribution: { type: uniform, min: 1, max: 2 }\n    evidence: judgment\n")
    assert ov.overlay_classes("x", f)["setting"] == ["parking_spaces_required_per_unit"]


def test_fresh_overlays_pass_as_classified():
    # D-255: final classification, nothing pending; the overlays keep only facts production consumes.
    expected_pending = {"raleigh_missing_middle_2021": [], "grand_rapids_housing_now_2018": []}
    expected_facts = {"raleigh_missing_middle_2021": ["parking_spaces_required_per_unit"], "grand_rapids_housing_now_2018": []}
    for c in FRESH:
        k = ov.overlay_classes(c)
        assert k["setting"] == [], (c, k)
        assert sorted(k["pending"]) == sorted(expected_pending[c]), (c, k)
        assert sorted(k["fact"]) == expected_facts[c], (c, k)
        status = str((yaml.safe_load((ROOT / f"validation/retrocasts/{c}/overlay.yaml").read_text()) or {}).get("status", ""))
        assert status == "", f"{c}: approved as it stands, case facts only (Paul, 2026-10-22, D-275): no status line"


def test_every_overlay_field_is_classified_in_the_field_table():
    doc = (ROOT / "docs/FRESH-CASE-OVERLAY-FIELDS.md").read_text()
    for c in FRESH:
        for i in sum(ov.overlay_classes(c).values(), []):
            assert f"`{i}`" in doc, (c, i)
    for i in CLASSES["settings"]:
        assert i not in CLASSES["facts"]


def test_fresh_cases_never_take_the_override_flag():
    src = (ROOT / "cli/override-settings.ts").read_text()
    assert "never allowed for a fresh case" in src and "fresh: !!caseId && freshIds.includes(caseId)" in (ROOT / "cli/run.ts").read_text()


def test_classification_is_final_and_unconsumed_facts_are_recorded():
    assert CLASSES["ambiguous_pending_paul"] == {}
    assert "place_sf_only_share" in CLASSES["settings"]
    gr = CLASSES["recorded_case_facts_not_consumed"]["grand_rapids_housing_now_2018"]
    assert gr["parking_two_family_per_unit"]["value"] == 2.0 and gr["parking_multiple_family_per_unit"]["value"] == 1.5
    for f in ("parking_two_family_per_unit", "parking_multiple_family_per_unit"):
        assert "Table 5.10.04.C" in gr[f]["source"]


def test_fresh_case_refuses_a_revised_history_adu_table():
    """D-255: a fresh case's pre-cutoff ADU rate must be computed from data as published; cli/run.ts refuses a fresh-case
    as-of run whose California ADU table is not real-time (fresh as-of builds are never run here, so the check is on
    the guard's presence and its condition)."""
    src = (ROOT / "cli/run.ts").read_text()
    i = src.index("D-255: a fresh case's pre-cutoff ADU rate")
    block = src[i:i + 700]
    assert 'freshIds.includes(caseId)' in block and 'status !== "real_time"' in block and "throw new Error" in block
    assert src.index("D-255: a fresh case's pre-cutoff ADU rate") < src.index('if (aduCalibration.length === 0) throw new Error(asOf')


def test_d257_drafts_and_the_archive_attempt():
    """D-257: both drafts carry the required disclosures; the Internet Archive attempt sent no data query unless its
    terms were read and found to allow it."""
    att = json.loads((ROOT / "validation/fresh_adu/wayback_attempt.json").read_text())
    if not att["terms"]["readable_by_script"]:
        assert att["result"]["cdx_queries_sent"] == 0 and "search" not in att
    for c in FRESH:
        t = (ROOT / f"validation/fresh_adu/{c}_prereg_DRAFT.md").read_text()
        for need in ("DRAFT, not a pre-registration", "ADU component: omitted", "Did the reform include ADUs?", "bias the forecast low",
                     "Every model setting comes from production", "model-freeze-3"):
            assert need in t, (c, need)
        # D-280/D-281: the drafts stay drafts; the pre-registration itself was made from model-freeze-3 and pushed
        pre = ROOT / f"validation/retrocasts/{c}/prereg.json"
        assert not pre.exists() or json.loads(pre.read_text()).get("freeze_tag") == "model-freeze-3"
    assert "not used" in (ROOT / "validation/fresh_adu/grand_rapids_housing_now_2018_prereg_DRAFT.md").read_text()


def test_archive_search_refuses_before_any_fetch(tmp_path, monkeypatch):
    from pipeline import fresh_adu_wayback as fw
    import pytest
    rec = tmp_path / "attempt.json"
    rec.write_text(json.dumps({"terms": {"readable_by_script": False}, "terms_assessment": {"allows": None}}))
    monkeypatch.setattr(fw, "OUT", rec)
    monkeypatch.setattr(fw, "fetch_bytes", lambda *a, **k: (_ for _ in ()).throw(AssertionError("fetched")))
    with pytest.raises(SystemExit, match="no CDX query is sent"):
        fw.search()


def test_d261_ordinance_findings_recorded_in_both_drafts():
    f = json.loads((ROOT / "validation/fresh_adu/ordinance_findings.json").read_text())["findings"]
    assert f["grand_rapids_housing_now_2018"]["changed_adu_rules"] == "partly"
    assert f["raleigh_missing_middle_2021"]["changed_adu_rules"] == "partly"  # D-265
    assert "1.5.2.F.2" in (ROOT / "validation/fresh_adu/raleigh_missing_middle_2021_prereg_DRAFT.md").read_text()
    src = json.loads((ROOT / "validation/fresh_adu/ordinance_sources.json").read_text())["cases"]
    assert "refused" in src["raleigh_missing_middle_2021"]["docs"]["TC-5-20 (ordinance 263-TC-451) text change as presented to City Council"]
    assert json.loads((ROOT / "validation/fresh_adu/wayback_attempt.json").read_text())["ruling_d261"]["wayback_queries_ever_sent"] == 0
    for c in FRESH:
        t = (ROOT / f"validation/fresh_adu/{c}_prereg_DRAFT.md").read_text()
        assert "D-261" in t and "never included an ADU term" in t
    assert "5.9.03" in (ROOT / "validation/fresh_adu/grand_rapids_housing_now_2018_prereg_DRAFT.md").read_text()



def test_ordinance_fetch_records_a_guard_refusal_and_fetches_nothing_after_it(tmp_path, monkeypatch):
    from pipeline import fresh_adu_ordinances as fo
    from pipeline import source_access
    calls = []

    def fake(url, **k):
        calls.append(url)
        if url.endswith(".pdf"):
            raise source_access.AccessRefused(f"{url}: robots unreadable (HTTP 400)")
        return b"%PDF-1.4 x" if url.endswith(".pdf") else b"terms text"
    monkeypatch.setattr(fo, "fetch_bytes", fake)
    monkeypatch.setattr(fo, "_text", lambda b: "")
    monkeypatch.setattr(fo, "OUT", tmp_path / "sources.json")
    monkeypatch.setattr(fo, "TEXT", tmp_path)
    monkeypatch.setattr(fo, "CITIES", {"x": {"hosts": ["blocked.test"], "terms": "https://blocked.test/terms",
                                             "docs": {"d": "https://blocked.test/doc.pdf"}}})
    fo.main()
    rec = json.loads((tmp_path / "sources.json").read_text())["cases"]["x"]
    assert "refused" in rec["docs"]["d"] and "sha256" not in rec["docs"]["d"]
