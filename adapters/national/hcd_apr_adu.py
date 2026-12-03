"""California HCD Annual Progress Reports — ADU building permits by county and year (aggregates only).

What:   Accessory dwelling units given building permits, summed by county and
        report year, counting only permits issued in the report year.
Why:    Calibrates σ, the spread of project returns (D-051): across California
        counties, how strongly ADU rates follow local rents and costs.
Input:  An aggregate SQL query to the data.ca.gov CKAN datastore (keyless).
        The underlying table holds parcel numbers and addresses; this adapter
        never requests a record — only county × year sums.
        D-444: data.ca.gov's robots rules now disallow /api/, so the query is
        refused. narrow_fetch() reads the same Table A2 file the agency's dataset
        page links for download (Paul's narrow rule, pipeline/source_access.py
        NARROW_FILES: once per release), streams it and sums it to county and year
        in memory: no record-level row is written anywhere (no raw file, no temp
        file, no cache, no release-archive copy); only the sums and the file's
        SHA-256 are kept, as a frozen table (data/frozen/hcd_apr_adu/).
Output: table `ca_adu_county_year`, one row per county and year.
Source: HCD, Housing Element APR data by jurisdiction and year (Table A2).
Terms:  data.ca.gov lists "No restrictions on public use" and no license;
        written confirmation requested from HCD.
"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlencode

import polars as pl

TABLE = "ca_adu_county_year"
RESOURCE = "fe505d9b-8c36-42ba-ba30-08bc4f34e022"
SQL = (
    f'SELECT "CNTY_NAME" county, "YEAR" yr, SUM("NO_BUILDING_PERMITS") adu_permits FROM "{RESOURCE}" '
    "WHERE \"UNIT_CAT\"='ADU' AND LEFT(\"BP_ISSUE_DT1\"::text,4)=\"YEAR\"::text GROUP BY 1,2 ORDER BY 1,2"
)
FILENAME = "hcd_apr_adu_county_year.json"


def files(source: dict) -> list[tuple[str, str]]:
    return [(f"https://data.ca.gov/api/3/action/datastore_search_sql?{urlencode({'sql': SQL})}", FILENAME)]


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    payload = json.loads((raw_dir / FILENAME).read_text())
    if not payload.get("success"):
        raise ValueError(f"data.ca.gov query failed: {payload.get('error')}")
    rows = [{"county_name": r["county"], "year": int(r["yr"]), "adu_permits": int(r["adu_permits"] or 0)}
            for r in payload["result"]["records"] if r["county"]]
    return pl.DataFrame(rows, schema_overrides={"year": pl.Int32}).sort("county_name", "year")


# --------------------------------------------------------------------------- D-444: the narrow-rule fetch (Paul, 2026-11-30)
import codecs
import csv
import datetime as dt
import hashlib
import io
import re

RULE = "hcd_apr_table_a2"
FROZEN = Path(__file__).resolve().parents[2] / "data/frozen/hcd_apr_adu/ca_adu_county_year.parquet"
YEAR4 = re.compile(r"(19|20)\d{2}")


def _year_of(value: str) -> str | None:
    """The year of a permit date as the datastore query read it (LEFT(date::text, 4)): ISO dates start with it;
    other layouts carry it as the one four-digit year."""
    v = (value or "").strip()
    if re.match(r"\d{4}-", v):
        return v[:4]
    m = YEAR4.findall(v)
    return v[-4:] if m and re.search(r"\d{4}$", v) else None


def sum_rows(lines) -> dict[tuple[str, int], int]:
    """County x year sums of NO_BUILDING_PERMITS for UNIT_CAT = 'ADU' issued in the report year, from CSV lines;
    each row is read and dropped (nothing kept but the sums)."""
    sums: dict[tuple[str, int], int] = {}
    for row in csv.DictReader(lines):
        if (row.get("UNIT_CAT") or "").strip() != "ADU" or not (row.get("CNTY_NAME") or "").strip():
            continue
        yr = (row.get("YEAR") or "").strip()
        if not yr or _year_of(row.get("BP_ISSUE_DT1") or "") != yr:
            continue
        n = (row.get("NO_BUILDING_PERMITS") or "").strip()
        k = (row["CNTY_NAME"].strip(), int(float(yr)))
        sums[k] = sums.get(k, 0) + (int(float(n)) if n else 0)
    return sums


def _stream_lines(resp, digest):
    """Text lines from a response, hashed as they arrive; nothing is written."""
    dec = codecs.getincrementaldecoder("utf-8-sig")()
    buf = ""
    while chunk := resp.read(1 << 20):
        digest.update(chunk)
        buf += dec.decode(chunk)
        *lines, buf = buf.split("\n")
        for ln in lines:
            yield ln + "\n"
    buf += dec.decode(b"", final=True)
    if buf:
        yield buf


def narrow_fetch() -> dict:
    """One fetch of the current release under the narrow rule: the county x year sums and the file's SHA-256."""
    from pipeline import http, source_access
    rule = source_access.NARROW_FILES[RULE]
    release = source_access.narrow_open(RULE)
    try:
        digest, size = hashlib.sha256(), 0
        with http.open_url(rule["download_url"], timeout=600) as resp:
            final_url = resp.geturl() if hasattr(resp, "geturl") else rule["download_url"]
            counter = _Counting(resp)
            sums = sum_rows(_stream_lines(counter, digest))
            size = counter.n
    finally:
        source_access.narrow_close(RULE)
    return {"release": release, "sha256": digest.hexdigest(), "bytes": size, "file_url": final_url.split("?")[0],
            "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "sums": sums}


class _Counting:
    def __init__(self, resp):
        self.resp, self.n = resp, 0

    def read(self, k):
        b = self.resp.read(k)
        self.n += len(b)
        return b


def table_from_sums(sums: dict[tuple[str, int], int]) -> pl.DataFrame:
    rows = [{"county_name": c, "year": y, "adu_permits": n} for (c, y), n in sums.items()]
    return pl.DataFrame(rows, schema_overrides={"year": pl.Int32}).sort("county_name", "year")


if __name__ == "__main__":
    import sys
    out = narrow_fetch()
    t = table_from_sums(out.pop("sums"))
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else FROZEN
    dest.parent.mkdir(parents=True, exist_ok=True)
    t.write_parquet(dest, compression="snappy")
    rec = {**out, "table": str(dest.relative_to(FROZEN.parents[3])) if dest.is_relative_to(FROZEN.parents[3]) else str(dest), "rows": t.height,
           "table_sha256": hashlib.sha256(dest.read_bytes()).hexdigest()}
    from pipeline import source_access
    led = json.loads(source_access.NARROW_LEDGER.read_text())
    rule = source_access.NARROW_FILES[RULE]
    led["fetches"].append({"rule": RULE, "release": rec["release"], "fetched_at": rec["fetched_at"], "linking_page": rule["linking_page"],
                           "download_url": rule["download_url"], "file_host": rule["file_host"], "file_path": rule["file_path"],
                           "sha256": rec["sha256"], "bytes": rec["bytes"], "kept": f"county x year sums only ({rec['rows']} rows, {rec['table']}, SHA-256 {rec['table_sha256']}); no record-level row written"})
    source_access.NARROW_LEDGER.write_text(json.dumps(led, indent=1) + "\n")
    print(json.dumps(rec))
