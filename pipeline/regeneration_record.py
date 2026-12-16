"""Regeneration record (D-362, D-363): the published run files tied to a commit, the current freeze tag and the model code hash.

What:   validation/regeneration_record.json lists every published run extract (docs/generated/runs/*.json) with its
        SHA-256 and the model code hash it carries, beside the hash of model/src computed from the tree
        (pipeline.freeze_regenerate.model_code_hash, the same hash cli/run.ts writes), the commit the record was built
        from, the freeze tag's commit (TAG below), and whether model/src and every listed run file are unchanged between that tag
        and the built-from commit. It also counts every model code hash in the app bundles (app/public/bundles) and
        requires each to equal the model hash; bundle file hashes are not listed, because the bundles are display
        extracts rebuilt from these runs. `--check` recomputes every hash from the working tree and fails on any
        difference (make test runs it through tests/python/test_regeneration_record.py); where git or the tag is not
        available (a shallow clone), the tag comparison is reported as not checked rather than failed.
        D-363: the record is built on the branch before the coordinator cuts the freeze tag at the merge, so it may
        say the tag is pending (not yet in the clone). That passes only while the tag does not exist; once it exists
        the record must be rebuilt (`make regeneration-record`), or the check fails on the tag's commit.
        Run files may change after the tag without any figure changing: the rail stop source change (decision record
        "rail stations from the transit database facility inventory") rewrote every run's reproduce block and table
        checksums; run_files_changed_since_tag lists them, and docs/REPLICATION.md says what changed in each.
Why:    Published files named "freeze-3.2" in the decisions log need a record a reader can check: which code produced
        each number, at which tagged state. The freeze-3 regeneration record (validation/freeze_regeneration.json) covers
        the earlier freeze only.
Inputs: docs/generated/runs/*.json, app/public/bundles/**/*.json, model/src/*.ts, git (tag and commit).
Output: validation/regeneration_record.json.
Usage:  uv run --frozen python -m pipeline.regeneration_record          # write the record (after the runs are published)
        uv run --frozen python -m pipeline.regeneration_record --check  # recompute and compare
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from pipeline.freeze_regenerate import _hashes, model_code_hash
from tools.published_names import held_back

ROOT = Path(__file__).resolve().parent.parent
RECORD = "validation/regeneration_record.json"
RUNS = "docs/generated/runs"
BUNDLES = "app/public/bundles"
# D-424: the published run files changed after freeze-5 (reproduce commands only: --sensitivity skip, --live and the
# lever-grid key; no figure), so the record names the tag the coordinator cuts on the merged tree, freeze-5.1. Until the
# tag exists the record reads "pending" and --check passes; once it is cut, rebuild the record there (Usage) and commit it.
TAG = "freeze-6"  # D-452: model version 6, pending until Paul cuts it at the freeze (was "freeze-5.1", before that "freeze-5", D-405)


def _git(root: Path, *args: str) -> str | None:
    try:
        r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    except OSError:
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def run_files(root: Path = ROOT) -> list[dict]:
    out = []
    for f in sorted((root / RUNS).glob("*.json")):
        if held_back(f.name):  # D-536 follow-up: a held-back state's run file is sealed; skipped by name, never opened
            continue
        doc = json.loads(f.read_text())
        codes = sorted({v for _p, v in _hashes(doc) if _p.endswith("model_code_sha256")})
        out.append({"file": f.relative_to(root).as_posix(), "sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
                    "run_id": doc.get("run_id") if isinstance(doc, dict) else None, "model_code_sha256": codes})
    return out


def bundle_code_hashes(root: Path = ROOT) -> tuple[int, list[str]]:
    """(number of model code hashes in the app bundles, the distinct values)."""
    seen: list[str] = []
    for f in sorted((root / BUNDLES).rglob("*.json")):
        seen += [v for p, v in _hashes(json.loads(f.read_text())) if p.endswith("model_code_sha256")]
    return len(seen), sorted(set(seen))


def tag_state(root: Path, files: list[str]) -> dict:
    """The tag's commit, and whether model/src and the listed run files are the same at the tag and in the working tree."""
    commit = _git(root, "rev-list", "-n", "1", TAG)
    if not commit:
        return {"tag": TAG, "tag_commit": None, "checked": False, "why": "tag not present in this clone"}
    src_same = _git(root, "diff", "--quiet", TAG, "--", "model/src") is not None
    changed = [f for f in files if _git(root, "diff", "--quiet", TAG, "--", f) is None]
    return {"tag": TAG, "tag_commit": commit, "checked": True, "model_src_unchanged_since_tag": src_same,
            "run_files_changed_since_tag": changed}


def build(root: Path = ROOT) -> dict:
    runs = run_files(root)
    n, distinct = bundle_code_hashes(root)
    model = model_code_hash(root)
    return {"decision": "D-362", "what": __doc__.split("\n\n")[0].removesuffix("."),
            "built_from_commit": _git(root, "rev-parse", "HEAD"), "model_code_sha256": model,
            "tag": tag_state(root, [r["file"] for r in runs]), "run_files": runs,
            "bundles": {"model_code_hashes": n, "distinct": distinct}}


def check(root: Path = ROOT) -> list[str]:
    path = root / RECORD
    if not path.exists():
        return [f"{RECORD} is missing: run python -m pipeline.regeneration_record"]
    rec = json.loads(path.read_text())
    probs: list[str] = []
    model = model_code_hash(root)
    if rec["model_code_sha256"] != model:
        probs.append(f"{RECORD}: model/src hashes to {model}, the record says {rec['model_code_sha256']}")
    now = {r["file"]: r for r in run_files(root)}
    then = {r["file"]: r for r in rec["run_files"]}
    for f in sorted(set(now) | set(then)):
        if f not in now or f not in then:
            probs.append(f"{RECORD}: {f} is {'not in the record' if f in now else 'listed but missing'}")
        elif now[f] != then[f]:
            probs.append(f"{RECORD}: {f} differs from the record (SHA-256 or code hash)")
    for f, r in now.items():
        if r["model_code_sha256"] and r["model_code_sha256"] != [model]:
            probs.append(f"{RECORD}: {f} carries model code hash {r['model_code_sha256']}, not {model}")
    n, distinct = bundle_code_hashes(root)
    if n == 0 or distinct != [model]:
        probs.append(f"{BUNDLES}: model code hashes {distinct} ({n} found), expected only {model}")
    t = rec["tag"]
    live = tag_state(root, list(now))
    pending = not t["checked"] and t.get("tag_commit") is None and not live["checked"] and live.get("tag_commit") is None
    if not pending and (not t["checked"] or not t["model_src_unchanged_since_tag"] or t["run_files_changed_since_tag"]):
        probs.append(f"{RECORD}: the record does not show model/src and the run files unchanged since {TAG}")
    if live["checked"]:
        if live["tag_commit"] != t.get("tag_commit"):
            probs.append(f"{RECORD}: {TAG} now points at {live['tag_commit']}, the record says {t['tag_commit']}")
        if not live["model_src_unchanged_since_tag"]:
            probs.append(f"model/src differs from {TAG}: the published runs are no longer the tagged model's")
        if live["run_files_changed_since_tag"]:
            probs.append(f"run files changed since {TAG}: {', '.join(live['run_files_changed_since_tag'])}")
    return probs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if not a.check:
        (ROOT / RECORD).write_text(json.dumps(build(), indent=1) + "\n")
    probs = check()
    for p in probs:
        print(p, file=sys.stderr)
    if not probs:
        print(f"{RECORD}: every run file and the model code hash match; {TAG} " + ("tag matches" if json.loads((ROOT / RECORD).read_text())["tag"]["checked"] else "tag pending (rebuild the record once the tag is cut)"))
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
