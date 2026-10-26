"""Terms review of every row of the D-042 lot-count truth set, and the combined removal: diagnostic, not applied.

What:   (1) Classifies each of the 436 rows of validation/eligible_lots_truth.json by the terms of the source the row
            was counted from: clear (open licence or disclaimer-only), restricted, needs ruling, unchecked. Rows outside
            Pennsylvania come from statewide layers whose terms are recorded in data-catalog/catalog.json (the row's
            source is matched to its catalog entry by the host and path of the row's query). Pennsylvania rows use the
            Part C coverage audit (D-301; branch stageC/coverage-audit, validation/accuracy/partC_coverage_audit.json and
            pipeline/access_extra.yaml `datasets:`), the entry for the same service the row was counted from, and the
            classes the request for this review gave (Lancaster restricted; Dauphin, Centre, Crawford and Washington
            needs ruling). A click-through or login is needs ruling.
        (2) Maps what each non-clear row does in freeze-3: its own county's eligible lots and lot room (the cli/run.ts
            rule), its tuning roles (lot-count fit by class and so eligible_k_*, lot-room fit, the between-state
            variance, the single-unit check) and whether it is a locked unit scored once at freeze-3 (D-282). Locked
            status comes from pipeline/eligible_lots.load, as validation/accuracy/york_removal_diagnostic.py does; the
            scored counts are checked against the n of validation/final_accuracy.json.
        (3) Reruns the eligible-lot validation (pipeline/eligible_lots.validate, tuning split only, never --final) on
            the committed truth file, then on temporary copies without (a) the restricted rows and (b) the restricted,
            needs-ruling and unchecked rows.
Why:    Freeze-3 keeps every row as it is; this records what removing the rows that do not clear would change, for a
        ruling by Paul. Nothing is applied.
Checks: the "before" run must reproduce validation/eligible_lots_validation.json exactly (lot count, lot room and the
        single-unit check), or the script stops; the scored locked units found here must match final_accuracy.json's
        n; every non-PA row must map to a usable catalog entry. Only the two output files are written; the truth copies
        live in a temporary directory. The locked test set is not scored.
Usage:  uv run python validation/accuracy/truth_terms_review.py
"""

from __future__ import annotations

import json
import math
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pipeline import eligible_lots  # noqa: E402

OUT = ROOT / "validation/accuracy/truth_terms_review.json"
MD = ROOT / "validation/accuracy/truth_terms_review.md"
CLASSES = ("clear", "restricted", "needs ruling", "unchecked")
PART_C = "Part C coverage audit (D-301), stageC/coverage-audit at 9ab3272f: validation/accuracy/partC_coverage_audit.json and pipeline/access_extra.yaml datasets"
MIN_CLASS_POOL = 5  # pipeline/eligible_lots.pooled_holdout_ranges, pipeline/e119_lots.MIN_POOL, pipeline/humming.loo_rows

# Pennsylvania rows: the terms of the service each row was counted from. "evidence" names the Part C entry for that
# service (or the record that classes it); quotes are the audit's own short terms quotes.
PA = {
    "42001": ("clear", "PASDA Adams parcels", "Part C PASDA entry: open (Access_Constraints: None; Use_Constraints: None)"),
    "42003": ("needs ruling", "WPRDC property-assessments datastore", "access_extra.yaml PA-assessment-allegheny: needs ruling, click-through ('You must agree to the terms below to access the site.'); D-297, Paul's ruling pending"),
    "42009": ("clear", "PASDA Bedford parcels", "Part C PASDA entry: disclaimer-only"),
    "42013": ("unchecked", "Blair County GIS server (Parcels_Basic_External)", "Part C county-server entry: unknown (not reachable: TLS chain does not verify); truth file: terms not yet checked"),
    "42015": ("clear", "PASDA Bradford parcels", "Part C PASDA entry: open"),
    "42017": ("clear", "PASDA Bucks parcels", "Part C PASDA entry: open"),
    "42019": ("clear", "PASDA Butler parcels", "Part C PASDA entry: disclaimer-only"),
    "42021": ("restricted", "Cambria county AGOL (Surface Owners)", "truth file: restricted (item says use of the service is restricted)"),
    "42025": ("unchecked", "Carbon County GIS server (Parcels_Universal)", "Part C county-server entry: unknown (robots.txt disallows the project User-Agent; no licence text found); the catalog recorded a county disclaimer the audit could not confirm"),
    "42027": ("needs ruling", "Centre County OpenData MapServer (ParcelsPlus)", "Part C county-server entry: needs ruling (an unpublished GIS Data License Agreement must be accepted)"),
    "42037": ("clear", "PASDA Columbia parcels", "Part C PASDA entry: open"),
    "42039": ("needs ruling", "Crawford County CivQuest_Public MapServer", "Part C county-server entry: needs ruling (use binds the user to a disclaimer whose PDF returned HTTP 404)"),
    "42041": ("clear", "Cumberland County Property Assessment MapServer (Parcels_Basemap/42)", "Part C county-server entry for the same service: disclaimer-only ('ASSUMES NO LIABILITY ARISING FROM USE OF THESE MAPS OR DATA'); truth file still says terms not yet checked"),
    "42043": ("needs ruling", "PASDA Dauphin parcels", "Part C PASDA entry: needs ruling ('For reference use only.')"),
    "42049": ("unchecked", "Erie County GIS server (TaxParcel049_Final_WFL1)", "Part C county-server entry: unknown (guard refused: robots.txt redirects within the host); truth file: terms not yet checked"),
    "42051": ("clear", "PASDA Fayette parcels", "Part C PASDA entry: open"),
    "42053": ("clear", "PASDA Forest parcels", "Part C PASDA entry: open"),
    "42055": ("restricted", "Franklin county FC_TaxRecords", "truth file: restricted (use only by written permission of the county GIS Director)"),
    "42057": ("clear", "PASDA Fulton parcels", "Part C PASDA entry: open"),
    "42063": ("clear", "PASDA Indiana parcels", "Part C PASDA entry: open"),
    "42071": ("restricted", "Lancaster county hub layer (Parcels_HUBnew)", "Part C PASDA entry for Lancaster's parcels: restricted (no redistribution without permission; 'Intended for illustration and demonstration purposes only.'); the hub item the row was counted from shows a warranty disclaimer only and was not audited"),
    "42081": ("clear", "PASDA Lycoming parcels", "Part C PASDA entry: open"),
    "42085": ("restricted", "Mercer County Land_Records_Publishing MapServer", "Part C county-server entry for the same service: restricted (county GIS data request terms: sold, signed agreement, 'personal, or in the case of business, internal use of the licensed data'); truth file still says terms not yet checked"),
    "42087": ("unchecked", "Mifflin County hosted parcels (parcels_101326)", "Part C county-server entry: unknown (service not found); truth file: terms not yet checked"),
    "42089": ("clear", "PASDA Monroe parcels", "Part C PASDA entry: open"),
    "42091": ("clear", "PASDA Montgomery parcels", "access_extra.yaml PA-parcels-montgomery: open"),
    "42093": ("clear", "PASDA Montour parcels", "Part C PASDA entry: open"),
    "42099": ("clear", "PASDA Perry parcels", "Part C PASDA entry: open"),
    "42101": ("clear", "OpenDataPhilly OPA properties (City of Philadelphia)", "Part C OpenDataPhilly entry: open (City of Philadelphia License; acceptance by browsing, no click-through step)"),
    "42109": ("unchecked", "Snyder land records (Union County GIS server)", "Part C county-server entry: unknown; truth file: terms not yet checked"),
    "42119": ("unchecked", "Union land records (Union County GIS server)", "Part C county-server entry: unknown; truth file: terms not yet checked"),
    "42121": ("clear", "PASDA Venango parcels", "Part C PASDA entry: open"),
    "42123": ("clear", "PASDA Warren parcels", "Part C PASDA entry: open"),
    "42125": ("needs ruling", "Washington county AGOL (Parcels_Tyler_Viewer)", "Part C PASDA entry for Washington's parcels: needs ruling (accept-by-use terms; the user indemnifies the county if it passes the data on); the county AGOL layer the row was counted from was not audited"),
    "42133": ("restricted", "PASDA York parcels 2022-09", "access_extra.yaml PA-parcels-york: restricted ('Intended for illustration and demonstration purposes only'); D-297, D-299"),
}


# Statewide layers outside Pennsylvania: the truth file's source id and its data-catalog entry (same host as the row's
# query; Maryland's rows query the iMAP parcel points of the same MD_PropertyData service family as the catalog entry).
CATALOG_ID = {
    "CT-parcels-cama": "CT-parcels-cama", "DC-parcels-ownerpoly": "DC-parcels-ownerpoly", "IN-IGIO-parcels-current": "IN-parcels-statewide",
    "MD-parcels-imap-boundaries (MD_PropertyData/MapServer/0 parcel points)": "MD-parcels-imap-boundaries", "MA-MassGIS-L3-parcels": "MA-parcels-massgis-l3",
    "NJ-NJOGIS-MODIV-composite": "NJ-parcels-modiv-composite", "NY-parcels-nys-public": "NY-parcels-nys-public", "NY-parcels-nyc-pluto": "NY-parcels-nyc-pluto",
    "OH-parcels-statewide": "OH-parcels-statewide", "UT-housing_inventory-hui (+UT-parcels-sgid-basic for totals)": "UT-housing_inventory-hui",
    "VT-VCGI-standardized-parcels": "VT-parcels-vcgi", "WA-geoportal-parcels-2026": "WA-parcels-state", "WI-V12-statewide-parcels-2026": "WI-parcels-v12",
}


def catalog_match(row: dict, catalog: dict[str, dict]) -> dict:
    """The catalog entry for a statewide row; its access URL must share the host of the row's query."""
    c = catalog[CATALOG_ID[row["source_id"]]]
    if urlparse(c["access_url"]).netloc.lower() != urlparse(row["query_url"]).netloc.lower() or c["state"] != row["state"]:
        raise SystemExit(f"{row['geoid']} {row['source_id']}: catalog entry {c['id']} is on another host or state")
    return c


def classify(truth: list[dict]) -> list[dict]:
    catalog = {c["id"]: c for c in json.loads((ROOT / "data-catalog/catalog.json").read_text())}
    out = []
    for r in truth:
        if r["state"] == "PA":
            cls, used, basis = PA[r["geoid"]]
            rec = {"terms_class": cls, "source_used": used, "basis": basis, "evidence": PART_C if "Part C" in basis else "validation/eligible_lots_truth.json or pipeline/access_extra.yaml"}
        else:
            c = catalog_match(r, catalog)
            if c["status"] != "usable" or c["license_ok"] != "yes":
                raise SystemExit(f"{r['geoid']}: catalog entry {c['id']} is {c['status']} / licence_ok {c['license_ok']}")
            rec = {"terms_class": "clear", "source_used": c["id"], "basis": f"catalog: {c['license']}", "evidence": "data-catalog/catalog.json"}
        out.append({"geoid": r["geoid"], "county": r["county"], "state": r["state"], "source_id": r["source_id"],
                    "truth_file_terms": r["terms"].replace(" \u2014 ", ": "), **rec})
    if {x["geoid"] for x in out if x["state"] == "PA"} != set(PA):
        raise SystemExit("the Pennsylvania terms table does not match the truth file's Pennsylvania rows")
    return out


def roles(truth: list[dict], data_dir: Path) -> dict[str, dict]:
    """Freeze-3 roles of every truth row, on the committed truth file."""
    pts = {p["geoid"]: p for p in eligible_lots.load(data_dir)}
    su = {p["geoid"]: p for p in eligible_lots.load_single_unit(data_dir)}
    out = {}
    for t in truth:
        g, p, s = t["geoid"], pts.get(t["geoid"]), su.get(t["geoid"])
        # cli/run.ts usableTruth / usableRoom: the county's own count (and own lot room) replaces the estimate.
        own = t["truth_definition"] == "single_family_detached" and t["sf_parcels"] is not None and t["terms"] != "restricted" and t["confidence"] in ("high", "medium")
        b = t["lot_bins_acres"]
        known = sum(v for k, v in b.items() if k != "missing") if (own and b) else 0
        ordinary = p is not None and p["group"] not in ("rowhouse", "dense_core")
        out[g] = {
            "own_eligible_lots_from_truth": own,
            "own_lot_room_from_truth": bool(own and b and known >= 0.8 * t["sf_parcels"]),
            "density_class": p["class"] if p else (s["class"] if s else None),
            "special_case_group": p["group"] if p and not ordinary else None,
            "lot_count_fit": bool(ordinary and p["split"] == "train"),
            "eligible_k": f"eligible_k_{p['class']}" if ordinary and p["split"] == "train" else None,
            "between_state_variance": bool(ordinary and p["split"] == "train"),
            "lot_room_fit": bool(ordinary and p["room_share"] is not None and p["room_split"] == "train"),
            "lot_size_cap_bins": bool(ordinary and p["room_share"] is not None and p["room_split"] == "train"),  # pipeline/lot_size_cap_bins.py: the same rows
            "single_unit_check": bool(s and s["split"] == "train"),
            "locked_lot_count_scored_freeze3": bool(ordinary and p["split"] == "test"),
            "locked_lot_room_scored_freeze3": bool(ordinary and p["room_share"] is not None and p["room_split"] == "test"),
            "locked_single_unit_unscored": bool(s and s["split"] == "test"),
        }
    return out


def smallest_pool(errs: list[dict]) -> dict:
    """Per density class, the fewest same-class tuning errors left when one whole state is held out (the pool
    pipeline/humming.loo_rows draws a hide-one-state range from)."""
    out = {}
    for c in ("rural", "suburban", "urban"):
        by_state: dict[str, int] = {}
        for e in errs:
            if e["class"] == c:
                by_state[e["state"]] = by_state.get(e["state"], 0) + 1
        out[c] = sum(by_state.values()) - max(by_state.values(), default=0)
    return out


def figures(r: dict) -> dict:
    lc, lr, su = r["lot_count"], r["lot_room"], r["single_unit_lots"]
    b = lc["coefficients"]
    loo, hos = lc["train_leave_one_out"], lc["train_hide_one_state"]
    pools = {c: sum(1 for w in lc["state_pooling"]["within_errors"] if w["class"] == c) for c in ("rural", "suburban", "urban")}
    return {
        "lot_count_tuning_counties": r["counts"]["train"],
        "lot_count_tuning_by_class": {c: r["counts"]["by_class"][c]["train"] for c in ("rural", "suburban", "urban")},
        "lot_count_states": len(lc["state_pooling"]["states"]),
        "chosen_model": lc["chosen"],
        "hide_one_county_typical_abs": {c: loo[c]["typical_abs"] for c in ("all", "rural", "suburban", "urban")},
        "hide_one_county_p10_all": loo["all"]["p10"],
        "hide_one_county_p90_all": loo["all"]["p90"],
        "hide_one_state_typical_abs": {c: hos[c]["typical_abs"] for c in ("all", "rural", "suburban", "urban")},
        "eligible_k_rural": round(math.exp(b[0]), 4),
        "eligible_k_suburban": round(math.exp(b[0] + b[1]), 4),
        "eligible_k_urban": round(math.exp(b[0] + b[2]), 4),
        "between_state_variance": lc["state_pooling"]["between_state_variance"],
        "within_state_pool_by_class": pools,
        "smallest_hide_one_state_pool_by_class": smallest_pool(lc["errors"]),
        "lot_room_n_with_acreage": lr["n_with_acreage"],
        "lot_room_tuning_by_class": {c: lr["train_leave_one_out"][c]["n"] for c in ("rural", "suburban", "urban")},
        "lot_room_smallest_hide_one_state_pool_by_class": smallest_pool(lr["errors"]),
        "lot_room_chosen_model": lr["chosen"],
        "lot_room_coefficients": lr["coefficients"],
        "lot_room_hide_one_county_typical_abs_all": lr["train_leave_one_out"]["all"]["typical_abs"],
        "single_unit_n_train": su["n_train"],
        "single_unit_ratio": su["ratio_parcels_per_acs_single_unit"],
        "single_unit_hide_one_county_typical_abs_all": su["train_leave_one_out"]["all"].get("typical_abs"),
    }


def run_without(truth: dict, drop: set[str], data_dir: Path) -> dict:
    rows = [t for t in truth["rows"] if t["geoid"] not in drop]
    if len(rows) != len(truth["rows"]) - len(drop):
        raise SystemExit("a removal geoid is not in the truth file exactly once")
    original = eligible_lots.TRUTH
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "eligible_lots_truth_subset.json"
        copy.write_text(json.dumps({**truth, "rows": rows}))
        eligible_lots.TRUTH = copy
        try:
            return eligible_lots.validate(data_dir)
        finally:
            eligible_lots.TRUTH = original


def at_risk(f: dict) -> list[str]:
    """Classes below, or at, the minimum pool of MIN_CLASS_POOL."""
    out = []
    checks = (("lot-count tuning counties", f["lot_count_tuning_by_class"]), ("lot-count within-state pool", f["within_state_pool_by_class"]),
              ("lot-count pool with one state held out", f["smallest_hide_one_state_pool_by_class"]),
              ("lot-room tuning counties", f["lot_room_tuning_by_class"]), ("lot-room pool with one state held out", f["lot_room_smallest_hide_one_state_pool_by_class"]))
    for name, d in checks:
        for c, n in d.items():
            if n < MIN_CLASS_POOL:
                out.append(f"{c} {name} {n}, below the minimum of {MIN_CLASS_POOL}")
            elif n == MIN_CLASS_POOL:
                out.append(f"{c} {name} {n}, at the minimum of {MIN_CLASS_POOL}")
    return out


def main() -> int:
    data_dir = ROOT / "data"
    committed = json.loads((ROOT / "validation/eligible_lots_validation.json").read_text())
    before = eligible_lots.validate(data_dir)
    for part in ("lot_count", "lot_room", "single_unit_lots"):
        if json.loads(json.dumps(before[part])) != committed[part]:
            raise SystemExit(f"before run does not reproduce the committed {part}; stopping")
    truth = json.loads(eligible_lots.TRUTH.read_text())
    rows = classify(truth["rows"])
    role = roles(truth["rows"], data_dir)
    final = json.loads((ROOT / "validation/final_accuracy.json").read_text())
    n_lots = sum(v["locked_lot_count_scored_freeze3"] for v in role.values())
    n_room = sum(v["locked_lot_room_scored_freeze3"] for v in role.values())
    if (n_lots, n_room) != (final["eligible_lots"]["all"]["n"], final["lot_room"]["all"]["n"]):
        raise SystemExit(f"scored locked units {n_lots}/{n_room} do not match final_accuracy.json n")
    for r in rows:
        r["freeze3"] = role[r["geoid"]]

    def counts(sel):
        return {c: sum(1 for r in sel if r["terms_class"] == c) for c in CLASSES}

    sets = {
        "a_restricted": sorted(r["geoid"] for r in rows if r["terms_class"] == "restricted"),
        "b_restricted_needs_ruling_unchecked": sorted(r["geoid"] for r in rows if r["terms_class"] != "clear"),
    }
    runs = {k: figures(run_without(truth, set(v), data_dir)) for k, v in sets.items()}
    fb = figures(before)
    york = json.loads((ROOT / "validation/accuracy/york_removal_diagnostic.json").read_text())
    out = {
        "label": "diagnostic, not applied",
        "what": "terms class of every row of the D-042 lot-count truth set (validation/eligible_lots_truth.json), the freeze-3 role of each row that does not clear, and the eligible-lot validation (pipeline/eligible_lots.validate, tuning split, no --final) without (a) the restricted rows and (b) the restricted, needs-ruling and unchecked rows",
        "script": "validation/accuracy/truth_terms_review.py",
        "inputs": ["validation/eligible_lots_truth.json", "validation/eligible_lots_validation.json", "validation/final_accuracy.json (n of the scored locked lot-count and lot-room units only)",
                   "data-catalog/catalog.json", "pipeline/access_extra.yaml", PART_C, "data/processed/acs5_housing.parquet", "data/processed/county_land_area.parquet"],
        "classes": {"clear": "open licence or disclaimer-only", "restricted": "terms bar our use (internal use, illustration only, written permission, sold under a signed agreement)",
                    "needs ruling": "terms that need Paul's ruling (click-through or login, reference use only, unpublished licence, unread disclaimer, indemnity on pass-on)",
                    "unchecked": "the terms of the service the row was counted from have not been read"},
        "before_reproduces_committed": True,
        "rows_total": len(rows),
        "counts": {"pennsylvania": counts([r for r in rows if r["state"] == "PA"]), "other_states": counts([r for r in rows if r["state"] != "PA"]), "all": counts(rows)},
        "rows_other_states": len([r for r in rows if r["state"] != "PA"]),
        "rows_pennsylvania": len([r for r in rows if r["state"] == "PA"]),
        "differences_from_the_request": [
            "Mercer (42085) is restricted, not unchecked: the Part C entry for the service the row was counted from (Land_Records_Publishing) is restricted",
            "Cumberland (42041) is clear, not unchecked: the Part C entry for the service the row was counted from (Parcels_Basemap/42) is disclaimer-only",
            "Carbon (42025) is unchecked: the Part C entry for its county server is unknown; the row holds no counts",
            "Lancaster (42071) and Washington (42125) rows were counted from county layers the audit did not read; their classes come from the audit's PASDA entries for the same county parcels, as the request gave",
        ],
        "scored_locked_units_check": {"lot_count": n_lots, "lot_room": n_room, "source": "validation/final_accuracy.json eligible_lots.all.n and lot_room.all.n"},
        "removal_sets": sets,
        "before": fb,
        "after": runs,
        "set_a_matches_york_diagnostic": all(runs["a_restricted"][k] == york["after_without_york"][k] for k in ("lot_count_tuning_counties", "eligible_k_suburban", "between_state_variance", "lot_room_n_with_acreage")),
        "minimum_class_pool": {"value": MIN_CLASS_POOL, "used_by": "pipeline/eligible_lots.pooled_holdout_ranges, pipeline/e119_lots.MIN_POOL and pipeline/humming.loo_rows, where a held-out unit is scored only when its density class pool has at least 5 errors"},
        "at_risk": {"before": at_risk(fb), **{k: at_risk(v) for k, v in runs.items()}},
        "non_clear_rows": [r for r in rows if r["terms_class"] != "clear"],
        "clear_rows": [{k: r[k] for k in ("geoid", "county", "state", "source_used", "basis")} for r in rows if r["terms_class"] == "clear"],
        "not_changed": "freeze-3 records, validation/eligible_lots_truth.json, the locked set, registered scores, assumptions/eligibility.yaml and validation/eligible_lots_validation.json",
    }
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    MD.write_text(render(out))
    print(json.dumps(out["counts"]), json.dumps(fb), *(json.dumps(v) for v in runs.values()), sep="\n")
    print(f"Written: {OUT.relative_to(ROOT)}, {MD.relative_to(ROOT)}")
    return 0


# --------------------------------------------------------------------------- report

pc2 = lambda x: f"{x * 100:.2f}%"


def role_text(f: dict) -> str:
    parts = []
    if f["own_eligible_lots_from_truth"]:
        parts.append("own eligible lots" + (" and lot room" if f["own_lot_room_from_truth"] else ""))
    if f["lot_count_fit"]:
        parts.append(f"lot-count fit ({f['density_class']}), {f['eligible_k']}, between-state variance")
    if f["lot_room_fit"]:
        parts.append(f"lot-room fit ({f['density_class']})")
    if f["lot_size_cap_bins"]:
        parts.append("lot-size cap bins (lever 2, validation/lot_size_cap_bins.json)")
    if f["special_case_group"]:
        parts.append(f"special case ({f['special_case_group']}), reported only")
    if f["single_unit_check"]:
        parts.append("single-unit check (reported only; the model does not use it)")
    if f["locked_lot_count_scored_freeze3"]:
        parts.append("locked lot-count unit scored at freeze-3")
    if f["locked_lot_room_scored_freeze3"]:
        parts.append("locked lot-room unit scored at freeze-3")
    if f["locked_single_unit_unscored"]:
        parts.append("locked single-unit unit (not in final_accuracy.json)")
    return "; ".join(parts) or "none (no usable count)"


def render(d: dict) -> str:
    b, a, bb = d["before"], d["after"]["a_restricted"], d["after"]["b_restricted_needs_ruling_unchecked"]
    c = d["counts"]
    L = ["# D-042 truth set terms review", "",
         "**Diagnostic, not applied.** Freeze-3 records, the truth file, the locked set and the registered scores are unchanged. "
         "Figures are read from `validation/accuracy/truth_terms_review.json`, made by `validation/accuracy/truth_terms_review.py`; a test checks that this page is rendered from that file.", "",
         "## Terms classes", "",
         f"{d['rows_total']} rows: {d['rows_pennsylvania']} in Pennsylvania and {d['rows_other_states']} in other states.", "",
         "| Class | Pennsylvania | Other states | All |", "|---|---|---|---|"]
    for k in CLASSES:
        L.append(f"| {k} | {c['pennsylvania'][k]} | {c['other_states'][k]} | {c['all'][k]} |")
    L += ["", "Rows outside Pennsylvania come from statewide layers whose terms are recorded in the data catalog as usable (open licence, or a disclaimer, citation or acknowledgement request only); none needed a terms page read. "
          "Pennsylvania rows use the Part C coverage audit (D-301) entry for the service each row was counted from.", "",
          "Differences from the classes given in the request:", ""]
    L += [f"- {x}" for x in d["differences_from_the_request"]]
    L += ["", "## Rows that do not clear, and their freeze-3 role", "", "| GEOID | County | Class | Counted from | Freeze-3 role |", "|---|---|---|---|---|"]
    for r in d["non_clear_rows"]:
        L.append(f"| {r['geoid']} | {r['county']} | {r['terms_class']} | {r['source_used']} | {role_text(r['freeze3'])} |")
    s = d["scored_locked_units_check"]
    L += ["", f"Scored locked units found by the same rule as the validation: {s['lot_count']} lot-count and {s['lot_room']} lot-room, matching `validation/final_accuracy.json`.", "",
          "## Validation before and after removal", "",
          f"Set (a), restricted: {', '.join(d['removal_sets']['a_restricted'])}. Set (b), restricted, needs ruling and unchecked: {', '.join(d['removal_sets']['b_restricted_needs_ruling_unchecked'])}. "
          "Rows already marked restricted in the truth file (Cambria, Franklin) are already left out of every fit. The locked set is not rescored; York stays a locked lot-room unit scored at freeze-3.", "",
          "| Figure | Committed (freeze-3) | Without (a) | Without (b) |", "|---|---|---|---|",
          f"| Lot-count tuning counties | {b['lot_count_tuning_counties']} | {a['lot_count_tuning_counties']} | {bb['lot_count_tuning_counties']} |"]
    for k in ("rural", "suburban", "urban"):
        L.append(f"| Lot-count tuning counties, {k} | {b['lot_count_tuning_by_class'][k]} | {a['lot_count_tuning_by_class'][k]} | {bb['lot_count_tuning_by_class'][k]} |")
    L.append(f"| States in the lot-count fit | {b['lot_count_states']} | {a['lot_count_states']} | {bb['lot_count_states']} |")
    for k in ("all", "rural", "suburban", "urban"):
        L.append(f"| Hide-one-county typical error, {k} | {pc2(b['hide_one_county_typical_abs'][k])} | {pc2(a['hide_one_county_typical_abs'][k])} | {pc2(bb['hide_one_county_typical_abs'][k])} |")
    for k in ("all", "rural", "suburban", "urban"):
        L.append(f"| Hide-one-state typical error, {k} | {pc2(b['hide_one_state_typical_abs'][k])} | {pc2(a['hide_one_state_typical_abs'][k])} | {pc2(bb['hide_one_state_typical_abs'][k])} |")
    for k in ("rural", "suburban", "urban"):
        L.append(f"| eligible_k_{k} | {b['eligible_k_' + k]} | {a['eligible_k_' + k]} | {bb['eligible_k_' + k]} |")
    L.append(f"| Between-state variance | {b['between_state_variance']} | {a['between_state_variance']} | {bb['between_state_variance']} |")
    for k in ("rural", "suburban", "urban"):
        L.append(f"| Within-state error pool, {k} | {b['within_state_pool_by_class'][k]} | {a['within_state_pool_by_class'][k]} | {bb['within_state_pool_by_class'][k]} |")
    for k in ("rural", "suburban", "urban"):
        L.append(f"| Lot-count pool with one state held out (smallest), {k} | {b['smallest_hide_one_state_pool_by_class'][k]} | {a['smallest_hide_one_state_pool_by_class'][k]} | {bb['smallest_hide_one_state_pool_by_class'][k]} |")
    L.append(f"| Lot-room counties with acreage | {b['lot_room_n_with_acreage']} | {a['lot_room_n_with_acreage']} | {bb['lot_room_n_with_acreage']} |")
    for k in ("rural", "suburban", "urban"):
        L.append(f"| Lot-room tuning counties, {k} | {b['lot_room_tuning_by_class'][k]} | {a['lot_room_tuning_by_class'][k]} | {bb['lot_room_tuning_by_class'][k]} |")
    for k in ("rural", "suburban", "urban"):
        L.append(f"| Lot-room pool with one state held out (smallest), {k} | {b['lot_room_smallest_hide_one_state_pool_by_class'][k]} | {a['lot_room_smallest_hide_one_state_pool_by_class'][k]} | {bb['lot_room_smallest_hide_one_state_pool_by_class'][k]} |")
    L.append(f"| Lot-room hide-one-county typical error, all | {pc2(b['lot_room_hide_one_county_typical_abs_all'])} | {pc2(a['lot_room_hide_one_county_typical_abs_all'])} | {pc2(bb['lot_room_hide_one_county_typical_abs_all'])} |")
    L.append(f"| Single-unit check: tuning counties | {b['single_unit_n_train']} | {a['single_unit_n_train']} | {bb['single_unit_n_train']} |")
    L.append(f"| Single-unit check: parcels per ACS single-unit home | {b['single_unit_ratio']} | {a['single_unit_ratio']} | {bb['single_unit_ratio']} |")
    m = d["minimum_class_pool"]
    L += ["", "## Classes at risk", "",
          f"Minimum used in the repository: {m['value']} errors in a density class pool ({m['used_by']}). The minimum counts of protocol v2 (validation/protocol_v2.json) and the Part A eligible-lot test (at least 10 counties) apply to test rows, not to these tuning classes.", ""]
    for k, lab in (("before", "Committed"), ("a_restricted", "Without (a)"), ("b_restricted_needs_ruling_unchecked", "Without (b)")):
        items = d["at_risk"][k]
        L.append(f"- {lab}: " + ("; ".join(items) if items else "no class below or at the minimum"))
    L += ["", "Set (a) changes the lot-count and lot-room fits only through York; its figures equal the York diagnostic's (validation/accuracy/york_removal_diagnostic.json): "
          + ("yes." if d["set_a_matches_york_diagnostic"] else "no."), "",
          f"Not changed: {d['not_changed']}.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    raise SystemExit(main())
