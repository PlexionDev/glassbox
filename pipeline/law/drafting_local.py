"""Pennsylvania local-ordinance sample for the drafting knowledge base (PLAN-A, approved 2026-10-25, D-291).

What:   acquire  checks the Legistar Web API's terms excerpt and robots through the law Gate (pipeline/law/access.py,
                 source legistar_webapi in pipeline/law/sources.json), then fetches the ordinances chosen by the
                 selection rule below and writes data/law/pa_drafting/<date>/local_texts.json (not committed) and the
                 committed fixture packages/law/fixtures/drafting/pa_local_sample.json: per ordinance its file and
                 enactment numbers, passed date, URLs, text SHA-256 and verbatim segments (title, ordaining clause,
                 each section's opening words, the last section).
Why:    The local ordinance profile states its rules from the enabling statutes and confirms them on adopted
        ordinances; the structure-check test runs offline on these segments.
Selection rule (written before any ordinance text was read): the 10 most recently passed City of Pittsburgh matters of
        type 'Ordinance' whose title contains 'oning' (Zoning, zoning) and that carry an enactment number, newest
        first. Philadelphia's API answers HTTP 403 'Token is required' (an account key), so Philadelphia is not used
        (keyless sources only). Pittsburgh is a home rule city: its ordaining and repealer forms are one city's
        practice, not every class's.
Method: JSON from the API; regular expressions; no AI.
        statutes  MPC §§ 609 and 610 from palegis.us (official text) -> packages/law/fixtures/drafting/pa_local_statutes.json.
        rebuild   the ordinance fixture's segments again, offline, from the stored texts.
Usage:  uv run python -m pipeline.law.drafting_local acquire | statutes | rebuild [--label YYYY-MM-DD]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
import urllib.parse
from pathlib import Path

from pipeline import release_archive
from pipeline.law import access
from pipeline.law.drafting_sample import cut

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT = ROOT / "data" / "law" / "pa_drafting"
FIXTURE = ROOT / "packages" / "law" / "fixtures" / "drafting" / "pa_local_sample.json"
API = "https://webapi.legistar.com/v1/pittsburgh"
N = 10


def sha(s: str | bytes) -> str:
    return hashlib.sha256(s.encode("utf-8") if isinstance(s, str) else s).hexdigest()


def clean(t: str) -> str:
    """The plain text as one line per paragraph, whitespace inside a line collapsed (tabs after 'Section 1.')."""
    return "\n".join(re.sub(r"[ \t]+", " ", l).strip() for l in t.replace("\r", "").split("\n") if l.strip())


def segments(t: str) -> dict:
    seg: dict = {}
    m = re.search(r"\.\.title\n(.+?)\n", t)
    if m and cut(m.group(1)):
        seg["title"] = cut(m.group(1))
    m = re.search(r"^.*hereby (?:enacts|ordains)[^\n]*$", t, re.M)
    if m and cut(m.group(0)):
        seg["ordaining"] = cut(m.group(0))
    secs = [cut(s.group(0)[:300]) for s in re.finditer(r"^Section \d+[^\n]*$", t, re.M)]
    seg["sections"] = [s for s in secs if s]
    if seg["sections"]:
        seg["last_section"] = seg["sections"][-1]
    return seg


def fetch_json(gate, url: str, name: str):
    body = gate.fetch("legistar_webapi", url)
    release_archive.record("legistar_webapi", name, data=body, url=url, downloaded_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
    return json.loads(body)


def cmd_acquire(date: str) -> int:
    src = next(s for s in json.loads((HERE / "sources.json").read_text())["sources"] if s["id"] == "legistar_webapi")
    gate = access.Gate()
    check = gate.check(src)
    q = urllib.parse.quote("MatterTypeName eq 'Ordinance' and substringof('oning',MatterTitle) and MatterPassedDate ne null and MatterEnactmentNumber ne null", safe="")
    url = f"{API}/matters?$filter={q}&$orderby=MatterPassedDate%20desc&$top={N}"
    matters = fetch_json(gate, url, "pittsburgh_matters.json")
    out_rows, texts = [], {}
    for m in matters[:N]:
        mid = m["MatterId"]
        vers = fetch_json(gate, f"{API}/matters/{mid}/versions", f"pittsburgh_{mid}_versions.json")
        last = max(vers, key=lambda v: int(v["Value"]))
        turl = f"{API}/matters/{mid}/texts/{last['Key']}"
        t = clean(fetch_json(gate, turl, f"pittsburgh_{mid}_text_{last['Key']}.json").get("MatterTextPlain") or "")
        rid = f"PA:Pittsburgh:{m['MatterFile']}"
        texts[rid] = t
        seg = segments(t)
        for k, v in seg.items():
            for s in (v if isinstance(v, list) else [v]):
                assert s in t, (rid, k)
        out_rows.append({"id": rid, "municipality": "City of Pittsburgh", "class": "second class city (home rule charter)",
                         "file": m["MatterFile"], "enactment": m.get("MatterEnactmentNumber"), "passed": (m.get("MatterPassedDate") or "")[:10],
                         "url": turl, "text_version": last["Value"], "text_sha256": sha(t), "segments": seg})
    d = OUT / date
    d.mkdir(parents=True, exist_ok=True)
    (d / "local_texts.json").write_text(json.dumps(texts, indent=1, ensure_ascii=False))
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps({
        "what": "Pennsylvania local ordinance sample (PLAN-A, D-291): the 10 most recently passed Pittsburgh zoning ordinances with an enactment number, from the Legistar Web API; segments verbatim from each text (text_sha256). Built by pipeline/law/drafting_local.py; public record.",
        "snapshot_date": date, "source": "legistar_webapi", "terms_unchanged": check["terms_unchanged"], "query": url,
        "not_used": "Philadelphia (phila): the API answers HTTP 403 'Token is required'; keyless sources only.",
        "ordinances": out_rows}, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(out_rows)} ordinances: " + ", ".join(f"{r['file']} ({r['passed']})" for r in out_rows))
    return 0


def cmd_rebuild(date: str) -> int:
    """Offline: the fixture's segments again from data/law/pa_drafting/<date>/local_texts.json."""
    texts = json.loads((OUT / date / "local_texts.json").read_text())
    fx = json.loads(FIXTURE.read_text())
    for o in fx["ordinances"]:
        t = texts[o["id"]]
        assert sha(t) == o["text_sha256"], o["id"]
        o["segments"] = segments(t)
        for k, v in o["segments"].items():
            for x in (v if isinstance(v, list) else [v]):
                assert x in t, (o["id"], k)
    FIXTURE.write_text(json.dumps(fx, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(fx['ordinances'])} ordinances rebuilt")
    return 0


STATUTE_FIXTURE = ROOT / "packages" / "law" / "fixtures" / "drafting" / "pa_local_statutes.json"
MPC_URL = "https://www.palegis.us/statutes/unconsolidated/law-information/view-statute?txtType=PDF&SessYr=1968&ActNum=0247.&SessInd=0"
MPC_SECTIONS = ["609", "610"]  # enactment of zoning ordinance amendments; publication, advertisement and availability


def cmd_statutes(date: str) -> int:
    """MPC §§ 609 and 610 (official text, palegis.us): the enactment and publication rules every zoning ordinance
    amendment follows, whatever the municipality's class. Writes verbatim openings to the committed fixture."""
    from pipeline.law import text
    src = next(s for s in json.loads((HERE / "sources.json").read_text())["sources"] if s["id"] == "palegis")
    gate = access.Gate()
    gate.check(src)
    d = OUT / date / "raw"
    d.mkdir(parents=True, exist_ok=True)
    dest = d / "MPC.pdf"
    rec = gate.download("palegis", MPC_URL, dest)
    secs = {x["section"]: x for x in text.mpc_sections(text.pdf_text(dest))}
    rows = []
    for k in MPC_SECTIONS:
        body = re.sub(r"\s+", " ", secs[k]["text"]).strip()
        rows.append({"id": f"PA:MPC:{k}", "section": f"MPC § {k}", "heading": secs[k].get("heading"), "text_sha256": sha(body), "opening": body[:2500]})
    # Borough Code §§ 3301.1-3301.2 as printed in Act 2024-2 (SB 753), from the drafting sample's extracted text.
    texts = json.loads((OUT / date / "texts.json").read_text())
    act2 = texts["PA:2024:Act2"]
    i, j = act2.find("§ 3301.1. Ordinances and resolutions."), act2.find("Section 5. This act shall take effect")
    borough = act2[i:j].strip()
    rows.append({"id": "PA:8PaCS:3301.1-3301.2", "section": "8 Pa.C.S. §§ 3301.1, 3301.2 (as amended by Act 2024-2, SB 753)", "heading": "Ordinances and resolutions; Publication",
                 "text_sha256": sha(borough), "opening": borough, "from": "PA:2024:Act2 (packages/law/fixtures/drafting/pa_sample.json)"})
    STATUTE_FIXTURE.write_text(json.dumps({
        "what": "MPC §§ 609 and 610 openings (official text from palegis.us) for the local ordinance profile (PLAN-A, D-291). Built by pipeline/law/drafting_local.py statutes.",
        "snapshot_date": date, "source": "palegis", "url": MPC_URL, "document_sha256": rec["sha256"], "sections": rows}, indent=1, ensure_ascii=False) + "\n")
    print(", ".join(f"{r['section']} {r['heading']}" for r in rows))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["acquire", "statutes", "rebuild"])
    ap.add_argument("--label", default=dt.date.today().isoformat())
    a = ap.parse_args(argv)
    return {"acquire": cmd_acquire, "statutes": cmd_statutes, "rebuild": cmd_rebuild}[a.cmd](a.label)


if __name__ == "__main__":
    sys.exit(main())
