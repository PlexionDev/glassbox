"""R14 for the test record page (D-427): the committed app/public/bundles/scorecard.json passes the number check; the
known results read as their result files record them; a changed figure, result, date or source, a sealed source and
a figure typed into the copy each fail."""

import importlib.util
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("brief_check", ROOT / "tools/brief_check.py")
bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bc)


def _doc() -> dict:
    return json.loads((ROOT / bc.SCORECARD).read_text())


def _tree(tmp_path: Path) -> Path:
    doc = _doc()
    rels = {bc.SCORECARD, *(s["path"] for s in doc["sources"].values()), *(f["path"] for t in doc["tests"] for f in t["files"])}
    for rel in rels:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    return tmp_path


def _edit(root: Path, fn) -> list[str]:
    p = root / bc.SCORECARD
    doc = json.loads(p.read_text())
    fn(doc)
    p.write_text(json.dumps(doc))
    return bc.scorecard_problems(root)[0]


def _test(doc: dict, key: str) -> dict:
    return next(t for t in doc["tests"] if t["key"] == key)


def test_committed_scorecard_passes():
    p, n = bc.scorecard_problems(ROOT)
    assert p == []
    assert n >= 50


def test_known_results_as_recorded():
    doc = _doc()
    want = {"E-181": "Pass", "E-192": "Pass", "locked_adu": "Pass", "E-188": "Fail", "E-194": "Fail", "E-196": "Fail",
            "E-182": "Fail", "E-183": "Fail", "E-189": "Not enough evidence", "register_v2_episodes": "Not enough evidence"}
    for k, r in want.items():
        assert _test(doc, k)["result"]["text"] == r, k
    # the waiting test: no result, no date
    w = _test(doc, "E-197")
    assert w["status"] == "waiting" and w["result"] is None and w["fixed"] is None and w["read"] is None
    # Spokane: actual 302, inside both ranges, range score 594 against the no-reform range's 537
    sp = {"".join(p["text"] for p in f["parts"][:1]): [p["text"] for p in f["parts"]] for f in _test(doc, "E-196")["figures"]}
    assert ["302"] in sp.values() and ["Yes", "Yes"] in sp.values() and ["594", "537"] in sp.values()
    # every scored test shows when its forecast was fixed and when its answer was read (a date or a stated note)
    for t in doc["tests"]:
        if t["status"] == "scored":
            assert (t["fixed"] or t.get("fixed_note")) and (t["read"] or t.get("read_note")), t["key"]


def test_result_words_are_the_three():
    assert bc.scorecard_result("FAIL (D-083)") == "Fail" and bc.scorecard_result(True) == "Pass"
    assert bc.scorecard_result("INSUFFICIENT EVIDENCE") == "Not enough evidence"
    assert bc.scorecard_result("too few for a v2 verdict (minimum 8)") == "Not enough evidence"
    assert bc.scorecard_date("2026-11-17T18:21:19+00:00") == "November 17, 2026"


def test_a_changed_figure_result_or_date_fails(tmp_path):
    root = _tree(tmp_path)
    assert any("part 0" in x for x in _edit(root, lambda d: _test(d, "E-196")["figures"][2]["parts"][0].update(text="303")))
    root = _tree(tmp_path / "b")
    assert any("result" in x for x in _edit(root, lambda d: _test(d, "E-188")["result"].update(text="Pass")))
    root = _tree(tmp_path / "c")
    assert any("read date" in x for x in _edit(root, lambda d: _test(d, "E-196")["read"].update(text="November 1, 2026")))


def test_copy_with_a_figure_or_a_code_fails(tmp_path):
    root = _tree(tmp_path)
    assert any("not an anchor" in x for x in _edit(root, lambda d: _test(d, "E-194").update(takeaway="Rents grew 3% slower.")))
    root = _tree(tmp_path / "b")
    assert any("internal code" in x for x in _edit(root, lambda d: _test(d, "E-194").update(caveat="See E-194.")))


def test_a_changed_or_sealed_source_fails(tmp_path):
    root = _tree(tmp_path)
    src = root / "validation/accuracy/e196/result.json"
    src.write_text(src.read_text() + " ")
    assert any("SHA-256 differs" in x for x in bc.scorecard_problems(root)[0])
    root = _tree(tmp_path / "b")
    assert any("unsealed" in x for x in _edit(root, lambda d: d["sources"]["card"].update(path="validation/retrocasts/x/score.json")))


def test_spokane_explained_and_fresh_cases_line(tmp_path):
    doc = _doc()
    ex = _test(doc, "E-196")["explain"]
    assert [p["text"] for p in ex["parts"]] == ["302", "225", "78", "594", "537"]
    fc = doc["fresh_cases"]
    assert set(fc["keys"]) == {"E-182", "E-183", "E-196"} and fc["result"] == "Fail"
    assert all(_test(doc, k)["result"]["text"] == "Fail" for k in fc["keys"])
    # the line may only rest on tests that carry its stated result
    root = _tree(tmp_path)
    assert any("fresh_cases" in x for x in _edit(root, lambda d: d["fresh_cases"]["keys"].append("E-181")))
    root = _tree(tmp_path / "b")
    assert any("part 2" in x for x in _edit(root, lambda d: _test(d, "E-196")["explain"]["parts"][2].update(text="80")))
