"""E-187 amendment 3 (D-310): Nebraska added after the D-310 survey, and the DC rule. Writes
validation/accuracy/e187_amendment_3.json from the survey, the candidates file and the multistate manifest (counts only).
Usage: uv run --frozen python validation/accuracy/partc_multistate_amendment3.py"""

from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import polars as pl  # noqa: E402
import yaml  # noqa: E402

from pipeline import protocol_v2  # noqa: E402
from pipeline.partc_parcels import PERSONAL, YEAR_FIELD  # noqa: E402
from pipeline.sealed import read_county_permits  # noqa: E402

ACC = ROOT / "validation/accuracy"
KEPT = ["State_PID", "Parcel_ID", "County_ID", "GIS_Acres", "Acres_Deeded", "Shape__Area", "Land_Value", "Improvements_Value",
        "Other_Impr_Value", "Ag_Land_Value", "Total_Assessed_Value", "Classification_Code", "Property_Parcel_Status",
        "Property_Parcel_Type", "Property_SubClass", "Parcel_Size", "Zoning", "ImpSF"]
NEVER = ["Situs_Address", "Ph_ address fields", "GeoCode", "Legal_Description", "Twn", "Sect", "Rng", "Qrt", "Subdivision", "ASSRLOC",
         "Location", "City_Size", "Ownership_Type", "TAXDIST", "School_District fields", "Source_Document", "Sales_Date",
         "Sales_Value", "Sale_Useability", "CAMAUpdate", "ShapeUpdate", "Parcel_URL", "RCN", "QualImp", "CondImp",
         "Neighborhood", "Irrigation_Type"]
RULING = ("Paul (2026-10-26), verbatim: \"Redirects: (b), follow up to 5 redirects within the same organisation's domain, log every "
          "hop, refuse any that leave it; this only lets the survey read terms, not admit states. 2. Colorado: (b), keep it out. "
          "3. DC: (c), count it as defined, but any pass must also hold with DC left out; disclose it as a single-county state.\"")


def main() -> int:
    sv = json.loads((ACC / "partC_multistate_survey.json").read_text())
    ne = next(s for s in sv["states"] if s["state"] == "NE")
    cand = {s["state"]: s for s in yaml.safe_load((ACC / "partC_multistate_candidates.yaml").read_text())["states"]}["NE"]
    us = sorted(g for g, e in ne["counties"].items() if e["tier"] in ("P1", "P2") and not e.get("kept_out"))
    assert not [f for f in KEPT if PERSONAL.search(f)] and YEAR_FIELD.match("BuildingYear")
    counties = [{"geoid": g, "county": ne["counties"][g]["county"], "tier": ne["counties"][g]["tier"],
                 "where": f"County_ID = '{g[2:]}'", "parcels_survey": ne["counties"][g]["parcels"]} for g in us]
    acq = {"state": "NE", "state_fips": "31", "service": cand["layer"]["service"], "geometry": "none requested (returnGeometry=false)",
           "max_record_count": 2000, "terms_class": cand["terms_class"], "terms_quote": cand["terms_quote"],
           "lot_size": cand["fields"]["lot_size"], "residential": cand["residential"], "fields_kept": KEPT,
           "fields_gated": ["BuildingYear"], "never_requested": NEVER, "counties": counties,
           "parcels_survey": sum(c["parcels_survey"] for c in counties)}
    reg = json.loads((ACC / "partC_multistate_registration_DRAFT.json").read_text())
    man = json.loads((ACC / "partC_multistate_manifest.json").read_text())["states"]
    uni = {"42": reg["test_set"]["counties"]["42"], "31": us}
    for r in man.values():
        gs = sorted(g for g, c in r["counties"].items() if (c.get("sanity") or {}).get("status") == "pass")
        uni[gs[0][:2]] = gs

    def adeq(fm: dict) -> dict:
        cy = (read_county_permits(columns=["geoid", "year"])
              .filter(pl.col("geoid").is_in([g for v in fm.values() for g in v]) & pl.col("year").is_between(2010, 2025)).unique())
        r = copy.deepcopy(reg)
        r["test_set"].update(state_fips=sorted(fm), rows=4 * cy.height)
        r.update(gate="noninferiority", calibration_gating=True)
        a = protocol_v2.adequacy(r)
        return {"states": len(fm), "counties": sum(len(v) for v in fm.values()), "rows": 4 * cy.height,
                "pass_possible_gated_design": a["pass_possible"], "components": {c["component"]: c["counts"] for c in a["components"]}}
    with_dc, no_dc = adeq(uni), adeq({k: v for k, v in uni.items() if k != "11"})
    a2 = ACC / "e187_amendment_2.json"
    d = {"experiment": "E-187", "amendment": 3, "date": "2026-10-26", "decision": "D-310", "ruling": RULING,
         "kind": "dated amendment before scoring: Nebraska added (survey under D-310) and the DC rule (D-310)",
         "built_by": "validation/accuracy/partc_multistate_amendment3.py",
         "registration": "validation/accuracy/partC_multistate_registration_DRAFT.json",
         "registration_sha256": "421466115f5dcb53a25962a63f1bd8a831624557f2d1024f84c29e20041cc652",
         "registration_commit": "94280f0b6be59886374906b9141aaf53c6b83d8a",
         "amends": ["validation/accuracy/e187_amendment_1.json", "validation/accuracy/e187_amendment_2.json"],
         "amendment_2_sha256": hashlib.sha256(a2.read_bytes()).hexdigest(),
         "registration_unchanged": True, "nothing_scored": True, "outcomes_read": False,
         "outcomes_note": "Survey reads (terms, licence, metadata, field lists, code table and count queries) only; no NE record is "
                          "requested before this amendment is pushed. No outcome, year-built value or recent-construction field read; "
                          "no gated file opened.",
         "states_added": {"NE": {
             "why": "clears the bar: disclaimer-only terms (OCIO item licenseInfo), a keyless layer reachable once the guard follows "
                    "gis.ne.gov's robots.txt redirect within ne.gov (D-310; the hop is logged), a land-use field (Property_Parcel_Type; "
                    "code table: Title 350 Chapter 10 section 005.02) and a lot-size field. 93 counties: 91 at P1 or P2; Lancaster "
                    "(no parcel type) and Sioux (use 0.91) below the use cut-off; 15 flagged by D-042 (0.31 to 0.75) and kept out; "
                    f"{len(us)} usable",
             "acquisition": acq,
             "outcomes_already_seen": "county permit totals in the test window read in the national baseline back-tests "
                                      "(E-058, E-108b, E-117); no Nebraska case or retrocast"}},
         "states_not_added": {
             "IN": "robots.txt redirects within in.gov (4 hops, logged) to the portal home page, an HTML page: unreadable, refused",
             "IA": "robots read after one same-domain redirect, but the parcel service is not started and no other parcel service is listed",
             "CO": "Paul (D-310): keep it out; terms that are not clearly open stay out (no-resale clause)",
             "MA, OH": "still unreachable (MA robots HTTP 502; Ohio hosts HTTP 500 or no answer)"},
         "dc_rule": {"rule": "DC (FIPS 11) counts as a state, as protocol v2.3 defines states by FIPS code; any PASS must also hold with "
                             "DC left out: every gating component is scored with and without DC's rows and passes only if both pass. DC "
                             "is disclosed as a single-county state (one county-equivalent, 11001) in the plan and in every E-187 report",
                     "adequacy_with_dc": with_dc, "adequacy_without_dc": no_dc},
         "universe_after": {"states": len(uni), "counties": sum(len(v) for v in uni.values()),
                            "counties_by_state": {k: len(v) for k, v in sorted(uni.items())}},
         "gate_after": (f"report_only: {with_dc['states']} states with DC ({no_dc['states']} without) against 10; pass_possible for the "
                        f"gated design {with_dc['pass_possible_gated_design']} with DC and {no_dc['pass_possible_gated_design']} without")}
    (ACC / "e187_amendment_3.json").write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")
    print(d["universe_after"], d["gate_after"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
