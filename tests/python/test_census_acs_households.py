"""ACS households adapter: parses the committed Pennsylvania / New Hampshire fixture."""

from pathlib import Path

import polars as pl

from adapters.national import census_acs_households as acs

SAMPLE = Path("data/sample/census_acs5_households")
SOURCE = {"id": "census_acs5_households",
          "fetch": {"vintage": 2024, "tables": ["b01001", "b25007", "b25116", "b25042"]}}


def _df() -> pl.DataFrame:
    return acs.clean(SAMPLE, SOURCE)


def test_summary_levels_and_states():
    df = _df()
    assert set(df["sumlev"].unique()) == {"040", "050", "610", "612", "620", "622"}
    assert set(df["geoid"].str.slice(9, 2).unique()) == {"42", "33"}
    geos = df.filter(pl.col("table") == "b25007").group_by("sumlev", state=pl.col("geoid").str.slice(9, 2)).agg(
        pl.col("geoid").n_unique().alias("n"))
    n = {(r["sumlev"], r["state"]): r["n"] for r in geos.iter_rows(named=True)}
    assert n[("040", "42")] == 1 and n[("040", "33")] == 1
    assert n[("050", "42")] == 67 and n[("050", "33")] == 10  # PA and NH counties
    assert n[("610", "42")] == 50 and n[("620", "42")] == 203  # PA senate and house districts
    assert n[("610", "33")] >= 24 and n[("620", "33")] >= 100  # NH districts (New Hampshire has multi-member house districts)
    assert df.columns == ["geoid", "sumlev", "table", "line", "label", "estimate", "moe"]


def test_allegheny_owners_by_age():
    df = _df().filter(pl.col("geoid") == "0500000US42003", pl.col("table") == "b25007")
    est = dict(zip(df["label"], df["estimate"]))
    assert est["total"] == 545_802 and est["owner_total"] == 355_674
    owners = [v for k, v in est.items() if k.startswith("owner_") and k != "owner_total"]
    assert sum(owners) == est["owner_total"]  # age bands add up to the owner total
    assert est["owner_75_84"] > 0 and est["renter_85_plus"] == 7_400


def test_county_parts_add_up_to_district():
    df = _df().filter(pl.col("table") == "b25007", pl.col("label") == "total")
    district = df.filter(pl.col("geoid") == "610U900US42001")["estimate"].item()
    parts = df.filter(pl.col("sumlev") == "612", pl.col("geoid").str.starts_with("612U900US42001"))
    assert parts.height >= 1
    assert abs(parts["estimate"].sum() - district) <= 1


def test_tables_have_expected_lines():
    df = _df()
    lines = df.group_by("table").agg(pl.col("line").n_unique().alias("n"))
    assert dict(zip(lines["table"], lines["n"])) == {"b01001": 49, "b25007": 21, "b25116": 23, "b25042": 15}
    one = df.filter(pl.col("geoid") == "0400000US42", pl.col("table") == "b25116")
    est = dict(zip(one["label"], one["estimate"]))
    assert est["owner_1p_total"] == sum(est[f"owner_1p_{b}"] for b in ("15_54", "55_64", "65_74", "75_plus"))


def test_states_filter_and_annotation_codes(tmp_path):
    (tmp_path / "acsdt5y2024-b25042.dat").write_text(
        "GEO_ID|" + "|".join(f"B25042_{k}{i:03d}" for i in range(1, 16) for k in "EM") + "\n"
        + "0500000US42999|" + "|".join(["-666666666", "-222222222"] * 15) + "\n"
        + "0500000US33999|" + "|".join(["5", "2"] * 15) + "\n")
    src = {"fetch": {"vintage": 2024, "tables": ["b25042"], "states": ["42"]}}
    df = acs.clean(tmp_path, src)
    assert df["geoid"].unique().to_list() == ["0500000US42999"]
    assert df["estimate"].null_count() == df.height and df["moe"].null_count() == df.height
