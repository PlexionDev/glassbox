"""HB 2185 reach uncertain (D-228; Paul, 2026-10-19): the share beside every HB 2185 headline, and the third district state."""

from __future__ import annotations

import json
import re
from pathlib import Path

from pipeline import reach_uncertain

ROOT = Path(__file__).resolve().parents[2]
REC = json.loads((ROOT / "docs/generated/runs/pa_hb2185_reach_uncertain.json").read_text())
LABEL = "From municipalities where reach is uncertain: about "


def plain(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text)


def test_record_is_the_paired_difference_and_reproduces_the_headline():
    committed = json.loads((ROOT / "docs/generated/runs/pa_hb2185.json").read_text())
    _, head = reach_uncertain.headline(committed)
    full, ex = REC["five_year_total"]["full"], REC["five_year_total"]["without_the_two_cities"]
    assert full == head
    for k in ("p10", "p50", "p90"):
        assert REC["from_uncertain"][k] == full[k] - ex[k] >= 0
        assert abs(REC["share_of_statewide"][k] - REC["from_uncertain"][k] / full[k]) < 1e-6
    assert REC["share_range"] == {"low": min(REC["share_of_statewide"].values()), "high": max(REC["share_of_statewide"].values())}
    assert all(r["model_code_sha256"] == REC["runs"]["full"]["model_code_sha256"] for r in REC["runs"].values())
    assert "--exclude-places 4260000:42101,4261000:42003" in REC["runs"]["excluded"]["command"]


def rows_by_chamber(text: str) -> dict[str, list[str]]:
    """Table rows of the district tables, by chamber (from each table's header row)."""
    out: dict[str, list[str]] = {"lower": [], "upper": []}
    ch = None
    for ln in text.splitlines():
        if ln.startswith("| State House district"):
            ch = "lower"
        elif ln.startswith("| State Senate district"):
            ch = "upper"
        elif not ln.startswith("|"):
            ch = None
        elif ch and not ln.startswith("| ---"):
            out[ch].append(ln)
    return out


def _adopted_split_in_run() -> bool:
    import json as _json
    import re as _re
    m = _re.search(r'ADOPTED_DISTRICT_SPLIT = "([^"]*)"', (ROOT / "pipeline/briefs.py").read_text())
    run = ROOT / "docs/generated/runs/pa_hb2185.json"
    if not (m and m.group(1)) or not run.exists():
        return False
    au = (_json.loads(run.read_text()).get("district_increments") or {}).get("allocation_uncertainty") or {}
    return au.get("experiment") == m.group(1)


ADOPTED_SPLIT_IN_RUN = _adopted_split_in_run()


def test_flagged_districts_keep_a_range_and_are_never_not_reached_or_zero():
    full = plain((ROOT / "docs/generated/pa-hb2185/full.md").read_text())
    tables = rows_by_chamber(full)
    for ch, label in (("lower", "State House district"), ("upper", "State Senate district")):
        flagged = {d: v for d, v in REC["districts"][ch].items() if v["reach_uncertain"]}
        assert flagged, ch
        for d, v in REC["districts"][ch].items():
            assert v["reach_uncertain"] == (v["share_of_people_in_the_two_cities"] >= REC["district_threshold"])
        for d, v in flagged.items():
            h = v["homes_added_five_year"]
            assert h["p90"] > 0 and h["p10"] <= h["p50"] <= h["p90"], (ch, d)
            rows = [ln for ln in tables[ch] if ln.startswith(f"| {d} |")]
            assert rows, (ch, d)
            for ln in rows:
                assert "Reach uncertain" in ln and "Not reached" not in ln, ln
                # D-241 (E-176 adopted): the hurdle split lets a district's median be 0 homes (a part draws none of its
                # county's homes in most draws) while its range stays open (p90 > 0, checked above); without the split a
                # central 0 would mean the exclusion logic dropped it, which stays forbidden.
                if not ADOPTED_SPLIT_IN_RUN:
                    assert "central 0)" not in ln, ln
        assert f"| {label} | Homes added, 80% range | People in the two cities | Reach |" in full


def test_the_share_is_beside_every_hb2185_headline():
    for doc in ("brief.md", "full.md", "brief.html", "full.html"):
        text = plain((ROOT / "docs/generated/pa-hb2185" / doc).read_text())
        assert LABEL in text, doc
        assert text.index("Relative to current law, an estimated") < text.index(LABEL), doc
    psc = plain((ROOT / "docs/POLICY_SCENARIO_COMPARISON.md").read_text())
    rows = [ln for ln in psc.splitlines() if ln.startswith("| HB 2185 |")]
    assert rows and all(LABEL in ln for ln in rows)
    note = reach_uncertain.app_text(REC)
    assert REC["app_text"] == note
    answers = json.loads((ROOT / "app/public/bundles/pa/answers.json").read_text())
    for c in answers["choices"]:
        assert c.get("reach_note") == (note if c["id"] == "hb2185" else None), c["id"]
