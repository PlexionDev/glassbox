"""E-188 scoring (docs/FREEZE-4-REGISTRATION.md section 6; D-326): the one confirmation run, and the development runs.

What:   confirmation (`make e188-score`): REFUSES unless validation/accuracy/e188_scoring_unlock.json is valid
        (pipeline/e188_unlock.py) and validation/accuracy/e188_result.json does not exist yet (scored once). Then, once:
          1. checks the copied E-137 raw files against validation/accuracy/e188_inputs.json (SHA-256);
          2. pipeline/e188_pools.py build --mode confirmation (both windows);
          3. per window, the freeze-3 calibration rows at origins 1994 .. 2004 - h (cli/baseline-backtest.ts
             --e188-fit-window --rows yes), then the scored run at origins 1995-2004 with the rolling pool and --e188;
          4. pipeline/e188_gate.py on both windows -> validation/accuracy/e188_result.json (verdict, every check, the
             readings beside, ablations, unseen subset, humming criteria 1-4), with every command and file SHA-256.
        The calibration rows and back-test summaries go to validation/accuracy/e188/; the gate rows (over the 5 MB limit,
        RULES-GATE R4) to outputs/e188/confirmation/ (git-ignored), named by SHA-256 in the result, as data/eval is.
        development (`make e188-development`): the same chain on origins 2005-2020 (years 2 to 6: 2005-2019), already
        seen; county pools, fits and freeze-3 pools from origins 2005 on (the D-324 calibration rows,
        validation/scoring_v4/cal_*), no origin in 1995-2004 computed; -> validation/accuracy/e188_development.json,
        labelled development (seen). It shows the code works; it never sets a value or the verdict.
        Amendment 2 (DRAFT, D-327 pending): --development --amend2 NAME runs the same development chain for one point-rule
        alternative (pipeline/e188_pools.py ALTS) into outputs/e188/development_amend2/NAME/ and writes
        validation/accuracy/e188_amendment_2/development_NAME.json, never e188_development.json. Development only.
D-328 (an internal review, 2026-11-07):
        Specification. The confirmation plan builds the pools with the adopted specification read from the amendment files
          (pipeline/e188_unlock.py adopted_specification: the registered rule until a decided amendment adopts c5_half or
          c5_within, or the ratio_1993 state series); the unlock must name it, the amendment SHA-256s and the code
          manifest, and every reader re-checks them when it runs. No choice is hard-coded here (D-327 is pending).
        Scored once, crash included. Before any confirmation computation the scorer writes the start marker
          validation/accuracy/e188_scoring_started.json (HEAD, the unlock's SHA-256, the specification, the time) and
          prints its SHA-256, which the result records; the scoring commit commits it beside the result. The scorer
          refuses if the result exists, if the marker exists, or if outputs/e188/confirmation/ holds any file.
        Recovery (only after a crash, only by an explicit decision): Paul records a decision D-nnn in docs/DECISIONS.md and
          the file validation/accuracy/e188_scoring_recovery.json {"experiment": "E-188", "decision": "D-nnn",
          "marker_sha256": <SHA-256 of the marker left by the failed run>, "reason": ..., "disclosed_in": ...}. With it,
          and no result, the scorer moves the old marker to validation/accuracy/e188_scoring_started_<first 12 hex>.json
          and outputs/e188/confirmation/ to outputs/e188/confirmation_failed_<first 12 hex>/, writes a new marker that
          names the recovery, and runs once more. A recovery record matches one marker only, so it cannot be reused, and
          the result records the recovery (a rerun is a second look at the confirmation set and is disclosed as such).
D-327:  --development --amendment-spec validation/accuracy/e188_amendment_2.json runs the development chain for the
        specification that amendment names (draft included: point rule, state series, state regime, C5 gap, no-worse cap)
        into outputs/e188/development_amend2/adopted/ and validation/accuracy/e188_amendment_2/development_adopted.json.
        Report only. The confirmation gate always uses the adopted specification's cap (pipeline/e188_gate.py).
Usage:  uv run --frozen python -m pipeline.e188_score            (confirmation; refused until the scoring commit)
        uv run --frozen python -m pipeline.e188_score --development [--amend2 NAME | --amendment-spec FILE]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from pipeline import e188_gate
from pipeline.e188_unlock import CONFIRMATION, UNLOCK, adopted_specification, amendment_specification, pools_flags, unlock_problem

ROOT = Path(__file__).resolve().parent.parent
EP = "data/asof/ca_adu_2017/permits_county_annual.parquet"
RESULT = "validation/accuracy/e188_result.json"
STARTED = "validation/accuracy/e188_scoring_started.json"
RECOVERY = "validation/accuracy/e188_scoring_recovery.json"
CONF_OUT = "outputs/e188/confirmation"
DEV_RESULT = "validation/accuracy/e188_development.json"
WIN = {"h1_5": {"bridge": 0, "h": 5, "gate": "y1_5"}, "h2_6": {"bridge": 1, "h": 6, "gate": "y2_6"}}
BT = ["node", "cli/baseline-backtest.ts", "--early-permits", EP, "--exclude-sealed"]
MAX_COMMIT_BYTES = 5_000_000  # RULES-GATE R4


def sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def run(cmd: list[str], log: list[dict]) -> None:
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    log.append({"command": " ".join(cmd), "returncode": p.returncode})
    if p.returncode:
        raise SystemExit(f"{' '.join(cmd)}\nfailed:\n{p.stderr[-3000:]}")


def plan(mode: str, alt: str = "registered", spec: dict | None = None, name: str | None = None) -> dict:
    """Every command of a mode, in order, and the files they write (alt: an amendment 2 alternative, development only).
    Confirmation: the pools are built with the adopted specification (spec; default read from the amendment files).
    Development with name (D-327): the drafted specification spec, written under outputs/e188/development_amend2/<name>/."""
    py = ["uv", "run", "--frozen", "python", "-m"]
    if (alt != "registered" or name) and mode != "development":
        raise SystemExit("--amend2 / --amendment-spec: development only (the confirmation set is scored once, under the rule in force at the scoring commit)")
    if mode == "confirmation":
        spec = spec or adopted_specification(ROOT)
        flags = pools_flags(spec)
    elif name:
        flags = [*pools_flags(spec), "--name", name]
        alt = name
    else:
        spec, flags = None, (["--alt", alt] if alt != "registered" else [])
    out: dict = {"pools": [*py, "pipeline.e188_pools", "build", "--mode", mode, *flags], "windows": {}, "specification": spec}
    for w, spec in WIN.items():
        br = ["--bridge-years", str(spec["bridge"])] if spec["bridge"] else []
        odir = f"outputs/e188/{mode}" if alt == "registered" else f"outputs/e188/{mode}_amend2/{alt}"
        pools = f"{odir}/pools_{w}.json.gz"
        if mode == "confirmation":
            d = "validation/accuracy/e188"
            cal_os = list(range(1994, max(CONFIRMATION) - spec["h"] + 1))
            cal = f"{d}/cal_{w}.json"
            scored = list(CONFIRMATION)
            cmds = [[*BT, "--origins", ",".join(map(str, cal_os)), *br, "--e188-fit-window", "--rows", "yes", "--out", cal]]
            calib = [cal]
            rows = f"outputs/e188/confirmation/rows_{w}.jsonl.gz"  # over the 5 MB limit (R4): git-ignored, SHA-256 in the result, as data/eval
            main = f"{d}/backtest_{w}.json"
        else:
            d = odir
            scored = list(range(2005, 2021 if w == "h1_5" else 2020))
            calib = [f"validation/scoring_v4/cal_{w}_a.json", f"validation/scoring_v4/cal_{w}_b.json"]
            cmds = []
            rows = f"{d}/rows_{w}.jsonl.gz"
            main = f"{d}/backtest_{w}.json"
        cmds.append([*BT, "--origins", ",".join(map(str, scored)), *br, "--calibrate-from", ",".join(calib), "--loo-rolling", "--rows", "no",
                     "--out", main, "--e188", pools, "--e188-rows", rows])
        out["windows"][w] = {"commands": cmds, "calibration": calib, "rows": rows, "main": main, "pools": pools, "scored_origins": scored}
    return out


def pools_summary(path: Path) -> dict:
    """Per origin: beta and its fit rows for each variant, the share of rows with |k g| above log 2 (registration C4),
    the C2 fallbacks below the 200-row floor and the pool sizes (no outcome value)."""
    import gzip
    d = json.loads(gzip.decompress(path.read_bytes()))
    out = {"k": d["k"], "pool_first_origin": d["pool_first_origin"], "fit_first_origin": d["fit_first_origin"], "excluded_origins": d["excluded_origins"], "by_origin": {}}
    for o, e in d["origins"].items():
        p = e.get("pools")
        out["by_origin"][o] = {"rows": len(e["rows"]), "beta": {v: {"value": b["value"], "fit_rows": b["fit_rows"]} for v, b in e["beta"].items()},
                               "kg_over_log2_share": e["kg_over_log2_share"],
                               **({"pool_origins": [p["pool_origins"][0], p["pool_origins"][-1]], "county_pool_rows": {k: n for k, n in p["county"]["champion"]["n"].items()},
                                   "fallbacks_below_200": p["county"]["champion"]["fallbacks"], "state_pool_rows": p["state_rows"],
                                   "state_pool_origins": [p["state_pool_origins"][0], p["state_pool_origins"][-1]]} if p else {"pools": "none (no origin-safe pool yet): point forecasts only"})}
    return out


def _sha_abs(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def recovery_problem(root: Path, marker_sha: str) -> str | None:
    """None if validation/accuracy/e188_scoring_recovery.json is an explicit decision to recover from the marker with
    this SHA-256 (module header), else why not."""
    f = root / RECOVERY
    if not f.exists():
        return f"no {RECOVERY} (recovery needs an explicit decision)"
    try:
        rec = json.loads(f.read_text())
    except ValueError:
        return f"{RECOVERY} is not JSON"
    if not isinstance(rec, dict) or rec.get("experiment") != "E-188":
        return f"{RECOVERY} does not name experiment E-188"
    if not re.fullmatch(r"D-\d{3}", str(rec.get("decision", ""))):
        return f"{RECOVERY} has no decision record (D-nnn)"
    if rec.get("marker_sha256") != marker_sha:
        return f"{RECOVERY} names another start marker (not {marker_sha})"
    if not str(rec.get("reason", "")).strip():
        return f"{RECOVERY} gives no reason"
    return None


def confirmation_preflight(root: Path) -> dict | None:
    """Score-once checks, before anything is computed (D-328). Refuses (SystemExit) if the result exists, or if a start
    marker or confirmation outputs exist without a valid recovery decision. Returns the recovery it applies, or None."""
    if (root / RESULT).exists():
        raise SystemExit(f"e188-score: refused: {RESULT} exists; the confirmation set is scored once")
    marker, out = root / STARTED, root / CONF_OUT
    has_out = out.exists() and any(out.iterdir())
    # D-327: the marker is committed and pushed before any computation, so a marker in the git history counts even when
    # the file is gone from the working tree (deleting it, or git clean, cannot re-arm the scorer).
    if marker_in_history(root) and not marker.exists():
        raise SystemExit(f"e188-score: refused: {STARTED} is in the git history (a confirmation run has started); the confirmation "
                         "set is scored once (restore the marker and record a recovery decision to rerun; pipeline/e188_score.py header)")
    if not marker.exists() and not has_out:
        return None
    if not marker.exists():
        raise SystemExit(f"e188-score: refused: {CONF_OUT}/ holds files but there is no start marker; the confirmation set "
                         "is scored once (recovery needs an explicit decision; pipeline/e188_score.py header)")
    msha = _sha_abs(marker)
    why = recovery_problem(root, msha)
    if why:
        raise SystemExit(f"e188-score: refused: {STARTED} exists (SHA-256 {msha}): a confirmation run has started; the "
                         f"confirmation set is scored once ({why}; pipeline/e188_score.py header)")
    tag = msha[:12]
    old_marker, old_out = f"validation/accuracy/e188_scoring_started_{tag}.json", f"{CONF_OUT}_failed_{tag}"
    if (root / old_marker).exists() or (root / old_out).exists():
        raise SystemExit(f"e188-score: refused: {old_marker} or {old_out} already exists (a recovery from this marker was already applied)")
    if marker_in_history(root):  # keep the move in the history: the marker commit records it
        subprocess.run(["git", "-C", str(root), "mv", STARTED, old_marker], check=True, capture_output=True)
    else:
        marker.rename(root / old_marker)
    moved = out.exists()
    if moved:
        out.rename(root / old_out)
    rec = json.loads((root / RECOVERY).read_text())
    return {"recovers_marker_sha256": msha, "decision": rec["decision"], "reason": rec["reason"], "old_marker": old_marker,
            "old_outputs": old_out if moved else None, "recovery_file_sha256": _sha_abs(root / RECOVERY)}


def marker_in_history(root: Path) -> bool:
    """True if the start marker appears in any commit reachable from any ref (D-327)."""
    p = subprocess.run(["git", "-C", str(root), "log", "--all", "--format=%H", "--", STARTED], capture_output=True, text=True)
    return p.returncode == 0 and bool(p.stdout.strip())


def commit_start_marker(root: Path, push: bool = True) -> str:
    """D-327: commit the start marker (with the unlock and any recovery move) and push it, before any confirmation
    computation; returns the commit. A failed commit or push stops the run, and the committed marker still refuses a rerun."""
    git = ["git", "-C", str(root)]
    subprocess.run([*git, "add", "--", STARTED, *([UNLOCK] if (root / UNLOCK).exists() else [])], check=True, capture_output=True)
    c = subprocess.run([*git, "commit", "-q", "-m",  # the operator's configured git identity
                        "E-188 start marker: the one confirmation run has started (scored once; pipeline/e188_score.py)"], capture_output=True, text=True)
    if c.returncode:
        raise SystemExit(f"e188-score: the start marker could not be committed; nothing was computed\n{c.stderr[-2000:]}")
    head = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    if push:
        r = subprocess.run([*git, "push", "-q"], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(f"e188-score: the start marker commit {head} could not be pushed; nothing was computed (the committed marker "
                             f"refuses a rerun; push it, then rerun under a recovery decision)\n{r.stderr[-2000:]}")
    return head


def write_start_marker(root: Path, spec: dict, recovery: dict | None) -> str:
    """Write validation/accuracy/e188_scoring_started.json before any confirmation computation; return its SHA-256."""
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()
    unlock = root / UNLOCK
    doc = {"experiment": "E-188", "kind": "start marker of the one confirmation run (D-328): written before any confirmation computation",
           "started_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), "git_head": head,
           "unlock_sha256": _sha_abs(unlock) if unlock.exists() else None, "specification": spec,
           "rule": "while this file or validation/accuracy/e188_result.json exists, pipeline/e188_score.py refuses; recovery only by an explicit decision (pipeline/e188_score.py header)",
           **({"recovery": recovery} if recovery else {})}
    p = root / STARTED
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(doc, indent=1) + "\n")
    return _sha_abs(p)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--development", action="store_true", help="origins 2005-2020, already seen (development reading)")
    ap.add_argument("--gate-only", action="store_true", help="development only: re-evaluate the existing development rows (no back-test run)")
    ap.add_argument("--amend2", default="registered", help="development only: amendment 2 point-rule alternative (pipeline/e188_pools.py ALTS)")
    ap.add_argument("--adopted", action="store_true", help="development only (D-327): the specification in force, read by "
                    "adopted_specification() and turned into pools flags exactly as the confirmation plan does, into "
                    "outputs/e188/development_amend2/adopted_path/ and validation/accuracy/e188_amendment_2/development_adopted_path.json")
    ap.add_argument("--amendment-spec", default=None, help="development only (D-327): the specification an amendment file names, "
                    "draft included, run as one chain into validation/accuracy/e188_amendment_<n>/development_adopted.json")
    a = ap.parse_args()
    if a.gate_only and not a.development:
        raise SystemExit("--gate-only is for --development only (the confirmation set is scored once)")
    mode = "development" if a.development else "confirmation"
    marker_sha, recovery = None, None
    if mode == "confirmation":
        why = unlock_problem(ROOT)
        if why:
            raise SystemExit(f"e188-score: refused: the confirmation set (origins 1995-2004) is scored only at the scoring commit ({why}); "
                             "docs/FREEZE-4-REGISTRATION.md section 6")
    dspec, dname = None, None
    if a.adopted:
        if mode != "development" or a.amend2 != "registered" or a.amendment_spec:
            raise SystemExit("--adopted: development only, and not with --amend2 or --amendment-spec")
        dspec, dname = adopted_specification(ROOT), "adopted_path"  # the confirmation plan's own reading
    if a.amendment_spec:
        if mode != "development" or a.amend2 != "registered":
            raise SystemExit("--amendment-spec: development only, and not with --amend2")
        dspec, dname = amendment_specification(a.amendment_spec, ROOT), "adopted"
    p = plan(mode, a.amend2, spec=dspec, name=dname)  # refuses --amend2 outside development before anything is moved or written
    if mode == "confirmation":
        recovery = confirmation_preflight(ROOT)
        marker_sha = write_start_marker(ROOT, p["specification"], recovery)  # before any confirmation computation
        marker_commit = commit_start_marker(ROOT)  # D-327: committed and pushed before any confirmation computation
        print(f"e188-score: start marker committed and pushed at {marker_commit}", file=sys.stderr)
        print(f"e188-score: start marker {STARTED} SHA-256 {marker_sha}", file=sys.stderr)
        (ROOT / "validation/accuracy/e188").mkdir(parents=True, exist_ok=True)
    log: list[dict] = []
    started = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    if not a.gate_only:
        run(p["pools"], log)  # checks the E-137 raw files' SHA-256 before use
        for w in WIN:
            for cmd in p["windows"][w]["commands"]:
                run(cmd, log)
    files = {e188_gate_w: ROOT / p["windows"][w]["rows"] for w, e188_gate_w in ((w, WIN[w]["gate"]) for w in WIN)}
    res = e188_gate.evaluate(files, mode=mode, **({"spec": dspec, "cap": dspec["no_worse_cap"]} if dspec else {}))
    res["pools"] = {w: pools_summary(ROOT / p["windows"][w]["pools"]) for w in WIN}
    res["run"] = {"started_utc": started, "gate_only": a.gate_only, "commands": log, "plan": {"pools": " ".join(p["pools"]), **{w: {**{k: v for k, v in s.items() if k != "commands"}, "commands": [" ".join(c) for c in s["commands"]]} for w, s in p["windows"].items()}},
                  "files": {f: sha(f) for w in WIN for f in [*p["windows"][w]["calibration"], p["windows"][w]["rows"], p["windows"][w]["main"], p["windows"][w]["pools"]]},
                  "git_head": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()}
    if mode == "confirmation":
        big = [f for f in res["run"]["files"] if f.startswith("validation/") and (ROOT / f).stat().st_size > MAX_COMMIT_BYTES]
        res["run"]["over_5mb_not_for_commit"] = big
        res["run"]["start_marker"] = {"file": STARTED, "sha256": marker_sha, "commit": marker_commit}
        res["run"]["recovery"] = recovery
        res["specification"] = p["specification"]
    if dspec:
        out = f"validation/accuracy/e188_amendment_2/development_{dname}.json"
        res["amendment_2"] = {"status": dspec.get("status"), "specification": dspec, "label": "development (seen); report only: the specification "
                              "drafted in the amendment, chosen after the development readings; no selection and no value change from this reading"}
        (ROOT / out).parent.mkdir(parents=True, exist_ok=True)
    elif a.amend2 == "registered":
        out = RESULT if mode == "confirmation" else DEV_RESULT
    else:
        out = f"validation/accuracy/e188_amendment_2/development_{a.amend2}.json"
    if a.amend2 != "registered":
        res["amendment_2"] = {"status": "DRAFT, D-327 (pending)", "alternative": a.amend2, "label": "development (seen); an alternative examined after the development readings"}
        (ROOT / out).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / out).write_text(json.dumps(e188_gate.clean(res), indent=1) + "\n")
    print(f"wrote {out}: {res.get('verdict', res.get('development_reading'))}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
