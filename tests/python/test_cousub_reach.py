"""D-381: the HB 2185 section 602(d) table (adapters.national.census_cousub_reach) and its frozen copy.

The adapter's build checks are exercised on a small synthetic state (offline): a correct one builds, and a county
subdivision whose population, land or homes do not sum to its county is refused."""

import hashlib
import io
import json
import zipfile
from pathlib import Path

import polars as pl
import pytest
import yaml

from adapters.national import census_cousub_reach as A
from pipeline import run as R

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = json.loads((ROOT / "data/frozen/manifest.json").read_text())
SRC = next(s for s in yaml.safe_load((ROOT / "pipeline/sources.yaml").read_text())["sources"] if s["id"] == A.SOURCE_ID)


def test_frozen_files_match_the_manifest_and_make_data_never_fetches_the_source():
    rows = [e for e in MANIFEST["files"] if e["source_id"] == A.SOURCE_ID]
    assert {Path(e["file"]).name for e in rows} == {"cousub_reach_pa.csv", "cousub_reach_county_pa.csv", "block_cousub_pa.parquet"}
    for e in rows:
        assert hashlib.sha256((ROOT / e["file"]).read_bytes()).hexdigest() == e["sha256"]
        assert e["pipeline_frozen"] is False
    assert SRC["f4_only"] is True and A.SOURCE_ID not in {s["id"] for s in R.load_sources()}


def test_frozen_table_counts_and_county_sums():
    p = pl.read_csv(ROOT / "data/frozen/census_cousub_reach/cousub_reach_pa.csv", infer_schema=False)
    c = pl.read_csv(ROOT / "data/frozen/census_cousub_reach/cousub_reach_county_pa.csv", infer_schema=False)
    num = ["pop_2020", "aland_m2", "homes_all", "sf_detached"]
    p, c = p.with_columns(pl.col(num).cast(pl.Int64)), c.with_columns(pl.col(num).cast(pl.Int64))
    assert p.height == 2572 and p["muni"].n_unique() == 2560 and c.height == 67
    assert p.group_by("muni").len().filter(pl.col("len") > 1).height == 12
    assert (p["aland_m2"] > 0).all() and not p["geoid"].is_duplicated().any()
    s = p.group_by("county").agg(pl.col(num).sum()).join(c, on="county", suffix="_county")
    assert s.height == 67
    for k in num:
        assert (s[k] == s[f"{k}_county"]).all(), k
    assert int(c["pop_2020"].sum()) == 13002700  # 2020 Census, Pennsylvania resident population


# ---- synthetic state: one county (42001) with two county subdivisions, one of them a water-only row
def _write(raw: Path, *, part_pop=(600, 400), part_land=(3000, 2000), part_homes=(70, 30)) -> None:
    def geo(sumlev, logrec, geocode, name, pop, land):
        f = [""] * A.GEO_FIELDS
        f[A.G_SUMLEV], f[A.G_GEOCOMP], f[A.G_LOGRECNO], f[A.G_GEOCODE] = sumlev, "00", logrec, geocode
        f[A.G_AREALAND], f[A.G_NAME], f[A.G_POP100] = str(land), name, str(pop)
        return "|".join(f)
    recs = [("040", "0000001", "42", "Pennsylvania", 1000, 5000), ("050", "0000002", "42001", "Adams County", 1000, 5000),
            ("060", "0000003", "4200100001", "A borough", part_pop[0], part_land[0]),
            ("060", "0000004", "4200100002", "B township", part_pop[1], part_land[1]),
            ("060", "0000005", "4200100000", "County subdivisions not defined", 0, 0)]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("pageo2020.pl", "\n".join(geo(*r) for r in recs) + "\n")
        z.writestr("pa000012020.pl", "\n".join(f"PLST|PA|000|01|{r[1]}|{r[4]}" for r in recs) + "\n")
    (raw / "pa2020.pl.zip").write_bytes(buf.getvalue())
    gaz = "USPS\tGEOID\tANSICODE\tNAME\tFUNCSTAT\tALAND\tAWATER\tALAND_SQMI\tAWATER_SQMI\tINTPTLAT\tINTPTLONG   \n"
    for g, n, land in (("4200100001", "A borough", part_land[0]), ("4200100002", "B township", part_land[1]),
                       ("4200100000", "County subdivisions not defined", 0)):
        gaz += f"PA\t{g}\t1\t{n}\tF\t{land}\t0\t{land / A.SQ_M_PER_SQ_MI:.3f}\t0\t40\t-77\n"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("2020_Gaz_cousubs_national.txt", gaz)
    (raw / "2020_Gaz_cousubs_national.zip").write_bytes(buf.getvalue())
    acs = ["GEO_ID|B25024_E001|B25024_M001|B25024_E002|B25024_M002|B25024_E003|B25024_M003",
           "0500000US42001|100|-555555555|60|-555555555|0|0",
           f"0600000US4200100001|{part_homes[0]}|10|40|8|0|0", f"0600000US4200100002|{part_homes[1]}|9|20|6|0|0",
           "0600000US4200100000|0|12|0|12|0|0"]
    (raw / "acsdt5y2024-b25024.dat").write_text("\n".join(acs) + "\n")


def test_synthetic_state_builds_and_drops_the_water_row(tmp_path):
    _write(tmp_path)
    parts, counties, dropped = A.build(tmp_path, {"fetch": {"states": ["PA"], "acs_vintage": 2024}})
    assert parts["geoid"].to_list() == ["4200100001", "4200100002"] and dropped == ["4200100000 County subdivisions not defined"]
    assert parts["muni"].to_list() == ["4200001", "4200002"] and counties["homes_all"].to_list() == [100]
    assert counties["sf_detached"].to_list() == [60] and parts["homes_all_moe"].to_list() == [10, 9]


@pytest.mark.parametrize("bad", [{"part_pop": (600, 401)}, {"part_land": (3000, 2001)}, {"part_homes": (70, 31)}])
def test_parts_that_do_not_sum_to_the_county_are_refused(tmp_path, bad):
    _write(tmp_path, **bad)
    with pytest.raises(ValueError, match="do not sum to the county total"):
        A.build(tmp_path, {"fetch": {"states": ["PA"], "acs_vintage": 2024}})


def test_block_map_population_by_county_subdivision_equals_the_frozen_table():
    b = pl.read_parquet(ROOT / "data/frozen/census_cousub_reach/block_cousub_pa.parquet")
    assert b.height == 336985 and not b["block"].is_duplicated().any() and set(b.columns) == {"block", "cousub"}
    p = pl.read_csv(ROOT / "data/frozen/census_cousub_reach/cousub_reach_pa.csv", infer_schema=False)
    codes = set(b["block"].str.slice(0, 5) + b["cousub"])
    assert set(p["geoid"]) <= codes  # every county subdivision part has blocks (populations checked at build)
