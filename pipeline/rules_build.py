"""P3 dated rules register, build step (D-248): pipeline/rules_register.py fetches; this module writes
validation/rules_register.json from the fetched files (data/raw/rules_register/, git-ignored) and the curated rule
list below. Every sourced rule's anchor phrase must occur in its cited source's text, or the build stops. Rules with no
allowed source are kept with status "not sourced" and listed; nothing is substituted.

Rule fields: id, topic, what, jurisdiction (level and code: "US" or a state FIPS), effective_date and end_date (ISO;
null when open or not determined), status (sourced, partly sourced, not sourced, linked), value (the thresholds, as
data), sources (source id, section, anchor phrase; the build adds URL, retrieved date, SHA-256 and the release-archive
path), model_steps (what in the model the rule controls), notes.
"""

from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw/rules_register"
OUT = ROOT / "validation/rules_register.json"
ARCHIVE_SHARD = ROOT / "validation/release_archive/rules_register.json"

US = {"level": "federal", "code": "US"}
PA = {"level": "state", "code": "42"}
NH = {"level": "state", "code": "33"}

# ------------------------------------------------------------------------------------------------ the curated rules
RULES: list[dict] = [
    # --- building codes: Pennsylvania (Uniform Construction Code, 34 Pa. Code ch. 403 under Act 45 of 1999)
    {"id": "pa_ucc_first_in_force", "topic": "building_code", "jurisdiction": PA, "effective_date": "2004-04-09", "end_date": "2018-09-30", "status": "partly sourced",
     "end_date_basis": "inferred: the day before the 2015 codes took effect",
     "what": "Pennsylvania Uniform Construction Code (34 Pa. Code ch. 403, Administration) first in force statewide",
     "value": {"editions": None, "editions_note": "the editions adopted in 2004 and the 2009 update are not stated on the allowed sources (the Pennsylvania Code and Bulletin site is held limited by the law corpus review); not sourced"},
     "sources": [{"source": "pa_dli_ucc_regs", "section": "UCC Regulations & Statutes, Chapter 403", "anchor": "first took effect on April 9, 2004"}],
     "model_steps": ["T1 hard cost: code steps taken as inside the BPS permit valuation (none added); back-test origins before 2018-10-01"]},
    {"id": "pa_ucc_2015_codes", "topic": "building_code", "jurisdiction": PA, "effective_date": "2018-10-01", "end_date": "2022-02-13", "status": "sourced",
     "what": "Pennsylvania UCC adopts the 2015 International Codes as reviewed and amended by the UCC Review and Advisory Council",
     "end_date_basis": "inferred: the day before the 2018 codes took effect",
     "value": {"editions": "2015 International Codes (IBC, IRC and the others adopted by Chapter 403)"},
     "sources": [{"source": "pa_act45", "section": "Section 304(a)(1)(ii)", "anchor": "2015 Code Review shall take effect October 1, 2018"},
                 {"source": "pa_dli_ucc_regs", "section": "Chapter 403", "anchor": "this chapter has adopted the 2015 International Codes"}],
     "model_steps": ["T1/T2 code steps by option (IRC or IBC) at origins 2018-10-01 to 2022-02-13"]},
    {"id": "pa_ucc_2018_codes", "topic": "building_code", "jurisdiction": PA, "effective_date": "2022-02-14", "end_date": "2025-12-31", "status": "sourced",
     "what": "Pennsylvania UCC adopts the 2018 International Code series as reviewed and amended by the Review and Advisory Council; a design or construction contract signed earlier may use the prior code if the application is made by 2022-08-14",
     "value": {"editions": "2018 International Codes", "transition_application_deadline": "2022-08-14"},
     "end_date_basis": "inferred: the day before the triennial update took effect (the cited page does not state an end date)",
     "sources": [{"source": "pa_dli_ucc_home", "section": "Codes and Standards Enforced Under the UCC", "anchor": "have an effective date of February 14, 2022"}],
     "model_steps": ["T1/T2 code steps by option (IRC or IBC) at origins 2022-02-14 to 2025-12-31"]},
    {"id": "pa_ucc_triennial_2026", "topic": "building_code", "jurisdiction": PA, "effective_date": "2026-01-01", "end_date": None, "status": "partly sourced",
     "what": "Pennsylvania UCC triennial update (final-omitted rulemaking published 2025-11-08) in force",
     "value": {"editions": None, "editions_note": "the editions adopted are not stated on the cited page; not sourced"},
     "sources": [{"source": "pa_dli_ucc_home", "section": "UCC Resources", "anchor": "The effective date is January 1, 2026"}],
     "model_steps": ["T1/T2 code steps by option at origins from 2026-01-01 (editions not sourced)"]},
    {"id": "pa_ucc_accessibility_2018", "topic": "accessibility", "jurisdiction": PA, "effective_date": "2019-06-15", "end_date": None, "status": "sourced",
     "earlier_history": "not sourced (the Pennsylvania accessibility provisions in force 2004-2019 are not stated on the allowed sources)",
     "what": "Pennsylvania UCC accessibility: Chapter 11 and Appendix E of the 2018 IBC and the other 2018 accessibility requirements",
     "value": {"standard": "IBC 2018 Chapter 11 and Appendix E"},
     "sources": [{"source": "pa_dli_ucc_home", "section": "Revised UCC Regulations", "anchor": "became effective on June 15, 2019"}],
     "model_steps": ["accessibility cost step for 4+ unit buildings (with the federal rule fha_accessibility_covered)"]},
    {"id": "pa_ucc_accessibility_2021_enjoined", "topic": "accessibility", "jurisdiction": PA, "effective_date": "2021-12-25", "end_date": "2022-10-25", "status": "sourced",
     "what": "Pennsylvania UCC 2021 accessibility provisions, permanently enjoined by the Commonwealth Court on 2022-10-26 (the 2018 provisions apply)",
     "value": {"standard": "2021 I-Code accessibility provisions", "enjoined": "2022-10-26"},
     "sources": [{"source": "pa_dli_ucc_home", "section": "Codes and Standards Enforced Under the UCC", "anchor": "published on December 25, 2021 and became effective on December 25, 2021"},
                 {"source": "pa_dli_ucc_home", "section": "notice", "anchor": "permanently enjoined enforcement of the 2021 accessibility updates"}],
     "model_steps": ["none at present (no 2021-specific accessibility cost)"]},
    {"id": "pa_residential_code_scope", "topic": "code_scope", "jurisdiction": PA, "effective_date": "2004-07-15", "end_date": None, "status": "sourced",
     "what": "Residential building under the Pennsylvania Construction Code Act: detached one-family and two-family dwellings and multiple single-family dwellings (townhouses) not more than three stories with a separate means of egress",
     "earlier_history": "not sourced (the 1999 text set a similar one- and two-family and townhouse scope in Section 301(a)(2); its own dates are not entered)",
     "notes": "That 3+ unit apartment buildings fall under the building code is an inference from this definition (they are not residential buildings), not a statement of the source.",
     "value": {"residential_code_max_units_detached": 2, "townhouse_max_stories": 3, "townhouses_residential_code": True, "three_plus_unit_buildings": "building code (IBC)"},
     "sources": [{"source": "pa_act45", "section": "Section 103, definition of residential building (added July 15, 2004, P.L.748, No.92)",
                  "anchor": "multiple single-family dwellings which are not more than three stories in height"}],
     "model_steps": ["T1 code step at 3+ units, non-townhouse (docs/TURBO-T1-RANGES.md P2.1)", "townhouse path (spec P6.6)", "production missing middle: 3-6 unit buildings under the building code"]},
    {"id": "pa_irc_sprinkler_excluded", "topic": "building_code", "jurisdiction": PA, "effective_date": "2011-04-25", "end_date": None, "status": "sourced",
     "what": "IRC section R313.2 (automatic fire sprinklers in one- and two-family dwellings) excluded from the Pennsylvania UCC; builders must offer sprinklers as an option",
     "value": {"sprinklers_required_one_two_family": False},
     "sources": [{"source": "pa_act45", "section": "Section 301(g) (added April 25, 2011, P.L.1, No.1)", "anchor": "is excluded from this act and shall not be part of Chapter 3"}],
     "model_steps": ["T1 sprinkler step for single-family and duplex: zero by default (docs/TURBO-T1-RANGES.md P2.2a)"],
     "notes": "Date is the amending act's enactment date as printed in the statute's note; its own effective-date section was not read."},
    {"id": "pa_ucc_2009_edition", "topic": "building_code", "jurisdiction": PA, "effective_date": None, "end_date": None, "status": "not sourced",
     "what": "Pennsylvania UCC adoption of the 2009 International Codes (and the 2004-2009 editions)",
     "value": None, "sources": [],
     "model_steps": ["T1/T2 code steps at origins 2004-2018"],
     "notes": "The adoption dates are published in the Pennsylvania Bulletin and Code (pacodeandbulletin.gov), which the law corpus review holds limited; no other allowed source states them."},
    # --- building codes: New Hampshire (RSA 155-A)
    {"id": "nh_state_building_code_2024", "topic": "building_code", "jurisdiction": NH, "effective_date": None, "end_date": None, "known_in_force_on": "2026-10-21", "status": "partly sourced",
     "what": "New Hampshire state building code: IBC, IRC, IEBC, IPC, IMC and ISPSC 2024, IECC 2018 and NEC 2023, with board amendments approved as of 2025-10-10",
     "value": {"editions": {"IBC": 2024, "IRC": 2024, "IEBC": 2024, "IPC": 2024, "IMC": 2024, "ISPSC": 2024, "IECC": 2018, "NEC": 2023}},
     "sources": [{"source": "nh_rsa_155a_1", "section": "RSA 155-A:1, IV", "anchor": "the International Residential Code 2024"}],
     "model_steps": ["T1/T2 code steps by option for New Hampshire"],
     "notes": "In force on the retrieval date. The section's history lists amendments effective 2019-09-15, 2022-07-01, 2024-07-01, 2025-07-01 and 2026-07-01, but the section text alone does not say which act adopted which edition, so the start date and the earlier editions are not sourced."},
    {"id": "nh_code_in_effect_at_application", "topic": "building_code", "jurisdiction": NH, "effective_date": None, "end_date": None, "known_in_force_on": "2026-10-21", "status": "partly sourced",
     "what": "New Hampshire: the code in effect when the permit application is received governs the work; for 6 months after a new code takes effect, applicants may use either code",
     "value": {"concurrency_months": 6},
     "sources": [{"source": "nh_rsa_155a_2", "section": "RSA 155-A:2, I", "anchor": "a concurrency period is established"}],
     "model_steps": ["code edition at a back-test origin (which code governs projects permitted in a year)"]},
    {"id": "nh_single_stair_4_floors", "topic": "building_code", "jurisdiction": NH, "effective_date": "2025-07-15", "end_date": None, "status": "linked",
     "what": "New Hampshire: residential buildings up to 4 floors above grade plane may have one stairway under conditions set by the building code review board",
     "value": {"single_stair_max_floors": 4},
     "sources": [{"source": "nh_rsa_155a_2", "section": "RSA 155-A:2, XII", "anchor": "residential buildings up to 4 floors above grade plane"}],
     "links": ["validation/statute_register.json: NH-SB282-2025 (effective 2025-07-15)"],
     "model_steps": ["single-stair lever (assumptions/levers/single_stair.yaml: ss_share_4_stories)"]},
    {"id": "icc_irc_scope_text", "topic": "code_scope", "jurisdiction": US, "effective_date": None, "end_date": None, "status": "not sourced",
     "what": "The model codes' own scope sections (IRC R101.2; IBC sprinkler, elevator and means-of-egress thresholds)",
     "value": None, "sources": [],
     "model_steps": ["T1 elevator step for 20+ units; 13R sprinklers at 3+ units; single-exit limits"],
     "notes": "ICC code text is copyrighted and not fetched; the register uses the state statutes that adopt the codes (Pennsylvania's definition of residential building) where they state the scope. Thresholds that exist only in the model codes stay not sourced."},
    # --- federal accessibility (Fair Housing Act design and construction)
    {"id": "fha_accessibility_covered", "topic": "accessibility", "jurisdiction": US, "effective_date": "1991-03-14", "end_date": None, "status": "sourced",
     "what": "Fair Housing Act covered multifamily dwellings: every unit in buildings of 4 or more units with one or more elevators; ground-floor units in other buildings of 4 or more units (first occupancy after 1991-03-13)",
     "value": {"min_units_per_building": 4, "with_elevator": "all units", "without_elevator": "ground-floor units"},
     "sources": [{"source": "cfr_24_100_201", "section": "24 CFR 100.201, covered multifamily dwellings", "anchor": "4 or more dwelling units if such buildings have one or more elevators"},
                 {"source": "cfr_24_100_205", "section": "24 CFR 100.205(a)", "anchor": "Covered multifamily dwellings for first occupancy after March 13, 1991"}],
     "model_steps": ["T1 fourplex (4 units, no elevator: ground-floor units covered) and 5+ options", "accessibility cost step (docs/TURBO-T1-RANGES.md P2.3)"]},
    {"id": "fha_accessibility_design", "topic": "accessibility", "jurisdiction": US, "effective_date": "1991-03-14", "end_date": None, "status": "sourced",
     "what": "Design and construction requirements for covered multifamily dwellings: an entrance on an accessible route unless impractical, accessible public and common use areas, wide doors, and accessible features inside units",
     "value": {"requirements": ["building entrance on an accessible route", "accessible public and common use areas", "doors wide enough for wheelchairs", "accessible features within units"]},
     "sources": [{"source": "cfr_24_100_205", "section": "24 CFR 100.205(a), (c)", "anchor": "at least one building entrance on an accessible route"}],
     "model_steps": ["accessibility cost step size (P2.3 range)"]},
    # --- lending
    {"id": "single_family_vs_multifamily_definition", "topic": "lending", "jurisdiction": US, "effective_date": "1992-10-28", "end_date": None, "status": "sourced",
     "what": "Federal housing finance definitions: single-family housing is a residence of 1 to 4 dwelling units; multifamily housing is a residence of more than 4 dwelling units",
     "value": {"single_family_max_units": 4, "multifamily_min_units": 5},
     "sources": [{"source": "usc_12_4502", "section": "12 U.S.C. 4502 (definitions)", "anchor": "a residence consisting of 1 to 4 dwelling units"},
                 {"source": "usc_12_4502", "section": "12 U.S.C. 4502 (definitions)", "anchor": "a residence consisting of more than 4 dwelling units"},
                 {"source": "usc_12_4502", "section": "12 U.S.C. 4502, source credit", "anchor": "Pub. L. 102–550, title XIII, §1303, Oct. 28, 1992"}],
     "model_steps": ["financing class by option: residential 1-4 (ADU, duplex, triplex, fourplex) vs commercial 5+ (T1 construction and permanent loan terms; spec P3, P6.6)"],
     "notes": "Effective date: the Federal Housing Enterprises Financial Safety and Soundness Act of 1992 (Pub. L. 102-550, Oct. 28, 1992), as cited in the section's source credit."},
    {"id": "conforming_limits_by_units", "topic": "lending", "jurisdiction": US, "effective_date": "2009-01-01", "end_date": None, "status": "sourced",
     "what": "Conforming loan limits are set separately for 1-, 2-, 3- and 4-family residences, adjusted each January 1; in high-cost areas up to 150 percent of the limit (115 percent of the area median price)",
     "value": {"units": [1, 2, 3, 4], "high_cost_cap_share_of_limit": 1.5, "high_cost_median_multiple": 1.15},
     "sources": [{"source": "usc_12_1717", "section": "12 U.S.C. 1717(b)(2)", "anchor": "$801,950 for a mortgage secured by a 4-family residence"},
                 {"source": "usc_12_1717", "section": "12 U.S.C. 1717(b)(2)", "anchor": "to the lesser of 150 percent of such limitation for such size residence"},
                 {"source": "usc_12_1717", "section": "12 U.S.C. 1717, amendments (2008)", "anchor": "Pub. L. 110–289 inserted last sentence"},
                 {"source": "usc_12_1717", "section": "12 U.S.C. 1717, Effective Date of 2008 Amendment", "anchor": "probably means Dec. 31, 2008"}],
     "model_steps": ["owner-occupant financing path (spec P6.6): loan size cap by units"],
     "notes": "Effective date: the 2008 amendments (Pub. L. 110-289, sec. 1124(a)) took effect when the Economic Stimulus Act limits expired, which the code's note reads as 'probably' Dec. 31, 2008; the register uses 2009-01-01. The limits in force from 2008-07-30 to 2008-12-31 are not sourced.",
     "earlier_history": "not sourced (the Economic Stimulus Act limits of 2008 and earlier)"},
    {"id": "fha_203b_one_to_four", "topic": "lending", "jurisdiction": US, "effective_date": None, "end_date": None, "known_in_force_on": "2026-10-21", "status": "partly sourced",
     "earlier_history": "not sourced (section 203 dates from 1934, but the source does not date its 1-4 unit scope)",
     "what": "FHA single-family mortgage insurance (National Housing Act sec. 203(b)) covers 1-, 2-, 3- and 4-family residences",
     "value": {"max_units": 4},
     "sources": [{"source": "usc_12_1709", "section": "12 U.S.C. 1709(b)(2)(A)", "anchor": "2-, 3-, or 4-family residence"}],
     "model_steps": ["owner-occupant financing path (P6.6)"]},
    {"id": "fha_minimum_cash_investment", "topic": "lending", "jurisdiction": US, "effective_date": "2008-07-30", "end_date": None, "status": "sourced",
     "what": "FHA minimum cash investment: at least 3.5 percent of the appraised value (Minimum Required Investment of at least 3.5 percent of the Adjusted Value), for 1-4 unit properties",
     "value": {"min_down_payment_share": 0.035, "units": [1, 2, 3, 4]},
     "sources": [{"source": "usc_12_1709", "section": "12 U.S.C. 1709(b)(9)(A)", "anchor": "not less than 3.5 percent of the appraised value of the property"},
                 {"source": "hud_handbook_4000_1", "section": "Handbook 4000.1 II.A.2", "anchor": "Minimum Required Investment (MRI) of at least 3.5 percent of the Adjusted Value"},
                 {"source": "usc_12_1709", "section": "12 U.S.C. 1709, amendments (2008)", "anchor": "Pub. L. 110–289, §2113, amended par. (9) generally"}],
     "model_steps": ["owner-commissioned home down payment (turbo t1_owner_down_share)", "owner-occupant 2-4 path (P6.6)"],
     "notes": "Date: the enactment of the Housing and Economic Recovery Act of 2008 (Pub. L. 110-289, July 30, 2008), which rewrote paragraph (9); the notes give no separate effective date, and HUD's implementation date is not in the register."},
    {"id": "fha_minimum_cash_investment_pre2008", "topic": "lending", "jurisdiction": US, "effective_date": None, "end_date": "2008-07-29", "known_in_force_on": "2008-07-29", "status": "partly sourced",
     "what": "FHA minimum cash investment before the 2008 rewrite: at least 3 percent of the Secretary's estimate of the cost of acquisition (mortgagors other than veterans)",
     "value": {"min_down_payment_share": 0.03, "base": "the Secretary's estimate of the cost of acquisition"},
     "sources": [{"source": "usc_12_1709", "section": "12 U.S.C. 1709, amendments (2008), prior paragraph (9)", "anchor": "pay on account of the property at least 3 per centum"}],
     "model_steps": ["owner-occupant financing at back-test origins before 2008-07-30"],
     "notes": "The prior text is quoted in the 2008 amendment note; the date it took effect is not stated there (not sourced), so it is known in force only on the day before the rewrite."},
    {"id": "fha_owner_occupancy", "topic": "lending", "jurisdiction": US, "effective_date": "2015-09-14", "end_date": None, "status": "sourced",
     "earlier_history": "not sourced (Handbook 4155.1 and earlier were not fetched)",
     "what": "FHA owner occupancy: at least one borrower must occupy the property within 60 days and intend to stay at least one year (principal residence), including 2-4 unit properties",
     "value": {"occupy_within_days": 60, "min_occupancy_years": 1},
     "sources": [{"source": "hud_handbook_4000_1", "section": "Handbook 4000.1 II.A.1 (Occupancy Types, Principal Residence)", "anchor": "At least one Borrower must occupy the Property within 60 Days"},
                 {"source": "hud_handbook_4000_1", "section": "Section II.A page footer", "anchor": "Effective Date: 09/14/2015 | Last Revised: 08/14/2019"}],
     "model_steps": ["owner-occupant 2-4 path (P6.6): an owner lives in one unit"],
     "notes": "Date from the Section II.A page footers of the fetched PDF ('Effective Date: 09/14/2015 | Last Revised: 08/14/2019'); the PDF is a 2019 revision, so in force today is taken from it with that caveat."},
    {"id": "fha_self_sufficiency_3_4", "topic": "lending", "jurisdiction": US, "effective_date": "2015-09-14", "end_date": None, "status": "sourced",
     "earlier_history": "not sourced (Handbook 4155.1 and earlier were not fetched)",
     "what": "FHA three- to four-unit self-sufficiency: PITI divided by the monthly net self-sufficiency rental income may not exceed 100 percent",
     "value": {"max_piti_to_net_rental_income": 1.0, "units": [3, 4]},
     "sources": [{"source": "hud_handbook_4000_1", "section": "Handbook 4000.1 II.A.1, Three to Four Unit", "anchor": "may not exceed 100 percent for three- to four-unit Properties"}],
     "model_steps": ["owner-occupant triplex and fourplex (P6.6)"],
     "notes": "Date as for fha_owner_occupancy (Section II.A footer)."},
    {"id": "fha_reserves_3_4", "topic": "lending", "jurisdiction": US, "effective_date": "2015-09-14", "end_date": None, "status": "sourced",
     "earlier_history": "not sourced (Handbook 4155.1 and earlier were not fetched)",
     "what": "FHA reserves: one month's PITI after closing for 1-2 units, three months' for 3-4 units",
     "value": {"reserve_months_1_2_units": 1, "reserve_months_3_4_units": 3},
     "sources": [{"source": "hud_handbook_4000_1", "section": "Handbook 4000.1 II.A.4/5 (Reserves)", "anchor": "equivalent to three months’ PITI after closing for three- to four-unit Properties"}],
     "model_steps": ["owner-occupant 2-4 path (P6.6)"]},
    {"id": "gse_2_4_minimum_down_payment", "topic": "lending", "jurisdiction": US, "effective_date": None, "end_date": None, "status": "not sourced",
     "what": "Minimum down payments for conventional (Fannie Mae, Freddie Mac) 2-4 unit purchase mortgages",
     "value": None, "sources": [],
     "model_steps": ["owner-occupant 2-4 path (P6.6)"],
     "notes": "Fannie Mae materials are excluded (their terms bar AI use). Freddie Mac was reviewed on 2026-10-21 (terms_reviews.freddie_mac): its website terms bar any automated means (scripts or programmatic tools) to access or extract content, and its Seller/Servicer Guide host disallows every path to other robots, so nothing is fetched or stated from it. Only the FHA minimum is sourced."},
    {"id": "construction_vs_permanent_loan_terms", "topic": "lending", "jurisdiction": US, "effective_date": None, "end_date": None, "status": "not sourced",
     "what": "Construction-loan terms (rate, draw, term) kept separate from permanent-loan terms (rate, amortization, loan-to-value)",
     "value": None, "sources": [],
     "model_steps": ["T1 construction financing (construction_rate_spread) and the owner mortgage (t1_owner_mortgage_spread)"],
     "notes": "No official rule sets construction-loan terms; they are market terms. The model keeps them as separate parameters, with no source in this register."},
    # --- annual items (tables in loan_limits)
    {"id": "fhfa_conforming_limits_by_county", "topic": "loan_limit", "jurisdiction": US, "effective_date": "2015-01-01", "end_date": None, "status": "sourced",
     "what": "FHFA conforming loan limits by county and number of units, one table per calendar year (loan_limits.fhfa)",
     "value": {"table": "loan_limits.fhfa", "years": "2015 onward"},
     "sources": [{"source": "fhfa_cll_2026", "section": "Full county loan limit list, 2026", "anchor": "One-Unit"}],
     "model_steps": ["owner-occupant financing path (P6.6)"],
     "notes": "2009-2014 county files are older Excel files (.xls) that no permitted parser reads; those years are not sourced."},
    {"id": "fha_forward_limits_by_county", "topic": "loan_limit", "jurisdiction": US, "effective_date": "2024-01-01", "end_date": None, "status": "sourced",
     "what": "FHA forward mortgage limits by county and number of units, one table per calendar year (loan_limits.fha); national floor and ceiling from the year's Mortgagee Letter",
     "value": {"table": "loan_limits.fha", "years": "2024 onward"},
     "sources": [{"source": "hud_fha_limits_2026", "section": "CY2026 forward limits file", "anchor": "203B"},
                 {"source": "hud_ml_2025_23", "section": "ML 2025-23 (B), (C)", "anchor": "One-unit: $541,287"}],
     "model_steps": ["owner-occupant financing path (P6.6)"],
     "notes": "HUD posts county files for CY2024-CY2026 only; earlier years are not sourced."},
    # --- existing items, linked rather than duplicated
    {"id": "zoning_statutes_pa_nh", "topic": "statute_link", "jurisdiction": US, "effective_date": None, "end_date": None, "status": "linked",
     "what": "Zoning statutes (Pennsylvania MPC and 53 Pa.C.S.; New Hampshire RSA 672-677) and pending bills",
     "value": None, "sources": [], "links": ["the law package (its Pennsylvania and New Hampshire corpus and snapshots; docs/LAW-MOTOR-BUILD.md)"],
     "model_steps": ["bill readers, reach and exclusions (the law package)"]},
    {"id": "lever_statutes", "topic": "statute_link", "jurisdiction": US, "effective_date": None, "end_date": None, "status": "linked",
     "what": "Statutes behind the policy levers (single stair, commercial by right, manufactured housing, shot clocks and others), with effective dates",
     "value": None, "sources": [], "links": ["validation/statute_register.json", "docs/STATUTE-REGISTER.md"],
     "model_steps": ["P1 levers"]},
    {"id": "fees_link", "topic": "fee_link", "jurisdiction": US, "effective_date": None, "end_date": None, "status": "linked",
     "what": "Development, connection and permit fees per home (pooled prior and local fee rows with their schedule dates)",
     "value": None, "sources": [], "links": ["assumptions/fees_pooled.json (E-101)", "validation/pa_fee_sample.json", "validation/fee_survey_rows.json"],
     "model_steps": ["fees in every pro forma"]},
    {"id": "property_tax_link", "topic": "tax_link", "jurisdiction": US, "effective_date": None, "end_date": None, "status": "linked",
     "what": "County effective property-tax rates (ACS taxes over values, pooled)",
     "value": None, "sources": [], "links": ["model/src/localCosts.ts (E-136)"],
     "model_steps": ["rental pro formas (tax above the operating share)"]},
    {"id": "local_adu_rules_pa", "topic": "statute_link", "jurisdiction": PA, "effective_date": None, "end_date": None, "status": "linked",
     "what": "Pennsylvania municipal ADU rules (local implementation tracker)",
     "value": None, "sources": [], "links": ["assumptions/local_implementation/42.json (D-109)"],
     "model_steps": ["ADU scenario current-law share"]},
]

# Terms reviews of sources considered and not used (the review pages were read once, not archived or used as sources).
TERMS_REVIEWS = {
    "freddie_mac": {
        "checked": "2026-10-21",
        "terms_url": "https://www.freddiemac.com/terms", "terms_page_sha256": "4633dc6856ca68dbd519cfbb61383fd9ce07a405b72fd8461c15f096f0e96047",
        "terms_finding": "The terms bar any automated means, including scripts or other programmatic tools, to access, extract, copy or collect content from a Freddie Mac website.",
        "terms_quote": "You may not use any automated means",
        "robots": {"https://guide.freddiemac.com/robots.txt": "disallows every path for all other user agents (sha256 1aedde808de09f1eafa4a777ee1f66ca42d39fa1260083fecf9252053edb716f)",
                   "https://www.freddiemac.com/robots.txt": "allows general paths", "https://sf.freddiemac.com/robots.txt": "allows general paths"},
        "outcome": "not used: the terms bar scripted access, so the conventional 2-4 unit minimum down payment stays not sourced (rule gse_2_4_minimum_down_payment)",
    },
}

# ------------------------------------------------------------------------------- thresholds the model uses, vs the register
MODEL_THRESHOLDS: list[dict] = [
    {"where": "turbo/src/options.ts (fourplex: 4 units, no code step added)", "threshold": "Fair Housing Act accessibility at 4+ units", "rule": "fha_accessibility_covered",
     "model_value": "no accessibility cost (taken as inside the BPS 3-4 unit valuation)", "register_value": "ground-floor units covered in a 4-unit building without elevator",
     "agrees": False, "follow_up": "P6 (economics inputs: accessibility at 4+, triplex and fourplex as separate options)"},
    {"where": "docs/TURBO-T1-RANGES.md P2.1 (IRC to IBC step at 3+ units, non-townhouse); not applied in turbo/src/options.ts", "threshold": "residential code scope", "rule": "pa_residential_code_scope",
     "model_value": "3+ unit non-townhouse buildings under the IBC (stated, not applied)", "register_value": "1-2 family and townhouses up to 3 stories under the residential code; others under the building code",
     "agrees": True, "follow_up": "P6 (apply the step and add the townhouse path)"},
    {"where": "turbo/src/options.ts (no townhouse option)", "threshold": "townhouses up to 3 stories stay under the residential code", "rule": "pa_residential_code_scope",
     "model_value": "no townhouse configuration", "register_value": "townhouses up to 3 stories are residential buildings", "agrees": False, "follow_up": "P6.6 (townhouse path)"},
    {"where": "docs/TURBO-T1-RANGES.md P2.2a (sprinklers zero by default for single-family and duplex)", "threshold": "sprinklers in one- and two-family dwellings", "rule": "pa_irc_sprinkler_excluded",
     "model_value": "not required", "register_value": "excluded from the Pennsylvania UCC since 2011-04-25", "agrees": True, "follow_up": None},
    {"where": "turbo/assumptions/t1_judgment.yaml t1_owner_down_share (0.10, range 0.05-0.20)", "threshold": "minimum down payment, owner-commissioned home", "rule": "fha_minimum_cash_investment",
     "model_value": 0.10, "register_value": 0.035, "agrees": False, "follow_up": "P6.6 (owner-occupant terms: FHA 3.5 percent minimum; conventional minimum not sourced)"},
    {"where": "turbo/src/options.ts and cli/turbo-t1.ts not_in_t1 (one construction spread for every product)", "threshold": "residential 1-4 vs multifamily 5+ financing", "rule": "single_family_vs_multifamily_definition",
     "model_value": "one construction spread for every product", "register_value": "1-4 units single-family housing finance; 5+ multifamily", "agrees": False, "follow_up": "P6.6 (separate residential 1-4 and commercial 5+ terms; construction and permanent loans kept apart)"},
    {"where": "turbo/src/options.ts (fourplex as a rental investor option only)", "threshold": "owner-occupant 2-4 unit purchase with residential financing", "rule": "fha_owner_occupancy",
     "model_value": "no owner-occupant 2-4 path", "register_value": "FHA insures owner-occupied 1-4 unit homes (3.5 percent minimum; 3-4 units must be self-sufficient)", "agrees": False,
     "follow_up": "P6.6 (owner-occupant builder type; P1 item 10 driver)"},
    {"where": "turbo/src/options.ts (units_20p adds t1_elevator_per_unit)", "threshold": "elevator building", "rule": "icc_irc_scope_text",
     "model_value": "elevator cost at 20+ units", "register_value": "not sourced (model-code threshold)", "agrees": None, "follow_up": "P6 (state the elevator rule from an allowed source, or keep as judgment)"},
    {"where": "assumptions/levers/single_stair.yaml ss_share_4_stories (New Hampshire reaches 4 floors)", "threshold": "single stair up to 4 floors in New Hampshire", "rule": "nh_single_stair_4_floors",
     "model_value": "4-story single-stair share reached in NH", "register_value": "residential buildings up to 4 floors (RSA 155-A:2, XII, from 2025-07-15)", "agrees": True, "follow_up": None},
    {"where": "cli/baseline-backtest.ts (baseline back-test)", "threshold": "none", "rule": None,
     "model_value": "reads no code, lending or accessibility rule", "register_value": "n/a", "agrees": True, "follow_up": None},
]

ST_ABBR = {"AL": "01", "AK": "02", "AZ": "04", "AR": "05", "CA": "06", "CO": "08", "CT": "09", "DE": "10", "DC": "11", "FL": "12", "GA": "13", "HI": "15", "ID": "16",
           "IL": "17", "IN": "18", "IA": "19", "KS": "20", "KY": "21", "LA": "22", "ME": "23", "MD": "24", "MA": "25", "MI": "26", "MN": "27", "MS": "28", "MO": "29",
           "MT": "30", "NE": "31", "NV": "32", "NH": "33", "NJ": "34", "NM": "35", "NY": "36", "NC": "37", "ND": "38", "OH": "39", "OK": "40", "OR": "41", "PA": "42",
           "RI": "44", "SC": "45", "SD": "46", "TN": "47", "TX": "48", "UT": "49", "VT": "50", "VA": "51", "WA": "53", "WV": "54", "WI": "55", "WY": "56",
           "AS": "60", "GU": "66", "MP": "69", "PR": "72", "VI": "78"}


def _file(sid: str) -> Path:
    files = [p for p in (RAW / sid).iterdir() if p.is_file()]
    if len(files) != 1:
        raise SystemExit(f"{sid}: expected one fetched file under {RAW / sid}, found {len(files)} (run fetch)")
    return files[0]


def _text(sid: str) -> str:
    f = _file(sid)
    raw = f.read_bytes()
    if raw[:4] == b"%PDF":
        from pypdf import PdfReader
        t = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(raw)).pages)
    else:
        s = raw.decode("utf-8", errors="replace")
        s = re.sub(r"<script.*?</script>|<style.*?</style>", "", s, flags=re.S)
        t = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"\s+", " ", t)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("’", "'").replace("“", '"').replace("”", '"')).strip().lower()


def _fhfa(year: int) -> list[tuple[str, list[int]]]:
    f = _file(f"fhfa_cll_{year}")
    raw = f.read_bytes()
    rows: list[list[str]] = []
    if raw[:2] == b"PK":
        import openpyxl
        ws = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True).worksheets[0]
        rows = [["" if c is None else str(c) for c in r] for r in ws.iter_rows(values_only=True)]
    else:
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig", errors="replace"))))
    hi = next(i for i, r in enumerate(rows) if r and any("FIPS" in str(c) for c in r))
    head = [re.sub(r"[\s_-]+", " ", str(c)).lower() for c in rows[hi]]
    col = lambda name: next(i for i, h in enumerate(head) if name in h)  # noqa: E731
    cs, cc = col("fips state"), col("fips county")
    cu = [col(f"{w} unit") for w in ("one", "two", "three", "four")]
    out = []
    for r in rows[hi + 1:]:
        if len(r) <= max(cu) or not str(r[cs]).strip():
            continue
        try:
            geoid = f"{int(float(r[cs])):02d}{int(float(r[cc])):03d}"
            lim = [int(float(str(r[i]).replace(",", "").replace("$", ""))) for i in cu]
        except ValueError:
            continue
        out.append((geoid, lim))
    return out


def _fha(year: int) -> list[tuple[str, list[int]]]:
    out = []
    for line in _file(f"hud_fha_limits_{year}").read_text(errors="replace").splitlines():
        if len(line) < 106 or line[65] not in "SH" or line[60:65].strip() != "203B":
            continue
        st, cty = line[101:103], line[103:106]
        if st not in ST_ABBR or not cty.strip().isdigit():
            continue
        out.append((ST_ABBR[st] + cty, [int(line[73:80]), int(line[80:87]), int(line[87:94]), int(line[94:101])]))
    return out


def _compact(rows: list[tuple[str, list[int]]], year: int, src: str) -> dict:
    """One year's county table: the baseline (most common limits), the counties above it, and the county codes in the
    file (as the codes absent from the union of all years' codes, so the lookup can refuse an unknown code)."""
    if len({g for g, _ in rows}) != len(rows):
        raise SystemExit(f"{src}: duplicate county codes")
    base = Counter(tuple(l) for _, l in rows).most_common(1)[0][0]
    above = {g: l for g, l in sorted(rows) if l[0] > base[0]}
    return {"year": year, "source": src, "counties": len(rows), "baseline": list(base), "above_baseline": above, "_codes": sorted(g for g, _ in rows)}


def _with_codes(tables: list[dict]) -> dict:
    union = sorted({g for t in tables for g in t["_codes"]})
    for t in tables:
        have = set(t.pop("_codes"))
        t["codes_absent"] = [g for g in union if g not in have]
    return {"county_codes": union, "tables": tables}


# Change watching (spec P3): when each source is re-pulled and diffed (python -m pipeline.rules_register fetch, then build).
REVIEW = {"pa_dli": "quarterly, and on each triennial UCC rulemaking", "pa_act45": "after each Pennsylvania session (annually)",
          "nh_rsa": "annually after the New Hampshire session (laws take effect July 1)", "cfr": "annually (CFR title 24 is revised as of April 1)",
          "usc": "annually (each new U.S. Code edition)", "hud_ml": "annually in December (next year's FHA limits); on each Handbook 4000.1 update",
          "hud_handbook": "on each Handbook 4000.1 update (Mortgagee Letters)", "hud_fha_limits": "annually in December (the next calendar year's file)",
          "fhfa_cll": "annually in late November (the next calendar year's file)"}


def _review(sid: str) -> str:
    for k, v in REVIEW.items():
        if sid.startswith(k) or sid.replace("cfr_24", "cfr").startswith(k) or sid.replace("usc_12", "usc").startswith(k):
            return v
    return "annually"


def build() -> dict:
    from pipeline.rules_register import SOURCES
    shard = json.loads(ARCHIVE_SHARD.read_text())["releases"]
    srcs = {}
    for sid, s in SOURCES.items():
        if not (RAW / sid).exists():
            continue
        f = _file(sid)
        sha = hashlib.sha256(f.read_bytes()).hexdigest()
        arch = next((r for r in shard if r["sha256"] == sha), None)
        if not arch:
            raise SystemExit(f"{sid}: fetched file not in the release archive (validation/release_archive/rules_register.json)")
        srcs[sid] = {"url": s["url"], "publisher": s["publisher"], "title": s["title"], "retrieved": arch["download_date"], "sha256": sha, "bytes": f.stat().st_size,
                     "archive": {"manifest": "validation/release_archive/rules_register.json", "path": arch["archive_path"]}, "review": _review(sid)}
    texts: dict[str, str] = {}
    rules = []
    for r in RULES:
        r = json.loads(json.dumps(r))
        for c in r["sources"]:
            sid = c["source"]
            if sid not in srcs:
                raise SystemExit(f"{r['id']}: source {sid} not fetched")
            texts.setdefault(sid, _norm(_text(sid)))
            if _norm(c["anchor"]) not in texts[sid]:
                raise SystemExit(f"{r['id']}: anchor not found in {sid}: {c['anchor']!r}")
            c.update({"url": srcs[sid]["url"], "retrieved": srcs[sid]["retrieved"], "sha256": srcs[sid]["sha256"], "archive_path": srcs[sid]["archive"]["path"], "anchor_verified": True})
        rules.append(r)
    limits = {"fhfa": _with_codes([_compact(_fhfa(y), y, f"fhfa_cll_{y}") for y in range(2015, 2027) if f"fhfa_cll_{y}" in srcs]),
              "fha": _with_codes([_compact(_fha(y), y, f"hud_fha_limits_{y}") for y in (2024, 2025, 2026) if f"hud_fha_limits_{y}" in srcs])}
    used = {c["source"] for r in rules for c in r["sources"]} | {t["source"] for p in limits.values() for t in p["tables"]}
    fetched_not_cited = sorted(k for k in srcs if k not in used)
    srcs = {k: v for k, v in srcs.items() if k in used}
    return {
        "decision": "D-248", "phase": "P3 dated rules register (docs/MODEL-V2-SPEC.md §P3; docs/P3-RULES-REGISTER.md)",
        "built_by": "uv run --frozen python -m pipeline.rules_register fetch && uv run --frozen python -m pipeline.rules_register build",
        "lookup": "turbo/src/rules.ts rulesInForce(register, {jurisdiction, date}) and loanLimit(register, {program, geoid, year, units})",
        "statuses": {"sourced": "every anchor phrase verified in the cited official text", "partly sourced": "the date or the scope is sourced; the part named in value is not",
                     "not sourced": "no allowed source; listed, nothing substituted", "linked": "kept in another register or package, linked here"},
        "excluded_sources": ["Fannie Mae (terms bar AI use)", "Freddie Mac (terms bar automated access; reviewed 2026-10-21, see terms_reviews)", "ICC code text (copyrighted model codes)",
                             "Pennsylvania Code and Bulletin site (held limited by the law corpus review)"],
        "terms_reviews": TERMS_REVIEWS,
        "rules": rules, "not_sourced": [r["id"] for r in rules if r["status"] == "not sourced"],
        "model_thresholds": MODEL_THRESHOLDS,
        "loan_limits": limits, "sources": srcs,
        "fetched_not_cited": {k: "fetched and archived, not cited by any rule (the FHFA 2014 file is .xls, which no permitted parser reads)" for k in fetched_not_cited},
    }


def check(reg: dict) -> list[str]:
    """Structural checks on a register (run by the tests on the committed file, without the fetched files)."""
    errs = []
    ids = [r["id"] for r in reg["rules"]]
    if len(ids) != len(set(ids)):
        errs.append("duplicate rule ids")
    for r in reg["rules"]:
        for k in ("what", "jurisdiction", "status", "model_steps"):
            if not r.get(k):
                errs.append(f"{r['id']}: no {k}")
        if r["status"] in ("sourced", "partly sourced"):
            if not r["sources"]:
                errs.append(f"{r['id']}: {r['status']} without a source")
            for c in r["sources"]:
                if len(c["anchor"].split()) > 14:
                    errs.append(f"{r['id']}: anchor longer than 14 words")
                for k in ("url", "section", "retrieved", "sha256", "archive_path"):
                    if not c.get(k):
                        errs.append(f"{r['id']}: citation without {k}")
            if not (r.get("effective_date") or r.get("known_in_force_on")):
                errs.append(f"{r['id']}: sourced rule with no date")
        if r["status"] == "not sourced" and r["id"] not in reg["not_sourced"]:
            errs.append(f"{r['id']}: not sourced but not listed")
    for t in reg["model_thresholds"]:
        if t["rule"] and t["rule"] not in ids:
            errs.append(f"model threshold {t['threshold']}: unknown rule {t['rule']}")
        if t["agrees"] is False and not t["follow_up"]:
            errs.append(f"model threshold {t['threshold']}: differs with no follow-up")
    return errs


def main(cmd: str) -> int:
    if cmd == "build":
        reg = build()
        errs = check(reg)
        if errs:
            print("\n".join(errs), file=sys.stderr)
            return 1
        OUT.write_text(json.dumps(reg, indent=1, ensure_ascii=False) + "\n")
        print(f"{OUT.relative_to(ROOT)}: {len(reg['rules'])} rules ({sum(r['status'] == 'sourced' for r in reg['rules'])} sourced, "
              f"{sum(r['status'] == 'partly sourced' for r in reg['rules'])} partly, {len(reg['not_sourced'])} not sourced, "
              f"{sum(r['status'] == 'linked' for r in reg['rules'])} linked); loan limits fhfa {[x['year'] for x in reg['loan_limits']['fhfa']['tables']]}, fha {[x['year'] for x in reg['loan_limits']['fha']['tables']]}")
        return 0
    errs = check(json.loads(OUT.read_text()))
    print("\n".join(errs) or "rules register: ok")
    return 1 if errs else 0
