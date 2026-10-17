"""Pooled fee prior by density class, shifted toward local fee evidence (E-101, D-138).

What:   One mechanism for the fees a new single-family home pays, in every state (D-136):
        (1) a pooled prior of a municipality's total fees per new home, by county density class, fitted to every
            admissible fee row (the Pennsylvania documented-fee sample, validation/pa_fee_sample.json, and published
            fee surveys outside Pennsylvania, validation/fee_survey_rows.json): log fee = mu + a_class + u_state + e,
            e ~ Normal(0, s^2); complete totals are observations, partial totals are lower bounds (censored);
            class effects are pulled toward the grand mean by K0 pseudo-rows (a_class ~ Normal(0, s^2 / K0)) and
            state effects by a Normal(0, tau^2) prior, tau re-estimated from the fitted state effects (floor TAU_FLOOR);
        (2) a county's fee level = sum over its towns with recorded fees of (town's share of the county's
            single-family detached homes x the town's fee) + (uncovered share x the prior for its state and class).
            A complete town total is used as recorded; a partial total is drawn from the prior above its floor.
            So a county moves toward its own data in proportion to the share of its homes the data cover; a county
            with no recorded town takes its state's class prior; a state with no fee rows takes the pooled class
            prior with the between-state spread tau added.
Why:    Fee levels were the Pennsylvania sample by class inside Pennsylvania and one flat Pennsylvania range
        ($5,000-15,000) in every other state and in parking, missing middle and lot splits (D-136 audit, items b2, b3).
Rules:  Locked fee units (D-057, validation/locked_test_set.json) never enter the prior fit (assert_untouched);
        their own recorded totals are applied to their own county only (application, not a fit; disclosed).
        Similarity rule: county density class from homes per square mile of land (assumptions/eligibility.yaml:
        rural < 75 <= suburban < 750 <= urban), the class the model uses for every county.
Output: assumptions/fees_pooled.json (read by cli/run.ts and model/src/fees.ts), validation/experiments/e101/*.json.
Usage:  uv run --frozen python -m pipeline.fee_pool build --b25024 <acsdt5y2024-b25024.dat>
        uv run --frozen python -m pipeline.fee_pool cv      # E-101 cross-validation (leave-one-county-out)
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from pipeline import crossval

ROOT = Path(__file__).resolve().parent.parent
PA_SAMPLE = ROOT / "validation/pa_fee_sample.json"
SURVEYS = ROOT / "validation/fee_survey_rows.json"
OUT = ROOT / "assumptions/fees_pooled.json"
E101 = ROOT / "validation/experiments/e101"
CLASSES = ("urban", "suburban", "rural")
SUBURBAN_FROM, URBAN_FROM = 75.0, 750.0  # assumptions/eligibility.yaml density_suburban_from / density_urban_from
K0 = 2.0  # pseudo-rows pulling each class effect toward the grand mean (pre-registered, E-101)
TAU_FLOOR = 0.25  # smallest between-state spread of log fee levels (pre-registered, E-101)
FLAT_CENTRAL = 10000.0  # fees_per_unit_pa_now central value: the flat range used outside Pennsylvania before E-101
SQRT2 = math.sqrt(2.0)


# --------------------------------------------------------------------------- normal helpers (no SciPy)


def phi_cdf(x: float) -> float:
    return 0.5 * math.erfc(-x / SQRT2)


def log_phi_sf(x: float) -> float:
    """log(1 - Phi(x)), stable in the upper tail."""
    if x < 5:
        return math.log(max(1e-300, 0.5 * math.erfc(x / SQRT2)))
    return -0.5 * x * x - math.log(x * math.sqrt(2 * math.pi)) + math.log1p(-1 / (x * x))


# --------------------------------------------------------------------------- rows


def density_class(homes_per_sqmi: float) -> str:
    return "urban" if homes_per_sqmi >= URBAN_FROM else "suburban" if homes_per_sqmi >= SUBURBAN_FROM else "rural"


def county_classes(data_dir: Path) -> dict[str, str]:
    import polars as pl

    hu = {r["geoid"]: r["housing_units"] for r in pl.read_parquet(data_dir / "processed/acs5_housing.parquet").iter_rows(named=True)}
    land = {r["geoid"]: r["land_sqmi"] for r in pl.read_parquet(data_dir / "processed/county_land_area.parquet").iter_rows(named=True)}
    return {g: density_class((hu.get(g) or 0) / a) for g, a in land.items() if a and a > 0}


def raw_rows() -> list[dict]:
    """Every admissible fee row: unit id, state, county, total, partial flag."""
    out = []
    for r in json.loads(PA_SAMPLE.read_text())["rows"]:
        out.append({"unit": r["municipality"], "state": "42", "county": r["county_fips"], "total": float(r["total"]), "partial": bool(r["total_is_partial"]), "source": "validation/pa_fee_sample.json"})
    for r in json.loads(SURVEYS.read_text())["rows"]:
        out.append({"unit": r["municipality"], "state": r["state_fips"], "county": r["county_fips"], "total": float(r["total"]), "partial": bool(r["total_is_partial"]), "source": "validation/fee_survey_rows.json"})
    return out


def with_classes(rows: list[dict], classes: dict[str, str]) -> list[dict]:
    return [dict(r, cls=classes[r["county"]]) for r in rows]


def tuning_rows(rows: list[dict]) -> list[dict]:
    t = crossval.tuning(rows, "fees", key="unit")
    crossval.assert_untouched([r["unit"] for r in t], "fees")
    return t


# --------------------------------------------------------------------------- fit


def _unpack(th: list[float], states: list[str]) -> tuple[float, dict[str, float], dict[str, float], float]:
    mu = th[0]
    a = {c: th[1 + i] for i, c in enumerate(CLASSES)}
    u = {st: th[1 + len(CLASSES) + i] for i, st in enumerate(states)}
    return mu, a, u, math.exp(th[-1])


def neg_log_post(th: list[float], rows: list[dict], states: list[str], tau: float) -> float:
    mu, a, u, s = _unpack(th, states)
    nlp = 0.0
    for r in rows:
        z = (math.log(r["total"]) - (mu + a[r["cls"]] + u[r["state"]])) / s
        nlp -= log_phi_sf(z) if r["partial"] else (-0.5 * z * z - math.log(s))
    # a_class ~ Normal(0, s^2 / K0): the quadratic term and its normalizing term (len(CLASSES) x log s; review fix).
    nlp += K0 * sum(x * x for x in a.values()) / (2 * s * s) + len(CLASSES) * math.log(s)
    nlp += sum(x * x for x in u.values()) / (2 * tau * tau)
    return nlp


def nelder_mead(f, x0: list[float], step: float = 0.5, iters: int = 20000, tol: float = 1e-12) -> list[float]:
    n = len(x0)
    pts = [list(x0)] + [[x0[j] + (step if j == i else 0.0) for j in range(n)] for i in range(n)]
    vals = [f(p) for p in pts]
    for _ in range(iters):
        order = sorted(range(n + 1), key=lambda i: vals[i])
        pts, vals = [pts[i] for i in order], [vals[i] for i in order]
        if abs(vals[-1] - vals[0]) < tol:
            break
        cen = [sum(p[j] for p in pts[:-1]) / n for j in range(n)]
        refl = [cen[j] + (cen[j] - pts[-1][j]) for j in range(n)]
        fr = f(refl)
        if fr < vals[0]:
            exp_ = [cen[j] + 2 * (cen[j] - pts[-1][j]) for j in range(n)]
            fe = f(exp_)
            pts[-1], vals[-1] = (exp_, fe) if fe < fr else (refl, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = refl, fr
        else:
            con = [cen[j] + 0.5 * (pts[-1][j] - cen[j]) for j in range(n)]
            fc = f(con)
            if fc < vals[-1]:
                pts[-1], vals[-1] = con, fc
            else:
                pts = [pts[0]] + [[pts[0][j] + 0.5 * (p[j] - pts[0][j]) for j in range(n)] for p in pts[1:]]
                vals = [vals[0]] + [f(p) for p in pts[1:]]
    return pts[min(range(n + 1), key=lambda i: vals[i])]


def hessian(f, x: list[float], h: float = 1e-4) -> list[list[float]]:
    n = len(x)
    H = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i, n):
            def at(di: float, dj: float) -> float:
                y = list(x)
                y[i] += di
                y[j] += dj
                return f(y)
            v = (at(h, h) - at(h, -h) - at(-h, h) + at(-h, -h)) / (4 * h * h)
            H[i][j] = H[j][i] = v
    return H


def invert(M: list[list[float]]) -> list[list[float]]:
    n = len(M)
    A = [list(r) + [1.0 if i == j else 0.0 for j in range(n)] for i, r in enumerate(M)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(A[r][c]))
        A[c], A[p] = A[p], A[c]
        d = A[c][c]
        if abs(d) < 1e-14:
            raise ValueError("singular Hessian in the fee pool fit")
        A[c] = [x / d for x in A[c]]
        for r in range(n):
            if r != c and A[r][c] != 0:
                k = A[r][c]
                A[r] = [x - k * y for x, y in zip(A[r], A[c])]
    return [r[n:] for r in A]


def fit(rows: list[dict]) -> dict:
    """Penalized censored maximum likelihood (MAP); tau from the fitted state effects (fixed point)."""
    if not rows:
        raise ValueError("no fee rows to fit")
    states = sorted({r["state"] for r in rows})
    y = [math.log(r["total"]) for r in rows]
    x = [sum(y) / len(y)] + [0.0] * (len(CLASSES) + len(states)) + [math.log(0.7)]
    tau = 1.0
    for _ in range(50):
        f = lambda th, tau=tau: neg_log_post(th, rows, states, tau)  # noqa: E731
        x = nelder_mead(f, x)
        cov = invert(hessian(f, x))
        k = 1 + len(CLASSES)
        new_tau = max(TAU_FLOOR, math.sqrt(sum(x[k + i] ** 2 + cov[k + i][k + i] for i in range(len(states))) / len(states)))
        if abs(new_tau - tau) < 1e-6:
            tau = new_tau
            break
        tau = new_tau
    f = lambda th: neg_log_post(th, rows, states, tau)  # noqa: E731
    x = nelder_mead(f, x)
    cov = invert(hessian(f, x))
    mu, a, u, s = _unpack(x, states)
    return {"theta": x, "cov": cov, "states": states, "mu": mu, "class_effect": a, "state_effect": u, "s": s, "tau": tau,
            "n_rows": len(rows), "n_complete": sum(not r["partial"] for r in rows), "n_partial": sum(r["partial"] for r in rows),
            "rows_by_class": {c: sum(r["cls"] == c for r in rows) for c in CLASSES}}


def level_prior(ft: dict, state: str, cls: str) -> tuple[float, float]:
    """Mean and sd of log fee for a municipality of this class in this state (a state without rows: u = 0, + tau^2)."""
    n = len(ft["theta"])
    e = [0.0] * n
    e[0] = 1.0
    e[1 + CLASSES.index(cls)] = 1.0
    has_state = state in ft["states"]
    if has_state:
        e[1 + len(CLASSES) + ft["states"].index(state)] = 1.0
    var = sum(e[i] * ft["cov"][i][j] * e[j] for i in range(n) for j in range(n))
    m = ft["mu"] + ft["class_effect"][cls] + (ft["state_effect"][state] if has_state else 0.0)
    return m, math.sqrt(ft["s"] ** 2 + var + (0.0 if has_state else ft["tau"] ** 2))


# --------------------------------------------------------------------------- cross-validation (E-101 rule)


def cross_validate(rows: list[dict]) -> dict:
    """Leave-one-county-out on the tuning rows: refit without every row of the held-out row's county, estimate the
    held-out municipality by its state-and-class prior median, and compare with the flat $10,000 central value."""
    tune = tuning_rows(rows)
    recs = []
    for r in tune:
        ft = fit([q for q in tune if q["county"] != r["county"]])
        m, S = level_prior(ft, r["state"], r["cls"])
        ft_town = fit([q for q in tune if q["unit"] != r["unit"]])
        mt, _ = level_prior(ft_town, r["state"], r["cls"])
        ya = math.log(r["total"])
        rec = {"unit": r["unit"], "state": r["state"], "county": r["county"], "class": r["cls"], "actual": round(r["total"], 2), "partial": r["partial"],
               "estimate_county_out": round(math.exp(m)), "p10": round(math.exp(m - 1.2816 * S)), "p90": round(math.exp(m + 1.2816 * S)),
               "estimate_town_out": round(math.exp(mt))}
        if r["partial"]:
            rec["floor_shortfall_log"] = round(max(0.0, ya - m), 4)
            rec["floor_shortfall_log_flat"] = round(max(0.0, ya - math.log(FLAT_CENTRAL)), 4)
        else:
            rec["abs_log_error"] = round(abs(ya - m), 4)
            rec["abs_log_error_town_out"] = round(abs(ya - mt), 4)
            rec["abs_log_error_flat"] = round(abs(ya - math.log(FLAT_CENTRAL)), 4)
            rec["inside_p10_p90"] = rec["p10"] <= r["total"] <= rec["p90"]
        recs.append(rec)

    def mean(xs: list[float]) -> float | None:
        return round(sum(xs) / len(xs), 4) if xs else None

    def block(sel: list[dict]) -> dict:
        comp = [x for x in sel if not x["partial"]]
        part = [x for x in sel if x["partial"]]
        return {"n_complete": len(comp), "male_pooled": mean([x["abs_log_error"] for x in comp]), "male_pooled_town_out": mean([x["abs_log_error_town_out"] for x in comp]),
                "male_flat": mean([x["abs_log_error_flat"] for x in comp]), "inside_p10_p90": sum(x["inside_p10_p90"] for x in comp),
                "n_partial": len(part), "floor_shortfall_pooled": mean([x["floor_shortfall_log"] for x in part]), "floor_shortfall_flat": mean([x["floor_shortfall_log_flat"] for x in part])}

    pa = block([x for x in recs if x["state"] == "42"])
    other = block([x for x in recs if x["state"] != "42"])
    passed = (pa["male_pooled"] is not None and pa["male_pooled"] < pa["male_flat"]
              and pa["floor_shortfall_pooled"] is not None and pa["floor_shortfall_pooled"] <= pa["floor_shortfall_flat"] + 0.10)
    return {"method": "E-101 leave-one-county-out on the fee tuning rows (locked units excluded): the prior is refitted without every row of the held-out row's county; the estimate is the prior median for its state and class; the flat comparison is $10,000 (fees_per_unit_pa_now central). MALE = mean absolute log error on complete totals; floor shortfall = mean of max(0, log floor - log estimate) on partial totals (lower bounds).",
            "rule": "PASS iff on the Pennsylvania rows (1) MALE pooled < MALE flat and (2) floor shortfall pooled <= floor shortfall flat + 0.10. Rows outside Pennsylvania are reported, not gating.",
            "pennsylvania": pa, "outside_pennsylvania": other, "pass": passed, "rows": recs}


# --------------------------------------------------------------------------- build the runtime file


def _acs_cousub_detached(path: Path, state: str) -> dict[str, int]:
    out: dict[str, int] = {}
    with path.open() as f:
        head = f.readline().rstrip("\n").split("|")
        i_geo, i_det = head.index("GEO_ID"), head.index("B25024_E002")
        for line in f:
            parts = line.rstrip("\n").split("|")
            g = parts[i_geo]
            if g.startswith(f"0600000US{state}"):
                out[g[9:]] = int(parts[i_det] or 0)
    return out


PA_COUSUB = {  # municipality (validation/pa_fee_sample.json) -> 10-digit county subdivision GEOID (Census Gazetteer)
    "Philadelphia": "4210160000", "Pittsburgh": "4200361000", "Allentown": "4207702000", "Cranberry Township": "4201916920",
    "Lower Macungie Township": "4207744952", "Peters Township": "4212559608", "Lower Paxton Township": "4204345056",
    "Weatherly Borough": "4202581856", "Lower Makefield Township": "4201744968", "Upper Macungie Township": "4207779104",
    "Manheim Township": "4207146896", "East Stroudsburg Borough": "4208921872", "Brighton Township": "4200708680",
    "College Township": "4202715136", "Bellefonte Borough": "4202705256", "Mansfield Borough": "4211747080",
    "Hampton Township": "4200332328", "East Goshen Township": "4202921192", "Upper Providence Township": "4209179256",
    "Palmer Township": "4209557672", "Hilltown Township": "4201734952", "Worcester Township": "4209186496",
    "Easttown Township": "4202921928", "Warrington Township": "4213381056", "Conestoga Township": "4207115592",
    "City of Lancaster": "4207141216", "City of Harrisburg": "4204332800", "City of Erie": "4204924000",
}


def local_evidence(rows: list[dict], b25024: Path, data_dir: Path) -> dict[str, dict]:
    """Per county with recorded towns: each town's share of the county's single-family detached homes (ACS 2020-2024
    B25024_002), its total and whether the total is partial. Shares are capped so a county never exceeds 1."""
    import polars as pl

    county_det = {r["geoid"]: r["units_1_detached"] or 0 for r in pl.read_parquet(data_dir / "processed/acs5_housing.parquet").iter_rows(named=True)}
    place_det = {r["geoid"]: r["units_1_detached"] or 0 for r in pl.read_parquet(data_dir / "processed/acs5_place_housing.parquet").iter_rows(named=True)}
    cousub = _acs_cousub_detached(b25024, "42")
    surveys = {r["municipality"]: r for r in json.loads(SURVEYS.read_text())["rows"]}
    out: dict[str, dict] = {}
    for r in rows:
        if r["state"] == "42":
            geo = PA_COUSUB[r["unit"]]
            det = cousub[geo]
        else:
            geo = surveys[r["unit"]]["place_geoid"]
            det = place_det[geo]
        cd = county_det[r["county"]]
        town = {"unit": r["unit"], "geoid": geo, "sf_detached": det, "share": det / cd if cd else 0.0, "total": r["total"], "partial": r["partial"],
                "locked_fee_unit": r["unit"] in crossval.locked("fees"), "source": r["source"]}
        out.setdefault(r["county"], {"state": r["state"], "class": r["cls"], "county_sf_detached": cd, "towns": []})["towns"].append(town)
    for c in out.values():
        tot = sum(t["share"] for t in c["towns"])
        if tot > 1:  # a multi-county city counted against its primary county only
            for t in c["towns"]:
                t["share"] *= 1 / tot
            c["shares_scaled_to_one"] = True
        for t in c["towns"]:
            t["share"] = round(t["share"], 4)
        c["covered_share"] = round(sum(t["share"] for t in c["towns"]), 4)
    return dict(sorted(out.items()))


def build(b25024: Path, data_dir: Path) -> dict:
    classes = county_classes(data_dir)
    rows = with_classes(raw_rows(), classes)
    tune = tuning_rows(rows)
    ft = fit(tune)
    states = sorted({r["state"] for r in rows}) + ["other"]
    priors = {st: {c: dict(zip(("mean_log", "sd_log"), (round(v, 6) for v in level_prior(ft, st if st != "other" else "__none__", c)))) for c in CLASSES} for st in states}
    doc = {
        "experiment": "E-101", "decision": "D-138",
        "built_by": "uv run --frozen python -m pipeline.fee_pool build --b25024 <acsdt5y2024-b25024.dat>",
        "what": "Fees per new single-family home (total of development, connection and permit fees). Prior: log fee = mu + class effect + state effect + town spread, fitted to the admissible fee rows (censored for partial totals). A county's fee = its towns with recorded fees, weighted by their share of the county's single-family detached homes, + the uncovered share at the prior for its state and class.",
        "similarity_rule": f"county density class by homes per square mile of land: rural < {SUBURBAN_FROM:g} <= suburban < {URBAN_FROM:g} <= urban (assumptions/eligibility.yaml)",
        "weights": "a county moves toward its recorded towns in proportion to the share of its single-family detached homes they hold (ACS 2020-2024 B25024_002, county subdivisions in Pennsylvania, places elsewhere, primary county); complete totals as recorded, partial totals drawn from the prior above their floor",
        "settings": {"K0_class_pseudo_rows": K0, "tau_floor": TAU_FLOOR},
        "fit": {"mu": round(ft["mu"], 6), "class_effect": {k: round(v, 6) for k, v in ft["class_effect"].items()}, "state_effect": {k: round(v, 6) for k, v in ft["state_effect"].items()},
                "s_town_spread_log": round(ft["s"], 6), "tau_between_states_log": round(ft["tau"], 6), "n_rows": ft["n_rows"], "n_complete": ft["n_complete"], "n_partial": ft["n_partial"], "rows_by_class": ft["rows_by_class"]},
        "level_prior": priors,
        "level_prior_note": "mean_log, sd_log of a municipality's log fee; 'other' = a state with no fee rows (pooled class prior, between-state spread added). Draw: exp(mean_log + sd_log z), z = fees_pool_z_<class>.",
        "fit_rows": [{"unit": r["unit"], "state": r["state"], "county": r["county"], "class": r["cls"], "total": r["total"], "partial": r["partial"]} for r in tune],
        "local": local_evidence(rows, b25024, data_dir),
    }
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    return doc


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["build", "cv"])
    ap.add_argument("--b25024", type=Path, help="ACS 2020-2024 5-year table-based Summary File B25024 (.dat)")
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data")
    a = ap.parse_args()
    E101.mkdir(parents=True, exist_ok=True)
    if a.command == "build":
        if not a.b25024:
            ap.error("build needs --b25024")
        d = build(a.b25024, a.data_dir)
        (E101 / "fee_pool.json").write_text(json.dumps({"fit": d["fit"], "level_prior": d["level_prior"]}, indent=1) + "\n")
        print(json.dumps(d["fit"]), "\n", json.dumps(d["level_prior"]))
    else:
        rows = with_classes(raw_rows(), county_classes(a.data_dir))
        r = cross_validate(rows)
        (E101 / "cv.json").write_text(json.dumps(r, indent=1, ensure_ascii=False) + "\n")
        print(json.dumps({k: r[k] for k in ("pennsylvania", "outside_pennsylvania", "pass")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
