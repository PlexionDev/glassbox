"""D-232 (Paul, 2026-10-19): no production assumptions file holds outcome figures of a sealed case. A sealed case may be
named only as a pointer: any parameter (every string in it) or any raw line (comments included) that names one carries
no number apart from decision, experiment and bill ids and the word SHA-256."""

import hashlib
import json
import re
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
FRESH = json.loads((ROOT / "validation/retrocasts/fresh_cases.json").read_text())
# Sealed, fresh or relabelled cases: city, county and programme names; Montana's reserve cases by bill (SB 323, SB 528).
NAMES = ("spokane", "raleigh", "grand rapids", "wake county", "durham county", "kent county", "boca\\b(?! raton)", "building opportunity",
         "housing now (?:grand|program|ordinance)", "tc-5-20")
MONTANA_CASES = re.compile(r"montana[^.\n]*\b(?:sb ?323|sb ?528)\b|\b(?:sb ?323|sb ?528)\b[^.\n]*montana", re.I)
assert {c["case_id"].split("_")[0] for c in FRESH["sealed_places"]} | {c["id"].split("_")[0] for c in FRESH["relabelled_tuning"]} \
    <= {"spokane", "montana", "raleigh", "grand"}, "a new sealed case: add its names here"
NUMBER = re.compile(r"\d")


def _scrub(text: str) -> str:
    return re.sub(r"\b[DE]-\d+\b|\bSB ?\d+\b|SHA-256", "", text, flags=re.I)


def _names(text: str) -> bool:
    low = text.lower()
    return any(re.search(rf"\b{n}", low) for n in NAMES) or bool(MONTANA_CASES.search(text))


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def _files():
    return sorted(p for p in (ROOT / "assumptions").rglob("*") if p.suffix in (".yaml", ".yml", ".json"))


def test_no_parameter_naming_a_sealed_case_carries_a_figure():
    """Per parameter (or per top-level entry): every string in it, joined; a sealed name means no number at all."""
    bad = []
    for f in _files():
        doc = yaml.safe_load(f.read_text()) if f.suffix != ".json" else json.loads(f.read_text())
        if isinstance(doc, dict):
            units = [(p.get("id", f"parameters[{i}]") if isinstance(p, dict) else f"parameters[{i}]", p) for i, p in enumerate(doc.get("parameters") or [])]
            units += [(k, v) for k, v in doc.items() if k != "parameters"]
        else:
            units = [("(document)", doc)]
        for key, u in units:
            text = " ".join(_strings(u))
            if _names(text) and NUMBER.search(_scrub(text)):
                bad.append(f"{f.relative_to(ROOT)}:{key}")
    assert not bad, f"sealed-case figures in production assumptions: {bad}"


def test_no_raw_line_naming_a_sealed_case_carries_a_figure():
    """Every raw line, YAML comments included."""
    bad = [f"{f.relative_to(ROOT)}:{i}" for f in _files() for i, line in enumerate(f.read_text().splitlines(), 1)
           if _names(line) and NUMBER.search(_scrub(line))]
    assert not bad, f"sealed-case figures in production assumptions: {bad}"


def test_mm_ramp_years_unchanged_and_its_text_holds_no_figure():
    doc = yaml.safe_load((ROOT / "assumptions/scenarios.yaml").read_text())
    p = next(x for x in doc["parameters"] if x["id"] == "mm_ramp_years")
    assert p["value"] == 3 and p["distribution"] == {"type": "uniform", "min": 2, "max": 5}
    assert "sealed tuning case (Spokane, D-077) and Oregon; figures held in the sealed note" in p["source"] + " " + p["citation"]
    for k in ("label", "source", "citation", "rationale"):
        assert not NUMBER.search(_scrub(p[k])), f"mm_ramp_years {k} carries a number"


def test_the_sealed_note_is_recorded_by_hash_only_and_no_tracked_file_is_it():
    sp = next(x for x in FRESH["relabelled_tuning"] if x["id"] == "spokane_boca_2022")
    note = sp["sealed_note"]
    assert re.fullmatch(r"[0-9a-f]{64}", note["sha256"]) and "permit-private" in note["location"]
    tracked = [t for t in subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\0") if t]
    assert not [t for t in tracked if "sealed-cases" in t or "mm_ramp_years_figures" in t]
    hashed = 0
    for t in tracked:
        p = ROOT / t
        if p.is_file() and p.stat().st_size < 50_000_000:
            hashed += 1
            assert hashlib.sha256(p.read_bytes()).hexdigest() != note["sha256"], f"{t} is the sealed note"
    assert hashed > 1000
