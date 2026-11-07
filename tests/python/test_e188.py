"""E-188 (D-326): pools, the C5 fit, the refusing reader and the gate evaluator, on synthetic data only."""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import random
import shutil
import statistics
import subprocess
from pathlib import Path

import pytest

from pipeline import e188_gate as G
from pipeline import e188_pools as P
from pipeline import e188_unlock as U

ROOT = Path(__file__).resolve().parents[2]


# ------------------------------------------------------------------------------------------- C5 fit and pools


def test_lad_beta_recovers_a_slope_and_keeps_the_sign_and_grid():
    gap = [x / 10 for x in range(-20, 21) if x]
    assert P.lad_beta(gap, [-0.3 * g for g in gap]) == -0.3
    assert P.lad_beta(gap, [-2.0 * g for g in gap]) == -1.0  # grid ends at -1
    assert P.lad_beta(gap, [0.5 * g for g in gap]) == 0.0  # the sign restriction: no positive beta
    assert P.lad_beta([], []) == 0.0  # no fit row: beta = 0
    assert P.lad_beta([0.0, 0.0], [1.0, -1.0]) == 0.0  # every gap 0: flat loss, the smaller |beta|
    # a flat stretch of the loss: ties go to the grid point nearest 0
    g2, y2 = [1.0, 1.0], [-0.2, -0.6]
    assert P.lad_beta(g2, y2) == -0.2
    brute = min(P.GRID, key=lambda b: (round(P.lad_loss(g2, y2, b), 12), abs(b)))
    assert P.lad_beta(g2, y2) == brute


def test_lad_beta_matches_a_full_grid_search():
    rng = random.Random(5)
    for _ in range(20):
        gap = [rng.gauss(0, 1) for _ in range(60)]
        y = [-0.37 * g + rng.gauss(0, 0.5) for g in gap]
        brute = min(P.GRID, key=lambda b: (round(P.lad_loss(gap, y, b), 9), abs(b)))
        assert P.lad_beta(gap, y) == brute


def _resid(n: int, t: str, b: int, v: float = 0.0) -> list[dict]:
    return [{"r": v + i / 1000, "t": t, "b": b, "e": 0.0} for i in range(n)]


def test_county_pools_floor_of_200_then_type_then_all():
    rows = _resid(200, "rural", 1) + _resid(199, "rural", 2) + _resid(150, "urban", 4) + _resid(10, "suburban", 3)
    cp = P.county_pools(rows)
    assert cp["resolve"]["rural|1"] == "rural|1"  # 200 rows: its own band
    assert cp["resolve"]["rural|2"] == "rural|all"  # 199 rows: the type pool (399 rural rows)
    assert cp["resolve"]["urban|4"] == "all"  # 150 urban rows: below the floor even as a type -> all counties
    assert cp["resolve"]["suburban|3"] == "all"
    assert cp["n"]["rural|all"] == 399 and cp["n"]["all"] == len(rows)
    for key, pool in cp["pools"].items():
        assert pool == sorted(pool) and abs(statistics.median(pool)) < 1e-6, key  # centred on the pool median


def test_residuals_take_out_the_state_median_and_a_one_county_state_has_zero_residual():
    rows = [{"g": "01001", "s": "01", "t": "rural", "band": 1, "A": 10.0}, {"g": "01003", "s": "01", "t": "rural", "band": 1, "A": 30.0},
            {"g": "02001", "s": "02", "t": "urban", "band": 4, "A": 5.0}, {"g": "02003", "s": "02", "t": "urban", "band": 4, "A": None}]
    res, e = P.residual_rows(rows, [10.0, 10.0, 1.0, 1.0])
    assert len(res) == 3  # the row without an outcome is not a pool row
    e1, e2 = math.log(11 / 11), math.log(31 / 11)
    assert res[0]["r"] == pytest.approx(e1 - (e1 + e2) / 2) and res[1]["r"] == pytest.approx(e2 - (e1 + e2) / 2)
    assert res[2]["r"] == 0.0


def test_state_rows_point_rules_and_variants():
    ser = {"10": {y: 100.0 for y in range(1980, 2026)}}
    rows = P.state_rows(ser, "h1_5", [1990])
    (o, s, E), = rows
    assert (o, s) == (1990, "10")
    for v in P.STATE_VARIANTS:
        assert E[v] == pytest.approx(0.0, abs=1e-12)  # a flat series: every rule forecasts it exactly
    grow = {"10": {y: 100.0 * 1.1 ** (y - 1980) for y in range(1980, 2026)}}
    (_, _, E2), = P.state_rows(grow, "h2_6", [1990])
    assert E2["champion"] < E2["no_C4"]  # the momentum term raises the forecast of a growing state


def _panel(states=("01", "02"), counties=12, start=1990, end=2025):
    rng = random.Random(3)
    panel, types = {}, {}
    for s in states:
        for c in range(counties):
            g = f"{s}{c:03d}"
            base = 5 + 40 * c
            panel[g] = {y: (base * (1 + 0.3 * math.sin(y / 3)) + rng.random(), 0.3 * base, 1.3 * base) for y in range(start, end + 1)}
            types[g] = "rural" if c < 8 else "suburban"
    return panel, types


def test_development_build_never_reads_a_confirmation_origin(monkeypatch):
    panel, types = _panel()
    seen = []
    orig = P.Builder.features

    def spy(self, o):
        seen.append(o)
        return orig(self, o)
    monkeypatch.setattr(P.Builder, "features", spy)
    sser = {s: {y: 1000.0 + y for y in range(1980, 2026)} for s in ("01", "02")}
    doc = P.build_window("development", "h1_5", panel, types, sser)
    assert seen and not set(seen) & set(U.CONFIRMATION)
    assert sorted(map(int, doc["origins"])) == list(range(2005, 2021))
    assert "pools" not in doc["origins"]["2009"] and doc["origins"]["2010"]["pools"]["pool_origins"] == [2005]
    assert doc["origins"]["2010"]["pools"]["state_pool_origins"][0] == 1984
    assert not set(doc["origins"]["2010"]["pools"]["state_pool_origins"]) & set(U.CONFIRMATION)
    assert doc["origins"]["2015"]["beta"]["champion"]["fit_rows"] > 0 and doc["origins"]["2005"]["beta"]["champion"]["fit_rows"] == 0


def test_amendment_2_alternatives_change_only_beta_or_k():
    """Amendment 2 (DRAFT, D-327 pending): the default is the registered rule; each alternative changes only C5's beta or
    C4's k, as documented in ALTS, and every alternative still reads no confirmation origin."""
    panel, types = _panel()
    sser = {s: {y: 1000.0 + y for y in range(1980, 2026)} for s in ("01", "02")}
    reg = P.build_window("development", "h1_5", panel, types, sser)
    assert reg == P.build_window("development", "h1_5", panel, types, sser, "registered")
    assert "amendment_2_alternative" not in reg
    docs = {a: P.build_window("development", "h1_5", panel, types, sser, a) for a in P.ALTS if a != "registered"}
    for o, e in reg["origins"].items():
        for v, b in e["beta"].items():
            assert docs["c4_only"]["origins"][o]["beta"][v]["value"] == 0.0
            assert docs["c5_half"]["origins"][o]["beta"][v]["value"] == b["value"] * P.HALF
            assert docs["c5_within"]["origins"][o]["beta"][v]["fit_rows"] == b["fit_rows"]
    assert docs["c5_only"]["k"] == 0.0 and reg["k"] == 2.0
    assert all(d["amendment_2_alternative"] == a for a, d in docs.items())


def test_within_removes_each_group_median():
    assert P.within([1.0, 3.0, 10.0, 0.0], [(1, "a"), (1, "a"), (2, "b"), (1, "a")]) == [0.0, 2.0, 0.0, -1.0]


def test_amend2_is_development_only():
    from pipeline import e188_score as S
    with pytest.raises(SystemExit, match="development only"):
        S.plan("confirmation", "c5_half")
    assert S.plan("confirmation")["pools"][-1] == "confirmation"
    assert "development_amend2/c5_half" in S.plan("development", "c5_half")["windows"]["h1_5"]["pools"]


def test_confirmation_build_is_refused_without_the_unlock():
    panel, types = _panel()
    with pytest.raises(U.ConfirmationRefused, match="confirmation set"):
        P.build_window("confirmation", "h1_5", panel, types, {})
    with pytest.raises(U.ConfirmationRefused):
        P.cmd_build("confirmation", ["h1_5"])


def test_production_pools_refused_before_a_pass():
    assert not P.RESULT.exists()
    with pytest.raises(SystemExit, match="does not record a PASS"):
        P.cmd_production()


def test_recorded_inputs_list_the_copied_e137_files():
    rec = json.loads(P.INPUTS.read_text())
    names = {Path(f["path"]).name for f in rec["files"]}
    assert names == {f"st{y}a.txt" for y in range(1980, 2000)} | {f"co{y}a.txt" for y in range(1990, 2000)}
    assert all(len(f["sha256"]) == 64 and f["url"].startswith("https://www2.census.gov/econ/bps/") for f in rec["files"])


# ------------------------------------------------------------------------------------------- refusing reader


def _unlock_root(tmp_path: Path, rec: dict | None) -> Path:
    for rel in (U.REGISTRATION, U.PROTOCOL):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    if rec is not None:
        (tmp_path / U.UNLOCK).write_text(json.dumps(rec))
    return tmp_path


def _ts_problem(root: Path) -> str:
    js = f"import('{(ROOT / 'cli/e188-unlock.ts').as_posix()}').then((m) => console.log(m.e188UnlockProblem({json.dumps(str(root))}) ?? 'ok'))"
    return subprocess.run(["node", "-e", js], capture_output=True, text=True, cwd=ROOT).stdout.strip()


def test_unlock_rules_agree_between_python_and_the_backtest(tmp_path):
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()  # noqa: E731
    reg_sha = sha(ROOT / U.REGISTRATION)
    prot_sha = sha(ROOT / U.PROTOCOL)
    cases = [None, {"experiment": "E-185"}, {"experiment": "E-188", "decision": "D-999", "merge_sha": "x"},
             {"experiment": "E-188", "decision": "D-999", "merge_sha": "a" * 40, "registration_sha256": "0" * 64, "protocol_sha256": prot_sha},
             {"experiment": "E-188", "decision": "D-999", "merge_sha": "a" * 40, "registration_sha256": reg_sha, "protocol_sha256": prot_sha}]
    for i, rec in enumerate(cases):
        root = _unlock_root(tmp_path / str(i), rec)
        py = U.unlock_problem(root)
        assert py is not None
        assert _ts_problem(root) == py, rec
    assert U.unlock_problem(ROOT) is not None  # no unlock in this checkout


def test_refuse_confirmation_only_for_1995_to_2004():
    U.refuse_confirmation([2005, 2010, 1990], "test")
    with pytest.raises(U.ConfirmationRefused):
        U.refuse_confirmation([2004], "test")


def test_e188_score_confirmation_is_refused_and_make_target_has_no_development_flag():
    p = subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.e188_score"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode != 0 and "e188-score: refused" in p.stderr
    mk = (ROOT / "Makefile").read_text()
    block = mk[mk.index("\ne188-score:"):].split("\n\n")[0]
    assert "pipeline.e188_score" in block and "--development" not in block


# ------------------------------------------------------------------------------------------- gate


def test_holm_step_down():
    assert G.holm({"a": 0.001, "b": 0.02, "c": 0.04, "d": 0.5}) == {"a": True, "b": False, "c": False, "d": False}
    assert G.holm({"a": 0.001, "b": 0.012, "c": 0.02, "d": 0.03}) == dict.fromkeys("abcd", True)


def test_phase_rule_matches_the_registration():
    assert [G.phase(o, 0) for o in (1995, 2000, 2001, 2002, 2003, 2004)] == ["expansion", "expansion", "turn", "turn", "bust", "bust"]
    assert [G.phase(o, 1) for o in (1995, 1999, 2000, 2001, 2002, 2004)] == ["expansion", "expansion", "turn", "turn", "bust", "bust"]


Z = {0.1: -1.2815515655, 0.25: -0.6744897502, 0.5: 0.0, 0.75: 0.6744897502, 0.9: 1.2815515655}


def _write_rows(path: Path, window: str, champ, *, n_states=12, per_state=25, drop_interval_origin=None):
    """Synthetic rows: errors on log(x + 1) of size sigma * z with the same z for every arm, ranges calibrated to the arm's
    own sigma. champ(z, a) -> (point error offset, sigma) for the E-188 arms; freeze-3 has sigma 0.6 and no offset."""
    b = G.WINDOWS[window]["bridge"]
    first_int = 1999 if b == 0 else 2000
    rng = random.Random(11 + b)
    lines = [json.dumps({"k": "meta", "label": "synthetic", "window": window, "bridge_years": b, "origins": list(range(1995, 2005))})]
    for o in range(1995, 2005):
        st_acc = {}
        for s in range(n_states):
            sf = f"{s + 1:02d}"
            for c in range(per_state):
                z = statistics.NormalDist().inv_cdf((rng.random() * 0.98) + 0.01)
                a = float(rng.choice([5, 40, 300, 2000]))
                t = ("rural", "suburban", "urban")[c % 3]
                pt, q = {}, {}
                for arm in ("freeze3", *G.ARMS, *G.BENCHMARKS):
                    off, sig = (0.0, 0.6) if arm == "freeze3" or arm in G.BENCHMARKS else champ(z, a)
                    m = math.expm1(math.log1p(a) - sig * z - off)
                    pt[arm] = max(0.0, m)
                    q[arm] = [max(0.0, math.expm1(math.log1p(m) + sig * Z[u])) for u in G.QL]
                interval = o >= first_int and o != drop_interval_origin
                lines.append(json.dumps({"k": "c", "o": o, "g": f"{sf}{c:03d}", "s": sf, "t": t, "b": 2, "a": a, "pt": pt, **({"q": q} if interval else {})}))
                acc = st_acc.setdefault(sf, {"a": 0.0, "pt": {}, "q": {}})
                acc["a"] += a
                for k, x in pt.items():
                    acc["pt"][k] = acc["pt"].get(k, 0.0) + x
                for k, x in q.items():
                    acc["q"][k] = [u + v for u, v in zip(acc["q"].get(k, [0.0] * 5), x)]
            interval = o >= first_int and o != drop_interval_origin
        for sf, acc in st_acc.items():
            lines.append(json.dumps({"k": "s", "o": o, "s": sf, "a": acc["a"], "n": per_state, "pt": acc["pt"], **({"q": acc["q"]} if interval else {})}))
    path.write_bytes(gzip.compress(("\n".join(lines) + "\n").encode()))
    return path


def _files(tmp_path, champ, **kw):
    return {w: _write_rows(tmp_path / f"rows_{w}.jsonl.gz", w, champ, **kw) for w in G.WINDOWS}


def test_gate_passes_a_sharper_unbiased_champion(tmp_path):
    res = G.evaluate(_files(tmp_path, lambda z, a: (0.0, 0.3)), mode="confirmation", draws=200, with_beside=False)
    g = res["gate_result"]
    assert res["verdict"] == "PASS", (g["failed_checks"], g["G1"])
    assert all(x["gain"] > 0.3 and x["lower95"] > 0 for x in g["G1"].values())
    assert len(g["checks"]) == 22 and not g["failed_checks"]
    assert set(res["ablations"]) == {"no_C1", "no_C2", "no_C3", "no_C4", "no_C5"}
    assert res["strictly_unseen_subset"]["G1"]["y2_6"]["rows"] == 0  # no origin-safe range has a window ending by 2005 for years 2 to 6
    assert res["humming_criteria"]["y1_5"]["champion"]["1_calibration"]["county"]["rows"] > 0


def test_gate_fails_a_bias_beyond_its_margin_through_the_point_cap(tmp_path):
    res = G.evaluate(_files(tmp_path, lambda z, a: (0.05, 0.3)), mode="confirmation", draws=200, with_beside=False)
    g = res["gate_result"]
    assert res["verdict"] == "FAIL"
    bias = [k for k in g["failed_checks"] if k.split("_")[0] in ("N1", "N2", "N3", "N4", "N5")]
    assert bias and all(g["checks"][k]["point_cap_exceeded"] for k in bias)
    assert all(g["checks"][k]["D"] > 0.02 for k in bias)


def test_gate_fails_without_a_gain_even_when_no_check_fails(tmp_path):
    res = G.evaluate(_files(tmp_path, lambda z, a: (0.0, 0.6)), mode="confirmation", draws=200, with_beside=False)
    g = res["gate_result"]
    assert res["verdict"] == "FAIL" and not g["G1_pass"] and not g["failed_checks"]
    assert all(abs(x["gain"]) < 1e-12 for x in g["G1"].values())


def test_gate_stops_when_the_rows_are_not_the_registered_ones(tmp_path):
    res = G.evaluate(_files(tmp_path, lambda z, a: (0.0, 0.3), drop_interval_origin=2001), mode="confirmation", draws=50, with_beside=False)
    assert res["verdict"] == "STOPPED" and any("interval origins" in x for x in res["gate_result"]["stopped_because"])


def test_gate_bootstrap_is_seeded_and_shared():
    b1, b2 = G.Bootstrap([f"{i:02d}" for i in range(10)], draws=30), G.Bootstrap([f"{i:02d}" for i in range(10)], draws=30)
    assert b1.mult == b2.mult and all(sum(m.values()) == 10 for m in b1.mult)
    rows = [{"s": "00"}, {"s": "00"}, {"s": "01"}]
    meds = b1.medians({"k": (rows, [1.0, 3.0, 10.0])})["k"]
    for m, got in zip(b1.mult, meds):
        vals = sorted([1.0] * m["00"] + [3.0] * m["00"] + [10.0] * m["01"])
        assert got == (statistics.median(vals) if vals else got)


def test_beside_readings_run_on_a_small_set(tmp_path):
    files = _files(tmp_path, lambda z, a: (0.0, 0.3), n_states=3, per_state=3)
    res = G.evaluate(files, mode="confirmation", draws=20, with_beside=True)
    b = res["beside"]
    assert b["N6_y1_5"]["v2"]["result"] == "INSUFFICIENT EVIDENCE"  # 2 independent periods, below v2's 4
    assert "d211" in b["N10_y2_6"] and "no mean-absolute-error test" in b["N10_y2_6"]["note"]
    assert "G1_y1_5_leave_one_macro_episode_out" in b
