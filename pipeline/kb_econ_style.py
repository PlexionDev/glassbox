"""Economics style guide knowledge base (GENERATORS-SPEC Part 1, Agent B; Paul's rulings D-291).

What:   Tools for knowledge/econ-style/ (checklist.json, sources.json, STYLE-GUIDE.md, REVIEW.md):
          check       every item traces to two or more distinct sources that are verified and were read (full text or
                      abstract), names Part 4 sections and a check type; every source carries a verification record and
                      a last-checked date under 12 months old; wording passes Rules Gate R19, has no em or en dashes and
                      no quotation marks (zero quotes, D-291); STYLE-GUIDE.md matches its rendering from the two JSON
                      files.
          paraphrase  distance between each item's text (rule, why, trace notes) and the texts of the sources it cites:
                      longest shared run of words, share of 5-word shingles found in the source, and the highest cosine
                      similarity to any source window. Source texts sit in a private cache that is never committed
                      (D-291 ruling 2); only the scores are written back.
          verify      each source's DOI registration record at Crossref is read through pipeline/citation_check.py's
                      gate (robots, the AI-agent rule, the reviewed terms excerpt) and the download guard, and must
                      match the recorded title, author and venue patterns; the record goes to
                      validation/kb_econ_style_citations.json and the source's verification block.
          render      writes STYLE-GUIDE.md from checklist.json and sources.json.
Why:    The economic-study generator (Part 4) reads this guide; each item must be traceable and in Glassbox's words.
Usage:  uv run --frozen python -m pipeline.kb_econ_style check
        uv run --frozen python -m pipeline.kb_econ_style paraphrase --cache <dir> [--write]
        uv run --frozen python -m pipeline.kb_econ_style verify [--write]
        uv run --frozen python -m pipeline.kb_econ_style render
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import hashlib
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KB = ROOT / "knowledge" / "econ-style"
CHECKLIST = KB / "checklist.json"
SOURCES = KB / "sources.json"
GUIDE = KB / "STYLE-GUIDE.md"
CITATION_RECORD = ROOT / "validation" / "kb_econ_style_citations.json"

READ_BASES = {"full_text", "abstract"}
CHECK_TYPES = {"template", "auto", "manual"}
MAX_SHARED_RUN = 7          # a shared run of 8 or more words is flagged
MAX_SHINGLE_SHARE = 0.02    # share of the item's 5-word shingles found in a source
STALE_DAYS = 365
# Dash characters, and ASCII stand-ins between words (Markdown table rules and command-line flags are not text).
DASHES = re.compile(r"[\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d]|(?<=\w)--(?=\w)|(?<=\w) -- (?=\w)|(?<=\w) - (?=\w)")
# Double quotation marks of any kind, and single ones unless used as an apostrophe between letters.
QUOTE_MARKS = re.compile("[\"\u201c\u201d\u201e\u00ab\u00bb]|(?<![A-Za-z])['\u2018\u2019]|['\u2018\u2019](?![A-Za-z])")
STOP = set("""a an and are as at be by for from has have in into is it its of on or that the their this to was were
which with not no do does than then so such can may will would should these those they them we our you your his her
there here also but if when where while each any all more most other one two three""".split())


# ------------------------------------------------------------------ files

def load() -> tuple[dict, dict]:
    return json.loads(CHECKLIST.read_text()), json.loads(SOURCES.read_text())


def item_text(item: dict) -> str:
    """The item's own wording: title, rule, why, check description and trace notes."""
    return " ".join([item["title"], item["rule"], item["why"], item["check"]["how"]] + [t["note"] for t in item["traces"]])


def text_hash(item: dict) -> str:
    """SHA-256 of the scored text, so a later edit without rescoring fails the check."""
    return hashlib.sha256(item_text(item).encode()).hexdigest()


# ------------------------------------------------------------------ wording

def r19_patterns() -> list[re.Pattern]:
    import yaml
    cfg = yaml.safe_load((ROOT / "tools" / "rules" / "config.yaml").read_text())
    # Inside words too (D-291): drop the leading word boundary the Rules Gate uses.
    pats = [re.compile(re.sub(r"^\\b", "", p), re.IGNORECASE) for p in cfg["banned_copy_patterns"]]
    pats += [re.compile(p) for p in cfg.get("banned_copy_case_sensitive", [])]
    return pats


def wording_problems(label: str, text: str, pats: list[re.Pattern]) -> list[str]:
    out = [f"{label}: banned word '{m.group(0)}' (R19)" for rx in pats for m in rx.finditer(text)]
    out += [f"{label}: dash {m.group(0)!r}" for m in DASHES.finditer(text)]
    out += [f"{label}: quotation mark (zero quotes, D-291)" for _ in QUOTE_MARKS.finditer(text)]
    return out


def strings(obj) -> list[str]:
    """Every string in a JSON value (keys and values), so JSON's own quotation marks are not counted."""
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [x for k, v in obj.items() for x in [k] + strings(v)]
    if isinstance(obj, list):
        return [x for v in obj for x in strings(v)]
    return []


def file_text(path: Path) -> str:
    raw = path.read_text()
    return "\n".join(strings(json.loads(raw))) if path.suffix == ".json" else raw


# ------------------------------------------------------------------ structure

def structure_problems(checklist: dict, sources: dict, today: dt.date | None = None) -> list[str]:
    today = today or dt.date.today()
    src = {s["id"]: s for s in sources["sources"]}
    sections = set(checklist["sections"])
    cats = set(checklist["categories"])
    out: list[str] = []
    seen = set()
    for s in sources["sources"]:
        v = s.get("verified") or {}
        if v.get("status") != "verified":
            out.append(f"{s['id']}: not verified")
        if s["read"]["basis"] not in READ_BASES | {"metadata_only"}:
            out.append(f"{s['id']}: unknown read basis {s['read']['basis']}")
        if s["access"] == "paywalled" and s["read"]["basis"] == "full_text" and not s["read"].get("free_version"):
            out.append(f"{s['id']}: paywalled source read in full without a free version")
        if s.get("quote") is not None:
            out.append(f"{s['id']}: a quote is recorded (zero quotes, D-291)")
        age = (today - dt.date.fromisoformat(s["last_checked"])).days
        if age < 0:
            out.append(f"{s['id']}: last checked {s['last_checked']} is in the future")
        if s["read"]["basis"] in READ_BASES and not s["read"].get("cache_files"):
            out.append(f"{s['id']}: read as {s['read']['basis']} but names no reading copy")
        if age > STALE_DAYS:
            out.append(f"{s['id']}: last checked {s['last_checked']}, more than {STALE_DAYS} days ago; re-check versions and corrections")
    for it in checklist["items"]:
        i = it["id"]
        if i in seen:
            out.append(f"{i}: duplicate id")
        seen.add(i)
        if it["category"] not in cats:
            out.append(f"{i}: unknown category {it['category']}")
        if not it["applies_to"] or not set(it["applies_to"]) <= sections:
            out.append(f"{i}: applies_to must name Part 4 sections from {sorted(sections)}")
        if it["check"]["type"] not in CHECK_TYPES:
            out.append(f"{i}: check type must be one of {sorted(CHECK_TYPES)}")
        p = it.get("paraphrase")
        if not p or p.get("text_sha256") != text_hash(it):
            out.append(f"{i}: paraphrase scores missing or stale (text changed since scoring); rerun paraphrase --write")
        elif p.get("flags"):
            out.append(f"{i}: paraphrase flags {p['flags']}")
        ids = [t["source"] for t in it["traces"]]
        if len(set(ids)) < 2:
            out.append(f"{i}: traced to fewer than two distinct sources")
        for t in it["traces"]:
            s = src.get(t["source"])
            if s is None:
                out.append(f"{i}: source {t['source']} not in sources.json")
                continue
            if s["read"]["basis"] not in READ_BASES:
                out.append(f"{i}: source {t['source']} was not read ({s['read']['basis']}); it cannot carry a trace")
            if t["basis"] != s["read"]["basis"]:
                out.append(f"{i}: trace to {t['source']} claims {t['basis']} but the source was read as {s['read']['basis']}")
            if not t.get("locator"):
                out.append(f"{i}: trace to {t['source']} has no locator")
    return out


# ------------------------------------------------------------------ paraphrase distance

def normalise(text: str) -> str:
    """NFKC (ligatures such as fi become two letters) and words broken across lines rejoined."""
    t = unicodedata.normalize("NFKC", text).replace("\u2019", "'")
    return re.sub(r"(\w)[-\u2010\u00ad]\s*\n\s*(\w)", r"\1\2", t)


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", normalise(text).lower())


def longest_shared_run(item: list[str], source: list[str]) -> int:
    """Length of the longest run of consecutive words the item shares with the source."""
    best = 0
    n = 1
    while n <= len(item):
        grams = {tuple(source[k:k + n]) for k in range(len(source) - n + 1)}
        if any(tuple(item[k:k + n]) in grams for k in range(len(item) - n + 1)):
            best = n
            n += 1
        else:
            break
    return best


def shingle_share(item: list[str], source: list[str], n: int = 5) -> float:
    a = {tuple(item[k:k + n]) for k in range(len(item) - n + 1)}
    if not a:
        return 0.0
    b = {tuple(source[k:k + n]) for k in range(len(source) - n + 1)}
    return len(a & b) / len(a)


def _vec(ws: list[str]) -> Counter:
    return Counter(w for w in ws if w not in STOP and len(w) > 2)


def _cos(a: Counter, b: Counter) -> float:
    num = sum(a[k] * b[k] for k in a.keys() & b.keys())
    den = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return num / den if den else 0.0


def max_window_cosine(item: list[str], source: list[str]) -> float:
    """Highest cosine similarity (content words) between the item and any source window of twice its length."""
    w = max(2 * len(item), 20)
    step = max(w // 4, 1)
    a = _vec(item)
    best = 0.0
    for k in range(0, max(len(source) - w, 0) + 1, step):
        best = max(best, _cos(a, _vec(source[k:k + w])))
    return best


def scores(text: str, source_text: str) -> dict:
    a, b = words(text), words(source_text)
    return {"max_shared_run_words": longest_shared_run(a, b), "ngram5_share": round(shingle_share(a, b), 4),
            "max_window_cosine": round(max_window_cosine(a, b), 3)}


def flagged(sc: dict, cosine_limit: float) -> list[str]:
    out = []
    if sc["max_shared_run_words"] > MAX_SHARED_RUN:
        out.append(f"shared run of {sc['max_shared_run_words']} words")
    if sc["ngram5_share"] > MAX_SHINGLE_SHARE:
        out.append(f"5-word shingle share {sc['ngram5_share']}")
    if sc["max_window_cosine"] > cosine_limit:
        out.append(f"window cosine {sc['max_window_cosine']} above {cosine_limit}")
    return out


def source_text(cache: Path, s: dict) -> str:
    parts = []
    if not s["read"].get("cache_files"):
        raise FileNotFoundError(f"{s['id']}: read as {s['read']['basis']} but no reading copy is named")
    for rel in s["read"]["cache_files"]:
        p = cache / rel
        if not p.exists():
            raise FileNotFoundError(f"{s['id']}: cache file {p} missing")
        raw = p.read_text()
        if p.suffix == ".json":  # a Crossref record: the abstract only
            m = json.loads(raw)["message"]
            raw = re.sub(r"<[^>]+>", " ", m.get("abstract", "") or "")
        parts.append(raw)
    return " ".join(parts)


def paraphrase(cache: Path, checklist: dict, sources: dict) -> tuple[dict, list[str]]:
    src = {s["id"]: s for s in sources["sources"]}
    limit = checklist["paraphrase_method"]["cosine_limit"]
    texts = {sid: source_text(cache, s) for sid, s in src.items() if s["read"]["basis"] in READ_BASES}
    out, problems = {}, []
    for it in checklist["items"]:
        per = {}
        for sid in sorted({t["source"] for t in it["traces"]}):
            sc = scores(item_text(it), texts[sid])
            per[sid] = sc
            for f in flagged(sc, limit):
                problems.append(f"{it['id']} vs {sid}: {f}")
        out[it["id"]] = {"by_source": per,
                         "max_shared_run_words": max(v["max_shared_run_words"] for v in per.values()),
                         "ngram5_share": max(v["ngram5_share"] for v in per.values()),
                         "max_window_cosine": max(v["max_window_cosine"] for v in per.values())}
    return out, problems


# ------------------------------------------------------------------ citation verification

def citation_config(sources: dict) -> dict:
    """pipeline/citation_check.py config: the Crossref source and one check per source with a DOI."""
    checks = []
    for s in sources["sources"]:
        v = s.get("verify")
        if not v:
            continue
        checks.append({"id": f"kb_b_{s['id']}", "source": "crossref_rest", "url": f"https://api.crossref.org/works/{s['doi']}",
                       "document": f"{s['authors']} ({s['year']}). {s['title']}. {s['venue']}.", "format": "html",
                       "patterns": v["patterns"], "quote": None, "finding": f"DOI {s['doi']} is registered to this work"})
    return {"sources": sources["access_sources"], "checks": checks}


def verify(sources: dict, fetch=None, today: str | None = None) -> dict:
    from pipeline import citation_check
    return citation_check.run(citation_config(sources), fetch=fetch, today=today)


def apply_verification(sources: dict, record: dict) -> list[str]:
    by_id = {c["id"]: c for c in record["checks"]}
    bad = []
    for s in sources["sources"]:
        c = by_id.get(f"kb_b_{s['id']}")
        if c is None:
            continue
        if c["matched"]:
            s["verified"] = {"status": "verified", "method": "Crossref DOI registration record read through the citation gate and download guard",
                             "url": c["url"], "date": record["checked"], "page_sha256": c["page_sha256"], "patterns_matched": len(c["patterns"])}
        else:
            s["verified"] = {"status": "not_verified", "missing": c["missing"], "date": record["checked"]}
            bad.append(s["id"])
    return bad


# ------------------------------------------------------------------ rendering

def cite(s: dict) -> str:
    wp = f" {s['working_paper']}." if s.get("working_paper") else ""
    doi = f" DOI {s['doi']}." if s.get("doi") else ""
    return f"{s['authors']} ({s['year']}). {s['title']}. {s['venue']}.{wp}{doi}"


def render(checklist: dict, sources: dict) -> str:
    src = {s["id"]: s for s in sources["sources"]}
    L = [f"# {checklist['title']}", ""]
    L += checklist["preamble"]
    L += ["", "## How to read an item", ""] + checklist["how_to_read"]
    L += ["", "## Section codes", "", "| Code | Part 4 section |", "| --- | --- |"]
    L += [f"| {k} | {v} |" for k, v in checklist["sections"].items()]
    for cat, cdesc in checklist["categories"].items():
        items = [i for i in checklist["items"] if i["category"] == cat]
        L += ["", f"## {cat}. {cdesc['name']}", "", cdesc["intro"], ""]
        for it in items:
            L += [f"### {it['id']}. {it['title']}", "", f"**Rule.** {it['rule']}", "", f"**Why.** {it['why']}", "",
                  f"**Applies to:** {', '.join(it['applies_to'])}. **Check:** {it['check']['type']}; {it['check']['how']}", "",
                  "**Traced to:**"]
            for t in it["traces"]:
                s = src[t["source"]]
                L.append(f"- {t['source']} ({s['short']}; {t['basis'].replace('_', ' ')}, {t['locator']}): {t['note']}")
            L.append("")
    L += ["## Sources", "", "Read basis: full text (an open copy read in full), abstract (the published or working-paper abstract only), "
          "metadata only (verified to exist, not read, so it carries no trace).", "",
          "| Id | Citation | Access | Read basis | Role |", "| --- | --- | --- | --- | --- |"]
    for s in sources["sources"]:
        L.append(f"| {s['id']} | {cite(s)} | {s['access'].replace('_', ' ')} | {s['read']['basis'].replace('_', ' ')} | {s['role']} |")
    L += ["", "Dropped: " + "; ".join(f"{d['citation']} ({d['reason']})" for d in sources.get("dropped", [])), ""]
    return "\n".join(L)


# ------------------------------------------------------------------ CLI

def cmd_check() -> int:
    checklist, sources = load()
    probs = structure_problems(checklist, sources)
    pats = r19_patterns()
    for path in (CHECKLIST, SOURCES, GUIDE, KB / "REVIEW.md"):
        probs += wording_problems(path.name, file_text(path), pats)
    if GUIDE.read_text() != render(checklist, sources):
        probs.append("STYLE-GUIDE.md differs from its rendering; run: python -m pipeline.kb_econ_style render")
    for p in probs:
        print(p)
    print(f"{len(checklist['items'])} items, {len(sources['sources'])} sources: {'FAIL' if probs else 'pass'}")
    return 1 if probs else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    p = sub.add_parser("paraphrase")
    p.add_argument("--cache", required=True)
    p.add_argument("--write", action="store_true")
    v = sub.add_parser("verify")
    v.add_argument("--write", action="store_true")
    sub.add_parser("render")
    a = ap.parse_args()
    if a.cmd == "check":
        return cmd_check()
    if a.cmd == "verify":
        sources = json.loads(SOURCES.read_text())
        rec = verify(sources)
        bad = apply_verification(sources, rec)
        for c in rec["checks"]:
            print(f"{c['id']}: {'matched' if c['matched'] else 'NOT MATCHED ' + '; '.join(c['missing'])}")
        if a.write:
            CITATION_RECORD.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
            SOURCES.write_text(json.dumps(sources, indent=1, ensure_ascii=False) + "\n")
        return 1 if bad else 0
    checklist, sources = load()
    if a.cmd == "render":
        GUIDE.write_text(render(checklist, sources))
        return 0
    if a.cmd == "paraphrase":
        res, probs = paraphrase(Path(a.cache).expanduser(), checklist, sources)
        for p_ in probs:
            print(p_)
        if a.write:
            for it in checklist["items"]:
                r = res[it["id"]]
                it["paraphrase"] = {"max_shared_run_words": r["max_shared_run_words"], "ngram5_share": r["ngram5_share"],
                                    "max_window_cosine": r["max_window_cosine"],
                                    "flags": [p_.split(": ", 1)[1] for p_ in probs if p_.startswith(it["id"] + " ")],
                                    "checked": dt.date.today().isoformat(), "text_sha256": text_hash(it)}
            CHECKLIST.write_text(json.dumps(checklist, indent=1, ensure_ascii=False) + "\n")
        print(f"{len(res)} items scored; {len(probs)} flags")
        return 1 if probs else 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
