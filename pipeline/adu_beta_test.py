"""E-051: ADU uptake's response to home values (β) — out-of-state transfer and California fit, one-SE rule.

What:   For each candidate β, runs cli/adu-transfer.ts (California per-type levels from the 2022–2023 tuning counties,
        applied to places outside California) and scores:
          - out of state, hide-one-state: the held-out state's places get the California estimate × a transfer level
            fitted on the other states (observed ÷ estimated, pooled), error per place = |log((obs+1)/(est+1))| over
            its window; states: Oregon (DLCD HB 4006 city reports), New Hampshire (town reports), Washington when its
            place file is present;
          - California, hide-one-county: each tuning county's 2022–2023 permits from the other counties' levels.
        Each candidate is compared with production's β (1.2) by the mean paired difference in error and its
        county-clustered standard error (D-065 amendment: transfer weighed alongside California fit). Also the rank
        correlation of the log miss with log county home value, per state.
Why:    The California 2017 retrocast showed misses rising with home value (E-051); β is not changed on that scored
        case alone.
Inputs: GLASSBOX_ADU_TRANSFER_DIR (place files, not committed while their terms are confirmed).
Output: validation/adu_beta_test.json (aggregates only).
Usage:  GLASSBOX_ADU_TRANSFER_DIR=... uv run python -m pipeline.adu_beta_test [--betas 0.8,1.2,1.9,2.5]
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRODUCTION = 1.2


def run(beta: float, tmp: Path) -> dict:
    det = tmp / f"details_{beta}.json"
    subprocess.run(["node", "cli/adu-transfer.ts", "--beta", str(beta), "--out", str(tmp / f"summary_{beta}.json"), "--details", str(det)],
                   cwd=ROOT, check=True, capture_output=True, env=os.environ)
    return json.loads(det.read_text())


def err(o: float, e: float) -> float:
    return abs(math.log((o + 1) / (e + 1)))


def spearman(x: list[float], y: list[float]) -> float:
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        for k, i in enumerate(order):
            r[i] = k
        return r
    rx, ry = ranks(x), ranks(y)
    n = len(x)
    mx, my = sum(rx) / n, sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else float("nan")


def score(d: dict, transfer: str = "pooled") -> dict:
    """Per-unit errors: out-of-state places (hide-one-state transfer) and California counties."""
    places = defaultdict(lambda: {"o": 0.0, "e": 0.0})
    for r in d["places"]:
        k = (r["state"], r["place"], r["county"], r["value"])
        places[k]["o"] += r["observed"]
        places[k]["e"] += r["estimated"]
    states = sorted({k[0] for k in places})
    out = {}
    def state_ratio(st: str) -> float:
        o = sum(v["o"] for k, v in places.items() if k[0] == st)
        e = sum(v["e"] for k, v in places.items() if k[0] == st)
        return o / e if e > 0 and o > 0 else 1.0
    for s in states:
        if transfer == "pooled":  # observed ÷ estimated over the other states' places (large places weigh most)
            o = sum(v["o"] for k, v in places.items() if k[0] != s)
            e = sum(v["e"] for k, v in places.items() if k[0] != s)
            t = o / e if e > 0 else 1.0
        else:  # each other state counts once: geometric mean of their ratios
            others = [math.log(state_ratio(x)) for x in states if x != s]
            t = math.exp(sum(others) / len(others))
        for k, v in places.items():
            if k[0] == s:
                out[k] = {"err": err(v["o"], t * v["e"]), "cluster": k[2], "lr": math.log((v["o"] + 1) / (t * v["e"] + 1)), "value": k[3], "state": s}
    ca = {("CA", c["geoid"]): {"err": err(c["observed"], c["estimated"]), "cluster": c["geoid"], "lr": math.log((c["observed"] + 1) / (c["estimated"] + 1)),
                               "value": c["value"], "state": "CA"} for c in d["california_hide_one_county"]}
    return {"out": out, "ca": ca}


def paired(a: dict, b: dict) -> dict:
    """Mean of (error under b − error under a) and its cluster-robust SE (clusters = counties)."""
    keys = [k for k in a if k in b]
    by = defaultdict(float)
    for k in keys:
        by[a[k]["cluster"]] += b[k]["err"] - a[k]["err"]
    n = len(keys)
    mean = sum(by.values()) / n
    g = len(by)
    var = sum((s - mean * sum(1 for k in keys if a[k]["cluster"] == c)) ** 2 for c, s in by.items()) / n ** 2 * g / max(1, g - 1)
    return {"mean_change_in_abs_log_error": round(mean, 4), "se_county_clustered": round(math.sqrt(var), 4), "units": n, "clusters": g}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--betas", default="0.8,1.2,1.9,2.5")
    ap.add_argument("--transfer", choices=["pooled", "state_mean"], default="pooled")
    ap.add_argument("--out", default="validation/adu_beta_test.json")
    a = ap.parse_args()
    betas = [float(x) for x in a.betas.split(",")]
    if PRODUCTION not in betas:
        betas.append(PRODUCTION)
    with tempfile.TemporaryDirectory() as tmp:
        scores = {b: score(run(b, Path(tmp)), a.transfer) for b in betas}
    base = scores[PRODUCTION]
    res = {"description": __doc__.split("\n\n")[0], "production_beta": PRODUCTION, "transfer_level": a.transfer,
           "states": sorted({v["state"] for v in base["out"].values()}), "candidates": {}}
    for b, s in scores.items():
        row = {"out_of_state_mae": round(sum(v["err"] for v in s["out"].values()) / len(s["out"]), 4),
               "california_hide_one_county_mae": round(sum(v["err"] for v in s["ca"].values()) / len(s["ca"]), 4),
               "value_gradient_spearman": {st: round(spearman([math.log(v["value"]) for v in s[part].values() if v["state"] == st and v["value"]],
                                                              [v["lr"] for v in s[part].values() if v["state"] == st and v["value"]]), 2)
                                           for part in ("out", "ca") for st in sorted({v["state"] for v in s[part].values()})},
               "units": {st: sum(1 for v in {**s["out"], **s["ca"]}.values() if v["state"] == st) for st in sorted({v["state"] for v in {**s["out"], **s["ca"]}.values()})}}
        if b != PRODUCTION:
            row["vs_production_out_of_state"] = paired(base["out"], s["out"])
            row["vs_production_california"] = paired(base["ca"], s["ca"])
            row["vs_production_out_of_state_by_state"] = {st: paired({k: v for k, v in base["out"].items() if v["state"] == st}, s["out"])
                                                          for st in sorted({v["state"] for v in base["out"].values()})}
        res["candidates"][str(b)] = row
    (ROOT / a.out).write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
