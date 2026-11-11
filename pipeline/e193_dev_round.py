"""E-193 development round (coordinator rulings 3 and 6, D-399): why the rebuilt pencil share S carries no signal, on
development data only (fit window outcome years 2016 to 2024, already seen); no 2026 row is read.

What:   From the G-E audit's inputs (outputs/e193/s_dev_<origin>.json and place_inputs_<origin>.json, pinned in
        validation/builder_econ/e193/frozen_layer.json) and the fit-window rows read through pipeline/e193_place_reader.py:
          - the AUC of S and of each component variant, pooled, within states and by year;
          - the AUC of each economic input alone;
          - the rate level: the median S by origin against the origin's 10-year Treasury;
          - within-state, within-year readings: the rolling-origin readings of the G-E audit with logit(S) centred within
            each origin year (so the rate level cannot carry the candidate), the AUC gain averaged over state-year cells,
            C1 pooled and the C2 slope with log S centred within year; reported against the registered bars.
        Writes validation/builder_econ/e193/dev_round.json. Development readings only: nothing here changes the layer.
Usage:  uv run --frozen python -m pipeline.e193_dev_round
"""

from __future__ import annotations

import json
import math
import statistics
from collections import defaultdict

from pipeline import e193_score as E

OUT = E.OUT / "dev_round.json"


def dev_rows() -> list[dict]:
    rows = []
    for y in E.FIT_YEARS:
        u = E.universe(y)
        for r in u:
            r["key"] = f"{y}:{r['fips']}"
        rows += E.assemble(y, u, json.loads((E.WORK / f"s_dev_{y - 1}.json").read_text())["rows"], E.past_shares(y), E.inputs(y - 1))
    return rows


def ws_auc(rows, key, cell=lambda r: r["state"]):
    by = defaultdict(list)
    for r in rows:
        by[cell(r)].append(r)
    a = [E.auc([r["y"] for r in v], [key(r) for r in v]) for v in by.values()]
    a = [x for x in a if x is not None]
    return sum(a) / len(a) if a else None


def within_year(rows: list[dict]) -> dict:
    """Rolling-origin readings with logit(S) centred within each origin year (module docstring)."""
    mean = defaultdict(list)
    for r in rows:
        mean[r["year"]].append(E.logit(r["S"]["full"]))
    mu = {y: sum(v) / len(v) for y, v in mean.items()}
    for r in rows:  # a centred share: logit back to a share so E.features() applies logit to the same value
        z = E.logit(r["S"]["full"]) - mu[r["year"]]
        r["S"]["within_year"] = 1 / (1 + math.exp(-z))
    pr, pb, pc = [], [], []
    for y in E.DEV_YEARS:
        train = [r for r in rows if r["year"] < y]
        test = [r for r in rows if r["year"] == y]
        mb, mc = E.fit(train, "incumbent"), E.fit(train, "rebuilt", "within_year")
        pr += test
        pb += E.prob_of(mb, test)
        pc += E.prob_of(mc, test)
    rd = E.readings(pr, pb, pc)
    cells = defaultdict(list)
    for i, r in enumerate(pr):
        cells[(r["state"], r["year"])].append(i)
    gains = []
    for ix in cells.values():
        yy = [pr[i]["y"] for i in ix]
        a, b = E.auc(yy, [pb[i] for i in ix]), E.auc(yy, [pc[i] for i in ix])
        if a is not None and b is not None:
            gains.append(b - a)
    lmean = defaultdict(list)
    for r in pr:
        lmean[r["year"]].append(math.log(max(E.S_FLOOR, r["S"]["full"])))
    lm = {y: sum(v) / len(v) for y, v in lmean.items()}
    pts = [(math.log(max(E.S_FLOOR, r["S"]["full"])) - lm[r["year"]], math.log((r["bldgs24"] + 0.5) / max(1, r["detached"]) * 1000)) for r in pr if r.get("detached")]
    mx, my = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    slope = sum((p[0] - mx) * (p[1] - my) for p in pts) / sxx if sxx else None
    c1 = sum(r["y"] for r in pr) / sum(pc)
    read = {"brier_skill": rd["brier_skill"], "auc_gain_state_year": sum(gains) / len(gains) if gains else None, "auc_gain_within_state": rd["auc_gain"],
            "c1_pooled": c1, "c2_slope_within_year": slope, "rows": len(pr), "state_year_cells": len(gains), "by_region": E.by_region(pr, pb, pc)}
    read["clears"] = {"brier_skill": rd["brier_skill"] >= 0.02, "auc_gain": (read["auc_gain_state_year"] or -1) > 0,
                      "c1_pooled": 0.90 <= c1 <= 1.11, "c2_slope": slope is not None and 0.67 <= slope <= 1.5}
    read["clears_all"] = all(read["clears"].values())
    return read


def main() -> int:
    rows = dev_rows()
    y = [r["y"] for r in rows]
    S = [r["S"]["full"] for r in rows]
    X = {o: E.inputs(o) for o in sorted({r["year"] - 1 for r in rows}) + [2025]}
    s25 = json.loads((E.WORK / "s_2025_draws.json").read_text())["rows"]
    rate = []
    for o in sorted(X):
        ss = [r["S"]["full"] for r in rows if r["year"] - 1 == o] if o != 2025 else [v["full"] for v in s25.values()]
        rate.append({"origin": o, "treasury10y": X[o]["treasury10y"], "median_S": statistics.median(ss), "zero_share": sum(s == 0 for s in ss) / len(ss), "places": len(ss)})

    def econ(r, k):
        p = X[r["year"] - 1]["places"][r["fips"]]
        c = X[r["year"] - 1]["counties"][r["county"]]
        return {"rent": p["rent"], "value": p["value"], "rent_over_2unit_cost": (p["rent"] or 0) * (p["rentPremium"] or 1) * 12 / c["hard"]["2"],
                "value_over_1unit_cost": (p["value"] or 0) * (p["valuePremium"] or 1) / c["hard"]["1"], "land": c["landPerSqft"]}[k] or 0
    z = [r for r in rows if r["S"]["full"] == 0]
    nz = [r for r in rows if r["S"]["full"] > 0]
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    rec = {"experiment": "E-193", "what": "development round (coordinator rulings 3 and 6, D-399): development data only, outcome years 2016 to 2024; no 2026 row read",
           "made_by": "uv run --frozen python -m pipeline.e193_dev_round",
           "diagnosis": {"rows": len(rows), "built_share": sum(y) / len(y), "S_zero_share": sum(s == 0 for s in S) / len(S),
                         "built_share_S_zero": sum(r["y"] for r in z) / len(z), "built_share_S_positive": sum(r["y"] for r in nz) / len(nz),
                         "auc_pooled": {v: E.auc(y, [r["S"][v] for r in rows]) for v in E.VARIANTS},
                         "auc_within_state": {"S_full": ws_auc(rows, lambda r: r["S"]["full"]), "log_housing_units": ws_auc(rows, lambda r: r["size"]),
                                              "past_share": ws_auc(rows, lambda r: r["past"]), "growth": ws_auc(rows, lambda r: r["growth"])},
                         "auc_within_state_year": {"S_full": ws_auc(rows, lambda r: r["S"]["full"], lambda r: (r["state"], r["year"]))},
                         "auc_by_year": {yy: E.auc([r["y"] for r in rows if r["year"] == yy], [r["S"]["full"] for r in rows if r["year"] == yy]) for yy in E.FIT_YEARS},
                         "auc_economic_inputs_alone": {k: E.auc(y, [econ(r, k) for r in rows]) for k in ("rent", "value", "rent_over_2unit_cost", "value_over_1unit_cost", "land")}},
           "rate_level": {"finding": "the median S by origin falls as the 10-year Treasury rises: the hurdle H moves one for one with the Treasury (pass-through k) while rents and values do not, so S is near 0 everywhere at high rates and the level of S is mostly the rate of its origin year",
                          "by_origin": rate},
           "suspects": old.get("suspects"), "changes": [],
           "changes_note": "no change was made: no method error, published evidence or data correction explains the missing signal; a change chosen to raise a development reading would be tuning on the reading",
           "readings_after_round": old.get("readings_after_round"), "bars": {"brier_skill": ">= 0.02", "auc_gain": "> 0", "c1_pooled": "[0.90, 1.11]", "c2_slope": "[0.67, 1.5]"},
           "clears": old.get("clears"), "within_state_within_year": within_year(rows)}
    rec["decision"] = ("the within-year readings clear all four bars: reported to the coordinator before anything else" if rec["within_state_within_year"]["clears_all"]
                       else "neither the pooled nor the within-state, within-year development readings clear the bars; under coordinator ruling 4 tranche A is not scored now, the funnel ships the observed measure, and E-193 stays registered-unscored for a later rebuild")
    OUT.write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps({"rate": rate, "within": {k: v for k, v in rec["within_state_within_year"].items() if k != "by_region"}}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
