"""E-200 (D-441, model version 6): range scales for the current-law baseline, a flag for Census-imputed permits, and the
within-county spread of rents and values (validation/registrations/e200_registration.json, fixed before any scale was
computed).

What:   calibrate  C1. Side-specific split-conformal scales of the published 80% ranges, by level (state, county), window
                   (h1_5, h2_6) and the state's regime at the origin (last3_vs_normal, D-327), from the spent E-188
                   confirmation rows of the freeze-3 arm (freeze-5 did not change the baseline). Per row, m = q50, e =
                   log((a + 1) / (m + 1)), s_lo = -e / log((m + 1) / (q10 + 1)), s_hi = e / log((q90 + 1) / (m + 1));
                   per cell L = the ceil((n + 1) 0.9)-th smallest s, floored at 1 and capped at 3; a cell under 60
                   rows takes its level-and-window pooled scale. Writes validation/e200/range_scales.json (read by
                   cli/run.ts when assumptions/baseline.yaml range_model_e200 is 1) and validation/e200/calibration.json
                   (80% coverage before and after on the same rows, by level, window, regime and origin: IN-SAMPLE).
        imputed    C3. Each county's imputed share of its anchor-year permits (the last three data years) from the Census
                   county annual files (estimates with imputation against reported only, the layout of
                   pipeline/g0_bps_reporting.py), flagged above 5%, and each state's point level (5 x mean of the last
                   three years) on estimates and on reported-only units. Writes validation/e200/imputed_permits.json.
                   Report only: no model value changes.
        spread     C4. Each county's within-county spread of rents and values: the housing-unit-weighted standard
                   deviation across its tracts of log tract median gross rent (B25064) and of log tract median home
                   value (B25077), weights B25001, from the ACS 2020-2024 table files on disk; s_c their mean; r_c =
                   min(2, max(0.5, s_c / s_bar)), s_bar the housing-unit-weighted mean of s_c over counties with at
                   least three tracts carrying both estimates; fewer tracts: r_c = 1. Writes
                   validation/e200/county_yield_spread.json (read by cli/run.ts when yield_dispersion_county_spread is 1).
Inputs: the E-188 confirmation rows and pools (--rows-dir; default the scoring checkout's outputs/e188/confirmation),
        validation/accuracy/e188_result.json (their SHA-256), validation/baseline_range_errors_d336.json (each state's
        regime at the production origin), data/raw/census_bps_county/co{YYYY}a.txt, data/raw/census_acs5_county/
        acsdt5y2024-b25064.dat, -b25077.dat, -b25001.dat. Nothing sealed is read: the rows were made with sealed
        county-years dropped, and Washington, North Carolina, Michigan and Montana are left out of every figure here.
Usage:  uv run --frozen python -m pipeline.e200_ranges calibrate [--rows-dir DIR]
        uv run --frozen python -m pipeline.e200_ranges imputed
        uv run --frozen python -m pipeline.e200_ranges spread
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "validation/e200"
REGISTRATION = ROOT / "validation/registrations/e200_registration.json"
E188_RESULT = ROOT / "validation/accuracy/e188_result.json"
D336_FILE = ROOT / "validation/baseline_range_errors_d336.json"
DEFAULT_ROWS = Path(os.environ.get("GLASSBOX_E188_ROWS", ROOT / "outputs/e188/confirmation"))  # where make e188-score writes them
RAW = Path(os.environ.get("GLASSBOX_RAW_DIR", ROOT / "data/raw"))
LEFT_OUT = {"53", "37", "26", "30"}  # Washington, North Carolina, Michigan, Montana: in no figure here
WINDOWS = ("h1_5", "h2_6")
LEVELS = {"state": "s", "county": "c"}
REGIMES = ("above", "normal")
SIDE_Q = 0.9  # each side holds nine outcomes in ten: the 80% range
FLOOR_ROWS = 60  # D-327's regime floor
SCALE_MIN, SCALE_MAX = 1.0, 3.0  # never narrower; the G-D cap
IMPUTED_FLAG = 0.05  # E-155's low-imputation threshold
SPREAD_MIN_TRACTS = 3
SPREAD_BOUNDS = (0.5, 2.0)
HUMMING_ROWS = ROOT / "validation/baseline_humming_rows.json"
CALM_ORIGINS = (2016, 2018, 2019)
WIS_MARGIN, COV_MARGIN = 0.02, 0.02  # D-211: 0.02 log points; 2 points of coverage
LABEL = "in-sample: these rows set the scales; coverage after calibration describes the fit and is not an out-of-sample test"


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def conformal(scores: list[float]) -> float:
    """The ceil((n + 1) 0.9)-th smallest score (the largest when that is past n), floored at 1 and capped at 3."""
    s = sorted(scores)
    n = len(s)
    k = math.ceil((n + 1) * SIDE_Q)
    raw = s[min(k, n) - 1]
    return min(SCALE_MAX, max(SCALE_MIN, raw))


def widen(x: float, m: float, scale: float) -> float:
    """A range end (or draw) moved away from the median m on log(x + 1) by the scale."""
    return max(0.0, (m + 1) * math.exp(scale * math.log((x + 1) / (m + 1))) - 1)


def load_rows(rows_dir: Path, window: str) -> tuple[list[dict], dict]:
    """The freeze-3 arm's rows with a range, each with its state's regime at the origin (from the pools file)."""
    pools = json.loads(gzip.decompress((rows_dir / f"pools_{window}.json.gz").read_bytes()))
    regime = {int(o): v.get("state_regime_at_origin", {}) for o, v in pools["origins"].items()}
    out, meta = [], {}
    with gzip.open(rows_dir / f"rows_{window}.jsonl.gz", "rt") as f:
        for line in f:
            r = json.loads(line)
            if r["k"] == "meta":
                meta = r
                continue
            q = (r.get("q") or {}).get("freeze3")
            st = str(r["s"]).zfill(2)
            if not q or st in LEFT_OUT:
                continue
            lev = "state" if r["k"] == "s" else "county"
            out.append({"level": lev, "o": int(r["o"]), "s": st, "a": float(r["a"]), "q": [float(x) for x in q],
                        "group": county_group(int(r["b"]), r["t"]) if lev == "county" else None,
                        "regime": regime.get(int(r["o"]), {}).get(st)})
    return out, meta


def county_group(band: int, ctype: str) -> str:
    """small: as-of five-year total under 20 homes (size band 1); urban: county type urban, band 2 or more; else other."""
    return "small" if band == 1 else "urban" if ctype == "urban" else "other"


L1 = lambda x: math.log1p(max(0.0, x))


def scores(r: dict) -> tuple[float, float] | None:
    p10, m, p90 = r["q"][0], r["q"][2], r["q"][4]
    wl, wh = L1(m) - L1(p10), L1(p90) - L1(m)
    if wl <= 0 or wh <= 0:
        return None
    e = L1(r["a"]) - L1(m)
    return -e / wl, e / wh


def keys_for(r: dict) -> list[str]:
    """Cells from the most specific to the pooled one (registration amendment 1)."""
    if r["level"] == "state":
        return ([r["regime"]] if r["regime"] else []) + ["all"]
    return ([f"{r['group']}|{r['regime']}"] if r["regime"] else []) + [r["group"], "all"]


def fit(rows: list[dict]) -> dict:
    """The C1 scales of one level and window: per cell L = the ceil((n + 1) 0.9)-th smallest score per side, floor 1, cap 3;
    cells under 60 rows are not formed (their rows fall to the next cell)."""
    groups: dict[str, list] = defaultdict(list)
    for r in rows:
        sc = scores(r)
        if sc is None:
            continue
        for k in keys_for(r):
            groups[k].append(sc)
    cells = {}
    for k, v in groups.items():
        if k != "all" and len(v) < FLOOR_ROWS:
            continue
        cells[k] = {"lo": conformal([x[0] for x in v]), "hi": conformal([x[1] for x in v]), "rows": len(v)}
    return cells


def pick(cells: dict, r: dict) -> tuple[float, float]:
    for k in keys_for(r):
        if k in cells:
            return cells[k]["lo"], cells[k]["hi"]
    raise SystemExit("no pooled cell")


def cell_of(cells: dict, r: dict) -> str:
    return next(k for k in keys_for(r) if k in cells)


def ends(r: dict, lo: float = 1.0, hi: float = 1.0) -> list[float]:
    """q10, q25, m, q75, q90 on log(x + 1), the lower ends widened by lo and the upper ends by hi."""
    m = L1(r["q"][2])
    out = []
    for i, x in enumerate(r["q"]):
        k = lo if i < 2 else hi if i > 2 else 1.0
        out.append(max(0.0, m + k * (L1(x) - m)))
    return out


def wis(r: dict, lo: float = 1.0, hi: float = 1.0) -> float:
    """WIS on log(x + 1) from the median and the 50% and 80% ranges (only the 80% range where q25 and q75 are absent)."""
    e = ends(r, lo, hi)
    y = L1(r["a"])
    parts = [(0.2, e[0], e[4])] + ([] if r.get("k1") else [(0.5, e[1], e[3])])
    tot = abs(y - e[2]) / 2
    for al, l, u in parts:
        tot += (al / 2) * ((u - l) + (2 / al) * max(0.0, l - y) + (2 / al) * max(0.0, y - u))
    return tot / (len(parts) + 0.5)


def inside(r: dict, lo: float = 1.0, hi: float = 1.0) -> bool:
    e = ends(r, lo, hi)
    return e[0] <= L1(r["a"]) <= e[4]


def band_distance(c: float) -> float:
    return max(0.0, 0.7 - c, c - 0.9)


def compare(rows: list[dict], scale) -> dict:
    """Coverage, band distance and WIS of the freeze-5 ranges and of the arm on the same rows; the D-211 no-worse readings."""
    if not rows:
        return {"rows": 0}
    b_in = [inside(r) for r in rows]
    a_in = [inside(r, *scale(r)) for r in rows]
    d = [wis(r, *scale(r)) - wis(r) for r in rows]
    n = len(rows)
    D = sum(d) / n
    by: dict[str, float] = defaultdict(float)
    for r, x in zip(rows, d):
        by[r["s"]] += x - D
    se = math.sqrt(sum(v * v for v in by.values())) / n
    cb, ca = sum(b_in) / n, sum(a_in) / n
    wis_worse = D > WIS_MARGIN or (D > 0 and D > 2 * se)
    cov_worse = band_distance(ca) > band_distance(cb) + COV_MARGIN
    return {"rows": n, "states": len(by), "coverage_80_before": round(cb, 4), "coverage_80_after": round(ca, 4),
            "share_below_before": round(sum(L1(r["a"]) < ends(r)[0] for r in rows) / n, 4),
            "share_below_after": round(sum(L1(r["a"]) < ends(r, *scale(r))[0] for r in rows) / n, 4),
            "wis_before": round(sum(wis(r) for r in rows) / n, 4), "wis_after": round(sum(wis(r, *scale(r)) for r in rows) / n, 4),
            "wis_difference": round(D, 4), "wis_difference_se_state_clustered": round(se, 4),
            "worse_on_wis": wis_worse, "worse_on_band_distance": cov_worse, "no_worse": not (wis_worse or cov_worse)}


CALM_SOURCE = ("run on the Census Building Permits Survey archive's public copies (data/raw/bps_archive, pipeline/e200_bps_archive.py; "
               "every file's SHA-256 equal to the copy E-188 recorded, validation/e200/bps_archive_check.json), under Paul's ruling of "
               "2026-11-26 to keep the sealed folder sealed and use the official public archive")


def calm_rows() -> list[dict]:
    """Freeze-3's state rows at start years 2016, 2018 and 2019 (years 1 to 5), each with its regime at the origin by the
    registered rule, from the registered state series built on the public archive copies; the four states left out."""
    from pipeline import e188_pools as P
    from pipeline.e200_bps_archive import state_series
    hum = json.loads(HUMMING_ROWS.read_text())
    cols = hum["state_columns"]
    ser = state_series()
    out = []
    for row in hum["state_rows"]:
        r = dict(zip(cols, row))
        st = str(r["s"]).zfill(2)
        if int(r["o"]) not in CALM_ORIGINS or st in LEFT_OUT:
            continue
        reg = P.state_regime(ser[st], int(r["o"])) if st in ser else None
        out.append({"level": "state", "o": int(r["o"]), "s": st, "a": float(r["a"]), "k1": True, "group": None, "regime": reg,
                    "q": [float(r["p10"]), float(r["p10"]), float(r["p50"]), float(r["p90"]), float(r["p90"])]})
    return out
ACCESS_NOTE = ("2026-11-26 17:49:02 EST, before the coordinator's pause: one run of `uv run --frozen python -m pipeline.e200_ranges "
               "calibrate` in <projects folder>/permit-f6r-dev (a scratch worktree of f6/ranges at 6e4b67a94) read the E-137 build's raw "
               "files (state files st1980a-st1989a and county files co1990a-co1999a) through a symlink, each SHA-256-checked "
               "against validation/accuracy/e188_inputs.json, via pipeline.e188_pools.state_series, for the calm check. The values "
               "were used only in memory to set regime labels; nothing was printed or committed, and that run's two output files "
               "were discarded. This file comes from a rerun in the lane tree, the calm check reading only the Census archive copies.")


def calibrate(rows_dir: Path) -> int:
    reg = json.loads(REGISTRATION.read_text())
    if "amendment_1" not in reg or "block_out_check" not in reg:
        raise SystemExit("E-200 registration amendment 1 missing")
    res = json.loads(E188_RESULT.read_text())
    report: dict = {"experiment": "E-200", "decision": "D-441", "label": LABEL, "registration_sha256": sha256(REGISTRATION),
                    "rule": reg["changes"]["C1_bust_regime_ranges"]["scale_rule"], "cells": reg["changes"]["C1_bust_regime_ranges"]["cells"],
                    "windows": {}, "block_out": {"label": reg["block_out_check"]["label"]}, "calm_period": {"label": reg["calm_period_check"]["label"]}}
    fitted, final = {}, {}
    data = {}
    for w in WINDOWS:
        rec = res["inputs"]["y1_5" if w == "h1_5" else "y2_6"]
        got = sha256(rows_dir / f"rows_{w}.jsonl.gz")
        if got != rec["sha256"]:
            raise SystemExit(f"rows_{w}: SHA-256 {got} is not the scored file's {rec['sha256']}")
        rows, meta = load_rows(rows_dir, w)
        data[w] = rows
        fitted[w] = {lev: fit([r for r in rows if r["level"] == lev]) for lev in LEVELS}
        report["windows"][w] = {"rows_file_sha256": got, "origins": meta.get("origins")}
    # block-out: fit on one block of origins, score the other, both ways
    blocks = {"fit_1995_2000_score_2001_2004": ((1995, 2000), (2001, 2004)), "fit_2001_2004_score_1995_2000": ((2001, 2004), (1995, 2000))}
    fails: dict[tuple[str, str], bool] = {}
    for w in WINDOWS:
        report["block_out"][w] = {}
        for lev in LEVELS:
            lr = [r for r in data[w] if r["level"] == lev]
            out = {}
            for name, ((f0, f1), (s0, s1)) in blocks.items():
                cells = fit([r for r in lr if f0 <= r["o"] <= f1])
                held = [r for r in lr if s0 <= r["o"] <= s1 and scores(r) is not None]
                out[name] = {"scales": cells, **compare(held, lambda r, c=cells: pick(c, r))}
            fails[(w, lev)] = not all(v["no_worse"] for v in out.values())
            out["passes"] = not fails[(w, lev)]
            report["block_out"][w][lev] = out
    # calm period (Paul, 2026-11-26: the regimes come from the Census archive's public copies, never the sealed folder):
    # the state scales of each window on the 2016, 2018 and 2019 state rows, per cell
    calm = calm_rows()
    calm_fail: dict[tuple[str, str], bool] = {}
    report["calm_period"]["status"] = CALM_SOURCE
    report["access_note"] = ACCESS_NOTE
    for w in WINDOWS:
        cells = fitted[w]["state"]
        per = {}
        for k in cells:
            cr = [r for r in calm if cell_of(cells, r) == k]
            if cr:
                per[k] = compare(cr, lambda r, c=cells: pick(c, r))
                calm_fail[(w, k)] = not per[k]["no_worse"]
        report["calm_period"][w] = {"rows": len(calm), "regimes": {str(g): sum(1 for r in calm if r["regime"] == g) for g in (*REGIMES, None)},
                                    "all_rows": compare(calm, lambda r, c=cells: pick(c, r)), "by_cell": per}
    # production scales: the full fit, with every failing level (block-out) or state cell (calm) set to 1
    for w in WINDOWS:
        final[w] = {}
        for lev in LEVELS:
            cells = {k: dict(v) for k, v in fitted[w][lev].items()}
            for k, v in cells.items():
                why = []
                if fails[(w, lev)]:
                    why.append("block-out check failed at this level and window")
                if lev == "state" and calm_fail.get((w, k)):
                    why.append("calm-period check failed for this cell")
                if why:
                    v.update({"lo": 1.0, "hi": 1.0, "fitted_lo": fitted[w][lev][k]["lo"], "fitted_hi": fitted[w][lev][k]["hi"], "set_to_1": why})
            final[w][lev] = cells
            lr = [r for r in data[w] if r["level"] == lev and scores(r) is not None]
            report["windows"][w][lev] = {
                "rows": len(lr), "rows_zero_width_left_out": sum(1 for r in data[w] if r["level"] == lev and scores(r) is None),
                "in_sample_fitted": compare(lr, lambda r, c=fitted[w][lev]: pick(c, r)),
                "in_sample_production": compare(lr, lambda r, c=cells: pick(c, r)),
                "by_cell": {k: compare([r for r in lr if cell_of(fitted[w][lev], r) == k], lambda r, c=cells: pick(c, r)) for k in fitted[w][lev]},
                "by_origin": {str(o): compare([r for r in lr if r["o"] == o], lambda r, c=cells: pick(c, r)) for o in sorted({r["o"] for r in lr})},
                "scales_fitted": fitted[w][lev], "scales_production": cells}
    prod = json.loads(D336_FILE.read_text())
    out = {"experiment": "E-200", "decision": "D-441", "label": LABEL, "registration_sha256": sha256(REGISTRATION),
           "mapping": "log1p: x' = (m + 1) exp(L log((x + 1) / (m + 1))) - 1, L_lo below the median, L_hi above",
           "cells_rule": reg["changes"]["C1_bust_regime_ranges"]["cells"],
           "production_window": {"report_start_minus_last_data_year": {"1": "h1_5", "2": "h2_6"}},
           "scales": final, "state_regime_at_origin": prod["state_regime_at_origin"], "regime_origin": prod["last_data_year"],
           "regime_source": "validation/baseline_range_errors_d336.json state_regime_at_origin (pipeline/e188_pools.py state_regime)"}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "range_scales.json").write_text(json.dumps(out, indent=1) + "\n")
    (OUT_DIR / "calibration.json").write_text(json.dumps(report, indent=1) + "\n")
    summ = {w: {lev: {k: report["windows"][w][lev]["in_sample_production"][k] for k in ("coverage_80_before", "coverage_80_after", "wis_before", "wis_after")}
                | {"block_out_passes": report["block_out"][w][lev]["passes"]} for lev in LEVELS} for w in WINDOWS}
    print(json.dumps(summ, indent=1))
    return 0


# ---- C3: imputed permits ---------------------------------------------------------------------------------------------
def county_year(year: int) -> dict[str, tuple[float, float]]:
    """{geoid: (estimated units, reported-only units)} through pipeline/g0_bps_reporting.parse, which drops Connecticut,
    the four left-out states and sealed county-years before any value is read."""
    from pipeline.g0_bps_reporting import parse
    return {r["geoid"]: (float(r["units_estimated"]), float(r["units_reported"])) for r in parse(RAW / "census_bps_county" / f"co{year}a.txt")}


def imputed(last: int) -> int:
    years = [last - 2, last - 1, last]
    tabs = {y: county_year(y) for y in years}
    by_state: dict = defaultdict(lambda: {"est": 0.0, "rep": 0.0, "counties": 0, "flagged": 0})
    counties = {}
    for g in sorted(set().union(*[t.keys() for t in tabs.values()])):
        st = g[:2]
        if st in LEFT_OUT:
            continue
        e = sum(tabs[y].get(g, (0, 0))[0] for y in years)
        r = sum(tabs[y].get(g, (0, 0))[1] for y in years)
        share = (1 - r / e) if e > 0 else 0.0
        flag = share > IMPUTED_FLAG
        counties[g] = {"est_units_3y": round(e), "reported_units_3y": round(r), "imputed_share": round(share, 4), "flag": flag}
        b = by_state[st]
        b["est"] += e
        b["rep"] += r
        b["counties"] += 1
        b["flagged"] += int(flag)
    states = {}
    for st, b in sorted(by_state.items()):
        lev_e, lev_r = 5 * b["est"] / 3, 5 * b["rep"] / 3
        states[st] = {"counties": b["counties"], "counties_flagged": b["flagged"],
                      "imputed_share_of_anchor_units": round(1 - b["rep"] / b["est"], 4) if b["est"] > 0 else None,
                      "point_level_estimates": round(lev_e), "point_level_reported_only": round(lev_r),
                      "change_if_imputed_left_out": round(lev_r / lev_e - 1, 4) if lev_e > 0 else None}
    out = {"experiment": "E-200", "decision": "D-441", "change": "C3_imputed_permits", "role": "report only: no model value changes",
           "anchor_years": years, "flag_rule": f"imputed share of the county's anchor-year units above {IMPUTED_FLAG:.0%} (E-155 threshold)",
           "imputed_share": "1 - reported only / estimates with imputation, units of all sizes, summed over the anchor years",
           "test": "each state's freeze-5 point level (5 x mean of the last three years) on estimates against the same on reported-only units; the change is the most the anchor could move if every imputed unit were left out",
           "why_no_widening": "E-155 (D-206; validation/g0/e155_bps_stable_subset.json, imputation-only split): counties with little imputation had no lower back-test error in any size band, so no rule-based widening follows from imputation",
           "left_out": "Washington, North Carolina, Michigan, Montana; sealed county-years; Connecticut planning regions have no county reported column (absent from the county files' current codes)",
           "sources": {str(y): {"file": f"data/raw/census_bps_county/co{y}a.txt", "sha256": sha256(RAW / "census_bps_county" / f"co{y}a.txt")} for y in years},
           "national": {"counties": len(counties), "counties_flagged": sum(c["flag"] for c in counties.values()),
                        "imputed_share_of_anchor_units": round(1 - sum(c["reported_units_3y"] for c in counties.values()) / max(1, sum(c["est_units_3y"] for c in counties.values())), 4)},
           "states": states, "counties": counties}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "imputed_permits.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"national": out["national"], **{k: states[k] for k in ("42", "33", "20", "40", "18") if k in states}}, indent=1))
    return 0


# ---- C4: within-county spread of rents and values --------------------------------------------------------------------
def acs_tracts(table: str) -> dict[str, float]:
    p = RAW / "census_acs5_county" / f"acsdt5y2024-{table}.dat"
    out = {}
    with p.open() as f:
        next(f)
        for line in f:
            g, *vals = line.rstrip("\n").split("|")
            if not g.startswith("1400000US"):
                continue
            try:
                v = float(vals[0])
            except (ValueError, IndexError):
                continue
            if v > 0:
                out[g[9:]] = v
    return out


def wsd(vals: list[tuple[float, float]]) -> float:
    w = sum(x for _, x in vals)
    mu = sum(v * x for v, x in vals) / w
    return math.sqrt(sum(x * (v - mu) ** 2 for v, x in vals) / w)


def spread() -> int:
    rent, value, units = acs_tracts("b25064"), acs_tracts("b25077"), acs_tracts("b25001")
    by_county: dict[str, list[tuple[float, float, float]]] = defaultdict(list)
    for t, h in units.items():
        if t in rent and t in value:
            by_county[t[:5]].append((math.log(rent[t]), math.log(value[t]), h))
    raw = {}
    for g, rows in by_county.items():
        if len(rows) < SPREAD_MIN_TRACTS:
            continue
        sr, sv = wsd([(r, h) for r, _, h in rows]), wsd([(v, h) for _, v, h in rows])
        raw[g] = {"tracts": len(rows), "sd_log_rent": sr, "sd_log_value": sv, "s": (sr + sv) / 2, "units": sum(h for *_, h in rows)}
    wsum = sum(v["units"] for v in raw.values())
    s_bar = sum(v["s"] * v["units"] for v in raw.values()) / wsum
    lo, hi = SPREAD_BOUNDS
    counties = {g: {"tracts": v["tracts"], "sd_log_rent": round(v["sd_log_rent"], 4), "sd_log_value": round(v["sd_log_value"], 4),
                    "s": round(v["s"], 4), "r": round(min(hi, max(lo, v["s"] / s_bar)), 4)} for g, v in sorted(raw.items())}
    at_lo = sum(1 for c in counties.values() if c["r"] == lo)
    at_hi = sum(1 for c in counties.values() if c["r"] == hi)
    out = {"experiment": "E-200", "decision": "D-441", "change": "C4_within_county_spread",
           "rule": "sigma_c = sigma x r_c, r_c = min(2, max(0.5, s_c / s_bar)); s_c the mean of the housing-unit-weighted sd across tracts of log median gross rent and of log median home value; counties with fewer than three tracts carrying both: r_c = 1 (not listed)",
           "s_bar": round(s_bar, 4), "counties_listed": len(counties), "at_lower_bound": at_lo, "at_upper_bound": at_hi,
           "sources": {t: {"file": f"data/raw/census_acs5_county/acsdt5y2024-{t}.dat", "sha256": sha256(RAW / "census_acs5_county" / f"acsdt5y2024-{t}.dat")} for t in ("b25064", "b25077", "b25001")},
           "counties": counties}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "county_yield_spread.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("s_bar", "counties_listed", "at_lower_bound", "at_upper_bound")}))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("calibrate")
    c.add_argument("--rows-dir", type=Path, default=DEFAULT_ROWS)
    i = sub.add_parser("imputed")
    i.add_argument("--last-data-year", type=int, default=2025)
    sub.add_parser("spread")
    a = ap.parse_args(argv)
    if a.cmd == "calibrate":
        return calibrate(a.rows_dir)
    if a.cmd == "imputed":
        return imputed(a.last_data_year)
    return spread()


if __name__ == "__main__":
    raise SystemExit(main())
