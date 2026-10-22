"""The frozen P5 reform-episode register follows its own inclusion rule (validation/p5/episode_register_rule.json, D-263).

Reads only the register, the rule, the protocol, the locked and sealed lists and the source provenance: no permit
file, forecast or score.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import pytest

REGS = {v: json.loads((ROOT / f"validation/p5/{v}").read_text()) for v in ("reform_episode_register.json", "reform_episode_register_v2.json")}
RULE = json.loads((ROOT / "validation/p5/episode_register_rule.json").read_text())
PROTO = json.loads((ROOT / "validation/protocol_v2.json").read_text())
LOCKED = json.loads((ROOT / "validation/locked_test_set.json").read_text())["locked"]
SEALED_CY = json.loads((ROOT / "validation/sealed_county_years.json").read_text())["counties"]
PROV = json.loads((ROOT / "validation/p5/episode_sources_provenance.json").read_text())

CATALOG = {e["id"]: e for e in PROTO["reform_episode_catalog"]["episodes"]}
MASKED = set(PROTO["sealing"]["masked_state_fips"])
TUNING_AREAS = {"06", "33", "27053", "41051", "48201", "48453"}  # rule 4: CA and NH statewide; the four tuning counties
LAST = 2025


def areas(e):
    ha = e["held_out_area"]
    return [ha["state"]] if "state" in ha else ha["counties"]


def touches(a, b):
    return a.startswith(b) or b.startswith(a)


@pytest.fixture(params=sorted(REGS))
def REG(request):
    return REGS[request.param]


@pytest.fixture
def ELIGIBLE(REG):
    return [e for e in REG["episodes"] if e["status"] == "eligible"]


def test_rule_version_named(REG, ELIGIBLE):
    assert REG["rule"] == "validation/p5/episode_register_rule.json" and REG["rule_version"] == RULE["version"]


def test_statuses_known(REG, ELIGIBLE):
    assert {e["status"] for e in REG["episodes"]} <= set(RULE["statuses"])
    assert len({e["id"] for e in REG["episodes"]}) == len(REG["episodes"])


def test_every_catalog_episode_classified_with_catalog_year(REG, ELIGIBLE):
    ids = {e["id"]: e for e in REG["episodes"]}
    for cid, c in CATALOG.items():
        assert cid in ids, cid
        assert ids[cid]["reform_year"] == c["reform_year"], cid
        assert ids[cid]["protocol_status"] == c["status"], cid


def test_tuning_and_sealed_never_eligible(REG, ELIGIBLE):
    sealed = set(PROTO["sealing"]["sealed_cases"])
    for e in REG["episodes"]:
        c = CATALOG.get(e["id"], {})
        if c.get("status") == "tuning":
            assert e["status"] == "tuning"
        if c.get("status") == "sealed" or e["id"] in sealed or MASKED & set(e["states"]):
            assert e["status"] == "sealed"


def test_eligible_dates_and_post_years(REG, ELIGIBLE):
    for e in ELIGIBLE:
        ry = e["reform_year"]
        assert 1995 <= ry <= 2022, e["id"]
        assert str(e["effective"]).startswith(str(ry)), e["id"]
        assert e["post_years"] == list(range(ry + 1, min(ry + 5, LAST) + 1)), e["id"]
        assert len(e["post_years"]) >= PROTO["holdout"]["min_post_years"], e["id"]
        assert e["protocol_status"] in ("candidate", "candidate_qualified")
        assert e["family"] in RULE["families"]


def test_eligible_areas_clear_of_masked_tuning_sealed_and_each_other(REG, ELIGIBLE):
    for e in ELIGIBLE:
        assert not MASKED & set(e["states"]), e["id"]
        for a in areas(e):
            assert not any(touches(a, t) for t in TUNING_AREAS), (e["id"], a)
            for s in SEALED_CY:
                assert not (touches(a, s["prefix"]) and int(s["from"]) <= max(e["post_years"])), (e["id"], s)
    for i, e in enumerate(ELIGIBLE):
        for f in ELIGIBLE[i + 1:]:
            if any(touches(a, b) for a in areas(e) for b in areas(f)):
                assert not set(e["post_years"]) & set(f["post_years"]), (e["id"], f["id"])


def test_locked_overlap_recorded_and_no_reform_family_lock(REG, ELIGIBLE):
    for e in ELIGIBLE:
        want = []
        for fam, units in LOCKED.items():
            for u in units:
                u0 = u.split(":")[0]
                if any(touches(a, u0) if len(a) == 2 else (u0 == a or u0 == a[:2]) for a in areas(e)):
                    want.append(f"{fam}:{u}")
        assert sorted(e["locked_overlap"]) == sorted(want), e["id"]
        assert not [x for x in want if x.split(":")[0] in ("sibling_zoning", "adu_uptake", "fees")], e["id"]


def test_eligible_sources_archived(REG, ELIGIBLE):
    got = {(f["doc"], f["sha256"]) for r in PROV["runs"] for s in r["sources"] for f in s["files"]}
    for e in ELIGIBLE:
        assert e["sources"], e["id"]
        for s in e["sources"]:
            assert (s["doc"], s["sha256"]) in got, (e["id"], s["doc"])


def test_v2_keeps_every_v1_record_and_records_post_windows():
    v1, v2 = REGS["reform_episode_register.json"], REGS["reform_episode_register_v2.json"]
    assert {e["id"] for e in v1["episodes"]} <= {e["id"] for e in v2["episodes"]}
    for e in v2["episodes"]:
        if e["status"] == "eligible":
            w = e["post_window"]
            assert w["observed_in_permit_table"] == e["post_years"]
            assert w["complete"] == (len(e["post_years"]) == 5)
