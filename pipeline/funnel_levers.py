"""The funnel at every stored lever setting the workspace shows (D-414, D-413; docs/f5-wiring/UF.md, APP.md).

What:   For each funnel policy and each stored lever run the app resolves it to (outputs/funnel_geo/lever_plan.json, from
        app/scripts/funnel-lever-plan.ts, which asks the app's own resolver), Unlocked and Fits are computed with
        pipeline/funnel_geo.py at the run's own settings and Likely built is the run's own: its county-year draws
        (outputs/levers/<run>/scenario_draws_42/<scenario>.f32) for the county cap, and the lever file's cites for the
        state, counties and districts. Each run is one more setting, keyed by its run id, at the state, county, House and
        Senate levels (the levels the lens bundle holds lever settings at; a picked municipality reads official).
        Every mechanism reproduces the run's own reading and is checked against what the run records; a failed check
        stops the build (no setting is written on a reading the run does not make):
          A  levers that change neither the lots a bill unlocks nor whether the homes fit in the run (the deadline,
             owner occupancy, a hearing and its approval odds, design review and its cost, parking, the kinds of ADU
             counted, the smallest ADU allowed): Unlocked and Fits are the official ones; checked: the run's eligible-lot and lot-room draws are
             identical to the official run's, draw by draw.
          B  levers the funnel already models (funnel_geo GRID): ADUs per lot, ADU setbacks, stories. Checked: the
             run's eligible lots identical to official's; its lot-room draws equal official's (setbacks: official's
             times the setback factor model/src/lotFit.ts gives, capped at 1, to the dump's five decimals).
          B  Philadelphia and Pittsburgh covered or not (adu_reach): the bill reads the other ADU bill's reach rows;
             checked: the municipalities that reading leaves out are the places the run excludes.
          C  (phase 2, D-413) levers that move reach, homes per lot or stops, each laid over the funnel's inputs as the
             run reads them and checked against what the run records and against the model's own code
             (tools/f5_lever_reach.ts calls model/src/exclusions.ts as cli/run.ts does):
             - a population threshold, or HB 2185 in every municipality: the county parts the run leaves out
               (reachExclusions gives the same list); HB 2185 off its tiers at the run's homes per lot;
             - an opt-out: the municipalities the run's seeded choice took (optOutExclusions with the run's stream
               gives the same list and share) keep the floor share of the reform; on HB 2185's tiers each tier's
               excluded county parts equal the funnel's;
             - every exclusion together: each county's share of single-family lots reached equals the run's record;
             - missing-middle homes per lot: the run's (lot fit at 5 homes added to the lot-fit table);
             - the transit radius and stops: model/src/tod.ts stationAreas at the run's radius and bus table; each
               county's station-area homes equal the run's.
        Likely built, every run: the county five-year draws from the run's own dump, checked against the lever file's
        county cites (P10, P50, P90 within one home: the dump stores Float32).
Inputs: outputs/funnel_geo/lever_plan.json; outputs/levers/<run>/ (run_42.json, eligibility_42.json,
        scenario_draws_42/); app/public/bundles/pa/levers.json and levers_blocks/; the funnel_geo inputs.
Output: outputs/funnel_geo/plain/ (the area files, plain), outputs/funnel_geo/lever_checks.json; then
        node app/scripts/pack-funnel.ts writes app/public/bundles/pa/funnel_geo/.
Usage:  uv run --frozen python -m pipeline.funnel_levers [--phase 1|2] [--jobs N] (each setting in a spawned worker)
"""

from __future__ import annotations

import argparse
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
import array
import copy
import csv
import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

os.environ.setdefault("POLARS_MAX_THREADS", "1")
import polars as pl  # noqa: E402

from pipeline import funnel_geo as fg  # noqa: E402
from pipeline.parta import reach_muni  # noqa: E402

ROOT = fg.ROOT
PLAN = fg.OUT_DIR / "lever_plan.json"
PLAIN = fg.OUT_DIR / "plain"
CHECKS = fg.OUT_DIR / "lever_checks.json"
LEVERS_DIR = ROOT / "outputs/levers"
LEVERS = ROOT / "app/public/bundles/pa/levers.json"
OFFICIAL_RUN = "official_hb2186"  # the lot base the official funnel reads (outputs/funnel_geo/runs/hb2186 is its copy)

# Group A: levers that move how many projects go ahead or what they cost, not which lots a bill unlocks or whether the
# homes fit on them (the funnel's Unlocked and Fits); the reason for each is in docs/f5-wiring/UF.md (D-414).
GROUP_A = {"adu_clock", "owner_occupancy", "by_right", "relief_odds", "design_standards", "design_premium", "mm_parking", "parking_per_home", "adu_types", "adu_min_size"}
# Group B: levers the funnel models already (funnel_geo GRID), and the ADU bills' two reach readings.
GROUP_B = {"adu_per_lot", "setbacks", "max_stories", "adu_reach"}
PHASE1 = GROUP_A | GROUP_B
SETBACKS = {"bill_4ft": "bill", "none": "no side or rear setback for the ADU"}
POLICY_BILL = {"hb2186": "HB 2186", "sb1346": "SB 1346", "hb2185": "HB 2185", "middle": "middle", "tod": "tod"}
SCENARIO_FILE = {"adu_all_types": "adu_all_types", "adu_benchmark": "adu_benchmark", "missing_middle_benchmark": "missing_middle_benchmark", "tod_benchmark": "tod_benchmark"}


class CheckFailed(RuntimeError):
    pass


@dataclass
class LeverCtx:
    key: str
    run_name: str
    scenarios: dict  # funnel bill id -> the lever-file block it is shown on
    bills: set[str]
    settings: dict
    base: fg.Base
    run_id: str = ""
    cites: dict = field(default_factory=dict)  # funnel bill id -> levers.json block
    run: dict = field(default_factory=dict)
    alt: dict = field(default_factory=dict)


def load_levers() -> dict:
    doc = json.loads(LEVERS.read_text())
    for f in doc.get("block_files", []):
        doc.setdefault("blocks", {}).update(json.loads((LEVERS.parent / f).read_text())["blocks"])
    return doc


def plan_by_run(phase: int) -> tuple[dict[str, dict], list[dict]]:
    """Settings to build (setting key -> run, scenario, policies, levers), and the plan rows left for phase 2."""
    plan = json.loads(PLAN.read_text())["policies"]
    runs: dict[str, dict] = {}
    later: list[dict] = []
    for policy, rows in plan.items():
        for row in rows:
            levers = set(row["levers"])
            if phase == 1 and not levers <= PHASE1:
                later.append({"policy": policy, **row})
                continue
            if not levers <= PHASE1 | GROUP_C:
                raise CheckFailed(f"{row['key']}: no funnel mechanism for {sorted(levers - PHASE1 - GROUP_C)}")
            r = runs.setdefault(row["key"], {"run": row["run"], "scenarios": {}, "policies": set(), "levers": set(), "settings": row["settings"]})
            if r["run"] != row["run"]:
                raise CheckFailed(f"{row['key']}: two policies read it on different runs")
            r["scenarios"][policy] = row["scenario"]
            r["policies"].add(policy)
            r["levers"] |= levers
    return runs, later


def funnel_settings(s: dict) -> dict:
    """The funnel's settings for a run (funnel_geo OFFICIAL keys)."""
    out = dict(fg.OFFICIAL)
    if "setbacks" in s:
        out["setbacks"] = SETBACKS.get(s["setbacks"], "local rules")
    if "adu_per_lot" in s:
        out["adu_per_lot"] = int(s["adu_per_lot"])
    if "max_stories" in s:
        out["max_stories"] = int(s["max_stories"])
    return out


def dump(run: str) -> dict:
    return json.loads((LEVERS_DIR / run / "eligibility_42.json").read_text())


def check_eligibility(run: str, official: dict, base: fg.Base, settings: dict) -> dict:
    """The run's eligible-lot draws identical to official's; its lot-room draws official's, or for an ADU setback
    setting official's times the setback factor (capped at 1), to the dump's five decimals."""
    el = dump(run)
    if el["draws"] != official["draws"] or set(el["counties"]) != set(official["counties"]):
        raise CheckFailed(f"{run}: eligibility dump has other counties or draws")
    lf = base.lotfit()
    worst = 0.0
    for c, v in el["counties"].items():
        o = official["counties"][c]
        if v["l0"] != o["l0"]:
            raise CheckFailed(f"{run}: county {c}: eligible-lot draws differ from the official run's")
        if settings["setbacks"] == "local rules":
            if v["room_share"] != o["room_share"]:
                raise CheckFailed(f"{run}: county {c}: lot-room draws differ from the official run's")
        else:
            sb = fg.BILL_SETBACKS if settings["setbacks"] == "bill" else settings["setbacks"]
            g = lf["g"][v["density_class"]][sb]
            for d, (x, y) in enumerate(zip(v["room_share"], o["room_share"])):
                want = min(1.0, y * g[d])
                worst = max(worst, abs(x - want))
    if worst > 2e-5:
        raise CheckFailed(f"{run}: lot-room draws differ from official times the setback factor by up to {worst:.2e}")
    return {"eligible_lots": "identical to official, every county and draw", "lot_room": "identical to official" if settings["setbacks"] == "local rules" else f"official x setback factor, largest difference {worst:.1e} (dump rounds to 5 decimals)"}


def county_draws(run: str, scenario: str) -> tuple[dict[str, pl.Series], dict]:
    """Five-year added homes per county and draw from the run's own dump (Float32, county-major, then year, then draw)."""
    d = LEVERS_DIR / run / "scenario_draws_42"
    idx = json.loads((d / "index.json").read_text())
    if scenario not in idx["files"]:
        raise CheckFailed(f"{run}: no {scenario} draws in its dump")
    arr = array.array("f")
    arr.frombytes((d / f"{SCENARIO_FILE[scenario]}.f32").read_bytes())
    D, Y = idx["draws"], idx["years"]
    out = {}
    for ci, c in enumerate(idx["counties"]):
        tot = [0.0] * D
        for h in range(Y):
            o = (ci * Y + h) * D
            seg = arr[o:o + D]
            for i in range(D):
                tot[i] += seg[i]
        out[c] = pl.Series(tot, dtype=pl.Float64)
    return out, idx


def check_likely(run: str, draws: dict[str, pl.Series], blk: dict) -> dict:
    worst = 0
    for c, s in draws.items():
        q = fg.rng3(s)
        want = blk["counties"][c]["q"]
        diff = max(abs(q["p10"] - want[0]), abs(q["p50"] - want[1]), abs(q["p90"] - want[2]))
        worst = max(worst, diff)
    if worst > 1:
        raise CheckFailed(f"{run}: the dump's county five-year draws differ from the lever file's county cites by up to {worst} homes")
    return {"likely_built": f"county P10, P50, P90 from the run's own draws match the lever file's cites within {worst} home(s) (Float32 dump)"}


def reach_overlay(base: fg.Base, adu_reach: str | None) -> tuple[fg.Base, dict]:
    """The ADU bills' reach under the run's adu_reach: covered reads HB 2186's rows, excluded SB 1346's, for both bills."""
    if adu_reach not in ("covered", "excluded"):
        return base, {}
    src = "HB 2186" if adu_reach == "covered" else "SB 1346"
    b = copy.copy(base)
    b.reach = {**base.reach, "municipalities": {m: {**v, "HB 2186": v[src], "SB 1346": v[src]} for m, v in base.reach["municipalities"].items()},
               "readings": {**base.reach["readings"], "HB 2186": base.reach["readings"][src], "SB 1346": base.reach["readings"][src]}}
    return b, {"reach": f"both ADU bills read {src}'s reach rows"}


# ------------------------------------------------------------------ group C: the run's own reach, homes per lot and stops

GROUP_C = {"reach_population", "opt_out", "opt_out_share", "homes_per_lot", "tod_radius", "tod_frequency"}
FUNNEL_BILLS = {"hb2186": "HB 2186", "sb1346": "SB 1346", "hb2185": "HB 2185", "middle": "middle", "tod": "tod"}
TOD_BUS = {"rail": None, "10": "frequent_bus_stops_h10", "20": "frequent_bus_stops_h20", "30": "frequent_bus_stops_h30", "15": "frequent_bus_stops"}


def county_totals() -> dict[str, float]:
    """ACS single-family detached homes per county, the frozen table cli/run.ts reads for reach (D-381)."""
    with (ROOT / "data/frozen/census_cousub_reach/cousub_reach_county_pa.csv").open() as f:
        return {r["county"]: float(r["sf_detached"]) for r in csv.DictReader(f)}


def model_reach(jobs: list[dict]) -> dict:
    """The reach each run makes, rebuilt with the model's own code (tools/f5_lever_reach.ts)."""
    if not jobs:
        return {}
    res = subprocess.run(["node", "tools/f5_lever_reach.ts"], input=json.dumps(jobs), capture_output=True, text=True, cwd=ROOT, check=True)
    return json.loads(res.stdout)


def reach_job(run: str, doc: dict) -> dict:
    ep = doc.get("excluded_places") or {}
    rp, oo = ep.get("reach_population") or {}, ep.get("opt_out")
    j = {"run": run, "exclude": [p["place"] if isinstance(p, dict) else str(p).split(":")[0] for p in (ep.get("places") or [])]}
    if rp:
        j["reach"] = rp["setting"]
    if oo:
        j["opt"] = {"share": oo["share_setting"], "floor": oo["floor_credit"], "weight": oo["restrictive_weight"], "stream": oo["selection_stream"]}
    return j


def group_c_overlay(b: fg.Base, run: str, info: dict, rebuilt: dict) -> tuple[fg.Base, dict]:
    """Lays the run's own reach (population threshold, opt-out), homes per lot and transit stops over the funnel's
    inputs, after checking each against what the run records and against the model's own code; a mismatch stops it."""
    s = info["settings"]
    doc = json.loads((LEVERS_DIR / run / "run_42.json").read_text())
    ep = doc.get("excluded_places") or {}
    rp, oo = ep.get("reach_population") or {}, ep.get("opt_out")
    bills = {FUNNEL_BILLS[p] for p in info["policies"]}
    checks: dict = {}
    b = copy.copy(b)
    b.lever_factor = {k: dict(v) for k, v in b.lever_factor.items()}
    b.lever_homes = dict(b.lever_homes)
    b._q7 = dict(b._q7)
    mine = rebuilt[run]
    rm = {m: dict(v) for m, v in b.reach["municipalities"].items()}
    # population threshold (or HB 2185 in every municipality): the run's excluded county parts, as the model gives them
    setting = str(s.get("reach_population", "statewide"))
    if setting not in ("statewide", "hb2185") or (setting == "statewide" and "HB 2185" in bills):
        want = rp.get("excluded_county_subdivisions") or [] if rp else []
        if sorted(mine["reach_excluded"]) != sorted(want):
            raise CheckFailed(f"{run}: the model gives {len(mine['reach_excluded'])} excluded county parts, the run records {len(want)}")
        out_parts = set(want)
        out_munis = {g[:2] + g[5:] for g in out_parts}
        for m in out_munis:  # a municipality decides for all of its parts
            if any(g not in out_parts for g in rm[m]["parts"]):
                raise CheckFailed(f"{run}: municipality {m} is only partly excluded")
        homes = int(s.get("homes_per_lot", 4))
        for bill in bills:
            if bill == "HB 2185":
                # HB 2185 off its section 602(d) tiers: every municipality the law reaches (and the threshold keeps), at
                # the run's homes per lot
                for m, v in rm.items():
                    cls = reach_muni.CITY_CLASS.get(m)
                    per = {}
                    for reading in ("run", "alternative"):
                        cov = cls is None or b.reach["readings"]["HB 2185"][cls][reading] == "y"
                        ok = cov and m not in out_munis
                        per[reading] = {"reached": ok, "homes_per_lot": homes if ok else 0}
                    rm[m] = {**v, "HB 2185": {**v["HB 2185"], **per}}
            else:
                f = b.lever_factor.setdefault(bill, {})
                for m in out_munis:
                    f[m] = 0.0
        checks["reach_population"] = f"{setting}: the {len(want)} county parts the run leaves out, rebuilt by model/src/exclusions.ts reachExclusions"
    # opt-out: the run's opted-out municipalities keep the floor share of the reform
    if oo:
        if mine["opt_out"] != oo["opted_out_municipalities"]:
            raise CheckFailed(f"{run}: the model's seeded choice differs from the opted-out municipalities the run records")
        if mine["share_taken"] != oo["share_taken"]:
            raise CheckFailed(f"{run}: opted-out share {mine['share_taken']} against {oo['share_taken']} recorded")
        for bill in bills:
            f = b.lever_factor.setdefault(bill, {})
            for m in oo["opted_out_municipalities"]:
                f[m] = min(f.get(m, 1.0), float(oo["floor_credit"]))
        checks["opt_out"] = f"{len(oo['opted_out_municipalities'])} municipalities (share taken {oo['share_taken']}), the model's seeded choice ({oo['selection_stream']}); they keep {oo['floor_credit']} of the reform"
        tiers = (rp or {}).get("excluded_county_subdivisions_by_tier")
        if tiers and "HB 2185" in bills:
            # the run's 602(d) tiers: its parts outside each tier are the funnel's parts with fewer homes allowed
            for t, parts in tiers.items():
                funnel = sorted(g for m, v in rm.items() for g in v["parts"] if v["HB 2185"]["run"]["homes_per_lot"] < int(t))
                if sorted(parts) != funnel:
                    raise CheckFailed(f"{run}: tier {t}: the run leaves out {len(parts)} county parts, the funnel {len(funnel)}")
            checks["tiers"] = "each 602(d) tier's excluded county parts equal the funnel's"
    # every exclusion the run makes, against the county reach it records: 1 less the left-out single-family homes
    # (opted-out towns less their floor) over the county's, from the frozen census table the run reads
    if ep.get("counties") and (rp or oo):
        fac: dict[str, float] = {(p["place"] if isinstance(p, dict) else str(p).split(":")[0]): 0.0 for p in (ep.get("places") or [])}
        for g in (rp or {}).get("excluded_county_subdivisions") or []:
            fac[g[:2] + g[5:]] = 0.0
        for m in (oo or {}).get("opted_out_municipalities") or []:
            fac[m] = min(fac.get(m, 1.0), float(oo["floor_credit"]))
        left: dict[str, float] = {}
        for part in reach_muni.parts():
            if part["muni"] in fac:
                left[part["county"]] = left.get(part["county"], 0.0) + part["sf_detached"] * (1 - fac[part["muni"]])
        totals = county_totals()
        worst = max(abs(round(1 - left.get(c, 0.0) / totals[c], 4) - v["lots_reached"]) for c, v in ep["counties"].items())
        if worst > 0:
            raise CheckFailed(f"{run}: county reach differs from the run's recorded lots reached by up to {worst}")
        checks["county_reach"] = f"the share of each county's single-family lots reached equals the run's record in all {len(ep['counties'])} counties it lists"
    b.reach = {**b.reach, "municipalities": rm}
    if "homes_per_lot" in s and "middle" in bills:
        b.lever_homes["middle"] = int(s["homes_per_lot"])
        checks["homes_per_lot"] = f"missing middle at up to {b.lever_homes['middle']} homes per lot"
    # every cached share that read the old reach is dropped (HB 2185's sewer weights, the benchmark's)
    b._q7 = {k: v for k, v in b._q7.items() if not ((k[1] in ("run", "alternative") and "HB 2185" in bills) or (k[1] == "middle" and b.lever_factor.get("middle")))}
    # transit-area benchmark: the run's radius and stops
    if "tod" in bills and ("tod_radius" in s or "tod_frequency" in s):
        b.tod_setting = {"radius": float(s.get("tod_radius", 0.5)), "bus": TOD_BUS[str(s.get("tod_frequency", "15"))]}
        for a in ("_tod", "_pss", "_sl", "_sl_all", "_psb", "_tpf"):
            if hasattr(b, a):
                delattr(b, a)
        b._q7 = {k: v for k, v in b._q7.items() if k[1] != "tod"}
        idx = json.loads((LEVERS_DIR / run / "scenario_draws_42" / "index.json").read_text())
        mine_c, theirs = b.tod()["county_homes"], idx["tod_station_area_homes_by_county"]
        worst = max(abs(float(mine_c.get(c, 0)) - float(v)) for c, v in theirs.items())
        if worst > 1e-6:
            raise CheckFailed(f"{run}: station-area homes by county differ from the run's by up to {worst}")
        checks["tod"] = f"station areas at {b.tod_setting['radius']} mile and {s.get('tod_frequency', '15')} stops: county station-area homes equal the run's"
    return b, checks


def build_ctx(base: fg.Base, key: str, info: dict, official_dump: dict, levers: dict, rebuilt: dict | None = None, compute: bool = True) -> tuple[LeverCtx, dict]:
    """One setting: every check against its run, the run's overlay of the funnel's inputs, and (compute) its figures."""
    run = info["run"]
    s = info["settings"]
    settings = funnel_settings(s)
    checks = check_eligibility(run, official_dump, base, settings)
    b, note = reach_overlay(base, s.get("adu_reach"))
    checks |= note
    if s.get("adu_reach") in ("covered", "excluded"):
        checks |= reach_check(run, base, s["adu_reach"])
    if info["levers"] & GROUP_C:
        b, more = group_c_overlay(b, run, info, rebuilt or {})
        checks |= more
    likely, cites = {}, {}
    for policy, sc in sorted(info["scenarios"].items()):
        draws, _ = county_draws(run, sc)
        blk = levers["blocks"][run][sc]
        checks |= {f"{k} ({sc})": v for k, v in check_likely(run, draws, blk).items()}
        likely[POLICY_BILL[policy]] = draws
        cites[policy] = (sc, blk)
    L = LeverCtx(key=key, run_name=run, scenarios={p: sc for p, (sc, _) in cites.items()}, bills=set(info["policies"]), settings=settings, base=b,
                 run_id=levers["runs"][run]["run_id"], cites=cites)
    if compute:
        L.run = fg.compute(b, settings, "run", levels=("county", "house", "senate", "state"), likely=likely)
        L.alt = fg.compute(b, settings, "alternative", levels=("county", "house", "senate", "state"))
    return L, checks


# ------------------------------------------------------------------ workers (spawned, one Base each)

_W: dict = {}


def _init_worker() -> None:
    _W["base"] = fg.Base()
    _W["levers"] = load_levers()
    _W["dump"] = dump(OFFICIAL_RUN)


def _work(job: tuple[str, dict, dict]) -> tuple[str, dict | None, dict | None, dict | str]:
    key, info, rebuilt = job
    try:
        L, checks = build_ctx(_W["base"], key, info, _W["dump"], _W["levers"], rebuilt)
    except CheckFailed as e:
        return key, None, None, str(e)
    return key, L.run, L.alt, checks


def reach_check(run: str, base: fg.Base, adu_reach: str) -> dict:
    """adu_reach: the run excludes exactly the municipalities on which HB 2186's and SB 1346's run readings differ
    (Philadelphia and Pittsburgh), when it reads SB 1346's rows, and none when it reads HB 2186's."""
    r = json.loads((LEVERS_DIR / run / "run_42.json").read_text())
    places = sorted({(p["place"] if isinstance(p, dict) else str(p).split(":")[0]) for p in ((r.get("excluded_places") or {}).get("places") or [])})
    differ = sorted(m for m, v in base.reach["municipalities"].items() if v["HB 2186"]["run"]["reached"] != v["SB 1346"]["run"]["reached"])
    want = differ if adu_reach == "excluded" else []
    if places != want:
        raise CheckFailed(f"{run}: the run excludes {places}, the {adu_reach} reading leaves out {want}")
    return {"reach_places": f"the run's excluded places {places or 'none'} are the municipalities the {adu_reach} reading leaves out"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", type=int, default=2)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args()
    if not PLAN.exists():
        raise SystemExit("funnel_levers: run node app/scripts/funnel-lever-plan.ts first")
    base = fg.Base()
    runs, later = plan_by_run(a.phase)
    levers = load_levers()
    official_dump = dump(OFFICIAL_RUN)
    need = sorted({v["run"] for v in runs.values() if v["levers"] & GROUP_C})
    rebuilt = model_reach([reach_job(r, json.loads((LEVERS_DIR / r / "run_42.json").read_text())) for r in need])
    ctxs, record, failed = [], {}, {}
    jobs = [(key, info, {info["run"]: rebuilt[info["run"]]} if info["run"] in rebuilt else {}) for key, info in sorted(runs.items())]
    # each setting computed in a spawned worker with its own Base; the parent lays the same overlay again (no compute)
    # for the bundle writer, so every check also runs in the parent
    with ProcessPoolExecutor(max_workers=a.jobs, mp_context=mp.get_context("spawn"), initializer=_init_worker) as ex:
        for i, (key, res_run, res_alt, checks) in enumerate(ex.map(_work, jobs)):
            info = runs[key]
            if isinstance(checks, str):
                failed[key] = checks
                print("CHECK FAILED", checks, flush=True)
                continue
            L, checks2 = build_ctx(base, key, info, official_dump, levers, rebuilt, compute=False)
            if checks2 != checks:
                raise SystemExit(f"funnel_levers: {key}: the parent's checks differ from the worker's")
            L.run, L.alt = res_run, res_alt
            ctxs.append(L)
            record[key] = {"run": info["run"], "policies": sorted(info["policies"]), "levers": sorted(info["levers"]), "scenarios": info["scenarios"], "run_id": L.run_id, "checks": checks}
            print(f"{i + 1}/{len(runs)} {key}", flush=True)
    if failed:
        CHECKS.write_text(json.dumps({"built": record, "failed": failed, "later": later}, indent=1) + "\n")
        raise SystemExit(f"funnel_levers: {len(failed)} runs failed their checks; nothing written (see {CHECKS.relative_to(ROOT)})")
    order = {k: i for i, k in enumerate(levers["runs"])}
    ctxs.sort(key=lambda L: (order[L.run_name], L.key))
    run = fg.compute(base, fg.OFFICIAL, "run", likely=fg.likely_county_draws(base))
    alt = fg.compute(base, fg.OFFICIAL, "alternative")
    fg.write_bundle(base, run, alt, levers=ctxs, out_dir=PLAIN)
    CHECKS.write_text(json.dumps({"built": record, "failed": failed, "later": later}, indent=1) + "\n")
    print(f"funnel_levers: {len(ctxs)} lever settings -> {PLAIN.relative_to(ROOT)}; {len(later)} plan rows not built")


if __name__ == "__main__":
    main()
