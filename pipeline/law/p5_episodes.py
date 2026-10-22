"""Official texts behind the P5 reform-episode register, fetched through the law gate and archived (D-263).

What:   validation/p5/episode_sources.json lists the official hosts (terms and robots reviewed and recorded first, in
        the law corpus's source schema) and the documents each register episode cites. Two commands:
          review <source_id> [url ...]  reads the host's robots.txt and the terms page through the download guard and
                                        prints the reviewed excerpt and its SHA-256, plus the AI-agent check for the
                                        given URLs (a review aid; nothing is archived);
          fetch [<source_id> ...]       runs pipeline.law.access.Gate (terms excerpt hash, robots, AI-agent rule) for
                                        each source and downloads its documents to data/p5_episodes/<date>/raw/;
                                        every file is archived byte for byte by the release archive, and the
                                        record (URL, SHA-256, bytes, time, terms and robots checks) is written to
                                        validation/p5/episode_sources_provenance.json.
          text <file>                   prints a fetched document's text (PDF or HTML) for reading.
Why:    The register uses legal facts from official text only (validation/p5/episode_register_rule.json `sources`).
Inputs: validation/p5/episode_sources.json. Outputs: data/p5_episodes/ (git-ignored), the provenance file.
Notes:  Reads no permit file, forecast or score. Robots and terms are re-checked on every run.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]


from pipeline import http, source_access  # noqa: E402
from pipeline.law import access  # noqa: E402

SOURCES = ROOT / "validation/p5/episode_sources.json"
PROV = ROOT / "validation/p5/episode_sources_provenance.json"
OUT = ROOT / "data/p5_episodes"


def load() -> dict:
    return json.loads(SOURCES.read_text())


def review(src: dict, urls: list[str]) -> None:
    source_access.register_gated(src["hosts"], f"{src['id']} (P5 episode register: terms review)")
    gate = access.Gate()
    for host in src["hosts"]:
        txt = gate.read_robots(host)
        print(f"== robots {host} sha256 {access.sha256_text(txt)}\n{txt[:1500]}")
        mine = [u for u in urls + [src["terms_url"]] if urlparse(u).netloc == host]
        rp = access.parse_robots(txt)
        for u in mine:
            print(f"   allowed for project agent: {access.robots_allows(rp, u)}  {u}")
        print(f"   AI-agent rule: {access.ai_agent_block(txt, mine) or 'not blocked'}")
    if src["terms_url"] != "none":
        body = gate._get(src["terms_url"], None)
        page = body.decode("utf-8", "replace")
        text = access.visible_text(page)
        print(f"== terms page ({len(text)} chars visible)\n{text}")
        if src.get("terms_anchor") is not None and src.get("terms_end") is not None:
            ex = access.terms_excerpt(page, src["terms_anchor"], src["terms_end"])
            print(f"== excerpt sha256 {access.sha256_text(ex)}\n{ex}")


def fetch(srcs: list[dict], date: str) -> dict:
    prov = json.loads(PROV.read_text()) if PROV.exists() else {"what": "official texts behind validation/p5/reform_episode_register.json", "runs": []}
    gate = access.Gate()
    run = {"date": date, "sources": []}
    for src in srcs:
        entry = gate.check(src)
        files = []
        for d in src["docs"]:
            dest = OUT / date / "raw" / src["id"] / d["file"]
            rec = gate.download(src["id"], d["url"], dest)
            files.append({"doc": d["id"], **rec})
            print(f"{src['id']}: {d['id']} {rec['bytes']} bytes {rec['sha256'][:12]}")
        run["sources"].append({"check": entry, "files": files})
    prov["runs"].append(run)
    PROV.write_text(json.dumps(prov, indent=1, ensure_ascii=False) + "\n")
    return run


def text_of(path: Path) -> str:
    if path.suffix.lower() == ".pdf" or path.read_bytes()[:4] == b"%PDF":
        from pipeline.law.text import pdf_text
        return pdf_text(path)
    return access.visible_text(path.read_bytes().decode("utf-8", "replace"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("review")
    r.add_argument("source")
    r.add_argument("urls", nargs="*")
    f = sub.add_parser("fetch")
    f.add_argument("sources", nargs="*")
    t = sub.add_parser("text")
    t.add_argument("file")
    a = ap.parse_args()
    if a.cmd == "text":
        print(text_of(Path(a.file)))
        return 0
    srcs = {s["id"]: s for s in load()["sources"]}
    if a.cmd == "review":
        review(srcs[a.source], a.urls)
        return 0
    chosen = [srcs[i] for i in a.sources] if a.sources else [s for s in srcs.values() if s["access"] == "automated"]
    fetch(chosen, dt.date.today().isoformat())
    return 0


if __name__ == "__main__":
    sys.exit(main())
