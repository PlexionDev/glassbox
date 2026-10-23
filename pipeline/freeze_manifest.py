"""Freeze manifest (D-280): inputs model-freeze-3 pins by SHA-256 (validation/freeze3/freeze_manifest.json).

What:   `problems()` lists every pinned input that is missing or whose SHA-256 differs from the manifest;
        `require(what)` refuses with a clear message. Called by make freeze-regenerate (before any published file is
        moved) and make prereg-fresh (before any model run); cli/golden.ts checks the same manifest in live mode.
Why:    Paul (2026-10-23): the rebuilt frequent-bus-stop table changed TOD results, so the freeze names the exact table.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = "validation/freeze3/freeze_manifest.json"


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def problems(root: Path = ROOT) -> list[str]:
    man = root / MANIFEST
    if not man.exists():
        return [f"{MANIFEST} missing: the freeze manifest pins the inputs (D-280)"]
    out = []
    for x in json.loads(man.read_text())["pinned_inputs"]:
        p = root / x["path"]
        if not p.exists():
            out.append(f"{x['path']} is missing (pinned SHA-256 {x['sha256'][:16]}...; {x.get('basis', '')[:60]})")
        elif (got := _sha(p)) != x["sha256"]:
            out.append(f"{x['path']} has SHA-256 {got[:16]}..., not the pinned {x['sha256'][:16]}... (D-280)")
    return out


def require(what: str, root: Path = ROOT) -> None:
    bad = problems(root)
    if bad:
        raise SystemExit(f"{what}: refused: a pinned input of the freeze manifest ({MANIFEST}) is missing or differs: " + "; ".join(bad)
                         + ". Restore the pinned file (its release-archive record is in the manifest); never re-pin without a ruling")
