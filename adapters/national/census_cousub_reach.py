"""Census county subdivisions for HB 2185 section 602(d): 2020 population, land area and homes by municipality.

What:   One row per county subdivision (summary level 060) of each state in fetch.states, with
          - pop_2020: 2020 decennial total population (PL 94-171 table P1, cell P1_001N), the count section 602(d)
            names ("population as of the most recent Federal decennial census");
          - aland_m2, aland_sqmi: land area (2020 Gazetteer ALAND, ALAND_SQMI), the divisor section 602(d) names
            ("the land area of the municipality as reported by the United States Census Bureau");
          - homes_all, sf_detached (+ 90% margins): ACS 5-year B25024 lines 001 and 002, the bases the reach shares use
            (single-family detached homes for lot-based scenarios, all homes for cost-change scenarios; D-093).
        and one row per county with the same measures from the county records (summary level 050) of the same files.
Why:    HB 2185 section 602(d) applies duplexes, triplexes and quadplexes by municipal population or density. The
        model's reach (model/src/exclusions.ts) needs each municipality's population, land and homes, by county part.
Input:  <State>/<st>2020.pl.zip (PL 94-171: pipe-delimited geographic header <st>geo2020.pl and segment 1
        <st>000012020.pl); 2020_Gaz_cousubs_national.zip (tab-separated); acsdt5y{acs_vintage}-b25024.dat (pipe-delimited).
Output: tables `cousub_reach` (county subdivisions) and `cousub_reach_county` (counties); `freeze` writes both as CSV to
        data/frozen/census_cousub_reach/ and prints their SHA-256 for data/frozen/manifest.json.
Checks: (all raise on failure)
          - P1_001N equals the header's POP100 for every county subdivision and county;
          - rows with no land are dropped and named (Pennsylvania: the Lake Erie water row);
          - every remaining county subdivision is in all three files (same 10-digit GEOID);
          - per county, the parts' population equals the county's POP100 and the parts' land equals the county's
            AREALAND (both exact, 2020 PL 94-171), and the parts' homes equal the county's B25024 totals (exact: ACS
            county subdivision estimates are controlled to the county).
Note:   A municipality is the state code plus the 5-digit county subdivision code (`muni`); a municipality in more than
        one county has one row per county part with the same `muni`. Geographic headers are decoded as latin-1.
Source: https://www2.census.gov/ (U.S. Census Bureau; public domain, 17 U.S.C. 105).
Run:    python -m adapters.national.census_cousub_reach freeze   (network, through pipeline.http and the source guard)
        python -m adapters.national.census_cousub_reach blocks   (offline: the block to county subdivision map, below)
Blocks: `blocks` writes data/frozen/census_cousub_reach/block_cousub_<st>.parquet (block, cousub) from the PL 94-171 zip
        already fetched (its SHA-256 must equal PL_SHA256, the archived file; no new fetch). Summary level 750 records
        carry the block (GEOCODE) and its county subdivision (COUSUB). Checked: the blocks' population summed by county
        subdivision equals pop_2020 of every row of the frozen county-subdivision table, and every block of the state
        is listed once. The district allocation (cli/district-increments.ts placeSplitShares, D-381) uses it to leave
        districts inside excluded municipalities out.
"""

from __future__ import annotations

import argparse
import io
import zipfile
from pathlib import Path

import polars as pl

TABLE = "cousub_reach"
COUNTY_TABLE = "cousub_reach_county"
SOURCE_ID = "census_cousub_reach"
PL_BASE = "https://www2.census.gov/programs-surveys/decennial/2020/data/01-Redistricting_File--PL_94-171/"
GAZ_URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2020_Gazetteer/2020_Gaz_cousubs_national.zip"
ACS_BASE = "https://www2.census.gov/programs-surveys/acs/summary_file/"
FOLDERS = {"PA": ("Pennsylvania", "42"), "NH": ("New_Hampshire", "33")}
SQ_M_PER_SQ_MI = 2589988.110336  # 1 international mile = 1,609.344 m

# 2020 PL 94-171 geographic header (97 pipe-delimited fields; 2020 Census State Redistricting Data technical
# documentation, Table 2-1). Positions checked at read time: the state row's NAME and the field count.
GEO_FIELDS = 97
G_SUMLEV, G_GEOCOMP, G_LOGRECNO, G_GEOCODE = 2, 4, 7, 9
G_AREALAND, G_NAME, G_POP100 = 84, 87, 90
G_COUSUB = 17
PL_SHA256 = {"PA": "2d33a7dab29c8dd5692bbde203d253e06eebbc44fcbaa96b1caa958d454026ae"}  # read 2026-11-10 (D-381)

FROZEN_DIR = Path(__file__).resolve().parents[2] / "data/frozen/census_cousub_reach"


def _states(source: dict) -> list[str]:
    states = [s.upper() for s in source.get("fetch", {}).get("states", ["PA"])]
    unknown = [s for s in states if s not in FOLDERS]
    if unknown:
        raise ValueError(f"no folder recorded for state(s) {unknown}")
    return states


def _acs_name(source: dict) -> str:
    return f"acsdt5y{int(source.get('fetch', {}).get('acs_vintage', 2024))}-b25024.dat"


def files(source: dict) -> list[tuple[str, str]]:
    v = int(source.get("fetch", {}).get("acs_vintage", 2024))
    out = [(f"{PL_BASE}{FOLDERS[st][0]}/{st.lower()}2020.pl.zip", f"{st.lower()}2020.pl.zip") for st in _states(source)]
    out.append((GAZ_URL, GAZ_URL.rsplit("/", 1)[1]))
    out.append((f"{ACS_BASE}{v}/table-based-SF/data/5YRData/{_acs_name(source)}", _acs_name(source)))
    return out


def read_pl(zip_path: Path, st: str, fips: str, state_name: str) -> tuple[pl.DataFrame, pl.DataFrame]:
    """(county subdivisions, counties) from one state's 2020 PL 94-171 zip: geoid, name, pop_2020, arealand_m2."""
    keep: dict[str, dict] = {}  # LOGRECNO -> record (summary levels 060 and 050, whole geography)
    with zipfile.ZipFile(zip_path) as z:
        with io.TextIOWrapper(z.open(f"{st.lower()}geo2020.pl"), encoding="latin-1", newline="") as f:
            for line in f:
                p = line.rstrip("\r\n").split("|")
                if len(p) != GEO_FIELDS:
                    raise ValueError(f"{zip_path.name}: geographic header has {len(p)} fields, expected {GEO_FIELDS}")
                if p[G_SUMLEV] == "040" and p[G_GEOCOMP] == "00" and p[G_NAME] != state_name:
                    raise ValueError(f"{zip_path.name}: state NAME field reads {p[G_NAME]!r}; header layout differs")
                if p[G_SUMLEV] in ("060", "050") and p[G_GEOCOMP] == "00":
                    keep[p[G_LOGRECNO]] = {"sumlev": p[G_SUMLEV], "geoid": p[G_GEOCODE], "name": p[G_NAME],
                                           "pop100": int(p[G_POP100]), "arealand_m2": int(p[G_AREALAND])}
        with io.TextIOWrapper(z.open(f"{st.lower()}000012020.pl"), encoding="latin-1", newline="") as f:
            for line in f:
                p = line.split("|", 6)
                r = keep.get(p[4])
                if r is not None:
                    r["pop_2020"] = int(p[5])
    rows = list(keep.values())
    bad = [r["geoid"] for r in rows if r.get("pop_2020") != r["pop100"]]
    if bad:
        raise ValueError(f"{zip_path.name}: P1_001N missing or different from POP100 for {bad[:5]}")
    if any(not r["geoid"].startswith(fips) for r in rows):
        raise ValueError(f"{zip_path.name}: a record outside state {fips}")
    df = pl.DataFrame(rows).drop("pop100")
    cs = df.filter(pl.col("sumlev") == "060").drop("sumlev")
    co = df.filter(pl.col("sumlev") == "050").drop("sumlev")
    if cs.height == 0 or co.height == 0 or cs["geoid"].str.len_chars().unique().to_list() != [10]:
        raise ValueError(f"{zip_path.name}: county subdivision or county records missing")
    return cs, co


def read_gazetteer(zip_path: Path, fips: set[str]) -> pl.DataFrame:
    with zipfile.ZipFile(zip_path) as z:
        member = next(n for n in z.namelist() if n.endswith(".txt"))
        text = z.read(member).decode("utf-8-sig")
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]  # the last header carries trailing spaces
    df = pl.read_csv("\n".join(lines).encode(), separator="\t", infer_schema=False)
    df = df.rename({c: c.strip() for c in df.columns})
    return (df.filter(pl.col("GEOID").str.slice(0, 2).is_in(sorted(fips)))
            .select(pl.col("GEOID").alias("geoid"), pl.col("NAME").alias("gaz_name"), pl.col("FUNCSTAT").alias("funcstat"),
                    pl.col("ALAND").cast(pl.Int64).alias("aland_m2"), pl.col("ALAND_SQMI").cast(pl.Float64).alias("aland_sqmi")))


def read_acs(path: Path, fips: set[str]) -> pl.DataFrame:
    """B25024 lines 001 and 002 for county subdivisions (060) and counties (050) of the given states."""
    rows = []
    with path.open(encoding="latin-1") as f:
        header = f.readline().rstrip("\r\n").split("|")
        if header[:5] != ["GEO_ID", "B25024_E001", "B25024_M001", "B25024_E002", "B25024_M002"]:
            raise ValueError(f"{path.name}: unexpected columns {header[:5]}")
        for line in f:
            if not line.startswith(("0600000US", "0500000US")):
                continue
            p = line.rstrip("\r\n").split("|")
            geoid = p[0][9:]
            if geoid[:2] not in fips:
                continue
            moe = lambda x: int(x) if int(x) >= 0 else None  # noqa: E731  negative = Census annotation code
            rows.append({"geoid": geoid, "homes_all": int(p[1]), "homes_all_moe": moe(p[2]),
                         "sf_detached": int(p[3]), "sf_detached_moe": moe(p[4])})
    return pl.DataFrame(rows, schema={"geoid": pl.Utf8, "homes_all": pl.Int64, "homes_all_moe": pl.Int64,
                                      "sf_detached": pl.Int64, "sf_detached_moe": pl.Int64})


def build(raw_dir: Path, source: dict) -> tuple[pl.DataFrame, pl.DataFrame, list[str]]:
    """(county subdivisions, counties, dropped no-land rows)."""
    states = _states(source)
    fips = {FOLDERS[st][1] for st in states}
    gaz = read_gazetteer(raw_dir / GAZ_URL.rsplit("/", 1)[1], fips)
    acs = read_acs(raw_dir / _acs_name(source), fips)
    acs_vintage = int(source.get("fetch", {}).get("acs_vintage", 2024))
    names = {"PA": "Pennsylvania", "NH": "New Hampshire"}
    parts, counties, dropped = [], [], []
    for st in states:
        cs, co = read_pl(raw_dir / f"{st.lower()}2020.pl.zip", st, FOLDERS[st][1], names[st])
        g = gaz.filter(pl.col("geoid").str.starts_with(FOLDERS[st][1]))
        if set(g["geoid"]) != set(cs["geoid"]):
            raise ValueError(f"{st}: Gazetteer and PL 94-171 county subdivisions differ: "
                             f"{sorted(set(g['geoid']) ^ set(cs['geoid']))[:5]}")
        df = cs.join(g, on="geoid", how="inner")
        if (df["aland_m2"] != df["arealand_m2"]).any():
            raise ValueError(f"{st}: Gazetteer ALAND differs from PL 94-171 AREALAND for some county subdivisions")
        no_land = df.filter(pl.col("aland_m2") == 0)
        if (no_land["pop_2020"] > 0).any():
            raise ValueError(f"{st}: a county subdivision with no land has residents: {no_land['geoid'].to_list()}")
        dropped += [f"{r['geoid']} {r['name']}" for r in no_land.iter_rows(named=True)]
        df = df.filter(pl.col("aland_m2") > 0).join(acs, on="geoid", how="left")
        if df["homes_all"].null_count():
            raise ValueError(f"{st}: ACS B25024 rows missing for {df.filter(pl.col('homes_all').is_null())['geoid'].to_list()[:5]}")
        df = df.with_columns(state_fips=pl.col("geoid").str.slice(0, 2), county=pl.col("geoid").str.slice(0, 5),
                             cousub=pl.col("geoid").str.slice(5, 5),
                             muni=pl.col("geoid").str.slice(0, 2) + pl.col("geoid").str.slice(5, 5),
                             acs_vintage=pl.lit(acs_vintage))
        c = co.join(acs, on="geoid", how="left").rename({"geoid": "county"})
        if c["homes_all"].null_count():
            raise ValueError(f"{st}: ACS B25024 county rows missing")
        sums = df.group_by("county").agg(pl.col("pop_2020").sum().alias("p"), pl.col("aland_m2").sum().alias("a"),
                                         pl.col("homes_all").sum().alias("h"), pl.col("sf_detached").sum().alias("s"))
        chk = c.join(sums, on="county", how="full", coalesce=True)
        for what, part, whole in (("population", "p", "pop_2020"), ("land", "a", "arealand_m2"),
                                  ("homes", "h", "homes_all"), ("single-family detached homes", "s", "sf_detached")):
            off = chk.filter(pl.col(part).is_null() | pl.col(whole).is_null() | (pl.col(part) != pl.col(whole)))
            if off.height:
                raise ValueError(f"{st}: county subdivision {what} do not sum to the county total in "
                                 f"{off['county'].to_list()[:5]}")
        parts.append(df.select("geoid", "state_fips", "county", "cousub", "muni", "name", "funcstat", "pop_2020",
                               "aland_m2", "aland_sqmi", "homes_all", "homes_all_moe", "sf_detached", "sf_detached_moe",
                               "acs_vintage").sort("geoid"))
        counties.append(c.select("county", "name", "pop_2020", pl.col("arealand_m2").alias("aland_m2"), "homes_all",
                                 "sf_detached", pl.lit(acs_vintage).alias("acs_vintage")).sort("county"))
    return pl.concat(parts), pl.concat(counties), dropped


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    return build(raw_dir, source)[0]


def freeze(raw_dir: Path, source: dict, out_dir: Path = FROZEN_DIR) -> dict:
    """Fetch every file through pipeline.http (terms and robots guard, release archive), build, write the frozen CSVs."""
    from pipeline import bandwidth
    from pipeline.http import download, sha256_of

    fetched = []
    with bandwidth.source(SOURCE_ID):
        for url, name in files(source):
            fetched.append(download(url, raw_dir / name, timeout_s=int(source.get("fetch", {}).get("timeout_s", 120))))
    parts, counties, dropped = build(raw_dir, source)
    out_dir.mkdir(parents=True, exist_ok=True)
    st = "_".join(s.lower() for s in _states(source))
    p_out, c_out = out_dir / f"cousub_reach_{st}.csv", out_dir / f"cousub_reach_county_{st}.csv"
    parts.write_csv(p_out)
    counties.write_csv(c_out)
    return {"raw_files": fetched, "dropped_no_land": dropped,
            "tables": [{"file": str(p.relative_to(out_dir.parents[2])), "rows": n, "bytes": p.stat().st_size,
                        "sha256": sha256_of(p)} for p, n in ((p_out, parts.height), (c_out, counties.height))],
            "county_subdivision_rows": parts.height, "municipalities": parts["muni"].n_unique(),
            "multi_county_municipalities": parts.group_by("muni").len().filter(pl.col("len") > 1).height}


def freeze_blocks(raw_dir: Path, source: dict, out_dir: Path = FROZEN_DIR) -> dict:
    """Block to county subdivision map from the fetched PL 94-171 zip (no network), checked against the frozen table."""
    from pipeline.http import sha256_of

    out = []
    for st in _states(source):
        z_path = raw_dir / f"{st.lower()}2020.pl.zip"
        if sha256_of(z_path) != PL_SHA256[st]:
            raise ValueError(f"{z_path}: SHA-256 differs from the file read on 2026-11-10; refusing to build from other bytes")
        blocks, cousubs, pops = [], [], []
        with zipfile.ZipFile(z_path) as z, io.TextIOWrapper(z.open(f"{st.lower()}geo2020.pl"), encoding="latin-1", newline="") as f:
            for line in f:
                p = line.rstrip("\r\n").split("|")
                if len(p) != GEO_FIELDS:
                    raise ValueError(f"{z_path.name}: geographic header has {len(p)} fields, expected {GEO_FIELDS}")
                if p[G_SUMLEV] == "750":
                    blocks.append(p[G_GEOCODE])
                    cousubs.append(p[G_COUSUB])
                    pops.append(int(p[G_POP100]))
        df = pl.DataFrame({"block": blocks, "cousub": cousubs, "pop": pops}).sort("block")
        if df["block"].is_duplicated().any() or (df["block"].str.len_chars() != 15).any() or (df["cousub"].str.len_chars() != 5).any():
            raise ValueError(f"{st}: block records malformed or duplicated")
        frozen = pl.read_csv(out_dir / f"cousub_reach_{st.lower()}.csv", infer_schema=False).with_columns(pl.col("pop_2020").cast(pl.Int64))
        sums = df.group_by(geoid=pl.col("block").str.slice(0, 5) + pl.col("cousub")).agg(pl.col("pop").sum())
        chk = frozen.join(sums, on="geoid", how="left")
        if chk["pop"].null_count() or (chk["pop"] != chk["pop_2020"]).any():
            raise ValueError(f"{st}: block population by county subdivision differs from the frozen table")
        if sums.join(frozen, on="geoid", how="anti").filter(pl.col("pop") > 0).height:
            raise ValueError(f"{st}: blocks with residents lie in a county subdivision missing from the frozen table")
        path = out_dir / f"block_cousub_{st.lower()}.parquet"
        df.select("block", "cousub").write_parquet(path, compression="snappy")  # snappy: readable by hyparquet
        out.append({"file": str(path.relative_to(out_dir.parents[2])), "rows": df.height, "bytes": path.stat().st_size,
                    "sha256": sha256_of(path)})
    return {"tables": out}


def main() -> int:
    import json

    import yaml

    root = Path(__file__).resolve().parents[2]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["freeze", "blocks"])
    cmd = ap.parse_args().command
    source = next(s for s in yaml.safe_load((root / "pipeline/sources.yaml").read_text())["sources"] if s["id"] == SOURCE_ID)
    run = freeze if cmd == "freeze" else freeze_blocks
    print(json.dumps(run(root / "data/raw" / SOURCE_ID, source), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
