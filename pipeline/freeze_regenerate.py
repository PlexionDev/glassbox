"""Freeze-time regeneration (D-229): every published run, brief and bundle remade at the freeze tag, and checked.

What:   Refuses until the freeze tag exists (an annotated model-freeze-<n> tag on HEAD) and the working tree is clean.
        Then remakes, from that commit only:
          1. the brief runs (pipeline.brief_runs: every run the briefs cite, and the lever pin panel), after removing
             the old full runs so none survives from an earlier commit;
          2. the published run extracts and the briefs with their PDFs (pipeline.briefs --extract), checked by R14/R16
             (tools/brief_check.py);
          3. the app bundles (app/scripts/build-bundles.ts --run), after removing the old app runs; each bundle then
             carries the freeze tag.
        Finally it verifies that every model_code_sha256 in the published runs (docs/generated/runs) and the bundles
        (app/public/bundles) equals the hash of model/src at the tag (the same hash cli/run.ts writes), and writes
        validation/freeze_regeneration.json (tag, commit, expected hash, files checked, pass). Nothing is committed;
        the regenerated files are reviewed and committed on the freeze branch.
Why:    Published files made before the tag carry a pre-tag code hash (red-team H6), so nobody could tell from them
        which model produced the numbers.
Usage:  make freeze-regenerate   (only at the freeze; about an hour)
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from pipeline.freeze_tag import require_freeze_tag

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / "validation/freeze_regeneration.json"
PUBLISHED = ("docs/generated/runs", "app/public/bundles")
STALE = ("outputs/briefs/runs", "outputs/app-runs")
STEPS = (
    [sys.executable, "-m", "pipeline.brief_runs"],
    [sys.executable, "-m", "pipeline.briefs", "--extract"],
    [sys.executable, "tools/brief_check.py"],
    ["node", "app/scripts/build-bundles.ts", "--run"],
)


def model_code_hash(root: Path = ROOT) -> str:
    """sha256 over model/src/*.ts in name order, first 16 hex digits: what cli/run.ts writes as model_code_sha256."""
    h = hashlib.sha256()
    for f in sorted(p for p in (root / "model/src").iterdir() if p.name.endswith(".ts")):
        h.update(f.read_bytes())
    return h.hexdigest()[:16]


def _hashes(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            if k in ("model_code_sha256", "model_version") and isinstance(v, str):
                yield f"{path}/{k}", v
            else:
                yield from _hashes(v, f"{path}/{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _hashes(v, f"{path}/{i}")


def verify(expected: str, root: Path = ROOT, dirs=PUBLISHED) -> dict:
    """Every code hash in the published runs and bundles equals `expected`; a published set with no hash at all fails."""
    checked, bad = 0, []
    for d in dirs:
        for f in sorted((root / d).rglob("*.json")):
            for ptr, v in _hashes(json.loads(f.read_text())):
                checked += 1
                if v != expected:
                    bad.append(f"{f.relative_to(root)}#{ptr}")
    return {"expected_model_code_sha256": expected, "hashes_checked": checked, "mismatched": bad, "pass": checked > 0 and not bad}


def main(run=subprocess.run) -> int:
    tag = require_freeze_tag("make freeze-regenerate")
    if run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip():
        raise SystemExit("make freeze-regenerate: the working tree must be clean at the freeze commit")
    commit = run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    for d in STALE:
        shutil.rmtree(ROOT / d, ignore_errors=True)
    for cmd in STEPS:
        run(cmd, cwd=ROOT, check=True)
    res = {"decision": "D-229", "freeze_tag": tag, "commit": commit, **verify(model_code_hash())}
    RECORD.write_text(json.dumps(res, indent=1) + "\n")
    if not res["pass"]:
        raise SystemExit(f"freeze regeneration: {len(res['mismatched'])} published code hashes differ from the tag's model "
                         f"({res['expected_model_code_sha256']}); see {RECORD.relative_to(ROOT)}")
    print(f"freeze regeneration at {tag}: {res['hashes_checked']} code hashes match {res['expected_model_code_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
