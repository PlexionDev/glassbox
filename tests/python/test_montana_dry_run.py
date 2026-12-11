"""E-201 guard G-F: the dry-run harness (pipeline/montana_dry_run.py) on synthetic data only.

The full dry run (one throwaway clone per case, hooks and pushes) is run by hand and recorded in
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


def _fc(lever=D.LEVER):
    return M.build_forecast(D.synthetic_run(False), D.synthetic_run(True, lever=lever))


def _rows(v):
    return {y: M.parse_state_row(D.state_file(y, v["units_1"]).decode("latin-1"), y) for y in M.YEARS}


@pytest.mark.parametrize("case", sorted(k for k, v in D.CASES.items() if not v.get("missing")))
def test_each_synthetic_case_gives_its_expected_verdicts(case):
    want = D.CASES[case]
    r = M.evaluate(_fc(want.get("lever", D.LEVER)), _rows(want))
    assert r["actual"] == want["total"] == 5 * (want["units_1"] + D.OTHER)
    assert (r["result"], r["M2_state_baseline"]["result"]) == (want["M1"], want["M2"])


def test_the_cases_cover_every_verdict_branch():
    whys = {M.evaluate(_fc(v.get("lever", D.LEVER)), _rows(v))["M1_primary"]["why"]
            for v in D.CASES.values() if not v.get("missing")}
    assert len(whys) == 6  # PASS, FAIL below, FAIL above U, and the three INSUFFICIENT EVIDENCE reasons
    assert {c["M1"] for c in D.CASES.values()} == set(M.WORDS) | {M.NOT_POSTED}
    assert [k for k, v in D.CASES.items() if v.get("missing")] == ["not_posted"]


def test_other_rows_are_poison_and_never_parsed():
    text = D.state_file(2027, 1000).decode("latin-1")
    poison = [ln for ln in text.splitlines() if "POISON" in ln]
    assert len(poison) == 5
    for ln in poison:
        with pytest.raises(ValueError):
            [int(float(x)) for x in ln.split(",")[5:29]]
    assert M.parse_state_row(text, 2027)["units"] == 1000 + D.OTHER


def test_stub_score_refuses_outside_a_dry_run_clone():
    assert D.dry_clone_problem(ROOT) is not None
    with pytest.raises(SystemExit, match="only inside a dry-run clone"):
        D.stub_score(ROOT, "pass_at_w90", M.SCORABLE_FROM)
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
    if reg["guards"]["G-F"]["dry_run_commit"] != rec["commit"] or set(rec["verdicts"]) != set(D.CASES):
        pytest.skip("the dry-run record predates the current harness (a new dry run and amendment pending)")
    assert rec["result"] == "pass" and all(s["ok"] for c in rec["cases"].values() for s in c if "ok" in s)
    for k, v in rec["verdicts"].items():
        assert (v["got"]["result"], v["got"]["M2"]) == (v["expected"]["M1"], v["expected"]["M2"]), k
    syn = (ROOT / D.SYNTHETIC).read_bytes()
    assert D.sha_bytes(syn) == rec["synthetic_sha256"] and json.loads(syn) == D.synthetic()


def test_the_pinned_scoring_code_is_still_the_code_the_dry_run_ran():
    """Early warning for the lock's own check (D-497): if any of the pinned scoring files changes (a shared module merged
    from another lane included), G-F must be rerun and the registration amended before the freeze tag, or the lock refuses."""
    reg = json.loads((ROOT / M.REGISTRATION).read_text())
    assert M.dry_run_code_problems(ROOT, reg) == []
