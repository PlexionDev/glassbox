"""Value gap: labels vs observed building, and maps (D-061).

What:   For the states with a run output (outputs/run_<fips>.json): median single-family permits per
        1,000 households (2020–2024) by binding-constraint label, and the rank correlation between
        the value gap (share of the value ceiling) and that permit rate; plus an SVG map of the gap
        per home by county. No parameter was fitted to these counties, so the check is out of sample.
Why:    The value gap is descriptive (D-061); this shows how far it lines up with where homes get built.
Usage:  uv run python -m pipeline.value_gap_check 42 33
Output: validation/value_gap_labels.json, validation/maps/value_gap_<fips>.svg
"""

from __future__ import annotations

import json
import sys
from html import escape
from pathlib import Path

import polars as pl

from pipeline.sealed import read_county_permits

ROOT = Path(__file__).resolve().parent.parent
YEARS = range(2020, 2025)


def spearman(x: list[float], y: list[float]) -> float:
    def rank(v: list[float]) -> list[int]:
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0] * len(v)
        for k, i in enumerate(order):
            r[i] = k
        return r
    rx, ry, n = rank(x), rank(y), len(x)
    return 1 - 6 * sum((a - b) ** 2 for a, b in zip(rx, ry)) / (n * (n * n - 1)) if n > 2 else float("nan")


def rates(fips: str) -> dict[str, float]:
    p = read_county_permits(ROOT / "data/processed/permits_county_annual.parquet").filter(  # D-151: sealed dropped
        pl.col("state_fips") == fips, pl.col("year").is_in(list(YEARS)))
    a = pl.read_parquet(ROOT / "data/processed/acs5_housing.parquet").select("geoid", "occupied")
    sf = p.group_by("geoid").agg((pl.col("units_1").cast(pl.Float64).sum() / len(YEARS)).alias("sf"))
    j = sf.join(a, on="geoid")
    return {r["geoid"]: 1000 * r["sf"] / r["occupied"] for r in j.iter_rows(named=True) if r["occupied"]}


def svg_map(fips: str, gaps: dict[str, float], labels: dict[str, str]) -> Path:
    shapes = pl.read_parquet(ROOT / "data/processed/county_shapes.parquet").filter(pl.col("state_fips") == fips)
    xs, ys = [], []
    for path in shapes["path"]:
        for seg in path.replace("M", " ").replace("L", " ").replace("Z", " ").split():
            x, y = map(float, seg.split(","))
            xs.append(x)
            ys.append(y)
    x0, y0, w, h = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    lim = 200_000

    def color(g: float) -> str:  # brown = gap (building does not pay), teal = building pays
        t = max(-1.0, min(1.0, g / lim))
        a, b = ((245, 245, 245), (140, 81, 10)) if t > 0 else ((245, 245, 245), (1, 102, 94))
        t = abs(t)
        return "#%02x%02x%02x" % tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))

    fs = w / 60
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0 - 10:.0f} {y0 - 3 * fs:.0f} {w + 20:.0f} {h + 7 * fs:.0f}" font-family="sans-serif">',
           f'<text x="{x0:.0f}" y="{y0 - fs:.0f}" font-size="{fs:.0f}">Value gap per new single-family home (cost floor − value ceiling), median draw</text>']
    for r in shapes.iter_rows(named=True):
        g = gaps.get(r["geoid"])
        fill = color(g) if g is not None else "#dddddd"
        tip = f'{r["name"]}: {"no data" if g is None else f"{g:+,.0f} USD per home"}; binding constraint: {labels.get(r["geoid"], "—")}'
        out.append(f'<path d="{r["path"]}" fill="{fill}" stroke="#555" stroke-width="0.4"><title>{escape(tip)}</title></path>')
    ly = y0 + h + fs
    for i, v in enumerate([-lim, -lim / 2, 0, lim / 2, lim]):
        x = x0 + i * w / 6
        out.append(f'<rect x="{x:.0f}" y="{ly:.0f}" width="{w / 7:.0f}" height="{fs:.0f}" fill="{color(v)}" stroke="#555"/>')
        out.append(f'<text x="{x:.0f}" y="{ly + 2.3 * fs:.0f}" font-size="{fs * 0.8:.0f}">{v:+,.0f}</text>')
    out.append(f'<text x="{x0:.0f}" y="{ly + 3.6 * fs:.0f}" font-size="{fs * 0.8:.0f}">USD per home (clipped at ±{lim:,}); teal = building pays, brown = gap. Descriptive (D-061).</text>')
    out.append("</svg>")
    dest = ROOT / "validation/maps" / f"value_gap_{fips}.svg"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(out) + "\n")
    return dest


def main() -> int:
    result = {"description": "Binding-constraint labels and value gap vs single-family permits per 1,000 households, 2020–2024 (no parameter fitted to these counties; D-061)", "states": {}}
    for fips in sys.argv[1:] or ["42", "33"]:
        run = json.loads((ROOT / f"outputs/run_{fips}.json").read_text())["value_gap"]["counties"]
        rate = rates(fips)
        gaps = {c["geoid"]: c["gap_per_home"]["p50"] for c in run}
        labels = {c["geoid"]: c["binding_constraint"] for c in run}
        groups: dict[str, list[float]] = {}
        for g, lab in labels.items():
            if g in rate:
                groups.setdefault(lab, []).append(rate[g])
        med = lambda v: sorted(v)[len(v) // 2]
        share = {c["geoid"]: c["gap_per_home"]["p50"] / max(1, c["value_ceiling"]["p50"]) for c in run}
        common = [g for g in share if g in rate]
        result["states"][fips] = {
            "median_permits_per_1000_households_by_label": {k: {"n": len(v), "median": round(med(v), 2)} for k, v in sorted(groups.items())},
            "spearman_gap_share_vs_permit_rate": round(spearman([share[g] for g in common], [rate[g] for g in common]), 3),
            "map": str(svg_map(fips, gaps, labels).relative_to(ROOT)),
        }
    (ROOT / "validation/value_gap_labels.json").write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
