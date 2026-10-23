"""All 51 jurisdictions' law corpus: one shared adapter framework, per-jurisdiction config (LAW-MOTOR-BUILD.md L8; D-198).

What:   One framework for every jurisdiction (50 states and DC), in the spirit of D-136: the code knows source formats
        (HTML page, PDF), not states. Each jurisdiction's config (pipeline/law/jurisdictions.json) names its adapter:
          pa / nh    the full adapters of L2 and L7 (pipeline/law/pa.py, pipeline/law/nh.py), run as they are;
          generic    official sources (pipeline/law/sources.json, terms and robots reviewed and recorded first), the
                     zoning-enabling statute documents to collect (a page, a PDF, or a contents page whose section
                     links are followed, with a section-heading pattern to split by), and, for the L3 reference
                     states, their enacted-reform documents (pipeline/law/reference_curated.json, via states.py);
          limited    no download: the config records why (robots unreadable or disallowing, certificate not
                     verifiable, terms, no official text host), and the snapshot is tier "limited".
        Commands:
          review   (network) for each generic source: robots for every host, then the home page's links to terms,
                   disclaimer, legal and policy pages on the same host; writes data/law/_review/<date>.json with
                   the robots groups for '*' and AI agents and every sentence of those pages that speaks of copying,
                   automated access or reuse (quotes under 15 words), for a person to read before access is
                   recorded in sources.json. Nothing else is downloaded.
          acquire  (network) robots and terms checked first (access.Gate), then each generic jurisdiction's documents
                   -> data/law/<st>/<date>/ (raw/, snapshot.json, provenance.json with robots and terms quotes) and
                   data/law/<st>/latest.json; limited jurisdictions get a snapshot with no records. --only AK,AZ.
          build    (offline) rebuild the snapshots from raw/ and provenance.json.
        `make law-health` (packages/law/src/cli.ts health) reads the stored snapshots offline.
Why:    Every jurisdiction gets an adapter and an honest coverage tier; nothing is claimed that is not collected.
          ai-check (network: robots files only) the AI-agent rule (AI_AGENT_NAMES) for every jurisdiction that
                   downloads, against the URLs its stored acquisition fetched -> data/law/_review/ai_rule.json.
Usage:  uv run python -m pipeline.law.jurisdictions review|acquire|build|ai-check [--label YYYY-MM-DD] [--only AK,AZ]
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
from urllib.parse import urljoin, urlparse

from pipeline import source_access
from pipeline.law import access, guard, states, text as ptext
from pipeline.law.pa import ROOT, SOURCES, coverage_tier, dumps, law_version, provenance, refuse_existing, sha, write_dated

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "jurisdictions.json"
REFERENCE = HERE / "reference_curated.json"
MAX_FOLLOW = 150  # section pages followed from one contents page, at most

TERMS_LINK = re.compile(r"terms|disclaimer|legal notice|copyright|site polic(?:y|ies)|conditions of use|use of (?:this|the) (?:site|website)|acceptable use|automated", re.I)
TERMS_HIT = re.compile(r"automat|scrap|crawl|robot|spider|harvest|bulk|download|reproduc|republish|redistribut|commercial|copyright|permission|prohibit|not be (?:copied|used)|terms of use", re.I)



# What may never be stored as statute text (site chrome, not-found pages, annotations): pipeline/law/text_guard.json,
# shared with the law package's health check.
CUT_LINE, DROP_LINE, CHROME = guard.CUT_LINE, guard.DROP_LINE, guard.FORBID


def load_config() -> dict:
    return json.loads(CONFIG.read_text())


def robots_quote(txt: str) -> list[str]:
    """The robots groups that apply to the project or name AI agents: their 'User-agent' and rule lines."""
    out, keep = [], False
    for raw in txt.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("user-agent:"):
            keep = bool(AI_AGENTS.match(line))
        if keep:
            out.append(line)
    return out[:40]


# The AI-agent rule (coordinator, 2026-10-18; D-198): this corpus is gathered by an AI-directed pipeline, so a
# jurisdiction is limited for an item when a host's robots.txt disallows the paths it needs for any AI agent or AI
# crawler named below, or signals that content may not be used by AI (ai-train=no, ai-input=no), even though the
# project's own User-Agent is not named.
AI_AGENT_NAMES, CONTENT_SIGNAL_NO, ai_agent_block = access.AI_AGENT_NAMES, access.CONTENT_SIGNAL_NO, access.ai_agent_block
AI_AGENTS = re.compile(r"^user-agent:\s*(\*|.*(" + "|".join(re.escape(n) for n in AI_AGENT_NAMES) + r"|claude|anthropic|openai|gpt).*)$", re.I)


def cmd_ai_check(date: str) -> int:
    """(network: robots files only) The AI-agent rule for every jurisdiction that downloads: each host's robots.txt
    is read and every URL its stored acquisition fetched (provenance.json) is checked for the named AI agents and
    for content signals. Writes data/law/_review/ai_rule.json, which `make law-health` reads offline."""
    cfg = load_config()
    gate = access.Gate()
    res: dict = {"date": date, "agents": AI_AGENT_NAMES, "jurisdictions": {}}
    for j in cfg["jurisdictions"]:
        if j["adapter"] == "limited":
            continue
        st = j["abbr"].lower()
        latest = ROOT / "data" / "law" / st / "latest.json"
        snap_date = json.loads(latest.read_text())["snapshot_date"] if latest.exists() else date
        prov_path = ROOT / "data" / "law" / st / snap_date / "provenance.json"
        if not latest.exists() and not prov_path.exists():  # D-270: not acquired (e.g. refused by the source guard): nothing to check
            res["jurisdictions"][j["abbr"]] = {"status": "not acquired", "reasons": ["no stored acquisition"]}
            print(f"{j['abbr']} not acquired", flush=True)
            continue
        prov = json.loads(prov_path.read_text())
        urls = [d["url"] for d in prov["downloads"]]
        by_host: dict[str, list[str]] = {}
        for u in urls:
            by_host.setdefault(urlparse(u).netloc, []).append(u)
        reasons, hosts = [], {}
        for host, us in sorted(by_host.items()):
            try:
                txt = gate.read_robots(host)
            except RuntimeError as exc:
                reasons.append(f"{host}: {exc}")
                continue
            r = ai_agent_block(txt, us)
            hosts[host] = {"robots_sha256": access.sha256_text(txt), "urls": len(us), "blocked": r, "ai_lines": robots_quote(txt)[:20]}
            reasons += [f"{host}: {x}" for x in r]
        prov_sha = hashlib.sha256((ROOT / "data" / "law" / st / snap_date / "provenance.json").read_bytes()).hexdigest()
        res["jurisdictions"][j["abbr"]] = {"status": "blocked" if reasons else "pass", "reasons": reasons, "hosts": hosts, "snapshot_date": snap_date,
                                           "provenance_sha256": prov_sha, "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        print(j["abbr"], "BLOCKED " + "; ".join(reasons) if reasons else "pass", flush=True)
    d = ROOT / "data" / "law" / "_review"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ai_rule.json").write_text(dumps(res))
    return 0


def short(sentence: str, words: int = 14) -> str:
    w = sentence.split()
    return " ".join(w[:words]) + (" ..." if len(w) > words else "")


# --------------------------------------------------------------------------- review (terms and robots, before access)


def cmd_review(date: str, only: set[str] | None) -> int:
    cfg = load_config()
    sources = {s["id"]: s for s in json.loads(SOURCES.read_text())["sources"]}
    gate = access.Gate()
    out = {"date": date, "user_agent": access.http.USER_AGENT, "sources": {}}
    for j in cfg["jurisdictions"]:
        if j["adapter"] != "generic" or (only and j["abbr"] not in only):
            continue
        src = sources[j["source"]]
        rec: dict = {"jurisdiction": j["abbr"], "hosts": {}, "terms_pages": []}
        for host in src["hosts"]:
            try:
                txt = gate.read_robots(host)
                gate.robots[host] = access.parse_robots(txt)
                gate.robots_text[host] = txt
                rec["hosts"][host] = {"robots_sha256": access.sha256_text(txt), "robots_quote": robots_quote(txt),
                                      "allows_home": access.robots_allows(gate.robots[host], f"https://{host}/")}
            except Exception as exc:  # unreadable robots: nothing else is fetched from this host
                rec["hosts"][host] = {"error": f"{type(exc).__name__}: {exc}"[:300]}
        home = src.get("home") or f"https://{src['hosts'][0]}/"
        h = urlparse(home).netloc
        if h in gate.robots and access.robots_allows(gate.robots[h], home) and not access.ai_agent_block(gate.robots_text.get(h, ""), [home]):
            try:
                try:
                    page = gate._get(home, None).decode("utf-8", "replace")
                except access.urllib.error.HTTPError as exc:  # one same-host https redirect of the home page
                    loc = urljoin(home, exc.headers.get("Location") or "") if exc.code in (301, 302, 307, 308) else ""
                    if not loc or urlparse(loc).scheme != "https" or urlparse(loc).netloc != h or not access.robots_allows(gate.robots[h], loc):
                        raise
                    home = loc
                    rec["home_redirected_to"] = loc
                    page = gate._get(home, None).decode("utf-8", "replace")
                links = []
                for m in re.finditer(r'(?is)<a\b[^>]*href="([^"#]+)"[^>]*>(.*?)</a>', page):
                    label = access.visible_text(m.group(2))
                    u = urljoin(home, html.unescape(m.group(1)))
                    if urlparse(u).netloc in src["hosts"] and urlparse(u).scheme == "https" and (TERMS_LINK.search(label) or (TERMS_LINK.search(urlparse(u).path) and not u.lower().endswith(".pdf"))) and u not in links:
                        links.append(u)
                for u in links[:4]:
                    if not access.robots_allows(gate.robots[urlparse(u).netloc], u) or access.ai_agent_block(gate.robots_text.get(urlparse(u).netloc, ""), [u]):
                        rec["terms_pages"].append({"url": u, "robots": "disallowed (project User-Agent or AI-agent rule)"})
                        continue
                    try:
                        t = access.visible_text(gate._get(u, None).decode("utf-8", "replace"))
                    except Exception as exc:
                        rec["terms_pages"].append({"url": u, "error": str(exc)[:200]})
                        continue
                    sents = [s for s in re.split(r"(?<=[.!?])\s+", t) if TERMS_HIT.search(s) and len(s) < 600]
                    rec["terms_pages"].append({"url": u, "sha256": access.sha256_text(t), "hits": [short(s) for s in sents[:12]], "chars": len(t)})
            except Exception as exc:
                rec["home_error"] = f"{type(exc).__name__}: {exc}"[:300]
        out["sources"][src["id"]] = rec
        print(j["abbr"], src["id"], {k: ("error" if "error" in v else len(v.get("robots_quote", []))) for k, v in rec["hosts"].items()}, len(rec["terms_pages"]), flush=True)
    d = ROOT / "data" / "law" / "_review"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{date}.json").write_text(dumps(out))
    print(f"wrote data/law/_review/{date}.json")
    return 0


# --------------------------------------------------------------------------- parsing (formats, not states)


def page_lines(body: bytes, fmt: str, path: Path | None = None) -> list[str]:
    """A document's text as lines: HTML block elements and line breaks end a line; a PDF's extracted text lines."""
    if fmt == "pdf":
        return [l.strip() for l in ptext.pdf_text(path).splitlines() if l.strip() and not DROP_LINE.search(l.strip())]
    try:
        t = body.decode("utf-8")
    except UnicodeDecodeError:  # a page served in Windows-1252 (e.g. NRS, ORS chapter pages)
        t = body.decode("cp1252", "replace")
    t = re.sub(r"(?is)<script.*?</script>|<style.*?</style>|<!--.*?-->|<head.*?</head>|<nav.*?</nav>|<header.*?</header>|<footer.*?</footer>", " ", t)
    t = re.sub(r"(?i)<br\s*/?>|</?(?:p|div|li|tr|h\d|section|article|dd|dt|pre|table)\b[^>]*>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t)).replace("\xa0", " ")
    return guard.drop([l for l in (re.sub(r"\s+", " ", x).strip() for x in t.split("\n")) if l])


def split_sections(lines: list[str], doc: dict) -> list[dict]:
    """Sections by the document's heading pattern (group 1 the section number, group 2 the heading); lines before
    the first heading are dropped. With no pattern, or none matching, the document's body from its first line
    containing `start` (or the whole text) is one record. `scope` keeps the section numbers it matches."""
    rx = re.compile(doc["split"]) if doc.get("split") else None
    scope = re.compile(doc["scope"]) if doc.get("scope") else None
    out: list[dict] = []
    cur = None
    if doc.get("running"):
        # Headings inside running text (PDFs and pages that do not break lines at headings): a contents list names
        # each section first, so the LAST match of each section number starts its body.
        run = re.sub(r"\s+", " ", " ".join(lines))
        for a, b in doc.get("normalize", []):  # text-extraction repairs ('67 - 6501 .' -> '67-6501.'), listed per document
            run = re.sub(a, b, run)
        ms = list(re.finditer(doc["running"], run))
        last = {m.group(1): k for k, m in enumerate(ms)}
        keep = [m for k, m in enumerate(ms) if last[m.group(1)] == k]
        for k, m in enumerate(keep):
            end_at = keep[k + 1].start() if k + 1 < len(keep) else len(run)
            out.append({"section": m.group(1), "heading": m.group(2) if m.lastindex and m.lastindex >= 2 else "", "lines": [run[m.start():end_at].strip()]})
        rx = None
    if rx:
        for line in lines:
            m = rx.match(line)
            if m:
                cur = {"section": m.group(1), "heading": ((m.group(2) or "") if m.lastindex and m.lastindex >= 2 else "").strip().rstrip(".—-").strip(), "lines": [line]}
                out.append(cur)
            elif cur is not None:
                if not cur["heading"] and len(cur["lines"]) == 1:  # a number alone on its line: the heading follows
                    cur["heading"] = re.split(r"\.\s", line)[0][:120]
                cur["lines"].append(line)
    if not out and not doc.get("running"):
        start = next((i for i, l in enumerate(lines) if doc.get("start") and re.search(doc["start"], l)), None if doc.get("start") else 0)
        if start is None:  # the page does not hold the section (e.g. a 'File Not Found' page): not collected
            return []
        end = next((i for i, l in enumerate(lines) if i > start and doc.get("end") and re.search(doc["end"], l)), len(lines))
        body = lines[start:end]
        if not body:
            return []
        m = re.match(doc["single"], body[0]) if doc.get("single") else None
        head = m.group(2) if m and m.lastindex and m.lastindex >= 2 and m.group(2).strip() else (body[1] if m and len(body) > 1 else body[0])
        out = [{"section": m.group(1) if m else doc["id"], "heading": head[:120].strip().rstrip("."), "lines": body}]
    else:
        end = re.compile(doc["end"]) if doc.get("end") else None
        for s in out:
            if end:
                k = next((i for i, l in enumerate(s["lines"]) if i > 0 and end.search(l)), None)
                if k is not None:
                    s["lines"] = s["lines"][:k]
    if rx and not doc.get("keep_repeats"):
        # A contents list names each section before its body: the last heading of a section number starts the body.
        last = {x["section"]: k for k, x in enumerate(out)}
        out = [x for k, x in enumerate(out) if last[x["section"]] == k]
    seen: dict[str, int] = {}
    res = []
    for s in out:
        k = next((i for i, l in enumerate(s["lines"]) if i > 0 and CUT_LINE.search(l)), None)  # navigation or annotations
        if k is not None:
            s["lines"] = s["lines"][:k]
        if scope and not scope.search(s["section"]):
            continue
        if doc.get("after_history"):
            # Every section of the format ends with its history note (NRS '(Added to NRS ...)'): lines after the last
            # history line that hold no period are the next part's subheadings, not statute text.
            hist = [i for i, l in enumerate(s["lines"]) if re.search(doc["after_history"], l)]
            if hist and hist[-1] < len(s["lines"]) - 1 and not any(re.search(r"[.]", l) for l in s["lines"][hist[-1] + 1:]):
                s["lines"] = s["lines"][:hist[-1] + 1]
        if doc.get("history_end"):
            # The format closes each section with its source note and Acts credits (Iowa '[C24, ... §414.8 ] 2005 Acts,
            # ch 66, §1'); text after them is the publisher's editorial reference ('... see §414.25', 'Subsection 2
            # amended'), not statute text. A remainder that is long or holds a sentence end is statute text the pattern
            # missed (or a credit cited inside the body): stop rather than drop it.
            body = "\n".join(s["lines"])
            m = re.search(doc["history_end"], body)
            if m and m.end() < len(body):
                rest = body[m.end():].strip()
                if len(rest) > 400 or re.search(r"\.(\s|$)|\d{2,4} Acts, ", rest):  # a second credit after the cut is body text
                    raise ValueError(f"{doc['id']} {s['section']}: {rest[:60]!r} ({len(rest)} characters) after the history note; check 'history_end'")
                s["lines"] = body[:m.end()].rstrip().split("\n")
        if doc.get("trailing"):  # a format's own heading residue left at a section's end (e.g. DE's bare '§')
            tr = re.compile(doc["trailing"])
            while len(s["lines"]) > 1 and tr.match(s["lines"][-1]):
                s["lines"] = s["lines"][:-1]
        s["lines"] = guard.clean("\n".join(s["lines"]), f"{doc['id']} {s['section']}").split("\n")  # editorial notes and site text are not statute text
        if CHROME.search("\n".join(s["lines"])):
            raise ValueError(f"{doc['id']} {s['section']}: site text or annotations inside the section ({CHROME.search(chr(10).join(s['lines'])).group(0)!r}); add an 'end' pattern")
        t = "\n".join(s["lines"]).strip()
        if len(t) < 40:
            continue
        n = seen.get(s["section"], 0)
        seen[s["section"]] = n + 1
        res.append({"section": s["section"] + (f"#{n + 1}" if n else ""), "heading": s["heading"][:200], "text": t})
    return res


def follow_links(page: bytes, doc: dict, base: str, hosts: list[str]) -> list[str]:
    """Section pages a contents page links to: hrefs (or text) matching doc['follow']['rx']; with a template, the
    URL is built from the match's first group. Same source hosts and https only; at most MAX_FOLLOW."""
    f = doc["follow"]
    src = page.decode("utf-8", "replace")
    if f.get("in") == "text":
        src = access.visible_text(src)
    out: list[str] = []
    for m in re.finditer(f["rx"], src):
        u = f["template"].replace("{1}", m.group(1)) if f.get("template") else urljoin(base, html.unescape(m.group(1)))
        if urlparse(u).scheme == "https" and urlparse(u).netloc in hosts and u not in out:
            out.append(u)
    return out[:f.get("max", MAX_FOLLOW)]


# --------------------------------------------------------------------------- snapshot


def items_for(j: dict, sections: list[dict], cls: list[dict], fetched_docs: int, wanted_docs: int, src: dict | None) -> dict:
    """Coverage items (§3a/§3d) for a generic or limited jurisdiction. Nothing beyond what was collected is claimed:
    the zoning statutes are 'partial' (the main enabling chapter only), and drafting rules, bills and reach map are
    not collected in this step unless a jurisdiction's own adapter collects them."""
    if j["adapter"] == "limited":
        why = j["limited"]["reason"]
        return {k: {"status": "limited", "note": why} for k in ("zoning_enabling_statutes", "enacted_reforms", "introduced_bills", "drafting_rules", "reach_map")}
    enacted = [c for c in cls if c["enacted"]]
    scope = j.get("statute_scope", "the zoning-enabling statute named in pipeline/law/jurisdictions.json")
    return {
        "zoning_enabling_statutes": {"status": "partial" if sections else "not_collected",
                                     "note": (f"{len(sections)} sections of {scope} ({fetched_docs} of {wanted_docs} documents); other enabling statutes (e.g. county or township zoning) not collected in L8"
                                              if sections else f"none collected ({fetched_docs} of {wanted_docs} documents)")},
        "enacted_reforms": ({"status": "present", "note": f"{len(enacted)} clauses from {len({c['source'] for c in enacted})} enacted documents (L3 reference documents)"} if enacted
                            else {"status": "not_collected", "note": "enacted housing reforms (session laws) not collected in L8"}),
        "introduced_bills": {"status": "not_collected", "note": "introduced bills not collected in L8"},
        "drafting_rules": {"status": "not_collected", "note": "drafting rules not collected in L8 (statute and enacted-bill conventions need the session laws first)"},
        "reach_map": {"status": "not_collected", "note": "reach map and home-rule status not collected in L8"},
    }


def build_snapshot(j: dict, sources_doc: dict, date: str, fetched: dict, ref_fetched: dict | None) -> dict:
    """fetched: doc id -> [{url, sha256, retrieved_at, lines, doc}] (a document, or the section pages it links to,
    each with the spec it is split by); ref_fetched: the L3 reference documents (states.build_state input) or None."""
    jur = j["abbr"]
    ref = next((s for s in json.loads(REFERENCE.read_text())["states"] if s["abbr"] == jur), None)
    src_id = j.get("source") or (ref or {}).get("source")
    if ref and ref_fetched is not None:
        snap = states.build_state(ref, ref_fetched, sources_doc, date)
    else:
        snap = {"schema_version": 1, "kind": "glassbox.law_snapshot", "jurisdiction": {"state_fips": j["fips"], "abbr": jur, "name": j["name"]},
                "snapshot_date": date, "law_package_version": law_version(),
                "sources": [{"id": s["id"], "access": s["access"], "terms_url": s["terms_url"], "terms_checked": s["terms_checked"], "terms_page_sha256": s.get("terms_page_sha256"),
                             "robots_result": s["robots_result"], **({"reason": s["limited_reason"]} if s.get("limited_reason") else {})} for s in sources_doc["sources"] if s["id"] == src_id],
                "records": {"statute_section": [], "bill": [], "clause": [], "drafting_rule": [], "reach": [], "loophole": []}, "coverage": {}}
    sections: list[dict] = []
    have = {x["id"] for x in snap["records"]["statute_section"]}  # a section the reference documents already hold stays theirs
    got = 0
    for doc in j.get("statutes", []):
        pages = fetched.get(doc["id"]) or []
        got += bool(pages)
        for pg in pages:
            for s in split_sections(pg["lines"], pg["doc"]):
                sid = f"{jur}:{doc['code']}:{s['section']}"
                if sid in have or any(x["id"] == sid for x in sections):
                    continue
                sections.append({"id": sid, "jurisdiction": jur, "code": doc["code"], "title": doc.get("title"), "chapter": doc.get("chapter"),
                                 "section": s["section"], "heading": s["heading"], "text": s["text"], "text_sha256": sha(s["text"]), "effective": None,
                                 "provenance": provenance(date, pg["url"], pg["sha256"], pg["retrieved_at"], "official_text",
                                                          "section split from the official page by its heading pattern (pipeline/law/jurisdictions.json); history notes kept in the text", source_id=src_id)})
    snap["records"]["statute_section"] = snap["records"]["statute_section"] + sections
    items = items_for(j, snap["records"]["statute_section"], snap["records"]["clause"], got, len(j.get("statutes", [])), None)
    snap["coverage"] = {"tier": coverage_tier(items), "items": items}
    return snap


# --------------------------------------------------------------------------- acquire / build


def ai_guarded_download(gate: access.Gate, src_id: str, url: str, dest: Path) -> dict:
    """gate.download: access.Gate.allowed applies the AI-agent rule to every download (planned, followed, reference)."""
    return gate.download(src_id, url, dest)


def _record(prov: dict, d: dict, out: Path) -> None:
    prov["downloads"].append(d)
    (out / "provenance.json").write_text(dumps(prov))  # after every file, so a stopped run's downloads are recorded


def acquire_one(j: dict, sources_doc: dict, gate: access.Gate, date: str) -> dict:
    jur = j["abbr"].lower()
    out = ROOT / "data" / "law" / jur / date
    raw = out / "raw"
    refuse_existing(out)
    raw.mkdir(parents=True, exist_ok=True)
    prov: dict = {"snapshot_date": date, "user_agent": access.http.USER_AGENT, "jurisdiction": j["abbr"], "adapter": j["adapter"], "sources": [], "downloads": []}
    if j["adapter"] == "limited":
        prov["sources"].append({"id": j.get("source"), "access": "limited", "reason": j["limited"]["reason"], "evidence": j["limited"].get("evidence"), "downloaded": False})
    else:
        src = next(s for s in sources_doc["sources"] if s["id"] == j["source"])
        entry = gate.check(src)  # terms and robots first
        planned = [u for doc in j.get("statutes", []) for u in (doc.get("urls") or [doc["url"]])]
        block = [f"{h}: {x}" for h in src["hosts"] for x in ai_agent_block(gate.robots_text.get(h, ""), [u for u in planned if urlparse(u).netloc == h])]
        if block:  # the AI-agent rule: nothing is downloaded
            raise PermissionError(f"{j['abbr']}: AI-agent rule: {'; '.join(block)}; record the jurisdiction as limited")
        entry["robots_quote"] = {h: robots_quote(gate.robots_text.get(h, "")) for h in src["hosts"]}
        entry["terms_quote"] = src.get("terms_quote", [])
        prov["sources"].append(entry)
        for doc in j.get("statutes", []):
            ext = ".pdf" if doc.get("format") == "pdf" else ".html"
            urls = doc["urls"] if "urls" in doc else [doc["url"]]
            for k, u in enumerate(urls):
                dest = raw / f"{doc['id']}_{k}{ext}"
                d = ai_guarded_download(gate, src["id"], u, dest)
                _record(prov, d, out)
                if doc.get("follow"):
                    for m, fu in enumerate(follow_links(dest.read_bytes(), doc, u, src["hosts"])):
                        fdest = raw / f"{doc['id']}_{k}_{m}{'.pdf' if doc['follow'].get('format') == 'pdf' else '.html'}"
                        try:
                            fd = ai_guarded_download(gate, src["id"], fu, fdest)
                        except (PermissionError, RuntimeError) as exc:  # a followed page that is refused or missing is noted, not fatal
                            if "AI-agent rule" in str(exc):
                                raise
                            prov.setdefault("skipped", []).append({"url": fu, "reason": str(exc)[:200]})
                            continue
                        _record(prov, {**fd, "followed_from": u}, out)
                        if doc["follow"].get("follow"):  # a second level: contents pages that list the sections
                            inner = {"follow": doc["follow"]["follow"]}
                            for n, iu in enumerate(follow_links(fdest.read_bytes(), inner, fu, src["hosts"])):
                                idest = raw / f"{doc['id']}_{k}_{m}_{n}.html"
                                try:
                                    idd = ai_guarded_download(gate, src["id"], iu, idest)
                                except (PermissionError, RuntimeError) as exc:
                                    if "AI-agent rule" in str(exc):  # as at the first level: the rule stops the jurisdiction (D-201)
                                        raise
                                    prov.setdefault("skipped", []).append({"url": iu, "reason": str(exc)[:200]})
                                    continue
                                _record(prov, {**idd, "followed_from": fu, "level": 2}, out)
            print(f"  {j['abbr']} {doc['id']}: done", flush=True)
        ref = next((s for s in json.loads(REFERENCE.read_text())["states"] if s["abbr"] == j["abbr"]), None)
        if ref and ref["docs"]:
            rsrc = next(s for s in sources_doc["sources"] if s["id"] == ref["source"])
            if rsrc["id"] != src["id"]:
                prov["sources"].append(gate.check(rsrc))
            for d0 in ref["docs"]:
                ext = ".pdf" if d0["kind"] == "session_law" else ".html"
                _record(prov, {**ai_guarded_download(gate, rsrc["id"], d0["url"], raw / f"ref_{d0['id']}{ext}"), "reference_doc": d0["id"]}, out)
    if j["adapter"] != "limited":  # the robots and terms files as read, byte for byte (D-201)
        used = [src] + ([rsrc] if ref and ref["docs"] and rsrc["id"] != src["id"] else [])
        prov["access_files"] = [x for s0 in used for x in gate.archive(raw, s0)]
    (out / "provenance.json").write_text(dumps(prov))
    return build_one(j, sources_doc, date)


def build_one(j: dict, sources_doc: dict, date: str, into: Path | None = None) -> dict:
    """The snapshot from the stored raw files (offline). With `into`, it is written there and latest.json is left
    alone (make law-replicate); otherwise into the dated folder, which a different snapshot never overwrites."""
    jur = j["abbr"].lower()
    out = ROOT / "data" / "law" / jur / date
    raw = out / "raw"
    prov = json.loads((out / "provenance.json").read_text())
    by_path = {d["path"]: d for d in prov["downloads"]}

    def rec(name: str) -> dict:
        d = by_path[name]
        body = (raw / name).read_bytes()
        if hashlib.sha256(body).hexdigest() != d["sha256"]:
            raise ValueError(f"{j['abbr']} {name}: checksum differs from provenance.json")
        return {**d, "body": body}

    fetched: dict = {}
    for doc in j.get("statutes", []):
        pages = []
        for name in sorted(by_path, key=lambda n: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n)]):
            if not name.startswith(f"{doc['id']}_"):
                continue
            r = rec(name)
            followed = "followed_from" in r
            if doc.get("follow") and not followed and not doc["follow"].get("keep_contents"):
                continue  # a contents page: its sections come from the pages it links to
            if followed and doc["follow"].get("follow") and r.get("level") != 2:
                continue  # a first-level contents page of a two-level follow
            fmt = (doc["follow"].get("format", "html") if followed else doc.get("format", "html"))
            sub = {**doc, **doc.get("follow", {}).get("parse", {})} if followed else doc
            pages.append({**r, "fmt": fmt, "lines": page_lines(r["body"], fmt, raw / name), "doc": sub})
        if pages:
            fetched[doc["id"]] = pages
    ref = next((s for s in json.loads(REFERENCE.read_text())["states"] if s["abbr"] == j["abbr"]), None)
    ref_fetched = None
    if ref is not None:
        ref_fetched = {}
        for d0 in ref["docs"]:
            ext = ".pdf" if d0["kind"] == "session_law" else ".html"
            name = f"ref_{d0['id']}{ext}"
            if name in by_path:
                r = rec(name)
                f = {"url": r["url"], "sha256": r["sha256"], "retrieved_at": r["retrieved_at"]}
                if d0["kind"] == "session_law":
                    f["text"] = ptext.running_text(raw / name, d0.get("trailing_line_numbers", False), d0.get("strip"))
                else:
                    f["page"] = r["body"].decode("utf-8", "replace")
                ref_fetched[d0["id"]] = f
    snap = build_snapshot(j, sources_doc, date, fetched, ref_fetched)
    body = dumps(snap)
    if into is not None:
        into.mkdir(parents=True, exist_ok=True)
        (into / "snapshot.json").write_text(body)
        return snap
    write_dated(out, body)
    (out.parent / "latest.json").write_text(dumps({"snapshot_date": date, "snapshot": f"{date}/snapshot.json", "snapshot_sha256": sha(body)}))
    return snap


STATUS = ROOT / "data" / "law" / "_review" / "acquire_status.json"


def record_status(abbr: str, date: str, ok: bool, detail: str, refused: str | None = None) -> None:
    """The last acquisition attempt per jurisdiction (data/law/_review/acquire_status.json), which law-health reads: a
    failed or newer attempt than the stored snapshot shows that snapshot as stale. `refused`: the source guard's reason
    when it refused the source (D-270): recorded as not acquired, not as a failure."""
    STATUS.parent.mkdir(parents=True, exist_ok=True)
    st = json.loads(STATUS.read_text()) if STATUS.exists() else {"jurisdictions": {}}
    st["jurisdictions"][abbr] = {"attempt_date": date, "ok": ok, "detail": detail[:300],
                                 **({"refused_by_guard": refused[:300]} if refused else {}),
                                 "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    STATUS.write_text(dumps(st))


def cmd_acquire(date: str, only: set[str] | None, rebuild: bool = False) -> int:
    """Every jurisdiction is attempted; a failure is recorded (its stored snapshot is then stale) and the command
    exits non-zero, so `make law-data` stops instead of carrying on. A source the guard refuses is recorded as not
    acquired with the guard's reason (law-health shows it, D-270) and does not stop the run."""
    cfg = load_config()
    sources_doc = json.loads(SOURCES.read_text())
    gate = access.Gate()
    failed = []
    for j in cfg["jurisdictions"]:
        if j["adapter"] in ("pa", "nh") or (only and j["abbr"] not in only):
            continue
        try:
            snap = build_one(j, sources_doc, date) if rebuild else acquire_one(j, sources_doc, gate, date)
        except access.TermsChanged as exc:  # changed or unreadable terms: the source is limited until re-read (D-201)
            from pipeline.law import repull
            st = j["abbr"].lower()
            latest = ROOT / "data" / "law" / st / "latest.json"
            if latest.exists() and not (ROOT / "data" / "law" / st / date / "snapshot.json").exists():
                prev = json.loads((ROOT / "data" / "law" / st / json.loads(latest.read_text())["snapshot"]).read_text())
                reasons = [f"terms {'unreadable' if isinstance(exc, access.TermsUnreadable) else 'changed'}: {exc}"]
                repull.write_snapshot(st, date, repull.demoted_snapshot(j, prev, date, reasons),
                                      {"snapshot_date": date, "user_agent": access.http.USER_AGENT, "demoted": True, "reasons": reasons, "downloads": []})
                record_status(j["abbr"], date, True, "demoted: " + reasons[0])
                print(f"{j['abbr']}: limited ({reasons[0]})", flush=True)
                continue
            # D-270: the guard refused the source (terms changed since review, no earlier snapshot to demote): not
            # acquired, recorded with its reason; re-read the terms before re-acquiring. Not a failure of the run.
            print(f"{j['abbr']}: not acquired: refused by the source guard ({type(exc).__name__}: {exc})", flush=True)
            record_status(j["abbr"], date, False, f"not acquired: {type(exc).__name__}: {exc}", refused=f"{type(exc).__name__}: {exc}")
            continue
        except source_access.AccessRefused as exc:  # D-270: robots, crawl delay or a denylist: not acquired, recorded
            print(f"{j['abbr']}: not acquired: refused by the source guard ({exc})", flush=True)
            record_status(j["abbr"], date, False, f"not acquired: AccessRefused: {exc}", refused=f"AccessRefused: {exc}")
            continue
        except Exception as exc:
            print(f"{j['abbr']}: FAILED {type(exc).__name__}: {exc}", flush=True)
            failed.append(j["abbr"])
            record_status(j["abbr"], date, False, f"{'build' if rebuild else 'acquire'} failed: {type(exc).__name__}: {exc}")
            continue
        record_status(j["abbr"], date, True, "build" if rebuild else "acquire")
        print(f"{j['abbr']}: {len(snap['records']['statute_section'])} sections, {len(snap['records']['clause'])} clauses; tier {snap['coverage']['tier']}", flush=True)
    if failed:
        print(f"FAILED: {', '.join(failed)} (their stored snapshots are stale)", flush=True)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["review", "acquire", "build", "ai-check"])
    ap.add_argument("--label", "--date", dest="date", default=dt.date.today().isoformat(),
                    help="the snapshot's label, a date YYYY-MM-DD (--date is the former name)")
    ap.add_argument("--only")
    a = ap.parse_args(argv)
    only = set(a.only.split(",")) if a.only else None
    if a.command == "review":
        return cmd_review(a.date, only)
    if a.command == "ai-check":
        return cmd_ai_check(a.date)
    return cmd_acquire(a.date, only, rebuild=a.command == "build")


if __name__ == "__main__":
    sys.exit(main())
