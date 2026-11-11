"""Release-build PDFs (D-371): make briefs-pdf prints the dashboard output samples with the briefs, R14 counts the
numbers a browser draws for ordered lists, and R16 has a page-limit table for the output samples."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import yaml

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("brief_check", ROOT / "tools/brief_check.py")
bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bc)
_rspec = importlib.util.spec_from_file_location("rules_check", ROOT / "tools/rules_check.py")
rc = importlib.util.module_from_spec(_rspec)
sys.modules["rules_check"] = rc  # dataclasses need the module registered
_rspec.loader.exec_module(rc)
CONFIG = yaml.safe_load((ROOT / "tools/rules/config.yaml").read_text())


def test_ordered_list_markers_counted():
    html = ("<ol><li>a</li><li>b<ul><li>x</li></ul></li></ol><ul><li>y</li></ul>"
            '<ol start="9"><li>c</li><li>d</li></ol>')
    assert bc.list_marker_digits(html) == (["1", "2", "9", "1", "0"], [])
    assert bc.list_marker_digits("<ul><li>a</li></ul><p>12</p>") == ([], [])


def test_unmodelled_list_numbering_fails_loudly(tmp_path):
    for html, what in (('<ol type="a"><li>x</li></ol>', "type"), ("<ol reversed><li>x</li></ol>", "reversed"),
                       ('<ol><li value="7">x</li></ol>', "value")):
        assert any(what in u for u in bc.list_marker_digits(html)[1]), html
        page = tmp_path / "docs/generated/x/memo.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(html)
        pdf = page.with_suffix(".pdf")
        from pypdf import PdfWriter
        w = PdfWriter()
        w.add_blank_page(612, 792)
        with pdf.open("wb") as fh:
            w.write(fh)
        probs = bc.check_pdf(tmp_path, pdf, {"docs/generated/x/memo.html": "x"}, {})
        assert any("counts only plain" in p for p in probs), probs


def test_every_output_sample_kind_has_a_limit_entry():
    limits = CONFIG["generated_outputs_pdf_page_limits"]
    kinds = {p.stem + ".pdf" for p in (ROOT / "docs/generated/outputs").rglob("*.html")}
    assert kinds and kinds <= set(limits)
    assert limits["memo.pdf"] == 2  # "One to two pages for staff" (app/lib/outputs/generate.ts)


def test_briefs_print_the_output_samples():
    sys.path.insert(0, str(ROOT))
    from pipeline import briefs
    pages = briefs.pages_to_print({"docs/generated/pa-adu/brief.html": "", "docs/generated/pa-adu/brief.md": ""})
    samples = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "docs/generated/outputs").rglob("*.html"))
    assert samples and set(samples) <= set(pages)
    assert "docs/generated/pa-adu/brief.html" in pages and not any(p.endswith(".md") for p in pages)


def _r16(tmp_path, monkeypatch, files: dict[str, int]):
    for rel in files:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(b"%PDF")
    monkeypatch.setattr(rc, "ROOT", tmp_path)
    monkeypatch.setattr(rc, "_brief_check", lambda: SimpleNamespace(pdf_pages=lambda p: files[p.relative_to(tmp_path).as_posix()]))
    return rc.r16_limits()


def test_r16_output_limits(tmp_path, monkeypatch):
    ok = _r16(tmp_path, monkeypatch, {"docs/generated/outputs/a/memo.pdf": 2, "docs/generated/outputs/a/paper.pdf": 40,
                                      "docs/generated/pa-adu/brief.pdf": 1})
    assert ok.status == "PASS"
    assert any("paper.pdf: no stated length" in d for d in ok.details)


def test_r16_memo_over_two_pages_fails(tmp_path, monkeypatch):
    r = _r16(tmp_path, monkeypatch, {"docs/generated/outputs/a/memo.pdf": 3})
    assert r.status == "FAIL"


def test_r16_brief_named_like_an_output_kind_still_needs_a_limit(tmp_path, monkeypatch):
    # The output-sample table applies only under docs/generated/outputs.
    r = _r16(tmp_path, monkeypatch, {"docs/generated/pa-adu/paper.pdf": 1})
    assert r.status == "FAIL"
