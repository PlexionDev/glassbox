"""Lot-size distribution for the minimum-lot-size cap lever (P1 lever 2; E-079, D-114).

What:   For each density class (rural / suburban / urban, D-046), the share of single-family detached lots at least
        as large as a split threshold (twice a statutory cap: 6,000, 10,000 and 20,000 sq ft), across the truth
        counties' parcel lot-size bins. Writes validation/lot_size_cap_bins.json (aggregates only).
Why:    M1 of the lever: a lot can be split under a cap only if it holds two lots of the cap's size.
Method: Counts per acreage bin come from validation/eligible_lots_truth.json (count/statistics queries; no parcel
        records). Within a bin the share above a threshold is interpolated as if lot areas were spread evenly on a log
        scale between the bin's edges. Only counties whose acreage covers at least 80% of single-family parcels
        (the lot-room rule of D-046), ordinary groups (not rowhouse-dominant or dense-core) and the lot-room training
        split (the locked D-057 test counties are left out) are used. Output per class and threshold: n, p10, p50,
        p90 across counties; and, per cap, the mean homes a splittable lot holds (floor(area / cap), at most 4, over
        lots of at least twice the cap).
        Lot fit (D-382, F4 levers setbacks and max_stories): the same shares at the lot-fit thresholds (smallest lots
        that hold a house and a detached ADU fall near 6,500 sq ft at central values), and per class the mean over the
        same counties of each county's share of lots in each bin, so the model can read the share at any threshold
        (the share above a threshold is linear in the bin shares, so it equals the mean of the county shares). Each
        threshold is computed on its own: adding thresholds leaves the 6,000, 10,000 and 20,000 values unchanged.
Usage:  uv run python -m pipeline.lot_size_cap_bins
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from pipeline import eligible_lots

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/lot_size_cap_bins.json"
SQFT_PER_ACRE = 43_560
# Bin edges in acres; the lowest bin's lower edge is set at 1,000 sq ft for the log interpolation (no threshold
# used here falls in it).
BINS = [("lt_0115", 1_000 / SQFT_PER_ACRE, 0.115), ("b0115_025", 0.115, 0.25), ("b025_1", 0.25, 1.0),
        ("b1_10", 1.0, 10.0), ("ge_10", 10.0, 100.0)]
THRESHOLDS_SQFT = [6_000, 10_000, 20_000]
# D-382: thresholds for the lot fit (model/src/lotFit.ts); reported with the same p10 / p50 / p90 across counties.
LOT_FIT_THRESHOLDS_SQFT = [4_000, 5_000, 6_500, 8_000, 12_000]
CAPS_SQFT = [3_000, 5_000, 10_000]  # the statutory caps; a split needs a lot of at least twice the cap
MAX_HOMES = 4  # homes per split lot, capped as in the Houston case (ls_max_homes_per_split_lot)
# D-363: a density class with fewer truth counties than this (urban: two after the rows no copy could recover were
# dropped) takes its ranges from every training county of all classes, the national distribution, and says so.
MIN_CLASS_COUNTIES = 5


def share_at_least(bins: dict, sqft: float) -> float:
    """Share of lots with area ≥ sqft, log-uniform within each bin."""
    a = sqft / SQFT_PER_ACRE
    known = sum(bins.get(k, 0) for k, _, _ in BINS)
    above = 0.0
    for k, lo, hi in BINS:
        n = bins.get(k, 0)
        if a <= lo:
            above += n
        elif a < hi:
            above += n * (math.log(hi) - math.log(a)) / (math.log(hi) - math.log(lo))
    return above / known


def homes_per_split_lot(bins: dict, cap_sqft: float, steps: int = 400) -> float:
    """Mean of min(MAX_HOMES, floor(area / cap)) over lots of at least twice the cap, log-uniform within bins."""
    num = den = 0.0
    for k, lo, hi in BINS:
        n = bins.get(k, 0)
        if not n:
            continue
        for i in range(steps):  # midpoints on a log grid inside the bin
            a = math.exp(math.log(lo) + (i + 0.5) * (math.log(hi) - math.log(lo)) / steps) * SQFT_PER_ACRE
            if a >= 2 * cap_sqft:
                w = n / steps
                num += w * min(MAX_HOMES, math.floor(a / cap_sqft))
                den += w
    return num / den if den else float("nan")


def bin_shares(bins: dict) -> dict[str, float]:
    """Share of the county's lots of known area in each bin."""
    known = sum(bins.get(k, 0) for k, _, _ in BINS)
    return {k: bins.get(k, 0) / known for k, _, _ in BINS}


def quantile(xs: list[float], q: float) -> float:
    s = sorted(xs)
    pos = q * (len(s) - 1)
    lo = math.floor(pos)
    return s[lo] + (s[min(lo + 1, len(s) - 1)] - s[lo]) * (pos - lo)


def build(data_dir: Path = ROOT / "data") -> dict:
    """The file's contents, computed (D-382: a test regenerates it and compares with the committed file)."""
    truth = {r["geoid"]: r for r in json.loads(eligible_lots.TRUTH.read_text())["rows"]}
    pts = [p for p in eligible_lots.load(data_dir) if p["room_share"] is not None and p["room_split"] == "train"
           and p["group"] == p["class"]]
    out = {"description": __doc__.split("Usage:")[0].strip(), "source": "validation/eligible_lots_truth.json",
           "decision": "D-114", "experiment": "E-079", "thresholds_sqft": THRESHOLDS_SQFT,
           "lot_fit_thresholds_sqft": LOT_FIT_THRESHOLDS_SQFT, "lot_fit_decision": "D-382",
           "bin_edges_acres": {k: [lo, hi] for k, lo, hi in BINS}, "by_class": {}}
    for cls, _, _ in eligible_lots.DENSITY_CLASSES:
        own = [p for p in pts if p["class"] == cls]
        rows = own if len(own) >= MIN_CLASS_COUNTIES else pts
        shares = {t: [share_at_least(truth[p["geoid"]]["lot_bins_acres"], t) for p in rows]
                  for t in THRESHOLDS_SQFT + LOT_FIT_THRESHOLDS_SQFT}
        per_county = [bin_shares(truth[p["geoid"]]["lot_bins_acres"]) for p in rows]
        out["by_class"][cls] = {
            "n": len(rows),
            "states": sorted({p["state"] for p in rows}),
            **({} if rows is own else {"fallback": f"D-363: {len(own)} {cls} truth counties ({', '.join(sorted({p['state'] for p in own}))}), fewer than {MIN_CLASS_COUNTIES}; ranges from all {len(pts)} training counties of every class"}),
            **{f"ge_{t}": {"p10": round(quantile(v, 0.1), 3), "p50": round(quantile(v, 0.5), 3), "p90": round(quantile(v, 0.9), 3)}
               for t, v in shares.items() if v},
            **{f"homes_per_split_lot_cap_{c}": {q: round(quantile([homes_per_split_lot(truth[p["geoid"]]["lot_bins_acres"], c) for p in rows], x), 2)
                                                 for q, x in (("p10", 0.1), ("p50", 0.5), ("p90", 0.9))} for c in CAPS_SQFT if rows},
            **({"bin_shares_mean": {k: round(sum(b[k] for b in per_county) / len(per_county), 6) for k, _, _ in BINS}}
               if rows else {}),
        }
    return out


def main() -> None:
    out = build()
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    for cls, v in out["by_class"].items():
        print(cls, v["n"], {k: v[k] for k in v if k.startswith(("ge_", "homes"))})


if __name__ == "__main__":
    main()
