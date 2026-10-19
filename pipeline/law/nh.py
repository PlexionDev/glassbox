"""New Hampshire law corpus adapter (LAW-MOTOR-BUILD.md L7; D-197).

What:   acquire  checks terms and robots for the General Court's site (pipeline/law/access.py; gc.nh.gov asks for one
                 request per 11 s), then downloads from gc.nh.gov: RSA chapters 672-677 (the planning and zoning
                 title), 49-B (home rule charters) and 21 (statutory construction) as whole-chapter pages; the official
                 bill table (dynamicdatadump/LSRs.txt) to find each curated bill's LSR and chapter number; and for each
                 curated bill its status page, docket and every bill-text version the docket links. Writes
                 data/law/nh/<date>/ (raw/ files, snapshot.json, provenance.json with every URL, size and SHA-256) and
                 data/law/nh/latest.json. Not committed.
        build    rebuilds snapshot.json from an acquisition's raw/ files and provenance.json (offline).
        fixture  the same snapshot from the tiny extracts in pipeline/law/tests/fixtures/nh/ (offline) ->
                 packages/law/fixtures/nh/snapshot_fixture.json, which the law package's tests read.
Why:    The New Hampshire corpus for the law package (L2-L6 applied to NH). Official text only: RSA pages and bill
        texts from the General Court; no annotations, headnotes or advocacy text.
Inputs: pipeline/law/sources.json (terms), pipeline/law/nh_curated.json (scope, reach map, drafting conventions).
Output: one snapshot in the law package's schema (packages/law/schemas/law-snapshot.schema.json).
Usage:  uv run python -m pipeline.law.nh acquire [--label YYYY-MM-DD] [--resume] | build --label YYYY-MM-DD | fixture
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import re
import sys
from pathlib import Path

from pipeline.law import access, clauses, guard
from pipeline.law.pa import ROOT, SOURCES, coverage_tier, drafting_core_missing, dumps, law_version, provenance, refuse_existing, sha, write_dated

HERE = Path(__file__).resolve().parent
CURATED = HERE / "nh_curated.json"
OUT = ROOT / "data" / "law" / "nh"
FIXTURES = HERE / "tests" / "fixtures" / "nh"
FIXTURE_OUT = ROOT / "packages" / "law" / "fixtures" / "nh" / "snapshot_fixture.json"
BASE = "https://gc.nh.gov"
SRC = "nh_gc"
ENACTING = "Be it Enacted by the Senate and House of Representatives in General Court convened:"


# --------------------------------------------------------------------------- RSA chapter pages


def _text(fragment: str) -> str:
    """Visible text of an HTML fragment, one line per paragraph (<br>, <p>), whitespace collapsed within lines."""
    t = re.sub(r"(?is)<script.*?</script>|<style.*?</style>|<!--.*?-->", " ", fragment)
    t = re.sub(r"(?i)<br\s*/?>|</p>|<p[^>]*>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t)).replace("\xa0", " ")
    return "\n".join(l for l in (re.sub(r"\s+", " ", x).strip() for x in t.split("\n")) if l)


def rsa_sections(page: str) -> list[dict]:
    """[{section, heading, chapter, text, effective}] from a whole-chapter RSA page (gc.nh.gov/rsa/html/.../<ch>-mrg.htm):
    each section is a '<center><h3>Section n</h3></center>' block with a bold heading, the <codesect> body and the
    <sourcenote> (the enactment and amendment history, kept as `effective`)."""
    chap = re.search(r"<chapter>CHAPTER (\S+)", page)
    out = []
    blocks = re.split(r"<center><h3>Section ", page)[1:]
    for b in blocks:
        num = b[:b.find("</h3>")].strip()
        head = re.search(r"<b>\s*" + re.escape(num) + r"\s+(.*?)\s*(?:&#150;|–)?\s*</b>", b, re.S)
        body = re.search(r"<codesect>(.*?)</codesect>", b, re.S)
        note = re.search(r"<sourcenote>(.*?)</sourcenote>", b, re.S)
        heading = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", head.group(1)))).strip().rstrip(".").strip() if head else num
        text = _text(body.group(1)) if body else ""
        src = re.sub(r"^Source\.\s*", "", _text(note.group(1)).replace("\n", " ")) if note else None
        if not text:  # a repealed section prints only its heading ('Repealed by ...')
            continue
        out.append({"section": num, "heading": heading, "chapter": chap.group(1) if chap else num.split(":")[0], "text": text, "effective": src})
    return out


def source_years(note: str | None) -> list[int]:
    """Years of the session laws a source note names ('2016, 6:2, eff. June 1, 2017. 2025, 197:2, ...')."""
    return sorted({int(y) for y in re.findall(r"(?:^|[.;]\s*)(\d{4}), \d+:", note or "")})


# --------------------------------------------------------------------------- bills


def lsr_rows(table: str) -> dict[str, dict]:
    """The General Court's bill table (dynamicdatadump/LSRs.txt, '|'-separated): bill number -> {session_year, lsr,
    lsr_number, title, chapter}. Columns used: 1 session year, 2 LSR, 3 title, 9 LSR number, 11 bill number, 12 chapter."""
    out = {}
    for line in table.lstrip("﻿").splitlines():
        c = line.split("|")
        if len(c) < 12 or not re.fullmatch(r"(HB|SB)\d+", c[10]):
            continue
        num = re.sub(r"^(HB|SB)(\d+)$", r"\1 \2", c[10])
        out[num] = {"session_year": int(c[0]), "lsr": int(c[1]), "lsr_number": c[8], "title": c[2].strip(), "chapter": int(c[11]) if c[11].strip().isdigit() else None}
    return out


def status_url(row: dict) -> str:
    return f"{BASE}/bill_status/legacy/bs2016/bill_status.aspx?lsr={row['lsr']}&sy={row['session_year']}&txtFormat=html"


def docket_url(row: dict) -> str:
    return f"{BASE}/bill_status/legacy/bs2016/bill_docket.aspx?lsr={row['lsr']}&sy={row['session_year']}"


def current_text_query(page: str) -> str | None:
    """The status page's 'Bill Text' link: the bill's current text (for an enacted bill, its final version)."""
    m = re.search(r'href="(billText\.aspx\?id=\d+&amp;sy=\d+&amp;txtFormat=html)"', page)
    return html.unescape(m.group(1)) if m else None


def version_label(page: str) -> str:
    """The version a bill-text page holds, from its title ('HB1079 &#x2014; Final Version - NH General Court')."""
    m = re.search(r"<title>[^<]*?(?:&#x2014;|—)\s*([^<]+?)\s*-\s*NH General Court</title>", page)
    return html.unescape(m.group(1)).strip() if m else "Current text"


def parse_status(page: str) -> dict:
    """Prime sponsor (name as printed) and the chapter number from a bill status page."""
    prime = re.search(r'<a [^>]*>([^<]+)</a>\s*<span class="sponsor-meta">[^<]*</span>\s*<strong class="prime">Prime sponsor', page)
    vis = access.visible_text(page)
    ch = re.search(r"Chapter # (\d+)", vis)
    return {"prime": html.unescape(prime.group(1)).strip() if prime else None, "chapter": int(ch.group(1)) if ch else None}


def parse_docket(page: str) -> tuple[list[dict], list[dict]]:
    """(status history, versions) from a docket page: each row's date, body and description; each bill-text link
    ('billText.aspx?sy=..&v=..&id=..') with the version name its link title gives."""
    hist, versions = [], []
    version = None
    for row in re.findall(r'(?s)<tr class="docket-row[^"]*">(.*?)</tr>', page):
        cells = re.findall(r"(?s)<td[^>]*>(.*?)</td>", row)
        if len(cells) < 3:
            continue
        for link in re.finditer(r'href="(billText\.aspx\?[^"]+)"\s+title="(Text (?:of the|as it) [^"]+?)"', cells[2]):
            q = html.unescape(link.group(1))
            v = re.search(r"[?&]v=([A-Z0-9]+)", q)
            if not v or "txtFormat=html" not in q:
                continue
            name = re.sub(r"^Text (?:of the |as it )", "", link.group(2)).replace(" version", "").strip()
            version = f"{name[:1].upper()}{name[1:]} ({v.group(1)})"
            if not any(x["query"] == q for x in versions):
                versions.append({"version": version, "query": q})
        body = "House" if access.visible_text(cells[1]).startswith("H") else "Senate"
        action = f"{access.visible_text(cells[0])} {body}: {access.visible_text(cells[2]).replace(' (opens in new window)', '')}"
        hist.append({"version": version, "action": re.sub(r"\s+", " ", action).strip()})
    return hist, versions


def bill_text(page: str) -> str:
    """The bill's official text from a bill-text page: from the bill header (e.g. 'HB 1136 - AS INTRODUCED') to the end
    of the document, one line per paragraph. Struck text keeps its printed brackets; the page's bold italics (added
    text) are not kept as markup."""
    body = page[page.find("<body"):]
    t = _text(body)
    i = re.search(r"(?m)^(HB|SB) \d+ ?- ?", t)
    return t[i.start():] if i else t


def body_of(text: str) -> str:
    """Running text after the enacting clause (the bill's numbered sections), whitespace collapsed."""
    run = re.sub(r"\s+", " ", text).strip()
    i = run.find(ENACTING)
    return run[i + len(ENACTING):].strip() if i >= 0 else ""


RSA_CITE = re.compile(r"\bRSA (\d+(?:-[A-Z]+)?:\d+(?:-[a-z])?)\b")


def bill_cites(text: str) -> list[str]:
    """RSA sections a bill's own sections name in their amending lines ('Amend RSA 674:72, VI to read as follows:',
    'Amend RSA 674 by inserting after section 73 the following new section: 674:73-a ...', 'RSA 674:73 is repealed')."""
    run = body_of(text)
    seen: list[str] = []
    rx = re.compile(r"(?:Amend|amend) RSA ([\d-]+[A-Z]*(?::\d+(?:-[a-z])?)?)|RSA (\d+(?:-[A-Z]+)?:\d+(?:-[a-z])?)(?:, [IVX]+)?(?:, relative to [^,]+,)? (?:is|are) (?:hereby )?repealed")
    for m in rx.finditer(run):
        s = m.group(1) or m.group(2)
        if ":" in s and s not in seen:
            seen.append(s)
    for lst in re.finditer(r"(?:The following are|are hereby) repealed: (.*?)(?= \d{1,3} [A-Z][^.]{1,80}\. |$)", run):  # a repeal list
        for m in RSA_CITE.finditer(lst.group(1)):
            if m.group(1) not in seen:
                seen.append(m.group(1))
    return seen + [s for s in inserted(text) if s not in seen]


def inserted(text: str) -> list[str]:
    """RSA sections a bill adds ('... the following new section: 674:85 ...', or a new subdivision's sections)."""
    run = body_of(text)
    out: list[str] = []
    for m in re.finditer(r"following new (?:section|sections|subdivision)[^:]*: (.*?)(?= \d{1,3}(?::\d{1,3})? [A-Z][^.]{1,300}?\. (?:Amend|RSA|This act|The following)|$)", run):
        for s in re.findall(r"(?:^|\s)(\d+(?:-[A-Z]+)?:\d+(?:-[a-z])?) [A-Z]", m.group(1)):
            if s not in out:
                out.append(s)
    return out


# --------------------------------------------------------------------------- snapshot


def build_snapshot(date: str, statutes: dict[str, dict], bills: list[dict], sources_doc: dict, curated: dict, fixture: bool = False) -> dict:
    """statutes: chapter -> {page, url, sha256, retrieved_at}; bills: [{number, row, status: {page, url, sha256,
    retrieved_at}, docket: {...}, versions: [{version, url, sha256, retrieved_at, page}]}]."""
    jur = curated["jurisdiction"]["abbr"]
    sections = []
    for st in curated["statutes"]:
        got = statutes.get(st["chapter"])
        if not got:
            continue
        for s in rsa_sections(got["page"]):
            if st.get("sections") and s["section"] not in st["sections"]:
                continue
            s["text"] = guard.clean(s["text"], f"RSA {s['section']}")
            if (bad := guard.forbidden(s["text"])):
                raise ValueError(f"RSA {s['section']}: {bad!r} left in the statute text")
            sections.append({"id": f"{jur}:RSA:{s['section']}", "jurisdiction": jur, "code": "RSA", "title": st["title"], "chapter": s["chapter"],
                             "section": s["section"], "heading": s["heading"], "text": s["text"], "text_sha256": sha(s["text"]), "effective": s["effective"],
                             "provenance": provenance(date, got["url"], got.get("sha256"), got.get("retrieved_at"), "official_text",
                                                      "section split from the official whole-chapter RSA page; the source note is kept as 'effective'", source_id=SRC)})
    known = {s["section"] for s in sections}
    bill_recs = []
    for b in bills:
        spec = next(x for x in curated["bills"] if x["number"] == b["number"])
        meta = parse_status(b["status"]["page"])
        hist, _ = parse_docket(b["docket"]["page"])
        chapter = b["row"].get("chapter") or meta["chapter"]
        versions = []
        for v in b["versions"]:
            t = bill_text(v["page"])
            cites = bill_cites(t)
            new = inserted(t)
            versions.append({"version": v["version"], "source_url": v["url"], "document_sha256": v["sha256"], "text_sha256": sha(t),
                             "lines": len(t.splitlines()), "text": t,
                             "amends": [f"RSA {n}" for n in cites if n in known], "adds": [f"RSA {n}" for n in new if n not in known]})
        sy = b["row"]["session_year"]
        enacted = chapter is not None
        if enacted:
            hist = hist + [{"version": versions[-1]["version"] if versions else None, "action": f"Enacted: {sy}, chapter {chapter} (bill table)"}]
        bill_recs.append({"id": f"{jur}:{sy}:{b['number'].replace(' ', '')}", "jurisdiction": jur, "session": f"{sy} session", "number": b["number"],
                          "title": b["row"]["title"], "status_history": hist, "sponsors": {"prime": meta["prime"]}, "versions": versions,
                          "tags": spec["tags"], "enacted": enacted,
                          "provenance": provenance(date, b["status"]["url"], b["status"].get("sha256"), b["status"].get("retrieved_at"), "official_text",
                                                   "title and chapter from the General Court's bill table; sponsor from the status page; history and versions from the docket; 'amends'/'adds' are RSA sections the bill's amending lines name, split by whether the snapshot holds them",
                                                   source_id=SRC)})
    cls = nh_clauses(sections, bill_recs, curated)
    rules = drafting_rules(jur, curated, sections, bill_recs, date)
    reach = []
    for r in curated["reach"]:
        rec = {"id": f"{jur}:{r['id']}", "jurisdiction": jur, **{k: r[k] for k in ("local_government_class", "statute", "covered", "basis", "citation") if k in r}}
        for k in ("examples", "home_rule_caveat", "caveat_citation", "decision", "no_excluded_class"):
            if k in r:
                rec[k] = r[k]
        src_url, src_sha = cited(r["citation"], sections, bill_recs)
        rec["provenance"] = provenance(date, src_url, src_sha, None, "derived_from_official_text", "reach read from the cited sections", source_id=SRC)
        reach.append(rec)
    srcs = [{"id": s["id"], "access": s["access"], "terms_url": s["terms_url"], "terms_checked": s["terms_checked"],
             "terms_page_sha256": s.get("terms_page_sha256"), "robots_result": s["robots_result"],
             **({"reason": s["limited_reason"]} if s.get("limited_reason") else {})} for s in sources_doc["sources"] if s["id"] == SRC]
    items = coverage_items(sections, bill_recs, rules, reach, curated, cls)
    return {"schema_version": 1, "kind": "glassbox.law_snapshot", "jurisdiction": curated["jurisdiction"], "snapshot_date": date,
            "law_package_version": law_version(), **({"fixture": True, "note": "FIXTURE: built from tiny extracts of the official texts; not the corpus."} if fixture else {}),
            "sources": srcs, "records": {"statute_section": sections, "bill": bill_recs, "clause": cls, "drafting_rule": rules, "reach": reach, "loophole": []},
            "coverage": {"tier": coverage_tier(items), "items": items, "reading": curated["coverage_reading"]}}


def cited(c: dict, sections: list[dict], bills: list[dict]) -> tuple[str, str | None]:
    """URL and document checksum of the section or bill version a citation names; raises if the snapshot lacks it."""
    if c["code"] == "bill":
        for b in bills:
            for v in b["versions"]:
                if f"{b['number']} {v['version']}" == c["section"]:
                    return v["source_url"], v["document_sha256"]
    else:
        for s in sections:
            if s["code"] == c["code"] and s["section"] == c["section"]:
                return s["provenance"]["source_url"], s["provenance"].get("document_sha256")
    raise ValueError(f"citation {c['code']} {c['section']} is not in the snapshot")


def nh_clauses(sections: list[dict], bills: list[dict], curated: dict) -> list[dict]:
    """Clause library entries (L3) for New Hampshire: current RSA sections of the planning and zoning title enacted or
    amended from 2016 on (their source notes), every version of the collected introduced bills, and the final
    (chaptered) version of each enacted bill."""
    jur = curated["jurisdiction"]["abbr"]
    out: list[dict] = []
    for s in sections:
        ys = [y for y in source_years(s["effective"]) if y >= 2016]
        if not ys or s["chapter"] not in {st["chapter"] for st in curated["statutes"] if st.get("zoning_enabling")}:
            continue
        out += clauses.records(jur, s["id"], f"RSA {s['section']}", re.sub(r"\s+", " ", s["text"]), "single", max(ys), True, s["provenance"],
                               note=f"current text of a section enacted or amended in {', '.join(map(str, ys))} (source note); not the amending act's own text")
    for b in bills:
        yr = int(b["session"][:4])
        # An enacted bill's clauses come from its final version only (its earlier versions are superseded text).
        versions = b["versions"][-1:] if b["enacted"] else b["versions"]
        for v in versions:
            body = body_of(v["text"])
            if not body:
                continue
            style = "nh"
            if b["enacted"] and (ch := re.search(r"Enacted: \d{4}, chapter (\d+)", " ".join(h["action"] for h in b["status_history"]))):
                style = f"nh_ch{ch.group(1)}"  # the chaptered text numbers its sections '<chapter>:<n>'
                clauses.SECTION_MARKERS[style] = rf"(?:^|(?<=[.:]\s))({ch.group(1)}:\d{{1,3}}) (?=[A-Z][^.]{{1,300}}?\.\s)"
                clauses.LABEL[style] = "Sec. "
            prov = {**b["provenance"], "source_url": v["source_url"], "document_sha256": v["document_sha256"]}
            for c in clauses.records(jur, b["id"], v["version"], body, style, yr, b["enacted"], prov):
                c["source_version"] = v["version"]
                out.append(c)
    return out


def drafting_rules(jur: str, curated: dict, sections: list[dict], bills: list[dict], date: str) -> list[dict]:
    """Statute-stated rules (RSA ch. 21, the zoning title) and conventions observed in the official text of enacted
    bills (chaptered bills' final versions), each citing a quote that the law package checks against the snapshot."""
    rules = []
    for r in curated["drafting_rules"]:
        src_url, src_sha = cited(r["citation"], sections, bills)
        rules.append({"id": f"{jur}:{r['id']}", "jurisdiction": jur, "rule_type": r["rule_type"], "value": r["value"], "status": "present", "citation": r["citation"],
                      "provenance": provenance(date, src_url, src_sha, None, "derived_from_official_text", "rule stated by the statute itself; quote checked against the snapshot", source_id=SRC)})
    finals = [(b, b["versions"][-1]) for b in bills if b["enacted"] and b["versions"]]
    for c in curated["drafting_conventions"]:
        rx = re.compile(c["pattern"])
        absent = c.get("expect") == "absent"
        seen = [b["id"] for b, v in finals if bool(rx.search(re.sub(r"\s+", " ", v["text"]))) != absent]
        rec = {"id": f"{jur}:{c['id']}", "jurisdiction": jur, "rule_type": c["rule_type"], "value": c["value"], "status": "present" if seen else "limited", "observed_in": seen}
        if absent:
            rec["observed_absent"] = True
        first = next(((b, v) for b, v in finals if b["id"] in seen and c["quote"] in re.sub(r"\s+", " ", v["text"])), None) if "quote" in c else None
        if first:
            rec["citation"] = {"code": "bill", "section": f"{first[0]['number']} {first[1]['version']}", "quote": c["quote"]}
            src_url, src_sha = first[1]["source_url"], first[1]["document_sha256"]
        else:
            src_url, src_sha = (finals[0][1]["source_url"], finals[0][1]["document_sha256"]) if finals else (BASE, None)
        rec["provenance"] = provenance(date, src_url, src_sha, None, "derived_from_official_text",
                                       f"convention observed in {len(seen)} official enacted bill(s) (final versions)" + ("; observed by absence" if absent else ""), source_id=SRC)
        rules.append(rec)
    return rules


def coverage_items(sections, bills, rules, reach, curated, cls) -> dict:
    have = {s["chapter"] for s in sections}
    zoning = [st for st in curated["statutes"] if st.get("zoning_enabling")]
    short = [st["chapter"] for st in zoning if sum(1 for s in sections if s["chapter"] == st["chapter"]) < st.get("min_sections", 1)]
    missing = [st["chapter"] for st in zoning if st["chapter"] not in have]
    zsecs = sum(1 for s in sections if s["chapter"] in {st["chapter"] for st in zoning})
    want = {b["number"] for b in curated["bills"]}
    got = {b["number"] for b in bills if b["versions"]}
    present = [r for r in rules if r["status"] == "present"]
    miss_types = drafting_core_missing(rules)
    stat = sum(1 for r in present if not r.get("observed_in"))
    obs = sum(1 for r in present if r.get("observed_in") and not r.get("observed_absent"))
    absent = sum(1 for r in present if r.get("observed_absent"))
    excluded = [r for r in reach if r["covered"] != "y"]
    return {
        "zoning_enabling_statutes": {"status": "present" if not missing and not short else ("partial" if zsecs else "not_collected"),
                                     "note": f"{zsecs} sections of RSA {', '.join(st['chapter'] for st in zoning)}" + (f"; missing {', '.join(missing)}" if missing else "")
                                     + (f"; fewer sections than expected in {', '.join(short)}" if short else "")},
        "enacted_reforms": enacted_item_nh(cls, bills),
        "introduced_bills": {"status": "present" if got == want else ("partial" if got else "not_collected"),
                             "note": f"{len(got)} of {len(want)} bills, {sum(len(b['versions']) for b in bills)} versions; {curated['bills_scope']}"},
        "drafting_rules": {"status": "present" if not miss_types else ("partial" if present else "limited"),
                           "note": f"{stat} rules stated by statute, {obs} conventions observed in official enacted bills, {absent} practice observed by absence"
                                   + (f"; missing {', '.join(miss_types)}" if miss_types else "") + f"; {curated['drafting_manual']}"},
        "reach_map": {"status": "present" if reach and (excluded or any(r.get("no_excluded_class") for r in reach)) else ("partial" if reach else "not_collected"),
                      "note": f"{len(reach)} rows by local government class; " + (f"not reached: {', '.join(r['local_government_class'] for r in excluded)}" if excluded
                                                                                  else "no class of local government is outside the zoning title (RSA 672:10, 674:16); home rule is procedural only (RSA 49-B:1)")},
    }


def enacted_item_nh(cls: list[dict], bills: list[dict]) -> dict:
    """Enacted reforms (§3a): clauses of enacted bills' final text and of current RSA sections amended since 2016."""
    en = [c for c in cls if c["enacted"]]
    if not en:
        return {"status": "not_collected", "note": "no enacted clause collected"}
    acts = sorted({c["source"] for c in en if c["source"].split(":")[1] != "RSA"})
    secs = sorted({c["source"] for c in en if c["source"].split(":")[1] == "RSA"})
    types = sorted({c["reform_type"] for c in en} - {"other"})
    return {"status": "present",
            "note": f"{len(en)} clauses: from the final text of {len(acts)} enacted bill(s) ({', '.join(a.split(':', 1)[1] for a in acts) or 'none'}) and from {len(secs)} current RSA sections enacted or amended since 2016 (source notes); reform types {', '.join(types)}"}


# --------------------------------------------------------------------------- commands


def _dl(gate: access.Gate, url: str, dest: Path, prov: dict, reuse: dict | None = None) -> dict:
    """Download (or, resuming an acquisition of the same date, reuse the file already downloaded with its recorded
    checksum and time) and record it in provenance."""
    old = (reuse or {}).get(dest.name)
    if old and old["url"] == url and dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest() == old["sha256"]:
        d = old
    else:
        d = gate.download(SRC, url, dest)
    prov["downloads"].append(d)
    if prov.get("_path"):  # recorded after every file, so a run that stops can be resumed
        Path(prov["_path"]).write_text(dumps({k: v for k, v in prov.items() if k != "_path"}))
    return {"page": dest.read_bytes().decode("utf-8", "replace"), "url": url, "sha256": d["sha256"], "retrieved_at": d["retrieved_at"]}


def cmd_acquire(date: str, resume: bool = False) -> int:
    sources_doc = json.loads(SOURCES.read_text())
    curated = json.loads(CURATED.read_text())
    out = OUT / date
    raw = out / "raw"
    refuse_existing(out)
    raw.mkdir(parents=True, exist_ok=True)
    gate = access.Gate()
    src = next(s for s in sources_doc["sources"] if s["id"] == SRC)
    prov = {"snapshot_date": date, "user_agent": access.http.USER_AGENT, "sources": [gate.check(src)], "downloads": []}  # terms and robots first
    prov["access_files"] = gate.archive(raw, src)  # the robots and terms files as read, byte for byte (D-201)
    reuse = {d["path"]: d for d in json.loads((out / "provenance.json").read_text())["downloads"]} if resume and (out / "provenance.json").exists() else {}
    prov["_path"] = str(out / "provenance.json")
    dl = lambda url, dest: _dl(gate, url, dest, prov, reuse)  # noqa: E731
    for st in curated["statutes"]:
        dl(st["url"], raw / f"rsa_{st['chapter']}.htm")
        print(f"RSA {st['chapter']}: done", flush=True)
    table = dl(curated["bill_table"]["url"], raw / "LSRs.txt")["page"]
    rows = lsr_rows(table)
    for spec in curated["bills"]:
        row = rows.get(spec["number"])
        if not row:
            raise ValueError(f"{spec['number']} is not in the General Court's bill table")
        slug = spec["number"].replace(" ", "").lower()
        status = dl(status_url(row), raw / f"{slug}_status.htm")["page"]
        docket = dl(docket_url(row), raw / f"{slug}_docket.htm")["page"]
        for v in parse_docket(docket)[1]:
            code = re.search(r"[?&]v=([A-Z0-9]+)", v["query"])
            dl(f"{BASE}/bill_status/legacy/bs2016/{v['query']}", raw / f"{slug}_text_{code.group(1)}.htm")
        if q := current_text_query(status):
            dl(f"{BASE}/bill_status/legacy/bs2016/{q}", raw / f"{slug}_text_current.htm")
        print(f"{spec['number']}: LSR {row['lsr_number']}, chapter {row['chapter']}", flush=True)
    prov.pop("_path")
    (out / "provenance.json").write_text(dumps(prov))
    return cmd_build(date)


def load_raw(date: str) -> tuple[dict, list[dict]]:
    """Statutes and bills from an acquisition's raw files, with the checksums and times provenance.json recorded."""
    curated = json.loads(CURATED.read_text())
    out = OUT / date
    raw = out / "raw"
    prov = json.loads((out / "provenance.json").read_text())
    by_path = {d["path"]: d for d in prov["downloads"]}

    def rec(name: str) -> dict:
        d = by_path[name]
        body = (raw / name).read_bytes()
        if hashlib.sha256(body).hexdigest() != d["sha256"]:
            raise ValueError(f"{name}: checksum differs from provenance.json")
        return {"page": body.decode("utf-8", "replace"), "url": d["url"], "sha256": d["sha256"], "retrieved_at": d["retrieved_at"]}

    statutes = {st["chapter"]: rec(f"rsa_{st['chapter']}.htm") for st in curated["statutes"]}
    rows = lsr_rows(rec("LSRs.txt")["page"])
    bills = []
    for spec in curated["bills"]:
        slug = spec["number"].replace(" ", "").lower()
        docket = rec(f"{slug}_docket.htm")
        versions = []
        for v in parse_docket(docket["page"])[1]:
            code = re.search(r"[?&]v=([A-Z0-9]+)", v["query"])
            versions.append({"version": v["version"], **rec(f"{slug}_text_{code.group(1)}.htm")})
        if f"{slug}_text_current.htm" in by_path:
            cur = rec(f"{slug}_text_current.htm")
            if not any(bill_text(v["page"]) == bill_text(cur["page"]) for v in versions):  # the current text, if no docket version holds it
                versions.append({"version": version_label(cur["page"]), **cur})
        bills.append({"number": spec["number"], "row": rows[spec["number"]], "status": rec(f"{slug}_status.htm"), "docket": docket, "versions": versions})
    return statutes, bills


def cmd_build(date: str) -> int:
    sources_doc = json.loads(SOURCES.read_text())
    curated = json.loads(CURATED.read_text())
    statutes, bills = load_raw(date)
    snap = build_snapshot(date, statutes, bills, sources_doc, curated)
    body = dumps(snap)
    out = OUT / date
    write_dated(out, body)
    (OUT / "latest.json").write_text(dumps({"snapshot_date": date, "snapshot": f"{date}/snapshot.json", "snapshot_sha256": sha(body)}))
    print(f"wrote {out.relative_to(ROOT)}/snapshot.json ({len(body):,} bytes); {len(snap['records']['clause'])} clauses; coverage tier: {snap['coverage']['tier']}")
    return 0


def cmd_fixture() -> int:
    """The committed fixture snapshot, from tiny extracts (offline). Date fixed so the file is byte-stable."""
    sources_doc = json.loads(SOURCES.read_text())
    curated = json.loads(CURATED.read_text())
    fx = json.loads((FIXTURES / "manifest.json").read_text())
    statutes = {ch: {"page": (FIXTURES / e["file"]).read_text(), "url": e["url"], "sha256": e["document_sha256"], "retrieved_at": e["retrieved"]} for ch, e in fx["statutes"].items()}
    rd = lambda e: {"page": (FIXTURES / e["file"]).read_text(), "url": e["url"], "sha256": e["document_sha256"], "retrieved_at": e["retrieved"]}  # noqa: E731
    bills = [{"number": b["number"], "row": b["row"], "status": rd(b["status"]), "docket": rd(b["docket"]),
              "versions": [{"version": v["version"], **rd(v)} for v in b["versions"]]} for b in fx["bills"]]
    curated = {**curated, "bills": [b for b in curated["bills"] if b["number"] in {x["number"] for x in fx["bills"]}],
               "statutes": [s for s in curated["statutes"] if s["chapter"] in fx["statutes"]]}
    snap = build_snapshot(fx["snapshot_date"], statutes, bills, sources_doc, curated, fixture=True)
    FIXTURE_OUT.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE_OUT.write_text(dumps(snap))
    print(f"wrote {FIXTURE_OUT}; {len(snap['records']['clause'])} clauses; coverage tier: {snap['coverage']['tier']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["acquire", "build", "fixture"])
    ap.add_argument("--label", "--date", dest="date", default=dt.date.today().isoformat(),
                    help="the snapshot's label, a date YYYY-MM-DD (--date is the former name)")
    ap.add_argument("--resume", action="store_true", help="acquire: reuse files this date's acquisition already downloaded (checksums checked)")
    a = ap.parse_args(argv)
    if a.command == "acquire":
        from pipeline.law.jurisdictions import record_status
        try:
            rc = cmd_acquire(a.date, a.resume)
        except Exception as exc:
            record_status("NH", a.date, False, f"acquire failed: {type(exc).__name__}: {exc}")
            raise
        record_status("NH", a.date, rc == 0, "acquire")
        return rc
    if a.command == "build":
        from pipeline.law.jurisdictions import record_status
        try:
            rc = cmd_build(a.date)
        except Exception as exc:
            record_status("NH", a.date, False, f"build failed: {type(exc).__name__}: {exc}")
            raise
        record_status("NH", a.date, rc == 0, "build")
        return rc
    return cmd_fixture()


if __name__ == "__main__":
    sys.exit(main())
