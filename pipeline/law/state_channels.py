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
    "KY": "apps.legislature.ky.gov Legislative Record House and Senate bill lists with titles, then each listed bill's page",
    "SD": "sdlegislature.gov API (the session marked current, its bill list, then each listed bill's action log)",
    "HI": "www.capitol.hawaii.gov reports of all House and Senate bills for the year, with each bill's status line",
    "VT": "legislature.vermont.gov all-bills lists by chamber (title and act number; detailed status disallowed by robots, not read)",
    "WY": "web.wyoleg.gov bill information service for the year (titles, last action and date, chapter)",
}
# Batch 1 (2026-11-27): bill hosts checked through the guard, not the statute hosts
BATCH_RESULTS = {
    "OH": ("refused", "www.legislature.ohio.gov: the guard cannot verify its certificate (tried again 2026-11-27, still 'unable to get local issuer certificate'), so robots and terms were not read"),
    "AR": ("refused", "www.arkleg.state.ar.us: robots disallow ChatGPT agents, so the guard's AI-agent rule refuses every bill path (checked 2026-11-29)"),
    "VA": ("refused", "lis.virginia.gov answers its robots rules with an HTML page, and its document store's robots file answers HTTP 400 (checked 2026-11-29)"),
    "WA": ("refused", "app.leg.wa.gov and wslwebservices.leg.wa.gov, which hold bill status, disallow every path in their robots rules"),
    "MN": ("not established", "www.revisor.mn.gov's bill list names bills only by number and its status search is disallowed by robots; titles need every bill page read; no adapter yet"),
    "CO": ("not established", "leg.colorado.gov: the 2026 session's bills are all final and no 2027 list is published yet; no adapter yet"),
    "UT": ("not established", "le.utah.gov terms reviewed through the guard and recorded (2026-11-29, bills/watch/terms_reviews.json); the 2027 General Session list has no bills yet and the bill status pages read did not carry the session's own actions in their HTML, so no adapter yet"),
    "AK": ("refused", "www.akleg.gov: robots disallow ClaudeBot, Claude-Web and anthropic-ai for every path, so the guard's AI-agent rule refuses it (checked 2026-11-29)"),
    "DE": ("refused", "legis.delaware.gov answers its robots rules with an HTML page, unreadable under the guard (checked 2026-11-29)"),
    "RI": ("refused", "status.rilegislature.gov, the bill status host, disallows the project User-Agent in its robots rules (checked 2026-11-29)"),
    "ME": ("refused", "legislature.maine.gov: the bill status system (LawMakerWeb) is disallowed by robots for the project User-Agent (checked 2026-11-29)"),
    "NE": ("not established", "nebraskalegislature.gov publishes bill lists only through search forms that return one bill or one introduction day at a time; no list of all bills found (checked 2026-11-29); asked first every run, Open States as a labelled gap fill"),
    "ND": ("not established", "ndlegis.gov's 69th Assembly bill index redirects to an http address, which the guard refuses (https only), and the 70th (2027) index is not published yet (HTTP 404, checked 2026-11-29); asked first every run, Open States as a labelled gap fill"),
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


REVIEW_OUT = ROOT / "bills/watch/terms_reviews.json"
REVIEW_HOSTS = [  # (state, bill hosts, home page) for terms reviews before any bill page is read
    ("KY", ["legislature.ky.gov", "apps.legislature.ky.gov"], "https://legislature.ky.gov/"),
    ("UT", ["le.utah.gov"], "https://le.utah.gov/"),
    ("AK", ["www.akleg.gov", "akleg.gov"], "https://www.akleg.gov/"),
    ("DE", ["legis.delaware.gov"], "https://legis.delaware.gov/"),
    ("HI", ["www.capitol.hawaii.gov", "data.capitol.hawaii.gov"], "https://www.capitol.hawaii.gov/"),
    ("ME", ["legislature.maine.gov"], "https://legislature.maine.gov/"),
    ("NE", ["nebraskalegislature.gov"], "https://nebraskalegislature.gov/"),
    ("ND", ["ndlegis.gov", "www.ndlegis.gov"], "https://ndlegis.gov/"),
    ("RI", ["www.rilegislature.gov", "webserver.rilegislature.gov", "status.rilegislature.gov"], "https://www.rilegislature.gov/"),
    ("SD", ["sdlegislature.gov", "mylrc.sdlegislature.gov"], "https://sdlegislature.gov/"),
    ("VT", ["legislature.vermont.gov"], "https://legislature.vermont.gov/"),
    ("WY", ["wyoleg.gov", "www.wyoleg.gov", "web.wyoleg.gov"], "https://wyoleg.gov/"),
]


def review_terms(hosts: list[str], home: str) -> dict:
    """A terms review of a bill host before any bill page is read (coordinator, 2026-11-29): the hosts are registered
    with the guard for this review only (as the law corpus gate does), the guard still checks robots and the AI-agent
    rule for every read, and only the home page and its links labelled terms, disclaimer, legal, copyright or policy
    are read. Each page's visible text is kept by SHA-256 with its sentences on automated use, copying or reuse; the
    registration is removed afterwards whatever the result. Deciding whether the terms allow the watch is a person's
    reading of the recorded sentences, written into pipeline/access_extra.yaml."""
    import html as _html
    import re
    import time
    from urllib.parse import urljoin, urlparse
    from pipeline import source_access
    from pipeline.http import fetch_bytes
    from pipeline.law import access
    from pipeline.law.jurisdictions import TERMS_HIT, TERMS_LINK
    rec: dict = {"hosts": hosts, "home": home, "reviewed_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "pages": []}
    source_access.register_gated(hosts, "terms review only (bills/watch terms review, coordinator 2026-11-29): home page and terms links")
    try:
        try:
            page = fetch_bytes(home, timeout=60).decode("utf-8", "replace")
        except Exception as e:
            rec["home_error"] = f"{type(e).__name__}: {str(e)[:240]}"
            return rec
        links = []
        for m in re.finditer(r'(?is)<a\b[^>]*href="([^"#]+)"[^>]*>(.*?)</a>', page):
            u = urljoin(home, _html.unescape(m.group(1)))
            label = access.visible_text(m.group(2))
            if urlparse(u).scheme == "https" and urlparse(u).hostname in hosts and not u.lower().endswith(".pdf") \
                    and (TERMS_LINK.search(label) or TERMS_LINK.search(urlparse(u).path)) and u not in links:
                links.append(u)
        rec["links_found"] = links
        for u in links[:6]:
            time.sleep(1.0)
            try:
                t = access.visible_text(fetch_bytes(u, timeout=60).decode("utf-8", "replace"))
            except Exception as e:
                rec["pages"].append({"url": u, "error": f"{type(e).__name__}: {str(e)[:200]}"})
                continue
            sents = [x for x in re.split(r"(?<=[.!?])\s+", t) if TERMS_HIT.search(x) and len(x) < 400 and not re.search(r"\(\d{3}\)|\d{3}-\d{4}|@|Contact Us", x)]
            rec["pages"].append({"url": u, "sha256": access.sha256_text(t), "chars": len(t), "sentences": sents[:15]})
    finally:
        source_access.unregister_gated(hosts)
    return rec


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if argv[:1] == ["review"]:
        out = json.loads(REVIEW_OUT.read_text()) if REVIEW_OUT.exists() else {"what": "Terms reviews of bill hosts (pipeline/law/state_channels.py review, D-442)", "reviews": {}}
        only = set(argv[1:])
        for st, hosts, home in REVIEW_HOSTS:
            if only and st not in only:
                continue
            out["reviews"][st] = review_terms(hosts, home)
            r = out["reviews"][st]
            print(st, r.get("home_error") or f"{len(r['links_found'])} links, {len(r['pages'])} pages read")
        REVIEW_OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
        return 0
    d = survey()
    OUT.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")
    for st, r in d["states"].items():
        print(f"{st}: {r['status']}" + (f" ({r.get('reason', '')[:90]})" if r["status"] == "refused" else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
