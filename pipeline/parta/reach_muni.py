"""Reach by municipality for the funnel's Unlocked stage (F5 funnel plan section 1.2, D-391).

What:   For HB 2186, SB 1346 and HB 2185, whether each of Pennsylvania's 2,560 municipalities (2,572 county parts) is
        reached, and the homes per lot the bill allows there, under the run's reading and under the other reading where
        reach is a question for counsel:
          - the local government classes come from the law package's reach output (outputs/law/reach/reach.json from
            `make law-reach`; the law and model sides meet only through such output files): a class row marked "uncertain"
            carries the run's modelled reading ("y" or "n"); the other reading is its opposite. In Pennsylvania only
            the city of the first class (Philadelphia) and the city of the second class (Pittsburgh) carry such a row
            that changes a municipality's answer; every other row names classes every bill reaches, or counties, which
            hold no municipality;
          - HB 2185 section 602(d): the largest building the bill allows in each whole municipality (4, 3 or 2 homes, or
            none) from 2020 decennial population and Census land area, by model/src/exclusions.ts hb2185MaxHomes on the
            group D file (D-381), called through node.
        HB 2186 and SB 1346 allow one ADU per lot (the adu_per_lot lever scales homes later); HB 2185 allows the tier.
        "Municipality without a zoning ordinance" (HB 2186: not reached; HB 2185: uncertain) cannot be applied: no open
        list of such municipalities was read, so every municipality is treated as zoned (overstates where none exists),
        as the Part A step 1 note already says.
Inputs: data/frozen/census_cousub_reach/cousub_reach_pa.csv (group D), outputs/law/reach/reach.json.
Output: outputs/funnel_geo/reach_muni.json (git-ignored).
Usage:  uv run --frozen python -m pipeline.parta.reach_muni
"""

from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GROUP_D = ROOT / "data/frozen/census_cousub_reach/cousub_reach_pa.csv"
LAW_OUT = ROOT / "outputs/law/reach/reach.json"
OUT = ROOT / "outputs/funnel_geo/reach_muni.json"
BILLS = ("HB 2186", "SB 1346", "HB 2185")
# Municipality keys (state + 5-digit county subdivision), as model/src/exclusions.ts municipality() and the 7-digit
# place codes the SB 1346 run excludes.
CITY_CLASS = {"4260000": "city of the first class", "4261000": "city of the second class"}


def parts() -> list[dict]:
    with GROUP_D.open() as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["pop_2020"], r["aland_m2"] = int(r["pop_2020"]), int(r["aland_m2"])
        r["sf_detached"], r["sf_detached_moe"] = int(r["sf_detached"]), int(r["sf_detached_moe"])
    return rows


def law_present() -> bool:
    return LAW_OUT.exists()


def law_rows() -> tuple[dict[str, list[dict]], dict]:
    """Each bill's reach rows from the law package's reach output, with its SHA-256."""
    if not LAW_OUT.exists():
        raise SystemExit("reach_muni: outputs/law/reach/reach.json missing: run make law-reach")
    doc = json.loads(LAW_OUT.read_text())
    by = {}
    for r in doc["results"]:
        for b in BILLS:
            if r.get("target", "").startswith(b + " "):
                by[b] = r["reach"]["rows"]
    if set(by) != set(BILLS):
        raise SystemExit(f"reach_muni: the law reach output lacks {sorted(set(BILLS) - set(by))}")
    return by, {"file": str(LAW_OUT.relative_to(ROOT)), "sha256": hashlib.sha256(LAW_OUT.read_bytes()).hexdigest(),
                "law_package_version": doc.get("law_package_version"), "snapshot_date": doc.get("snapshot_date")}


def class_reading(rows: list[dict], cls: str) -> dict:
    """The run's and the other reading for one local government class: 'y' or 'n' each, and whether it is uncertain."""
    row = next((r for r in rows if r["local_government_class"] == cls), None)
    if row is None:
        # the class is named only inside a broader row (HB 2186 and HB 2185 list "cities of other classes ..."; every
        # city is in their "Municipality") or not at all: covered unless a row says otherwise
        return {"run": "y", "alternative": "y", "uncertain": False, "decision": None, "basis": "no separate row: covered by the bill's Municipality definition"}
    if row["covered"] == "uncertain":
        run = row["modeled_reading"]
        return {"run": run, "alternative": "n" if run == "y" else "y", "uncertain": True, "decision": row.get("decision"), "basis": row["basis"]}
    return {"run": row["covered"], "alternative": row["covered"], "uncertain": False, "decision": row.get("decision"), "basis": row["basis"]}


NODE_TIERS = """
import { readFileSync } from "node:fs";
import { hb2185MaxHomes } from "./model/src/exclusions.ts";
const parts = JSON.parse(readFileSync(0, "utf8"));
console.log(JSON.stringify(Object.fromEntries(hb2185MaxHomes(parts))));
"""


def hb2185_tiers(rows: list[dict]) -> dict[str, int]:
    """Largest building section 602(d) allows per whole municipality, from model/src/exclusions.ts (D-381)."""
    payload = [{"geoid": r["geoid"], "pop2020": r["pop_2020"], "landSqM": r["aland_m2"], "sfDetached": r["sf_detached"], "housingUnits": int(r["homes_all"])} for r in rows]
    res = subprocess.run(["node", "--input-type=module", "-e", NODE_TIERS], input=json.dumps(payload), capture_output=True, text=True, cwd=ROOT, check=True)
    return {k: int(v) for k, v in json.loads(res.stdout).items()}


def reach() -> dict:
    rows = parts()
    law, src = law_rows()
    tiers = hb2185_tiers(rows)
    readings = {b: {m: class_reading(law[b], cls) for m, cls in CITY_CLASS.items()} for b in BILLS}
    munis: dict[str, dict] = {}
    for r in rows:
        m = r["muni"]
        if m in munis:
            munis[m]["parts"].append(r["geoid"])
            continue
        entry = {"name": r["name"], "parts": [r["geoid"]]}
        for b in BILLS:
            cr = readings[b].get(m)
            per = {}
            for reading in ("run", "alternative"):
                covered = cr is None or cr[reading] == "y"
                h = (tiers[m] if b == "HB 2185" else 1) if covered else 0
                per[reading] = {"reached": covered and h > 0, "homes_per_lot": h}
            if cr is not None and cr["uncertain"]:
                per["question_for_counsel"] = {"class": CITY_CLASS[m], "decision": cr["decision"]}
            entry[b] = per
        munis[m] = entry
    return {"what": "reach and homes per lot by municipality for HB 2186, SB 1346 and HB 2185 (funnel Unlocked stage)",
            "law_source": src, "group_d": {"file": str(GROUP_D.relative_to(ROOT)), "sha256": hashlib.sha256(GROUP_D.read_bytes()).hexdigest()},
            "readings": {b: {CITY_CLASS[m]: v for m, v in readings[b].items()} for b in BILLS},
            "not_applied": "municipality without a zoning ordinance: no open list read, every municipality treated as zoned (overstates where none exists)",
            "municipalities": munis}


def main() -> None:
    doc = reach()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    print(OUT.relative_to(ROOT), len(doc["municipalities"]), "municipalities")


if __name__ == "__main__":
    main()
