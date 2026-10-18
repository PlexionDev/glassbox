"""E-136 (D-176): county property tax and brought-forward insurance in the pencil test — before/after, gates, field diff.

What:   headlines  PA and NH production runs before and after (five-year P10/P50/P90 of the baseline, every benchmark,
                   the documented-fee companion and net homes; value-gap label counts) -> headlines.json
        labels     the label check (pipeline/value_gap_check.py's measure on the before and after runs): Spearman of the
                   value gap's share of the value ceiling against single-family permits per 1,000 households, label
                   medians, and every county whose binding-constraint label changed (PA and NH only) -> labels.json
        retro      the six tuning retrocasts (pipeline/e105_anchor.CASES; never a sealed case) re-run as of their dates
                   with this code, against the before reruns (base db14329) -> retro.json
        goldendiff every golden field that moved, classed as expected (pencil-reading blocks), bookkeeping or other;
                   no-inspection states (D-157) as hashes only -> golden_diff_<mode>.json
        gates      the pre-registered rule applied to the files above and validation/value_gap_calibration.json -> result.json
Data:   tuning only. Retrocast outcomes are read from committed score.json files of tuning cases (e105_anchor.actual);
        sealed cases (SEALED_NEVER) are refused. Production runs apply sealed county-year filters at load (D-151).
Usage:  uv run --frozen python -m pipeline.e136_taxins headlines|labels|retro|goldendiff|gates [options]
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline.no_inspection import is_masked, mask_value

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/experiments/e136"
BEFORE = ROOT / "outputs/e136/before"
AFTER = ROOT / "outputs/e136/after"
STATES = ("42", "33")
SCEN = ("adu_benchmark", "missing_middle_benchmark", "parking_benchmark", "tod_benchmark", "fee_benchmark", "fee_companion_documented_fees")
# Registered tolerances (E-136 rule).
RETRO_RATIO = 1.05
LABEL_FLOOR = (0.10, 2)  # small-count floor: 10% of the before count or 2 counties, whichever is larger
PENCIL_BAND = (0.65, 1.35)  # ADU, missing middle, TOD five-year P50 (pencil-reading; plausibility band)
PENCIL_SMALL = 5  # ... or within 5 homes
WIDTH_BAND = (0.80, 1.25)  # ln(P90 / P10) ratio after / before
FLAT_TOL = 0.02  # parking, fee benchmark, companion (cost ratios only): within 2% or 2 homes
NET_TOL = 0.005  # baseline and net homes: within 0.5%
# Golden paths expected to move (the blocks that read a rental pencil, the value gap, hazard insurance or the drawn
# parameter list) and bookkeeping; anything else is "other" and must be explained.
EXPECTED = (
    r"^scenarios\[(adu_benchmark|missing_middle_benchmark|tod_benchmark)\]", r"^adu_types_variant", r"^value_gap\.(counties|local_costs|method)",
    r"^hazards", r"^sensitivity", r"^long_range_context", r"^local_implementation", r"^economy_conditions",
)
BOOKKEEPING = (r"^run_id", r"^reproduce", r"^assumptions_versions", r"^provenance", r"^model_code")


def load(p: Path) -> dict:
    return json.loads(p.read_text())


def run_file(base: Path, fips: str) -> Path:
    tag = "before" if base == BEFORE else "after"
    return base / f"{tag}_{fips}" / f"run_{fips}.json"


def rng(r: dict) -> dict:
    return {k: r[k] for k in ("p10", "p50", "p90")}


def headline(run: dict) -> dict:
    sc = {s["scenario"]: rng(s["increment_vs_baseline"]["five_year_total"]) for s in run["scenarios"] if s["scenario"] in SCEN}
    vg = run["value_gap"]
    return {"baseline": rng(run["baseline"]["five_year_total"]), **sc, "net_homes": rng(vg["net_homes_five_year"]["total"]),
            "labels": vg["constraint_counts"]}


def cmd_headlines(_: argparse.Namespace) -> None:
    out = {}
    for f in STATES:
        assert not is_masked(f)
        out[f] = {"before": headline(load(run_file(BEFORE, f))), "after": headline(load(run_file(AFTER, f)))}
        a = load(run_file(AFTER, f))["value_gap"]["local_costs"]
        out[f]["local_costs"] = {k: a[k] for k in ("reference_rate", "between_county_variance_log", "insurance_trend")}
    (OUT / "headlines.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


def label_check(run: dict, fips: str) -> dict:
    from pipeline.value_gap_check import rates, spearman
    rate = rates(fips)
    cs = run["value_gap"]["counties"]
    share = {c["geoid"]: c["gap_per_home"]["p50"] / max(1, c["value_ceiling"]["p50"]) for c in cs}
    labels = {c["geoid"]: c["binding_constraint"] for c in cs}
    common = [g for g in share if g in rate]
    groups: dict[str, list[float]] = {}
    for g, lab in labels.items():
        if g in rate:
            groups.setdefault(lab, []).append(rate[g])
    med = lambda v: sorted(v)[len(v) // 2]
    return {"spearman": spearman([share[g] for g in common], [rate[g] for g in common]), "n": len(common),
            "by_label": {k: {"n": len(v), "median": round(med(v), 2)} for k, v in sorted(groups.items())}, "labels": labels,
            "gap_p50": {c["geoid"]: c["gap_per_home"]["p50"] for c in cs}}


def cmd_labels(_: argparse.Namespace) -> None:
    out = {}
    for f in STATES:
        assert not is_masked(f)
        b, a = label_check(load(run_file(BEFORE, f)), f), label_check(load(run_file(AFTER, f)), f)
        changed = [{"geoid": g, "before": b["labels"][g], "after": a["labels"].get(g), "gap_p50_before": b["gap_p50"][g], "gap_p50_after": a["gap_p50"].get(g)}
                   for g in sorted(b["labels"]) if a["labels"].get(g) != b["labels"][g]]
        gap_moved = sorted(((g, a["gap_p50"][g] - b["gap_p50"][g]) for g in b["gap_p50"] if g in a["gap_p50"]), key=lambda x: -abs(x[1]))
        out[f] = {"spearman_before": b["spearman"], "spearman_after": a["spearman"], "n": b["n"],
                  "by_label_before": b["by_label"], "by_label_after": a["by_label"], "counties_label_changed": changed,
                  "largest_gap_p50_moves": [{"geoid": g, "change": round(x)} for g, x in gap_moved[:8]],
                  "counties_gap_p50_moved": sum(1 for _, x in gap_moved if abs(x) >= 1)}
    (OUT / "labels.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: {x: v[x] for x in ("spearman_before", "spearman_after", "counties_label_changed", "counties_gap_p50_moved")} for k, v in out.items()}, indent=1))


def cmd_retro(_: argparse.Namespace) -> None:
    from pipeline.e105_anchor import CASES, SEALED_NEVER, actual
    from pipeline.retrocast import extract, interval_score, load_case, run_command

    def one(case_id: str) -> dict:
        assert case_id in CASES and case_id not in SEALED_NEVER
        case = load_case(case_id)
        run_dir = AFTER / "retro" / case_id
        run_dir.mkdir(parents=True, exist_ok=True)
        cmd = run_command(case, ROOT / f"data/asof/{case_id}", run_dir, ROOT / f"validation/retrocasts/{case_id}")
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):
            raise SystemExit(f"{case_id}: run failed\n{(p.stderr or p.stdout)[-3000:]}")
        q = extract(load(run_dir / f"run_{case['state']}.json"), case["forecast"])
        y = actual(case_id)
        return {"case": case_id, "p10": q["p10"], "p50": q["p50"], "p90": q["p90"], "inside_80": q["p10"] <= y <= q["p90"],
                "interval_score_over_actual": interval_score(q, y) / y}

    with ThreadPoolExecutor(3) as ex:
        after = list(ex.map(one, CASES))
    before = {r["case"]: r for r in load(BEFORE / "before_retro/retro.json")}
    rows = []
    for r in after:
        b = before[r["case"]]
        rows.append({"case": r["case"], "before": {k: b[k] for k in ("p10", "p50", "p90", "inside_80", "interval_score_over_actual")},
                     "after": {k: r[k] for k in ("p10", "p50", "p90", "inside_80", "interval_score_over_actual")},
                     "is_ratio": r["interval_score_over_actual"] / b["interval_score_over_actual"]})
    (OUT / "retro.json").write_text(json.dumps(rows, indent=1) + "\n")
    for r in rows:
        print(r["case"], round(r["is_ratio"], 4), r["before"]["p50"], "->", r["after"]["p50"], r["after"]["inside_80"])


def flatten(x, path: str = "", out: dict | None = None) -> dict:
    out = {} if out is None else out
    if isinstance(x, dict):
        for k, v in x.items():
            flatten(v, f"{path}.{k}" if path else k, out)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            key = (v.get("scenario") or v.get("geoid") or v.get("id") or v.get("variant") or i) if isinstance(v, dict) else i
            flatten(v, f"{path}[{key}]", out)
    else:
        out[path] = x
    return out


def same(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return float(f"{a:.6g}") == float(f"{b:.6g}")
    return a == b


def classify(p: str) -> str:
    if any(re.match(r, p) for r in BOOKKEEPING):
        return "bookkeeping"
    return "expected" if any(re.match(r, p) for r in EXPECTED) else "other"


def cmd_goldendiff(a: argparse.Namespace) -> None:
    rep = {"mode": a.mode, "before": str(a.before), "after": str(a.after), "states": {}}
    for fa in sorted(Path(a.after).glob("run_*.json")):
        st = fa.stem.removeprefix("run_")
        b, f = flatten(load(Path(a.before) / fa.name)), flatten(load(fa))
        changed = [p for p in sorted(set(b) | set(f)) if not same(b.get(p), f.get(p))]
        masked = is_masked(st)
        cls: dict[str, list] = {"expected": [], "bookkeeping": [], "other": []}
        for p in changed:
            bv, av = (mask_value(st, p, b.get(p)), mask_value(st, p, f.get(p))) if masked else (b.get(p), f.get(p))
            cls[classify(p)].append({"path": p, "before": bv, "after": av})
        only_rpe = bool(cls["other"]) and all(x["path"].startswith("rent_price_effects") for x in cls["other"])
        if masked:  # D-157: pass/fail only
            rep["states"][fa.stem] = {"masked": True, "pass": len(cls["other"]) == 0, "other_only_rent_price_effects": only_rpe}
            continue
        rep["states"][fa.stem] = {"changed": len(changed), "expected": len(cls["expected"]), "bookkeeping": len(cls["bookkeeping"]),
                                  "other": cls["other"][:300], "other_count": len(cls["other"]), "other_only_rent_price_effects": only_rpe,
                                  "expected_groups": sorted({re.sub(r"\[[^\]]*\]", "[]", p["path"]).split(".")[0] for p in cls["expected"]})}
    dest = OUT / f"golden_diff_{a.mode}.json"
    dest.write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=str) + "\n")
    for k, v in rep["states"].items():
        print(k, {x: v[x] for x in v if x not in ("other",)})


def within(b: float, a: float, rel: float, abs_: float) -> bool:
    return abs(a - b) <= max(rel * abs(b), abs_)


def cmd_gates(_: argparse.Namespace) -> None:
    import subprocess as sp
    # T1 like for like: both fits on today's data (the committed validation/value_gap_calibration.json predates the current
    # permit table and seal filter: 1,365 candidates, 0.675). Before = base db14329 re-run; after = this code.
    # T1 as registered: before = the committed file (0.675). The committed file predates today's permit table and seal
    # filter (1,365 candidates vs 1,364), so the base db14329 re-run on today's data is reported beside it (not gating;
    # review of E-136: a like-for-like before chosen after results would be a deviation).
    cal_after = load(AFTER / "value_gap_calibration_after.json")
    cal_rerun = load(BEFORE / "value_gap_calibration_base_rerun.json")
    cal_before = json.loads(sp.run(["git", "show", "db14329:validation/value_gap_calibration.json"], cwd=ROOT, capture_output=True, text=True, check=True).stdout)
    lab, ret, hl = load(OUT / "labels.json"), load(OUT / "retro.json"), load(OUT / "headlines.json")
    g = {}
    # Targets.
    t1b, t1a = cal_before["tuning_hide_one_mae"]["after"], cal_after["tuning_hide_one_mae"]["after"]
    g["T1_calibration"] = {"before": t1b, "after": t1a, "not_worse": t1a <= t1b, "improves": t1a < t1b,
                           "reported_base_rerun_same_data": cal_rerun["tuning_hide_one_mae"]["after"],
                           "candidates_registered_before_rerun_after": [cal_before["counties"]["candidates"], cal_rerun["counties"]["candidates"], cal_after["counties"]["candidates"]]}
    t2b, t2a = lab["42"]["spearman_before"], lab["42"]["spearman_after"]
    g["T2_label_check_PA"] = {"before": t2b, "after": t2a, "not_worse": t2a <= t2b, "improves": t2a < t2b,
                              "NH_reported": {"before": lab["33"]["spearman_before"], "after": lab["33"]["spearman_after"], "n": lab["33"]["n"]}}
    agg = sum(math.log(r["is_ratio"]) for r in ret) / len(ret)
    g["T3_retrocasts_mean_log_is_ratio"] = {"value": agg, "not_worse": agg <= 0, "improves": agg < 0}
    target_ok = any(g[k]["improves"] for k in ("T1_calibration", "T2_label_check_PA", "T3_retrocasts_mean_log_is_ratio")) and \
        all(g[k]["not_worse"] for k in ("T1_calibration", "T2_label_check_PA", "T3_retrocasts_mean_log_is_ratio"))
    # No worse elsewhere.
    g["N1_retrocasts"] = {"rows": [{"case": r["case"], "is_ratio": r["is_ratio"], "inside_before": r["before"]["inside_80"], "inside_after": r["after"]["inside_80"]} for r in ret],
                          "pass": all(r["is_ratio"] <= RETRO_RATIO and (r["after"]["inside_80"] or not r["before"]["inside_80"]) for r in ret)}
    n2 = []
    for f in STATES:
        b, a = hl[f]["before"]["labels"], hl[f]["after"]["labels"]
        for k in sorted(set(b) | set(a)):
            nb, na = b.get(k, 0), a.get(k, 0)
            n2.append({"state": f, "label": k, "before": nb, "after": na, "ok": abs(na - nb) <= max(LABEL_FLOOR[0] * nb, LABEL_FLOOR[1])})
    g["N2_label_counts"] = {"rows": n2, "pass": all(r["ok"] for r in n2)}
    n3 = []
    for f in STATES:
        b, a = hl[f]["before"], hl[f]["after"]
        for s in ("adu_benchmark", "missing_middle_benchmark", "tod_benchmark"):
            if s not in b:
                continue
            r50 = a[s]["p50"] / b[s]["p50"] if b[s]["p50"] else 1.0
            ok50 = PENCIL_BAND[0] <= r50 <= PENCIL_BAND[1] or abs(a[s]["p50"] - b[s]["p50"]) <= PENCIL_SMALL
            wb = math.log(max(b[s]["p90"], 1) / max(b[s]["p10"], 1)); wa = math.log(max(a[s]["p90"], 1) / max(a[s]["p10"], 1))
            okw = (WIDTH_BAND[0] <= wa / wb <= WIDTH_BAND[1]) if wb > 0 else True
            n3.append({"state": f, "result": s, "before": b[s], "after": a[s], "p50_ratio": r50, "width_ratio": wa / wb if wb > 0 else None, "ok": ok50 and okw})
        for s in ("parking_benchmark", "fee_benchmark", "fee_companion_documented_fees"):
            if s in b:
                n3.append({"state": f, "result": s, "before": b[s], "after": a[s], "ok": within(b[s]["p50"], a[s]["p50"], FLAT_TOL, 2)})
        for s in ("baseline", "net_homes"):
            n3.append({"state": f, "result": s, "before": b[s], "after": a[s], "ok": within(b[s]["p50"], a[s]["p50"], NET_TOL, 0)})
    g["N3_results"] = {"rows": n3, "pass": all(r["ok"] for r in n3)}
    hb = json.loads(sp.run(["git", "show", "db14329:validation/humming.json"], cwd=ROOT, capture_output=True, text=True, check=True).stdout)
    ha = load(ROOT / "validation/humming.json")
    order = {s: i for i, s in enumerate(["met", "not yet measurable", "not met"])}
    sb, sa = {c["id"]: c["status"] for c in hb["criteria"]}, {c["id"]: c["status"] for c in ha["criteria"]}
    worse = [k for k in sb if order.get(sa.get(k), 9) > order.get(sb[k], 9)]
    g["N4_humming"] = {"before": {c["id"]: c["status"] for c in hb["criteria"]}, "after": {c["id"]: c["status"] for c in ha["criteria"]}, "worse": worse, "pass": not worse}
    gd = {m: load(OUT / f"golden_diff_{m}.json") for m in ("live", "fixtures")}
    n5 = {m: {k: (v["pass"] if v.get("masked") else v["other_count"] == 0) for k, v in d["states"].items()} for m, d in gd.items()}
    # Reported beside the registered rule (not gating): are the unexpected paths only the report-only rent and price block,
    # which reads the ADU, missing-middle and TOD increments (left off the registered list)?
    rpe = {m: {k: v.get("other_only_rent_price_effects") for k, v in d["states"].items()} for m, d in gd.items()}
    g["N5_golden_field_diff"] = {"by_mode": n5, "pass": all(all(x.values()) for x in n5.values()),
                                 "unexpected_paths_only_rent_price_effects": rpe}
    nw = all(g[k]["pass"] for k in ("N1_retrocasts", "N2_label_counts", "N3_results", "N4_humming", "N5_golden_field_diff"))
    g["manual_checks"] = "make test, make golden, make golden-ci, make humming, make rules-check: run by hand, recorded in the close"
    g["decision"] = "ADOPT" if target_ok and nw else "REJECT"
    g["targets_pass"], g["no_worse_pass"] = target_ok, nw
    (OUT / "result.json").write_text(json.dumps(g, indent=1, default=str) + "\n")
    print(json.dumps({k: (v.get("pass", v.get("improves")) if isinstance(v, dict) else v) for k, v in g.items()}, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["headlines", "labels", "retro", "goldendiff", "gates"])
    ap.add_argument("--mode", choices=["live", "fixtures"], default="live")
    ap.add_argument("--before", type=Path)
    ap.add_argument("--after", type=Path)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    {"headlines": cmd_headlines, "labels": cmd_labels, "retro": cmd_retro, "goldendiff": cmd_goldendiff, "gates": cmd_gates}[a.cmd](a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
