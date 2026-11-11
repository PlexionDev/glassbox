"""E-192 (F2) ADU width calibration (coordinator ruling, 2026-11-11; rule in the registration,
test_set.adu_range_amendment.width_calibration, written before this ran).

What:   On the 221 development counties (the D-042/D-046 truth counties with lot-size bins; already seen), the smallest k
        on the grid 0.01, 0.02, ... up to the G-D cap at which the ADU band widened symmetrically in log terms around
        central_adu, [c x (P10 / c)^k, min(1, c x (P90 / c)^k)], contains the development measured share S(>= T_adu)
        (validation/accuracy/e192/dev_reading.json, by the fixed rule) in at least 0.80 of the counties pooled, urban
        included. Development data only; no evidence-county value. By construction the calibrated band covers at least
        0.80 in development.
Output: validation/accuracy/e192/width_calibration.json
Usage:  uv run --frozen python tools/f2_width_calibration.py
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEV = ROOT / "validation/accuracy/e192/dev_ranges.json"
READ = ROOT / "validation/accuracy/e192/dev_reading.json"
OUT = ROOT / "validation/accuracy/e192/width_calibration.json"
TARGET, STEP, CAP = 0.80, 0.01, 5.0


def band(c: float, p10: float, p90: float, k: float) -> tuple[float, float]:
    return c * (p10 / c) ** k, min(1.0, c * (p90 / c) ** k)


def coverage(rows: list[tuple[float, float, float, float]], k: float) -> float:
    return sum(lo <= m <= hi for m, c, p10, p90 in rows for lo, hi in [band(c, p10, p90, k)]) / len(rows)


def main() -> int:
    ranges = json.loads(DEV.read_text())["sets"]["development"]
    measured = json.loads(READ.read_text())["measured"]
    rows, cls = [], []
    for g, s in sorted(measured.items()):
        rg = ranges[g]
        base = rg.get("adu_unwidened", rg["adu"])  # the band before widening (dev_ranges.json carries both since D-391)
        rows.append((s["adu"], rg["central_adu"], base["p10"], base["p90"]))
        cls.append(rg["density_class"])
    k = None
    for i in range(1, int(round(CAP / STEP)) + 1):
        if coverage(rows, i * STEP) >= TARGET:
            k = round(i * STEP, 2)
            break
    by = {c: {"n": sum(x == c for x in cls),
              "coverage_at_1": round(coverage([r for r, x in zip(rows, cls) if x == c], 1.0), 4),
              "coverage_at_k": round(coverage([r for r, x in zip(rows, cls) if x == c], k), 4) if k else None}
          for c in ("rural", "suburban", "urban")}
    out = {"what": "E-192 ADU width calibration on development data (registration test_set.adu_range_amendment.width_calibration)",
           "target": TARGET, "grid_step": STEP, "cap": CAP, "counties": len(rows), "k": k,
           "coverage_at_1": round(coverage(rows, 1.0), 4), "coverage_at_k": round(coverage(rows, k), 4) if k else None,
           "by_class": by, "note": "by construction the calibrated band covers at least 0.80 of the development counties; the fresh test is the 37 Minnesota counties",
           "inputs_sha256": {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in (DEV, READ)}}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k_: out[k_] for k_ in ("k", "coverage_at_1", "coverage_at_k", "by_class")}))
    return 0 if k else 1


if __name__ == "__main__":
    raise SystemExit(main())
