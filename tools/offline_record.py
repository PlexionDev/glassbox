"""The offline reproduce route: every published run remade from the committed extracts, and what it gives (replication review, finding 2).

What:   run     Builds the input tables from the committed extracts (`pipeline.run --fixtures`, offline, into
                outputs/offline/data/) and remakes, with its offline command, every published run of a state the extracts
                cover (Pennsylvania and New Hampshire) into outputs/offline/runs/<label>/. Network refused throughout.
        record  Compares each remade run with the committed quantiles of its published run (tools/repro_quantiles.py)
                and writes validation/repro/offline_record.json: per run, the offline command, the run ID it gives, how
                many figures and quantiles are identical, and the largest differences at state, county and district
                level; plus the measured reason the reform figures differ and what the live refresh can and cannot do.
                The app's "Reproduce this" view (app/scripts/build-provenance.ts) and the README read this record.
Why:    The published runs were made on the live tables (`make data-live`, 2 to 3 hours), some of whose sources have
        since refused scripted access or been retired, so the live command cannot remake them today; the offline
        route takes minutes and its result is stated here, measured, for every run.
Usage:  uv run --frozen python -m tools.offline_record run [--jobs 3] [--only LABEL ...]   (about 4 minutes a run)
        uv run --frozen python -m tools.offline_record record
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tools import repro_quantiles as Q

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "outputs/offline"
DATA = WORK / "data"
RUNS = WORK / "runs"
RECORD = ROOT / "validation/repro/offline_record.json"
OFFLINE_STATES = {"42": "Pennsylvania", "33": "New Hampshire"}  # the states the committed extracts in data/sample/ cover

# Measured on 2026-12-11 at model version 6 (f8f9e6babeabb1b4), decision record "offline reproduce route": the extracts
# now hold the Florida rows of the commercial-land anchor, every county of the risk index (in the publisher's zip form) and
# every ZIP of the insurance table, so the national risk index percentiles and the national premium equal the live ones and
# New Hampshire's law ledger runs offline. Current law is identical in every run of both states (state, county, district,
# every quantile), and so are New Hampshire's parking and fee benchmarks. Swapping live tables into the offline data folder
# located the rest. In Pennsylvania four tables account for every statewide and county reform difference: with
# hazard_seismic_county, hazard_flood_county, flood_insurance_county and acs5_housing taken from the live tables, every
# statewide and county quantile equals the published run and only district reform figures differ (the block-to-district
# assignment). Seismic alone moves missing middle by about 1.3% (no row for its reference county, Multnomah, Oregon).
# In New Hampshire the transit tables (one frequent bus stop row in the extract) move the transit median by 2 homes (60 to 58).
REASON = (
    "Current law is identical offline in every Pennsylvania and New Hampshire run, at every quantile, for the state, every "
    "county and every district: every table row it reads is in the committed extracts, including the rows New Hampshire's "
    "two state laws in its current law need (Florida's rows for the housing-on-commercial-land anchor, every county of the "
    "National Risk Index and every ZIP code of the homeowners insurance table, so the national risk percentiles and the "
    "national average premium are the published ones). The reform figures read two things the extracts still lack. First, "
    "a few rows from outside the two states: the hazard cost of building in each county is measured against reference places "
    "(California's counties for accessory dwelling units, Multnomah County, Oregon for missing middle, Montgomery County, "
    "Maryland for transit-oriented homes), and the seismic, flood, flood-insurance and housing-count extracts lack some of "
    "them. Measured by swapping tables: with those four tables taken from the live data, every statewide and county "
    "figure of the offline Pennsylvania run equals the published one at every quantile; the seismic table alone moves "
    "missing middle by about 1.3%. Second, the 2020 block-to-district assignment (48 MB) is not in the extracts, so within a "
    "county reform homes go to House and Senate districts by population instead of by station areas and by the places a "
    "bill reaches: district reform figures differ more than statewide ones, and the two runs of SB 1346, which excludes "
    "Philadelphia and Pittsburgh block by block, cannot run offline. New Hampshire's transit median also moves by 2 homes "
    "(60 to 58) because the extract holds one frequent bus stop. The parking and fee benchmarks and the fee companion are "
    "identical for the state and every county in both states, and in New Hampshire for every district too."
)
LIVE_NOTE = (
    "The live command (make data-live, then the same model command) downloads every table again from its publisher. It "
    "refreshes the data rather than reproducing the published figures: three sources now refuse scripted access (FEMA's "
    "National Risk Index and flood-insurance files, California's housing progress reports), the rail stops moved from the "
    "retired BTS file to the transit database facility inventory on 2026-12-01, and publishers revise their files, so the "
    "rebuilt tables do not match the published runs' table checksums. It takes 2 to 3 hours."
)


# Published runs of an offline state that stop on the committed extracts, and the table each needs.
NEEDS = {
    "app-pa-sb1346": "the 2020 block-to-district assignment (data/processed/districts/, 48 MB, over the file limit): SB 1346 leaves out Philadelphia and Pittsburgh, which is applied block by block",
    "pa_sb1346": "the 2020 block-to-district assignment (data/processed/districts/, 48 MB, over the file limit): SB 1346 leaves out Philadelphia and Pittsburgh, which is applied block by block",
}


def _state(cmd: str) -> str | None:
    m = re.search(r"--state (\d+)", cmd or "")
    return m.group(1).zfill(2) if m else None


def offline_runs() -> list[dict]:
    out = []
    # D-536 follow-up: the published runs' quantile files by label, never a listing of the folder (held-back states sealed)
    for lab in sorted(r["label"] for r in Q.published()):
        f = Q.OUT / f"{lab}.json"
        if not f.is_file():
            continue
        run = json.loads(f.read_text())["run"]
        if _state(run["command"]) in OFFLINE_STATES:
            out.append(run)
    return out


def _argv(cmd: str) -> tuple[dict, list[str]]:
    """The model command of an offline command: its environment prefix and node arguments."""
    body = Q._body(cmd)
    parts = shlex.split(body)
    env = {}
    while parts and re.fullmatch(r"[A-Z_]+=\S*", parts[0]):
        k, v = parts.pop(0).split("=", 1)
        env[k] = v
    if parts[:2] != ["node", "cli/run.ts"]:
        raise SystemExit(f"not a model command: {body}")
    return env, parts


def run(jobs: int, only: list[str] | None) -> int:
    env = {**os.environ, "GLASSBOX_OFFLINE": "1"}
    # A clean data folder, as in a fresh clone: raw files left by an earlier cut of the extracts would be read first.
    shutil.rmtree(DATA, ignore_errors=True)
    subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.run", "--fixtures", "--data-dir", str(DATA)], cwd=ROOT, env=env, check=True,
                   stdout=subprocess.DEVNULL)
    todo = [r for r in offline_runs() if not only or r["label"] in only]

    def one(r: dict) -> tuple[str, int]:
        e, argv = _argv(r["offline_command"])
        out = RUNS / r["label"]
        out.mkdir(parents=True, exist_ok=True)
        with (out / "run.log").open("w") as log:
            p = subprocess.run([*argv, "--data-dir", str(DATA / "processed"), "--out-dir", str(out)], cwd=ROOT, env={**env, **e}, stdout=log, stderr=log)
        print(f"  {r['label']}: exit {p.returncode}", flush=True)
        return r["label"], p.returncode

    with ThreadPoolExecutor(max_workers=jobs) as ex:
        results = list(ex.map(one, todo))
    bad = [lab for lab, rc in results if rc]
    print(f"offline runs: {len(results) - len(bad)} of {len(results)} made" + (f"; failed: {', '.join(bad)}" if bad else ""))
    unexpected = [x for x in bad if x not in NEEDS]  # the runs listed in NEEDS stop by design (they need the live tables)
    return 1 if unexpected else 0


def _level(ptr: str) -> str:
    if ptr.startswith("/district_increments"):
        return "district"
    return "county" if "/counties/" in ptr else "state"


def compare(pub: dict[str, dict], new: dict[str, dict]) -> dict:
    out: dict[str, dict] = {}
    for ptr, q in pub.items():
        lv = out.setdefault(_level(ptr), {"figures": 0, "figures_identical": 0, "quantiles": 0, "quantiles_identical": 0,
                                          "largest_p50_difference": None})
        lv["figures"] += 1
        n = new.get(ptr)
        same_all = n is not None
        for k, v in q.items():
            lv["quantiles"] += 1
            w = None if n is None else n.get(k)
            if w == v:
                lv["quantiles_identical"] += 1
            else:
                same_all = False
        lv["figures_identical"] += same_all
        if n is not None and "p50" in q and n.get("p50") != q["p50"]:
            d = {"figure": ptr, "published": q["p50"], "offline": n.get("p50"), "relative": round(abs(n.get("p50", 0) - q["p50"]) / max(abs(q["p50"]), 1), 4)}
            cur = lv["largest_p50_difference"]
            if cur is None or (abs(d["offline"] - d["published"]), d["relative"]) > (abs(cur["offline"] - cur["published"]), cur["relative"]):
                lv["largest_p50_difference"] = d
    return out


def state_scenario_diffs(pub: dict[str, dict], new: dict[str, dict]) -> list[dict]:
    rows = []
    for ptr, q in pub.items():
        if _level(ptr) != "state" or "p50" not in q or ptr not in new:
            continue
        rows.append({"figure": ptr, "published_p50": q["p50"], "offline_p50": new[ptr].get("p50"),
                     "relative": round((new[ptr].get("p50", 0) - q["p50"]) / max(abs(q["p50"]), 1), 4)})
    return rows


BENCHMARKS = {"/baseline/five_year_total": "Current law (baseline)", "/scenarios/0/": "Accessory dwelling units (benchmark)",
              "/scenarios/1/": "Missing middle (benchmark; HB 2185 settings in its runs)", "/scenarios/2/": "Parking requirements",
              "/scenarios/3/": "Transit-oriented density", "/scenarios/4/": "Development fees", "/scenarios/5/": "Fee companion (documented fees)",
              "/adu_all_types_scenario/": "HB 2186, all ADU types (headline)"}


def benchmark_tolerances(runs: list[dict]) -> list[dict]:
    """Per benchmark and state: the measured offline difference of the statewide median and the stated tolerance
    (the measured largest difference rounded up to the next half percent; zero where it is identical)."""
    import math
    out = []
    for prefix, name in BENCHMARKS.items():
        for fips, st in OFFLINE_STATES.items():
            xs = [x for r in runs if _state(r["offline_command"]) == fips for x in r["statewide"]
                  if x["figure"].startswith(prefix) and x["figure"].endswith("increment_vs_baseline/five_year_total") or
                  (prefix.startswith("/baseline") and x["figure"] == prefix and _state(r["offline_command"]) == fips)]
            if not xs:
                continue
            worst = max(xs, key=lambda x: abs(x["relative"]))
            tol = 0.0 if worst["relative"] == 0 else math.ceil(abs(worst["relative"]) * 200) / 200
            out.append({"benchmark": name, "state": st, "published_p50": worst["published_p50"], "offline_p50": worst["offline_p50"],
                        "measured_difference": worst["relative"], "tolerance": tol,
                        "rule": "identical (every quantile, state, county and district)" if tol == 0 else
                                f"statewide median within {tol:.1%} of the published figure; the offline run must equal the measured offline result exactly"})
    return out


def record() -> int:
    runs, need_live = [], []
    for r in offline_runs():
        files = sorted((RUNS / r["label"]).glob("run_*.json"))
        if not files:
            log = RUNS / r["label"] / "run.log"
            if not log.exists():
                raise SystemExit(f"{r['label']}: no offline run in {RUNS / r['label']} (run `python -m tools.offline_record run` first)")
            last = [x for x in log.read_text().splitlines() if x.strip()][-1:] or ["(no message)"]
            why = re.sub(r"\S*/outputs/offline/data/processed/", "the data folder's ", last[0]).replace("'", "").replace(" \u2014 ", ": ").replace("\u2014", ":").replace("\u2013", " to ")
            need_live.append({"label": r["label"], "published_run_id": r["run_id"], "published_command": r["command"],
                              "offline_command": r["offline_command"], "stops_with": why,
                              "needs": NEEDS.get(r["label"], "a table the committed extracts do not hold")})
            continue
        doc = json.loads(files[0].read_text())
        pub, new = Q.ungroup(Q.load(r["label"])["figures"]), Q.figures(doc)
        levels = compare(pub, new)
        st = state_scenario_diffs(pub, new)
        base = [x for x in st if x["figure"] == "/baseline/five_year_total"]
        reforms = [x for x in st if x["figure"] != "/baseline/five_year_total"]
        worst = max((abs(x["relative"]) for x in reforms), default=0.0)
        identical = all(lv["quantiles"] == lv["quantiles_identical"] for lv in levels.values())
        runs.append({
            "label": r["label"], "published_run_id": r["run_id"], "published_command": r["command"], "offline_command": r["offline_command"],
            "offline_run_id": doc.get("run_id"), "offline_data_mode": (doc.get("reproduce") or {}).get("data_mode"),
            "result": "identical" if identical else "current law identical, reforms close" if base and base[0]["relative"] == 0 else "close",
            "current_law_identical": bool(base) and all(pub[p] == new.get(p) for p in pub if Q.current_law(p)),
            "offline_figures_sha256": Q.figures_sha256(doc), "offline_model_code_sha256": (doc.get("reproduce") or {}).get("model_code_sha256"),
            "largest_statewide_reform_p50_difference": round(worst, 4),
            "statewide": st, "levels": levels,
        })
    tolerances = benchmark_tolerances(runs)
    labels = {x["label"] for x in runs} | {x["label"] for x in need_live}
    other = sorted({r["label"] for r in Q.published() if (Q.OUT / f"{r['label']}.json").is_file()} - labels)
    def _worst(fips: str) -> float:
        return max((x["largest_statewide_reform_p50_difference"] for x in runs if _state(x["offline_command"]) == fips), default=0.0)
    same_law = [st for fips, st in OFFLINE_STATES.items() if all(x["current_law_identical"] for x in runs if _state(x["offline_command"]) == fips)]
    differ = [st for st in OFFLINE_STATES.values() if st not in same_law]
    doc = {
        "about": "The offline reproduce route, measured (tools/offline_record.py): every published run of a state the committed extracts cover, "
                 "remade with its offline command from a clean data folder built by `make data` (no network), compared figure by figure with "
                 "the committed quantiles of the published run (validation/repro/quantiles/). The README and the app's Reproduce this view read it.",
        "offline_states": OFFLINE_STATES,
        "how": "make setup && make data, then the offline command; compare with: uv run --frozen python -m tools.repro_quantiles check <run file> --label <label> --offline "
               "(make repro-check does this for make app's two runs)",
        "measured_with_model_code": sorted({x["offline_model_code_sha256"] for x in runs}),
        "summary": (f"Current-law figures identical in every {' and '.join(same_law)} run"
                    + (f"; {' and '.join(differ)} current law differs" if differ else "")
                    + "; the largest statewide reform difference (median, five-year total) is "
                    + ", ".join(f"{_worst(f):.2%} in {st}" for f, st in OFFLINE_STATES.items()) + "."),
        "reason": REASON,
        "live_refresh": LIVE_NOTE,
        "other_states": "The committed extracts cover Pennsylvania and New Hampshire only (each extract file is kept under 1 MB), so the other "
                        "states' published runs have no offline route; they need the live tables, with the limits stated under live_refresh.",
        "runs_without_offline_route": other,
        "tolerances": tolerances,
        "offline_state_runs_needing_live_tables": need_live,
        "runs": runs,
    }
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    RECORD.write_text(json.dumps(doc, indent=1) + "\n")
    for x in runs:
        print(f"  {x['label']:24} {x['result']:36} largest statewide reform P50 difference {x['largest_statewide_reform_p50_difference']:.2%}")
    for x in need_live:
        print(f"  {x['label']:24} needs the live tables: {x['needs']}")
    print(f"wrote {RECORD.relative_to(ROOT)}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--jobs", type=int, default=3)
    r.add_argument("--only", nargs="*")
    sub.add_parser("record")
    a = ap.parse_args()
    return run(a.jobs, a.only) if a.cmd == "run" else record()


if __name__ == "__main__":
    sys.exit(main())
