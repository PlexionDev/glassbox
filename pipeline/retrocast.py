"""Retrocast harness (docs/TUNING-PROGRAM.md Stage C; D-063, D-072): as-of data, per-case refits, pre-registration, scoring.

What:   One case = validation/retrocasts/cases/<id>.json (reform and its date, as-of date, state, optional place, the
        forecast quantity, the scoring rule, tuning / fresh / smoke label). Commands:
          build <case>   writes data/asof/<case>/: every table the model reads, as it stood on the as-of date —
                         annual series cut at the last year public then (each series' own release date, with a
                         margin), the ACS 5-year release then public (sequence files before 2021), 2010 Census tract
                         and county counts, and for a city the place's own permits (only years up to the cutoff are
                         downloaded, into a per-case folder, and never a region-year holding a sealed place's
                         outcome — except for the cases in SEALED_ROW_FILTER (D-102), which read such files in memory
                         only, sealed places' sealed-year rows dropped at parse time, counted and logged). Tables with no real-time vintage are copied and labelled in asof_manifest.json
                         (truncated_current = today's revised series cut at the cutoff; static = today's maps/areas;
                         stand_in = a post-cutoff table the model needs, with the leak stated). Refuses once the case
                         is pre-registered (the inputs behind a registered forecast are never rebuilt).
          refit <case>   per-case refit on as-of data only: baseline range widths from back-tests whose five-year
                         windows end by the last as-of year (validation/retrocasts/<id>/baseline_range_errors.json),
                         county types from the national 2010 table. Assumption refits (e.g. ADU priors) are written by
                         hand in the case's overlay.yaml; an overlay may not change baseline settings (the back-test
                         reads assumptions/baseline.yaml, so ranges and forecast would disagree).
          prereg <case>  runs the model as of the date (production draws) and writes prereg.json: the forecast range,
                         the scoring rule, the run ID, the as-of leaks, the input-table checksums, the code commit;
                         since E-108 (D-146) also forecast_quantiles (p05–p95 in 5-point steps, same draws), and the
                         score adds 50% coverage from them. Cases registered before E-108 get their quantiles in a
                         separate quantiles.json (pipeline/retrocast_quantiles.py); their frozen files are never edited.
                         Refuses with uncommitted code, assumption, validation, lockfile or case changes, or if a
                         prereg exists.
          timestamp <case>  after prereg.json is committed and pushed (D-083 amendment): an annotated tag
                         prereg/<case> on that commit (`git tag -s` when user.signingkey is configured, otherwise an
                         unsigned annotated tag with a warning, recorded as unsigned), pushed to the remote; then
                         prereg.json.ots, an OpenTimestamps proof of the file's SHA-256 (only the digest goes to the
                         public calendars), and the record prereg_timestamp.json. Commit and push both.
          timestamp-verify <case>  later (Bitcoin confirmation takes hours): upgrades prereg.json.ots in place and
                         verifies it; reports the tag's signature. Commit the upgraded proof.
          score <case>   refuses unless prereg.json is well formed, committed, unchanged, on a remote branch, made
                         from a commit HEAD descends from, and the case file is the one registered; then (only then)
                         loads the outcome through the case's loader and writes score.json once (never re-scored,
                         even if the file is deleted).
                         Every score carries proper scores (interval score, pinball loss at p10/p50/p90, PIT, width
                         ratio). FRESH cases (D-083): the pre-registration must hold the numeric pass/fail rule of
                         fresh_cases.json, both simple benchmarks, the exposure table and an external-timestamp field,
                         and its code commit must be the commit of an annotated model-freeze-* tag (prereg and score
                         both refuse otherwise); the tag prereg/<case> must name the prereg commit and prereg.json.ots
                         must exist and commit to the file's SHA-256; the proof is recorded as pending when made and the
                         committed, pushed proof must have been UPGRADED (timestamp-verify) to a Bitcoin attestation before
                         scoring (D-229: a pending proof is refused; an unsigned tag is allowed and recorded); the score
                         applies the rule (four conditions) and records pass or fail.
Why:    A retrocast is only a test if the forecast is fixed before the outcome is seen (program §0.2). This is a
        procedural guard, not a vault: today's national tables in data/processed already hold every county's later
        years (processed in bulk, cut by `build`); `may_load_outcomes` is the gate every outcome loader calls, and the
        pushed commit of prereg.json is the timestamp.
Usage:  uv run python -m pipeline.retrocast {build|refit|prereg|timestamp|timestamp-verify|score} <case>
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import polars as pl
import yaml

from pipeline.override_settings import refuse as refuse_override
from pipeline.http import download, sha256_of

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data/processed"
# Both may be moved inside the repository (paths relative to it), so a worktree whose data/asof is shared builds into
# its own folder: GLASSBOX_ASOF_DIR, GLASSBOX_RAW_ASOF_DIR (pipeline/prereg_fresh.py). Default: data/asof, data/raw_asof.
ASOF_ROOT = ROOT / os.environ.get("GLASSBOX_ASOF_DIR", "data/asof")
RAW_ROOT = ROOT / os.environ.get("GLASSBOX_RAW_ASOF_DIR", "data/raw_asof")
CASES = ROOT / "validation/retrocasts/cases"
CASE_OUT = ROOT / "validation/retrocasts"
FRESH = ROOT / "validation/retrocasts/fresh_cases.json"
REFERENCE_STATES = ["06", "24", "41"]  # California (ADU), Maryland (TOD anchor), Oregon (missing-middle reference)
# Annual series: (month of the following year from whose 1st the annual figure is surely public — the usual release
# month + 1 as a margin; vintage status; what leaks).
SERIES = {
    "permits_county_annual": (6, "real_time", "BPS annual county files (released about May) are final when released and not revised"),
    "treasury_yields_annual": (2, "real_time", "daily Treasury yields are not revised"),
    "credit_tightening_annual": (3, "real_time", "SLOOS responses (fourth-quarter survey released about February) are not revised"),
    "qcew_county_annual": (10, "truncated_current", "QCEW annual averages (released about September) as published today, cut at the cutoff (small revisions after release)"),
    "laus_county_annual": (5, "truncated_current", "LAUS annual averages (released about April) as published today, cut at the cutoff: annual re-benchmarking and the 2015 redesign revise past years"),
    "ppi_residential_inputs_annual": (3, "truncated_current", "PPI as published today (revised for four months after release, then fixed)"),
    "ca_adu_county_year": (10, "truncated_current", "HCD Annual Progress Reports (filed by 1 April, published later), only years public before the cutoff"),
}
STATIC = {
    "county_land_area": "Gazetteer 2024 county land areas (land areas barely change)",
    "rail_stops": "today's National Transit Map stops: stations opened after the cutoff are included (TOD only)",
    "hazard_flood_county": "today's FEMA flood maps", "hazard_seismic_county": "today's USGS seismic design values",
    "climate_zone_county": "IECC climate zones (2021 map)", "hud_zones_county": "HUD wind and snow zones",
    "nri_county": "today's FEMA National Risk Index", "wildfire_county": "today's USFS wildfire hazard",
}
STAND_IN = {
    "flood_insurance_county": "today's NFIP premiums (post-cutoff stand-in; hazard insurance in scenario pro formas)",
    "homeowners_insurance_county": "2022 Treasury FIO premiums (post-cutoff stand-in; value gap and hazard insurance)",
}
# ACS 5-year releases: (end year) → release date. Known dates; any other release is taken as public only from
# 1 January two years after its end year (conservative: real releases come in early-to-mid December).
ACS_RELEASES = {2015: dt.date(2016, 12, 8), 2018: dt.date(2019, 12, 19), 2019: dt.date(2020, 12, 10), 2020: dt.date(2022, 3, 17)}
GAZ_2010_PUBLIC = dt.date(2012, 8, 21)  # 2010 Gazetteer files (the 2010 counts themselves were released in 2011)
PL_2020_PUBLIC = dt.date(2021, 9, 16)
PREREG_KEYS = ("case_id", "forecast_80pct", "scoring_rule", "run_id", "code_commit", "case_file_sha256", "input_tables_sha256")
# A FRESH case's pre-registration must also carry (D-083): the numeric pass/fail rule fixed in fresh_cases.json, the
# two simple benchmarks on the same quantity, the model-freeze tag its code commit carries, the exposure table, and a
# field for an external timestamp reference.
FRESH_PREREG_KEYS = ("pass_fail_rule", "benchmarks", "freeze_tag", "exposure", "external_timestamp")
FREEZE_TAG_PREFIX = "model-freeze-"
FREEZE_CANDIDATE_PREFIX = "model-freeze-candidate-"  # not a freeze (D-229)
# External timestamp of each pre-registration (D-083 amendment, 2026-10-16): an annotated tag prereg/<case> on the
# prereg commit (signed when a key is configured) and an OpenTimestamps proof prereg.json.ots of the file's SHA-256.
PREREG_TAG_PREFIX = "prereg/"
OTS_SUFFIX = ".ots"
# D-229: proof states that count as upgraded (a Bitcoin attestation is in the committed proof); pending never does.
UPGRADED_OTS = ("verified", "bitcoin_attested_unchecked")
TIMESTAMP_RECORD = "prereg_timestamp.json"
# The OpenTimestamps client (opentimestamps-client on PyPI, LGPL-3.0) runs as a separate program through uvx, like
# git or gpg: it is not imported, not in pyproject.toml or uv.lock, and not shipped. Pinned for reproducibility.
OTS_CLIENT = "opentimestamps-client==0.7.2"
OTS_CMD = ("uvx", "--from", OTS_CLIENT, "ots")
# Detached .ots header: magic, major version 1, hash-op tag 0x08 (SHA-256), then the 32-byte file digest.
OTS_MAGIC = b"\x00OpenTimestamps\x00\x00Proof\x00\xbf\x89\xe2\xe8\x84\xe8\x92\x94"
ALPHA = 0.2  # 80% central range
Z90 = 1.2815515655446004  # standard normal quantile at 0.9


def load_case(case_id: str, case: dict | None = None) -> dict:
    """The case file validation/retrocasts/cases/<id>.json, checked; or, with `case`, that definition checked the same
    way (D-418: the Spokane scorer passes the case block of its committed registration, which has no case file)."""
    if case is None:
        path = CASES / f"{case_id}.json"
        if not path.exists():
            raise SystemExit(f"no case file {path.relative_to(ROOT)}")
        case = json.loads(path.read_text())
    for k in ("id", "label", "reform", "as_of_date", "state", "horizon_start_year", "forecast", "scoring_rule"):
        if k not in case:
            raise SystemExit(f"{case_id}: case file missing '{k}'")
    if case["id"] != case_id or case["label"] not in ("tuning", "fresh", "smoke"):
        raise SystemExit(f"{case_id}: id must match the file name; label must be tuning, fresh or smoke (harness checks only)")
    as_of = dt.date.fromisoformat(case["as_of_date"])
    if case["horizon_start_year"] <= as_of.year:
        raise SystemExit(f"{case_id}: the forecast must start after the as-of year ({case['horizon_start_year']} ≤ {as_of.year})")
    if case["label"] != "smoke":
        if "reform_date" not in case or dt.date.fromisoformat(case["reform_date"]) <= as_of:
            raise SystemExit(f"{case_id}: 'reform_date' required and must fall after the as-of date")
    place = case.get("place")
    if place:
        _check_place_counties(case_id, case["state"], place)
    return case


def _check_place_counties(case_id: str, state: str, place: dict) -> None:
    """City runs scale one county's increment. Either place.single_county: true (with place.county), or (D-102) the
    primary-county form for a city spanning counties: place.primary_county (the county whose increment is scaled),
    place.other_counties (every other county the city lies in, disclosed), place.primary_county_home_share (the share
    of the city's homes in the primary county) and place.primary_county_share_source (where that share comes from)."""
    if "primary_county" not in place:
        if place.get("single_county") is not True:
            raise SystemExit(f"{case_id}: city runs scale one county's increment, so the case must state place.single_county: true "
                             "(checked against the Census place-to-county relationship file), or use place.primary_county with "
                             "place.other_counties and the disclosed share (D-102)")
        return
    pc, others, share = place["primary_county"], place.get("other_counties"), place.get("primary_county_home_share")
    if place.get("single_county") is not None:
        raise SystemExit(f"{case_id}: place.single_county and place.primary_county are two different forms; state one")
    fips = lambda g: isinstance(g, str) and len(g) == 5 and g.isdigit() and g[:2] == state
    if not fips(pc) or place.get("county", pc) != pc:
        raise SystemExit(f"{case_id}: place.primary_county must be a 5-digit county FIPS in state {state} (and equal place.county if given)")
    if not isinstance(others, list) or not all(fips(g) for g in others) or pc in others or len(set(others)) != len(others):
        raise SystemExit(f"{case_id}: place.other_counties must list the city's other counties (5-digit FIPS in state {state}, distinct, "
                         "not the primary county); an empty list means the city lies in one county")
    if not isinstance(share, (int, float)) or isinstance(share, bool) or not 0 < share <= 1 or (share == 1) != (not others):
        raise SystemExit(f"{case_id}: place.primary_county_home_share must give the share of the city's homes in the primary county: "
                         "in (0, 1) with other counties, 1 without")
    if not str(place.get("primary_county_share_source", "")).strip():
        raise SystemExit(f"{case_id}: place.primary_county_share_source must say where the primary county's share of homes comes from")


def place_county(place: dict) -> str:
    """The county whose increment a city run scales: place.county (single-county form) or place.primary_county."""
    return place.get("primary_county") or place["county"]


def _asof_table_status(data: Path, table: str) -> str | None:
    """A table's status in an as-of folder's manifest (None without a manifest or the table)."""
    man = data / "asof_manifest.json"
    return ((json.loads(man.read_text()).get("tables") or {}).get(table) or {}).get("status") if man.exists() else None


def run_command(case: dict, data: Path, run_dir: Path, dest: Path) -> list[str]:
    """The as-of model run behind a pre-registration."""
    cmd = ["node", "cli/run.ts", "--state", case["state"], "--as-of", case["as_of_date"], "--data-dir", str(data.relative_to(ROOT)),
           "--refit", str(dest.relative_to(ROOT)), "--sensitivity", "skip", "--out-dir", str(run_dir.relative_to(ROOT)),
           "--set", f"horizon_start_year={case['horizon_start_year']}"]
    if case.get("place"):
        cmd += ["--place", case["place"]["geoid"], "--place-county", place_county(case["place"])]
        if case["place"].get("other_counties"):  # D-102: disclosed, not modelled; with none the run is the single-county run
            cmd += ["--place-other-counties", ",".join(case["place"]["other_counties"]),
                    "--place-primary-share", str(case["place"]["primary_county_home_share"])]
        if case["place"].get("structure"):
            cmd += ["--place-structure", case["place"]["structure"]]
        if case["place"].get("components"):
            cmd += ["--place-components", ",".join(case["place"]["components"])]
    fresh_ids = {c["id"] for c in json.loads(FRESH.read_text()).get("cases", [])} if FRESH.exists() else set()
    if case.get("label") == "fresh" and case.get("id") in fresh_ids and _asof_table_status(data, "ca_adu_county_year") == "truncated_current":
        cmd += ["--fresh-without-adu"]  # D-275 (A3): D-255 bars the pre-cutoff ADU rate; the scored total has no ADU term
    for k, val in (case.get("pins") or {}).items():  # case-level settings, e.g. the benchmark's unit cap
        cmd += ["--set", f"{k}={val}"]
    if case["forecast"].get("years"):
        cmd += ["--score-years", "-".join(map(str, case["forecast"]["years"]))]
    if case.get("lot_size_reference_county"):  # E-071: the minimum-lot-size scenario, priced against this county
        ref = str(case["lot_size_reference_county"])
        if not (len(ref) == 5 and ref.isdigit()):
            raise SystemExit(f"{case['id']}: lot_size_reference_county must be a 5-digit county FIPS")
        if ref != place_county(case.get("place") or {"county": None}) and not case.get("lot_size_reference_note"):
            raise SystemExit(f"{case['id']}: lot_size_reference_county differs from the place's county; say why in lot_size_reference_note")
        cmd += ["--lot-size", ref]
    if case["forecast"].get("weights"):  # D-101: town cases (county FIPS → the towns' share of its single-family homes)
        cmd += ["--score-weights", ",".join(f"{g}={w}" for g, w in sorted(case["forecast"]["weights"].items()))]
    return cmd


def last_published_year(as_of: dt.date, public_month: int) -> int:
    """Latest calendar year whose annual figure was surely public on `as_of` (public from the 1st of `public_month`
    of the following year)."""
    y = as_of.year - 1
    while dt.date(y + 1, public_month, 1) > as_of:
        y -= 1
    return y


def acs_release_date(v: int) -> dt.date:
    return ACS_RELEASES.get(v, dt.date(v + 2, 1, 1))


def acs_vintage(as_of: dt.date) -> int:
    """Latest ACS 5-year release public on `as_of` (released the day before or earlier)."""
    v = as_of.year - 1
    while acs_release_date(v) >= as_of:
        v -= 1
    return v


# D-420: a caller that must account for every file a build or refit used sets this to a list; every record _fetch
# returns (downloaded or reused from the cache) is appended to it, with its cache key. None (the default): no log.
FETCH_LOG: list | None = None


def _fetch(key: str, planned: list[tuple[str, str]]) -> tuple[Path, list[dict]]:
    raw = RAW_ROOT / key
    raw.mkdir(parents=True, exist_ok=True)
    recs = []
    for url, name in planned:
        dest = raw / name
        if dest.exists():
            recs.append({"url": url, "bytes": dest.stat().st_size, "sha256": sha256_of(dest), "cached": True})
        else:
            print(f"  fetching {url}", flush=True)
            recs.append(download(url, dest))
    if FETCH_LOG is not None:
        FETCH_LOG.extend({"key": key, **r} for r in recs)
    return raw, recs


def build_acs(vintage: int, states: list[str]) -> tuple[pl.DataFrame, list[dict], int | None]:
    """The release's housing tables for `states`; also the first year of its newest year-built band."""
    if vintage >= 2021:
        from adapters.national import census_acs as ad
        src = {"fetch": {"vintage": vintage, "tables": list(ad.COLUMNS), "keep_prefixes": ["0400000US", "0500000US", "1600000US"]}}
        raw, recs = _fetch(f"acs5_{vintage}", ad.files(src))
        return ad.clean(raw, src).filter(pl.col("state_fips").is_in(states)), recs, 2020
    from adapters.national import census_acs_seq as ad
    src = {"fetch": {"vintage": vintage, "states": states}}
    raw, recs = _fetch(f"acs5_seq_{vintage}", [(u, n) for u, n, _ in ad.requests(src)])
    raw, more = _fetch(f"acs5_seq_{vintage}", ad.files_after_lookup(raw, src))
    return ad.clean(raw, src), recs + more, ad.newest_year((raw / ad.LOOKUP).read_text(encoding="latin-1"))


def sealed_places() -> list[dict]:
    """Places whose outcome years are sealed: fresh cases not yet pre-registered (fresh_cases.json `sealed_places`)."""
    if not FRESH.exists():
        return []
    return [p for p in json.loads(FRESH.read_text()).get("sealed_places", []) if not may_load_outcomes(p["case_id"])]


# D-102 (Paul): the two TUNING cases that may read BPS region place files also holding sealed places' outcome years,
# through `region_place_rows` only — files holding the sealed years of any case not yet scored are held in memory and
# never written; each sealed place's rows
# in its sealed years are discarded at parse time from their identifiers (never parsed further, never returned, only
# counted); every read is logged in validation/retrocasts/<case>/sealed_row_filter_log.jsonl. Any other case refuses.
SEALED_ROW_FILTER = {"austin_home_2023": "D-102", "portland_rip_2020": "D-102"}
SEALED_ROW_LOG = "sealed_row_filter_log.jsonl"


def place_seals() -> list[dict]:
    """Every place seal, as {case_id, state, fips_place (None = the whole state), from}: each entry of fresh_cases.json
    `sealed_places`, pre-registered or not (the seal is permanent for fits, D-087), and anything `sealed_places`
    returns. Seals of the same place (two Montana cases seal the whole state) are merged: case_id joins their ids with
    "+", and `from` is the earliest first sealed year. Nothing is hard-coded: places and years come from
    fresh_cases.json."""
    listed = json.loads(FRESH.read_text()).get("sealed_places", []) if FRESH.exists() else []
    out: dict[tuple, dict] = {}
    for x in [*listed, *sealed_places()]:
        if not (x.get("state") and len(x["state"]) == 2 and not x.get("geoid")) and not (len(x.get("geoid") or "") == 7 and not x.get("state")):
            raise SystemExit(f"fresh_cases.json sealed_places: {x.get('case_id')} must give either a 7-digit 'geoid' or a 2-digit 'state'")
        st = x.get("state") or x["geoid"][:2]
        fp = x["geoid"][2:] if x.get("geoid") else None
        s = out.setdefault((st, fp), {"ids": set(), "state": st, "fips_place": fp, "from": int(x["first_sealed_year"])})
        s["ids"].add(x["case_id"])
        s["from"] = min(s["from"], int(x["first_sealed_year"]))
    return [{"case_id": "+".join(sorted(s.pop("ids"))), **s} for s in out.values()]


def unscored_seals() -> list[dict]:
    """Seal entries whose case is not yet scored: every `sealed_places` entry (not pre-registered), and each listed
    fresh_cases.json entry without a score.json from a pre-registered case. A file holding any of their sealed years is
    read in memory only (D-102, stricter rule: pre-registration alone is not enough)."""
    listed = json.loads(FRESH.read_text()).get("sealed_places", []) if FRESH.exists() else []
    scored = lambda c: may_load_outcomes(c) and (CASE_OUT / c / "score.json").exists()
    return [*[x for x in listed if not scored(x["case_id"])], *sealed_places()]


def _seal_drop(seals: list[dict]):
    """drop(year, state, fips_place) → the seal whose place and sealed years the row falls in (its case_id), else None.
    A place seal is checked before a whole-state seal."""
    order = sorted(seals, key=lambda s: s["fips_place"] is None)

    def drop(y: int, st: str, fp: str) -> str | None:
        for s in order:
            if st == s["state"] and y >= s["from"] and (s["fips_place"] is None or fp == s["fips_place"]):
                return s["case_id"]
        return None
    return drop


def _fetch_bytes(url: str) -> bytes:
    """One file into memory; nothing is written to disk."""
    from pipeline.http import fetch_bytes
    return fetch_bytes(url, timeout=120)


def region_place_rows(case_id: str, region: tuple[str, str], years, *, cache_key: str, purpose: str) -> tuple[dict[int, list[dict]], list[dict]]:
    """BPS place rows of one region, by year, for a case in SEALED_ROW_FILTER (D-102), with every sealed place's rows
    in its sealed years dropped at parse time (counted, never returned). A year whose file holds the sealed years of a
    case not yet scored (`unscored_seals`, pre-registered or not) is downloaded into memory only, never written; other
    years go through the per-case cache as before. Returns (rows by year, one record per file: url, sha256, storage, rows kept, sealed rows dropped by case);
    the records are also appended to the case's log."""
    if case_id not in SEALED_ROW_FILTER:
        raise SystemExit(f"{case_id}: not allowed to read region place files holding sealed places (D-102 lists {', '.join(sorted(SEALED_ROW_FILTER))})")
    from adapters.national import census_bps_place as bp
    seals = [s for s in place_seals() if bp._region(s["state"]) == region]
    active = [(bp._region(x.get("state") or x["geoid"][:2]), int(x["first_sealed_year"])) for x in unscored_seals()]
    drop = _seal_drop(seals)
    by_year: dict[int, list[dict]] = {}
    files: list[dict] = []
    for y in years:
        url, name = f"https://www2.census.gov/econ/bps/Place/{region[0]}%20Region/{region[1]}{y}a.txt", f"{region[1]}{y}a.txt"
        dropped: dict[str, int] = {}
        # Years before every seal in the region (including 1990s files without a FIPS place column) need no filter.
        d = drop if any(y >= s["from"] for s in seals) else None
        # Every seal in force must match its rows (on identifiers, before any value is parsed), on both paths.
        in_force = tuple(sorted({s["case_id"] for s in seals if y >= s["from"]}))
        if any(r == region and y >= y0 for r, y0 in active):
            data = _fetch_bytes(url)
            sha = hashlib.sha256(data).hexdigest()
            import io
            try:  # a seal in force must match its rows (on identifiers, before any value is parsed)
                rows = bp.parse_rows(io.StringIO(data.decode("latin-1"), newline=""), d, dropped, require=in_force)
            except ValueError as e:
                raise SystemExit(f"{case_id}: {name}: {e}; refusing to use the file (D-102)") from None
            finally:
                del data  # the whole file, sealed rows included, is dropped here; nothing was written or shown
            storage = "memory only (holds sealed outcome years)"
        else:
            raw, recs = _fetch(cache_key, [(url, name)])
            sha = recs[0]["sha256"]
            try:
                rows = bp._rows(raw / name, d, dropped, require=in_force)
            except ValueError as e:
                raise SystemExit(f"{case_id}: {name}: {e}; refusing to use the file (D-102)") from None
            storage = f"cache data/raw_asof/{cache_key}"
        by_year[y] = rows
        files.append({"year": y, "url": url, "sha256": sha, "storage": storage, "rows_kept": len(rows), "sealed_rows_dropped": dict(sorted(dropped.items()))})
    log_sealed_read(case_id, SEALED_ROW_FILTER[case_id], purpose, region[0], files)
    return by_year, files


def log_sealed_read(case_id: str, decision: str, purpose: str, region: str, files: list[dict]) -> None:
    """One line per read of region files holding sealed places (D-102): when, why, which files (URL, SHA-256), how
    they were held and how many rows were kept and dropped. Never a value."""
    with (_mkdir(CASE_OUT / case_id) / SEALED_ROW_LOG).open("a") as f:
        f.write(json.dumps({"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "case_id": case_id, "decision": decision,
                            "purpose": purpose, "region": region, "files": files}) + "\n")


def build(case_id: str, case: dict | None = None) -> Path:
    case = load_case(case_id, case)
    if (CASE_OUT / case_id / "prereg.json").exists():
        raise SystemExit(f"{case_id} is pre-registered: its as-of inputs are not rebuilt (checksums in prereg.json)")
    as_of = dt.date.fromisoformat(case["as_of_date"])
    out = ASOF_ROOT / case_id
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    prov_now = {s["table"]: s for s in json.loads((PROCESSED / "provenance.json").read_text())["sources"]}
    tables: dict[str, dict] = {}
    last_year: dict[str, int] = {}
    sources: list[dict] = []

    def record(table: str, status: str, note: str, source_id: str, version: str, files: list[dict] | None = None) -> None:
        path = out / f"{table}.parquet"
        tables[table] = {"status": status, "note": note, "sha256": sha256_of(path)}
        sources.append({"id": source_id, "version": version, "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                        "output_sha256": tables[table]["sha256"], "table": table, **({"files": files} if files else {})})

    early_files: list[dict] = []
    early_dropped: list[str] = []
    for table, (month, status, note) in SERIES.items():
        y = last_published_year(as_of, month)
        df = pl.read_parquet(PROCESSED / f"{table}.parquet").filter(pl.col("year") <= y)
        if "partial_year" in df.columns:
            df = df.filter(~pl.col("partial_year"))
        if table == "ca_adu_county_year":  # D-082: hold-out counties (any year) and final-test county-years never reach as-of data
            from pipeline.crossval import adu_in_final_test, assert_adu_tuning_rows, locked
            held = locked("adu_uptake")
            df = df.filter(~pl.col("county_name").is_in(sorted(held)) & ~pl.struct("county_name", "year").map_elements(
                lambda r: adu_in_final_test(r["county_name"], r["year"]), return_dtype=pl.Boolean))
            assert_adu_tuning_rows(df, f"as-of build {case_id}")
        if table == "permits_county_annual":
            early, early_files, early_dropped = early_permits(set(df["geoid"].unique()))
            df = pl.concat([early, df], how="diagonal_relaxed").sort("geoid", "year")
            note += f"; 1990–1999 from the BPS county files (county codes absent from the 2000-on table are left out: {', '.join(early_dropped) or 'none'})"
        df.write_parquet(out / f"{table}.parquet", compression="snappy")
        last_year[table] = y
        record(table, status, f"{note}; years ≤ {y}", prov_now.get(table, {}).get("id", table), f"cut at {y}",
               early_files if table == "permits_county_annual" else None)
    for table, note in {**STATIC, **STAND_IN}.items():
        if (PROCESSED / f"{table}.parquet").exists():
            shutil.copyfile(PROCESSED / f"{table}.parquet", out / f"{table}.parquet")
            record(table, "static" if table in STATIC else "stand_in", note, prov_now.get(table, {}).get("id", table), "copied as is")

    states = sorted({case["state"], *REFERENCE_STATES})
    v = acs_vintage(as_of)
    acs, recs, newest = build_acs(v, states)
    acs.write_parquet(out / "acs5_housing.parquet", compression="snappy")
    record("acs5_housing", "real_time", f"ACS {v - 4}–{v} 5-year (released {acs_release_date(v)}); states {', '.join(states)}; newest-homes columns = built {newest} or later",
           "census_acs5_asof", f"ACS {v} 5-year", recs)
    shutil.copyfile(out / "acs5_housing.parquet", out / "acs5_housing_2021.parquet")
    record("acs5_housing_2021", "stand_in", "no earlier ACS release built: a copy of the as-of release, so the long-term-vacant change is zero (rehab lens off)",
           "census_acs5_asof", f"ACS {v} 5-year (copy)")

    gaz_status = "real_time" if as_of >= GAZ_2010_PUBLIC and as_of < PL_2020_PUBLIC else "stale" if as_of >= PL_2020_PUBLIC else "stand_in"
    gaz_note = {"real_time": "", "stale": "; older than the 2020 counts public on the as-of date",
                "stand_in": "; the 2010 Gazetteer was not yet published on the as-of date"}[gaz_status]
    from adapters.national import census_tracts_2010 as tr
    raw, recs = _fetch("tracts_2010", tr.files({}))
    tr.clean(raw, {}).write_parquet(out / "tract_housing.parquet", compression="snappy")
    record("tract_housing", gaz_status, "2010 Census tract housing units (Gazetteer)" + gaz_note, "census_tracts_2010", "2010 Gazetteer", recs)
    from adapters.national import census_counties_2010 as co
    raw, recs = _fetch("counties_2010", co.files({}))
    years_by_geoid = dict(pl.read_parquet(out / "permits_county_annual.parquet").group_by("geoid").len().iter_rows())
    co.cover(county_types_table(co.clean(raw, {}), acs, pl.read_parquet(out / "county_land_area.parquet")), years_by_geoid) \
        .write_parquet(out / "county_housing_units.parquet", compression="snappy")
    record("county_housing_units", gaz_status, "homes and land per county for range-width types: counties of the as-of ACS states use exactly the "
           "as-of ACS homes and the land table a production run reads (same inputs, same types); other counties 2010 Census (Gazetteer)" + gaz_note,
           "census_counties_2010", "as-of ACS + 2010 Gazetteer", recs)

    if case.get("place"):
        from adapters.national import census_bps_place as bp
        y = last_published_year(as_of, 6)
        geoid = case["place"]["geoid"]
        region = bp._region(geoid[:2])
        # From 2000 by default; a case whose cutoff leaves fewer years than the fit window starts earlier
        # (place.history_from, e.g. 1990 for Houston as of 2013: E-071).
        y0 = int(case["place"].get("history_from", 2000))
        src = {"fetch": {"places": [geoid], "years": [y0, y]}}
        df, recs, filtered = _place_table(case, region, y, src)
        df.write_parquet(out / "permits_place_annual.parquet", compression="snappy")
        last_year["permits_place_annual"] = y
        record("permits_place_annual", "real_time", f"BPS annual place files {y0}–{y} (final when released)"
               + (f"; {filtered}" if filtered else ""), "census_bps_place", f"{y0}–{y}", recs)

    (out / "provenance.json").write_text(json.dumps({"mode": "asof", "case_id": case_id, "as_of_date": case["as_of_date"], "sources": sources}, indent=1) + "\n")
    manifest = {"case_id": case_id, "as_of_date": case["as_of_date"], "acs_vintage": v, "acs_newest_built_from": newest, "last_year": last_year,
                "tables": tables, "not_built": "demographic tables (population estimates, life tables, PUMS): the as-of run skips demographics"}
    (out / "asof_manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n")
    print(f"as-of build {out.relative_to(ROOT)}: {len(tables)} tables; not real time: " + "; ".join(f"{k} ({t['status']})" for k, t in tables.items() if t["status"] != "real_time"))
    return out


def _place_table(case: dict, region: tuple[str, str], y: int, src: dict) -> tuple[pl.DataFrame, list[dict], str]:
    """The case place's BPS rows from place.history_from (default 2000) to y. Refuses a region-year holding a not-yet-registered seal, unless the case is
    in SEALED_ROW_FILTER (D-102): then any region-year holding a seal not yet scored is read in memory with sealed
    rows dropped at parse time."""
    from adapters.national import census_bps_place as bp
    blocking = []
    # an entry seals one place ("geoid") or every place in a state ("state")
    for s in (unscored_seals() if case["id"] in SEALED_ROW_FILTER else sealed_places()):
        st = s.get("state") or s["geoid"][:2]
        if s["case_id"] != case["id"] and bp._region(st) == region and y >= s["first_sealed_year"]:
            blocking.append(s)
            if case["id"] not in SEALED_ROW_FILTER:
                raise SystemExit(f"{case['id']}: BPS {region[0]} region place files for {s['first_sealed_year']}–{y} hold sealed outcome years "
                                 f"of {s['case_id']} ({s.get('geoid') or 'state ' + st}); pre-register that case first")
    if not blocking:
        raw, recs = _fetch(f"bps_place_{case['id']}", bp.files(src))  # per case: no shared cache of region files
        return bp.clean(raw, src), recs, ""
    by_year, files = region_place_rows(case["id"], region, range(src["fetch"]["years"][0], y + 1), cache_key=f"bps_place_{case['id']}", purpose="as-of build: the case place's rows")
    note = (f"{SEALED_ROW_FILTER[case['id']]}: files holding sealed outcome years of {', '.join(sorted({s['case_id'] for s in blocking}))} read in memory only, "
            "those places' sealed-year rows dropped at parse time (counted in sealed_row_filter_log.jsonl)")
    return bp.clean_rows(by_year, src), files, note


def county_types_table(gaz2010: pl.DataFrame, acs: pl.DataFrame, land: pl.DataFrame) -> pl.DataFrame:
    """Homes and land per county for range-width types. Where the as-of ACS has the county, its homes and the land
    table a production run reads — so a run on this folder types those counties exactly as production code does on
    the same inputs; elsewhere the 2010 Census counts (one national table, public in 2012)."""
    own = (acs.filter(pl.col("summary_level") == "050" if "summary_level" in acs.columns else pl.col("geoid").str.len_chars() == 5)
           .select("geoid", pl.col("housing_units").fill_null(0.0))
           .join(land.select("geoid", "land_sqmi"), on="geoid", how="left").with_columns(pl.col("land_sqmi").fill_null(0.0), basis=pl.lit("as-of ACS county")))
    return pl.concat([own.select(gaz2010.columns), gaz2010.filter(~pl.col("geoid").is_in(own["geoid"].to_list()))]).sort("geoid")


def early_permits(current_geoids: set[str]) -> tuple[pl.DataFrame, list[dict], list[str]]:
    """BPS county files 1990–1999 (not in data/processed), so refit back-tests have full 15-year windows.
    Connecticut's old counties and any county code not used from 2000 on (e.g. Dade 12025 → Miami-Dade 12086) are
    left out and listed."""
    from adapters.national import census_bps as bps
    raw, recs = _fetch("bps_county_1990s", [(f"https://www2.census.gov/econ/bps/County/co{y}a.txt", f"co{y}a.txt") for y in range(1990, 2000)])
    rows = [r for y in range(1990, 2000) for r in bps.parse_file(raw / f"co{y}a.txt") if r["state_fips"] != bps.CT]
    dropped = sorted({r["geoid"] for r in rows} - current_geoids)
    df = pl.DataFrame([r for r in rows if r["geoid"] in current_geoids])
    groups = ["1", "2", "34", "5p"]
    return (df.with_columns(units_total=pl.sum_horizontal([f"units_{g}" for g in groups]),
                            value_total=pl.sum_horizontal([f"value_{g}" for g in groups])), recs, dropped)


def _overlay_ids(case_id: str, name: str = "overlay.yaml") -> list[str]:
    p = CASE_OUT / case_id / name
    if not p.exists():
        return []
    o = yaml.safe_load(p.read_text())
    if not str(o.get("version", "")).startswith("retrocast-refit"):
        raise SystemExit(f"{p.relative_to(ROOT)}: version must start with 'retrocast-refit'")
    return [q["id"] for q in o.get("parameters", [])]


def _check_overlay(case_id: str, name: str = "overlay.yaml") -> None:
    baseline_ids = {q["id"] for q in yaml.safe_load((ROOT / "assumptions/baseline.yaml").read_text())["parameters"]}
    clash = sorted(set(_overlay_ids(case_id, name)) & baseline_ids)
    if clash:
        raise SystemExit(f"{case_id}: {name} changes baseline settings {clash}; the refit back-test would not use them")


def refit(case_id: str, case: dict | None = None, dest: Path | None = None) -> None:
    """`dest` (D-418): a refit folder other than validation/retrocasts/<id>/, named after the case (cli/run.ts reads the
    case from the folder name); it holds no overlay, so the run takes production settings only."""
    case = load_case(case_id, case)
    if dest is None:
        _check_overlay(case_id)
    elif dest.name != case_id or (dest / "overlay.yaml").exists():
        raise SystemExit(f"refit {case_id}: a refit folder must be named after the case and hold no overlay ({dest})")
    data = ASOF_ROOT / case_id
    man = json.loads((data / "asof_manifest.json").read_text())
    last = man["last_year"]["permits_county_annual"]
    origins = case.get("refit_backtest_origins") or [last - 5 - k for k in (5, 3, 1, 0)]
    if max(origins) + 5 > last:
        raise SystemExit(f"refit origins {origins}: five-year windows must end by {last}")
    dest = dest or CASE_OUT / case_id
    dest.mkdir(parents=True, exist_ok=True)
    # Sealed county-years (validation/sealed_county_years.json) are dropped by the back-test at load (its default, D-087).
    subprocess.run(["node", "cli/baseline-backtest.ts", "--data-dir", str(data.relative_to(ROOT)), "--origins", ",".join(map(str, origins)),
                    # The full back-test (every county row) is regenerable and large: outputs/, not the repo.
                    "--out", str(_mkdir(ROOT / "outputs/retrocasts" / case_id) / "baseline_backtest_refit.json"),
                    "--write-range-errors", str(dest / "baseline_range_errors.json")],
                   cwd=ROOT, check=True)
    print(f"refit {case_id}: range errors from origins {origins} → {(dest / 'baseline_range_errors.json').relative_to(ROOT)}")
    if (case.get("place") or {}).get("structure") in PLACE_STRUCTURES:
        place_structure_refit(case, data, origins, dest, case["place"]["structure"])


PLACE_MIN_MEAN = 10  # cities whose series averages at least this many units a year (comparable volatility)
# City series a case may be scored on: structure → (BPS measures summed, range-error file stem and type key, label).
# "1" (E-071, Houston): units in 1-unit buildings.
PLACE_STRUCTURES = {"2-4": (("units_2", "units_34"), "place_2_4", "2–4 unit"), "1": (("units_1",), "place_1", "1-unit")}


def place_2_4_pool(case: dict, last: int, measures: tuple[str, ...] = ("units_2", "units_34")) -> tuple[tuple[str, str], pl.DataFrame, pl.DataFrame]:
    """The refit pool: other cities' series (2–4 unit buildings by default; `measures` from PLACE_STRUCTURES, E-071)
    1990–last in the case's BPS region (full record, mean ≥ PLACE_MIN_MEAN), the case's own city and every sealed city
    left out; (region, series, eligible cities)."""
    from adapters.national import census_bps_place as bp
    raw = RAW_ROOT / f"bps_place_{case['id']}"
    region = bp._region(case["place"]["geoid"][:2])
    # 1990–1999 files too, so origins have full 15-year fit windows (all before the cutoff).
    if case["id"] in SEALED_ROW_FILTER:  # D-102: sealed-year files in memory, sealed places' rows dropped at parse time
        by_year, _ = region_place_rows(case["id"], region, range(1990, last + 1), cache_key=f"bps_place_{case['id']}",
                                       purpose="refit: other cities' series (range pool)" if tuple(measures) != ("units_2", "units_34") else "refit: other cities' 2–4 unit series (range pool)")
        rows = [r for y in range(1990, last + 1) for r in by_year[y]]
    else:
        early, _ = _fetch(f"bps_place_{case['id']}", [(f"https://www2.census.gov/econ/bps/Place/{region[0]}%20Region/{region[1]}{y}a.txt", f"{region[1]}{y}a.txt") for y in range(1990, 2000)])
        rows = [r for y in range(1990, last + 1) for r in bp._rows(raw / f"{region[1]}{y}a.txt")]
    # The case's own city and every sealed city stay out of the pool (their later years are outcomes). D-087: every
    # place listed in fresh_cases.json sealed_places, pre-registered or not (the seal is permanent for fits), and
    # state-wide seals (Montana from 2024) drop those state-years.
    listed = json.loads(FRESH.read_text()).get("sealed_places", []) if FRESH.exists() else []
    exclude = {case["place"]["geoid"]} | {x["geoid"] for x in [*listed, *sealed_places()] if x.get("geoid")}
    state_seals = [(x["state"], x["first_sealed_year"]) for x in listed if x.get("state")]
    rows = [r for r in rows if not any(r["state_fips"] == st and r["year"] >= y0 for st, y0 in state_seals)]
    own = {r["state_fips"] + r["bps_id"] for r in rows if r["state_fips"] + r["fips_place"] in exclude}
    df = (pl.DataFrame([{"geoid": r["state_fips"] + r["bps_id"], "state_fips": r["state_fips"], "county_name": r["place_name"], "year": r["year"],
                         "units_total": sum(r[m] for m in measures)} for r in rows])
          .group_by("geoid", "state_fips", "year").agg(pl.col("county_name").first(), pl.col("units_total").sum())
          .filter(~pl.col("geoid").is_in(list(own))))
    full = df.group_by("geoid").agg(n=pl.len(), m=pl.col("units_total").mean()).filter((pl.col("n") == last - 1990 + 1) & (pl.col("m") >= PLACE_MIN_MEAN))
    df = df.filter(pl.col("geoid").is_in(full["geoid"].to_list()))
    return region, df, full


def place_structure_refit(case: dict, data: Path, origins: list[int], dest: Path, structure: str = "2-4") -> None:
    """City range widths (D-072; E-071 for 1-unit series): back-test the chosen structure's series (2–4 unit or
    1-unit buildings) of the other cities in the case's BPS region (place files already downloaded up to the as-of
    year), every city with a full record that averages at least PLACE_MIN_MEAN units a year, the case's own city left
    out; one pool of centred log errors."""
    measures, stem, label = PLACE_STRUCTURES[structure]
    last = json.loads((data / "asof_manifest.json").read_text())["last_year"]["permits_place_annual"]
    region, df, full = place_2_4_pool(case, last, measures)
    tmp = _mkdir(ROOT / "outputs/retrocasts" / case["id"] / f"{stem}_backtest_data")
    df.write_parquet(tmp / "permits_county_annual.parquet", compression="snappy")
    for t in ("acs5_housing", "county_land_area"):
        shutil.copyfile(data / f"{t}.parquet", tmp / f"{t}.parquet")
    out = dest / f"{stem}_range_errors.json"
    subprocess.run(["node", "cli/baseline-backtest.ts", "--data-dir", str(tmp.relative_to(ROOT)), "--origins", ",".join(map(str, origins)),
                    "--geography", "place", "--out", str(tmp / "backtest.json"), "--write-range-errors", str(out)], cwd=ROOT, check=True, capture_output=True)
    j = json.loads(out.read_text())
    errs = [e for v in j["by_type"].values() for e in v["errors"]]
    errs.sort()
    # Cities actually scored: the back-test skips a state with a single eligible city (no persistence estimate).
    scored = len({r["g"] for r in json.loads((tmp / "backtest.json").read_text())["rows"]})
    j = {"description": f"Centred log errors of five-year totals of units in {label} buildings: {scored} cities of the BPS {region[0]} region scored ({full.height} eligible — full 1990–{last} record, mean ≥ {PLACE_MIN_MEAN} a year, the case's city left out — less those alone in their state), origins {', '.join(map(str, origins))}; one pool for the city's {label} baseline (D-072{'' if structure == '2-4' else ', E-071'}).",
         "cities_scored": scored, "cities_eligible": full.height, "by_type": {stem: {"errors": errs}}}
    out.write_text(json.dumps(j) + "\n")
    print(f"refit {case['id']}: city {label} range errors from {scored} cities ({len(errs)} errors) → {out.relative_to(ROOT)}")


place_2_4_refit = place_structure_refit  # former name (D-072)


def _mkdir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def _committed_unchanged(path: Path) -> bool:
    rel = str(path.relative_to(ROOT))
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", rel], cwd=ROOT, capture_output=True).returncode == 0
    return tracked and subprocess.run(["git", "diff", "--quiet", "HEAD", "--", rel], cwd=ROOT).returncode == 0


def may_load_outcomes(case_id: str) -> bool:
    """The gate for outcome data: True only once the case's prereg.json is committed, unchanged and well formed."""
    p = CASE_OUT / case_id / "prereg.json"
    if not (p.exists() and _committed_unchanged(p)):
        return False
    try:
        pre = json.loads(p.read_text())
    except json.JSONDecodeError:
        return False
    ok = all(k in pre for k in PREREG_KEYS) and pre["case_id"] == case_id and {"p10", "p50", "p90"} <= set(pre["forecast_80pct"])
    if pre.get("label") == "fresh":  # D-083: a fresh pre-registration must be able to fail, and carry its timestamp proof
        ok = ok and _fresh_inputs_ok(pre) and ots_digest(p.with_name(p.name + OTS_SUFFIX)) == hashlib.sha256(p.read_bytes()).hexdigest()
    return ok


def _fresh_inputs_ok(pre: dict) -> bool:
    """Everything the fresh rule needs, checked before any outcome is loaded (a bad rule must not surface after)."""
    if not all(k in pre for k in FRESH_PREREG_KEYS):
        return False
    rule, bench, ts = pre["pass_fail_rule"], pre["benchmarks"], pre["external_timestamp"]
    if not (isinstance(ts, dict) and ts.get("tag") == PREREG_TAG_PREFIX + str(pre.get("case_id")) and ts.get("ots_proof") == "prereg.json" + OTS_SUFFIX):
        return False
    keys = ("abs_log_error_max", "pit_range", "interval_score_80_better_than", "interval_score_80_better_than_distribution")
    if not (isinstance(rule, dict) and isinstance(bench, dict) and all(k in rule for k in keys)):
        return False
    points, dists = rule["interval_score_80_better_than"], rule["interval_score_80_better_than_distribution"]
    return (bool(dists) and set(points) | set(dists) <= set(bench)
            and all(isinstance(bench[k], dict) and isinstance(bench[k].get("value"), (int, float)) for k in points)
            and all(isinstance(bench[k], dict) and isinstance(bench[k].get("quantiles"), dict)
                    and all(isinstance(bench[k]["quantiles"].get(x), (int, float)) for x in ("p10", "p90")) for k in dists))


def freeze_tag_of(commit: str, root: Path | None = None) -> str | None:
    """The annotated tag named model-freeze-* that points at `commit`, if any (lightweight tags and model-freeze-candidate-*
    tags do not count: a candidate is not a freeze, D-229; D-234 bug fix: a candidate on the same commit was picked up)."""
    out = subprocess.run(["git", "for-each-ref", f"refs/tags/{FREEZE_TAG_PREFIX}*", "--format=%(objecttype) %(*objectname) %(refname:short)"],
                         cwd=root or ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    full = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}"], cwd=root or ROOT, capture_output=True, text=True).stdout.strip()
    for line in out:
        parts = line.split()
        if len(parts) == 3 and parts[0] == "tag" and full and parts[1] == full and not parts[2].startswith(FREEZE_CANDIDATE_PREFIX):
            return parts[2]
    return None


def require_freeze(commit: str, root: Path | None = None) -> str:
    tag = freeze_tag_of(commit, root)
    if not tag:
        raise SystemExit(f"fresh case: code commit {commit[:8]} is not the commit of an annotated {FREEZE_TAG_PREFIX}* tag (D-083); "
                         "fresh cases are pre-registered and scored only from the frozen model")
    return tag


# --- Proper scores from the saved quantiles (D-083) -------------------------------------------------------------
def interval_score(q: dict, y: float, alpha: float = ALPHA) -> float:
    """Interval score of the central (1 − alpha) range [p10, p90] (Gneiting & Raftery 2007); lower is better."""
    lo, hi = q["p10"], q["p90"]
    return (hi - lo) + (2 / alpha) * max(0.0, lo - y) + (2 / alpha) * max(0.0, y - hi)


def point_interval_score(x: float, y: float, alpha: float = ALPHA) -> float:
    """A point forecast scored as a zero-width 80% range."""
    return interval_score({"p10": x, "p90": x}, y, alpha)


def pinball(q: dict, y: float) -> dict:
    """Pinball (quantile) loss at p10, p50, p90 and their mean; lower is better."""
    out = {}
    for k, tau in (("p10", 0.1), ("p50", 0.5), ("p90", 0.9)):
        out[k] = (y - q[k]) * tau if y >= q[k] else (q[k] - y) * (1 - tau)
    out["mean"] = sum(out.values()) / 3
    return {k: round(v, 3) for k, v in out.items()}


def pit(q: dict, y: float) -> float:
    """Percentile of the actual in the forecast, from the three saved quantiles: piecewise linear in log(x + 1)
    against the normal quantile scale (z = −1.28, 0, +1.28 at p10, p50, p90), extended linearly beyond the range
    (a split log-normal); PIT = Φ(z)."""
    lx = [math.log(q[k] + 1) for k in ("p10", "p50", "p90")]
    ly = math.log(y + 1)
    if ly <= lx[1]:
        z = -Z90 * (lx[1] - ly) / (lx[1] - lx[0]) if lx[1] > lx[0] else (-math.inf if ly < lx[1] else 0.0)
    else:
        z = Z90 * (ly - lx[1]) / (lx[2] - lx[1]) if lx[2] > lx[1] else math.inf
    return 0.5 * math.erfc(-z / math.sqrt(2))


def proper_scores(q: dict, y: float) -> dict:
    return {"interval_score_80": round(interval_score(q, y), 3), "pinball": pinball(q, y), "pit": round(pit(q, y), 3),
            "width_ratio_p90_p10": round(q["p90"] / q["p10"], 3) if q["p10"] > 0 else None,
            "log_error": round(math.log((y + 1) / (q["p50"] + 1)), 4),
            "pit_method": "three saved quantiles, piecewise linear in log(x + 1) on the normal-quantile scale, extended beyond p10/p90 (split log-normal)"}


def apply_fresh_rule(rule: dict, q: dict, benchmarks: dict, y: float) -> dict:
    """The D-083 rule: every condition must hold for a pass. (1) |log error of the median| within the limit; (2) the
    80% interval score strictly below each simple point benchmark's (scored as a zero-width range); (3) PIT inside the
    range; (4, amendment 2026-10-16) the 80% interval score strictly below that of the full no-reform baseline
    forecast range on the same quantity (its saved p10/p90), so a wide range cannot pass while the reform layer adds no skill."""
    s = proper_scores(q, y)
    points, dists = rule["interval_score_80_better_than"], rule.get("interval_score_80_better_than_distribution")
    if not dists:
        raise SystemExit("the fresh rule must name the no-reform baseline distribution it is scored against (D-083 amendment)")
    bench = {k: round(point_interval_score(b["value"], y), 3) for k, b in benchmarks.items() if k in points}
    dist = {k: round(interval_score(b["quantiles"], y), 3) for k, b in benchmarks.items() if k in dists and isinstance(b.get("quantiles"), dict)}
    missing = (set(points) - set(bench)) | (set(dists) - set(dist))
    if missing:
        raise SystemExit(f"benchmarks missing from the pre-registration: {sorted(missing)}")
    checks = {
        "abs_log_error_at_most": abs(s["log_error"]) <= rule["abs_log_error_max"],
        "interval_score_beats_both_benchmarks": all(s["interval_score_80"] < v for v in bench.values()),
        "pit_inside": rule["pit_range"][0] <= s["pit"] <= rule["pit_range"][1],
        "interval_score_beats_no_reform_distribution": all(s["interval_score_80"] < v for v in dist.values()),
    }
    return {**s, "benchmark_interval_scores_80": bench, "distribution_benchmark_interval_scores_80": dist, "checks": checks,
            "verdict": "pass" if all(checks.values()) else "fail"}


def last5_average(case: dict, data: Path, years: int) -> dict:
    """Simple benchmark: the pooled average of the last five as-of years × the number of forecast years, on the case's
    city series (PLACE_STRUCTURES: 2–4 unit or 1-unit buildings)."""
    structure = (case.get("place") or {}).get("structure")
    if structure not in PLACE_STRUCTURES:
        raise SystemExit(f"{case['id']}: the last-5-year benchmark is defined for city structure cases ({', '.join(PLACE_STRUCTURES)}); define it in the case file first")
    measures, _, label = PLACE_STRUCTURES[structure]
    last = json.loads((data / "asof_manifest.json").read_text())["last_year"]["permits_place_annual"]
    df = pl.read_parquet(data / "permits_place_annual.parquet").filter(pl.col("year").is_between(last - 4, last))
    if "geoid" in df.columns:
        df = df.filter(pl.col("geoid") == case["place"]["geoid"])
    if df["year"].n_unique() != 5:
        raise SystemExit(f"{case['id']}: the as-of place table lacks some of {last - 4}–{last}")
    per_year = df.group_by("year").agg(pl.sum_horizontal([pl.col(m).fill_null(0) for m in measures]).sum().alias("u"))["u"].mean()
    return {"value": round(per_year * years, 1), "what": f"mean units in {label} buildings {last - 4}–{last} (as-of data) × {years} forecast years"}


DIRECTIONAL = ("directional: a city scored on {y0}–{y1}, a sub-window of its five-year forecast; the ranges are calibrated "
               "to five-year totals, not to totals over these years, so the score shows direction and rough size only (D-102)")


def directional_label(forecast: dict) -> dict:
    """{"score_label": …} for a place forecast scored on a sub-window (D-102); {} otherwise."""
    if forecast.get("geography") == "place" and forecast.get("years"):
        y0, y1 = forecast["years"]
        return {"score_label": DIRECTIONAL.format(y0=y0, y1=y1)}
    return {}


def split_quantiles(q: dict) -> dict:
    """E-108 (D-146): the registered range as before (forecast_80pct, without the nested quantiles) and, when the run
    saved them, the full quantiles p05-p95 beside it (forecast_quantiles), so 50% coverage is measurable at scoring."""
    return {"forecast_80pct": {k: v for k, v in q.items() if k != "quantiles"}, **({"forecast_quantiles": q["quantiles"]} if "quantiles" in q else {})}


def _case_sha(case_id: str) -> str:
    return hashlib.sha256((CASES / f"{case_id}.json").read_bytes()).hexdigest()[:16]


def extract(run: dict, forecast: dict) -> dict:
    """The pre-registered quantity from a run: geography state|place, measure baseline|increment|with_reform|adu_gross;
    with `years` [y0, y1], the state total over those years (run with --score-years), or for a place (D-102) its
    2–4 unit total over those years, labelled directional (with_reform_2_4 or baseline_2_4); geography county_weights
    (D-101): gross ADUs over those years in towns, as weighted shares of their counties (run with --score-weights)."""
    geo, measure, scen = forecast["geography"], forecast["measure"], forecast.get("scenario")
    if geo == "county_weights" or forecast.get("weights"):  # D-101: towns as weighted shares of their counties
        sy = run.get("score_years")
        w = (sy or {}).get("scenarios", {}).get("adu_benchmark", {}).get("adu_permits_gross_weighted")
        if geo != "county_weights" or measure != "adu_gross" or scen != "adu_benchmark" or not forecast.get("weights"):
            raise SystemExit("county_weights: geography county_weights, measure adu_gross, scenario adu_benchmark and weights go together")
        if not sy or sy["years"] != forecast["years"] or not w:
            raise SystemExit("county_weights: the run must use --score-years and --score-weights for the forecast")
        if {k: float(v) for k, v in w["weights"].items()} != {k: float(v) for k, v in forecast["weights"].items()}:
            raise SystemExit(f"county_weights: run weights {w['weights']} differ from the case's {forecast['weights']}")
        return {k: w[k] for k in ("p10", "p50", "p90", "quantiles") if k in w}  # quantiles: E-108, runs since D-146
    if forecast.get("years") and geo == "place":  # D-102: a city scored on a sub-window of its forecast (directional)
        sy = ((run.get("place") or {}).get("structure_2_4") or {}).get("score_years")
        if not sy or sy["years"] != forecast["years"]:
            raise SystemExit(f"scoring years {forecast['years']} for a place: the run must use --place-structure 2-4 and --score-years for them")
        if sy.get("label") != "directional":
            raise SystemExit("place scoring years: the run's sub-window figures must carry the 'directional' label")
        key = {"with_reform_2_4": "with_reform_total", "baseline_2_4": "baseline"}.get(measure)
        if key is None:
            raise SystemExit(f"place scoring years: measure {measure!r} not available (with_reform_2_4, baseline_2_4)")
        return sy[key]
    if forecast.get("years"):
        sy = run.get("score_years")
        if geo != "state" or not sy or sy["years"] != forecast["years"]:
            raise SystemExit(f"scoring years {forecast['years']}: state or place geography only, and the run must use --score-years for them")
        if measure == "baseline":
            return sy["baseline"]
        # E-054 removed the double count, so the all-types total (benchmark + other types) may be scored on adu_gross.
        if (measure == "adu_gross" and scen not in ("adu_benchmark", "adu_all_types")) or (measure == "adu_gross_before_absorption" and scen != "adu_benchmark"):
            raise SystemExit(f"{measure} is not defined for {scen}")
        key = {"increment": "increment_net", "adu_gross": "adu_permits_gross", "adu_gross_before_absorption": "adu_permits_gross_before_absorption"}.get(measure)
        if key is None or scen not in sy["scenarios"]:
            raise SystemExit(f"scoring years: measure {measure!r} / scenario {scen!r} not available (baseline, increment, adu_gross, adu_gross_before_absorption)")
        return sy["scenarios"][scen][key]
    if measure == "adu_gross":
        raise SystemExit("adu_gross needs scoring years")
    if geo == "place":
        p = run["place"]
        if measure == "with_reform_2_4":
            if "structure_2_4" not in p:
                raise SystemExit("with_reform_2_4 needs a run with --place-structure 2-4")
            return p["structure_2_4"]["with_reform_five_year_total"]
        if measure in ("with_reform_1", "baseline_1"):  # E-071: city 1-unit series with the lot-size scenario
            if "structure_1" not in p:
                raise SystemExit(f"{measure} needs a run with --place-structure 1")
            return p["structure_1"]["with_reform_five_year_total" if measure == "with_reform_1" else "baseline_five_year_total"]
        return p["baseline"]["five_year_total"] if measure == "baseline" else p["scenarios"][scen][
            "increment_vs_baseline_five_year" if measure == "increment" else "with_reform_five_year_total"]
    if measure == "baseline":
        return run["baseline"]["five_year_total"]
    s = next(x for x in run["scenarios"] if x["scenario"] == scen)
    if measure == "increment":
        return s["increment_vs_baseline"]["five_year_total"]
    raise SystemExit("with_reform at state level: use the place geography or score baseline and increment separately")


# Everything a forecast depends on that lives in the repo: model and run code, data adapters, assumptions, validation
# files the run reads, the case, and the lockfiles.
PREREG_CLEAN = ["model", "cli", "adapters", "pipeline", "assumptions", "validation", "package.json", "package-lock.json", "pyproject.toml", "uv.lock"]


PERMIT_TRUTH_LOADER = "pipeline.retrocast_outcomes:city_permit_truth"


def permit_truth_plan(case: dict) -> dict:
    """D-107: an ADU or conversion-sensitive place case is scored on the city's permit-level truth where a usable
    source exists (pipeline.city_permits.truth_for_case). Such a case must name the permit-truth loader as its outcome,
    or give `outcome.permit_truth_waiver` (a reason, recorded in the pre-registration)."""
    from pipeline.city_permits import truth_for_case
    truth = truth_for_case(case)
    if not truth:
        return {"source": None, "why": "not an ADU or conversion-sensitive place case, or no usable city permit source (D-107)"}
    waiver = (case.get("outcome") or {}).get("permit_truth_waiver")
    if case["outcome"]["loader"] != PERMIT_TRUTH_LOADER and not waiver:
        raise SystemExit(f"{case['id']}: permit-level truth exists ({truth['source']}); set outcome.loader to {PERMIT_TRUTH_LOADER} "
                         "(BPS beside it through outcome.bps_loader) or give outcome.permit_truth_waiver (D-107)")
    return {**truth, "role": "primary" if not waiver else "not used", **({"waiver": waiver} if waiver else {})}


def prereg(case_id: str) -> None:
    case = load_case(case_id)
    if case["label"] == "smoke":
        raise SystemExit(f"{case_id}: smoke cases check the harness and are never pre-registered")
    dest = CASE_OUT / case_id
    out_path = dest / "prereg.json"
    if out_path.exists() or _git("log", "--all", "--format=%H", "--", str(out_path.relative_to(ROOT))):
        raise SystemExit(f"{out_path.relative_to(ROOT)} exists or existed: a case is pre-registered once")
    dirty = _git("status", "--porcelain", "--", *PREREG_CLEAN)
    if dirty:
        raise SystemExit("commit code, assumption, validation and case changes before pre-registering:\n" + dirty)
    fresh = None
    if case["label"] == "fresh":
        fc = json.loads(FRESH.read_text())
        entry = next((c for c in fc["cases"] if c["id"] == case_id), None)
        if not entry or "exposure" not in entry:
            raise SystemExit(f"{case_id}: fresh_cases.json needs this case with its exposure table (D-083)")
        fresh = {"pass_fail_rule": fc["pass_fail_rule"], "freeze_tag": require_freeze(_git("rev-parse", "HEAD")), "exposure": entry["exposure"],
                 "external_timestamp": {
                     "route": "D-083 amendment (2026-10-16): an annotated tag on the commit of this file (signed when a key is configured) "
                              "and an OpenTimestamps proof of this file's SHA-256; no public deposit before release",
                     "tag": PREREG_TAG_PREFIX + case_id, "ots_proof": "prereg.json" + OTS_SUFFIX, "record": TIMESTAMP_RECORD,
                     "created_by": f"uv run python -m pipeline.retrocast timestamp {case_id} (after this file is committed and pushed)"}}
    _check_overlay(case_id)  # version and baseline-settings checks, again after any edit since the refit
    permit_truth = permit_truth_plan(case)  # D-107: before the model runs, so a case on the wrong outcome refuses early
    data = ASOF_ROOT / case_id
    man = json.loads((data / "asof_manifest.json").read_text())
    if fresh:  # D-270: the protocol v2 registration (P7 section 11), checked before the model runs
        from pipeline.prereg_fresh import v2_fields, v2_problems
        fresh["registration_v2"] = v2_fields(case, man["tables"], dt.datetime.now(dt.timezone.utc).date().isoformat(), fresh["freeze_tag"])
        errs = v2_problems(fresh["registration_v2"], case_id)
        if errs:
            raise SystemExit(f"{case_id}: protocol v2 registration check fails: {'; '.join(errs)}")
    run_dir = ROOT / "outputs/retrocasts" / case_id
    cmd = run_command(case, data, run_dir, dest)

    def run_model(extra: list[str], out: Path) -> dict:
        out.mkdir(parents=True, exist_ok=True)
        c = [*cmd, *extra]
        c[c.index("--out-dir") + 1] = str(out.relative_to(ROOT))
        p = subprocess.run(c, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):  # 2 = napkin check outside its band (reported, not fatal)
            raise SystemExit(f"as-of run failed:\n{p.stderr or p.stdout}")
        r = json.loads((out / f"run_{case['state']}.json").read_text())
        refuse_override(r, "pre-registered")  # D-252: production settings only
        return r

    run = run_model([], run_dir)
    def key(f: dict) -> str:
        return "_".join(str(x) for x in (f["measure"], f.get("scenario"), f.get("geography"), *(f.get("years") or [])) if x)
    keys = [key(f) for f in case.get("report_also", [])]
    if len(set(keys)) != len(keys):
        raise SystemExit(f"{case_id}: report_also entries must differ ({keys})")
    also_q = {k: extract(run, f) for k, f in zip(keys, case.get("report_also", []))}
    also = {k: split_quantiles(v)["forecast_80pct"] for k, v in also_q.items()}  # E-108: same form as before, quantiles beside
    also_quantiles = {k: v["quantiles"] for k, v in also_q.items() if "quantiles" in v}
    diagnostic = None
    if case.get("diagnostic_overlay"):
        raise SystemExit(f"{case_id}: a diagnostic overlay overrides production settings; from D-252 a pre-registration runs on production settings only")
    if fresh:
        f = case["forecast"]
        if f.get("years"):
            raise SystemExit(f"{case_id}: fresh benchmarks are defined for the full forecast window; scoring years need their own benchmark definition first")
        base_q = (run["place"]["structure_2_4"]["baseline_five_year_total"] if f.get("measure") == "with_reform_2_4"
                  else run["place"]["structure_1"]["baseline_five_year_total"] if f.get("measure") == "with_reform_1"
                  else extract(run, {**f, "measure": "baseline"}))
        fresh["benchmarks"] = {"no_reform_baseline_median": {"value": base_q["p50"], "what": "the model's no-reform baseline median, same quantity", "quantiles": base_q},
                               "last5_average_x_years": last5_average(case, data, len(run["forecast_years"])),
                               "no_reform_baseline_distribution": {"quantiles": base_q, "what": "the model's full no-reform baseline 80% range (p10–p90), same quantity and draws, scored as a range"}}
    result = {
        **({"disclosure": case["disclosure"]} if case.get("disclosure") else {}),
        **(fresh or {}),
        **({"headline_score": case["headline_score"]} if case.get("headline_score") else {}),
        "case_id": case_id, "label": case["label"], "settings_status": run["reproduce"]["settings"]["status"], "reform": case["reform"], "reform_date": case["reform_date"], "as_of_date": case["as_of_date"],
        **directional_label(case["forecast"]),
        **({"place_counties": {k: case["place"][k] for k in ("primary_county", "other_counties", "primary_county_home_share", "primary_county_share_source")}}
           if (case.get("place") or {}).get("primary_county") else {}),
        "forecast_quantity": case["forecast"], "forecast_years": run["forecast_years"], **split_quantiles(extract(run, case["forecast"])),
        "permit_level_truth": permit_truth,
        "reported_not_scored": also, **({"reported_not_scored_quantiles": also_quantiles} if also_quantiles else {}), "scoring_rule": case["scoring_rule"], "run_id": run["run_id"],
        **({"diagnostic_not_scored": diagnostic} if diagnostic else {}), "reproduce": f"uv run python -m pipeline.retrocast build {case_id} && " + " ".join(cmd),
        "napkin_check": run["napkin_check"]["ok"], "as_of_not_real_time": run["as_of"]["tables_not_real_time"], "fits_used_as_is": run["as_of"]["fits_used_as_is"],
        "input_tables_sha256": {k: t["sha256"] for k, t in man["tables"].items()},
        "code_commit": _git("rev-parse", "HEAD"), "case_file_sha256": _case_sha(case_id),
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "next": "commit and push this file; only then may `python -m pipeline.retrocast score` load outcomes",
    }
    out_path.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(result, indent=1, ensure_ascii=False))


# --- External timestamp of a pre-registration (D-083 amendment, 2026-10-16) ------------------------------------
OTS_TIMEOUT = 180  # seconds per client call (uvx may fetch the client; upgrade asks the calendars)


def _run(cmd: list[str], cwd: Path, timeout: float | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def _ots(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    """The only call to the OpenTimestamps client (tests replace it: no network in tests, R17). `stamp` and `upgrade`
    send the file's SHA-256 digest (never the file) to the public calendar servers."""
    try:
        return _run([*OTS_CMD, *args], cwd, timeout=OTS_TIMEOUT)
    except FileNotFoundError as e:
        return subprocess.CompletedProcess([*OTS_CMD, *args], 127, "", f"OpenTimestamps client not runnable: {e}")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess([*OTS_CMD, *args], 124, "", f"OpenTimestamps client timed out after {OTS_TIMEOUT} s")


def ots_digest(ots_path: Path) -> str | None:
    """The SHA-256 digest a detached .ots proof commits to, read from its header without the client (None if the
    file is missing or not a SHA-256 OpenTimestamps proof)."""
    if not ots_path.exists():
        return None
    b = ots_path.read_bytes()
    n = len(OTS_MAGIC)
    if b[:n] != OTS_MAGIC or b[n:n + 2] != b"\x01\x08" or len(b) < n + 34:
        return None
    return b[n + 2:n + 34].hex()


def signing_key_configured(root: Path | None = None) -> bool:
    """True when git has a signing key (user.signingkey; gpg, ssh or x509 by gpg.format). Read only: never set here."""
    return bool(_run(["git", "config", "--get", "user.signingkey"], root or ROOT).stdout.strip())


def tag_state(tag: str, root: Path | None = None) -> dict:
    """Whether the tag exists, is annotated, which commit it names, whether it carries a signature and whether that
    signature verifies with this machine's keys (git verify-tag)."""
    root = root or ROOT
    kind = _run(["git", "cat-file", "-t", f"refs/tags/{tag}"], root).stdout.strip()
    if not kind:
        return {"tag": tag, "exists": False}
    commit = _run(["git", "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}"], root).stdout.strip()
    body = _run(["git", "cat-file", "tag", f"refs/tags/{tag}"], root).stdout if kind == "tag" else ""
    signed = any(m in body for m in ("-----BEGIN PGP SIGNATURE-----", "-----BEGIN SSH SIGNATURE-----", "-----BEGIN SIGNED MESSAGE-----"))
    if kind == "tag":  # the signature block git appends after the message, not text inside the message
        sig = _run(["git", "for-each-ref", f"refs/tags/{tag}", "--format=%(contents:signature)"], root)
        if sig.returncode == 0:
            signed = bool(sig.stdout.strip())
    out = {"tag": tag, "exists": True, "annotated": kind == "tag", "commit": commit, "signature": "signed" if signed else "unsigned"}
    if signed:
        v = _run(["git", "verify-tag", f"refs/tags/{tag}"], root)
        out["signature_verifies"] = v.returncode == 0
        out["verify_output"] = (v.stderr or v.stdout).strip()[-400:]
    else:
        out["signature_verifies"] = None
    return out


def ots_state(target: Path, upgrade: bool = False) -> dict:
    """State of target's OpenTimestamps proof (target + '.ots'): missing, mismatch (the proof commits to another
    digest), verified (a Bitcoin block attests it), bitcoin_attested_unchecked (a Bitcoin attestation is present but
    no Bitcoin node was reachable to check it; the manual check is recorded), pending (only calendar promises yet;
    Bitcoin confirmation takes hours) or client_unavailable. With upgrade=True a temporary copy is upgraded from the
    calendars first; the committed proof is never rewritten here."""
    import tempfile
    proof = target.with_name(target.name + OTS_SUFFIX)
    sha = hashlib.sha256(target.read_bytes()).hexdigest()
    out = {"proof": proof.name, "target_sha256": sha}
    digest = ots_digest(proof)
    if not proof.exists():
        return {**out, "status": "missing"}
    if digest != sha:
        return {**out, "proof_digest": digest, "status": "mismatch"}
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        shutil.copy2(target, t / target.name)
        shutil.copy2(proof, t / proof.name)
        if upgrade:
            u = _ots("upgrade", proof.name, cwd=t)
            out["upgrade_output"] = (u.stderr + u.stdout).strip()[-400:]
        v = _ots("verify", proof.name, cwd=t)
        info = _ots("info", proof.name, cwd=t)
    text = v.stderr + v.stdout
    out["verify_output"] = text.strip()[-600:]
    if info.returncode != 0 or v.returncode in (124, 127):  # nothing was checked: never reported as pending
        out["info_output"] = (info.stderr + info.stdout).strip()[-400:]
        return {**out, "proof_digest": digest, "status": "client_unavailable"}
    if v.returncode == 0 and "Success! Bitcoin block" in text:
        status = "verified"
    elif "BitcoinBlockHeaderAttestation" in info.stdout:
        status = "bitcoin_attested_unchecked"
    else:
        status = "pending"
    return {**out, "proof_digest": digest, "status": status}


def _ots_commands(case_id: str, rel_proof: str) -> dict:
    client = " ".join(OTS_CMD)
    return {"upgrade_and_verify": f"uv run python -m pipeline.retrocast timestamp-verify {case_id}",
            "upgrade": f"{client} upgrade {rel_proof}", "verify": f"{client} verify {rel_proof}", "info": f"{client} info {rel_proof}"}


def _prereg_pushed_commit(case_id: str) -> tuple[Path, str]:
    """prereg.json, committed unchanged, and the commit that last touched it, which must be on a remote branch."""
    p = CASE_OUT / case_id / "prereg.json"
    if not (p.exists() and _committed_unchanged(p)):
        raise SystemExit(f"{case_id}: prereg.json must be committed and unchanged before it is timestamped")
    commit = _git("log", "-1", "--format=%H", "--", str(p.relative_to(ROOT)))
    if not _git("branch", "-r", "--contains", commit):
        raise SystemExit(f"{case_id}: push the pre-registration commit {commit[:8]} before timestamping it")
    return p, commit


def timestamp(case_id: str, remote: str = "origin") -> None:
    """After prereg.json is committed and pushed: (1) an annotated tag prereg/<case> on that commit — signed with
    `git tag -s` when a signing key is configured, otherwise unsigned with a warning, recorded as such — pushed to
    the remote; (2) prereg.json.ots, an OpenTimestamps proof of prereg.json's SHA-256 (pending until a Bitcoin
    block confirms it; upgrade later with `timestamp-verify`); (3) prereg_timestamp.json, the record. Re-running
    after a failure reuses a tag already on the right commit and an existing proof that matches."""
    p, commit = _prereg_pushed_commit(case_id)
    sha = hashlib.sha256(p.read_bytes()).hexdigest()
    tag = PREREG_TAG_PREFIX + case_id
    st = tag_state(tag)
    if st["exists"] and not (st["annotated"] and st["commit"] == commit):
        raise SystemExit(f"{tag} exists but is not an annotated tag on the pre-registration commit {commit[:8]}; resolve by hand")
    if not st["exists"]:
        signed = signing_key_configured()
        msg = f"Pre-registration {case_id}\n\nprereg.json sha256 {sha}\nprereg commit {commit}\nD-083 (external timestamp)\n"
        r = _run(["git", "tag", *(["-s"] if signed else ["-a", "--no-sign"]), "-m", msg, tag, commit], ROOT)
        if r.returncode != 0:
            raise SystemExit(f"git tag failed: {r.stderr.strip()}")
        if not signed:
            print(f"WARNING: no signing key configured (git config user.signingkey); {tag} is an UNSIGNED annotated tag "
                  "and is recorded as unsigned", file=sys.stderr)
        st = tag_state(tag)
    push = _run(["git", "push", remote, f"refs/tags/{tag}"], ROOT)
    if push.returncode != 0:
        raise SystemExit(f"pushing {tag} to {remote} failed: {push.stderr.strip()}")
    proof = p.with_name(p.name + OTS_SUFFIX)
    if proof.exists():
        if ots_digest(proof) != sha:
            raise SystemExit(f"{proof.relative_to(ROOT)} exists but does not commit to prereg.json's SHA-256; resolve by hand")
    else:
        s = _ots("stamp", p.name, cwd=p.parent)
        if s.returncode != 0 or ots_digest(proof) != sha:
            raise SystemExit(f"ots stamp failed (the tag {tag} is in place; re-run this command):\n{(s.stderr or s.stdout).strip()}")
    rel_proof = str(proof.relative_to(ROOT))
    rec_path = p.parent / TIMESTAMP_RECORD
    if rec_path.exists():
        old = json.loads(rec_path.read_text())
        if old.get("prereg_sha256") == sha and old.get("prereg_commit") == commit and old.get("tag", {}).get("name") == tag:
            print(f"{rec_path.relative_to(ROOT)} already records this tag and proof; left unchanged")
            return
        raise SystemExit(f"{rec_path.relative_to(ROOT)} exists for another tag, commit or digest; resolve by hand")
    record = {
        "case_id": case_id, "decision": "D-083 amendment (2026-10-16)", "prereg_file": str(p.relative_to(ROOT)), "prereg_sha256": sha,
        "prereg_commit": commit,
        "tag": {"name": tag, "signature": st["signature"], "signature_verifies": st["signature_verifies"], "commit": st["commit"],
                "tag_object": _git("rev-parse", f"refs/tags/{tag}"), "pushed_to": remote},
        "ots": {"proof": rel_proof, "client": OTS_CLIENT, "status_at_creation": "pending",
                "sent": "only the SHA-256 digest of prereg.json, to the public OpenTimestamps calendar servers", **_ots_commands(case_id, rel_proof)},
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "next": f"commit and push {rel_proof} and this record; after a few hours run `uv run python -m pipeline.retrocast timestamp-verify {case_id}` "
                "and commit the upgraded proof",
    }
    rec_path.write_text(json.dumps(record, indent=1) + "\n")
    print(json.dumps(record, indent=1))


def timestamp_verify(case_id: str) -> None:
    """Later: upgrade prereg.json.ots in place from the calendars (adds the Bitcoin path once confirmed) and verify
    it; also reports the tag's signature. Commit the upgraded proof afterwards."""
    p = CASE_OUT / case_id / "prereg.json"
    proof = p.with_name(p.name + OTS_SUFFIX)
    if ots_digest(proof) != hashlib.sha256(p.read_bytes()).hexdigest():
        raise SystemExit(f"{case_id}: {proof.name} is missing or does not commit to prereg.json's SHA-256")
    bak = proof.with_name(proof.name + ".bak")
    had_bak = bak.exists()
    u = _ots("upgrade", proof.name, cwd=p.parent)
    if bak.exists() and not had_bak and ots_digest(proof) == ots_digest(bak):
        bak.unlink()  # the client's backup of the pre-upgrade proof; the old version stays in git history
    print((u.stderr + u.stdout).strip())
    st = ots_state(p)
    rec_path = p.with_name(TIMESTAMP_RECORD)
    if rec_path.exists():  # D-229: the upgrade step is recorded beside the creation-time 'pending'
        rec = json.loads(rec_path.read_text())
        rec.setdefault("ots", {})["upgrade"] = {"status": st["status"], "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        rec_path.write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps({"tag": tag_state(PREREG_TAG_PREFIX + case_id), "ots": st}, indent=1))
    if st["status"] in UPGRADED_OTS:
        print(f"commit and push {proof.name} and {TIMESTAMP_RECORD} before scoring")
    else:
        print(f"still {st['status']}: scoring refuses until the upgraded proof is committed and pushed (retry later)")


def timestamp_check(case_id: str, prereg_commit: str, required: bool) -> dict | None:
    """Recorded in score.json. For a fresh case (required) the tag must name the pre-registration commit and the
    proof must exist, commit to prereg.json's digest, and have been upgraded to a Bitcoin attestation (D-229: the
    committed proof itself, not a temporary upgrade; a pending proof is refused); an unsigned tag is allowed and recorded."""
    p = CASE_OUT / case_id / "prereg.json"
    proof = p.with_name(p.name + OTS_SUFFIX)
    tag = PREREG_TAG_PREFIX + case_id
    if not required and not proof.exists() and not tag_state(tag)["exists"]:
        return None
    st, ots = tag_state(tag), ots_state(p, upgrade=True)
    if required:
        if not (st["exists"] and st.get("annotated") and st.get("commit") == prereg_commit):
            raise SystemExit(f"{case_id}: fresh case needs the annotated tag {tag} on the pre-registration commit {prereg_commit[:8]} "
                             f"(run `uv run python -m pipeline.retrocast timestamp {case_id}`)")
        if ots["status"] in ("missing", "mismatch"):
            raise SystemExit(f"{case_id}: fresh case needs {proof.name} committing to prereg.json's SHA-256 (status: {ots['status']})")
        committed = ots_state(p)  # the proof as committed, without a temporary upgrade (D-229)
        if committed["status"] == "client_unavailable":
            raise SystemExit(f"{case_id}: the OpenTimestamps client could not check {proof.name}; install or reach it and retry (nothing was scored)")
        if committed["status"] not in UPGRADED_OTS:
            raise SystemExit(f"{case_id}: {proof.name} is {committed['status']} as committed: run `uv run python -m pipeline.retrocast "
                             f"timestamp-verify {case_id}`, commit and push the upgraded proof, then score (D-229: a pending proof is not final)")
        ots["committed_status"] = committed["status"]
        ots["committed_status_note"] = ("a Bitcoin block attests the proof, checked against a Bitcoin node" if committed["status"] == "verified" else
                                        "the committed proof carries a Bitcoin block attestation; no Bitcoin node was reachable to check it (accepted, D-229)")
        if not _committed_unchanged(proof):
            raise SystemExit(f"{case_id}: commit {proof.relative_to(ROOT)} (unchanged since) before scoring")
        pc = _git("log", "-1", "--format=%H", "--", str(proof.relative_to(ROOT)))
        if not _git("branch", "-r", "--contains", pc):
            raise SystemExit(f"{case_id}: push the commit {pc[:8]} holding {proof.name} before scoring")
        ots["committed_in"] = pc
    if st.get("signature") == "signed" and st.get("signature_verifies") is False:
        print(f"WARNING: {tag} is signed but its signature does not verify with this machine's keys (recorded)", file=sys.stderr)
    return {"tag": st, "ots": ots}


def score(case_id: str) -> None:
    case = load_case(case_id)
    if case["label"] == "smoke":
        raise SystemExit(f"{case_id}: smoke cases are never scored")
    dest = CASE_OUT / case_id
    pre_path, score_path = dest / "prereg.json", dest / "score.json"
    if not may_load_outcomes(case_id):
        raise SystemExit(f"{case_id}: prereg.json must be well formed, committed and unchanged before any outcome is loaded")
    if score_path.exists() or _git("log", "--all", "--format=%H", "--", str(score_path.relative_to(ROOT))):
        raise SystemExit(f"{case_id}: already scored (a case is scored once)")
    pre = json.loads(pre_path.read_text())
    if pre["case_file_sha256"] != _case_sha(case_id):
        raise SystemExit(f"{case_id}: the case file changed after pre-registration")
    if subprocess.run(["git", "merge-base", "--is-ancestor", pre["code_commit"], "HEAD"], cwd=ROOT).returncode != 0:
        raise SystemExit(f"{case_id}: the pre-registration's code commit {pre['code_commit'][:8]} is not in this history")
    is_fresh = case["label"] == "fresh" or pre.get("label") == "fresh"
    if is_fresh:
        require_freeze(pre["code_commit"])  # D-083: only a pre-registration made from the frozen model is scored
    rel = str(pre_path.relative_to(ROOT))
    commit = _git("log", "-1", "--format=%H", "--", rel)
    remotes = _git("branch", "-r", "--contains", commit)
    if not remotes:
        raise SystemExit(f"{case_id}: push the pre-registration commit {commit[:8]} before scoring (the remote copy is the timestamp)")
    ext = timestamp_check(case_id, commit, required=is_fresh)  # before any outcome is loaded
    if pre.get("settings_status") != "production":  # D-252: only production-settings forecasts are scored (before any outcome loads)
        raise SystemExit(f"{case_id}: the pre-registration's settings are {pre.get('settings_status') or 'not recorded (before D-252)'!r}; only production settings are scored (D-252)")
    mod, fn = case["outcome"]["loader"].split(":")
    loaded = getattr(importlib.import_module(mod), fn)(case)  # the loader calls may_load_outcomes itself, too
    actual, outcome_notes = (loaded["value"], {k: v for k, v in loaded.items() if k != "value"}) if isinstance(loaded, dict) else (loaded, {})
    f = pre["forecast_80pct"]
    res = {"case_id": case_id, "label": case["label"], **directional_label(case["forecast"]), "actual": actual, "outcome_notes": outcome_notes, "forecast_80pct": f, "inside_80pct": f["p10"] <= actual <= f["p90"],
           "log_error": round(math.log((actual + 1) / (f["p50"] + 1)), 4),
           "proper_scores": proper_scores(f, actual),
           # E-108 (D-146): 50% coverage from the registered quantiles, when the pre-registration saved them.
           **({"forecast_quantiles": pre["forecast_quantiles"], "inside_50pct": pre["forecast_quantiles"]["p25"] <= actual <= pre["forecast_quantiles"]["p75"]}
              if isinstance(pre.get("forecast_quantiles"), dict) else {}),
           # D-101: a no-reform comparator the case pre-registered and the loader supplies, scored as a zero-width range.
           **({"no_reform_comparator_scores": {**outcome_notes["no_reform_comparator"],
                                              **proper_scores({k: outcome_notes["no_reform_comparator"]["value"] for k in ("p10", "p50", "p90")}, actual)}}
              if isinstance(outcome_notes.get("no_reform_comparator"), dict) else {}),
           **({"fresh_rule": apply_fresh_rule(pre["pass_fail_rule"], f, pre["benchmarks"], actual)} if pre.get("label") == "fresh" else {}),
           **({"external_timestamp": ext} if ext else {}),
           "prereg_commit": _git("log", "-1", "--format=%H %cI", "--", rel), "prereg_on_remote": remotes.split()[0],
           "scored_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    score_path.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=["build", "refit", "prereg", "timestamp", "timestamp-verify", "score"])
    ap.add_argument("case")
    ap.add_argument("--remote", default="origin", help="timestamp: the remote the prereg/<case> tag is pushed to")
    a = ap.parse_args()
    if a.command == "timestamp":
        timestamp(a.case, a.remote)
        return 0
    {"build": build, "refit": refit, "prereg": prereg, "timestamp-verify": timestamp_verify, "score": score}[a.command](a.case)
    return 0


if __name__ == "__main__":
    sys.exit(main())
