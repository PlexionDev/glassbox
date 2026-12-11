"""P4 vintage audit (docs/MODEL-V2-SPEC.md §P4; D-245): builds validation/vintage_register.json.

What:   Every input that production or a scored test reads (time series, scalar constants, priors, studies, legal maps,
        fitted parameters) with its original publication evidence (URL, release date or bounds, archive), and for every
        back-test origin and retrocast case of the evaluation contract (validation/eval_contract.json, read only) whether
        each input it used was published by that origin's information date. An origin is eligible for strict historical
        validation only if every input it used was; otherwise its results carry the label "revised-history diagnostic".
        Labels only: no score, verdict or output changes.
Rules:  information date: back-test origin o -> (o + 1)-06-30 (o's annual county permits are released about May of
        o + 1); a retrocast case -> its as-of date; the shelved layer's origins as in turbo/src/vintage.ts.
        Input classes: real_time (values as first published and not revised; truncated at the origin), as_of_vintage (the
        release public at each origin is used), truncated_current (today's file cut at the origin: revisions included),
        single_release (one release, compared with the information date), fitted (data window and fit date), parameter
        (cited sources or the date the value was set), setting (no information content: seed, draws, horizon).
        A dated input is usable at an origin if its release (or upper bound) is on or before the information date;
        truncated_current inputs are never strict; an input without publication evidence is "undated" and its origins
        are relabelled.
Inputs: pipeline/sources.yaml, assumptions/**/*.yaml, turbo/assumptions/*, validation/retrocasts/<case>/{prereg.json,
        overlay.yaml}, turbo/assumptions/layer_input_vintages.json, validation/turbo/t3_prereg.json and t3b_prereg.json. No data file is read,
        no value is printed (masked states have no rows here), nothing is downloaded.
Usage:  uv run --frozen python tools/vintage_register.py [--check]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "validation/vintage_register.json"
STRICT, REVISED = "strict", "revised-history diagnostic"

# ---------------------------------------------------------------------------------------------- time series (sources)
# class, release (ISO date of the release used) or bounds (earliest possible: the day after the data period ends;
# latest: the access date), archive. Evidence text is the source's own version string in pipeline/sources.yaml.
RT, AV, TC, SR = "real_time", "as_of_vintage", "truncated_current", "single_release"
SOURCE_CLASS: dict[str, tuple[str, str | None, str | None]] = {
    # id: (class, release date if stated in the version string, earliest-possible date otherwise)
    "census_bps_county": (RT, None, None), "census_bps_county_1990s": (RT, None, None), "census_bps_place": (RT, None, None),
    "census_bps_state_e137": (RT, None, None), "census_bps_g1": (RT, None, None),
    "census_bps_archive_annual": (RT, None, None),  # D-441: the E-200 calm check's public archive copies
    "treasury_daily_yields": (RT, None, None), "treasury_daily_yields_e137": (RT, None, None), "fed_sloos_credit": (RT, None, None),
    "census_acs5_asof": (AV, None, None), "census_popest_county_asof": (AV, None, None), "census_cbsa_delineation_asof": (AV, None, None),
    "census_acs5_headship_asof": (AV, None, None), "census_popest_components_asof": (AV, None, None), "irs_soi_state_migration_asof": (AV, None, None),
    "census_hvs_state_rvr_asof": (AV, None, None), "census_hvs_state_rvr_1995_2004_e137": (AV, None, None), "census_cbp_county_asof": (AV, None, None),
    "bls_qcew_county": (TC, None, "2025-01-01"), "bls_laus_county": (TC, "2026-05-01", None), "bls_ppi_residential_inputs": (TC, None, "2026-01-01"),
    "fhfa_hpi_county": (TC, "2026-03-31", None), "fhfa_hpi_state_e137": (TC, None, "2026-07-01"), "hcd_apr_adu_county": (TC, "2026-10-13", None),
    "census_popest_county": (TC, None, "2026-01-01"), "city_permits_san_francisco": (TC, None, "2024-01-01"), "city_permits_minneapolis": (TC, None, "2026-01-01"),
    "city_permits_austin": (TC, None, "2026-01-01"), "city_permits_houston_summary": (TC, "2026-05-01", None), "city_permits_pittsburgh": (TC, None, "2019-01-01"),
    "census_acs5_kb": (SR, None, "2025-01-01"), "census_popest_subcounty": (TC, None, "2026-01-01"),
    "bls_cpi_ppi_snapshot": (TC, None, "2026-10-01"),  # D-296: the files hold 2026 M09 values, so not released before October 2026
    "census_tiger_sld_2024": (SR, None, "2024-01-01"),
    "census_gazetteer_cousubs": (SR, None, "2020-01-01"),  # D-373: 2020 Gazetteer county subdivisions (F4 design input)
    "census_cousub_reach": (SR, None, "2025-01-01"),  # D-381: PL 94-171 2020, Gazetteer 2020 and ACS 2020-2024 B25024 (latest file, ACS 2024 5-year)
    # Part A eligible-lot stack (next version, E-185; D-319): single releases, earliest possible date the day after the data period
    "parta_acs_tables": (SR, None, "2025-01-01"), "parta_census_1990_stf3a": (SR, None, "1991-01-01"), "parta_census_1990_ua": (SR, None, "1991-01-01"),
    "parta_ahs_puf": (SR, None, "2024-01-01"), "parta_cbsa_2013": (SR, None, "2016-01-01"),
    "parta_nfhl_sfha": (TC, None, "2026-11-01"),
    # builder economics R2/R3 (next version): each origin reads the release public at it (pipeline/builder_econ_inputs.py CASES)
    "builder_econ_acs": (AV, None, None), "builder_econ_pums": (AV, None, None), "census_econ_census_construction": (AV, None, None),
    # fiscal inputs (W8a, D-354): supporting outputs only, not read by any scored test; single releases, earliest the day after the data period
    "fiscal_cog_finance_2022": (SR, None, "2023-01-01"), "fiscal_school_finance_2023": (SR, None, "2023-07-01"), "fiscal_acs5_values": (SR, None, "2025-01-01"),
    "fiscal_bps_valuation": (SR, None, "2025-01-01"), "fiscal_acs_pums": (SR, None, "2025-01-01"), "fiscal_pa_tax_rates": (TC, None, "2026-11-08"), "fiscal_ks_tax_rates": (TC, None, "2026-11-11"), "fiscal_nh_tax_rates": (TC, None, "2026-11-15"), "fiscal_ok_tax_rates": (TC, None, "2026-11-15"), "nh_house_districts": (TC, None, "2026-11-11"),
    "fiscal_pa_school_millage": (SR, None, "2025-07-01"), "fiscal_pa_clr": (SR, None, "2026-07-01"), "fiscal_cbp_jobs": (SR, None, "2024-01-01"),
    # market conditions panel (D-359): context only, not read by any estimate or scored test; today's files (revisions
    # included), release date from the publisher's Last-Modified header at download
    "fed_sloos_market": (TC, "2026-11-02", None), "census_nrs_for_sale": (TC, "2026-10-27", None),
    "census_nonemployer_county": (AV, None, None), "census_rhfs_puf": (AV, None, None), "cfpb_hmda_public": (TC, None, "2025-01-01"),
    "census_acs5_county": (SR, None, "2025-01-01"), "census_acs5_county_2021": (SR, None, "2025-01-01"), "census_acs5_place": (SR, None, "2025-01-01"),
    "census_acs5_households": (SR, None, "2025-01-01"), "census_pums_bedrooms": (SR, None, "2025-01-01"), "census_tract_housing": (SR, None, "2025-01-01"),
    "fhfa_land_county": (SR, "2024-06-20", None), "fhfa_land_tract": (SR, "2024-06-20", None),
    "dot_ntd_agency_service": (SR, None, "2023-01-01"), "census_gazetteer_counties": (SR, None, "2024-01-01"), "census_cb_counties": (SR, None, "2024-01-01"),
    "pnnl_climate_zones_county": (SR, "2022-09-30", None), "hud_mh_zones_county": (SR, "2026-09-28", None), "fema_nri_county": (SR, "2025-12-18", None),
    "openfema_nfip_policies": (SR, "2026-09-09", None), "treasury_fio_homeowners_zip": (SR, "2025-01-16", None), "fema_nfhl_county": (SR, "2026-10-15", None),
    "usgs_seismic_county": (SR, "2026-10-15", None), "usfs_wildfire_county": (SR, None, "2024-01-01"), "census_popproj_national": (SR, "2023-11-01", None),
    "nchs_state_life_tables": (SR, None, "2025-01-01"), "census_decennial_tenure_age": (SR, None, "2023-01-01"), "census_pl_occupancy": (SR, "2021-08-12", None),
    "bts_ntm_rail_stops": (SR, "2026-03-09", None), "ntd_facility_rail_stations": (SR, "2026-02-24", None), "gtfs_frequent_stops": (SR, "2026-10-20", None), "census_tracts_2010": (SR, "2012-12-31", None),
    "census_counties_2010": (SR, "2012-12-31", None), "census_tiger_sld": (SR, None, "2026-01-01"), "census_sld_bef": (SR, "2026-08-27", None),
    "census_pl_blocks": (SR, "2021-08-12", None),
    "census_2000_national_age": (SR, "2002-12-31", None),  # SF1 2002 final national files (version string); year end, conservative
    # D-256: current file only, latest quarters preliminary (revised); release date = server Last-Modified of the file fetched 2026-10-21
    "fhfa_nmdb_new_national_q": (TC, "2026-09-28", None),
}
# D-460 follow-up (fiscal states lane): each state's tax rate pages read through the guard (pipeline/fiscal_rates.d/<fips>.yaml),
# a vintage as of the day read, as Kansas and Oklahoma above
for _f in sorted((ROOT / "pipeline/fiscal_rates.d").glob("*.yaml")):
    _s = (yaml.safe_load(_f.read_text()) or {}).get("source")
    if _s:
        SOURCE_CLASS.setdefault(_s["id"], (TC, None, str(_s["access_date"])))
REAL_TIME_RULE = ("values as first published and not revised (Census BPS annual files are final when released; Treasury daily "
                  "yields and SLOOS responses are not revised: data/asof manifests and validation/retrocasts/<case>/prereg.json); "
                  "each year is used only after its release, so the series is strict at any origin")
AS_OF_RULE = "the release public on each origin's information date is used (pipeline/retrocast.py and the source's version string)"
EARLIEST_RULE = "earliest possible release: the day after the data period in the version string ends (the exact release date is not recorded in the repository)"

# processed tables -> source ids (production; the as-of manifests use the same table names): a committed mapping file,
# so this tool names no table itself (it opens no data file)
TABLE_SOURCE: dict[str, str] = json.loads((ROOT / "validation/vintage_table_sources.json").read_text())["tables"]

# ---------------------------------------------------------------------------------------------- fitted files and legal maps
# id: (kind, file, data_through, fitted_on (repository date), evidence)
FITTED = {
    "baseline_calibration_rows_loo": ("fitted", "validation/baseline_backtest.json", "2024", "2026-10-15",
                                      "back-test errors of every origin (E-034, E-036); leave-one-origin-out still uses later origins' outcome windows"),
    "baseline_calibration_rows_rolling": ("fitted", "validation/baseline_backtest.json", None, "2026-10-19",
                                          "rows whose five-year window ended by the scored origin (o + 5 <= origin; G0, D-206): data-window safe"),
    "builder_rule": ("fitted", "validation/builder_rule.json", "2004", "2026-10-18", "E-138: national BPS totals and MIRS rates, outcome years 1965-2004"),
    "eligible_lots_validation": ("fitted", "validation/eligible_lots_validation.json", "2026", "2026-10-16", "today's parcel counts (retrocast prereg fits_used_as_is)"),
    "eligible_lots_truth": ("fitted", "validation/eligible_lots_truth.json", "2026", "2026-10-16", "today's parcel counts"),
    "zoning_siblings": ("legal_map", "validation/zoning_siblings.json", "2026", "2026-10-16", "today's zoning layers"),
    "zoning_validation": ("legal_map", "validation/zoning_validation.json", "2026", "2026-10-16", "today's zoning layers"),
    "fees_pooled": ("fitted", "assumptions/fees_pooled.json", "2026", "2026-10-17", "E-101: fee schedules dated 2022-2026"),
    "t2_zoning_status": ("legal_map", "turbo/assumptions/t2_zoning_status.json", "2026", "2026-10-20", "today's status (D-240)"),
    "local_implementation_42": ("legal_map", "assumptions/local_implementation/42.json", "2026", "2026-10-17", "today's municipal ADU rules (D-109)"),
    "district_allocation_e176": ("fitted", "validation/district_allocation_e176.json", "2019", "2026-10-21", "fit windows 2010-2014 and 2015-2019 (E-176)"),
    "t3_acs": ("time_series", "data/t3_acs/manifest.json", None, "2026-10-21", "ACS 5-year vintage o - 1 per origin (as-of vintage; tools/turbo_t3_acs.py)"),
}
SETTINGS = {"seed", "draws", "horizon_years", "horizon_start_year"}

YEAR = re.compile(r"\b(19[5-9]\d|20[0-2]\d)\b")


def _date_ok(s: str | None) -> bool:
    return bool(s) and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", s))


# D-447: sources taken out of pipeline/sources.yaml whose tables earlier as-of folders still hold (the retrocast as-of
# rail_stops tables were cut from the National Transit Map layer); kept here as they were registered, so those cases'
# labels do not move.
RETIRED_SOURCES = [
    {"id": "bts_ntm_rail_stops", "url": "https://services.arcgis.com/xOi1kZaI0eWDREZv/ArcGIS/rest/services/NTAD_National_Transit_Map_Stops/FeatureServer/0",
     "version": "Compiled 2026-03-09 (quarterly maintenance); stop download_date recorded per row", "access_date": "2026-10-15"},
]


def source_inputs() -> dict[str, dict]:
    src = yaml.safe_load((ROOT / "pipeline/sources.yaml").read_text())
    rows = [*(src["sources"] if isinstance(src, dict) else src), *RETIRED_SOURCES]
    out = {}
    for s in rows:
        if s.get("parta_only") and s.get("disabled"):
            continue  # D-319: a Part A source taken out of use has no vintage entry (nothing reads it)
        e = source_entry(s)
        out[e["id"]] = e
    return out


def source_entry(s: dict) -> dict:
    """One pipeline/sources.yaml row's vintage entry."""
    cls, rel, lo = SOURCE_CLASS.get(s["id"], (None, None, None))
    e = {"id": f"source:{s['id']}", "kind": "time_series", "class": cls, "url": s.get("url"), "version": s.get("version"),
         "access_date": str(s.get("access_date")), "archive": "data/frozen (SHA-256 in data/frozen/manifest.json)" if s.get("frozen") else
         "fetched copy with SHA-256 in data/processed/provenance.json (raw files git-ignored; the publisher keeps no earlier vintage unless stated)"}
    if cls in (RT, AV):
        e["release_rule"] = REAL_TIME_RULE if cls == RT else AS_OF_RULE
    elif rel:
        e["release_date"] = rel
        e["release_basis"] = "stated in the version string (pipeline/sources.yaml)"
    elif lo:
        e["release_earliest"] = lo
        e["release_latest"] = str(s.get("access_date"))
        e["release_basis"] = EARLIEST_RULE
    return e


def param_inputs() -> dict[str, dict]:
    out = {}
    files = sorted([*(ROOT / "assumptions").rglob("*.yaml"), *(ROOT / "turbo/assumptions").glob("*.yaml")])
    for f in files:
        doc = yaml.safe_load(f.read_text()) or {}
        for p in doc.get("parameters") or []:
            out[f"param:{p['id']}"] = param_entry(p, str(f.relative_to(ROOT)))
    return out


def param_entry(p: dict, where: str) -> dict:
    text = f"{p.get('source', '')} {p.get('citation', '')}"
    years = [int(y) for y in YEAR.findall(text)]
    ev = str(p.get("evidence", "") or "")
    e = {"id": f"param:{p['id']}", "kind": "setting" if p["id"] in SETTINGS or ev == "setting" else "parameter", "file": where, "evidence_grade": ev or None,
         "url": (re.findall(r"https?://\S+", text) or [None])[0], "set_in_repository": str(p.get("last_reviewed")) if p.get("last_reviewed") else None,
         "archive": f"{where} (git history)"}
    if e["kind"] == "setting":
        e["release_rule"] = "no information content (a run setting)"
        return e
    if ev == "judgment" or not years:
        # a value set in this repository: published when set (the date it was last reviewed); no later than that
        if e["set_in_repository"]:
            e["release_date"] = e["set_in_repository"]
            e["release_basis"] = "value set in this repository (last_reviewed); judgment or no dated source"
        return e
    y = max(years)
    if not e["url"]:
        # a cited year with no address to check it against: dated only by the value's setting in this repository
        e["cited_year_without_url"] = y
        if e["set_in_repository"]:
            e["release_date"] = e["set_in_repository"]
            e["release_basis"] = f"value set in this repository (last_reviewed); its citation names {y} but gives no URL"
        return e
    e["release_earliest"], e["release_latest"] = f"{y}-01-01", f"{y}-12-31"
    e["release_basis"] = f"latest year cited in source/citation ({y}); the value applied was set {e['set_in_repository']}"
    # sourced, derived (arithmetic on the cited figures) or a cited rule: datable to its latest cited source
    return e


def fitted_inputs() -> dict[str, dict]:
    out = {}
    for k, (kind, f, through, fitted_on, ev) in FITTED.items():
        e = {"id": f"fitted:{k}", "kind": kind, "file": f, "data_through": through, "fitted_on": fitted_on, "evidence": ev, "archive": f"{f} (git history)"}
        if k == "t3_acs":
            e["class"], e["release_rule"] = AV, AS_OF_RULE
        elif through:
            e["release_earliest"] = min(f"{int(through) + 1}-01-01", fitted_on) if kind != "legal_map" else fitted_on
            e["release_latest"] = fitted_on
            e["release_basis"] = "data-window rule: a fit is usable at an origin whose information date follows its data window" if kind == "fitted" else "legal map as of the date it was built"
            e["data_window_rule"] = kind == "fitted"
        else:
            e["release_rule"] = "data-window safe by construction (rows whose window ended by the scored origin)"
            e["class"] = AV
        out[e["id"]] = e
    for x in json.loads((ROOT / "turbo/assumptions/layer_input_vintages.json").read_text())["inputs"]:
        out[f"layer:{x['id']}"] = {"id": f"layer:{x['id']}", "kind": "fitted", "file": "turbo/assumptions/layer_input_vintages.json", "url": x["url"],
                                    "release_date": x["published"], "release_basis": x["evidence"], "archive": x["archive"]}
    return out


def status_at(e: dict, info: str) -> str:
    """strict, late, revised_current or undated for one input at one information date."""
    if e.get("kind") == "setting" or e.get("class") in (RT, AV):
        return "strict"
    if e.get("class") == TC:
        return "revised_current"
    if e.get("data_window_rule"):
        return "strict" if e["release_earliest"] <= info else "late"
    rel = e.get("release_date")
    if _date_ok(rel):
        return "strict" if rel <= info else "late"
    lo, hi = e.get("release_earliest"), e.get("release_latest")
    if _date_ok(lo) and _date_ok(hi):
        return "strict" if hi <= info else "late"
    return "undated"


def has_evidence(e: dict) -> bool:
    """Publication evidence: a release rule, or an archive plus a release date (or bounds). An external date (a version
    string or a cited year) also needs a URL; a value set in this repository is evidenced by its file's git history."""
    if e.get("release_rule"):
        return True
    dated = _date_ok(e.get("release_date")) or (_date_ok(e.get("release_earliest")) and _date_ok(e.get("release_latest")))
    external = str(e.get("release_basis", "")).startswith(("latest year cited", "stated in the version", EARLIEST_RULE))
    return bool(e.get("archive")) and dated and (bool(e.get("url")) or not external)


def asof_table_sources(case: str, t: str, status: str) -> list[str]:
    """Source ids behind one as-of table (pipeline/retrocast.py builds them the same way whatever the status label):
    the as-of ACS release for county housing (acs5_housing_2021 is a copy of it), the 2010 Gazetteer for tract homes,
    the as-of ACS plus the 2010 Gazetteer for county homes and land; the mapping file otherwise."""
    if t in ("acs5_housing", "acs5_housing_2021"):
        return ["source:census_acs5_asof"]
    if t == "tract_housing":
        return ["source:census_tracts_2010"]
    if t == "county_housing_units":
        return ["source:census_acs5_asof", "source:census_counties_2010"]
    sid = TABLE_SOURCE.get(t)
    if not sid:
        raise SystemExit(f"{case}: as-of table {t} has no source mapping in validation/vintage_table_sources.json")
    return [f"source:{sid}"]


def yaml_ids(*files: str) -> list[str]:
    ids = []
    for f in files:
        ids += [f"param:{p['id']}" for p in (yaml.safe_load((ROOT / f).read_text()) or {}).get("parameters") or []]
    return ids


FIX = {
    "source:bls_qcew_county": "QCEW keeps annual archives by release; build the as-of table from the files public on the as-of date (download needed)",
    "source:bls_laus_county": "LAUS re-benchmarks every year; first-published annual averages would need archived releases (download needed)",
    "source:bls_ppi_residential_inputs": "PPI is revised for four months after release, then fixed: years at least a year before the as-of date are already as first published after revision; a strict build would take the then-current release (download needed)",
    "source:hcd_apr_adu_county": "California rows only, but the ADU calibration reads them in every as-of run (cli/run.ts) and its level applies to these cases' counties; a fresh-case as-of run refuses this revised-history table (D-255)",
    "source:census_gazetteer_counties": "use the 2010 Gazetteer (census_counties_2010, released 2012), already in the repository",
    "source:bts_ntm_rail_stops": "drop stations opened after the as-of date (opening dates needed; TOD is not scored in either case)",
    "source:ntd_facility_rail_stations": "drop stations opened after the as-of date (the inventory gives a year built or reconstructed, not an opening date; TOD is not scored in either case)",
    "source:fema_nfhl_county": "no archived as-of flood layer in the repository; hazard add-ons do not enter the scored 2-4 unit quantity's baseline",
    "source:usgs_seismic_county": "design values change rarely; an as-of ASCE 7-10 query would be needed",
    "source:pnnl_climate_zones_county": "IECC 2021 zones published 2022; use the IECC 2015 zone map for a strict build",
    "source:hud_mh_zones_county": "the rule text (24 CFR 3280.305) was the same on the as-of date; an eCFR point-in-time copy would date it",
    "source:fema_nri_county": "NRI v1.20 (2025); the earliest NRI release (2020) postdates any as-of date before 2020; none is in the repository",
    "source:usfs_wildfire_county": "published 2024; an earlier wildfire risk release (2020) would date it only for as-of dates after its release (download needed)",
    "source:openfema_nfip_policies": "stand-in of today's premiums; no as-of premium table in the repository",
    "source:treasury_fio_homeowners_zip": "stand-in (2022 premiums, released 2025); no as-of table exists",
}


ASOF_REASON = {
    "source:census_bps_county": "annual county files, final when released; years through the last release before the as-of date",
    "source:census_bps_place": "annual place files, final when released; years through the last release before the as-of date",
    "source:treasury_daily_yields": "daily yields, never revised; years through the as-of date",
    "source:fed_sloos_credit": "survey responses, never revised; quarters through the as-of date",
    "source:census_acs5_asof": "the ACS 5-year release public on the as-of date (archived build)",
}


def fresh_cases(inputs: dict) -> dict:
    """Paul (2026-10-21): the vintage status of the two blind cases' as-of builds, from build metadata only
    (validation/retrocasts/<case>/asof_archive.json tables and statuses, the case's overlay ids). No output, outcome or
    fresh-case value is read."""
    out = {}
    for c in ("raleigh_missing_middle_2021", "grand_rapids_housing_now_2018"):
        a = json.loads((ROOT / f"validation/retrocasts/{c}/asof_archive.json").read_text())
        info = a["as_of_date"]
        rows = []
        for t, v in sorted(a["tables"].items()):
            for sid in asof_table_sources(c, t, v["status"]):
                e = inputs[sid]
                st = status_at(e, info)
                cat = "as-published" if st == "strict" else "unknown" if st == "undated" else "revised-history"
                why = ASOF_REASON.get(sid, f"released {e.get('release_date') or e.get('release_latest')}, before the as-of date") if st == "strict" else ("today's file cut at the as-of date: later revisions inside" if st == "revised_current"
                       else f"released {e.get('release_date') or e.get('release_earliest')} (after the as-of date {info})" if st == "late" else "no publication date")
                rows.append({"table": t, "build_status": v["status"], "source": sid, "status": cat, "reason": why,
                             "fix": FIX.get(sid) if cat != "as-published" else None})
        overlay = yaml.safe_load((ROOT / f"validation/retrocasts/{c}/overlay.yaml").read_text()) or {}
        ov = [param_entry(p, f"validation/retrocasts/{c}/overlay.yaml") for p in overlay.get("parameters") or []]
        ov_status = [status_at(e, info) for e in ov if e["kind"] != "setting"]
        ov_ids = {p["id"] for p in overlay.get("parameters") or []}
        prod = [inputs[x] for x in yaml_ids(*sorted(str(p.relative_to(ROOT)) for p in (ROOT / "assumptions").glob("*.yaml"))) if x.removeprefix("param:") not in ov_ids]
        prod_status = [status_at(e, info) for e in prod if e["kind"] != "setting"]
        fits = [{"input": f, "status": "revised-history", "reason": inputs[f]["evidence"], "fix": "rebuild from parcel and zoning layers as of the as-of date (not in the repository)"}
                for f in ("fitted:eligible_lots_validation", "fitted:eligible_lots_truth", "fitted:zoning_siblings", "fitted:zoning_validation")]
        fits.append({"input": "fitted:fees_pooled", "status": "revised-history", "reason": inputs["fitted:fees_pooled"]["evidence"], "fix": "date each fee row and keep those in force on the as-of date"})
        out[c] = {"as_of_date": info, "state": json.loads((ROOT / f"validation/retrocasts/cases/{c}.json").read_text())["state"],  # only the state code is read from the case file
                  "build": {"archive_sha256": a["archive"]["sha256"], "tables_digest": a["tables_digest"],
                  "built_on": a["built_on"], "checks_ok": a["checks"].get("ok"), "acs_vintage": a["acs_vintage"]},
                  "tables": rows,
                  "parameters": {"overlay": {"n": len(ov_status), "as_published": ov_status.count("strict"), "revised_history": len(ov_status) - ov_status.count("strict")},
                                 "production_yaml_not_overlaid": {"n": len(prod_status), "as_published": prod_status.count("strict"), "revised_history": len(prod_status) - prod_status.count("strict")}},
                  "fits_used_as_is": fits,
                  "summary_table_source_rows": {k: sum(1 for r in rows if r["status"] == k) for k in ("as-published", "revised-history", "unknown")},
                  "n_tables": len(a["tables"])}
    return out


def build() -> dict:
    inputs = {**source_inputs(), **param_inputs(), **fitted_inputs()}
    top_yaml = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "assumptions").glob("*.yaml"))  # cli/run.ts loadAssumptions
    baseline = yaml_ids("assumptions/baseline.yaml")
    t1_files = ["assumptions/scenarios.yaml", "assumptions/benchmarks.yaml", "assumptions/value_gap.yaml", "assumptions/levers/approval_clocks.yaml",
                "turbo/assumptions/t1_judgment.yaml", "turbo/assumptions/t2_judgment.yaml"]
    bt_tables = ["source:census_bps_county", "source:census_bps_county_1990s", "source:census_acs5_county", "source:census_gazetteer_counties", "source:census_counties_2010"]
    t3_uses = ["fitted:t3_acs", "source:census_bps_county", "source:treasury_daily_yields", "source:fhfa_hpi_county", "source:fhfa_land_county",
               "fitted:eligible_lots_validation", "fitted:t2_zoning_status", *[k for k in inputs if k.startswith("layer:")], *yaml_ids(*t1_files)]
    tests: dict[str, dict] = {}

    def origins(os_: list[int]) -> list[dict]:
        return [{"origin": o, "information_date": f"{o + 1}-06-30"} for o in os_]

    tests["backtest_loo"] = {"origins": origins([2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019]),
                             "uses": [*bt_tables, "fitted:baseline_calibration_rows_loo", "fitted:builder_rule", *baseline]}
    tests["backtest_rolling"] = {"origins": origins([2016, 2018, 2019]), "uses": [*bt_tables, "fitted:baseline_calibration_rows_rolling", *baseline]}
    tests["cycle_bias"] = {"origins": origins(list(range(2005, 2021))), "uses": [*bt_tables, "fitted:baseline_calibration_rows_loo", "fitted:builder_rule", *baseline]}
    cases = []
    for c in ["ca_adu_2017", "mpls_2040_2019", "nh_adu_2017", "portland_rip_2020", "houston_lot_size_2013", "austin_home_2023"]:
        pre = json.loads((ROOT / f"validation/retrocasts/{c}/prereg.json").read_text())
        overlay = yaml.safe_load((ROOT / f"validation/retrocasts/{c}/overlay.yaml").read_text()) or {}
        over_ids = {p["id"] for p in overlay.get("parameters") or []}
        for p in overlay.get("parameters") or []:
            inputs[f"param:{c}:{p['id']}"] = {**param_entry(p, f"validation/retrocasts/{c}/overlay.yaml"), "id": f"param:{c}:{p['id']}"}
        nrt = pre.get("as_of_not_real_time") or {}
        uses = []
        for t in pre.get("input_tables_sha256") or {}:
            sid = TABLE_SOURCE.get(t)
            status = str(nrt.get(t, "real_time")).split(":")[0]
            uses += asof_table_sources(c, t, status)
        base_params = yaml_ids(*top_yaml) + (yaml_ids("assumptions/levers/lot_size_caps.yaml") if "--lot-size" in str(pre.get("reproduce")) else [])
        params = [x if x.removeprefix("param:") not in over_ids else f"param:{c}:{x.removeprefix('param:')}" for x in base_params]
        params += [f"param:{c}:{i}" for i in over_ids if f"param:{i}" not in base_params]  # overlay ids added as new
        uses += ["fitted:eligible_lots_validation", "fitted:eligible_lots_truth", "fitted:zoning_siblings", "fitted:zoning_validation", "fitted:fees_pooled", *params]
        cases.append({"case": c, "as_of": pre["as_of_date"], "information_date": pre["as_of_date"], "uses": sorted(set(uses))})
    tests["retrocasts"] = {"cases": cases}
    arms = {k: json.loads((ROOT / f"validation/retrocasts/{k}/prereg.json").read_text())["as_of_date"] for k in ("portland_rip_2020", "mpls_2040_2019", "austin_home_2023", "ca_adu_2017")}
    for t, reg in (("t3_e174", "t3_prereg.json"), ("t3b_e178", "t3b_prereg.json")):
        t3o = json.loads((ROOT / f"validation/turbo/{reg}").read_text())["national"]["origins"]
        tests[t] = {"origins": origins(t3o), "uses": sorted(set(t3_uses)), "retrocast_arms": [{"case": k, "information_date": v} for k, v in arms.items()]}
    tests["e177"] = {"origins": [{"origin": 2019, "information_date": "2020-06-30", "note": "fit windows end 2019; held-out window 2020-2024"}],
                     "uses": ["source:census_bps_place", "source:census_sld_bef", "source:census_tiger_sld", "source:census_pl_blocks", "source:census_acs5_county",
                              "source:census_gazetteer_counties", "fitted:district_allocation_e176"]}
    tests["e107_placebos"] = {"label": "not applicable", "note": "an ex-post effect analysis on outcomes by design (E-107), not a forecast from an origin; added to the P0 contract by stageV/p0b"}
    tests["humming"] = {"derived_from": ["backtest_loo", "backtest_rolling", "cycle_bias", "retrocasts"],
                        "note": "inherits the labels of the tests it reads (validation/eval_contract.json humming.forecasts)"}

    return finalize(inputs, tests, fresh_cases(inputs))


def judge(inputs: dict, uses: list[str], info: str) -> dict:
    st = {u: status_at(inputs[u], info) for u in uses}
    bad = {u: s for u, s in st.items() if s != "strict"}
    return {"label": STRICT if not bad else REVISED, "strict_eligible": not bad,
            "counts": {k: sum(1 for s in st.values() if s == k) for k in ("strict", "late", "revised_current", "undated")},
            "blocking": sorted(bad)}


def finalize(inputs: dict, tests: dict, fresh: dict) -> dict:
    """Labels per origin, summary and the register document, from the inputs, the tests' uses and the fresh-case block."""
    for t, d in tests.items():
        if "origins" in d:
            for o in d["origins"]:
                o.update(judge(inputs, d["uses"], o["information_date"]))
        for a in d.get("retrocast_arms", []):
            a.update(judge(inputs, d["uses"], a["information_date"]))
        for c in d.get("cases", []):
            c.update(judge(inputs, c["uses"], c["information_date"]))
    used = sorted({u for d in tests.values() for u in d.get("uses", [])} | {u for c in tests["retrocasts"]["cases"] for u in c["uses"]})
    origin_rows = [o for d in tests.values() for o in [*d.get("origins", []), *d.get("retrocast_arms", []), *d.get("cases", [])]]
    blockers: dict[str, int] = {}
    for o in origin_rows:
        for b in o["blocking"]:
            blockers[b] = blockers.get(b, 0) + 1
    missing = [u for u in used if u not in inputs]
    if missing:
        raise SystemExit(f"inputs used but not registered: {missing[:5]}")
    return {
        "decision": "D-245", "phase": "P4 vintage audit (docs/MODEL-V2-SPEC.md §P4; docs/P4-VINTAGE-AUDIT.md)",
        "built_by": "uv run --frozen python tools/vintage_register.py", "labels": [STRICT, REVISED],
        "rules": {"information_date": "back-test origin o: (o + 1)-06-30; retrocast case: its as-of date", "classes": {
            RT: REAL_TIME_RULE, AV: AS_OF_RULE, TC: "today's file cut at the origin: revisions after the origin are included; never strict",
            SR: "one release; strict only if released by the information date", "fitted": "strict only if its data window ended before the information date (data-window rule) or, for legal maps and parameters, if set by then",
            "parameter": "sourced, derived or rule with a URL: latest year cited; judgment, no dated source or no URL: the date the value was set in this repository (last_reviewed)", "setting": "no information content"},
            "verdicts": "labels only: no registered verdict, score or output changes"},
        "summary": {"inputs_registered": len(inputs), "inputs_used_by_tests": len(used),
                    "used_dated": sum(1 for u in used if has_evidence(inputs[u])), "used_undated": sum(1 for u in used if not has_evidence(inputs[u])),
                    "registered_dated": sum(1 for e in inputs.values() if has_evidence(e)), "registered_undated": sum(1 for e in inputs.values() if not has_evidence(e)),
                    "origins_and_cases": len(origin_rows), "relabelled": sum(1 for o in origin_rows if o["label"] == REVISED),
                    "strict": sum(1 for o in origin_rows if o["label"] == STRICT),
                    "most_frequent_blockers": sorted(blockers.items(), key=lambda kv: (-kv[1], kv[0]))[:25]},
        "tests": tests, "fresh_cases": fresh, "inputs": dict(sorted(inputs.items())),
    }




# --- append-only mode (D-441): new top-level assumption entries, written from the committed register and assumptions/
# alone. No retrocast, prereg, overlay, case or as-of archive file is opened: the tests' uses, the overlay ids already in
# the register (param:<case>:<id>) and the fresh cases' block are taken from the committed register. An id that did not
# exist when a sealed overlay was frozen cannot be in that overlay, so a new id is never overlaid. `--check` (the full
# rebuild, unchanged) is the proof that the append equals a fresh build.
BACKTESTS = ("backtest_loo", "backtest_rolling", "cycle_bias")
T1_FILES = ["assumptions/scenarios.yaml", "assumptions/benchmarks.yaml", "assumptions/value_gap.yaml", "assumptions/levers/approval_clocks.yaml",
            "turbo/assumptions/t1_judgment.yaml", "turbo/assumptions/t2_judgment.yaml"]


def append_params(reg: dict, ids: list[str]) -> dict:
    inputs = dict(reg["inputs"])
    top = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "assumptions").glob("*.yaml"))
    found: dict[str, tuple[str, dict]] = {}
    for f in top:
        for p in (yaml.safe_load((ROOT / f).read_text()) or {}).get("parameters") or []:
            if p["id"] in ids:
                found[p["id"]] = (f, p)
    src_ids = [i.removeprefix("source:") for i in ids if i.startswith("source:")]
    ids = [i for i in ids if not i.startswith("source:")]
    if src_ids:
        doc = yaml.safe_load((ROOT / "pipeline/sources.yaml").read_text())
        rows = {r["id"]: r for r in (doc["sources"] if isinstance(doc, dict) else doc)}
        for i in src_ids:
            if i not in rows:
                raise SystemExit(f"--add source:{i}: not in pipeline/sources.yaml")
            if f"source:{i}" in inputs:
                raise SystemExit(f"--add source:{i}: already registered")
            inputs[f"source:{i}"] = source_entry(rows[i])
    for i in ids:
        if i not in found:
            raise SystemExit(f"--add {i}: not a parameter of a top-level assumptions/*.yaml file")
        if f"param:{i}" in inputs:
            raise SystemExit(f"--add {i}: already registered")
        inputs[f"param:{i}"] = param_entry(found[i][1], found[i][0])
    tests = reg["tests"]
    new = {f"param:{i}" for i in ids}
    baseline = yaml_ids("assumptions/baseline.yaml")
    old_baseline = [x for x in baseline if x not in new]
    for t in BACKTESTS:
        u = tests[t]["uses"]
        if u[len(u) - len(old_baseline):] != old_baseline:
            raise SystemExit(f"--add: {t} uses do not end with assumptions/baseline.yaml's ids; run a full build instead")
        tests[t]["uses"] = u[: len(u) - len(old_baseline)] + baseline
    t1 = set(yaml_ids(*T1_FILES))
    for t in ("t3_e174", "t3b_e178"):
        tests[t]["uses"] = sorted(set(tests[t]["uses"]) | (new & t1))
    for c in tests["retrocasts"]["cases"]:
        c["uses"] = sorted(set(c["uses"]) | {x for x in new if f"param:{c['case']}:{x.removeprefix('param:')}" not in inputs})
    fresh = reg["fresh_cases"]
    for c in fresh.values():
        st = [status_at(inputs[x], c["as_of_date"]) for x in sorted(new) if inputs[x]["kind"] != "setting"]
        b = c["parameters"]["production_yaml_not_overlaid"]
        b["n"] += len(st)
        b["as_published"] += st.count("strict")
        b["revised_history"] += len(st) - st.count("strict")
    return finalize(inputs, tests, fresh)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="fail if the committed register differs from a fresh build")
    ap.add_argument("--add", nargs="+", metavar="ID", help="append these new top-level assumption ids to the committed register "
                    "without a full build (no retrocast, prereg or overlay file is opened)")
    a = ap.parse_args()
    if a.add:
        if a.check:
            raise SystemExit("--add and --check are separate steps")
        text = json.dumps(append_params(json.loads(OUT.read_text()), a.add), indent=1, ensure_ascii=False) + "\n"
        OUT.write_text(text)
        print(json.dumps({k: v for k, v in json.loads(text)["summary"].items() if k != "most_frequent_blockers"}))
        return 0
    text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if a.check:
        if OUT.read_text() != text:
            print("validation/vintage_register.json is out of date: run tools/vintage_register.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text)
    s = json.loads(text)["summary"]
    print(json.dumps({k: v for k, v in s.items() if k != "most_frequent_blockers"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
