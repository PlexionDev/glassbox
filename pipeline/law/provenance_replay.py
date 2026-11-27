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
            if r.get("url"):
                b = r.get("terms_basis")
                b = texts.get(b, b) if isinstance(b, str) and b.startswith("#") else b
                out.append({"file": f"validation/release_archive/{name}", "ptr": f"/releases/{i}/url", "url": r["url"], "id": r.get("source_id"), "basis": b})
    return out


def collect(scope: str = "all", root: Path = ROOT) -> list[dict]:
    return statute_urls(root) + (archive_urls(root) if scope == "all" else [])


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


def verdict(url: str) -> tuple[str, str]:
    from pipeline import source_access
    try:
        return "allowed", source_access.check(url)
    except source_access.AccessRefused as e:
        msg = str(e)
        if "D-296 allows one fetch only" in msg:  # the single snapshot fetch was made; later fetches are refused by design
            return "allowed", "D-296 snapshot file, fetched once and archived"
        return "refused", msg
    except source_access.RobotsUnavailable as e:
        return "unavailable", str(e)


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


def replay(scope: str) -> dict:
    from pipeline import source_access
    from pipeline.http import user_agent
    items = collect(scope)
    register(items)
    rows = []
    for it in items:
        v, why = verdict(it["url"])
        rows.append({**{k: it[k] for k in ("file", "ptr", "url", "id")}, "verdict": v, "why": why, **(classify(it["url"], why) if v == "refused" else {})})
    hosts = {}
    for key, rp in sorted(source_access._ROBOTS.items()):
        if isinstance(rp, Exception):
            hosts[key] = {"refused": str(rp)}
        else:
            t = source_access._ROBOTS_TEXT.get(key, "")
            hosts[key] = {"robots_sha256": hashlib.sha256(t.encode()).hexdigest(), "robots": t}
    return {"decision": "D-444", "what": __doc__.split("\n\n")[0].strip(), "replayed_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "user_agent": user_agent(), "scope": scope, "sources": [REGISTER] + ([ARCHIVE_GLOB + " (sealed shards not opened)"] if scope == "all" else []),
            "counts": {v: sum(1 for r in rows if r["verdict"] == v) for v in ("allowed", "refused", "unavailable")},
            "refused": [r for r in rows if r["verdict"] != "allowed"],
            "awaiting_sign_off": "every URL under refused stays in committed provenance only until Paul rules on it (D-444): a final refusal means the text is re-sourced from an allowed official host or its entry and any variant built on it are withdrawn; a pending one needs a terms review of the host. tests/python/test_provenance_access.py fails on any refused URL not listed here and on any Texas or Idaho legislature URL.",
            "hosts": hosts}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scope", choices=["statute", "all"], default="statute")
    ap.add_argument("--out", default=str(RECORD))
    a = ap.parse_args()
    rec = replay(a.scope)
    Path(a.out).write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps(rec["counts"]))
    for r in rec["refused"]:
        print(f"{r['verdict']}: {r['id']} {r['url']}: {r['why']}")
    sys.exit(0)


if __name__ == "__main__":
    main()
