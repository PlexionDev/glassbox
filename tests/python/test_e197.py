"""E-197 (validation/registrations/e197_registration.json): the October 2026 check's scorer, refusing reader and frozen
forecast. No October 2026 value exists in any test: every outcome here is synthetic."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from pipeline import e189_forecasts as F189
from pipeline import e197_forecasts as F
from pipeline import e197_score as S

ROOT = Path(__file__).resolve().parents[2]


def _reg() -> dict:
    return json.loads((ROOT / S.REGISTRATION).read_text())


def _shares() -> dict:
    return json.loads((ROOT / S.SHARES).read_text())


def test_registration_pins_the_forecast_and_the_shares():
    reg = _reg()
    assert reg["experiment"] == "E-197"
    assert reg["forecast"]["sha256"] == S.sha(ROOT / F.FORECAST)
    assert reg["shares"]["sha256"] == S.sha(ROOT / S.SHARES)


def test_forecast_is_frozen_in_the_ledger():
    assert F.ledger_row(ROOT) is not None


def test_freeze5_forecast_equals_the_e189_freeze3_arm():
    a = json.loads((ROOT / F.FORECAST).read_text())
    b = json.loads((ROOT / F189.forecast_path("freeze3")).read_text())
    assert set(a["counties"]) == set(b["counties"]) and set(a["states"]) == set(b["states"])
    assert all(a["counties"][g]["2026"] == b["counties"][g]["2026"] for g in a["counties"])
    assert all(a["states"][s]["2026"] == b["states"][s]["2026"] for s in a["states"])


def test_october_share_is_positive_and_capped_for_every_state():
    sh = _shares()["shares"]
    v = {s: S.october_share(sh, s) for s in sh}
    assert all(x is not None and 0 < x <= S.SHARE_CAP for x in v.values())


def test_national_basis_takes_both_months_national():
    sh = _shares()["shares"]
    nat = [s for s, r in sh.items() if str(r["9"]["basis"]).startswith("national") or str(r["10"]["basis"]).startswith("national")]
    assert nat, "the share file has national-basis rows (states with fewer than 7 valid years)"
    want = S._national(sh, "10", "share") - S._national(sh, "9", "share")
    assert all(abs(S.october_share(sh, s) - want) < 1e-12 for s in nat)


def test_cap_clips_a_one_month_share():
    sh = {"01": {"9": {"share": 0.1, "basis": "state"}, "10": {"share": 0.9, "basis": "state"}}}
    assert S.october_share(sh, "01") == S.SHARE_CAP
    sh["01"]["10"]["share"] = 0.05
    assert S.october_share(sh, "01") is None


def _synthetic_obs(fc: dict, factor: float) -> dict:
    return {"county": {g: c["2026"]["p50"] * factor for g, c in fc["counties"].items()},
            "state": {s: v["2026"]["p50"] * factor for s, v in fc["states"].items()}, "masked_states_dropped": []}


def test_evaluate_reads_consistent_at_the_median_slice_and_inconsistent_far_out():
    reg, shares = _reg(), _shares()
    fc = json.loads((ROOT / F.FORECAST).read_text())
    sh = shares["shares"]
    obs = {"county": {g: c["2026"]["p50"] * S.october_share(sh, g[:2]) for g, c in fc["counties"].items()},
           "state": {s: v["2026"]["p50"] * S.october_share(sh, s) for s, v in fc["states"].items()}, "masked_states_dropped": []}
    res = S.evaluate(reg, fc, shares, obs, draws=50)
    assert res["rows"]["states"] == 51 and res["state"]["coverage80"] == 1.0
    assert res["readings"]["P1_state_coverage80_in_70_90"] == "inconsistent"  # 100% inside: too wide is outside the band too
    far = S.evaluate(reg, fc, shares, _synthetic_obs(fc, 10.0), draws=50)
    assert far["state"]["coverage80"] == 0.0 and far["readings"]["primary"] == "inconsistent"
    assert far["readings"]["protocol_v2_result"] == "INSUFFICIENT EVIDENCE"
    assert far["readings"]["production"] == reg["pass_bar"]["effect"]["inconsistent"]


def test_evaluate_insufficient_with_few_states():
    reg, shares = _reg(), _shares()
    fc = json.loads((ROOT / F.FORECAST).read_text())
    obs = _synthetic_obs(fc, 0.08)
    obs["state"] = dict(list(obs["state"].items())[:10])
    res = S.evaluate(reg, fc, shares, obs, draws=20)
    assert res["readings"]["primary"] == "INSUFFICIENT EVIDENCE"


def test_no_outcome_read_before_a_valid_unlock(tmp_path):
    assert S.unlock_problem(ROOT, "score") is not None
    with pytest.raises(S.OutcomeRefused):
        S.parse_outcomes(ROOT, "score", {"files": {}})
    with pytest.raises(S.OutcomeRefused):
        S.download_outcomes(ROOT, "score", {"targets": S.targets(), "names": {}})
    with pytest.raises(S.OutcomeRefused):
        S.listings(ROOT, "score")


def test_real_run_never_reads_a_fixture(tmp_path):
    with pytest.raises(SystemExit, match="never reads a fixture"):
        S.score(ROOT, "score", tmp_path)


def test_targets_are_the_october_and_september_year_to_date_files():
    assert S.targets() == {"County": ["co2610y.txt", "co2609y.txt"], "State": ["st2610y.txt", "st2609y.txt"]}


def _closure(starts: list[str]) -> set[str]:
    import ast
    seen: set[str] = set()
    todo = list(starts)
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        for n in ast.walk(ast.parse((ROOT / f).read_text())):
            mods = []
            if isinstance(n, ast.ImportFrom) and n.module == "pipeline":
                mods = [f"pipeline/{a.name}.py" for a in n.names]
            elif isinstance(n, ast.ImportFrom) and n.module and n.module.startswith("pipeline."):
                mods = [n.module.replace(".", "/") + ".py"]
            elif isinstance(n, ast.Import):
                mods = [a.name.replace(".", "/") + ".py" for a in n.names if a.name.startswith("pipeline.")]
            todo += [m for m in mods if (ROOT / m).is_file()]
    return seen | {"pipeline/__init__.py"}


def test_code_manifest_covers_the_scorer_import_closure():
    clo = _closure(["pipeline/e197_score.py"])
    missing = sorted(clo - set(S.CODE_MANIFEST))
    assert not missing, f"modules the scorer imports but CODE_MANIFEST omits: {missing}"
    settings = set()
    for f in clo:
        settings |= set(re.findall(r"pipeline/[A-Za-z0-9_]+\.ya?ml", (ROOT / f).read_text()))
    assert settings <= set(S.CODE_MANIFEST), sorted(settings - set(S.CODE_MANIFEST))
    assert not any(("seal" in m and m != "pipeline/sealed.py") or "locked" in m or "reserve" in m for m in S.CODE_MANIFEST)


def test_dry_run_record_matches_the_registration():
    reg = _reg()
    p = ROOT / S.DRY_RUN
    if str(reg["status"]).upper().startswith("DRAFT"):
        pytest.skip("draft: the dry run has not been recorded yet")
    d = json.loads(p.read_text())
    assert d["result"] == "pass" and d["commit"] == reg["guards"]["G-F"]["dry_run_commit"]
    assert all(d["code_manifest"][rel] == S.sha(ROOT / rel) for rel in S.CODE_MANIFEST)
