"""E-185 A1/A2 hand-check draw at the scoring commit (amendment 3, D-321; Paul 2026-11-06, decision (a)).

What:   Draws, for each measured step, 100 lots the step removed (or counted: step 5, and step 7 for ADUs) and one
        sample of 400 lots the stack kept (in L8), in the 8 test counties, with the registered seed 20261025,
        stratified by the county's density class. The procedure is fixed by validation/accuracy/e185_amendment_3.json:
          ordering   lot ids are strings "<county geoid>:<layer object id>"; each pool is sorted by county geoid,
                     then by the object id as an integer when every id in the pool is all digits, else as a string;
          allocation per pool, to strata rural, suburban, urban (that order) in proportion to the stratum's share of
                     the pool, by largest remainder (Hamilton); ties go to the earlier stratum; a stratum's allocation
                     is capped at its size and any excess passes to the next largest remainder;
          sampling   within a stratum, random.Random(s).sample(sorted ids, n) with
                     s = int(sha256("20261025|<step>|<pool>|<stratum>").hexdigest()[:12], 16); all of the stratum
                     when it has fewer lots than its allocation;
          sheets     per step, the removed and kept samples are merged and shuffled with
                     random.Random(int(sha256("20261025|sheet|<step>").hexdigest()[:12], 16)).shuffle, and the sheet
                     shows lot id, county and the sources to check, never which pool a lot came from (the verdict).
        A step with no removed lot (steps 4, 5 and 8 while they are not available) draws nothing: its A1 and A2 are
        INSUFFICIENT EVIDENCE.
Refuses: to run unless the refusing reader's scoring unlock holds (pipeline/parta/reader.py scoring_unlocked()).
Output: validation/parta/handcheck/draw.json (the key: lot id to pool; committed first at scoring, with its SHA-256)
        and validation/parta/handcheck/sheet_step<k>.csv (the reviewer's sheets, no verdict).
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
from pathlib import Path

from pipeline.parta import reader

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "validation/parta/handcheck"
SEED = 20261025
SAMPLE = {"removed": 100, "kept": 400}
STRATA = ("rural", "suburban", "urban")


class ScoringLocked(PermissionError):
    """The draw needs test-county parcel ids, which are refused until the E-185 scoring commit."""


def _seed(*parts: str) -> int:
    return int(hashlib.sha256("|".join([str(SEED), *parts]).encode()).hexdigest()[:12], 16)


def order(ids: list[str]) -> list[str]:
    """Sort by county geoid, then object id (integer when every id is all digits, else string)."""
    split = [i.split(":", 1) for i in ids]
    numeric = all(o.isdigit() for _, o in split)
    return [f"{g}:{o}" for g, o in sorted(split, key=lambda t: (t[0], int(t[1]) if numeric else t[1]))]


def allocate(sizes: dict[str, int], n: int) -> dict[str, int]:
    """Largest-remainder allocation of n across strata in proportion to their sizes, capped at each size."""
    total = sum(sizes.values())
    n = min(n, total)
    if total == 0:
        return {s: 0 for s in STRATA}
    quota = {s: n * sizes.get(s, 0) / total for s in STRATA}
    alloc = {s: min(int(quota[s]), sizes.get(s, 0)) for s in STRATA}
    while sum(alloc.values()) < n:
        open_ = [s for s in STRATA if alloc[s] < sizes.get(s, 0)]
        best = max(open_, key=lambda s: (quota[s] - alloc[s], -STRATA.index(s)))
        alloc[best] += 1
    return alloc


def draw_pool(step: str, pool: str, ids: list[str], density_class: dict[str, str]) -> list[str]:
    by = {s: order([i for i in ids if density_class[i.split(":", 1)[0]] == s]) for s in STRATA}
    alloc = allocate({s: len(v) for s, v in by.items()}, SAMPLE[pool])
    out = []
    for s in STRATA:
        if alloc[s]:
            out += random.Random(_seed(step, pool, s)).sample(by[s], alloc[s]) if alloc[s] < len(by[s]) else by[s]
    return out


def draw(pools: dict[str, dict[str, list[str]]], kept: list[str], density_class: dict[str, str]) -> dict:
    """pools: {step: {"removed": [lot ids]}}; kept: lot ids in L8. Returns the key and the sheets (no verdict)."""
    kept_sample = draw_pool("kept", "kept", kept, density_class)
    key, sheets = {}, {}
    for step in sorted(pools, key=int):
        rem = draw_pool(step, "removed", pools[step].get("removed", []), density_class)
        if not rem:
            key[step] = {"removed": [], "kept": [], "result": "INSUFFICIENT EVIDENCE (no removed lots)"}
            continue
        key[step] = {"removed": rem, "kept": kept_sample}
        rows = [{"lot": i, "county": i.split(":", 1)[0]} for i in rem + kept_sample]
        random.Random(_seed("sheet", step)).shuffle(rows)
        sheets[step] = rows
    return {"seed": SEED, "sample": SAMPLE, "key": key, "sheets": sheets}


def main() -> None:
    if not reader.scoring_unlocked():
        raise ScoringLocked("E-185 is not at its scoring commit: the hand-check draw reads test-county parcel ids and is refused")
    src = json.loads((ROOT / "validation/parta/handcheck/pools.json").read_text())  # built at scoring, through the reader
    res = draw(src["pools"], src["kept"], src["density_class"])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "draw.json").write_text(json.dumps({k: res[k] for k in ("seed", "sample", "key")}, indent=1) + "\n")
    for step, rows in res["sheets"].items():
        with (OUT / f"sheet_step{step}.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["lot", "county", "sources_to_check", "reviewer_finding"])
            w.writeheader()
            for r in rows:
                w.writerow(r | {"sources_to_check": "the step's primary layer, the parcel record, public-domain aerial imagery", "reviewer_finding": ""})
    print(hashlib.sha256((OUT / "draw.json").read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
