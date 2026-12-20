"""State housing law ledgers: the enacted laws already in the current-law path (D-439; checklist N1; E-198).

What:   For Pennsylvania, New Hampshire and Kansas, every enacted housing law that changes a lever the model has, with its
        citation, effective date, the levers it changes and the official source, and how the model treats it:
          applied       the law took effect on or after 1 January of the last permit year (2025) and its lever is one the
                        model runs, so the current-law path carries it through that lever's scenario flag, from its
                        effective date (model/src/lawLedger.ts, cli/run.ts);
          in_history    in force before that, so the permit history the path is fitted to already carries it;
          not_modelled  a lever the model does not run, or a reading the model cannot express; the reason says why.
        Pending bills are never ledger laws (build refuses one).
          fetch  (network) reads, through pipeline/source_access.check() and pipeline.http (project User-Agent, no email
                 header, robots, AI-agent rule, Crawl-delay, release archive): Pennsylvania's act lists for every act
                 year of the screen window (palegis.us) and the printed text of each act whose name passes the title
                 screen; New Hampshire's Title LXIV chapter 674 and RSA 155-A:2 (gc.nh.gov), the 2026 chaptered list
                 and the status page of each listed housing bill. A refusal (robots, 403) is recorded and final.
                 Kansas reads nothing new: its enrolled texts and status records were read through the same guard
                 for the pending-bill list (bills/pending_records.py, D-372) and are reused from bills/sources/.
                 Texts are kept as numbered lines ('p<page> l<line>: text') in bills/sources/ (PA act PDFs: lines
                 counted from the top of each page; NH RSA sections: one line per paragraph, page 1).
          build  (no network) turns the hand-written readings in bills/ledger/rules/<abbr>.yaml into
                 bills/ledger/<abbr>.json: each law's citation and quotes (under 15 words, found once in the hashed
                 text, with page and line), effective date, levers, treatment and, for an applied law, the CLI flag
                 that runs its lever; plus the screen's record (which acts or sections were read and why).
          check  rebuilds every ledger in memory and fails if a committed file differs (used by the tests).
Why:    N1: the current-law path should carry enacted law, so that a bill's effect is the future with the bill minus
        the future without it, with the same laws in both. Readings are written by hand (CLAUDE.md section 2); the
        code only locates quotes and copies record fields.
Usage:  uv run python -m bills.law_ledger fetch [--states pa,nh] | build | check
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import re
import sys
import time
from pathlib import Path

import yaml

from bills.reader import MAX_QUOTE_WORDS, BillText, sha256_text

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "bills" / "ledger"
RULES = LEDGER / "rules"
SOURCES = ROOT / "bills" / "sources"
MANIFEST = SOURCES / "ledger_manifest.json"
RAW = ROOT / "data" / "raw" / "bills" / "ledger"  # PDFs and raw pages: git-ignored; the manifest keeps checksums
BASIS = "D-439 law ledger (Paul's model version 6 brief, N1, 2026-11-26): official legislative and statute records only"
SOURCE = "d439_ledger"
GAP_S = 1.0  # extra pause between requests (the guard also applies each host's Crawl-delay: gc.nh.gov asks 11 s)

# E-198 as amended before any run (the ramp rule): the path's start level is the mean of the last three permit years
# (start_level_years in assumptions/baseline.yaml), so a law adds only the part of its own path those years do not
# show (model/src/lawLedger.ts remainingLine). A law in force since 2019 or earlier is fully ramped through the start
# years (its lever path has five years), so the rule adds exactly nothing: in_history, no run needed.
LAST_PERMIT_YEAR = 2025
START_YEARS = (2023, 2024, 2025)
IN_HISTORY_THROUGH = START_YEARS[0] - 4  # 2019
APPLIED_FROM = f"{IN_HISTORY_THROUGH + 1}-01-01"
TREATMENTS = ("applied", "in_history", "not_modelled")
# Lever flags an applied law may name (cli/run.ts options; each runs one existing lever, model/src/lawLedger.ts LAW_LEVERS).
LEVER_FLAGS = {"lot-size-cap": "lot_size_cap", "approval-clock": "approval_clock", "single-stair": "single_stair",
               "commercial-by-right": "commercial_by_right"}
# The contest's five benchmark levers: the statewide-reform register holds one row per state and lever (D-439).
BENCHMARKS = ("adu", "missing_middle", "tod", "parking", "fees")
REGISTER_STATUS = ("state_law", "partial_state_law", "none_in_screen", "not_checked")
FEDERAL = [
    {"id": "US-PL119-101-2026", "law": "21st Century ROAD to Housing Act, Sec. 301 (Pub. L. 119-101, 2026-07-11)", "levers": ["manufactured_housing"], "treatment": "not_modelled",
     "reason": "Manufactured homes are outside the building-permit measure (they are shipments and placements), so the path does not carry them; the manufactured housing lever (road301) reports them as their own line."},
    {"id": "US-PL119-21-2025", "law": "Housing credit ceiling raised 12% from 2026 (Pub. L. 119-21 sec. 70422)", "levers": ["housing_tax_credit"], "treatment": "not_modelled",
     "reason": "The housing tax credit line is built but not adopted (limit 34)."},
]

PA = "https://www.palegis.us"
PA_YEARS = list(range(2015, 2027))  # the screen window: every act year from 2015 (the 15-year fit window's span) to 2026
# Title screen over every act name of the window (the names are the Legislative Reference Bureau's short titles).
PA_SCREEN = re.compile(r"MUNICIPALITIES PLANNING CODE|CONSTRUCTION CODE|ZONING|HOUSING|DWELLING|MANUFACTURED|MOBILE HOME|"
                       r"IMPACT FEE|PARKING|SUBDIVISION|LAND BANK|BLIGHT|RESIDENTIAL|BUILDING PERMIT|HOME RULE|"
                       r"LOCAL ECONOMIC REVITALIZATION|LERTA|KEYSTONE OPPORTUNITY|TAX CREDIT|REDEVELOPMENT|CONVERSION|"
                       r"MUNICIPALITIES \(53 PA\.C\.S\.\)|SEWAGE FACILITIES|PLANNING|FISCAL CODE - OMNIBUS|TAX REFORM CODE OF 1971 - OMNIBUS|"
                       r"ADMINISTRATIVE CODE OF 1929 - OMNIBUS|LOCAL TAX ENABLING ACT - OMNIBUS", re.I)
NH = "https://gc.nh.gov"
NH_PAGES = {
    "rsa_674": f"{NH}/rsa/html/LXIV/674/674-mrg.htm",  # chapter 674, every section with its source note
    "rsa_155a_2": f"{NH}/rsa/html/XII/155-A/155-A-2.htm",  # state building code: the single-stair paragraph
    "chaptered_2026": f"{NH}/bill_status/misc/chaptered_final_version.aspx",  # the year's chaptered laws (current year only)
}
NH_PROBES = [f"{NH}/bill_status/"]  # the bill status root (recorded: answers 403, so the bill search is not used)
NH_SCREEN = re.compile(r"zon|hous|dwell|parking|lot size|subdivi|planning board|building code|land use|manufactur|accessory|"
                       r"multi-family|multifamily|density|setback|tiny house", re.I)
NH_SECTIONS = ("674:16", "674:16-a", "674:21", "674:32", "674:36", "674:71", "674:72", "674:73", "674:77", "674:78",
               "674:79", "674:80")


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _get(url: str) -> bytes:
    """One guarded GET (pipeline.http.fetch_bytes runs source_access.check() first; a refusal raises)."""
    from urllib.parse import urlparse

    from pipeline import bandwidth, source_access
    from pipeline.http import fetch_bytes
    source_access.register_gated([urlparse(url).hostname], BASIS)
    with bandwidth.source(SOURCE):
        body = fetch_bytes(url, timeout=90)
    time.sleep(GAP_S)
    return body


def _read(url: str) -> dict:
    row = {"url": url, "accessed_utc": _now()}
    try:
        b = _get(url)
        row |= {"verdict": "read", "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest(), "_body": b}
    except Exception as e:  # a refusal (AccessRefused) or an HTTP error such as 403: recorded, never worked around
        row |= {"verdict": "refused or error", "reason": f"{type(e).__name__}: {str(e)[:300]}"}
    return row


def _visible(body: bytes) -> str:
    page = re.sub(r"(?is)<script.*?</script>|<style.*?</style>|<!--.*?-->", " ", body.decode("utf-8", errors="replace"))
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page))).strip()


def robots_verdict(host: str) -> dict:
    from pipeline import source_access
    source_access.register_gated([host], BASIS)
    row = {"host": host, "robots_url": f"https://{host}/robots.txt", "checked_utc": _now()}
    try:
        row |= {"verdict": "robots read", "root_allowed": source_access.robots_allows(f"https://{host}/")}
    except Exception as e:
        row |= {"verdict": "refused", "reason": f"{type(e).__name__}: {str(e)[:300]}"}
    return row


def pdf_lines(pdf: Path) -> str:
    """Numbered lines of an act PDF, counted from the top of each page, whitespace collapsed."""
    import pypdf
    out = []
    for i, page in enumerate(pypdf.PdfReader(str(pdf)).pages, start=1):
        rows = [re.sub(r"\s+", " ", r).strip() for r in (page.extract_text() or "").splitlines()]
        out += [f"p{i} l{n}: {r}" for n, r in enumerate([r for r in rows if r], start=1)]
    return "\n".join(out) + "\n"


def pa_act_rows(body: bytes) -> list[dict]:
    """The 'Acts on General Legislation Approved' table of one act-year page: act number, P.L. page, title numbers, name."""
    t = body.decode("utf-8", errors="replace")
    i = t.rfind("Acts on General Legislation Approved")  # the table's own heading (the page's summary names it first)
    j = t.find("Appropriation Acts", i + 40) if i >= 0 else -1
    seg = t[i:j if j > i else None] if i >= 0 else ""
    rows = []
    for tr in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", seg):
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip() for c in re.findall(r"(?is)<t[dh][^>]*>(.*?)</t[dh]>", tr)]
        if len(cells) >= 4 and cells[0].isdigit():
            rows.append({"act": int(cells[0]), "pl": cells[1], "titles": cells[2], "name": cells[3]})
    return rows


def pa_act_pdf(year: int, act: int) -> str:
    return f"{PA}/statutes/unconsolidated/law-information/view-statute?txtType=PDF&SessYr={year}&ActNum={act:04d}.&SessInd=0"


def nh_section_lines(page_text: str, section: str) -> str | None:
    """One RSA section of a chapter page's visible text as numbered lines: page 1, one line per paragraph (the section
    heading, each Roman-numeral paragraph, and the source note), whitespace collapsed."""
    secs = re.split(r"(?=Section \d{3}(?:-[A-Z])?:\d+(?:-[a-z])? \d{3}(?:-[A-Z])?:)", page_text)
    body = next((s for s in secs if s.startswith(f"Section {section} ")), None)
    if body is None:
        return None
    body = body[len(f"Section {section} "):]
    parts = re.split(r" (?=(?:\[Paragraph [IVX]+ effective|[IVX]+\. |Source\. ))", body)
    return "\n".join(f"p1 l{n}: {p.strip()}" for n, p in enumerate([p for p in parts if p.strip()], start=1)) + "\n"


def fetch(states: list[str]) -> None:
    man = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {"what": "D-439 reads (bills/law_ledger.py fetch)", "states": {}}
    RAW.mkdir(parents=True, exist_ok=True)
    for abbr in states:
        rec = man["states"].setdefault(abbr, {})
        if abbr == "pa":
            rec["robots"] = robots_verdict("www.palegis.us")
            terms = _read(f"{PA}/legal")
            terms.pop("_body", None)
            rec["terms_reads"] = [terms]
            if rec["robots"]["verdict"] != "robots read" or terms["verdict"] != "read":
                raise SystemExit("pa: robots or the terms page was not read; no data is read")
            rec["terms_basis"] = "palegis.us Legal Notices (read through the guard): no clause restricts automated access or reuse; official legislative text (the law corpus source record for palegis.us)"
            years, texts = {}, {}
            for y in PA_YEARS:
                u = f"{PA}/statutes/unconsolidated/law-information?sessYr={y}&sessInd=0"
                r = _read(u)
                body = r.pop("_body", None)
                if body is None:
                    years[str(y)] = r
                    continue
                rows = pa_act_rows(body)
                screened = [x for x in rows if PA_SCREEN.search(x["name"])]
                years[str(y)] = {**r, "acts": len(rows), "screened": screened}
                print("pa", y, len(rows), "acts,", len(screened), "screened", flush=True)
                for x in screened:
                    key = f"{y}-{x['act']}"
                    pu = pa_act_pdf(y, x["act"])
                    pr = _read(pu)
                    pbody = pr.pop("_body", None)
                    if pbody is None:
                        texts[key] = {"pdf_url": pu, "verdict": pr["verdict"], "reason": pr.get("reason")}
                        continue
                    pdf = RAW / f"PA_ACT_{y}_{x['act']}.pdf"
                    pdf.write_bytes(pbody)
                    try:
                        lines = pdf_lines(pdf)
                    except Exception as e:  # not a PDF (e.g. an HTML answer): recorded
                        texts[key] = {"pdf_url": pu, "verdict": "not a readable PDF", "reason": f"{type(e).__name__}: {str(e)[:200]}"}
                        continue
                    tp = RAW / f"PA_ACT_{y}_{x['act']}.txt"  # promoted to bills/sources/ by build for the acts the rules cite
                    tp.write_text(lines)
                    texts[key] = {"pdf_url": pu, "retrieved": pr["accessed_utc"][:10], "pdf_sha256": pr["sha256"], "pdf_bytes": pr["bytes"],
                                  "raw_text": str(tp.relative_to(ROOT)), "text_sha256": sha256_text(lines), "name": x["name"]}
            rec["act_years"] = years
            rec["texts"] = texts
        elif abbr == "nh":
            rec["robots"] = robots_verdict("gc.nh.gov")
            rec["terms_basis"] = "gc.nh.gov: no terms-of-use page; official statute text and legislative records, public records (the law corpus source record for gc.nh.gov); Crawl-delay 11 s honoured by the guard"
            rec["probes"] = []
            for u in NH_PROBES:
                r = _read(u)
                r.pop("_body", None)
                rec["probes"].append(r)
            pages, texts = {}, {}
            for key, u in NH_PAGES.items():
                r = _read(u)
                body = r.pop("_body", None)
                pages[key] = r
                if body is None:
                    continue
                (RAW / f"NH_{key}.html").write_bytes(body)
                vis = _visible(body)
                if key == "rsa_674":
                    for s in NH_SECTIONS:
                        lines = nh_section_lines(vis, s)
                        if lines:
                            tp = SOURCES / f"NH_RSA_{s.replace(':', '_')}.txt"
                            tp.write_text(lines)
                            texts[s] = {"url": u, "retrieved": r["accessed_utc"][:10], "page_sha256": r["sha256"], "text_path": str(tp.relative_to(ROOT)),
                                        "text_sha256": sha256_text(lines), "extraction": "visible text of the chapter page; one line per paragraph, page 1"}
                    # every section's source note with a session law from 2015 on (the screen of chapter 674)
                    notes = {}
                    for m in re.finditer(r"Section (674:\d+(?:-[a-z])?) 674:\S+ (.*?)\.(.*?)(?=Section 674:\d+(?:-[a-z])? 674:|$)", vis):
                        src = re.findall(r"Source\.(.*)", m.group(3))
                        if src and re.search(r"20(1[5-9]|2[0-7]), \d+", src[-1]):
                            notes[m.group(1)] = {"heading": m.group(2).strip()[:90], "source_note": src[-1].strip()[:600]}
                    pages[key]["source_notes_2015_on"] = notes
                elif key == "rsa_155a_2":
                    lines = "\n".join(f"p1 l{n}: {p.strip()}" for n, p in enumerate([p for p in re.split(r" (?=(?:[IVX]+(?:-[a-z])?\. |Source\. ))", vis) if p.strip()], start=1)) + "\n"
                    tp = SOURCES / "NH_RSA_155-A_2.txt"
                    tp.write_text(lines)
                    texts["155-A:2"] = {"url": u, "retrieved": r["accessed_utc"][:10], "page_sha256": r["sha256"], "text_path": str(tp.relative_to(ROOT)),
                                        "text_sha256": sha256_text(lines), "extraction": "visible text of the section page; one line per paragraph, page 1"}
                else:
                    t = body.decode("utf-8", errors="replace")
                    rows = re.findall(r"billinfo\.aspx\?id=(\d+)' class='link-primary'>(\d+)</a></th>\s*<td>(\w+)</td>\s*<td>(.*?)</td>", t, re.S)
                    year = re.search(r"<h3>(\d{4})&nbsp;Chaptered", t)
                    listed = [{"chapter": int(c), "bill": b, "id": int(i), "title": re.sub(r"\s+", " ", html.unescape(ti)).strip()} for i, c, b, ti in rows]
                    screened = [x for x in listed if NH_SCREEN.search(x["title"])]
                    pages[key] |= {"year": int(year.group(1)) if year else None, "chapters": len(listed), "screened": screened}
                    status = {}
                    for x in screened:
                        su = f"{NH}/bill_status/billinfo.aspx?id={x['id']}"
                        sr = _read(su)
                        sb = sr.pop("_body", None)
                        if sb is not None:
                            v = _visible(sb)
                            pick = {k: (re.search(p, v).group(1).strip() if re.search(p, v) else None) for k, p in (
                                ("general_status", r"General Status: (.*?) Chapter Number"), ("chapter", r"Chapter Number: (\d+)"),
                                ("signed", r"Signed by Governor \w+ (\d{2}/\d{2}/\d{4})"), ("effective", r"Effective (\d{2}/\d{2}/\d{4})"))}
                            sr["fields"] = pick
                        status[x["bill"]] = sr
                    pages[key]["status_pages"] = status
            rec["pages"] = pages
            rec["texts"] = texts
        man["states"][abbr] = rec
        print(abbr, "done", flush=True)
    MANIFEST.write_text(json.dumps(man, indent=1) + "\n")


# --- build ----------------------------------------------------------------------------------------------------------
def _text(path: str, sha: str | None) -> BillText:
    body = (ROOT / path).read_text()
    if sha and sha256_text(body) != sha:
        raise ValueError(f"{path}: SHA-256 differs from the manifest; rerun fetch")
    return BillText(body)


def locate(text: BillText, quote: str, where: str) -> dict:
    words = len(quote.split())
    if words > MAX_QUOTE_WORDS:
        raise ValueError(f"{where}: quote has {words} words (limit {MAX_QUOTE_WORDS})")
    try:
        return text.cite(quote)
    except ValueError as e:
        raise ValueError(f"{where}: {e}") from None


LONG_TEXT_LINES = 2000  # D-546: a longer text is committed as the lines around its quotes only
EXCERPT_CONTEXT = 60  # lines kept before and after each quote


def quote_windows(full: str, quotes: list[str]) -> list[tuple[int, int, int]]:
    """(page, first line, last line) windows: each quote's lines with EXCERPT_CONTEXT lines either side, merged."""
    t = BillText(full)
    spans = []
    for qt in quotes:
        hits = t.find_all(qt)
        if len(hits) != 1:
            raise ValueError(f"quote must occur exactly once in the full text (found {len(hits)}): {qt!r}")
        c = t.cite_at(hits[0], len(qt))
        if c["page"] != c["page_end"]:
            spans += [(c["page"], c["line"] - EXCERPT_CONTEXT, 10**9), (c["page_end"], 1, c["line_end"] + EXCERPT_CONTEXT)]
        else:
            spans.append((c["page"], c["line"] - EXCERPT_CONTEXT, c["line_end"] + EXCERPT_CONTEXT))
    out: list[list[int]] = []
    for p, a, b in sorted(spans):
        if out and out[-1][0] == p and a <= out[-1][2] + 1:
            out[-1][2] = max(out[-1][2], b)
        else:
            out.append([p, max(1, a), b])
    return [tuple(x) for x in out]  # type: ignore[misc]


def lines_excerpt(full: str, windows: list[tuple[int, int, int]]) -> str:
    rows = []
    for r in full.splitlines():
        m = re.match(r"p(\d+) l(\d+): ", r)
        pg, ln = int(m.group(1)), int(m.group(2))
        if any(pg == p and a <= ln <= b for p, a, b in windows):
            rows.append(r + "\n")
    return "".join(rows)


EMAIL_RX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _strategy_words(text: str) -> list[str]:
    """Words the repository rules keep out of committed files: the strategy terms (R13) and email addresses (R5), such
    as a revisor's contact address printed in an act."""
    cfg = yaml.safe_load((ROOT / "tools" / "rules" / "config.yaml").read_text())
    return [m.group(0) for p in cfg["strategy_patterns"] for m in re.finditer(p, text, re.I)] + EMAIL_RX.findall(text)


def _state_text_record(abbr: str, ref: str, pages: list[int] | None, quotes: list[str] | None = None, law_id: str | None = None) -> dict:
    """A text bills/ledger_states.py read (D-546): promoted to bills/sources/ whole, or as the cited pages only (an
    excerpt, labelled with its range, whose full text's SHA-256 is kept beside it and checked wherever the fetched copy
    is present)."""
    from bills.ledger_states import manifest
    t = manifest(abbr)["texts"].get(ref)
    if not t or not t.get("raw_text"):
        raise ValueError(f"{abbr}:{ref}: no text read for it (bills/ledger_states.py fetch or fetch-extra)")
    base = {"url": t["url"], "retrieved": t["retrieved"], "sha256": t["body_sha256"], "read_by": "bills/ledger_states.py (LegiScan record; the legislature's own text)"}
    stem = f"{abbr.upper()}_{ref.replace('-', '_')}"
    raw = ROOT / t["raw_text"]
    long_text = (t.get("lines") or 0) > LONG_TEXT_LINES
    # A text holding a word the repository rules keep out is excerpted the same way, with those lines left out; its
    # file name says so (_w), so a clean checkout without the fetched copy reads the same label.
    withheld = SOURCES / f"{stem}_excerpt_{law_id}_w.txt"
    has_words = not pages and raw.exists() and bool(_strategy_words(raw.read_text()))
    drop = withheld.exists() or bool(has_words and quotes and _strategy_words(lines_excerpt(raw.read_text(), quote_windows(raw.read_text(), quotes))))
    # A short act can contain an excluded word *outside* the quoted lines. Then the
    # repository holds a plain excerpt, and a clean checkout cannot scan the original.
    excerpt = SOURCES / f"{stem}_excerpt_{law_id}.txt"
    saved_excerpt = (not pages and not long_text and not drop and not raw.exists()
                     and not (SOURCES / f"{stem}.txt").exists() and excerpt.is_file())
    if not pages and (long_text or has_words or drop or saved_excerpt) and quotes and law_id:
        # The lines around the quotes, numbered as in the full text; rebuilt from the fetched copy wherever present.
        dest = withheld if drop else excerpt
        if raw.exists():
            full = raw.read_text()
            if sha256_text(full) != t["text_sha256"]:
                raise ValueError(f"{t['raw_text']}: SHA-256 differs from bills/sources/ledger_states/{abbr}.json; rerun fetch")
            ex = "".join(r + "\n" for r in lines_excerpt(full, quote_windows(full, quotes)).splitlines() if not (drop and _strategy_words(r)))
            if any(_strategy_words(q) for q in quotes):
                raise ValueError(f"{dest.relative_to(ROOT)}: a quote holds a word the repository rules keep out; quote elsewhere")
            if dest.exists() and dest.read_text() != ex:
                raise ValueError(f"{dest.relative_to(ROOT)}: not the lines around the quotes in the full text (rebuild after deleting it)")
            if not dest.exists():
                dest.write_text(ex)
        body = dest.read_text()
        if saved_excerpt:
            # Require the reviewed source's path and both fingerprints. A file name
            # alone must never authorize substituting an excerpt for a missing act.
            laws = json.loads((LEDGER / f"{abbr}.json").read_text())["laws"]
            source = next((law["source"] for law in laws if law["id"] == law_id), {})
            if (source.get("text_path") != str(dest.relative_to(ROOT)) or source.get("text_sha256") != sha256_text(body)
                    or source.get("full_text_sha256") != t["text_sha256"] or source.get("sha256") != t["body_sha256"]):
                raise ValueError(f"{dest.relative_to(ROOT)}: excerpt or full text differs from the reviewed ledger")
        wins = sorted({(int(r.split()[0][1:]), int(r.split()[1][1:-1])) for r in body.splitlines()})
        return base | {"text_path": str(dest.relative_to(ROOT)), "text_sha256": sha256_text(body), "excerpt_label": f"lines around the quotes, {len(wins)} of {t['lines']} lines" + (" (any line holding a word the repository rules keep out is left out)" if drop else ""),
                       "full_text_sha256": t["text_sha256"]}
    if not pages:
        dest = SOURCES / f"{stem}.txt"
        if not dest.exists():
            body = raw.read_text()
            if sha256_text(body) != t["text_sha256"]:
                raise ValueError(f"{t['raw_text']}: SHA-256 differs from bills/sources/ledger_states/{abbr}.json; rerun fetch")
            if bad := _strategy_words(body):
                raise ValueError(f"{t['raw_text']}: the text holds {bad}, which the repository rules keep out of the repository; cite pages (excerpt_pages)")
            dest.write_text(body)
        return base | {"text_path": str(dest.relative_to(ROOT)), "text_sha256": t["text_sha256"]}
    label = excerpt_label(pages)
    dest = SOURCES / f"{stem}_excerpt_{label}.txt"
    if raw.exists():
        full = raw.read_text()
        if sha256_text(full) != t["text_sha256"]:
            raise ValueError(f"{t['raw_text']}: SHA-256 differs from bills/sources/ledger_states/{abbr}.json; rerun fetch")
        ex = excerpt_of(full, pages)
        if dest.exists() and dest.read_text() != ex:
            raise ValueError(f"{dest.relative_to(ROOT)}: not the cited pages of the full text")
        if not dest.exists():
            dest.write_text(ex)
    body = dest.read_text()
    return base | {"text_path": str(dest.relative_to(ROOT)), "text_sha256": sha256_text(body), "excerpt_pages": pages,
                   "excerpt_label": f"pages {excerpt_words(pages)} of {t['pages'] if t.get('pages') else 'the full text'}", "full_text_sha256": t["text_sha256"]}


def _text_record(abbr: str, ref: str, man: dict, pending_man: dict, pages: list[int] | None = None, total: int | None = None) -> dict:
    """Where a law's hashed text is: a NH section, a PA act, a Kansas text read for the pending list (D-372), or a
    text bills/ledger_states.py read (D-546)."""
    from bills.ledger_states import STATES
    if abbr in STATES:
        return _state_text_record(abbr, ref, pages)
    if abbr == "ks":
        t = pending_man["states"]["ks"]["texts"][ref]
        return {"text_path": t["text_path"], "text_sha256": t["text_sha256"], "url": t["pdf_url"], "retrieved": t["retrieved"], "sha256": t["pdf_sha256"],
                "read_by": "bills/pending_records.py fetch (D-372), through the same guard"}
    if abbr == "nh":
        t = man["states"]["nh"]["texts"][ref]
        return {"text_path": t["text_path"], "text_sha256": t["text_sha256"], "url": t["url"], "retrieved": t["retrieved"], "sha256": t["page_sha256"], "read_by": "bills/law_ledger.py fetch"}
    t = man["states"]["pa"]["texts"][ref]
    if pages and not total:
        raise ValueError(f"pa:{ref}: an excerpt names the act's total pages (excerpt_total_pages)")
    if not pages:
        dest = SOURCES / f"PA_ACT_{ref.replace('-', '_')}.txt"
        if not dest.exists():  # promote the cited act's text (fetch keeps every screened act's text git-ignored)
            raw = (ROOT / t["raw_text"]).read_text()
            if sha256_text(raw) != t["text_sha256"]:
                raise ValueError(f"{t['raw_text']}: SHA-256 differs from the manifest; rerun fetch")
            dest.write_text(raw)
        return {"text_path": str(dest.relative_to(ROOT)), "text_sha256": t["text_sha256"], "url": t["pdf_url"], "retrieved": t["retrieved"],
                "sha256": t["pdf_sha256"], "read_by": "bills/law_ledger.py fetch"}
    # An excerpt: only the cited pages are committed, labelled with their range; the full official text's URL and
    # SHA-256 stay in the manifest beside the excerpt's, and every quote is checked against the full text wherever the
    # fetched copy is present (check_excerpts).
    label = excerpt_label(pages)
    dest = SOURCES / f"PA_ACT_{ref.replace('-', '_')}_excerpt_{label}.txt"
    if not dest.exists():
        dest.write_text(excerpt_of(_full_text(t), pages))
    body = dest.read_text()
    return {"text_path": str(dest.relative_to(ROOT)), "text_sha256": sha256_text(body), "url": t["pdf_url"], "retrieved": t["retrieved"], "sha256": t["pdf_sha256"],
            "read_by": "bills/law_ledger.py fetch", "excerpt_pages": pages, "excerpt_label": f"pages {excerpt_words(pages)} of {total}",
            "full_text_sha256": t["text_sha256"]}


def excerpt_label(pages: list[int]) -> str:
    """'pp1_20-22_70' for pages [1, 20, 21, 22, 70]: consecutive pages as a range."""
    runs, out = [], []
    for p in sorted(pages):
        if runs and p == runs[-1][1] + 1:
            runs[-1][1] = p
        else:
            runs.append([p, p])
    for a, b in runs:
        out.append(str(a) if a == b else f"{a}-{b}")
    return "pp" + "_".join(out)


def excerpt_words(pages: list[int]) -> str:
    parts = excerpt_label(pages)[2:].replace("-", " to ").split("_")
    return ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]


def excerpt_of(full: str, pages: list[int]) -> str:
    return "".join(r + "\n" for r in full.splitlines() if int(r.split()[0][1:]) in pages)


def _full_text(t: dict) -> str:
    raw = (ROOT / t["raw_text"]).read_text()
    if sha256_text(raw) != t["text_sha256"]:
        raise ValueError(f"{t['raw_text']}: SHA-256 differs from the manifest's full text; rerun fetch")
    return raw


def check_excerpts(ledgers: dict[str, dict]) -> list[str]:
    """Every committed excerpt equals its manifest record; where the fetched full text is present, it matches the
    manifest's full-text SHA-256, the excerpt is exactly its cited pages, and every quote is found once in it."""
    from bills.ledger_states import STATES
    man = json.loads(MANIFEST.read_text())
    bad = []
    for abbr, d in ledgers.items():
        if abbr in STATES:  # D-546 states: _state_text_record checks each excerpt against the fetched full text
            continue
        for law in d["laws"]:
            src = law.get("source", {})
            if "excerpt_pages" not in src:
                continue
            ref = law["id"]
            rec = man["states"][abbr]["excerpts"].get(src["text_path"])
            body = (ROOT / src["text_path"]).read_text()
            if not rec or rec["sha256"] != sha256_text(body) or rec["pages"] != src["excerpt_pages"] or rec["full_text_sha256"] != src["full_text_sha256"]:
                bad.append(f"{src['text_path']}: excerpt record in the ledger manifest missing or different")
                continue
            t = man["states"][abbr]["texts"][rec["text"]]
            if not (ROOT / t["raw_text"]).exists():
                continue  # a clean checkout: the excerpt's own hash is checked above; fetch brings the full text back
            try:
                full = _full_text(t)
            except ValueError as e:
                bad.append(str(e))
                continue
            if excerpt_of(full, src["excerpt_pages"]) != body:
                bad.append(f"{src['text_path']}: not the cited pages of the full text")
            ft = BillText(full)
            for q in law["quotes"]:
                n = len(ft.find_all(q["citation"]["quote"]))
                if n != 1:
                    bad.append(f"{ref}: quote found {n} times in the full text: {q['citation']['quote']!r}")
    return bad


# D-546: the variants the model already has for a D-546 state's own enacted law (assumptions/levers, model/src); an
# applied law in any other state, or on any other variant, is refused (no model change in this lane).
STATE_VARIANTS = {"wy": ("wy_hb2",), "az": ("az_sb1353",), "me": ("me_ld1829",), "co": ("co_hb1273",), "fl": ("fl",)}
DRAFTS = RULES / "drafts"  # D-546: a state's readings before their review pass (never built into the register)


def build_state(abbr: str, draft: bool = False) -> dict:
    rules = yaml.safe_load(((DRAFTS if draft else RULES) / f"{abbr}.yaml").read_text())
    man = json.loads(MANIFEST.read_text())
    pending_man = json.loads((SOURCES / "pending_manifest.json").read_text())
    st = man["states"].get(abbr, {})
    out = {
        "schema_version": 1, "state": rules["state"], "state_fips": rules["state_fips"], "as_of": rules["as_of"], "decision": "D-439", "experiment": "E-198",
        "rule": {"start_years": list(START_YEARS), "in_history_through": IN_HISTORY_THROUGH, "last_permit_year": LAST_PERMIT_YEAR,
                 "text": "The current-law path carries forward the average of the last three permit years, 2023 to 2025, so a law already in force then is partly in it. "
                         "For each law on a lever the model runs, the path adds only the part of the law's own yearly path, counted from its effective date, that those three years do not already show. "
                         "A law in force since 2019 or earlier is fully in them and adds nothing. A law that took effect later adds what remains of its ramp-up. "
                         "Only a statewide mandate with a stated reach, effective date and official source goes inside; any other law is shown as its own line. "
                         "The path is always shown as the trend plus each law's part, so each law can be seen and removed. "
                         "The law parts have not been checked against observed permits. Pending bills are never in the ledger."},
        "screen": rules["screen"], "access": {}, "laws": [],
    }
    from bills.ledger_states import STATES
    if abbr in STATES:
        out["access"] = state_access(abbr)
    elif abbr == "ks":
        k = pending_man["states"]["ks"]
        out["access"] = {"robots": k["robots"], "biennium_scan": {"biennium": k["biennium_scan"]["biennium"], "measures": k["biennium_scan"]["measures"],
                                                                 "title_screen_matches": k["biennium_scan"]["title_screen"]["matches"]},
                         "reading": "Read for the Kansas pending-bill list (D-372) through the guard; no new read."}
    else:
        out["access"] = {"robots": st["robots"], "terms_basis": st.get("terms_basis")}
        if abbr == "pa":
            out["access"]["terms_checked"] = [{k: r.get(k) for k in ("url", "accessed_utc", "verdict", "sha256", "reason") if r.get(k)} for r in st["terms_reads"]]
            out["access"]["act_years"] = {y: {"url": r["url"], "verdict": r["verdict"], "acts": r.get("acts"), "screened": [f"Act {x['act']}: {x['name']}" for x in r.get("screened", [])],
                                              **({"reason": r["reason"]} if r.get("reason") else {})} for y, r in st["act_years"].items()}
        else:
            out["access"]["probes"] = [{k: r.get(k) for k in ("url", "accessed_utc", "verdict", "reason") if r.get(k)} for r in st["probes"]]
            out["access"]["pages"] = {k: {f: v.get(f) for f in ("url", "accessed_utc", "verdict", "sha256", "reason", "year", "chapters") if v.get(f) is not None} |
                                      ({"screened": [f"{x['year'] if 'year' in x else ''}ch. {x['chapter']} {x['bill']}: {x['title']}" for x in v["screened"]]} if v.get("screened") else {}) |
                                      ({"status_pages": {b: {"url": s["url"], "verdict": s["verdict"], **({"fields": s["fields"]} if s.get("fields") else {}), **({"reason": s["reason"]} if s.get("reason") else {})}
                                                         for b, s in v["status_pages"].items()}} if v.get("status_pages") else {})
                                      for k, v in st["pages"].items()}
            out["access"]["source_notes_2015_on"] = st["pages"]["rsa_674"].get("source_notes_2015_on", {})
    out["access"]["reading"] = rules["access_reading"]
    if abbr in STATES:  # D-546: a ledger enters only after its review pass against its sources, recorded here
        rv = rules.get("review") or {}
        if not draft and (rv.get("verdict") != "passed" or not rv.get("by") or not rv.get("date") or not rv.get("checked")):
            raise ValueError(f"{abbr}: no passed review (review: by, date, checked, verdict passed); a state not reviewed stays out")
        out["review"] = {k: rv[k] for k in ("by", "date", "checked", "verdict", "corrections") if k in rv}
        bad = [x["id"] for x in rules["laws"] if x["treatment"] == "applied" and x["lever_flag"]["value"] not in STATE_VARIANTS.get(abbr, ())]
        if bad:
            raise ValueError(f"{abbr}: {bad}: an applied law runs only through a variant the model already has for this state's own law (STATE_VARIANTS); no model change")
    for law in rules["laws"]:
        where = f"{abbr}:{law['id']}"
        if law["treatment"] not in TREATMENTS:
            raise ValueError(f"{where}: treatment {law['treatment']!r} not in {TREATMENTS}")
        if law.get("status") != "enacted":
            raise ValueError(f"{where}: status {law.get('status')!r}; only enacted laws enter a ledger (a pending bill never does)")
        eff = law["effective_date"]
        if eff is None:
            if law["treatment"] != "not_modelled":
                raise ValueError(f"{where}: no effective date, so only not_modelled (the ramp rule needs a date)")
        elif not re.fullmatch(r"\d{4}(-\d{2}-\d{2})?", str(eff)):
            raise ValueError(f"{where}: effective_date must be YYYY-MM-DD, or YYYY when the day was not retrieved")
        elif len(str(eff)) == 4 and int(eff) >= START_YEARS[-1] + 2:
            raise ValueError(f"{where}: a year-only date in a reported year would misstate the share in force")
        if eff is not None and law["treatment"] == "applied" and int(str(eff)[:4]) <= IN_HISTORY_THROUGH:
            raise ValueError(f"{where}: applied but in force since {IN_HISTORY_THROUGH} or earlier (fully ramped through the start years: in_history)")
        if eff is not None and law["treatment"] == "in_history" and int(str(eff)[:4]) > IN_HISTORY_THROUGH:
            raise ValueError(f"{where}: in_history but took effect after {IN_HISTORY_THROUGH}; the ramp rule must run it (applied) or say why not (not_modelled)")
        if law.get("mandate") not in ("mandate", "opt-in") or not law.get("reach"):
            raise ValueError(f"{where}: every ledger entry states its reach and whether it is a mandate or an opt-in")
        if law["treatment"] == "applied" and (law["mandate"] != "mandate" or eff is None):
            raise ValueError(f"{where}: only a mandate with an effective date goes inside the path; anything else is a separate labelled line (not_modelled)")
        if law["treatment"] == "applied":
            lv = law.get("lever_flag") or {}
            if set(lv) != {"flag", "value"} or lv["flag"] not in LEVER_FLAGS:
                raise ValueError(f"{where}: an applied law needs lever_flag {{flag, value}} with flag in {sorted(LEVER_FLAGS)}")
        from bills.ledger_states import STATES as _ST
        if abbr in _ST:  # D-546: a long text is kept as the lines around its quotes (excerpt_lines)
            trec = _state_text_record(abbr, law["text"], law.get("excerpt_pages"), [q["quote"] for q in law["quotes"]], law["id"])
        else:
            trec = _text_record(abbr, law["text"], man, pending_man, law.get("excerpt_pages"), law.get("excerpt_total_pages"))  # every rules entry cites a hashed text
        text = _text(trec["text_path"], trec["text_sha256"])
        quotes = [{"what": q["what"], "citation": locate(text, q["quote"], f"{where}:{q['what']}")} for q in law["quotes"]]
        row = {k: law[k] for k in ("id", "law", "citation", "session_law", "status", "enacted", "effective_date", "effective_basis", "reach", "mandate", "levers", "treatment", "reading") if k in law}
        row["source"] = {k: trec[k] for k in ("url", "retrieved", "sha256", "text_path", "text_sha256", "read_by", "excerpt_pages", "excerpt_label", "full_text_sha256") if k in trec}
        row["quotes"] = quotes
        if law["treatment"] == "applied":
            row["lever_flag"] = law["lever_flag"]
            row["model_lever"] = LEVER_FLAGS[law["lever_flag"]["flag"]]
        for k in ("reason", "bias", "register_id", "also_counts"):
            if k in law:
                row[k] = law[k]
        out["laws"].append(row)
    reg = {r["id"]: r for r in json.loads((ROOT / "validation" / "statute_register.json").read_text())["statutes"]}
    for r in rules.get("register_in_history", []):
        s = reg[r["register_id"]]
        out["laws"].append({"id": r["register_id"], "law": r["law"], "citation": s["codified_at"], "status": "enacted", "effective_date": None, "reach": r["reach"], "mandate": r["mandate"],
                            "effective_basis": r["effective_basis"], "levers": r["levers"], "treatment": "in_history", "reading": r["reading"], "reason": r["reason"],
                            "source": {"statute_register": r["register_id"], "url": s["sources"][0]["url"], "retrieved": s["sources"][0]["retrieved"], "verdict": s["overall_verdict"]}})
    out["federal"] = FEDERAL
    out["applied"] = [x["id"] for x in out["laws"] if x["treatment"] == "applied"]
    out["benchmark_register"] = benchmark_row(abbr, rules, out)
    levers = [x["model_lever"] for x in out["laws"] if x["treatment"] == "applied"]
    if len(levers) != len(set(levers)):
        raise ValueError(f"{abbr}: two applied laws name the same lever; combine them in one variant (as Kansas's clocks are)")
    return out


def state_access(abbr: str) -> dict:
    """The record of one D-546 state's reads: robots per host, LegiScan's sessions and the title screen, the extra
    reads the hand reading named (bills/sources/ledger_states/<st>.json keeps every read)."""
    from bills.ledger_states import manifest
    m = manifest(abbr)
    return {"channel": "LegiScan API (getSessionList, getMasterList, getBill; data under CC BY 4.0), then the legislature's own text of each passed match",
            "robots": m["robots"], "legiscan_reads": len(m["reads"]), "window": m["window"], "title_rule_sha256": m["rule_sha256"],
            "sessions": [{k: s.get(k) for k in ("name", "year_start", "year_end", "special", "verdict", "bills", "passed_bills", "title_screen_matches", "passed_matches")} for s in m["sessions"]],
            "texts_read": {ref: {"number": t["number"], "title": t["title"], "screened_by": t.get("screened_by", "title screen"), "verdict": t.get("verdict"),
                                 **({"url": t["url"]} if t.get("url") else {}), **({"reason": t["reason"]} if t.get("reason") else {}),
                                 **({"source": t["source"], "saved_file": t["saved_file"], "body_sha256": t["body_sha256"], "guard_refusal": t.get("guard_refusal")}
                                    if t.get("saved_file") else {})} for ref, t in sorted(m["texts"].items())},
            "extra_reads": m.get("extra_reads", [])}


def benchmark_row(abbr: str, rules: dict, ledger: dict) -> dict:
    """The statewide-reform register row for one state: per benchmark lever, whether it is already state law, with the
    official citation, effective date and whether the record was fetched (rules: benchmark_register)."""
    row = {}
    for lv in BENCHMARKS:
        r = (rules.get("benchmark_register") or {}).get(lv)
        if r is None:
            raise ValueError(f"{abbr}: benchmark_register has no row for {lv}")
        if r["status"] not in REGISTER_STATUS:
            raise ValueError(f"{abbr}:{lv}: status {r['status']!r} not in {REGISTER_STATUS}")
        if r["status"] in ("state_law", "partial_state_law"):
            law = next((x for x in ledger["laws"] if x["id"] == r["ledger_id"]), None)
            if law is None:
                raise ValueError(f"{abbr}:{lv}: ledger_id {r.get('ledger_id')!r} is not a ledger law")
            r = {**r, "citation": law["citation"], "effective_date": law["effective_date"], "fetched": "url" in law["source"], "source_url": law["source"].get("url")}
        row[lv] = r
    # Every law the ledger applies is already state law on its own lever (benchmark or not): a scenario never re-adds it.
    row["applied_laws"] = [{"id": x["id"], "lever": x["model_lever"], "lever_flag": x["lever_flag"], "status": "state_law", "citation": x["citation"],
                            "effective_date": x["effective_date"], "fetched": "url" in x["source"], "source_url": x["source"].get("url")}
                           for x in ledger["laws"] if x["treatment"] == "applied"]
    return row


REGISTER_FILE = LEDGER / "benchmark_register.json"
ALL_STATES = {"01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE", "11": "DC", "12": "FL", "13": "GA", "15": "HI", "16": "ID",
              "17": "IL", "18": "IN", "19": "IA", "20": "KS", "21": "KY", "22": "LA", "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN", "28": "MS", "29": "MO",
              "30": "MT", "31": "NE", "32": "NV", "33": "NH", "34": "NJ", "35": "NM", "36": "NY", "37": "NC", "38": "ND", "39": "OH", "40": "OK", "41": "OR", "42": "PA",
              "44": "RI", "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA", "54": "WV", "55": "WI", "56": "WY"}


def register_doc(ledgers: dict[str, dict]) -> dict:
    """Every state and DC, each benchmark lever: from its ledger where one is built, else not_checked (fetched false)."""
    states = {}
    for fips, ab in ALL_STATES.items():
        led = ledgers.get(ab.lower())
        states[ab] = {"fips": fips, "ledger": f"bills/ledger/{ab.lower()}.json" if led else None,
                      "levers": {k: v for k, v in led["benchmark_register"].items() if k != "applied_laws"} if led else {lv: {"status": "not_checked", "fetched": False} for lv in BENCHMARKS},
                      "applied_laws": led["benchmark_register"]["applied_laws"] if led else []}
    return {"schema_version": 1, "decision": "D-439", "what": "Statewide-reform register: for every state and each benchmark lever, whether the benchmark is already state law (official citation, effective date, whether the record was fetched). A benchmark that is already state law is shown as such instead of a number.",
            "statuses": {"state_law": "the benchmark's rule is state law", "partial_state_law": "state law covers part of the benchmark (what differs is listed)",
                         "none_in_screen": "the ledger's screen found no such state law (its window is stated)", "not_checked": "no ledger for this state yet"},
            "levers": list(BENCHMARKS), "states": states}


def build(write: bool = True) -> dict[str, dict]:
    out = {}
    for f in sorted(RULES.glob("*.yaml")):
        abbr = f.stem
        d = build_state(abbr)
        if write:
            (LEDGER / f"{abbr}.json").write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")
        out[abbr] = d
    if write:
        REGISTER_FILE.write_text(json.dumps(register_doc(out), indent=1, ensure_ascii=False) + "\n")
        man = json.loads(MANIFEST.read_text())
        from bills.ledger_states import STATES
        for abbr, d in out.items():
            if abbr in STATES:  # D-546 states: excerpts are checked against the fetched full text at build
                continue
            ex = {law["source"]["text_path"]: {"text": next(k for k, v in man["states"][abbr]["texts"].items() if v.get("pdf_url") == law["source"]["url"]),
                                               "pages": law["source"]["excerpt_pages"], "label": law["source"]["excerpt_label"],
                                               "sha256": law["source"]["text_sha256"], "full_text_url": law["source"]["url"],
                                               "full_pdf_sha256": law["source"]["sha256"], "full_text_sha256": law["source"]["full_text_sha256"]}
                  for law in d["laws"] if "excerpt_pages" in law.get("source", {})}
            if abbr in man["states"] and (ex or "excerpts" in man["states"][abbr]):
                man["states"][abbr]["excerpts"] = ex
        MANIFEST.write_text(json.dumps(man, indent=1) + "\n")
    return out


def check() -> int:
    bad = []
    ledgers = build(write=False)
    bad += check_excerpts(ledgers)
    for abbr, d in ledgers.items():
        p = LEDGER / f"{abbr}.json"
        if not p.exists() or json.loads(p.read_text()) != d:
            bad.append(str(p.relative_to(ROOT)))
    if not REGISTER_FILE.exists() or json.loads(REGISTER_FILE.read_text()) != register_doc(build(write=False)):
        bad.append(str(REGISTER_FILE.relative_to(ROOT)))
    if bad:
        print("stale ledger files (rerun `uv run python -m bills.law_ledger build`):", ", ".join(bad))
        return 1
    print("law ledgers current:", ", ".join(sorted(p.stem for p in RULES.glob("*.yaml"))))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--states", default="pa,nh")
    sub.add_parser("build")
    sub.add_parser("check")
    v = sub.add_parser("validate")  # D-546: one draft built in memory (quotes located, rules checked); nothing written
    v.add_argument("state")
    a = ap.parse_args()
    if a.cmd == "validate":
        d = build_state(a.state.lower(), draft=True)
        print(json.dumps({"laws": [{k: x.get(k) for k in ("id", "treatment", "effective_date", "levers")} | {"quotes": [q["citation"]["page"] for q in x.get("quotes", [])]} for x in d["laws"]],
                          "applied": d["applied"], "benchmarks": {k: v["status"] for k, v in d["benchmark_register"].items() if k != "applied_laws"}}, indent=1))
        return 0
    if a.cmd == "fetch":
        fetch(a.states.split(","))
        return 0
    if a.cmd == "build":
        build()
        return 0
    return check()


if __name__ == "__main__":
    sys.exit(main())
