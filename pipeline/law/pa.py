"""Pennsylvania law corpus adapter (LAW-MOTOR-BUILD.md L2; D-186).

What:   acquire  checks terms and robots for every source (pipeline/law/access.py), then downloads from palegis.us:
                 the Municipalities Planning Code, Titles 53 and 1 of the Consolidated Statutes and the First Class City
                 Home Rule Act (whole PDFs), and for HB 2186, SB 1346, HB 2185, HB 2155 and HB 2109 the bill page and
                 every printer's number. Writes data/law/pa/<date>/ (raw/ PDFs and pages, snapshot.json,
                 provenance.json with every URL, size and SHA-256) and data/law/pa/latest.json. Not committed.
        fixture  builds the same snapshot from the tiny extracts in pipeline/law/tests/fixtures/ (offline) and writes
                 packages/law/fixtures/pa/snapshot_fixture.json, which the law package's tests read.
Why:    The corpus is acquired at run time with checksums and snapshot dates; only small fixtures are committed.
        Official legislative text only (no annotations or headnotes).
Inputs: pipeline/law/sources.json (terms), pipeline/law/pa_curated.json (scope, reach map, drafting rules).
Output: one snapshot in the law package's schema (packages/law/schemas/law-snapshot.schema.json).
Usage:  uv run python -m pipeline.law.pa acquire [--label YYYY-MM-DD] | fixture
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

from pipeline import release_archive
from pipeline.law import access, clauses, guard, text

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
SOURCES = HERE / "sources.json"
CURATED = HERE / "pa_curated.json"
OUT = ROOT / "data" / "law" / "pa"
FIXTURES = HERE / "tests" / "fixtures"
FIXTURE_OUT = ROOT / "packages" / "law" / "fixtures" / "pa" / "snapshot_fixture.json"
BASE = "https://www.palegis.us"
TERMS_REF = "pipeline/law/sources.json#"
PA_SOURCES = {"palegis", "lrb_drafting_manual", "openstates_bulk"}  # the sources this adapter uses or considered


def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def law_version() -> str:
    return json.loads((ROOT / "packages" / "law" / "package.json").read_text())["version"]


# --------------------------------------------------------------------------- bill pages


def bill_page_url(c: dict, slug: str) -> str:
    return f"{BASE}/legislation/bills/{c['session']['year']}/{slug}"


def parse_bill_page(page: str, number: str, c: dict) -> dict:
    """Title, prime sponsor (name as printed), session, printer's numbers and status history from a bill page."""
    vis = access.visible_text(page)
    kind, num = number.split()
    pns = sorted({int(m) for m in re.findall(rf"/legislation/bills/text/PDF/{c['session']['year']}/{c['session']['ind']}/{kind}{num}/PN(\d+)", page)})
    title = re.search(r"(An Act .+?)\s+(?:Co-Sponsorship Memo|Current Text|Prime Sponsor|Print History)", vis)
    prime = re.search(r"Prime Sponsor (?:Representative|Senator) (.+?) [A-Z] (?:House|Senate) District", vis)
    session = re.search(r"(\d{4}-\d{4} Regular Session)", vis)
    history: list[dict] = []
    block = page[page.find('id="collapseActions"'):]
    block = block[:block.find("</table>")]
    version = None
    for row in re.findall(r"(?s)<tr>(.*?)</tr>", block):
        cells = re.findall(r"(?s)<td[^>]*>(.*?)</td>", row)
        if len(cells) < 2:
            continue
        pn = re.sub(r"\D", "", access.visible_text(cells[0]))
        version = f"PN {pn}" if pn else version
        action = re.sub(r"\s+,", ",", access.visible_text(cells[1]))
        if action:
            history.append({"version": version, "action": action})
    return {"title": title.group(1) if title else number, "prime": prime.group(1) if prime else None,
            "session": session.group(1) if session else c["session"]["name"], "pns": pns, "history": history}


# --------------------------------------------------------------------------- snapshot


def in_scope(sec: dict, scope: dict) -> bool:
    return scope.get("all") or sec["chapter"] in scope.get("chapters", []) or sec["section"] in scope.get("sections", [])


def provenance(date: str, source_url: str, doc_sha: str | None, retrieved: str | None, confidence: str, note: str | None = None, source_id: str = "palegis") -> dict:
    p = {"snapshot_date": date, "source_id": source_id, "source_url": source_url, "terms_ref": TERMS_REF + source_id, "confidence": confidence}
    if retrieved:
        p["retrieved_at"] = retrieved
    if doc_sha:
        p["document_sha256"] = doc_sha
    if note:
        p["confidence_note"] = note
    return p


def cited_source(c: dict, sections: list[dict], bills: list[dict]) -> tuple[str, str | None]:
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


CORE_DRAFTING = ("effective_date", "severability", "definitions", "amendment_marking", "title", "format")
RULING = ("D-186: Pennsylvania counts as Full once L3 adds its enacted reforms, with drafting rules from "
          "1 Pa.C.S. plus conventions observed in official enacted bills, and the LRB drafting manual disclosed as limited "
          "(robots file blocks automated access). D-186: use 101 Pa. Code Subparts C and D (B as reference) from "
          "pacodeandbulletin.gov if its robots and terms allow, else this fallback; re-checked 2026-10-18: robots disallows all agents, so the fallback applies.")


def uncurated_acts(sections: list[dict], curated: dict) -> list[tuple[int, int]]:
    """(year, act number) of acts from 2016 on that the MPC's history notes name but pa_curated.json does not list."""
    listed = {(a["year"], a["act"]) for a in curated["enacted_acts"]["acts"]}
    noted = {(int(y), int(n)) for s in sections if s["code"] == "MPC" for y, n in re.findall(r"(\d{4}), P\.L\.\s?\d+, No\.\s?(\d+)", s["text"]) if int(y) >= 2016}
    return sorted(noted - listed)


def act_record(jur: str, a: dict, date: str) -> dict:
    """A bill record for one enacted act (its official text from palegis.us): number from the act's own text."""
    t = a["text"]
    num = re.search(r"\b(SB|HB) (\d+)\b", t)
    if not num:
        raise ValueError(f"Act {a['year']}-{a['act']}: no bill number in its text; add it to pa_curated.json rather than guess")
    head = re.search(r"^(.*?) Cl\. \d+", t)
    return {"id": f"{jur}:{a['year']}:Act{a['act']}", "jurisdiction": jur, "session": f"{a['year']} session",
            "number": f"{num.group(1)} {num.group(2)}", "title": (head.group(1) if head else f"Act {a['year']}-{a['act']}").strip(),
            "status_history": [{"version": f"Act {a['year']}-{a['act']}", "action": f"Enacted: Act {a['year']}-{a['act']}"}], "sponsors": {"prime": None},
            "versions": [{"version": f"Act {a['year']}-{a['act']}", "source_url": a["url"], "document_sha256": a["sha256"], "text_sha256": sha(t),
                          "lines": max(1, t.count(". ")), "text": t, "amends": [], "adds": []}],
            "tags": [], "enacted": True,
            "provenance": provenance(date, a["url"], a["sha256"], a.get("retrieved_at"), "official_text", "enacted act as published by the General Assembly")}


def conventions(jur: str, acts: list[dict], specs: list[dict], date: str) -> list[dict]:
    """Drafting conventions observed in the official enacted acts (Paul, 2026-10-18): each lists the acts it was found
    in (or, for a convention of absence, the acts that lack the pattern) and cites one of them by a quote."""
    out = []
    for c in specs:
        rx = re.compile(c["pattern"])
        seen = [a["id"] for a in acts if bool(rx.search(a["versions"][0]["text"])) != (c.get("expect") == "absent")]
        rec = {"id": f"{jur}:{c['id']}", "jurisdiction": jur, "rule_type": c["rule_type"], "value": c["value"],
               "status": "present" if seen else "limited", "observed_in": seen}
        if c.get("expect") == "absent":
            rec["observed_absent"] = True
        if "citation" in c:
            rec["citation"] = c["citation"]
        else:
            first = next((a for a in acts if a["id"] in seen and c["quote"] in a["versions"][0]["text"]), None)
            if first:
                rec["citation"] = {"code": "bill", "section": f"{first['number']} {first['versions'][0]['version']}", "quote": c["quote"]}
        rec["_cites_act"] = "citation" not in c
        out.append(rec)
    return out


def build_snapshot(date: str, statutes: dict[str, dict], bills: list[dict], sources_doc: dict, curated: dict, fixture: bool = False,
                   acts: list[dict] | None = None) -> dict:
    """statutes: code -> {text, url, sha256, retrieved_at}; bills: [{number, page, page_url, versions: [{pn, url, sha256,
    retrieved_at, lines}]}]; acts: [{year, act, url, sha256, retrieved_at, text}] (enacted acts). Returns the snapshot."""
    jur = curated["jurisdiction"]["abbr"]
    sections = []
    for st in curated["statutes"]:
        got = statutes.get(st["code"])
        if not got:
            continue
        parsed = text.mpc_sections(got["text"]) if st["kind"] == "unconsolidated" else text.consolidated_sections(got["text"])
        for s in parsed:
            if not in_scope(s, st["scope"]):
                continue
            body = guard.clean(s["text"], f"{st['code']} {s['section']}")  # editorial notes (Compiler's Note, Cross References) are not statute text
            if (bad := guard.forbidden(body)):
                raise ValueError(f"{st['code']} {s['section']}: {bad!r} left in the statute text")
            sections.append({"id": f"{jur}:{st['code']}:{s['section']}", "jurisdiction": jur, "code": st["code"], "title": st["title"],
                             "chapter": (s["chapter"] or "").rstrip(".") or None, "section": s["section"], "heading": s["heading"], "text": body,
                             "text_sha256": sha(body), "effective": s["effective"],
                             "provenance": provenance(date, got["url"], got.get("sha256"), got.get("retrieved_at"), "official_text",
                                                      "section split from the official PDF's text by heading (pipeline/law/text.py)")})
    known = {(s["code"], s["section"]) for s in sections}
    bill_recs = []
    for b in bills:
        spec = next(x for x in curated["bills"] if x["number"] == b["number"])
        meta = parse_bill_page(b["page"], b["number"], curated)
        versions = []
        for v in b["versions"]:
            run = text.plain(v["lines"])
            cites = [n for n in text.bill_cites(run, spec["amends"]) if not (spec["amends"] == "MPC" and float(n) < 100)]
            versions.append({"version": f"PN {v['pn']}", "source_url": v["url"], "document_sha256": v["sha256"], "text_sha256": sha(v["lines"]),
                             "lines": len(v["lines"].splitlines()), "text": v["lines"],
                             "amends": [f"{spec['amends']} {n}" for n in cites if (spec["amends"], n) in known],
                             "adds": [f"{spec['amends']} {n}" for n in cites if (spec["amends"], n) not in known]})
        bill_recs.append({"id": f"{jur}:{meta['session'][:9]}:{b['number'].replace(' ', '')}", "jurisdiction": jur, "session": meta["session"], "number": b["number"],
                          "title": meta["title"], "status_history": meta["history"], "sponsors": {"prime": meta["prime"]}, "versions": versions,
                          "tags": spec["tags"], "enacted": False,
                          "provenance": provenance(date, b["page_url"], b.get("page_sha256"), b.get("retrieved_at"), "official_text",
                                                   "title, sponsor and history read from the official bill page; 'amends'/'adds' are sections the text names, split by whether the snapshot holds them")})
    act_recs = [act_record(jur, a, date) for a in (acts or [])]
    for r in act_recs:
        r["tags"] = sorted({c["reform_type"] for c in clauses.clauses_from(r["versions"][0]["text"], "pa_mpc", keep_all=True)})
    if not fixture and (missing := uncurated_acts(sections, curated)):  # every act since 2016 in the MPC's history notes is collected
        raise ValueError(f"MPC history notes name acts not in pa_curated.json enacted_acts: {missing}")
    bill_recs = bill_recs + act_recs
    cls = pa_clauses(sections, bill_recs, curated)
    lrb = next(s for s in sources_doc["sources"] if s["id"] == "lrb_drafting_manual")
    rules = []
    for r in curated["drafting_rules"]:
        rec = {"id": f"{jur}:{r['id']}", "jurisdiction": jur, "rule_type": r["rule_type"], "value": r["value"], "status": r["status"]}
        if r["status"] == "present":
            src_url, src_sha = cited_source(r["citation"], sections, bill_recs)
            rec["citation"] = r["citation"]
            rec["provenance"] = provenance(date, src_url, src_sha, None, "derived_from_official_text", "rule stated by the statute itself; quote checked against the snapshot")
        else:
            rec["provenance"] = provenance(date, lrb["terms_url"], None, None, "judgment", lrb["limited_reason"], source_id="lrb_drafting_manual")
        rules.append(rec)
    for r in curated.get("drafting_rules_entered_by_paul", {}).get("rules", []):  # hook: Paul's own reading of 101 Pa. Code
        rules.append({"id": f"{jur}:{r['id']}", "jurisdiction": jur, "rule_type": r["rule_type"], "value": r["value"], "status": "present",
                      "citation": {"code": "101 Pa. Code", "section": r["section"]}, "entered_by": "the project lead from personal reading",
                      "provenance": provenance(date, lrb["terms_url"], None, None, "judgment",
                                               "entered by the project lead from personal reading of 101 Pa. Code; no text of the manual is stored, so the citation is not checked against a snapshot",
                                               source_id="lrb_drafting_manual")})
    for rec in conventions(jur, act_recs, curated.get("drafting_conventions", []), date):
        via_act = rec.pop("_cites_act")
        if "citation" in rec:
            src_url, src_sha = cited_source(rec["citation"], sections, bill_recs)
        else:
            src_url, src_sha = lrb["terms_url"], None
        rec["provenance"] = provenance(date, src_url, src_sha, None, "derived_from_official_text",
                                       f"convention observed in {len(rec['observed_in'])} official enacted act(s)" + ("" if via_act else "; cited to the statute that sets the default") + "; project decision D-186")
        rules.append(rec)
    reach = []
    for r in curated["reach"]:
        rec = {"id": f"{jur}:{r['id']}", "jurisdiction": jur, **{k: r[k] for k in ("local_government_class", "statute", "covered", "basis", "citation") if k in r}}
        for k in ("examples", "home_rule_caveat", "caveat_citation", "decision", "modeled_reading", "conditional", "optional"):
            if k in r:
                rec[k] = r[k]
        src_url, src_sha = cited_source(r["citation"], sections, bill_recs)
        uncertain = r["covered"] == "uncertain"
        rec["provenance"] = provenance(date, src_url, src_sha, None, "project_reading" if uncertain else "derived_from_official_text",
                                       f"reach uncertain on the cited definition; the model runs the project reading ({r.get('decision', 'no decision recorded')}), not a court decision"
                                       if uncertain else "reach read from the cited definition")
        reach.append(rec)
    srcs = [{"id": s["id"], "access": s["access"], "terms_url": s["terms_url"], "terms_checked": s["terms_checked"],
             "terms_page_sha256": s.get("terms_page_sha256"), "robots_result": s["robots_result"],
             **({"reason": s["limited_reason"]} if s.get("limited_reason") else {})} for s in sources_doc["sources"]]
    curated = {**curated, "_lrb_robots": lrb["robots_quote"]}
    items = coverage_items(sections, bill_recs, rules, reach, curated, cls)
    return {"schema_version": 1, "kind": "glassbox.law_snapshot", "jurisdiction": curated["jurisdiction"], "snapshot_date": date,
            "law_package_version": law_version(), **({"fixture": True, "note": "FIXTURE: built from tiny extracts of the official texts; not the corpus."} if fixture else {}),
            "sources": srcs, "records": {"statute_section": sections, "bill": bill_recs, "clause": cls, "drafting_rule": rules, "reach": reach, "loophole": []},
            "coverage": {"tier": coverage_tier(items), "items": items, "reading": RULING}}


def pa_clauses(sections: list[dict], bills: list[dict], curated: dict) -> list[dict]:
    """Clause library entries (L3) for Pennsylvania: every version of the collected bills (introduced, not enacted)
    and the enacted acts' own text (every clause kept: the acts amend the zoning-enabling law)."""
    jur = curated["jurisdiction"]["abbr"]
    out: list[dict] = []
    for b in bills:
        if b["enacted"]:
            v = b["versions"][0]
            yr = int(b["session"][:4])
            for c in clauses.records(jur, b["id"], v["version"], text.plain(v["text"]), "pa_mpc", yr, True, b["provenance"], keep_all=True):
                c["source_version"] = v["version"]
                out.append(c)
            continue
        spec = next(x for x in curated["bills"] if x["number"] == b["number"])
        style = "pa_mpc" if spec["amends"] == "MPC" else "pa_title"
        for v in b["versions"]:
            acts = [h["action"] for h in b["status_history"] if h["version"] == v["version"]]
            yr = next((int(y) for a in acts for y in re.findall(r"\b(20\d\d)\b", a)), curated["session"]["year"])
            prov = {**b["provenance"], "source_url": v["source_url"], "document_sha256": v["document_sha256"]}
            for c in clauses.records(jur, b["id"], v["version"], text.plain(v["text"]), style, yr, False, prov):
                c["source_version"] = v["version"]
                out.append(c)
    return out


def coverage_items(sections, bills, rules, reach, curated, cls=()) -> dict:
    codes = {s["code"] for s in sections}
    have = {(s["code"], s["section"]) for s in sections}
    zoning_codes = [st for st in curated["statutes"] if st.get("zoning_enabling")]
    missing = [f"{st['code']} {n}" for st in curated["statutes"] for n in st["scope"].get("sections", []) if (st["code"], n) not in have]
    short = [st["code"] for st in zoning_codes if sum(1 for s in sections if s["code"] == st["code"]) < st.get("min_sections", 1)]
    zsecs = sum(1 for s in sections if s["code"] in {st["code"] for st in zoning_codes})
    want_bills = {b["number"] for b in curated["bills"]}
    have_bills = {b["number"] for b in bills if b["versions"] and not b.get("enacted")}
    classes = {r["local_government_class"] for r in reach}
    zcodes = {st["code"] for st in zoning_codes}
    zoning = ("present" if zcodes <= codes and not missing and not short else ("partial" if codes & zcodes else "not_collected"))
    present_rules = [r for r in rules if r["status"] == "present"]
    return {
        "zoning_enabling_statutes": {"status": zoning, "note": f"{zsecs} sections ({', '.join(sorted(zcodes & codes))})"
                                     + (f"; missing {', '.join(missing)}" if missing else "") + (f"; fewer sections than expected in {', '.join(short)}" if short else "")},
        "enacted_reforms": enacted_item(cls),
        "introduced_bills": {"status": "present" if have_bills == want_bills else ("partial" if have_bills else "not_collected"),
                             "note": f"{len(have_bills)} of {len(want_bills)} bills, {sum(len(b['versions']) for b in bills if not b.get('enacted'))} printer's numbers"},
        "drafting_rules": drafting_item(rules, curated.get("_lrb_robots", "")),
        "reach_map": {"status": "present" if {"city of the first class", "city of the second class"} <= classes else ("partial" if reach else "not_collected"),
                      "note": f"{len(reach)} rows: MPC, SB 1346, HB 2186 and HB 2185 by local government class, first- and second-class cities included"},
    }


def drafting_core_missing(rules: list[dict]) -> list[str]:
    """Core rule types (CORE_DRAFTING) that no present rule covers."""
    covered = {r["rule_type"] for r in rules if r["status"] == "present"}
    return [t for t in CORE_DRAFTING if t not in covered]


def drafting_item(rules: list[dict], lrb_robots: str = "") -> dict:
    """Present when present rules cover every core type (CORE_DRAFTING); the limited LRB manual stays listed."""
    present = [r for r in rules if r["status"] == "present"]
    missing = drafting_core_missing(rules)
    status = "present" if not missing else ("partial" if present else "limited")
    stat = sum(1 for r in present if r.get("citation", {}).get("code") == "1 Pa.C.S." and not r.get("observed_in"))
    obs = sum(1 for r in present if r.get("observed_in") and not r.get("observed_absent"))
    absent = sum(1 for r in present if r.get("observed_absent"))
    paul = sum(1 for r in present if r.get("entered_by"))
    return {"status": status, "note": f"{stat} rules from 1 Pa.C.S., {obs} conventions observed in official enacted acts, {absent} practice observed by absence"
            + (f", {paul} entered by the project lead from personal reading of 101 Pa. Code" if paul else "")
            + (f"; missing {', '.join(missing)}" if missing else "")
            + "; 101 Pa. Code Subparts B, C and D (the LRB's procedure, drafting and style manuals) are limited, robots: " + (lrb_robots or "disallowed")}


def enacted_item(cls) -> dict:
    """Enacted reforms (§3a): present when enacted clauses from the official text of enacted acts are collected."""
    en = [c for c in cls if c["enacted"]]
    if not en:
        return {"status": "not_collected", "note": "no enacted clause collected"}
    types = sorted({c["reform_type"] for c in en} - {"other"})
    acts = sorted({c["source"] for c in en})
    return {"status": "present",
            "note": f"{len(en)} clauses from {len(acts)} enacted act(s) ({', '.join(a.split(':', 1)[1] for a in acts)}): "
                    + (f"reform types {', '.join(types)}" if types else "procedural amendments of the zoning-enabling law; no housing reform type (ADU, middle housing, parking, lot size ...) found in them")}


def coverage_tier(items: dict) -> str:
    """§3d. Full: zoning-enabling statutes + enacted reforms + drafting rules + reach map all present. Bills only: bills
    and none of those four. Limited: nothing present and something blocked. Otherwise partial."""
    four = [items[k]["status"] for k in ("zoning_enabling_statutes", "enacted_reforms", "drafting_rules", "reach_map")]
    if all(s == "present" for s in four):
        return "full"
    if any(s in ("present", "partial") for s in four):
        return "partial"
    if items["introduced_bills"]["status"] in ("present", "partial"):
        return "bills_only"
    return "limited"


def dumps(o) -> str:
    return json.dumps(o, indent=1, ensure_ascii=False) + "\n"


# --------------------------------------------------------------------------- commands


def write_dated(out: Path, body: str) -> None:
    """Write a dated snapshot.json. One that exists for the same date is never overwritten with other content (D-201):
    a dated snapshot is history. Rewriting identical bytes is allowed; to rebuild after a code change, build into
    another folder (make law-replicate) or under a new label."""
    f = out / "snapshot.json"
    if f.exists() and f.read_text() != body:
        raise FileExistsError(f"{f} exists for this date and differs: a dated snapshot is never overwritten "
                              "(re-pull under a new --label, or build into another folder with make law-replicate)")
    out.mkdir(parents=True, exist_ok=True)
    f.write_text(body)


def refuse_existing(out: Path) -> None:
    """Before an acquisition writes anything (raw files, provenance): a dated folder that already holds a snapshot is
    history and is not re-acquired into (D-201); use a new --label."""
    if (out / "snapshot.json").exists():
        raise FileExistsError(f"{out}/snapshot.json exists: a dated snapshot is never re-acquired in place (use a new --label)")


def cmd_acquire(date: str) -> int:
    sources_doc = json.loads(SOURCES.read_text())
    curated = json.loads(CURATED.read_text())
    out = OUT / date
    raw = out / "raw"
    refuse_existing(out)
    raw.mkdir(parents=True, exist_ok=True)
    gate = access.Gate()
    prov = {"snapshot_date": date, "user_agent": access.http.USER_AGENT, "sources": [], "downloads": []}
    for src in sources_doc["sources"]:  # terms and robots first, before any download
        if src["id"] not in PA_SOURCES:
            continue  # other jurisdictions' sources are checked by their own adapters
        if src["access"] == "automated":
            prov["sources"].append(gate.check(src))
        else:
            prov["sources"].append({"id": src["id"], "access": src["access"], "reason": src["limited_reason"], "downloaded": False})
    # The robots and terms files as read, byte for byte (D-201).
    prov["access_files"] = [x for src in sources_doc["sources"] if src["id"] in PA_SOURCES and src["access"] == "automated" for x in gate.archive(raw, src)]
    statutes = {}
    for st in curated["statutes"]:
        dest = raw / (re.sub(r"[^A-Za-z0-9]+", "_", st["code"]).strip("_") + ".pdf")
        d = gate.download("palegis", st["url"], dest)
        prov["downloads"].append(d)
        statutes[st["code"]] = {"text": text.pdf_text(dest), "url": st["url"], "sha256": d["sha256"], "retrieved_at": d["retrieved_at"]}
        print(f"{st['code']}: {d['bytes']:,} bytes, sha256 {d['sha256'][:12]}")
    bills = []
    for spec in curated["bills"]:
        url = bill_page_url(curated, spec["slug"])
        page_bytes = gate.fetch("palegis", url)
        (raw / f"{spec['slug']}.html").write_bytes(page_bytes)
        page = page_bytes.decode("utf-8", "replace")
        retrieved = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        release_archive.record("palegis", f"{spec['slug']}.html", data=page_bytes, url=url, downloaded_at=retrieved)  # Paul, 2026-10-21
        prov["downloads"].append({"source_id": "palegis", "url": url, "path": f"{spec['slug']}.html", "bytes": len(page_bytes),
                                  "sha256": hashlib.sha256(page_bytes).hexdigest(), "retrieved_at": retrieved})
        meta = parse_bill_page(page, spec["number"], curated)
        versions = []
        for pn in meta["pns"]:
            kind, num = spec["number"].split()
            vurl = f"{BASE}/legislation/bills/text/PDF/{curated['session']['year']}/{curated['session']['ind']}/{kind}{num}/PN{pn}"
            dest = raw / f"{spec['slug']}_PN{pn}.pdf"
            d = gate.download("palegis", vurl, dest)
            prov["downloads"].append(d)
            versions.append({"pn": pn, "url": vurl, "sha256": d["sha256"], "retrieved_at": d["retrieved_at"], "lines": text.bill_lines(dest)})
        bills.append({"number": spec["number"], "page": page, "page_url": url, "page_sha256": hashlib.sha256(page_bytes).hexdigest(), "retrieved_at": retrieved, "versions": versions})
        print(f"{spec['number']}: printer's numbers {', '.join(map(str, meta['pns']))}")
    acts = []
    for a in curated["enacted_acts"]["acts"]:
        dest = raw / f"act_{a['year']}_{a['act']}.pdf"
        d = gate.download("palegis", a["url"], dest)
        prov["downloads"].append(d)
        acts.append({**a, "sha256": d["sha256"], "retrieved_at": d["retrieved_at"], "text": text.running_text(dest)})
        print(f"Act {a['year']}-{a['act']}: {d['bytes']:,} bytes")
    snap = build_snapshot(date, statutes, bills, sources_doc, curated, acts=acts)
    body = dumps(snap)
    write_dated(out, body)
    prov["snapshot_sha256"] = sha(body)
    (out / "provenance.json").write_text(dumps(prov))
    (OUT / "latest.json").write_text(dumps({"snapshot_date": date, "snapshot": f"{date}/snapshot.json", "snapshot_sha256": sha(body)}))
    print(f"wrote {out.relative_to(ROOT)}/snapshot.json ({len(body):,} bytes); coverage tier: {snap['coverage']['tier']}")
    return 0


def main_acquire(date: str) -> int:
    """cmd_acquire with its outcome recorded for law-health (a failure shows the stored snapshot as stale)."""
    from pipeline.law.jurisdictions import record_status
    try:
        rc = cmd_acquire(date)
    except Exception as exc:
        record_status("PA", date, False, f"acquire failed: {type(exc).__name__}: {exc}")
        raise
    record_status("PA", date, rc == 0, "acquire")
    return rc


def cmd_fixture() -> int:
    """The committed fixture snapshot, from tiny extracts (offline). Date fixed so the file is byte-stable."""
    sources_doc = json.loads(SOURCES.read_text())
    curated = json.loads(CURATED.read_text())
    fx = json.loads((FIXTURES / "manifest.json").read_text())
    statutes = {code: {"text": (FIXTURES / e["file"]).read_text(), "url": e["url"], "sha256": e["document_sha256"], "retrieved_at": e["retrieved"]}
                for code, e in fx["statutes"].items()}
    bills = [{"number": b["number"], "page": (FIXTURES / b["page"]).read_text(), "page_url": b["page_url"], "retrieved_at": b["retrieved"],
              "page_sha256": b["page_document_sha256"],
              "versions": [{"pn": v["pn"], "url": v["url"], "sha256": v["document_sha256"], "retrieved_at": b["retrieved"], "lines": (FIXTURES / v["file"]).read_text()} for v in b["versions"]]}
             for b in fx["bills"]]
    curated = {**curated, "bills": [b for b in curated["bills"] if b["number"] in {x["number"] for x in fx["bills"]}]}
    acts = [{**a, "sha256": a["document_sha256"], "retrieved_at": a["retrieved"], "text": (FIXTURES / a["file"]).read_text().strip()} for a in fx.get("acts", [])]
    snap = build_snapshot(fx["snapshot_date"], statutes, bills, sources_doc, curated, fixture=True, acts=acts)
    FIXTURE_OUT.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE_OUT.write_text(dumps(snap))
    print(f"wrote {FIXTURE_OUT}; coverage tier: {snap['coverage']['tier']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["acquire", "fixture"])
    ap.add_argument("--label", "--date", dest="date", default=dt.date.today().isoformat(),
                    help="the snapshot's label, a date YYYY-MM-DD (--date is the former name)")
    a = ap.parse_args(argv)
    return main_acquire(a.date) if a.command == "acquire" else cmd_fixture()


if __name__ == "__main__":
    sys.exit(main())
