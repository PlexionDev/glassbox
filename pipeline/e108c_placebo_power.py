"""E-108c (amends D-143 and D-147): criterion 7 placebo centring, minimum detectable effects and separation where powered.

What:   Re-runs E-107 (pipeline.e107_pooled.run: seeded, unchanged) keeping each case's eligible synthetic-control
        placebo effects, checks that the re-run reproduces validation/experiments/e107/results.json exactly (cases and
        pools, both variants), rebuilds each pool's placebo draws exactly as E-107 does (checked against its p and 90%
        band), then applies the rule registered in E-108c (validation/experiments.json):
          (a) no spurious effects: the median placebo effect's 90% interval (bootstrap of the eligible placebo elements;
              pools rebuild their draws from resampled case elements) contains 0, or |median| <= MEDIAN_TOL; both variants;
          (b) minimum detectable effect (MDE): governing MDE from the E-107 diagnosis, (1.645 + 0.84) x DiD pre-trend
              SD / sqrt(post years), log points, beside the model's expected effect from the same file; a pool's MDE =
              sqrt(sum MDE_i^2) / n and its expected effect the mean of its cases'. Also reported (not governing): the
              placebo-distribution MDE = 2.485 x the SD of the eligible placebo effects (main variant, share units);
          (c) separation where powered: rows with expected / MDE >= 1 must separate (E-107's rule, both variants).
        Amended (Paul, 2026-10-18): the placebo-distribution MDE governs "powered" and (c); the diagnostic MDE is shown
        beside it (powered_diagnostic, c_met_diagnostic). Every other value is unchanged.
Why:    Paul (2026-10-17): revise criterion 7 so that separation is required only where a case can detect the
        expected effect, keep the original rule's result visible, and report every case's placebo p and MDE.
Output: validation/experiments/e108c/power.json.
Usage:  uv run --frozen python -m pipeline.e108c_placebo_power
"""

from __future__ import annotations

import json
import math
import random
import statistics as st
from pathlib import Path

from pipeline import e107_pooled as e107

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "validation/experiments/e107/results.json"
DIAG = ROOT / "validation/experiments/e107/diagnosis.json"
OUT = ROOT / "validation/experiments/e108c/power.json"
MEDIAN_TOL = 0.05
SEED = 108
REPS_CASE, REPS_POOL = 2000, 500
POOL_DRAWS_BOOT = e107.B_DRAWS  # the registered rule: each replicate rebuilds the pool's 5,000 draws
Z = 1.645 + 0.84  # one-sided 5% test (two-sided p <= 0.10) at 80% power
VARIANTS = ("main", "anticipation_free")


def _q(xs: list[float], q: float) -> float:
    return e107._q(xs, q)


def median_ci(elig_by_case: list[list[float]], key: str, pool: bool) -> tuple[float, list[float]]:
    rng = random.Random(f"{SEED}|{key}")
    if not pool:
        xs = elig_by_case[0]
        meds = [st.median([rng.choice(xs) for _ in xs]) for _ in range(REPS_CASE)]
        return st.median(xs), [_q(meds, 0.05), _q(meds, 0.95)]
    meds = []
    for _ in range(REPS_POOL):
        res = [[rng.choice(xs) for _ in xs] for xs in elig_by_case]
        meds.append(st.median([sum(rng.choice(xs) for xs in res) / len(res) for _ in range(POOL_DRAWS_BOOT)]))
    return None, [_q(meds, 0.05), _q(meds, 0.95)]


def pool_mde(mdes: list[float]) -> float:
    """MDE of an equal-weight mean of independent cases: sqrt(sum MDE_i^2) / n."""
    return math.sqrt(sum(m * m for m in mdes)) / len(mdes)


def rerun_e107() -> dict[tuple[str, str], dict]:
    """E-107 re-run (seeded, unchanged), keeping each case's eligible placebo effects and its effect; refuses unless it
    reproduces validation/experiments/e107/results.json exactly."""
    captured: dict[tuple[str, str], dict] = {}
    public = e107._public

    def keep(r: dict) -> dict:
        captured[(r["case"], r["variant"])] = {"sc_elig": list(r["_sc_elig"]), "effect": r["_effects"][0]}
        return public(r)

    e107._public = keep
    try:
        doc = e107.run()
    finally:
        e107._public = public
    committed = json.loads(RESULTS.read_text())
    if json.loads(json.dumps(doc["cases"])) != committed["cases"] or json.loads(json.dumps(doc["pools"])) != committed["pools"]:
        raise SystemExit("the E-107 re-run does not reproduce validation/experiments/e107/results.json")
    return captured


def main() -> int:
    out = build(rerun_e107())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    for r in out["rows"]:
        print(r["row"], r["effect_share"], r["placebo_p"], r["mde_log"], r["expected_over_mde"], r["powered"], r["separates"], r["centred"],
              {v: (x["median"], x["ci_90"]) for v, x in r["centring"].items()}, "placebo-MDE ratio", r["expected_over_mde_placebo"])
    print("a_met", out["a_met"], "c_met", out["c_met"], "powered", out["powered_rows"], "diagnostic", out["c_met_diagnostic"], out["powered_rows_diagnostic"])
    return 0


def build(captured: dict[tuple[str, str], dict]) -> dict:
    """The E-108c document from the E-107 placebo effects (a re-run's, or the saved ones: P0 make eval-recompute)."""
    committed = json.loads(RESULTS.read_text())
    diag = {c["case"]: c for c in json.loads(DIAG.read_text())["cases"]}
    rows = []
    for c, x in committed["cases"].items():
        d = diag[c]
        a = {}
        for v in VARIANTS:
            el = captured[(c, v)]["sc_elig"]
            med, ci = median_ci([el], f"{c}|{v}", pool=False)
            a[v] = {"median": round(med, 4), "ci_90": [round(ci[0], 4), round(ci[1], 4)], "n": len(el),
                    "passes": (ci[0] <= 0 <= ci[1]) or abs(med) <= MEDIAN_TOL}
        el = captured[(c, "main")]["sc_elig"]
        exp_share = math.exp(d["expected_effect_log"]) - 1
        mde_pl = Z * st.stdev(el)
        rows.append({"kind": "case", "row": c, "cases": [c], "effect_share": x["variants"]["main"]["sc"]["effect_share"],
                     "placebo_p": x["variants"]["main"]["sc"]["placebo"]["p"], "placebo_p_anticipation_free": x["variants"]["anticipation_free"]["sc"]["placebo"]["p"],
                     "expected_log": d["expected_effect_log"], "expected_source": d["expected_effect_source"],
                     "mde_log": d["mde_log"], "expected_over_mde": round(d["expected_effect_log"] / d["mde_log"], 2),
                     "mde_placebo_share": round(mde_pl, 4), "expected_share": round(exp_share, 4), "expected_over_mde_placebo": round(exp_share / mde_pl, 2),
                     "separates": x["verdict"]["separates"], "centring": a})
    for name, p in committed["pools"].items():
        members = p["cases"]
        a = {}
        for v in VARIANTS:
            els = [captured[(m, v)]["sc_elig"] for m in members]
            rng = random.Random(f"{e107.SEED}|{name}|{v}")  # E-107's own pool draws, rebuilt exactly
            draws = [sum(rng.choice(xs) for xs in els) / len(els) for _ in range(e107.B_DRAWS)]
            sep = e107._sep(sum(captured[(m, v)]["effect"] for m in members) / len(members), draws)
            want = p["variants"][v]["sc"]["placebo"]
            if sep["p"] != want["p"] or sep["band_90"] != want["band_90"]:
                raise SystemExit(f"pool {name} {v}: rebuilt draws do not reproduce E-107 (p {sep['p']} vs {want['p']})")
            med = st.median(draws)
            _, ci = median_ci(els, f"pool|{name}|{v}", pool=True)
            a[v] = {"median": round(med, 4), "ci_90": [round(ci[0], 4), round(ci[1], 4)], "n_draws": len(draws),
                    "passes": (ci[0] <= 0 <= ci[1]) or abs(med) <= MEDIAN_TOL}
            if v == "main":
                main_draws = draws
        exp_log = sum(diag[m]["expected_effect_log"] for m in members) / len(members)
        mde = pool_mde([diag[m]["mde_log"] for m in members])
        exp_share = sum(math.exp(diag[m]["expected_effect_log"]) - 1 for m in members) / len(members)
        mde_pl = Z * st.stdev(main_draws)
        rows.append({"kind": "pool", "row": f"pool: {name}", "cases": members, "in_rule": p["in_rule"], "effect_share": p["variants"]["main"]["sc"]["effect_share"],
                     "placebo_p": p["variants"]["main"]["sc"]["placebo"]["p"], "placebo_p_anticipation_free": p["variants"]["anticipation_free"]["sc"]["placebo"]["p"],
                     "expected_log": round(exp_log, 4), "mde_log": round(mde, 4), "expected_over_mde": round(exp_log / mde, 2),
                     "mde_placebo_share": round(mde_pl, 4), "expected_share": round(exp_share, 4), "expected_over_mde_placebo": round(exp_share / mde_pl, 2),
                     "separates": p["verdict"]["separates"], "centring": a})
    for r in rows:
        r["powered"] = r["expected_over_mde_placebo"] >= 1  # governing (Paul, 2026-10-18)
        r["powered_diagnostic"] = r["expected_over_mde"] >= 1
        r["centred"] = all(v["passes"] for v in r["centring"].values())
        r["in_rule"] = r.get("in_rule", True)
    rule = [r for r in rows if r["in_rule"]]
    powered = [r for r in rule if r["powered"]]
    powered_diag = [r for r in rule if r["powered_diagnostic"]]
    out = {"experiment": "E-108c", "decision": "D-143, D-147 (amended)",
           "description": __doc__.split("\n\n")[0],
           "rule": {"a": f"median placebo effect's 90% bootstrap interval contains 0, or |median| <= {MEDIAN_TOL} of the pre-period level (share units), both variants, every in-rule pool and case",
                    "b": "expected / MDE for every pool and case on two measures: the placebo-distribution MDE (2.485 x SD of the eligible "
                         "placebo effects, share; governing) and the diagnostic MDE (E-107 diagnosis, log points; shown beside it)",
                    "c": "rows with expected / placebo-distribution MDE >= 1 must separate (E-107 rule); the diagnostic-basis result is "
                         "reported as c_met_diagnostic (Paul, 2026-10-18)"},
           "governing_mde": "placebo-distribution (Paul, 2026-10-18); diagnostic shown beside it",
           "reproduces_e107": True,
           "a_met": all(r["centred"] for r in rule), "c_met": all(r["separates"] for r in powered),
           "c_met_diagnostic": all(r["separates"] for r in powered_diag),
           "powered_rows": [r["row"] for r in powered], "powered_rows_diagnostic": [r["row"] for r in powered_diag], "rows": rows}
    return json.loads(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    raise SystemExit(main())
