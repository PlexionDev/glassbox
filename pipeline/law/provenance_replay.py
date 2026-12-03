"""Replay every URL in the committed fetch provenance through the access gate (D-444).

What:   Collects the URLs recorded as fetched in committed provenance (PROVENANCE below: the statute register's captured
        texts, D-105, and the release archive's records of files fetched through pipeline.http, which carry the terms basis
        the gate recorded for the host at fetch time) and replays each through pipeline.source_access.check(). Check only:
        the gate reads each host's robots.txt through pipeline.http (the one fetch check() itself makes); no recorded URL is
        ever fetched. Law corpus hosts are registered as the law gate registers them (pipeline/law/sources.json, sources
        with access "automated"); a release archive record registers its host on the basis it records.
Why:    Texts captured with curl outside the gate (D-105) included pages the gate refuses (Texas capitol.texas.gov
        /tlodocs/ and /BillLookup/, robots; Idaho legislature.idaho.gov, the AI-agent rule). A refused URL must not stand
        as the source of anything the tool shows.
Output: validation/provenance_access_replay.json: every host's robots rules as read (text and SHA-256, or the refusal),
        the verdict for every URL, and the URLs refused. tests/python/test_provenance_access.py re-checks every committed
        provenance URL offline against those recorded rules with the current gate's code and fails on any refusal.
Usage:  uv run --frozen python -m pipeline.law.provenance_replay [--scope statute|all]
Sealed: shards of the release archive for sealed or locked material (SEALED_SHARDS) are not opened.
"""

from __future__ import annotations

import argparse
import datetime as dt
import glob
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
REGISTER = "validation/statute_register.json"
ARCHIVE_GLOB = "validation/release_archive/*.json"
RECORD = ROOT / "validation/provenance_access_replay.json"
# release archive shards never opened here (sealed, locked or no-inspection material; Montana's law corpus)
SEALED_SHARDS = re.compile(r"partc|asof|fresh_adu|law_mt|retrocast|sealed|locked")


def statute_urls(root: Path = ROOT) -> list[dict]:
    d = json.loads((root / REGISTER).read_text())
    out = []
    for i, s in enumerate(d["statutes"]):
        for j, src in enumerate(s["sources"]):
            if src.get("url"):
                out.append({"file": REGISTER, "ptr": f"/statutes/{i}/sources/{j}/url", "url": src["url"], "id": s["id"], "basis": None})
    return out


def archive_urls(root: Path = ROOT) -> list[dict]:
    out = []
    for f in sorted(glob.glob(str(root / ARCHIVE_GLOB))):
        name = Path(f).name
        if SEALED_SHARDS.search(name):
            continue
        d = json.loads(Path(f).read_text())
        texts = d.get("texts", {})
        for i, r in enumerate(d.get("releases", [])):
            if r.get("url") and str(r["url"]).startswith(("http://", "https://")):  # fixture labels are not fetched addresses
                b = r.get("terms_basis")
                b = texts.get(b, b) if isinstance(b, str) and b.startswith("#") else b
                out.append({"file": f"validation/release_archive/{name}", "ptr": f"/releases/{i}/url", "url": r["url"], "id": r.get("source_id"), "basis": b})
    return out


def collect(scope: str = "all", root: Path = ROOT) -> list[dict]:
    return (statute_urls(root) if scope in ("statute", "all") else []) + (archive_urls(root) if scope in ("archive", "all") else [])


def preload(record: dict) -> None:
    """Load the robots rules a replay record holds into the guard's cache, so they are not read again (offline checks and
    the archive pass); a host the record never read is read once by the guard as usual."""
    import urllib.robotparser
    from pipeline import source_access
    for key, h in record.get("hosts", {}).items():
        if "refused" in h:
            source_access._ROBOTS[key] = source_access.AccessRefused(h["refused"])
        else:
            rp = urllib.robotparser.RobotFileParser()
            rp.parse(h["robots"].splitlines())
            source_access._ROBOTS[key], source_access._ROBOTS_TEXT[key] = rp, h["robots"]


def law_gate_hosts(root: Path = ROOT) -> dict[str, str]:
    """Hosts the law corpus gate registers (sources with access automated), with the basis it registers them on."""
    s = json.loads((root / "pipeline/law/sources.json").read_text())
    return {h: f"{x['id']} (law corpus gate: terms excerpt and robots checked by its own gate)" for x in s["sources"] if x.get("access") == "automated" for h in x["hosts"]}


def register(items: list[dict], root: Path = ROOT) -> None:
    from pipeline import source_access
    for h, b in law_gate_hosts(root).items():
        source_access.register_gated([h], b)
    for it in items:
        b = it["basis"]
        if b and b != "not recorded":
            h = urlparse(it["url"]).hostname or ""
            if h and not source_access.denied_reason(h):
                source_access.register_gated([h], f"recorded at fetch: {b}")


def verdict(url: str, long_delay_ok: bool = False) -> tuple[str, str]:
    """check() on one URL. long_delay_ok: the statute texts are re-fetched at the host's own pace (capture with
    --honour-long-crawl-delay), so a Crawl-delay up to source_access.MAX_HONOURED_CRAWL_DELAY_S is honoured, not refused."""
    import contextlib
    from pipeline import source_access
    try:
        with source_access.honour_long_crawl_delay() if long_delay_ok else contextlib.nullcontext():
            return "allowed", source_access.check(url)
    except source_access.AccessRefused as e:
        msg = str(e)
        if "D-296 allows one fetch only" in msg:  # the single snapshot fetch was made; later fetches are refused by design
            return "allowed", "D-296 snapshot file, fetched once and archived"
        return "refused", msg
    except source_access.RobotsUnavailable as e:
        return "unavailable", str(e)


# D-444 (coordinator ruling 2026-11-27, item 3): each register host that had no recorded terms basis, its robots rules
# and terms read through the guard (pipeline/law/terms_review.py; reads in validation/provenance_terms_evidence.json) and
# the reading. "pass": the host's basis is recorded in pipeline/access_extra.yaml; "fail": its URLs were re-sourced or
# withdrawn (validation/statute_register.json, withdrawn).
TERMS_READINGS = {
    "archive.legmt.gov": ("pass", "Montana Legislature; the state portal disclaimer (mt.gov/discover/disclaimer) disclaims endorsement and accuracy only; no clause restricts automated access or reuse"),
    "bills.nhliberty.org": ("fail", "an unofficial bill tracker run by an advocacy group, not the publisher of the text; withdrawn (its entry, NH-HB631-2025, had no other source)"),
    "dced.pa.gov": ("pass", "Pennsylvania DCED; dced.pa.gov and pa.gov privacy policies: privacy and analytics terms; the permission clause covers content on the Commonwealth's social media pages; nothing restricts automated access or reuse of agency press releases"),
    "downloads.leginfo.legislature.ca.gov": ("pass", "California Legislative Counsel bulk files: a plain directory index with no terms page; the site's own terms page answers bots with HTTP 403 and is not read; official legislative text, a public record"),
    "gov.georgia.gov": ("pass", "Office of the Governor of Georgia; georgia.gov privacy and security page only; no clause restricts automated access or reuse"),
    "kslegislature.gov": ("pass", "Kansas Legislature; the terms basis recorded for its API and bill text in bills/pending_records.py (coordinator ruling, D-372)"),
    "www.kslegislature.gov": ("pass", "Kansas Legislature; as above"),
    "le.utah.gov": ("pass", "Utah Legislature; its terms of use bar commercial use without proper attribution of source; nothing restricts automated access; used with attribution"),
    "www.boe.ca.gov": ("pass", "California State Board of Equalization; its conditions of use: site information is in the public domain unless otherwise indicated"),
    "www.flsenate.gov": ("pass", "Florida Senate; no terms-of-use page (privacy statement only); official legislative text"),
    "www.pew.org": ("fail", "The Pew Charitable Trusts; its terms allow personal, educational or news reporting use only and bar commercial use without a written agreement; withdrawn (PEW-COUNT-2025, MULTI-19STATES-DC-2022)"),
    "www.ura.org": ("pass", "Urban Redevelopment Authority of Pittsburgh, a public authority; no terms-of-use page (Right-to-Know and non-discrimination policies only)"),
    "www.wyoleg.gov": ("pass", "Wyoming Legislature; the same organisation as the law corpus source wy_leg (no terms-of-use page found)"),
    "legacylis.virginia.gov": ("pass", "Virginia Division of Legislative Automated Systems; privacy statement and a linked-site disclaimer only; it does not carry the 2026 Virginia text, so Virginia HB 655 is withdrawn"),
}
FINAL_HOSTS = {"web.archive.org": "an archive copy, not the publisher (archives, caches and mirrors are not sources)"}
NO_BASIS = "has no recorded terms basis"


def classify(url: str, why: str) -> dict:
    """A refusal's kind. Final: robots, the AI-agent rule, Crawl-delay, https only, a denied host, or an archive copy.
    Pending: the host has no recorded terms basis (its terms were never reviewed); what robots and the AI-agent rule say
    is read too (check only), so a terms review knows whether the URL could ever pass."""
    from pipeline import source_access
    host = urlparse(url).hostname or ""
    if host in FINAL_HOSTS:
        return {"kind": "final", "reason": FINAL_HOSTS[host]}
    if NO_BASIS not in why:
        return {"kind": "final", "reason": why.split(": ", 1)[-1]}
    try:
        robots = source_access.robots_allows(url)
        ai = source_access.ai_agent_reasons(url)
        delay = source_access.crawl_delay(url)
        later = ("disallowed by robots" if not robots else f"AI-agent rule: {ai[0]}" if ai else
                 f"Crawl-delay {delay:g} s" if delay > source_access.MAX_CRAWL_DELAY_S else "robots and the AI-agent rule allow it")
    except source_access.AccessRefused as e:
        later = f"robots unreadable: {e}"
    final = later != "robots and the AI-agent rule allow it"
    return {"kind": "final" if final else "pending terms review", "reason": "no recorded terms basis" + ("; and " + later if final else "; " + later)}


def replay(scope: str, preloaded: dict | None = None) -> dict:
    from pipeline import source_access
    from pipeline.http import user_agent
    items = collect(scope)
    if preloaded:
        preload(preloaded)
    register(items)
    # the statute texts and the law corpus are fetched at the host's own pace (law Gate._wait; capture
    # --honour-long-crawl-delay), so their reads honour a long Crawl-delay
    law_ids = {x["id"] for x in json.loads((ROOT / "pipeline/law/sources.json").read_text())["sources"]}
    rows = []
    for it in items:
        v, why = verdict(it["url"], long_delay_ok=it["file"] == REGISTER or it.get("id") in law_ids)
        rows.append({**{k: it[k] for k in ("file", "ptr", "url", "id")}, "verdict": v, "why": why, **(classify(it["url"], why) if v == "refused" else {})})
    hosts = {}
    for key, rp in sorted(source_access._ROBOTS.items()):
        if isinstance(rp, Exception):
            hosts[key] = {"refused": str(rp)}
        else:
            t = source_access._ROBOTS_TEXT.get(key, "")
            h = {"robots_sha256": hashlib.sha256(t.encode()).hexdigest()}
            if scope == "archive":
                # the rules as read, verbatim, kept as the statute register keeps its texts: in a git-ignored folder
                # (outputs/provenance_robots/), with the SHA-256 in the committed record
                ROBOTS_DIR.mkdir(parents=True, exist_ok=True)
                f = ROBOTS_DIR / (re.sub(r"[^A-Za-z0-9._-]+", "_", key.split("://", 1)[-1]) + "_robots.txt")
                f.write_bytes(t.encode())
                h["robots_file"] = str(f.relative_to(ROOT))
            else:
                h["robots"] = t  # verbatim; the strict statute test reads these rules offline
            hosts[key] = h
    return {"decision": "D-444", "what": __doc__.split("\n\n")[0].strip(), "replayed_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "user_agent": user_agent(), "scope": scope, "sources": ([REGISTER] if scope in ("statute", "all") else []) + ([ARCHIVE_GLOB + " (sealed shards not opened)"] if scope in ("archive", "all") else []),
            "counts": {v: sum(1 for r in rows if r["verdict"] == v) for v in ("allowed", "refused", "unavailable")},
            "refused": [r for r in rows if r["verdict"] != "allowed"],
            **({"terms_reviews": terms_reviews()} if scope == "statute" else {}),
            "rule": "report only (coordinator ruling 2026-11-27, item 5): every release-archive URL replayed with the recorded robots rules (the statute record's) and one robots read for each host never read before; sealed shards not opened; nothing removed on this pass" if scope == "archive" else "strict (coordinator ruling 2026-11-27): no URL in the statute register may be refused or come from a host without a reviewed terms basis; a refused text is re-sourced from an allowed official host through the gate or withdrawn with any variant built on it. tests/python/test_provenance_access.py fails on any refused URL.",
            "hosts": hosts}


def terms_reviews() -> dict:
    """Each reviewed host's reading with the pages read for it (URL, time, SHA-256, verdict of the guard)."""
    ev = json.loads((ROOT / "validation/provenance_terms_evidence.json").read_text())["reads"]
    also = {"archive.legmt.gov": "www.legmt.gov"}  # the archive host's home page redirects to the Legislature's main site
    return {h: {"reading": r, "why": w, "reads": [{k: x[k] for k in ("url", "read_at", "verdict", "sha256") if k in x} for x in ev if x["host"] in (h, also.get(h))]}
            for h, (r, w) in sorted(TERMS_READINGS.items())}


ROBOTS_DIR = ROOT / "outputs/provenance_robots"
TEXTS = ROOT / "outputs/statute_texts"


def capture(url: str, stem: str) -> dict:
    """D-444 re-sourcing: one statute text fetched through the gate (pipeline.http, check() first), kept as fetched under
    outputs/statute_texts/<stem>.<ext> with a text copy (<stem>.txt: pdftotext for a PDF, visible text for HTML), not in
    the release archive (the register records the SHA-256s). Law corpus hosts are registered as the law gate registers
    them; any other host needs a recorded terms basis (pipeline/access_extra.yaml)."""
    import os
    import subprocess
    from pipeline.http import fetch_bytes
    from pipeline.law.terms_review import visible
    from pipeline import source_access
    os.environ.setdefault("GLASSBOX_ARCHIVE", "0")
    for h, b in law_gate_hosts().items():
        source_access.register_gated([h], b)
    body = fetch_bytes(url, timeout=120)
    pdf = body[:5] == b"%PDF-"
    TEXTS.mkdir(parents=True, exist_ok=True)
    raw = TEXTS / f"{stem}.{'pdf' if pdf else 'htm'}"
    raw.write_bytes(body)
    txt = TEXTS / f"{stem}.txt"
    if pdf:
        subprocess.run(["pdftotext", str(raw), str(txt)], check=True)
    else:
        txt.write_text(visible(body) + "\n")
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()  # noqa: E731
    return {"url": url, "retrieved": dt.date.today().isoformat(), "file": str(raw.relative_to(ROOT)), "sha256_raw": sha(raw),
            "text_file": str(txt.relative_to(ROOT)), "sha256_text": sha(txt), "text_capture": "pipeline.http through the source guard (D-444)"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scope", choices=["statute", "archive", "all"], default="statute")
    ap.add_argument("--preload", help="a replay record whose robots rules are used instead of reading them again")
    ap.add_argument("--out", default=str(RECORD))
    ap.add_argument("--capture", nargs="+", metavar="URL STEM", help="pairs of URL and file stem, fetched in one process")
    ap.add_argument("--honour-long-crawl-delay", action="store_true", help="wait out a Crawl-delay up to 600 s (D-444)")
    a = ap.parse_args()
    if a.capture:
        import contextlib
        from pipeline import source_access
        if len(a.capture) % 2:
            raise SystemExit("--capture takes URL and STEM pairs")
        with source_access.honour_long_crawl_delay() if a.honour_long_crawl_delay else contextlib.nullcontext():
            for url, stem in zip(a.capture[::2], a.capture[1::2]):
                print(json.dumps(capture(url, stem)), flush=True)
        return
    rec = replay(a.scope, json.loads(Path(a.preload).read_text()) if a.preload else None)
    Path(a.out).write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps(rec["counts"]))
    for r in rec["refused"]:
        print(f"{r['verdict']}: {r['id']} {r['url']}: {r['why']}")
    sys.exit(0)


if __name__ == "__main__":
    main()
