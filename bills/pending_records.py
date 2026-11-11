"""Pending-bill records for Indiana and Kansas (D-372; win plan W7 / N2).

What:   The per-state pending-bill list for the two states with full fiscal and district runs beside Pennsylvania
        (Makefile FISCAL_STATES: 42 18 20; D-353), from official legislative records only.
          fetch  (network) reads, through pipeline/source_access.check() and pipeline.http (project User-Agent, no
                 email header, robots, AI-agent rule, Crawl-delay, release archive): the terms and policy pages
                 checked for each host; Indiana's robots rules (iga.in.gov); Kansas's whole 2025-2026 bill list
                 (the Legislature's documented read-only REST API, anonymous, 30 requests a minute: requests here
                 are 2.5 s apart); each listed bill's status record; and the printed text of each listed bill, kept
                 as numbered lines ('p<page> l<line>: text', lines counted from the top of each page) in
                 bills/sources/. Records go to bills/sources/pending_manifest.json and the status extracts to
                 bills/pending/status/<abbr>.json.
          build  (no network) turns the hand-written readings in bills/pending/rules/<abbr>.yaml and the status
                 extracts into bills/pending/<abbr>.json: each bill's status, chamber, last action and date, the
                 levers it changes (each lever cited by section, page, line and a quote under 15 words found once
                 in the hashed text), whether a definition was written, and the label the app should show.
          check  rebuilds every list in memory and fails if a committed file differs (used by the tests).
Why:    W7 / N2: "a per-state pending-bill list from official legislative records (status, chamber, last action,
        levers changed)". Readings are written by hand (CLAUDE.md section 2); the code only locates quotes and copies
        status fields, so every status and every lever traces to an official record.
Usage:  uv run python -m bills.pending_records fetch | build | check
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
import time
from pathlib import Path

import yaml

from bills.reader import MAX_QUOTE_WORDS, BillText, sha256_text

ROOT = Path(__file__).resolve().parent.parent
PENDING = ROOT / "bills" / "pending"
RULES = PENDING / "rules"
STATUS = PENDING / "status"
SOURCES = ROOT / "bills" / "sources"
MANIFEST = SOURCES / "pending_manifest.json"
RAW = ROOT / "data" / "raw" / "bills" / "pending"  # PDFs and raw API pages: git-ignored; the manifest keeps checksums
BASIS = "D-372 pending-bill records (Paul's W7 / N2 brief, 2026-11-10): terms pages and official legislative records only"
SOURCE = "d372_bills"
API_GAP_S = 2.5  # the Kansas API allows 30 anonymous requests a minute
# The title screen over every measure of the biennium (short and long titles): the candidates read by hand.
# D-372 review (coordinator, 2026-11-10): widened to housing finance, factory-built homes and tenant-screening rules.
TITLE_SCREEN = re.compile(r"zoning|planning|subdivision|building permit|accessory dwelling|lot size|setback|parking|"
                          r"impact fee|by-right|single-family|duplex|townhouse|multifamily|density|land use|"
                          r"concerning housing|housing code|regulatory taking|property rights|affordable housing|"
                          r"manufactured|modular|dwelling|housing tax credit|housing investor|tax credit housing|"
                          r"source of income|housing choice voucher|housing assistance|financial assistance from or through|"
                          r"starter home|homebuild|home builder|residential construction|new housing|housing development|"
                          r"housing trust|land bank|infill|tiny home|mobile home|rural housing|workforce housing", re.I)

KS = "https://www.kslegislature.gov"
STATES = {
    "ks": {
        "fips": "20", "name": "Kansas", "host": "www.kslegislature.gov",
        "terms_pages": [
            f"{KS}/",  # site footer: links only Accessibility, Privacy Policy (to the Kansas.gov portal) and Contact
            f"{KS}/b2025_26/resources/",  # Developer Tools: RSS and REST API
            f"{KS}/b2025_26/api/docs/",  # the API's own documentation: read-only, anonymous use allowed
            "https://portal.kansas.gov/portal-policies/",  # the footer's 'Privacy Policy' target
            "https://portal.kansas.gov/portal-policies/terms-of-use-agreement/",  # the Kansas.gov portal's terms
        ],
        "biennium": "b2025_26",
        # The recorded terms basis every data read depends on (fetch refuses to read data without it, D-372 review).
        "terms_basis": "Coordinator ruling (lead developer, 2026-11-10T23:09Z, D-372): the Legislature publishes its read-only API "
                       "for researchers and downstream tools on its own pages; the portal terms cover the Kansas.gov portal; bill "
                       "text is official legislative text; quotes under 15 words with citation",
        "interim_schedule": f"{KS}/b2025_26/bills/download/?apn=b2025_26/recent_docs/interim_schedule_11052026.pdf",
    },
    "in": {
        "fips": "18", "name": "Indiana", "host": "iga.in.gov",
        "terms_pages": [],  # nothing on iga.in.gov is read: its robots rules are unreadable (an HTML page)
        # coordinator ruling 3 (2026-11-10): the keyed API's terms page, only on a host whose robots the guard can read
        "api_hosts": ["api.iga.in.gov", "docs.api.iga.in.gov"],
    },
}


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _get(url: str) -> bytes:
    """One guarded GET (pipeline.http.fetch_bytes runs source_access.check() first; a refusal raises)."""
    from urllib.parse import urlparse

    from pipeline import bandwidth, source_access
    from pipeline.http import fetch_bytes
    source_access.register_gated([urlparse(url).hostname], BASIS)
    with bandwidth.source(SOURCE):
        body = fetch_bytes(url, timeout=60)
    time.sleep(API_GAP_S)
    return body


def _read(url: str) -> dict:
    row = {"url": url, "accessed_utc": _now()}
    try:
        b = _get(url)
        row |= {"verdict": "read", "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
        row["_body"] = b
    except Exception as e:  # a refusal (AccessRefused) or an HTTP error, e.g. 403: recorded, never worked around
        row |= {"verdict": "refused or error", "reason": f"{type(e).__name__}: {str(e)[:300]}"}
    return row


def robots_verdict(host: str) -> dict:
    """The guard's robots verdict for a host (only robots.txt is fetched)."""
    from pipeline import source_access
    source_access.register_gated([host], BASIS)
    row = {"host": host, "robots_url": f"https://{host}/robots.txt", "checked_utc": _now()}
    try:
        ok = source_access.robots_allows(f"https://{host}/")
        row |= {"verdict": "robots read", "root_allowed": ok}
    except Exception as e:
        row |= {"verdict": "refused", "reason": f"{type(e).__name__}: {str(e)[:300]}"}
    return row


def pdf_lines(pdf: Path) -> str:
    """Numbered lines of a Kansas bill PDF, counted from the top of each page (enrolled bills carry no margin
    numbers, and introduced bills' margin numbers do not survive extraction in order), whitespace collapsed."""
    import pypdf
    out = []
    for i, page in enumerate(pypdf.PdfReader(str(pdf)).pages, start=1):
        rows = [re.sub(r"\s+", " ", r).strip() for r in (page.extract_text() or "").splitlines()]
        rows = [r for r in rows if r and not re.fullmatch(r"\d{1,2}", r)]  # margin line numbers, printed one per row
        out += [f"p{i} l{n}: {r}" for n, r in enumerate(rows, start=1)]
    return "\n".join(out) + "\n"


def status_extract(rec: dict, url: str) -> dict:
    """The fields of one Kansas bill_status record the list uses, copied as published."""
    hist = sorted(rec.get("HISTORY") or [], key=lambda h: (h.get("occurred_datetime") or "", h.get("session_date") or ""), reverse=True)
    return {
        "bill_no": rec["BILLNO"], "name": rec.get("NAME"), "short_title": rec.get("SHORTTITLE"), "long_title": rec.get("LONGTITLE"),
        "status": rec.get("STATUS"), "measure_state": rec.get("measure_state"),
        "original_sponsor": rec.get("ORIGINAL_SPONSOR"), "effective_date": rec.get("EFFECTIVEDATE"),
        "versions": [{"version": v.get("VERSION"), "document": v.get("document")} for v in rec.get("versions") or []],
        "history": [{"session_date": h.get("session_date"), "occurred": h.get("occurred_datetime"), "chamber": h.get("chamber"),
                     "status": h.get("status")} for h in hist],
        "source_url": url,
    }


def previous_hashes(rec: dict, status_file: Path) -> dict[str, str]:
    """URL -> SHA-256 of every read the last fetch recorded for a state (to compare a re-fetch with)."""
    out = {r["url"]: r["sha256"] for r in rec.get("terms_reads", []) if r.get("sha256")}
    out |= {r["url"]: r["sha256"] for r in rec.get("biennium_scan", {}).get("pages", []) if r.get("sha256")}
    out |= {r["url"]: r["sha256"] for r in rec.get("record_reads", {}).values() if r.get("sha256")}
    out |= {t["pdf_url"]: t["pdf_sha256"] for t in rec.get("texts", {}).values()}
    if status_file.exists():
        out |= {b["source_url"]: b["read"]["sha256"] for b in json.loads(status_file.read_text())["bills"].values()}
    return out


def _visible(body: bytes) -> str:
    """A page's visible text: scripts, styles, comments and tags removed, entities decoded, whitespace collapsed."""
    import html
    page = re.sub(r"(?is)<script.*?</script>|<style.*?</style>|<!--.*?-->", " ", body.decode("utf-8", errors="replace"))
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page))).strip()


def _previous_body(sha: str) -> bytes | None:
    """A terms page as last read: the copy fetch keeps (git-ignored), else the release archive's copy of those bytes."""
    p = RAW / "terms" / f"{sha}.html"
    if p.exists():
        return p.read_bytes()
    shard = ROOT / "validation" / "release_archive" / f"{SOURCE}.json"
    if shard.exists():
        for r in json.loads(shard.read_text())["releases"]:
            q = ROOT / "data" / "archive" / r["archive_path"]
            if r["sha256"] == sha and q.exists():
                return q.read_bytes()
    return None


def terms_pages_note(prev: dict[str, str], reads: list[dict], bodies: dict[str, bytes]) -> str:
    """How each terms page read now differs from its last read: by bytes, and by visible text (scripts, styles and tags
    removed); a differing visible text names the changed words (D-372 second review: written by fetch itself)."""
    import difflib
    parts = []
    for r in reads:
        u, old = r["url"], prev.get(r["url"])
        if not old or not r.get("sha256"):
            parts.append(f"{u}: no earlier read to compare")
            continue
        if old == r["sha256"]:
            parts.append(f"{u}: same bytes")
            continue
        before = _previous_body(old)
        if before is None:
            parts.append(f"{u}: bytes differ; the earlier copy is not kept, so the visible text was not compared")
            continue
        a, b = _visible(before).split(), _visible(bodies[u]).split()
        if a == b:
            parts.append(f"{u}: bytes differ, visible text identical")
            continue
        ch = [f"'{' '.join(a[i1:i2])}' to '{' '.join(b[j1:j2])}'" for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes() if op != "equal"]
        parts.append(f"{u}: bytes differ, visible text differs only in " + "; ".join(ch[:5]) + (" (and more)" if len(ch) > 5 else ""))
    return " | ".join(parts)


def fetch(states: list[str]) -> None:
    man = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {"what": "D-372 reads (bills/pending_records.py fetch)", "states": {}}
    for abbr in states:
        st = STATES[abbr]
        rec = man["states"].setdefault(abbr, {})
        prev = previous_hashes(rec, STATUS / f"{abbr}.json")
        now: dict[str, str] = {}
        rec["robots"] = robots_verdict(st["host"])
        rec["terms_reads"] = []
        bodies: dict[str, bytes] = {}
        for u in st["terms_pages"]:
            r = _read(u)
            body = r.pop("_body", None)
            if body is not None:
                bodies[u] = body
                (RAW / "terms").mkdir(parents=True, exist_ok=True)
                (RAW / "terms" / f"{r['sha256']}.html").write_bytes(body)  # kept (git-ignored) for the next comparison
            rec["terms_reads"].append(r)
            if r.get("sha256"):
                now[u] = r["sha256"]
        if st.get("api_hosts"):
            rec["api_robots"] = [robots_verdict(h) for h in st["api_hosts"]]
            for r in rec["api_robots"]:
                print(abbr, r["host"], r["verdict"], r.get("reason", ""), flush=True)
        if abbr == "in":
            print(abbr, rec["robots"]["verdict"], rec["robots"].get("reason", ""), flush=True)
            continue
        # Gate (D-372 review): no data read before the terms pages are read and a recorded terms basis exists.
        if not st.get("terms_basis"):
            raise SystemExit(f"{abbr}: no recorded terms basis; no data is read")
        if rec["robots"]["verdict"] != "robots read" or not st["terms_pages"] or any(r["verdict"] != "read" for r in rec["terms_reads"]):
            raise SystemExit(f"{abbr}: robots or a terms page was not read; no data is read")
        rec["terms_basis"] = st["terms_basis"]
        rules = yaml.safe_load((RULES / f"{abbr}.yaml").read_text())
        # the whole biennium's bill list, to establish what is pending (the API caps a page at 200 rows)
        rows, pages, url = [], [], f"{KS}/api/v1/bill_status/?biennium={st['biennium']}&limit=200&offset=0"
        while url:
            r = _read(url)
            body = r.pop("_body", None)
            pages.append(r)
            if body is None:
                raise SystemExit(f"{url}: {r.get('reason')}")
            now[url] = r["sha256"]
            d = json.loads(body)
            rows += d["results"]
            url = d.get("next")
        tally: dict[str, int] = {}
        for x in rows:
            tally[x.get("measure_state") or "?"] = tally.get(x.get("measure_state") or "?", 0) + 1
        open_rows = sorted(x["BILLNO"] for x in rows if x.get("measure_state") not in ("dead", "enacted"))
        rec["biennium_scan"] = {"biennium": st["biennium"], "pages": pages, "measures": len(rows), "by_measure_state": tally,
                                "not_dead_or_enacted": {b: next(status_extract(x, "")["history"][:1] for x in rows if x["BILLNO"] == b) for b in open_rows}}
        rec["biennium_scan"]["title_screen"] = {
            "pattern": TITLE_SCREEN.pattern,
            "matches": {x["BILLNO"]: x.get("STATUS") for x in sorted(rows, key=lambda x: x["BILLNO"])
                        if TITLE_SCREEN.search(f"{x.get('SHORTTITLE', '')} {x.get('LONGTITLE', '')}")}}
        # open biennia and 2026 interim committees: is any 2027 bill prefiled, is any interim study on housing?
        extra = {}
        for key, u in (("biennia", f"{KS}/api/v1/biennia/"), ("committees", f"{KS}/api/v1/committees/?page_size=500")):
            r = _read(u)
            body = r.pop("_body", None)
            if body is None:
                raise SystemExit(f"{u}: {r.get('reason')}")
            d = json.loads(body)
            if key == "biennia":
                r["summary"] = {"active": d["active"]["biennium"], "archived": [x["biennium"] for x in d.get("archived", [])]}
            else:
                r["summary"] = {"active_special_or_joint": sorted(c["title"] for c in d["results"] if c.get("status") == "Active"
                                                                  and c.get("committee_type") in ("Special", "Joint", "Task Force"))}
            extra[key] = r
            now[u] = r["sha256"]
        # The Legislative Research Department's interim meeting notice (the committees that plan to meet in its window).
        r = _read(st["interim_schedule"])
        body = r.pop("_body", None)
        if body is None:
            raise SystemExit(f"{st['interim_schedule']}: {r.get('reason')}")
        RAW.mkdir(parents=True, exist_ok=True)
        (RAW / "interim_schedule.pdf").write_bytes(body)
        import pypdf
        text = " ".join((pg.extract_text() or "") for pg in pypdf.PdfReader(str(RAW / "interim_schedule.pdf")).pages)
        text = re.sub(r"\s+", " ", text)
        window = re.search(r"This notice covers ,? ?(.+?\d{4}, through .+?\d{4})", text)
        r["summary"] = {"covers": window.group(1) if window else None,
                        "housing_or_zoning_committee_listed": bool(re.search(r"housing|zoning|land use", text, re.I))}
        extra["interim_schedule"] = r
        now[st["interim_schedule"]] = r["sha256"]
        rec["record_reads"] = extra
        RAW.mkdir(parents=True, exist_ok=True)
        (RAW / f"{abbr}_bill_status_{st['biennium']}.json").write_text(json.dumps(rows))
        extracts, texts = {}, {}
        for b in rules["bills"]:
            no = b["bill"].replace(" ", "")
            u = f"{KS}/api/v1/bill_status/{no}/"
            r = _read(u)
            body = r.pop("_body", None)
            if body is None:
                raise SystemExit(f"{u}: {r.get('reason')}")
            d = json.loads(body)
            d = d.get("results", d) if isinstance(d, dict) else d
            d = d[0] if isinstance(d, list) else d
            extracts[b["bill"]] = status_extract(d, u) | {"read": {k: r[k] for k in ("accessed_utc", "bytes", "sha256")}}
            now[u] = r["sha256"]
            doc = next((v["document"] for v in extracts[b["bill"]]["versions"] if v["version"] == b["text_version"]), None)
            if not doc:
                raise SystemExit(f"{b['bill']}: version {b['text_version']!r} not in the status record")
            pu = f"{KS}/{st['biennium']}{doc}"
            r = _read(pu)
            body = r.pop("_body", None)
            if body is None:
                raise SystemExit(f"{pu}: {r.get('reason')}")
            now[pu] = r["sha256"]
            pdf = RAW / f"{no}_{b['text_version_slug']}.pdf"
            pdf.write_bytes(body)
            lines = pdf_lines(pdf)
            keep = b.get("commit_text", True)
            tp = (SOURCES if keep else RAW) / f"KS_{no}_{b['text_version_slug']}.txt"  # a text not committed stays git-ignored
            tp.write_text(lines)
            texts[b["bill"]] = {"pdf_url": pu, "version": b["text_version"], "retrieved": r["accessed_utc"][:10], "pdf_sha256": r["sha256"],
                                "pdf_bytes": r["bytes"], "text_path": str(tp.relative_to(ROOT)) if keep else None, "text_sha256": sha256_text(lines),
                                "extraction": "pypdf extract_text; lines counted from the top of each page as 'p<page> l<line>: text'; "
                                              "bare margin line numbers dropped; whitespace collapsed",
                                **({} if keep else {"not_committed": b["text_note"]})}
            print(abbr, b["bill"], extracts[b["bill"]]["status"], r["sha256"][:12], flush=True)
        rec["texts"] = texts
        # A re-fetch against the last record: each URL read both times, with whether its bytes are the same.
        rec["refetch_check"] = {"checked_utc": _now(), "rows": [
            {"url": u, "previous": prev[u], "now": now[u], "same": prev[u] == now[u]} for u in sorted(set(prev) & set(now))],
            "new": sorted(set(now) - set(prev)), "not_reread": sorted(set(prev) - set(now)),
            "terms_pages_note": terms_pages_note(prev, rec["terms_reads"], bodies)}
        STATUS.mkdir(parents=True, exist_ok=True)
        (STATUS / f"{abbr}.json").write_text(json.dumps({"state": st["name"], "as_of": _now()[:10], "bills": extracts}, indent=1) + "\n")
    MANIFEST.write_text(json.dumps(man, indent=1) + "\n")


# --- build ----------------------------------------------------------------------------------------------------------
def locate(text: BillText, quote: str, where: str) -> dict:
    """Page and line of a quote under 15 words that occurs exactly once in the hashed text."""
    words = len(quote.split())
    if words > MAX_QUOTE_WORDS:
        raise ValueError(f"{where}: quote has {words} words (limit {MAX_QUOTE_WORDS})")
    try:
        return text.cite(quote)
    except ValueError as e:
        raise ValueError(f"{where}: {e}") from None


def build_state(abbr: str) -> dict:
    rules = yaml.safe_load((RULES / f"{abbr}.yaml").read_text())
    man = json.loads(MANIFEST.read_text())["states"][abbr]
    status = json.loads((STATUS / f"{abbr}.json").read_text()) if (STATUS / f"{abbr}.json").exists() else {"bills": {}, "as_of": None}
    out = {
        "schema_version": 1, "state": rules["state"], "state_fips": rules["state_fips"], "as_of": rules["as_of"],
        "records": rules["records"], "pending_summary": rules["pending_summary"], "app_label": rules["app_label"],
        "access": {"robots": man["robots"], "terms_checked": [{k: r.get(k) for k in ("url", "accessed_utc", "verdict", "sha256", "reason") if r.get(k)}
                                                               for r in man.get("terms_reads", [])],
                   "terms_reading": rules["terms_reading"]},
        **({"api_access": {"robots": man["api_robots"], "reading": rules["api_reading"]}} if man.get("api_robots") else {}),
        "bills": [],
    }
    if "biennium_scan" in man:
        s = man["biennium_scan"]
        out["access"]["biennium_scan"] = {"biennium": s["biennium"], "measures": s["measures"], "by_measure_state": s["by_measure_state"],
                                          "not_dead_or_enacted": s["not_dead_or_enacted"], "title_screen": s["title_screen"],
                                          "record_reads": {k: {f: r.get(f) for f in ("url", "accessed_utc", "sha256", "summary")}
                                                           for k, r in man.get("record_reads", {}).items()},
                                          "reading": rules["scan_reading"]}
    for b in rules.get("bills", []):
        st = status["bills"][b["bill"]]
        txt_rec = man["texts"][b["bill"]]
        text = None
        if txt_rec["text_path"]:
            text_body = (ROOT / txt_rec["text_path"]).read_text()
            if sha256_text(text_body) != txt_rec["text_sha256"]:
                raise ValueError(f"{txt_rec['text_path']}: SHA-256 differs from the manifest; rerun fetch")
            text = BillText(text_body)
        last = st["history"][0]
        levers = []
        for lv in b["levers"]:
            row = {k: lv[k] for k in ("library_lever", "app_lever", "model_status", "section", "reading") if k in lv}
            where = f"{abbr}:{b['bill']}:{lv.get('library_lever') or lv.get('app_lever')}"
            if text is not None:
                row["citation"] = locate(text, lv["quote"], where)
            else:  # printed text not committed: the quote is located in the official long title of the status record
                n = (st.get("long_title") or "").count(lv["quote"])
                if n != 1 or len(lv["quote"].split()) > MAX_QUOTE_WORDS:
                    raise ValueError(f"{where}: quote found {n} times in the long title (must be once, under 15 words)")
                row["citation"] = {"source": "bill status record, long title", "quote": lv["quote"]}
            levers.append(row)
        out["bills"].append({
            "bill": b["bill"], "title": st["short_title"], "session": b["session"], "chamber": b["chamber"],
            "prime_sponsor": ", ".join(st["original_sponsor"] or []),
            "status": {"label": st["status"], "measure_state": st["measure_state"], "pending": b["pending"],
                       "last_action": last["status"], "last_action_date": last["session_date"], "last_action_recorded": last["occurred"],
                       "last_action_chamber": last["chamber"],
                       "source_url": st["source_url"], "as_of": status["as_of"]},
            "text": {k: txt_rec[k] for k in ("version", "pdf_url", "retrieved", "pdf_sha256", "text_path", "text_sha256", "not_committed") if k in txt_rec},
            "levers": levers, "lever_reading": b["lever_reading"],
            "definition": b["definition"], "app_label": b["app_label"],
        })
    return out


def write(abbr: str, d: dict) -> Path:
    p = PENDING / f"{abbr}.json"
    p.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")
    return p


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["fetch", "build", "check"])
    ap.add_argument("--state", action="append", choices=sorted(STATES))
    a = ap.parse_args(argv)
    states = a.state or sorted(STATES)
    if a.cmd == "fetch":
        fetch(states)
        return 0
    bad = []
    for abbr in states:
        d = build_state(abbr)
        if a.cmd == "build":
            print("wrote", write(abbr, d).relative_to(ROOT))
        else:
            p = PENDING / f"{abbr}.json"
            if not p.exists() or json.loads(p.read_text()) != json.loads(json.dumps(d, ensure_ascii=False)):
                bad.append(abbr)
    if bad:
        print("pending lists differ from a rebuild:", ", ".join(bad), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
