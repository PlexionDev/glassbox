"""E-185 split check: the registered development/test split of the Part C usable counties, computed before any build (D-315).

What:   Applies the registered E-185 hash split (sha256('glassbox-partA-2026-10-25|' + geoid), first 12 hex digits
        / 16^12 < 0.5 is test) to the Part C usable counties (validation/accuracy/partC_coverage_audit.json `usable`),
        and compares the counts with the minimums protocol v2.3's eligible_lot_test fixes. Also lists the D-057 locked
        PA units (as registered in docs/ACCURACY-PARTA-REGISTRATION.md section 6, row 2) that the hash places in the
        development half, which the registration says never move into development.
Why:    The Part A build stops at the first count below a registered minimum or deviation from the registration and
        reports it (D-315). The split depends only on county ids, so it is computed before any download, any
        measured value or any parcel query.
Inputs: validation/accuracy/partC_coverage_audit.json (usable list, geoids); validation/protocol_v2.json
        (eligible_lot_test minimums); validation/registrations/e185_registration.json (rule text, step-2 minimum).
Output: validation/accuracy/e185_split_check.json. No locked or sealed path is read; no network call.
Usage:  uv run python validation/accuracy/e185_split_check.py
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT / "validation/accuracy/partC_coverage_audit.json"
PROTOCOL = ROOT / "validation/protocol_v2.json"
REGISTRATION = ROOT / "validation/registrations/e185_registration.json"
OUT = ROOT / "validation/accuracy/e185_split_check.json"
SALT = "glassbox-partA-2026-10-25"
TEST_SHARE = 0.5
# D-057 locked PA units as the registration lists them (docs/ACCURACY-PARTA-REGISTRATION.md section 6, row 2); the
# locked set file itself is not opened.
LOCKED_PA = {
    "eligible_lots": ["42015", "42025", "42041", "42087"],
    "lot_room": ["42017", "42063", "42071", "42085", "42087", "42093", "42121", "42133"],
    "sibling_zoning": ["42001", "42025", "42045"],
}
STEP2_MIN_TEST_COUNTIES = 5  # registration section 2, step 2: fewer than 5 test counties with a measured flag


def u(geoid: str) -> float:
    return int(hashlib.sha256(f"{SALT}|{geoid}".encode()).hexdigest()[:12], 16) / 16**12


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build() -> dict:
    audit = json.loads(AUDIT.read_text())
    proto = json.loads(PROTOCOL.read_text())
    reg = json.loads(REGISTRATION.read_text())
    comps = proto["eligible_lot_test"]["components"]
    by_name = {r["county"]: r["geoid"] for r in audit["counties"]}
    rows = []
    for name in sorted(audit["usable"], key=lambda n: by_name[n]):
        g = by_name[name]
        rows.append({"geoid": g, "county": name, "u": round(u(g), 6), "half": "test" if u(g) < TEST_SHARE else "development"})
    test = [r["geoid"] for r in rows if r["half"] == "test"]
    dev = [r["geoid"] for r in rows if r["half"] == "development"]
    locked_in_dev = sorted({g for fam, ids in LOCKED_PA.items() for g in ids if g in dev})
    shortfalls = []
    for cid in ("A3", "A4"):
        need = comps[cid]["min_counties"]
        if len(test) < need:
            shortfalls.append({"component": cid, "min_counties": need, "test_counties_at_most": len(test),
                               "result_by_construction": "INSUFFICIENT EVIDENCE"})
    return {
        "experiment": "E-185",
        "decision": "D-315",
        "what": "registered development/test split of the Part C usable counties, computed from county ids only, before any build",
        "rule": reg["holdout"]["rule"],
        "inputs": {
            "partC_coverage_audit": {"path": AUDIT.relative_to(ROOT).as_posix(), "sha256": sha256(AUDIT)},
            "protocol": {"path": PROTOCOL.relative_to(ROOT).as_posix(), "version": proto["version"], "sha256": sha256(PROTOCOL)},
            "registration": {"path": REGISTRATION.relative_to(ROOT).as_posix(), "sha256": sha256(REGISTRATION)},
        },
        "counties": rows,
        "counts": {"usable": len(rows), "test": len(test), "development": len(dev)},
        "shortfalls": shortfalls,
        "step2_hoa_a3": {"min_test_counties_with_flag": STEP2_MIN_TEST_COUNTIES, "test_counties_at_most": len(test)},
        "locked_units_in_development": {
            "geoids": locked_in_dev,
            "families": {g: sorted(f for f, ids in LOCKED_PA.items() if g in ids) for g in locked_in_dev},
            "registration_says": "D-057 locked PA units may sit in the test half and never move into development (section 6, row 2)",
        },
        "pass_possible": not shortfalls,
        "possible_results": ["FAIL", "INSUFFICIENT EVIDENCE"] if shortfalls else ["PASS", "FAIL", "INSUFFICIENT EVIDENCE"],
        "status": "build stopped at this check under the stop rule (D-315): nothing downloaded, no measured value or parcel query, E-185 not scored",
    }


def main() -> None:
    OUT.write_text(json.dumps(build(), indent=1) + "\n")
    print(OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
