"""D-256 golden diff: which output fields moved when the mortgage spread was re-derived from FHFA NMDB.

What:   Compares the golden run files (outputs/golden/<mode>/run_<fips>.json) made at the base commit with those made on
        this branch, field by field (run_id and reproduce, which hash the model source and inputs, excepted). For each
        state: before/after SHA-256 of the canonical run, the number of changed fields, and the changed paths grouped
        by pattern (list indices and county or district keys collapsed) with counts. No-inspection states (D-157,
        validation/no_inspection.json) get the two hashes and a changed/unchanged flag only: no path, count or value.
Usage:  uv run --frozen python -m pipeline.d256_golden_diff --before <base checkout>/outputs/golden --after outputs/golden
            [--out validation/d256/golden_diff.json]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VOLATILE = {"run_id", "reproduce"}


def flatten(x, path: str = "", out: dict | None = None) -> dict:
    out = {} if out is None else out
    if isinstance(x, dict):
        for k, v in x.items():
            if not path and k in VOLATILE:
                continue
            flatten(v, f"{path}/{k}", out)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            flatten(v, f"{path}[{i}]", out)
    else:
        out[path] = round(x, 6) if isinstance(x, float) else x
    return out


def pattern(p: str) -> str:
    p = re.sub(r"\[\d+\]", "[]", p)
    return re.sub(r"/\d{5,}(?=/|$)", "/<geoid>", p)


def masked() -> set[str]:
    d = json.loads((ROOT / "validation/no_inspection.json").read_text())
    return {str(s.get("fips", s)) if isinstance(s, dict) else str(s) for s in d.get("states", [])}


def canon_hash(flat: dict) -> str:
    return hashlib.sha256(json.dumps(flat, sort_keys=True).encode()).hexdigest()


def compare(before: Path, after: Path, hidden: set[str]) -> dict:
    out = {}
    for b in sorted(before.glob("run_*.json")):
        st = b.stem.split("_")[1]
        a = after / b.name
        if not a.exists():
            out[st] = {"changed": True, "note": "run file absent after"}
            continue
        fb, fa = flatten(json.loads(b.read_text())), flatten(json.loads(a.read_text()))
        changed = sorted(k for k in fb.keys() | fa.keys() if fb.get(k, "<absent>") != fa.get(k, "<absent>"))
        row = {"before_sha256": canon_hash(fb), "after_sha256": canon_hash(fa), "changed": bool(changed)}
        if st not in hidden:
            row["changed_fields"] = len(changed)
            row["patterns"] = dict(sorted(Counter(pattern(k) for k in changed).items()))
        else:
            row["note"] = "no-inspection state (D-157): hashes and changed flag only"
        out[st] = row
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--before", type=Path, required=True)
    ap.add_argument("--after", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "validation/d256/golden_diff.json")
    a = ap.parse_args()
    hidden = masked()
    doc = {"description": "D-256 golden field diff (pipeline/d256_golden_diff.py): base commit vs the re-derived mortgage spread.",
           "modes": {m: compare(a.before / m, a.after / m, hidden) for m in ("fixtures", "live") if (a.before / m).is_dir()}}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(doc, indent=1) + "\n")
    for m, rows in doc["modes"].items():
        for st, r in rows.items():
            print(m, st, "changed" if r["changed"] else "unchanged", r.get("changed_fields", "(masked)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
