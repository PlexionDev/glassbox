"""Fiscal inputs (W8a, D-354): the downloads behind the fiscal calculation (pipeline/fiscal.py).

What:   The sources marked `fiscal_only` in pipeline/sources.yaml, plus the 2022 Economic Census construction file of
        the existing census_econ_census_construction source. Every request goes through pipeline.http.download: the
        terms and robots guard (pipeline/source_access.py, the AI-agent rule and Crawl-delay included), bandwidth
        protection and the release archive with SHA-256. No email address is sent in any header. A refused or missing
        file stops that file and is reported; nothing is substituted, and the fiscal inputs that need it read "not
        available" (pipeline/fiscal_inputs.py).
Why:    Fiscal results use open data only: published tax rates, Census of Governments and school finance tables, ACS
        tables and microdata, Census building permit valuations and the Economic Census. No paid model is used.
State:  national files serve every state; the state-specific files (ACS PUMS by state, the Pennsylvania tax rate pages,
        school millage and common level ratios) are listed per state in STATE_FILES. A state with no entry there gets
        the national files only, and its state-specific inputs read "not available". Indiana has none: the Indiana
        Department of Revenue site's terms allow personal use only and the General Assembly's code site refuses the guard
        (validation/fiscal/in_rates_terms_evidence.json; D-416).
Run:    uv run --frozen python -m pipeline.fiscal_fetch [--state 42] [--only SOURCE_ID]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pipeline import bandwidth, http
from pipeline.fiscal_states import COVERED, USPS, check_not_sealed
from pipeline.source_access import AccessRefused

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
W2 = "https://www2.census.gov"
ACS = f"{W2}/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/"
PUMS = f"{W2}/programs-surveys/acs/data/pums/2024/5-Year/"
PAGOV = "https://www.pa.gov"
BPS_YEARS = (2020, 2021, 2022, 2023, 2024)
INCOME_BASIS_STATES = {"20", "40"}  # states whose income tax has brackets: the county income basis is read for them
# D-460 (fiscal states lane): USPS and the covered states come from pipeline/fiscal_states.py (Montana is sealed and
# left out); every covered state gets the national files and its ACS PUMS pair.

# State-specific files: (source id, url, file name).
STATE_FILES: dict[str, list[tuple[str, str, str]]] = {
    # item 15 after D-396: the Kansas Department of Revenue pages the Kansas rates are read from
    "20": [("fiscal_ks_tax_rates", "https://www.ksrevenue.gov/taxindex.html", "taxindex.html"),
           ("fiscal_ks_tax_rates", "https://www.ksrevenue.gov/bustaxtypessales.html", "bustaxtypessales.html"),
           ("fiscal_ks_tax_rates", "https://www.ksrevenue.gov/perstaxtypesii.html", "perstaxtypesii.html"),
           ("fiscal_ks_tax_rates", "https://www.ksrevenue.gov/forms-perstax.html", "forms-perstax.html"),
           ("fiscal_ks_tax_rates", "https://www.ksrevenue.gov/forms-ii.html", "forms-ii.html"),
           ("fiscal_ks_tax_rates", "https://www.ksrevenue.gov/pdf/ip25.pdf", "ip25.pdf"),
           # D-417: the jurisdiction rate booklet (Publication KS-1700) in effect, and the page that lists it
           ("fiscal_ks_tax_rates", "https://www.ksrevenue.gov/salesratechanges.html", "salesratechanges.html"),
           ("fiscal_ks_tax_rates", "https://www.ksrevenue.gov/pdf/pub17001026.xlsx", "pub17001026.xlsx")],
    # D-416: the New Hampshire statute pages (gc.nh.gov) the transfer tax rate and the taxes New
    # Hampshire levies none of are read from; its Department of Revenue Administration site refuses the guard (D-404)
    "33": [("fiscal_nh_tax_rates", "https://gc.nh.gov/rsa/html/V/78-B/78-B-mrg.htm", "rsa_78-b.htm"),
           ("fiscal_nh_tax_rates", "https://gc.nh.gov/rsa/html/V/77/77-mrg.htm", "rsa_77.htm"),
           ("fiscal_nh_tax_rates", "https://gc.nh.gov/rsa/html/V/77-B/77-B-mrg.htm", "rsa_77-b.htm"),
           ("fiscal_nh_tax_rates", "https://gc.nh.gov/rsa/html/NHTOC/NHTOC-V.htm", "nhtoc_v.htm")],
    # D-416: the Oklahoma Tax Commission pages the Oklahoma rates are read from
    "40": [("fiscal_ok_tax_rates", "https://oklahoma.gov/tax/businesses/sales-use-tax.html", "sales-use-tax.html"),
           ("fiscal_ok_tax_rates", "https://oklahoma.gov/tax/individuals/pay-taxes.html", "pay-taxes.html"),
           ("fiscal_ok_tax_rates", "https://oklahoma.gov/content/dam/ok/en/tax/documents/forms/individuals/current/511-Pkt.pdf", "511-Pkt.pdf"),
           # D-417: the Tax Commission's current city and county sales tax rate table
           ("fiscal_ok_tax_rates", "https://oklahoma.gov/content/dam/ok/en/tax/documents/resources/publications/businesses/csv-excel-rates/Currentcsv.csv", "Currentcsv.csv")],
    "42": [
        ("fiscal_pa_tax_rates", f"{PAGOV}/agencies/revenue/resources/tax-rates", "tax_rates.html"),
        ("fiscal_pa_tax_rates", f"{PAGOV}/agencies/revenue/resources/tax-types-and-information/realty-transfer-tax/new-home-construction",
         "rtt_new_home_construction.html"),
        ("fiscal_pa_school_millage", f"{PAGOV}/content/dam/copapwp-pagov/en/education/documents/schools/grants-and-funding/school-finances/"
         "financial-data-elements/real-estate-tax-rates/finances%20retaxrates%202025-2026.xlsx", "retaxrates_2025_2026.xlsx"),
        ("fiscal_pa_clr", f"{PAGOV}/content/dam/copapwp-pagov/en/revenue/documents/taxtypes/rtt/documents/clr_factor_current.pdf",
         "clr_factor_current.pdf"),
    ],
}


def planned(state: str) -> list[tuple[str, str, str]]:
    """(source id, url, file name) for every file the fiscal inputs of `state` read."""
    out = [("fiscal_cog_finance_2022", f"{W2}/programs-surveys/gov-finances/tables/2022/2022_Individual_Unit_File.zip",
            "2022_Individual_Unit_File.zip"),
           ("fiscal_school_finance_2023", f"{W2}/programs-surveys/school-finances/tables/2023/secondary-education-finance/elsec23.txt",
            "elsec23.txt"),
           ("fiscal_cbp_jobs", f"{W2}/programs-surveys/cbp/datasets/2023/cbp23co.zip", "cbp23co.zip"),
           ("census_econ_census_construction", f"{W2}/programs-surveys/economic-census/data/2022/sector23/EC2223BASIC.zip", "EC2223BASIC.zip")]
    out += [("fiscal_acs5_values", f"{ACS}acsdt5y2024-{t}.dat", f"acsdt5y2024-{t}.dat") for t in ("b25077", "b25103", "b25107")]
    if state in INCOME_BASIS_STATES or has_brackets(state):  # Kansas income tax brackets (after D-402): median household income and household type
        out += [("fiscal_acs5_values", f"{ACS}acsdt5y2024-{t}.dat", f"acsdt5y2024-{t}.dat") for t in ("b19013", "b11001")]
    out += [("fiscal_bps_valuation", f"{W2}/econ/bps/County/co{y}a.txt", f"co{y}a.txt") for y in BPS_YEARS]
    out += [("fiscal_bps_valuation", f"{W2}/econ/bps/State/st{y}a.txt", f"st{y}a.txt") for y in BPS_YEARS]
    if st := USPS.get(state):
        out += [("fiscal_acs_pums", f"{PUMS}csv_h{st}.zip", f"csv_h{st}.zip"), ("fiscal_acs_pums", f"{PUMS}csv_p{st}.zip", f"csv_p{st}.zip")]
    out += STATE_FILES.get(state, []) or fragment_pages(state)
    return out


def fragment_pages(state: str) -> list[tuple[str, str, str]]:
    """D-460 follow-up: the rate pages listed in pipeline/fiscal_rates.d/<fips>.yaml (source id, url, file name)."""
    import yaml
    p = ROOT / "pipeline" / "fiscal_rates.d" / f"{state}.yaml"
    if not p.is_file():
        return []
    d = yaml.safe_load(p.read_text())
    return [(d["source"]["id"], pg["url"], pg["file"]) for pg in d.get("pages") or []]


def has_brackets(state: str) -> bool:
    import yaml
    p = ROOT / "pipeline" / "fiscal_rates.d" / f"{state}.yaml"
    return p.is_file() and any("brackets" in r for r in ((yaml.safe_load(p.read_text())["rates_entry"].get("rates")) or {}).values())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default="42")
    ap.add_argument("--only", default=None)
    ap.add_argument("--rates-only", action="store_true", help="D-460 follow-up: only the state's tax rate pages")
    ap.add_argument("--pums-only", action="store_true", help="D-460: only the state's ACS PUMS pair (the national files are shared)")
    a = ap.parse_args()
    check_not_sealed(a.state)
    if a.state not in COVERED:
        raise SystemExit(f"state {a.state}: not covered")
    refused = []
    for sid, url, name in planned(a.state):
        if a.pums_only and sid != "fiscal_acs_pums":
            continue
        if a.rates_only and not sid.endswith("_tax_rates"):
            continue
        if a.only and sid != a.only:
            continue
        try:
            with bandwidth.source(sid):
                rec = http.download(url, RAW / sid / name, timeout_s=900)
            print(f"{sid}: {name} {rec['bytes']:,} bytes sha256 {rec['sha256'][:12]}", flush=True)
        except (AccessRefused, RuntimeError, OSError) as e:
            refused.append((sid, name, str(e)))
            print(f"{sid}: {name} NOT FETCHED: {e}", flush=True)
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
