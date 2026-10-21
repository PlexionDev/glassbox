"""E-173 (D-241) golden field causes: every field that moved between two sets of golden runs, by cause.

Causes (anything else is 'unexplained', and E-173's rule fails):
  - TOD: a field of the TOD scenario block (scenarios[i] or rent_price_effects scenarios whose 'scenario' is
    tod_benchmark), the TOD sensitivity panel (sensitivity.scenarios.tod), or any path with a 'tod_benchmark' segment
    (district cells, long-range and district checks);
  - district not reached: a district cell homes_added_five_year that was null and is now {0, 0, 0};
  - text: district_increments.checks_note (the not-reached wording).
No-inspection states (D-157): cause counts only, never a field name or value.
Usage: uv run python tools/e173_field_causes.py BEFORE_DIR AFTER_DIR OUT_JSON
"""

from __future__ import annotations

import collections
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pipeline.no_inspection import is_masked  # noqa: E402

spec = importlib.util.spec_from_file_location("gfd", ROOT / "tools/golden_field_diff.py")
gfd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gfd)
CELL = re.compile(r"(lower|upper)\[\d+\]\.homes_added_five_year\.[a-z_]+\.homes_added_five_year")


def cause(k: str, bv, av, after: dict) -> str | None:
    if k == "district_increments.checks_note":
        return "text: not-reached districts shown as 0"
    if CELL.search(k) and bv in (None, "<absent>") and av == 0:
        return "district not reached: null -> 0"
    m = re.match(r"(scenarios|rent_price_effects\.scenarios|rent_price_effects\.optional_scenarios)\[(\d+)\]", k)
    if m:
        node = after
        for part in m.group(1).split("."):
            node = node[part]
        if node[int(m.group(2))].get("scenario") == "tod_benchmark":
            return "TOD (frequent bus stops)"
    if k.startswith("sensitivity.scenarios.tod.") or any(seg.startswith("tod_benchmark") or ":tod_benchmark" in seg for seg in re.split(r"[.\[\]]", k)):
        return "TOD (frequent bus stops)"
    return None


def run(before: Path, after: Path) -> dict:
    out = {}
    for f in sorted(after.glob("run_*.json")):
        st = f.stem[4:]
        A = json.loads(f.read_text())
        b = dict(gfd.leaves(gfd.canon(json.loads((before / f.name).read_text()))))
        a = dict(gfd.leaves(gfd.canon(A)))
        c, other = collections.Counter(), []
        for k in b.keys() | a.keys():
            bv, av = b.get(k, "<absent>"), a.get(k, "<absent>")
            if bv == av:
                continue
            w = cause(k, bv, av, A)
            c.update([w]) if w else other.append(k)
        out[f.name] = {"by_cause": dict(c), "unexplained": len(other), "ok": not other,
                       **({} if is_masked(st) else {"unexplained_examples": sorted(other)[:15]})}
    return out


if __name__ == "__main__":
    b, a, o = map(Path, sys.argv[1:4])
    rep = json.loads(o.read_text()) if o.exists() else {}
    rep.setdefault("modes", {})[a.name] = run(b, a)
    o.write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps({k: (v["by_cause"], v["unexplained"]) for k, v in rep["modes"][a.name].items()}))
