"""D-432: the committed record of the deliverables' printed pages and the R14 number-check totals.

validation/freeze5/deliverable_pages.json (make deliverable-record) lets slides cite a committed file for each
page-limited document's printed page count and limit, and for the anchored-number totals. These tests check that the
record is well formed and current: its model code is the published runs', its limits are the Rules Gate's, each source
file's SHA-256 is the file's now, and, where the prints are present (outputs/deliverables and docs/generated PDFs, which
are git-ignored), the printed page counts and a fresh run of tools/brief_check.py match it. Skipped only where the prints
are absent.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
import yaml

from pipeline import deliverable_pages as dp

ROOT = Path(__file__).resolve().parents[2]
REC = ROOT / dp.RECORD
MODEL_CODE = "f8f9e6babeabb1b4"  # model version 6 (D-452); was 641528e1316813cf


def _rec() -> dict:
    return json.loads(REC.read_text())


def _brief_check():
    spec = importlib.util.spec_from_file_location("brief_check", ROOT / "tools/brief_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _prints_present() -> bool:
    return all((ROOT / dp.OUT / f"{n}.pdf").is_file() for n in dp.LIMITS) and any((ROOT / "docs/generated").rglob("*.pdf"))


def test_record_is_well_formed_and_current():
    r = _rec()
    assert r["decision"] == "D-432"
    assert r["model_code_sha256"] == MODEL_CODE == dp.model_code(ROOT)
    limits = yaml.safe_load((ROOT / "tools/rules/config.yaml").read_text())["deliverable_pdf_page_limits"]
    assert set(r["deliverables"]) == set(dp.LIMITS) == {"overview", "comparison"}
    for name, d in r["deliverables"].items():
        assert d["source"] == dp.LIMITS[name][0]
        assert d["limit"] == limits[f"{name}.pdf"] == dp.LIMITS[name][1]
        assert isinstance(d["pages"], int) and 1 <= d["pages"] <= d["limit"] and d["within_limit"] is True
        assert d["source_sha256"] == dp.sha256_file(ROOT / d["source"]), f"{d['source']} changed since the record: run make deliverable-record"
    a = r["anchored_numbers"]
    assert a["problems"] == 0 and a["total"] > 1_000_000 and a["files"] > 100
    assert sum(a["by_check"].values()) == a["total"]


def test_build_record_shape(tmp_path):
    (tmp_path / "app/public/bundles/pa").mkdir(parents=True)
    (tmp_path / "app/public/bundles/pa/answers.json").write_text(json.dumps({"runs": {"current": {"model_code_sha256": "abc"}}}))
    for name, (src, _lim) in dp.LIMITS.items():
        (tmp_path / src).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / src).write_text(name)
    pages = {name: {"source": src, "pages": 3, "limit": lim} for name, (src, lim) in dp.LIMITS.items()}
    rec = dp.build_record(pages, [], {"numbers": 7, "files": 2, "pdfs": 1, "by_check": {"a": 3, "b": 4}}, tmp_path)
    assert rec["model_code_sha256"] == "abc"
    assert rec["anchored_numbers"]["total"] == 7 and rec["anchored_numbers"]["by_check"] == {"a": 3, "b": 4}
    assert all(d["within_limit"] and len(d["source_sha256"]) == 64 for d in rec["deliverables"].values())


@pytest.mark.skipif(not _prints_present(), reason="prints absent (git-ignored): make briefs-pdf and make deliverable-pages")
def test_record_matches_the_prints_and_a_fresh_number_check():
    r = _rec()
    for name, d in r["deliverables"].items():
        assert dp.pdf_pages(ROOT / dp.OUT / f"{name}.pdf") == d["pages"], f"{name}: printed pages differ from the record"
    problems, stats = _brief_check().check_tree(ROOT)
    assert problems == [], problems[:5]
    a = r["anchored_numbers"]
    assert (stats["numbers"], stats["files"], stats["pdfs"]) == (a["total"], a["files"], a["pdfs"])
    assert dict(sorted(stats["by_check"].items())) == a["by_check"]
