"""R14 for combined bills (D-367): the committed extract and its check record pass; a changed combined or interaction
figure, a changed alone figure, a failed recorded check or a missing combination each fails the number check. D-432:
the combinations' figures anchor to the committed results file (validation/combos/results.json), recorded in the
bundle with its SHA-256, size and model code; a changed or missing results file, or a bundle citing another, fails."""

import importlib.util
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("brief_check", ROOT / "tools/brief_check.py")
bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bc)

FILES = ["app/public/bundles/pa/combos.json", "validation/combos/checks.json", "validation/combos/results.json",
         "app/public/bundles/pa/answers.json", "app/public/bundles/pa/levers.json"]


def _tree(tmp_path: Path) -> Path:
    for f in FILES:
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / f, tmp_path / f)
    shards = ROOT / "app/public/bundles/pa/levers_blocks"  # freeze-5: the lever file's block shards (R4)
    if shards.is_dir():
        shutil.copytree(shards, tmp_path / "app/public/bundles/pa/levers_blocks")
    return tmp_path


def _edit(root: Path, rel: str, fn) -> None:
    p = root / rel
    doc = json.loads(p.read_text())
    fn(doc)
    p.write_text(json.dumps(doc))


def test_committed_extract_passes(tmp_path, monkeypatch):
    monkeypatch.delenv("GLASSBOX_COMBO_OUTPUTS", raising=False)
    probs, n = bc.combos_problems(_tree(tmp_path))
    assert probs == [] and n > 5000


def test_eleven_combinations_with_alone_combined_and_interaction():
    doc = json.loads((ROOT / "app/public/bundles/pa/combos.json").read_text())
    rec = json.loads((ROOT / "validation/combos/checks.json").read_text())
    assert len(doc["combos"]) == 11
    for c in doc["combos"]:
        assert set(c["economies"]) == {"typical", "expansion", "downturn"}
        for e in c["economies"].values():
            assert set(e["alone"]) == set(c["bills"]) and e["combined"]["run"] == "combos" and e["interaction"]["run"] == "combos"
        assert len(c["counties"]) == 67
        assert ("sb1346" in c["bills"]) == ("clock" in c["economies"]["typical"])
    # the dump left every run byte-identical with the lever grid's run IDs; a combination of one bill is its run
    assert all(v["identical"] and v["run_id"] == v["official_run_id"] for v in rec["flag_off_identical"].values())
    assert all(v["combined"] == v["published"] and v["interaction_max_abs"] == 0 for v in rec["single_bill_combinations"].values())
    # shared lots bind only where an ADU bill meets HB 2185, and HB 2186 with SB 1346 is never above HB 2186 alone
    for r in rec["combinations"]:
        ledger = ("hb2186" in r["id"] or "sb1346" in r["id"]) and "hb2185" in r["id"]
        assert r["shared_lots"] == ledger
        if ledger:
            assert r["checks_typical"]["overlap_lots_state_median"] > 0 and r["checks_typical"]["county_draws_combined_below_sum"] > 0
            assert r["typical"]["interaction"]["p90"] < 0
        if r["id"] in ("hb2186+hb2155", "sb1346+hb2155", "hb2185+hb2155"):
            assert r["typical"]["interaction"] == {"p10": 0, "p50": 0, "p90": 0}


def test_changed_figures_or_failed_checks_fail(tmp_path, monkeypatch):
    monkeypatch.delenv("GLASSBOX_COMBO_OUTPUTS", raising=False)
    cases = [
        ("app/public/bundles/pa/combos.json", lambda d: d["combos"][1]["economies"]["typical"]["combined"]["q"].__setitem__(1, d["combos"][1]["economies"]["typical"]["combined"]["q"][1] + 1)),
        ("app/public/bundles/pa/combos.json", lambda d: d["combos"][0]["economies"]["downturn"]["alone"]["hb2186"]["q"].__setitem__(1, 1)),
        ("app/public/bundles/pa/combos.json", lambda d: d["combos"].pop()),
        ("validation/combos/checks.json", lambda d: d["combinations"][3]["checks_typical"].__setitem__("combined_not_above_sum_max", 2.0)),
        ("validation/combos/checks.json", lambda d: d["flag_off_identical"]["hb2186"].__setitem__("identical", False)),
    ]
    for i, (rel, fn) in enumerate(cases):
        root = _tree(tmp_path / str(i))
        _edit(root, rel, fn)
        probs, _ = bc.combos_problems(root)
        assert probs, (i, rel)


def test_bundle_anchors_to_the_committed_results_file(tmp_path, monkeypatch):
    import hashlib
    monkeypatch.delenv("GLASSBOX_COMBO_OUTPUTS", raising=False)
    monkeypatch.setenv("GLASSBOX_COMBO_OUTPUTS", str(tmp_path / "no-outputs"))  # no run files: only the committed file is read
    doc = json.loads((ROOT / "app/public/bundles/pa/combos.json").read_text())
    raw = (ROOT / "validation/combos/results.json").read_bytes()
    res = json.loads(raw)
    assert doc["results"] == {"path": "validation/combos/results.json", "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
                              "model_code_sha256": "f8f9e6babeabb1b4"}  # model version 6 (D-452)
    assert res["model_code_sha256"] == doc["model_code_sha256"] == "f8f9e6babeabb1b4"
    assert len(raw) < 5_000_000
    # every combined and interaction figure is the results file's at its pointer
    n = 0
    for c in doc["combos"]:
        for e in c["economies"].values():
            for k in ("combined", "interaction"):
                v = bc.pointer_get(res, e[k]["ptr"])
                assert [v["p10"], v["p50"], v["p90"]] == e[k]["q"], (c["id"], k)
                n += 1
    assert n == 66  # eleven combinations, three economies, combined and interaction
    probs, _ = bc.combos_problems(_tree(tmp_path / "ok"))
    assert probs == []
    # a changed figure in the results file, a missing file, or a bundle citing the git-ignored copy each fails
    cases = [
        ("validation/combos/results.json", lambda d: d["hb2186+hb2185"]["typical"]["combined"].__setitem__("p50", d["hb2186+hb2185"]["typical"]["combined"]["p50"] + 1)),
        ("validation/combos/results.json", lambda d: d.__setitem__("model_code_sha256", "0" * 16)),
        ("app/public/bundles/pa/combos.json", lambda d: d["results"].__setitem__("path", "outputs/combos/results.json")),
    ]
    for i, (rel, fn) in enumerate(cases):
        root = _tree(tmp_path / f"bad{i}")
        _edit(root, rel, fn)
        probs, _ = bc.combos_problems(root)
        assert probs, (i, rel)
    root = _tree(tmp_path / "missing")
    (root / "validation/combos/results.json").unlink()
    assert bc.combos_problems(root)[0]
