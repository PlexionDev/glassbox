"""D-232 (Paul, 2026-10-19): no production assumptions file holds outcome figures of a sealed case. A sealed case's name
may appear only as a pointer (decision ids allowed, no other number on that line or in that parameter's text fields)."""

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
FRESH = json.loads((ROOT / "validation/retrocasts/fresh_cases.json").read_text())
# Sealed, fresh or relabelled city cases (their names), and Montana's reserve cases (SB 323, SB 528): a sentence naming one
# may carry no figure. Other mentions (e.g. a 2018 Montana wildfire-cost study) are not case outcomes.
CITIES = ("spokane", "raleigh", "grand rapids")
MONTANA_CASES = re.compile(r"montana[^.]*\b(?:sb ?323|sb ?528)\b|\b(?:sb ?323|sb ?528)\b[^.]*montana", re.I)
assert {c["case_id"].split("_")[0] for c in FRESH["sealed_places"]} <= {"spokane", "montana", "raleigh", "grand"}, "a new sealed case: add its name"
NUMBER = re.compile(r"\d")


def _scrub(text: str) -> str:
    return re.sub(r"\bD-\d+\b|\bE-\d+\b", "", text)


def _flagged(text: str) -> bool:
    """A sentence naming a sealed case that also carries a number (decision and experiment ids excepted)."""
    for sent in re.split(r"(?<=[.;])\s+", text.replace("\n", " ")):
        low = sent.lower()
        named = any(re.search(rf"\b{c}\b", low) for c in CITIES) or MONTANA_CASES.search(sent)
        if named and NUMBER.search(_scrub(re.sub(r"\bSB ?\d+\b", "", sent, flags=re.I))):
            return True
    return False


def _files():
    return sorted(p for p in (ROOT / "assumptions").rglob("*") if p.suffix in (".yaml", ".yml", ".json"))


def test_no_sealed_case_figures_in_production_assumptions():
    bad = []
    for f in _files():
        if f.suffix == ".json":
            for i, line in enumerate(f.read_text().splitlines(), 1):
                if _flagged(line):
                    bad.append(f"{f.relative_to(ROOT)}:{i}")
            continue
        doc = yaml.safe_load(f.read_text()) or {}
        for p in doc.get("parameters", []) or []:
            text = " ".join(str(p.get(k, "")) for k in ("label", "source", "citation", "rationale"))
            if _flagged(text):
                bad.append(f"{f.relative_to(ROOT)}:{p['id']}")
    assert not bad, f"sealed-case figures in production assumptions: {bad}"


def test_mm_ramp_years_unchanged_and_points_to_the_sealed_note():
    doc = yaml.safe_load((ROOT / "assumptions/scenarios.yaml").read_text())
    p = next(x for x in doc["parameters"] if x["id"] == "mm_ramp_years")
    assert p["value"] == 3 and p["distribution"] == {"type": "uniform", "min": 2, "max": 5}
    assert "sealed tuning case (Spokane, D-077) and Oregon; figures held in the sealed note" in p["source"] + " " + p["citation"]


def test_the_sealed_note_is_recorded_by_hash_only():
    sp = next(x for x in FRESH["relabelled_tuning"] if x["id"] == "spokane_boca_2022")
    note = sp["sealed_note"]
    assert re.fullmatch(r"[0-9a-f]{64}", note["sha256"]) and "permit-private" in note["location"] and not (ROOT / "sealed").exists()
