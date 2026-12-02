"""Funnel stages Unlocked and Fits for Pennsylvania's counties, municipalities, House and Senate districts and the state,
per draw with 80% ranges (F5 funnel plan section 1).

What:   For HB 2186, SB 1346 and HB 2185, at a lever setting, per draw d:
          Unlocked lots  U(m) = E_c x w_m x R_m        (each municipality county part m of county c)
          Unlocked homes U(m) x h_m
          Fits lots      F(m) = U(m) x (1 - q2_c) x room_c x (1 - q4_c) x (1 - q5_c) x (1 - q7_c) x (1 - q8_c)
          Fits homes     ADU bills F(m) x h; HB 2185 F(m) x homes that fit per lot (class lot bins of at least 0.115 acre,
                         the story limit and the building's homes h_m, model/src/lotFit.ts homesThatFit)
        E_c   the run's eligible single-family detached lots, draw by draw (parta/l0.ts: eligibleLots with the settings
              and seed streams cli/run.ts uses; checked equal to the run's county ranges);
        w_m   the part's share of its county's ACS 2020-2024 detached homes (group D file, D-381), its 90% margin drawn
              as a normal on the count (floored at 0), shares renormalised within the county so parts add to E_c;
        R_m   reach (pipeline/parta/reach_muni.py): law package classes, the HB 2185 section 602(d) tiers; the run's
              reading, or the other reading where reach is a question for counsel;
        h_m   homes per lot the bill allows: 1 ADU (2 at adu_per_lot 2) for HB 2186 and SB 1346; the 602(d) tier
              (2, 3 or 4 homes, gross: the existing house counts as one) for HB 2185. homes_added = homes - lots for
              HB 2185 (net of the existing house), = homes for the ADU bills;
        q2    deed rules: Part A step 2 (AHS association share x judgment r_t x (1 - o_b)), pipeline/parta/funnel.py;
        room  lot room: the run's room-share draws times the setback factor g (model/src/lotFit.ts
              setbackRoomFactorDraws, roomShareWithSetbacks's cap at 1) for the ADU bills; the room share as drawn for
              HB 2185 (the 0.115 acre rule Part A uses);
        q4    flood zone: the county's Special Flood Hazard Area land share (fema_nfhl_county, A plus V zones, the same
              share the hazard cost add-on reads) times the flood-avoidance factor hz_flood_new_building_share, drawn
              with the run's seed; where the county's digital map covers under 90% of its land, the share is of the
              county's land (flood land counted only where mapped, reads low);
        q5    historic district review: judgment (no measured source cleared): a share of detached homes in local
              historic districts with design review times (1 - omega5), omega5 Part A's one-sided judgment (0, 1, 1);
        q7    sewer: HB 2185 only, Part A step 7's 1990 sewer fit (uncalibrated); the ADU bills keep these lots;
        q8    protected land: judgment (no measured source cleared): a share of detached homes on preserved farms,
              conservation easements or protected fee land.
        Steps q2 to q8 are county rates; municipalities and districts take their county's rates (labelled). A split
        municipality is shared among House or Senate districts by its 2020 block housing units in each (labelled
        "split by 2020 block housing units"). Ranges: P10, P50, P90 across the draws (type 7, as model/src/stats.ts).
        Medians do not add; each area's range is its own; lots and homes are rounded at the last step only.
Inputs: outputs/funnel_geo/l0_draws.json (node parta/l0.ts --draws 5000 --out ...), outputs/parta/proxy_inputs.json and
        outputs/parta/blocks_pa.csv (make parta), data/frozen/census_cousub_reach/, data/processed/hazard_flood_county
        and districts/sld_block_assignment, assumptions/levers/lot_fit.yaml, assumptions/hazards.yaml.
Output: app/public/bundles/pa/funnel_geo/ (index.json, state/42.json, county/, municipality/, house/, senate/);
        outputs/funnel_geo/grid.json with --grid (state and county ranges at every lever setting in GRID).
Usage:  uv run --frozen python -m pipeline.funnel_geo [--grid]
"""

from __future__ import annotations

import argparse
import array
import os
import csv
import hashlib
import json
import math
import random
import subprocess
from collections import defaultdict
from pathlib import Path

os.environ.setdefault("POLARS_MAX_THREADS", "1")  # small series: one thread is several times faster
import polars as pl  # noqa: E402

from pipeline.parta import funnel as parta  # noqa: E402
from pipeline.parta import reach_muni  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "outputs/funnel_geo"
L0 = OUT_DIR / "l0_draws.json"
RUNS_DIR_ELIG = OUT_DIR / "runs" / "hb2186"
LOTFIT_CACHE = OUT_DIR / "lotfit_draws.json"
DRAWS_CACHE = OUT_DIR / "draws_cache.parquet"  # municipal detached-home draws, step 2 and step 7 shares (slow to draw)
CACHE_VERSION = 3
BLOCKS = ROOT / "outputs/parta/blocks_pa.csv"
PROXY = ROOT / "outputs/parta/proxy_inputs.json"
SLD = ROOT / "data/processed/districts/sld_block_assignment.parquet"
FLOOD = ROOT / "data/processed/hazard_flood_county.parquet"
BUNDLE = ROOT / "app/public/bundles/pa/funnel_geo"
BILLS = ("HB 2186", "SB 1346", "HB 2185")
ADU_BILLS = ("HB 2186", "SB 1346")
# The benchmarks with a funnel (D-391): missing middle (2 to 6 homes on lots zoned single-family only, statewide, 3
# stories, as assumptions/benchmarks.yaml defines it) and transit-oriented density (station-area lots within the
# benchmark radius of a major stop, model/src/tod.ts stationAreas as the run calls it). Fees and parking unlock no lots.
BENCH = ("middle", "tod")
POLICIES = BILLS + BENCH
MIDDLE_MAX_UNITS = 6
TOD_MIN_BLOCKS = 20  # in-radius blocks with housing a county part needs for its own station-area lot bins (else urban class bins)
MULTI = ("HB 2185",) + BENCH  # buildings that replace the house: homes added = homes - lots
BILL_SETBACKS = "4 ft side and rear for ADUs (HB 2186, SB 1346)"
SETBACKS = ("local rules", BILL_SETBACKS, "no side or rear setback for the ADU")
STEPS = ("q2", "room", "q4", "q5", "q7", "q8")
LEVELS = ("municipality", "county", "house", "senate", "state")
METRICS4 = ("u_lots", "u_homes", "f_lots", "f_homes")
M_PER_DEG = 111_320.0
FLOOD_FULL_COVERAGE = 0.9

# Official settings: the bills as written (ADU setbacks capped at 4 ft by HB 2186 6305(6) and SB 1346 603.2(h)), three
# stories, one ADU per lot, no lot-size cap. min_lot_size changes lot splits and new subdivisions, not the room of
# existing lots, so it does not enter Unlocked or Fits (recorded in docs/f5-wiring/UF.md).
OFFICIAL = {"setbacks": "local rules", "max_stories": 3, "adu_per_lot": 1, "min_lot_size": "none", "steps_off": (), "noise": True}
# Part A's step definitions (F1): local setbacks (g = 1), no flood, historic or protected step, no municipal noise.
PART_A_EQUIVALENT = OFFICIAL | {"setbacks": "local rules", "steps_off": ("q4", "q5", "q8"), "noise": False, "adu_room_basis": "0.115 acre"}
GRID = ([OFFICIAL | {"setbacks": s, "adu_per_lot": a} for s in ("bill", "local rules", "no side or rear setback for the ADU") for a in (1, 2)]
        + [OFFICIAL | {"max_stories": k} for k in (1, 2, 4)])

# Judgment ranges for steps without a cleared measured source (two-piece uniform: min, median, max). Reasons from
# published structure, not from any validation result: local historic districts and their design review cover older
# town centres, a small part of the Commonwealth's detached homes, and review is a procedure, not a ban (Part A's
# omega5: 1 = counted, not removed); preserved farms and conservation easements hold few homes each, and protected fee
# land (state forests, game lands, parks) holds almost no private single-family lots.
JUDGMENT = {
    "historic_share": {"min": 0.002, "median": 0.01, "max": 0.03, "step": "q5", "label": "share of detached homes inside a local historic district with design review"},
    "omega5": {"min": 0.0, "median": 1.0, "max": 1.0, "step": "q5", "label": "Part A omega5: 1 = review counted, not removed; 0 = every such lot removed"},
    "protected_share": {"min": 0.001, "median": 0.004, "max": 0.012, "step": "q8", "label": "share of detached homes on preserved farms, conservation easements or protected fee land"},
}

STEP_WORDS = {"q2": "deed rules", "room": "room on the lot", "q4": "flood zone", "q5": "historic district review", "q7": "sewer", "q8": "protected land"}
LABELS = {
    "unlocked": {"headline": "Homes the bill allows", "explain": "Single-family lots where this bill lets an owner add homes, and how many homes that allows. It counts the law only, not whether the homes fit or pay."},
    "fits": {"headline": "Homes that fit on the land", "explain": "Of those lots, the ones with room for the homes at the bill's setbacks, with no deed rule, flood zone, missing sewer or protected land in the way. Some of these barriers are estimated, as marked."},
}
NOT_REACHED = "not reached by the bill"
COUNTY_RATE = "county rate"
SPLIT = "split by 2020 block housing units"


def step_basis(bill: str) -> dict[str, str]:
    return {
        "q2": "estimated from proxy, with range (AHS 2015 to 2023 association share times judgment r_t; 0 where the bill voids such covenants)",
        "room": "measured where the county's parcels are usable, otherwise modelled (density and housing age)" + ("; lots large enough for the house and an ADU (S(T_adu) / S(0.115 acre) from the class lot bins), capped at 1" if bill in ADU_BILLS else "; lots of at least 0.115 acre"),
        "q4": "proxy, with range: share of land, not of homes, in the mapped Special Flood Hazard Area times the flood-avoidance factor (judgment 0.3 to 1.0)",
        "q5": "estimated (no measured source)",
        "q7": "estimated from proxy, with range (1990 sewer fit on density and age, uncalibrated), over the block groups section 602(d) reaches" if bill == "HB 2185" else "counted, not removed: ADUs are kept on lots without public sewer",
        "q8": "estimated (no measured source)",
    }


# --------------------------------------------------------------------------------------------- helpers


def stream(seed: int, key: str) -> random.Random:
    return random.Random(int(hashlib.sha256(f"{seed}|funnel_geo|{key}".encode()).hexdigest()[:12], 16))


def two_piece(r: random.Random, v: dict) -> float:
    u = r.random()
    return v["min"] + (v["median"] - v["min"]) * 2 * u if u < 0.5 else v["median"] + (v["max"] - v["median"]) * (2 * u - 1)


def q3(s: pl.Series) -> list[float]:
    """P10, P50, P90 (type 7, as model/src/stats.ts quantile)."""
    n = len(s)
    idx, wts = [], []
    for p in (0.1, 0.5, 0.9):
        h = (n - 1) * p
        lo = math.floor(h)
        idx += [lo, min(lo + 1, n - 1)]
        wts.append(h - lo)
    v = s.sort().gather(idx).to_list()
    return [v[2 * i] + wts[i] * (v[2 * i + 1] - v[2 * i]) for i in range(3)]


def rng3(s: pl.Series) -> dict:
    a, b, c = q3(s)
    return {"p10": round(a), "p50": round(b), "p90": round(c)}


def share3(s: pl.Series) -> dict:
    a, b, c = q3(s)
    return {"p10": round(a, 4), "p50": round(b, 4), "p90": round(c, 4)}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def inputs_present() -> bool:
    return all(p.exists() for p in (L0, BLOCKS, PROXY, SLD, FLOOD))


NODE_LOTFIT = """
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { drawParameters } from "./model/src/params.ts";
import { setbackRoomFactorDraws, setbackRoomFactor, binsForClass, geometryAt, buildingFitAt, homesThatFit, shareAtLeast, smallestLotForAdu, SQFT_PER_ACRE } from "./model/src/lotFit.ts";
const { draws, seed, setbacks } = JSON.parse(readFileSync(0, "utf8"));
const lf = parse(readFileSync("assumptions/levers/lot_fit.yaml", "utf8"));
const hz = parse(readFileSync("assumptions/hazards.yaml", "utf8"));
const p = drawParameters([lf], lf.parameters.map((q) => q.id), draws, seed);
const central = new Map(lf.parameters.map((q) => [q.id, Float64Array.of(q.value)]));
const out = { g: {}, g_central: {}, adu_ratio: {}, t_adu_central: smallestLotForAdu(setbacks[0], geometryAt(central, 0)).sqft, fit: {}, flood_avoid: Array.from(drawParameters([hz], ["hz_flood_new_building_share"], draws, seed).get("hz_flood_new_building_share")) };
for (const cls of ["rural", "suburban", "urban"]) {
  out.g[cls] = Object.fromEntries(setbacks.map((s) => [s, Array.from(setbackRoomFactorDraws(p, cls, s, draws))]));
  out.g_central[cls] = setbackRoomFactor(binsForClass(central, cls, 0), setbacks[1], geometryAt(central, 0));
  out.adu_ratio_central = out.adu_ratio_central || {};
  out.adu_ratio_central[cls] = Object.fromEntries(setbacks.map((s) => { const b = binsForClass(central, cls, 0);
    return [s, shareAtLeast(b, smallestLotForAdu(s, geometryAt(central, 0)).sqft) / shareAtLeast(b, 0.115 * SQFT_PER_ACRE)]; }));
  // the ADU room ratio: S(T(setting)) / S(0.115 acre), the share of lots holding a house and an ADU over the share the
  // room model is defined on (log-uniform within bins, as lotFit.ts shareAtLeast)
  out.adu_ratio[cls] = Object.fromEntries(setbacks.map((s) => [s, Array.from({ length: draws }, (_, d) => {
    const b = binsForClass(p, cls, d);
    return shareAtLeast(b, smallestLotForAdu(s, geometryAt(p, d)).sqft) / shareAtLeast(b, 0.115 * SQFT_PER_ACRE);
  })]));
  out.fit[cls] = {};
  for (const h of [2, 3, 4, 5, 6]) {
    out.fit[cls][h] = {};
    for (const st of [1, 2, 3, 4]) {
      const a = new Array(draws);
      for (let d = 0; d < draws; d++) { const b = binsForClass(p, cls, d); b.lt_0115 = 0; a[d] = homesThatFit(b, st, buildingFitAt(p, d, h)); }
      out.fit[cls][h][st] = a;
    }
  }
}
// TOD (D-391): the benchmark names no height or unit count; the form here is 4 stories (the max_stories register's
// tallest setting) with at most the model's mid-rise building per lot (midrise_units_per_building, assumptions/hazards.yaml,
// drawn with the run's seed); fit on all lots (Unlocked) and on lots of at least 0.115 acre (Fits)
const mid = drawParameters([hz], ["midrise_units_per_building"], draws, seed).get("midrise_units_per_building");
out.tod_fit = {}; out.tod_fit_all = {};
for (const cls of ["rural", "suburban", "urban"]) {
  out.tod_fit[cls] = []; out.tod_fit_all[cls] = [];
  for (let d = 0; d < draws; d++) {
    const all = binsForClass(p, cls, d); const big = { ...all, lt_0115: 0 };
    out.tod_fit[cls].push(homesThatFit(big, 4, buildingFitAt(p, d, Math.round(mid[d]))));
    out.tod_fit_all[cls].push(homesThatFit(all, 4, buildingFitAt(p, d, Math.round(mid[d]))));
  }
}
// homes per lot over each class's lots at central values (median and P90 over lots, not the mean), TOD form
import { homesOnLot, LOT_BINS_ACRES } from "./model/src/lotFit.ts";
const cmid = Math.round(hz.parameters.find((q) => q.id === "midrise_units_per_building").value);
out.tod_per_lot = {};
for (const cls of ["rural", "suburban", "urban"]) {
  const b = binsForClass(central, cls, 0), bf = buildingFitAt(central, 0, cmid);
  const pts = [];
  for (const [k, lo, hi] of LOT_BINS_ACRES) for (let i = 0; i < 400; i++) {
    const a = Math.exp(Math.log(lo) + ((i + 0.5) * (Math.log(hi) - Math.log(lo))) / 400);
    pts.push({ a, w: (b[k] ?? 0) / 400, h: homesOnLot(a * 43560, 4, bf).homes });
  }
  const q = (xs, p) => { const s = [...xs].sort((x, y) => x.h - y.h), tot = s.reduce((t, x) => t + x.w, 0); let c = 0; for (const x of s) { c += x.w; if (c >= p * tot) return x.h; } return s[s.length - 1].h; };
  const fitsPts = pts.filter((x) => x.a >= 0.115);
  out.tod_per_lot[cls] = { unlocked: { p50: q(pts, 0.5), p90: q(pts, 0.9) }, fits: { p50: q(fitsPts, 0.5), p90: q(fitsPts, 0.9) } };
}
console.log(JSON.stringify(out));
"""

NODE_TOD_FIT = """
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { drawParameters } from "./model/src/params.ts";
import { buildingFitAt, homesThatFit } from "./model/src/lotFit.ts";
const { draws, seed, parts } = JSON.parse(readFileSync(0, "utf8"));
const lf = parse(readFileSync("assumptions/levers/lot_fit.yaml", "utf8"));
const hz = parse(readFileSync("assumptions/hazards.yaml", "utf8"));
const p = drawParameters([lf], lf.parameters.map((q) => q.id), draws, seed);
const mid = drawParameters([hz], ["midrise_units_per_building"], draws, seed).get("midrise_units_per_building");
const out = {};
for (const [g, bins] of Object.entries(parts)) {
  const big = { ...bins, lt_0115: 0 };
  const hasBig = Object.values(big).some((x) => x > 0), hasAll = Object.values(bins).some((x) => x > 0);
  const fits = new Array(draws), all = new Array(draws);
  for (let d = 0; d < draws; d++) {
    const bf = buildingFitAt(p, d, Math.round(mid[d]));
    fits[d] = hasBig ? homesThatFit(big, 4, bf, 40) : 0;
    all[d] = hasAll ? homesThatFit(bins, 4, bf, 40) : 0;
  }
  out[g] = { fits, all };
}
console.log(JSON.stringify(out));
"""

NODE_TOD = """
import { readFileSync } from "node:fs";
import { parse } from "yaml";
import { asyncBufferFromFile, parquetReadObjects } from "hyparquet";
import { stationAreas } from "./model/src/tod.ts";
const read = async (t, cols) => parquetReadObjects({ file: await asyncBufferFromFile(`data/processed/${t}.parquet`), columns: cols });
const val = (f, id) => parse(readFileSync(f, "utf8")).parameters.find((q) => q.id === id).value;
// D-414: a stored lever run's own radius and stops (GB_TOD: { radius, bus: table name or null for rail only })
const opt = JSON.parse(process.env.GB_TOD || "{}");
const radius = opt.radius ?? val("assumptions/benchmarks.yaml", "tod_radius_miles"), maxDensity = val("assumptions/scenarios.yaml", "tod_exclude_tract_density_from");
const tracts = (await read("tract_housing", ["tract", "geoid", "state_fips", "lat", "lon", "land_sqmi", "housing_units"])).filter((t) => t.state_fips === "42")
  .map((t) => ({ tract: t.tract, geoid: t.geoid, lat: t.lat, lon: t.lon, landSqmi: t.land_sqmi, housingUnits: t.housing_units ?? 0 }));
const rail = process.env.GB_NO_RAIL ? [] : (await read("rail_stops", ["lat", "lon", "street_running"])).filter((s) => !s.street_running);  // D-444: rail layer withdrawn
const bus = opt.bus === null ? [] : (await read(opt.bus ?? "frequent_bus_stops", ["lat", "lon"])).map((b) => ({ lat: b.lat, lon: b.lon }));
// the run's call, by county (the check) and with each tract as its own unit (the shares)
const byCounty = stationAreas(tracts, rail, radius, maxDensity, bus);
const byTract = stationAreas(tracts.map((t) => ({ ...t, geoid: t.tract })), rail, radius, maxDensity, bus);
const share = {};
for (const t of tracts) { const a = byTract.get(t.tract); share[t.tract] = a && t.housingUnits > 0 ? a.housingUnits / t.housingUnits : 0; }
console.log(JSON.stringify({ radius, maxDensity, rail: rail.length, bus: bus.length, share, county_homes: Object.fromEntries([...byCounty].map(([g, a]) => [g, a.housingUnits])),
  tract_homes: Object.fromEntries(tracts.map((t) => [t.tract, t.housingUnits])) }));
"""


# --------------------------------------------------------------------------------------------- inputs


class Base:
    """Everything the stages read, loaded once; per-part shares drawn once."""

    def __init__(self, l0_path: Path = L0):
        self.l0_path = l0_path
        self.l0 = json.loads(l0_path.read_text())
        # freeze-5 (D-405): the eligible-lot draws unrounded, from the HB 2186 run's own eligibility dump (cli/run.ts
        # GLASSBOX_ELIGIBILITY_DUMP), so county quantiles equal the run's; parta/l0.ts rounds each draw to a whole lot
        dump = RUNS_DIR_ELIG / "eligibility_42.json"
        if l0_path == L0 and dump.exists():
            el = json.loads(dump.read_text())
            if el["draws"] != self.l0["draws"] or set(el["counties"]) != set(self.l0["counties"]):
                raise SystemExit("funnel_geo: the run's eligibility dump does not match the lot draws' counties and draw count")
            for c, v in el["counties"].items():
                if any(abs(x - y) > 0.5 for x, y in zip(v["l0"], self.l0["counties"][c]["l0"])):
                    raise SystemExit(f"funnel_geo: county {c}: the run's eligible lots differ from parta/l0.ts beyond rounding")
                self.l0["counties"][c]["l0"] = v["l0"]
            self.l0["l0_source"] = f"{dump.relative_to(ROOT)} (unrounded; run {el['run_id']})"
        self.draws = self.l0["draws"]
        self.seed = self.l0["seed"]
        self.parta = parta.Inputs(l0_path)
        if "l0_source" in self.l0:  # the same unrounded lots for the Part A comparison (freeze-5)
            for c, v in self.l0["counties"].items():
                self.parta.l0["counties"][c]["l0"] = v["l0"]
        self.parts = reach_muni.parts()
        self.reach = reach_muni.reach()
        self.by_county: dict[str, list[dict]] = defaultdict(list)
        self.munis: dict[str, list[dict]] = defaultdict(list)
        for r in self.parts:
            self.by_county[r["county"]].append(r)
            self.munis[r["muni"]].append(r)
        self._lotfit = None
        # D-414: a stored lever run's own reach, laid over the bills' reach (pipeline/funnel_levers.py): bill -> municipality
        # -> the share of the reform it keeps (0: left out by the run, the floor share: opted out with a floor clause);
        # and a bill's homes per lot where the run sets them (the missing-middle benchmark). Empty for official settings.
        self.lever_factor: dict[str, dict[str, float]] = {}
        self.lever_homes: dict[str, int] = {}
        self._w: dict[tuple[str, bool], pl.Series] = {}
        self._q7: dict[str, list[float] | None] = {}
        self._q2: dict[tuple[str, str], pl.Series] = {}
        self._judgment: dict[str, list[float]] = {}
        self._blocks()
        self._flood()
        self._central = {"n0": self.parta.jv["n0"]["central"], "room_min_acres": "central", "omega7": self.parta.jv["omega7"]["central"], "r_t_adu": None, "r_t_2_6": None}
        self._x: dict[str, pl.Series] = {}
        self._sf: dict[str, pl.Series] = {}
        self._prepare()

    def _cache_key(self) -> dict:
        files = [self.l0_path, PROXY, reach_muni.GROUP_D, parta.GOLDEN, parta.REG, parta.AMEND1, ROOT / "pipeline/parta/funnel.py"]
        return {"version": CACHE_VERSION, "draws": self.draws, "seed": self.seed, "files": {str(f.relative_to(ROOT)): sha(f) for f in files}}

    def _prepare(self) -> None:
        """Draw once, then reuse: each part's detached homes with their margin (whole homes, floored at 0), step 2 per
        county and bill, step 7 per county. Kept in outputs/funnel_geo/draws_cache.parquet with the inputs' SHA-256."""
        key = self._cache_key()
        meta = DRAWS_CACHE.with_suffix(".json")
        if DRAWS_CACHE.exists() and meta.exists() and json.loads(meta.read_text()).get("key") == key:
            df = pl.read_parquet(DRAWS_CACHE)
            nulls = set(json.loads(meta.read_text())["q7_none"])
            for col in df.columns:
                kind, rest = col.split("|", 1)
                if kind == "x":
                    self._x[rest] = df[col].cast(pl.Float64)
                elif kind == "q2":
                    c, b = rest.split("|")
                    self._q2[(c, b)] = df[col]
                elif kind == "q7":
                    c, rd = rest.split("|")
                    self._q7[(c, rd)] = df[col].to_list()
            for k in nulls:
                c, rd = k.split("|")
                self._q7[(c, rd)] = None
            return
        cols = {}
        for r in self.parts:
            rr = stream(self.seed, f"w|{r['geoid']}")
            sd = r["sf_detached_moe"] / 1.645
            self._x[r["geoid"]] = pl.Series([float(max(0, round(rr.gauss(r["sf_detached"], sd)))) for _ in range(self.draws)], dtype=pl.Float64)
            cols[f"x|{r['geoid']}"] = self._x[r["geoid"]].cast(pl.Int32)
        for c in sorted(self.l0["counties"]):
            for b in BILLS:
                cols[f"q2|{c}|{b}"] = self.q2(c, b)
            for rd in ("run", "alternative", "middle", "tod"):
                q7 = self.q7_count(c, rd)
                if q7 is not None:
                    cols[f"q7|{c}|{rd}"] = pl.Series(q7, dtype=pl.Float64)
        DRAWS_CACHE.parent.mkdir(parents=True, exist_ok=True)
        pl.DataFrame(cols).write_parquet(DRAWS_CACHE)
        DRAWS_CACHE.with_suffix(".json").write_text(json.dumps({"key": key, "q7_none": [f"{c}|{rd}" for (c, rd), v in self._q7.items() if v is None]}, indent=1) + "\n")

    # lot base -----------------------------------------------------------------
    def eligible_lots(self) -> dict[str, list[float]]:
        return {c: [float(x) for x in v["l0"]] for c, v in self.l0["counties"].items()}

    def w(self, geoid: str, noise: bool) -> pl.Series:
        """The part's share of its county's detached homes per draw; the county's parts add to 1 in every draw."""
        key = (geoid, noise)
        if key not in self._w:
            parts = self.by_county[geoid[:5]]
            xs = {r["geoid"]: (self._x[r["geoid"]] if noise else pl.Series([float(r["sf_detached"])] * self.draws, dtype=pl.Float64)) for r in parts}
            tot = sum(xs.values())
            if tot.min() <= 0:
                raise SystemExit(f"funnel_geo: county {geoid[:5]} has no detached homes in some draw")
            for g, x in xs.items():
                self._w[(g, noise)] = x / tot
        return self._w[key]

    # districts ----------------------------------------------------------------
    def _blocks(self) -> None:
        sld = pl.read_parquet(SLD, columns=["block", "sldl_district", "sldu_district"]).filter(pl.col("block").str.starts_with("42"))
        hu = pl.read_csv(BLOCKS, schema_overrides={"block": pl.String, "county": pl.String, "cousub": pl.String, "bg": pl.String}).select("block", "county", "cousub", "bg", "hu", "pop", "aland_m2", "lat")
        j = hu.join(sld, on="block", how="left").rename({"cousub": "geoid"})
        if j["geoid"].str.len_chars().min() != 10 or j["sldl_district"].null_count() or j["sldu_district"].null_count():
            raise SystemExit("funnel_geo: a 2020 block has no 10-digit county subdivision, House or Senate district")
        self.block_table = j
        pieces: dict[str, dict[str, dict[str, float]]] = {}
        for chamber, col in (("house", "sldl_district"), ("senate", "sldu_district")):
            g = j.group_by("geoid", col).agg(pl.col("hu").sum(), pl.col("pop").sum(), pl.col("aland_m2").sum())
            by: dict[str, list] = defaultdict(list)
            for r in g.iter_rows(named=True):
                by[r["geoid"]].append(r)
            for geoid, rows in by.items():
                for basis in ("hu", "pop", "aland_m2"):  # housing units; a part with none falls back to people, then land
                    tot = sum(r[basis] for r in rows)
                    if tot > 0:
                        break
                pieces.setdefault(geoid, {})[chamber] = {r[col]: r[basis] / tot for r in rows if r[basis] > 0}
        self.pieces = pieces
        missing = [r["geoid"] for r in self.parts if r["geoid"] not in pieces]
        if missing:
            raise SystemExit(f"funnel_geo: county parts with no 2020 block: {missing[:5]}")

    def district_munis(self, chamber: str) -> dict[str, list[str]]:
        """Municipalities with housing in each district (2020 blocks with housing units)."""
        col = "sldl_district" if chamber == "house" else "sldu_district"
        out: dict[str, set] = defaultdict(set)
        for geoid, did in self.block_table.filter(pl.col("hu") > 0).select("geoid", col).unique().iter_rows():
            out[did].add(geoid[:2] + geoid[5:])
        return {k: sorted(v) for k, v in out.items()}

    # hazards ------------------------------------------------------------------
    def _flood(self) -> None:
        from pipeline.withdrawn_inputs import withdrawn_tables
        if "hazard_flood_county" in withdrawn_tables():  # D-444: flood map withdrawn; flood shares 0, step q4 removes nothing
            self.flood = {c: {"share": 0.0, "map_coverage": 0.0, "basis": "flood map withdrawn (D-444): its source is refused by the access gate; no flood land counted (assumed)"}
                          for c in self.block_table["county"].unique().to_list()}
            return
        fl = {r["geoid"]: r for r in pl.read_parquet(FLOOD).filter(pl.col("geoid").str.starts_with("42")).iter_rows(named=True)}
        land = self.block_table.group_by("county").agg((pl.col("aland_m2") / (M_PER_DEG * M_PER_DEG * (pl.col("lat") * math.pi / 180).cos())).sum().alias("sqdeg"))
        self.flood = {}
        for c, sqdeg in land.iter_rows():
            r = fl.get(c)
            if r is None:
                raise SystemExit(f"funnel_geo: no flood row for county {c}")
            cov = min(1.0, r["mapped_area"] / sqdeg) if sqdeg > 0 else 0.0
            s = (r["a_share"] or 0.0) + (r["vzone_share"] or 0.0)
            full = cov >= FLOOD_FULL_COVERAGE
            self.flood[c] = {"share": round(s if full else s * cov, 6), "map_coverage": round(cov, 3),
                             "basis": "share of mapped land" if full else f"partial digital map ({cov:.0%} of land mapped): flood land counted only where mapped (reads low)"}

    def q7_count(self, county: str, reading: str = "run") -> list[float] | None:
        """HB 2185's no-sewer share per draw over the block groups the bill reaches: each 2020 block group weighted by
        the share of its housing units in municipalities section 602(d) reaches under the reading (the proxy is fitted
        and applied by block group, so the share follows the reached places, not the whole county)."""
        key = (county, "run" if reading == "all" else reading)
        if key not in self._q7:
            # reading "middle": every block group (statewide reach); "tod": block groups by their station-area share
            # D-414: under a lever run that leaves municipalities out of the benchmark, its block groups by reached share
            wts = (self.bg_factor_weights(county, "middle") if self.lever_factor.get("middle") else None) if key[1] == "middle" else self.bg_tod_weights(county) if key[1] == "tod" else self.bg_reach_weights(county, key[1])
            p = parta.sewer_draws(self.parta, county, wts)
            self._q7[key] = None if p is None else [1 - x for x in p]
        return self._q7[key]

    def tod(self) -> dict:
        """Per-tract station-area shares from model/src/tod.ts stationAreas, called as cli/run.ts calls it (radius,
        dense-tract exclusion, rail stations without street-running stops, frequent bus stops), cached by input hashes."""
        if not hasattr(self, "_tod"):
            ts = getattr(self, "tod_setting", None)  # D-414: a lever run's radius and stops; None: the benchmark's
            cache = OUT_DIR / ("tod_shares.json" if ts is None else f"tod_shares_{ts['radius']}_{ts['bus']}.json")
            bus = "frequent_bus_stops" if ts is None else ts["bus"]
            from pipeline.withdrawn_inputs import withdrawn_tables
            no_rail = "rail_stops" in withdrawn_tables()  # D-444: the national rail stop layer withdrawn (bus stops only)
            key = {"script": hashlib.sha256(NODE_TOD.encode()).hexdigest(), **({} if ts is None else {"setting": ts}), **({"no_rail": True} if no_rail else {}), **{f: sha(ROOT / f) for f in ("data/processed/tract_housing.parquet", "data/processed/rail_stops.parquet",
                   *([f"data/processed/{bus}.parquet"] if bus else []), "assumptions/benchmarks.yaml", "assumptions/scenarios.yaml", "model/src/tod.ts")}}
            if cache.exists() and json.loads(cache.read_text()).get("key") == key:
                self._tod = json.loads(cache.read_text())["value"]
            else:
                env = dict(os.environ, **({} if ts is None else {"GB_TOD": json.dumps(ts)}), **({"GB_NO_RAIL": "1"} if no_rail else {}))
                res = subprocess.run(["node", "--input-type=module", "-e", NODE_TOD], capture_output=True, text=True, cwd=ROOT, check=True, env=env)
                self._tod = json.loads(res.stdout)
                cache.write_text(json.dumps({"key": key, "value": self._tod}))
        return self._tod

    def _block_station(self) -> pl.DataFrame:
        sh = {t: float(x) for t, x in self.tod()["share"].items()}
        return self.block_table.with_columns(pl.col("block").str.slice(0, 11).replace_strict(sh, default=0.0, return_dtype=pl.Float64).alias("station"))

    def part_station_share(self) -> dict[str, float]:
        """Each county part's station-area share: its 2020 block housing units weighted by their tract's share of land
        within the radius (stationAreas), over its housing units (land where it has none)."""
        if not hasattr(self, "_pss"):
            b = self._block_station()
            g = b.group_by("geoid").agg((pl.col("hu") * pl.col("station")).sum().alias("x"), pl.col("hu").sum().alias("hu"),
                                        (pl.col("aland_m2") * pl.col("station")).sum().alias("xl"), pl.col("aland_m2").sum().alias("land"))
            self._pss = {r["geoid"]: (r["x"] / r["hu"] if r["hu"] > 0 else (r["xl"] / r["land"] if r["land"] > 0 else 0.0)) for r in g.iter_rows(named=True)}
            for p in self.parts:
                self._pss.setdefault(p["geoid"], 0.0)
        return self._pss

    def bg_tod_weights(self, county: str) -> dict[str, float]:
        b = self._block_station().filter(pl.col("county") == county).group_by("bg").agg((pl.col("hu") * pl.col("station")).sum().alias("x"), pl.col("hu").sum().alias("hu"))
        return {r["bg"]: (r["x"] / r["hu"] if r["hu"] > 0 else 0.0) for r in b.iter_rows(named=True)}

    def _station_lots(self) -> pl.DataFrame:
        """In-radius 2020 blocks with housing: the block's land per home as its typical single-family lot (the
        residential share is not available at block or tract level, so it is 1; D-391) and its weight (housing units x
        the tract's in-radius share)."""
        if not hasattr(self, "_sl"):
            b = self._block_station().filter((pl.col("station") > 0) & (pl.col("hu") > 0))
            b = b.with_columns((pl.col("aland_m2") * 10.7639104 / pl.col("hu")).alias("lot_sqft"), (pl.col("hu") * pl.col("station")).alias("wt"))
            # D-391 rule (reason: station blocks' land per home includes non-residential land): a block above the 95th
            # percentile of its county's parcel-based single-family lot sizes (its density class's parcel lot-size bins)
            # is non-residential-dominated and leaves the TOD lot bins; its homes stay in station-area homes (B1)
            p95 = {c: class_lot_p95_sqft(v["density_class"]) for c, v in self.l0["counties"].items()}
            b = b.with_columns(pl.col("county").replace_strict(p95, return_dtype=pl.Float64).alias("p95_sqft"))
            self._sl_all = b
            self._sl = b.filter(pl.col("lot_sqft") <= pl.col("p95_sqft"))
        return self._sl

    def tod_dropped_blocks(self) -> dict[str, dict]:
        self._station_lots()
        d = self._sl_all.filter(pl.col("lot_sqft") > pl.col("p95_sqft")).group_by("county").agg(pl.len().alias("blocks"), pl.col("hu").sum().alias("homes"), (pl.col("hu") * pl.col("station")).sum().alias("station_homes"))
        t = self._sl_all.group_by("county").agg(pl.len().alias("blocks_all"), (pl.col("hu") * pl.col("station")).sum().alias("station_homes_all"))
        tot = {r["county"]: r for r in t.iter_rows(named=True)}
        return {r["county"]: {"blocks": r["blocks"], "of_blocks": tot[r["county"]]["blocks_all"], "station_homes": round(r["station_homes"]), "of_station_homes": round(tot[r["county"]]["station_homes_all"]),
                              "p95_sqft": round(self._sl_all.filter(pl.col("county") == r["county"])["p95_sqft"][0])} for r in d.iter_rows(named=True)}

    def tod_median_homes_per_lot(self) -> dict[tuple[str, str], int]:
        """B6b: each area's weighted median of 4-story homes per lot over its kept station lots of at least 0.115 acre."""
        sl = self._station_lots().filter(pl.col("lot_sqft") >= 0.115 * 43560.0)
        sl = sl.with_columns(pl.Series([homes_on_lot_central(x) for x in sl["lot_sqft"].to_list()]).alias("homes"))
        def wmed(df):
            d = df.sort("homes")
            c = d["wt"].cum_sum()
            return int(d["homes"][int((c >= c[-1] / 2).arg_max())])
        out = {("state", "42"): wmed(sl)}
        for kind, col in (("county", "county"), ("municipality", "geoid"), ("house", "sldl_district"), ("senate", "sldu_district")):
            for (k,), grp in sl.group_by([col]):
                out[(kind, k)] = wmed(grp)
        return out

    def part_station_bins(self) -> dict[str, dict]:
        """Each county's station-area lot bins (class-bin edges) from its in-radius blocks, or the urban class bins where
        it has fewer than TOD_MIN_BLOCKS in-radius blocks with housing (labelled). County, not part: the room step and
        the homes per lot must read the same bins, or Fits can exceed Unlocked (D-391)."""
        if not hasattr(self, "_psb"):
            edges = [("lt_0115", 0.0, 0.115), ("b0115_025", 0.115, 0.25), ("b025_1", 0.25, 1.0), ("b1_10", 1.0, 10.0), ("ge_10", 10.0, float("inf"))]
            sl = self._station_lots().with_columns((pl.col("lot_sqft") / 43560.0).alias("acres"))
            self._psb = {}
            for (g,), grp in sl.group_by(["county"]):
                if grp.height < TOD_MIN_BLOCKS:
                    self._psb[g] = {"fallback": True}
                    continue
                tot = grp["wt"].sum()
                self._psb[g] = {"fallback": False, "blocks": grp.height,
                                "bins": {k: float(grp.filter((pl.col("acres") >= lo) & (pl.col("acres") < hi))["wt"].sum() / tot) for k, lo, hi in edges}}
        return self._psb

    def tod_part_fit(self) -> dict[str, dict]:
        """TOD homes per lot per draw for each county part with station area: homesThatFit at 4 stories on its station
        bins (or the urban class bins), capped at the drawn mid-rise building; cached by input hash."""
        if not hasattr(self, "_tpf"):
            lf = self.lotfit()
            urban = {k: float(v) for k, v in self._urban_bins().items()}
            parts = {g: (v["bins"] if not v["fallback"] else urban) for g, v in self.part_station_bins().items()}
            ts = getattr(self, "tod_setting", None)
            cache = OUT_DIR / ("tod_part_fit.json" if ts is None else f"tod_part_fit_{ts['radius']}_{ts['bus']}.json")
            key = {"script": hashlib.sha256(NODE_TOD_FIT.encode()).hexdigest(), "parts": hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest(),
                   "draws": self.draws, "seed": self.seed, "lot_fit": sha(ROOT / "assumptions/levers/lot_fit.yaml"), "hazards": sha(ROOT / "assumptions/hazards.yaml"), "lotFit_ts": sha(ROOT / "model/src/lotFit.ts")}
            if cache.exists() and json.loads(cache.read_text()).get("key") == key:
                self._tpf = json.loads(cache.read_text())["value"]
            else:
                res = subprocess.run(["node", "--input-type=module", "-e", NODE_TOD_FIT], input=json.dumps({"draws": self.draws, "seed": self.seed, "parts": parts}),
                                     capture_output=True, text=True, cwd=ROOT, check=True)
                self._tpf = json.loads(res.stdout)
                cache.write_text(json.dumps({"key": key, "value": self._tpf}))
            del lf
        return self._tpf

    def _urban_bins(self) -> dict:
        y = __import__("yaml").safe_load((ROOT / "assumptions/levers/lot_fit.yaml").read_text())
        return {q["id"].replace("lf_bin_share_urban_", ""): q["value"] for q in y["parameters"] if q["id"].startswith("lf_bin_share_urban_")}

    def tod_median_station_lot(self) -> dict[tuple[str, str], float]:
        """B6: each area's weighted median station lot of at least 0.115 acre (sq ft)."""
        sl = self._station_lots().filter(pl.col("lot_sqft") >= 0.115 * 43560.0)
        def wmed(df):
            d = df.sort("lot_sqft")
            c = d["wt"].cum_sum()
            return float(d["lot_sqft"][int((c >= c[-1] / 2).arg_max())])
        out = {("state", "42"): wmed(sl)}
        for kind, col in (("county", "county"), ("municipality", "geoid"), ("house", "sldl_district"), ("senate", "sldu_district")):
            for (k,), grp in sl.group_by([col]):
                out[(kind, k)] = wmed(grp)
        return out

    def eligible_lots_series(self, county: str) -> pl.Series:
        return pl.Series([float(x) for x in self.l0["counties"][county]["l0"]], dtype=pl.Float64)

    def bg_factor_weights(self, county: str, bill: str) -> dict[str, float]:
        """Each block group's share of housing units in municipalities a lever run keeps for the bill (D-414)."""
        f = self.lever_factor.get(bill, {})
        t = self.block_table.filter(pl.col("county") == county).select("bg", "geoid", "hu")
        out: dict[str, list[float]] = {}
        for bg, geoid, hu in t.iter_rows():
            a = out.setdefault(bg, [0.0, 0.0])
            a[0] += hu * f.get(geoid[:2] + geoid[5:], 1.0)
            a[1] += hu
        return {bg: (x / y if y > 0 else 0.0) for bg, (x, y) in out.items()}

    def bg_reach_weights(self, county: str, reading: str) -> dict[str, float]:
        rm = self.reach["municipalities"]
        t = self.block_table.filter(pl.col("county") == county).select("bg", "geoid", "hu")
        out: dict[str, list[float]] = {}
        for bg, geoid, hu in t.iter_rows():
            m = geoid[:2] + geoid[5:]
            reached = (rm[m]["HB 2185"][reading]["reached"] * self.lever_factor.get("HB 2185", {}).get(m, 1.0)) if m in rm else False
            a = out.setdefault(bg, [0.0, 0.0])
            a[0] += hu * reached
            a[1] += hu
        return {bg: (x / y if y > 0 else 0.0) for bg, (x, y) in out.items()}

    def lotfit(self) -> dict:
        if self._lotfit is None:
            key = {"draws": self.draws, "seed": self.seed, "lot_fit": sha(ROOT / "assumptions/levers/lot_fit.yaml"), "hazards": sha(ROOT / "assumptions/hazards.yaml"),
                   "lotFit_ts": sha(ROOT / "model/src/lotFit.ts"), "params_ts": sha(ROOT / "model/src/params.ts"), "script": hashlib.sha256(NODE_LOTFIT.encode()).hexdigest()}
            if LOTFIT_CACHE.exists():
                c = json.loads(LOTFIT_CACHE.read_text())
                if c.get("key") == key:
                    self._lotfit = c["value"]
            if self._lotfit is None:
                res = subprocess.run(["node", "--input-type=module", "-e", NODE_LOTFIT], input=json.dumps({"draws": self.draws, "seed": self.seed, "setbacks": list(SETBACKS)}),
                                     capture_output=True, text=True, cwd=ROOT, check=True)
                self._lotfit = json.loads(res.stdout)
                LOTFIT_CACHE.parent.mkdir(parents=True, exist_ok=True)
                LOTFIT_CACHE.write_text(json.dumps({"key": key, "value": self._lotfit}))
        return self._lotfit

    def adu_width_k(self) -> float:
        if not hasattr(self, "_k"):
            self._k = json.loads(ADU_WIDTH.read_text())["k"]
        return self._k

    def sf_only(self, county: str) -> pl.Series:
        """The county's single-family-only zoned share per draw (parta/l0.ts zoningShare, as cli/run.ts draws it)."""
        if county not in self._sf:
            self._sf[county] = pl.Series(self.l0["counties"][county]["sf_only_share"], dtype=pl.Float64)
        return self._sf[county]

    def judgment_draws(self, vid: str) -> list[float]:
        if vid not in self._judgment:
            r = stream(self.seed, f"judgment|{vid}")
            self._judgment[vid] = [two_piece(r, JUDGMENT[vid]) for _ in range(self.draws)]
        return self._judgment[vid]

    def q2(self, county: str, bill: str) -> pl.Series:
        if (county, bill) not in self._q2:
            self._q2[(county, bill)] = pl.Series(parta.q2_draws(self.parta, county, bill, self._central)[0], dtype=pl.Float64)
        return self._q2[(county, bill)]


# --------------------------------------------------------------------------------------------- stages


ADU_WIDTH = ROOT / "validation/accuracy/e192/width_calibration.json"  # k, calibrated on development data (tools/f2_width_calibration.py)
_ROOM_COEF = json.loads((ROOT / "validation/eligible_lots_validation.json").read_text())["lot_room"]["coefficients"]


def room_central(density: float, pre1940: float) -> float:
    """model/src/eligibility.ts roomShareCentral: the lot-room model without error."""
    b = (list(_ROOM_COEF) + [0.0, 0.0])[:3]
    z = b[0] + b[1] * math.log(max(density, 1e-6)) + b[2] * pre1940
    return 1 / (1 + math.exp(-z))


def class_lot_p95_sqft(cls: str) -> float:
    """The 95th percentile lot size of a density class's parcel lot-size bins (lot_fit.yaml lf_bin_share_<class>),
    log-uniform within the bin (the smallest bin from 1,000 sq ft, the largest to 100 acres, as lotFit.ts)."""
    import yaml
    v = {q["id"]: q["value"] for q in yaml.safe_load((ROOT / "assumptions/levers/lot_fit.yaml").read_text())["parameters"]}
    edges = [("lt_0115", 1000 / 43560, 0.115), ("b0115_025", 0.115, 0.25), ("b025_1", 0.25, 1.0), ("b1_10", 1.0, 10.0), ("ge_10", 10.0, 100.0)]
    sh = [v[f"lf_bin_share_{cls}_{k}"] for k, _, _ in edges]
    tot, cum = sum(sh), 0.0
    for (k, lo, hi), x in zip(edges, sh):
        if cum + x >= 0.95 * tot:
            f = (0.95 * tot - cum) / x
            return math.exp(math.log(lo) + f * (math.log(hi) - math.log(lo))) * 43560
        cum += x
    return 100 * 43560.0


@__import__("functools").lru_cache(maxsize=1)
def _central_fit() -> tuple[dict, int]:
    import yaml
    v = {q["id"]: q["value"] for q in yaml.safe_load((ROOT / "assumptions/levers/lot_fit.yaml").read_text())["parameters"]}
    cap = round(next(q["value"] for q in yaml.safe_load((ROOT / "assumptions/hazards.yaml").read_text())["parameters"] if q["id"] == "midrise_units_per_building"))
    return v, cap


def homes_on_lot_central(sqft: float, stories: int = 4) -> int:
    """model/src/lotFit.ts homesOnLot at central values, capped at the central mid-rise building (B6's bound)."""
    v, cap = _central_fit()
    r = v["f4_lot_depth_to_width"]
    w = math.sqrt(sqft / r)
    env = max(0.0, w - 2 * v["f4_local_side_setback_ft"]) * max(0.0, r * w - v["f4_front_setback_ft"] - v["f4_local_principal_rear_setback_ft"])
    foot = min(v["f4_max_building_coverage"] * sqft, env)
    return max(0, min(cap, math.floor(stories * foot / v["f4_gross_sqft_per_home"])))


def added_homes(homes: pl.Series, lots: pl.Series, bill: str) -> pl.Series:
    """Homes added: for HB 2185 and the benchmarks the building's homes less the existing house on each lot; for the ADU
    bills the ADUs."""
    return homes - lots if bill in MULTI else homes


def county_steps(base: Base, county: str, bill: str, settings: dict) -> dict[str, pl.Series]:
    """Each step's share per draw for one county and bill: the share of the lots reaching the step that it removes
    ('room' is the share kept)."""
    D = base.draws
    c = base.l0["counties"][county]
    lf = base.lotfit()
    off = set(settings.get("steps_off", ()))
    zero = pl.Series([0.0] * D)
    q2 = base.q2(county, "HB 2185" if bill in BENCH else bill)  # benchmarks: 2 to 6 unit housing, no covenant override
    room = pl.Series(c["room_share"], dtype=pl.Float64)
    if bill == "tod":
        # TOD room from the same station-area bins its homes per lot read: the share of station lots of at least 0.115 acre
        sb = base.part_station_bins().get(county)
        bins = base._urban_bins() if (sb is None or sb["fallback"]) else sb["bins"]
        room = pl.Series([1.0 - float(bins["lt_0115"]) / sum(float(x) for x in bins.values())] * D, dtype=pl.Float64)
    if bill in ADU_BILLS:
        sb = BILL_SETBACKS if settings["setbacks"] == "bill" else settings["setbacks"]
        if settings.get("adu_room_basis") == "0.115 acre":  # Part A's ADU room (the F1 equality check): g only
            room = (room * pl.Series(lf["g"][c["density_class"]][sb], dtype=pl.Float64)).clip(upper_bound=1.0)
        else:
            # D-391 revision (G-G review): the room model counts lots of at least 0.115 acre, but a house and a
            # detached ADU need T_adu (smallestLotForAdu, 6,498 sq ft at central geometry); the ADU room is the share
            # at or above T_adu at the setting: room x S(T(setting)) / S(0.115 acre), capped at 1
            room = (room * pl.Series(lf["adu_ratio"][c["density_class"]][sb], dtype=pl.Float64)).clip(upper_bound=1.0)
            # ADU range width (D-391, coordinator rulings): k calibrated on development data only
            # (validation/accuracy/e192/width_calibration.json), applied per draw around the county's ADU room median m:
            # x -> min(1, m (x / m)^k), so the median stays and only the spread widens
            k = base.adu_width_k()
            if k != 1 and not settings.get("adu_unwidened"):
                room = widened_room(base, county, bill, settings, room, k)
    fs = base.flood[county]["share"]  # (q4 below)
    q4 = zero if "q4" in off else pl.Series([min(1.0, fs * a) for a in lf["flood_avoid"]], dtype=pl.Float64)
    if "q5" in off:
        q5 = zero
    else:
        q5 = pl.Series([h * (1 - o) for h, o in zip(base.judgment_draws("historic_share"), base.judgment_draws("omega5"))], dtype=pl.Float64)
    q7c = base.q7_count(county, settings.get("_reading", "run")) if bill == "HB 2185" else base.q7_count(county, bill) if bill in BENCH else None
    q7 = pl.Series(q7c, dtype=pl.Float64) if (bill in MULTI and q7c is not None) else zero
    q8 = zero if "q8" in off else pl.Series(base.judgment_draws("protected_share"), dtype=pl.Float64)
    return {"q2": q2, "room": room, "q4": q4, "q5": q5, "q7": q7, "q8": q8}


def widened_room(base: Base, county: str, bill: str, settings: dict, room: pl.Series, k: float) -> pl.Series:
    """The ADU range width (D-391; k calibrated on development data, coordinator rulings): the county's Fits lots per
    draw, F = E x (its reached share of detached homes) x (the other steps' kept share) x room, are widened around their
    own median M, F' = M (F / M)^k, by setting room' = F' / (E x reached x others), capped at 1. The county's P50 stays
    exactly; only the spread widens; every sum stays exact because the widening is a per-draw room share."""
    D = base.draws
    c = base.l0["counties"][county]
    e = pl.Series([float(x) for x in c["l0"]], dtype=pl.Float64)
    noise = settings.get("noise", True)
    reading = settings.get("_reading", "run")
    reached = pl.Series([0.0] * D)
    for p in base.by_county[county]:
        r = base.reach["municipalities"][p["muni"]][bill]
        kept = base.lever_factor.get(bill, {}).get(p["muni"], 1.0)  # D-414: a lever run's own reach (1 when official)
        if (reading == "all" or r[reading]["reached"]) and kept > 0:
            reached = reached + base.w(p["geoid"], noise) * kept
    st = {"q2": base.q2(county, bill)}
    lf = base.lotfit()
    off = set(settings.get("steps_off", ()))
    zero = pl.Series([0.0] * D)
    q4 = zero if "q4" in off else pl.Series([min(1.0, base.flood[county]["share"] * a) for a in lf["flood_avoid"]], dtype=pl.Float64)
    q5 = zero if "q5" in off else pl.Series([h * (1 - o) for h, o in zip(base.judgment_draws("historic_share"), base.judgment_draws("omega5"))], dtype=pl.Float64)
    q8 = zero if "q8" in off else pl.Series(base.judgment_draws("protected_share"), dtype=pl.Float64)
    others = (1 - st["q2"]) * (1 - q4) * (1 - q5) * (1 - q8)  # the ADU bills keep q7 lots
    base_f = e * reached * others
    f = base_f * room
    m = q3(f)[1]
    if not m > 0:
        return room
    w = ((f / m).pow(k) * m / base_f).clip(upper_bound=1.0)
    return w.fill_nan(0.0).zip_with((base_f > 0) & (f > 0), room)


def keep_chain(st: dict[str, pl.Series]) -> list[pl.Series]:
    """Share of Unlocked lots still standing before each step and after the last (index 0 = before q2)."""
    k = [pl.Series([1.0] * len(st["q2"]))]
    for s in STEPS:
        k.append(k[-1] * (st[s] if s == "room" else (1 - st[s])))
    return k


def compute(base: Base, settings: dict, reading: str = "run", on_area=None, levels: tuple[str, ...] = LEVELS, likely: dict | None = None) -> dict:
    """Unlocked and Fits for every area at one setting and reach reading ('run', 'alternative', or 'all': every
    municipality reached, the U3 check). Returns summaries {level: {id: {bill: ...}}}; on_area(event) receives draws.

    Every part's figures are E_c times a part weight times county rates, so areas are built from per-county sums of
    the part weights: a = w_m R_m (lots), ha = a h_m (homes), fa = a x homes that fit per lot (HB 2185) or a h (ADU)."""
    D = base.draws
    lf = base.lotfit()
    noise = settings.get("noise", True)
    E = {c: pl.Series([float(x) for x in v["l0"]], dtype=pl.Float64) for c, v in base.l0["counties"].items()}
    chains = {(c, b): keep_chain(county_steps(base, c, b, settings | {"_reading": reading})) for c in E for b in POLICIES}
    drop = {k: [ch[i] - ch[i + 1] for i in range(len(STEPS))] for k, ch in chains.items()}
    fit = {(cls, h, st): pl.Series(v3, dtype=pl.Float64) for cls, v1 in lf["fit"].items() for h, v2 in v1.items() for st, v3 in v2.items()}
    zero = pl.Series([0.0] * D)
    out: dict = {lv: defaultdict(dict) for lv in levels}
    chambers = [ch_ for ch_ in ("house", "senate") if ch_ in levels]
    # acc[level][area][county][bill] = {"a", "ha", "fa"}
    acc: dict = {lv: defaultdict(lambda: defaultdict(dict)) for lv in ("county", "house", "senate", "state")}
    acs: dict = {lv: defaultdict(lambda: [0.0, 0.0]) for lv in ("county", "house", "senate", "state")}

    def weights(part: dict, bill: str) -> dict[str, pl.Series] | None:
        c = part["county"]
        if reading == "all":
            reached, h = True, (1 if bill in ADU_BILLS else 2)
        elif bill == "middle":
            reached, h = True, base.lever_homes.get("middle", MIDDLE_MAX_UNITS)
        elif bill == "tod":
            reached, h = base.part_station_share()[part["geoid"]] > 0, None
        else:
            r = base.reach["municipalities"][part["muni"]][bill]
            reached, h = r[reading]["reached"], r[reading]["homes_per_lot"]
        k = base.lever_factor.get(bill, {}).get(part["muni"], 1.0) if reading != "all" else 1.0
        if not reached or k <= 0:
            return None
        if k < 1:
            out = weights_at(part, bill, reached, h)
            return {x: v * k for x, v in out.items()}
        return weights_at(part, bill, reached, h)

    def weights_at(part: dict, bill: str, reached: bool, h) -> dict[str, pl.Series]:
        c = part["county"]
        cls = base.l0["counties"][c]["density_class"]
        if bill == "tod" and reading != "all":
            a = base.w(part["geoid"], noise) * base.part_station_share()[part["geoid"]]
            tf = base.tod_part_fit()[c]  # the county's station-area lot bins (D-391)
            return {"a": a, "ha": a * pl.Series(tf["all"], dtype=pl.Float64), "fa": a * pl.Series(tf["fits"], dtype=pl.Float64)}
        if bill == "tod":
            h = 1
        if bill in ADU_BILLS:
            h = settings["adu_per_lot"]
        a = base.w(part["geoid"], noise)
        if bill in ("HB 2185", "middle") and reading != "all":
            # lots already zoned for 2 to 4 homes are not unlocked by the bill: only the county's single-family-only
            # zoned share (Part A step 1 for 2 to 6 unit bills; D-045 zoning share, drawn as the run draws it)
            a = a * base.sf_only(c)
        fa = a * h if (bill in ADU_BILLS or bill == "tod") else a * fit[(cls, str(h), str(settings["max_stories"]))]
        return {"a": a, "ha": a * h, "fa": fa}

    def metrics(c: str, bill: str, wt: dict | None) -> dict[str, pl.Series]:
        if wt is None:
            m = {k: zero for k in METRICS4}
            m.update({f"removed_{s}": zero for s in STEPS})
            return m
        e, ch = E[c], chains[(c, bill)]
        u = e * wt["a"]
        m = {"u_lots": u, "u_homes": e * wt["ha"], "f_lots": u * ch[-1], "f_homes": e * wt["fa"] * ch[-1]}
        for i, s in enumerate(STEPS):
            m[f"removed_{s}"] = u * drop[(c, bill)][i]
        return m

    def add_w(store: dict, c: str, bill: str, wt: dict, scale: float = 1.0) -> None:
        cur = store[c].get(bill)
        if cur is None:
            store[c][bill] = {k: v * scale for k, v in wt.items()}
        else:
            for k, v in wt.items():
                cur[k] = cur[k] + v * scale

    for muni, parts in sorted(base.munis.items()):
        for p in parts:
            for lv, key in (("county", p["county"]), ("state", "42")):
                acs[lv][key][0] += p["sf_detached"]
                acs[lv][key][1] += p["sf_detached_moe"] ** 2
            for chamber in ("house", "senate"):
                for did, s in base.pieces[p["geoid"]][chamber].items():
                    acs[chamber][did][0] += s * p["sf_detached"]
                    acs[chamber][did][1] += (s * p["sf_detached_moe"]) ** 2
        for bill in POLICIES:
            wts = {p["geoid"]: weights(p, bill) for p in parts}
            for p in parts:
                wt = wts[p["geoid"]]
                if wt is None:
                    continue
                add_w(acc["county"][p["county"]], p["county"], bill, wt)
                add_w(acc["state"]["42"], p["county"], bill, wt)
                for chamber in chambers:
                    for did, s in base.pieces[p["geoid"]][chamber].items():
                        add_w(acc[chamber][did], p["county"], bill, wt, s)
    if "municipality" in levels:
        # municipality county parts (10-digit ids, as the place bundles); a municipality in two counties has a part in each
        for bill in POLICIES:
            fh_county = {}
            for c, by_bill in acc["county"].items():
                if bill in by_bill[c]:
                    mc = metrics(c, bill, by_bill[c][bill])
                    fh_county[c] = added_homes(mc["f_homes"], mc["f_lots"], bill)
            for p in sorted(base.parts, key=lambda r: r["geoid"]):
                g = p["geoid"]
                m = metrics(p["county"], bill, weights(p, bill))
                if reading == "all" or bill == "middle":
                    not_reached = False
                elif bill == "tod":
                    not_reached = base.part_station_share()[g] == 0
                else:
                    not_reached = not base.reach["municipalities"][p["muni"]][bill][reading]["reached"]
                if likely is not None and bill in likely:
                    tot = fh_county.get(p["county"])
                    lb = likely[bill][p["county"]]
                    if tot is not None:  # B5: the county's run figure capped at its Fits added homes, draw by draw
                        lb = lb.zip_with(lb <= tot, tot)
                    # shared by Fits added homes; in a draw where the county has none, by detached homes (w)
                    wv = base.w(g, noise)
                    share = wv if tot is None else (added_homes(m["f_homes"], m["f_lots"], bill) / tot).zip_with(tot > 0, wv)
                    m["likely_built"] = share * lb
                if on_area is not None:
                    ev = {"metrics": m, "pieces": {ch_: {did: {k: m[k] * s for k in METRICS4} for did, s in base.pieces[g][ch_].items()} for ch_ in chambers}}
                    on_area({"kind": "municipality", "id": g, "bill": bill, "whole": m, "parts": {g: ev},
                             "acs": (p["sf_detached"], float(p["sf_detached_moe"])), "not_reached": not_reached})
                out["municipality"][g][bill] = summarise(m, bill, not_reached)
    all_areas = {"county": sorted(E), "house": sorted(base.district_munis("house")), "senate": sorted(base.district_munis("senate")), "state": ["42"]}
    for lv in ("county", "house", "senate", "state"):
        if lv not in levels:
            continue
        for aid in sorted(set(all_areas[lv]) | set(acc[lv])):
            for bill in POLICIES:
                m = None
                for c, by_bill in acc[lv][aid].items():
                    if bill not in by_bill:
                        continue
                    mc = metrics(c, bill, by_bill[bill])
                    m = mc if m is None else {k: m[k] + mc[k] for k in mc}
                if m is None:
                    m = metrics("42001", bill, None)
                if lv == "county" and likely is not None and bill in likely:
                    fadd = added_homes(m["f_homes"], m["f_lots"], bill)
                    lb = likely[bill][aid]
                    m = m | {"likely_built": lb.zip_with(lb <= fadd, fadd), "likely_built_run": lb}  # B5 cap, and the run's own
                emit(lv, aid, bill, m, acs[lv][aid], on_area, out)
    return {lv: dict(v) for lv, v in out.items()}


def area_shares(m: dict) -> dict[str, pl.Series]:
    """Each step's share removed of the lots reaching it, for an area (0 where no lot reaches the step)."""
    left = m["u_lots"]
    out = {}
    for s in STEPS:
        r = m[f"removed_{s}"]
        sh = (r / left).fill_nan(0.0).clip(0.0, 1.0)
        out[s] = sh  # share removed, the room step included (lots without room for the homes)
        left = left - r
    return out


def emit(level: str, aid: str, bill: str, m: dict, acs_pair, on_area, out: dict) -> None:
    not_reached = bool(m["u_lots"].abs().max() == 0)
    if on_area is not None:
        on_area({"kind": level, "id": aid, "bill": bill, "metrics": m, "acs": (acs_pair[0], math.sqrt(acs_pair[1])), "shares": area_shares(m), "not_reached": not_reached})
    out[level][aid][bill] = summarise(m, bill, not_reached)


def summarise(m: dict, bill: str, not_reached: bool, brief: bool = False) -> dict:
    if not_reached:
        z = {"p10": 0, "p50": 0, "p90": 0}
        out = {"label": NOT_REACHED, "unlocked": {"homes": z, "homes_gross": z, "lots": z}, "fits": {"homes": z, "homes_gross": z, "lots": z},
               "steps": {st: {"removed": z, "share": {"p10": 0.0, "p50": 0.0, "p90": 0.0}} for st in STEPS}}
        if "likely_built" in m:
            out["likely_built"] = rng3(m["likely_built"])
        return out
    # headline homes are homes added (for HB 2185, less the existing house); gross is the detail
    s = {"unlocked": {"homes": rng3(added_homes(m["u_homes"], m["u_lots"], bill)), "homes_gross": rng3(m["u_homes"]), "lots": rng3(m["u_lots"])},
         "fits": {"homes": rng3(added_homes(m["f_homes"], m["f_lots"], bill)), "homes_gross": rng3(m["f_homes"]), "lots": rng3(m["f_lots"])}}
    if "likely_built" in m:
        s["likely_built"] = rng3(m["likely_built"])
    if "likely_built_run" in m:
        s["likely_built_run"] = rng3(m["likely_built_run"])
    if not brief:
        sh = area_shares(m)
        s["steps"] = {st: {"removed": rng3(m[f"removed_{st}"]), "share": share3(sh[st])} for st in STEPS}
    return s


# --------------------------------------------------------------------------------------------- bundle


def names(base: Base) -> dict:
    with (ROOT / "data/frozen/census_cousub_reach/cousub_reach_county_pa.csv").open() as f:
        county_names = {r["county"]: r["name"] for r in csv.DictReader(f)}
    return {"county": county_names, "municipality": {m: ps[0]["name"] for m, ps in base.munis.items()}}


def reading_note(base: Base, bill: str) -> str:
    bits = [f"{cls}: run reading {'reached' if v['run'] == 'y' else 'not reached'}; other reading {'reached' if v['alternative'] == 'y' else 'not reached'}"
            for cls, v in base.reach["readings"][bill].items() if v["uncertain"]]
    return "Reach is a question for counsel. " + "; ".join(bits) + "."


BILL_ID = {"HB 2186": "hb2186", "SB 1346": "sb1346", "HB 2185": "hb2185", "middle": "middle", "tod": "tod"}
WORKSPACE = ROOT / "app/public/bundles/pa/workspace.json"
SCHEMA_VERSION = "f5-funnel-geo-1"
LEDGER_SCENARIO = {"HB 2186": "adu_all", "SB 1346": "adu_all", "HB 2185": "middle", "middle": "middle", "tod": "tod"}
# freeze-5: the TOD benchmark's county-year draws are in every run's ledger dump (the same in every PA run, as middle)
LEDGER_RUN = {"HB 2186": "hb2186", "SB 1346": "sb1346", "HB 2185": "hb2185", "middle": "hb2186", "tod": "hb2186"}  # the benchmark is the same in every PA run (checked: county ranges equal the current run's cites)
RUNS_DIR = OUT_DIR / "runs"
SHARED_LABEL = "shared from the county by homes that fit"
URBAN_ROOM_NOTE = ("room on the lot likely runs high in dense urban counties: in the development reading of the room-on-the-lot test on the 221 truth "
                   "counties (validation/accuracy/e192/dev_reading.json) the model's room share sat above "
                   "measured shares in the 14 urban counties (ADU threshold: 80% range coverage 0.357, median log ratio -0.340; "
                   "0.115 acre: coverage 0.0, median log ratio -0.232); development data, so no value is changed")
LB_ABOVE_FITS_TOD = ("the TOD benchmark adds homes over all station-area homes, row houses and apartments included, which sit on "
                     "lots the funnel's single-family lot base cannot see")
LB_ABOVE_FITS_OTHER = "the run's homes exceed the homes that fit on the lots the funnel counts here"
LB_ABOVE_FITS = ("the HB 2185 run's homes exceed the homes that fit on the lots the funnel counts here (both apply section 602(d) "
                 "by whole municipality)")
LOTS_NOTE = "estimated from Census detached homes and county parcel records; the range reflects how well Census counts match parcel records (about 4% typical error)"
WHY_NOT = {"q7": "HB 2186 and SB 1346 do not require a sewer connection test for an accessory dwelling unit here: lots without public sewer are counted and kept"}


def likely_county_draws(base: Base) -> dict[str, dict[str, pl.Series]]:
    """Each bill run's five-year added homes per county and draw (typical economy), from its ledger dump
    (cli/run.ts --ledger-dump; cli/bill-package.ts writes county-year draws per scenario)."""
    out = {}
    for bill in BILLS + ("middle", "tod"):
        d = RUNS_DIR / LEDGER_RUN[bill] / "ledger"
        geo = json.loads((d / "geo.json").read_text())
        head = json.loads((d / "typical.json").read_text())
        raw = (d / "typical.bin").read_bytes()
        arr = array.array("d")
        arr.frombytes(raw)
        idx = head["index"]
        res = {}
        for i, c in enumerate(geo["counties"]):
            tot = None
            h = 0
            while f"{LEDGER_SCENARIO[bill]}/{i}/{h}" in idx:
                off, n = idx[f"{LEDGER_SCENARIO[bill]}/{i}/{h}"]
                ser = pl.Series(arr[off:off + n], dtype=pl.Float64)
                tot = ser if tot is None else tot + ser
                h += 1
            res[c] = tot
        out[bill] = res
    return out


def workspace_cites() -> dict:
    return json.loads(WORKSPACE.read_text())


def room_measured(base: Base) -> dict[str, bool]:
    run = json.loads((RUNS_DIR / "hb2186" / "run_42.json").read_text())
    return {c["geoid"]: c["lot_room_basis"] == "county parcel lot areas" for c in run["eligible_lots"]["counties"]}


def area_parts(base: Base) -> dict:
    """Which county parts make up each area (district parts: those with a piece in the district)."""
    out = {"state": {"42": [p["geoid"] for p in base.parts]}, "county": defaultdict(list), "house": defaultdict(list), "senate": defaultdict(list), "municipality": {}}
    for p in base.parts:
        out["county"][p["county"]].append(p["geoid"])
        out["municipality"][p["geoid"]] = [p["geoid"]]
        for chamber in ("house", "senate"):
            for did in base.pieces[p["geoid"]][chamber]:
                out[chamber][did].append(p["geoid"])
    return out


def write_bundle(base: Base, run: dict, alt: dict, levers: list | None = None, out_dir: Path | None = None) -> None:
    """The bundle: official settings at every level; with `levers` (D-414), each stored lever run's own figures as one
    more setting (its run id) at the state, county and district levels, the levels the lens bundle holds them at.
    out_dir: write the area files there instead of the bundle (the plain files app/scripts/pack-funnel.ts packs)."""
    nm = names(base)
    ws = workspace_cites()
    measured = room_measured(base)
    parts_of = area_parts(base)
    part = {p["geoid"]: p for p in base.parts}
    rm = base.reach["municipalities"]
    lb_above: list[str] = []
    lb_above_lever: list[str] = []  # D-413: the same, for the stored lever settings (kind id bill setting)
    lot_run = json.loads((RUNS_DIR / "hb2186" / "run_42.json").read_text())
    lot_idx = {c["geoid"]: i for i, c in enumerate(lot_run["eligible_lots"]["counties"])}
    bill_runs = {b: json.loads((RUNS_DIR / BILL_ID[b] / "run_42.json").read_text())["run_id"] for b in BILLS}
    ptrs = lambda cs, tail: ", ".join(f"{tail.format(c=c, i=lot_idx[c])}" for c in cs[:3]) + (f" and {len(cs) - 3} more counties" if len(cs) > 3 else "")
    dest = out_dir or BUNDLE
    dest.mkdir(parents=True, exist_ok=True)
    for old in dest.rglob("*.json"):
        old.unlink()
    for lv in ("state", "county", "municipality", "house", "senate"):
        (dest / lv).mkdir(exist_ok=True)

    def lh(x: dict, ptr: str) -> dict:
        return {"lots": x["lots"], "homes": x["homes"], "homes_gross": x["homes_gross"], "source": ptr}

    def likely(level: str, aid: str, bill: str, r: dict, L=None) -> dict:
        b = BILL_ID[bill]
        if L is not None:
            # a lever setting: the stored run's own figure, as the lever file cites it (levers.json blocks, D-414)
            sc, blk = L.cites[b]
            if level == "state":
                cite, ptr = blk["state"]["added_five_year"]["typical"], "state/added_five_year/typical"
            elif level == "county":
                cite, ptr = blk["counties"][aid], f"counties/{aid}"
            else:
                cite, ptr = blk["districts"][level][aid]["added"], f"districts/{level}/{aid}/added"
            q = cite["q"]
            return {"homes": {"p10": q[0], "p50": q[1], "p90": q[2]}, "source": f"app/public/bundles/pa/levers.json#/blocks/{L.run_name}/{sc}/{ptr} (run {cite['run']}, {cite['ptr']})", "basis": "run"}
        if level == "municipality":
            i = lot_idx[aid[:5]]
            rid = bill_runs[bill] if bill in bill_runs else bill_runs["HB 2186"]  # the benchmarks' draws come from the HB 2186 run's dump
            return {"homes": r["likely_built"], "source": f"outputs/funnel_geo/runs/{LEDGER_RUN[bill]}/ledger/typical.json#/index (keys {LEDGER_SCENARIO[bill]}/{i}/0 to 4, run {rid}, county {aid[:5]} draws), {SHARED_LABEL}", "basis": "shared_from_county_by_fits"}
        if level == "state":
            cite, ptr = ws["state"]["policy"][b]["added_five_year"]["typical"], f"workspace.json#/state/policy/{b}/added_five_year/typical"
        elif level == "county":
            cite, ptr = ws["counties"][aid]["policy"][b]["added_five_year"]["typical"], f"workspace.json#/counties/{aid}/policy/{b}/added_five_year/typical"
        else:
            key = aid
            cite, ptr = ws["districts"][level][key]["policy"][b]["added_five_year"]["typical"], f"workspace.json#/districts/{level}/{key}/policy/{b}/added_five_year/typical"
        q = cite["q"]
        return {"homes": {"p10": q[0], "p50": q[1], "p90": q[2]}, "source": f"{ptr} (run {cite['run']}, {cite['ptr']})", "basis": "run"}

    tod_med = base.tod_median_homes_per_lot()

    def tod_per_lot(level: str, aid: str, r: dict) -> dict | None:
        """The typical (weighted median station lot) and average (Fits homes over Fits lots at P50) homes per station lot
        at 4 stories, as numbers, so documents anchor them (freeze-5)."""
        lots = r["fits"]["lots"]["p50"]
        med = tod_med.get((level, aid))
        if not lots or med is None:
            return None
        return {"typical": med, "average": round(r["fits"]["homes_gross"]["p50"] / lots)}

    def tod_disclosure(level: str, aid: str, r: dict) -> str:
        """The coordinator's TOD disclosure with this area's own median (homes on its median station lot) and mean
        (Fits homes over Fits lots at P50)."""
        lots = r["fits"]["lots"]["p50"]
        med = tod_med.get((level, aid))
        if not lots or med is None:
            return "Lot sizes near stations are estimated from census land per home, which includes streets and other land."
        mean = round(r["fits"]["homes_gross"]["p50"] / lots)
        return (f"Lot sizes near stations are estimated from census land per home, which includes streets and other land. The typical station lot "
                f"here holds about {med} homes at 4 stories, but the average used for the totals is about {mean}, so the room-to-build figures likely run high.")

    def block(level: str, aid: str, bill: str, L=None) -> dict:
        r = (L.run if L is not None else run)[level][aid][bill]
        ids = parts_of[level][aid]
        b = BILL_ID[bill]
        B = L.base if L is not None else base
        rm = B.reach["municipalities"]
        pss = B.part_station_share()
        kept = lambda g: B.lever_factor.get(bill, {}).get(part[g]["muni"], 1.0) > 0  # noqa: E731 (D-414: a run's own reach)
        if bill == "middle":
            reached_run, uncertain = [g for g in ids if kept(g)], False
        elif bill == "tod":
            reached_run, uncertain = [g for g in ids if pss[g] > 0 and kept(g)], False
        else:
            reached_run = [g for g in ids if rm[part[g]["muni"]][bill]["run"]["reached"] and kept(g)]
            uncertain = any("question_for_counsel" in rm[part[g]["muni"]][bill] and rm[part[g]["muni"]][bill]["run"] != rm[part[g]["muni"]][bill]["alternative"] for g in ids)
        status = "uncertain" if uncertain else ("not_reached" if not reached_run else ("reached" if len(reached_run) == len(ids) else "partly_reached"))
        out: dict = {"reach": status}
        if bill == "tod" and not reached_run:
            from pipeline.withdrawn_inputs import RAIL_NOT_AVAILABLE, rail_missing
            if rail_missing("42"):  # Paul (2026-11-30): no station area while rail stops are missing: no figure, never 0
                out["not_available"] = RAIL_NOT_AVAILABLE
        if reached_run and bill == "middle":
            out["homes_per_lot"] = {"min": 2, "max": B.lever_homes.get("middle", MIDDLE_MAX_UNITS)}
        elif reached_run and bill != "tod":  # TOD names no homes per lot (homes that fit at 4 stories, no unit cap)
            hs = [(L.settings if L is not None else OFFICIAL)["adu_per_lot"] if bill in ADU_BILLS else rm[part[g]["muni"]][bill]["run"]["homes_per_lot"] for g in reached_run]
            out["homes_per_lot"] = {"min": min(hs), "max": max(hs)}
        counties = sorted({g[:5] for g in ids})
        step_src = {
            "q2": lambda: "outputs/parta/proxy_inputs.json#/step2 with pipeline/parta/funnel.py q2_draws (AHS association share x r_t x (1 - o_b))",
            "room": lambda: "the share of station-area lots of at least 0.115 acre, from the county's station-area lot bins (in-radius 2020 blocks, land per home)" if bill == "tod" else (URBAN_ROOM_NOTE + "; " if any(base.l0["counties"][c]["density_class"] == "urban" for c in counties) else "") + ptrs(counties, "outputs/funnel_geo/l0_draws.json#/counties/{c}/room_share") + ("; x S(T_adu) / S(0.115 acre), model/src/lotFit.ts shareAtLeast and smallestLotForAdu" if bill in ADU_BILLS else ""),
            "q4": lambda: "; ".join(f"data/processed/hazard_flood_county.parquet#geoid={c} ({base.flood[c]['basis']})" for c in counties[:3]) + (f" and {len(counties) - 3} more counties" if len(counties) > 3 else "") + " x assumptions/hazards.yaml#hz_flood_new_building_share",
            "q5": lambda: "pipeline/funnel_geo.py#JUDGMENT/historic_share and #JUDGMENT/omega5 (estimated, no measured source)",
            "q7": lambda: {"HB 2185": "outputs/parta/proxy_inputs.json#/step7 (1990 sewer fit on the block groups section 602(d) reaches)",
                           "middle": "outputs/parta/proxy_inputs.json#/step7 (1990 sewer fit on every block group)",
                           "tod": "outputs/parta/proxy_inputs.json#/step7 (1990 sewer fit on block groups weighted by their station-area share)"}.get(bill, "not applied"),
            "q8": lambda: "pipeline/funnel_geo.py#JUDGMENT/protected_share (estimated, no measured source)",
        }
        steps = {}
        for st in STEPS:
            basis = {"q2": "proxy", "q4": "proxy", "q7": "proxy", "q5": "judgment", "q8": "judgment"}.get(st) or ("measured" if all(measured.get(c) for c in counties) else "modelled")
            row = {"applies": True, "share": r["steps"][st]["share"], "removed": r["steps"][st]["removed"], "basis": basis,
                   "county_rate": level in ("municipality", "house", "senate"), "source": step_src[st]()}
            if st == "q7" and bill in ADU_BILLS:
                row["applies"] = False
                row["why_not_applied"] = WHY_NOT["q7"]
            steps[st] = row
        lot_src = ptrs(counties, f"outputs/levers/{L.run_name}/run_42.json#/eligible_lots/counties/{{i}} (run {L.run_id})" if L is not None else f"outputs/funnel_geo/runs/hb2186/run_42.json#/eligible_lots/counties/{{i}} (run {lot_run['run_id']})") + " x data/frozen/census_cousub_reach/cousub_reach_pa.csv x outputs/funnel_geo/reach_muni.json" + ("; x the single-family-only zoned share" if bill in ("HB 2185", "middle") else "") + ("; x the station-area share (outputs/funnel_geo/tod_shares.json, model/src/tod.ts stationAreas); assumed: 4 stories near transit; the benchmark names no height; homes per lot on station-area lot bins (land per home in the in-radius blocks, blocks above the county's 95th-percentile parcel lot left out as non-residential); " + tod_disclosure(level, aid, r) + ("; lot bins: the urban class's (fewer than 20 station blocks with housing in the county)" if any(base.part_station_bins().get(c, {}).get("fallback") for c in counties) else "") if bill == "tod" else "")
        out["unlocked"] = lh(r["unlocked"], f"{lot_src}; homes added (homes_gross includes the existing house); lots {LOTS_NOTE}")
        out["fits"] = {**lh(r["fits"], f"{lot_src}; then the six steps below, county rates; homes added (homes_gross includes the existing house)"), "steps": steps}
        lbk = likely(level, aid, bill, r, L)
        fit_h = out["fits"]["homes"]
        why = LB_ABOVE_FITS_TOD if bill == "tod" else LB_ABOVE_FITS if bill == "HB 2185" else LB_ABOVE_FITS_OTHER
        if level == "county" and "likely_built_run" in r:
            run_q = r["likely_built_run"]
            if r["likely_built"] != run_q:  # capped draw by draw (B5)
                lbk["homes"] = r["likely_built"]
                lbk["source"] += f"; capped at the homes that fit here draw by draw: the run's own figure is {run_q['p50']:,} (80% range {run_q['p10']:,} to {run_q['p90']:,}), because " + why
                (lb_above if L is None else lb_above_lever).append(f"{level} {aid} {b}" + ("" if L is None else f" {L.key}"))
        elif level == "municipality":
            cr = run["county"][aid[:5]][bill]
            if cr.get("likely_built_run") is not None and cr["likely_built"] != cr["likely_built_run"]:
                lbk["source"] += "; its county's run figure is capped at the homes that fit, draw by draw, before sharing, because " + why
                (lb_above if L is None else lb_above_lever).append(f"{level} {aid} {b}" + ("" if L is None else f" {L.key}"))
        else:  # only the run's range exists here: capped quantile by quantile (B5)
            capped = {q: min(lbk["homes"][q], fit_h[q]) for q in ("p10", "p50", "p90")}
            if capped != lbk["homes"]:
                run_q = lbk["homes"]
                lbk["homes"] = capped
                lbk["source"] += f"; capped at the homes that fit here: the run's own figure is {run_q['p50']:,} (80% range {run_q['p10']:,} to {run_q['p90']:,}), because " + why
                (lb_above if L is None else lb_above_lever).append(f"{level} {aid} {b}" + ("" if L is None else f" {L.key}"))
        out["likely_built"] = lbk
        if bill == "tod" and (tpl := tod_per_lot(level, aid, r)) is not None:
            out["homes_per_station_lot"] = tpl
        if status == "uncertain":
            a = (L.alt if L is not None else alt)[level][aid][bill]
            out["other_reading"] = {"label": reading_note(B, bill), "unlocked": lh(a["unlocked"], lot_src + "; other reading"),
                                    "fits": lh(a["fits"], lot_src + "; other reading")}
        return out

    def doc(level: str, aid: str) -> dict:
        if level == "county":
            name = nm["county"][aid]
        elif level == "municipality":
            name = part[aid]["name"]
        elif level in ("house", "senate"):
            name = f"{'House' if level == 'house' else 'Senate'} District {int(aid)}"
        else:
            name = "Pennsylvania"
        d: dict = {"schema_version": SCHEMA_VERSION, "kind": level, "id": aid, "name": name}
        if level == "municipality":
            d["county"] = aid[:5]
        if level in ("house", "senate"):
            d["split_municipalities"] = sum(1 for g in parts_of[level][aid] if len(base.pieces[g][level]) > 1)
        d["bills"] = {BILL_ID[b]: {"settings": {"official": block(level, aid, b)}} for b in POLICIES}
        if level != "municipality":
            for L in levers or []:  # D-414: each stored lever run the app resolves this bill to, in plan order
                for b in POLICIES:
                    if BILL_ID[b] in L.bills:
                        d["bills"][BILL_ID[b]]["settings"][L.key] = block(level, aid, b, L)
        return d

    for lv in ("state", "county", "municipality", "house", "senate"):
        for aid in sorted(run[lv]):
            (dest / lv / f"{aid}.json").write_text(json.dumps(doc(lv, aid), separators=(",", ":")) + "\n")
    cur = ws["runs"]["current"]
    index = {
        "schema_version": SCHEMA_VERSION, "fixture": False, "decision": "D-391", "draws": base.draws, "seed": base.seed,
        "run": {"path": "outputs/funnel_geo/runs/hb2186/run_42.json", "run_id": lot_run["run_id"], "sha256": sha(RUNS_DIR / "hb2186" / "run_42.json")},
        "bills": {"hb2186": {"name": "HB 2186", "kind": "adu"}, "sb1346": {"name": "SB 1346", "kind": "adu"}, "hb2185": {"name": "HB 2185", "kind": "middle"},
                  "middle": {"name": "Missing-middle benchmark", "kind": "middle"}, "tod": {"name": "Transit-oriented density benchmark", "kind": "tod"}},
        "settings": {"official": {"lever_run": None}, **{L.key: {"lever_run": L.run_name, "run_id": L.run_id} for L in levers or []}},
        "steps": list(STEPS),
        "areas": {"state": ["42"], "county": sorted(run["county"]), "house": sorted(run["house"]), "senate": sorted(run["senate"]),
                  "municipality": [{"id": g, "name": part[g]["name"], "county": g[:5], "house": sorted(base.pieces[g]["house"]), "senate": sorted(base.pieces[g]["senate"])} for g in sorted(run["municipality"])]},
    }
    (dest / "index.json").write_text(json.dumps(index, indent=1) + "\n")
    # D-424: the areas and their districts, beside the run outputs, for the lever file (app/scripts/build-levers.ts reads
    # this instead of the published funnel index, so the lever file does not depend on the funnel bundle)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "areas.json").write_text(json.dumps(index["areas"], indent=1) + "\n")
    # what the schema has no room for: definitions, bases, judgment values and inputs, beside the bundle
    meta = {
        "what": "Unlocked and Fits by county, municipality county part, House and Senate district and state (F5 funnel plan section 1)",
        "labels": LABELS, "step_words": STEP_WORDS, "step_basis": {b: step_basis(b) for b in BILLS},
        "homes": "homes is homes added for every bill (HB 2186 and SB 1346: one ADU per lot; HB 2185: the building section 602(d) allows less the existing house); homes_gross is the HB 2185 building's homes including the existing house (equal to homes for the ADU bills)",
        "likely_built_municipal_rule": "each county's five-year added homes from the bill's run, shared among its municipality county parts in proportion to their Fits homes for the same bill and setting, draw by draw, so parts add to the county in every draw (" + SHARED_LABEL + ")",
        "reach": {"readings": base.reach["readings"], "law_source": base.reach["law_source"], "not_applied": base.reach["not_applied"]},
        "judgment": JUDGMENT, "flood": {c: base.flood[c] for c in sorted(base.flood)},
        "inputs": {"lot_base": {"file": str(base.l0_path.relative_to(ROOT)), "sha256": sha(base.l0_path)}, "group_d": base.reach["group_d"],
                   "flood": {"file": str(FLOOD.relative_to(ROOT)), "sha256": sha(FLOOD)}, "proxies": {"file": str(PROXY.relative_to(ROOT)), "sha256": sha(PROXY)}},
        "bias": "Fits runs high where steps rest on judgment or proxy: flood is a share of land, historic review and protected land are judgment ranges, deed restrictions outside associations are not estimated, sewer capacity is not modelled, and every municipality is treated as zoned. The HB 2185 sewer share is taken over the block groups section 602(d) reaches (denser, older places, more often sewered); before the funnel's review revision it was the whole county's, which overstated the no-sewer share and so understated Fits; the 1990 fit itself is uncalibrated, direction unknown",
    }
    meta["likely_built_above_fits"] = lb_above
    meta["likely_built_above_fits_lever_settings"] = lb_above_lever
    # freeze-5: the HB 2185 run's own county parts outside every 602(d) tier (its run file lists them) must be the
    # funnel's not-reached parts under the run reading, where Unlocked, Fits and Likely built are 0
    hb_run = json.loads((RUNS_DIR / "hb2185" / "run_42.json").read_text())
    run_out = set(((hb_run.get("excluded_places") or {}).get("reach_population") or {}).get("excluded_county_subdivisions_by_tier", {}).get("2", []))
    funnel_out = {p["geoid"] for p in base.parts if not rm[p["muni"]]["HB 2185"]["run"]["reached"]}
    meta["hb2185_run_parts_outside_602d"] = {"run": len(run_out), "funnel": len(funnel_out), "same": run_out == funnel_out,
                                             "only_in_run": sorted(run_out - funnel_out)[:20], "only_in_funnel": sorted(funnel_out - run_out)[:20]}
    psb = base.part_station_bins()
    meta["tod_blocks_dropped"] = base.tod_dropped_blocks()
    meta["tod_lot_bins"] = {"counties_with_station_area": len(psb), "fallback_to_urban_class": sum(1 for v in psb.values() if v["fallback"]), "min_blocks": TOD_MIN_BLOCKS}
    meta["runs_read"] = {"lot_base_and_hb2186": lot_run["run_id"], **{BILL_ID[b]: bill_runs[b] for b in BILLS}, "workspace_cites": {k: ws["runs"][k]["run_id"] for k in ("hb2186", "sb1346", "hb2185")}}
    (OUT_DIR / "funnel_geo_meta.json").write_text(json.dumps(meta, indent=1) + "\n")


def state_line(res: dict) -> dict:
    return {b: res["state"]["42"][b] for b in POLICIES}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--grid", action="store_true", help="also write outputs/funnel_geo/grid.json (state and county ranges at every GRID setting)")
    a = ap.parse_args()
    if not inputs_present():
        raise SystemExit("funnel_geo: inputs missing: make parta (blocks, proxies) and node parta/l0.ts --draws 5000 --out outputs/funnel_geo/l0_draws.json")
    base = Base()
    run = compute(base, OFFICIAL, "run", likely=likely_county_draws(base))
    alt = compute(base, OFFICIAL, "alternative")
    write_bundle(base, run, alt)
    print(BUNDLE.relative_to(ROOT), {lv: len(v) for lv, v in run.items()})
    if a.grid:
        grid = []
        for st in GRID:
            r = compute(base, st, "run", levels=("county", "state"))
            grid.append({"settings": {k: v for k, v in st.items() if k not in ("steps_off", "noise")}, "state": state_line(r),
                         "counties": {c: {b: {k: v for k, v in x.items() if k != "steps"} for b, x in r["county"][c].items()} for c in sorted(r["county"])}})
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUT_DIR / "grid.json").write_text(json.dumps({"draws": base.draws, "grid": grid}, indent=1) + "\n")
        print((OUT_DIR / "grid.json").relative_to(ROOT), len(grid), "settings")


if __name__ == "__main__":
    if os.environ.get("POLARS_MAX_THREADS") != "1":  # polars was imported before this module could set it: rerun with it
        import sys
        os.execve(sys.executable, [sys.executable, "-m", "pipeline.funnel_geo", *sys.argv[1:]], dict(os.environ, POLARS_MAX_THREADS="1"))
    main()
