"""HB 2185: the part of its estimate from municipalities where its reach is uncertain (D-228; Paul, 2026-10-19).

What:   Two runs through the documented command line, on the same draws: the HB 2185 bill run as its definition gives it
        (bills/definitions/hb2185.json overlay.command), and the same run with Philadelphia and Pittsburgh left out
        (--exclude-places 4260000:42101,4261000:42003). The difference is the part of the statewide increment that
        comes from the two cities, whose reach under HB 2185 is uncertain (project reading, D-228; a question for
        counsel). Also each State House and Senate district's share of its 2020 population inside the two cities
        (2020 census blocks, the D-081 crosswalk the district increments use for excluded places), and a flag for the
        districts above a stated threshold. Writes docs/generated/runs/pa_hb2185_reach_uncertain.json, which the briefs,
        the Policy Scenario Comparison and the app read.
Why:    The HB 2185 headline includes places the bill may not reach; readers see how much of it they carry.
Method: The run files hold percentiles, not draws, so the share is computed at the 10th, 50th and 90th percentiles of
        the two runs (difference over the full run, at each); the range is the lowest and highest of the three. The
        full run must reproduce the committed HB 2185 headline exactly (checked), and the two runs' baselines must
        match (the same draws).
Limit:  Home rule, optional plan and optional charter municipalities that are not cities or boroughs are also not named
        by HB 2185, but --exclude-places takes Census places only (townships are county subdivisions), and the
        repository holds no official list of municipal forms, so they are not separated here; this is stated beside
        the figure.
Inputs: outputs/briefs/runs/pa_hb2185/run_42.json (remade here unless --reuse), data/processed/districts/sld_crosswalk.parquet.
Usage:  uv run --frozen python -m pipeline.reach_uncertain [--reuse]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import polars as pl

from pipeline.brief_runs import FULL_DIR, ROOT, node_run, run_specs

OUT = ROOT / "docs/generated/runs/pa_hb2185_reach_uncertain.json"
COMMITTED = ROOT / "docs/generated/runs/pa_hb2185.json"
CROSSWALK = ROOT / "data/processed/districts/sld_crosswalk.parquet"
PLACES = [{"place": "4260000", "county": "42101", "name": "Philadelphia", "class": "city of the first class"},
          {"place": "4261000", "county": "42003", "name": "Pittsburgh", "class": "city of the second class"}]
SCENARIO = "missing_middle_benchmark"
THRESHOLD = 0.5  # a district is flagged when at least half its people live in the two cities
CHAMBERS = {"sldl": "lower", "sldu": "upper"}


def headline(run: dict) -> tuple[int, dict]:
    j = [s["scenario"] for s in run["scenarios"]].index(SCENARIO)
    t = run["scenarios"][j]["increment_vs_baseline"]["five_year_total"]
    return j, {k: t[k] for k in ("p10", "p50", "p90")}


def district_shares() -> dict[str, dict[str, dict]]:
    x = pl.read_parquet(CROSSWALK).filter((pl.col("state_fips") == "42") & (pl.col("target_type") == "place")
                                          & pl.col("target_geoid").is_in([p["place"] for p in PLACES]) & ~pl.col("is_unassigned"))
    agg = x.group_by(["chamber", "district"]).agg(pl.col("share_of_district").sum().alias("share")).sort(["chamber", "district"])
    out: dict[str, dict[str, dict]] = {"lower": {}, "upper": {}}
    for row in agg.iter_rows(named=True):
        share = round(min(row["share"], 1.0), 4)
        if share > 0:
            out[CHAMBERS[row["chamber"]]][row["district"]] = {"district": row["district"], "share_of_people_in_the_two_cities": share, "reach_uncertain": share >= THRESHOLD}
    return out


def app_text(rec: dict) -> str:
    """The line the app shows beside the HB 2185 headline: the briefs' wording (pipeline/briefs.py reach_uncertain_share)."""
    from pipeline.briefs import fmt_sig
    pct = lambda v: f"{100 * v:.1f}%"
    return (f"From municipalities where reach is uncertain: about {pct(rec['share_of_statewide']['p50'])} of the statewide estimate "
            f"(central {fmt_sig(rec['from_uncertain']['p50'], 2)} homes; {pct(rec['share_range']['low'])} to {pct(rec['share_range']['high'])} "
            "when the two runs are compared at matching percentiles, not draw by draw), from Philadelphia and Pittsburgh, by a paired run without them on the same draws. Home rule, optional "
            "plan and optional charter municipalities that are not cities or boroughs are not separated in this figure.")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--reuse", action="store_true", help="use runs already in outputs/briefs/runs")
    ap.add_argument("--committed", default=str(COMMITTED.relative_to(ROOT)),
                    help="the published HB 2185 extract the full run must reproduce (freeze-regenerate passes the copy it moved aside; D-234)")
    a = ap.parse_args()
    spec = run_specs()["pa_hb2185"]
    excl = ["--exclude-places", ",".join(f"{p['place']}:{p['county']}" for p in PLACES)]
    paths = {"full": FULL_DIR / "pa_hb2185", "excluded": FULL_DIR / "pa_hb2185_reach_excluded"}
    runs = {}
    for k, extra in (("full", []), ("excluded", excl)):
        f = paths[k] / f"run_{spec['state']}.json"
        runs[k] = json.loads(f.read_text()) if a.reuse and f.exists() else node_run(spec["state"], spec["flags"], paths[k], extra)
    # D-439 (model version 6): "none" when the model itself changed, so the published extract is the earlier model's and
    # the full run is its own reference (the extract is remade from the same run later in the regeneration)
    committed = runs["full"] if a.committed == "none" else json.loads((ROOT / a.committed).read_text())
    j, full = headline(runs["full"])
    if full != headline(committed)[1]:
        raise SystemExit(f"the full run {full} does not reproduce the committed HB 2185 headline {headline(committed)[1]}")
    if runs["full"]["baseline"]["five_year_total"] != runs["excluded"]["baseline"]["five_year_total"]:
        raise SystemExit("the paired runs' baselines differ: not the same draws")
    _, ex = headline(runs["excluded"])
    diff = {k: full[k] - ex[k] for k in full}
    share = {k: round(diff[k] / full[k], 6) for k in full}
    shares = district_shares()
    # Each district's range in the full run (the same draws and figures as the committed bill run, checked above).
    di = runs["full"]["district_increments"]
    for ch in shares:
        rows = {row["district"]: row for row in di[ch]}
        for d, v in shares[ch].items():
            h = rows[d]["homes_added_five_year"][SCENARIO]
            if not h["reached"] or h["homes_added_five_year"] is None:
                raise SystemExit(f"{ch} {d}: not reached in the full run; a reach-uncertain district must keep its range")
            v["homes_added_five_year"] = {k: h["homes_added_five_year"][k] for k in ("p10", "p50", "p90")}
    rec = {
        "about": "HB 2185: the part of its statewide increment from Philadelphia and Pittsburgh, where its reach is uncertain (D-228; "
                 "made by pipeline/reach_uncertain.py; read by pipeline/briefs.py and the app).",
        "decision": "D-228 (Paul, 2026-10-19)",
        "places": PLACES,
        "not_separated": "Home rule, optional plan and optional charter municipalities that are not cities or boroughs are not named by "
                         "HB 2185 either; --exclude-places takes Census places only (townships are county subdivisions) and the repository "
                         "holds no official list of municipal forms, so they are not separated here.",
        "scenario": SCENARIO,
        "headline_run_id": committed["run_id"],
        "runs": {k: {"run_id": runs[k]["run_id"], "command": runs[k]["reproduce"]["command"],
                     "model_code_sha256": runs[k]["reproduce"]["model_code_sha256"],
                     "pointer": f"/scenarios/{j}/increment_vs_baseline/five_year_total"} for k in runs},
        "five_year_total": {"full": full, "without_the_two_cities": ex},
        "from_uncertain": diff,
        "share_of_statewide": share,
        "share_range": {"low": min(share.values()), "high": max(share.values())},
        "method": "Full run minus the paired run without the two cities (--exclude-places), same draws (baselines match; the full run "
                  "reproduces the committed headline). The run files hold percentiles, not draws, so the share is taken at the 10th, 50th "
                  "and 90th percentiles of the two runs; the range is the lowest and highest of the three.",
        "district_basis": "Share of each district's 2020 census population inside Philadelphia or Pittsburgh (2020 blocks; D-081 crosswalk, "
                          "the basis the district increments use for excluded places).",
        "district_ranges": "homes_added_five_year per district is the full run's district increment (district_increments, allocated "
                           "from counties by population), shown for every district with people in the two cities.",
        "district_threshold": THRESHOLD,
        "districts": shares,
        "district_counts_reach_uncertain": {ch: sum(v["reach_uncertain"] for v in shares[ch].values()) for ch in shares},
    }
    rec["app_text"] = app_text(rec)
    OUT.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}: share {share['p50']:.4f} at the central estimate; "
          f"{rec['district_counts_reach_uncertain']} districts flagged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
