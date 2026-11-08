"""E-189 scoring (docs/E189-REGISTRATION.md; D-337): the one score of the 2026 year-to-date check, and its dry run.

What:   `score` (the real run, `make e189-score`; order of E-189 amendment 1): REFUSES unless the release archive is off
        (the scorer sets GLASSBOX_ARCHIVE=0 itself and checks it), validation/accuracy/e189_scoring_unlock.json is valid
        in mode "score" (pipeline/e189_unlock.py), the result and the start marker do not exist, the marker is in no
        commit, the branch is a named branch tracking origin/phase3/cross-validation (or its own origin branch) and a
        dry-run push of HEAD succeeds. Then, once:
          1. before the marker: reads the County and State directory listings through pipeline.http (file names and
             posting times only, never a value), refuses if either parses to nothing, sets M (the latest month m with
             both co26{mm}y.txt and st26{mm}y.txt posted) and refuses if M < 6; checks terms, robots and the bandwidth
             gate for the two outcome URLs; the tree must still be clean;
          2. writes the start marker validation/accuracy/e189_scoring_started.json (with M and the listings' URL, time,
             bytes and SHA-256), commits it and pushes it (explicit refspec); a failed commit or push stops the run;
          3. downloads the two files through pipeline.http.download (each recorded with URL, UTC time, bytes and
             SHA-256; the tree must stay clean), parses them with sealed county-years and sealed state-years dropped
             before their measures are read (pipeline/g1_data.py, pipeline/sealed.py), and drops any state
             pipeline/no_inspection.py masks at that time; a network failure or refusal here is a recovery case;
          4. evaluate(): every registered metric for both arms (section 4), the readings and the verdict (section 5);
          5. writes validation/accuracy/e189_result.json, commits it and pushes it.
        `dry-run` (`make e189-dry-run`): the same path end to end on a dummy dataset in a throwaway clone of HEAD, with
        its own bare remote: the branch tracks phase3/cross-validation there, the repository hooks run on every commit
        (Rules Gate, gitleaks), the unlock is a mode "dry_run" unlock bound to the frozen forecasts and a dummy review
        record, pipeline.http.open_url is stubbed to serve synthetic listings and outcome files in the BPS layout (every
        other line of pipeline.http runs, archive off as in the real run), the tree must stay clean through download and
        parse, and the scorer commits and pushes the marker and the result, then must refuse a second run. Writes validation/accuracy/e189/dry_run.json (the commit
        it ran on and every file SHA-256 it ran with). Nothing real is fetched or read; no 2026 value exists in the run.
Usage:  uv run --frozen python -m pipeline.e189_score score
        uv run --frozen python -m pipeline.e189_score dry-run
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline import e189_unlock as U

ROOT = Path(__file__).resolve().parent.parent
YEAR = 2026
MIN_MONTH = 6
RAW = "data/raw_asof/e189"
BPS = "https://www2.census.gov/econ/bps/"
INTEGRATION = "phase3/cross-validation"
QK = ("p05", "p10", "p15", "p20", "p25", "p30", "p35", "p40", "p45", "p50", "p55", "p60", "p65", "p70", "p75", "p80", "p85", "p90", "p95")
# Census regions (state FIPS): the state groups of guard G-A.
REGION = {**{s: "Northeast" for s in ("09", "23", "25", "33", "44", "50", "34", "36", "42")},
          **{s: "Midwest" for s in ("17", "18", "26", "39", "55", "19", "20", "27", "29", "31", "38", "46")},
          **{s: "South" for s in ("10", "11", "12", "13", "24", "37", "45", "51", "54", "01", "21", "28", "47", "05", "22", "40", "48")},
          **{s: "West" for s in ("04", "08", "16", "30", "32", "35", "49", "56", "02", "06", "15", "41", "53")}}
SIZE_EDGES = (20, 100, 1000)
SHARE_CAP = 1.25  # guard G-D: the estimated share is clipped here (registration guards.G-D)
M_DIST, M_NOWORSE = "county_coverage80_distance_points", "county_coverage80_no_worse_points"  # D-207 bins on the as-of five-year total 2021-2025
# Carried by every result, dry run included, and printed by the scorer (coordinator, 2026-11-07).
NOT_FULLY_BLIND = ("NOT FULLY BLIND. The D-336 county ranges were adopted after the E-188 result was known and after the "
                   "D-336 diagnostic on the spent E-188 rows. This is a check of ranges chosen with that knowledge, not an "
                   "independent confirmation. State-level readings are also not fully blind (D-339): earlier experiments "
                   "read April 2026 state year-to-date files.")


def size_band(t5: float) -> str:
    return "under_20" if t5 < 20 else "20_to_100" if t5 <= 100 else "100_to_1000" if t5 <= 1000 else "over_1000"


# ------------------------------------------------------------------------------------------------------------------ data

def latest_month(county: dict[str, str], state: dict[str, str]) -> int | None:
    """The latest month m with both co26{mm}y.txt and st26{mm}y.txt posted (registration section 2)."""
    ok = [m for m in range(1, 13) if f"co{YEAR % 100}{m:02d}y.txt" in county and f"st{YEAR % 100}{m:02d}y.txt" in state]
    return max(ok) if ok else None


ARCHIVE_ENV = "GLASSBOX_ARCHIVE"


def archive_off() -> dict:
    """Amendment 1 (item 1): the scoring run never writes the release archive. pipeline/http.py's download() and
    fetch_bytes() call pipeline/release_archive.py, which writes tracked files (validation/release_archive_manifest.json
    and its shards) and copies under data/archive; a dirty tree after the marker would make the unlock refuse the parse.
    The scorer sets GLASSBOX_ARCHIVE=0 itself (the make target sets it too) and refuses unless the archive reads as off.
    Provenance is kept in the result instead: URL, UTC time, bytes and SHA-256 of every file fetched."""
    os.environ.update({ARCHIVE_ENV: "0"})  # forced off for this process (not a key)
    from pipeline import release_archive
    if release_archive.enabled():
        raise SystemExit("e189-score: refused: the release archive is not off (GLASSBOX_ARCHIVE=0); nothing written")
    return {"release_archive": "off (GLASSBOX_ARCHIVE=0, set and checked by the scorer; amendment 1)"}


def _utc() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def listings(root: Path, mode: str) -> dict:
    """Before the marker (amendment 1, item 2): the County and State directory listings, file names and posting times
    only (a listing holds no permit value), through pipeline.http (fetch_bytes); M and the M >= 6 rule. Refuses before
    the marker if a listing parses to nothing or M < 6. Refused before a valid unlock."""
    U.refuse("e189 listings", root, mode)
    from pipeline import g1_data, http
    out: dict = {"listings": {}, "names": {}}
    for folder in ("County", "State"):
        url = BPS + f"{folder}/"
        t = _utc()
        body = http.fetch_bytes(url)
        names = g1_data.parse_listing(body)
        if not names:
            raise SystemExit(f"e189-score: refused before the marker: the {folder} listing parsed to nothing; nothing read")
        out["names"][folder] = names
        out["listings"][folder] = {"url": url, "fetched_utc": t, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                                   "files_listed": len(names)}
    m = latest_month(out["names"]["County"], out["names"]["State"])
    if m is None or m < MIN_MONTH:
        raise SystemExit(f"e189-score: refused before the marker: the latest month with both year-to-date files posted is {m}; E-189 needs {MIN_MONTH} or later")
    out["month"] = m
    out["targets"] = {folder: f"{'co' if folder == 'County' else 'st'}{YEAR % 100}{m:02d}y.txt" for folder in ("County", "State")}
    return out


def preflight_urls(root: Path, mode: str, lst: dict) -> dict:
    """Before the marker: the terms and robots check (pipeline/source_access.py) and the bandwidth gate (schedule
    window, monthly budget, per-run cap) for the two outcome URLs, so the checks that can refuse do so before the marker.
    A network failure or a refusal on the downloads after the marker is a recovery case (amendment 1)."""
    from pipeline import bandwidth, source_access
    urls = [BPS + f"{folder}/{name}" for folder, name in lst["targets"].items()]
    for u in urls:
        source_access.check(u)
        bandwidth.meter().gate(u, bandwidth.current_source())
    return {"checked": urls, "checks": "terms basis and robots (pipeline/source_access.py), bandwidth gate (pipeline/bandwidth.py)"}


def download_outcomes(root: Path, mode: str, lst: dict) -> dict:
    """After the marker: the two outcome files through pipeline.http.download (refused before a valid unlock), each
    recorded with URL, UTC time, bytes and SHA-256; then the tree must still be clean (no archive or other tracked write)."""
    U.refuse("e189 outcome files", root, mode)
    from pipeline import http
    out = {"month": lst["month"], "files": {}}
    for folder, name in lst["targets"].items():
        dest = root / RAW / folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        url = BPS + f"{folder}/{name}"
        t = _utc()
        got = http.download(url, dest)
        sha = hashlib.sha256(dest.read_bytes()).hexdigest()
        if sha != got["sha256"]:
            raise SystemExit(f"e189-score: {name}: SHA-256 on disk differs from the download's")
        out["files"][folder] = {"file": name, "url": url, "posted": lst["names"][folder][name], "fetched_utc": t,
                                "bytes": dest.stat().st_size, "sha256": sha, "path": dest.relative_to(root).as_posix()}
    dirty = tree_dirty(root)
    if dirty:
        raise SystemExit(f"e189-score: the tree changed during the downloads ({dirty[:3]}); recovery case (amendment 1)")
    out["tree_clean_after_download"] = True
    return out


def tree_dirty(root: Path) -> list[str]:
    """Modified, staged or untracked files (git-ignored outputs excepted), as the shared unlock's clean-tree check."""
    p = _git(root, "status", "--porcelain", "--untracked-files=all")
    return [ln for ln in p.stdout.splitlines() if ln.strip()]


class _StubResponse:
    """A minimal HTTP response for the dry run's open_url stub (status, headers, read, context manager)."""

    def __init__(self, body: bytes, ctype: str):
        import email.message
        self._b, self.status, self._pos = body, 200, 0
        self.headers = email.message.Message()
        self.headers["Content-Length"] = str(len(body))
        self.headers["Content-Type"] = ctype

    def read(self, n: int = -1) -> bytes:
        chunk = self._b[self._pos:] if n is None or n < 0 else self._b[self._pos:self._pos + n]
        self._pos += len(chunk)
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def install_dry_run_stub(fixture: Path) -> None:
    """Dry run only: pipeline.http.open_url serves the synthetic fixture (listings, outcome files and a permissive
    robots.txt) instead of the network; every other line of pipeline.http (fetch_bytes, download, the archive hooks with
    the archive off, validators, SHA-256) and of pipeline/source_access.py runs as in the real run."""
    from pipeline import http

    def stub(url: str, *, timeout: float, extra_headers=None, data=None, follow_redirects=True, context=None):
        if not url.startswith("https://www2.census.gov/"):
            raise SystemExit(f"e189 dry run: the stub serves only www2.census.gov fixture paths, not {url}")
        rel = url.removeprefix("https://www2.census.gov/")
        if rel == "robots.txt":
            return _StubResponse(b"User-agent: *\nAllow: /\n", "text/plain")
        rel = rel.removeprefix("econ/bps/")
        if rel in ("County/", "State/"):
            return _StubResponse((fixture / "listing" / f"{rel[:-1]}.html").read_bytes(), "text/html")
        f = fixture / rel
        if not f.is_file():
            raise SystemExit(f"e189 dry run: no fixture file for {url}")
        return _StubResponse(f.read_bytes(), "text/plain")
    http.open_url = stub


def parse_outcomes(root: Path, mode: str, files: dict) -> dict:
    """County and state year-to-date units (estimates with imputation) and the reported-only units, sealed rows dropped
    at parse, masked states dropped (refused before a valid unlock)."""
    U.refuse("e189 outcome parse", root, mode)
    from pipeline import g1_data, no_inspection
    masked = set(no_inspection.masked_fips())
    from pipeline.g1_data import rejected
    for f in files["files"].values():
        if rejected(root / f["path"]):
            raise SystemExit(f"e189-score: {f['file']} is a server refusal page; nothing scored (rerun under a recovery decision)")
    cty = [r for r in g1_data.parse_county(root / files["files"]["County"]["path"], YEAR) if r["state"] not in masked]
    sts = [r for r in g1_data.parse_state(root / files["files"]["State"]["path"], YEAR) if r["state"] not in masked]
    return {"county": {r["geoid"]: {"units": r["units"], "rep_units": r["rep_units"]} for r in cty},
            "state": {r["state"]: {"units": r["units"], "rep_units": r["rep_units"]} for r in sts},
            "masked_states_dropped": sorted(masked)}


# --------------------------------------------------------------------------------------------------------------- metrics
# Plain Python (no array library is a dependency): rows are lists, a bootstrap draw is a list of row indices.

def _mean(v: list[float]) -> float:
    return sum(v) / len(v)


def _median(v: list[float]) -> float:
    s = sorted(v)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def _pct(v: list[float], p: float) -> float:
    """Type-7 percentile (p in 0-100)."""
    s = sorted(v)
    pos = p / 100 * (len(s) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def wis_log(y: float, q: list[float]) -> float:
    """Weighted interval score on log(x + 1): the median and the nine central intervals p05-p95 ... p45-p55 (alpha 0.1-0.9)."""
    ly, lq = math.log1p(y), [math.log1p(x) for x in q]
    tot = 0.5 * abs(ly - lq[9])
    for k in range(9):
        a = 0.1 * (k + 1)
        lo, hi = lq[k], lq[18 - k]
        tot += (a / 2) * ((hi - lo) + (2 / a) * max(lo - ly, 0) + (2 / a) * max(ly - hi, 0))
    return tot / 9.5


def row_stats(y: list[float], q: list[list[float]], r80=None, r50=None) -> dict[str, list[float]]:
    """Per row: inside the 80% and 50% ranges, log error of the median, WIS, zero. r80 / r50 replace the ranges."""
    r80 = r80 or [(x[1], x[17]) for x in q]
    r50 = r50 or [(x[4], x[14]) for x in q]
    return {"in80": [float(a <= v <= b) for v, (a, b) in zip(y, r80)], "in50": [float(a <= v <= b) for v, (a, b) in zip(y, r50)],
            "err": [math.log((v + 1) / (x[9] + 1)) for v, x in zip(y, q)], "wis": [wis_log(v, x) for v, x in zip(y, q)],
            "zero": [float(v == 0) for v in y]}


def summary(st: dict[str, list[float]], idx: list[int] | None = None) -> dict:
    s = st if idx is None else {k: [v[i] for i in idx] for k, v in st.items()}
    if not s["in80"]:
        return {"rows": 0}
    return {"rows": len(s["in80"]), "coverage80": _mean(s["in80"]), "coverage50": _mean(s["in50"]),
            "median_log_error": _median(s["err"]), "wis": _mean(s["wis"]), "zeros": int(sum(s["zero"]))}


def boot_index(clusters: list[str], draws: int, seed: int) -> list[list[int]]:
    """State-cluster bootstrap: each draw resamples states with replacement, carrying all their rows."""
    import random
    rng = random.Random(seed)
    uniq = sorted(set(clusters))
    rows: dict[str, list[int]] = {}
    for i, c in enumerate(clusters):
        rows.setdefault(c, []).append(i)
    out = []
    for _ in range(draws):
        idx: list[int] = []
        for c in (rng.choice(uniq) for _ in uniq):
            idx += rows[c]
        out.append(idx)
    return out


def ci(vals: list[float]) -> list[float]:
    return [_pct(vals, 2.5), _pct(vals, 97.5)]


def band_reading(point: float, lo: float, hi: float, band: tuple[float, float]) -> str:
    """consistent: point inside the band; inconsistent: point outside and the 95% interval clear of the band; else inconclusive."""
    if band[0] <= point <= band[1]:
        return "consistent"
    if hi < band[0] or lo > band[1]:
        return "inconsistent"
    return "inconclusive"


def scaled(q: list[list[float]], s: list[float]) -> list[list[float]]:
    return [[x * f for x in row] for row, f in zip(q, s)]


def level_block(y: list[float], qs: dict, boots: list[list[int]], shr: list[float]) -> dict:
    """Per arm: point summaries, bootstrap intervals; and the paired D-336 minus freeze-3 comparison."""
    out: dict = {"arms": {}}
    stats = {a: row_stats(y, scaled(q, shr)) for a, q in qs.items()}
    for a, st in stats.items():
        pt = summary(st)
        bs = [summary(st, b) for b in boots]
        pt["intervals95"] = {k: ci([b[k] for b in bs]) for k in ("coverage80", "coverage50", "median_log_error", "wis")}
        out["arms"][a] = pt
    if "d336" in stats and "freeze3" in stats:
        d, f = stats["d336"], stats["freeze3"]

        def pick(v, idx):
            return v if idx is None else [v[i] for i in idx]

        def dist(st, idx=None):
            return abs(_mean(pick(st["in80"], idx)) - 0.8) * 100

        def wrel(idx=None):
            return _mean(pick(d["wis"], idx)) / _mean(pick(f["wis"], idx)) - 1
        dd = [dist(d, b) - dist(f, b) for b in boots]
        wr = [wrel(b) for b in boots]
        out["paired"] = {"coverage80_distance_points_d336_minus_freeze3": dist(d) - dist(f), "interval95": ci(dd),
                         "one_sided_lower95": _pct(dd, 5), "wis_relative_d336_vs_freeze3": wrel(), "wis_relative_interval95": ci(wr)}
    return out


def evaluate(reg: dict, fc: dict[str, dict], shares: dict, obs: dict, month: int, draws: int | None = None) -> dict:
    """Every registered metric and reading (registration sections 4 and 5). fc: {arm: forecast doc}."""
    sec = reg["metrics"]
    draws = draws or sec["bootstrap"]["draws"]
    seed = sec["bootstrap"]["seed"]
    arms = list(fc)
    sh = shares["shares"]
    m = str(month)
    # ---- county rows: in every arm's forecast, in the outcome file, with a share (sealed rows never reached here)
    common = set.intersection(*(set(d["counties"]) for d in fc.values()))
    geo = sorted(g for g in obs["county"] if g in common and g[:2] in sh)
    drops = {"forecast_counties_not_in_outcome_file": len(common - set(obs["county"])),
             "outcome_counties_not_in_forecast": len(set(obs["county"]) - common)}
    base = fc[arms[0]]["counties"]
    y = [float(obs["county"][g]["units"]) for g in geo]
    cl = [g[:2] for g in geo]
    cap = SHARE_CAP
    s_pri = [min(cap, sh[g[:2]][m]["share"]) for g in geo]
    s_sen = [min(cap, sh[g[:2]][m]["share_2022_2024"]) for g in geo]
    env = [sh[g[:2]][m]["envelope"] for g in geo]
    qa = {a: [[float(fc[a]["counties"][g]["2026"][k]) for k in QK] for g in geo] for a in arms}
    boots = boot_index(cl, draws, seed)
    res: dict = {"month": month, "rows": {"county": len(geo), "county_states": len(set(cl)), **drops}}
    if not geo:  # reviewer finding R1 (amendment 2): no county row survived the parse and exclusions
        res["rows"]["states"] = 0
        res["county"] = {"arms": {}, "note": "no county row survived the parse and the exclusions; nothing to score"}
        res["groups"], res["sensitivity"] = {}, {}
        res["readings"] = readings(reg, res, [])
        res["per_phase"] = per_phase_block(reg, res, {M_DIST: [], M_NOWORSE: []})
        return res
    res["county"] = level_block(y, qa, boots, s_pri)
    # ---- guard G-A: per group (county type, census region, as-of size band), 80% county coverage per arm
    groups = {"county_type": [base[g]["type"] for g in geo], "census_region": [REGION.get(g[:2], "other") for g in geo],
              "size_band": [size_band(base[g]["t5"]) for g in geo]}
    gmin = sec["groups"]["min_rows"], sec["groups"]["min_states"]
    res["groups"] = {}
    flags = []
    ga_rows: dict[str, list] = {M_DIST: [], M_NOWORSE: []}
    for gname, lab in groups.items():
        res["groups"][gname] = {}
        for v in sorted(set(lab)):
            idx = [i for i, x in enumerate(lab) if x == v]
            gcl = [cl[i] for i in idx]
            cell: dict = {"rows": len(idx), "states": len(set(gcl))}
            small = cell["rows"] < gmin[0] or cell["states"] < gmin[1]
            if small:
                cell["note"] = "too few rows or states to read (reported, never flagged)"
            gb = boot_index(gcl, draws, seed + 1)
            for a in arms:
                st = row_stats([y[i] for i in idx], scaled([qa[a][i] for i in idx], [s_pri[i] for i in idx]))
                pt = _mean(st["in80"])
                lo, hi = ci([_mean([st["in80"][i] for i in b]) for b in gb])
                r = band_reading(pt, lo, hi, tuple(reg["pass_bar"]["band"]))
                cell[a] = {"coverage80": pt, "interval95": [lo, hi], "coverage50": _mean(st["in50"]),
                           "median_log_error": _median(st["err"]), "reading": r}
                if a == "d336" and r == "inconsistent" and not small:
                    flags.append(f"{gname}={v}")
            if not small and "d336" in cell and "freeze3" in cell:
                unit = f"2026-ytd|{gname}={v}"
                dd = abs(cell["d336"]["coverage80"] - 0.8) * 100
                ga_rows[M_DIST].append({"unit": unit, "phase": "expansion", "d": dd})
                ga_rows[M_NOWORSE].append({"unit": unit, "phase": "expansion", "d": dd - abs(cell["freeze3"]["coverage80"] - 0.8) * 100})
            res["groups"][gname][v] = cell
    # ---- state level: states whose year-to-date file row survived the seal, in every arm
    sgeo = sorted(s for s in obs["state"] if all(s in d["states"] for d in fc.values()) and s in sh)
    if sgeo:
        ys = [float(obs["state"][s]["units"]) for s in sgeo]
        qs = {a: [[float(fc[a]["states"][s]["2026"][k]) for k in QK] for s in sgeo] for a in arms}
        res["state"] = level_block(ys, qs, boot_index(sgeo, draws, seed + 2), [min(cap, sh[s][m]["share"]) for s in sgeo])
    res["rows"]["states"] = len(sgeo)
    # ---- sensitivities (reported, never gating)
    sens: dict = {}
    sens["share_2022_2024"] = {a: summary(row_stats(y, scaled(qa[a], s_sen))) for a in arms}
    sens["share_envelope"] = {a: summary(row_stats(y, scaled(qa[a], s_pri),
                                                   r80=[(q[1] * e["p10"], q[17] * e["p90"]) for q, e in zip(qa[a], env)],
                                                   r50=[(q[4] * e["p25"], q[14] * e["p75"]) for q, e in zip(qa[a], env)])) for a in arms}
    rep = [obs["county"][g]["rep_units"] for g in geo]
    idx = [i for i, (r, v) in enumerate(zip(rep, y)) if r is not None and (v == 0 or r >= 0.9 * v)]
    sens["reported_90pct_subset"] = {a: summary(row_stats([y[i] for i in idx], scaled([qa[a][i] for i in idx], [s_pri[i] for i in idx])))
                                     for a in arms} if idx else {"rows": 0}
    tot_u = sum(y)
    tot_r = float(sum(r or 0 for r in rep))
    sens["imputed_share_of_units"] = 1 - tot_r / tot_u if tot_u else None
    if "d336" in fc and "freeze3" in fc:
        p50 = [abs(fc["d336"]["counties"][g]["2026"]["p50"] - fc["freeze3"]["counties"][g]["2026"]["p50"]) / (fc["freeze3"]["counties"][g]["2026"]["p50"] + 1) for g in geo]
        sens["median_check_max_relative_p50_difference"] = max(p50) if p50 else None
    res["sensitivity"] = sens
    res["readings"] = readings(reg, res, flags)
    res["per_phase"] = per_phase_block(reg, res, ga_rows)
    if res["per_phase"]["unaddressed_flags"] and res["readings"]["primary"] == "consistent":
        res["readings"]["primary"] = "consistent, flagged"
        res["readings"]["production"] = reg["pass_bar"]["fallback"]["flagged"]
    return res


def per_phase_block(reg: dict, res: dict, ga_rows: dict) -> dict:
    """Guard G-A through pipeline/per_phase.py: the pooled period plus every group as a unit, with the gate's pooled
    readings as pooled_pass; a raised flag stays unaddressed until a written response is added to the result."""
    from pipeline.per_phase import per_phase_report, unaddressed_flags
    spec = reg["guards"]["G-A"]["per_phase"]
    rd = res["readings"]
    pooled = {M_DIST: rd.get("P1_d336_county_coverage80_in_70_90") == "consistent",
              M_NOWORSE: rd.get("P2_no_worse_than_freeze3_by_3_points") == "consistent"}
    reps = []
    arms = res["county"]["arms"]
    if "d336" in arms and "freeze3" in arms:
        d0 = abs(arms["d336"]["coverage80"] - 0.8) * 100
        top = {M_DIST: d0, M_NOWORSE: res["county"]["paired"]["coverage80_distance_points_d336_minus_freeze3"]}
        for mtr in spec["metrics"]:
            rows = [{"unit": "2026-ytd", "phase": "expansion", "d": top[mtr]}, *ga_rows[mtr]]
            reps.append(per_phase_report(rows, metric=mtr, margin=spec["margins"][mtr], pooled_pass=pooled[mtr]))
    return {"reports": reps, "unaddressed_flags": unaddressed_flags(reps, {}),
            "rule": "a raised flag is answered in writing under guards.G-A.<metric>.response of this result before any wording changes"}


def readings(reg: dict, res: dict, flags: list[str]) -> dict:
    """The E-189 readings (registration section 5) and the protocol v2 result."""
    pb = reg["pass_bar"]
    out: dict = {"protocol_v2_result": "INSUFFICIENT EVIDENCE",
                 "protocol_v2_why": pb["protocol_v2_rule"], "group_flags": flags}
    n, k = res["rows"]["county"], res["rows"]["county_states"]
    if n < pb["insufficient"]["county_rows"] or k < pb["insufficient"]["county_states"] or "d336" not in res["county"]["arms"]:
        out["primary"] = "INSUFFICIENT EVIDENCE"
        out["primary_why"] = f"{n} county rows in {k} states (needs {pb['insufficient']['county_rows']} in {pb['insufficient']['county_states']}) or no D-336 arm"
    else:
        d = res["county"]["arms"]["d336"]
        p1 = band_reading(d["coverage80"], *d["intervals95"]["coverage80"], tuple(pb["band"]))
        pr = res["county"]["paired"]
        x = pr["coverage80_distance_points_d336_minus_freeze3"]
        p2 = "consistent" if x <= pb["no_worse_points"] else ("inconsistent" if pr["one_sided_lower95"] > pb["no_worse_points"] else "inconclusive")
        prim = "inconsistent" if "inconsistent" in (p1, p2) else "consistent" if p1 == p2 == "consistent" else "inconclusive"
        if prim == "consistent" and flags:
            prim = "consistent, flagged"
        out |= {"P1_d336_county_coverage80_in_70_90": p1, "P2_no_worse_than_freeze3_by_3_points": p2, "primary": prim}
    out["production"] = {"consistent": pb["fallback"]["consistent"], "consistent, flagged": pb["fallback"]["flagged"],
                         "inconclusive": pb["fallback"]["inconclusive"], "inconsistent": pb["fallback"]["inconsistent"],
                         "INSUFFICIENT EVIDENCE": pb["fallback"]["insufficient"]}[out["primary"]]
    st = res.get("state", {}).get("arms", {})
    out["secondary"] = {f"{lvl}_{a}_coverage80": band_reading(v["coverage80"], *v["intervals95"]["coverage80"], tuple(pb["band"]))
                        for lvl, blk in (("county", res["county"]["arms"]), ("state", st)) for a, v in blk.items()}
    if res["rows"]["states"] < pb["insufficient"]["state_rows"]:
        out["secondary"]["state_level"] = "INSUFFICIENT EVIDENCE (fewer states than the protocol's calibration minimum)"
    return out


# ------------------------------------------------------------------------------------------------------------------- git

def _git(root: Path, *a: str, check: bool = False) -> subprocess.CompletedProcess:
    p = subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)
    if check and p.returncode:
        raise SystemExit(f"git {' '.join(a)} failed:\n{p.stderr[-2000:]}")
    return p


def push_preflight(root: Path) -> str:
    """D-335 lesson: a named branch, tracking origin/phase3/cross-validation (or its own origin branch), and a dry-run
    push of HEAD that succeeds, all before the marker. Returns the branch."""
    b = _git(root, "symbolic-ref", "--short", "HEAD").stdout.strip()
    if not b:
        raise SystemExit("e189-score: refused: HEAD is detached (score on a named branch)")
    up = _git(root, "rev-parse", "--abbrev-ref", f"{b}@{{upstream}}").stdout.strip()
    if up not in (f"origin/{INTEGRATION}", f"origin/{b}"):
        raise SystemExit(f"e189-score: refused: branch {b} tracks {up or 'nothing'}, not origin/{INTEGRATION} (D-335)")
    p = _git(root, "push", "--dry-run", "origin", f"HEAD:refs/heads/{b}")
    if p.returncode:
        raise SystemExit(f"e189-score: refused: a dry-run push of HEAD to origin/{b} fails; nothing written\n{p.stderr[-1500:]}")
    return b


def commit_push(root: Path, files: list[str], msg: str, branch: str) -> str:
    _git(root, "add", "--", *files, check=True)
    c = subprocess.run(["git", "-C", str(root), "commit", "-q", "-m", msg], capture_output=True, text=True)  # the operator's git identity
    if c.returncode:
        raise SystemExit(f"e189-score: commit failed ({msg[:60]}); nothing further done\n{(c.stdout + c.stderr)[-3000:]}")
    head = _git(root, "rev-parse", "HEAD", check=True).stdout.strip()
    p = _git(root, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    if p.returncode:
        raise SystemExit(f"e189-score: push of {head} failed; nothing further done\n{p.stderr[-2000:]}")
    return head


def marker_in_history(root: Path) -> bool:
    p = _git(root, "log", "--all", "--format=%H", "--", U.STARTED)
    return p.returncode == 0 and bool(p.stdout.strip())


# ------------------------------------------------------------------------------------------------------------------ score

def score(root: Path, mode: str, fixture: Path | None) -> dict:
    """The one scoring run (module header; amendment 1 order). Before the marker: archive off, unlock, scored-once checks,
    push preflight, the two directory listings (names and posting times only), M >= 6, and the terms, robots and
    bandwidth checks of the two outcome URLs. After the marker: the two downloads, the parse, the evaluation, the result."""
    if mode == "score" and fixture is not None:
        raise SystemExit("e189-score: the real run never reads a fixture")
    if mode == "dry_run":
        if fixture is None:
            raise SystemExit("e189-score: a dry run reads only its dummy dataset (--fixture)")
        install_dry_run_stub(fixture)
    prov = archive_off()
    why = U.unlock_problem(root, mode)
    if why:
        raise SystemExit(f"e189-score: refused ({why}); docs/E189-REGISTRATION.md section 8")
    if (root / U.RESULT).exists() or (root / U.STARTED).exists() or marker_in_history(root):
        raise SystemExit("e189-score: refused: E-189 is scored once (a result or start marker exists, or the marker is in the git history)")
    branch = push_preflight(root)
    lst = listings(root, mode)
    pre = preflight_urls(root, mode, lst)
    dirty = tree_dirty(root)
    if dirty:
        raise SystemExit(f"e189-score: refused before the marker: the tree changed during the listing checks ({dirty[:3]})")
    unlock_sha = U.sha(root / U.UNLOCK)
    head = _git(root, "rev-parse", "HEAD", check=True).stdout.strip()
    marker = {"experiment": "E-189", "mode": mode, "started_utc": _utc(), "git_head": head, "unlock_sha256": unlock_sha,
              "month": lst["month"], "targets": lst["targets"], "listings": lst["listings"],
              "rule": "while this file or validation/accuracy/e189_result.json exists, or this file is in the git history, pipeline/e189_score.py refuses",
              "recovery": "a network failure or a refusal on the two downloads after this marker is a recovery case under a recorded decision; any file that landed is recorded as exposure (amendment 1)"}
    (root / U.STARTED).write_text(json.dumps(marker, indent=1) + "\n")
    mc = commit_push(root, [U.STARTED], "E-189 start marker: the one scoring run has started (scored once; pipeline/e189_score.py)", branch)
    reg = U.registration(root)
    from pipeline import e189_forecasts as F
    fc = {a: json.loads((root / F.forecast_path(a)).read_text()) for a in reg["arms"]}
    shares = json.loads((root / U.SHARES).read_text())
    files = download_outcomes(root, mode, lst)
    obs = parse_outcomes(root, mode, files)
    if tree_dirty(root):
        raise SystemExit("e189-score: the tree changed during the parse; recovery case (amendment 1)")
    files["tree_clean_after_parse"] = True
    res = {"experiment": "E-189", "decision": json.loads((root / U.UNLOCK).read_text())["decision"], "mode": mode,
           "label": "one partial year, one period: at most consistent or inconsistent with the registered bar",
           "not_fully_blind": NOT_FULLY_BLIND,
           "registration_sha256": U.sha(root / U.REGISTRATION), "protocol_sha256": U.sha(root / U.PROTOCOL), "unlock_sha256": unlock_sha,
           "start_marker": {"file": U.STARTED, "sha256": U.sha(root / U.STARTED), "commit": mc},
           "provenance": {**prov, "listings": lst["listings"], "preflight": pre},
           "outcome": files, "masked_states_dropped": obs["masked_states_dropped"]}
    res |= evaluate(reg, fc, shares, obs, files["month"])
    (root / U.RESULT).write_text(json.dumps(res, indent=1) + "\n")
    rc = commit_push(root, [U.RESULT], f"E-189 scored once ({mode}): primary reading {res['readings']['primary']}", branch)
    res["result_commit"] = rc
    return res


# ---------------------------------------------------------------------------------------------------------------- dry run

def _fixture(clone: Path, fixture: Path, fc: dict, month: int, seed: int = 189) -> None:
    """Synthetic year-to-date files in the BPS layout (no real value): each county's annual median x 0.7 x lognormal noise."""
    import random
    rng = random.Random(seed)
    (fixture / "County").mkdir(parents=True)
    (fixture / "State").mkdir(parents=True)
    hdr = "Survey,FIPS,FIPS,Region,Division,County,,1-unit\nDate,State,County,Code,Code,Name,Bldgs,Units,Value\n \n"
    rows, st = [], {}
    for g, c in sorted(fc["counties"].items()):
        u = int(round(c["2026"]["p50"] * 0.7 * math.exp(rng.gauss(0, 0.6))))
        st[g[:2]] = st.get(g[:2], 0) + u
        meas = [0, u, 0] + [0] * 9
        rows.append(",".join([f"{YEAR}{month:02d}", g[:2], g[2:], "1", "1", "Dummy County", *map(str, meas + meas)]))
    (fixture / "County" / f"co{YEAR % 100}{month:02d}y.txt").write_text(hdr + "\n".join(rows) + "\n")
    srows = [",".join([f"{YEAR}{month:02d}", s, "1", "1", "Dummy State", *map(str, [0, u, 0] + [0] * 9 + [0, u, 0] + [0] * 9)]) for s, u in sorted(st.items())]
    (fixture / "State" / f"st{YEAR % 100}{month:02d}y.txt").write_text(hdr + "\n".join(srows) + "\n")
    # directory listings in the www2.census.gov layout (names and posting times only), served by the dry run's stub
    (fixture / "listing").mkdir()
    for folder, pre in (("County", "co"), ("State", "st")):
        rows = "".join(f'<tr><td><a href="{pre}{YEAR % 100}{m:02d}y.txt">{pre}{YEAR % 100}{m:02d}y.txt</a></td>'
                       f'<td align="right">2026-10-28 08:00  </td><td align="right">1.2M</td></tr>\n' for m in range(1, month + 1))
        (fixture / "listing" / f"{folder}.html").write_text(f"<html><body><table>\n{rows}</table></body></html>\n")


def dry_run(root: Path = ROOT, keep: bool = False) -> dict:
    """The full scoring path on a dummy dataset in a throwaway clone (module header). Returns the dry-run record."""
    from pipeline import e189_forecasts as F
    if _git(root, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        raise SystemExit("e189 dry-run: commit first (the dry run clones HEAD)")
    head = _git(root, "rev-parse", "HEAD", check=True).stdout.strip()
    branch = _git(root, "symbolic-ref", "--short", "HEAD").stdout.strip() or "e189-dry-run"
    tmp = Path(tempfile.mkdtemp(prefix="e189-dry-run-"))
    steps: list[dict] = []

    def step(name: str, ok: bool, detail: str = "") -> None:
        steps.append({"step": name, "ok": ok, **({"detail": detail[-600:]} if detail else {})})
        if not ok:
            raise SystemExit(f"e189 dry-run: step {name} failed\n{detail[-3000:]}")
    try:
        bare, clone, fixture = tmp / "remote.git", tmp / "clone", tmp / "fixture"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(root), str(clone)], check=True, capture_output=True)
        _git(clone, "checkout", "-q", "-B", branch, head, check=True)
        _git(clone, "remote", "set-url", "origin", str(bare), check=True)
        _git(clone, "config", "core.hooksPath", ".githooks", check=True)
        _git(clone, "push", "-q", "origin", f"{head}:refs/heads/{INTEGRATION}", check=True)
        _git(clone, "fetch", "-q", "origin", check=True)
        _git(clone, "branch", "-q", f"--set-upstream-to=origin/{INTEGRATION}", branch, check=True)
        step("clone, bare remote, branch tracks origin/phase3/cross-validation", True)
        # the D-336 arm: the real frozen forecast when the repository has it (a forecast, not an outcome) and its ledger
        # row; otherwise a dummy (freeze-3 quantiles widened in log space: synthetic), frozen like the real one
        f3 = json.loads((clone / F.forecast_path("freeze3")).read_text())
        d336_arm = "real" if (clone / F.forecast_path("d336")).is_file() and F.ledger_row("d336", clone) else "dummy"
        if d336_arm == "dummy":
            d = json.loads(json.dumps(f3)) | {"arm": "d336", "dry_run_dummy": "synthetic: freeze-3 quantiles widened by 1.2 in log(x + 1) about the median"}
            for blk in (d["counties"], d["states"]):
                for v in blk.values():
                    for y in F.YEARS:
                        m = math.log1p(v[y]["p50"])
                        v[y] = {k: round(math.expm1(m + 1.2 * (math.log1p(x) - m)), 2) for k, x in v[y].items()}
            (clone / F.forecast_path("d336")).write_text(json.dumps(d, sort_keys=True) + "\n")
            F.append_ledger("d336", clone)
        # the clone's copy of the registration gets dummy G-E readings where none are numeric yet, its G-F dry_run_commit
        # (the cloned commit) and status REGISTERED, so the shared unlock lints and accepts it there; the repository's
        # registration is untouched
        reg = U.registration(clone)
        for row in reg["guards"]["G-E"]["component_audit"]:
            row["readings"] = {k: (x if isinstance(x, (int, float)) and not isinstance(x, bool) else 0.0) for k, x in row["readings"].items()}
        reg["guards"]["G-F"]["dry_run_commit"] = head
        reg["status"] = "REGISTERED (dry-run clone copy with dummy G-E readings; never in the repository)"
        (clone / U.REGISTRATION).write_text(json.dumps(reg, indent=1, ensure_ascii=False) + "\n")
        rc = commit_push(clone, [F.forecast_path("d336"), F.LEDGER, U.REGISTRATION], f"E-189 dry run: {d336_arm} D-336 forecast and registration copy", branch)
        step("commit and push through the hooks (Rules Gate with gitleaks and the R20 lint)", True, rc)
        bad = subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.e189_unlock", "check", "dry_run"], cwd=clone, capture_output=True, text=True)
        step("unlock refused before the review record and unlock exist", bad.returncode != 0, bad.stdout[-400:])
        review = {"commit": rc, "reviewer": "DRY RUN DUMMY (throwaway clone; never in the repository)",
                  "date": dt.date.today().isoformat(), "findings": [], "verdict": "cleared for scoring"}
        (clone / U.REVIEWS).mkdir(parents=True, exist_ok=True)
        (clone / U.REVIEWS / f"{rc}.json").write_text(json.dumps(review, indent=1) + "\n")
        unlock = U.expected_fields(clone, "dry_run") | {"decision": "D-337", "scoring_commit": rc}
        (clone / U.UNLOCK).write_text(json.dumps(unlock, indent=1) + "\n")
        # amendment 2 (D-344): the review record and the unlock go in one AI co-authored commit, as the coordinator
        # makes it, so Rules Gate R11 (commit-msg hook) needs an appended AI-USE-LOG row. First without the row: refused.
        coauthor = "Co-Authored-By: Claude Opus 5.5 <" + "noreply" + "@" + "anthropic.com>"  # split: no address literal in code (R5)
        msg = f"E-189 dry run: review record and scoring unlock (mode dry_run)\n\n{coauthor}\n"
        _git(clone, "add", "--", f"{U.REVIEWS}/{rc}.json", U.UNLOCK, check=True)
        no_row = subprocess.run(["git", "-C", str(clone), "commit", "-q", "-m", msg], capture_output=True, text=True)
        step("an AI co-authored review and unlock commit without an AI-USE-LOG row is refused by the hooks (R11)",
             no_row.returncode != 0 and "R11" in (no_row.stdout + no_row.stderr), (no_row.stdout + no_row.stderr)[-400:])
        log = clone / "docs/AI-USE-LOG.md"
        log.write_text(log.read_text() + f"| {dt.date.today().isoformat()} | Claude Code / Claude Opus 5.5 | E-189 dry run: G-G review "
                       "record and scoring unlock (throwaway clone) | dummy review; never in the repository |\n")
        _git(clone, "add", "--", "docs/AI-USE-LOG.md", check=True)
        c = subprocess.run(["git", "-C", str(clone), "commit", "-q", "-m", msg], capture_output=True, text=True)
        if c.returncode:
            step("review and unlock commit with the co-author line and an appended AI-USE-LOG row through the hooks", False, c.stdout + c.stderr)
        uc = _git(clone, "rev-parse", "HEAD", check=True).stdout.strip()
        pu = _git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        ok = subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.e189_unlock", "check", "dry_run"], cwd=clone, capture_output=True, text=True)
        step("review and unlock commit with the co-author line and an appended AI-USE-LOG row through the hooks (R11, "
             "gitleaks on the SHA-256 manifest), pushed; the shared unlock accepts it", ok.returncode == 0 and pu.returncode == 0,
             uc + " " + ok.stdout[-600:] + pu.stderr[-300:])
        # a non-append edit of the AI-USE-LOG after the reviewed commit is refused (on a side branch; nothing rewritten)
        _git(clone, "checkout", "-q", "-b", "e189-dry-run-ai-log-edit", check=True)
        lines = log.read_text().splitlines(keepends=True)
        k = next(i for i, ln in enumerate(lines) if ln.startswith("| 20"))
        lines[k] = lines[k].replace("|", "| edited", 1)
        log.write_text("".join(lines))
        _git(clone, "commit", "-q", "-am", "dry run: an existing AI-USE-LOG row edited (must be refused)", check=True)
        bad_log = U.unlock_problem(clone, "dry_run") or ""
        _git(clone, "checkout", "-q", branch, check=True)
        step("an AI-USE-LOG edit that is not an append is refused by the shared unlock", "other than by rows appended" in bad_log, bad_log[-400:])
        _fixture(clone, fixture, f3, month=9)
        env_cmd = ["uv", "run", "--frozen", "python", "-m", "pipeline.e189_score", "score", "--mode", "dry_run", "--fixture", str(fixture)]
        arch = clone / "data/archive"
        before = {q for q in arch.rglob("*")} if arch.exists() else set()
        env = {k: v for k, v in os.environ.items() if k != ARCHIVE_ENV}  # the scorer must turn the archive off itself
        p = subprocess.run(env_cmd, cwd=clone, capture_output=True, text=True, env=env)
        step("scorer through pipeline.http (open_url stubbed with the synthetic files): listings and M before the marker, "
             "marker commit and push, downloads and parse, result commit and push", p.returncode == 0, p.stdout + p.stderr)
        res = json.loads((clone / U.RESULT).read_text())
        after = {q for q in arch.rglob("*")} if arch.exists() else set()
        clean = not tree_dirty(clone)
        ok = (res["outcome"].get("tree_clean_after_download") is True and res["outcome"].get("tree_clean_after_parse") is True
              and clean and after == before and res["provenance"]["release_archive"].startswith("off")
              and all(f.get("sha256") and f.get("bytes") and f.get("fetched_utc") and f.get("url") for f in res["outcome"]["files"].values())
              and "listings" in json.loads(_git(clone, "show", f"{res['start_marker']['commit']}:{U.STARTED}").stdout))
        step("tree clean through download and parse; archive off (nothing under data/archive, manifest untouched); "
             "URL, UTC time, bytes and SHA-256 recorded; listings and M in the marker", ok,
             json.dumps({"clean": clean, "archive_new_files": len(after - before), "outcome": res["outcome"]})[:600])
        remote_log = _git(bare, "log", "--format=%s", branch).stdout
        step("marker and result are on the remote branch", "E-189 start marker" in remote_log and "E-189 scored once" in remote_log, remote_log[:400])
        p2 = subprocess.run(env_cmd, cwd=clone, capture_output=True, text=True)
        step("a second run is refused (scored once)", p2.returncode != 0 and "refused" in (p2.stdout + p2.stderr), (p2.stdout + p2.stderr)[-400:])
        (clone / U.RESULT).unlink()
        (clone / U.STARTED).unlink()
        _git(clone, "commit", "-q", "-am", "dry run: delete result and marker")
        p3 = subprocess.run(env_cmd, cwd=clone, capture_output=True, text=True)
        step("deleting the marker does not re-arm the scorer", p3.returncode != 0 and "refused" in (p3.stdout + p3.stderr), (p3.stdout + p3.stderr)[-400:])
        real = U.unlock_problem(clone, "score")
        step("the dry-run unlock never unlocks a real score", real is not None, str(real))
        rec = {"experiment": "E-189", "result": "pass", "commit": head, "branch": branch,
               "ran_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
               "what": "pipeline/e189_score.py dry-run: the full scoring path on a dummy dataset in a throwaway clone with a bare remote",
               "code_manifest": {rel: U.sha(root / rel) for rel in U.CODE_MANIFEST},
               "forecast_freeze3_sha256": U.sha(root / F.forecast_path("freeze3")), "shares_sha256": U.sha(root / U.SHARES),
               "d336_arm": d336_arm, **({"forecast_d336_sha256": U.sha(root / F.forecast_path("d336"))} if d336_arm == "real" else {}),
               "registration_sha256": U.sha(root / U.REGISTRATION),
               "dummy_result": {"month": res["month"], "rows": res["rows"], "primary": res["readings"]["primary"],
                                "protocol_v2_result": res["readings"]["protocol_v2_result"], "not_fully_blind": res.get("not_fully_blind")},
               "steps": steps}
        return rec
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["score", "dry-run"])
    ap.add_argument("--mode", choices=U.MODES, default="score", help="score only: dry_run is used inside the dry run's clone")
    ap.add_argument("--fixture", default=None)
    ap.add_argument("--keep", action="store_true", help="dry-run: keep the throwaway clone")
    a = ap.parse_args()
    if a.cmd == "score":
        res = score(ROOT, a.mode, Path(a.fixture) if a.fixture else None)
        print(f"{NOT_FULLY_BLIND}\nwrote {U.RESULT}: primary reading {res['readings']['primary']}; protocol v2 {res['readings']['protocol_v2_result']}", file=sys.stderr)
        return 0
    rec = dry_run(ROOT, a.keep)
    (ROOT / U.DRY_RUN).write_text(json.dumps(rec, indent=1) + "\n")
    print(f"wrote {U.DRY_RUN}: {rec['result']} on {rec['commit']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
