"""Page check for the two page-limited submission documents — `make deliverable-pages` (D-426).

What:   Prints the Model & Assumptions Overview (docs/MODEL_ASSUMPTIONS_OVERVIEW.md, at most 25 single-spaced pages) and
        the Policy Scenario Comparison (docs/generated/policy-scenario-comparison/comparison.html, the generated page
        behind docs/POLICY_SCENARIO_COMPARISON.md, at most 4 single-spaced pages) to PDF with the same local permissive
        Chromium that make briefs-pdf uses, counts the printed pages and fails if either is over its limit.
Why:    The contest limits the two documents by printed pages (docs/CHALLENGE_SPEC.md, Deliverables). The build never
        printed the Overview, so its length was never checked.
Method: The Overview's Markdown is turned into one HTML page by the small converter below (headings, paragraphs, lists,
        pipe tables, code blocks, links, bold, italic, inline code; inline HTML such as the number anchors passes
        through; HTML comments are dropped, nothing else is). Both pages print on US Letter with honest settings:
        body text no smaller than 11pt, single-spaced, one-inch margins (PRINT_FLOOR; tests/python/test_deliverable_pages.py
        reads them back from each page's stylesheet, so a smaller type or narrower margin fails the test, not only a
        longer document). Tables print at 10pt and code at 9.5pt.
Output: outputs/deliverables/{overview,comparison}.pdf, the Overview's HTML and pages.json (git-ignored).
Record: with --record (make deliverable-record, D-432), also runs the R14 number check (tools/brief_check.py) and writes
        validation/freeze5/deliverable_pages.json (committed): each document's source and its SHA-256, printed pages
        and limit, and the anchored-number totals (all, per check, files and PDFs, problems), with the model code, so
        slides can cite a file in the repository. tests/python/test_deliverable_record.py checks it against a fresh run.
Usage:  uv run --frozen python -m pipeline.deliverable_pages           (print and check; exit 1 when over a limit)
        uv run --frozen python -m pipeline.deliverable_pages --record  (the same, then the R14 check and the record)
"""

from __future__ import annotations

import html
import json
import re
import sys
import tempfile
from pathlib import Path

import yaml

from pipeline.briefs import PSC_HTML, chromium, print_pdf

ROOT = Path(__file__).resolve().parent.parent
OVERVIEW_MD = "docs/MODEL_ASSUMPTIONS_OVERVIEW.md"
OUT = "outputs/deliverables"
# name: (source page, page limit). The comparison prints from the page make briefs writes; the Overview from its Markdown.
# The limits are the Rules Gate's (tools/rules/config.yaml deliverable_pdf_page_limits, R16), so the two cannot differ.
_CONFIG_LIMITS = yaml.safe_load((ROOT / "tools/rules/config.yaml").read_text())["deliverable_pdf_page_limits"]
LIMITS = {name: (src, _CONFIG_LIMITS[f"{name}.pdf"]) for name, src in (("overview", OVERVIEW_MD), ("comparison", PSC_HTML))}
# Lane f7/handon (D-531): the one-page printed pages a member hands on, printed with the same Chromium and recorded with
# their page counts (limit one page each, the Rules Gate's generated_pdf_page_limits): the hearing cards and the
# legislator's one-table comparison. Each prints with its own page's stylesheet (@page rule), as make briefs-pdf does.
_GEN_LIMITS = yaml.safe_load((ROOT / "tools/rules/config.yaml").read_text())["generated_pdf_page_limits"]
ONE_PAGE = {f"hearing-card-{b}": f"docs/generated/hearing-cards/{b}.html" for b in ("hb2186", "sb1346", "hb2185", "hb2155")}
ONE_PAGE["legislator-table"] = "docs/generated/legislator-comparison/legislator-table.html"
ONE_PAGE_LIMITS = {name: _GEN_LIMITS[Path(src).name.removesuffix(".html") + ".pdf"] for name, src in ONE_PAGE.items()}
# The honest print settings both pages must meet (checked from each page's own stylesheet by the test).
PRINT_FLOOR = {"body_pt": 11.0, "margin_in": 1.0, "max_line_height": 1.25}

OVERVIEW_CSS = """
:root { --ink:#1b1f24; --muted:#59636e; --rule:#d0d7de; --accent:#0b5cad; --panel:#f6f8fa; --bg:#ffffff; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink); font: 11pt/1.2 -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; }
main { max-width: 7.6in; margin: 0 auto; padding: 24px 16px; }
h1 { font-size: 16pt; line-height: 1.2; margin: 14pt 0 4pt; }
h2 { font-size: 13pt; line-height: 1.2; margin: 10pt 0 3pt; }
h3 { font-size: 11.5pt; margin: 8pt 0 2pt; }
p { margin: 0 0 5pt; }
ul, ol { margin: 0 0 5pt; padding-left: 18pt; }
li { margin: 0 0 2pt; }
hr { border: 0; border-top: 1px solid var(--rule); margin: 6pt 0; }
thead { display: table-row-group; }
table { border-collapse: collapse; width: 100%; margin: 3pt 0 6pt; font-size: 10pt; line-height: 1.2; }
th, td { border-bottom: 1px solid var(--rule); padding: 2pt 4pt; text-align: left; vertical-align: top; }
pre { font: 9.5pt/1.2 ui-monospace, Menlo, Consolas, monospace; white-space: pre-wrap; margin: 3pt 0 6pt; }
code { font: 9.5pt/1.2 ui-monospace, Menlo, Consolas, monospace; overflow-wrap: anywhere; }
a { color: var(--accent); }
@page { size: Letter; margin: 1in; }
@media print { main { max-width: none; padding: 0; } a { color: inherit; } }
"""


# --------------------------------------------------------------------------- Markdown to HTML (the subset the Overview uses)

_CODE = re.compile(r"`([^`]+)`")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITAL = re.compile(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?![*\w])")


def inline(text: str) -> str:
    """Inline Markdown; HTML already in the text (the number anchors) is kept as written."""
    codes: list[str] = []

    def keep(m):
        codes.append(f"<code>{html.escape(m.group(1), quote=False)}</code>")
        return f"\x00{len(codes) - 1}\x00"
    text = _CODE.sub(keep, text)
    text = _LINK.sub(lambda m: f'<a href="{html.escape(m.group(2))}">{m.group(1)}</a>', text)
    text = _BOLD.sub(r"<strong>\1</strong>", text)
    text = _ITAL.sub(r"<em>\1</em>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], text)


def _cells(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", line)]


_ITEM = re.compile(r"^(\s*)([-*]|\d+\.)\s+(.*)$")


def md_to_html(md: str) -> str:
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    lines = md.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s:
            i += 1
            continue
        if s.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            out.append("<pre>" + html.escape("\n".join(lines[i + 1:j]), quote=False) + "</pre>")
            i = j + 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", s)
        if m:
            n = len(m.group(1))
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
            i += 1
            continue
        if re.fullmatch(r"(-{3,}|\*{3,})", s):
            out.append("<hr>")
            i += 1
            continue
        if s.startswith("|") and i + 1 < len(lines) and re.fullmatch(r"\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?", lines[i + 1].strip()):
            head = _cells(s)
            rows = []
            j = i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                rows.append(_cells(lines[j]))
                j += 1
            th = "".join(f"<th>{inline(c)}</th>" for c in head)
            body = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows)
            out.append(f"<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>")
            i = j
            continue
        m = _ITEM.match(line)
        if m:
            ordered = m.group(2)[0].isdigit()
            items: list[str] = []
            j = i
            while j < len(lines) and lines[j].strip():
                mm = _ITEM.match(lines[j])
                if mm and (mm.group(2)[0].isdigit()) == ordered:
                    items.append(mm.group(3))
                else:
                    items[-1] += " " + lines[j].strip()  # a continuation line of the item
                j += 1
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{inline(t)}</li>" for t in items) + f"</{tag}>")
            i = j
            continue
        para = [s]
        j = i + 1
        while j < len(lines) and lines[j].strip() and not re.match(r"^(#{1,6}\s|```|\||-{3,}$|\s*([-*]|\d+\.)\s)", lines[j]):
            para.append(lines[j].strip())
            j += 1
        out.append(f"<p>{inline(' '.join(para))}</p>")
        i = j
    return "\n".join(out)


def overview_page(md_path: Path) -> str:
    md = md_path.read_text()
    title = re.search(r"^#\s+(.*)$", md, re.M)
    title_text = re.sub(r"<[^>]+>", "", title.group(1)) if title else md_path.stem
    return (f'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>{html.escape(title_text)}</title>\n'
            f"<style>{OVERVIEW_CSS}</style>\n</head>\n<body>\n<main>\n{md_to_html(md)}\n</main>\n</body>\n</html>\n")


# --------------------------------------------------------------------------- print and count


def pdf_pages(path: Path) -> int:
    from pypdf import PdfReader
    return len(PdfReader(str(path)).pages)


def print_all(root: Path = ROOT, out_dir: Path | None = None) -> dict[str, dict]:
    """Print both documents; returns {name: {pages, limit, source}}. Raises RuntimeError without a local Chromium."""
    exe = chromium()
    if exe is None:
        raise RuntimeError("no permissive local Chromium found (set GLASSBOX_CHROMIUM or install Playwright's Chromium)")
    out_dir = out_dir or root / OUT
    out_dir.mkdir(parents=True, exist_ok=True)
    result = {}
    with tempfile.TemporaryDirectory() as profile:
        for name, (src, limit) in LIMITS.items():
            if src.endswith(".md"):
                page = out_dir / f"{name}.html"
                page.write_text(overview_page(root / src))
            else:
                page = root / src
            pdf = out_dir / f"{name}.pdf"
            print_pdf(exe, f"{profile}/{name}", page, pdf)
            result[name] = {"source": src, "pages": pdf_pages(pdf), "limit": limit}
        for name, src in ONE_PAGE.items():
            if not (root / src).is_file():
                continue
            # in their own folder: outputs/deliverables/*.pdf are the contest deliverables R16 holds to the contest's limits;
            # these pages are held to one page by generated_pdf_page_limits on their docs/generated prints
            pdf = out_dir / "one-page" / f"{name}.pdf"
            pdf.parent.mkdir(parents=True, exist_ok=True)
            print_pdf(exe, f"{profile}/{name}", root / src, pdf)
            result[name] = {"source": src, "pages": pdf_pages(pdf), "limit": ONE_PAGE_LIMITS[name], "one_page": True}
    (out_dir / "pages.json").write_text(json.dumps(result, indent=1) + "\n")
    return result


RECORD = "validation/freeze5/deliverable_pages.json"


def model_code(root: Path = ROOT) -> str:
    """The model code hash the published runs carry (the Pennsylvania answer bundle's current-law run)."""
    return json.loads((root / "app/public/bundles/pa/answers.json").read_text())["runs"]["current"]["model_code_sha256"]


def sha256_file(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_record(pages: dict[str, dict], problems: list[str], stats: dict, root: Path = ROOT) -> dict:
    """D-432: the committed record of the printed page counts and the R14 anchored-number totals."""
    return {
        "what": "Printed pages of the two page-limited submission documents (make deliverable-pages) and the totals of the "
                "Rules Gate's number check (tools/brief_check.py, R14), recorded so slides can cite a committed file",
        "decision": "D-432",
        "model_code_sha256": model_code(root),
        "produced_by": "make deliverable-record (uv run --frozen python -m pipeline.deliverable_pages --record)",
        "print_settings": {"paper": "US Letter", "margins_in": PRINT_FLOOR["margin_in"], "body_text_pt_at_least": PRINT_FLOOR["body_pt"],
                           "line_height_at_most": PRINT_FLOOR["max_line_height"]},
        "deliverables": {name: {"source": r["source"], "source_sha256": sha256_file(root / r["source"]), "pages": r["pages"], "limit": r["limit"],
                                "within_limit": r["pages"] <= r["limit"]} for name, r in pages.items() if not r.get("one_page")},
        # D-531: the one-page pages a member hands on (hearing cards, the legislator table), each printed and counted
        "one_page_documents": {name: {"source": r["source"], "source_sha256": sha256_file(root / r["source"]), "pages": r["pages"], "limit": r["limit"],
                                      "within_limit": r["pages"] <= r["limit"]} for name, r in pages.items() if r.get("one_page")},
        "anchored_numbers": {"total": stats["numbers"], "files": stats["files"], "pdfs": stats["pdfs"], "problems": len(problems),
                             "by_check": dict(sorted(stats.get("by_check", {}).items())),
                             "note": "Counts depend on which git-ignored raw files are present with their recorded SHA-256 "
                                     "(place and workspace checks read them where present; D-417); this record was made "
                                     "with the full local data setup."},
    }


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        result = print_all()
    except RuntimeError as e:
        print(f"deliverable pages: {e}")
        return 1
    over = False
    for name, r in result.items():
        ok = r["pages"] <= r["limit"]
        over |= not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {r['pages']} printed pages (limit {r['limit']}; {r['source']})")
    if "--record" in argv:
        import importlib.util
        spec = importlib.util.spec_from_file_location("brief_check", ROOT / "tools/brief_check.py")
        bc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bc)
        problems, stats = bc.check_tree(ROOT)
        rec = build_record(result, problems, stats)
        (ROOT / RECORD).write_text(json.dumps(rec, indent=1) + "\n")
        print(f"record: {RECORD} ({stats['numbers']} anchored numbers, {len(problems)} problem(s))")
        if problems:
            return 1
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main())
