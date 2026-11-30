"""Bill and member channels by state (D-442): which official channel the bill watch may use in each state, and why not.

What:   survey (network: robots files only) reads, through pipeline/source_access.py, the robots rules of each state
        legislature host whose terms the law corpus already reviewed (pipeline/law/sources.json, generic adapters;
        pipeline/law/jurisdictions.json), and writes bills/watch/state_channels.json: per state, the bills channel
        (built, allowed with no adapter yet, or refused with the reason), the members channel (the Open States people
        repository, CC0, for every state; bills/members.py), and whether terms are recorded. States the law survey
        refused keep that recorded reason and are not asked again (a refusal is final); California and Texas keep the
        results of the 2026-11-26 bulk-channel check. No bill data is read here.
        build (no network) rewrites the file from the last survey's robots rows (kept in the file itself).
Why:    Paul's ruling (2026-11-26): use every state's official channel whose robots and terms allow automated use, and
        log each state's result.
Usage:  uv run python -m pipeline.law.state_channels   (it lives in the law package because it reads the law survey)
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "bills" / "watch" / "state_channels.json"
BUILT = {
    "PA": "palegis.us Bill History data (ZIP of XML) and printed texts",
    "NH": "gc.nh.gov dynamic data files",
    "KS": "kslegislature.gov read-only API",
    "MI": "legislature.mi.gov Bill Summary report (one .xlsx for the session), under its Automated Data Collection Policy",
    "NC": "ncleg.gov all-bills-by-last-action feed (listed on its Web Services page)",
    "MA": "malegislature.gov Public API (document list, then each listed bill's record and history)",
    "WI": "docs.legis.wisconsin.gov Assembly and Senate bill lists, then each listed bill's history page",
    "FL": "flsenate.gov bill list for the 2027 session (one Retry-After of up to 300 s honoured, then 10 s between reads)",
    "OR": "api.oregonlegislature.gov OData service (Measures, then each listed bill's history actions)",
    "IA": "www.legis.iowa.gov all-bills list for the 91st General Assembly, then each listed bill's history",
    "NV": "www.leg.state.nv.us NELIS bill list for the 84th (2027) Session, then each listed bill's overview (history)",
    "LA": "legis.la.gov instrument lists for the session (100 from a starting number), then each listed bill's history",
}
# Batch 1 (2026-11-27): bill hosts checked through the guard, not the statute hosts
BATCH_RESULTS = {
    "OH": ("refused", "www.legislature.ohio.gov: the guard cannot verify its certificate (tried again 2026-11-27, still 'unable to get local issuer certificate'), so robots and terms were not read"),
    "AR": ("refused", "www.arkleg.state.ar.us: robots disallow ChatGPT agents, so the guard's AI-agent rule refuses every bill path (checked 2026-11-29)"),
    "VA": ("refused", "lis.virginia.gov answers its robots rules with an HTML page, and its document store's robots file answers HTTP 400 (checked 2026-11-29)"),
    "WA": ("refused", "app.leg.wa.gov and wslwebservices.leg.wa.gov, which hold bill status, disallow every path in their robots rules"),
    "MN": ("not established", "www.revisor.mn.gov's bill list names bills only by number and its status search is disallowed by robots; titles need every bill page read; no adapter yet"),
    "CO": ("not established", "leg.colorado.gov: the 2026 session's bills are all final and no 2027 list is published yet; no adapter yet"),
    "KY": ("not established", "apps.legislature.ky.gov now forwards to legislature.ky.gov, a host with no recorded terms basis; the guard refuses it until its terms are reviewed (checked 2026-11-29)"),
    "UT": ("not established", "le.utah.gov allows the bill list (robots Crawl-delay 10 s) but has no recorded terms basis; the guard refuses it until its terms are reviewed (checked 2026-11-29)"),
    "AZ": ("refused", "www.azleg.gov asks Crawl-delay 120 s (the guard honours at most 60 s) and apps.azleg.gov disallows every path"),
}
BULK_CHECK = {  # the 2026-11-26 bulk-channel check (docs/DATA_PROVENANCE.md, "Bill watch"); final, not asked again
    "CA": "downloads.leginfo.legislature.ca.gov has no terms page and leginfo.legislature.ca.gov refuses its robots file (HTTP 403): terms not established",
    "TX": "ftp.legis.state.tx.us gives no https answer the guard accepts",
    "IN": "iga.in.gov robots rules are an HTML page; its API needs a key",
    "OK": "www.oklegislature.gov certificate not verifiable by the guard; no terms basis recorded",
}


def survey() -> dict:
    from pipeline import source_access
    J = json.loads((ROOT / "pipeline/law/jurisdictions.json").read_text())["jurisdictions"]
    S = {s["id"]: s for s in json.loads((ROOT / "pipeline/law/sources.json").read_text())["sources"]}
    rows = {}
    for j in J:
        st, row = j["abbr"], {"name": j["name"]}
        row["members_channel"] = "Open States people repository (CC0 1.0), bills/members.py"
        src = S.get(j.get("source") or "")
        if st in BUILT:
            row |= {"bills_channel": BUILT[st], "status": "built", "terms_recorded": True}
        elif st == "NM":
            # a DNS failure is not a refusal (coordinator, 2026-11-29): each survey asks New Mexico's own site again
            try:
                ok = source_access.robots_allows("https://www.nmlegis.gov/")
                row |= {"bills_channel": None, "status": "allowed, no adapter yet" if ok else "refused",
                        "reason": "www.nmlegis.gov answered; Open States fills the gap until an adapter is built" if ok else "www.nmlegis.gov robots disallow the project User-Agent",
                        "robots_checked": dt.date.today().isoformat(), "terms_recorded": False}
            except Exception as e:
                row |= {"bills_channel": None, "status": "not established", "terms_recorded": False,
                        "reason": f"www.nmlegis.gov did not answer ({type(e).__name__}); not a refusal, asked again each survey; Open States fills the gap meanwhile",
                        "robots_checked": dt.date.today().isoformat()}
        elif st in BATCH_RESULTS:
            status, why = BATCH_RESULTS[st]
            row |= {"bills_channel": None, "status": status, "reason": why, "terms_recorded": st in ("MN", "CO")}
        elif st in BULK_CHECK:
            row |= {"bills_channel": None, "status": "refused", "reason": BULK_CHECK[st], "terms_recorded": False}
        elif j["adapter"] == "limited":
            why = j["limited"]["reason"]
            # a refusal of the legislature host (robots, certificate, AI-agent rule, HTTP 403, terms) is final; a reason
            # about the statute text only (published by script, by a vendor, no stable address) says nothing of bills
            host_refused = any(k in why for k in ("robots", "TLS", "certificate", "AI-agent", "403", "terms unclear", "access refused"))
            row |= {"bills_channel": None, "status": "refused" if host_refused else "not established",
                    "reason": why if host_refused else f"the law survey's reason concerns statute text only ({why[:160]}); the bills host is not yet surveyed",
                    "reason_checked": j["limited"].get("evidence"), "terms_recorded": False}
        elif src:
            host = src["hosts"][0]
            try:
                ok = source_access.robots_allows(f"https://{host}/")
                verdict = "robots read" + ("" if ok else "; root disallowed for the project User-Agent")
            except Exception as e:  # RobotsUnavailable (network or certificate) is not final; the next survey asks again
                ok, verdict = False, f"refused: {type(e).__name__}: {str(e)[:200]}"
            row |= {"host": host, "robots": verdict, "robots_checked": dt.date.today().isoformat(),
                    "terms": {"url": src.get("terms_url"), "checked": src.get("terms_checked"), "summary": src.get("terms_summary")},
                    "terms_recorded": bool(src.get("terms_checked")),
                    "bills_channel": None,
                    "status": "allowed, no adapter yet" if ok else "refused",
                    **({} if ok else {"reason": verdict})}
        else:
            row |= {"bills_channel": None, "status": "not surveyed", "terms_recorded": False}
        rows[st] = row
    return {"schema_version": 1, "what": "Bill and member channels by state (pipeline/law/state_channels.py, D-442)",
            "surveyed": dt.date.today().isoformat(), "states": rows}


def main(argv: list[str] | None = None) -> int:
    d = survey()
    OUT.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")
    for st, r in d["states"].items():
        print(f"{st}: {r['status']}" + (f" ({r.get('reason', '')[:90]})" if r["status"] == "refused" else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
