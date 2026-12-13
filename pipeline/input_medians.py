"""Input draw medians beside stated central values (D-230; Paul, 2026-10-19).

What:   For every parameter with a distribution in assumptions/**/*.yaml, the stated central value (`value`), the
        distribution's own centre (the triangle's mode, the uniform's midpoint, the normal's mean, the lognormal's
        median) and the median of its draws (exact, from the distribution), with the shift from stated central to draw
        median. Writes validation/input_medians.json, which docs/MODEL_AND_ASSUMPTIONS.md, the Overview and the
        decisive-assumption entries of the briefs cite (R14). Assumptions and ranges are unchanged: this only reports.
Why:    A skewed triangle's mode is not the middle of its draws (σ until D-486: mode 0.57, draw median about 0.89), and every
        headline is the median of the simulation draws, so readers need the input medians beside the stated values.
        Re-centring the distributions is post-freeze (docs/TUNING-PROGRAM.md).
Usage:  uv run python -m pipeline.input_medians [--check]
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/input_medians.json"


def draw_median(d: dict, value: float) -> float:
    """The exact median of the distribution's draws."""
    t = d["type"]
    if t == "fixed":
        return value
    if t == "uniform":
        return (d["min"] + d["max"]) / 2
    if t == "triangular":
        a, c, b = d["min"], d["mode"], d["max"]
        if b == a:
            return a
        return a + math.sqrt((b - a) * (c - a) / 2) if (c - a) / (b - a) >= 0.5 else b - math.sqrt((b - a) * (b - c) / 2)
    if t == "normal":
        return d["mean"]
    if t in ("lognormal", "two_piece_uniform"):  # D-384: half the mass on each side of the median
        return d["median"]
    raise ValueError(t)


def dist_centre(d: dict, value: float) -> float:
    t = d["type"]
    return {"fixed": value, "uniform": (d.get("min", value) + d.get("max", value)) / 2, "triangular": d.get("mode", value),
            "normal": d.get("mean", value), "lognormal": d.get("median", value), "two_piece_uniform": d.get("median", value)}[t]


def build() -> dict:
    rows = []
    for f in sorted((ROOT / "assumptions").rglob("*.yaml")):
        doc = yaml.safe_load(f.read_text()) or {}
        for p in doc.get("parameters", []) or []:
            d = p.get("distribution") or {"type": "fixed"}
            if d["type"] == "fixed" or not isinstance(p.get("value"), (int, float)):
                continue
            v = round(float(p["value"]), 9)  # the stated value, without float noise (0.013000000000000001 -> 0.013)
            med = draw_median(d, v)
            rows.append({"id": p["id"], "file": str(f.relative_to(ROOT)), "label": p.get("label", ""), "units": p.get("units", ""),
                         "distribution": d["type"], "stated_central": v, "distribution_centre": round(dist_centre(d, v), 6),
                         "draw_median": round(med, 6), "shift_pct": (round(100 * (med / v - 1), 1) + 0.0) if v else None})
    return {"decision": "D-230", "what": "stated central value, distribution centre and exact draw median of every distributed parameter; assumptions unchanged",
            "n_parameters": len(rows), "n_draw_median_at_least_10pct_from_stated": sum(1 for r in rows if abs(r["shift_pct"] or 0) >= 10),
            "parameters": rows, "index": {r["id"]: i for i, r in enumerate(rows)}}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if a.check:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"stale: {OUT.relative_to(ROOT)} (run: uv run python -m pipeline.input_medians)")
            return 1
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
