"""D-223 (Paul, 2026-10-19): every missing-middle headline carries the "likely high" caution beside it, with the Portland
retrocast (central estimate about N times the measured 2-4 unit outcome). Fails if any missing-middle headline lacks it:
the one-page and full missing-middle and HB 2185 briefs, the Policy Scenario Comparison rows, the app's display rules and
answer bundles, and the starter-bill appendix's interface file."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from pipeline import briefs

ROOT = Path(__file__).resolve().parents[2]
CAUTION = "Likely high: missing-middle results likely run high. In the Portland retrocast the central estimate ("


def pscp(s: str) -> str:
    """The comparison's plain-language pass (pipeline/briefs.py PSC_PLAIN, judging panel) applied to an expected phrase."""
    for a, b in briefs.PSC_PLAIN:
        s = s.replace(a, b)
    return s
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
            # lane f6/headline: Paul's upper-end label opens the caution, then the Portland retrocast
            assert paras[head + 1].startswith(briefs.MM_LABEL + CAUTION.replace("Likely high: missing-middle results likely run high.", "")), \
                f"{spec}/{stem}: no caution beside the headline"


def test_psc_missing_middle_and_hb2185_rows_carry_the_caution():
    rows = [ln for ln in plain((ROOT / "docs/POLICY_SCENARIO_COMPARISON.md").read_text()).splitlines() if ln.startswith("|")]
    # The result rows: the ranking table's missing-middle row (it carries "of current law") and the bills table's HB 2185 row.
    mm = [ln for ln in rows if "Missing-middle benchmark" in ln and "of current law" in ln]
    hb = [ln for ln in rows if ln.startswith("| HB 2185 |")]
    assert mm and hb
    # Paul's ruling of 2026-12-10: the scenarios table's missing-middle row opens with his label; the bill row keeps the caution
    for ln in mm:
        assert "Tests show the model runs high for this kind of reform. Treat the figure as an upper end; the real effect is likely lower." in ln, ln[:80]
    for ln in hb:
        assert pscp(CAUTION) in ln, ln[:80]


def test_app_answers_carry_the_generated_caution():
    card = json.loads((ROOT / "validation/calibration_card.json").read_text())
    text = briefs.mm_caution_plain(card)
    assert text.startswith(CAUTION)
    # D-480 (Paul, 2026-12-10): the app's missing-middle caution is now his label, shown before the number; the Portland
    # caution stays in the briefs and the comparison above. A bundle built before the ruling still carries the Portland
    # caution; one built after carries the label. Either way every missing-middle result carries one of the two.
    rules = json.loads((ROOT / "app/display_rules.json").read_text())
    label = rules["result_labels"]["labels"]["missing_middle"]
    assert rules["confidence"]["validation"]["mechanisms"]["missing_middle"]["headline_caution"] == label
    assert "Treat the figure as an upper end" in label
    for st in ("pa", "nh"):
        answers = json.loads((ROOT / f"app/public/bundles/{st}/answers.json").read_text())
        built = answers["display_rules"]["confidence"]["validation"]["mechanisms"]["missing_middle"]["headline_caution"]
        assert built in (text, label), st
        mm = [c for c in answers["choices"] if c["mechanism"] == "missing_middle"]
        assert mm, st
        for c in mm:
            assert c.get("headline_caution") == built, (st, c["id"])
        for c in answers["choices"]:
            if c["mechanism"] not in ("missing_middle", "fees", "parking", "tod"):
                assert c.get("headline_caution") is None, (st, c["id"])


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
            # lane f6/headline: the alternative sits in the "Other ways to estimate this" block, named, after the headline
            block = paras.index("## " + briefs.OTHER_TITLE)
            assert block > next(i for i, p in enumerate(paras) if p.startswith("**Relative to current law"))
            item = paras[block + (2 if stem == "full" else 1)]  # the full brief has a one-line intro; the one-page brief none (R16)
            assert item.startswith("- Re-tuned to measured city outcomes. Held, not adopted: "), f"{spec}/{stem}"  # D-428: no codes
            assert "Census-basis uptake rate. Sensitivity: blind tests show these estimates likely run high" in item, f"{spec}/{stem}"
            assert "Odds:" not in text, f"{spec}/{stem} still has an odds line"
    psc = plain((ROOT / "docs/POLICY_SCENARIO_COMPARISON.md").read_text())
    rows = [ln for ln in psc.splitlines() if ln.startswith("|")]
    for ln in [x for x in rows if x.startswith("| HB 2185 |")]:
        assert ALT.replace("E-074, ", "") in ln  # freeze-5: the comparison's text carries no decision or experiment codes
    # D-4xx (docs lane): the missing-middle row points below the table, where the full-width paragraph shows both states'
    # alternatives (so the row fits its page); D-228 review: both alternatives are shown
    mm_row = next(x for x in rows if "Missing-middle benchmark" in x and "of current law" in x)
    assert "Lower estimates below." in mm_row, mm_row
    para = next(p for p in psc.split("\n\n") if p.startswith("Missing middle and HB 2185."))
    assert ALT.replace("E-074, ", "") in para and "(New Hampshire: about " in para, para


def e074_runs() -> dict:
    """D-431: the E-074 alternative's run files (rerun unchanged at the current model code), by state FIPS."""
    return {f: json.loads((ROOT / rel).read_text()) for f, rel in briefs.E074.items()}


def e074_p50(fips: str) -> float:
    return briefs.pointer_get(e074_runs()[fips], briefs.E074_P50)


def test_alternative_estimate_uses_one_rounding_everywhere():
    """D-228 review: two significant figures in briefs, the comparison, the app and the law package."""
    pa, nh = briefs.fmt_sig(e074_p50("42"), 2), briefs.fmt_sig(e074_p50("33"), 2)
    brief = plain((ROOT / "docs/generated/pa-missing-middle/brief.md").read_text())
    assert f"about {pa} homes for the missing-middle benchmark" in brief  # lane f6/headline: the brief's "Other ways" block
    psc = plain((ROOT / "docs/POLICY_SCENARIO_COMPARISON.md").read_text())
    assert f"Pennsylvania would be about {pa} homes (New Hampshire: about {nh}) on the current model version" in psc
    alt = json.loads((ROOT / "app/display_rules.json").read_text())["confidence"]["validation"]["mechanisms"]["missing_middle"]["alternative_estimate"]
    assert f"about {pa} homes" in alt["42"] and f"about {nh} homes" in alt["33"]


def test_alternative_estimate_follows_the_e074_record():
    runs = e074_runs()
    rules = json.loads((ROOT / "app/display_rules.json").read_text())
    alt = rules["confidence"]["validation"]["mechanisms"]["missing_middle"]["alternative_estimate"]
    for fips in ("42", "33"):
        assert alt[fips] == briefs.mm_alternative_plain(runs[fips], fips)
    for st, fips in (("pa", "42"), ("nh", "33")):
        answers = json.loads((ROOT / f"app/public/bundles/{st}/answers.json").read_text())
        for c in answers["choices"]:
            assert c.get("alternative_estimate") == (alt[fips] if c["mechanism"] == "missing_middle" else None), (st, c["id"])
    law = json.loads((ROOT / "packages/law/model-limits.json").read_text())["missing_middle"]["alternative_estimate"]
    words = {1300: "one thousand three hundred", 1400: "one thousand four hundred", 1500: "one thousand five hundred",
             150: "one hundred and fifty", 160: "one hundred and sixty", 170: "one hundred and seventy", 180: "one hundred and eighty"}
    for fips, step in (("42", 100), ("33", 10)):
        v = e074_p50(fips)
        # D-488 (sigma lane): halves round up, as everywhere else the figure is shown (briefs.fmt_sig, the display figures)
        assert f"about {words[int(math.floor(v / step + 0.5) * step)]} homes on the current model version" in law[fips], fips


def test_alternative_and_census_basis_say_which_model_version():
    """D-431: wherever both are shown (missing-middle and HB 2185 briefs, the comparison, the app's notes and the district
    reports built from them), the alternative is on the current model version and the Census-basis figures on an earlier one;
    the old earlier-version readings of the alternative are gone."""
    for spec in ("pa-missing-middle", "pa-hb2185"):
        for stem in ("brief", "full"):
            text = plain((GEN / spec / f"{stem}.md").read_text())
            assert "Census-basis uptake rate" in text, f"{spec}/{stem}"
            # lane f6/headline: the "Other ways to estimate this" block (R16: fewer words, same facts)
            want = ("on the current model version (the Census-basis figures are from an earlier one)" if stem == "full" else
                    "on the current model version (the Census-basis figure below is from an earlier one)")
            assert want in text, f"{spec}/{stem}"
    psc = plain((ROOT / "docs/POLICY_SCENARIO_COMPARISON.md").read_text())
    assert pscp("on the current model version (the Census-basis figures are from an earlier one)") in psc
    assert pscp("homes on the current model version (the Census-basis figure is from an earlier one)") in psc
    alt = json.loads((ROOT / "app/display_rules.json").read_text())["confidence"]["validation"]["mechanisms"]["missing_middle"]["alternative_estimate"]
    for fips in ("42", "33"):
        assert "rerun on the current model version (the Census-basis figure was worked out on an earlier one)" in alt[fips]
    old = ("1,700", "1,690", "about 240 homes", "about 235", "one thousand seven hundred", "two hundred and forty")
    surfaces = [GEN / s / f"{t}.md" for s in ("pa-missing-middle", "pa-hb2185") for t in ("brief", "full")]
    surfaces += [ROOT / "docs/POLICY_SCENARIO_COMPARISON.md", ROOT / "app/display_rules.json", ROOT / "packages/law/model-limits.json"]
    surfaces += sorted((GEN / "outputs").glob("pa-hb2185-*/*.html"))
    for f in surfaces:
        text = plain(f.read_text())
        for i in [m.start() for m in re.finditer("re-tuned", text)]:
            near = text[i:i + 400]
            assert not any(o in near for o in old), f"{f.relative_to(ROOT)}: an earlier-version alternative reading"


# D-287 (Paul, 2026-10-24): the Census-basis sensitivity note beside every PA and NH missing-middle and HB 2185 result.
SENS = ("blind tests show these estimates likely run high; a Census-basis uptake rate would put PA missing middle near 2,100 and HB 2185 "
        "near 1,300")
SENS_TAIL = "but that correction is untested on unseen cases and overcorrected on the cases checked (four of five now run low); the true effect likely lies between."


def test_sensitivity_note_follows_the_revision_record():
    sens = json.loads((ROOT / "validation/revision1/sensitivity.json").read_text())
    assert sens["near"] == {"pa_missing_middle": 2100, "pa_hb2185": 1300, "nh_missing_middle": 270}
    assert sens["census_basis"]["pa_missing_middle"]["p50"] == 2131 and sens["census_basis"]["pa_hb2185"]["p50"] == 1275
    assert sens["cases_checked"]["run_low"] == 4 and sens["cases_checked"]["cases"] == 5
    note = briefs.mm_sensitivity_plain(sens)
    assert SENS in note and note.endswith(SENS_TAIL) and "New Hampshire missing middle near 270" in note


def test_sensitivity_note_is_beside_every_missing_middle_and_hb2185_result():
    note = briefs.mm_sensitivity_plain(json.loads((ROOT / "validation/revision1/sensitivity.json").read_text()))
    # lane f6/headline: in a Pennsylvania brief's "Other ways to estimate this" block the note gives Pennsylvania's own figures
    pa_only = ("Sensitivity: blind tests show these estimates likely run high; a Census-basis uptake rate would put Pennsylvania's "
               "missing middle near 2,100 and HB 2185 near 1,300, " + SENS_TAIL)
    for spec in ("pa-missing-middle", "pa-hb2185"):
        for stem in ("brief", "full"):
            assert pa_only in plain((GEN / spec / f"{stem}.md").read_text()), f"{spec}/{stem}"  # D-428: no codes
    for spec, near in (("pa-current-law", "PA missing middle near 2,100 and HB 2185 near 1,300"), ("nh-current-law", "New Hampshire missing middle near 270")):
        text = plain((GEN / spec / "brief.md").read_text())
        assert "Sensitivity: blind tests show these estimates likely run high" in text and near in text and SENS_TAIL in text, spec
    # freeze-5: the comparison's text carries no decision or experiment codes, so its note reads "Sensitivity:"; the two
    # submission documents say "fresh and held-out tests" (economist review finding 12: Spokane was a tuning case)
    doc_note = note.replace(" (D-287)", "").replace("blind tests show", "fresh and held-out tests show")
    assert "Missing middle and HB 2185. " + pscp(doc_note) in plain((ROOT / "docs/POLICY_SCENARIO_COMPARISON.md").read_text())
    hb = [ln for ln in plain((ROOT / "docs/POLICY_SCENARIO_COMPARISON.md").read_text()).splitlines() if ln.startswith("| HB 2185 |")]
    assert hb and all("Sensitivity: near 1,300" in ln for ln in hb)
    # D-426: the Overview's text carries no decision or experiment codes either (pipeline/doc_blocks.py without_codes)
    assert doc_note in plain((ROOT / "docs/MODEL_ASSUMPTIONS_OVERVIEW.md").read_text())
    assert SENS[0].upper() + SENS[1:] in (ROOT / "docs/MODEL_AND_ASSUMPTIONS.md").read_text()
    rules = json.loads((ROOT / "app/display_rules.json").read_text())["confidence"]["validation"]["mechanisms"]
    assert rules["missing_middle"]["sensitivity_note"] == note
    for st in ("pa", "nh"):
        answers = json.loads((ROOT / f"app/public/bundles/{st}/answers.json").read_text())
        # lane f6/headline: each state's card carries only its own figures (app/scripts/build-bundles.ts sensitivityFor)
        both = "PA missing middle near 2,100 and HB 2185 near 1,300 (New Hampshire missing middle near 270)"
        own = note.replace(both, "Pennsylvania's missing middle near 2,100 and HB 2185 near 1,300" if st == "pa" else "New Hampshire's missing middle near 270")
        assert own != note
        for c in answers["choices"]:
            assert c.get("sensitivity_note") == (own if c["mechanism"] == "missing_middle" else None), (st, c["id"])


def test_card_records_the_register_episodes_as_too_few():
    card = json.loads((ROOT / "validation/calibration_card.json").read_text())["register_v2_episodes"]
    assert card["label"] == "too few for a v2 verdict (minimum 8)"
    assert (card["scored"], card["inside_80pct"], card["mean_wis_log"]) == (6, 5, 0.176)
    assert card["families"] == {"ADU": 4, "parking": 1, "fees": 1}
    assert [e for e, x in card["episodes"].items() if not x["inside_80pct"]] == ["ut_hb82_2021"]
