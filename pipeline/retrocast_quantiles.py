"""E-108 (D-146): full quantiles for the scored tuning retrocasts, beside their frozen pre-registrations.

What:   For each scored tuning case, re-runs the registered as-of run from the pre-registration's pinned code commit
        and writes validation/retrocasts/<case>/quantiles.json: the forecast quantity's quantiles p05-p95 in 5-point
        steps (and the same for every reported-not-scored quantity). The pinned code is exported with `git archive`
        into outputs/e108/<case>/code (never checked out over this tree); the only change to it is OUTPUT_PATCH, two
        output-only lines: `range()` also returns the draws' quantiles, and `roundRange` carries them (rounded the
        same way). No draw, seed, setting or input changes. The run uses the registered command (prereg.json
        "reproduce", after the build step) on the registered as-of tables, whose checksums are checked first.
        A file is written only if the run ID and the forecast's p10, p50 and p90 equal the committed prereg.json
        exactly; otherwise the case is reported as a mismatch and nothing is written.
Why:    Paul (2026-10-17): "save full quantiles (at least deciles) for city and retrocast outputs so 50% coverage is
        measurable everywhere". Pre-registration files are frozen records (never edited); the quantiles go in a new
        file regenerated from the same pinned code and seed, shown to reproduce the registered range.
Scope:  The scored tuning cases only (TUNING_CASES). Fresh or sealed cases (Raleigh, Grand Rapids, Spokane, Montana)
        are never run here: they are not scored, and their own pre-registrations will carry quantiles (D-146). No
        outcome is read: the actual stays in the committed score.json.
Usage:  uv run --frozen python -m pipeline.retrocast_quantiles [--case <id> ...] [--check]
        --check re-runs and compares with the committed quantiles.json without writing.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from pipeline import retrocast as rc

ROOT = Path(__file__).resolve().parent.parent
TUNING_CASES = ["ca_adu_2017", "mpls_2040_2019", "nh_adu_2017", "portland_rip_2020", "houston_lot_size_2013", "austin_home_2023"]
NEVER = ("raleigh", "grand_rapids", "spokane", "montana")  # sealed or fresh: never regenerated (D-146)
KEYS = ("p10", "p50", "p90")

# The output-only patch applied to the pinned code: (file, exact line in the pinned file, replacement).
OUTPUT_PATCH = [
    ("model/src/stats.ts",
     "  return { p10: quantile(s, 0.1), p50: quantile(s, 0.5), p90: quantile(s, 0.9) };",
     "  return { p10: quantile(s, 0.1), p50: quantile(s, 0.5), p90: quantile(s, 0.9), quantiles: Object.fromEntries("
     "[0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95]"
     ".map((q) => [`p${String(Math.round(q * 100)).padStart(2, \"0\")}`, quantile(s, q)])) } as Range;"),
    ("cli/run.ts",
     "const roundRange = (r: Range) => ({ p10: Math.round(r.p10), p50: Math.round(r.p50), p90: Math.round(r.p90) });",
     "const roundRange = (r: Range) => ({ p10: Math.round(r.p10), p50: Math.round(r.p50), p90: Math.round(r.p90), "
     "...((r as any).quantiles ? { quantiles: Object.fromEntries(Object.entries((r as any).quantiles).map(([k, v]) => [k, Math.round(v as number)])) } : {}) });"),
]
PATCH_SHA = hashlib.sha256(json.dumps(OUTPUT_PATCH).encode()).hexdigest()


def _sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _committed_prereg(case_id: str) -> tuple[Path, dict]:
    p = ROOT / "validation/retrocasts" / case_id / "prereg.json"
    if not (p.exists() and rc._committed_unchanged(p)):
        raise SystemExit(f"{case_id}: prereg.json must be committed and unchanged")
    if not (p.parent / "score.json").exists():
        raise SystemExit(f"{case_id}: not scored; quantiles are regenerated for scored tuning cases only")
    return p, json.loads(p.read_text())


def _export(commit: str, work: Path) -> Path:
    code = work / "code"
    if code.exists():
        shutil.rmtree(code)
    code.mkdir(parents=True)
    arch = subprocess.run(["git", "archive", "--format=tar", commit], cwd=ROOT, capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(code)], input=arch, check=True)
    # Shared, read-only inputs: the same data and modules the registered run used (nothing under them is written).
    (code / "node_modules").symlink_to((ROOT / "node_modules").resolve())
    (code / "data").mkdir(exist_ok=True)
    for d in ("asof", "processed", "cache"):
        t = code / "data" / d
        if t.is_symlink() or t.exists():
            shutil.rmtree(t) if t.is_dir() and not t.is_symlink() else t.unlink()
        t.symlink_to((ROOT / "data" / d).resolve())
    return code


def _patch(code: Path, commit: str) -> None:
    for rel, old, new in OUTPUT_PATCH:
        f = code / rel
        s = f.read_text()
        if s.count(old) != 1:
            raise SystemExit(f"{commit[:8]}: output patch anchor not found once in {rel}")
        f.write_text(s.replace(old, new))


def _strip(x, drop=("quantiles", "run_id", "reproduce")):
    """The run with the added quantiles and the code-hash-bearing fields removed (for the output-only check)."""
    if isinstance(x, dict):
        return {k: _strip(v, drop) for k, v in x.items() if k not in drop}
    if isinstance(x, list):
        return [_strip(v, drop) for v in x]
    return x


def _pinned_extract(code: Path):
    """The pinned commit's retrocast.extract, loaded in-process. Its own imports (pipeline.http etc.) resolve to this
    tree's modules; extract itself uses none of them, so the registered quantity is read exactly as registered."""
    spec = importlib.util.spec_from_file_location("pinned_retrocast", code / "pipeline/retrocast.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.extract


def regenerate(case_id: str) -> dict:
    if any(x in case_id for x in NEVER):
        raise SystemExit(f"{case_id}: sealed or fresh cases are never regenerated (D-146)")
    if case_id not in TUNING_CASES:
        raise SystemExit(f"{case_id}: not a scored tuning case ({', '.join(TUNING_CASES)})")
    path, pre = _committed_prereg(case_id)
    case = json.loads((ROOT / "validation/retrocasts/cases" / f"{case_id}.json").read_text())
    if rc._case_sha(case_id) != pre["case_file_sha256"]:
        raise SystemExit(f"{case_id}: the case file is not the registered one")
    if case["label"] != "tuning":
        raise SystemExit(f"{case_id}: label {case['label']!r}, tuning cases only")
    # The registered as-of tables, unchanged.
    data = ROOT / "data/asof" / case_id
    man = json.loads((data / "asof_manifest.json").read_text())
    tables = {k: t["sha256"] for k, t in man["tables"].items()}
    if tables != pre["input_tables_sha256"]:
        raise SystemExit(f"{case_id}: as-of manifest checksums differ from the pre-registration")
    for k, sha in tables.items():
        f = data / f"{k}.parquet"
        if not f.exists() or _sha_file(f) != sha:
            raise SystemExit(f"{case_id}: {f.relative_to(ROOT)} is missing or differs from its registered checksum")
    work = ROOT / "outputs/e108" / case_id
    code = _export(pre["code_commit"], work)
    parts = pre.get("reproduce", "").split(" && ", 1)
    cmd = shlex.split(parts[1]) if len(parts) == 2 else []
    if cmd[:2] != ["node", "cli/run.ts"] or "--out-dir" not in cmd[:-1]:
        raise SystemExit(f"{case_id}: prereg.json 'reproduce' is not '<build> && node cli/run.ts ... --out-dir <dir> ...'")
    also_keys = list(pre.get("reported_not_scored", {}))
    if len(also_keys) != len(case.get("report_also", [])):
        raise SystemExit(f"{case_id}: reported_not_scored and the case's report_also differ in length")
    rekey = lambda f: "_".join(str(x) for x in (f["measure"], f.get("scenario"), f.get("geography"), *(f.get("years") or [])) if x)  # as prereg names them
    if [rekey(f) for f in case.get("report_also", [])] != also_keys:
        raise SystemExit(f"{case_id}: reported_not_scored keys do not match the case's report_also entries")

    def run_at(out: Path) -> tuple[dict, list[str]]:
        out.mkdir(parents=True, exist_ok=True)
        c = list(cmd)
        c[c.index("--out-dir") + 1] = str(out)
        p = subprocess.run(c, cwd=code, capture_output=True, text=True)
        if p.returncode not in (0, 2):  # 2 = napkin check outside its band (as at registration)
            raise SystemExit(f"{case_id}: run failed:\n{p.stderr[-3000:] or p.stdout[-3000:]}")
        return json.loads((out / f"run_{case['state']}.json").read_text()), c

    # 1. The pinned code as committed: its run ID (which hashes model/src) must equal the registered one.
    plain, _ = run_at(work / "run_pinned")
    # 2. The same code with the output-only patch: every output other than the added quantiles (and the run ID and
    #    reproduce block, which hash the patched source) must equal run 1.
    _patch(code, pre["code_commit"])
    run, cmd_used = run_at(work / "run_patched")
    out = work / "run_patched"
    pinned = _pinned_extract(code)
    checks, mismatches = {}, []

    def one(name: str, forecast: dict, registered: dict) -> dict:
        a, b = pinned(run, forecast), rc.extract(run, forecast)  # pinned extract for the registered range; current for quantiles
        q = b.get("quantiles")
        got = {k: a[k] for k in KEYS}
        reg = {k: registered[k] for k in KEYS}
        ok = got == reg and {k: b[k] for k in KEYS} == reg and q is not None and {k: q[k] for k in KEYS} == reg
        if not ok:
            mismatches.append(f"{name}: registered {reg}, regenerated {got}, quantiles {None if q is None else {k: q[k] for k in KEYS}}")
        checks[name] = ok
        return {"registered_80pct": reg, "quantiles": q, "p10_p50_p90_match": ok}

    forecast = one("forecast", case["forecast"], pre["forecast_80pct"])
    also = {k: one(k, f, pre["reported_not_scored"][k]) for k, f in zip(also_keys, case.get("report_also", []), strict=True)}
    run_id_ok = plain["run_id"] == pre["run_id"]
    if not run_id_ok:
        mismatches.append(f"run_id: registered {pre['run_id']}, pinned re-run {plain['run_id']}")
    same_outputs = _strip(plain) == _strip(run)
    if not same_outputs:
        mismatches.append("the patched run differs from the pinned run beyond the added quantiles")
    plain_ok = all({k: v for k, v in pinned(plain, f).items() if k in KEYS} == {k: r[k] for k in KEYS}
                   for f, r in [(case["forecast"], pre["forecast_80pct"])] + [(f, pre["reported_not_scored"][k]) for k, f in zip(also_keys, case.get("report_also", []), strict=True)])
    if not plain_ok:
        mismatches.append("the pinned re-run's p10/p50/p90 differ from the registration")
    res = {
        "description": "Full quantiles (p05-p95 in 5-point steps) of this case's registered forecast, regenerated from the "
                       "pre-registration's pinned code commit and seed with an output-only patch (E-108, D-146). "
                       "prereg.json and score.json are unchanged and remain the record; this file only adds quantiles.",
        "case_id": case_id, "experiment": "E-108", "decision": "D-146",
        "prereg_sha256": _sha_file(path), "code_commit": pre["code_commit"],
        "checks": {"pinned_rerun_run_id": plain["run_id"], "pinned_rerun_run_id_matches_prereg": run_id_ok,
                   "pinned_rerun_p10_p50_p90_match_prereg": plain_ok,
                   "patched_run_identical_to_pinned_rerun_except_quantiles": same_outputs,
                   "patched_run_id": run["run_id"], "patched_run_id_note": "differs by design: the run ID hashes model/src, which the output patch touches"},
        "command": " ".join(shlex.quote(x) for x in cmd_used).replace(str(out), "<out>"),
        "output_patch": {"sha256": PATCH_SHA, "what": "range() also returns the draws' quantiles (type 7, as p10/p50/p90); roundRange carries them, rounded the same way",
                         "lines": [{"file": f, "from": a, "to": b} for f, a, b in OUTPUT_PATCH]},
        "seed": "the pinned assumptions' seed (unchanged; same run ID)",
        "forecast_quantity": case["forecast"], "forecast": forecast, "reported_not_scored": also,
        "all_match": run_id_ok and plain_ok and same_outputs and all(checks.values()),
    }
    if mismatches:
        res["mismatches"] = mismatches
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", action="append", help="case id (repeatable; default every scored tuning case)")
    ap.add_argument("--check", action="store_true", help="compare with the committed quantiles.json; write nothing")
    a = ap.parse_args()
    bad = 0
    for cid in a.case or TUNING_CASES:
        res = regenerate(cid)
        dest = ROOT / "validation/retrocasts" / cid / "quantiles.json"
        text = json.dumps(res, indent=1, ensure_ascii=False) + "\n"
        f = res["forecast"]
        print(f"{cid}: match {res['all_match']}; registered {f['registered_80pct']}; p25-p75 "
              f"{(f['quantiles'] or {}).get('p25')}-{(f['quantiles'] or {}).get('p75')}")
        if not res["all_match"]:
            bad += 1
            print("  MISMATCH, not written: " + "; ".join(res["mismatches"]), file=sys.stderr)
            continue
        if a.check:
            same = dest.exists() and dest.read_text() == text
            print(f"  committed file {'identical' if same else 'DIFFERS'}")
            bad += not same
        else:
            dest.write_text(text)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
