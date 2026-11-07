"""E-189 scoring (docs/E189-REGISTRATION.md; D-337): the one score of the 2026 year-to-date check, and its dry run.

What:   `score` (the real run, `make e189-score`): REFUSES unless validation/accuracy/e189_scoring_unlock.json is valid in
        mode "score" (pipeline/e189_unlock.py), the result and the start marker do not exist, the marker is in no commit,
        the branch is a named branch tracking origin/phase3/cross-validation (or its own origin branch) and a dry-run push
        of HEAD succeeds. Then, once:
          1. writes the start marker validation/accuracy/e189_scoring_started.json, commits it and pushes it (explicit
             refspec) before any 2026 value is read; a failed commit or push stops the run with nothing read;
          2. reads the County and State directory listings (file names and posting times only) and sets M, the latest month
             m with both co26{mm}y.txt and st26{mm}y.txt posted (registration section 2); refuses if M < 6;
          3. downloads those two files through pipeline.http (the source guard), parses them with sealed county-years and
             sealed state-years dropped before their measures are read (pipeline/g1_data.py, pipeline/sealed.py), and drops
             any state pipeline/no_inspection.py masks at that time;
          4. evaluate(): every registered metric for both arms (section 4), the readings and the verdict (section 5);
          5. writes validation/accuracy/e189_result.json, commits it with the downloaded files' SHA-256 and pushes it.
        `dry-run` (`make e189-dry-run`): the same path end to end on a dummy dataset in a throwaway clone of HEAD, with
        its own bare remote: the branch tracks phase3/cross-validation there, the repository hooks run on every commit
        (Rules Gate, gitleaks), the unlock is a mode "dry_run" unlock bound to dummy D-336 forecasts, a dummy audit and a
        dummy review record, the outcome files are synthetic files in the BPS layout, and the scorer commits and pushes
        the marker and the result, then must refuse a second run. Writes validation/accuracy/e189/dry_run.json (the commit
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
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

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
SIZE_EDGES = (20, 100, 1000)  # D-207 bins on the as-of five-year total 2021-2025


def size_band(t5: float) -> str:
    return "under_20" if t5 < 20 else "20_to_100" if t5 <= 100 else "100_to_1000" if t5 <= 1000 else "over_1000"


# ------------------------------------------------------------------------------------------------------------------ data

def latest_month(county: dict[str, str], state: dict[str, str]) -> int | None:
    """The latest month m with both co26{mm}y.txt and st26{mm}y.txt posted (registration section 2)."""
    ok = [m for m in range(1, 13) if f"co{YEAR % 100}{m:02d}y.txt" in county and f"st{YEAR % 100}{m:02d}y.txt" in state]
    return max(ok) if ok else None


def outcome_files(root: Path, mode: str, fixture: Path | None) -> dict:
    """Listings, M and the two outcome files on disk (refused before a valid unlock)."""
    U.refuse("e189 outcome files", root, mode)
    if mode == "dry_run":
        if fixture is None:
            raise SystemExit("e189-score: a dry run reads only its dummy dataset (--fixture)")
        lists = json.loads((fixture / "listing.json").read_text())
        src = {"County": fixture / "County", "State": fixture / "State"}
    else:
        if fixture is not None:
            raise SystemExit("e189-score: the real run never reads a fixture")
        from pipeline.g1_data import listing
        lists = {"County": listing(BPS + "County/"), "State": listing(BPS + "State/")}
        src = None
    m = latest_month(lists["County"], lists["State"])
    if m is None or m < MIN_MONTH:
        raise SystemExit(f"e189-score: refused: the latest month with both year-to-date files posted is {m}; E-189 needs {MIN_MONTH} or later")
    out = {"month": m, "files": {}}
    for folder, name in (("County", f"co{YEAR % 100}{m:02d}y.txt"), ("State", f"st{YEAR % 100}{m:02d}y.txt")):
        dest = root / RAW / folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src is not None:
            shutil.copyfile(src[folder] / name, dest)
        else:
            from pipeline.http import download
            download(BPS + f"{folder}/{name}", dest)
        out["files"][folder] = {"file": name, "url": BPS + f"{folder}/{name}", "posted": lists[folder][name],
                                "sha256": hashlib.sha256(dest.read_bytes()).hexdigest(), "path": dest.relative_to(root).as_posix()}
    return out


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

def wis_log(y: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Weighted interval score on log(x + 1): median and the nine central intervals p05-p95 ... p45-p55 (alpha 0.1-0.9)."""
    ly, lq = np.log1p(y), np.log1p(q)
    tot = 0.5 * np.abs(ly - lq[:, 9])
    for k in range(9):
        a = 0.1 * (k + 1)
        lo, hi = lq[:, k], lq[:, 18 - k]
        tot = tot + (a / 2) * ((hi - lo) + (2 / a) * np.maximum(lo - ly, 0) + (2 / a) * np.maximum(ly - hi, 0))
    return tot / 9.5


def row_stats(y: np.ndarray, q: np.ndarray, lo80=None, hi80=None, lo50=None, hi50=None) -> dict[str, np.ndarray]:
    lo80 = q[:, 1] if lo80 is None else lo80
    hi80 = q[:, 17] if hi80 is None else hi80
    lo50 = q[:, 4] if lo50 is None else lo50
    hi50 = q[:, 14] if hi50 is None else hi50
    return {"in80": ((y >= lo80) & (y <= hi80)).astype(float), "in50": ((y >= lo50) & (y <= hi50)).astype(float),
            "err": np.log((y + 1) / (q[:, 9] + 1)), "wis": wis_log(y, q), "zero": (y == 0).astype(float)}


def summary(st: dict[str, np.ndarray], idx: np.ndarray | None = None) -> dict:
    s = {k: (v if idx is None else v[idx]) for k, v in st.items()}
    if not len(s["in80"]):
        return {"rows": 0}
    return {"rows": int(len(s["in80"])), "coverage80": float(s["in80"].mean()), "coverage50": float(s["in50"].mean()),
            "median_log_error": float(np.median(s["err"])), "wis": float(s["wis"].mean()), "zeros": int(s["zero"].sum())}


def boot_index(clusters: np.ndarray, draws: int, seed: int) -> list[np.ndarray]:
    """State-cluster bootstrap: each draw resamples states with replacement, carrying all their rows."""
    rng = np.random.default_rng(seed)
    uniq = np.unique(clusters)
    rows = {c: np.flatnonzero(clusters == c) for c in uniq}
    out = []
    for _ in range(draws):
        pick = rng.choice(uniq, size=len(uniq), replace=True)
        out.append(np.concatenate([rows[c] for c in pick]))
    return out


def ci(vals: list[float]) -> list[float]:
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


def band_reading(point: float, lo: float, hi: float, band=(0.70, 0.90)) -> str:
    """consistent: point inside the band; inconsistent: point outside and the 95% interval clear of the band; else inconclusive."""
    if band[0] <= point <= band[1]:
        return "consistent"
    if hi < band[0] or lo > band[1]:
        return "inconsistent"
    return "inconclusive"


def level_block(y, qs: dict, clusters, boots, scale) -> dict:
    """Per arm: point summaries, bootstrap intervals; and the paired D-336 minus freeze-3 comparison."""
    out: dict = {"arms": {}}
    stats = {a: row_stats(y, scale(q)) for a, q in qs.items()}
    for a, st in stats.items():
        pt = summary(st)
        bs = [summary(st, b) for b in boots]
        pt["intervals95"] = {k: ci([b[k] for b in bs]) for k in ("coverage80", "coverage50", "median_log_error", "wis")}
        out["arms"][a] = pt
    if "d336" in stats and "freeze3" in stats:
        d, f = stats["d336"], stats["freeze3"]

        def dist(st, idx=None):
            v = st["in80"] if idx is None else st["in80"][idx]
            return abs(v.mean() - 0.8) * 100

        def wrel(idx=None):
            a, b = (d["wis"], f["wis"]) if idx is None else (d["wis"][idx], f["wis"][idx])
            return a.mean() / b.mean() - 1
        dd = [dist(d, b) - dist(f, b) for b in boots]
        wr = [wrel(b) for b in boots]
        out["paired"] = {"coverage80_distance_points_d336_minus_freeze3": float(dist(d) - dist(f)), "interval95": ci(dd),
                         "one_sided_lower95": float(np.percentile(dd, 5)),
                         "wis_relative_d336_vs_freeze3": float(wrel()), "wis_relative_interval95": ci(wr)}
    return out


def evaluate(reg: dict, fc: dict[str, dict], shares: dict, obs: dict, month: int, draws: int | None = None) -> dict:
    """Every registered metric and reading (registration sections 4 and 5). fc: {arm: forecast doc}."""
    sec = reg["metrics"]
    draws = draws or sec["bootstrap"]["draws"]
    seed = sec["bootstrap"]["seed"]
    arms = list(fc)
    sh = shares["shares"]
    # ---- county rows: in every arm's forecast, in the outcome file, with a share (sealed rows never reached here)
    common = set.intersection(*(set(d["counties"]) for d in fc.values()))
    geo = sorted(g for g in obs["county"] if g in common and g[:2] in sh)
    drops = {"forecast_counties_not_in_outcome_file": len(common - set(obs["county"])),
             "outcome_counties_not_in_forecast": len(set(obs["county"]) - common)}
    base = fc[arms[0]]["counties"]
    y = np.array([obs["county"][g]["units"] for g in geo], float)
    cl = np.array([g[:2] for g in geo])
    s_pri = np.array([sh[g[:2]][str(month)]["share"] for g in geo])
    s_sen = np.array([sh[g[:2]][str(month)]["share_2022_2024"] for g in geo])
    env = {k: np.array([sh[g[:2]][str(month)]["envelope"][k] for g in geo]) for k in ("p10", "p25", "p75", "p90")}
    qa = {a: np.array([[fc[a]["counties"][g]["2026"][k] for k in QK] for g in geo], float) for a in arms}
    boots = boot_index(cl, draws, seed)
    res: dict = {"month": month, "rows": {"county": len(geo), "county_states": int(len(np.unique(cl))), **drops}}
    res["county"] = level_block(y, qa, cl, boots, lambda q: q * s_pri[:, None])
    # ---- guard G-A: per group (county type, census region, as-of size band), 80% county coverage per arm
    groups = {"county_type": [base[g]["type"] for g in geo], "census_region": [REGION.get(g[:2], "other") for g in geo],
              "size_band": [size_band(base[g]["t5"]) for g in geo]}
    gmin = sec["groups"]["min_rows"], sec["groups"]["min_states"]
    res["groups"] = {}
    flags = []
    for gname, lab in groups.items():
        lab = np.array(lab)
        res["groups"][gname] = {}
        for v in sorted(set(lab)):
            idx = np.flatnonzero(lab == v)
            cell = {"rows": int(len(idx)), "states": int(len(np.unique(cl[idx])))}
            if cell["rows"] < gmin[0] or cell["states"] < gmin[1]:
                cell["reading"] = "too few rows or states to read (reported, never flagged)"
            gb = boot_index(cl[idx], draws, seed + 1)
            for a in arms:
                st = row_stats(y[idx], qa[a][idx] * s_pri[idx, None])
                pt = st["in80"].mean()
                lo, hi = ci([st["in80"][b].mean() for b in gb])
                r = band_reading(pt, lo, hi)
                cell[a] = {"coverage80": float(pt), "interval95": [lo, hi], "coverage50": float(st["in50"].mean()),
                           "median_log_error": float(np.median(st["err"])), "reading": r}
                if a == "d336" and r == "inconsistent" and "reading" not in cell:
                    flags.append(f"{gname}={v}")
            res["groups"][gname][v] = cell
    # ---- state level: states whose year-to-date file row survived the seal, in every arm
    sgeo = sorted(s for s in obs["state"] if all(s in d["states"] for d in fc.values()) and s in sh)
    if sgeo:
        ys = np.array([obs["state"][s]["units"] for s in sgeo], float)
        ss = np.array([sh[s][str(month)]["share"] for s in sgeo])
        qs = {a: np.array([[fc[a]["states"][s]["2026"][k] for k in QK] for s in sgeo], float) for a in arms}
        sb = boot_index(np.array(sgeo), draws, seed + 2)
        res["state"] = level_block(ys, qs, np.array(sgeo), sb, lambda q: q * ss[:, None])
    res["rows"]["states"] = len(sgeo)
    # ---- sensitivities (reported, never gating)
    sens: dict = {}
    sens["share_2022_2024"] = {a: summary(row_stats(y, qa[a] * s_sen[:, None])) for a in arms}
    sens["share_envelope"] = {a: summary(row_stats(y, qa[a] * s_pri[:, None], lo80=qa[a][:, 1] * env["p10"], hi80=qa[a][:, 17] * env["p90"],
                                                    lo50=qa[a][:, 4] * env["p25"], hi50=qa[a][:, 14] * env["p75"])) for a in arms}
    rep = np.array([obs["county"][g]["rep_units"] for g in geo], dtype=object)
    full = np.array([r is not None and (yy == 0 or r >= 0.9 * yy) for r, yy in zip(rep, y)])
    idx = np.flatnonzero(full)
    sens["reported_90pct_subset"] = {a: summary(row_stats(y[idx], qa[a][idx] * s_pri[idx, None])) for a in arms}
    tot_u = float(sum(obs["county"][g]["units"] for g in geo))
    tot_r = float(sum((obs["county"][g]["rep_units"] or 0) for g in geo))
    sens["imputed_share_of_units"] = 1 - tot_r / tot_u if tot_u else None
    if len(arms) == 2:
        p50 = [abs(fc["d336"]["counties"][g]["2026"]["p50"] - fc["freeze3"]["counties"][g]["2026"]["p50"]) / (fc["freeze3"]["counties"][g]["2026"]["p50"] + 1) for g in geo]
        sens["median_check_max_relative_p50_difference"] = float(max(p50)) if p50 else None
    res["sensitivity"] = sens
    res["readings"] = readings(reg, res, flags)
    return res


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
        p1 = band_reading(d["coverage80"], *d["intervals95"]["coverage80"])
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
    out["secondary"] = {f"{lvl}_{a}_coverage80": band_reading(v["coverage80"], *v["intervals95"]["coverage80"])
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
    why = U.unlock_problem(root, mode)
    if why:
        raise SystemExit(f"e189-score: refused ({why}); docs/E189-REGISTRATION.md section 8")
    if (root / U.RESULT).exists() or (root / U.STARTED).exists() or marker_in_history(root):
        raise SystemExit("e189-score: refused: E-189 is scored once (a result or start marker exists, or the marker is in the git history)")
    branch = push_preflight(root)
    unlock_sha = U.sha(root / U.UNLOCK)
    head = _git(root, "rev-parse", "HEAD", check=True).stdout.strip()
    marker = {"experiment": "E-189", "mode": mode, "started_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
              "git_head": head, "unlock_sha256": unlock_sha,
              "rule": "while this file or validation/accuracy/e189_result.json exists, or this file is in the git history, pipeline/e189_score.py refuses"}
    (root / U.STARTED).write_text(json.dumps(marker, indent=1) + "\n")
    mc = commit_push(root, [U.STARTED], "E-189 start marker: the one scoring run has started (scored once; pipeline/e189_score.py)", branch)
    reg = U.registration(root)
    from pipeline import e189_forecasts as F
    fc = {a: json.loads((root / F.forecast_path(a)).read_text()) for a in reg["arms"]}
    shares = json.loads((root / U.SHARES).read_text())
    files = outcome_files(root, mode, fixture)
    obs = parse_outcomes(root, mode, files)
    res = {"experiment": "E-189", "decision": json.loads((root / U.UNLOCK).read_text())["decision"], "mode": mode,
           "label": "one partial year, one period: at most consistent or inconsistent with the registered bar",
           "registration_sha256": U.sha(root / U.REGISTRATION), "protocol_sha256": U.sha(root / U.PROTOCOL), "unlock_sha256": unlock_sha,
           "start_marker": {"file": U.STARTED, "sha256": U.sha(root / U.STARTED), "commit": mc},
           "outcome": files, "masked_states_dropped": obs["masked_states_dropped"]}
    res |= evaluate(reg, fc, shares, obs, files["month"])
    (root / U.RESULT).write_text(json.dumps(res, indent=1) + "\n")
    rc = commit_push(root, [U.RESULT], f"E-189 scored once ({mode}): primary reading {res['readings']['primary']}", branch)
    res["result_commit"] = rc
    return res


# ---------------------------------------------------------------------------------------------------------------- dry run

def _fixture(clone: Path, fixture: Path, fc: dict, month: int, seed: int = 189) -> None:
    """Synthetic year-to-date files in the BPS layout (no real value): each county's annual median x 0.7 x lognormal noise."""
    rng = np.random.default_rng(seed)
    (fixture / "County").mkdir(parents=True)
    (fixture / "State").mkdir(parents=True)
    hdr = "Survey,FIPS,FIPS,Region,Division,County,,1-unit\nDate,State,County,Code,Code,Name,Bldgs,Units,Value\n \n"
    rows, st = [], {}
    for g, c in sorted(fc["counties"].items()):
        u = int(round(c["2026"]["p50"] * 0.7 * math.exp(rng.normal(0, 0.6))))
        st[g[:2]] = st.get(g[:2], 0) + u
        meas = [0, u, 0] + [0] * 9
        rows.append(",".join([f"{YEAR}{month:02d}", g[:2], g[2:], "1", "1", "Dummy County", *map(str, meas + meas)]))
    (fixture / "County" / f"co{YEAR % 100}{month:02d}y.txt").write_text(hdr + "\n".join(rows) + "\n")
    srows = [",".join([f"{YEAR}{month:02d}", s, "1", "1", "Dummy State", *map(str, [0, u, 0] + [0] * 9 + [0, u, 0] + [0] * 9)]) for s, u in sorted(st.items())]
    (fixture / "State" / f"st{YEAR % 100}{month:02d}y.txt").write_text(hdr + "\n".join(srows) + "\n")
    names = {"County": {f"co{YEAR % 100}{m:02d}y.txt": "2026-10-28 08:00" for m in range(1, month + 1)},
             "State": {f"st{YEAR % 100}{m:02d}y.txt": "2026-10-28 08:00" for m in range(1, month + 1)}}
    (fixture / "listing.json").write_text(json.dumps(names))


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
        # dummy D-336 arm (freeze-3 quantiles widened in log space: synthetic), dummy audit, both frozen like the real ones
        f3 = json.loads((clone / F.forecast_path("freeze3")).read_text())
        d = json.loads(json.dumps(f3)) | {"arm": "d336", "dry_run_dummy": "synthetic: freeze-3 quantiles widened by 1.2 in log(x + 1) about the median"}
        for blk in (d["counties"], d["states"]):
            for v in blk.values():
                for y in F.YEARS:
                    m = math.log1p(v[y]["p50"])
                    v[y] = {k: round(math.expm1(m + 1.2 * (math.log1p(x) - m)), 2) for k, x in v[y].items()}
        (clone / F.forecast_path("d336")).write_text(json.dumps(d, sort_keys=True) + "\n")
        F.append_ledger("d336", clone)
        reg = U.registration(clone)
        audit = {"experiment": "E-189", "status": "DRY RUN DUMMY", "components": [
            {"id": c["id"], "relevant": True, "development_by_phase": {ph: {"county_coverage80": "dummy"} for ph in ("expansion", "bust", "turn")}}
            for c in reg["arms_spec"]["d336"]["components"]]}
        (clone / U.AUDIT).write_text(json.dumps(audit, indent=1) + "\n")
        rc = commit_push(clone, [F.forecast_path("d336"), F.LEDGER, U.AUDIT], "E-189 dry run: dummy D-336 forecast and audit", branch)
        step("commit and push the dummy arm through the hooks (Rules Gate, gitleaks)", True, rc)
        review = {"commit": rc, "experiment": "E-189", "reviewer": "dry run dummy", "verdict": "dummy"}
        (clone / U.REVIEWS).mkdir(parents=True, exist_ok=True)
        (clone / U.REVIEWS / f"{rc}.json").write_text(json.dumps(review, indent=1) + "\n")
        commit_push(clone, [f"{U.REVIEWS}/{rc}.json"], "E-189 dry run: dummy review record", branch)
        unlock = U.expected_fields(clone, "dry_run") | {"decision": "D-337", "reviewed_commit": rc}
        (clone / U.UNLOCK).write_text(json.dumps(unlock, indent=1) + "\n")
        uc = commit_push(clone, [U.UNLOCK], "E-189 dry run: scoring unlock (mode dry_run)", branch)
        step("unlock commit through the hooks (gitleaks on the SHA-256 manifest)", True, uc)
        _fixture(clone, fixture, f3, month=9)
        env_cmd = ["uv", "run", "--frozen", "python", "-m", "pipeline.e189_score", "score", "--mode", "dry_run", "--fixture", str(fixture)]
        p = subprocess.run(env_cmd, cwd=clone, capture_output=True, text=True)
        step("scorer: marker commit and push, outcome read, result commit and push", p.returncode == 0, p.stdout + p.stderr)
        res = json.loads((clone / U.RESULT).read_text())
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
               "registration_sha256": U.sha(root / U.REGISTRATION),
               "dummy_result": {"month": res["month"], "rows": res["rows"], "primary": res["readings"]["primary"],
                                "protocol_v2_result": res["readings"]["protocol_v2_result"]},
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
        print(f"wrote {U.RESULT}: primary reading {res['readings']['primary']}; protocol v2 {res['readings']['protocol_v2_result']}", file=sys.stderr)
        return 0
    rec = dry_run(ROOT, a.keep)
    (ROOT / U.DRY_RUN).write_text(json.dumps(rec, indent=1) + "\n")
    print(f"wrote {U.DRY_RUN}: {rec['result']} on {rec['commit']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
