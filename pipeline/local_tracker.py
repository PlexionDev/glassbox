"""Local implementation tracker (W4, D-109): today's municipal ADU and duplex rules, town by town.

What:   assumptions/local_implementation/<state FIPS>.json holds, per municipality (FIPS county subdivision), the
        status of each reform (adopted / partial / not_adopted / unknown), its adoption date, its local modifiers
        (owner occupancy, parking, size cap, approval path), the local fees and permit timelines that apply, and
        every source with its terms and retrieval date. The model (cli/run.ts, model/src/benchmarks.ts
        localLawShare) reads it for state runs: each tracked town's ADU rules are subtracted as current law
        (the D-052 logic, town by town); every other lot keeps the county default with a wider range.
Why:    Uptake was a statewide parameter; whether a town already allows ADUs, or restricts them, was not recorded.
Inputs: the research records (official municipal, county and state documents only; commercial code hosts —
        eCode360, Municode, American Legal — are not opened: their terms could not be read and their sites block
        automated access, data-catalog/catalog.json), validation/pa_fee_sample.json (D-054 fees), and ACS 2020–2024
        5-year B25024 / B25032 for county subdivisions (summary level 060) and counties (050), the same release as
        the county table (public domain, www2.census.gov table-based Summary File; no API).
Output: the tracker file (ACS fields and coverage refreshed), or a validation report.
Usage:  uv run python -m pipeline.local_tracker check
        uv run python -m pipeline.local_tracker acs --raw-dir <folder with acsdt5y2024-b25024.dat and -b25032.dat>
        uv run python -m pipeline.local_tracker assemble --research <batch.json ...> --out <tracker.json>
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

TRACKER_DIR = Path("assumptions/local_implementation")
FEE_SAMPLE = Path("validation/pa_fee_sample.json")
STATUSES = ("adopted", "partial", "not_adopted", "unknown")
OCCUPANCY = ("owner_required", "family_only", "none", "unknown")
# Hosts never used as sources (terms unread or restrictive; bot-blocked): data-catalog US-other-code-host-* rows.
FORBIDDEN_HOSTS = ("ecode360.com", "municode.com", "amlegal.com", "generalcode.com", "codepublishing.com", "zoninghub.com", "box.com", "mercatus.org")
ACS_RELEASE = "ACS 2020–2024 5-year, table-based Summary File (B25024, B25032): county subdivisions (060) and counties (050)"
ACS_URL = "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-{table}.dat"


def tracker_path(state: str) -> Path:
    return TRACKER_DIR / f"{state}.json"


def check(tr: dict) -> list[str]:
    """Every rule the model and the licence policy rely on; returns the problems (empty = valid)."""
    errs: list[str] = []
    st = tr.get("state", "")
    if not re.fullmatch(r"\d{2}", st):
        errs.append("state must be a 2-digit FIPS code")
    if not isinstance(tr.get("parking_unknown_spaces"), (int, float)) or tr["parking_unknown_spaces"] < 0:
        errs.append("parking_unknown_spaces must be a non-negative number")
    county = tr.get("county_sf_detached", {})
    seen: set[str] = set()
    weight: dict[str, int] = {}
    for m in tr.get("municipalities", []):
        g = m.get("geoid", "")
        where = f"{g} {m.get('name', '?')}"
        if not re.fullmatch(rf"{st}\d{{8}}", g):
            errs.append(f"{where}: geoid must be the 10-digit county subdivision code in state {st}")
        if g in seen:
            errs.append(f"{where}: listed twice")
        seen.add(g)
        if m.get("county") != g[:5]:
            errs.append(f"{where}: county must be the geoid's first five digits")
        if re.search(r"\b(city|borough|municipality|town)\b", m.get("name", "").split(",")[0]) and not m.get("place_geoid"):
            errs.append(f"{where}: an incorporated place needs place_geoid (so --exclude-places can drop it from its county's mix)")
        if m.get("place_geoid") and not re.fullmatch(rf"{st}\d{{5}}", m["place_geoid"]):
            errs.append(f"{where}: place_geoid must be a 7-digit place code")
        if not (isinstance(m.get("sf_detached"), int) and m["sf_detached"] >= 0):
            errs.append(f"{where}: sf_detached must be a non-negative integer (ACS B25024_002)")
        r = m.get("renter_share_detached")
        if not (isinstance(r, (int, float)) and 0 <= r <= 1):
            errs.append(f"{where}: renter_share_detached must be in [0, 1]")
        if not (county.get(m.get("county", ""), 0) > 0):
            errs.append(f"{where}: its county has no single-family detached count")
        weight[m.get("county", "")] = weight.get(m.get("county", ""), 0) + (m.get("sf_detached") or 0)
        for key in ("adu", "duplex"):
            ref = m.get(key) or {}
            if ref.get("status") not in STATUSES:
                errs.append(f"{where}: {key}.status must be one of {STATUSES}")
            if ref.get("adopted_date") and not re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", str(ref["adopted_date"])):
                errs.append(f"{where}: {key}.adopted_date must be YYYY, YYYY-MM or YYYY-MM-DD")
        adu = m.get("adu") or {}
        if adu.get("occupancy") not in OCCUPANCY:
            errs.append(f"{where}: adu.occupancy must be one of {OCCUPANCY}")
        p = adu.get("parking_spaces_required")
        if p is not None and not (isinstance(p, (int, float)) and 0 <= p <= 4):
            errs.append(f"{where}: adu.parking_spaces_required must be null or 0–4")
        if adu.get("status") == "adopted" and adu.get("occupancy") == "family_only":
            errs.append(f"{where}: a family-only ADU is 'partial', not 'adopted' (the benchmark ADU is rentable)")
        srcs = m.get("sources") or []
        known = adu.get("status") != "unknown" or (m.get("duplex") or {}).get("status") != "unknown"
        if known and not srcs:
            errs.append(f"{where}: a known status needs at least one source")
        for s in srcs:
            for k in ("url", "publisher", "terms", "retrieved"):
                if not s.get(k):
                    errs.append(f"{where}: every source needs {k}")
            if any(h in (s.get("url") or "") for h in FORBIDDEN_HOSTS):
                errs.append(f"{where}: source host not allowed ({s.get('url')})")
            if s.get("retrieved") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s["retrieved"]):
                errs.append(f"{where}: retrieved must be YYYY-MM-DD")
    for c, w in weight.items():
        if c in county and w > county[c] * 1.01:
            errs.append(f"county {c}: tracked towns hold more single-family detached homes than the county")
    return errs


def _read_acs(path: Path, cols: list[str], state: str) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="|"):
            g = r["GEO_ID"]
            if g.startswith((f"0600000US{state}", f"0500000US{state}")):
                out[g] = {c: int(r[c]) for c in cols}
    return out


def refresh_acs(tr: dict, raw_dir: Path) -> dict:
    """Single-family detached homes (B25024_002) per town and county, and the renter share of occupied detached homes
    (B25032_014 ÷ (B25032_003 + B25032_014)) per town; plus coverage shares."""
    st = tr["state"]
    units = _read_acs(raw_dir / "acsdt5y2024-b25024.dat", ["B25024_E002"], st)
    tenure = _read_acs(raw_dir / "acsdt5y2024-b25032.dat", ["B25032_E003", "B25032_E014"], st)
    tr["county_sf_detached"] = {g[9:]: v["B25024_E002"] for g, v in sorted(units.items()) if g.startswith("05")}
    for m in tr["municipalities"]:
        g = f"0600000US{m['geoid']}"
        if g not in units:
            raise SystemExit(f"{m['geoid']} {m['name']}: not in the ACS county subdivision rows")
        m["sf_detached"] = units[g]["B25024_E002"]
        o, rn = tenure[g]["B25032_E003"], tenure[g]["B25032_E014"]
        m["renter_share_detached"] = round(rn / (o + rn), 4) if o + rn > 0 else 0.0
    tr["acs_release"] = ACS_RELEASE
    tr["coverage"] = coverage(tr, n_towns=sum(1 for g in units if g.startswith("06")))
    return tr


def coverage(tr: dict, n_towns: int | None = None) -> dict:
    total = sum(tr["county_sf_detached"].values())
    ms = tr["municipalities"]
    share = lambda f: round(sum(m["sf_detached"] for m in ms if f(m)) / total, 4)  # noqa: E731
    return {
        "municipalities_in_state": n_towns if n_towns is not None else tr.get("coverage", {}).get("municipalities_in_state"),
        "municipalities_tracked": len(ms),
        "state_sf_detached": total,
        "share_of_sf_detached_tracked": share(lambda m: True),
        "share_of_sf_detached_adu_status_known": share(lambda m: m["adu"]["status"] != "unknown"),
        "adu_status_counts": {s: sum(1 for m in ms if m["adu"]["status"] == s) for s in STATUSES},
        "adu_share_of_sf_detached_by_status": {s: share(lambda m, s=s: m["adu"]["status"] == s) for s in STATUSES},
        "duplex_status_counts": {s: sum(1 for m in ms if m["duplex"]["status"] == s) for s in STATUSES},
    }


def _fees(name: str, county_fips: str, fee_rows: list[dict]) -> dict | None:
    base = re.sub(r"\s+(city|township|borough|municipality|town)\b.*$", "", name, flags=re.I).strip().lower()
    for r in fee_rows:
        if r.get("county_fips") == county_fips and r["municipality"].lower().replace(" township", "").replace(" borough", "").strip() == base:
            return {"total_usd_per_new_home": r.get("total"), "total_is_partial": r.get("total_is_partial"),
                    "components_missing": r.get("components_missing"), "year": r.get("year"),
                    "source": "validation/pa_fee_sample.json (D-054): official fee schedules, ordinances and tariffs",
                    "note": "fees for a new single-family home (D-054 sample); recorded, not applied to the ADU scenario (its costs are all-in survey costs)"}
    return None


def assemble(research: list[dict], state: str, fee_rows: list[dict]) -> dict:
    """Research records → tracker rows (status, modifiers, sources), with D-054 fees attached by name and county."""
    towns = []
    for r in sorted(research, key=lambda x: x["geoid"]):
        name = re.sub(r",\s*Pennsylvania$", "", r["name"])
        a, d = r.get("adu") or {}, r.get("duplex") or {}
        towns.append({
            "geoid": r["geoid"], "name": name, "county": r["geoid"][:5], "place_geoid": r.get("place_geoid"),
            "sf_detached": 0, "renter_share_detached": 0.0,
            "adu": {k: a.get(k) for k in ("status", "approval", "types_allowed", "occupancy", "parking_spaces_required", "max_size_sqft",
                                          "max_size_note", "districts_note", "adopted_date", "adoption_record", "evidence")},
            "duplex": {k: d.get(k) for k in ("status", "approval", "districts_note", "evidence")},
            "fees": _fees(name, r["geoid"][:5], fee_rows),
            "permit_timeline": r.get("permit_timeline"),
            "sources": r.get("sources") or [], "confidence": r.get("confidence"), "notes": r.get("notes"),
        })
    return {"state": state, "municipalities": towns}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m pipeline.local_tracker")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("--state", default="42")
    a = sub.add_parser("acs"); a.add_argument("--state", default="42"); a.add_argument("--raw-dir", type=Path, required=True)
    s = sub.add_parser("assemble"); s.add_argument("--state", default="42"); s.add_argument("--research", nargs="+", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    if args.cmd == "assemble":
        research = [r for p in args.research for r in json.loads(p.read_text())]
        fee_rows = json.loads(FEE_SAMPLE.read_text())["rows"]
        args.out.write_text(json.dumps(assemble(research, args.state, fee_rows), indent=1, ensure_ascii=False) + "\n")
        return
    path = tracker_path(args.state)
    tr = json.loads(path.read_text())
    if args.cmd == "acs":
        tr = refresh_acs(tr, args.raw_dir)
        path.write_text(json.dumps(tr, indent=1, ensure_ascii=False) + "\n")
    errs = check(tr)
    if errs:
        print("\n".join(errs))
        sys.exit(1)
    print(f"{path}: {len(tr['municipalities'])} municipalities, valid; coverage {json.dumps(coverage(tr))}")


if __name__ == "__main__":
    main()
