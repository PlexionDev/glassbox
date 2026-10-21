"""P3 dated rules register (docs/MODEL-V2-SPEC.md §P3; D-248): fetch the official sources and build the register.

What:   Every building-code, lending, accessibility and annual loan-limit rule the model relies on, with what it is,
        its jurisdiction, effective and end dates, an official source citation (URL, section, retrieved date, release
        archive entry) and the model step it controls; plus the county loan-limit tables (FHFA conforming limits by
        year, HUD FHA forward limits by year) the lending rules need. Rules with no allowed source are entered as
        "not sourced" and listed; no other source is substituted.
        `fetch`  downloads each source through pipeline.http (terms basis and robots checked by pipeline/source_access.py;
                 every file kept by the release archive under data/archive/rules_register/ and recorded in
                 validation/release_archive_manifest.json) into data/raw/rules_register/ (git-ignored).
        `build`  reads the fetched files, checks that every rule's anchor phrase occurs in its cited source text, and
                 writes validation/rules_register.json (rules, sources, county loan limits in compact form).
Rules:  official, keyless, as published: GovInfo (CFR annual editions, U.S. Code), HUD, FHFA, Pennsylvania Department of
        Labor & Industry, the Pennsylvania General Assembly and the New Hampshire General Court. Fannie Mae materials are
        excluded (their terms bar AI use); Freddie Mac is not used (not reviewed, so not quoted); ICC code text is not
        fetched (copyrighted model codes), so code scope comes from the state statutes that adopt them.
Usage:  uv run --frozen python -m pipeline.rules_register fetch | build | check
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw/rules_register"
OUT = ROOT / "validation/rules_register.json"
NH_DELAY_S = 11  # gc.nh.gov: one request per 11 seconds, as the law corpus review of that host

GI = "https://www.govinfo.gov/content/pkg"
FHFA = "https://www.fhfa.gov/document/d/cll"
SOURCES: dict[str, dict] = {
    "pa_dli_ucc_home": {"url": "https://www.pa.gov/agencies/dli/programs-services/labor-management-relations/bureau-of-occupational-and-industrial-safety/uniform-construction-code-home",
                        "publisher": "Pennsylvania Department of Labor & Industry", "title": "Uniform Construction Code (program page)", "kind": "html"},
    "pa_dli_ucc_regs": {"url": "https://www.pa.gov/agencies/dli/resources/compliance-laws-and-regulations/labor-management-relations/bois/ucc-regulations-and-statutes",
                        "publisher": "Pennsylvania Department of Labor & Industry", "title": "UCC Regulations & Statutes", "kind": "html"},
    "pa_act45": {"url": "https://www.palegis.us/statutes/unconsolidated/law-information/view-statute?txtType=PDF&SessYr=1999&ActNum=0045.&SessInd=0",
                 "publisher": "Pennsylvania General Assembly", "title": "Pennsylvania Construction Code Act (Act 45 of 1999, P.L.491), as amended", "kind": "pdf"},
    "nh_rsa_155a_1": {"url": "https://gc.nh.gov/rsa/html/XII/155-A/155-A-1.htm", "publisher": "New Hampshire General Court", "title": "RSA 155-A:1 Definitions", "kind": "html"},
    "nh_rsa_155a_2": {"url": "https://gc.nh.gov/rsa/html/XII/155-A/155-A-2.htm", "publisher": "New Hampshire General Court", "title": "RSA 155-A:2 State Building Code", "kind": "html"},
    "cfr_24_100_201": {"url": f"{GI}/CFR-2025-title24-vol1/xml/CFR-2025-title24-vol1-sec100-201.xml", "publisher": "GPO (CFR annual edition, revised as of April 1, 2025)",
                       "title": "24 CFR 100.201 Definitions (Fair Housing Act design and construction)", "kind": "xml"},
    "cfr_24_100_205": {"url": f"{GI}/CFR-2025-title24-vol1/xml/CFR-2025-title24-vol1-sec100-205.xml", "publisher": "GPO (CFR annual edition, revised as of April 1, 2025)",
                       "title": "24 CFR 100.205 Design and construction requirements", "kind": "xml"},
    "cfr_24_203_18": {"url": f"{GI}/CFR-2025-title24-vol2/xml/CFR-2025-title24-vol2-sec203-18.xml", "publisher": "GPO (CFR annual edition, revised as of April 1, 2025)",
                      "title": "24 CFR 203.18 Maximum mortgage amounts (FHA single family)", "kind": "xml"},
    "usc_12_1709": {"url": f"{GI}/USCODE-2023-title12/html/USCODE-2023-title12-chap13-subchapII-sec1709.htm", "publisher": "GPO (United States Code, 2023 edition)",
                    "title": "12 U.S.C. 1709 (National Housing Act sec. 203, mortgage insurance)", "kind": "html"},
    "usc_12_1717": {"url": f"{GI}/USCODE-2023-title12/html/USCODE-2023-title12-chap13-subchapIII-sec1717.htm", "publisher": "GPO (United States Code, 2023 edition)",
                    "title": "12 U.S.C. 1717 (conforming loan limits, 1-4 family residences)", "kind": "html"},
    "usc_12_4502": {"url": f"{GI}/USCODE-2023-title12/html/USCODE-2023-title12-chap46-sec4502.htm", "publisher": "GPO (United States Code, 2023 edition)",
                    "title": "12 U.S.C. 4502 Definitions (single-family and multifamily housing)", "kind": "html"},
    "hud_ml_2025_23": {"url": "https://www.hud.gov/sites/dfiles/hudclips/documents/2025-23hsgml.pdf", "publisher": "HUD, Office of Housing",
                       "title": "Mortgagee Letter 2025-23, 2026 Nationwide Forward Mortgage Loan Limits", "kind": "pdf"},
    "hud_handbook_4000_1": {"url": "https://www.hud.gov/sites/dfiles/OCHCO/documents/4000.1hsgh.pdf", "publisher": "HUD, Office of Housing",
                            "title": "FHA Single Family Housing Policy Handbook 4000.1", "kind": "pdf"},
    **{f"hud_fha_limits_{y}": {"url": f"https://apps.hud.gov/pub/chums/cy{y}-forward-limits.txt", "publisher": "HUD (CHUMS file layouts page)",
                              "title": f"FHA forward mortgage limits by county, CY{y}", "kind": "text"} for y in (2024, 2025, 2026)},
    **{f"fhfa_cll_{y}": {"url": f"{FHFA}/fullcountyloanlimitlist{y}_hera-based_final_flat{'.xlsx' if y in (2022, 2023) else '.csv' if y >= 2024 else ''}",
                         "publisher": "FHFA", "title": f"Conforming loan limits by county, {y}", "kind": "table"} for y in range(2014, 2027)},
}


def _fetch() -> None:
    from pipeline import http
    RAW.mkdir(parents=True, exist_ok=True)
    rec = {}
    last_nh = 0.0
    for sid, s in SOURCES.items():
        if "gc.nh.gov" in s["url"]:
            time.sleep(max(0.0, NH_DELAY_S - (time.time() - last_nh)))
        d = RAW / sid / (Path(s["url"].split("?")[0]).name or "index")
        d.parent.mkdir(parents=True, exist_ok=True)
        try:
            r = http.download(s["url"], d)
            rec[sid] = {"url": s["url"], "file": str(d.relative_to(ROOT)), "sha256": r["sha256"], "bytes": r["bytes"], "retrieved": dt.date.today().isoformat()}
            print(f"{sid}: {r['bytes']} bytes")
        except Exception as e:  # recorded, never substituted
            rec[sid] = {"url": s["url"], "error": str(e)[:300], "retrieved": dt.date.today().isoformat()}
            print(f"{sid}: FAILED {e}", file=sys.stderr)
        if "gc.nh.gov" in s["url"]:
            last_nh = time.time()
    (RAW / "fetch.json").write_text(json.dumps(rec, indent=1) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch", "build", "check"])
    a = ap.parse_args()
    if a.cmd == "fetch":
        _fetch()
        return 0
    from pipeline import rules_build
    return rules_build.main(a.cmd)


if __name__ == "__main__":
    raise SystemExit(main())
