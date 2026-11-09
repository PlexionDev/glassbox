"""Eligible lots and lot room — estimates for counties without usable parcels, and their validation.

What:   Counties without usable parcel data estimate
          (1) single-family detached lots = ACS single-family detached homes × k, and
          (2) lot room = the share of those lots of at least ~5,000 sq ft
              (0.115 acre), enough for a detached ADU or a small 2–6-home
              building, from county housing density, the share of homes built
              before 1940 and the attached share of single-unit homes.
        This script validates both on counties that DO have parcel counts
        (validation/eligible_lots_truth.json) and writes the full error
        distribution (validation/eligible_lots_validation.json), which sets
        each county's range and confidence label in the model (D-042, D-046).
Design: Counties are classed rural / suburban / urban by housing density.
        Cross-validation standard (D-057, pipeline/crossval.py): ~20% of truth
        counties are LOCKED by a salted hash of the GEOID and never used while
        tuning; models are chosen on the rest by hide-one-county error, also
        reported hide-one-state (the whole state left out of the fit), and the
        locked set is scored once with `--final`. Errors are reported per
        class: typical, 10th/90th percentiles, worst cases and which counties.
        Rowhouse-dominant counties (attached ≥ 50% of single-unit homes) are
        reported separately: ACS over-reports "detached" homes there.
Usage:  uv run python -m pipeline.eligible_lots [--data-dir data]
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import polars as pl

from pipeline import crossval

ROOT = Path(__file__).resolve().parent.parent
TRUTH = ROOT / "validation/eligible_lots_truth.json"
OUT = ROOT / "validation/eligible_lots_validation.json"
ATTACHED_DOMINANT = 0.5
DENSE_CORE_SFD_SHARE = 0.10  # single-family detached < 10% of all homes (e.g. Manhattan, the Bronx)
SEASONAL = __import__("re").compile(r"Seasonal 260 excluded \((\d+)\)")
USABLE_CONFIDENCE = {"high", "medium"}
DENSITY_CLASSES = [("rural", 0.0, 75.0), ("suburban", 75.0, 750.0), ("urban", 750.0, math.inf)]  # homes per sq mi of land
ROOM_ACRES = "lt_0115"  # bin of lots under 0.115 acre (~5,000 sq ft): too small
# D-363 (input-data change after model-freeze-3): the model forms production reads stay the ones freeze-3 chose
# (lot count: one ratio per density class; lot room: ln(density) and the pre-1940 share). Their coefficients are refitted
# on the remaining truth rows. The hide-one-county choice among the candidates is still computed and reported
# (`free_choice`); a different free choice is a next-version item, not applied after the freeze.
FROZEN_LOT_MODEL, FROZEN_ROOM_MODEL = "density_class", "log_density_pre1940"


# --------------------------------------------------------------------------- data


def density_class(density: float) -> str:
    return next(name for name, lo, hi in DENSITY_CLASSES if lo <= density < hi)


def load_single_unit(data_dir: Path) -> list[dict]:
    """Counties whose parcel codes do not separate detached from attached homes (D-057): checked against
    ACS single-unit homes (detached + attached) — a second truth definition, so these counties still count."""
    truth = json.loads(TRUTH.read_text())["rows"]
    acs = {r["geoid"]: r for r in pl.read_parquet(data_dir / "processed/acs5_housing.parquet").iter_rows(named=True)}
    land = {r["geoid"]: r for r in pl.read_parquet(data_dir / "processed/county_land_area.parquet").iter_rows(named=True)}
    locked = crossval.locked("eligible_lots")
    pts = []
    for t in truth:
        if t["truth_definition"] != "single_unit_any" or not t["sf_parcels"] or t["confidence"] not in USABLE_CONFIDENCE | {"low"}:
            continue
        a, g = acs.get(t["geoid"]), land.get(t["geoid"])
        if a is None or g is None or not (a["units_1_detached"] or 0) + (a["units_1_attached"] or 0):
            continue
        density = a["housing_units"] / g["land_sqmi"]
        pts.append({"geoid": t["geoid"], "county": t["county"], "state": t["state"], "confidence": t["confidence"],
                    "log_ratio": math.log(t["sf_parcels"] / (a["units_1_detached"] + a["units_1_attached"])),
                    "class": density_class(density), "split": "test" if t["geoid"] in locked else "train"})
    return sorted(pts, key=lambda p: p["geoid"])


def load(data_dir: Path) -> list[dict]:
    truth = json.loads(TRUTH.read_text())["rows"]
    acs = {r["geoid"]: r for r in pl.read_parquet(data_dir / "processed/acs5_housing.parquet").iter_rows(named=True)}
    land = {r["geoid"]: r for r in pl.read_parquet(data_dir / "processed/county_land_area.parquet").iter_rows(named=True)}
    pts = []
    for t in truth:
        if t["truth_definition"] != "single_family_detached" or t["sf_parcels"] is None or t["confidence"] not in USABLE_CONFIDENCE:
            continue
        if t["terms"] == "restricted":
            continue
        a, g = acs.get(t["geoid"]), land.get(t["geoid"])
        if a is None or g is None or not a["units_1_detached"]:
            continue
        det, att = a["units_1_detached"], a["units_1_attached"]
        sf = t["sf_parcels"]
        # New York's counts left out seasonal homes (class 260); ACS counts them,
        # so they are added back to compare like with like.
        m = SEASONAL.search(t["notes"] or "")
        if t["state"] == "NY" and m:
            sf += int(m.group(1))
        density = a["housing_units"] / g["land_sqmi"]
        bins = t["lot_bins_acres"]
        known = sum(v for k, v in bins.items() if k != "missing") if bins else 0
        pts.append({
            "geoid": t["geoid"], "county": t["county"], "state": t["state"], "terms": t["terms"],
            "log_ratio": math.log(sf / det),
            "sfd_share": det / a["housing_units"],
            "attached_share": att / (det + att),
            "log_density": math.log(density), "density": density, "class": density_class(density),
            "pre1940": a["built_1939_earlier"] / a["year_built_total"],
            # Lot room is measured only where acreage covers most single-family parcels.
            "room_share": (1 - bins[ROOM_ACRES] / known) if bins and known >= 0.8 * t["sf_parcels"] else None,
        })
    locked_lots, locked_room = crossval.locked("eligible_lots"), crossval.locked("lot_room")
    for p in pts:
        p["group"] = ("rowhouse" if p["attached_share"] >= ATTACHED_DOMINANT
                      else "dense_core" if p["sfd_share"] < DENSE_CORE_SFD_SHARE else p["class"])
        p["split"] = "test" if p["geoid"] in locked_lots else "train"
        p["room_split"] = "test" if p["geoid"] in locked_room else "train"
    return sorted(pts, key=lambda p: p["geoid"])


# --------------------------------------------------------------------------- tiny least squares


def ols(xs: list[list[float]], ys: list[float]) -> list[float]:
    """Least squares with an intercept, by the normal equations (few input columns, standard library only).
    An input column that is zero in every fitted row (a density class with no county left in a hide-one fold, D-363) has
    no information: its coefficient is 0, so that class takes the base level, and the rest is solved as usual."""
    if xs and xs[0]:
        empty = [j for j in range(len(xs[0])) if all(x[j] == 0 for x in xs)]
        if empty:
            keep = [j for j in range(len(xs[0])) if j not in empty]
            sub = ols([[x[j] for j in keep] for x in xs], ys)
            out = [sub[0]] + [0.0] * len(xs[0])
            for i, j in enumerate(keep):
                out[1 + j] = sub[1 + i]
            return out
    X = [[1.0, *x] for x in xs]
    k = len(X[0])
    A = [[sum(r[i] * r[j] for r in X) for j in range(k)] for i in range(k)]
    b = [sum(r[i] * y for r, y in zip(X, ys)) for i in range(k)]
    for c in range(k):  # Gauss–Jordan elimination with partial pivoting
        p = max(range(c, k), key=lambda r: abs(A[r][c]))
        A[c], A[p], b[c], b[p] = A[p], A[c], b[p], b[c]
        for r in range(k):
            if r != c and A[c][c]:
                f = A[r][c] / A[c][c]
                A[r] = [x - f * y for x, y in zip(A[r], A[c])]
                b[r] -= f * b[c]
    return [b[i] / A[i][i] for i in range(k)]


def predict(beta: list[float], x: list[float]) -> float:
    return beta[0] + sum(bi * xi for bi, xi in zip(beta[1:], x))


# --------------------------------------------------------------------------- models

LOT_MODELS = {
    "constant": lambda p: [],
    "density_class": lambda p: [1.0 if p["class"] == "suburban" else 0.0, 1.0 if p["class"] == "urban" else 0.0],
    "log_density": lambda p: [p["log_density"]],
    "log_density_attached_pre1940": lambda p: [p["log_density"], p["attached_share"], p["pre1940"]],
}
logit = lambda s: math.log(max(1e-4, min(1 - 1e-4, s)) / (1 - max(1e-4, min(1 - 1e-4, s))))
expit = lambda z: 1 / (1 + math.exp(-z))
ROOM_MODELS = {
    "log_density": lambda p: [p["log_density"]],
    "log_density_pre1940": lambda p: [p["log_density"], p["pre1940"]],
    "log_density_attached_pre1940": lambda p: [p["log_density"], p["attached_share"], p["pre1940"]],
}


def errors_for(pts: list[dict], feats, y, train: list[dict], err, loo: bool, hide_state: bool = False) -> list[dict]:
    """Errors when each county is predicted from a fit without it (loo), without its whole state (hide_state), or from `train`."""
    out = []
    for p in pts:
        fit_on = ([q for q in train if q["state"] != p["state"]] if hide_state
                  else [q for q in train if q["geoid"] != p["geoid"]] if loo else train)
        crossval.assert_untouched([q["geoid"] for q in fit_on], "eligible_lots" if y is LOT_Y else "lot_room")
        beta = ols([feats(q) for q in fit_on], [y(q) for q in fit_on])
        out.append({"geoid": p["geoid"], "county": p["county"], "state": p["state"], "class": p["class"], "error": err(p, predict(beta, feats(p)))})
    return out


def summary(errs: list[dict], key: str) -> dict:
    if not errs:
        return {"n": 0}
    xs = sorted(e[key] for e in errs)
    n = len(xs)
    q = lambda f: xs[min(n - 1, max(0, round(f * (n - 1))))]
    worst = sorted(errs, key=lambda e: -abs(e[key]))[:3]
    return {
        "n": n,
        "typical_abs": round(sorted(abs(x) for x in xs)[n // 2], 4),
        "rmse": round(math.sqrt(sum(x * x for x in xs) / n), 4),
        "p10": round(q(0.1), 4), "p90": round(q(0.9), 4),
        "worst": [{"county": f"{w['county']}, {w['state']}", "class": w["class"], key: round(w[key], 4)} for w in worst],
    }


def by_class(errs: list[dict], key: str) -> dict:
    return {"all": summary(errs, key), **{c: summary([e for e in errs if e["class"] == c], key) for c, _, _ in DENSITY_CLASSES}}


LOT_Y = lambda p: p["log_ratio"]


def robust_choice(loo_errors: dict[str, list[float]]) -> str:
    """Model choice by the lowest hide-one-county MEAN ABSOLUTE error (D-057, adopted on principle):
    a few extreme counties (e.g. New York City boroughs) cannot dominate the choice the way they do a
    squared-error rule. Ties go to the simpler model (models are listed simplest first)."""
    mae = {k: sum(abs(x) for x in es) / len(es) for k, es in loo_errors.items()}
    best = min(mae.values())
    return next(k for k in loo_errors if mae[k] <= best + 1e-12)


# --------------------------------------------------------------------------- state pooling (E-119, D-153; D-136)


def one_way(errs: list[dict]) -> dict:
    """Method-of-moments one-way random effects by state (unbalanced): between-state variance of the state means
    (tau2, floored at 0), within-state mean square (sigma2) and n0, the effective group size."""
    g: dict[str, list[float]] = {}
    for e in errs:
        g.setdefault(e["state"], []).append(e["error"])
    N, K = sum(len(v) for v in g.values()), len(g)
    mean = {s: sum(v) / len(v) for s, v in g.items()}
    gm = sum(sum(v) for v in g.values()) / N
    ssb = sum(len(v) * (mean[s] - gm) ** 2 for s, v in g.items())
    ssw = sum(sum((x - mean[s]) ** 2 for x in v) for s, v in g.items())
    msw = ssw / (N - K) if N > K else 0.0
    if K < 2:  # one state: no between-state information
        return {"states": K, "n": N, "tau2": 0.0, "sigma2": msw, "n0": float(N), "state_means": mean}
    msb = ssb / (K - 1)
    n0 = (N - sum(len(v) ** 2 for v in g.values()) / N) / (K - 1)
    return {"states": K, "n": N, "tau2": max(0.0, (msb - msw) / n0), "sigma2": msw, "n0": n0, "state_means": mean}


def state_pooling(train: list[dict], feats) -> dict:
    """Eligible-lot range components with a between-state term and partial pooling (E-119; D-136).

    A county's log error = (its state's shift from the national ratio) + (its own deviation within the state).
      P       between-state variance of a state's shift when the state is ABSENT from the fit: the method-of-moments
              between component of the hide-one-state errors (it includes the national centre's own noise);
      sigma2  within-state variance: the within mean square of the hide-one-county errors;
      state j with n_j training counties and mean hide-one-county error m_j: shrinkage weight
              B_j = n_j P / (n_j P + sigma2), centre shift B_j m_j, remaining shift variance P (1 - B_j);
              a state with no training county: B = 0, shift 0, variance P (it borrows entirely);
      within  each county's hide-one-county error minus its state's mean, x sqrt(n_j / (n_j - 1)) (states with
              n_j >= 2), by density class.
    Draw (model/src/eligibility.ts): log error = shift_j + sqrt(V_j) z + w, z standard normal, w from the class pool."""
    err = lambda p, pred: p["log_ratio"] - pred
    r = errors_for(train, feats, LOT_Y, train, err, True)
    h = errors_for(train, feats, LOT_Y, train, err, True, hide_state=True)
    P = one_way(h)["tau2"]
    wc = one_way(r)
    sigma2 = wc["sigma2"]
    n: dict[str, int] = {}
    for e in r:
        n[e["state"]] = n.get(e["state"], 0) + 1
    fips = {p["state"]: p["geoid"][:2] for p in train}
    states = {}
    for s, m in sorted(wc["state_means"].items()):
        B = n[s] * P / (n[s] * P + sigma2) if n[s] * P + sigma2 > 0 else 0.0
        states[s] = {"fips": fips[s], "n": n[s], "mean_error": m, "weight": B, "shift": B * m, "variance": P * (1 - B)}
    within = [{"geoid": e["geoid"], "state": e["state"], "class": e["class"],
               "error": (e["error"] - wc["state_means"][e["state"]]) * math.sqrt(n[e["state"]] / (n[e["state"]] - 1))}
              for e in r if n[e["state"]] >= 2]
    return {"between_state_variance": P, "within_state_variance": sigma2, "states": states, "within": within}


def _norm_cdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def pooled_quantile(shift: float, variance: float, pool: list[float], p: float) -> float:
    """Quantile p of shift + sqrt(variance) z + w, w uniform over `pool` (a normal mixture), by bisection.
    With zero variance, the pool's own quantile (linear interpolation, as humming._q) plus the shift."""
    xs = sorted(pool)
    if variance <= 1e-12:  # sd below 1e-6: treat as zero (the bisection would return a step quantile)
        k = (len(xs) - 1) * p
        lo, hi = math.floor(k), math.ceil(k)
        return shift + xs[lo] + (xs[hi] - xs[lo]) * (k - lo)
    sd = math.sqrt(variance)
    cdf = lambda x: sum(_norm_cdf((x - shift - w) / sd) for w in xs) / len(xs)
    a, b = shift + xs[0] - 8 * sd, shift + xs[-1] + 8 * sd
    for _ in range(80):
        m = (a + b) / 2
        a, b = (m, b) if cdf(m) < p else (a, m)
    return (a + b) / 2


def pooling_adopted() -> bool:
    """assumptions/eligibility.yaml eligible_lot_state_pooling = 1 (absent or 0: production draws the pooled
    hide-one-county errors, as before E-119); the same entry cli/run.ts reads."""
    import yaml

    doc = yaml.safe_load((ROOT / "assumptions/eligibility.yaml").read_text())
    return any(q["id"] == "eligible_lot_state_pooling" and q["value"] == 1 for q in doc["parameters"])


def pooled_holdout_ranges(train: list[dict], feats) -> dict:
    """The state-pooled ranges scored the way criterion 1 scores the current ones (E-119): every range component (the
    ratio fit, P, the within variance, the shift and the within pool) is refitted without the held-out unit; the model
    choice and the density-class cutoffs come from all training counties, as before E-119. Hide-one-state: fit and components on the other states; the county's state has no
    evidence (shift 0, variance P). Hide-one-county: fit and components without the county; its state keeps its
    other counties as evidence (shift and variance from them). y = the county's error from that fit minus the shift;
    a unit is scored only when its class pool has at least 5 within-state errors (as humming.loo_rows)."""
    err = lambda p, pred: p["log_ratio"] - pred
    probs = {"q10": 0.1, "q25": 0.25, "q75": 0.75, "q90": 0.9}
    out = {"hide_one_state": [], "hide_one_county": []}
    for hold, key in (("state", "hide_one_state"), ("geoid", "hide_one_county")):
        for unit in sorted({p[hold] for p in train}):
            fit_on = [q for q in train if q[hold] != unit]
            held = [q for q in train if q[hold] == unit]
            comp = state_pooling(fit_on, feats)
            for p, e in zip(held, errors_for(held, feats, LOT_Y, fit_on, err, False)):
                s = comp["states"].get(p["state"]) if hold == "geoid" else None
                shift, var = (s["shift"], s["variance"]) if s else (0.0, comp["between_state_variance"])
                pool = [w["error"] for w in comp["within"] if w["class"] == p["class"]]
                if len(pool) < 5:
                    continue
                out[key].append({"geoid": p["geoid"], "state": p["state"], "class": p["class"], "y": round(e["error"] - shift, 6),
                                 **{k: round(pooled_quantile(0.0, var, pool, q), 6) for k, q in probs.items()}})
    return out


def validate(data_dir: Path, final: bool = False) -> dict:
    pts = load(data_dir)
    ordinary = [p for p in pts if p["group"] not in ("rowhouse", "dense_core")]
    train = [p for p in ordinary if p["split"] == "train"]
    test = [p for p in ordinary if p["split"] == "test"]

    # (1) lot counts: error = log(actual / estimate)
    lot_err = lambda p, pred: p["log_ratio"] - pred
    lot_y = LOT_Y
    lot_loo = {name: [e["error"] for e in errors_for(train, f, lot_y, train, lot_err, True)] for name, f in LOT_MODELS.items()}
    choice = {name: sum(abs(x) for x in es) / len(es) for name, es in lot_loo.items()}
    free_best = robust_choice(lot_loo)
    best = FROZEN_LOT_MODEL
    beta = ols([LOT_MODELS[best](q) for q in train], [lot_y(q) for q in train])
    lot_train = errors_for(train, LOT_MODELS[best], lot_y, train, lot_err, True)
    lot_state = errors_for(train, LOT_MODELS[best], lot_y, train, lot_err, True, hide_state=True)
    lot_test = errors_for(test, LOT_MODELS[best], lot_y, train, lot_err, False) if final else []
    pool = state_pooling(train, LOT_MODELS[best])
    pooled_on = pooling_adopted()
    for e in lot_train + lot_test:
        e["ratio_actual_over_estimate"] = round(math.exp(e["error"]), 4)

    # (2) lot room: error in share points
    room_pts = [p for p in ordinary if p["room_share"] is not None]
    rtrain = [p for p in room_pts if p["room_split"] == "train"]
    rtest = [p for p in room_pts if p["room_split"] == "test"]
    room_y = lambda p: logit(p["room_share"])
    room_err = lambda p, pred: p["room_share"] - expit(pred)
    room_loo = {name: [e["error"] for e in errors_for(rtrain, f, room_y, rtrain, room_err, True)] for name, f in ROOM_MODELS.items()}
    rchoice = {name: sum(abs(x) for x in es) / len(es) for name, es in room_loo.items()}
    free_rbest = robust_choice(room_loo)
    rbest = FROZEN_ROOM_MODEL
    rbeta = ols([ROOM_MODELS[rbest](q) for q in rtrain], [room_y(q) for q in rtrain])
    room_train = errors_for(rtrain, ROOM_MODELS[rbest], room_y, rtrain, room_err, True)
    room_state = errors_for(rtrain, ROOM_MODELS[rbest], room_y, rtrain, room_err, True, hide_state=True)
    room_test = errors_for(rtest, ROOM_MODELS[rbest], room_y, rtrain, room_err, False) if final else []

    rowhouse = [p for p in pts if p["group"] in ("rowhouse", "dense_core")]

    # (3) single-unit lots (detached + attached) where codes do not separate them: constant ratio, same lock.
    su = load_single_unit(data_dir)
    su_train = [p for p in su if p["split"] == "train" and p["confidence"] != "low"]
    su_all_train = [p for p in su if p["split"] == "train"]
    const = lambda p: []
    su_err = errors_for(su_train, const, LOT_Y, su_train, lot_err, True) if su_train else []
    su_state = errors_for(su_train, const, LOT_Y, su_train, lot_err, True, hide_state=True) if su_train else []
    su_with_low = errors_for(su_all_train, const, LOT_Y, su_all_train, lot_err, True) if su_all_train else []
    su_beta = ols([[] for _ in su_train], [p["log_ratio"] for p in su_train]) if su_train else [0.0]
    su_test = errors_for([p for p in su if p["split"] == "test" and p["confidence"] != "low"], const, LOT_Y, su_train, lot_err, False) if final and su_train else []
    return {
        "design": "density classes (homes per sq mi of land): rural < 75 ≤ suburban < 750 ≤ urban; ~20% of truth counties locked by a salted GEOID hash (validation/locked_test_set.json, D-057) and scored only with --final; models chosen by hide-one-county error on the rest, also reported hide-one-state; rowhouse-dominant counties (attached ≥ 50% of single-unit homes) and dense cores (single-family detached < 10% of homes) reported separately; New York seasonal homes (class 260) added back to match ACS",
        "counts": {"all": len(pts), "train": len(train), "test": len(test), "special_cases": len(rowhouse),
                   "by_class": {c: {s: sum(1 for p in ordinary if p["class"] == c and p["split"] == s) for s in ("train", "test")} for c, _, _ in DENSITY_CLASSES},
                   "by_state": {s: sum(1 for p in pts if p["state"] == s) for s in sorted({p["state"] for p in pts})}},
        "lot_count": {
            "model_selection_loo_mae_log": {k: round(v, 4) for k, v in choice.items()},
            "chosen": best,
            "free_choice": free_best,
            "chosen_basis": "the model form freeze-3 chose, kept after the freeze (D-363); free_choice is the hide-one-county choice on these rows",
            "coefficients": [round(b, 5) for b in beta],
            "features": best,
            "train_leave_one_out": by_class(lot_train, "error"),
            "train_hide_one_state": by_class(lot_state, "error"),
            "test": by_class(lot_test, "error") if final else "locked — scored once with --final (D-057)",
            "errors": sorted(lot_train + lot_test, key=lambda e: e["geoid"]),
            "errors_hide_one_state": sorted(lot_state, key=lambda e: e["geoid"]),
            # E-119 (D-153): range components with a between-state term and partial pooling; production draws from
            # them only when assumptions/eligibility.yaml has eligible_lot_state_pooling = 1 (or --lot-state-pooling on).
            "state_pooling": {
                "method": "log error = shift_j + sqrt(variance_j) z + within; between-state variance from hide-one-state "
                          "errors (method of moments), within from hide-one-county errors minus their state mean; "
                          "weight_j = n_j P / (n_j P + within variance); a state with no training county: shift 0, variance P (E-119, D-136)",
                "between_state_variance": round(pool["between_state_variance"], 6),
                "within_state_variance": round(pool["within_state_variance"], 6),
                "states": {s: {k: (round(v, 6) if isinstance(v, float) else v) for k, v in d.items()} for s, d in pool["states"].items()},
                "within_errors": [{"geoid": w["geoid"], "class": w["class"], "error": round(w["error"], 6)} for w in sorted(pool["within"], key=lambda w: w["geoid"])],
            },
            # The ranges production draws, held out (criterion 1 reads them when present): only once pooling is adopted.
            **({"production_ranges": {"method": "state pooling (E-119)", **pooled_holdout_ranges(train, LOT_MODELS[best])}} if pooled_on else {}),
        },
        "lot_room": {
            "definition": "share of single-family detached lots of at least 0.115 acre (~5,000 sq ft)",
            "n_with_acreage": len(room_pts),
            "model_selection_loo_mae_share": {k: round(v, 4) for k, v in rchoice.items()},
            "chosen": rbest,
            "free_choice": free_rbest,
            "chosen_basis": "the model form freeze-3 chose, kept after the freeze (D-363); free_choice is the hide-one-county choice on these rows",
            "coefficients": [round(b, 5) for b in rbeta],
            "train_leave_one_out": by_class(room_train, "error"),
            "train_hide_one_state": by_class(room_state, "error"),
            "test": by_class(room_test, "error") if final else "locked — scored once with --final (D-057)",
            "errors": sorted(room_train + room_test, key=lambda e: e["geoid"]),
        },
        "single_unit_lots": {
            "definition": "parcels holding a one-unit home (codes that do not separate detached from attached) vs ACS detached + attached homes",
            "n_train": len(su_train), "n_train_incl_low_confidence": len(su_all_train),
            "by_state": {s: sum(1 for p in su if p["state"] == s) for s in sorted({p["state"] for p in su})},
            "ratio_parcels_per_acs_single_unit": round(math.exp(su_beta[0]), 4),
            "train_leave_one_out": by_class(su_err, "error"),
            "train_hide_one_state": by_class(su_state, "error"),
            "train_leave_one_out_incl_low_confidence": by_class(su_with_low, "error"),
            "test": by_class(su_test, "error") if final else "locked — scored once with --final (D-057)",
        },
        "special_cases": [{"geoid": p["geoid"], "county": p["county"], "state": p["state"], "group": p["group"],
                           "attached_share": round(p["attached_share"], 3), "sfd_share_of_homes": round(p["sfd_share"], 3),
                               "parcels_over_acs": round(math.exp(p["log_ratio"]), 3)} for p in rowhouse],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data")
    ap.add_argument("--final", action="store_true", help="score the locked test set (once; D-057)")
    args = ap.parse_args()
    r = validate(args.data_dir, final=args.final)
    OUT.write_text(json.dumps(r, indent=1, ensure_ascii=False) + "\n")
    c = r["counts"]
    print(f"Counties: {c['all']} ({c['train']} train, {c['test']} test, {c['special_cases']} special cases); by class {c['by_class']}")
    for part, unit in (("lot_count", "log ratio"), ("lot_room", "share points")):
        x = r[part]
        print(f"\n{part}: chosen '{x['chosen']}' (hide-one-county mean absolute error by model: {x['model_selection_loo_mae_' + ('log' if part == 'lot_count' else 'share')]})")
        for split in ("train_leave_one_out", "train_hide_one_state", "test"):
            if not isinstance(x[split], dict):
                continue
            for cls, s in x[split].items():
                if s.get("n"):
                    worst = "; ".join(f"{w['county']} {w['error']:+.3f}" for w in s["worst"])
                    print(f"  {split:20s} {cls:8s} n={s['n']:3d} typical {s['typical_abs']:.3f} p10 {s['p10']:+.3f} p90 {s['p90']:+.3f} | worst: {worst}  ({unit})")
    print("\nSpecial cases (rowhouse-dominant or dense core):", ", ".join(f"{d['county']} {d['state']} {d['parcels_over_acs']}" for d in r["special_cases"]))
    print(f"Written: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
