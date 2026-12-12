"""District inputs for every covered state and DC (districts states lane): the committed district index matches the
seat table, every members file maps to real district ids, each state's app shapes cover every district within the size
budget (from the committed summary of the git-ignored build outputs, D-519, so this runs in CI; checked against the
outputs where built), and (where the local build exists) the crosswalk shares add to 1. No network. Montana is sealed."""

from __future__ import annotations

import json
from pathlib import Path

import polars as pl
import pytest

from bills import members
from districts.app_shapes import BUDGET_BYTES, SUMMARY, summarize
from districts.build import load_seats
from districts.district_index import load

ROOT = Path(__file__).resolve().parents[2]
INDEX = load()
SEATS = load_seats()
COVERED = sorted(INDEX["states"])
SHAPES = ROOT / "outputs" / "app-districts"
FULL = ROOT / "data" / "processed" / "districts"
# D-519: the outputs are git-ignored; the committed summary carries what these tests check, so they run in CI.
BUILT = json.loads(SUMMARY.read_text())["states"]


def built(st: str) -> dict:
    """The state's build outputs as the tests check them: from outputs/app-districts where built (and then the committed
    summary must be their own), else from the committed summary."""
    real = summarize(SHAPES / st.lower())
    if real is not None:
        assert BUILT.get(st) == real, f"{st}: districts/app_districts_summary.json is stale (uv run python -m districts.app_shapes --summary)"
        return real
    assert st in BUILT, f"{st}: not in districts/app_districts_summary.json"
    return BUILT[st]


def test_summary_covers_every_covered_state():
    assert sorted(BUILT) == COVERED and "MT" not in BUILT


def test_index_covers_every_state_and_dc_but_montana():
    assert len(COVERED) == 50 and "MT" not in COVERED and "DC" in COVERED
    for st in COVERED:
        ch = set(INDEX["states"][st]["chambers"])
        assert ch == ({"senate"} if st in ("NE", "DC") else {"house", "senate"}), st
    assert INDEX["states"]["NE"]["chambers"]["senate"]["label"] == "Legislature (one chamber)"
    assert INDEX["states"]["DC"]["chambers"]["senate"]["label"] == "Council ward"


@pytest.mark.parametrize("st", COVERED)
def test_index_seats_match_seat_table(st):
    s = INDEX["states"][st]
    ent = SEATS["states"][s["fips"]]
    for ch, key in (("house", "sldl"), ("senate", "sldu")):
        if ch not in s["chambers"]:
            continue
        ds = s["chambers"][ch]["districts"]
        assert len(ds) == ent[key]["districts"], (st, ch)
        assert sum(d[2] for d in ds) + int(ent[key].get("floterial_seats", 0)) == ent[key]["seats"], (st, ch)
        assert len({d[0] for d in ds}) == len(ds), (st, ch)


@pytest.mark.parametrize("st", COVERED)
def test_members_map_to_index_districts(st):
    f = json.loads((members.OUT / f"{st.lower()}.json").read_text())
    chambers = INDEX["states"][st]["chambers"]
    seats = {ch: {d[0]: d[2] for d in c["districts"]} for ch, c in chambers.items()}
    count: dict[tuple[str, str], int] = {}
    for m in f["members"]:
        ch = "senate" if m["chamber"] == "unicameral" else m["chamber"]
        if m["district_id"] is None:
            # Only seats with no single district: DC at-large members and chair, NH floterial House seats, Maine's
            # non-voting tribal representatives; and Vermont's Rutland-10 and -11, whose TIGER codes read as record codes.
            assert (st, m["chamber"]) in {("DC", "unicameral"), ("NH", "house"), ("ME", "house")} \
                or (st, m["district"]) in {("VT", "Rutland-10"), ("VT", "Rutland-11")}, (st, m["district"])
            continue
        assert m["district_id"] in seats[ch], (st, ch, m["district"], m["district_id"])
        count[(ch, m["district_id"])] = count.get((ch, m["district_id"]), 0) + 1
    for (ch, d), n in count.items():
        assert n <= seats[ch][d], f"{st} {ch} {d}: {n} members for {seats[ch][d]} seats"
    for ch, s in seats.items():  # vacancies (and Vermont's two withheld ids) only: at least 90 percent of districts name a member
        assert sum(1 for d in s if (ch, d) in count) >= 0.9 * len(s), (st, ch)


@pytest.mark.parametrize("st", COVERED)
def test_app_shapes_cover_every_district_within_budget(st):
    b = built(st)
    assert set(b["chambers"]) == set(INDEX["states"][st]["chambers"]), st
    for ch, c in INDEX["states"][st]["chambers"].items():
        want = {x[0] for x in c["districts"]}
        assert set(b["chambers"][ch]["shape_ids"]) == want, (st, ch)
        assert len(b["chambers"][ch]["shape_ids"]) == len(want), (st, ch, "one shape per district")
        assert set(b["chambers"][ch]["table_ids"]) == want, (st, ch)
        assert b["chambers"][ch]["labels"] == [c["label"]], (st, ch)
    assert b["shapes_bytes"] <= BUDGET_BYTES, st
    assert b["shapes_have_coordinates"], st


@pytest.mark.skipif(not (FULL / "sld_crosswalk.parquet").exists(), reason="run `make districts` first (large download)")
def test_crosswalk_county_shares_sum_to_one_for_every_covered_state():
    fips = {s["fips"] for s in INDEX["states"].values()}
    x = (pl.scan_parquet(FULL / "sld_crosswalk.parquet")
         .filter(pl.col("state_fips").is_in(fips) & (pl.col("target_type") == "county"))
         .group_by("state_fips", "chamber", "target_geoid").agg(s=pl.col("share_of_target").sum()).collect())
    assert set(x["state_fips"].unique()) == fips
    assert float((x["s"] - 1).abs().max()) < 1e-9


@pytest.mark.parametrize("st", COVERED)
def test_county_shapes_cover_every_county_within_budget(st):
    from districts.county_shapes import BUDGET_BYTES as COUNTY_BUDGET
    c = built(st).get("counties")
    assert c is not None, f"{st}: no counties.json (uv run python -m districts.county_shapes --all)"
    fips = INDEX["states"][st]["fips"]
    ids = c["geoids"]
    assert ids and len(ids) == len(set(ids)) and all(i.startswith(fips) and len(i) == 5 for i in ids), st
    assert c["complete"], st
    assert c["bytes"] <= COUNTY_BUDGET, st
    # every county the crosswalk shares out has a shape (the committed shares, CI as well as local)
    assert set(built(st).get("county_share_geoids", [])) <= set(ids), st
    if (FULL / "sld_crosswalk.parquet").exists():  # CT: its 8 former counties, as the runs and the crosswalk use
        cw = set(pl.scan_parquet(FULL / "sld_crosswalk.parquet")
                 .filter((pl.col("state_fips") == fips) & (pl.col("target_type") == "county"))
                 .select("target_geoid").unique().collect()["target_geoid"])
        assert set(ids) == cw, st


def test_connecticut_counties_are_its_eight_former_counties():
    b = built("CT")
    ids = b["counties"]["geoids"]
    assert ids == [f"09{c:03d}" for c in range(1, 16, 2)]
    assert set(b["county_share_geoids"]) == set(ids)


@pytest.mark.skipif(not (FULL / "sld_crosswalk.parquet").exists(), reason="run `make districts` first (large download)")
def test_nebraska_perkins_county_split_is_the_2020_count():
    """The 8.6-point gap the bundle builder reported (Senate 044, county 31135) is the ACS 2019-2023 estimate of a
    900-person county part (895 +/- 135 in district 042), not the crosswalk: the D-081 split is the 2020 count of every
    block (1,153 in 042 and 1,705 in 044, the county's 2,858 people in the 2020 census)."""
    x = (pl.scan_parquet(FULL / "sld_crosswalk.parquet")
         .filter((pl.col("target_type") == "county") & (pl.col("target_geoid") == "31135") & (pl.col("chamber") == "sldu"))
         .collect().sort("district"))
    assert x["district"].to_list() == ["042", "044"] and x["pop"].to_list() == [1153, 1705]
    assert x["share_of_target"].sum() == pytest.approx(1.0, abs=1e-12)
    blocks = (pl.scan_parquet(FULL / "sld_block_assignment.parquet").filter(pl.col("county") == "31135")
              .group_by("sldu_district").agg(pl.col("pop").sum(), (pl.col("sldu_assignment") == "bef").all().alias("bef")).collect().sort("sldu_district"))
    assert blocks["pop"].to_list() == [1153, 1705] and blocks["bef"].all()
