"""Reference-state enacted reforms for the clause library (LAW-MOTOR-BUILD.md L3; D-186).

What:   acquire  for each state in pipeline/law/reference_curated.json whose source is automated: terms and robots
                 first (pipeline/law/access.py), then each document from the legislature's own site (session or
                 chaptered law PDFs; for Montana the current code section pages with their history
                 notes). Splits each into clauses (pipeline/law/clauses.py) and writes one snapshot per state,
                 data/law/<st>/<date>/ (raw files, snapshot.json, provenance.json) and data/law/<st>/latest.json.
                 States whose source is limited get a snapshot with no records and tier "limited".
                 (New Hampshire has its own adapter since L7: pipeline/law/nh.py.)
        fixture  the same from tiny extracts in pipeline/law/tests/fixtures/reference/ (offline) ->
                 packages/law/fixtures/reference/snapshot_<st>_fixture.json.
Why:    Clauses from enacted reforms in other states are the second and third choice of the starter-bill generator
        (§4b); every clause keeps state, year, document and section.
Usage:  uv run python -m pipeline.law.states acquire [--label YYYY-MM-DD] [--only WA,OR] | fixture
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

from pipeline.law import access, clauses, guard
from pipeline.law.text import running_text as pdf_running_text, strip_line_numbers  # noqa: F401 (re-exported for tests)
from pipeline.law.pa import ROOT, SOURCES, coverage_tier, dumps, law_version, provenance, refuse_existing, sha, write_dated

HERE = Path(__file__).resolve().parent
CURATED = HERE / "reference_curated.json"
FIXTURES = HERE / "tests" / "fixtures" / "reference"
FIXTURE_OUT = ROOT / "packages" / "law" / "fixtures" / "reference"


def code_page(page: str, code: str, section: str) -> dict:
    """Heading, body and history note of an MCA or RSA section page."""
    t = access.visible_text(page)
    if code == "MCA":
        i = t.rfind(f"{section} . ")
        body = t[i + len(section) + 3:] if i >= 0 else t
        hist_i, end_i = body.find("History:"), body.find("Disclaimer:")
        history = body[hist_i + 8:end_i if end_i > 0 else None].strip() if hist_i >= 0 else ""
        body = body[:hist_i if hist_i >= 0 else None].strip()
        m = re.match(r"(?:\((?:Temporary|Effective [^)]*)\) )?(.+?)\.\s", body)
    else:  # RSA
        i = t.rfind(f"Section {section} ")
        body = t[i + len(f"Section {section} "):] if i >= 0 else t
        body = body.replace("-->", " ").strip()
        hist_i = body.rfind("Source.")
        history = body[hist_i + 7:].strip() if hist_i >= 0 else ""
        body = re.sub(r"\s+", " ", body[:hist_i if hist_i >= 0 else None]).strip()
        m = re.match(rf"(?:{re.escape(section)} )?(.+?)\.\s", body)
    return {"heading": m.group(1) if m else section, "body": re.sub(r"\s+", " ", body).strip(), "history": history}


def years(history: str, code: str) -> list[int]:
    rx = r"L\. (\d{4})" if code == "MCA" else r"(?:^|[.;]\s*)(\d{4}),"
    return sorted({int(y) for y in re.findall(rx, history)})


def first_sentence(t: str) -> str:
    m = re.match(r"(.+?[.;])(\s|$)", t)
    return m.group(1) if m else t


def build_state(state: dict, fetched: dict[str, dict], sources_doc: dict, date: str, fixture: bool = False) -> dict:
    """fetched: doc id -> {url, sha256, retrieved_at, text (session law) | page (code section)}."""
    jur = state["abbr"]
    src = next(s for s in sources_doc["sources"] if s["id"] == state["source"])
    sections, bills, cls = [], [], []
    for d in state["docs"]:
        got = fetched.get(d["id"])
        if not got:
            continue
        prov = provenance(date, got["url"], got["sha256"], got["retrieved_at"], "official_text", source_id=src["id"])
        if d["kind"] == "session_law":
            rid = f"{jur}:{d['year']}:{d['number'].replace(' ', '')}"
            text = got["text"]
            cs = clauses.records(jur, rid, "", text, d["style"], d["year"], True, prov)
            bills.append({"id": rid, "jurisdiction": jur, "session": f"{d['year']} session", "number": d["number"], "title": d["title"],
                          "status_history": [{"version": "enacted", "action": f"Enacted: {d['law']}"}], "sponsors": {"prime": None},
                          "versions": [{"version": "enacted", "source_url": got["url"], "document_sha256": got["sha256"], "text_sha256": sha(text),
                                        "lines": max(1, text.count(". ")), "text": text, "amends": [], "adds": []}],
                          "tags": sorted({c["reform_type"] for c in cs if c["reform_type"] != "other"}), "enacted": True,
                          "provenance": {**prov, "confidence_note": "enacted text as published by the legislature"}})
        else:
            cp = code_page(got["page"], d["code"], d["section"])
            cp["body"] = guard.clean(cp["body"], f"{d['code']} {d['section']}")  # editorial notes are not statute text
            if (bad := guard.forbidden(cp["body"])):
                raise ValueError(f"{d['code']} {d['section']}: {bad!r} left in the statute text")
            ys = [y for y in years(cp["history"], d["code"]) if y >= 2016]
            rid = f"{jur}:{d['code']}:{d['section']}"
            sections.append({"id": rid, "jurisdiction": jur, "code": d["code"], "title": None, "chapter": None, "section": d["section"],
                             "heading": cp["heading"], "text": cp["body"], "text_sha256": sha(cp["body"]), "effective": cp["history"] or None,
                             "provenance": {**prov, "confidence_note": "current code section; body and history note split from the official page"}})
            if ys:  # an enacted reform since 2016 only if the history note shows an enactment or amendment from 2016 on
                cls += clauses.records(jur, rid, f"{d['code']} {d['section']}", cp["body"], "single", max(ys), True, prov,
                                       note=f"current text of a section enacted or amended in {', '.join(map(str, ys))} (history note); not the amending act's own text")
        if d["kind"] == "session_law":
            cls += cs
    srcs = [{"id": s["id"], "access": s["access"], "terms_url": s["terms_url"], "terms_checked": s["terms_checked"],
             "terms_page_sha256": s.get("terms_page_sha256"), "robots_result": s["robots_result"],
             **({"reason": s["limited_reason"]} if s.get("limited_reason") else {})} for s in sources_doc["sources"] if s["id"] == src["id"]]
    blocked = src["access"] != "automated"
    enacted = [c for c in cls if c["enacted"]]
    items = {
        "zoning_enabling_statutes": {"status": "limited" if blocked else ("partial" if sections else "not_collected"),
                                     "note": "only the code sections that hold collected reforms" if sections else ("source limited: " + first_sentence(src.get("limited_reason", "")) if blocked else "not collected for reference states")},
        "enacted_reforms": {"status": "limited" if blocked else ("present" if enacted else "not_collected"),
                            "note": (f"{len(enacted)} clauses from {len({c['source'] for c in enacted})} of {len(fetched)} documents fetched" if not blocked else "source limited (pipeline/law/sources.json#" + src["id"] + ")")},
        "introduced_bills": {"status": "not_collected", "note": "reference states: enacted reforms only"},
        "drafting_rules": {"status": "not_collected", "note": "reference states: not collected in L3"},
        "reach_map": {"status": "not_collected", "note": "reference states: not collected in L3"},
    }
    return {"schema_version": 1, "kind": "glassbox.law_snapshot", "jurisdiction": {"state_fips": state["state_fips"], "abbr": jur, "name": state["name"]},
            "snapshot_date": date, "law_package_version": law_version(),
            **({"fixture": True, "note": "FIXTURE: built from tiny extracts of the official texts; not the corpus."} if fixture else {}),
            "sources": srcs, "records": {"statute_section": sections, "bill": bills, "clause": cls, "drafting_rule": [], "reach": [], "loophole": []},
            "coverage": {"tier": coverage_tier(items), "items": items}}


def cmd_acquire(date: str, only: set[str] | None) -> int:
    sources_doc = json.loads(SOURCES.read_text())
    cur = json.loads(CURATED.read_text())
    gate = access.Gate()
    for state in cur["states"]:
        if only and state["abbr"] not in only:
            continue
        src = next(s for s in sources_doc["sources"] if s["id"] == state["source"])
        out = ROOT / "data" / "law" / state["abbr"].lower() / date
        raw = out / "raw"
        refuse_existing(out)
        raw.mkdir(parents=True, exist_ok=True)
        prov = {"snapshot_date": date, "user_agent": access.http.USER_AGENT, "sources": [], "downloads": []}
        fetched: dict[str, dict] = {}
        if src["access"] == "automated":
            prov["sources"].append(gate.check(src))  # terms and robots first
            prov["access_files"] = gate.archive(raw, src)  # the robots and terms files as read, byte for byte (D-200)
            for d in state["docs"]:
                ext = ".pdf" if d["kind"] == "session_law" else ".html"
                dl = gate.download(src["id"], d["url"], raw / f"{d['id']}{ext}")
                prov["downloads"].append(dl)
                f = {"url": d["url"], "sha256": dl["sha256"], "retrieved_at": dl["retrieved_at"]}
                if d["kind"] == "session_law":
                    f["text"] = pdf_running_text(raw / f"{d['id']}{ext}", d.get("trailing_line_numbers", False), d.get("strip"))
                else:
                    f["page"] = (raw / f"{d['id']}{ext}").read_bytes().decode("utf-8", "replace")
                fetched[d["id"]] = f
        else:
            prov["sources"].append({"id": src["id"], "access": src["access"], "reason": src["limited_reason"], "downloaded": False})
        snap = build_state(state, fetched, sources_doc, date)
        body = dumps(snap)
        write_dated(out, body)
        prov["snapshot_sha256"] = sha(body)
        (out / "provenance.json").write_text(dumps(prov))
        (out.parent / "latest.json").write_text(dumps({"snapshot_date": date, "snapshot": f"{date}/snapshot.json", "snapshot_sha256": sha(body)}))
        print(f"{state['abbr']}: {len(snap['records']['clause'])} clauses; tier {snap['coverage']['tier']}")
    return 0


def cmd_fixture() -> int:
    sources_doc = json.loads(SOURCES.read_text())
    cur = {s["abbr"]: s for s in json.loads(CURATED.read_text())["states"]}
    man = json.loads((FIXTURES / "manifest.json").read_text())
    FIXTURE_OUT.mkdir(parents=True, exist_ok=True)
    for abbr, docs in man["states"].items():
        state = {**cur[abbr], "docs": [d for d in cur[abbr]["docs"] if d["id"] in docs]}
        fetched = {i: {"url": next(d["url"] for d in state["docs"] if d["id"] == i), "sha256": e["document_sha256"], "retrieved_at": e["retrieved"],
                       **({"text": (FIXTURES / e["file"]).read_text().strip()} if e["file"].endswith(".txt") else {"page": (FIXTURES / e["file"]).read_text()})}
                   for i, e in docs.items()}
        snap = build_state(state, fetched, sources_doc, man["snapshot_date"], fixture=True)
        (FIXTURE_OUT / f"snapshot_{abbr.lower()}_fixture.json").write_text(dumps(snap))
        print(f"{abbr}: {len(snap['records']['clause'])} clauses; tier {snap['coverage']['tier']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["acquire", "fixture"])
    ap.add_argument("--label", "--date", dest="date", default=dt.date.today().isoformat(),
                    help="the snapshot's label, a date YYYY-MM-DD (--date is the former name)")
    ap.add_argument("--only")
    a = ap.parse_args(argv)
    return cmd_acquire(a.date, set(a.only.split(",")) if a.only else None) if a.command == "acquire" else cmd_fixture()


if __name__ == "__main__":
    sys.exit(main())
