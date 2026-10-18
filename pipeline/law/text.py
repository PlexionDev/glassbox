"""Text from official PDFs, and statute sections from that text (law corpus; D-186).

What:   pdf_text()   every page's text (statutes);
        bill_lines() a bill's numbered lines, 'p<page> l<line>: text' (the printed margin numbers);
        consolidated_sections()  sections of a Pennsylvania Consolidated Statutes title PDF ('§ 501. Definitions.'),
                     body only (the table of contents is skipped; a heading counts only if the contents list it);
        mpc_sections()  sections of the Municipalities Planning Code ('Section 107. Definitions.--');
        bill_cites()  sections a bill version's text names (what it amends or adds).
Why:    Records hold section-by-section current text (LAW-MOTOR-BUILD.md §3a) so every cited section can be checked.
Method: pypdf (BSD-3) text extraction; regular expressions on line starts; no AI.
"""

from __future__ import annotations

import re
from pathlib import Path

CS_HEAD = re.compile(r"^§ (\d+(?:\.\d+)?)\. +(.+)$")
CHAPTER = re.compile(r"^(?:CHAPTER|SUBCHAPTER|PART|ARTICLE) [0-9IVXLA-Z.]+\s*$")
MPC_HEAD = re.compile(r"^Section (\d+(?:\.\d+)?(?:-[A-Z])?)\. +(.*)$")
EFFECTIVE = re.compile(r"\(([^()]*\beff\.[^()]*)\)")


def pdf_text(pdf: Path) -> str:
    import pypdf

    return "\n".join((p.extract_text() or "") for p in pypdf.PdfReader(str(pdf)).pages)


def bill_lines(pdf: Path) -> str:
    """Numbered lines of a bill PDF, as bills/reader.py writes them (same rule, written here to keep the packages apart)."""
    import pypdf

    out = []
    for i, page in enumerate(pypdf.PdfReader(str(pdf)).pages, start=1):
        for raw in page.extract_text(extraction_mode="layout").splitlines():
            m = re.match(r"^\s*(\d+)\s\s(.*)$", raw)
            if m:
                out.append(f"p{i} l{int(m.group(1))}: " + re.sub(r"\s+", " ", m.group(2)).strip())
    return "\n".join(out) + "\n"


def plain(numbered: str) -> str:
    """Numbered lines joined into running text (prefixes dropped, whitespace collapsed)."""
    return re.sub(r"\s+", " ", " ".join(re.sub(r"^p\d+ l\d+: ", "", r) for r in numbered.splitlines())).strip()


def _effective(text: str) -> str | None:
    notes = EFFECTIVE.findall(text)
    return re.sub(r"\s+", " ", notes[-1]).strip() if notes else None


def consolidated_sections(text: str) -> list[dict]:
    """[{section, heading, chapter, text, effective}] from a Consolidated Statutes title, in order."""
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if CHAPTER.match(l.strip()) and l.strip().startswith("CHAPTER")), 0)
    toc = {m.group(1) for l in lines[:start] if (m := CS_HEAD.match(l.strip()))}
    out: list[dict] = []
    chapter = None
    cur: dict | None = None
    for raw in lines[start:]:
        line = raw.strip()
        if line.startswith("CHAPTER "):
            chapter = line.split()[1]
        if CHAPTER.match(line):
            cur = None  # a heading block (chapter title, its contents list, enactment note) belongs to no section
            continue
        m = CS_HEAD.match(line)
        if m and (not toc or m.group(1) in toc) and not (cur and cur["section"] == m.group(1)):
            cur = {"section": m.group(1), "heading": m.group(2).rstrip("."), "chapter": chapter, "lines": []}
            out.append(cur)
            continue
        if cur is not None and line:
            cur["lines"].append(line)
    for s in out:
        s["text"] = "\n".join(s.pop("lines")).strip()
        s["effective"] = _effective(s["text"])
    return [s for s in out if s["text"]]


def mpc_sections(text: str) -> list[dict]:
    """[{section, heading, chapter (article), text, effective}] from the Municipalities Planning Code."""
    out: list[dict] = []
    article = None
    cur: dict | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("ARTICLE "):
            article = line.split()[1]
            cur = None
            continue
        m = MPC_HEAD.match(line)
        if m and (m.group(2)[:1].isupper() or m.group(2).startswith("(")):
            cur = {"section": m.group(1), "chapter": article, "lines": [line]}
            out.append(cur)
            continue
        if cur is not None and line:
            cur["lines"].append(line)
    for s in out:
        body = " ".join(s["lines"])
        head = re.match(r"^Section [^ ]+ +(.*?)(?:--|\.--)", body)
        s["heading"] = (head.group(1) if head else body[:80]).strip().rstrip(".")
        s["text"] = "\n".join(s.pop("lines")).strip()
        s["effective"] = _effective(s["text"])
    # An act printed with a contents list names each section twice: the body's (later) entry is the section.
    last = {s["section"]: i for i, s in enumerate(out)}
    return [s for i, s in enumerate(out) if last[s["section"]] == i]


def bill_cites(running_text: str, code: str) -> list[str]:
    """Section numbers a bill's text names, in order of first mention: '§ 307.' (or '§ 6303 . ', as some bills print
    headings) for a Consolidated Statutes title, 'Section 603' for the Municipalities Planning Code. A section of another
    title ('68 Pa.C.S. § 5103.') is skipped."""
    if code == "MPC":
        rx = re.compile(r"\bSection (\d+(?:\.\d+)?(?:-[A-Z])?)\b")
    else:
        rx = re.compile(r"§ ?(\d+(?:\.\d+)?) ?\.")
    own = code.split()[0]
    seen: list[str] = []
    for m in rx.finditer(running_text):
        other = re.search(r"(\d+) Pa\. ?C\. ?S\. ?$", running_text[max(0, m.start() - 20):m.start()])
        if code != "MPC" and other and other.group(1) != own:
            continue
        if m.group(1) not in seen:
            seen.append(m.group(1))
    return seen


def running_text(pdf: Path, trailing_line_numbers: bool = False, strip: list[str] | None = None) -> str:
    """A PDF's text as one whitespace-normalised string. With trailing_line_numbers (Washington session laws), the
    printed line numbers at the end of each line (1, 2, 3 ... per page) are removed; `strip` lists regular
    expressions for running page headers or footers (e.g. 'p. 3 E2SHB 1110.SL'), removed line by line."""
    import pypdf

    pages = []
    for p in pypdf.PdfReader(str(pdf)).pages:
        lines = [l for l in (p.extract_text() or "").splitlines() if not any(re.fullmatch(rx, l.strip()) for rx in strip or [])]
        pages.append(strip_line_numbers(lines) if trailing_line_numbers else " ".join(lines))
    return re.sub(r"\s+", " ", " ".join(pages)).strip()


def strip_line_numbers(lines: list[str]) -> str:
    """One page's lines without the printed line numbers that end them (1, 2, 3 ... in order; a line whose last
    number is not the next one keeps it)."""
    out, k = [], 1
    for line in lines:
        for want in (k, k + 1):  # one missed number (a line extracted without it) does not stop the stripping
            m = re.search(rf"(?<!\d)\s?{want}\s*$", line)
            if m:
                line, k = line[:m.start()], want + 1
                break
        out.append(line)
    return " ".join(out)
