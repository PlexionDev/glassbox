"""Trap catalog citation check (GENERATORS-SPEC Part 1, Agent C; D-291).

What:   Confirms every entry in knowledge/traps/sources.json through the source guard and writes the record to
        knowledge/traps/citation_checks.json. Journal articles: the DOI registration record at Crossref must match
        the entry's title, authors' family names, volume, issue, pages and (where given) licence; where the summary
        rests on an abstract, the abstract must be present in the Crossref or OpenAlex record. Reports and Census
        pages: the publisher's landing page must contain every recorded pattern (regular expressions: "." stands for a curly apostrophe, "\\?" for a question mark). Statutes and rules: the dated rules
        register (validation/rules_register.json) must hold the rule as sourced with every anchor verified.
        Every request goes through pipeline/citation_access.py's Gate (robots rules, the AI-agent rule and AI
        signals, one request per second per host at least, no redirects) and pipeline/source_access.py's download
        guard; each host's terms basis is recorded below and Crossref's reviewed terms excerpt is checked by hash.
        Pages are read in memory and never stored.
Why:    Citations in generated studies come only from a verified bibliography (GENERATORS-SPEC ground rule 2).
Usage:  uv run --frozen python -m pipeline.trap_citations [--out knowledge/traps/citation_checks.json]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import time
import urllib.error
from pathlib import Path
from urllib.parse import quote, urlparse

from pipeline import citation_access as access
from pipeline import citation_check
from pipeline import source_access

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "knowledge" / "traps" / "sources.json"
OUT = ROOT / "knowledge" / "traps" / "citation_checks.json"
RULES = ROOT / "validation" / "rules_register.json"

# Terms basis per host (read 2026-10-25 through the guard).
HOSTS = [
    {"id": "crossref", "publisher": "Crossref (DOI registration metadata)", "hosts": ["api.crossref.org"],
     "terms_hosts": ["www.crossref.org"], "access": "automated",
     "terms_url": "https://www.crossref.org/documentation/retrieve-metadata/",
     "terms_anchor": "The majority of metadata", "terms_end": "In summary",
     "terms_page_sha256": "5fbe8b6d561ea29f4e88da8c7eccca6e40864b169580b312ca04e486ffede354",
     "terms_checked": "2026-10-25",
     "terms_summary": "Bibliographic metadata treated as facts in the public domain (CC0); abstracts keep their publishers' licences, so they are read, never copied."},
    {"id": "openalex", "publisher": "OpenAlex (open catalog of research)", "hosts": ["api.openalex.org"],
     "access": "automated", "terms_url": "none", "terms_checked": "2026-10-25",
     "terms_summary": "Single-record lookups are free without a key (help.openalex.org/llms.txt, read 2026-10-25); robots file allows; abstracts are read to confirm the summary basis, never copied."},
    {"id": "terner", "publisher": "Terner Center for Housing Innovation, UC Berkeley", "hosts": ["ternercenter.berkeley.edu"],
     "access": "automated", "terms_url": "none", "terms_checked": "2026-10-25",
     "terms_summary": "No terms-of-use page; the footer links only accessibility, nondiscrimination and privacy notices; all rights reserved, so cited and summarised, never quoted. Robots rules allow the research pages."},
    {"id": "census", "publisher": "U.S. Census Bureau", "hosts": ["www.census.gov"], "access": "automated",
     "terms_url": "none", "terms_checked": "2026-10-25",
     "terms_summary": "U.S. Government work (17 U.S.C. 105), as recorded for census.gov in pipeline/sources.yaml."},
]

RETRY_429_S = (15, 30, 45, 60)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


def _doi(doi: str) -> str:
    """A DOI as one URL path segment set: '/' kept, every other reserved character encoded."""
    if not re.fullmatch(r"10\.\d{4,9}/\S+", doi) or ".." in doi:
        raise ValueError(f"not a DOI: {doi!r}")
    return quote(doi, safe="/()")


def _key(s: str) -> str:
    """A title compared on its letters and digits only (case, punctuation and footnote marks ignored)."""
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _get(gate: access.Gate, url: str, fetch) -> bytes:
    for wait in (*RETRY_429_S, None):
        try:
            return gate._get(url, fetch)
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or wait is None:
                raise
            time.sleep(wait)
    raise AssertionError("unreachable")


def _allowed(gate: access.Gate, url: str) -> None:
    host = urlparse(url).netloc
    if urlparse(url).scheme != "https" or host not in gate.robots:
        raise PermissionError(f"{url}: host not cleared for this check")
    if not access.robots_allows(gate.robots[host], url) or access.ai_agent_block(gate.robots_text[host], [url]):
        raise PermissionError(f"{url}: refused by robots or the AI-agent rule")


def _read(gate: access.Gate, url: str, fetch) -> bytes:
    _allowed(gate, url)
    body = _get(gate, url, fetch)
    if sig := access.ai_signals(gate.last_headers, body):
        raise PermissionError(f"{url}: AI-agent rule: {'; '.join(sig)}")
    return body


def check_crossref(gate, src: dict, fetch) -> dict:
    v = src["verify"]
    url = f"https://api.crossref.org/works/{_doi(src['doi'])}"
    body = _read(gate, url, fetch)
    it = json.loads(body)["message"]
    missing = []
    title = _norm((it.get("title") or [""])[0])
    if _key(v["title"]) != _key(title):
        missing.append(f"title: record has {title!r}")
    fams = {(a.get("family") or "").lower() for a in it.get("author", [])}
    for f in v.get("family_names", []):
        if f.lower() not in fams:
            missing.append(f"author {f}")
    for k in ("volume", "issue", "page"):
        if k in v and str(it.get(k)) != v[k]:
            missing.append(f"{k}: record has {it.get(k)!r}, entry {v[k]!r}")
    licences = [lic.get("URL", "") for lic in it.get("license", [])]
    if "licence_contains" in v and not any(v["licence_contains"] in u for u in licences):
        missing.append(f"licence containing {v['licence_contains']}")
    rec = {"id": src["id"], "method": "crossref", "url": url, "page_sha256": hashlib.sha256(body).hexdigest(),
           "doi": src["doi"], "licences": licences}
    if "preprint_doi" in v:
        pb = _read(gate, f"https://api.crossref.org/works/{_doi(v['preprint_doi'])}", fetch)
        pl = [lic.get("URL", "") for lic in json.loads(pb)["message"].get("license", [])]
        rec["preprint_licences"] = pl
        if not any(v["preprint_licence_contains"] in u for u in pl):
            missing.append(f"preprint licence containing {v['preprint_licence_contains']}")
    if v.get("abstract_from") == "crossref":
        rec["abstract_available"] = bool(_norm(it.get("abstract", "")).replace("Abstract", "").strip())
    elif v.get("abstract_from") == "openalex":
        ob = _read(gate, f"https://api.openalex.org/works/doi:{_doi(src['doi'])}", fetch)
        rec["abstract_available"] = bool(json.loads(ob).get("abstract_inverted_index"))
    if v.get("abstract_from") and not rec["abstract_available"]:
        missing.append(f"abstract in the {v['abstract_from']} record")
    rec.update(matched=not missing, missing=missing)
    return rec


def check_landing(gate, src: dict, fetch) -> dict:
    url = src["url"]
    body = _read(gate, url, fetch)
    text = access.visible_text(body.decode("utf-8", "replace"))
    missing = [p for p in src["verify"]["patterns"] if not re.search(p, text)]
    return {"id": src["id"], "method": "landing", "url": url, "page_sha256": hashlib.sha256(body).hexdigest(),
            "patterns": src["verify"]["patterns"], "matched": not missing, "missing": missing}


def check_register(src: dict, rules: dict) -> dict:
    rid = src["verify"]["rule_id"]
    rule = next((r for r in rules.get("rules", []) if r.get("id") == rid), None)
    missing = []
    if rule is None:
        missing.append(f"rule {rid} not in the register")
    else:
        if rule.get("status") != "sourced":
            missing.append(f"rule {rid} status {rule.get('status')}")
        srcs = rule.get("sources", [])
        if not srcs or not all(s.get("anchor_verified") for s in srcs):
            missing.append(f"rule {rid}: an anchor is not verified")
        if src.get("url") and src["url"] not in {s.get("url") for s in srcs}:
            missing.append(f"rule {rid}: entry url not among the rule's sources")
    return {"id": src["id"], "method": "rules_register", "rule_id": rid,
            "retrieved": sorted({s.get("retrieved") for s in (rule or {}).get("sources", []) if s.get("retrieved")}),
            "matched": not missing, "missing": missing}


def run(sources: dict, rules: dict, fetch=None, today: str | None = None) -> dict:
    try:
        return _run(sources, rules, fetch, today)
    finally:
        source_access.unregister_gated({h for s in HOSTS for h in s["hosts"] + s.get("terms_hosts", [])})


def _run(sources: dict, rules: dict, fetch, today) -> dict:
    gate = access.Gate()
    record = {"note": "Written by pipeline/trap_citations.py from knowledge/traps/sources.json; pages read in memory, not stored.",
              "checked": today or dt.date.today().isoformat(), "hosts": [], "checks": []}
    for h in HOSTS:
        record["hosts"].append(citation_check.check_terms(gate, h, fetch))
    for src in sources["sources"]:
        m = src["verify"]["method"]
        if m == "crossref":
            record["checks"].append(check_crossref(gate, src, fetch))
        elif m == "landing":
            record["checks"].append(check_landing(gate, src, fetch))
        elif m == "rules_register":
            record["checks"].append(check_register(src, rules))
        else:
            raise ValueError(f"{src['id']}: unknown verify method {m}")
    return record


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    rec = run(json.loads(SOURCES.read_text()), json.loads(RULES.read_text()))
    Path(a.out).write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
    for c in rec["checks"]:
        print(f"{c['id']}: {'matched' if c['matched'] else 'NOT MATCHED ' + '; '.join(c['missing'])}")
    return 0 if all(c["matched"] for c in rec["checks"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
