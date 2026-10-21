"""P0 evaluation contract (docs/MODEL-V2-SPEC.md; validation/eval_contract.json): the registry is complete and every
pointer resolves in its stored file; every saved-forecast key it names is in the manifest with a hash; the recompute's
helpers behave. The recompute itself (make eval-recompute) needs the git-ignored saved forecasts and runs outside make test."""

import json
from pathlib import Path

import pytest

from pipeline import eval_recompute as er

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = json.loads((ROOT / "validation/eval_contract.json").read_text())
MANIFEST = json.loads((ROOT / "validation/eval_forecasts_manifest.json").read_text())
FIELDS = ["what", "outcome", "horizon", "data_vintage", "score_formulas", "weights", "case_set", "seed", "forecasts", "numbers"]


@pytest.mark.parametrize("tid", sorted(CONTRACT["tests"]))
def test_every_test_freezes_its_definitions(tid):
    t = CONTRACT["tests"][tid]
    assert not [f for f in FIELDS if f not in t], tid
    assert t["numbers"]


def test_scope_covers_humming_t3_t3b_e177():
    assert {"humming", "t3_e174", "t3b_e178", "e177"} <= set(CONTRACT["tests"])
    humming = {n["pointer"][1] for n in CONTRACT["tests"]["humming"]["numbers"] if n["pointer"][:1] == ["criteria"] and len(n["pointer"]) > 1}
    assert humming == set(range(8)), "every humming criterion has a number in the contract"


@pytest.mark.parametrize("tid", sorted(CONTRACT["tests"]))
def test_pointers_resolve_in_stored_files(tid):
    for n in CONTRACT["tests"][tid]["numbers"]:
        assert n["kind"] in ("number", "block", "subset", "committed"), n["id"]
        er.at(json.loads((ROOT / n["file"]).read_text()), n["pointer"])


def test_forecast_keys_in_manifest_with_hashes_and_reproductions():
    keys = {k for t in CONTRACT["tests"].values() if isinstance(t["forecasts"], list) for k in t["forecasts"]}
    assert keys <= set(MANIFEST["files"])
    for k in keys:
        f = MANIFEST["files"][k]
        assert len(f["sha256"]) == 64 and f["path"].startswith("data/eval/")
        assert MANIFEST["reproductions"][f["test"]]["reproduced_exactly"] is True


def test_saved_forecasts_are_git_ignored():
    import subprocess
    p = subprocess.run(["git", "check-ignore", "-q", "data/eval/x.json.gz"], cwd=ROOT)
    assert p.returncode == 0


def test_selector_and_subset_helpers():
    doc = {"rows": [{"a": 1, "v": 2}, {"a": 2, "v": 3}]}
    assert er.at(doc, ["rows", {"a": 2}, "v"]) == 3
    with pytest.raises(KeyError):
        er.at({"rows": [{"a": 1}, {"a": 1}]}, ["rows", {"a": 1}])
    bad, extra = er.subset_diff({"x": 1, "y": {"z": 2}}, {"x": 1, "y": {"z": 2, "w": 0}, "q": 5})
    assert not bad and sorted(extra) == ["/q", "/y/w"]
    bad, _ = er.subset_diff({"x": 1}, {"x": 2})
    assert bad == ["/x"]
