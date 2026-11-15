"""E-197 (validation/registrations/e197_registration.json): freeze-5's 2026 forecasts against the October 2026 month of
the Building Permits Survey, scored once; its refusing reader, its unlock checks and its dry run.

What:   The outcome is the October 2026 month as the year-to-date files carry it: units authorized (all building sizes,
        estimates with imputation) in the January to October 2026 file less the January to September 2026 file, per
        county and per state, floored at 0 (a downward revision larger than October's units counts as 0 and is counted).
        The forecast slice is freeze-5's frozen 2026 annual quantile (validation/accuracy/e197/forecast_freeze5.json)
        times the state's October share s(10) - s(9), both from the registered E-189 share file
        (validation/accuracy/e189/shares.json; median over 2015-2024 of year-to-date over annual, state files).
        `score` (the real run): REFUSES unless the release archive is off (set and checked here), the unlock
        validation/accuracy/e197_scoring_unlock.json is valid in mode "score" (unlock_problem below: the shared unlock of
        pipeline/scoring_unlock.py, the registration path, the forecast frozen in the ledger with the registered SHA-256,
        the shares file's registered SHA-256, and a passing dry run on the registration's dry-run commit with no
        CODE_MANIFEST file changed since), the result and the start marker do not exist and the marker is in no commit,
        the branch is named, tracks origin/phase3/cross-validation (or its own origin branch) and a dry-run push of HEAD
        succeeds. Then, once:
          1. before the marker: the County and State directory listings through pipeline.http (names and posting times
             only, never a value); refuses unless co2610y.txt, co2609y.txt, st2610y.txt and st2609y.txt are all posted;
             terms, robots and the bandwidth gate for the four outcome URLs; the tree must still be clean;
          2. writes validation/accuracy/e197_scoring_started.json, commits it and pushes it (explicit refspec);
          3. downloads the four files through pipeline.http.download (URL, UTC time, bytes, SHA-256 each), parses them
             with sealed county-years and sealed state-years dropped before their measures are read
             (pipeline/g1_data.py, pipeline/sealed.py) and any state pipeline/no_inspection.py masks then dropped;
          4. evaluate(): every registered metric and reading;
          5. writes validation/accuracy/e197_result.json, commits it and pushes it.
        `dry-run`: the same path end to end on a dummy dataset in a throwaway clone of HEAD with its own bare remote
        (branch tracking phase3/cross-validation, the repository hooks with the Rules Gate and gitleaks on every commit,
        a mode "dry_run" unlock bound to a dummy review record, pipeline.http.open_url stubbed to serve synthetic
        listings and files in the BPS layout); the scorer commits and pushes the marker and the result, then must refuse
        a second run. Writes validation/accuracy/e197/dry_run.json. Nothing real is fetched or read.
Why:    The only permit data no one has read is what Census has not yet posted. October 2026 was not posted when E-197
        was registered (listing checked 2026-11-15: the latest 2026 files were September's, posted 2026-10-27).
Usage:  uv run --frozen python -m pipeline.e197_score score       (on branch f5/e197-score; registration scoring)
        uv run --frozen python -m pipeline.e197_score resume      (marker committed, its push failed, nothing read)
        uv run --frozen python -m pipeline.e197_score dry-run
        uv run --frozen python -m pipeline.e197_score check [score|dry_run]
        uv run --frozen python -m pipeline.e197_score preflight   (the branch guard alone)
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline import e197_forecasts as F
from pipeline.e189_score import (QK, REGION, _StubResponse, band_reading, boot_index, ci, row_stats, scaled, size_band,
                                 summary, tree_dirty)
from pipeline.scoring_unlock import ScoringRefused, unlock_problems

ROOT = Path(__file__).resolve().parent.parent
YEAR = 2026
MONTH, PREV = 10, 9
RAW = "data/raw_asof/e197"
BPS = "https://www2.census.gov/econ/bps/"
INTEGRATION = "phase3/cross-validation"
EXPERIMENT = "E-197"
UNLOCK = "validation/accuracy/e197_scoring_unlock.json"
STARTED = "validation/accuracy/e197_scoring_started.json"
RESULT = "validation/accuracy/e197_result.json"
REGISTRATION = "validation/registrations/e197_registration.json"
PROTOCOL = "validation/protocol_v2.json"
SHARES = "validation/accuracy/e189/shares.json"
DRY_RUN = "validation/accuracy/e197/dry_run.json"
REVIEWS = "validation/reviews"
MODES = ("score", "dry_run")
METRIC = "state_coverage80_distance_points"
SCORING_BRANCH = "f5/e197-score"  # registration scoring.branch
PROTECTED = ("main", INTEGRATION)
BASE_COMMIT = "88a1a244b0b6cbf4b7f945bf4133f11b143ef9b7"  # the scoring commit descends from it (D-421)
SHARE_CAP = 0.25  # guard G-D: a one-month share is clipped here (registration guards.G-D)
# The files that read, compute or record the score: every pipeline module in the import closure of this file (any
# depth, inside functions too), the settings files they read, and the files that build or check the frozen record.
# tests/python/test_e197.py fails if the closure gains a file not listed here. No sealed, locked or reserve file is named.
CODE_MANIFEST = ("pipeline/__init__.py", "pipeline/e197_score.py", "pipeline/e197_forecasts.py", "pipeline/e189_score.py",
                 "pipeline/e189_unlock.py", "pipeline/e189_forecasts.py", "pipeline/e189_shares.py", "pipeline/g1_data.py",
                 "pipeline/sealed.py", "pipeline/no_inspection.py", "pipeline/http.py", "pipeline/source_access.py",
                 "pipeline/citation_access.py", "pipeline/bandwidth.py", "pipeline/release_archive.py",
                 "pipeline/forecast_ledger.py", "pipeline/scoring_unlock.py", "pipeline/per_phase.py",
                 "pipeline/bandwidth.yaml", "pipeline/sources.yaml", "pipeline/access_extra.yaml", "tools/prereg_lint.py",
                 "cli/run.ts")
ARCHIVE_ENV = "GLASSBOX_ARCHIVE"


class OutcomeRefused(ScoringRefused):
    """An October 2026 permit value was requested before a valid E-197 scoring unlock."""


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _utc() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def registration(root: Path = ROOT) -> dict:
    return json.loads((root / REGISTRATION).read_text())


def targets() -> dict[str, list[str]]:
    """The four outcome files: {folder: [the October file, the September file]}."""
    yy = YEAR % 100
    return {"County": [f"co{yy}{MONTH:02d}y.txt", f"co{yy}{PREV:02d}y.txt"],
            "State": [f"st{yy}{MONTH:02d}y.txt", f"st{yy}{PREV:02d}y.txt"]}


# ---------------------------------------------------------------------------------------------------------------- unlock

def expected_fields(root: Path = ROOT, mode: str = "score") -> dict:
    """The E-197 part of a valid unlock for this checkout now; decision and scoring_commit are added at the scoring commit."""
    reg = registration(root)
    dry = ((reg.get("guards") or {}).get("G-F") or {}).get("dry_run_commit")
    return {"experiment": EXPERIMENT, "mode": mode, "registration": REGISTRATION, "registration_sha256": sha(root / REGISTRATION),
            "dry_run_commit": dry, "forecast_sha256": sha(root / F.FORECAST) if (root / F.FORECAST).is_file() else None,
            "shares_sha256": sha(root / SHARES) if (root / SHARES).is_file() else None}


def unlock_problem(root: Path = ROOT, mode: str = "score") -> str | None:
    """None if the scoring unlock is valid for `mode`, else every reason it is not."""
    out = unlock_problems(UNLOCK, experiment=EXPERIMENT, allowed_after=(STARTED,), root=root, code_manifest=CODE_MANIFEST)
    f = root / UNLOCK
    rec = None
    if f.is_file():
        try:
            rec = json.loads(f.read_text())
        except ValueError:
            rec = None
    if isinstance(rec, dict):
        reg = registration(root)
        if rec.get("registration") != REGISTRATION:
            out.append(f"unlock registration must be {REGISTRATION}")
        if rec.get("mode") != mode:
            out.append(f"unlock mode is {rec.get('mode')!r}, this run is {mode!r} (a dry-run unlock never scores, a scoring unlock never dry-runs)")
        fs = sha(root / F.FORECAST) if (root / F.FORECAST).is_file() else None
        if fs is None or rec.get("forecast_sha256") != fs or (reg.get("forecast") or {}).get("sha256") != fs:
            out.append(f"{F.FORECAST} is missing or its SHA-256 differs from the unlock's or the registration's")
        elif F.ledger_row(root) is None:
            out.append(f"{F.FORECAST} is not frozen in {F.LEDGER} with this SHA-256")
        ss = sha(root / SHARES) if (root / SHARES).is_file() else None
        if ss is None or rec.get("shares_sha256") != ss or (reg.get("shares") or {}).get("sha256") != ss:
            out.append(f"{SHARES} is missing or its SHA-256 differs from the unlock's or the registration's")
        if mode == "score":
            d = json.loads((root / DRY_RUN).read_text()) if (root / DRY_RUN).is_file() else {}
            if d.get("result") != "pass" or d.get("commit") != rec.get("dry_run_commit"):
                out.append(f"{DRY_RUN} is not a passing dry run on the unlock's dry_run_commit (G-F)")
            stale = [rel for rel in CODE_MANIFEST if (d.get("code_manifest") or {}).get(rel) != sha(root / rel)]
            if d and stale:
                out.append(f"the dry run ran on other code ({stale[0]} changed since); dry-run again (G-F)")
    return "; ".join(out) if out else None


def refuse(what: str, root: Path = ROOT, mode: str = "score") -> None:
    """Raise OutcomeRefused unless the unlock is valid for this mode."""
    why = unlock_problem(root, mode)
    if why:
        raise OutcomeRefused(f"{what}: October 2026 permit values are read only after a valid E-197 scoring unlock; refused ({why})")


# ------------------------------------------------------------------------------------------------------------------ data

def archive_off() -> dict:
    """The scoring run never writes the release archive (a tracked write would make the clean-tree checks refuse);
    provenance is kept in the result instead (URL, UTC time, bytes and SHA-256 of every file)."""
    os.environ.update({ARCHIVE_ENV: "0"})  # forced off for this process (not a key)
    from pipeline import release_archive
    if release_archive.enabled():
        raise SystemExit("e197-score: refused: the release archive is not off (GLASSBOX_ARCHIVE=0); nothing written")
    return {"release_archive": "off (GLASSBOX_ARCHIVE=0, set and checked by the scorer)"}


def listings(root: Path, mode: str) -> dict:
    """Before the marker: the County and State directory listings (names and posting times only) through pipeline.http;
    refuses unless all four outcome files are posted."""
    refuse("e197 listings", root, mode)
    from pipeline import g1_data, http
    out: dict = {"listings": {}, "names": {}}
    for folder in ("County", "State"):
        url = BPS + f"{folder}/"
        t = _utc()
        body = http.fetch_bytes(url)
        names = g1_data.parse_listing(body)
        if not names:
            raise SystemExit(f"e197-score: refused before the marker: the {folder} listing parsed to nothing; nothing read")
        out["names"][folder] = names
        out["listings"][folder] = {"url": url, "fetched_utc": t, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                                   "files_listed": len(names)}
    missing = [n for folder, ns in targets().items() for n in ns if n not in out["names"][folder]]
    if missing:
        raise SystemExit(f"e197-score: refused before the marker: not yet posted: {missing}; nothing read")
    out["targets"] = targets()
    return out


def preflight_urls(lst: dict) -> dict:
    """Before the marker: terms and robots (pipeline/source_access.py) and the bandwidth gate for the four outcome URLs."""
    from pipeline import bandwidth, source_access
    urls = [BPS + f"{folder}/{n}" for folder, ns in lst["targets"].items() for n in ns]
    for u in urls:
        source_access.check(u)
        bandwidth.meter().gate(u, bandwidth.current_source())
    return {"checked": urls, "checks": "terms basis and robots (pipeline/source_access.py), bandwidth gate (pipeline/bandwidth.py)"}


def download_outcomes(root: Path, mode: str, lst: dict) -> dict:
    """After the marker: the four files through pipeline.http.download, each recorded; the tree must stay clean."""
    refuse("e197 outcome files", root, mode)
    from pipeline import http
    out: dict = {"files": {}}
    for folder, ns in lst["targets"].items():
        for name in ns:
            dest = root / RAW / folder / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            url = BPS + f"{folder}/{name}"
            t = _utc()
            got = http.download(url, dest)
            s = sha(dest)
            if s != got["sha256"]:
                raise SystemExit(f"e197-score: {name}: SHA-256 on disk differs from the download's")
            out["files"][name] = {"folder": folder, "url": url, "posted": lst["names"][folder][name], "fetched_utc": t,
                                  "bytes": dest.stat().st_size, "sha256": s, "path": dest.relative_to(root).as_posix()}
    dirty = tree_dirty(root)
    if dirty:
        raise SystemExit(f"e197-score: the tree changed during the downloads ({dirty[:3]}); recovery case")
    out["tree_clean_after_download"] = True
    return out


def parse_outcomes(root: Path, mode: str, files: dict) -> dict:
    """October units = January-October less January-September, per county and state, floored at 0; sealed rows dropped
    at parse, masked states dropped."""
    refuse("e197 outcome parse", root, mode)
    from pipeline import g1_data, no_inspection
    masked = set(no_inspection.masked_fips())
    for f in files["files"].values():
        if g1_data.rejected(root / f["path"]):
            raise SystemExit(f"e197-score: {f['url']} is a server refusal page; nothing scored (recovery case)")
    t = targets()

    def county(name: str) -> dict[str, float]:
        return {r["geoid"]: float(r["units"]) for r in g1_data.parse_county(root / files["files"][name]["path"], YEAR) if r["state"] not in masked}

    def state(name: str) -> dict[str, float]:
        return {r["state"]: float(r["units"]) for r in g1_data.parse_state(root / files["files"][name]["path"], YEAR) if r["state"] not in masked}
    out: dict = {"masked_states_dropped": sorted(masked)}
    for lvl, fn, (now, prev) in (("county", county, t["County"]), ("state", state, t["State"])):
        a, b = fn(now), fn(prev)
        keys = sorted(set(a) & set(b))
        diff = {k: a[k] - b[k] for k in keys}
        out[lvl] = {k: max(0.0, v) for k, v in diff.items()}
        out[f"{lvl}_counts"] = {"in_both_files": len(keys), "only_in_october_file": len(set(a) - set(b)),
                                "only_in_september_file": len(set(b) - set(a)), "negative_floored_at_0": sum(v < 0 for v in diff.values())}
    return out


# --------------------------------------------------------------------------------------------------------------- metrics

def _national(sh: dict, month: str, key: str) -> float | None:
    """The national share for a month, as the E-189 file records it on every national-basis row (one value)."""
    bk = "basis" if key == "share" else "basis_2022_2024"
    vals = {round(r[month][key], 6) for r in sh.values() if month in r and str(r[month].get(bk, "")).startswith("national")}
    return vals.pop() if len(vals) == 1 else None


def october_share(sh: dict, st: str, key: str = "share") -> float | None:
    """s(10) - s(9) from the registered E-189 share file: the state's own shares when both months are on the state
    basis; when either month is on the national basis, the national shares for both months (one basis per difference)."""
    s = sh.get(st)
    m, p = str(MONTH), str(PREV)
    if not s or m not in s or p not in s:
        return None
    bk = "basis" if key == "share" else "basis_2022_2024"
    if str(s[m].get(bk, "")).startswith("national") or str(s[p].get(bk, "")).startswith("national"):
        a, b = _national(sh, m, key), _national(sh, p, key)
        if a is None or b is None:
            return None
        v = a - b
    else:
        v = s[m][key] - s[p][key]
    return min(SHARE_CAP, v) if v > 0 else None


def october_envelope(sh: dict, st: str) -> tuple[float, float] | None:
    """Reported only (no gate), a loose outer bound: pairs the opposite ends of two correlated 10-90% envelopes in the
    E-189 share file; not a calibrated range for October's share and expected to cover nearly every state; never cited as
    evidence that the annual ranges hold. lo = max(0, env(10).p10 - env(9).p90), hi = env(10).p90 - env(9).p10, on the same basis october_share() uses
    (the national rows' envelopes when either month is on the national basis)."""
    s = sh.get(st)
    m, p = str(MONTH), str(PREV)
    if not s or m not in s or p not in s:
        return None
    if str(s[m].get("basis", "")).startswith("national") or str(s[p].get("basis", "")).startswith("national"):
        nat = [r for r in sh.values() if str(r.get(m, {}).get("basis", "")).startswith("national") and str(r.get(p, {}).get("basis", "")).startswith("national")]
        if not nat:
            return None
        s = nat[0]
    e10, e9 = s[m].get("envelope"), s[p].get("envelope")
    if not e10 or not e9:
        return None
    lo, hi = max(0.0, e10["p10"] - e9["p90"]), min(SHARE_CAP, e10["p90"] - e9["p10"])
    return (lo, hi) if hi > lo else None


def level(y: list[float], q: list[list[float]], shr: list[float], clusters: list[str], draws: int, seed: int) -> dict:
    """Point summaries with state-cluster bootstrap intervals."""
    st = row_stats(y, scaled(q, shr))
    pt = summary(st)
    bs = [summary(st, b) for b in boot_index(clusters, draws, seed)]
    pt["intervals95"] = {k: ci([b[k] for b in bs]) for k in ("coverage80", "coverage50", "median_log_error", "wis")}
    return pt


def evaluate(reg: dict, fc: dict, shares: dict, obs: dict, draws: int | None = None) -> dict:
    """Every registered metric and reading (registration: metrics, pass_bar)."""
    sec, pb = reg["metrics"], reg["pass_bar"]
    draws = draws or sec["bootstrap"]["draws"]
    seed = sec["bootstrap"]["seed"]
    sh = shares["shares"]
    band = tuple(pb["band"])
    res: dict = {"rows": {}, "drops": {}}
    # ---- state level (primary): states in the forecast, in both outcome files, with a positive October share
    sgeo = sorted(s for s in obs["state"] if s in fc["states"] and october_share(sh, s) is not None)
    res["drops"]["state"] = {"outcome_states_not_scored": len(set(obs["state"]) - set(sgeo)),
                             "forecast_states_not_in_outcome": len(set(fc["states"]) - set(obs["state"]))}
    res["rows"]["states"] = len(sgeo)
    ys = [obs["state"][s] for s in sgeo]
    qs = [[float(fc["states"][s]["2026"][k]) for k in QK] for s in sgeo]
    shs = [october_share(sh, s) for s in sgeo]
    res["state"] = level(ys, qs, shs, sgeo, draws, seed) if sgeo else {"rows": 0}
    if sgeo:
        env = [october_envelope(sh, s) for s in sgeo]
        ok = [i for i, e in enumerate(env) if e is not None]
        res["state"]["envelope_widened_reported"] = summary(row_stats(
            [ys[i] for i in ok], scaled([qs[i] for i in ok], [shs[i] for i in ok]),
            r80=[(qs[i][1] * env[i][0], qs[i][17] * env[i][1]) for i in ok],
            r50=[(qs[i][4] * env[i][0], qs[i][14] * env[i][1]) for i in ok])) if ok else {"rows": 0}
        res["state"]["envelope_widened_reported"]["rule"] = ("reported only, a loose outer bound (pairs the opposite ends of two correlated "
                                                            "10-90% envelopes; not a calibrated range for October's share; expected to cover nearly every "
                                                            "state; never cited as evidence that the annual ranges hold): the 80% range is [q10 x lo, q90 x hi] and the 50% range "
                                                            "[q25 x lo, q75 x hi], lo = max(0, env(10).p10 - env(9).p90), hi = env(10).p90 - env(9).p10")
        res["state"]["sensitivity_share_2022_2024"] = summary(row_stats(ys, scaled(qs, [october_share(sh, s, "share_2022_2024") or x for s, x in zip(sgeo, shs)])))
    # ---- guard G-A groups at state level: census region. Registered rule: a region with at least min_states states
    # flags only when it READS inconsistent (point outside 70-90% AND its whole 95% interval outside the band).
    res["state_groups"] = {}
    flags = []
    ga_units = []
    for reg_name in sorted(set(REGION.get(s, "other") for s in sgeo)):
        idx = [i for i, s in enumerate(sgeo) if REGION.get(s, "other") == reg_name]
        cell = level([ys[i] for i in idx], [qs[i] for i in idx], [shs[i] for i in idx], [sgeo[i] for i in idx], draws, seed + 1)
        cell["reading"] = band_reading(cell["coverage80"], *cell["intervals95"]["coverage80"], band)
        small = cell["rows"] < pb["groups"]["min_states"]
        if small:
            cell["note"] = "too few states to read (reported, never flagged)"
        elif cell["reading"] == "inconsistent":
            flags.append(f"census_region={reg_name}")
        ga_units.append({"unit": f"2026-10|census_region={reg_name}", "phase": "expansion", "small": small,
                         "distance_points": abs(cell["coverage80"] - 0.8) * 100, "coverage80": cell["coverage80"],
                         "interval95": cell["intervals95"]["coverage80"], "reading": cell["reading"],
                         "flagged": (not small) and cell["reading"] == "inconsistent"})
        res["state_groups"][reg_name] = cell
    # ---- county level (reported): counties in the forecast and both files, with their state's October share
    cgeo = sorted(g for g in obs["county"] if g in fc["counties"] and october_share(sh, g[:2]) is not None)
    res["drops"]["county"] = {"outcome_counties_not_scored": len(set(obs["county"]) - set(cgeo)),
                              "forecast_counties_not_in_outcome": len(set(fc["counties"]) - set(obs["county"]))}
    res["rows"]["counties"], res["rows"]["county_states"] = len(cgeo), len(set(g[:2] for g in cgeo))
    yc = [obs["county"][g] for g in cgeo]
    qc = [[float(fc["counties"][g]["2026"][k]) for k in QK] for g in cgeo]
    shc = [october_share(sh, g[:2]) for g in cgeo]
    clc = [g[:2] for g in cgeo]
    res["county"] = level(yc, qc, shc, clc, draws, seed + 2) if cgeo else {"rows": 0}
    res["county_groups"] = {}
    labels = {"size_band": [size_band(fc["counties"][g]["t5"]) for g in cgeo], "county_type": [fc["counties"][g]["type"] for g in cgeo],
              "census_region": [REGION.get(g[:2], "other") for g in cgeo]}
    for gname, lab in labels.items():
        res["county_groups"][gname] = {}
        for v in sorted(set(lab)):
            idx = [i for i, x in enumerate(lab) if x == v]
            res["county_groups"][gname][v] = level([yc[i] for i in idx], [qc[i] for i in idx], [shc[i] for i in idx], [clc[i] for i in idx], draws, seed + 3)
    big = [i for i, g in enumerate(cgeo) if fc["counties"][g]["t5"] > 100]
    res["county_t5_over_100"] = level([yc[i] for i in big], [qc[i] for i in big], [shc[i] for i in big], [clc[i] for i in big], draws, seed + 4) if big else {"rows": 0}
    res["readings"] = readings(pb, res, flags)
    res["per_phase"] = per_phase_block(reg, res, ga_units, flags)
    return res


def readings(pb: dict, res: dict, flags: list[str]) -> dict:
    out: dict = {"protocol_v2_result": "INSUFFICIENT EVIDENCE", "protocol_v2_why": pb["protocol_v2_rule"], "group_flags": flags}
    band = tuple(pb["band"])
    if res["rows"]["states"] < pb["insufficient"]["state_rows"]:
        out["primary"] = "INSUFFICIENT EVIDENCE"
        out["primary_why"] = f"{res['rows']['states']} states scored (needs {pb['insufficient']['state_rows']})"
    else:
        s = res["state"]
        p1 = band_reading(s["coverage80"], *s["intervals95"]["coverage80"], band)
        out["P1_state_coverage80_in_70_90"] = p1
        out["primary"] = "consistent, flagged" if p1 == "consistent" and flags else p1
    c = res.get("county_t5_over_100", {})
    if c.get("rows", 0) >= pb["insufficient"]["county_rows"] and res["rows"]["county_states"] >= pb["insufficient"]["county_states"]:
        out["P2_county_t5_over_100_coverage80_in_70_90_reported"] = band_reading(c["coverage80"], *c["intervals95"]["coverage80"], band)
    else:
        out["P2_county_t5_over_100_coverage80_in_70_90_reported"] = "INSUFFICIENT EVIDENCE"
    out["production"] = pb["effect"][out["primary"]]
    return out


def per_phase_block(reg: dict, res: dict, ga_units: list[dict], flags: list[str]) -> dict:
    """Guard G-A as registered: the pooled month and each census region as a unit (registration guards.G-A units). A
    region flags only when it reads inconsistent (registration pass_bar.primary_reading); the distance from 80% is
    reported beside it, never used to flag. The flag is raised when the pooled reading is consistent and a region
    flags; the readings' primary is then "consistent, flagged" (readings()), and the flag is answered in writing.
    pipeline/per_phase.py is not used here: its unit rule (distance beyond the margin) is not E-197's registered rule."""
    spec = reg["guards"]["G-A"]["per_phase"]
    if res["rows"]["states"] == 0:
        return {"reports": [], "unaddressed_flags": [], "note": "no state scored"}
    rd = res["readings"]
    pooled_consistent = rd.get("P1_state_coverage80_in_70_90") == "consistent"
    raised = pooled_consistent and bool(flags)
    pooled = {"unit": "2026-10", "phase": "expansion", "distance_points": abs(res["state"]["coverage80"] - 0.8) * 100,
              "coverage80": res["state"]["coverage80"], "interval95": res["state"]["intervals95"]["coverage80"],
              "reading": rd.get("P1_state_coverage80_in_70_90", rd["primary"])}
    known = set(spec["units"])
    unregistered = [u["unit"] for u in ga_units if u["unit"] not in known]
    rep = {"metric": METRIC, "pooled": pooled, "by_unit": ga_units, "unregistered_units": unregistered,
           "flag": {"guard": "G-A", "raised": raised, "failing": flags if raised else [],
                    "rule": "raised when the pooled reading is consistent and a census region with at least "
                            f"{reg['pass_bar']['groups']['min_states']} states reads inconsistent (registration)"}}
    return {"reports": [rep], "unaddressed_flags": [METRIC] if raised else [],
            "rule": "a raised flag is answered in writing in validation/accuracy/e197_result_ga_response.json before any wording changes"}


# ------------------------------------------------------------------------------------------------------------------- git

def _git(root: Path, *a: str, check: bool = False) -> subprocess.CompletedProcess:
    p = subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)
    if check and p.returncode:
        raise SystemExit(f"git {' '.join(a)} failed:\n{p.stderr[-2000:]}")
    return p


def push_preflight(root: Path) -> str:
    """Before the marker: the registered scoring branch SCORING_BRANCH and nothing else, never
    main or phase3/cross-validation, as the local branch or as the push target; tracking origin/phase3/cross-validation
    (the shared unlock's rule) or its own origin branch; a dry-run push of HEAD to its own branch that succeeds."""
    b = _git(root, "symbolic-ref", "--short", "HEAD").stdout.strip()
    if not b:
        raise SystemExit("e197-score: refused: HEAD is detached (score on a named branch)")
    target = f"refs/heads/{b}"
    if b in PROTECTED or target in {f"refs/heads/{x}" for x in PROTECTED}:
        raise SystemExit(f"e197-score: refused: the branch or push target is {b}; E-197 never commits to or pushes {', '.join(PROTECTED)}")
    if b != SCORING_BRANCH:
        raise SystemExit(f"e197-score: refused: branch {b} is not the registered scoring branch {SCORING_BRANCH}")
    up = _git(root, "rev-parse", "--abbrev-ref", f"{b}@{{upstream}}").stdout.strip()
    if up not in (f"origin/{INTEGRATION}", f"origin/{b}"):
        raise SystemExit(f"e197-score: refused: branch {b} tracks {up or 'nothing'}, not origin/{INTEGRATION}")
    p = _git(root, "push", "--dry-run", "origin", f"HEAD:{target}")
    if p.returncode:
        raise SystemExit(f"e197-score: refused: a dry-run push of HEAD to origin/{b} fails; nothing written\n{p.stderr[-1500:]}")
    return b


def descends_from_base(root: Path) -> bool:
    """The scoring commit descends from BASE_COMMIT (the freeze-5 validation commit, D-421)."""
    return _git(root, "merge-base", "--is-ancestor", BASE_COMMIT, "HEAD").returncode == 0


def commit_only(root: Path, files: list[str], msg: str) -> str:
    _git(root, "add", "--", *files, check=True)
    c = subprocess.run(["git", "-C", str(root), "commit", "-q", "-m", msg], capture_output=True, text=True)
    if c.returncode:
        raise SystemExit(f"e197-score: commit failed ({msg[:60]}); nothing further done\n{(c.stdout + c.stderr)[-3000:]}")
    return _git(root, "rev-parse", "HEAD", check=True).stdout.strip()


def push_head(root: Path, branch: str) -> bool:
    if branch in PROTECTED or branch != SCORING_BRANCH:
        raise SystemExit(f"e197-score: refused: pushes only {SCORING_BRANCH}, never {branch}")
    return _git(root, "push", "-q", "origin", f"HEAD:refs/heads/{branch}").returncode == 0


def commit_push(root: Path, files: list[str], msg: str, branch: str) -> str:
    head = commit_only(root, files, msg)
    if not push_head(root, branch):
        raise SystemExit(f"e197-score: push of {head} failed; nothing further done. If this is the start marker, no outcome "
                         "has been read: run `python -m pipeline.e197_score resume` (registration scoring.resume)")
    return head


def marker_in_history(root: Path) -> bool:
    p = _git(root, "log", "--all", "--format=%H", "--", STARTED)
    return p.returncode == 0 and bool(p.stdout.strip())


# ------------------------------------------------------------------------------------------------------------------ score

def install_dry_run_stub(fixture: Path) -> None:
    """Dry run only: pipeline.http.open_url serves the synthetic fixture instead of the network."""
    from pipeline import http

    def stub(url: str, *, timeout: float, extra_headers=None, data=None, follow_redirects=True, context=None):
        if not url.startswith("https://www2.census.gov/"):
            raise SystemExit(f"e197 dry run: the stub serves only www2.census.gov fixture paths, not {url}")
        rel = url.removeprefix("https://www2.census.gov/")
        if rel == "robots.txt":
            return _StubResponse(b"User-agent: *\nAllow: /\n", "text/plain")
        rel = rel.removeprefix("econ/bps/")
        if rel in ("County/", "State/"):
            return _StubResponse((fixture / "listing" / f"{rel[:-1]}.html").read_bytes(), "text/html")
        f = fixture / rel
        if not f.is_file():
            raise SystemExit(f"e197 dry run: no fixture file for {url}")
        return _StubResponse(f.read_bytes(), "text/plain")
    http.open_url = stub


def _setup(root: Path, mode: str, fixture: Path | None) -> dict:
    if mode == "score" and fixture is not None:
        raise SystemExit("e197-score: the real run never reads a fixture")
    if mode == "dry_run":
        if fixture is None:
            raise SystemExit("e197-score: a dry run reads only its dummy dataset (--fixture)")
        install_dry_run_stub(fixture)
    prov = archive_off()
    why = unlock_problem(root, mode)
    if why:
        raise SystemExit(f"e197-score: refused ({why})")
    if not descends_from_base(root):
        raise SystemExit(f"e197-score: refused: HEAD does not descend from {BASE_COMMIT[:12]} (registration scoring.base_commit)")
    if _git(root, "fetch", "-q", "origin").returncode:
        raise SystemExit("e197-score: refused: git fetch origin failed, so the scored-once check cannot see the remote; nothing written")
    return prov


def score(root: Path, mode: str, fixture: Path | None) -> dict:
    """The one scoring run (module header)."""
    prov = _setup(root, mode, fixture)
    if (root / RESULT).exists() or (root / STARTED).exists() or marker_in_history(root):
        raise SystemExit("e197-score: refused: E-197 is scored once (a result or start marker exists, or the marker is in the git history)")
    branch = push_preflight(root)
    lst = listings(root, mode)
    pre = preflight_urls(lst)
    dirty = tree_dirty(root)
    if dirty:
        raise SystemExit(f"e197-score: refused before the marker: the tree changed during the listing checks ({dirty[:3]})")
    unlock_sha = sha(root / UNLOCK)
    head = _git(root, "rev-parse", "HEAD", check=True).stdout.strip()
    posted = {n: lst["names"][folder][n] for folder, ns in lst["targets"].items() for n in ns}
    marker = {"experiment": EXPERIMENT, "mode": mode, "started_utc": _utc(), "git_head": head, "unlock_sha256": unlock_sha,
              "targets": lst["targets"], "posted": posted, "listings": lst["listings"], "preflight": pre,
              "rule": f"while this file or {RESULT} exists, or this file is in the git history, pipeline/e197_score.py refuses",
              "recovery": "marker committed but not pushed, no outcome read: `python -m pipeline.e197_score resume`; any failure "
                          "after an outcome file is read is committed as a stopped result (scored once, never rescored)"}
    (root / STARTED).write_text(json.dumps(marker, indent=1) + "\n")
    mc = commit_push(root, [STARTED], "E-197 start marker: the one scoring run has started (scored once; pipeline/e197_score.py)", branch)
    return _after_marker(root, mode, prov, branch, mc)


def resume(root: Path, mode: str, fixture: Path | None) -> dict:
    """The documented resume path (registration scoring.resume): the start marker is committed at HEAD but its push
    failed, and no outcome file has been read. Pushes the marker, then runs the rest of the one scoring run."""
    prov = _setup(root, mode, fixture)
    if (root / RESULT).exists():
        raise SystemExit("e197-score: refused: a result exists (scored once)")
    if not (root / STARTED).is_file():
        raise SystemExit("e197-score: refused: no start marker to resume (use score)")
    # a marker that ever reached a remote (fetched in _setup), or any marker commit other than HEAD, refuses first:
    # a pushed run is never restarted with a new local marker commit
    if _git(root, "log", "--remotes", "--format=%H", "--", STARTED).stdout.strip():
        raise SystemExit("e197-score: refused: a start marker is on the remote (pushed before); a stopped run is a recovery case under a recorded decision")
    head0 = _git(root, "rev-parse", "HEAD").stdout.strip()
    others = [c for c in _git(root, "log", "--all", "--format=%H", "--", STARTED).stdout.split() if c != head0]
    if others:
        raise SystemExit(f"e197-score: refused: another start-marker commit exists ({others[0][:12]}); resume only pushes the one marker at HEAD")
    subj = _git(root, "log", "-1", "--format=%s").stdout.strip()
    changed = [x for x in _git(root, "show", "--name-only", "--format=", "HEAD").stdout.split() if x]
    if not subj.startswith("E-197 start marker") or changed != [STARTED]:
        raise SystemExit("e197-score: refused: HEAD is not the start-marker commit; resume only pushes a marker that never left this checkout")
    branch = push_preflight(root)
    head = _git(root, "rev-parse", "HEAD", check=True).stdout.strip()
    if _git(root, "branch", "-r", "--contains", head).stdout.strip():
        raise SystemExit("e197-score: refused: the marker is already on the remote; a stopped run is a recovery case under a recorded decision")
    if (root / RAW).exists() and any(f.is_file() for f in (root / RAW).rglob("*")):
        raise SystemExit(f"e197-score: refused: files exist under {RAW}; an outcome may have been read, so this is a stopped run, not a resume")
    if not push_head(root, branch):
        raise SystemExit("e197-score: the marker push failed again; nothing read; resume again later")
    return _after_marker(root, mode, prov, branch, head)


def _after_marker(root: Path, mode: str, prov: dict, branch: str, mc: str) -> dict:
    """After the pushed marker: downloads, parse, evaluation, result. A failure after any outcome file has landed is
    committed and pushed as a stopped result (scored once: never rescored); a failure before that is a recovery case."""
    marker = json.loads((root / STARTED).read_text())
    lst = {"targets": marker["targets"], "names": {folder: {n: marker["posted"][n] for n in ns} for folder, ns in marker["targets"].items()}}
    reg = registration(root)
    fc = json.loads((root / F.FORECAST).read_text())
    shares = json.loads((root / SHARES).read_text())
    stage = "download"
    try:
        files = download_outcomes(root, mode, lst)
        stage = "parse"
        obs = parse_outcomes(root, mode, files)
        if tree_dirty(root):
            raise SystemExit("e197-score: the tree changed during the parse")
        files["tree_clean_after_parse"] = True
        stage = "evaluate"
        fetched = {k: files["files"][n]["sha256"] for k, n in (("county", targets()["County"][1]), ("state", targets()["State"][1]))}
        res = {"experiment": EXPERIMENT, "decision": json.loads((root / UNLOCK).read_text())["decision"], "mode": mode,
               "label": reg["gate_note"], "registration_sha256": sha(root / REGISTRATION), "protocol_sha256": sha(root / PROTOCOL),
               "unlock_sha256": marker["unlock_sha256"], "start_marker": {"file": STARTED, "sha256": sha(root / STARTED), "commit": mc},
               "provenance": {**prov, "listings": marker["listings"], "preflight": marker.get("preflight")}, "outcome": files,
               "masked_states_dropped": obs["masked_states_dropped"],
               "outcome_counts": {"county": obs["county_counts"], "state": obs["state_counts"]},
               "september_files_vs_e189": {
                   "county": {"e189_recorded_sha256": reg["outcome_data"]["e189_september_county_sha256"], "fetched_sha256": fetched["county"],
                              "same": reg["outcome_data"]["e189_september_county_sha256"] == fetched["county"]},
                   "state": {"e189_recorded_sha256": reg["outcome_data"]["e189_september_state_sha256"], "fetched_sha256": fetched["state"],
                             "same": reg["outcome_data"]["e189_september_state_sha256"] == fetched["state"]}}}
        res |= evaluate(reg, fc, shares, obs)
    except BaseException as e:  # noqa: BLE001 - every failure after the marker is recorded or reported
        landed = [f.relative_to(root).as_posix() for f in (root / RAW).rglob("*") if f.is_file()] if (root / RAW).exists() else []
        if not landed:
            raise SystemExit(f"e197-score: stopped at {stage} before any outcome file landed ({e}); recovery case under a recorded decision")
        stopped = {"experiment": EXPERIMENT, "mode": mode, "stopped": True, "stage": stage, "error": str(e)[-2000:],
                   "files_landed": landed, "start_marker": {"file": STARTED, "commit": mc},
                   "rule": "a stopped result: an outcome was read, so E-197 counts as scored once and is never rescored"}
        (root / RESULT).write_text(json.dumps(stopped, indent=1) + "\n")
        commit_push(root, [RESULT], f"E-197 stopped after an outcome was read ({mode}, stage {stage}); scored once, not rescored", branch)
        raise SystemExit(f"e197-score: stopped at {stage}; recorded in {RESULT} as a stopped result")
    (root / RESULT).write_text(json.dumps(res, indent=1) + "\n")
    rc = commit_push(root, [RESULT], f"E-197 scored once ({mode}): primary reading {res['readings']['primary']}", branch)
    res["result_commit"] = rc
    return res


# ---------------------------------------------------------------------------------------------------------------- dry run

def path_cases(reg: dict, fc: dict, shares: dict, draws: int = 200) -> dict:
    """Synthetic state outcomes (no real value) that drive evaluate() down each reading path: 'unflagged' (about 20% of
    each region's states far outside, the rest at the October median: pooled and regions consistent), 'flagged' (six of
    the nine Northeast states and every sixth state elsewhere far outside: pooled consistent, the Northeast inconsistent) and
    'too_wide' (every state at the median: 100% inside, inconsistent). Used by the dry run and the tests."""
    sh = shares["shares"]
    states = sorted(s for s in fc["states"] if october_share(sh, s) is not None)
    mid = {s: fc["states"][s]["2026"]["p50"] * october_share(sh, s) for s in states}
    by_region: dict[str, list[str]] = {}
    for s in states:
        by_region.setdefault(REGION.get(s, "other"), []).append(s)
    every5th = {s for ss in by_region.values() for i, s in enumerate(ss) if i % 5 == 4}
    ne_out = {s for r, ss in by_region.items() for i, s in enumerate(ss) if (r == "Northeast" and i < 6) or (r != "Northeast" and i % 6 == 5)}
    cases = {"unflagged": {s: mid[s] * (10 if s in every5th else 1) for s in states},
             "flagged": {s: mid[s] * (10 if s in ne_out else 1) for s in states},
             "too_wide": dict(mid)}
    out = {}
    for name, st in cases.items():
        obs = {"state": st, "county": {}, "masked_states_dropped": []}
        r = evaluate(reg, fc, shares, obs, draws=draws)
        out[name] = {"primary": r["readings"]["primary"], "P1": r["readings"].get("P1_state_coverage80_in_70_90"),
                     "flags": r["readings"]["group_flags"], "raised": r["per_phase"]["reports"][0]["flag"]["raised"],
                     "coverage80": r["state"]["coverage80"]}
    return out


def _fixture(fixture: Path, fc: dict, seed: int = 197) -> None:
    """Synthetic January-September and January-October files in the BPS layout (no real value), and the listings."""
    import random
    rng = random.Random(seed)
    yy = YEAR % 100
    for d in ("County", "State", "listing"):
        (fixture / d).mkdir(parents=True)
    hdr = "Survey,FIPS,FIPS,Region,Division,County,,1-unit\nDate,State,County,Code,Code,Name,Bldgs,Units,Value\n \n"
    sep, octo, st9, st10 = [], [], {}, {}
    for g, c in sorted(fc["counties"].items()):
        u9 = int(round(c["2026"]["p50"] * 0.7 * math.exp(rng.gauss(0, 0.6))))
        u10 = u9 + int(round(c["2026"]["p50"] * 0.08 * math.exp(rng.gauss(0, 0.8))))
        st9[g[:2]] = st9.get(g[:2], 0) + u9
        st10[g[:2]] = st10.get(g[:2], 0) + u10
        for rows, u, m in ((sep, u9, PREV), (octo, u10, MONTH)):
            meas = [0, u, 0] + [0] * 9
            rows.append(",".join([f"{YEAR}{m:02d}", g[:2], g[2:], "1", "1", "Dummy County", *map(str, meas + meas)]))
    (fixture / "County" / f"co{yy}{PREV:02d}y.txt").write_text(hdr + "\n".join(sep) + "\n")
    (fixture / "County" / f"co{yy}{MONTH:02d}y.txt").write_text(hdr + "\n".join(octo) + "\n")
    for m, st in ((PREV, st9), (MONTH, st10)):
        srows = [",".join([f"{YEAR}{m:02d}", s, "1", "1", "Dummy State", *map(str, [0, u, 0] + [0] * 9 + [0, u, 0] + [0] * 9)]) for s, u in sorted(st.items())]
        (fixture / "State" / f"st{yy}{m:02d}y.txt").write_text(hdr + "\n".join(srows) + "\n")
    for folder, pre in (("County", "co"), ("State", "st")):
        rows = "".join(f'<tr><td><a href="{pre}{yy}{m:02d}y.txt">{pre}{yy}{m:02d}y.txt</a></td>'
                       f'<td align="right">2026-11-25 08:00  </td><td align="right">1.2M</td></tr>\n' for m in range(1, MONTH + 1))
        (fixture / "listing" / f"{folder}.html").write_text(f"<html><body><table>\n{rows}</table></body></html>\n")


def _prepare_clone(root: Path, head: str, branch: str, where: Path, step) -> tuple[Path, Path, str]:
    """A throwaway clone of HEAD with its own bare remote, the branch tracking phase3/cross-validation, the
    registration copy committed and pushed, and a dummy review record and dry-run unlock committed and pushed."""
    where.mkdir(parents=True, exist_ok=True)
    bare, clone = where / "remote.git", where / "clone"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(root), str(clone)], check=True, capture_output=True)
    _git(clone, "checkout", "-q", "-B", branch, head, check=True)
    _git(clone, "remote", "set-url", "origin", str(bare), check=True)
    _git(clone, "config", "core.hooksPath", ".githooks", check=True)
    for link in ("node_modules", ".venv"):  # the checkout's environments, kept out of the clone's status
        if (root / link).exists() and not (clone / link).exists():
            (clone / link).symlink_to((root / link).resolve())
            with (clone / ".git/info/exclude").open("a") as fh:
                fh.write(f"/{link}\n")
    _git(clone, "push", "-q", "origin", f"{head}:refs/heads/{INTEGRATION}", check=True)
    _git(clone, "fetch", "-q", "origin", check=True)
    _git(clone, "branch", "-q", f"--set-upstream-to=origin/{INTEGRATION}", branch, check=True)
    step("clone, bare remote, branch tracks origin/phase3/cross-validation", True)
    # the clone's copy of the registration gets its G-F dry_run_commit (the cloned commit) and status REGISTERED,
    # so the shared unlock lints and accepts it there; the repository's registration is untouched
    reg = registration(clone)
    reg["guards"]["G-F"]["dry_run_commit"] = head
    reg["status"] = "REGISTERED (dry-run clone copy; never in the repository)"
    (clone / REGISTRATION).write_text(json.dumps(reg, indent=1, ensure_ascii=False) + "\n")
    rc = commit_push(clone, [REGISTRATION], "E-197 dry run: registration copy", branch)
    step("commit and push through the hooks (Rules Gate with gitleaks and the R20 lint)", True, rc)
    bad = subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.e197_score", "check", "dry_run"], cwd=clone, capture_output=True, text=True)
    step("unlock refused before the review record and unlock exist", bad.returncode != 0, bad.stdout[-400:])
    review = {"commit": rc, "reviewer": "DRY RUN DUMMY (throwaway clone; never in the repository)",
              "date": dt.date.today().isoformat(), "findings": [], "verdict": "cleared for scoring"}
    (clone / REVIEWS).mkdir(parents=True, exist_ok=True)
    (clone / REVIEWS / f"{rc}.json").write_text(json.dumps(review, indent=1) + "\n")
    unlock = expected_fields(clone, "dry_run") | {"decision": "D-000", "scoring_commit": rc}
    (clone / UNLOCK).write_text(json.dumps(unlock, indent=1) + "\n")
    coauthor = "Co-Authored-By: Claude Opus 5.5 <" + "noreply" + "@" + "anthropic.com>"  # split: no address literal in code (R5)
    msg = f"E-197 dry run: review record and scoring unlock (mode dry_run)\n\n{coauthor}\n"
    log = clone / "docs/AI-USE-LOG.md"
    log.write_text(log.read_text() + f"| {dt.date.today().isoformat()} | Claude Code / Claude Opus 5.5 | E-197 dry run: G-G review "
                   "record and scoring unlock (throwaway clone) | dummy review; never in the repository |\n")
    _git(clone, "add", "--", f"{REVIEWS}/{rc}.json", UNLOCK, "docs/AI-USE-LOG.md", check=True)
    c = subprocess.run(["git", "-C", str(clone), "commit", "-q", "-m", msg], capture_output=True, text=True)
    if c.returncode:
        step("review and unlock commit with the co-author line and an appended AI-USE-LOG row through the hooks", False, c.stdout + c.stderr)
    uc = _git(clone, "rev-parse", "HEAD", check=True).stdout.strip()
    pu = _git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    ok = subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.e197_score", "check", "dry_run"], cwd=clone, capture_output=True, text=True)
    step("review and unlock commit through the hooks, pushed; the shared unlock accepts it",
         ok.returncode == 0 and pu.returncode == 0, uc + " " + ok.stdout[-600:] + pu.stderr[-300:])
    return clone, bare, uc


def dry_run(root: Path = ROOT, keep: bool = False) -> dict:
    """The full scoring path on a dummy dataset in a throwaway clone (module header). Returns the dry-run record."""
    if _git(root, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        raise SystemExit("e197 dry-run: commit first (the dry run clones HEAD)")
    head = _git(root, "rev-parse", "HEAD", check=True).stdout.strip()
    branch = SCORING_BRANCH  # the clone scores on the registered branch, as the real run must
    tmp = Path(tempfile.mkdtemp(prefix="e197-dry-run-"))
    steps: list[dict] = []

    def step(name: str, ok: bool, detail: str = "") -> None:
        steps.append({"step": name, "ok": ok, **({"detail": detail[-600:]} if detail else {})})
        if not ok:
            raise SystemExit(f"e197 dry-run: step {name} failed\n{detail[-3000:]}")
    try:
        fixture = tmp / "fixture"
        clone, bare, uc = _prepare_clone(root, head, branch, tmp / "main_run", step)
        for bad in ("main", INTEGRATION, "x/e197-score", "f5/validation"):
            _git(clone, "checkout", "-q", "-B", bad, uc, check=True)
            pb = subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.e197_score", "preflight"], cwd=clone, capture_output=True, text=True)
            _git(clone, "checkout", "-q", branch, check=True)
            _git(clone, "branch", "-q", "-D", bad, check=True)
            step(f"the branch guard refuses branch {bad}", pb.returncode != 0 and "refused" in (pb.stdout + pb.stderr), (pb.stdout + pb.stderr)[-300:])
        fc = json.loads((clone / F.FORECAST).read_text())
        cases = path_cases(registration(clone), fc, json.loads((clone / SHARES).read_text()))
        step("reading paths on synthetic outcomes: unflagged consistent, consistent flagged (Northeast), too wide inconsistent",
             cases["unflagged"]["primary"] == "consistent" and not cases["unflagged"]["raised"]
             and cases["flagged"]["primary"] == "consistent, flagged" and cases["flagged"]["raised"]
             and cases["flagged"]["flags"] == ["census_region=Northeast"] and cases["too_wide"]["primary"] == "inconsistent",
             json.dumps(cases))
        _fixture(fixture, fc)
        env_cmd = ["uv", "run", "--frozen", "python", "-m", "pipeline.e197_score", "score", "--mode", "dry_run", "--fixture", str(fixture)]
        arch = clone / "data/archive"
        before = set(arch.rglob("*")) if arch.exists() else set()
        env = {k: v for k, v in os.environ.items() if k != ARCHIVE_ENV}  # the scorer must turn the archive off itself
        p = subprocess.run(env_cmd, cwd=clone, capture_output=True, text=True, env=env)
        step("scorer through pipeline.http (open_url stubbed with the synthetic files): listings before the marker, "
             "marker commit and push, downloads and parse, result commit and push", p.returncode == 0, p.stdout + p.stderr)
        res = json.loads((clone / RESULT).read_text())
        after = set(arch.rglob("*")) if arch.exists() else set()
        clean = not tree_dirty(clone)
        ok2 = (res["outcome"].get("tree_clean_after_download") is True and res["outcome"].get("tree_clean_after_parse") is True
               and clean and after == before and res["provenance"]["release_archive"].startswith("off")
               and len(res["outcome"]["files"]) == 4
               and all(f.get("sha256") and f.get("bytes") and f.get("fetched_utc") and f.get("url") for f in res["outcome"]["files"].values()))
        step("tree clean through download and parse; archive off; URL, UTC time, bytes and SHA-256 recorded for the four files", ok2,
             json.dumps({"clean": clean, "archive_new_files": len(after - before)})[:600])
        remote_log = _git(bare, "log", "--format=%s", branch).stdout
        step("marker and result are on the remote branch", "E-197 start marker" in remote_log and "E-197 scored once" in remote_log, remote_log[:400])
        p2 = subprocess.run(env_cmd, cwd=clone, capture_output=True, text=True)
        step("a second run is refused (scored once)", p2.returncode != 0 and "refused" in (p2.stdout + p2.stderr), (p2.stdout + p2.stderr)[-400:])
        (clone / RESULT).unlink()
        (clone / STARTED).unlink()
        _git(clone, "commit", "-q", "-am", "dry run: delete result and marker")
        p3 = subprocess.run(env_cmd, cwd=clone, capture_output=True, text=True)
        step("deleting the marker does not re-arm the scorer", p3.returncode != 0 and "refused" in (p3.stdout + p3.stderr), (p3.stdout + p3.stderr)[-400:])
        real = unlock_problem(clone, "score")
        step("the dry-run unlock never unlocks a real score", real is not None, str(real))
        # ---- the documented resume path: the marker push fails once (a pre-push hook blocks any push carrying the
        # marker while a flag file exists), the scorer stops with the marker committed locally and nothing read; resume
        # pushes it and finishes the one run
        c2, b2, _ = _prepare_clone(root, head, branch, tmp / "resume_run", step)
        flag, hooks = tmp / "block_marker_push", tmp / "hooks_resume"
        hooks.mkdir()
        for h in ("pre-commit", "commit-msg"):
            (hooks / h).symlink_to(c2 / ".githooks" / h)
        (hooks / "pre-push").write_text("#!/bin/sh\ninput=$(cat)\n"
                                        f"if [ -f '{flag}' ]; then\n"
                                        "  echo \"$input\" | while read l ls r rs; do\n"
                                        f"    if git cat-file -e \"$ls:{STARTED}\" 2>/dev/null; then exit 1; fi\n"
                                        "  done || { echo 'dry run: marker push blocked' >&2; exit 1; }\n"
                                        "fi\n"
                                        f"if [ -n \"$input\" ]; then printf '%s\\n' \"$input\" | exec sh '{c2}/.githooks/pre-push' \"$@\"; "
                                        f"else exec sh '{c2}/.githooks/pre-push' \"$@\" < /dev/null; fi\n")
        (hooks / "pre-push").chmod(0o755)
        _git(c2, "config", "core.hooksPath", str(hooks), check=True)
        flag.write_text("block\n")
        fx2 = tmp / "fixture_resume"
        _fixture(fx2, fc)
        cmd2 = ["uv", "run", "--frozen", "python", "-m", "pipeline.e197_score"]
        q1 = subprocess.run([*cmd2, "score", "--mode", "dry_run", "--fixture", str(fx2)], cwd=c2, capture_output=True, text=True, env=env)
        local_marker = (c2 / STARTED).is_file() and not _git(c2, "branch", "-r", "--contains", "HEAD").stdout.strip()
        raw_empty = not ((c2 / RAW).exists() and any(f.is_file() for f in (c2 / RAW).rglob("*")))
        step("a failed marker push stops the scorer with the marker committed locally, nothing read, and points to resume",
             q1.returncode != 0 and "resume" in (q1.stdout + q1.stderr) and local_marker and raw_empty, (q1.stdout + q1.stderr)[-400:])
        flag.unlink()
        q2 = subprocess.run([*cmd2, "resume", "--mode", "dry_run", "--fixture", str(fx2)], cwd=c2, capture_output=True, text=True, env=env)
        log2 = _git(b2, "log", "--format=%s", branch).stdout
        step("resume pushes the marker and finishes the one run (result on the remote)",
             q2.returncode == 0 and (c2 / RESULT).is_file() and "E-197 start marker" in log2 and "E-197 scored once" in log2, (q2.stdout + q2.stderr)[-400:])
        q3 = subprocess.run([*cmd2, "resume", "--mode", "dry_run", "--fixture", str(fx2)], cwd=c2, capture_output=True, text=True, env=env)
        step("a second resume is refused", q3.returncode != 0 and "refused" in (q3.stdout + q3.stderr), (q3.stdout + q3.stderr)[-300:])
        # ---- the stopped-result path: the October county file is a server refusal page, so the parse stops after the
        # outcome files have landed; the scorer commits and pushes a stopped result, and any later run is refused
        c3, b3, _ = _prepare_clone(root, head, branch, tmp / "stopped_run", step)
        fx3 = tmp / "fixture_stopped"
        _fixture(fx3, fc)
        (fx3 / "County" / targets()["County"][0]).write_text("<html><body>Request Rejected</body></html>\n")
        s1 = subprocess.run([*cmd2, "score", "--mode", "dry_run", "--fixture", str(fx3)], cwd=c3, capture_output=True, text=True, env=env)
        sres = json.loads((c3 / RESULT).read_text()) if (c3 / RESULT).is_file() else {}
        log3 = _git(b3, "log", "--format=%s", branch).stdout
        step("a failure after the outcome files land is committed and pushed as a stopped result",
             s1.returncode != 0 and sres.get("stopped") is True and sres.get("stage") == "parse" and bool(sres.get("files_landed"))
             and "E-197 stopped after an outcome was read" in log3, (s1.stdout + s1.stderr)[-400:] + json.dumps(sres)[:300])
        s2 = subprocess.run([*cmd2, "score", "--mode", "dry_run", "--fixture", str(fx3)], cwd=c3, capture_output=True, text=True, env=env)
        s3 = subprocess.run([*cmd2, "resume", "--mode", "dry_run", "--fixture", str(fx3)], cwd=c3, capture_output=True, text=True, env=env)
        step("after a stopped result, score and resume are both refused (scored once)",
             s2.returncode != 0 and s3.returncode != 0 and "refused" in (s2.stdout + s2.stderr) and "refused" in (s3.stdout + s3.stderr),
             (s2.stdout + s2.stderr)[-200:] + (s3.stdout + s3.stderr)[-200:])
        return {"experiment": EXPERIMENT, "result": "pass", "commit": head, "branch": branch, "ran_utc": _utc(),
                "what": "pipeline/e197_score.py dry-run: the full scoring path on a dummy dataset in a throwaway clone with a bare remote",
                "code_manifest": {rel: sha(root / rel) for rel in CODE_MANIFEST},
                "forecast_sha256": sha(root / F.FORECAST), "shares_sha256": sha(root / SHARES),
                "registration_sha256": sha(root / REGISTRATION),
                "reading_paths": cases,
                "dummy_result": {"rows": res["rows"], "primary": res["readings"]["primary"],
                                 "protocol_v2_result": res["readings"]["protocol_v2_result"]},
                "steps": steps}
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["score", "resume", "dry-run", "check", "fields", "preflight"])
    ap.add_argument("check_mode", nargs="?", choices=MODES, default="score")
    ap.add_argument("--mode", choices=MODES, default="score", help="score only: dry_run is used inside the dry run's clone")
    ap.add_argument("--fixture", default=None)
    ap.add_argument("--keep", action="store_true", help="dry-run: keep the throwaway clone")
    a = ap.parse_args()
    if a.cmd == "check":
        why = unlock_problem(ROOT, a.check_mode)
        print("valid" if why is None else f"locked: {why}")
        return 0 if why is None else 1
    if a.cmd == "fields":
        print(json.dumps(expected_fields(ROOT, a.check_mode), indent=1))
        return 0
    if a.cmd == "preflight":
        print(f"branch {push_preflight(ROOT)} passes the branch guard")
        return 0
    if a.cmd in ("score", "resume"):
        res = (score if a.cmd == "score" else resume)(ROOT, a.mode, Path(a.fixture) if a.fixture else None)
        print(f"wrote {RESULT}: primary reading {res['readings']['primary']}; protocol v2 {res['readings']['protocol_v2_result']}", file=sys.stderr)
        return 0
    rec = dry_run(ROOT, a.keep)
    (ROOT / DRY_RUN).write_text(json.dumps(rec, indent=1) + "\n")
    print(f"wrote {DRY_RUN}: {rec['result']} on {rec['commit']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
