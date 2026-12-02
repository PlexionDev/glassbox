"""F5 funnel, Unlocked and Fits by county, municipality, House and Senate district and state (D-391; the funnel plan,
section 1.5). Checks U1 to U5 and F1, written before any funnel result was computed.

U1  independent law reading: a second reading of each bill's reach for all 2,560 municipalities, written here from the
    statute text (bills/sources/*.txt) and the group D file only, never from the law package or model/src/exclusions.ts;
    it must agree with pipeline/parta/reach_muni.py on 100% of municipalities for each bill.
U2  sums: county parts add to municipalities, municipality parts to counties, counties to the state, House and Senate
    districts to the state, and each split municipality's district pieces to the municipality, in every draw.
U3  base unchanged: with every municipality reached, each county's parts add to the run's eligible lots draw by draw.
U4  reach zero where the law says so; districts wholly inside such municipalities show 0 and the label.
U5  range sanity: P10 <= P50 <= P90 and P90 <= the area's ACS detached homes plus their 90% margin.
F1  invariants: Fits <= Unlocked in every draw and area, every step share in [0, 1], the U2 sums for Fits, for every
    bill, county and lever setting in the grid; with the Part A step definitions unchanged (ADU bills, no flood,
    historic or protected step, local setbacks, no sampling noise on the municipal shares), Fits equals Part A L8 draw by
    draw.

The build checks need the git-ignored inputs (make parta's blocks and proxies, and the 5,000-draw lot base); without
them those tests skip. U1 needs only committed files and node.
"""

from __future__ import annotations

import csv
import json
import math
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GROUP_D = ROOT / "data/frozen/census_cousub_reach/cousub_reach_pa.csv"
BILLS = ("HB 2186", "SB 1346", "HB 2185")
SQM_PER_SQMI = 2589988.110336
TOL = 1e-6  # lots; sums are compared before rounding, so float summation order is the only difference


# --------------------------------------------------------------------------------------------- U1: independent reading


def _text(name: str) -> str:
    lines = (ROOT / "bills/sources" / name).read_text().splitlines()
    return " ".join(re.sub(r"^p\d+ l\d+: ", "", ln) for ln in lines)


def _definition(text: str, start: str) -> str:
    i = text.index(start)
    return text[i:i + 400]


def _independent_reach() -> dict[str, dict[str, int]]:
    """Homes per lot each bill allows in each municipality (0 = not reached; ADU bills 1), from statute text only."""
    hb2186, sb1346, hb2185, mpc = _text("HB2186_PN3373.txt"), _text("SB1346_PN1747.txt"), _text("HB2185_PN2841.txt"), _text("MPC_ACT247_P6.txt")
    # HB 2186 (Title 53): "Municipality." A city, borough, incorporated town, township, home rule ... : every city, any class.
    d2186 = _definition(hb2186, '"Municipality."')
    assert re.search(r'"Municipality\." A city, borough', d2186)
    # SB 1346 amends the MPC's section 107; the MPC's "Municipality," names only cities of the second class A or third class.
    assert "Municipalities Planning Code" in sb1346 and "Section 107" in sb1346
    dmpc = _definition(mpc, '"Municipality,"')
    assert re.search(r'"Municipality," any city of the second class A or third class, borough', dmpc)
    named = {"second class A", "third"}  # the only city classes the MPC names; first and second class are absent
    # HB 2185 (Title 53): "Municipality." A city, borough, incorporated town or township.
    d2185 = _definition(hb2185, '"Municipality."')
    assert re.search(r'"Municipality\." A city, borough, incorporated town or township', d2185)
    # HB 2185 section 602(d): clauses (1) to (3), each a building type, a population floor and a density.
    sec = hb2185[hb2185.index("(d) Applicability"):hb2185.index("§ 603.")]
    clauses = re.findall(r"\((\d)\) (Duplex housing[^.]*?) in a municipality with a population of at least ([\d,]+) residents.*?density that exceeds (\d+) residents per square mile", sec)
    assert len(clauses) == 3
    homes_of = {"Duplex": 2, "triplex": 3, "quadplex": 4}
    tiers = []
    for _, types, pop, dens in clauses:
        largest = max(h for w, h in homes_of.items() if w in types)
        tiers.append((largest, int(pop.replace(",", "")), int(dens)))
    # Whole municipalities from the group D file; the city class by name (Philadelphia is the Commonwealth's only city of
    # the first class, Pittsburgh its only city of the second class, Scranton the second class A).
    whole: dict[str, dict] = {}
    with GROUP_D.open() as f:
        for r in csv.DictReader(f):
            m = whole.setdefault(r["muni"], {"pop": 0, "land": 0, "name": r["name"]})
            m["pop"] += int(r["pop_2020"])
            m["land"] += int(r["aland_m2"])
    city_class = {"Philadelphia city": "first", "Pittsburgh city": "second", "Scranton city": "second class A"}
    out: dict[str, dict[str, int]] = {b: {} for b in BILLS}
    for muni, m in whole.items():
        cls = city_class.get(m["name"], "third" if m["name"].endswith(" city") else None)
        out["HB 2186"][muni] = 1
        out["SB 1346"][muni] = 1 if cls is None or cls in named else 0
        density = m["pop"] / (m["land"] / SQM_PER_SQMI)
        out["HB 2185"][muni] = max([h for h, p, dd in tiers if m["pop"] >= p or density > dd], default=0)
    assert len(whole) == 2560
    return out


needs_law = pytest.mark.skipif(not (ROOT / "outputs/law/reach/reach.json").exists(), reason="law reach output not built (make law-reach)")


@needs_law
def test_u1_independent_reading_agrees_on_every_municipality_for_each_bill():
    from pipeline.parta import reach_muni
    mine = _independent_reach()
    theirs = reach_muni.reach()
    for bill in BILLS:
        got = theirs["municipalities"]
        assert set(got) == set(mine[bill]), bill
        disagree = [m for m in mine[bill] if got[m][bill]["run"]["homes_per_lot"] != mine[bill][m]]
        assert disagree == [], f"{bill}: {len(disagree)} of 2,560 municipalities disagree: {disagree[:10]}"


@needs_law
def test_u1_counsel_readings_are_kept_beside_the_run_reading():
    from pipeline.parta import reach_muni
    r = reach_muni.reach()["municipalities"]
    for city in ("4260000", "4261000"):
        assert r[city]["SB 1346"]["run"]["reached"] is False and r[city]["SB 1346"]["alternative"]["reached"] is True
        assert r[city]["HB 2186"]["run"]["reached"] is True and r[city]["HB 2186"]["alternative"]["reached"] is False
        assert r[city]["HB 2185"]["run"]["reached"] is True and r[city]["HB 2185"]["alternative"]["reached"] is False
    same = [m for m in r if m not in ("4260000", "4261000") and any(r[m][b]["run"] != r[m][b]["alternative"] for b in BILLS)]
    assert same == []


# --------------------------------------------------------------------------------------------- build checks


def _inputs_present() -> bool:
    from pipeline import funnel_geo
    return funnel_geo.inputs_present() and (ROOT / "outputs/law/reach/reach.json").exists()


needs_inputs = pytest.mark.skipif(not _inputs_present(), reason="funnel inputs not built (make parta's blocks and proxies; the 5,000-draw lot base)")


class Collector:
    """Receives every area's draws (polars Series) from the build and records violations; keeps only running sums."""

    METRICS = ("u_lots", "u_homes", "f_lots", "f_homes")

    def __init__(self):
        self.v: dict[str, list] = defaultdict(list)
        self.county_from_parts = {}
        self.state_from = defaultdict(dict)
        self.district_from_pieces = {}
        self.areas = {}

    @staticmethod
    def add(acc: dict, key, metrics: dict):
        if key not in acc:
            acc[key] = {k: metrics[k].clone() for k in Collector.METRICS}
        else:
            for k in Collector.METRICS:
                acc[key][k] = acc[key][k] + metrics[k]

    @staticmethod
    def differ(a, b, tol: float = TOL) -> bool:
        return len(a) != len(b) or (a - b).abs().max() > tol

    def check_area(self, level: str, aid: str, bill: str, m: dict, acs: tuple[float, float] | None):
        u, f = m["u_lots"], m["f_lots"]
        if (f - u).max() > TOL:
            self.v["F1 fits above unlocked (lots)"].append((level, aid, bill))
        if (m["f_homes"] - m["u_homes"]).max() > TOL:
            self.v["F1 fits above unlocked (homes)"].append((level, aid, bill))
        if u.min() < -TOL or f.min() < -TOL:
            self.v["U5 negative"].append((level, aid, bill))
        p10, p50, p90 = (u.quantile(p, interpolation="linear") for p in (0.1, 0.5, 0.9))
        if not (p10 <= p50 <= p90):
            self.v["U5 order"].append((level, aid, bill))
        if acs is not None and p90 > acs[0] + acs[1] + 0.5:
            self.v["U5 above ACS plus margin"].append((level, aid, bill, round(p90), round(acs[0] + acs[1])))

    def __call__(self, ev: dict):
        kind, bill = ev["kind"], ev["bill"]
        if kind == "municipality":
            whole, parts = ev["whole"], ev["parts"]
            for k in self.METRICS:
                if self.differ(sum(p["metrics"][k] for p in parts.values()), whole[k]):
                    self.v["U2 parts to municipality"].append((ev["id"], bill, k))
            self.check_area("municipality", ev["id"], bill, whole, ev.get("acs"))
            if ev.get("not_reached") and whole["u_lots"].abs().max() > 0:
                self.v["U4 not reached but lots"].append((ev["id"], bill))
            for g, p in parts.items():
                self.add(self.county_from_parts, (bill, g[:5]), p["metrics"])
                for chamber, pieces in p.get("pieces", {}).items():
                    for k in self.METRICS:
                        if self.differ(sum(pc[k] for pc in pieces.values()), p["metrics"][k]):
                            self.v["U2 district pieces to municipality part"].append((g, bill, chamber, k))
                    for did, pc in pieces.items():
                        self.add(self.district_from_pieces, (bill, chamber, did), pc)
        else:
            self.check_area(kind, ev["id"], bill, ev["metrics"], ev.get("acs"))
            self.areas[(kind, ev["id"], bill)] = {k: ev["metrics"][k] for k in self.METRICS}
            if kind != "state":
                self.add(self.state_from[kind], bill, ev["metrics"])
            for name, sh in ev.get("shares", {}).items():
                if sh.min() < -1e-12 or sh.max() > 1 + 1e-12:
                    self.v["F1 step share outside [0, 1]"].append((kind, ev["id"], bill, name))
            if "not_reached" in ev and ev["not_reached"] != (ev["metrics"]["u_lots"].abs().max() == 0):
                self.v["U4 label"].append((kind, ev["id"], bill))

    def finish(self):
        for (bill, c), acc in self.county_from_parts.items():
            got = self.areas.get(("county", c, bill))
            if got is None:
                continue
            for k in self.METRICS:
                if self.differ(acc[k], got[k]):
                    self.v["U2 parts to county"].append((c, bill, k))
        for (bill, chamber, did), acc in self.district_from_pieces.items():
            got = self.areas.get((chamber, did, bill))
            for k in self.METRICS:
                if got is None or self.differ(acc[k], got[k]):
                    self.v["U2 pieces to district"].append((chamber, did, bill, k))
        for kind, by_bill in self.state_from.items():
            for bill, acc in by_bill.items():
                st = self.areas.get(("state", "42", bill))
                for k in self.METRICS:
                    if st is None or self.differ(acc[k], st[k], TOL * 100):
                        self.v[f"U2 {kind} to state"].append((bill, k))
        return self


def _u5c_bands(base) -> list[tuple[str, float, float, float]]:
    """Per county: the 10th and 90th percentiles of the base method's validated ratio to ACS detached homes, and the
    county's P50 lot base over ACS detached homes. Ordinary counties (national estimate or parcel count): exp(shift +
    sqrt(variance) z + w), Pennsylvania's E-119 pooled shift and variance and the class's within-state errors
    (validation/eligible_lots_validation.json, as parta/l0.ts and cli/run.ts read them); rowhouse-dominant and dense-core
    counties: the special-case factor's uniform range (assumptions/eligibility.yaml)."""
    import random

    import yaml
    val = json.loads((ROOT / "validation/eligible_lots_validation.json").read_text())["lot_count"]["state_pooling"]
    own = next((x for x in val["states"].values() if x["fips"] == "42"), None)
    shift = own["shift"] if own else 0.0
    var = own["variance"] if own else val["between_state_variance"]
    within = defaultdict(list)
    for e in val["within_errors"]:
        within[e["class"]].append(e["error"])
    rnd = random.Random(20261110)
    band = {}
    for cls, ws in within.items():
        xs = sorted(math.exp(shift + math.sqrt(var) * rnd.gauss(0, 1) + rnd.choice(ws)) for _ in range(100_000))
        band[cls] = (xs[int(0.1 * len(xs))], xs[int(0.9 * len(xs))])
    elig = yaml.safe_load((ROOT / "assumptions/eligibility.yaml").read_text())
    sp = next(q for q in elig["parameters"] if q["id"] == "eligible_special_case_factor")["distribution"]
    out = []
    for c, v in sorted(base.l0["counties"].items()):
        s = sorted(v["l0"])
        h = (len(s) - 1) * 0.5
        p50 = s[math.floor(h)] + (h - math.floor(h)) * (s[min(math.floor(h) + 1, len(s) - 1)] - s[math.floor(h)])
        lo, hi = ((sp["min"] + 0.1 * (sp["max"] - sp["min"]), sp["min"] + 0.9 * (sp["max"] - sp["min"])) if "rowhouse" in v["basis"] else band[v["density_class"]])
        out.append((c, lo, hi, p50 / v["acs_detached"]))
    return out


def _run_all_checks() -> dict[str, list]:
    """Every build check, in one process; returns violations by check (empty lists pass)."""
    from pipeline import funnel_geo
    from pipeline.parta import funnel as parta
    v: dict[str, list] = defaultdict(list)
    base = funnel_geo.Base()
    likely = funnel_geo.likely_county_draws(base) if (funnel_geo.RUNS_DIR / "hb2186/ledger/typical.json").exists() else None
    # the lot base per area: every municipality reached (lots do not depend on the bill there)
    lot_base: dict = {}

    def base_hook(ev):
        if ev["bill"] == "HB 2186":
            lot_base[(ev["kind"], ev["id"])] = (ev["whole"] if ev["kind"] == "municipality" else ev["metrics"])["u_lots"]
    funnel_geo.compute(base, funnel_geo.OFFICIAL, reading="all", on_area=base_hook)
    # official settings, both readings (U2, U4, U5, F1) and the municipal likely-built rule
    for reading in ("run", "alternative"):
        col = Collector()
        lb_sum: dict = {}

        def hook(ev, col=col, lb_sum=lb_sum, reading=reading):
            col(ev)
            u = (ev["whole"] if ev["kind"] == "municipality" else ev["metrics"])["u_lots"]
            lb = lot_base.get((ev["kind"], ev["id"]))
            if lb is None or (u - lb).max() > TOL:
                v[f"U5b Unlocked above the lot base [{reading}]"].append(f"{ev['kind']} {ev['id']} {ev['bill']}")
            if ev["kind"] == "municipality" and "likely_built" in ev["whole"]:
                k = (ev["bill"], ev["id"][:5])
                lb_sum[k] = ev["whole"]["likely_built"] if k not in lb_sum else lb_sum[k] + ev["whole"]["likely_built"]
        funnel_geo.compute(base, funnel_geo.OFFICIAL, reading=reading, on_area=hook, likely=likely if reading == "run" else None)
        col.finish()
        for k, x in col.v.items():
            v[f"{k} [{reading}]"] += [str(t) for t in x]
        if reading == "run":
            philly = [d for d, cs in base.district_munis("house").items() if set(cs) == {"4260000"}]
            if not philly:
                v["U4 no House district wholly inside Philadelphia"].append("none")
            for d in philly:
                if col.areas[("house", d, "SB 1346")]["u_lots"].abs().max() != 0:
                    v["U4 Philadelphia district not zero"].append(d)
            if likely is not None:
                for bill, by_c in likely.items():
                    for c, lb in by_c.items():
                        got = lb_sum.get((bill, c))
                        a_ = col.areas[("county", c, bill)]
                        fadd_ = a_["f_homes"] - a_["f_lots"] if bill in ("HB 2185", "middle", "tod") else a_["f_homes"]
                        capped = lb.zip_with(lb <= fadd_, fadd_)  # B5: parts share the county's capped figure
                        if got is None or Collector.differ(got, capped, 1e-6):
                            v["likely built shared parts to county"].append(f"{bill} {c}")
                    # Likely built <= Fits added homes in every draw (counties: the run's county draws; municipality
                    # parts take shares of them, so they hold where their county holds)
                    for c, lb in by_c.items():
                        a = col.areas[("county", c, bill)]
                        fadd = a["f_homes"] - a["f_lots"] if bill == "HB 2185" else a["f_homes"]
                        if (lb - fadd).max() > TOL:  # the run's own figure; the shown one is capped (B5)
                            v["LB likely built above Fits added (county draws)"].append(f"county {c} {bill.replace(' ', '').lower()} in {int(((lb - fadd) > TOL).sum())} draws")
    # U5c: each county's P50 lot base within the base method's own validated error band around ACS detached homes
    for c, lo, hi, ratio in _u5c_bands(base):
        if not (lo <= ratio <= hi):
            v["U5c county P50 outside the method band"].append(f"{c} {ratio:.3f} not in [{lo:.3f}, {hi:.3f}]")
    # U3: every municipality reached, county parts add to the run's eligible lots draw by draw
    col = Collector()
    funnel_geo.compute(base, funnel_geo.OFFICIAL, reading="all", on_area=col, levels=("municipality", "county"))
    col.finish()
    el = base.eligible_lots()
    run_file = funnel_geo.RUNS_DIR / "hb2186/run_42.json"
    if run_file.exists():  # U3 also against the run file's own P10, P50, P90 (model/src/stats.ts range, rounded)
        trio = {c["geoid"]: c["eligible_lots"] for c in json.loads(run_file.read_text())["eligible_lots"]["counties"]}
        for c, draws in el.items():
            s_ = sorted(draws)
            q = [s_[math.floor((len(s_) - 1) * p)] + ((len(s_) - 1) * p - math.floor((len(s_) - 1) * p)) * (s_[min(math.floor((len(s_) - 1) * p) + 1, len(s_) - 1)] - s_[math.floor((len(s_) - 1) * p)]) for p in (0.1, 0.5, 0.9)]
            # parta/l0.ts stores each draw rounded to a whole lot, so a quantile may differ from the run's by at most 1
            if any(abs(x - trio[c][k]) > 1 for x, k in zip(q, ("p10", "p50", "p90"))):
                v["U3 lot base differs from the run file's trio"].append(c)
    else:
        v["U3 run file missing"].append(str(run_file))
    if len(el) != 67:
        v["U3 counties"].append(str(len(el)))
    for c, draws in el.items():
        for bill in BILLS:
            got = col.county_from_parts[(bill, c)]["u_lots"].to_list()
            if any(round(a) != round(b) or abs(a - b) > TOL for a, b in zip(got, draws)):
                v["U3 base changed"].append(f"{c} {bill}")
    # B1 to B4 (D-391, benchmarks; written before any benchmark result): the missing-middle and TOD funnels
    col = Collector()
    funnel_geo.compute(base, funnel_geo.OFFICIAL, reading="run", on_area=col, levels=("municipality", "county", "state"), likely=likely)
    col.finish()
    for k, x in col.v.items():
        if k.startswith("U5 above ACS"):  # U5 as written is retired (recorded as a strict xfail above), not a benchmark check
            continue
        if any(b in str(t) for t in x for b in ("middle", "tod")):
            v[f"B {k}"] += [str(t) for t in x if "middle" in str(t) or "tod" in str(t)][:5]
    for c, draws in el.items():
        mid = col.county_from_parts[("middle", c)]["u_lots"]
        expect = base.eligible_lots_series(c) * base.sf_only(c)
        if Collector.differ(mid, expect, 1e-6 * max(1.0, float(expect.max()))):
            v["B2 middle Unlocked lots differ from the lot base x the single-family-only share"].append(c)
        tod = col.county_from_parts[("tod", c)]["u_lots"]
        if (tod - base.eligible_lots_series(c)).max() > TOL:
            v["B3 TOD Unlocked lots above the lot base"].append(c)
    tod_share = base.tod()
    # D-447: the published Pennsylvania run's own station-area homes (865,140 before the NTD rail stops; 845,896 after)
    run_homes = next(x for x in json.loads((ROOT / "docs/generated/runs/pa.json").read_text())["scenarios"]
                     if x["scenario"] == "tod_benchmark")["station_area_homes"]
    if round(sum(tod_share["county_homes"].values())) != run_homes or abs(sum(tod_share["tract_homes"][t] * x for t, x in tod_share["share"].items()) - sum(tod_share["county_homes"].values())) > 1e-6:
        v["B1 station-area homes differ from the run's"].append("total")
    for c, x in tod_share["county_homes"].items():
        mine = sum(tod_share["tract_homes"][t] * sh for t, sh in tod_share["share"].items() if t.startswith(c))
        if abs(mine - x) > 1e-6:
            v["B1 station-area homes differ from the run's by county"].append(c)
    zero_tod = [g for g, sh in base.part_station_share().items() if sh == 0]
    for g in zero_tod[:200]:
        r = json.loads((ROOT / f"app/public/bundles/pa/funnel_geo/municipality/{g}.json").read_text())["bills"].get("tod") if (ROOT / f"app/public/bundles/pa/funnel_geo/municipality/{g}.json").exists() else None
        if r is not None and (r["settings"]["official"]["reach"] != "not_reached" or r["settings"]["official"]["unlocked"]["lots"]["p90"] != 0):
            v["B3 a municipality part outside every station area shows TOD lots"].append(g)
    if likely is not None and "middle" in likely:
        for c, lb in likely["middle"].items():
            a = col.areas[("county", c, "middle")]
            if (lb - (a["f_homes"] - a["f_lots"])).max() > TOL:
                v["B4 middle likely built above Fits added (county draws)"].append(c)
    # F1 over the grid (counties and state); HB 2185 Fits homes must move with max_stories, never down as it rises
    stories: dict = {}
    for settings in funnel_geo.GRID:
        col = Collector()
        funnel_geo.compute(base, settings, reading="run", on_area=col, levels=("county", "state"))
        if settings["setbacks"] == funnel_geo.OFFICIAL["setbacks"] and settings["adu_per_lot"] == 1:
            stories[settings["max_stories"]] = {b: col.areas[("state", "42", b)]["f_homes"].median() for b in BILLS + ("middle",)}
        for k, x in col.v.items():
            if k.startswith("F1"):
                v[f"{k} [grid]"] += [f"{settings} {t}" for t in x[:3]]
    if 3 not in stories:  # the official setting itself
        col = Collector()
        funnel_geo.compute(base, funnel_geo.OFFICIAL, reading="run", on_area=col, levels=("state",))
        stories[3] = {b: col.areas[("state", "42", b)]["f_homes"].median() for b in BILLS + ("middle",)}
    ks = sorted(stories)
    if ks != [1, 2, 3, 4] or any(stories[a]["HB 2185"] > stories[b]["HB 2185"] for a, b in zip(ks, ks[1:])) or stories[1]["HB 2185"] == stories[4]["HB 2185"]:
        v["F1 HB 2185 Fits homes do not rise with max_stories"].append(str({k: round(x["HB 2185"]) for k, x in stories.items()}))
    if any(stories[a]["middle"] > stories[b]["middle"] for a, b in zip(ks, ks[1:])) or stories[1]["middle"] == stories[4]["middle"]:
        v["F1 middle Fits homes do not rise with max_stories"].append(str({k: round(x["middle"]) for k, x in stories.items()}))
    if len({round(x["HB 2186"]) for x in stories.values()}) != 1:
        v["F1 ADU Fits homes move with max_stories"].append(str({k: round(x["HB 2186"]) for k, x in stories.items()}))
    # F1: Part A L8 where the step definitions are unchanged
    col = Collector()
    funnel_geo.compute(base, funnel_geo.PART_A_EQUIVALENT, reading="run", on_area=col, levels=("county",))
    inp = base.parta
    central = {"n0": inp.jv["n0"]["central"], "room_min_acres": "central", "omega7": inp.jv["omega7"]["central"], "r_t_adu": None, "r_t_2_6": None}
    for c in sorted(inp.l0["counties"]):
        for bill in ("HB 2186", "SB 1346"):
            l8 = parta.county_funnel(inp, c, bill, central)["L"][8]
            got = col.areas[("county", c, bill)]["f_lots"].to_list()
            if any(abs(a - b) > 1e-6 * max(1.0, abs(b)) for a, b in zip(got, l8)):
                v["F1 differs from Part A L8"].append(f"{c} {bill}")
    # F1: g = 1 at central values and at the official setting
    lf = base.lotfit()
    for cls in ("rural", "suburban", "urban"):
        if lf["g_central"][cls] != 1 or any(x != 1 for x in lf["g"][cls]["local rules"]):
            v["F1 setback factor"].append(cls)
    v["_ran"] = []
    return dict(v)


@pytest.fixture(scope="module")
def checks() -> dict[str, list]:
    """Runs _run_all_checks in a fresh process with one polars thread (small-series operations run several times
    faster that way, and other test modules have already imported polars here)."""
    env = dict(os.environ, POLARS_MAX_THREADS="1", PYTHONPATH=str(ROOT))
    res = subprocess.run([sys.executable, __file__], capture_output=True, text=True, env=env, cwd=ROOT)
    assert res.returncode == 0, res.stderr[-3000:]
    line = next(ln for ln in res.stdout.splitlines() if ln.startswith("CHECKS"))
    return json.loads(line[len("CHECKS"):])


def _bad(checks: dict, prefix: str) -> dict:
    assert "_ran" in checks
    return {k: (len(x), x[:5]) for k, x in checks.items() if k.startswith(prefix) and x}


@needs_inputs
def test_u2_sums_exact_in_every_draw(checks):
    assert _bad(checks, "U2") == {}


@needs_inputs
def test_u3_every_municipality_reached_gives_the_runs_eligible_lots_draw_by_draw(checks):
    assert _bad(checks, "U3") == {}


@needs_inputs
def test_u4_not_reached_is_zero_and_labelled(checks):
    assert _bad(checks, "U4") == {}


@needs_inputs
@pytest.mark.xfail(strict=True, reason="U5 as written, kept on the record (D-391): it failed (P90 above ACS detached homes plus their 90% margin in 58 of 67 counties for HB 2186) because it compared the lot base's method-error range with ACS's sampling margin; replaced by U5a to U5c (coordinator ruling)")
def test_u5_as_written_within_acs_plus_margin(checks):
    assert _bad(checks, "U5 above ACS") == {}


@needs_inputs
def test_u5a_ranges_ordered_construction_check(checks):
    """Construction check (fails only on a code error); no upper-bound range check gates (D-391)."""
    assert _bad(checks, "U5 order") == {} and _bad(checks, "U5 negative") == {}


@needs_inputs
def test_u5b_unlocked_never_above_the_lot_base_construction_check(checks):
    """Construction check (fails only on a code error): the law-only count is drawn from the lot base."""
    assert _bad(checks, "U5b") == {}


@needs_inputs
def test_u5c_county_median_within_the_base_methods_validated_band(checks):
    """Reported, not gating (coordinator ruling, D-391): for national-estimate counties U5c restates the model's own
    distribution; for parcel-count counties it tests the ACS method against measured counts, not the funnel. Its
    result as first run: 2 of the 4 parcel-count counties outside the band (Bedford below, Cumberland above). The funnel's own checks are U5a and U5b."""
    assert "_ran" in checks
    outside = checks.get("U5c county P50 outside the method band", [])
    print(f"U5c (reported, not gating): {len(outside)} of 67 counties outside the band: {outside}")


@needs_inputs
def test_f1_invariants_sums_and_part_a_equality_at_every_setting(checks):
    assert _bad(checks, "F1") == {}


@needs_inputs
def test_municipal_likely_built_parts_add_to_the_county_in_every_draw(checks):
    assert _bad(checks, "likely built") == {}


if __name__ == "__main__":  # the checks fixture runs this file in its own process
    print("CHECKS" + json.dumps(_run_all_checks()))


@needs_inputs
def test_likely_built_not_above_fits_added_except_the_labelled_hb2185_areas(checks):
    """Likely built <= Fits added homes in every county draw (bills and missing middle). Since freeze-5 (D-406) the HB 2185
    run uses the bill's section 602(d) reach, so no HB 2185 area is above Fits; the TOD benchmark's county draws are in
    the run's dump, and its counties above Fits in some draws are labelled (the benchmark builds on all station-area
    homes, row houses and apartments included)."""
    bad = checks.get("LB likely built above Fits added (county draws)", [])
    print(f"Likely built above Fits added: {bad}")
    assert all(" tod " in f" {x} " for x in bad), bad
    meta = json.loads((ROOT / "outputs/funnel_geo/funnel_geo_meta.json").read_text())
    for x in meta["likely_built_above_fits"]:
        kind, aid, bill = x.split()
        doc = json.loads((ROOT / f"app/public/bundles/pa/funnel_geo/{kind}/{aid}.json").read_text())
        src = doc["bills"][bill]["settings"]["official"]["likely_built"]["source"]
        assert "capped at the homes that fit" in src or "capped at the homes that fit, draw by draw" in src
        assert bill != "hb2185", x
        if bill == "tod":
            assert "the TOD benchmark adds homes over all station-area homes" in src


def test_bundle_likely_built_basis_strings_are_pinned():
    """The app schema's enum (f5/build): municipalities shared_from_county_by_fits, every other area run."""
    d = ROOT / "app/public/bundles/pa/funnel_geo"
    if not (d / "index.json").exists():
        pytest.skip("bundle not built")
    seen = set()
    for kind in ("state", "county", "house", "senate", "municipality"):
        want = "shared_from_county_by_fits" if kind == "municipality" else "run"
        for f in sorted((d / kind).glob("*.json")):
            for bill in json.loads(f.read_text())["bills"].values():
                for blk in bill["settings"].values():
                    assert blk["likely_built"]["basis"] == want, (kind, f.name)
                    seen.add(blk["likely_built"]["basis"])
    assert seen == {"run", "shared_from_county_by_fits"}


def test_adu_width_does_not_move_county_medians():
    """D-391 (coordinator ruling): the ADU range width widens each county's Fits around its own median, so every
    county's Fits P50 equals the unwidened bundle's (d237d041); the state's P50 is a sum of widened counties and moves
    by under 1%."""
    import subprocess
    d = ROOT / "app/public/bundles/pa/funnel_geo"
    if not (d / "index.json").exists():
        pytest.skip("bundle not built")
    old = lambda p: json.loads(subprocess.run(["git", "-C", str(ROOT), "show", f"d237d0417d044c8d7c866bed683b150d0f707664:app/public/bundles/pa/funnel_geo/{p}"],
                                              capture_output=True, text=True, check=True).stdout)
    for f in sorted((d / "county").glob("*.json")):
        new, before = json.loads(f.read_text()), old(f"county/{f.name}")
        for b in ("hb2186", "sb1346", "hb2185"):
            for key in ("lots", "homes"):
                # D-406: the funnel reads the run's unrounded eligible lots (the run's eligibility dump), so a county
                # median can differ from the rounded-lot bundle by one lot; any larger move fails
                assert abs(new["bills"][b]["settings"]["official"]["fits"][key]["p50"] - before["bills"][b]["settings"]["official"]["fits"][key]["p50"]) <= 1, (f.name, b, key)
    new, before = json.loads((d / "state/42.json").read_text()), old("state/42.json")
    for b in ("hb2186", "sb1346"):
        a, c = new["bills"][b]["settings"]["official"]["fits"]["lots"], before["bills"][b]["settings"]["official"]["fits"]["lots"]
        assert abs(a["p50"] - c["p50"]) <= 0.01 * c["p50"] and a["p10"] < c["p10"] and a["p90"] > c["p90"]



@needs_inputs
def test_benchmark_funnels_middle_and_tod(checks):
    """B1 station-area homes equal the run's (its station_area_homes, 845,896 since D-447; county by county); B2 missing-middle Unlocked lots = the lot base
    x the single-family-only share in every draw; B3 TOD Unlocked lots never above the lot base, and 0 with the label
    outside every station area; B4 missing-middle Likely built <= Fits added homes in every county draw; and U2, F1 for
    both (collected with the bills)."""
    assert _bad(checks, "B") == {}



def test_b5_likely_built_never_above_fits_added_in_any_area():
    """B5 (D-391, written before the new results): in every area and bill, the shown Likely built is at or below Fits
    added homes at P10, P50 and P90 (draw-level for counties and parts is checked in the run checks); where the run's
    figure was above, the source gives the uncapped run figure."""
    d = ROOT / "app/public/bundles/pa/funnel_geo"
    if not (d / "index.json").exists():
        pytest.skip("bundle not built")
    bad = []
    for kind in ("state", "county", "house", "senate", "municipality"):
        for f in sorted((d / kind).glob("*.json")):
            for b, x in json.loads(f.read_text())["bills"].items():
                blk = x["settings"]["official"]
                lb, fit = blk["likely_built"]["homes"], blk["fits"]["homes"]
                if any(lb[q] > fit[q] for q in ("p10", "p50", "p90")):
                    bad.append(f"{kind}/{f.name} {b}")
    assert bad == []



@needs_inputs
@pytest.mark.xfail(strict=True, reason="B6 failed as first run (D-391): 187 of 228 TOD areas above the bound (state 26.4 homes per lot against 15 on the median station lot); recorded, not tuned; awaiting the coordinator's ruling")
def test_b6_tod_homes_per_lot_within_the_median_station_lot():
    """B6 (D-391, written before computing): in every area TOD reaches, Fits homes per lot at P50 is at most the 4-story
    homes on that area's median station lot (>= 0.115 acre), central values, mid-rise cap."""
    from pipeline import funnel_geo
    base = funnel_geo.Base()
    med = base.tod_median_station_lot()  # {(kind, id): sqft}
    d = ROOT / "app/public/bundles/pa/funnel_geo"
    bad, n = [], 0
    for (kind, aid), sqft in med.items():
        f = d / kind / f"{aid}.json"
        blk = json.loads(f.read_text())["bills"]["tod"]["settings"]["official"]
        lots, homes = blk["fits"]["lots"]["p50"], blk["fits"]["homes_gross"]["p50"]
        if lots <= 0:
            continue
        n += 1
        bound = funnel_geo.homes_on_lot_central(sqft)
        if homes / lots > bound + 1e-9:
            bad.append(f"{kind} {aid}: {homes / lots:.1f} > {bound}")
    print(f"B6: {len(bad)} of {n} TOD areas above the median-station-lot bound")
    assert n > 0 and bad == []



@needs_inputs
def test_b6b_tod_median_homes_per_lot_within_the_median_station_lot():
    """B6b (D-391; restated after B6 failed, because B6 compared a mean to a median lot): in every TOD area the
    median Fits homes per lot over its station lots of at least 0.115 acre is at most the 4-story homes on the area's
    median station lot; the mean (Fits homes over Fits lots at P50) is printed beside it."""
    from pipeline import funnel_geo
    base = funnel_geo.Base()
    med_lot = base.tod_median_station_lot()
    med_homes = base.tod_median_homes_per_lot()
    d = ROOT / "app/public/bundles/pa/funnel_geo"
    bad, n, rows = [], 0, []
    for key, sqft in med_lot.items():
        kind, aid = key
        blk = json.loads((d / kind / f"{aid}.json").read_text())["bills"]["tod"]["settings"]["official"]
        lots = blk["fits"]["lots"]["p50"]
        if lots <= 0:
            continue
        n += 1
        bound = funnel_geo.homes_on_lot_central(sqft)
        mean = blk["fits"]["homes_gross"]["p50"] / lots
        rows.append((kind, aid, med_homes[key], bound, round(mean, 1)))
        if med_homes[key] > bound:
            bad.append(f"{kind} {aid}: median {med_homes[key]} > {bound}")
    st = next(r for r in rows if r[0] == "state")
    print(f"B6b: {len(bad)} of {n} TOD areas fail; state median {st[2]}, bound {st[3]}, mean {st[4]}")
    assert n > 0 and bad == []
