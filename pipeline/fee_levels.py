"""Pennsylvania's documented fee levels, as a committed record the documents can cite: `python -m pipeline.fee_levels`.

What:   Reads the pooled fee prior (assumptions/fees_pooled.json, level_prior for Pennsylvania, state 42) and writes
        validation/fee_levels.json: the median fee per new single-family home for each county density class
        (exp(mean_log), the median of the log-normal prior the fee companion draws from), and the lowest and highest
        of the three. Nothing is fitted here; the values are a transform of the committed prior.
Why:    Paul's ruling of 2026-12-10 on the economist review: beside every fee benchmark result, point to the
        documented-fee companion result and say that Pennsylvania's documented fees run about $6,000 to $13,000 per
        home, with the source. The Rules Gate (R14) checks every figure against a JSON value, and the prior stores logs,
        so this record holds the figures as the documents print them.
Usage:  uv run --frozen python -m pipeline.fee_levels           (write the record)
        uv run --frozen python -m pipeline.fee_levels --check   (exit 1 if the record differs from the prior)
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIOR = "assumptions/fees_pooled.json"
OUT = ROOT / "validation/fee_levels.json"
CLASSES = ("urban", "suburban", "rural")


def prior_date() -> str:
    """The date the pooled prior was last committed (its build date in the repository history)."""
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%ad", "--date=short", "--", PRIOR], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        out = ""
    return out or "unknown"


def build() -> dict:
    prior = json.loads((ROOT / PRIOR).read_text())["level_prior"]["42"]
    med = {k: round(math.exp(prior[k]["mean_log"]), 2) for k in CLASSES}
    return {
        "what": "Median fee per new single-family home in Pennsylvania by county density class: exp(mean_log) of the pooled "
                "log-normal fee prior the documented-fee companion draws from (pipeline/fee_levels.py).",
        "source": PRIOR,
        "source_field": "level_prior for Pennsylvania (state 42), mean_log by county density class",
        "as_of": prior_date(),
        "pa_median_fee_by_class": med,
        "pa_low": min(med.values()),
        "pa_high": max(med.values()),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    rec = build()
    if a.check:
        old = json.loads(OUT.read_text()) if OUT.is_file() else None
        keep = {k: v for k, v in rec.items() if k != "as_of"}
        if old is None or {k: v for k, v in old.items() if k != "as_of"} != keep:
            print(f"{OUT.relative_to(ROOT)} is out of date: run uv run --frozen python -m pipeline.fee_levels")
            sys.exit(1)
        return
    OUT.write_text(json.dumps(rec, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {rec['pa_low']:,.0f} to {rec['pa_high']:,.0f}")


if __name__ == "__main__":
    main()
