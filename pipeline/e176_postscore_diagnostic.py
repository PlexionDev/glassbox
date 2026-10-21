"""E-176 post-score diagnostic (D-241; Paul 2026-10-21). Changes nothing; labelled post-score.

What:   Paul: "If the change doesn't alter any scored number, accept it with the diagnostic. If it does, either adopt
        E-176 exactly as scored and defer the change, or register the changed split as a disclosed third look." The
        post-score change (cli/district-increments.ts) has two parts: common random numbers across scenarios and bills,
        and, in counties holding a D-229 basis place (Philadelphia 42101, Allegheny 42003), two splits (inside and
        outside the basis places, masses fixed) instead of one. This module re-runs E-176's scoring computation
        (pipeline/district_allocation.py, unchanged since the score) on the same held-out rows twice:
          as_scored  - exactly as scored (same seed, same order);
          changed    - with the two-component split in 42003 and 42101 (inside = the basis places, outside = the
                       rest; component masses fixed at their start-year population shares; hurdle and Dirichlet within
                       each component; all-zero within a component = its fixed shares). Common random numbers have no
                       counterpart here: the score splits one series per county, not several bills.
        and reports every scored number that differs, and the held-out places of the two counties.
Output: validation/experiments/e176/postscore_diagnostic.json (with the district comparison added by the caller).
Usage:  uv run python -m pipeline.e176_postscore_diagnostic
"""

from __future__ import annotations

import json
import math
import random
from collections import defaultdict

import pipeline.district_allocation as da

BASIS_COUNTIES = {"42003": {"4261000"}, "42101": {"4260000"}}  # Allegheny: Pittsburgh; Philadelphia: Philadelphia
OUT = da.ROOT / "validation/experiments/e176/postscore_diagnostic.json"


def _sim_components(rows, comps, ab, kap, rng, sims):
    """Split each component separately (mass fixed at its start-year population share)."""
    out = [[0.0] * len(rows) for _ in range(sims)]
    for comp in comps:
        sub = [rows[j] for j in comp]
        mass = sum(r["p"] for r in sub)
        norm = [{**r, "p": r["p"] / mass} for r in sub]
        part = da._simulate_county(norm, ab, kap, rng, sims) if len(sub) > 1 else [[1.0] for _ in range(sims)]
        for k in range(sims):
            for i, j in enumerate(comp):
                out[k][j] = mass * part[k][i]
    return out


def score(variant: str) -> tuple[dict, list]:
    rep = json.loads(da.OUT_E176.read_text())
    df = da.read_places(range(da.SCORE_WINDOW[0], da.SCORE_WINDOW[1] + 1))
    cls = da.county_class()
    units = da.wholly_in_one_district()
    rng = random.Random(da.E176_SEED)
    rows_out, basis_units = [], []
    for county, g in sorted(da.shares_start(df, da.SCORE_WINDOW).group_by("county"), key=lambda x: x[0]):
        rows = sorted(g.to_dicts(), key=lambda r: r["place"])
        test = [i for i, r in enumerate(rows) if r["fips_place"] in units]
        if not test:
            continue
        c = cls.get(county[0], "rural")
        ab = tuple(rep["zero_logit"].get(c, rep["zero_logit"]["all"]))
        kap = rep["kappa_positive"].get(c, rep["kappa_positive"]["all"])
        if variant == "changed" and county[0] in BASIS_COUNTIES:
            inside = [j for j, r in enumerate(rows) if r["fips_place"] in BASIS_COUNTIES[county[0]]]
            outside = [j for j in range(len(rows)) if j not in inside]
            sims = _sim_components(rows, [x for x in (outside, inside) if x], ab, kap, rng, da.E176_SIMS)
        else:
            sims = da._simulate_county(rows, ab, kap, rng, da.E176_SIMS)
        for i in test:
            xs = sorted(sim[i] for sim in sims)
            s = rows[i]["s"]
            below = sum(1 for x in xs if x < s - 1e-12) / da.E176_SIMS
            at_or_below = sum(1 for x in xs if x <= s + 1e-12) / da.E176_SIMS
            u = below + rng.random() * (at_or_below - below)
            lo, hi = xs[int(0.1 * da.E176_SIMS)], xs[int(0.9 * da.E176_SIMS) - 1]
            r = (c, county[0][:2], 0.1 <= u <= 0.9, rows[i]["units"] > 0, lo - 1e-12 <= s <= hi + 1e-12, county[0], rows[i]["fips_place"])
            rows_out.append(r)
            if county[0] in BASIS_COUNTIES:
                basis_units.append({"county": county[0], "place": rows[i]["fips_place"], "hit": r[2]})
    return summarise(rows_out), basis_units, rows_out


def summarise(rows_out) -> dict:
    def cov(sel):
        n = len(sel)
        if not n:
            return None
        c = sum(r[2] for r in sel) / n
        by = defaultdict(list)
        for r in sel:
            by[r[1]].append(r[2])
        se = math.sqrt(sum(sum(h - c for h in hs) ** 2 for hs in by.values())) / n
        return {"n": n, "coverage_80": round(c, 4), "se": round(se, 4)}
    pos = [r for r in rows_out if r[3]]
    zer = [r for r in rows_out if not r[3]]
    return {"all": cov(rows_out), **{k: cov([r for r in rows_out if r[0] == k]) for k in ("rural", "suburban", "urban")},
            "units_with_permits_closed_80": round(sum(r[4] for r in pos) / len(pos), 4) if pos else None,
            "zero_permit_units": {"n": len(zer), "closed_hit": round(sum(r[4] for r in zer) / len(zer), 4) if zer else None,
                                  "pit_hit": round(sum(r[2] for r in zer) / len(zer), 4) if zer else None}}


def main() -> int:
    a, ab, ra = score("as_scored")
    b, bb, rb = score("changed")
    # isolated effect of the method change: every unit outside the two basis counties keeps its as-scored result (the
    # scoring code draws from one random stream, so changing two counties shifts the draws of every later county; that
    # shift is Monte Carlo noise, not the change)
    newb = {(r[5], r[6]): r for r in rb if r[5] in BASIS_COUNTIES}
    hybrid = summarise([newb.get((r[5], r[6]), r) if r[5] in BASIS_COUNTIES else r for r in ra])
    stored = json.loads(da.OUT_E176.read_text())["score"]["primary_randomized_pit"]
    reproduces = all(abs(a[k]["coverage_80"] - stored[k]["coverage_80"]) < 1e-9 for k in stored)

    def flat(d, pre=""):
        out = {}
        for k, v in d.items():
            if isinstance(v, dict):
                out.update(flat(v, f"{pre}{k}."))
            else:
                out[f"{pre}{k}"] = v
        return out
    fa, fb = flat(a), flat(b)
    diffs = {k: [fa[k], fb[k]] for k in fa if fa[k] != fb.get(k)}
    fh = flat(hybrid)
    diffs_isolated = {k: [fa[k], fh[k]] for k in fa if fa[k] != fh.get(k)}
    rep = {"label": "post-score diagnostic (D-241, Paul 2026-10-21); changes nothing", "experiment": "E-176",
           "scoring_code": "pipeline/district_allocation.py, unchanged since the score (git diff b2b1d5e..HEAD shows no change)",
           "as_scored_reproduces_stored_score": reproduces, "as_scored": a, "changed": b,
           "scored_numbers_that_differ_old_to_new": diffs,
           "scored_numbers_that_differ_isolated_old_to_new": diffs_isolated,
           "isolated_note": "only the two basis counties' units re-scored under the change; all other units keep their as-scored result",
           "basis_county_units": {"as_scored": ab, "changed": bb, "n": len(ab),
                                  "note": "held-out units in Allegheny (42003) and Philadelphia (42101): places wholly inside one House district with a 2020 population; Philadelphia is one place (the county), so it has no unit; Pittsburgh spans several districts, so it is not a unit"}}
    OUT.write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps({"reproduces": reproduces, "differ_isolated": diffs_isolated, "basis_units": len(ab),
                      "basis_hits_as_scored": sum(x["hit"] for x in ab), "basis_hits_changed": sum(x["hit"] for x in bb)}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
