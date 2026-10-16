"""State legislative districts (districts/build.py, districts/check.py).

Offline: a tiny synthetic state written in the real file formats (PL 94-171 zip, block equivalency zips, TIGER
shapefile zips) runs through the same build and the same all-states check. Data-dependent: when a full
`make districts` output exists in data/processed/districts/, the all-states check runs on it (skipped otherwise,
like other tests that need large local files).
"""

from __future__ import annotations

import io
import os
import shutil
import struct
import zipfile
from pathlib import Path

import polars as pl
import pytest
import yaml

from districts import build as b
from districts.check import check

ST = "42"  # synthetic content under Pennsylvania's code (the build only accepts real state codes)
SEATS = {"states": {ST: {"usps": "PA",
                         "sldu": {"districts": 2, "seats": 2, "source": "https://example.org/"},
                         "sldl": {"districts": 1, "seats": 2, "seats_per_district": 2, "source": "https://example.org/"}}}}

# block: (x, y, pop, county3, tract6, place5). b3 has no BEF row (assigned by its point); b4 is water (ZZZ).
BLOCKS = {
    "420010001001000": (0.5, 0.5, 10, "001", "000100", "00100"),
    "420010001001001": (1.5, 0.5, 20, "001", "000100", "99999"),
    "420030002001000": (1.5, 0.2, 0, "003", "000200", "99999"),
    "420030002001001": (2.5, 0.5, 0, "003", "000200", "99999"),
}
BEF = {"sldu": {"420010001001000": "001", "420010001001001": "002", "420030002001001": "ZZZ"},
       "sldl": {"420010001001000": "001", "420010001001001": "001", "420030002001000": "001", "420030002001001": "ZZZ"}}


def _box(x0, x1):  # clockwise outer ring (shapefile convention)
    return [(x0, 0.0), (x0, 1.0), (x1, 1.0), (x1, 0.0), (x0, 0.0)]


POLYS = {"sldu": {"001": _box(0, 1), "002": _box(1, 2), "ZZZ": _box(2, 3)},
         "sldl": {"001": _box(0, 2), "ZZZ": _box(2, 3)}}


def _pl_zip(path: Path) -> None:
    # Field positions written as literals from the 2020 PL 94-171 technical documentation (geographic header,
    # 97 pipe-delimited fields; 0-based), not from the build's constants, so a wrong constant fails the test.
    def geo(sumlev, logrec, geocode="", county="", tract="", place="", block="", pop=0, lat=0.0, lon=0.0):
        f = [""] * 97
        f[0], f[1], f[2], f[4], f[7], f[9], f[12] = "PLST", "PA", sumlev, "00", logrec, geocode, ST  # SUMLEV, GEOCOMP, LOGRECNO, GEOCODE, STATE
        f[14], f[29], f[32], f[34] = county, place, tract, block  # COUNTY, PLACE, TRACT, BLOCK
        f[90], f[92], f[93] = str(pop), f"{lat:+.7f}", f"{lon:+.7f}"  # POP100, INTPTLAT, INTPTLON
        return "|".join(f)

    total = sum(v[2] for v in BLOCKS.values())
    geo_lines = [geo("040", "0000001", ST, pop=total)]
    seg_lines = ["|".join(["PLST", "PA", "000", "01", "0000001", str(total)] + ["0"] * 143)]
    for i, (blk, (x, y, pop, c, t, p)) in enumerate(BLOCKS.items(), start=2):
        lr = f"{i:07d}"
        geo_lines.append(geo("750", lr, blk, c, t, p, blk[-4:], pop, lat=y, lon=x))
        seg_lines.append("|".join(["PLST", "PA", "000", "01", lr, str(pop)] + ["0"] * 143))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("pageo2020.pl", "\n".join(geo_lines) + "\n")
        z.writestr("pa000012020.pl", "\n".join(seg_lines) + "\n")


def _bef_zip(path: Path, ch: str) -> None:
    col = f"{ch.upper()}ST"
    rows = [f"GEOID,STATEFP,COUNTYFP,TRACTCE,BLOCKCE,{col}"]
    rows += [f"{k},{k[:2]},{k[2:5]},{k[5:11]},{k[11:]},{v}" for k, v in BEF[ch].items()]
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(f"National{ch.upper()}26.txt", "\n".join(rows) + "\n")


def _tiger_zip(path: Path, ch: str) -> None:
    import shapefile

    shp, shx, dbf = io.BytesIO(), io.BytesIO(), io.BytesIO()
    w = shapefile.Writer(shp=shp, shx=shx, dbf=dbf, shapeType=shapefile.POLYGON)
    for name, size in [("STATEFP", 2), (f"{ch.upper()}ST", 3), ("NAMELSAD", 100), ("LSY", 4), ("MTFCC", 5),
                       ("ALAND", 14), ("AWATER", 14), ("INTPTLAT", 11), ("INTPTLON", 12)]:
        w.field(name, "N" if name in ("ALAND", "AWATER") else "C", size=size)
    for code, ring in POLYS[ch].items():
        w.poly([ring])
        w.record(ST, code, f"District {code}", "2026", "G5210", 1, 0, "+00.5000000", "+000.5000000")
    w.close()
    stem = path.name[:-4]
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(stem + ".shp", shp.getvalue())
        z.writestr(stem + ".shx", shx.getvalue())
        z.writestr(stem + ".dbf", dbf.getvalue())


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    data = tmp_path_factory.mktemp("data")
    raw = data / "raw"
    for d in ("census_pl_blocks", "census_sld_bef", "census_tiger_sld"):
        (raw / d).mkdir(parents=True)
    _pl_zip(raw / "census_pl_blocks/pa2020.pl.zip")
    for ch in b.CHAMBERS:
        _bef_zip(raw / f"census_sld_bef/{ch}26.zip", ch)
        _tiger_zip(raw / f"census_tiger_sld/tl_2026_{ST}_{ch}.zip", ch)
    manifest = b.build(data, [ST], seats=SEATS)  # every raw file is present, so nothing is downloaded
    return data / "processed/districts", manifest


def test_build_passes_the_all_states_check(built):
    out, _ = built
    lines, problems = check(out, SEATS)
    assert problems == []
    assert len(lines) == 1 and lines[0].startswith("PA") and lines[0].endswith("OK")


def test_manifest_records_sources_and_checksums(built):
    out, manifest = built
    assert {s["id"] for s in manifest["sources"]} == {"census_tiger_sld", "census_sld_bef", "census_pl_blocks"}
    assert all(len(f["sha256"]) == 64 and f["url"].startswith("https://") for f in manifest["raw_files"])
    assert {o["file"] for o in manifest["outputs"]} == {"sld_districts.parquet", "sld_block_assignment.parquet",
                                                         "sld_crosswalk.parquet", "state_totals.parquet"}
    assert (out / "manifest.json").exists()


def test_point_assignment_and_unassigned_water(built):
    out, _ = built
    a = pl.read_parquet(out / "sld_block_assignment.parquet").sort("block")
    row = a.filter(pl.col("block") == "420030002001000").row(0, named=True)
    assert (row["sldu_district"], row["sldu_assignment"]) == ("002", "point")  # not in the SLDU BEF
    assert row["sldl_assignment"] == "bef"
    d = pl.read_parquet(out / "sld_districts.parquet")
    z = d.filter(pl.col("is_unassigned"))
    assert set(z["chamber"]) == {"sldu", "sldl"} and (z["seats"] == 0).all() and (z["pop_2020"] == 0).all()
    assert d.filter((pl.col("chamber") == "sldl") & ~pl.col("is_unassigned"))["seats"].to_list() == [2]


def test_crosswalk_shares_and_weight_methods(built):
    out, _ = built
    x = pl.read_parquet(out / "sld_crosswalk.parquet")
    assert set(x["target_type"]) == {"county", "place", "tract"}
    sldu_tract = x.filter((pl.col("chamber") == "sldu") & (pl.col("target_type") == "tract"))
    r = sldu_tract.filter((pl.col("district") == "001") & (pl.col("target_geoid") == "42001000100")).row(0, named=True)
    assert r["pop"] == 10 and r["share_of_district"] == 1.0 and r["share_of_target"] == pytest.approx(1 / 3)
    assert r["weight_method"] == "block_pop_2020"
    # Tract 000200 has no residents: its split across districts is by block count, and says so.
    empty = sldu_tract.filter(pl.col("target_geoid") == "42003000200")
    assert empty["share_of_target"].sum() == pytest.approx(1.0)
    assert all("block count" in m for m in empty["weight_method"])
    # The place remainder (99999 = outside any place) is a target so that district shares add up to 1.
    assert "4299999" in x.filter(pl.col("target_type") == "place")["target_geoid"].to_list()


def test_check_catches_wrong_seat_table(built):
    out, _ = built
    wrong = yaml.safe_load(yaml.safe_dump(SEATS))
    wrong["states"][ST]["sldl"]["seats"] = 3
    wrong["states"][ST]["sldu"]["districts"] = 3
    _, problems = check(out, wrong)
    assert any("seats" in p for p in problems) and any("districts" in p for p in problems)


def test_check_catches_seat_table_codes_and_floterials(built):
    out, _ = built
    wrong = yaml.safe_load(yaml.safe_dump(SEATS))
    wrong["states"][ST]["sldu"]["seats_by_district"] = {"009": 2}  # no such TIGER district
    wrong["states"][ST]["sldl"].update(floterial_seats=0, floterial_districts={"X|1": 1}, total_districts=3)
    _, problems = check(out, wrong)
    assert any("not TIGER districts" in p for p in problems)
    assert any("floterial district seats 1 != floterial_seats 0" in p for p in problems)
    assert any("1 base + 1 floterial districts != 3" in p for p in problems)


def _corrupt(out: Path, tmp: Path, table: str, change) -> Path:
    """Copy the synthetic build to tmp with one table changed."""
    dest = tmp / "corrupt"
    dest.mkdir()
    for f in out.glob("*.parquet"):
        df = pl.read_parquet(f)
        (change(df) if f.stem == table else df).write_parquet(dest / f.name)
    return dest


@pytest.mark.parametrize("table, change, expected", [
    ("sld_block_assignment", lambda df: pl.concat([df, df.head(1)]), "appear more than once"),
    ("sld_districts", lambda df: df.with_columns(pop_2020=pl.when(pl.col("is_unassigned") & (pl.col("chamber") == "sldu"))
                                                 .then(5).when(pl.col("district_geoid") == "42001").then(5)
                                                 .otherwise(pl.col("pop_2020"))), "residents in ZZZ"),
    ("state_totals", lambda df: df.with_columns(state_pop_2020=pl.col("state_pop_2020") + 1), "!= state total"),
    ("sld_crosswalk", lambda df: df.filter(~((pl.col("chamber") == "sldu") & (pl.col("target_type") == "tract")
                                             & (pl.col("district") == "001"))), "crosswalk population"),
])
def test_check_catches_corrupted_outputs(built, tmp_path, table, change, expected):
    out, _ = built
    _, problems = check(_corrupt(out, tmp_path, table, change), SEATS)
    assert any(expected in p for p in problems), problems


def test_refresh_never_replaces_a_good_zip_with_a_rejected_download(tmp_path, monkeypatch):
    sources = b.load_sources()
    good = tmp_path / "census_sld_bef" / "sldu26.zip"
    good.parent.mkdir()
    with zipfile.ZipFile(good, "w") as z:
        z.writestr("NationalSLDU26.txt", "GEOID,STATEFP,COUNTYFP,TRACTCE,BLOCKCE,SLDUST\n")
    before = good.read_bytes()

    def rejected(url, dest, **kw):  # the firewall's HTML page, served with HTTP 200
        dest.write_text("<html><head><title>Request Rejected</title></head></html>")
        return {"url": url, "bytes": dest.stat().st_size, "sha256": "x"}

    monkeypatch.setattr(b, "download", rejected)
    monkeypatch.setattr(b.time, "sleep", lambda s: None)
    monkeypatch.setattr(b, "planned_files", lambda srcs, fips: [("census_sld_bef", "https://example.org/sldu26.zip", "sldu26.zip")])
    with pytest.raises(RuntimeError, match="not a zip"):
        b.fetch(tmp_path, sources, [ST], refresh=True)
    assert good.read_bytes() == before and not list(good.parent.glob("*.download"))


def test_pl_reader_rejects_header_and_segment_mismatch(tmp_path):
    _pl_zip(tmp_path / "pa2020.pl.zip")
    with zipfile.ZipFile(tmp_path / "pa2020.pl.zip") as z:
        geo, seg = z.read("pageo2020.pl").decode(), z.read("pa000012020.pl").decode()
    seg = seg.replace("|0000002|10|", "|0000002|11|")
    with zipfile.ZipFile(tmp_path / "bad.zip", "w") as z:
        z.writestr("pageo2020.pl", geo)
        z.writestr("pa000012020.pl", seg)
    with pytest.raises(ValueError, match="P1_001N"):
        b.read_pl_blocks(tmp_path / "bad.zip", ST)


def test_polygon_holes_and_wkb():
    outer = [(0.0, 0.0), (0.0, 4.0), (4.0, 4.0), (4.0, 0.0), (0.0, 0.0)]  # clockwise
    hole = [(1.0, 1.0), (3.0, 1.0), (3.0, 3.0), (1.0, 3.0), (1.0, 1.0)]  # counter-clockwise
    island = [(10.0, 0.0), (10.0, 1.0), (11.0, 1.0), (11.0, 0.0), (10.0, 0.0)]
    polys = b.polygons_from_rings([outer, island, hole])
    assert polys == [[outer, hole], [island]]
    assert b.point_in_rings(0.5, 0.5, [outer, hole]) and not b.point_in_rings(2.0, 2.0, [outer, hole])
    wkb = b.to_wkb(polys)
    assert struct.unpack("<BII", wkb[:9]) == (1, 6, 2)


def test_seat_table_is_complete_and_consistent():
    seats = b.load_seats()["states"]
    assert set(seats) == set(b.STATES)
    for st, ent in seats.items():
        for ch in b.CHAMBERS:
            e = ent.get(ch)
            if ch == "sldl" and st in b.NO_LOWER_CHAMBER:
                assert e is None, st
                continue
            assert e["source"].startswith("https://"), (st, ch)
            if not e.get("seats_by_district") and not e.get("floterial_seats"):
                assert e["districts"] * e.get("seats_per_district", 1) == e["seats"], (st, ch)
    assert seats["42"]["sldu"]["seats"] == 50 and seats["42"]["sldl"]["seats"] == 203
    assert seats["31"]["sldu"]["districts"] == 49
    assert seats["33"]["sldl"]["seats"] == 400


FULL = b.ROOT / "data/processed/districts"


@pytest.mark.skipif(not (FULL / "sld_districts.parquet").exists(), reason="run `make districts` first (large download)")
def test_all_states_on_full_build():
    lines, problems = check(FULL)
    print("\n".join(lines))
    assert len(lines) == len(b.STATES)
    assert problems == []
    pa = next(ln for ln in lines if ln.startswith("PA"))
    assert "13,002,700" in pa and " 50 dist" in pa and "203 dist" in pa


# Populations from the PL 94-171 county (050) and place (160) summary records, not from the blocks, so a
# misread county or place column in the block records fails here even though shares still add up to 1.
ANCHORS = [("county", "42101", 1_603_797),   # Philadelphia County, PA
           ("place", "4260000", 1_603_797),  # Philadelphia city, PA
           ("county", "06037", 10_014_009),  # Los Angeles County, CA
           ("place", "3651000", 8_804_190),  # New York city, NY
           ("county", "48201", 4_731_145)]   # Harris County, TX


@pytest.mark.skipif(not (FULL / "sld_crosswalk.parquet").exists(), reason="run `make districts` first (large download)")
@pytest.mark.parametrize("target_type, geoid, pop", ANCHORS)
def test_full_build_matches_published_county_and_place_totals(target_type, geoid, pop):
    x = (pl.scan_parquet(FULL / "sld_crosswalk.parquet")
         .filter((pl.col("target_type") == target_type) & (pl.col("target_geoid") == geoid)).collect())
    for ch in ("sldu", "sldl"):
        rows = x.filter(pl.col("chamber") == ch)
        assert rows["pop"].sum() == pop, (ch, geoid)
        assert rows["share_of_target"].sum() == pytest.approx(1.0, abs=1e-9)


def test_state_listed_twice_is_built_once(built, tmp_path):
    out, manifest = built
    data = tmp_path / "data"
    shutil.copytree(out.parent.parent / "raw", data / "raw")
    again = b.build(data, [ST, ST], seats=SEATS)
    assert again["states"] == manifest["states"]
    assert [o["rows"] for o in again["outputs"]] == [o["rows"] for o in manifest["outputs"]]


def test_unzipped_cache_follows_the_zip_checksum(tmp_path):
    def write(code: str) -> None:
        with zipfile.ZipFile(tmp_path / "sldl26.zip", "w") as z:
            z.writestr("NationalSLDL26.txt", f"GEOID,STATEFP,SLDLST\n{ST}0010001001000,{ST},{code}\n")

    write("001")
    first = b.extract_bef(tmp_path / "sldl26.zip")
    write("002")  # a refreshed download of exactly the same size
    os.utime(tmp_path / "sldl26.zip", ns=(1, 1))
    second = b.extract_bef(tmp_path / "sldl26.zip")
    assert second != first and not first.exists()
    assert second.read_text().strip().endswith(",002")
