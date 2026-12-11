"""District inputs for every covered state and DC (districts states lane): the committed district index matches the
seat table, every members file maps to real district ids, and (where the local build exists) each state's app shapes
cover every district within the size budget and the crosswalk shares add to 1. No network. Montana is sealed: skipped."""

from __future__ import annotations

import json
from pathlib import Path

import polars as pl
import pytest

from bills import members
from districts.app_shapes import BUDGET_BYTES
from districts.build import load_seats
from districts.district_index import load

ROOT = Path(__file__).resolve().parents[2]
INDEX = load()
SEATS = load_seats()
COVERED = sorted(INDEX["states"])
SHAPES = ROOT / "outputs" / "app-districts"
FULL = ROOT / "data" / "processed" / "districts"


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
    d = SHAPES / st.lower()
    if not (d / "shapes.json").exists():
        pytest.skip("run `uv run python -m districts.app_shapes --all` first (needs make districts)")
    shapes = json.loads((d / "shapes.json").read_text())
    rows = json.loads((d / "districts.json").read_text())
    for ch, c in INDEX["states"][st]["chambers"].items():
        want = {x[0] for x in c["districts"]}
        assert {f["properties"]["district"] for f in shapes["features"] if f["properties"]["chamber"] == ch} == want, (st, ch)
        assert {r["district"] for r in rows if r["chamber"] == ch} == want, (st, ch)
        assert {r["chamber_label"] for r in rows if r["chamber"] == ch} == {c["label"]}, (st, ch)
    assert (d / "shapes.json").stat().st_size <= BUDGET_BYTES, st
    assert all(f["geometry"]["coordinates"] for f in shapes["features"]), st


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
    p = SHAPES / st.lower() / "counties.json"
    if not p.exists():
        pytest.skip("run `uv run python -m districts.county_shapes --all` first (needs the Census county file on disk)")
    fc = json.loads(p.read_text())
    fips = INDEX["states"][st]["fips"]
    ids = [f["properties"]["geoid"] for f in fc["features"]]
    assert ids and len(ids) == len(set(ids)) and all(i.startswith(fips) and len(i) == 5 for i in ids), st
    assert all(f["geometry"]["coordinates"] and f["properties"]["name"] for f in fc["features"]), st
    assert p.stat().st_size <= COUNTY_BUDGET, st
    if (FULL / "sld_crosswalk.parquet").exists():  # CT: its 8 former counties, as the runs and the crosswalk use
        cw = set(pl.scan_parquet(FULL / "sld_crosswalk.parquet")
                 .filter((pl.col("state_fips") == fips) & (pl.col("target_type") == "county"))
                 .select("target_geoid").unique().collect()["target_geoid"])
        assert set(ids) == cw, st


def test_connecticut_counties_are_its_eight_former_counties():
    p = SHAPES / "ct" / "counties.json"
    if not p.exists():
        pytest.skip("run `uv run python -m districts.county_shapes --fetch-2020` and `--state CT` first")
    ids = [f["properties"]["geoid"] for f in json.loads(p.read_text())["features"]]
    assert ids == [f"09{c:03d}" for c in range(1, 16, 2)]
    shares = json.loads((SHAPES / "ct" / "county_shares.json").read_text())["chambers"]
    assert {g for ch in shares.values() for d in ch.values() for g in d} == set(ids)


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
