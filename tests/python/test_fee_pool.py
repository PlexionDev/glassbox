"""E-101 (D-138): pooled fee prior by density class (pipeline/fee_pool.py)."""

import json
import math
import random

from pipeline import crossval, fee_pool as fp


def _rows(seed=1, n=6, shift=0.0):
    random.seed(seed)
    true = {"urban": math.log(4000), "suburban": math.log(10000), "rural": math.log(6000)}
    rows = []
    for st, u in (("42", -0.3), ("48", 0.3)):
        for c in fp.CLASSES:
            for i in range(n):
                rows.append({"unit": f"{st}{c}{i}", "state": st, "county": f"{st}{c}{i}", "cls": c,
                             "total": math.exp(true[c] + u + shift + random.gauss(0, 0.5)), "partial": False})
    return rows


def test_fit_recovers_levels_and_orders_states():
    ft = fp.fit(_rows())
    m42, _ = fp.level_prior(ft, "42", "suburban")
    m48, _ = fp.level_prior(ft, "48", "suburban")
    assert m42 < m48
    assert abs(math.exp(fp.level_prior(ft, "__none__", "suburban")[0]) / 10000 - 1) < 0.35


def test_state_without_rows_is_wider():
    ft = fp.fit(_rows())
    assert fp.level_prior(ft, "__none__", "urban")[1] > fp.level_prior(ft, "42", "urban")[1]
    assert ft["tau"] >= fp.TAU_FLOOR


def test_lower_bounds_pull_the_level_up_never_down():
    rows = _rows()
    base = fp.level_prior(fp.fit(rows), "42", "rural")[0]
    up = rows + [{"unit": "x", "state": "42", "county": "x", "cls": "rural", "total": 30000.0, "partial": True}]
    low = rows + [{"unit": "y", "state": "42", "county": "y", "cls": "rural", "total": 100.0, "partial": True}]
    assert fp.level_prior(fp.fit(up), "42", "rural")[0] > base
    assert abs(fp.level_prior(fp.fit(low), "42", "rural")[0] - base) < 0.05


def test_locked_units_never_reach_the_fit():
    rows = [dict(r, cls="urban") for r in fp.raw_rows()]
    tune = fp.tuning_rows(rows)
    assert not {r["unit"] for r in tune} & crossval.locked("fees")
    assert {r["unit"] for r in rows} - {r["unit"] for r in tune} == crossval.locked("fees") & {r["unit"] for r in rows}


def test_committed_file_matches_a_refit_of_its_rows():
    doc = json.loads(fp.OUT.read_text())
    rows = [{"unit": r["unit"], "state": r["state"], "county": r["county"], "cls": r["class"], "total": r["total"], "partial": r["partial"]} for r in doc["fit_rows"]]
    assert not {r["unit"] for r in rows} & crossval.locked("fees")
    ft = fp.fit(rows)
    for st, by in doc["level_prior"].items():
        for c, p in by.items():
            m, s = fp.level_prior(ft, st if st != "other" else "__none__", c)
            assert abs(m - p["mean_log"]) < 1e-3 and abs(s - p["sd_log"]) < 1e-3
    for c in doc["local"].values():
        assert sum(t["share"] for t in c["towns"]) <= 1 + 1e-9


def test_class_cutoffs_match_eligibility_yaml():
    import yaml

    params = {p["id"]: p["value"] for p in yaml.safe_load((fp.ROOT / "assumptions/eligibility.yaml").read_text())["parameters"]}
    assert params["density_suburban_from"] == fp.SUBURBAN_FROM and params["density_urban_from"] == fp.URBAN_FROM


def test_cross_validation_holds_out_the_whole_county():
    rows = _rows(n=4)
    rows += [dict(rows[0], unit="twin", total=rows[0]["total"] * 50)]  # same county as rows[0]: must not inform its estimate
    base = fp.cross_validate(_rows(n=4))
    with_twin = fp.cross_validate(rows)
    first = lambda r: next(x for x in r["rows"] if x["unit"] == rows[0]["unit"])  # noqa: E731
    assert first(base)["estimate_county_out"] == first(with_twin)["estimate_county_out"]
    assert first(with_twin)["estimate_town_out"] > first(base)["estimate_town_out"]


def test_committed_file_gives_texas_and_pennsylvania_documented_fees_and_no_new_hampshire_rows():
    doc = json.loads(fp.OUT.read_text())
    states = {c["state"] for c in doc["local"].values()}
    assert {"42", "48"} <= states and "33" not in states
