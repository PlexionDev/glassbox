"""Part A refusing reader (E-185; registration §5 and §6 risk 5; amendment 2, D-316; D-319).

What:   The development/test split as amended (validation/accuracy/e185_amendment_2.json) and the one gate every Part A
        measured value passes through. A measured value is any parcel count or statistic, or any overlay count, for a
        Part C usable county. may_measure(geoid) and read_measured(geoid) refuse a test county until the scoring commit:
        validation/parta/scoring_commit.json exists, names E-185 and a 40-hex commit, and E-185's entry in
        validation/experiments.json is no longer "pending". Development counties are open; counties outside the Part C
        usable list have no measured mode (proxy only), so a measured read for them is refused too.
        Unlock (hardened after review, D-319): scoring_commit.json must name experiment E-185, a decision record
        (D-nnn) and a 40-hex commit that exists in this repository (git cat-file -e), and E-185's entry in
        validation/experiments.json must carry decision "scored"; anything else stays locked.
Why:    Proxy parameters are fitted on development counties only, and A3/A4 compare proxy with measured values in test
        counties, so test-county measured values must not be read before the score (R1 §6 risk 6).
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AMENDMENT = ROOT / "validation/accuracy/e185_amendment_2.json"
EXPERIMENTS = ROOT / "validation/experiments.json"
SCORING_COMMIT = ROOT / "validation/parta/scoring_commit.json"
MEASURED_DIR = ROOT / "validation/parta/measured"
UNLOCK_DECISION = "scored"  # E-185's experiments.json decision value that, with a real commit, unlocks test counties


class TestCountyRefused(PermissionError):
    """A test-county measured value was requested before the E-185 scoring commit."""


def split(root: Path = ROOT) -> dict[str, list[str]]:
    am = json.loads((root / AMENDMENT.relative_to(ROOT)).read_text())["split_as_amended"]
    return {"test": list(am["test"]), "development": list(am["development"])}


def scoring_unlocked(root: Path = ROOT) -> bool:
    sc = root / SCORING_COMMIT.relative_to(ROOT)
    if not sc.exists():
        return False
    rec = json.loads(sc.read_text())
    commit = str(rec.get("commit", ""))
    if rec.get("experiment") != "E-185" or not re.fullmatch(r"[0-9a-f]{40}", commit) or not re.fullmatch(r"D-\d{3}", str(rec.get("decision", ""))):
        return False
    exps = json.loads((root / EXPERIMENTS.relative_to(ROOT)).read_text())["experiments"]
    e = next(x for x in exps if x["id"] == "E-185")
    if e.get("decision") != UNLOCK_DECISION:
        return False
    ok = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{commit}^{{commit}}"], capture_output=True)
    return ok.returncode == 0


def may_measure(geoid: str, root: Path = ROOT) -> None:
    """Raise unless a measured value for this county may be read or fetched now."""
    s = split(root)
    if geoid in s["development"]:
        return
    if geoid in s["test"]:
        if scoring_unlocked(root):
            return
        raise TestCountyRefused(f"{geoid} is an E-185 test county: measured values are refused until the scoring commit")
    raise TestCountyRefused(f"{geoid} is not a Part C usable county: Part A has no measured mode for it (proxy only)")


def read_measured(geoid: str, root: Path = ROOT) -> dict:
    """The stored measured counts for one county, through the gate."""
    may_measure(geoid, root)
    return json.loads((root / MEASURED_DIR.relative_to(ROOT) / f"{geoid}.json").read_text())


def write_measured(geoid: str, rec: dict, root: Path = ROOT) -> Path:
    may_measure(geoid, root)
    p = root / MEASURED_DIR.relative_to(ROOT) / f"{geoid}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rec, indent=1) + "\n")
    return p
