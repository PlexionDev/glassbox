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
Output: validation/accuracy/e185_split_check.json, with the split as amended by validation/accuracy/e185_amendment_2.json
        (D-316: locked units moved to the test half). No locked or sealed path is read; no network call.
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
AMENDMENT_2 = ROOT / "validation/accuracy/e185_amendment_2.json"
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
BETA_MIN_DEV_COUNTIES = 5  # registration section 3.1: beta fitted only with a measured HOA indicator in at least 5 development counties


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
    # D-342 (2026-11-07): Philadelphia's layer was withdrawn from Part C after this split was registered (its terms
    # prohibit commercial use). The registered split is kept as registered and the withdrawal is recorded beside it:
    # E-185 is deferred and unscored (D-334), and if it is ever run the withdrawn county is out of its test half.
    withdrawn = sorted((audit.get("not_allowed_d342") or {}).get("counties", []), key=lambda n: by_name[n])
    registered_usable = sorted([*audit["usable"], *withdrawn], key=lambda n: by_name[n])
    rows = []
    for name in registered_usable:
        g = by_name[name]
        rows.append({"geoid": g, "county": name, "u": round(u(g), 6), "half": "test" if u(g) < TEST_SHARE else "development"})
    test = [r["geoid"] for r in rows if r["half"] == "test"]
    dev = [r["geoid"] for r in rows if r["half"] == "development"]
    locked_in_dev = sorted({g for fam, ids in LOCKED_PA.items() for g in ids if g in dev})
    # Amendment 2 (D-316): locked units the hash places in development move to the test half.
    am = json.loads(AMENDMENT_2.read_text())
    moved = sorted(g for g in locked_in_dev if g in am["holdout_as_amended"]["moved_to_test"])
    test_am = sorted(test + moved)
    dev_am = sorted(g for g in dev if g not in moved)
    locked_left = sorted({g for ids in LOCKED_PA.values() for g in ids if g in dev_am})
    shortfalls = []
    for cid in ("A3", "A4"):
        need = comps[cid]["min_counties"]
        if len(test_am) < need:
            shortfalls.append({"component": cid, "min_counties": need, "test_counties_at_most": len(test_am),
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
        "amendment_2": {"file": AMENDMENT_2.relative_to(ROOT).as_posix(), "sha256": sha256(AMENDMENT_2),
                        "moved_to_test": moved, "test": test_am, "development": dev_am,
                        "counts": {"test": len(test_am), "development": len(dev_am)},
                        "locked_units_left_in_development": locked_left,
                        "hoa_beta_fittable": len(dev_am) >= BETA_MIN_DEV_COUNTIES},
        "step2_hoa_a3": {"min_test_counties_with_flag": STEP2_MIN_TEST_COUNTIES, "test_counties_at_most": len(test_am)},
        "locked_units_in_development": {
            "geoids": locked_in_dev,
            "families": {g: sorted(f for f, ids in LOCKED_PA.items() if g in ids) for g in locked_in_dev},
            "registration_says": "D-057 locked PA units may sit in the test half and never move into development (section 6, row 2)",
        },
        "withdrawn_after_registration": {
            "decision": "D-342",
            "counties": [{"geoid": by_name[n], "county": n, "half_as_registered": "test" if u(by_name[n]) < TEST_SHARE else "development"} for n in withdrawn],
            "note": "withdrawn from Part C after registration: the City of Philadelphia's Terms of Use prohibit commercial use without prior written permission; the registered split above is unchanged; E-185 stays deferred and unscored, and a run would have one test county fewer",
        },
        "pass_possible": not shortfalls,
        "possible_results": ["FAIL", "INSUFFICIENT EVIDENCE"] if shortfalls else ["PASS", "FAIL", "INSUFFICIENT EVIDENCE"],
        "status": "the registered split stopped the build (D-315); amendment 2 (D-316) moves the locked units to test, filed before any download or measured value; E-185 stays unscored",
    }


def main() -> None:
    OUT.write_text(json.dumps(build(), indent=1) + "\n")
    print(OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
