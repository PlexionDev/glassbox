"""Census 2010 Gazetteer — counties with 2010 housing units and land area, for retrocasts.

What:   Every county's 2010 Census housing units (HU10) and land area (sq mi), from the 2010 Gazetteer county file.
Why:    Retrocast refits (D-072) sort every county in the country into urban / suburban / rural by homes per square
        mile to set baseline range widths by county type (E-036). As-of ACS is built only for the case's and the
        reference states, so the type of every other county comes from this one national file, public in 2012.
        Connecticut's planning regions (the permit table's CT geography, D-070) did not exist in 2010: each region's
        homes and land are summed from its 2010 towns (county subdivisions) with the Census town-to-region crosswalk.
Input:  Gaz_counties_national.zip and Gaz_cousubs_national.zip (2010 Gazetteer); ct_cou_to_cousub_crosswalk.txt.
Output: table `county_housing_units` (geoid, housing_units, land_sqmi, basis), written only into a retrocast's
        as-of folder.
Source: https://www2.census.gov/geo/docs/maps-data/data/gazetteer/ (public domain).
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import polars as pl

TABLE = "county_housing_units"
NAME = "Gaz_counties_national.zip"
TOWNS = "Gaz_cousubs_national.zip"
GAZ = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/"


def files(source: dict) -> list[tuple[str, str]]:
    from adapters.national.census_bps import CROSSWALK, CROSSWALK_URL
    return [(f"{GAZ}{NAME}", NAME), (f"{GAZ}{TOWNS}", TOWNS), (CROSSWALK_URL, CROSSWALK)]


def _gazetteer(path: Path) -> pl.DataFrame:
    with zipfile.ZipFile(path) as z:
        text = z.read(next(n for n in z.namelist() if n.endswith(".txt"))).decode("latin-1")
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    g = pl.read_csv("\n".join(lines).encode(), separator="\t", infer_schema=False)
    g = g.rename({c: c.strip() for c in g.columns})
    return g.select(pl.col("GEOID").str.strip_chars().alias("geoid"),
                    pl.col("HU10").str.strip_chars().cast(pl.Float64).alias("housing_units"),
                    pl.col("ALAND_SQMI").str.strip_chars().cast(pl.Float64).alias("land_sqmi"))


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    from adapters.national.census_bps import CROSSWALK, parse_crosswalk
    counties = _gazetteer(raw_dir / NAME).with_columns(basis=pl.lit("2010 Census county"))
    region_of = {town: region for town, (region, _) in parse_crosswalk(raw_dir / CROSSWALK).items()}
    # "County subdivisions not defined" (code 00000) rows are water: no homes, no land.
    towns = _gazetteer(raw_dir / TOWNS).filter(pl.col("geoid").str.starts_with("09"))
    water = towns.filter(pl.col("geoid").str.ends_with("00000"))
    if (water["housing_units"].sum() or 0) > 0 or (water["land_sqmi"].sum() or 0) > 0:
        raise ValueError("Connecticut 'not defined' county subdivisions hold homes or land")
    towns = towns.filter(~pl.col("geoid").str.ends_with("00000"))
    towns = towns.with_columns(region=pl.col("geoid").str.slice(5, 5).replace_strict(region_of, default=None))
    if towns["region"].null_count():
        raise ValueError(f"2010 Connecticut towns with no planning region: {towns.filter(pl.col('region').is_null())['geoid'].to_list()[:10]}")
    regions = (towns.group_by("region").agg(pl.col("housing_units").sum(), pl.col("land_sqmi").sum())
               .rename({"region": "geoid"}).with_columns(basis=pl.lit("Connecticut planning region: sum of its 2010 towns")))
    return pl.concat([counties, regions.select(counties.columns)]).sort("geoid")


def cover(table: pl.DataFrame, years_by_geoid: dict[str, int], min_years: int = 15) -> pl.DataFrame:
    """Give every permit geography a row. Rural by construction: BPS statewide rows (county code 000, permits not
    assigned to a county) and Alaska areas renumbered after 2010. Geographies with fewer years than a fit window
    (e.g. 2000-only territory rows, a city merged in 2001) are never forecast or scored and get a placeholder.
    Anything else missing is an error."""
    missing = sorted(set(years_by_geoid) - set(table["geoid"]))
    def basis(g: str) -> str | None:
        if g.endswith("000"):
            return "BPS statewide row (no county): rural"
        if g.startswith("02"):
            return "Alaska area renumbered after 2010: rural"
        if years_by_geoid[g] < min_years:
            return f"only {years_by_geoid[g]} years of permits: never forecast or scored (placeholder)"
        return None
    unknown = [g for g in missing if basis(g) is None]
    if unknown:
        raise ValueError(f"no 2010 county type for permit geographies {unknown[:20]}")
    extra = pl.DataFrame({"geoid": missing, "housing_units": [0.0] * len(missing), "land_sqmi": [1.0] * len(missing),
                          "basis": [basis(g) for g in missing]}, schema=table.schema)
    return pl.concat([table, extra]).sort("geoid")
