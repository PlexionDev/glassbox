"""The D-042 truth set terms review (validation/accuracy/truth_terms_review.{json,md}; diagnostic, not applied):
every figure quoted on the page comes from the json, the "before" figures are the committed freeze-3 ones, and the
classification covers every truth row."""

import importlib.util
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
J = ROOT / "validation/accuracy/truth_terms_review.json"
MD = ROOT / "validation/accuracy/truth_terms_review.md"


def _review():
    spec = importlib.util.spec_from_file_location("truth_terms_review", ROOT / "validation/accuracy/truth_terms_review.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _values(x, out: set[str]) -> set[str]:
    """Every scalar in the json, as written there and as the page formats it (percent with two decimals)."""
    if isinstance(x, dict):
        for k, v in x.items():
            _values(k, out)
            _values(v, out)
    elif isinstance(x, list):
        for v in x:
            _values(v, out)
    elif isinstance(x, bool):
        pass
    elif isinstance(x, (int, float)):
        out.add(str(x))
        if isinstance(x, float):
            out.add(f"{x * 100:.2f}%")
    elif isinstance(x, str):
        out.update(re.findall(r"\d+(?:\.\d+)?%?", x))
    return out


def test_page_is_rendered_from_the_json():
    d = json.loads(J.read_text())
    assert MD.read_text() == _review().render(d)


def test_every_figure_on_the_page_is_in_the_json():
    d = json.loads(J.read_text())
    known = _values(d, set())
    text = MD.read_text()
    # Identifiers, not figures: decision numbers, file names, freeze labels, service names and model names.
    text = re.sub(r"D-\d+|freeze-3|D-042|lever 2|eligible_k_\w+|[\w./-]+\.(?:json|py|md)|Parcels_Basemap/42|parcels_101326|TaxParcel049_Final_WFL1|2022-09|protocol v2", "", text)
    for tok in re.findall(r"(?<![\w.])\d+(?:\.\d+)?%?", text):
        assert tok in known, f"{tok} is quoted on the page but not in the json"


def test_labels_counts_and_before_figures():
    d = json.loads(J.read_text())
    assert d["label"] == "D-302 diagnostic; removal set (c) applied by D-334" and d["before_reproduces_committed"] is True
    # D-334: set (c) is applied, so the truth file now holds exactly the rows that clear
    doc = json.loads((ROOT / "validation/eligible_lots_truth.json").read_text())
    truth = doc["rows"]
    # D-342: Philadelphia (42101), clear in this D-302 record, was removed later (the City's Terms of Use)
    d342 = doc["removed_d342"]["geoids"]
    assert d342 == ["42101"] == d["applied_d342"]["geoids"]
    assert sorted(doc["removed_d334"]["geoids"]) == sorted(d["removal_sets"]["c_next_version"]) == sorted(r["geoid"] for r in d["non_clear_rows"])
    # D-363: rows whose host the source guard refuses and that no same-publisher copy could recover were dropped, and
    # New York City's were held out; both are listed in the truth file's removed_d363 ledger (none is in Pennsylvania)
    d363 = [r["geoid"] for k in ("dropped", "held_out") for r in doc["removed_d363"][k]["rows_detail"]]
    assert d["rows_total"] == len(truth) + len(d342) + len(d["removal_sets"]["c_next_version"]) + len(d363) == sum(d["counts"]["all"].values())
    assert d["rows_pennsylvania"] == sum(1 for r in truth if r["state"] == "PA") + len(d342) + len(d["removal_sets"]["c_next_version"]) == sum(d["counts"]["pennsylvania"].values())
    assert {r["geoid"] for r in d["clear_rows"]} == {r["geoid"] for r in truth} | set(d342) | set(d363)
    assert set(d["removal_sets"]["a_restricted"]) == {r["geoid"] for r in d["non_clear_rows"] if r["terms_class"] == "restricted"}
    # D-302: (b) is the 16 rows that did not clear at the first review (the non-clear rows and the six read for D-302);
    # (c), the next version's removal set, is every row not clear after that reading
    read = {r["geoid"] for r in d["d302_reading"]["rows"]}
    assert len(read) == 6 and all(r["terms_class"] in ("clear", "restricted", "needs ruling", "not reachable") for r in d["d302_reading"]["rows"])
    assert set(d["removal_sets"]["b_restricted_needs_ruling_unchecked"]) == {r["geoid"] for r in d["non_clear_rows"]} | read
    assert len(d["removal_sets"]["b_restricted_needs_ruling_unchecked"]) == 16 == d["known_terms_limitation"]["rows"]
    assert set(d["removal_sets"]["c_next_version"]) == {r["geoid"] for r in d["non_clear_rows"]}
    assert d["next_version"]["label"] == d["label"]
    assert {x["geoid"] for x in d["known_terms_limitation"]["items"] if x["in_next_version"]} == set(d["d302_reading"]["kept_in_next_version"])
    c = d["after"]["c_next_version"]
    flagged = [k for k, n in c["smallest_hide_one_state_pool_by_class"].items() if n == d["minimum_class_pool"]["value"]]
    assert len(flagged) == len(d["next_version"]["validation_flags"])
    # D-334: the refit without set (c) is this record's "after"; D-363 has since refitted the committed validation on the
    # rows left after its own removal, so the committed figures are D-363's (assumptions/eligibility.yaml says so)
    v = json.loads((ROOT / "validation/eligible_lots_validation.json").read_text())
    b = d["after"]["c_next_version"]
    assert b["lot_count_tuning_counties"] == 190 and v["counts"]["train"] == 72
    params = {p["id"]: p for p in yaml.safe_load((ROOT / "assumptions/eligibility.yaml").read_text())["parameters"]}
    for c in ("rural", "suburban", "urban"):
        assert "D-363" in params[f"eligible_k_{c}"]["source"] and f"{b[f'eligible_k_{c}']}" in params[f"eligible_k_{c}"]["rationale"]
    # scored locked units agree with the registered freeze-3 scores (their n only)
    f = json.loads((ROOT / "validation/final_accuracy.json").read_text())
    assert d["scored_locked_units_check"]["lot_count"] == f["eligible_lots"]["all"]["n"]
    assert d["scored_locked_units_check"]["lot_room"] == f["lot_room"]["all"]["n"]
    # set (a) changes the fits only through York: the York diagnostic's figures
    y = json.loads((ROOT / "validation/accuracy/york_removal_diagnostic.json").read_text())["after_without_york"]
    a = d["after"]["a_restricted"]
    assert d["set_a_matches_york_diagnostic"] is True
    assert a["eligible_k_suburban"] == y["eligible_k_suburban"] and a["between_state_variance"] == y["between_state_variance"]
    assert a["hide_one_county_typical_abs"]["all"] == y["hide_one_county_typical_abs_all"]
