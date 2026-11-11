"""E-193 scorer (validation/registrations/e193_registration.json; lane P): development readings, dry run and the score.

What:   `dev`      the G-E component audit on the fit window (development data, already seen): for each development
                   outcome year y (2019 to 2024), both arms are fit on the earlier fit years and read on year y; pooled
                   Brier skill and mean within-state AUC gain, overall and by Census region, for the rebuilt layer and
                   for each change C2 to C10 switched off (C1, the one basis, has no switch). Writes
                   validation/builder_econ/e193/g_e_component_audit.json.
        `dry-run`  guard G-F on synthetic September 2026 year-to-date place files in the BPS layout (identifiers of the
                   2025 annual files, values from a fixed synthetic rule, seed 193) and a dummy frozen layer, in a
                   throwaway clone with a bare remote: commit through the hooks (Rules Gate, gitleaks), push, branch
                   tracking origin/phase3/cross-validation, the shared unlock refused before and accepted after a
                   dummy review record; then the scoring path (reader, fit, evaluate) on the synthetic rows with
                   pipeline.http.open_url stubbed. Writes validation/builder_econ/e193/dry_run.json.
        `score`    the single registered score of tranche A: refuses unless pipeline.scoring_unlock holds for E-193;
                   writes the start marker, downloads the four September 2026 files and the SOC public use file (P6;
                   both gated, archive off) through pipeline/e193_place_reader, parses tranche A only, evaluates, writes the result.
Fit:    logit with standardized inputs, each |b| at most 3 (G-D estimated_capped), fit window outcome years 2016 to 2024:
        outcome years 2010 to 2015 are left out (recorded): the benchmark's population growth needs two ACS 5-year
        releases five years apart posted by the origin, and the first release (2005-2009) was posted in December 2010,
        so the first origin with both is 2015 (outcome 2016).
Usage:  uv run --frozen python -m pipeline.e193_score dev | dry-run | score
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import random
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/builder_econ/e193"
WORK = ROOT / "outputs/e193"
FIT_YEARS = tuple(range(2016, 2025))
LEFT_OUT = {y: "no five-year ACS population growth posted by the origin (first 5-year release posted December 2010)" for y in range(2010, 2016)}
DEV_YEARS = tuple(range(2019, 2025))
CAP = 3.0
S_FLOOR = 0.001  # logit(S) needs S in (0, 1): S is clipped to [0.001, 0.999] (below one lot cell in a thousand)
VARIANTS = ("full", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9", "C10")
REGION = {**{s: "Northeast" for s in ("09", "23", "25", "33", "44", "50", "34", "36", "42")},
          **{s: "Midwest" for s in ("17", "18", "26", "39", "55", "19", "20", "27", "29", "31", "38", "46")},
          **{s: "South" for s in ("10", "11", "12", "13", "24", "37", "45", "51", "54", "01", "21", "28", "47", "05", "22", "40", "48")},
          **{s: "West" for s in ("04", "08", "16", "30", "32", "35", "49", "56", "02", "06", "15", "41", "53")}}
INTEGRATION = "phase3/cross-validation"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------------------------- rows

def universe(year: int, kind: str = "sep_ytd", raw: Path | None = None, values: bool = True, root: Path = ROOT, tranches=("A", "B")) -> list[dict]:
    """Places with a FIPS place code and population 5,000 or more in the year's file, after the reader's drops; one row
    per place (the first row of a place listed in more than one county)."""
    from pipeline.e193_place_reader import read_rows
    out, seen = [], set()
    for r in read_rows(kind, [year], values=values, raw=raw, root=root, tranches=tranches)[year]:
        if (r["pop"] or 0) >= 5000 and r["fips"] not in seen:
            seen.add(r["fips"])
            out.append(r)
    return out


def past_shares(year: int) -> dict[str, float]:
    """Share of the five years y-6 to y-2 in which the place authorized a 2-4 unit building (annual place files)."""
    from pipeline.e193_place_reader import read_rows
    yrs = list(range(year - 6, year - 1))
    built: dict[str, set] = defaultdict(set)
    seen: set[str] = set()
    for y, rows in read_rows("annual", yrs).items():
        for r in rows:
            if r["fips"]:
                seen.add(r["fips"])
                if r["bldgs"]["2"] + r["bldgs"]["3-4"] > 0:
                    built[r["fips"]].add(y)
    return {f: len(built[f]) / 5 for f in seen}


def inputs(origin: int) -> dict:
    return json.loads((WORK / f"place_inputs_{origin}.json").read_text())


def assemble(year: int, urows: list[dict], S: dict[str, dict], past: dict[str, float], X: dict) -> list[dict]:
    """One record per place: outcome (if values), benchmark inputs, S variants, groups. Rows without inputs dropped and counted."""
    out = []
    for r in urows:
        p, k = X["places"].get(r["fips"]), X["counties"].get(r["county"])
        key = f"{year}:{r['fips']}"
        s = S.get(key)
        if not p or not k or not s or not (p.get("pop") and p.get("pop_partner") and p.get("hu")):
            continue
        rec = {"key": key, "year": year, "fips": r["fips"], "state": r["state"], "county": r["county"], "region": REGION[r["state"]],
               "cls": k["cls"], "past": past.get(r["fips"], 0.0), "growth": math.log(p["pop"] / p["pop_partner"]), "size": math.log(p["hu"]),
               "detached": p.get("detached") or 0, "S": s}
        if "bldgs" in r:
            b2, b34 = r["bldgs"]["2"], r["bldgs"]["3-4"]
            rec |= {"y": int(b2 + b34 > 0), "y2": int(b2 > 0), "y34": int(b34 > 0), "bldgs24": b2 + b34}
        out.append(rec)
    return out


# ---------------------------------------------------------------------------------------------- fit

def logit(s: float) -> float:
    s = min(1 - S_FLOOR, max(S_FLOOR, s))
    return math.log(s / (1 - s))


def _solve(A: list[list[float]], b: list[float]) -> list[float]:
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[piv] = M[piv], M[c]
        if abs(M[c][c]) < 1e-12:
            M[c][c] = 1e-12
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]
                for j in range(c, n + 1):
                    M[r][j] -= f * M[c][j]
    return [M[i][n] / M[i][i] for i in range(n)]


def features(rows: list[dict], arm: str, variant: str = "full") -> list[list[float]]:
    out = []
    for r in rows:
        x = [r["past"], r["growth"], r["size"]]
        if arm == "rebuilt":
            x.append(logit(r["S"][variant]))
        out.append(x)
    return out


def fit(rows: list[dict], arm: str, variant: str = "full", ykey: str = "y") -> dict:
    """Capped logit: inputs standardized on the fit rows, Newton steps projected onto |b| <= CAP (intercept free)."""
    X = features(rows, arm, variant)
    k = len(X[0])
    mu = [sum(x[j] for x in X) / len(X) for j in range(k)]
    sd = [max(1e-9, math.sqrt(sum((x[j] - mu[j]) ** 2 for x in X) / len(X))) for j in range(k)]
    Z = [[1.0] + [(x[j] - mu[j]) / sd[j] for j in range(k)] for x in X]
    y = [r[ykey] for r in rows]
    b = [0.0] * (k + 1)
    for _ in range(50):
        g = [0.0] * (k + 1)
        H = [[1e-6 if i == j else 0.0 for j in range(k + 1)] for i in range(k + 1)]
        for z, t in zip(Z, y):
            eta = sum(bi * zi for bi, zi in zip(b, z))
            p = 1 / (1 + math.exp(-max(-30, min(30, eta))))
            w = p * (1 - p)
            for i in range(k + 1):
                g[i] += (t - p) * z[i]
                for j in range(i, k + 1):
                    H[i][j] += w * z[i] * z[j]
        for i in range(k + 1):
            for j in range(i):
                H[i][j] = H[j][i]
        step = _solve(H, g)
        nb = [b[0] + step[0]] + [max(-CAP, min(CAP, b[i] + step[i])) for i in range(1, k + 1)]
        if max(abs(a - c) for a, c in zip(nb, b)) < 1e-9:
            b = nb
            break
        b = nb
    return {"arm": arm, "variant": variant, "coef": b, "mu": mu, "sd": sd, "capped": [abs(v) >= CAP - 1e-9 for v in b[1:]], "rows": len(rows)}


def prob_of(m: dict, rows: list[dict]) -> list[float]:
    X = features(rows, m["arm"], m["variant"])
    out = []
    for x in X:
        eta = m["coef"][0] + sum(c * (v - mu) / sd for c, v, mu, sd in zip(m["coef"][1:], x, m["mu"], m["sd"]))
        out.append(1 / (1 + math.exp(-max(-30, min(30, eta)))))
    return out


# ---------------------------------------------------------------------------------------------- metrics

def brier(y, p):
    return sum((a - b) ** 2 for a, b in zip(y, p)) / len(y)


def auc(y, p):
    pos = [b for a, b in zip(y, p) if a == 1]
    neg = [b for a, b in zip(y, p) if a == 0]
    if not pos or not neg:
        return None
    allv = sorted([(v, 1) for v in pos] + [(v, 0) for v in neg])
    rank, i, rs = 0.0, 0, 0.0
    while i < len(allv):
        j = i
        while j < len(allv) and allv[j][0] == allv[i][0]:
            j += 1
        r = (i + j + 1) / 2
        rs += r * sum(1 for t in allv[i:j] if t[1] == 1)
        i = j
    return (rs - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def readings(rows: list[dict], pb: list[float], pc: list[float]) -> dict:
    y = [r["y"] for r in rows]
    bs = 1 - brier(y, pc) / brier(y, pb) if brier(y, pb) > 0 else None
    by_state = defaultdict(list)
    for i, r in enumerate(rows):
        by_state[r["state"]].append(i)
    gains = []
    for s, ix in by_state.items():
        a_b, a_c = auc([y[i] for i in ix], [pb[i] for i in ix]), auc([y[i] for i in ix], [pc[i] for i in ix])
        if a_b is not None and a_c is not None:
            gains.append(a_c - a_b)
    return {"brier_skill": bs, "auc_gain": sum(gains) / len(gains) if gains else None, "rows": len(rows), "states": len(by_state), "built_share": sum(y) / len(y) if y else None}


def by_region(rows, pb, pc) -> dict:
    out = {}
    for reg in ("Northeast", "Midwest", "South", "West"):
        ix = [i for i, r in enumerate(rows) if r["region"] == reg]
        if ix:
            out[reg] = readings([rows[i] for i in ix], [pb[i] for i in ix], [pc[i] for i in ix])
    return out


def bootstrap(rows, pb, pc, draws=2000, seed=20261110) -> dict:
    """State-cluster bootstrap: one-sided 95% lower bounds (5th percentile) of Brier skill and AUC gain."""
    rng = random.Random(seed)
    states = sorted({r["state"] for r in rows})
    idx = defaultdict(list)
    for i, r in enumerate(rows):
        idx[r["state"]].append(i)
    bs, ag = [], []
    for _ in range(draws):
        pick = [s for _ in states for s in [rng.choice(states)]]
        ix = [i for s in pick for i in idx[s]]
        sub = [dict(rows[i], state=f"{rows[i]['state']}#{n}") for n, s in enumerate(pick) for i in idx[s]]
        rd = readings(sub, [pb[i] for i in ix], [pc[i] for i in ix])
        if rd["brier_skill"] is not None:
            bs.append(rd["brier_skill"])
        if rd["auc_gain"] is not None:
            ag.append(rd["auc_gain"])
    q = lambda v: sorted(v)[int(0.05 * len(v))] if v else None
    return {"brier_skill_lower95": q(bs), "auc_gain_lower95": q(ag), "draws": draws, "seed": seed}


def calibration(rows, pc) -> dict:
    def c1(ix, key="y"):
        e = sum(pc[i] for i in ix)
        return sum(rows[i][key] for i in ix) / e if e > 0 else None
    allix = list(range(len(rows)))
    out = {"pooled": c1(allix)}
    for g in ("rural", "suburban", "urban"):
        ix = [i for i in allix if rows[i]["cls"] == g]
        out[g] = {"c1": c1(ix) if ix else None, "rows": len(ix), "states": len({rows[i]["state"] for i in ix})}
    return out


def c2_slope(rows, variant="full") -> dict:
    pts = [(math.log(max(S_FLOOR, r["S"][variant])), math.log((r["bldgs24"] + 0.5) / max(1, r["detached"]) * 1000)) for r in rows if r.get("detached")]
    if len(pts) < 3:
        return {"slope": None}
    mx, my = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    return {"slope": sum((p[0] - mx) * (p[1] - my) for p in pts) / sxx if sxx > 0 else None, "rows": len(pts)}


# ---------------------------------------------------------------------------------------------- the layer (node)

def stage(origin: int, rows: list[dict], variants=("full",), central=False, out: Path | None = None) -> dict:
    """Run tools/pencils_check.ts for the rows (identifiers only)."""
    WORK.mkdir(parents=True, exist_ok=True)
    rf = WORK / f"rows_{origin}_{'c' if central else 'd'}.json"
    rf.write_text(json.dumps([{"key": r["key"], "fips": r["fips"], "county": r["county"], "state": r["state"]} for r in rows]))
    of = out or WORK / f"s_{origin}_{'central' if central else 'draws'}.json"
    cmd = ["node", "tools/pencils_check.ts", "--origin", str(origin), "--rows", str(rf), "--out", str(of), "--variants", ",".join(variants)]
    if central:
        cmd.append("--central")
    subprocess.run(cmd, cwd=ROOT, check=True)
    return json.loads(of.read_text())


# ---------------------------------------------------------------------------------------------- dev (G-E)

def dev(central: bool = False) -> dict:
    """The component audit (module docstring). S averaged over the registered draws for every variant (C2 needs the draws)."""
    data: dict[int, list[dict]] = {}
    U = {}
    procs = []
    for y in FIT_YEARS:  # the layer runs for every origin at once (one node process each)
        U[y] = universe(y)
        for r in U[y]:
            r["key"] = f"{y}:{r['fips']}"
        rf, of = WORK / f"rows_dev_{y - 1}.json", WORK / f"s_dev_{y - 1}.json"
        rf.write_text(json.dumps([{"key": r["key"], "fips": r["fips"], "county": r["county"], "state": r["state"]} for r in U[y]]))
        cmd = ["node", "tools/pencils_check.ts", "--origin", str(y - 1), "--rows", str(rf), "--out", str(of), "--variants", ",".join(VARIANTS)]
        procs.append(subprocess.Popen(cmd + (["--central"] if central else []), cwd=ROOT))
    if any(p.wait() for p in procs):
        raise SystemExit("e193 dev: the layer failed for an origin")
    for y in FIT_YEARS:
        data[y] = assemble(y, U[y], json.loads((WORK / f"s_dev_{y - 1}.json").read_text())["rows"], past_shares(y), inputs(y - 1))
    audit = {}
    for v in VARIANTS:
        pooled_rows, pb_all, pc_all = [], [], []
        for y in DEV_YEARS:
            train = [r for yy in FIT_YEARS if yy < y for r in data[yy]]
            mb, mc = fit(train, "incumbent"), fit(train, "rebuilt", v)
            test = data[y]
            pooled_rows += test
            pb_all += prob_of(mb, test)
            pc_all += prob_of(mc, test)
        audit[v] = {"pooled": readings(pooled_rows, pb_all, pc_all), "by_region": by_region(pooled_rows, pb_all, pc_all),
                    "calibration": calibration(pooled_rows, pc_all), "c2": c2_slope(pooled_rows, v)}
    full = audit["full"]
    table = []
    for comp in ("C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9", "C10"):
        if comp == "C1":
            table.append({"component": "C1", "readings": {"brier_skill": full["pooled"]["brier_skill"], "auc_gain": full["pooled"]["auc_gain"]},
                          "by_region": {k: {"brier_skill": v["brier_skill"], "auc_gain": v["auc_gain"]} for k, v in full["by_region"].items()},
                          "note": "no switch: the one basis is the frame every other change sits on; the rebuilt layer's own readings are shown"})
            continue
        a = audit[comp]
        table.append({"component": comp, "readings": {"brier_skill": a["pooled"]["brier_skill"], "auc_gain": a["pooled"]["auc_gain"]},
                      "contribution": {"brier_skill": _diff(full["pooled"]["brier_skill"], a["pooled"]["brier_skill"]), "auc_gain": _diff(full["pooled"]["auc_gain"], a["pooled"]["auc_gain"])},
                      "by_region": {k: {"brier_skill": v["brier_skill"], "auc_gain": v["auc_gain"]} for k, v in a["by_region"].items()},
                      "note": "readings with this change switched off (tools/pencils_check.ts variant); contribution = rebuilt minus switched off"})
    rec = {"experiment": "E-193", "guard": "G-E", "label": "development data (fit window, already seen); not a test",
           "design": f"rolling origin: for each outcome year in {DEV_YEARS[0]} to {DEV_YEARS[-1]}, both arms fit on the earlier fit years "
                     f"({FIT_YEARS[0]} on) and read on that year; readings pooled over those years",
           "fit_years": list(FIT_YEARS), "left_out": LEFT_OUT, "s_basis": "central draw" if central else "draws",
           "rows_by_year": {y: len(v) for y, v in data.items()}, "rebuilt": full, "component_audit": table, "variants": audit,
           "terms_sha256": sha(ROOT / "turbo/assumptions/rebuild_r2r3_v2.yaml"), "made_by": "pipeline/e193_score.py dev"}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "g_e_component_audit.json").write_text(json.dumps(rec, indent=1) + "\n")
    return rec


def _diff(a, b):
    return None if a is None or b is None else a - b


# ---------------------------------------------------------------------------------------------- evaluate (test)

def evaluate(fit_rows: list[dict], test_rows: list[dict], p6: dict | None = None) -> dict:
    mb, mc = fit(fit_rows, "incumbent"), fit(fit_rows, "rebuilt")
    pb, pc = prob_of(mb, test_rows), prob_of(mc, test_rows)
    rd, boot = readings(test_rows, pb, pc), bootstrap(test_rows, pb, pc)
    reg = by_region(test_rows, pb, pc)
    cal = calibration(test_rows, pc)
    m2 = {k: fit(fit_rows, "rebuilt", ykey=k) for k in ("y2", "y34")}
    for k, m in m2.items():
        pk = prob_of(m, test_rows)
        e = sum(pk)
        cal[k] = {"c1": sum(r[k] for r in test_rows) / e if e > 0 else None, "rows": len(test_rows)}
    c2 = c2_slope(test_rows)
    comps = {
        "P1_brier_skill": rd["brier_skill"] is not None and rd["brier_skill"] >= 0.02 and (boot["brier_skill_lower95"] or -1) > 0,
        "P2_auc_gain": (boot["auc_gain_lower95"] or -1) > 0,
        "P3_calibration": cal["pooled"] is not None and 0.90 <= cal["pooled"] <= 1.11 and all(
            (g["c1"] is not None and 0.80 <= g["c1"] <= 1.25) for kk, g in cal.items() if kk != "pooled" and (g.get("rows", 0) >= 100)),
        "P4_slope": c2["slope"] is not None and 0.67 <= c2["slope"] <= 1.5,
        "P5_regions": all((v["brier_skill"] is None or v["brier_skill"] >= -0.01) and (v["auc_gain"] is None or v["auc_gain"] >= -0.02) for v in reg.values()),
        "P6_soc_component": None if p6 is None else p6["pass"],
        "P7_no_exception": True,
    }
    return {"p6": p6, "coefficients": {"incumbent": mb, "rebuilt": mc}, "readings": rd, "bootstrap": boot, "by_region": reg, "calibration": cal, "c2": c2, "components": comps}


# ---------------------------------------------------------------------------------------------- P6 (SOC public use file)

DIVISION = {**{s: 1 for s in ("09", "23", "25", "33", "44", "50")}, **{s: 2 for s in ("34", "36", "42")},
            **{s: 3 for s in ("17", "18", "26", "39", "55")}, **{s: 4 for s in ("19", "20", "27", "29", "31", "38", "46")},
            **{s: 5 for s in ("10", "11", "12", "13", "24", "37", "45", "51", "54")}, **{s: 6 for s in ("01", "21", "28", "47")},
            **{s: 7 for s in ("05", "22", "40", "48")}, **{s: 8 for s in ("04", "08", "16", "30", "32", "35", "49", "56")},
            **{s: 9 for s in ("02", "06", "15", "41", "53")}}


def _wmedian(pairs):
    pairs = sorted(pairs)
    tot, acc = sum(w for _, w in pairs), 0.0
    for v, w in pairs:
        acc += w
        if acc >= tot / 2:
            return v
    return None


def soc_division_medians(path: Path, year: int = 2025) -> dict[int, float]:
    """Weighted median sales price (SLPR, WEIGHT) of new single-family houses sold in `year` (SALE yyyymm), by Census
    division (DIV 1 to 9); variable names from the SOC microdata documentation (socmicro_info.pdf)."""
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    it = wb.worksheets[0].iter_rows(values_only=True)
    head = [str(h).strip().upper() for h in next(it)]
    ix = {k: head.index(k) for k in ("SLPR", "DIV", "SALE", "WEIGHT")}
    by = defaultdict(list)
    for r in it:
        try:
            sale, price, div, w = int(r[ix["SALE"]] or 0), float(r[ix["SLPR"]] or 0), int(r[ix["DIV"]] or 0), float(r[ix["WEIGHT"]] or 0)
        except (TypeError, ValueError):
            continue
        if sale // 100 == year and price > 0 and 1 <= div <= 9 and w > 0:
            by[div].append((price, w))
    return {d: _wmedian(v) for d, v in sorted(by.items())}


def p6_component(test_rows: list[dict], X: dict, soc: dict[int, float]) -> dict:
    """The layer's new single-family value (place median value x its new-unit value premium) by division, median over
    the test places, against the SOC median: pass in at least 7 of 9 divisions within a factor of 1.25."""
    lay = defaultdict(list)
    for r in test_rows:
        p = X["places"].get(r["fips"])
        if p and p.get("value") and p.get("valuePremium"):
            lay[DIVISION[r["state"]]].append(p["value"] * p["valuePremium"])
    out = {}
    for d in range(1, 10):
        v = sorted(lay.get(d, []))
        m = v[len(v) // 2] if v else None
        ratio = m / soc[d] if m and soc.get(d) else None
        out[d] = {"layer": m, "soc": soc.get(d), "ratio": ratio, "within_1_25": ratio is not None and 1 / 1.25 <= ratio <= 1.25}
    n = sum(x["within_1_25"] for x in out.values())
    return {"divisions": out, "within": n, "pass": n >= 7}


# ---------------------------------------------------------------------------------------------- dry run (G-F)

def _git(root: Path, *a: str, check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True, check=check)


def synthetic_files(dest: Path, seed: int = 193) -> int:
    """September 2026 year-to-date place files in the BPS layout: identifiers of the 2025 annual files, values from a
    fixed synthetic rule (a place builds a 2-unit building with probability 0.3, a 3-4 unit building with 0.15)."""
    import csv
    from pipeline.e193_place_reader import ANNUAL_RAW, REGIONS
    rng = random.Random(seed)
    dest.mkdir(parents=True, exist_ok=True)
    n = 0
    for rr in REGIONS:
        src = ANNUAL_RAW / f"{rr}2025a.txt"
        with src.open(newline="", encoding="latin-1") as f:
            lines = f.read().splitlines()
        out = lines[:3]
        for line in lines[3:]:
            rec = next(csv.reader([line]))
            if len(rec) < 30 or not rec[0].strip().isdigit():
                continue
            b2, b34 = int(rng.random() < 0.3), int(rng.random() < 0.15)
            vals = [rng.randint(0, 9), 0, 0, b2, 2 * b2, 0, b34, 3 * b34, 0, 0, 0, 0]
            rec = ["202609", *rec[1:17], *map(str, vals), *map(str, vals)]
            out.append(",".join(rec))
            n += 1
        (dest / f"{rr}2609y.txt").write_text("\n".join(out) + "\n", encoding="latin-1")
    return n


def _dry_soc(clone: Path, test_rows: list[dict], X: dict) -> tuple[bool, dict | None]:
    import io
    import openpyxl
    from pipeline import e193_place_reader as RD, http
    try:
        RD.fetch_soc_puf(root=Path(tempfile.mkdtemp()))
        return False, None  # must refuse outside an unlocked checkout
    except RD.TestWindowRefused:
        pass
    rng = random.Random(193)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["SLPR", "DIV", "SALE", "WEIGHT"])
    for _ in range(2000):
        ws.append([rng.randint(250, 600) * 1000, rng.randint(1, 9), 202500 + rng.randint(1, 12), 30.0])
    buf = io.BytesIO()
    wb.save(buf)
    body = buf.getvalue()

    class _R:
        def __init__(self, b, ct):
            import email.message
            self._b, self.status, self._p = b, 200, 0
            self.headers = email.message.Message()
            self.headers["Content-Length"] = str(len(b))
            self.headers["Content-Type"] = ct

        def read(self, n=-1):
            c = self._b[self._p:] if n is None or n < 0 else self._b[self._p:self._p + n]
            self._p += len(c)
            return c

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    real = http.open_url

    def stub(url, *, timeout, extra_headers=None, data=None, follow_redirects=True, context=None):
        if url.endswith("/robots.txt"):
            return _R(b"User-agent: *\nAllow: /\n", "text/plain")
        if url == RD.SOC_PUF:
            return _R(body, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        raise SystemExit(f"e193 dry run: the stub serves only the SOC file, not {url}")
    http.open_url = stub
    old_raw = RD.TEST_RAW
    RD.TEST_RAW = Path(tempfile.mkdtemp()) / "raw_asof"
    try:
        rec = RD.fetch_soc_puf(root=clone)
        p6 = p6_component(test_rows, X, soc_division_medians(RD.TEST_RAW / "soc25.xlsx"))
        return bool(rec.get("sha256")) and len(p6["divisions"]) == 9, p6
    finally:
        http.open_url = real
        RD.TEST_RAW = old_raw


def dry_run(root: Path = ROOT, keep: bool = False) -> dict:
    from pipeline import scoring_unlock as SU
    dirty = [ln for ln in _git(root, "status", "--porcelain", "--untracked-files=no").stdout.splitlines() if "validation/release_archive" not in ln]
    if dirty:  # a running download may touch the release archive records only; the clone takes HEAD either way
        raise SystemExit("e193 dry-run: commit first (the dry run clones HEAD)")
    head = _git(root, "rev-parse", "HEAD", check=True).stdout.strip()
    branch = _git(root, "symbolic-ref", "--short", "HEAD").stdout.strip()
    tmp = Path(tempfile.mkdtemp(prefix="e193-dry-run-"))
    steps: list[dict] = []

    def step(name: str, ok: bool, detail: str = "") -> None:
        steps.append({"step": name, "ok": bool(ok), **({"detail": detail[-500:]} if detail else {})})
    try:
        bare, clone = tmp / "remote.git", tmp / "clone"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(root), str(clone)], check=True, capture_output=True)
        _git(clone, "checkout", "-q", "-B", branch, head, check=True)
        _git(clone, "remote", "set-url", "origin", str(bare), check=True)
        _git(clone, "config", "core.hooksPath", ".githooks", check=True)
        _git(clone, "push", "-q", "origin", f"{head}:refs/heads/{INTEGRATION}", check=True)
        _git(clone, "fetch", "-q", "origin", check=True)
        _git(clone, "branch", "-q", f"--set-upstream-to=origin/{INTEGRATION}", branch, check=True)
        up = _git(clone, "rev-parse", "--abbrev-ref", "@{upstream}").stdout.strip()
        step("branch_tracking: the clone's branch tracks origin/phase3/cross-validation (bare remote)", up == f"origin/{INTEGRATION}", up)
        # commit through the hooks: the clone's registration copy turns REGISTERED with dummy G-E readings and its G-F commit
        reg = json.loads((clone / "validation/registrations/e193_registration.json").read_text())
        for row in reg["guards"]["G-E"]["component_audit"]:
            row["readings"] = {"brier_skill": 0.0, "auc_gain": 0.0}
            row["by_region"] = {"Northeast": 0.0}
        reg["guards"]["G-F"]["dry_run_commit"] = head
        reg["guards"]["G-D"]["builder_judgments"] = "dry-run clone copy: values in turbo/assumptions/rebuild_r2r3_v2.yaml"
        reg["status"] = "REGISTERED (dry-run clone copy with dummy G-E readings; never in the repository)"
        (clone / "validation/registrations/e193_registration.json").write_text(json.dumps(reg, indent=1, ensure_ascii=False) + "\n")
        coauthor = "Co-Authored-By: Claude Opus 5.5 <" + "noreply" + "@" + "anthropic.com>"
        log = clone / "docs/AI-USE-LOG.md"
        log.write_text(log.read_text() + f"| {dt.date.today().isoformat()} | Claude Code / Claude Opus 5.5 | E-193 dry run: registration copy (throwaway clone) | dummy; never in the repository |\n")
        _git(clone, "add", "-A", check=True)
        c = subprocess.run(["git", "-C", str(clone), "-c", "user.email=" + "paul" + "@" + "plexion.com", "commit", "-q", "-m", f"E-193 dry run: registration copy\n\n{coauthor}\n"], capture_output=True, text=True)
        step("commit: through the repository hooks (Rules Gate, R20 lint, gitleaks in pre-commit)", c.returncode == 0, c.stdout + c.stderr)
        rc = _git(clone, "rev-parse", "HEAD", check=True).stdout.strip()
        gl = subprocess.run(["gitleaks", "git", "--log-opts", f"{head}..{rc}", "--no-banner", str(clone)], capture_output=True, text=True)
        step("gitleaks: no leak in the dry-run commits", gl.returncode == 0, gl.stdout + gl.stderr)
        pu = _git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        _git(clone, "branch", "-q", f"--set-upstream-to=origin/{INTEGRATION}", branch)
        step("push: through the pre-push hook to the bare remote", pu.returncode == 0, pu.stderr)
        unlock = "validation/accuracy/e193_scoring_unlock.json"
        before = SU.unlock_problems(unlock, experiment="E-193", root=clone)
        step("unlock: refused before the review record and unlock exist", bool(before), "; ".join(before)[:400])
        review = {"commit": rc, "reviewer": "DRY RUN DUMMY (throwaway clone; never in the repository)", "date": dt.date.today().isoformat(),
                  "findings": [], "verdict": "cleared for scoring"}
        (clone / "validation/reviews").mkdir(parents=True, exist_ok=True)
        (clone / f"validation/reviews/{rc}.json").write_text(json.dumps(review, indent=1) + "\n")
        (clone / unlock).parent.mkdir(parents=True, exist_ok=True)
        (clone / unlock).write_text(json.dumps({"experiment": "E-193", "decision": "D-393", "scoring_commit": rc, "dry_run_commit": head,
                                                "registration": "validation/registrations/e193_registration.json",
                                                "registration_sha256": sha(clone / "validation/registrations/e193_registration.json")}, indent=1) + "\n")
        log.write_text(log.read_text() + f"| {dt.date.today().isoformat()} | Claude Code / Claude Opus 5.5 | E-193 dry run: review record and unlock (throwaway clone) | dummy review; never in the repository |\n")
        _git(clone, "add", "-A", check=True)
        c2 = subprocess.run(["git", "-C", str(clone), "-c", "user.email=" + "paul" + "@" + "plexion.com", "commit", "-q", "-m", f"E-193 dry run: review record and unlock\n\n{coauthor}\n"], capture_output=True, text=True)
        _git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        after = SU.unlock_problems(unlock, experiment="E-193", allowed_after=("validation/accuracy/e193_scoring_started.json",), root=clone)
        step("unlock: the shared unlock accepts the dummy review and unlock in the clone", c2.returncode == 0 and not after, (c2.stdout + c2.stderr + "; ".join(after))[:500])
        # scoring path on synthetic rows (no 2026 value exists in this run)
        fx = tmp / "fixture"
        n = synthetic_files(fx)
        marker = clone / "validation/accuracy/e193_scoring_started.json"
        marker.write_text(json.dumps({"experiment": "E-193", "dry_run": True}) + "\n")
        log.write_text(log.read_text() + f"| {dt.date.today().isoformat()} | Claude Code / Claude Opus 5.5 | E-193 dry run: start marker (throwaway clone) | dummy; never in the repository |\n")
        _git(clone, "add", "-A", check=True)
        c3 = subprocess.run(["git", "-C", str(clone), "-c", "user.email=" + "paul" + "@" + "plexion.com", "commit", "-q", "-m", f"E-193 dry run: start marker\n\n{coauthor}\n"], capture_output=True, text=True)
        p3 = _git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        step("start marker committed through the hooks and pushed before any 2026 file is read", c3.returncode == 0 and p3.returncode == 0, c3.stdout + c3.stderr + p3.stderr)
        from pipeline import e193_place_reader as RD
        u = universe(2026, raw=fx, root=clone, tranches=("A",))
        step("reader: synthetic 2026 rows of tranche A parsed only after the unlock and marker; tranche B refused", bool(u), f"{len(u)} tranche A places of {n} synthetic rows")
        try:
            universe(2026, raw=fx, root=clone, tranches=("A", "B"))
            step("reader: tranche B refused without its fresh registration", False)
        except RD.TestWindowRefused as e:
            step("reader: tranche B refused without its fresh registration", True, str(e)[:200])
        rng = random.Random(193)
        dummy_S = {f"2026:{r['fips']}": {"full": rng.random()} for r in u}
        X = inputs(2025) if (WORK / "place_inputs_2025.json").exists() else None
        if X is None:
            step("evaluate: dummy layer on the synthetic rows", False, "outputs/e193/place_inputs_2025.json missing")
        else:
            test_rows = assemble(2026, u, dummy_S, {}, X)
            fit_rows = []
            for r in test_rows:
                fr = dict(r, y=int(rng.random() < 0.3), y2=int(rng.random() < 0.25), y34=int(rng.random() < 0.1))
                fit_rows.append(fr)
            # P6 through the gated fetch with pipeline.http.open_url stubbed to serve a synthetic SOC file (no real value)
            soc_ok, p6 = _dry_soc(clone, test_rows, X)
            step("P6: SOC file fetched only through the gated path (refused before the unlock, served by the stub after), division medians and the 7 of 9 rule computed", soc_ok, json.dumps(p6.get("within") if p6 else None))
            res = evaluate(fit_rows, test_rows, p6)
            step("evaluate: both arms fit, every gating component computed on the dummy rows", all(k in res["components"] for k in ("P1_brier_skill", "P5_regions")),
                 json.dumps(res["readings"])[:300])
        rec = {"experiment": "E-193", "result": "pass" if all(s["ok"] for s in steps) else "fail", "commit": head, "branch": branch,
               "ran_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
               "what": "pipeline/e193_score.py dry-run: commit, push, gitleaks, branch tracking and unlock in a throwaway clone with a bare remote; reader and evaluate on synthetic September 2026 files (seed 193) with a dummy layer",
               "dataset": {"synthetic_rows": n, "seed": 193, "rule": "2-unit building with probability 0.3, 3-4 unit with 0.15; identifiers of the 2025 annual files"},
               "outcome_block": "imputed block (the first of the two value blocks: Bldgs, Units, Value for 1, 2, 3-4, 5+), as the BPS place file layout carries it; the reported block is the second",
               "steps": steps}
        return rec
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------------------------- score (tranche A, once)

def score(root: Path = ROOT) -> dict:
    """The single registered score of tranche A (never run by lane P)."""
    from pipeline.e193_place_reader import STARTED, UNLOCK, fetch_test_files
    from pipeline.scoring_unlock import require_scoring_unlock
    info = require_scoring_unlock(UNLOCK, experiment="E-193", allowed_after=(STARTED,), root=root)
    result = OUT / "e193_result_tranche_A.json"
    if result.exists() or (root / STARTED).exists():
        raise SystemExit("e193 score: refused: scored once (the result or the start marker exists)")
    (root / STARTED).write_text(json.dumps({"experiment": "E-193", "tranche": "A", "utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), **info}, indent=1) + "\n")
    from pipeline.e193_place_reader import fetch_soc_puf
    files = fetch_test_files(root, tranches=("A",))
    files["soc_puf"] = fetch_soc_puf(root)
    u = universe(2026, root=root, tranches=("A",))
    for r in u:
        r["key"] = f"2026:{r['fips']}"
    X = inputs(2025)
    S = json.loads((WORK / "s_2025_draws.json").read_text())["rows"]
    test_rows = assemble(2026, u, S, past_shares(2026), X)
    fit_rows = [r for y in FIT_YEARS for r in assemble(y, universe(y), json.loads((WORK / f"s_dev_{y - 1}.json").read_text())["rows"], past_shares(y), inputs(y - 1))]
    p6 = p6_component(test_rows, X, soc_division_medians(ROOT / "data/raw_asof/e193/soc25.xlsx"))
    res = {"experiment": "E-193", "registration": "E-193", "tranche": "A", "unlock": info, "files": files, **evaluate(fit_rows, test_rows, p6)}
    c = res["components"]
    res["pass"] = all(v is True for k, v in c.items())
    result.write_text(json.dumps(res, indent=1) + "\n")
    return res


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "dev":
        r = dev()
        print(json.dumps({c["component"]: c["readings"] for c in r["component_audit"]}, indent=1))
        return 0
    if cmd == "dry-run":
        r = dry_run(keep="--keep" in sys.argv)
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "dry_run.json").write_text(json.dumps(r, indent=1) + "\n")
        print(json.dumps({"result": r["result"], "steps": [(s["step"][:60], s["ok"]) for s in r["steps"]]}, indent=1))
        return 0 if r["result"] == "pass" else 1
    if cmd == "score":
        print(json.dumps(score()["components"], indent=1))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
