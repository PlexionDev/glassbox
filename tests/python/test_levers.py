"""Lever library (levers/, D-103) and the limits register (D-104).

- Every lever validates against levers/schema/lever.schema.json.
- Every mechanism input names an existing parameter, overlay parameter, cli/run.ts flag, scenario, stress test or
  bill definition, or is marked "needs_capability".
- Every range has a source, points to a parameter that carries one, or is labelled "judgment"; "pending" and
  "not_quantified" only where allowed.
- The evidence grade is strong, moderate or limited.
- D-priority levers are disclosed-only, with a bias direction and a register row; the register in
  docs/MODEL_AND_ASSUMPTIONS.md matches the lever files.
- Catalog coverage: the ten D levers Paul listed are present; every catalog row named exists in the catalog.
No model run reads the library, so these tests are the only consumer.
"""

import copy
import re
from pathlib import Path

import pytest
import yaml

from levers import validate as v

FILES = v.lever_files()
LEVERS = {f.stem: yaml.safe_load(f.read_text()) for f in FILES}
CTX = v.context()

D_LEVERS = {  # Paul's list (D-104)
    "housing_targets_builders_remedy", "ceqa_nepa_reform", "vacancy_taxes", "short_term_rental_limits",
    "investor_ownership_caps", "homebuyer_assistance", "energy_code_costs", "elevator_rules",
    "migration_immigration", "rent_stabilization",
    "property_tax_portability", "capital_gains_home_exclusion",  # added by Paul's 2026-10-17 request (D-130)
}
ALREADY_MODELED = {"adu_by_right", "missing_middle", "tod_upzoning", "parking_minimums", "impact_fees", "pa_bill_overlays"}


def test_library_is_complete():
    assert len(FILES) >= 40
    assert {k for k, lv in LEVERS.items() if lv["priority"] == "D"} == D_LEVERS
    assert ALREADY_MODELED <= set(LEVERS)
    assert LEVERS["min_lot_size_caps"]["status"] == "partial"  # E-071, case-only (D-098)


@pytest.mark.parametrize("stem", sorted(LEVERS))
def test_lever_matches_schema(stem):
    assert v.schema_errors(LEVERS[stem]) == []


@pytest.mark.parametrize("stem", sorted(LEVERS))
def test_lever_semantic_rules(stem):
    assert v.lever_errors(LEVERS[stem], CTX, stem) == []


def test_whole_library_validates():
    assert v.all_errors() == []


def test_every_input_exists_or_needs_capability():
    for lv in LEVERS.values():
        inputs = [i for m in lv["mechanisms"] for i in m["inputs"]] + lv.get("stress_scenario", {}).get("inputs", [])
        for i in inputs:
            k = i["kind"]
            if k == "needs_capability":
                assert i["capability"].strip()
            elif k == "parameter":
                assert i["id"] in CTX["params"], (lv["id"], i)
            elif k == "overlay_parameter":
                assert i["id"] in v.overlay_ids(i["file"]), (lv["id"], i)
            elif k == "flag":
                assert i["id"] in CTX["flags"], (lv["id"], i)
            elif k == "scenario":
                assert i["id"] in CTX["scenarios"], (lv["id"], i)
            elif k == "stress_test":
                assert i["id"] in CTX["stress"], (lv["id"], i)
            elif k == "bill_definition":
                assert (v.ROOT / i["id"]).is_file(), (lv["id"], i)
            else:
                pytest.fail(f"unknown input kind {k}")


def test_every_range_is_sourced_parameter_backed_or_labelled():
    for lv in LEVERS.values():
        for m in lv["mechanisms"]:
            r, b = m["range"], m["range"]["basis"]
            if b in ("sourced", "derived"):
                assert r.get("source") and r.get("citation"), (lv["id"], m["mechanism"])
            elif b == "judgment":
                assert r.get("rationale") and r["distribution"]["type"] != "fixed", (lv["id"], m["mechanism"])
            elif b == "parameter":
                assert any(i["kind"] in ("parameter", "overlay_parameter") for i in m["inputs"]), (lv["id"], m["mechanism"])
            elif b == "pending":
                assert lv["priority"] in ("P1", "P2") and lv["status"] != "modeled", lv["id"]
            else:
                assert b == "not_quantified" and lv["status"] == "disclosed_only", lv["id"]


def test_evidence_grade_is_one_of_three():
    for lv in LEVERS.values():
        assert lv["evidence"]["grade"] in ("strong", "moderate", "limited") and lv["evidence"]["reason"].strip()


def test_d_levers_are_disclosed_only_with_bias():
    for stem in D_LEVERS:
        lv = LEVERS[stem]
        assert lv["status"] == "disclosed_only"
        assert lv["bias"]["direction"] in ("over", "under", "unknown") and lv["bias"]["reason"].strip()
        assert lv["not_modeled_reason"].strip() and lv["register"]["why_not_modeled"].strip()


def test_modeled_levers_map_to_existing_inputs():
    for lv in LEVERS.values():
        if lv["status"] == "modeled":
            kinds = {i["kind"] for m in lv["mechanisms"] for i in m["inputs"]}
            assert kinds - {"needs_capability"}, lv["id"]
            assert all(m["range"]["basis"] not in ("pending", "not_quantified") for m in lv["mechanisms"]), lv["id"]


def test_statute_facts_unverified_unless_recorded():
    for lv in LEVERS.values():
        for j in lv["jurisdictions"]:
            pt = j["primary_text"]
            if pt["status"] == "verified":
                assert pt["register_id"] or (pt["verified_by"] and (v.ROOT / pt["verified_by"]).is_file()), (lv["id"], j)
                # Today only bill definitions built from hashed official text verify a statute (D-092).
                assert pt["register_id"] or pt["verified_by"].startswith("bills/definitions/"), (lv["id"], j)


def test_limits_register_matches_lever_files():
    text = Path("docs/MODEL_AND_ASSUMPTIONS.md").read_text()
    m = re.search(r"<!-- levers:limits-table:start -->\n(.*?)\n<!-- levers:limits-table:end -->", text, re.DOTALL)
    assert m, "limits register markers missing"
    assert m.group(1) == v.limits_table(v.load_all())
    assert "D-104" in text


def test_no_restricted_source_or_banned_word_in_library_docs():
    readme = Path("levers/README.md").read_text()
    for rx in CTX["banned"]:
        assert not rx.search(readme)
    for rx in CTX["restricted"]:
        for f in [*FILES, Path("levers/README.md")]:
            assert not rx.search(f.read_text()), (f.name, rx.pattern)


def test_validator_catches_problems():
    bad = copy.deepcopy(LEVERS["vacancy_taxes"])
    bad["status"] = "modeled"
    bad["evidence"]["grade"] = "weak"
    errs = v.lever_errors(bad, CTX, "vacancy_taxes")
    assert any("weak" in e for e in errs)
    bad["evidence"]["grade"] = "limited"
    bad["mechanisms"][0]["inputs"].append({"kind": "parameter", "id": "no_such_param"})
    bad["mechanisms"][0]["inputs"].append({"kind": "flag", "id": "no-such-flag"})
    bad["mechanisms"][1]["range"] = {"basis": "judgment", "value": 1, "distribution": {"type": "fixed"}, "units": "u", "rationale": "r"}
    bad["jurisdictions"][0]["primary_text"]["status"] = "verified"
    bad["cross_check"]["retrocast"] = "grand_rapids_housing_now_2018"
    bad["summary"] += " A smart engine, per Mercatus."
    errs = v.lever_errors(bad, CTX, "vacancy_taxes")
    for needle in ["priority D must have status disclosed_only", "no_such_param", "no-such-flag", "judgment range must be a range",
                   "verified needs register_id", "sealed case", "banned word", "restricted source"]:
        assert any(needle in e for e in errs), needle
    sourced = copy.deepcopy(LEVERS["missing_middle"])
    sourced["mechanisms"][0]["range"] = {"basis": "sourced", "value": 5, "distribution": {"type": "uniform", "min": 0, "max": 1}, "units": "u"}
    errs = v.lever_errors(sourced, CTX, "missing_middle")
    assert any("sourced range needs" in e for e in errs)
    sourced["mechanisms"][0]["range"].update(source="s", citation="c")
    assert any("outside [0, 1]" in e for e in v.lever_errors(sourced, CTX, "missing_middle"))
