"""Judge sweep (D-236): every state × every benchmark scenario, bill and lever; flag blank, not-estimated, limited and
implausible outputs. Diagnosis only: nothing here changes the model, its assumptions or goldens.

What:   `run`   drives the documented CLI (`node cli/run.ts --state <fips> --live --sensitivity skip ...`) for the 50
                states and DC: per state, up to six runs that between them carry every variant of the six P1 lever flags
                at full depth (run c0 also carries the five benchmarks, the fee companion and the all-types ADU headline),
                plus the four encoded Pennsylvania bills from their overlay commands (bills/definitions/*.json). Runs go
                to outputs/sweep/runs/<key>/run_<fips>.json (git-ignored); outputs/sweep/manifest.json records each
                run's command, exit status and seconds, and the wall time.
        `judge` reads those runs and the rules fixed before any result was read (validation/sweep/judge_rules.json,
                committed first) and writes validation/sweep/judge_sweep.json and docs/JUDGE-SWEEP.md (every number in
                the Markdown is an R14 anchor into the JSON).
Why:    Paul (2026-10-20): "run a 'judge sweep' ... list every output that is blank, 'not estimated,' 'limited,' or
        implausible".
Inputs: outputs/sweep/runs/**; data/processed/permits_county_annual.parquet (2000-2025) and the 1990-1999 rows of
        data/asof/ca_adu_2017/permits_county_annual.parquet (Census BPS by structure size; sealed county-years dropped,
        pipeline/sealed.py); levers/*.yaml (evidence grades, status); bills/definitions/*.json.
No-inspection states (D-157): their runs are made and checked, but only pass/fail per check is stored or printed; no
        value, ratio or reason text from their runs leaves this module. Cross-state rules list only unmasked values.
Usage:  uv run python tools/judge_sweep.py run [--jobs 3] [--only 42,33]
        uv run python tools/judge_sweep.py judge
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shlex
import subprocess
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.no_inspection import is_masked  # noqa: E402

RUNS = ROOT / "outputs/sweep/runs"
MANIFEST = ROOT / "outputs/sweep/manifest.json"
RULES = ROOT / "validation/sweep/judge_rules.json"
OUT_JSON = ROOT / "validation/sweep/judge_sweep.json"
OUT_MD = ROOT / "docs/JUDGE-SWEEP.md"

STATES = ["01", "02", "04", "05", "06", "08", "09", "10", "11", "12", "13", "15", "16", "17", "18", "19", "20", "21", "22", "23",
          "24", "25", "26", "27", "28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "38", "39", "40", "41", "42", "44",
          "45", "46", "47", "48", "49", "50", "51", "53", "54", "55", "56"]
ABBR = {"01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE", "11": "DC", "12": "FL",
        "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN", "19": "IA", "20": "KS", "21": "KY", "22": "LA", "23": "ME",
        "24": "MD", "25": "MA", "26": "MI", "27": "MN", "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH",
        "34": "NJ", "35": "NM", "36": "NY", "37": "NC", "38": "ND", "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI",
        "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA", "54": "WV", "55": "WI",
        "56": "WY"}

# The six P1 lever flags of cli/run.ts and their variants (model/src: COMMERCIAL_VARIANTS, LOT_SIZE_CAP_VARIANTS,
# APPROVAL_CLOCK_VARIANTS, SINGLE_STAIR_VARIANTS, MANUFACTURED_VARIANTS, OFFICE_CONVERSION_VARIANTS); first = primary.
LEVERS = {
    "commercial_by_right_scenario": ("--commercial-by-right", ["fl", "sb6"]),  # D-444: tx withdrawn
    "lot_size_cap_scenario": ("--lot-size-cap", ["me_ld1829", "ks_sb418"]),  # D-444: tx_sb15, id_s1352 withdrawn
    "approval_clock_scenario": ("--approval-clock", ["wy_hb2", "az_sb1353", "ks_sb418", "ga_sb447", "pa_sb1346"]),
    "single_stair_scenario": ("--single-stair", ["mt_sb213", "nh_sb282", "co_hb1273", "tn_sb2834"]),  # D-444: tx_sb2835, id_h706 withdrawn
    "manufactured_housing_scenario": ("--manufactured", ["road301", "va_hb655", "ut_sb168"]),  # D-444: id_h800 withdrawn
    "office_conversion_scenario": ("--office-conversion", ["market", "cap_pdcp", "budget_pdcp", "full_gap"]),
}
CYCLES = max(len(v) for _, v in LEVERS.values())
BILLS = ["hb2155", "hb2185", "hb2186", "sb1346"]


def lever_variants(block: str, st: str) -> list[str]:
    flag, variants = LEVERS[block]
    if block == "approval_clock_scenario" and st == "42":
        return [v for v in variants if v != "pa_sb1346"]  # Pennsylvania's SB 1346 clause runs inside the sb1346 bill run
    if block == "office_conversion_scenario" and st != "42":
        return ["cap_pdcp"]  # Pennsylvania only; elsewhere one run to record the "not estimated" block
    return variants


def run_specs(states: list[str]) -> list[dict]:
    specs = []
    for st in states:
        for i in range(CYCLES):
            flags: list[str] = []
            for block, (flag, _) in LEVERS.items():
                vs = lever_variants(block, st)
                if i < len(vs):
                    flags += [flag, vs[i]]
            if i == 0:
                flags += ["--adu-headline", "all_types"]
            if flags:
                specs.append({"key": f"{st}_c{i}", "state": st, "flags": flags, "kind": "cycle", "cycle": i})
    if "42" in states:
        for b in BILLS:
            words = shlex.split(json.loads((ROOT / f"bills/definitions/{b}.json").read_text())["overlay"]["command"])
            args = words[2:]
            st = args[args.index("--state") + 1]
            flags = [a for j, a in enumerate(args) if not (a == "--state" or (j > 0 and args[j - 1] == "--state"))]
            specs.append({"key": f"bill_{b}", "state": st, "flags": flags, "kind": "bill", "bill": b})
    return specs


# Refusals by design (a variant's statute scope) versus errors the CLI raises on a lever flag (a data gap): the first is
# "not estimated", the second a failed output (reviewer finding, D-236 amendment 5).
DESIGN_REFUSAL = re.compile(r"covered cities are not listed|already in force in this state's baseline history")
REFUSAL = re.compile(r"--(commercial-by-right|lot-size-cap|approval-clock|single-stair|manufactured|office-conversion|adu-headline)\b[^\n]*")


def run_one(spec: dict) -> dict:
    """One run; a lever flag the CLI refuses for this state is recorded as a refusal and the run is repeated without
    it, so the other outputs of the run are still made."""
    out = RUNS / spec["key"]
    out.mkdir(parents=True, exist_ok=True)
    flags, refusals, seconds = list(spec["flags"]), [], 0.0
    masked = is_masked(spec["state"])
    while True:
        cmd = ["node", "cli/run.ts", "--state", spec["state"], "--live", "--sensitivity", "skip", *flags,
               "--out-dir", str(out.relative_to(ROOT))]
        t0 = time.monotonic()
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        seconds += time.monotonic() - t0
        if p.returncode == 0:
            break
        m = REFUSAL.search(p.stderr or "")
        flag = f"--{m.group(1)}" if m else None
        if flag is None or flag not in flags or spec["kind"] == "bill":
            break
        i = flags.index(flag)
        refusals.append({"flag": flag, "variant": flags[i + 1], "kind": "design" if DESIGN_REFUSAL.search(m.group(0)) else "error",
                         # A masked state's message could quote a value: keep only that it was refused.
                         "message": "refused (masked state: no text kept)" if masked else m.group(0)[:300]})
        del flags[i:i + 2]
        if not flags and spec.get("cycle", 0) != 0:
            p = None
            break
    row = {**spec, "flags_run": flags, "refusals": refusals, "command": " ".join(cmd) if p is not None else None,
           "ok": p is not None and p.returncode == 0, "seconds": round(seconds, 1)}
    if p is None:
        row["ok"] = True
        row["empty"] = "every flag of this cycle was refused for this state; no run"
    elif p.returncode != 0:
        row["error"] = "run failed (masked state: no text kept)" if masked else \
            ((p.stderr or p.stdout).strip().splitlines() or ["no output"])[-1][:300]
    return row


def cmd_run(args) -> int:
    states = args.only.split(",") if args.only else STATES
    specs = run_specs(states)
    t0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(run_one, specs))
    wall = round(time.monotonic() - t0, 1)
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps({"jobs": args.jobs, "wall_seconds": wall, "runs": len(rows),
                                    "failed": sum(not r["ok"] for r in rows), "rows": rows}, indent=1) + "\n")
    print(f"{len(rows)} runs, {sum(not r['ok'] for r in rows)} failed, wall {wall} s -> {MANIFEST.relative_to(ROOT)}")
    return 0


# --------------------------------------------------------------------------------------------------------------- judge

CAUSES = ROOT / "validation/sweep/judge_causes.json"
# Implementation choices made after the rules commit (ef62e88), several after results and the independent review; each is
# disclosed in the report and in D-236. None changes a band.
AMENDMENTS = [
    "A1: an output absent from a run is medium (a present output with a blank headline stays high).",
    "A1: a missing baseline for an ADU or missing-middle output is flagged blank (D1/D2 cannot be checked).",
    "A4: a district blank that the run marks reached: false is low (blank by design); unmarked blanks stay high.",
    "A5: high when a null sits under a headline field (five_year_total, five_year, by_year), as the rule's 'low unless' implies.",
    "C1: applied only to outputs that were estimated; a refused or not-estimated output has no grade to flag.",
    "D6: not applied to the context lines (vacant homes returned, homes released by older owners), which are not scenario increments.",
    "D8: masked states (D-157) are left out of both parts, because equality with other states would reveal their value; they "
    "have no D8 pass/fail. D8(b) needs at least 5 states.",
    "CLI refusals: a variant's statute scope (tx_sb15 outside Texas; id_h800, ut_sb168 in their own states) is not estimated "
    "(B1); an error raised on a lever flag (commercial land by right on a pseudo-county without ACS) is a failed output (E1).",
    "Run-level A5, D4, D7 (2040) and D9 (napkin) record pass only when the field was read; missing is 'not checked'.",
    "Issue severity and high counts are computed from unmasked states only.",
]
BENCH = ["adu_benchmark", "missing_middle_benchmark", "parking_benchmark", "tod_benchmark", "fee_benchmark",
         "fee_companion_documented_fees"]
SEV = {"high": 0, "medium": 1, "low": 2}
CATEGORY_SEVERITY = {"run_failed": "high", "not_estimated": "low", "limited": "low"}
FIN = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)  # noqa: E731


def rng_ok(r) -> bool:
    return isinstance(r, dict) and all(FIN(r.get(k)) for k in ("p10", "p50", "p90"))


def load_json(p: Path):
    try:
        return json.loads(p.read_text()) if p.is_file() else None
    except json.JSONDecodeError:
        return None


def hist_shares() -> dict[str, dict]:
    """Per state: share of permitted units in 2-4 unit buildings and in 1-unit buildings, BPS 1990-2025, sealed
    county-years dropped (pipeline/sealed.py)."""
    import polars as pl

    from pipeline.sealed import drop_sealed, read_county_permits
    cols = ["year", "state_fips", "geoid", "units_1", "units_2", "units_34", "units_total"]
    new = read_county_permits(columns=cols)
    old = drop_sealed(pl.read_parquet(ROOT / "data/asof/ca_adu_2017/permits_county_annual.parquet", columns=cols)
                      .filter(pl.col("year") < 2000))
    cast = [pl.col("year").cast(pl.Int64)] + [pl.col(c).cast(pl.Int64) for c in cols if c.startswith("units")]
    df = pl.concat([old.select(cols).with_columns(cast), new.select(cols).with_columns(cast)])
    g = df.group_by("state_fips").agg(pl.col("units_1").sum(), (pl.col("units_2") + pl.col("units_34")).sum().alias("u24"),
                                      pl.col("units_total").sum(), pl.col("year").min().alias("y0"), pl.col("year").max().alias("y1"))
    return {r["state_fips"]: {"share_2_4": r["u24"] / r["units_total"], "share_1": r["units_1"] / r["units_total"],
                              "years": [r["y0"], r["y1"]]} for r in g.iter_rows(named=True) if r["units_total"]}


def lever_grades() -> dict[str, dict]:
    import yaml
    out = {}
    for f in sorted((ROOT / "levers").glob("*.yaml")):
        d = yaml.safe_load(f.read_text())
        hooks = [i for m in (d.get("mechanisms") or []) for i in (m.get("inputs") or [])
                 if i.get("kind") in ("flag", "scenario", "bill_definition")]
        out[d["id"]] = {"name": d.get("name"), "status": d["status"], "priority": d.get("priority"),
                        "grade": d["evidence"]["grade"], "has_run_hook": bool(hooks), "file": f"levers/{f.name}"}
    return out


def walk_ranges(x, path, hits_order: list, hits_null: list) -> None:
    if isinstance(x, dict):
        if {"p10", "p50", "p90"} <= set(x) and all(FIN(x[k]) for k in ("p10", "p50", "p90")):
            if not x["p10"] <= x["p50"] <= x["p90"] + 1e-9:
                hits_order.append(path)
        for k, v in x.items():
            walk_ranges(v, f"{path}/{k}", hits_order, hits_null)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            walk_ranges(v, f"{path}/{i}", hits_order, hits_null)
    elif x is None or (isinstance(x, float) and not math.isfinite(x)):
        hits_null.append(path)


def limited_without_number(run) -> list[str]:
    """D-239 (Paul 2026-10-20): 'limited' is an evidence grade shown beside a real number, never in place of one. Paths
    of every block that says 'limited' (evidence_grade, or a status / result / headline field) without a finite
    p10/p50/p90 range anywhere inside it."""
    out: list[str] = []

    def has_number(x) -> bool:
        if isinstance(x, dict):
            if rng_ok(x):
                return True
            return any(has_number(v) for v in x.values())
        if isinstance(x, list):
            return any(has_number(v) for v in x)
        return False

    def walk(x, path):
        if isinstance(x, dict):
            says = x.get("evidence_grade") == "limited" or any(isinstance(x.get(k), str) and x[k].strip().lower() == "limited"
                                                               for k in ("status", "result", "headline", "estimate"))
            if says and not has_number(x):
                out.append(path or "/")
            for k, v in x.items():
                walk(v, f"{path}/{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f"{path}/{i}")

    walk(run, "")
    return out


def pattern(path: str) -> str:
    return re.sub(r"/\d+(?=/|$)", "/[]", path)


def district_key(output: str) -> str:
    return "adu_all_types" if output == "adu_all_types_scenario" else output


class Judge:
    def __init__(self):
        self.rules = json.loads(RULES.read_text())
        self.manifest = load_json(MANIFEST) or {"rows": []}
        self.rows = {r["key"]: r for r in self.manifest["rows"]}
        self.levers = lever_grades()
        self.hist = hist_shares()
        self.flags: list[dict] = []
        self.checks: dict[tuple, bool] = {}  # (state, output, variant, rule) -> passed
        self.entries: list[dict] = []
        self.runs: dict[str, dict | None] = {}

    # ---- loading
    def run(self, key: str, st: str):
        if key not in self.runs:
            self.runs[key] = load_json(RUNS / key / f"run_{st}.json")
        return self.runs[key]

    def grade(self, block, lever_ids) -> tuple[str | None, str]:
        if isinstance(block, dict) and isinstance(block.get("evidence_grade"), str):
            return block["evidence_grade"], "run evidence_grade"
        gs = [self.levers[i]["grade"] for i in lever_ids if i in self.levers]
        if not gs:
            return None, "none"
        g = "limited" if "limited" in gs else ("moderate" if "moderate" in gs else gs[0])
        return g, "lever catalog: " + ", ".join(f"levers/{i}.yaml" for i in lever_ids)

    def entry(self, st, output, variant, key, block, headline, estimated, lever_ids, **kw) -> dict:
        run = self.runs.get(key)
        g, gsrc = self.grade(block, lever_ids)
        e = {"state": st, "output": output, "variant": variant, "key": key, "block": block, "headline": headline,
             "estimated": estimated, "lever_ids": lever_ids, "grade": g, "grade_source": gsrc,
             "baseline": (run or {}).get("baseline", {}).get("five_year_total"), **kw}
        self.entries.append(e)
        return e

    def collect(self, st: str) -> None:
        spec = self.rules["outputs"]
        c0 = self.run(f"{st}_c0", st)
        if c0 is None:
            self.flag(st, "run", None, "run_failed", "E1", "high", {"run": f"{st}_c0", "why": (self.rows.get(f"{st}_c0") or {}).get("error", "no run file")})
        else:
            scen = {s["scenario"]: s for s in c0.get("scenarios", [])}
            marked = {x.get("output"): x.get("reason") for x in c0.get("not_estimated_outputs") or []}  # D-239 markers
            bl = c0.get("baseline")  # D-241: the baseline is judged like an output (blank checks only; it is not an increment)
            self.entry(st, "baseline", None, f"{st}_c0", bl, (bl or {}).get("five_year_total"), bl is not None, [],
                       adds_only=False, absent=bl is None, context=True)
            for b in BENCH:
                s = scen.get(b)
                self.entry(st, b, None, f"{st}_c0", s, (s or {}).get("increment_vs_baseline", {}).get("five_year_total"),
                           s is not None, spec[b]["lever"], adds_only=True, absent=s is None and b not in marked, kind=spec[b].get("kind"),
                           district=b, why_not=marked.get(b))
            a = c0.get("adu_all_types_scenario")
            self.entry(st, "adu_all_types_scenario", None, f"{st}_c0", a,
                       (a or {}).get("increment_vs_baseline", {}).get("five_year_total"), a is not None, ["adu_by_right"],
                       adds_only=True, absent=a is None, kind="adu", district="adu_all_types")
            vg = c0.get("value_gap") or {}
            for out, path, lev, adds in (("net_homes_vacant_returned", ("net_homes_five_year", "vacant_returned_net"), ["rehab_vacant_homes"], False),
                                         ("homes_released_by_older_owners", ("homes_reaching_market_five_year", "released_by_older_owners"), ["demographics_aging"], True)):
                h = (vg.get(path[0]) or {}).get(path[1])
                self.entry(st, out, None, f"{st}_c0", None, h, True, lev, adds_only=adds, absent=h is None, no_by_year=True, context=True)
            rp = c0.get("rent_price_effects") or {}
            for s in (rp.get("scenarios") or []) + (rp.get("optional_scenarios") or []):
                est = s.get("status") == "estimated"
                e = self.entry(st, f"rent_price:{s.get('scenario')}", None, f"{st}_c0", s, None, est, [],
                               adds_only=False, absent=False, rent=True, why_not=s.get("reason") or s.get("status"))
                if e["grade"] is None:
                    e["grade"], e["grade_source"] = "limited", "docs/MODEL_AND_ASSUMPTIONS.md item 27"
        for block, (flag, _) in LEVERS.items():
            for i, v in enumerate(lever_variants(block, st)):
                key = f"{st}_c{i}"
                row = self.rows.get(key) or {}
                refused = next((r for r in row.get("refusals", []) if r["flag"] == flag and r["variant"] == v), None)
                lev = spec[block].get("lever_by_variant", {}).get(v, spec[block]["lever"])
                kind = (refused or {}).get("kind") or (
                    "design" if refused and (DESIGN_REFUSAL.search(refused["message"]) or (flag, v) in
                                             {("--lot-size-cap", "tx_sb15"), ("--manufactured", "id_h800"), ("--manufactured", "ut_sb168")})
                    else "error")
                if refused and kind == "error":
                    self.flag(st, block, v, "run_failed", "E1", "high", {"run": key, "why": "CLI error on the lever flag: " + refused["message"]})
                    continue
                if refused:
                    self.entry(st, block, v, key, None, None, False, lev, adds_only=True, absent=False,
                               why_not="CLI refused: " + refused["message"])
                    continue
                r = self.run(key, st)
                if r is None:
                    self.flag(st, block, v, "run_failed", "E1", "high", {"run": key, "why": row.get("error", "no run file")})
                    continue
                b = r.get(block)
                if block == "office_conversion_scenario" and b is not None and (b.get("estimated") is False or "not_estimated" in b):
                    self.entry(st, block, v, key, b, None, False, lev, adds_only=True, absent=False,
                               why_not=str(b.get("not_estimated") or "estimated: false")[:200])
                    continue
                h = (b or {}).get("increment_vs_baseline", {}).get("five_year_total") if block != "office_conversion_scenario" \
                    else ((b or {}).get("homes_added_by_programme") or {}).get("increment_vs_baseline", {}).get("five_year_total")
                self.entry(st, block, v, key, b, h, b is not None, lev, adds_only=True, absent=b is None,
                           district=block if block != "office_conversion_scenario" else None,
                           no_counties=block == "office_conversion_scenario")
                if block == "single_stair_scenario" and b is not None:
                    pa = b.get("possible_additional_effect")
                    self.entry(st, "single_stair_scenario:possible_additional_effect", v, key, pa, (pa or {}).get("five_year"),
                               pa is not None, lev, adds_only=True, absent=pa is None, no_by_year=True, no_counties=True)
        if st == "42":
            for bill in BILLS:
                key = f"bill_{bill}"
                r = self.run(key, st)
                if r is None:
                    self.flag(st, f"bill:{bill}", None, "run_failed", "E1", "high", {"run": key, "why": (self.rows.get(key) or {}).get("error", "no run file")})
                    continue
                scen = {s["scenario"]: s for s in r.get("scenarios", [])}
                parts = {"hb2155": ["parking_benchmark"], "hb2185": ["missing_middle_benchmark"],
                         "hb2186": ["adu_benchmark", "adu_all_types_scenario"],
                         "sb1346": ["adu_benchmark", "adu_all_types_scenario", "approval_clock_scenario"]}[bill]
                for p in parts:
                    b = scen.get(p) if p in BENCH else r.get(p)
                    lev = spec[p]["lever"] + ["pa_bill_overlays"]
                    self.entry(st, f"bill:{bill}", p, key, b, (b or {}).get("increment_vs_baseline", {}).get("five_year_total"),
                               b is not None, lev, adds_only=True, absent=b is None, kind=spec[p].get("kind"),
                               district=district_key(p))

    # ---- flags
    def flag(self, st, output, variant, category, rule, severity, detail) -> None:
        self.flags.append({"state": st, "output": output, "variant": variant, "category": category, "rule": rule,
                           "severity": severity, "detail": detail})
        self.checks[(st, output, variant, rule)] = False

    def ok(self, st, output, variant, rule) -> None:
        self.checks.setdefault((st, output, variant, rule), True)

    def judge_entry(self, e: dict) -> None:
        st, out, v = e["state"], e["output"], e["variant"]
        h, b, base = e["headline"], e["block"], e["baseline"]
        # B: not estimated
        if not e["estimated"] and not e.get("absent"):
            self.flag(st, out, v, "not_estimated", "B1", "low", {"why": e.get("why_not")})
        else:
            self.ok(st, out, v, "B1")
        # C: limited (amendment 3: only outputs that were estimated; a refused or not-estimated output has no grade)
        if not e["estimated"] or e.get("absent"):
            pass
        elif e["grade"] == "limited":
            self.flag(st, out, v, "limited", "C1", "low", {"source": e["grade_source"]})
        else:
            self.ok(st, out, v, "C1")
        if e.get("absent"):
            self.flag(st, out, v, "blank", "A1", "medium", {"why": "output absent from the run (no marker says why)"})
            return
        if not e["estimated"] or e.get("rent"):
            if e.get("rent") and e["estimated"]:
                if not isinstance(b, dict) or b.get("state") is None:
                    self.flag(st, out, v, "blank", "A1", "high", {"why": "estimated rent/price block without a state figure"})
                else:
                    self.ok(st, out, v, "A1")
            return
        run = self.runs.get(e["key"]) or {}
        # A1
        if not rng_ok(h):
            self.flag(st, out, v, "blank", "A1", "high", {"why": "state five-year p10/p50/p90 missing or not finite"})
            return
        self.ok(st, out, v, "A1")
        inc = (b or {}).get("increment_vs_baseline") or {}
        # A2
        if not e.get("no_by_year") and isinstance(b, dict) and "increment_vs_baseline" in b:
            by = inc.get("by_year")
            if not (isinstance(by, list) and len(by) == 5 and all(rng_ok(y) for y in by)):
                self.flag(st, out, v, "blank", "A2", "high", {"why": "by_year missing, not 5 years, or not finite"})
            else:
                self.ok(st, out, v, "A2")
        # A3 / D3 (county)
        neg_county = 0
        if not e.get("no_counties") and isinstance(b, dict) and isinstance(b.get("counties"), list):
            want = {c["geoid"] for c in run.get("baseline", {}).get("counties", [])}
            have = {c.get("geoid"): c.get("five_year_total") for c in b["counties"]}
            missing = [g for g in want if not rng_ok(have.get(g)) and not FIN(have.get(g))]
            if missing:
                self.flag(st, out, v, "blank", "A3", "high", {"counties_missing_or_blank": len(missing), "of": len(want)})
            else:
                self.ok(st, out, v, "A3")
            neg_county = sum(1 for x in have.values() if (rng_ok(x) and x["p50"] < 0) or (FIN(x) and x < 0))
        # A4 / D7 / D3 (district)
        neg_district = 0
        dk = e.get("district")
        di = run.get("district_increments") or {}
        if dk and dk in (di.get("scenarios") or []):
            blank = unreached = 0
            for ch in ("lower", "upper"):
                for d in di.get(ch) or []:
                    cell = (d.get("homes_added_five_year") or {}).get(dk) or {}
                    x = cell.get("homes_added_five_year")
                    if not rng_ok(x):
                        if cell.get("reached") is False:
                            unreached += 1  # blank by design: the scenario does not reach this district
                        else:
                            blank += 1
                    elif x["p50"] < 0:
                        neg_district += 1
            if blank or unreached:
                self.flag(st, out, v, "blank", "A4", "high" if blank else "low",
                          {"districts_blank": blank, "districts_blank_marked_not_reached": unreached})
            else:
                self.ok(st, out, v, "A4")
            chk = di.get("checks") or {}
            bad_sum = [k for k in (f"lower:{dk}", f"upper:{dk}") if (chk.get("districts_sum_to_state_per_draw") or {}).get(k) is False]
            bad_narrow = [k for k in (f"lower:{dk}", f"upper:{dk}") if (chk.get("district_ranges_not_narrower_than_state") or {}).get(k) is False]
            if bad_sum:
                self.flag(st, out, v, "implausible", "D7", "high", {"districts_do_not_sum_to_state": bad_sum})
            elif bad_narrow:
                self.flag(st, out, v, "implausible", "D7", "medium", {"district_ranges_narrower_than_state": bad_narrow})
            else:
                self.ok(st, out, v, "D7")
        # D3
        if e.get("adds_only"):
            sub = {}
            if h["p50"] < 0:
                sub["state_p50_negative"] = h["p50"]
            if h["p10"] < 0:
                sub["state_p10_negative"] = h["p10"]
            if neg_county:
                sub["counties_with_negative_p50"] = neg_county
            if neg_district:
                sub["districts_with_negative_p50"] = neg_district
            if sub:
                self.flag(st, out, v, "implausible", "D3", "high" if "state_p50_negative" in sub else "medium", sub)
            else:
                self.ok(st, out, v, "D3")
        # D5
        if h["p10"] == h["p90"] and h["p50"] != 0:
            self.flag(st, out, v, "implausible", "D5", "high", {"zero_width": [h["p10"], h["p50"], h["p90"]]})
        elif h["p10"] == h["p50"] == h["p90"] == 0:
            self.flag(st, out, v, "implausible", "D5", "medium", {"all_zero": True})
        elif h["p50"] != 0 and (h["p90"] - h["p10"]) / abs(h["p50"]) < 0.05:
            self.flag(st, out, v, "implausible", "D5", "medium", {"relative_width": round((h["p90"] - h["p10"]) / abs(h["p50"]), 4)})
        else:
            self.ok(st, out, v, "D5")
        # D6 (scenario increments only: homes released by older owners and vacant homes returned are not increments)
        if rng_ok(base) and base["p50"] > 0 and not e.get("context"):
            ratio = h["p50"] / base["p50"]
            e["ratio_to_baseline"] = ratio
            r6 = self.rules_by_id["D6"]
            if ratio > r6["high_above"]:
                self.flag(st, out, v, "implausible", "D6", "high", {"p50_over_baseline_p50": round(ratio, 3)})
            elif ratio > r6["medium_above"]:
                self.flag(st, out, v, "implausible", "D6", "medium", {"p50_over_baseline_p50": round(ratio, 3)})
            else:
                self.ok(st, out, v, "D6")
            # D1 / D2
            hs = self.hist.get(st)
            if e.get("kind") in ("missing_middle", "adu") and hs:
                rid = "D1" if e["kind"] == "missing_middle" else "D2"
                share = hs["share_2_4"] if rid == "D1" else hs["share_1"]
                rr = self.rules_by_id[rid]
                x = h["p50"] / (base["p50"] * share) if share > 0 else math.inf
                e["hist_ratio"] = x
                d = {"ratio": round(x, 3), "historical_share": round(share, 4), "band": rr["band"], "far_band": rr["far_band"]}
                if not rr["far_band"][0] <= x <= rr["far_band"][1]:
                    self.flag(st, out, v, "implausible", rid, "high", d)
                elif not rr["band"][0] <= x <= rr["band"][1]:
                    self.flag(st, out, v, "implausible", rid, "medium", d)
                else:
                    self.ok(st, out, v, rid)
        elif e.get("kind") in ("missing_middle", "adu"):
            self.flag(st, out, v, "blank", "A1", "high", {"why": "baseline five-year range missing or not positive: D1/D2 not checked"})
        # D9 (lever blocks)
        pc = (b or {}).get("plausibility_checks_by_draw") if isinstance(b, dict) else None
        if isinstance(pc, dict):
            bad = [k for k, x in pc.items() if x is False]
            if bad:
                self.flag(st, out, v, "implausible", "D9", "high", {"failed_checks": bad})
            else:
                self.ok(st, out, v, "D9")
        # D12
        if out == "fee_benchmark":
            r = (b or {}).get("implied_output_response_per_1pct_cost_cut")
            x = r.get("p50") if isinstance(r, dict) else r
            if FIN(x):
                if not 0.1 <= x <= 3.0:
                    self.flag(st, out, v, "implausible", "D12", "medium", {"implied_response_p50": round(x, 3)})
                else:
                    self.ok(st, out, v, "D12")

    def judge_runs(self, st: str) -> None:
        """Run-level rules: A5, D4 over every run file of the state; D7 (2040), D9 (napkin), D10, D11 on c0 and bills."""
        keys = [k for k in self.rows if self.rows[k]["state"] == st] or [f"{st}_c0"]
        nulls: dict[str, set] = defaultdict(set)
        order: dict[str, set] = defaultdict(set)
        for k in keys:
            r = self.run(k, st)
            if r is None:
                continue
            o, n = [], []
            walk_ranges(r, "", o, n)
            for p in n:
                nulls[p.split("/")[1]].add(pattern(p))
            for p in o:
                order[p.split("/")[1]].add(pattern(p))
        for top, pats in nulls.items():
            head = any(re.search(r"/(five_year_total|five_year|by_year)(/|$)", x) for x in pats)
            self.flag(st, f"run:{top}", None, "blank", "A5", "high" if head else "low",
                      {"null_path_patterns": sorted(pats)[:20], "n_patterns": len(pats), "under_headline_field": head})
        for top, pats in order.items():
            self.flag(st, f"run:{top}", None, "implausible", "D4", "high", {"out_of_order_path_patterns": sorted(pats)[:20], "n_patterns": len(pats)})
        bare = sorted({pattern(p) for k in keys if self.runs.get(k) is not None for p in limited_without_number(self.runs[k])})
        if bare:
            self.flag(st, "run:limited", None, "limited", "C2", "high", {"limited_without_a_number": bare[:20], "n_patterns": len(bare)})
        elif any(self.runs.get(k) is not None for k in keys):
            self.ok(st, "run:limited", None, "C2")
        if any(self.runs.get(k) is not None for k in keys):  # pass only when a run file was read and nothing was flagged
            if not nulls:
                self.ok(st, "run", None, "A5")
            if not order:
                self.ok(st, "run", None, "D4")
        for k in [x for x in keys if x.endswith("_c0") or x.startswith("bill_")]:
            r = self.run(k, st)
            if r is None:
                continue
            out = "run" if k.endswith("_c0") else k.replace("bill_", "bill:")
            lr = ((r.get("long_range_context") or {}).get("checks") or {})
            if "districts_sum_to_state_2040" not in lr:
                pass  # not checked
            elif lr.get("districts_sum_to_state_2040") is False:
                self.flag(st, f"{out}:long_range_context", None, "implausible", "D7", "high", {"districts_sum_to_state_2040": False})
            else:
                self.ok(st, f"{out}:long_range_context", None, "D7")
            if "ok" not in (r.get("napkin_check") or {}):
                pass  # not checked
            elif not r["napkin_check"]["ok"]:
                self.flag(st, f"{out}:baseline", None, "implausible", "D9", "high", {"napkin_check_ok": False})
            else:
                self.ok(st, f"{out}:baseline", None, "D9")
            gaps = {"counties_missing_acs": len(r.get("counties_missing_acs") or []),
                    "excluded_counties": len(r.get("excluded_counties") or []),
                    "hazards_missing_tables": len((r.get("hazards") or {}).get("missing_tables") or []),
                    "demographics_missing_counties": len((r.get("demographics") or {}).get("missing_counties") or [])}
            gaps = {g: n for g, n in gaps.items() if n}
            if gaps:
                self.flag(st, f"{out}:inputs", None, "implausible", "D10", "medium", gaps)
            else:
                self.ok(st, f"{out}:inputs", None, "D10")
            scen = {s["scenario"]: s for s in r.get("scenarios", [])}
            a, d = (r.get("adu_all_types_scenario") or {}).get("increment_vs_baseline", {}).get("five_year_total"), \
                (scen.get("adu_benchmark") or {}).get("increment_vs_baseline", {}).get("five_year_total")
            if rng_ok(a) and rng_ok(d):
                if a["p50"] < d["p50"]:
                    self.flag(st, f"{out}:adu_all_types_scenario", None, "implausible", "D11", "high", {"all_types_p50": a["p50"], "detached_p50": d["p50"]})
                else:
                    self.ok(st, f"{out}:adu_all_types_scenario", None, "D11")

    def cross_state(self) -> None:
        """D8: the same result in every state."""
        # Masked states are left out of D8 altogether: being equal to other states' value would reveal it (D-157).
        groups: dict[tuple, list] = defaultdict(list)
        for e in self.entries:
            if e["estimated"] and not e.get("absent") and not e.get("rent") and rng_ok(e["headline"]) \
                    and not e["output"].startswith("bill:") and not is_masked(e["state"]):
                groups[(e["output"], e["variant"])].append(e)
        self.d8: dict[str, dict] = {}
        for (out, v), es in groups.items():
            tup = Counter((e["headline"]["p10"], e["headline"]["p50"], e["headline"]["p90"]) for e in es)
            same = {t: n for t, n in tup.items() if n >= 3 and any(t)}
            ratios = [e["ratio_to_baseline"] for e in es if e.get("ratio_to_baseline") not in (None, 0)]
            cv = None
            if len(ratios) >= 5:
                m = sum(ratios) / len(ratios)
                sd = (sum((x - m) ** 2 for x in ratios) / (len(ratios) - 1)) ** 0.5
                cv = sd / abs(m) if m else None
            for e in es:
                t = (e["headline"]["p10"], e["headline"]["p50"], e["headline"]["p90"])
                if t in same:
                    self.flag(e["state"], out, v, "implausible", "D8", "high", {"identical_headline_states": same[t], "headline": list(t)})
                elif cv is not None and cv < 0.02 and e.get("ratio_to_baseline") not in (None, 0):
                    self.flag(e["state"], out, v, "implausible", "D8", "medium", {"ratio_cv_across_states": round(cv, 4), "states": len(ratios)})
                else:
                    self.ok(e["state"], out, v, "D8")
            label = out + (f" {v}" if v else "")
            self.d8[label] = {"states_estimated": len(es), "ratio_cv": None if cv is None else round(cv, 4),
                              "identical_groups": len(same)}

    # ---- report
    def report(self) -> dict:
        causes = load_json(CAUSES) or {}
        masked = [s for s in STATES if is_masked(s)]
        pub_flags = [f for f in self.flags if not is_masked(f["state"])]
        cats = ["blank", "not_estimated", "limited", "implausible", "run_failed"]
        by_cat = Counter(f["category"] for f in self.flags)
        by_out: dict[str, Counter] = defaultdict(Counter)
        for f in self.flags:
            by_out[f["output"].split(":")[0] if f["output"].startswith("run:") else f["output"]][f["category"]] += 1
        by_rule = Counter(f["rule"] for f in self.flags)
        # issues
        groups: dict[tuple, list] = defaultdict(list)
        for f in self.flags:
            groups[(f["rule"], f["output"])].append(f)
        issues = []
        for (rule, out), fs in groups.items():
            states = sorted({f["state"] for f in fs})
            pub = [f for f in fs if not is_masked(f["state"])]
            # Severity and n_high from unmasked flags only, so a masked state's sub-band never shows (D-157).
            sev = min((f["severity"] for f in pub), key=lambda s: SEV[s]) if pub else "low"  # masked-only issues: not shown
            variants = sorted({f["variant"] for f in fs if f["variant"]})
            c = causes.get(f"{rule}|{out}") or causes.get(f"{rule}|*") or {}
            issues.append({
                "rule": rule, "rule_name": self.rule_name(rule), "output": out, "category": fs[0]["category"],
                "severity": sev, "n_states": len(states), "n_flags": len(fs),
                "n_high": sum(f["severity"] == "high" for f in pub), "variants": variants,
                "states": [ABBR[s] for s in states if not is_masked(s)],
                "masked": {ABBR[s]: ("fail" if s in states else "pass") for s in masked
                           if any(k[0] == s and k[1] == out and k[3] == rule for k in self.checks)},
                "examples": [{"state": ABBR[f["state"]], "variant": f["variant"], "severity": f["severity"], **f["detail"]}
                             for f in sorted(pub, key=lambda f: (SEV[f["severity"]], f["state"]))[:6]],
                "judgment": self.judgment(rule),
                "likely_cause": c.get("likely_cause"), "refs": c.get("refs"), "suggested_fix": c.get("suggested_fix"),
            })
        issues.sort(key=lambda i: (SEV[i["severity"]], -i["n_states"], -i["n_high"], -i["n_flags"], i["rule"], i["output"]))
        for n, i in enumerate(issues, 1):
            i["rank"] = n
        n_outputs = Counter((e["output"], e["variant"]) for e in self.entries)
        states_out = {}
        for s in STATES:
            if is_masked(s):
                checks = {f"{o}{'|' + v if v else ''}|{r}": ("pass" if p else "fail") for (st, o, v, r), p in sorted(self.checks.items(), key=str) if st == s}
                states_out[ABBR[s]] = {"masked": True, "fails": sum(x == "fail" for x in checks.values()), "checks": checks}
            else:
                fl = [f for f in pub_flags if f["state"] == s]
                states_out[ABBR[s]] = {"masked": False, "flags": len(fl), "by_category": dict(Counter(f["category"] for f in fl))}
        man = self.manifest
        secs = sorted(r["seconds"] for r in man.get("rows", []) if r.get("seconds"))
        refusals = Counter((r["flag"], r["variant"]) for row in man.get("rows", []) for r in row.get("refusals", []))
        catalog = [{"lever": k, **{x: v[x] for x in ("name", "status", "priority", "grade", "file")}} for k, v in self.levers.items()
                   if v["status"] in ("not_modeled", "disclosed_only") or (v["status"] == "partial" and not v["has_run_hook"])]
        swept_levers = sorted({i for e in self.entries for i in e["lever_ids"]})
        return {
            "decision": "D-236",
            "about": "Judge sweep (tools/judge_sweep.py judge): every state x every benchmark scenario, bill and lever, flagged "
                     "blank, not estimated, limited or implausible under the rules fixed before results (validation/sweep/judge_rules.json). "
                     "Diagnosis only. No-inspection states (D-157): pass/fail per check only.",
            "rules_file": "validation/sweep/judge_rules.json",
            "rules_sha256": hashlib.sha256(RULES.read_bytes()).hexdigest(),
            "rules_commit": "ef62e88",
            "amendments_after_rules": AMENDMENTS,
            "grid": {
                "states": len(STATES), "runs": man.get("runs"), "runs_failed": man.get("failed"), "jobs": man.get("jobs"),
                "wall_seconds": man.get("wall_seconds"), "wall_minutes": round((man.get("wall_seconds") or 0) / 60, 1),
                "run_seconds_median": secs[len(secs) // 2] if secs else None,
                "run_seconds_total": round(sum(secs), 1), "draws": 1000,
                "outputs_judged": len(self.entries), "distinct_outputs": len(n_outputs),
                "bills": len(BILLS), "bill_not_applicable_state_pairs": len(BILLS) * (len(STATES) - 1),
                "refusals": [{"flag": f, "variant": v, "states": n} for (f, v), n in sorted(refusals.items())],
                "catalog_levers_not_estimated": len(catalog),
                "catalog_not_estimated_state_pairs": len(catalog) * len(STATES),
                "levers_swept": swept_levers,
            },
            "counts": {
                "by_category": {c: by_cat.get(c, 0) for c in cats},
                "by_category_unmasked_states": {c: sum(f["category"] == c for f in pub_flags) for c in cats},
                "by_output": {o: {c: n.get(c, 0) for c in cats} for o, n in sorted(by_out.items())},
                "by_rule": dict(sorted(by_rule.items())),
                "implausible_by_severity": {s: sum(f["category"] == "implausible" and f["severity"] == s for f in self.flags) for s in SEV},
                "checks_run": len(self.checks), "checks_failed": sum(not p for p in self.checks.values()),
            },
            "issues": issues,
            "cross_state_d8": self.d8,
            "catalog_not_estimated": catalog,
            "bills_not_applicable": {b: [ABBR[s] for s in STATES if s != "42"] for b in BILLS},
            "historical_shares": {ABBR[s]: {k: (round(v, 4) if isinstance(v, float) else v) for k, v in h.items()}
                                  for s, h in sorted(self.hist.items()) if s in ABBR and not is_masked(s)},
            "historical_ratios": {f"{o}{' ' + v if v else ''}": {ABBR[e["state"]]: round(e["hist_ratio"], 3) for e in self.entries
                                                              if e["output"] == o and e["variant"] == v and "hist_ratio" in e and not is_masked(e["state"])}
                                  for o, v in sorted({(e["output"], e["variant"]) for e in self.entries if "hist_ratio" in e}, key=str)},
            "historical_diagnostics": self.hist_diagnostics(),
            # D-239 (7): outputs that would show only 'limited' (a grade with no number). In runs: the C2 check. In the
            # lever catalog: levers not estimated anywhere whose catalog grade is limited (documentation shows a grade
            # and the reason they are not modeled, no number).
            "required_blanks": self.required_blanks(),
            "limited_only": {"run_blocks_c2_flags": sum(f["rule"] == "C2" for f in self.flags),
                             "catalog_levers_not_estimated_graded_limited": sum(1 for x in catalog if x["grade"] == "limited"),
                             "catalog_levers_not_estimated": len(catalog)},
            "states": states_out,
        }

    def hist_diagnostics(self) -> dict:
        """Unmasked states only: does the scenario's share of the baseline follow the state's historical structure mix?"""
        def ranks(v):  # average ranks for ties
            o = sorted(range(len(v)), key=lambda i: v[i])
            r = [0.0] * len(v)
            k = 0
            while k < len(o):
                j = k
                while j + 1 < len(o) and v[o[j + 1]] == v[o[k]]:
                    j += 1
                for t in range(k, j + 1):
                    r[o[t]] = (k + j) / 2
                k = j + 1
            return r

        def spearman(a, b):
            ra, rb = ranks(a), ranks(b)
            ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
            num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
            den = (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5
            return num / den if den else None

        def rnd(x):
            return None if x is None else round(x, 2)

        out = {}
        for o, key in (("missing_middle_benchmark", "share_2_4"), ("adu_benchmark", "share_1")):
            es = [e for e in self.entries if e["output"] == o and "hist_ratio" in e and not is_masked(e["state"])]
            if len(es) < 5:
                continue
            sh = [self.hist[e["state"]][key] for e in es]
            rat = sorted(e["hist_ratio"] for e in es)
            out[o] = {"states": len(es), "historical_share": key,
                      "spearman_share_vs_increment_over_baseline": rnd(spearman(sh, [e["ratio_to_baseline"] for e in es])),
                      "ratio_min": round(rat[0], 2), "ratio_median": round(rat[len(rat) // 2], 2), "ratio_max": round(rat[-1], 2),
                      "max_over_min": round(rat[-1] / rat[0], 1) if rat[0] > 0 else None}
        return out

    def required_blanks(self) -> dict:
        """D-241 (Paul 2026-10-20): every blank or not-estimated output of the baseline and the five required benchmarks,
        by state (target zero). Masked states: has a blank yes / no only. Exact zeros are listed apart (an estimate of
        zero is not a blank)."""
        req = ["baseline", "adu_benchmark", "missing_middle_benchmark", "tod_benchmark", "fee_benchmark", "parking_benchmark"]
        rows, zeros, masked = [], [], {}
        flags = list(self.flags)
        for f in self.flags:  # a failed c0 run blanks every required output of that state (reviewer finding, D-241)
            if f["rule"] == "E1" and f["output"] == "run":
                flags += [{**f, "output": o} for o in req]
        for f in flags:
            if f["output"] not in req:
                continue
            blank = f["category"] in ("blank", "not_estimated", "run_failed")
            zero = f["rule"] == "D5" and f["detail"].get("all_zero")
            if is_masked(f["state"]):
                masked[ABBR[f["state"]]] = masked.get(ABBR[f["state"]], False) or bool(blank)
                continue
            if blank:
                rows.append({"state": ABBR[f["state"]], "output": f["output"], "rule": f["rule"], "severity": f["severity"], **f["detail"]})
            elif zero:
                zeros.append({"state": ABBR[f["state"]], "output": f["output"]})
        for s in STATES:
            if is_masked(s):
                masked.setdefault(ABBR[s], False)
        return {"outputs": req, "blank_or_not_estimated": sorted(rows, key=lambda r: (r["output"], r["state"])),
                "count": len(rows), "by_output": {o: sum(r["output"] == o for r in rows) for o in req},
                "exact_zero_estimates": sorted(zeros, key=lambda r: (r["output"], r["state"])),
                "masked_has_a_blank": {k: ("yes" if v else "no") for k, v in sorted(masked.items())}}

    def rule_name(self, rid: str) -> str:
        names = {"A1": "headline blank", "A2": "by-year blank", "A3": "county blank", "A4": "district blank",
                 "A5": "null leaves in the run", "B1": "not estimated", "C1": "evidence limited", "C2": "'limited' without a number (D-239)", "E1": "run failed"}
        return names.get(rid) or self.rules_by_id.get(rid, {}).get("name", rid)

    def judgment(self, rid: str):
        r = self.rules_by_id.get(rid)
        return r.get("judgment") if r else False


def anchor(ptr: str, value, rule: str | None = None) -> str:
    if rule is None:
        rule = "int" if isinstance(value, int) and not isinstance(value, bool) else "dp2"
    text = f"{value:,}" if rule == "int" else (f"{value:.2f}" if rule == "dp2" else (f"{value:.1f}" if rule == "dp1" else str(value)))
    return f'<span class="n" data-src="sw" data-path="{ptr}" data-rule="{rule}">{text}</span>'


def esc(p: str) -> str:
    return p.replace("~", "~0").replace("/", "~1")


def markdown(rep: dict) -> str:
    A = anchor
    g, c = rep["grid"], rep["counts"]
    L = ['<!-- glassbox-sources: {"sw": "validation/sweep/judge_sweep.json"} -->',
         "<!-- Generated by tools/judge_sweep.py judge (D-236). Numbers in <span class=\"n\"> anchors are checked against "
         "validation/sweep/judge_sweep.json by the Rules Gate (R14); regenerate, never type them. -->",
         "# Judge sweep (D-236)", "",
         "Diagnosis only: nothing in the model, its assumptions or goldens was changed. Rules were fixed and committed before "
         "any result was read (validation/sweep/judge_rules.json); the judgment calls among them are marked. "
         "No-inspection states (D-157) appear as pass/fail only.", "",
         "## Amendments after the rules commit", "",
         "The rules file is unchanged since it was committed. These implementation choices were made afterwards, several "
         "after results and the independent review; none changes a band:", ""] + [f"- {a}" for a in AMENDMENTS] + ["",
         "## Grid", "",
         f"- States: {A('/grid/states', g['states'])} (50 and DC). Runs: {A('/grid/runs', g['runs'])}, "
         f"failed {A('/grid/runs_failed', g['runs_failed'])}, with {A('/grid/jobs', g['jobs'])} parallel jobs "
         f"(`node cli/run.ts --live --sensitivity skip`, {A('/grid/draws', g['draws'])} draws).",
         f"- Wall time {A('/grid/wall_minutes', g['wall_minutes'], 'dp1')} minutes; median run "
         f"{A('/grid/run_seconds_median', g['run_seconds_median'], 'dp1')} s.",
         f"- Outputs judged (state × output × variant): {A('/grid/outputs_judged', g['outputs_judged'])}; "
         f"distinct outputs {A('/grid/distinct_outputs', g['distinct_outputs'])}; checks run "
         f"{A('/counts/checks_run', c['checks_run'])}, failed {A('/counts/checks_failed', c['checks_failed'])}.",
         f"- Bills: {A('/grid/bills', g['bills'])} encoded, all Pennsylvania; {A('/grid/bill_not_applicable_state_pairs', g['bill_not_applicable_state_pairs'])} "
         "bill × state pairs are not applicable.",
         f"- Catalog levers with no run hook (not estimated anywhere): {A('/grid/catalog_levers_not_estimated', g['catalog_levers_not_estimated'])} "
         f"({A('/grid/catalog_not_estimated_state_pairs', g['catalog_not_estimated_state_pairs'])} lever × state pairs).",
         "- Not swept: economy conditions, stress tests, city runs, retrocasts.", ""]
    if g["refusals"]:
        L += ["Lever variants the CLI refused (the run was repeated without the flag). tx_sb15 needs Texas's covered-city list "
              "(not estimated elsewhere); id_h800 and ut_sb168 are not run in their own states, where they are already law (not "
              "estimated there); commercial land by right stops on a data gap, a BPS pseudo-county without an ACS row (counted "
              "as a failed output, E1):", ""]
        for i, r in enumerate(g["refusals"]):
            L.append(f"- `{r['flag']} {r['variant']}`: {A(f'/grid/refusals/{i}/states', r['states'])} states")
        L.append("")
    L += ["## Counts by category", "", "| Category | All states | Unmasked states |", "| --- | --- | --- |"]
    for k in c["by_category"]:
        L.append(f"| {k} | {A(f'/counts/by_category/{k}', c['by_category'][k])} | "
                 f"{A(f'/counts/by_category_unmasked_states/{k}', c['by_category_unmasked_states'][k])} |")
    L += ["", "Implausible flags by severity: " + ", ".join(
        f"{s} {A(f'/counts/implausible_by_severity/{s}', n)}" for s, n in c["implausible_by_severity"].items()) + ".", "",
        "## Counts by output (scenario, lever, bill)", "", "| Output | blank | not estimated | limited | implausible | run failed |",
        "| --- | --- | --- | --- | --- | --- |"]
    for o, n in c["by_output"].items():
        L.append(f"| `{o}` | " + " | ".join(A(f"/counts/by_output/{esc(o)}/{k}", n[k]) for k in n) + " |")
    L += ["", "## Top issues", "",
          "Ranked by severity, then the number of states, then the number of flags. Masked states are listed last on each "
          "line, pass/fail only.", ""]
    top = [i for i in rep["issues"] if i["category"] in ("implausible", "blank", "run_failed")]
    for i in top[:25]:
        k = rep["issues"].index(i)
        cause = f" Likely cause: {i['likely_cause']}" if i.get("likely_cause") else ""
        refs = f" ({', '.join(i['refs'])})" if i.get("refs") else ""
        fix = f" Suggested fix (not applied): {i['suggested_fix']}" if i.get("suggested_fix") else ""
        jm = " Judgment rule." if i["judgment"] else ""
        masked = "; ".join(f"{s} {r}" for s, r in i["masked"].items())
        L.append(f"{A(f'/issues/{k}/rank', i['rank'])}. **{i['rule']} {i['rule_name']}: `{i['output']}`** ({i['severity']}): "
                 f"{A(f'/issues/{k}/n_states', i['n_states'])} states, {A(f'/issues/{k}/n_flags', i['n_flags'])} flags "
                 f"({A(f'/issues/{k}/n_high', i['n_high'])} high).{jm}{cause}{refs}{fix}"
                 + (f" States: {', '.join(i['states'])}." if i["states"] and len(i["states"]) <= 20 else "")
                 + (f" Masked states: {masked}" if masked else ""))
    hd = rep.get("historical_diagnostics") or {}
    if hd:
        L += ["", "## Scenario size against the historical structure mix (unmasked states)", "",
              "| Output | States | Ratio min | median | max | Rank correlation, historical share vs increment ÷ baseline |",
              "| --- | --- | --- | --- | --- | --- |"]
        for o, d in hd.items():
            b = f"/historical_diagnostics/{o}"
            L.append(f"| `{o}` ({d['historical_share']}) | {A(b + '/states', d['states'])} | {A(b + '/ratio_min', d['ratio_min'])} | "
                     f"{A(b + '/ratio_median', d['ratio_median'])} | {A(b + '/ratio_max', d['ratio_max'])} | "
                     f"{A(b + '/spearman_share_vs_increment_over_baseline', d['spearman_share_vs_increment_over_baseline'])} |")
        L += ["", "Ratio: the scenario's five-year median over (baseline median × the state's historical share of units in 2–4 unit "
              "buildings, or in 1-unit buildings for ADUs; BPS, sealed county-years dropped). A rank correlation near zero between "
              "the historical share and the scenario's share of the baseline means the scenario does not follow what the state "
              "has built. State-by-state ratios are in the JSON (historical_ratios)."]
    rb = rep.get("required_blanks") or {}
    if rb:
        L += ["", "## Blank or not-estimated required outputs (D-241; target zero)", "",
              f"Baseline and the five required benchmarks (ADU, missing middle, TOD, fees, parking), every state: "
              f"{A('/required_blanks/count', rb['count'])} blank or not-estimated outputs; exact zero estimates (not blanks): "
              f"{', '.join(f'{z['output']} {z['state']}' for z in rb['exact_zero_estimates']) or 'none'}. "
              "No-inspection states: " + "; ".join(f"{k} has a blank: {v}" for k, v in rb["masked_has_a_blank"].items())]
    lo = rep.get("limited_only") or {}
    if lo:
        L += ["", "## 'Limited' only beside a number (D-239)", "",
              f"- Run blocks that say 'limited' with no number (check C2): {A('/limited_only/run_blocks_c2_flags', lo['run_blocks_c2_flags'])}.",
              f"- Catalog levers not estimated anywhere and graded limited (documented with a reason, no number): "
              f"{A('/limited_only/catalog_levers_not_estimated_graded_limited', lo['catalog_levers_not_estimated_graded_limited'])} of "
              f"{A('/limited_only/catalog_levers_not_estimated', lo['catalog_levers_not_estimated'])}."]
    L += ["", "## What points at the developer-choice layer", "",
          "- **Competing project types on the same lot.** ADUs, missing middle, lot-size caps and the single-stair small-lot "
          "channel each count the same single-family lots independently (model/src/benchmarks.ts:206-210, 502, 688); none "
          "competes with the others or with a single-family rebuild. The missing-middle spread above (D1) is the clearest symptom.",
          "- **Hurdle rate.** The pro formas already use the 10-year Treasury plus a small-builder premium "
          "(model/src/benchmarks.ts:658), but missing middle, TOD and ADUs then convert yield into a share that pencils "
          "relative to a reference place (Portland, California, a strong-market anchor), so the local hurdle mostly cancels; "
          "the D1 pattern is consistent with the reference anchoring dominating.",
          "- **Probabilistic zoning relief.** Reach is deterministic (single-family-only shares, covered-place lists, by-right "
          "flags): variants outside their covered places give exact zeros or CLI refusals (D5, B1), and approval clocks do "
          "not shorten entitlement time. A probability of relief per lot would replace these zeros with ranges.",
          "- **Run failures (E1)** must be fixed first: a developer-choice layer allocated to districts would hit the same "
          "district-sum throw in the same states."]
    L += ["", "## Not estimated and limited, by output", "",
          "Every swept lever, bill and benchmark whose evidence grade is limited is flagged limited in each state where it runs; "
          "not estimated covers explicit markers and CLI refusals.", "", "| Rule | Output | States | Flags |", "| --- | --- | --- | --- |"]
    for i in rep["issues"]:
        if i["category"] in ("not_estimated", "limited"):
            k = rep["issues"].index(i)
            L.append(f"| {i['rule']} | `{i['output']}` | {A(f'/issues/{k}/n_states', i['n_states'])} | {A(f'/issues/{k}/n_flags', i['n_flags'])} |")
    L += ["", "## Catalog levers not estimated in any state", "",
          ", ".join(f"`{x['lever']}` ({x['status']}, {x['grade']})" for x in rep["catalog_not_estimated"]) + ".", "",
          "## No-inspection states (pass/fail only)", "", "| State | Result |", "| --- | --- |"]
    for s, d in rep["states"].items():
        if d["masked"]:
            L.append(f"| {s} | {'fail on one or more checks' if d['fails'] else 'pass'} |")
    L += ["", "Per-check pass/fail for these states is in validation/sweep/judge_sweep.json (states).", ""]
    return "\n".join(L)


def cmd_judge(args) -> int:
    j = Judge()
    j.rules_by_id = {r["id"]: r for r in j.rules["implausible_rules"]}
    for st in STATES:  # one state at a time: the run files are about 10 MB each
        n0 = len(j.entries)
        j.collect(st)
        for e in j.entries[n0:]:
            j.judge_entry(e)
        j.judge_runs(st)
        for e in j.entries[n0:]:
            e["block"] = None  # cross-state rules need only the headline and ratios
        j.runs.clear()
    j.cross_state()
    rep = j.report()
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(rep, indent=1, ensure_ascii=False) + "\n")
    OUT_MD.write_text(markdown(rep) + "\n")
    c = rep["counts"]["by_category"]
    print("flags by category: " + ", ".join(f"{k} {v}" for k, v in c.items()))
    print(f"-> {OUT_JSON}, {OUT_MD}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--jobs", type=int, default=3)
    r.add_argument("--only")
    sub.add_parser("judge")
    args = ap.parse_args()
    if args.cmd == "run":
        return cmd_run(args)
    return cmd_judge(args)


if __name__ == "__main__":
    sys.exit(main())
