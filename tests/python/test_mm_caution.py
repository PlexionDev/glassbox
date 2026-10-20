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


# D-228 (Paul, 2026-10-19, C1): missing-middle headlines carry no odds line and show the held E-074 alternative estimate.
ALT = "Alternative estimate (E-074, held, not adopted)"


def test_missing_middle_briefs_drop_the_odds_and_show_the_alternative():
    ids = [s.id for s in briefs.specs() if s.scenario == "missing_middle_benchmark"]
    for spec in ids:
        for stem in ("brief", "full"):
            text = plain((GEN / spec / f"{stem}.md").read_text())
            paras = [p for p in text.split("\n\n") if p.strip()]
            head = next(i for i, p in enumerate(paras) if p.startswith("**Relative to current law"))
            assert paras[head + 2].startswith(ALT), f"{spec}/{stem}"
            assert "Odds:" not in text, f"{spec}/{stem} still has an odds line"
    rows = [ln for ln in plain((ROOT / "docs/POLICY_SCENARIO_COMPARISON.md").read_text()).splitlines() if ln.startswith("|")]
    for ln in [x for x in rows if ("Missing-middle benchmark" in x and "of current law" in x) or x.startswith("| HB 2185 |")]:
        assert ALT in ln
        if "Missing-middle benchmark" in ln:  # D-228 review: the row shows both states, so both alternatives
            assert "(New Hampshire: about " in ln, ln


def test_alternative_estimate_uses_one_rounding_everywhere():
    """D-228 review: two significant figures in briefs, the comparison, the app and the law package."""
    posthoc = json.loads((ROOT / "validation/experiments/e074/posthoc.json").read_text())["production_what_if_missing_middle_p10_p50_p90"]
    pa, nh = briefs.fmt_sig(posthoc["PA_a1"][1], 2), briefs.fmt_sig(posthoc["NH_a1"][1], 2)
    brief = plain((ROOT / "docs/generated/pa-missing-middle/brief.md").read_text())
    assert f"Pennsylvania would be about {pa} homes" in brief
    psc = plain((ROOT / "docs/POLICY_SCENARIO_COMPARISON.md").read_text())
    assert f"Pennsylvania would be about {pa} homes (New Hampshire: about {nh})" in psc
    alt = json.loads((ROOT / "app/display_rules.json").read_text())["confidence"]["validation"]["mechanisms"]["missing_middle"]["alternative_estimate"]
    assert f"about {pa} homes" in alt["42"] and f"about {nh} homes" in alt["33"]


def test_alternative_estimate_follows_the_e074_record():
    posthoc = json.loads((ROOT / "validation/experiments/e074/posthoc.json").read_text())
    rules = json.loads((ROOT / "app/display_rules.json").read_text())
    alt = rules["confidence"]["validation"]["mechanisms"]["missing_middle"]["alternative_estimate"]
    for fips in ("42", "33"):
        assert alt[fips] == briefs.mm_alternative_plain(posthoc, fips)
    for st, fips in (("pa", "42"), ("nh", "33")):
        answers = json.loads((ROOT / f"app/public/bundles/{st}/answers.json").read_text())
        for c in answers["choices"]:
            assert c.get("alternative_estimate") == (alt[fips] if c["mechanism"] == "missing_middle" else None), (st, c["id"])
    law = json.loads((ROOT / "packages/law/model-limits.json").read_text())["missing_middle"]["alternative_estimate"]
    words = {1700: "one thousand seven hundred", 1600: "one thousand six hundred", 1800: "one thousand eight hundred",
             240: "two hundred and forty", 230: "two hundred and thirty", 250: "two hundred and fifty"}
    for fips, key, step in (("42", "PA_a1", 100), ("33", "NH_a1", 10)):
        v = posthoc["production_what_if_missing_middle_p10_p50_p90"][key][1]
        assert f"about {words[int(round(v / step) * step)]} homes" in law[fips], fips
