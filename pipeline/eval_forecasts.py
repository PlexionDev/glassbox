"""Saved forecasts for the evaluation contract (docs/MODEL-V2-SPEC.md P0; validation/eval_contract.json).

What:   Writes the forecasts behind every number in the contract to data/eval/<test>/ (git-ignored) and records each
        file's SHA-256, size, generating command, code commit and reproduction result in the committed manifest
        validation/eval_forecasts_manifest.json. Every save is a REPRODUCTION of a stored score with its recorded seed and
        code, never a new score: the reproduced numbers must equal the stored ones exactly, or the save stops, records the
        mismatch in the manifest and leaves the stored score untouched.
Steps:  backtest   cli/baseline-backtest.ts --eval-forecasts on the two commands behind the humming back-test cells (all
                   origins with the builder rule; rolling origins); the run's other outputs must be byte-identical to the
                   committed validation files (paths in the humming rows file excepted).
        cycle      the E-108b back-test rows file (validation/baseline_cycle_bias.json records its SHA-256): re-run with
                   the recorded command and kept only if its SHA-256 equals the recorded one.
        placebo    E-107's placebo effects (humming criterion 7 via E-108c): the seeded E-107 re-run must reproduce its
                   results and the E-108c power document exactly.
        e177       E-177's held-out district-split forecasts (seed 177, 2,000 simulations per county, the scorer's own
                   draw order): per unit the 80% range, a 5% quantile grid, the forecast CDF just below and at the actual
                   share and the randomisation draw of the randomized PIT; plus the D-229 district ranges of the
                   Pennsylvania bill runs it was finalized on (Pennsylvania only).
        turbo      T3 (E-174) and T3b (E-178): the score pass re-run from the stored draws in scratch checkouts of the
                   recorded commit (--scratch, prepared by the caller: t3 a worktree with this branch's cli/turbo-t3.ts;
                   t3b a fresh local repository of the recorded tree with tools/eval/t3b_dump.patch applied), with the
                   write-only forecast dump (EVAL_FORECASTS_OUT); kept only if the results file is byte-identical to
                   the committed one.
Seals:  No new look at sealed data: each step re-runs a score that was already taken, on the rows it was taken on; sealed
        county-years and places are dropped by the same code as before; masked states (D-157) are never run by T3/T3b
        or E-177, and their back-test rows are saved but never printed (pass/fail and hashes only).
Usage:  uv run --frozen python -m pipeline.eval_forecasts backtest | cycle | placebo | e177 --runs-dir DIR | turbo --scratch DIR
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
import shutil
import subprocess
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "data/eval"
MANIFEST = ROOT / "validation/eval_forecasts_manifest.json"
EP = "data/asof/ca_adu_2017/permits_county_annual.parquet"
# --pre-d324: these files are freeze-3 records, reproduced byte for byte as written (D-324)
BT = ["node", "cli/baseline-backtest.ts", "--early-permits", EP, "--exclude-sealed", "--calibrate-from", "validation/baseline_backtest.json", "--pre-d324"]
BT_RUNS = {
    "backtest_loo": {
        "args": ["--origins", "2010,2011,2012,2013,2014,2016,2018,2019", "--loo", "--rows", "no", "--builder-rule", "validation/builder_rule.json"],
        "out": "validation/baseline_benchmarks_builder.json", "humming": "validation/baseline_humming_rows_builder.json"},
    "backtest_rolling": {
        "args": ["--origins", "2016,2018,2019", "--loo-rolling", "--rows", "no"],
        "out": "validation/baseline_benchmarks_rolling.json", "humming": "validation/baseline_humming_rows_rolling.json"},
}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def head() -> str:
    """The commit that runs: the tracked tree must be clean, so the recorded commit is the code that ran."""
    dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    if [x for x in dirty if x[3:] != str(MANIFEST.relative_to(ROOT))]:  # the manifest itself is written by the saves
        raise SystemExit("uncommitted tracked changes: commit first, so the manifest's code_commit names the code that ran")
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def load_manifest() -> dict:
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text())
    return {"description": "SHA-256 manifest of the saved forecasts behind validation/eval_contract.json (files under data/eval/, git-ignored). "
                           "Written by pipeline/eval_forecasts.py; read by pipeline/eval_recompute.py (make eval-recompute), which refuses a file whose hash differs.",
            "files": {}, "reproductions": {}}


def record(test: str, files: dict[str, Path], repro: dict) -> None:
    m = load_manifest()
    for key, p in files.items():
        m["files"][key] = {"path": str(p.relative_to(ROOT)), "sha256": sha(p), "bytes": p.stat().st_size,
                           "content_sha256": hashlib.sha256(gzip.decompress(p.read_bytes())).hexdigest(), "test": test}
    m["reproductions"][test] = repro
    m["files"] = dict(sorted(m["files"].items()))
    m["reproductions"] = dict(sorted(m["reproductions"].items()))
    MANIFEST.write_text(json.dumps(m, indent=1) + "\n")


def mismatch(test: str, repro: dict, what: str) -> None:
    """Record a reproduction mismatch (the stored score is never replaced) and stop."""
    repro = {**repro, "reproduced_exactly": False, "mismatch": what}
    m = load_manifest()
    m["reproductions"][test] = repro
    MANIFEST.write_text(json.dumps(m, indent=1) + "\n")
    raise SystemExit(f"{test}: reproduction does not match the stored score ({what}); recorded in {MANIFEST.relative_to(ROOT)}; stored score untouched")


# --------------------------------------------------------------------------- baseline back-test (humming criteria 1-4)


def cmd_backtest() -> None:
    tmp = ROOT / "outputs/eval_repro"
    tmp.mkdir(parents=True, exist_ok=True)
    for test, spec in BT_RUNS.items():
        out, hr, fc = tmp / Path(spec["out"]).name, tmp / Path(spec["humming"]).name, EVAL / test / "forecasts.jsonl.gz"
        fc.parent.mkdir(parents=True, exist_ok=True)
        cmd = [*BT, *spec["args"], "--out", str(out.relative_to(ROOT)), "--humming-rows", str(hr.relative_to(ROOT)), "--eval-forecasts", str(fc.relative_to(ROOT))]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode:
            raise SystemExit(f"{test}: back-test failed\n{p.stderr[-2000:]}")
        repro = {"command": " ".join([*BT, *spec["args"], "--out", spec["out"], "--humming-rows", spec["humming"], "--eval-forecasts", str(fc.relative_to(ROOT))]),
                 "code_commit": head(), "seed": "assumptions/baseline.yaml seed (production)",
                 "check": f"{spec['out']} byte-identical; {spec['humming']} identical except its recorded main_output path"}
        if out.read_bytes() != (ROOT / spec["out"]).read_bytes():
            mismatch(test, repro, f"{spec['out']} differs")
        a, b = json.loads(hr.read_text()), json.loads((ROOT / spec["humming"]).read_text())
        a["main_output"] = b["main_output"]
        if a != b:
            mismatch(test, repro, f"{spec['humming']} differs")
        if test == "backtest_loo":  # the E-058 table and its humming rows (recomputed from these forecasts without the builder)
            e058, e058h = tmp / "baseline_benchmarks.json", tmp / "baseline_humming_rows.json"
            cmd = [*BT, *[x for x in spec["args"] if x not in ("--builder-rule", "validation/builder_rule.json")],
                   "--out", str(e058.relative_to(ROOT)), "--humming-rows", str(e058h.relative_to(ROOT))]
            p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
            if p.returncode:
                raise SystemExit(f"{test}: E-058 back-test failed\n{p.stderr[-2000:]}")
            a2, b2 = json.loads(e058h.read_text()), json.loads((ROOT / "validation/baseline_humming_rows.json").read_text())
            a2["main_output"] = b2["main_output"]
            if e058.read_bytes() != (ROOT / "validation/baseline_benchmarks.json").read_bytes() or a2 != b2:
                mismatch(test, repro, "the E-058 table or its humming rows differ")
            repro["check"] += "; the same command without --builder-rule reproduces validation/baseline_benchmarks.json byte-identically and validation/baseline_humming_rows.json (path excepted)"
        record(test, {test: fc}, {**repro, "reproduced_exactly": True})
        print(f"{test}: reproduced exactly; saved {fc.relative_to(ROOT)}")


# --------------------------------------------------------------------------- E-108b cycle bias (humming criterion 4)


def cmd_cycle() -> None:
    from pipeline import cycle_bias
    want = json.loads(cycle_bias.DEST.read_text())["rows_file_sha256"]
    tmp = ROOT / "outputs/eval_repro/backtest_2005_2020.json"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.run([*cycle_bias.COMMAND, "--out", str(tmp.relative_to(ROOT))], cwd=ROOT, capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(f"cycle: back-test failed\n{p.stderr[-2000:]}")
    repro = {"command": " ".join(cycle_bias.COMMAND) + " --out <rows file>", "code_commit": head(), "recorded_rows_sha256": want,
             "check": "rows file SHA-256 equals validation/baseline_cycle_bias.json rows_file_sha256"}
    got = sha(tmp)
    if got != want:
        mismatch("cycle_bias", {**repro, "reproduced_rows_sha256": got}, "rows file SHA-256 differs from the recorded one")
    dest = EVAL / "cycle_bias/backtest_2005_2020.json.gz"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(gzip.compress(tmp.read_bytes(), compresslevel=9, mtime=0))
    record("cycle_bias", {"cycle_bias": dest}, {**repro, "reproduced_exactly": True})
    print(f"cycle_bias: reproduced exactly (rows SHA-256 {got[:12]}); saved {dest.relative_to(ROOT)}")


# --------------------------------------------------------------------------- E-177 district split


def e177_units() -> list[dict]:
    """score_e177's loop (pipeline/district_allocation.py), unchanged in draw order, keeping each unit's forecast."""
    from pipeline import district_allocation as da
    rep = json.loads(da.OUT_E177.read_text())
    sims_n = da.E176_SIMS
    df = da.read_places(range(da.SCORE_WINDOW[0], da.SCORE_WINDOW[1] + 1))
    cls = da.county_class()
    units = da.wholly_in_one_district()
    rng = random.Random(da.E177_SEED)
    out = []
    for county, g in sorted(da.shares_start(df, da.SCORE_WINDOW).group_by("county"), key=lambda x: x[0]):
        rows = sorted(g.to_dicts(), key=lambda r: r["place"])
        test = [i for i, r in enumerate(rows) if r["fips_place"] in units]
        if not test:
            continue
        c = cls.get(county[0], "rural")
        ab = tuple(rep["zero_logit"].get(c, rep["zero_logit"]["all"]))
        kap = rep["kappa_positive"].get(c, rep["kappa_positive"]["all"])
        if county[0] in da.E177_BASIS:
            inside = [j for j, r in enumerate(rows) if r["fips_place"] in da.E177_BASIS[county[0]]]
            outside = [j for j in range(len(rows)) if j not in inside]
            sims = da._sim_components(rows, [x for x in (outside, inside) if x], ab, kap, rng, sims_n)
        else:
            sims = da._simulate_county(rows, ab, kap, rng, sims_n)
        for i in test:
            xs = sorted(sim[i] for sim in sims)
            s = rows[i]["s"]
            below = sum(1 for x in xs if x < s - 1e-12) / sims_n
            at_or_below = sum(1 for x in xs if x <= s + 1e-12) / sims_n
            v = rng.random()
            out.append({"county": county[0], "cls": c, "st": county[0][:2], "place": rows[i]["fips_place"], "s": s, "units": rows[i]["units"],
                        "below": below, "at_or_below": at_or_below, "v": v,
                        "lo": xs[int(0.1 * sims_n)], "hi": xs[int(0.9 * sims_n) - 1],
                        "grid": [xs[min(sims_n - 1, int(k * 0.05 * sims_n))] for k in range(1, 20)]})
    return out


def e177_summary(units: list[dict]) -> dict:
    """score_e177's summaries (pipeline/district_allocation.py) from saved unit forecasts."""
    import math
    rows = [(u["cls"], u["st"], 0.1 <= u["below"] + u["v"] * (u["at_or_below"] - u["below"]) <= 0.9, u["units"] > 0,
             u["lo"] - 1e-12 <= u["s"] <= u["hi"] + 1e-12) for u in units]

    def summary(sel):
        n = len(sel)
        if not n:
            return {"n": 0, "untested": True, "within_margin": False, "within_2se": False}
        cov = sum(r[2] for r in sel) / n
        by_state = defaultdict(list)
        for r in sel:
            by_state[r[1]].append(r[2])
        se = math.sqrt(sum(sum(h - cov for h in hs) ** 2 for hs in by_state.values())) / n
        dist = max(0.0, 0.70 - cov, cov - 0.90)
        return {"n": n, "coverage_80": round(cov, 4), "se_state_clustered": round(se, 4), "distance_outside_70_90": round(dist, 4),
                "within_margin": dist <= 0.02 + 1e-12, "within_2se": dist <= 2 * se + 1e-12,
                "d191_own_se_beside": {"tolerance": round(se, 4), "within": dist <= se + 1e-12}}

    res = {"all": summary(rows)}
    for c in ("rural", "suburban", "urban"):
        res[c] = summary([r for r in rows if r[0] == c])
    pos = [r for r in rows if r[3]]
    zer = [r for r in rows if not r[3]]
    return {"primary_randomized_pit": res,
            "reported_not_gated": {"closed_interval_80_units_with_permits": {"n": len(pos), "coverage_80": round(sum(r[4] for r in pos) / len(pos), 4) if pos else None},
                                   "zero_permit_units": {"n": len(zer), "closed_interval_hit_rate": round(sum(r[4] for r in zer) / len(zer), 4) if zer else None,
                                                         "randomized_pit_hit_rate": round(sum(r[2] for r in zer) / len(zer), 4) if zer else None}},
            "coverage_pass": all(v["within_margin"] and v["within_2se"] for v in res.values())}


def e177_d229(runs_dir: Path) -> dict:
    """The district ranges finalize_e177 compared (ADU all types, both chambers) and the run checks it read."""
    out = {"runs": {}, "districts": {}}
    for bill in ("pa_hb2186", "pa_sb1346"):
        p = runs_dir / bill / "run_42.json"
        di = json.loads(p.read_text())["district_increments"]
        out["runs"][bill] = {"sha256": sha(p), "experiment": (di.get("allocation_uncertainty") or {}).get("experiment"),
                             "districts_sum_to_state_per_draw": di["checks"]["districts_sum_to_state_per_draw"],
                             "districts_sum_to_county_per_draw": (di.get("allocation_uncertainty") or {}).get("districts_sum_to_county_per_draw")}
        for ch in ("lower", "upper"):
            for r in di[ch]:
                q = (r["homes_added_five_year"].get("adu_all_types") or {}).get("homes_added_five_year")
                out["districts"].setdefault(f"{ch}|{r['district']}", {})[bill] = None if not q else {k: q[k] for k in ("p10", "p50", "p90")}
    return out


def cmd_e177(runs_dir: str) -> None:
    from pipeline import district_allocation as da
    stored = json.loads(da.OUT_E177.read_text())["score"]
    units = e177_units()
    got = e177_summary(units)
    repro = {"command": "uv run --frozen python -m pipeline.eval_forecasts e177 (score_e177's loop, seed 177, 2,000 simulations per county)",
             "code_commit": head(), "seed": da.E177_SEED, "check": "primary_randomized_pit, reported_not_gated and coverage_pass equal validation/district_allocation_e177.json score"}
    for k in ("primary_randomized_pit", "reported_not_gated", "coverage_pass"):
        if got[k] != stored[k]:
            mismatch("e177", repro, f"score.{k} differs")
    d = EVAL / "e177"
    d.mkdir(parents=True, exist_ok=True)
    fu = d / "units.jsonl.gz"
    fu.write_bytes(gzip.compress(("\n".join(json.dumps(u) for u in units) + "\n").encode(), compresslevel=9, mtime=0))
    fd = d / "d229_districts.json.gz"
    fd.write_bytes(gzip.compress((json.dumps(e177_d229(Path(runs_dir)), sort_keys=True) + "\n").encode(), compresslevel=9, mtime=0))
    record("e177", {"e177_units": fu, "e177_d229": fd},
           {**repro, "reproduced_exactly": True, "d229_runs_dir": stored["d229"]["runs_dir"],
            "d229_source": "the Pennsylvania bill runs finalize_e177 read (outputs/e177_d229 of the stageG/e177 checkout; their SHA-256 recorded inside the saved file at save time, none was recorded at score time)"})
    print(f"e177: reproduced exactly ({len(units)} units); saved {fu.relative_to(ROOT)}, {fd.relative_to(ROOT)}")


# --------------------------------------------------------------------------- E-107 placebos (humming criterion 7, E-108c)


def cmd_placebo() -> None:
    """E-107 re-run at its scored code and seed (pipeline/e108c_placebo_power.rerun_e107, which refuses unless it
    reproduces validation/experiments/e107/results.json exactly), keeping every case's eligible placebo effects; the
    E-108c document rebuilt from them must equal validation/experiments/e108c/power.json exactly."""
    from pipeline import e108c_placebo_power as pw
    repro = {"command": "uv run --frozen python -m pipeline.eval_forecasts placebo (pipeline.e107_pooled.run, seed 107; E-108c build, seed 108)",
             "code_commit": head(), "seed": {"e107": 107, "e108c": pw.SEED},
             "check": "the re-run reproduces validation/experiments/e107/results.json (cases and pools, both variants) and the E-108c document built from the saved placebos equals validation/experiments/e108c/power.json"}
    captured = pw.rerun_e107()
    if pw.build(captured) != json.loads(pw.OUT.read_text()):
        mismatch("e107_placebos", repro, "validation/experiments/e108c/power.json differs")
    d = EVAL / "e107_placebos"
    d.mkdir(parents=True, exist_ok=True)
    f = d / "placebos.json.gz"
    doc = {f"{c}|{v}": x for (c, v), x in sorted(captured.items())}
    f.write_bytes(gzip.compress((json.dumps(doc) + "\n").encode(), compresslevel=9, mtime=0))
    record("e107_placebos", {"e107_placebos": f}, {**repro, "reproduced_exactly": True})
    print(f"e107_placebos: reproduced exactly ({len(doc)} case-variants); saved {f.relative_to(ROOT)}")


# --------------------------------------------------------------------------- T3 and T3b (turbocharger, shelved)

TURBO = {"t3": {"test": "t3_e174", "cli": "cli/turbo-t3.ts", "results": "validation/turbo/t3_results.json", "dir": "outputs/turbo/t3",
                "recorded_commit": "d7647017", "checkout_fields": []},
         # T3b's score pass refuses a dirty tree or a dependency changed since its registration commit (provenance guard), so
         # its re-run uses a fresh local repository holding the recorded commit's tree plus the dump lines in one commit: the
         # results then name that commit in code_commit and registration_commit, the only fields allowed to differ.
         # The dump lines for T3b live in tools/eval/t3b_dump.patch (applied only in that scratch repository), so
         # cli/turbo-t3b.ts on the branch stays as registered and its guard keeps passing.
         "t3b": {"test": "t3b_e178", "cli": "cli/turbo-t3b.ts", "results": "validation/turbo/t3b_results.json", "dir": "outputs/turbo/t3b",
                 "recorded_commit": "34589be9", "checkout_fields": ["code_commit", "registration_commit"]}}


def cmd_turbo(scratch: str, only: str | None = None) -> None:
    """scratch/<t3|t3b>: a checkout of the recorded scoring commit's tree with the stored draws in outputs/turbo/ and this
    branch's cli file copied in (prepared by the caller): t3 a git worktree at the commit; t3b a fresh local repository
    (see TURBO). Every tracked file must equal the recorded commit's except the cli file, which may differ only by added
    lines (the write-only dump); both are checked here and the added lines' SHA-256 recorded."""
    import os
    for key, t in TURBO.items():
        if only and key != only:
            continue
        wt = Path(scratch) / key
        code = subprocess.run(["git", "rev-parse", "HEAD"], cwd=wt, capture_output=True, text=True, check=True).stdout.strip()
        ls = lambda cwd, rev: dict(x.split("\t", 1)[::-1] for x in subprocess.run(["git", "ls-tree", "-r", rev], cwd=cwd, capture_output=True, text=True, check=True).stdout.splitlines())
        want = ls(ROOT, t["recorded_commit"])
        if t["checkout_fields"]:  # fresh repository: compare its committed tree with the recorded commit's
            have = ls(wt, "HEAD")
            if set(have) != set(want) or any(have[f] != want[f] for f in want if f != t["cli"]):
                raise SystemExit(f"{key}: the scratch repository's tree differs from {t['recorded_commit']} beyond {t['cli']}")
            base = subprocess.run(["git", "show", f"{t['recorded_commit']}:{t['cli']}"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
            (Path(scratch) / f"{key}_recorded_cli.ts").write_text(base)
            diff = subprocess.run(["git", "diff", "--no-index", "--unified=0", "--", str(Path(scratch) / f"{key}_recorded_cli.ts"), str(wt / t["cli"])],
                                  capture_output=True, text=True).stdout
        else:
            if code[:len(t["recorded_commit"])] != t["recorded_commit"]:
                raise SystemExit(f"{key}: the scratch checkout is at {code}, not {t['recorded_commit']}")
            if subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=wt, capture_output=True, text=True, check=True).stdout.strip() not in ("", f"M {t['cli']}"):
                raise SystemExit(f"{key}: the scratch checkout has changes other than {t['cli']}")
            diff = subprocess.run(["git", "diff", "--unified=0", "--", t["cli"]], cwd=wt, capture_output=True, text=True, check=True).stdout
        body = [x for x in diff.splitlines() if x[:1] in "+-" and not x.startswith(("+++", "---"))]
        if any(x.startswith("-") for x in body):
            raise SystemExit(f"{key}: {t['cli']} differs from the recorded commit by more than added lines")
        stored_inputs = {f.name: sha(f) for f in sorted((wt / t["dir"]).iterdir()) if f.name.startswith(("draws_", "fitted", "centre", "stable"))}
        stored_inputs["outputs/g0/bt_rows.json"] = sha(wt / "outputs/g0/bt_rows.json")
        dump = wt / "outputs/eval_dump"
        if dump.exists():
            shutil.rmtree(dump)
        dump.mkdir(parents=True)
        env = {**os.environ, "EVAL_FORECASTS_OUT": str(dump)}
        repro = {"command": f"EVAL_FORECASTS_OUT=<dir> node {t['cli']} --pass {'ktest, then --pass ' if key == 't3' else ''}score (stored draws in {t['dir']})",
                 "code_commit": t["recorded_commit"] + (f" (tree; run in a fresh local repository, commit {code}, holding that tree plus the dump lines)" if t["checkout_fields"] else ""), "dump_lines_added_sha256": hashlib.sha256("\n".join(body).encode()).hexdigest(), "dump_lines_added": len(body),
                 "seed": json.loads((ROOT / t["results"]).read_text())["seed"], "stored_inputs_sha256": stored_inputs,
                 "check": f"{t['results']} written by the re-run is byte-identical to the committed file" + (f"; {t['dir']}/centre.json written by the k test re-run is byte-identical to the stored one" if key == "t3" else "")}
        if key == "t3":  # the pass-through k test (its numbers are in the results' pass_through block)
            centre = wt / t["dir"] / "centre.json"
            before = centre.read_bytes()
            p = subprocess.run(["node", t["cli"], "--pass", "ktest"], cwd=wt, capture_output=True, text=True, env=env)
            if p.returncode:
                raise SystemExit(f"{key}: k test pass failed\n{p.stderr[-2000:]}")
            if centre.read_bytes() != before:
                centre.write_bytes(before)
                mismatch(t["test"], repro, f"{t['dir']}/centre.json differs")
        p = subprocess.run(["node", t["cli"], "--pass", "score"], cwd=wt, capture_output=True, text=True, env=env)
        if p.returncode:
            raise SystemExit(f"{key}: score pass failed\n{p.stderr[-2000:]}")
        raw, stored = (wt / t["results"]).read_text(), json.loads((ROOT / t["results"]).read_text())
        named = {f: json.loads(raw).get(f) for f in t["checkout_fields"]}
        for f in t["checkout_fields"]:  # only these fields' text is swapped back before the byte comparison
            raw = raw.replace(f'"{f}": {json.dumps(named[f])}', f'"{f}": {json.dumps(stored[f])}', 1)
        if t["checkout_fields"]:
            repro["check"] = f"{t['results']} written by the re-run is byte-identical to the committed file once {', '.join(t['checkout_fields'])}, which name the scratch repository's commit, are swapped back"
            repro["fields_naming_the_checkout"] = named
            if raw != (ROOT / t["results"]).read_text():
                mismatch(t["test"], repro, f"{t['results']} differs")
        elif (wt / t["results"]).read_bytes() != (ROOT / t["results"]).read_bytes():
            mismatch(t["test"], repro, f"{t['results']} differs")
        d = EVAL / t["test"]
        d.mkdir(parents=True, exist_ok=True)
        srcs = {"rows": wt / t["dir"] / "rows.json", "extra": dump / "extra.json", **({"ktest": dump / "ktest.json"} if key == "t3" else {})}
        files = {}
        for name, src in srcs.items():
            dest = d / f"{name}.json.gz"
            dest.write_bytes(gzip.compress(src.read_bytes(), compresslevel=9, mtime=0))
            files[f"{t['test']}_{name}"] = dest
        record(t["test"], files, {**repro, "reproduced_exactly": True})
        print(f"{t['test']}: reproduced exactly; saved {', '.join(str(f.relative_to(ROOT)) for f in files.values())}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["backtest", "cycle", "e177", "placebo", "turbo"])
    ap.add_argument("--scratch", help="turbo: folder holding the t3 and t3b checkouts")
    ap.add_argument("--only", choices=list(TURBO), help="turbo: one of the two")
    ap.add_argument("--runs-dir", help="e177: the folder of the Pennsylvania bill runs E-177 was finalized on (pa_hb2186/, pa_sb1346/)")
    a = ap.parse_args()
    {"backtest": cmd_backtest, "cycle": cmd_cycle, "placebo": cmd_placebo}.get(a.step, lambda: None)()
    if a.step == "e177":
        if not a.runs_dir:
            raise SystemExit("e177 needs --runs-dir")
        cmd_e177(a.runs_dir)
    if a.step == "turbo":
        if not a.scratch:
            raise SystemExit("turbo needs --scratch")
        cmd_turbo(a.scratch, a.only)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
