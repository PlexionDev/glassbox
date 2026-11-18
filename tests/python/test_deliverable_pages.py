"""D-426: the two page-limited submission documents fit the contest's limits when printed honestly.

docs/CHALLENGE_SPEC.md "Deliverables": the Model & Assumptions Overview "no more than 25 pages (single-spaced)" and the
Policy scenario comparison "up to 4 pages (single-spaced)". pipeline/deliverable_pages.py prints both with the local
permissive Chromium that make briefs-pdf uses. These tests check:
- the print settings are honest, read back from each page's own stylesheet: US Letter, one-inch margins, body text at
  11pt or more, single-spaced (line height at most 1.25), tables at 10pt or more, nothing hidden;
- the Overview's HTML keeps every word and every number anchor of its Markdown (the converter drops nothing);
- printed, the Overview is at most 25 pages and the comparison at most 4 (skipped only where no Chromium is installed;
  tests/python/test_overview_length.py is the fallback there).
No network; the print reads local files only.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from pipeline import briefs
from pipeline import deliverable_pages as dp

ROOT = Path(__file__).resolve().parents[2]


def _css(html_text: str) -> str:
    return "\n".join(re.findall(r"<style>(.*?)</style>", html_text, re.S))


def _last(css: str, pattern: str) -> str:
    hits = re.findall(pattern, css)
    assert hits, pattern
    return hits[-1]


def _pt(v: str) -> float:
    return float(v[:-2]) if v.endswith("pt") else float(v[:-2]) * 0.75 if v.endswith("px") else float("nan")


def _honest(css: str, body_sel: str) -> None:
    # The last @page rule wins: Letter with one-inch margins on every side.
    page = _last(css, r"@page \{([^}]*)\}")
    assert "size: Letter" in page, page
    margin = re.search(r"margin: ([^;]+);", page).group(1).split()
    assert margin and all(m == "1in" for m in margin), page
    # Body text: the body rule's size and line height (the last rule for the selector, print rules included).
    rules = re.findall(re.escape(body_sel) + r" \{([^}]*)\}", css)
    size = height = None
    for r in rules:
        m = re.search(r"font: ([\d.]+pt)/([\d.]+)", r)
        if m:
            size, height = _pt(m.group(1)), float(m.group(2))
        m = re.search(r"font-size: ([\d.]+pt)", r)
        if m:
            size = _pt(m.group(1))
        m = re.search(r"line-height: ([\d.]+)", r)
        if m:
            height = float(m.group(1))
    assert size is not None and size >= dp.PRINT_FLOOR["body_pt"], (body_sel, size)
    assert height is not None and height <= dp.PRINT_FLOOR["max_line_height"], (body_sel, height)
    assert not re.search(r"display:\s*none|visibility:\s*hidden|font-size:\s*0", css)


def test_overview_print_settings_are_honest():
    css = _css(dp.overview_page(ROOT / dp.OVERVIEW_MD))
    _honest(css, "body")
    assert all(_pt(v) >= 10 for v in re.findall(r"table \{[^}]*font-size: ([\d.]+pt)", css))
    assert all(_pt(v) >= 9.5 for v in re.findall(r"font: ([\d.]+pt)", css))


def test_comparison_print_settings_are_honest():
    css = _css((ROOT / briefs.PSC_HTML).read_text())
    _honest(css, "body.comparison")
    assert all(_pt(v) >= 10 for v in re.findall(r"body\.comparison table \{ font-size: ([\d.]+pt)", css))


def test_limits_match_the_rules_gate_and_the_contest():
    cfg = yaml.safe_load((ROOT / "tools/rules/config.yaml").read_text())["deliverable_pdf_page_limits"]
    assert cfg == {"overview.pdf": 25, "comparison.pdf": 4}
    assert {k: v[1] for k, v in dp.LIMITS.items()} == {"overview": 25, "comparison": 4}
    spec = (ROOT / "docs/CHALLENGE_SPEC.md").read_text()
    assert "no more than 25 pages (single-spaced)" in spec and "up to 4 pages (single-spaced)" in spec


def _words(text: str) -> list[str]:
    return sorted(re.findall(r"[A-Za-z0-9]+", text))


def test_overview_html_keeps_every_word_and_anchor():
    md = (ROOT / dp.OVERVIEW_MD).read_text()
    page = dp.overview_page(ROOT / dp.OVERVIEW_MD)
    body = page.split("<main>", 1)[1]
    md_plain = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    md_plain = re.sub(r"\]\(([^)\s]+)\)", "] ", md_plain)  # link targets become href attributes, not text
    md_plain = re.sub(r"^\d+\. ", "", md_plain, flags=re.M)  # ordered-list numbers are drawn by the browser
    md_plain = re.sub(r"</?(?:span|code)\b[^>]*>", " ", md_plain)  # the inline HTML the Overview uses (code text like <FIPS> stays)
    html_plain = re.sub(r"<[^>]+>", " ", body)
    import html as _h
    assert _words(_h.unescape(html_plain)) == _words(md_plain)
    anchors = re.findall(r'<span class="n" [^>]*>[^<]*</span>', md)
    assert anchors and all(a in body for a in anchors)


def test_converter_basics():
    out = dp.md_to_html("# T\n\nA **b** *c* `d` [e](f.md)\n\n| x | y |\n| --- | --- |\n| 1 | 2 |\n\n- p\n- q\n\n1. r\n2. s\n\n```\na  b\n```\n")
    assert "<h1>T</h1>" in out and "<strong>b</strong>" in out and "<em>c</em>" in out and "<code>d</code>" in out
    assert '<a href="f.md">e</a>' in out and "<td>1</td><td>2</td>" in out
    assert "<ul><li>p</li><li>q</li></ul>" in out and "<ol><li>r</li><li>s</li></ol>" in out and "<pre>a  b</pre>" in out


@pytest.mark.skipif(briefs.chromium() is None, reason="no permissive local Chromium; test_overview_length.py is the fallback")
def test_printed_documents_are_within_their_limits(tmp_path):
    result = dp.print_all(out_dir=tmp_path)
    for name, r in result.items():
        assert r["pages"] <= r["limit"], f"{name}: {r['pages']} printed pages > {r['limit']} ({r['source']})"
