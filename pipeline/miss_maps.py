"""Maps of misses for cross-validated estimates (D-057).

What:   One SVG per estimate family: each truth county colored by its
        hide-one-county error (estimate vs actual), locked test counties outlined
        and left uncolored (they are scored only once, at the end), other
        counties of the same states in grey.
Why:    Errors by county type say how big misses are; a map shows where — and
        whether misses cluster (a state's coding, coasts, cities).
Usage:  uv run python -m pipeline.miss_maps   (after `make validate`)
Output: validation/maps/<family>_misses.svg
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

import polars as pl

from pipeline import crossval

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "validation/maps"
# Diverging scale (colorblind-safe brown–teal), error clipped at ±LIMIT.
NEG, MID, POS = (140, 81, 10), (245, 245, 245), (1, 102, 94)


def color(e: float, limit: float) -> str:
    t = max(-1.0, min(1.0, e / limit))
    a, b = (MID, POS) if t >= 0 else (MID, NEG)
    t = abs(t)
    return "#%02x%02x%02x" % tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def draw(family: str, errors: dict[str, float], title: str, unit: str, limit: float, shapes: pl.DataFrame,
         locked_ids: set[str] | None = None) -> Path:
    locked = crossval.locked(family) if locked_ids is None else locked_ids  # families locked by name pass GEOIDs here
    states = {g[:2] for g in [*errors, *locked]}
    sh = shapes.filter(pl.col("state_fips").is_in(sorted(states)))
    bbox = [float("inf"), float("inf"), float("-inf"), float("-inf")]
    for path in sh["path"]:
        for seg in path.replace("M", " ").replace("L", " ").replace("Z", " ").split():
            x, y = map(float, seg.split(","))
            bbox = [min(bbox[0], x), min(bbox[1], y), max(bbox[2], x), max(bbox[3], y)]
    pad = 20
    w, h = bbox[2] - bbox[0] + 2 * pad, bbox[3] - bbox[1] + 2 * pad
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{bbox[0] - pad:.0f} {bbox[1] - pad - 60:.0f} {w:.0f} {h + 110:.0f}" font-family="sans-serif">',
           f'<title>{escape(title)}</title>',
           f'<text x="{bbox[0]:.0f}" y="{bbox[1] - 40:.0f}" font-size="{w / 45:.0f}">{escape(title)}</text>']
    for r in sh.iter_rows(named=True):
        g = r["geoid"]
        if g in errors:
            fill, stroke, extra = color(errors[g], limit), "#555", ' stroke-width="0.5"'
            label = f'{r["name"]}: {errors[g]:+.3f} {unit}'
        elif g in locked:
            fill, stroke, extra = "#ffffff", "#000", ' stroke-dasharray="4 3" stroke-width="1.2"'
            label = f'{r["name"]}: locked test county (scored once at the end)'
        else:
            fill, stroke, extra = "#e3e3e3", "#fff", ' stroke-width="0.5"'
            label = r["name"]
        out.append(f'<path d="{r["path"]}" fill="{fill}" stroke="{stroke}"{extra}><title>{escape(label)}</title></path>')
    ly = bbox[3] + pad + 20
    fs = w / 90
    for i, v in enumerate([-limit, -limit / 2, 0, limit / 2, limit]):
        x = bbox[0] + i * w / 9
        out.append(f'<rect x="{x:.0f}" y="{ly:.0f}" width="{w / 10:.0f}" height="{fs:.0f}" fill="{color(v, limit)}" stroke="#555"/>')
        out.append(f'<text x="{x:.0f}" y="{ly + 2.4 * fs:.0f}" font-size="{fs:.0f}">{v:+.2f}</text>')
    out.append(f'<text x="{bbox[0]:.0f}" y="{ly + 4 * fs:.0f}" font-size="{fs:.0f}">{escape(unit)} (clipped at ±{limit}); dashed outline = locked test county; grey = no truth data</text>')
    out.append("</svg>")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dest = OUT_DIR / f"{family}_misses.svg"
    dest.write_text("\n".join(out) + "\n")
    return dest


def main() -> int:
    shapes = pl.read_parquet(ROOT / "data/processed/county_shapes.parquet")
    v = json.loads((ROOT / "validation/eligible_lots_validation.json").read_text())
    lots = {e["geoid"]: e["error"] for e in v["lot_count"]["errors"] if e["geoid"] not in crossval.locked("eligible_lots")}
    room = {e["geoid"]: e["error"] for e in v["lot_room"]["errors"] if e["geoid"] not in crossval.locked("lot_room")}
    for fam, errs, title, unit, lim in (
        ("eligible_lots", lots, "Eligible single-family lots: hide-one-county error", "log(actual ÷ estimate)", 0.25),
        ("lot_room", room, "Lots with room (≥ ~5,000 sq ft): hide-one-county error", "actual − estimate, share points", 0.25),
    ):
        p = draw(fam, errs, title, unit, lim, shapes)
        print(f"{p.relative_to(ROOT)}  {p.stat().st_size:,} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
