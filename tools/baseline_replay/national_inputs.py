# SPDX-License-Identifier: Apache-2.0
"""Filter only reviewed public BPS county histories using archive keys before requesting
units. Emit stable series and complete Treasury rates to the trend calculation in memory.
No assessment of reform effects or individual jurisdictions occurs in this adapter.
"""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import polars as pl

# The Node adapter launches this file by path, outside the package search path.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pipeline.sealed import PERMITS, assert_no_sealed

ORIGINAL = "c0a3114c080f7701ae3f516e1a41db722aa81512163c2e7569a6f88570955a8d"
RELEASE = "a3851580c99007d16f45803007907ac40398259843110c4b87096499a9c9f58a"
REBUILD = ("From a checkout of the source commit: make setup, then "
           "make rebuild-state STATE=<abbr> ARCHIVE=<this folder>")
PINS = {
    f"tables/{PERMITS.name}": "94ed0d88d2034f8b03e625432ce63dc7a48e2c6e0e80206a10c48f87d98439ce",
    "tables/treasury_yields_annual.parquet": "c9711d5be5497e77f17ebba2b58f7cb0e6c165cb8d6027b8c13e4f06a387f9f3",
    "tables/county_land_area.parquet": "49fc08164d647bc4fd8d791e220fb05626f417852f11edb7f2111e67937b0fd9",
}
EXCLUDE = {"26", "30", "37", "53"}
YEARS = list(range(2000, 2026))


def require(ok, why):
    if not ok:
        raise ValueError(why)


def unique(items):
    result = {}
    for key, value in items:
        require(key not in result, "Duplicate manifest key")
        result[key] = value
    return result


def verify_manifest(raw):
    """Allow the exact original or the release record plus its two build fields."""
    actual = sha256(raw).hexdigest()
    doc = json.loads(raw, object_pairs_hook=unique)
    if actual != ORIGINAL:
        reference = Path("replication/archive_manifest.json").read_bytes()
        require(sha256(reference).hexdigest() == RELEASE, "Changed reference manifest")
        expected = json.loads(reference, object_pairs_hook=unique)
        require("source_commit" in doc and "rebuild" in doc, "Missing archive metadata")
        commit = doc.pop("source_commit")
        require(commit is None or (isinstance(commit, str) and re.fullmatch("[a-f0-9]{40}", commit)),
                "Invalid commit identifier")
        require(doc.pop("rebuild") == REBUILD, "Unexpected instructions")
        require(json.dumps(doc, sort_keys=True) == json.dumps(expected, sort_keys=True),
                "Unrecognized release manifest")
    return doc, actual


def load(root):
    for name, digest in PINS.items():
        require(sha256((root / name).read_bytes()).hexdigest() == digest, "Wrong archive input " + name)
    manifest, manifest_sha = verify_manifest((root / "MANIFEST.json").read_bytes())
    roster = {s["fips"]: s["abbr"] for s in manifest["states"]
              if s["fips"] not in EXCLUDE and s["abbr"] not in ("MT", "MI", "NC", "WA")}
    require(len(roster) == 47 and roster["11"] == "DC", "Unreviewed publication roster")

    def scan(table):
        return pl.scan_parquet(root / "tables" / (table + ".parquet"))

    eligible = pl.col("state_fips").is_in(list(roster)) & pl.col("geoid").str.slice(0, 2).is_in(list(roster))
    current = scan("county_land_area").filter(eligible).select("geoid").collect()["geoid"].to_list()
    require(len(current) == len(set(current)), "Repeated Gazetteer keys")
    permits = scan("permits_county_annual").filter(eligible & pl.col("year").is_in(YEARS))
    keys = permits.select("state_fips", "geoid", "year").collect()
    # Stop on a newly restricted key before requesting the count column.
    assert_no_sealed(keys, "national permit history")
    years = defaultdict(list)
    for fips, county, year in keys.iter_rows():
        require(county[:2] == fips and fips in roster, "Unapproved permit key")
        years[county].append(year)
    stable = {k for k in current if k in years and sorted(years[k]) == YEARS and not k.endswith("000")}
    data = {}
    for fips, state in roster.items():
        reference = {k for k in current if k[:2] == fips}
        seen = {k for k in years if k[:2] == fips}
        included = reference & stable
        residual = {k for k in seen if k.endswith("000")}
        coverage = {
            "fips": fips, "reference": len(reference), "retained": len(included),
            "absent": len(reference - seen), "incomplete": len((reference & seen) - included),
            "obsolete": len(seen - reference - residual), "residual": len(residual),
            "intact": reference == seen == included,
        }
        require(included, "No eligible county in " + state)
        data[state] = {"coverage": coverage, "permits": []}

    # Filter at the lazy scan. The only outcome column requested is units_total.
    rows = (permits.filter(pl.col("geoid").is_in(sorted(stable)))
            .select("geoid", "year", "units_total").sort("geoid", "year").collect())
    require(rows.height == len(stable) * len(YEARS), "Unexpected panel size")
    for key, year, units in rows.iter_rows():
        require(key in stable and isinstance(units, int) and units >= 0, "Invalid county panel")
        data[roster[key[:2]]]["permits"].append([key, year, units])
    rates = (scan("treasury_yields_annual")
             .filter((~pl.col("partial_year")) & pl.col("year").is_between(2012, 2019))
             .select("year", pl.col("ust_10y_pct").alias("pct")).sort("year").collect().to_dicts())
    require([r["year"] for r in rates] == list(range(2012, 2020)), "Incomplete yield history")
    return {"states": data, "rates": rates, "sha256": {"MANIFEST.json": manifest_sha, **PINS}}


if __name__ == "__main__":
    if sys.stdout.isatty():
        raise SystemExit("Use national.mjs. The input stream is for the calculation only.")
    json.dump(load(Path(sys.argv[1])), sys.stdout, separators=(",", ":"), allow_nan=False)
