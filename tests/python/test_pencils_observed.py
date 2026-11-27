"""Pencils observed measure (pipeline/pencils_observed.py; D-399): linking, possible pairs, sums and county reconciliation,
on synthetic rows and on the shipped bundles."""

import json
from pathlib import Path

import pytest

from pipeline import pencils_observed as O

ROOT = Path(__file__).resolve().parents[2]
SHIP = ROOT / "app/public/bundles/pa/pencils"


def test_share_pair_keeps_every_part_possible_and_adds_up():
    for b, h, sh in ((3, 7, {"a": 1, "b": 1, "c": 1}), (1, 4, {"a": 0.7, "b": 0.3}), (10, 23, {"a": 5, "b": 3, "c": 2}), (2, 8, {"a": 1, "b": 1}), (0, 0, {"a": 1})):
        out = O.share_pair(b, h, sh)
        assert sum(x[0] for x in out.values()) == b and sum(x[1] for x in out.values()) == h
        assert all(2 * x[0] <= x[1] <= 4 * x[0] for x in out.values()), out
    with pytest.raises(ValueError):
        O.share_pair(2, 9, {"a": 1})


def test_round_shares_largest_remainder():
    assert O.round_shares(5, {"a": 1, "b": 1, "c": 1}) == {"a": 2, "b": 2, "c": 1}
    assert sum(O.round_shares(7, {"a": 0.2, "b": 0.5, "c": 0.3}).values()) == 7


def test_link_by_bps_id_keeps_the_places_list_code_and_credits_unincorporated_rows_to_the_county():
    munis = {"4200359032": "Penn Hills township", "4200300100": "Aleppo township"}
    rows = [
        {"year": 2021, "county": "42003", "id6": "42518500", "name": "Penn Hills township", "mcd": "4200359032", "b": 1, "h": 2},
        {"year": 2024, "county": "42003", "id6": "42518500", "name": "Penn Hills municipality", "mcd": "4200359040", "b": 2, "h": 5},
        {"year": 2024, "county": "42003", "id6": "42999900", "name": "Allegheny County Part Unincorporated Area", "mcd": None, "b": 3, "h": 8},
        {"year": 2024, "county": "42003", "id6": "42000100", "name": "Aleppo township", "mcd": None, "b": 1, "h": 3},
    ]
    obs, unin, stats = O.link(rows, munis)
    assert obs["4200359032"]["b"] == 3 and obs["4200359032"]["h"] == 7
    assert obs["4200300100"]["b"] == 1 and stats["by_name"] == 1
    assert (unin["42003"]["b"], unin["42003"]["h"], unin["42003"]["rows"]) == (3, 8, 1)
    assert stats["unlinked"] == []


def test_county_permit_office_rows_cover_the_municipalities_without_their_own_row():
    munis = {"4200100116": "Abbottstown borough", "4200102928": "Arendtsville borough", "4206500100": "Big Run borough", "4206500200": "Brookville borough"}
    rows = [{"year": 2023, "county": "42001", "id6": "42002200", "name": "Adams County", "mcd": None, "b": 0, "h": 0},
            {"year": 2023, "county": "42065", "id6": "42325600", "name": "Jefferson County", "mcd": None, "b": 2, "h": 5},
            {"year": 2023, "county": "42065", "id6": "42000300", "name": "Brookville borough", "mcd": "4206500200", "b": 1, "h": 2}]
    hu = {m: {("house", "001"): 10, ("senate", "001"): 10} for m in munis}
    chu = {c: {("house", "001"): 20, ("senate", "001"): 20} for c in ("42001", "42065")}
    areas, info = O.build_areas(rows, munis, {"42001": "Adams County", "42065": "Jefferson County"}, {m: 10 for m in munis}, hu, chu)
    adams = areas[("municipality", "4200100116")]["observed"]
    assert adams["buildings"] == 0 and "no building with 2 to 4 homes" in adams["source"]
    assert areas[("county", "42001")]["observed"]["places_total"] == 2
    big_run = areas[("municipality", "4206500100")]["observed"]
    assert "within its county total (2 buildings)" in big_run["source"]
    assert areas[("county", "42065")]["observed"]["buildings"] == 3 and areas[("county", "42065")]["observed"]["places_total"] == 1
    assert O.check(areas, info, {"42001": (0, 0), "42065": (3, 7)}) == []


def test_check_catches_impossible_pairs_and_county_mismatch():
    munis = {"4200359032": "Penn Hills township"}
    rows = [{"year": 2024, "county": "42003", "id6": "42518500", "name": "Penn Hills township", "mcd": "4200359032", "b": 2, "h": 5}]
    hu = {"4200359032": {("house", "001"): 10, ("senate", "001"): 10}}
    chu = {"42003": {("house", "001"): 10, ("senate", "001"): 10}}
    areas, info = O.build_areas(rows, munis, {"42003": "Allegheny County"}, {"4200359032": 10}, hu, chu)
    assert O.check(areas, info, {"42003": (2, 5)}) == []
    assert any("county 42003" in p for p in O.check(areas, info, {"42003": (3, 7)}))
    areas[("house", "002")]["observed"].update(buildings=1, homes=9)
    assert any("impossible pair" in p for p in O.check(areas, info, {"42003": (2, 5)}))


@pytest.mark.skipif(not (SHIP / "index.json").exists(), reason="bundles not built")
def test_shipped_bundles_hold_the_bounds_and_add_up():
    def obs(kind, aid):
        return json.loads((SHIP / kind / f"{aid}.json").read_text())["observed"]
    st = obs("state", "42")
    for f in SHIP.glob("*/*.json"):
        o = json.loads(f.read_text())["observed"]
        assert 2 * o["buildings"] <= o["homes"] <= 4 * o["buildings"], f
        assert o["places_with_any"] <= o["places_total"], f
    for kind, n in (("house", 203), ("senate", 50)):
        assert sum(obs(kind, f"{i:03d}")["buildings"] for i in range(1, n + 1)) == st["buildings"]
        assert sum(obs(kind, f"{i:03d}")["homes"] for i in range(1, n + 1)) == st["homes"]
        for i in range(1, n + 1):
            assert "not where the permits were issued" in obs(kind, f"{i:03d}")["source"], (kind, i)
    counties = [f.stem for f in (SHIP / "county").glob("*.json")]
    assert sum(obs("county", c)["buildings"] for c in counties) == st["buildings"]
    import polars as pl
    from pipeline.sealed import read_county_permits
    if not (ROOT / "data/processed/permits_county_annual.parquet").is_file():  # D-438: say why, never pass silently
        pytest.skip("needs data/processed/permits_county_annual.parquet (make data); the bundle bounds above were checked, the county sums need the table")
    cp = read_county_permits().filter((pl.col("state_fips") == "42") & pl.col("year").is_between(2021, 2025))
    for g, b, h in cp.group_by("geoid").agg((pl.col("bldgs_2") + pl.col("bldgs_34")).sum(), (pl.col("units_2") + pl.col("units_34")).sum()).iter_rows():
        assert (obs("county", g)["buildings"], obs("county", g)["homes"]) == (b, h), g
