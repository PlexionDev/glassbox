"""E-200 calm-period check inputs (D-441; Paul, 2026-11-26: "Get the older data from its official public archive instead"):
the Census Building Permits Survey state annual files st1980a to st1999a and county annual files co1990a to co1999a,
fetched from the Census archive into data/raw/bps_archive/ (git-ignored), never from the sealed folder.

What:   fetch    each file through pipeline.http.download (robots and terms checked by pipeline.source_access; a robots or
                 403 refusal is final), with its URL, size, SHA-256, access date and the posting time on the Census
                 directory listing, in data/raw/bps_archive/fetch_log.json; then each file's SHA-256 is compared with the
                 hash validation/accuracy/e188_inputs.json recorded for the copy E-188 used, and every match or mismatch
                 is written to validation/e200/bps_archive_check.json (a mismatch is a finding, reported, not fixed).
        series   the registered state series (pipeline/e188_pools.py state_series, ratio_1993 splice: state files to 1993
                 times the 1993 county-file ratio, county-file sums from 1994) built from these public copies and the
                 county table read through the seal guard, for the regime rule; Washington, North Carolina, Michigan and
                 Montana left out.
Usage:  uv run --frozen python -m pipeline.e200_bps_archive fetch
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

from pipeline.http import download, sha256_of

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "data/raw/bps_archive"
LOG = DEST / "fetch_log.json"
CHECK = ROOT / "validation/e200/bps_archive_check.json"
E188_INPUTS = ROOT / "validation/accuracy/e188_inputs.json"
BPS_STATE = "https://www2.census.gov/econ/bps/State/"
BPS_COUNTY = "https://www2.census.gov/econ/bps/County/"
STATE_YEARS = range(1980, 2000)
COUNTY_YEARS = range(1990, 2000)
FOUR = {"53", "37", "26", "30"}


def plan() -> list[dict]:
    return ([{"group": "bps_state_annual", "file": f"st{y}a.txt", "url": f"{BPS_STATE}st{y}a.txt"} for y in STATE_YEARS]
            + [{"group": "bps_county_annual", "file": f"co{y}a.txt", "url": f"{BPS_COUNTY}co{y}a.txt"} for y in COUNTY_YEARS])


def fetch() -> int:
    from pipeline.e137_longbt import _listing_times
    DEST.mkdir(parents=True, exist_ok=True)
    posted = {**_listing_times(BPS_STATE), **_listing_times(BPS_COUNTY)}
    log = []
    for p in plan():
        r = {**p, **download(p["url"], DEST / p["file"]), "accessed": dt.date.today().isoformat(), "server_posted": posted.get(p["file"])}
        log.append(r)
    LOG.write_text(json.dumps(log, indent=1) + "\n")
    rec = {Path(f["path"]).name: f for f in json.loads(E188_INPUTS.read_text())["files"]}
    rows = []
    for r in log:
        want = rec.get(r["file"])
        rows.append({"file": r["file"], "url": r["url"], "bytes": r["bytes"], "sha256": r["sha256"], "server_posted": r["server_posted"],
                     "e188_recorded_sha256": want["sha256"] if want else None,
                     "e188_recorded_server_posted": want.get("server_posted") if want else None,
                     "match": (want["sha256"] == r["sha256"]) if want else None})
    out = {"experiment": "E-200", "decision": "D-441", "ruling": "Paul, 2026-11-26: keep the sealed folder sealed; get the older data from its official public archive",
           "what": "the Census BPS archive files fetched for the calm-period check, each compared with the SHA-256 validation/accuracy/e188_inputs.json recorded for the copy E-188 used; a mismatch is reported, not fixed",
           "accessed": dt.date.today().isoformat(), "files": rows,
           "summary": {"files": len(rows), "match": sum(1 for x in rows if x["match"] is True), "mismatch": sum(1 for x in rows if x["match"] is False),
                       "not_recorded": sum(1 for x in rows if x["match"] is None)}}
    CHECK.parent.mkdir(parents=True, exist_ok=True)
    CHECK.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out["summary"]))
    return 0


def state_series() -> dict[str, dict[int, float]]:
    """The registered ratio_1993 state series from the public copies (the E-137 builders pointed at data/raw/bps_archive)."""
    from pipeline import e137_longbt as e137
    from pipeline import e188_pools as P
    log = json.loads(LOG.read_text())
    for r in log:
        if sha256_of(DEST / r["file"]) != r["sha256"]:
            raise SystemExit(f"{r['file']}: not the fetched SHA-256 (data/raw/bps_archive/fetch_log.json)")
    e137.RAW = DEST  # read the public copies, nothing else
    entries = [{"group": r["group"], "file": r["file"]} for r in log]
    ser = e137.annual_state_series(entries)
    files = e137.state_annual_files(entries)
    ser, _kept = P.ratio_splice(ser, {y: d for y, d in files.items() if y <= P.SPLICE_YEAR})
    return {s: v for s, v in ser.items() if s not in FOUR}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["fetch"])
    ap.parse_args()
    return fetch()


if __name__ == "__main__":
    raise SystemExit(main())
