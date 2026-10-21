"""`make eval-recompute`: every number in the evaluation contract recomputed from saved forecasts only (MODEL-V2-SPEC P0).

What:   Reads validation/eval_contract.json and validation/eval_forecasts_manifest.json, refuses any saved forecast file
        that is missing or whose SHA-256 differs from the manifest, then recomputes each test's scores from the saved
        forecasts alone (no model run, no data read):
          backtest_loo, backtest_rolling  cli/eval-recompute-backtest.ts (benchmark tables and humming cells);
          cycle_bias                      pipeline/cycle_bias.py summaries over the saved rows;
          humming                         pipeline/humming.py build() with the back-test and cycle inputs replaced by
                                          their recomputation (the rest of its inputs as committed);
          retrocasts                      the card's interval scores from the committed saved quantiles;
          t3_e174, t3b_e178               cli/eval-recompute-turbo.ts;
          e177                            pipeline/eval_forecasts.py e177_summary and the D-229 comparison;
          e107_placebos                   pipeline/e108c_placebo_power.build from the saved placebo effects.
        D-243: numbers tagged `standard` also print their D-211 and protocol v2 readings side by side (no verdict changes).
        Each listed number is compared with the stored value at its pointer: "number" and "block" must be equal,
        "subset" must equal on every key the recompute rebuilds (keys it does not rebuild are diagnostics, listed),
        "committed" is a number that is not a forecast score (placebo summaries, lever files, check records): it is
        rebuilt from its committed evidence and counted apart. The recomputed documents hold only rebuilt blocks.
        A mismatch is reported and fails the run; stored files are never written.
Masked: Washington, North Carolina, Michigan and Montana (D-157) appear only inside the back-test forecasts; for them
        the run prints pass/fail and a salted hash per state, never a value. Listed numbers are pooled figures.
Output: a pass/fail line per number, and outputs/eval_recompute/report.json (git-ignored).
Usage:  uv run --frozen python -m pipeline.eval_recompute [--test ID ...]
"""

from __future__ import annotations

import argparse
import copy
import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTRACT = ROOT / "validation/eval_contract.json"
MANIFEST = ROOT / "validation/eval_forecasts_manifest.json"
REPORT = ROOT / "outputs/eval_recompute/report.json"


def load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text())


def fpath(key: str) -> Path:
    return ROOT / json.loads(MANIFEST.read_text())["files"][key]["path"]


def verify_manifest(keys: set[str]) -> list[str]:
    """Every needed file present with its hash (the compressed file's, or its content's when only the compression
    differs), and its last save recorded as an exact reproduction."""
    m = json.loads(MANIFEST.read_text())
    files = m["files"]
    bad = []
    for k in sorted(keys):
        if k not in files:
            bad.append(f"{k}: not in the manifest")
            continue
        p = ROOT / files[k]["path"]
        if not p.exists():
            bad.append(f"{k}: {files[k]['path']} missing (python -m pipeline.eval_forecasts writes it)")
        elif hashlib.sha256(p.read_bytes()).hexdigest() != files[k]["sha256"] and \
                hashlib.sha256(gzip.decompress(p.read_bytes())).hexdigest() != files[k].get("content_sha256"):
            bad.append(f"{k}: {files[k]['path']} SHA-256 differs from the manifest")
        if (m["reproductions"].get(files[k]["test"]) or {}).get("reproduced_exactly") is not True:
            bad.append(f"{k}: its last save is not recorded as an exact reproduction (manifest reproductions.{files[k]['test']})")
    return bad


def node(*args: str) -> dict:
    p = subprocess.run(["node", *args], cwd=ROOT, capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(f"node {' '.join(args)} failed:\n{p.stderr[-2000:]}")
    return json.loads(p.stdout)


def gunzip_json(p: Path):
    return json.loads(gzip.decompress(p.read_bytes()))


def at(doc, pointer: list):
    """Follow a pointer; an object key selects the one list item whose fields equal it."""
    for k in pointer:
        if isinstance(k, dict):
            hit = [x for x in doc if all(x.get(a) == b for a, b in k.items())]
            if len(hit) != 1:
                raise KeyError(f"selector {k} matched {len(hit)} items")
            doc = hit[0]
        else:
            doc = doc[k]
    return doc


def subset_diff(rec, sto, path="") -> tuple[list[str], list[str]]:
    """(mismatches, stored-only keys) of a recomputed object against the stored one."""
    if isinstance(rec, dict) and isinstance(sto, dict):
        bad, extra = [], [f"{path}/{k}" for k in sto if k not in rec]
        for k in rec:
            if k not in sto:
                bad.append(f"{path}/{k}: not in the stored file")
                continue
            b, e = subset_diff(rec[k], sto[k], f"{path}/{k}")
            bad += b
            extra += e
        return bad, extra
    return ([] if rec == sto else [path or "/"]), []


# --------------------------------------------------------------------------- recomputations (file -> recomputed doc)

BT_FILES = {
    "loo": ("validation/baseline_benchmarks.json", "validation/baseline_humming_rows.json"),
    "loo_builder": ("validation/baseline_benchmarks_builder.json", "validation/baseline_humming_rows_builder.json"),
    "rolling": ("validation/baseline_benchmarks_rolling.json", "validation/baseline_humming_rows_rolling.json"),
}


def recompute_backtest() -> tuple[dict[str, dict], dict[str, dict]]:
    """(recomputed blocks only, per file; the committed files with those blocks replaced, as humming's inputs)."""
    rec, merged = {}, {}
    runs = {"loo": ("backtest_loo", []), "loo_builder": ("backtest_loo", ["--with-builder"]), "rolling": ("backtest_rolling", [])}
    for name, (key, extra) in runs.items():
        r = node("cli/eval-recompute-backtest.ts", "--forecasts", str(fpath(key)), *extra)
        bench, hum = BT_FILES[name]
        rec[bench], rec[hum] = dict(r["benchmarks"]), dict(r["humming"])
        merged[bench] = {**copy.deepcopy(load(bench)), **r["benchmarks"]}
        merged[hum] = {**copy.deepcopy(load(hum)), **r["humming"]}
    return rec, merged


def recompute_cycle() -> tuple[dict[str, dict], dict[str, dict]]:
    from pipeline import cycle_bias as cb
    bt = gunzip_json(fpath("cycle_bias"))
    rows = bt["rows"]
    windows = {}
    for w, spec in cb.WINDOWS.items():
        sub = [r for r in rows if r["o"] in spec["origins"]]
        windows[w] = {"label": spec["label"], "start_years": sorted({r["o"] for r in sub}),
                      "overall": cb.summarise(sub, f"{w}|all", w == "e058_existing"),
                      **{t: cb.summarise([r for r in sub if r["t"] == t], f"{w}|{t}", w == "e058_existing") for t in cb.TYPES}}
    bust, exp_, full = (windows[k]["overall"]["median_signed_log_error"] for k in ("bust", "expansion", "full_cycle"))
    statement = ("The baseline does not anticipate turns in the housing cycle: it ran high in the 2005–2009 bust and low in the "
                 f"2010s expansion; over the full cycle the bias is {full:+.3f} (median log error, + = model too low; "
                 f"bust {bust:+.3f}, expansion {exp_:+.3f}).")  # pipeline/cycle_bias.py main, unchanged
    rec = {"windows": windows, "statement": statement}
    f = "validation/baseline_cycle_bias.json"
    return {f: rec}, {f: {**copy.deepcopy(load(f)), **rec}}


def recompute_humming(replaced: dict[str, dict]) -> dict[str, dict]:
    """pipeline/humming.py build() with recomputed inputs; the committed file hashes its checks read are unchanged."""
    from pipeline import humming
    orig, orig_lf = humming._load, humming.leak_free_coverage
    humming._load = lambda rel: copy.deepcopy(replaced[rel]) if rel in replaced else orig(rel)

    def leak_free_coverage() -> dict:  # pipeline/humming.py leak_free_coverage, reading the recomputed table
        bb = humming._load("validation/baseline_benchmarks.json")
        bo, pools = bb["by_origin"], bb["settings"]["pools"]
        lf = [o for o in bo if pools.get(o) and all(int(x) + 5 <= int(o) for x in pools[o]["origins"])]
        num = sum(bo[o]["forecasters"]["model"]["coverage_80"] * bo[o]["counties"] for o in lf)
        den = sum(bo[o]["counties"] for o in lf)
        alln = sum(v["counties"] for v in bo.values())
        allc = sum(v["forecasters"]["model"]["coverage_80"] * v["counties"] for v in bo.values()) / alln
        keep = orig_lf()
        return {**keep, "origins": lf, "coverage_80": round(num / den, 3) if den else None, "county_rows": den, "all_origins_coverage_80": round(allc, 3)}
    humming.leak_free_coverage = leak_free_coverage
    try:
        doc = humming.build()
    finally:
        humming._load, humming.leak_free_coverage = orig, orig_lf
    plot = doc["criteria"][0].pop("plot")
    doc["criteria"][0]["plot_files"] = ["docs/humming/calibration.svg", "docs/humming/pit.svg"]
    doc["criteria"][0]["plot_data"] = plot
    return {"validation/humming.json": json.loads(json.dumps(doc, ensure_ascii=False))}


def recompute_placebo() -> dict[str, dict]:
    """E-108c rebuilt from the saved E-107 placebo effects (pipeline/e108c_placebo_power.build; its pool draws are
    rebuilt with E-107's seed and checked against the stored E-107 p and band)."""
    from pipeline import e108c_placebo_power as pw
    saved = gunzip_json(fpath("e107_placebos"))
    captured = {tuple(k.split("|", 1)): v for k, v in saved.items()}
    return {"validation/experiments/e108c/power.json": pw.build(captured)}


def standards_line(std: dict, got, stored_file: dict) -> str:
    """D-243: the number under both standards, side by side and labelled (no verdict changes)."""
    v2_nd = load("validation/eval_contract.json")["standards"]["v2_margin_not_declared"]
    if std["type"] in ("coverage_80", "coverage_50") and "row" in std:  # the scorecard's own readings (pipeline/humming.py)
        st = at(stored_file, std["row"])["standards"]
        k = std["type"][-2:]
        return f"D-211: {st['D-211'][k]} | v2: {st['protocol_v2'][k].removeprefix('v2: ')}"
    if std["type"] == "coverage_50":
        return "D-211: band 40-60% | v2: no target for 50% ranges"
    if std["type"] == "coverage_80":
        if "d211" in std:
            x = at(stored_file, std["d211"])
            d = f"D-211: {'pass' if x['within_margin'] and x['within_2se'] else 'fail'} (as registered: 70-90% or within 2 points and 2 SEs)"
        else:
            d = f"D-211: {'inside' if 0.70 <= got <= 0.90 else 'outside'} the 70-90% band"
        v = f"v2: {'inside' if 0.75 <= got <= 0.85 else 'outside'} the 75-85% target (point estimate)"
        return f"{d} | {v}"
    if "d211" in std:
        return f"D-211: {'pass' if at(stored_file, std['d211']) else 'fail'} (as registered) | {v2_nd}"
    return f"as scored: {std['as_scored']}; D-211: {std['d211_note']} | {v2_nd}"


def recompute_retrocasts() -> dict[str, dict]:
    from pipeline.retrocast import interval_score
    card = copy.deepcopy(load("validation/calibration_card.json"))
    for r in card["retrocasts"]:
        q = load(f"validation/retrocasts/{r['case']}/quantiles.json")["forecast"]["registered_80pct"]
        r["proper_scores"]["interval_score_80"] = round(interval_score(q, r["actual"]), 3)
    return {"validation/calibration_card.json": card}


def recompute_turbo(test: str) -> dict[str, dict]:
    t = {"t3_e174": ("validation/turbo/t3_results.json", True), "t3b_e178": ("validation/turbo/t3b_results.json", False)}[test]
    args = ["cli/eval-recompute-turbo.ts", "--rows", str(fpath(f"{test}_rows")), "--extra", str(fpath(f"{test}_extra"))]
    if t[1]:
        args += ["--ktest", str(fpath(f"{test}_ktest"))]
    r = node(*args)
    if r.get("pass_through") is None:
        r.pop("pass_through", None)
    return {t[0]: r}


def recompute_e177() -> dict[str, dict]:
    from pipeline.eval_forecasts import e177_summary
    units = [json.loads(x) for x in gzip.decompress(fpath("e177_units").read_bytes()).decode().splitlines() if x]
    s = e177_summary(units)
    d = gunzip_json(fpath("e177_d229"))
    exceed = []
    for key, b in sorted(d["districts"].items()):
        hb, sb = b.get("pa_hb2186"), b.get("pa_sb1346")
        if hb and sb:  # finalize_e177: both bills reach the district
            exceed += [f"{key} {q}" for q in ("p10", "p50", "p90") if sb[q] > hb[q]]
    runs = d["runs"]
    carries = all(r["experiment"] == "E-177" for r in runs.values())
    sums = all(all(r["districts_sum_to_state_per_draw"].values()) and all((r["districts_sum_to_county_per_draw"] or {"none": False}).values()) for r in runs.values())
    golden = all(m.get("exit") == 0 for m in load("validation/experiments/e177/golden_field_diff.json")["modes"].values())  # a check record
    score = {**s, "d229": {"count": len(exceed), "runs_carry_e177": carries}, "sums_per_draw_ok": sums, "golden_county_state_identical": golden,
             "pass": bool(s["coverage_pass"] and not exceed and carries and sums and golden)}
    return {"validation/district_allocation_e177.json": {"score": score}}


# --------------------------------------------------------------------------- masked states: pass/fail and hashes only


def masked_checks(rec: dict[str, dict]) -> list[dict]:
    from pipeline.no_inspection import mask_value, masked_fips
    out = []
    for fips in sorted(masked_fips()):
        ok, parts = True, []
        for _, hum in BT_FILES.values():
            if hum not in rec:
                continue
            a, b = rec[hum], load(hum)
            col = a["state_columns"].index("s")
            ra = [r for r in a["state_rows"] if r[col] == fips]
            rb = [r for r in b["state_rows"] if r[col] == fips]
            ca = {k: c["clusters"].get(fips) for k, c in a["cells"].items()}
            cbb = {k: c["clusters"].get(fips) for k, c in b["cells"].items()}
            ok &= ra == rb and ca == cbb
            parts.append(mask_value(fips, hum, [ra, ca]))
        out.append({"state": fips, "pass": ok, "hash": mask_value(fips, "eval_recompute", parts)})
    return out


# --------------------------------------------------------------------------- driver


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--test", action="append", help="only these tests (ids in validation/eval_contract.json)")
    a = ap.parse_args()
    contract = load("validation/eval_contract.json")
    tests = {k: v for k, v in contract["tests"].items() if not a.test or k in a.test}
    need = {k for v in tests.values() for k in (v["forecasts"] if isinstance(v["forecasts"], list) else [])}
    if "humming" in tests:
        need |= {"backtest_loo", "backtest_rolling", "cycle_bias"}
    bad = verify_manifest(need)
    if bad:
        print("saved forecasts not usable:\n  " + "\n  ".join(bad))
        return 1
    rec: dict[str, dict] = {}
    inputs: dict[str, dict] = {}  # humming's inputs: committed files with the recomputed blocks in place
    if {"backtest_loo", "backtest_rolling", "humming"} & set(tests):
        r, m = recompute_backtest()
        rec |= r
        inputs |= m
    if {"cycle_bias", "humming"} & set(tests):
        r, m = recompute_cycle()
        rec |= r
        inputs |= m
    if "retrocasts" in tests:
        rec |= recompute_retrocasts()
    if {"e107_placebos", "humming"} & set(tests):
        r = recompute_placebo()
        rec |= r
        inputs |= r
    if "humming" in tests:
        rec |= recompute_humming(inputs)
    for t in ("t3_e174", "t3b_e178"):
        if t in tests:
            rec |= recompute_turbo(t)
    if "e177" in tests:
        rec |= recompute_e177()

    results, fails = [], 0
    for tid, t in tests.items():
        for n in t["numbers"]:
            try:
                stored = at(load(n["file"]), n["pointer"])
            except (KeyError, IndexError, TypeError) as e:
                fails += 1
                results.append({"test": tid, "id": n["id"], "kind": n["kind"], "pass": False, "value": None, "error": f"stored pointer: {e}", "note": None})
                print(f"FAIL  {tid:17} {n['id']:36}  <- stored pointer: {e}")
                continue
            try:
                got = at(rec[n["file"]], n["pointer"])
            except (KeyError, IndexError, TypeError) as e:
                got, err = None, f"not recomputed ({e})"
            else:
                err = None
            if err is None and n["kind"] == "subset":
                diff, extra = subset_diff(got, stored)
                ok = not diff
                note = f"{len(extra)} stored-only diagnostic fields not rebuilt" if extra else None
                err = None if ok else f"differs at {diff[:3]}"
            else:
                ok = err is None and got == stored
                note = None
                if err is None and not ok:
                    err = "differs"
            fails += not ok
            shown = stored if n["kind"] == "number" and isinstance(stored, (int, float, str, bool)) and len(str(stored)) <= 200 else None
            std = standards_line(n["standard"], got if not isinstance(got, dict) else stored, load(n["file"])) if ok and n.get("standard") else None
            results.append({"test": tid, "id": n["id"], "kind": n["kind"], "pass": ok, "value": shown, "error": err, "note": note, "standards": std})
            print(f"{'PASS' if ok else 'FAIL'}  {tid:17} {n['id']:36} {'' if shown is None else shown}{'' if ok else '  <- ' + str(err)}{'  (' + note + ')' if note else ''}"
                  + (f"\n      {std}" if std else ""))
    masked = masked_checks(rec) if any(f in rec for f, _ in BT_FILES.values()) else []
    for m in masked:
        fails += not m["pass"]
        print(f"{'PASS' if m['pass'] else 'FAIL'}  masked state {m['state']}: back-test forecasts recompute their stored rows and cells (values withheld, D-157); {m['hash']}")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps({"contract_version": contract["version"], "numbers": results, "masked_states": masked,
                                  "passed": sum(r["pass"] for r in results), "failed": fails}, indent=1) + "\n")
    com = [r for r in results if r["kind"] == "committed"]
    print(f"\n{sum(r['pass'] for r in results if r['kind'] != 'committed')} of {len(results) - len(com)} contract numbers recompute from saved forecasts; "
          f"{sum(r['pass'] for r in com)} of {len(com)} non-forecast numbers recompute from their committed evidence; "
          f"masked-state checks {sum(m['pass'] for m in masked)} of {len(masked)}; report {REPORT.relative_to(ROOT)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
