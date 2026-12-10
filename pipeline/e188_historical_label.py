"""E-188 historical label (D-455): marks validation/accuracy/e188_result.json as a historical record that cannot be rerun.

What:   loads the committed E-188 confirmation result and adds three keys, nothing else: run_id (the first 12 hex of the
        SHA-256 over the file's own run block in canonical JSON, the 12-hex run ID length of cli/run.ts), historical: true,
        and a reproduce block (the model version in force when it was scored, the SHA-256 of model/src/*.ts at the recorded
        git_head, first 16 hex as cli/run.ts writes model_code_sha256, the original commit, git_head, the bootstrap seed, and a
        plain note saying why it is not reproduced). Every other key keeps its value and order; the file is written in the
        scorer's own format (json.dumps, indent 1), so dropping the three keys gives the scored bytes back.
Why:    the result is cited by on-screen figures but carried no run ID of its own. It cannot be rerun: E-188 was scored
        once by design (pipeline/e188_score.py refuses while the result exists), the recorded commands read a sealed
        early-permit file, and a rerun would rescore the spent confirmation set. Nothing of the E-188 chain is run here.
Inputs: validation/accuracy/e188_result.json; git objects of model/src at the recorded git_head (read with git show).
Usage:  uv run --frozen python -m pipeline.e188_historical_label
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULT = ROOT / "validation/accuracy/e188_result.json"
ORIGINAL_COMMIT = "9c611fd6"  # "E-188 confirmation scored once: FAIL" (D-332): the commit that added the result
MODEL_VERSION = "freeze-3 production arm, with the freeze-4 candidate behind flags (off by default)"
NEW_KEYS = ("run_id", "historical", "reproduce")
NOTE = ("Historical record, not reproduced. E-188 was scored once by design (D-326, D-332): the scorer refuses to run while "
        "this file exists. The recorded commands read a sealed early-permit file, and running the chain again would rescore "
        "the spent confirmation set, so no part of it was rerun for this label (D-455). Every other value in this file is "
        "the original run's, unedited. This is not a model version 6 result.")


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=True).stdout


def model_code_at(commit: str) -> str:
    """SHA-256 of model/src/*.ts at a commit, in sorted name order, first 16 hex (cli/run.ts model_code_sha256)."""
    names = sorted(n for n in git("ls-tree", "--name-only", f"{commit}:model/src").decode().split("\n") if n.endswith(".ts"))
    h = hashlib.sha256()
    for n in names:
        h.update(git("show", f"{commit}:model/src/{n}"))
    return h.hexdigest()[:16]


def canonical(x) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":")).encode()


def label(res: dict) -> dict:
    base = {k: v for k, v in res.items() if k not in NEW_KEYS}
    head = base["run"]["git_head"]
    seed = base["bootstrap"]["seed"]
    return {**base, "run_id": hashlib.sha256(canonical(base["run"])).hexdigest()[:12], "historical": True,
            "reproduce": {"model_version": MODEL_VERSION, "model_code_sha256": model_code_at(head),
                          "original_commit": git("rev-parse", f"{ORIGINAL_COMMIT}^{{commit}}").decode().strip(),
                          "git_head": head, "seed": seed, "not_reproducible": NOTE}}


def main() -> int:
    res = json.loads(RESULT.read_text())
    out = label(res)
    RESULT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"run_id": out["run_id"], "sha256": hashlib.sha256(RESULT.read_bytes()).hexdigest()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
