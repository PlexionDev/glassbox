"""Draft registration E-187 (D-306): Part C hybrid test widened to the states whose open statewide parcel layers qualify.

What:   Builds validation/accuracy/partC_multistate_registration_DRAFT.json from the E-186 draft (same design, the H0 to
        H4 thresholds Paul approved as written, D-305; same window, seed and year-built gate) and the multistate survey
        (validation/accuracy/partC_multistate_survey.json): the universe is Pennsylvania's 11 usable counties plus every
        county at P2 or better in a qualifying state, less the excluded counties; states are the clusters (protocol
        v2.3). Rows are counted from the geoid and year columns of the county permit table through
        pipeline.sealed.read_county_permits (sealed county-years dropped unread); no permit column is read. Runs protocol
        v2.3's adequacy check on counts only, for the gated design and as registered.
Gate:   gating (noninferiority, calibration gating) only if at least 10 states qualify and the gated design's
        pass_possible is true; otherwise report_only, said plainly.
Usage:  uv run --frozen python validation/accuracy/partc_multistate_registration.py
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import polars as pl  # noqa: E402

from pipeline import protocol_v2  # noqa: E402
from pipeline.sealed import read_county_permits  # noqa: E402

E186 = ROOT / "validation/accuracy/partC_registration_DRAFT.json"
SURVEY = ROOT / "validation/accuracy/partC_multistate_survey.json"
OUT = ROOT / "validation/accuracy/partC_multistate_registration_DRAFT.json"
TEST_YEARS = range(2010, 2026)
SIZES = ("1", "2", "3-4", "5+")
PA_USABLE = {"42001": "Adams", "42009": "Bedford", "42015": "Bradford", "42017": "Bucks", "42019": "Butler",
             "42041": "Cumberland", "42053": "Forest", "42063": "Indiana", "42091": "Montgomery",
             "42101": "Philadelphia", "42121": "Venango"}
STATE_ABBR = {"42": "PA", "55": "WI", "34": "NJ", "37": "NC", "24": "MD", "36": "NY", "11": "DC", "27": "MN"}

# Outcomes already seen, per state (from the decision log; no outcome was read for this list).
SEEN = {
    "PA": "county permits in the test window read in development: P1 (35 counties' 2023-2025 2-4 counts, Allegheny, Dauphin), T3 and the freeze-3 baseline back-tests (E-186 disclosure)",
    "WI": "county permit totals in the test window read in the national baseline back-tests (E-058, E-108b, E-117; revised-history diagnostics); no Wisconsin case or retrocast",
    "NJ": "county permit totals in the test window read in the national baseline back-tests (E-058, E-108b, E-117); no New Jersey case or retrocast",
    "NC": "county permit totals read in the national back-tests run after D-284 lifted the no-inspection rule; the Raleigh case (Wake, Durham) was scored at freeze-3 (D-281) and both counties are excluded whole",
    "MD": "county permit totals in the test window read in the national baseline back-tests (E-058, E-108b, E-117); no Maryland case or retrocast",
    "NY": "county permit totals in the test window read in the national baseline back-tests (E-058, E-108b, E-117); no New York case or retrocast",
    "DC": "the District's permit totals in the test window read in the national baseline back-tests (E-058, E-108b, E-117)",
    "MN": "county permit totals in the test window read in the national baseline back-tests; Hennepin (Minneapolis tuning retrocast, 2-4 counts read in P1) is excluded whole",
}


def density_class(geoids: list[str]) -> dict[str, str]:
    acs = pl.read_parquet(ROOT / "data/processed/acs5_housing.parquet").select(["geoid", "housing_units"])
    land = pl.read_parquet(ROOT / "data/processed/county_land_area.parquet").select(["geoid", "land_sqmi"])
    d = acs.join(land, on="geoid")
    dens = {g: h / a for g, h, a in zip(d["geoid"], d["housing_units"], d["land_sqmi"]) if a}
    return {g: ("rural" if dens[g] < 75 else "suburban" if dens[g] < 750 else "urban") for g in geoids}


# Phase 3 field lists, fixed here before any record is acquired. Kept: non-personal fields only (no owner, mailing,
# site-address or sale field); gated: year built only; never requested: personal fields and fields that encode recent
# construction (change, edit, revision and transform dates, permit and inspection codes, sale dates).
FIELDS = {
    "WI": {"kept": ["PARCELID", "PROPCLASS", "AUXCLASS", "GISACRES", "DEEDACRES", "ASSDACRES", "LNDVALUE", "IMPVALUE",
                    "CNTASSDVALUE", "ESTFMKVALUE", "IMPROVED", "LONGITUDE", "LATITUDE"],
           "gated": [],
           "never": ["OWNERNME1", "OWNERNME2", "PSTLADRESS", "SITEADRESS and its address parts", "ZIPCODE", "PARCELDATE",
                     "LOADDATE", "TAXROLLYEAR", "NETPRPTA", "GRSPRPTA"]},
    "NJ": {"kept": ["PAMS_PIN", "PCL_MUN", "PROP_CLASS", "PROP_USE", "BLDG_CLASS", "BLDG_DESC", "LAND_DESC", "CALC_ACRE",
                    "LAND_VAL", "IMPRVT_VAL", "NET_VALUE", "DWELL", "COMM_DWELL", "PCLQCODE", "SHAPE_Area"],
           "gated": ["YR_CONSTR"],
           "never": ["OWNER_NAME", "ST_ADDRESS", "CITY_STATE", "ZIP_CODE", "ZIP5", "ZIP_PLUS4", "PROP_LOC", "FAC_NAME",
                     "DEED_BOOK", "DEED_PAGE", "DEED_DATE", "SALES_CODE", "SALE_PRICE", "PCLLASTUPD", "PCL_PBDATE", "LAST_YR_TX"]},
    "NC": {"kept": ["parno", "cntyfips", "gisacres", "st_area(shape)", "landval", "improvval", "parval", "parvaltype",
                    "parusecode", "parusedesc", "parusecd2", "parusedsc2", "struct", "structno", "multistruc", "presentval"],
           "gated": ["structyear"],
           "never": ["ownname", "ownname2", "ownfrst", "ownlast", "owntype", "subowntype", "subsurfown", "mailadd and its parts",
                     "siteadd and its parts", "saledate", "saledatetx", "legdecfull", "subdivisio", "revisedate", "reviseyear",
                     "revdatetx", "sourcedate", "sourcedatx", "sourceref", "transfdate"]},
    "MD": {"kept": ["ACCTID", "JURSCODE", "RESITYP", "LU", "DESCLU", "CIUSE", "ACRES", "LANDAREA", "LUOM", "WIDTH", "DEPTH",
                    "NFMLNDVL", "NFMIMPVL", "NFMTTLVL", "SQFTSTRC", "BLDG_STORY", "BLDG_UNITS", "STRUBLDG", "STRUSTYL",
                    "STRUCNST", "STRUGRAD", "PFUW", "PFUS", "ZONING"],
           "gated": ["YEARBLT"],
           "never": ["ADDRESS and its parts", "OWNADD1", "OWNADD2", "OWNCITY", "OWNSTATE", "OWNERZIP", "OWNZIP2",
                     "PREMS fields", "OOI", "LEGAL1-3", "DR1LIBER", "DR1FOLIO", "GR1LIBR1", "GR1FOLO1", "CONVEY1", "TRADATE",
                     "CONSIDR1", "PERMITTYP", "LASTINSP", "LASTASSD", "ZNCHGDAT", "RZREALDAT", "PLNDEVDAT", "ENTZNDAT",
                     "NPRCTSTDAT", "HOMQLCOD", "HOMQLDAT", "MDPVDATE", "SDATDATE", "SDATWEBADR"]},
    "NY": {"kept": ["SWIS_SBL_ID", "SWIS", "PROP_CLASS", "ROLL_SECTION", "ACRES", "CALC_ACRES", "FRONT", "DEPTH", "LAND_AV",
                    "TOTAL_AV", "FULL_MARKET_VAL", "SQFT_LIVING", "BLDG_STYLE", "SEWER_TYPE", "WATER_SUPPLY", "UTILITIES",
                    "USED_AS_CODE"],
           "gated": ["YR_BLT"],
           "never": ["PARCEL_ADDR", "LOC_ST_NBR", "LOC_STREET", "LOC_UNIT", "LOC_ZIP", "MAIL_ADDR and its parts",
                     "ADD_MAIL fields", "PRIMARY_OWNER", "ADD_OWNER", "OWNER_TYPE", "NYS_NAME", "BOOK", "PAGE", "ROLL_YR",
                     "SPATIAL_YR"]},
    "DC": {"kept": ["SSL", "USECODE", "PROPTYPE", "CLASSTYPE", "LANDAREA", "PHASELAND", "PHASEBUILD", "ASSESSMENT"],
           "gated": [],
           "never": ["OWNERNAME", "CAREOFNAME", "ADDRESS1", "ADDRESS2", "CITYSTZIP", "PREMISEADD", "MAR_ID", "RECORDATION_DT",
                     "SALEPRICE", "SALEDATE", "INSTNO", "SALETYPE", "MORTGAGECO", "EXTRACTDAT", "tax, penalty and balance fields"]},
    "MN": {"kept": ["state_pin", "co_code", "useclass1", "useclass2", "dwell_type", "num_units", "acres_poly", "acres_deed",
                    "Shape__Area", "emv_land", "emv_bldg", "emv_total", "fin_sq_ft"],
           "gated": ["year_built"],
           "never": ["owner_name", "owner_more", "own_add_l1-l4", "tax_name", "tax_add_l1-l4", "site address parts", "zip",
                     "homestead", "sale_date", "sale_value", "edit_date", "exp_date", "tax_year", "mkt_year", "agpre_enrd",
                     "agpre_expd", "abb_legal"]},
}


# D-042 residential rule on the records where use codes are set by each county (NC, MN): fixed before acquisition,
# applied the same way in every county (D-136), labelled approximate.
SINGLE_UNIT_RE = {"include": r"(?i)single|1 unit|one unit|1[- ]?fam|one[- ]fam|sing fam|\bsfr\b|\bsfd\b",
                  "exclude": r"(?i)vacant|condo|town|mobile|manuf|\bmh\b|multi|duplex|apart|seasonal|unimproved|garage"}
RECORD_RULE = {"NC": {"field": "parusedesc", **SINGLE_UNIT_RE, "definition": "single_unit_any",
                      "basis": "approximate: county use descriptions naming a single-unit home, without vacant, condominium, "
                               "townhouse, mobile or multi-unit words; against ACS 1-unit homes x 0.98"},
               "MN": {"field": "useclass1", **SINGLE_UNIT_RE, "definition": "single_unit_any",
                      "basis": "approximate: county use classes naming a single residential unit, without vacant, condominium, "
                               "townhouse, seasonal or multi-unit words; against ACS 1-unit homes x 0.98"}}


def acquisition_plan(sv: dict, by_state: dict[str, list[str]]) -> list[dict]:
    """Per added state: the service, the usable counties with the where clause that selects each, and the field lists."""
    import yaml

    from pipeline.partc_multistate_survey import CANDIDATES, county_fips
    cand = {s["state"]: s for s in yaml.safe_load(CANDIDATES.read_text())["states"]}
    out = []
    for s in sv["states"]:
        if not s["qualifies"]:
            continue
        st, lay = cand[s["state"]], cand[s["state"]]["layer"]
        raw = sv["counts"][s["state"]]["by_county_total"]
        cf, kind = lay.get("county_field"), lay.get("county_key")
        counties = []
        for g in by_state[s["state_fips"]]:
            if kind == "dc":
                where = "1=1"
            elif kind == "nj_mun_code":
                where = f"{cf} LIKE '{(int(g[2:]) + 1) // 2:02d}%'"
            else:
                keys = [k for k in raw if county_fips(st, k) == g]
                where = " OR ".join(f"{cf} = '{k}'" for k in keys)
            counties.append({"geoid": g, "county": s["counties"][g]["county"], "tier": s["counties"][g]["tier"],
                             "where": where, "parcels_survey": s["counties"][g]["parcels"]})
        f = FIELDS[s["state"]]
        point = "point" in str(lay.get("geometry", ""))
        out.append({"state": s["state"], "state_fips": s["state_fips"], "service": lay["service"],
                    "geometry": "points (lon, lat kept)" if point else "none requested (returnGeometry=false)",
                    "max_record_count": lay.get("max_record_count"), "terms_class": s["terms_class"],
                    "terms_quote": s["terms_quote"], "lot_size": st["fields"]["lot_size"], "residential": st.get("residential") or RECORD_RULE.get(s["state"]),
                    "fields_kept": f["kept"], "fields_gated": f["gated"], "never_requested": f["never"], "counties": counties,
                    "parcels_survey": sum(c["parcels_survey"] for c in counties)})
    return out


def main() -> int:
    base = json.loads(E186.read_text())
    sv = json.loads(SURVEY.read_text())
    qual = [s for s in sv["states"] if s["qualifies"]]
    universe = dict(PA_USABLE)
    by_state = {"42": sorted(PA_USABLE)}
    for s in qual:
        gs = sorted(g for g, e in s["counties"].items() if e["tier"] in ("P1", "P2") and not e.get("kept_out"))
        by_state[s["state_fips"]] = gs
        universe.update({g: s["counties"][g]["county"] for g in gs})
    states = sorted(by_state)
    # distinct county-years (St. Mary's MD has a repeated year row)
    cy = (read_county_permits(columns=["geoid", "year"])
          .filter(pl.col("geoid").is_in(list(universe)) & pl.col("year").is_in(list(TEST_YEARS))).unique())
    n_cy = {g: n for g, n in zip(*cy.group_by("geoid").len().select(["geoid", "len"]).to_dict(as_series=False).values())}
    cls = density_class(list(universe))
    rows = 4 * sum(n_cy.values())
    groups = {}
    for k in ("rural", "suburban", "urban"):
        gs = [g for g in universe if cls.get(g) == k]
        groups[k] = {"rows": 4 * sum(n_cy.get(g, 0) for g in gs), "clusters": len({g[:2] for g in gs}), "counties": len(gs)}
    for k in SIZES:
        groups[k] = {"rows": sum(n_cy.values()), "clusters": len(states), "counties": len(universe)}

    reg = copy.deepcopy(base)
    for k in ("adequacy_gated_design", "adequacy_county_clusters_whatif", "acquisition", "ruling"):
        reg.pop(k, None)
    reg["experiment"] = "E-187"
    reg["registered"] = None
    reg["decision"] = "D-306 (draft registration before any record of an added state is acquired); D-305 (E-186 thresholds H0 to H4 approved as written); D-304, D-301, D-302 (PA usable counties)"
    reg["ruling"] = ("Paul (2026-10-26), verbatim: \"In parallel, widen Part C to other states that publish open statewide parcel layers, "
                     "checked through the source guard (candidates to check include Wisconsin, Massachusetts, Utah, Vermont, New Jersey, Texas "
                     "and North Carolina, excluding Raleigh, Wake and Durham and anything sealed), until protocol 2.3's 10-state requirement "
                     "can be met; register any added states before acquiring their records, same acquisition rules as PA. Report which states qualify.\"")
    abbrs = [STATE_ABBR.get(f, f) for f in states]
    reg["title"] = (f"Part C hybrid parcel-level approach across {len(states)} states ({', '.join(abbrs)}): does the parcel-level approach "
                    "estimate permits by building size in held-out later years better than the lot-class approach on the same parcels, "
                    "and do lot-class relationships transfer to a hidden county?")
    reg["spec"] = "docs/GLASSBOX-ACCURACY-SPEC.md Part C steps 2 to 5; plan docs/ACCURACY-PARTC-MULTISTATE-PLAN.md (design as docs/ACCURACY-PARTC-PLAN.md)"
    ts = reg["test_set"]
    ts["universe"] = (f"{len(universe)} counties in {len(states)} states: Pennsylvania's 11 usable counties (D-304) and every county at "
                      "P2 or better in a state whose open statewide layer qualified in the D-306 survey "
                      "(validation/accuracy/partC_multistate_survey.json), less the excluded counties")
    ts["counties"] = {f: by_state[f] for f in states}
    ts["rows"] = rows
    ts["rows_note"] = (f"{len(universe)} counties x up to 16 test years (2010-2025) x 4 building types = {rows}; the {sum(n_cy.values())} "
                       "county-years were counted from the geoid and year columns of data/processed/permits_county_annual.parquet through "
                       "pipeline.sealed.read_county_permits (sealed county-years dropped unread); no permit column read")
    ts["state_fips"] = states
    ts["excluded_counties"] = sorted(g for g in sv["excluded_counties"] if g[:2] in states)
    ts["excluded_counties_note"] = ("excluded whole: Wake (37183) and Durham (37063), the Raleigh case, sealed by D-294; Hennepin (27053), "
                                    "a tuning retrocast whose outcomes were read (as E-184 excludes it). Kent (26081), Travis, Harris and "
                                    "Multnomah are in no qualifying state. No other county of a qualifying state is sealed "
                                    "(pipeline.sealed.is_sealed)")
    ts["groups"] = groups
    ts["groups_note"] = ("county class by homes per square mile of land (75 and 750; ACS 2020-2024 homes, data/processed/acs5_housing.parquet "
                         "and county_land_area.parquet). Clusters are states, as protocol v2.3 counts them; `counties` is shown beside them. "
                         "DC (FIPS 11) is one county-equivalent and counts as a state in the protocol's cluster count")
    reg["holdout"]["rule"] = base["holdout"]["rule"]
    reg["development"]["note"] = ("Fitting uses outcome years 1995-2009 only. No state is blind: county permit totals in the test window "
                                  "were read in earlier development work in every state (outcomes_already_seen). Locked units (D-057, "
                                  "lock rule in pipeline.crossval by GEOID alone; the lock file was not opened) never enter a fit of "
                                  "their family. The label is 'tested on observed construction, not blind-tested'")
    reg["outcomes_already_seen"] = {STATE_ABBR.get(f, f): SEEN[STATE_ABBR.get(f, f)] for f in states}
    reg["parcel_hybrid_test"] = copy.deepcopy(base["parcel_hybrid_test"])
    ph = reg["parcel_hybrid_test"]
    ph["status"] = "H0 to H4 approved as written for E-186 (D-305) and reused unchanged; R1 to R3 and S1 report only"
    for c in ph["components"]:
        c["rule"] = (c["rule"].replace("the 11 counties' fit-window total", "each state's fit-window total")
                     .replace("for each of the 11 counties", "for each county in the universe"))
    ph["components"].append({"id": "R4_states", "gating": False,
                             "rule": "report only: each state alone, and Pennsylvania against the added states, beside the pooled result"})
    ph["calibration_label_56"] = ("for counties without parcel-level data, the lot-class relationships carry ranges widened by the H4 "
                                  "hide-one-county error and the label 'calibrated on parcel-level counties in "
                                  f"{len(states)} states (estimated from proxy)'")
    reg["window"] = base["window"]
    reg["window"]["reader"] = reg["window"]["reader"].replace("E-186", "E-187")
    reg["acquisition_rules"] = base["acquisition_rules"]
    reg["acquisition_states"] = {
        s["state"]: {"layer": s["layer"], "service": s["service"], "terms_class": s["terms_class"], "terms_quote": s["terms_quote"],
                     "fields": s["fields"], "usable_counties": len(by_state[s["state_fips"]])} for s in qual}

    reg["acquisition_multistate"] = acquisition_plan(sv, by_state)

    gated = {**reg, "gate": "noninferiority", "calibration_gating": True}
    ad_g = protocol_v2.adequacy(gated)
    can_gate = len(states) >= 10 and ad_g["pass_possible"] is True
    reg["gate"] = "noninferiority" if can_gate else "report_only"
    reg["calibration_gating"] = bool(can_gate)
    reg["adequacy"] = protocol_v2.adequacy(reg)
    reg["adequacy_gated_design"] = {"what": "protocol v2.3's adequacy check (pipeline.protocol_v2.adequacy) with gate noninferiority and "
                                            "calibration_gating true, the gated design", **ad_g}
    reg["gate_note"] = (f"{len(states)} states qualify (Pennsylvania and {len(states) - 1} added) against protocol 2.3's minimum of 10. "
                        + ("The gated design's pass_possible is true, so the registration is gating." if can_gate else
                           "Fewer than 10 states qualify, so a PASS is impossible for the gated design (pass_possible false) and "
                           "this registration is report_only: the hybrid cannot be adopted from it."))
    reg["status"] = ("DRAFT registration of E-187 (D-306), pushed before any record of an added state is acquired. "
                     + ("Gating." if can_gate else "Report only: fewer than 10 states qualify.")
                     + " Not entered in validation/experiments.json; nothing is scored before the single registered score, and no "
                       "test-window outcome or year-built value at or after the window start is read before it.")
    OUT.write_text(json.dumps(reg, indent=1, ensure_ascii=False) + "\n")
    print(reg["gate"], len(states), rows, json.dumps({c["component"]: c["counts"] for c in ad_g["components"]}))
    print("check:", protocol_v2.check_registration(reg))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
