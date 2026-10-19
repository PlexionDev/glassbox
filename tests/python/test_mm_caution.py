"""D-223 (Paul, 2026-10-19): every missing-middle headline carries the "likely high" caution beside it, with the Portland
retrocast (central estimate about N times the measured 2-4 unit outcome). Fails if any missing-middle headline lacks it:
the one-page and full missing-middle and HB 2185 briefs, the Policy Scenario Comparison rows, the app's display rules and
answer bundles, and the starter-bill appendix's interface file."""

from __future__ import annotations

import json
import re
from pathlib import Path

from pipeline import briefs

ROOT = Path(__file__).resolve().parents[2]
CAUTION = "Likely high: missing-middle results likely run high. In the Portland retrocast the central estimate ("
GEN = ROOT / "docs/generated"


def plain(md: str) -> str:
    return re.sub(r"<[^>]+>", "", md)


def test_every_missing_middle_brief_has_the_caution_right_after_the_headline():
    ids = [s.id for s in briefs.specs() if s.scenario == "missing_middle_benchmark"]
    assert {"pa-missing-middle", "pa-hb2185"} <= set(ids)
    for spec in ids:
        for stem in ("brief", "full"):
            paras = [p for p in plain((GEN / spec / f"{stem}.md").read_text()).split("\n\n") if p.strip()]
            head = next(i for i, p in enumerate(paras) if p.startswith("**Relative to current law"))
            assert paras[head + 1].startswith(CAUTION), f"{spec}/{stem}: no caution beside the headline"


def test_psc_missing_middle_and_hb2185_rows_carry_the_caution():
    rows = [ln for ln in plain((ROOT / "docs/POLICY_SCENARIO_COMPARISON.md").read_text()).splitlines() if ln.startswith("|")]
    # The result rows: the ranking table's missing-middle row (it carries "of current law") and the bills table's HB 2185 row.
    mm = [ln for ln in rows if "Missing-middle benchmark" in ln and "of current law" in ln]
    hb = [ln for ln in rows if ln.startswith("| HB 2185 |")]
    assert mm and hb
    for ln in mm + hb:
        assert CAUTION in ln, ln[:80]


def test_app_answers_carry_the_generated_caution():
    card = json.loads((ROOT / "validation/calibration_card.json").read_text())
    text = briefs.mm_caution_plain(card)
    assert text.startswith(CAUTION)
    rules = json.loads((ROOT / "app/display_rules.json").read_text())
    assert rules["confidence"]["validation"]["mechanisms"]["missing_middle"]["headline_caution"] == text
    for st in ("pa", "nh"):
        answers = json.loads((ROOT / f"app/public/bundles/{st}/answers.json").read_text())
        mm = [c for c in answers["choices"] if c["mechanism"] == "missing_middle"]
        assert mm, st
        for c in mm:
            assert c.get("headline_caution") == text, (st, c["id"])
        for c in answers["choices"]:
            if c["mechanism"] != "missing_middle":
                assert c.get("headline_caution") is None, (st, c["id"])
        assert answers["display_rules"]["confidence"]["validation"]["mechanisms"]["missing_middle"]["headline_caution"] == text


def test_starter_appendix_interface_carries_the_caution():
    doc = json.loads((ROOT / "packages/law/model-limits.json").read_text())
    cap = doc["missing_middle"]["headline_caution"]
    assert cap.startswith("Likely high: in the Portland retrocast the central estimate was about")
    assert not re.search(r"\d", re.sub(r"[DE]-\d{3}", "", cap))  # words only (the appendix allows no bare digits)
    # The ratio in words follows the calibration card (round(exp(-log_error))), so the appendix cannot go stale silently.
    card = json.loads((ROOT / "validation/calibration_card.json").read_text())
    r = next(x for x in card["retrocasts"] if x.get("case") == "portland_rip_2020")
    words = {5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten", 11: "eleven", 12: "twelve"}
    import math
    assert f"about {words[round(math.exp(-r['log_error']))]} times" in cap
