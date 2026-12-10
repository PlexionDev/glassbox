"""E-201 guard G-F: the dry-run harness (pipeline/montana_dry_run.py) on synthetic data only.

The full dry run (three throwaway clones, hooks and pushes) is run by hand and recorded in
validation/accuracy/e201/dry_run.json; these tests check its synthetic inputs, its expected verdicts and that its
stub score refuses outside a dry-run clone. No network, no sealed file, no Montana figure.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipeline import montana_dry_run as D
from pipeline import montana_score as M

ROOT = Path(__file__).resolve().parents[2]


def _fc():
    return M.build_forecast(D.synthetic_run(False), D.synthetic_run(True))


@pytest.mark.parametrize("case", sorted(D.CASES))
def test_each_synthetic_case_gives_its_expected_verdicts(case):
    want = D.CASES[case]
    rows = {y: M.parse_state_row(D.state_file(y, want["units_1"]).decode("latin-1")) for y in M.YEARS}
    r = M.evaluate(_fc(), rows)
    assert r["actual"] == want["total"] == 5 * (want["units_1"] + D.OTHER)
    assert (r["result"], r["M2_state_baseline"]["result"]) == (want["M1"], want["M2"])


def test_the_three_cases_cover_pass_fail_and_insufficient():
    assert {c["M1"] for c in D.CASES.values()} == set(M.WORDS)


def test_other_rows_are_poison_and_never_parsed():
    text = D.state_file(2027, 1000).decode("latin-1")
    poison = [ln for ln in text.splitlines() if "POISON" in ln]
    assert len(poison) == 5
    for ln in poison:
        with pytest.raises(ValueError):
            [int(float(x)) for x in ln.split(",")[5:29]]
    assert M.parse_state_row(text)["units"] == 1000 + D.OTHER


def test_stub_score_refuses_outside_a_dry_run_clone():
    assert D.dry_clone_problem(ROOT) is not None
    with pytest.raises(SystemExit, match="only inside a dry-run clone"):
        D.stub_score(ROOT, "pass")
    assert not (ROOT / M.RESULT).exists()


def test_the_harness_reads_no_sealed_path_only_excludes_them():
    src = (ROOT / "pipeline/montana_dry_run.py").read_text()
    sealed = ("locked_test_set", "sealed_county_years", "retrocasts", "fresh_adu", "data/asof", "raw_asof", "partc_parcels")
    for line in src.splitlines():
        if any(t in line for t in sealed):
            assert line.strip().startswith(("SPARSE", '"!/')) or "!/" in line, line
    for token in ("sealed-cases", "permit-private", "pipeline.sealed", "scenarios.yaml"):
        assert token not in src, token


def test_the_dry_run_record_matches_the_registration():
    rec_path = ROOT / D.DRY_RUN
    if not rec_path.is_file():
        pytest.skip("no dry-run record yet (written by `python -m pipeline.montana_dry_run dry-run`)")
    rec = json.loads(rec_path.read_text())
    reg = json.loads((ROOT / M.REGISTRATION).read_text())
    assert rec["result"] == "pass" and all(s["ok"] for c in rec["cases"].values() for s in c if "ok" in s)
    assert reg["guards"]["G-F"]["dry_run_commit"] == rec["commit"]
    for k, v in rec["verdicts"].items():
        assert (v["got"]["result"], v["got"]["M2"]) == (v["expected"]["M1"], v["expected"]["M2"]), k
    syn = (ROOT / D.SYNTHETIC).read_bytes()
    assert D.sha_bytes(syn) == rec["synthetic_sha256"] and json.loads(syn) == D.synthetic()
