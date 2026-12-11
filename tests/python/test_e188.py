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
    assert S.plan("confirmation")["pools"][8] == "confirmation"
    assert "development_amend2/c5_half" in S.plan("development", "c5_half")["windows"]["h1_5"]["pools"]


def test_confirmation_build_is_refused_without_the_unlock():
    panel, types = _panel()
    with pytest.raises(U.ConfirmationRefused, match="confirmation set"):
        P.build_window("confirmation", "h1_5", panel, types, {})
    with pytest.raises(U.ConfirmationRefused):
        P.cmd_build("confirmation", ["h1_5"])


def test_production_pools_refused_after_the_fail():
    """Post-score (D-332): the committed result records FAIL, so production pools stay refused (production is freeze-3)."""
    assert json.loads(P.RESULT.read_text())["verdict"] == "FAIL"
    with pytest.raises(SystemExit, match="does not record a PASS"):
        P.cmd_production()


def test_recorded_inputs_list_the_copied_e137_files():
    rec = json.loads(P.INPUTS.read_text())
    names = {Path(f["path"]).name for f in rec["files"]}
    assert names == {f"st{y}a.txt" for y in range(1980, 2000)} | {f"co{y}a.txt" for y in range(1990, 2000)}
    assert all(len(f["sha256"]) == 64 and f["url"].startswith("https://www2.census.gov/econ/bps/") for f in rec["files"])


# ------------------------------------------------------------------------------------------- refusing reader


def _copy_protocol_cited(root: Path) -> None:
    """D-389: protocol 2.4 archives 2.3; E-188 was registered and scored under 2.3, so its unlock fixtures use the
    protocol bytes the registration cites (the archived file when the current version differs)."""
    from pipeline import protocol_v2 as P
    reg = json.loads((ROOT / U.REGISTRATION).read_text())
    src = ROOT / U.PROTOCOL
    for f in sorted((ROOT / P.ARCHIVE_DIR).glob("*.json")):
        if hashlib.sha256(f.read_bytes()).hexdigest() == reg.get("protocol_sha256"):
            src = f
    (root / U.PROTOCOL).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(src, root / U.PROTOCOL)


def _unlock_root(tmp_path: Path, rec: dict | None) -> Path:
    for rel in (U.REGISTRATION, U.PROTOCOL):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    _copy_protocol_cited(tmp_path)
    if rec is not None:
        (tmp_path / U.UNLOCK).write_text(json.dumps(rec))
    return tmp_path


def _ts_problem(root: Path) -> str:
    js = f"import('{(ROOT / 'cli/e188-unlock.ts').as_posix()}').then((m) => console.log(m.e188UnlockProblem({json.dumps(str(root))}) ?? 'ok'))"
    return subprocess.run(["node", "-e", js], capture_output=True, text=True, cwd=ROOT).stdout.strip()


def test_unlock_rules_agree_between_python_and_the_backtest(tmp_path):
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()  # noqa: E731
    reg_sha = sha(ROOT / U.REGISTRATION)
    prot_sha = json.loads((ROOT / U.REGISTRATION).read_text())["protocol_sha256"]  # D-389: the cited (archived) 2.3 bytes
    cases = [None, {"experiment": "E-185"}, {"experiment": "E-188", "decision": "D-999", "merge_sha": "x"},
             {"experiment": "E-188", "decision": "D-999", "merge_sha": "a" * 40, "registration_sha256": "0" * 64, "protocol_sha256": prot_sha},
             {"experiment": "E-188", "decision": "D-999", "merge_sha": "a" * 40, "registration_sha256": reg_sha, "protocol_sha256": prot_sha}]
    for i, rec in enumerate(cases):
        root = _unlock_root(tmp_path / str(i), rec)
        py = U.unlock_problem(root)
        assert py is not None
        assert _ts_problem(root) == py, rec
    assert U.unlock_problem(ROOT) is not None  # post-score (D-332): the committed unlock names the scoring merge, not this checkout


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


# ------------------------------------------------------------------------------------------- D-328 hardening


def _bound_root(tmp_path: Path) -> Path:
    """A git checkout in tmp_path with the registration, the protocol, every amendment file and the code manifest files
    copied from this checkout (no permit data), committed, so a fully valid unlock can be written and then broken."""
    root = tmp_path
    for rel in (U.REGISTRATION, U.PROTOCOL, *U.amendment_files(ROOT), *U.code_files(ROOT), "validation/accuracy/e188_inputs.json"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, root / rel)
    _copy_protocol_cited(root)
    for rel in U.data_files(root):  # D-327: stand-ins for the input data (no permit data is copied)
        if not (root / rel).exists():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_bytes(f"stand-in {rel}".encode())
    (root / "notes.txt").write_text("a tracked file outside every manifest\n")
    git = ["git", "-C", str(root), "-c", "user.email=", "-c", "user.name=fixture", "-c", "core.hooksPath=/dev/null"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "fixture"], check=True)
    return root


def _commit(root: Path, *paths: str, msg: str = "next") -> None:
    git = ["git", "-C", str(root), "-c", "user.email=", "-c", "user.name=fixture", "-c", "core.hooksPath=/dev/null"]
    subprocess.run([*git, "add", "-f", "--", *paths], check=True)
    subprocess.run([*git, "commit", "-q", "-m", msg], check=True)


def _valid_unlock(root: Path) -> dict:
    head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    return {"experiment": "E-188", "decision": "D-999", "merge_sha": head, **U.expected_fields(root)}


def _write_unlock(root: Path, rec: dict) -> None:
    (root / U.UNLOCK).write_text(json.dumps(rec))


def _ts_spec(root: Path) -> str:
    js = (f"import('{(ROOT / 'cli/e188-unlock.ts').as_posix()}').then((m) => {{ try {{ console.log(JSON.stringify(m.e188AdoptedSpecification({json.dumps(str(root))}))) }} "
          "catch (e) { console.log('error: ' + e.message) } })")
    return subprocess.run(["node", "-e", js], capture_output=True, text=True, cwd=ROOT).stdout.strip()


def test_unlock_binds_amendments_code_manifest_and_specification(tmp_path):
    """D-328 fix 1: a valid unlock names the SHA-256 of every amendment file present, a code manifest of the files that
    compute the score and the adopted specification; any difference at run time refuses, in Python and in the back-test."""
    assert set(U.CODE_MANIFEST) >= {"model/src/e188.ts", "model/src/baseline.ts", "pipeline/e188_pools.py", "pipeline/e188_gate.py",
                                    "pipeline/e188_score.py", "cli/baseline-backtest.ts"}
    assert U.amendment_files(ROOT) == ["validation/accuracy/e188_amendment_1.json", "validation/accuracy/e188_amendment_2.json"]

    def case(name: str, change, expect: str | None):
        root = _bound_root(tmp_path / name)
        rec = _valid_unlock(root)
        rec = change(root, rec) or rec
        _write_unlock(root, rec)
        py = U.unlock_problem(root)
        assert (py is None) if expect is None else (py is not None and expect in py), (name, py)
        assert _ts_problem(root) == (py or "ok"), name
        return root

    a1, a2 = "validation/accuracy/e188_amendment_1.json", "validation/accuracy/e188_amendment_2.json"
    root = case("valid", lambda r, rec: None, None)
    U.refuse_confirmation([1999], "test", root)  # a valid unlock opens the confirmation origins

    def drop(d: str, k: str):
        return lambda r, rec: {**rec, d: {x: v for x, v in rec[d].items() if x != k}}
    case("amendment_sha_wrong", lambda r, rec: {**rec, "amendment_sha256": {**rec["amendment_sha256"], a1: "0" * 64}}, f"amendment_sha256 for {a1}")
    case("amendment_2_not_named", drop("amendment_sha256", a2), f"does not name {a2}")
    case("amendment_named_but_absent", lambda r, rec: {**rec, "amendment_sha256": {**rec["amendment_sha256"], "validation/accuracy/e188_amendment_9.json": "0" * 64}},
         "which is not an amendment file here")
    case("no_amendment_record", lambda r, rec: {k: v for k, v in rec.items() if k != "amendment_sha256"}, "no amendment_sha256 record")

    def new_amendment(r, rec):
        (r / "validation/accuracy/e188_amendment_3.json").write_text(json.dumps({"experiment": "E-188", "amendment": 3, "status": "DRAFT"}))
    case("amendment_added_after_unlock", new_amendment, "does not name validation/accuracy/e188_amendment_3.json")

    def amend2_edited(r, rec):
        p = r / a2
        p.write_text(p.read_text().replace('"amendment": 2', '"amendment":  2'))
    case("amendment_edited_after_unlock", amend2_edited, f"amendment_sha256 for {a2}")

    def code_edited(r, rec):
        with (r / "pipeline/e188_gate.py").open("a") as f:
            f.write("\n# edited after the unlock\n")
    case("code_edited_after_unlock", code_edited, "code_manifest for pipeline/e188_gate.py")
    case("code_not_named", drop("code_manifest", "pipeline/e188_score.py"), "code_manifest does not name pipeline/e188_score.py")
    case("extra_code_file_wrong", lambda r, rec: {**rec, "code_manifest": {**rec["code_manifest"], "pipeline/e188_extra.py": "0" * 64}}, "code_manifest for pipeline/e188_extra.py")
    case("no_code_manifest", lambda r, rec: {k: v for k, v in rec.items() if k != "code_manifest"}, "no code_manifest record")
    # amendment 2 is ADOPTED (D-327): every field is bound to its adopted value
    case("spec_not_adopted", lambda r, rec: {**rec, "specification_id": "c5_half"}, "specification_id is not the adopted specification (c5_within)")
    case("splice_not_adopted", lambda r, rec: {**rec, "state_splice": "registered"}, "state_splice is not the adopted state series rule (ratio_1993)")
    case("regime_not_adopted", lambda r, rec: {**rec, "state_regime": "off"}, "state_regime is not the adopted state shock regime rule (last3_vs_normal)")
    case("regime_missing", lambda r, rec: {k: v for k, v in rec.items() if k != "state_regime"}, "state_regime is not the adopted")
    case("gap_not_adopted", lambda r, rec: {**rec, "c5_gap": "raw"}, "c5_gap is not the adopted C5 gap form (state_demeaned)")
    case("cap_not_adopted", lambda r, rec: {**rec, "no_worse_cap": "margin"}, "no_worse_cap is not the adopted no-worse cap (margin_plus_1645se)")
    case("cap_missing", lambda r, rec: {k: v for k, v in rec.items() if k != "no_worse_cap"}, "no_worse_cap is not the adopted")
    case("guard_not_adopted", lambda r, rec: {**rec, "c4_trough_guard": "off"}, "c4_trough_guard is not the adopted C4 trough guard (below_normal_negative_g)")
    case("guard_missing", lambda r, rec: {k: v for k, v in rec.items() if k != "c4_trough_guard"}, "c4_trough_guard is not the adopted")
    # D-327: the import closure and the input data are bound; merge_sha must be HEAD; the tracked tree must be clean
    case("closure_file_not_named", drop("code_manifest", "pipeline/protocol_v2.py"), "code_manifest does not name pipeline/protocol_v2.py")

    def closure_edited(r, rec):
        with (r / "model/src/stats.ts").open("a") as f:
            f.write("\n// edited after the unlock\n")
    case("closure_file_edited", closure_edited, "code_manifest for model/src/stats.ts")
    case("no_data_manifest", lambda r, rec: {k: v for k, v in rec.items() if k != "data_manifest"}, "no data_manifest record")
    case("data_not_named", drop("data_manifest", "data/raw_asof/e137/st1985a.txt"), "data_manifest does not name data/raw_asof/e137/st1985a.txt")

    def data_changed(r, rec):
        (r / "data/processed/acs5_housing.parquet").write_bytes(b"changed")
    case("data_changed_after_unlock", data_changed, "data_manifest for data/processed/acs5_housing.parquet")

    def new_commit(r, rec):
        (r / "notes.txt").write_text("changed\n")
        _commit(r, "notes.txt")
    case("merge_sha_not_head", new_commit, "merge_sha is not HEAD")

    def dirty(r, rec):
        (r / "notes.txt").write_text("changed, not committed\n")
    case("tree_not_clean", dirty, "the git tree is not clean")

    def marker_commit(r, rec):
        _write_unlock(r, rec)
        (r / U.STARTED).write_text("{}")
        _commit(r, U.UNLOCK, U.STARTED, msg="start marker")
    case("start_marker_commit_on_top", marker_commit, None)

    def marker_commit_plus(r, rec):
        _write_unlock(r, rec)
        (r / U.STARTED).write_text("{}")
        (r / "notes.txt").write_text("smuggled\n")
        _commit(r, U.UNLOCK, U.STARTED, "notes.txt", msg="start marker")
    case("start_marker_commit_with_another_file", marker_commit_plus, "merge_sha is not HEAD")

    def amendment_2_back_to_draft(r, rec):
        """Amendment 2 returned to a draft after the unlock: the adopted rule is the registered one again and the unlock refuses."""
        p = r / a2
        d = json.loads(p.read_text())
        assert d["status"] == "ADOPTED" and d["adopted_c4_trough_guard"] == "below_normal_negative_g"
        p.write_text(json.dumps({**d, "status": "DRAFT"}))
        return {**rec, "amendment_sha256": U.expected_fields(r)["amendment_sha256"]}
    case("amendment_2_back_to_draft_after_unlock", amendment_2_back_to_draft, "specification_id is not the adopted specification (registered)")
    f = U.expected_fields(_bound_root(tmp_path / "fields"))
    assert (f["specification_id"], f["state_splice"], f["state_regime"], f["c5_gap"], f["no_worse_cap"], f["c4_trough_guard"]) == (
        "c5_within", "ratio_1993", "last3_vs_normal", "state_demeaned", "margin_plus_1645se", "below_normal_negative_g")

    def adopt_registered(r, rec):
        (r / "validation/accuracy/e188_amendment_3.json").write_text(json.dumps({"status": "ADOPTED", "decision": "D-330", "adopted_specification": "registered",
                                                                                  "adopted_c5_gap": "raw"}))
        return {**rec, "amendment_sha256": U.expected_fields(r)["amendment_sha256"]}  # amendments bound, specification still c5_within
    case("adopted_after_unlock", adopt_registered, "specification_id is not the adopted specification (registered)")

    def adopt_and_bind(r, rec):
        (r / "validation/accuracy/e188_amendment_3.json").write_text(json.dumps({"status": "ADOPTED", "decision": "D-327", "adopted_specification": "c5_within"}))
        return {**rec, **U.expected_fields(r)}
    case("adopted_and_bound", adopt_and_bind, None)

    def bad_adoption(r, rec):
        (r / "validation/accuracy/e188_amendment_3.json").write_text(json.dumps({"status": "ADOPTED", "decision": "D-327", "adopted_specification": "c4_only"}))
        return {**rec, "amendment_sha256": {**rec["amendment_sha256"], "validation/accuracy/e188_amendment_3.json": hashlib.sha256((r / "validation/accuracy/e188_amendment_3.json").read_bytes()).hexdigest()}}
    case("unknown_specification", bad_adoption, "adopted specification unreadable")


def test_adopted_specification_is_registered_until_an_amendment_adopts_one(tmp_path):
    """D-328 fix 2: the confirmation plan reads the specification from the amendment files; nothing is hard-coded."""
    D = {"state_regime": "off", "c5_gap": "raw", "no_worse_cap": "margin", "c4_trough_guard": "off"}  # the defaults of the D-327 elements
    assert U.adopted_specification(ROOT) == {"specification_id": "c5_within", "state_splice": "ratio_1993", "state_regime": "last3_vs_normal",
                                             "c5_gap": "state_demeaned", "no_worse_cap": "margin_plus_1645se", "c4_trough_guard": "below_normal_negative_g",
                                             "source": "validation/accuracy/e188_amendment_2.json"}  # amendment 2 ADOPTED (D-327)
    d = tmp_path / U.AMENDMENT_DIR
    d.mkdir(parents=True)
    am = lambda n, rec: (d / f"e188_amendment_{n}.json").write_text(json.dumps(rec))  # noqa: E731
    reg = {"specification_id": "registered", "state_splice": "registered", **D, "source": None}
    assert U.adopted_specification(tmp_path) == reg
    am(1, {"decision": "D-325", "status": "in force"})  # no specification adopted
    am(2, {"decision": "D-327 (pending)", "status": "DRAFT for Paul", "adopted_specification": "c5_half"})  # a draft adopts nothing
    assert U.adopted_specification(tmp_path) == reg
    assert json.loads(_ts_spec(tmp_path)) == reg
    am(2, {"decision": "D-327", "status": "ADOPTED by Paul", "adopted_specification": "c5_half"})
    want = {"specification_id": "c5_half", "state_splice": "registered", **D, "source": f"{U.AMENDMENT_DIR}/e188_amendment_2.json"}
    assert U.adopted_specification(tmp_path) == want and json.loads(_ts_spec(tmp_path)) == want
    am(10, {"decision": "D-330", "status": "ADOPTED", "adopted_specification": "c5_within", "adopted_state_splice": "ratio_1993"})  # later overrides (10 after 2)
    want = {"specification_id": "c5_within", "state_splice": "ratio_1993", **D, "source": f"{U.AMENDMENT_DIR}/e188_amendment_10.json"}
    assert U.adopted_specification(tmp_path) == want and json.loads(_ts_spec(tmp_path)) == want
    am(11, {"decision": "D-331", "status": "ADOPTED", "adopted_specification": "registered"})
    assert U.adopted_specification(tmp_path)["specification_id"] == "registered"
    am(12, {"decision": "D-332", "status": "ADOPTED", "adopted_specification": "c5_typo"})
    with pytest.raises(ValueError, match="c5_typo"):
        U.adopted_specification(tmp_path)
    assert _ts_spec(tmp_path).startswith("error: ") and "c5_typo" in _ts_spec(tmp_path)


@pytest.mark.parametrize("sid", sorted(U.SPECIFICATIONS))
@pytest.mark.parametrize("splice", sorted(U.STATE_SPLICES))
def test_each_specification_id_gives_its_pools_flags(sid, splice):
    """D-328 fix 2: the confirmation plan passes the adopted specification's flags to the pools build, and those flags
    select exactly that rule in pipeline/e188_pools.py."""
    from pipeline import e188_score as S
    spec = {"specification_id": sid, "state_splice": splice, "source": None}
    p = S.plan("confirmation", spec=spec)
    cmd = p["pools"]
    assert cmd[:8] == ["uv", "run", "--frozen", "python", "-m", "pipeline.e188_pools", "build", "--mode"] and cmd[8] == "confirmation"
    assert cmd[9:] == U.pools_flags(spec) == [*U.SPECIFICATIONS[sid], *U.STATE_SPLICES[splice]]
    a = P.parser().parse_args(cmd[6:])
    assert (a.alt, a.state_splice) == (sid, splice)
    assert p["specification"] == spec
    assert p["windows"]["h1_5"]["pools"] == "outputs/e188/confirmation/pools_h1_5.json.gz"  # one place, whatever the rule
    assert P.out_dir("confirmation", sid) == P.OUT / "confirmation"


def test_d327_elements_give_their_pools_flags_and_the_draft_specification_is_read():
    """D-327: the regime rule, the C5 gap form and the C4 trough guard travel to the pools build; the cap is a gate
    setting (no pools flag). Amendment 2 is ADOPTED: the file's own specification is the one in force."""
    from pipeline import e188_score as S
    spec = U.amendment_specification("validation/accuracy/e188_amendment_2.json", ROOT)
    keys = ("specification_id", "state_splice", "state_regime", "c5_gap", "no_worse_cap", "c4_trough_guard")
    assert {k: spec[k] for k in keys} == {
        "specification_id": "c5_within", "state_splice": "ratio_1993", "state_regime": "last3_vs_normal", "c5_gap": "state_demeaned",
        "no_worse_cap": "margin_plus_1645se", "c4_trough_guard": "below_normal_negative_g"}
    assert spec["status"] == "ADOPTED" and {k: U.adopted_specification(ROOT)[k] for k in keys} == {k: spec[k] for k in keys}
    flags = U.pools_flags(spec)
    assert flags == ["--alt", "c5_within", "--state-splice", "ratio_1993", "--state-regime", "last3_vs_normal", "--c5-gap", "state_demeaned",
                     "--c4-trough-guard", "below_normal_negative_g"]
    a = P.parser().parse_args(["build", "--mode", "confirmation", *flags])
    assert (a.alt, a.state_splice, a.state_regime, a.c5_gap, a.c4_trough_guard) == ("c5_within", "ratio_1993", "last3_vs_normal", "state_demeaned", "below_normal_negative_g")
    assert S.plan("confirmation", spec=spec)["pools"][9:] == flags
    dev = S.plan("development", spec=spec, name="adopted")
    assert dev["pools"][-2:] == ["--name", "adopted"] and "development_amend2/adopted" in dev["windows"]["h1_5"]["pools"]
    with pytest.raises(SystemExit, match="development only"):
        S.plan("confirmation", spec=spec, name="adopted")
    d = P.parser().parse_args(["build", "--mode", "development"])
    assert (d.state_regime, d.c5_gap, d.c4_trough_guard) == ("off", "raw", "off")  # off by default
    adp = S.plan("development", spec=U.adopted_specification(ROOT), name="adopted_path")  # the --adopted development path
    assert adp["pools"][8:-2] == ["development", *S.plan("confirmation")["pools"][9:]]  # the confirmation plan's own flags


def test_c5_gap_state_demeaned_is_only_for_c5_within(tmp_path):
    with pytest.raises(SystemExit, match="only with --alt c5_within"):
        P.Builder("h1_5", {}, {}, "c5_half", "state_demeaned")
    d = tmp_path / U.AMENDMENT_DIR
    d.mkdir(parents=True)
    (d / "e188_amendment_2.json").write_text(json.dumps({"status": "ADOPTED", "decision": "D-327", "adopted_specification": "c5_half", "adopted_c5_gap": "state_demeaned"}))
    with pytest.raises(ValueError, match="applies only to specification c5_within"):
        U.adopted_specification(tmp_path)
    assert _ts_spec(tmp_path).startswith("error: ") and "applies only to specification c5_within" in _ts_spec(tmp_path)


def test_confirmation_pools_must_be_the_adopted_specification(monkeypatch):
    """Even with the unlock passed, a confirmation build with another rule refuses before reading any data."""
    monkeypatch.setattr(P, "refuse_confirmation", lambda *a, **k: None)
    monkeypatch.setattr(P, "county_panel", lambda *a, **k: pytest.fail("data read"))
    with pytest.raises(SystemExit, match="not the adopted specification"):
        P.cmd_build("confirmation", ["h1_5"], "c5_half")
    with pytest.raises(SystemExit, match="not the adopted specification"):
        P.cmd_build("confirmation", ["h1_5"], "registered", "ratio_1993")
    with pytest.raises(SystemExit, match="not the adopted specification"):
        P.cmd_build("confirmation", ["h1_5"], "registered", "registered", "last3_vs_normal")
    with pytest.raises(SystemExit, match="not the adopted specification"):  # every field adopted but the trough guard
        P.cmd_build("confirmation", ["h1_5"], "c5_within", "ratio_1993", "last3_vs_normal", "state_demeaned", None, "off")


def test_amendment_c5_specifications_change_only_beta():
    """Each adoptable specification is a pools alternative, and c5_half halves the registered beta (test above)."""
    assert set(U.SPECIFICATIONS) <= set(P.ALTS)


# ------------------------------------------------------------------------------------------- score once (D-328 fix 4)


def _score_root(tmp_path: Path, monkeypatch) -> Path:
    from pipeline import e188_score as S
    monkeypatch.setattr(S, "ROOT", tmp_path)
    monkeypatch.setattr(S, "unlock_problem", lambda root: None)  # as if the unlock were valid; nothing real is unlocked
    monkeypatch.setattr(S.sys, "argv", ["e188_score"])
    return tmp_path


def test_start_marker_is_written_before_any_computation_and_a_crash_cannot_be_rerun(tmp_path, monkeypatch):
    from pipeline import e188_score as S
    root = _score_root(tmp_path, monkeypatch)
    calls, commits = [], []
    monkeypatch.setattr(S, "commit_start_marker", lambda r: commits.append((root / S.STARTED).read_bytes()) or "0" * 40)

    def crash(cmd, log):
        assert (root / S.STARTED).exists(), "the marker comes before the first command"
        assert len(commits) == len(calls) + 1, "the marker is committed and pushed before the first command"
        calls.append(cmd)
        (root / S.CONF_OUT).mkdir(parents=True, exist_ok=True)
        (root / S.CONF_OUT / "pools_h1_5.json.gz").write_bytes(b"x")
        raise SystemExit("simulated crash after outputs were written")
    monkeypatch.setattr(S, "run", crash)
    with pytest.raises(SystemExit, match="simulated crash"):
        S.main()
    assert len(calls) == 1 and calls[0][5:9] == ["pipeline.e188_pools", "build", "--mode", "confirmation"]
    marker = json.loads((root / S.STARTED).read_text())
    assert marker["experiment"] == "E-188" and marker["specification"]["specification_id"] == "registered" and "recovery" not in marker
    msha = hashlib.sha256((root / S.STARTED).read_bytes()).hexdigest()
    with pytest.raises(SystemExit, match=f"e188_scoring_started.json exists \\(SHA-256 {msha}\\)"):
        S.main()
    assert len(calls) == 1  # refused before any command
    # a recovery record for another marker, or without a decision, does not open it
    (root / S.RECOVERY).write_text(json.dumps({"experiment": "E-188", "decision": "D-999", "marker_sha256": "0" * 64, "reason": "test"}))
    with pytest.raises(SystemExit, match="names another start marker"):
        S.main()
    (root / S.RECOVERY).write_text(json.dumps({"experiment": "E-188", "decision": "pending", "marker_sha256": msha, "reason": "test"}))
    with pytest.raises(SystemExit, match="no decision record"):
        S.main()
    # an explicit decision naming this marker: the old marker and outputs are kept aside and the run starts once more
    (root / S.RECOVERY).write_text(json.dumps({"experiment": "E-188", "decision": "D-999", "marker_sha256": msha, "reason": "test crash"}))
    with pytest.raises(SystemExit, match="simulated crash"):
        S.main()
    assert len(calls) == 2
    assert (root / f"validation/accuracy/e188_scoring_started_{msha[:12]}.json").exists() and (root / f"{S.CONF_OUT}_failed_{msha[:12]}").is_dir()
    new = json.loads((root / S.STARTED).read_text())
    assert new["recovery"]["recovers_marker_sha256"] == msha and new["recovery"]["decision"] == "D-999"
    with pytest.raises(SystemExit, match="names another start marker"):  # the record matched one marker only
        S.main()
    assert len(calls) == 2


def test_score_refuses_when_the_result_or_confirmation_outputs_exist(tmp_path, monkeypatch):
    from pipeline import e188_score as S
    root = _score_root(tmp_path, monkeypatch)
    monkeypatch.setattr(S, "run", lambda cmd, log: pytest.fail("no command may run"))
    (root / S.CONF_OUT).mkdir(parents=True)
    (root / S.CONF_OUT / "rows_h1_5.jsonl.gz").write_bytes(b"x")
    with pytest.raises(SystemExit, match="holds files but there is no start marker"):
        S.main()
    (root / S.RESULT).parent.mkdir(parents=True, exist_ok=True)
    (root / S.RESULT).write_text("{}")
    (root / S.RECOVERY).write_text(json.dumps({"experiment": "E-188", "decision": "D-999", "marker_sha256": "0" * 64, "reason": "x"}))
    with pytest.raises(SystemExit, match="e188_result.json exists"):  # no recovery once a result exists
        S.main()
    assert not (root / S.STARTED).exists()


E188_RESULT_SHA256 = "0280172181cbffc8625269fb6cf4bf393b7471af31e4564d4e715a6c6c69a4d4"  # committed unedited at 9c611fd6 (D-332)


def _scored_sha256(raw: bytes) -> str:
    """D-455: the result as scored, without the historical label's three keys (pipeline/e188_historical_label.py), in the
    scorer's own format; equal to E188_RESULT_SHA256 when no scored value was touched."""
    from pipeline import e188_historical_label as L
    d = {k: v for k, v in json.loads(raw).items() if k not in L.NEW_KEYS}
    return hashlib.sha256((json.dumps(d, indent=1) + "\n").encode()).hexdigest()


def test_the_real_checkout_holds_the_one_result_and_refuses_any_rerun():
    """Post-score invariant (D-332; replaces the pre-score check that no unlock, marker or result existed): E-188 was scored
    once; the result is the committed one, byte for byte; the unlock, the start marker and the recovery records are
    committed and unmodified; and the scorer refuses any rerun, before anything is moved, written or computed."""
    from pipeline import e188_score as S
    assert _scored_sha256((ROOT / S.RESULT).read_bytes()) == E188_RESULT_SHA256
    committed = subprocess.run(["git", "-C", str(ROOT), "show", f"HEAD:{S.RESULT}"], capture_output=True, check=True).stdout
    assert _scored_sha256(committed) == E188_RESULT_SHA256
    for rel in (S.RESULT, U.UNLOCK, S.STARTED, S.RECOVERY):
        assert subprocess.run(["git", "-C", str(ROOT), "ls-files", "--error-unmatch", rel], capture_output=True).returncode == 0, f"{rel} is not committed"
        if rel == S.RESULT:
            # D-455 follow-up: the result may differ from HEAD only by the historical label (a merge tests the labelled file
            # against the pre-merge commit). The scored content of both equals the pinned one, and no other key differs.
            from pipeline import e188_historical_label as L
            work = (ROOT / rel).read_bytes()
            assert _scored_sha256(work) == _scored_sha256(committed) == E188_RESULT_SHA256, f"{rel}: scored content differs from the commit"
            a, b = json.loads(work), json.loads(committed)
            changed = {k for k in set(a) | set(b) if a.get(k, None) != b.get(k, None) or (k in a) != (k in b)}
            assert changed <= set(L.NEW_KEYS), f"{rel}: keys other than the historical label differ from the commit: {sorted(changed - set(L.NEW_KEYS))}"
            continue
        assert subprocess.run(["git", "-C", str(ROOT), "diff", "--quiet", "HEAD", "--", rel]).returncode == 0, f"{rel} differs from the commit"
    res = json.loads((ROOT / S.RESULT).read_text())
    assert res["experiment"] == "E-188" and res["mode"] == "confirmation" and res["verdict"] == "FAIL"
    marker = json.loads((ROOT / S.STARTED).read_text())
    assert marker["experiment"] == "E-188"
    assert res["run"]["start_marker"]["sha256"] == hashlib.sha256((ROOT / S.STARTED).read_bytes()).hexdigest()
    assert res["run"]["recovery"]["recovery_file_sha256"] == hashlib.sha256((ROOT / S.RECOVERY).read_bytes()).hexdigest()
    assert (ROOT / res["run"]["recovery"]["old_marker"]).is_file()  # the second aborted start's marker, set aside (D-335)
    assert S.marker_in_history(ROOT)
    # the scorer refuses: the result exists (checked first, so nothing is moved), and the command itself stops non-zero
    with pytest.raises(SystemExit, match="e188_result.json exists; the confirmation set is scored once"):
        S.confirmation_preflight(ROOT)
    p = subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.e188_score"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode != 0 and "e188-score: refused" in p.stderr
    assert _scored_sha256((ROOT / S.RESULT).read_bytes()) == E188_RESULT_SHA256
    # D-455: labelled historical, never as model version 6, and the label is stable (a second labelling changes nothing)
    from pipeline import e188_historical_label as L
    assert res["historical"] is True and "not a model version 6 result" in res["reproduce"]["not_reproducible"]
    assert res["reproduce"]["git_head"] == res["run"]["git_head"] and res["reproduce"]["seed"] == res["bootstrap"]["seed"]
    assert L.label(res) == res


# ------------------------------------------------------------------------------------------- state series splice (fix 5)


def test_ratio_splice_puts_years_to_1993_on_the_county_sum_level():
    ser = {"01": {1988: 100.0, 1989: 110.0, 1990: 121.0, 1991: 150.0, 1992: 160.0, 1993: 180.0, 1994: 200.0, 1995: 210.0},
           "02": {1989: 50.0, 1990: 55.0, 1994: 60.0}}
    sf = {1988: {"01": 100.0}, 1989: {"01": 110.0, "02": 50.0}, 1990: {"01": 120.0, "02": 55.0}, 1991: {"01": 125.0}, 1992: {"01": 130.0},
          1993: {"01": 150.0}}
    out, kept = P.ratio_splice(ser, sf)
    r = 180.0 / 150.0
    assert out["01"] == {1988: 100 * r, 1989: 110 * r, 1990: 120 * r, 1991: 125 * r, 1992: 130 * r, 1993: 180.0, 1994: 200.0, 1995: 210.0}
    assert kept == ["02"] and out["02"] == ser["02"]  # no 1993 values: the registered series
    assert P.parser().parse_args(["build", "--mode", "development"]).state_splice == "registered"  # off by default


# ------------------------------------------------------------------------------------------- amendment 2 (D-327)


def test_state_regime_reads_years_to_the_origin_only():
    ser = {y: 100.0 for y in range(1980, 2000)}
    ser.update({1997: 300.0, 1998: 300.0, 1999: 300.0})
    assert P.state_regime(ser, 1999) == "above"  # last3 300 against a normal of 100 over 1980..1996
    assert P.state_regime(ser, 1996) == "normal"  # flat: log ratio 0 is not above
    low = {**ser, 1997: 50.0, 1998: 50.0, 1999: 50.0}
    assert P.state_regime(low, 1999) == "normal"
    later = {**ser, 2000: 1e9, 2001: 1e9}
    assert P.state_regime(later, 1999) == P.state_regime(ser, 1999)  # years after o are never read
    assert P.state_regime({y: v for y, v in ser.items() if y != 1998}, 1999) is None  # a last-3 year missing
    assert P.state_regime({y: 1.0 for y in range(1980, 1983)}, 1982) is None  # no normal year before o-2
    assert P.state_regime({1980: 10.0, 1981: 10.0, 1982: 20.0, 1983: 20.0, 1984: 20.0}, 1984) == "above"  # normal 1980..1981


def test_regime_pools_draw_from_the_same_regime_with_a_floor_of_60():
    up = {y: 100.0 * (1.2 if y % 4 < 2 else 0.8) for y in range(1980, 2026)}
    sser = {f"{i:02d}": up for i in range(1, 6)}
    srows = [(o, st, {"champion": 0.1 * (o % 7), "no_C3": 0.0, "no_C4": 0.0}) for st in sser for o in range(1984, 2000)]
    rp = P.regime_pools(srows, 2005, 5, sser.keys(), sser)
    reg = {o: P.state_regime(up, o) for o in range(1984, 2001)}
    n_above = sum(reg[o] == "above" for o in range(1984, 2001)) * 5
    assert rp["rows"]["above"] + rp["rows"]["normal"] == len(srows) == 80 and rp["rows"]["above"] == n_above
    for k, pool in rp["pools"].items():
        assert rp["rows"][k] >= P.REGIME_FLOOR and statistics.median(pool["champion"]) == pytest.approx(0.0, abs=1e-9)  # centred on its own median
        assert pool["no_C5"] == pool["champion"]
    want = reg[2005 - 0] if 2005 in reg else P.state_regime(up, 2005)
    assert all(p == (want if want in rp["pools"] else "all") for p in rp["pick"].values())
    few = P.regime_pools(srows[:50], 2005, 5, sser.keys(), sser)  # under 60 rows in every regime: the full pool for everyone
    assert few["pools"] == {} and set(few["pick"].values()) == {"all"}


def test_regime_and_gap_flags_off_by_default_leave_the_build_unchanged():
    panel, types = _panel()
    sser = {s: {y: 1000.0 + 50 * math.sin(y) for y in range(1980, 2026)} for s in ("01", "02")}
    base = P.build_window("development", "h1_5", panel, types, sser, "c5_within")
    assert base == P.build_window("development", "h1_5", panel, types, sser, "c5_within", "off", "raw")
    assert "state_regime" not in base and "c5_gap" not in base
    assert all("gap_offset" not in e and "state_regime" not in e.get("pools", {}) for e in base["origins"].values())


def test_regime_build_writes_picks_and_keeps_the_full_pool():
    panel, types = _panel()
    sser = {s: {y: 1000.0 + 300 * math.sin(y / 2.0 + int(s)) for y in range(1980, 2026)} for s in ("01", "02")}
    base = P.build_window("development", "h1_5", panel, types, sser)
    doc = P.build_window("development", "h1_5", panel, types, sser, "registered", "last3_vs_normal")
    assert doc["state_regime"] == "last3_vs_normal" and doc["state_regime_floor"] == 60
    for o, e in doc["origins"].items():
        b = base["origins"][o]
        assert e["rows"] == b["rows"] and e["beta"] == b["beta"]  # medians unchanged: the rule touches the state shock only
        assert set(e["state_regime_at_origin"]) == {"01", "02"}
        if "pools" in e:
            p = e["pools"]
            assert p["state"] == b["pools"]["state"]  # the full registered pool is still written
            assert sum(p["state_regime_rows"].values()) <= p["state_rows"]
            for st, pick in p["state_pick"].items():
                reg = p["state_regime_at_origin"][st]
                assert pick == (reg if reg in p["state_regime"] else "all")


def test_c5_gap_state_demeaned_removes_the_state_common_gap():
    """D-327 refinement: under c5_within the pull is applied to the gap minus its state median; the fit is unchanged and a
    gap shared by every county of a state moves no median."""
    panel, types = _panel()
    sser = {s: {y: 1000.0 for y in range(1980, 2026)} for s in ("01", "02")}
    raw = P.build_window("development", "h1_5", panel, types, sser, "c5_within")
    dm = P.build_window("development", "h1_5", panel, types, sser, "c5_within", "off", "state_demeaned")
    assert dm["c5_gap"] == "state_demeaned"
    B = P.Builder("h1_5", panel, types, "c5_within", "state_demeaned")
    for o, e in dm["origins"].items():
        assert e["beta"] == raw["origins"][o]["beta"]  # within state and origin, a constant offset cancels in the fit
        rows = B.features(int(o))
        for st, off in e["gap_offset"].items():
            gs = [r["gap"] for r in rows if r["s"] == st and r["normal"] is not None]
            assert off == pytest.approx(statistics.median(gs))
            dem = [r["gapA"] for r in rows if r["s"] == st and r["normal"] is not None]
            assert statistics.median(dem) == pytest.approx(0.0, abs=1e-12)
    # a gap common to every county of a state: no pull at all under state_demeaned
    r = {"F4": {"champion": {"u14": 50.0, "u5": 5.0}}, "gap": 0.7, "gapA": 0.0}
    assert P.Builder.median_of(r, "champion", {"champion": -0.3}) == pytest.approx(55.0)


# ---- the no-worse cap of amendment 2 (D-327)


def _fam(D: float, se: float, margin: float = 0.02, gain: float = 0.2):
    """A synthetic gate family: 22 checks; one bias check at deterioration D with bootstrap SE se, the rest harmless."""
    rng = random.Random(5)
    reps = lambda mu, s: [mu + s * statistics.NormalDist().inv_cdf((i + 0.5) / 400) for i in range(400)]  # noqa: E731
    checks = {}
    for w in G.WINDOWS:
        for cid, metric, level, grp, mk in G.CHECKS:
            k = f"{cid}_{w}"
            d, s = (D, se) if k == "N3_y1_5" else (-0.01, 0.01)
            rr = reps(d, s)
            rng.shuffle(rr)
            checks[k] = {"metric": metric, "level": level, "rows_group": grp, "rows": 100, "states": 10, "candidate": 0.0, "freeze3": 0.0,
                         "D": d, "replicates": rr, "margin": G.MARGINS[mk] if k != "N3_y1_5" else margin}
    return {"G1": {w: {"gain": gain, "replicates": [gain] * 50, "rows": 100} for w in G.WINDOWS}, "checks": checks}


def test_cap_margin_plus_1645_se_passes_a_deterioration_inside_its_band():
    """Synthetic: D = m + 1.0 SE passes under the amendment 2 cap (m + 1.645 SE) and fails under amendment 1's (m);
    D = m + 2.0 SE fails under both; Holm alone rejects nothing here."""
    se = 0.01
    inside = _fam(0.02 + 1.0 * se, se)
    d2 = G.decide(inside, "margin_plus_1645se")
    c = d2["checks"]["N3_y1_5"]
    assert c["se"] == pytest.approx(se, rel=0.02) and c["point_cap"] == pytest.approx(0.02 + 1.645 * c["se"])
    assert c["result"] == "pass" and not c["holm_rejects"] and d2["verdict"] == "PASS" and d2["no_worse_cap"] == "margin_plus_1645se"
    d1 = G.decide(_fam(0.02 + 1.0 * se, se), "margin")
    assert d1["checks"]["N3_y1_5"]["result"] == "fail" and d1["checks"]["N3_y1_5"]["point_cap"] == 0.02 and d1["verdict"] == "FAIL"
    out = G.decide(_fam(0.02 + 2.0 * se, se), "margin_plus_1645se")
    assert out["checks"]["N3_y1_5"]["point_cap_exceeded"] and out["verdict"] == "FAIL" and out["failed_checks"] == ["N3_y1_5"]
    assert "m + 1.645 SE" in out["rule"]
    with pytest.raises(ValueError, match="unknown no-worse cap"):
        G.decide(_fam(0.0, se), "twice")


def test_split_readings_separate_county_and_state_checks():
    fam = _fam(0.0, 0.01)
    fam["checks"]["N9_y2_6"]["D"] = 10.0  # a state coverage check far beyond its cap
    d = G.decide(fam, "margin_plus_1645se")
    sr = d["split_readings"]
    assert d["verdict"] == "FAIL" and sr["state_only"]["reading"] == "FAIL" and sr["state_only"]["failed_checks"] == ["N9_y2_6"]
    assert sr["county_only"]["reading"] == "PASS" and sr["county_only"]["failed_checks"] == []


def test_no_harm_pass_probabilities_from_the_development_ses():
    """The pass probabilities D-327 records, recomputed from validation/accuracy/e188_development.json (champion SEs)."""
    dev = json.loads((ROOT / "validation/accuracy/e188_development.json").read_text())
    checks = dev["gate_result"]["checks"]
    assert len(checks) == 22
    assert round(G.pass_probability(checks, "margin"), 4) == 0.0013
    assert round(G._p2m(checks), 3) == 0.049
    assert round(G.pass_probability(checks, "margin_plus_1645se"), 3) == 0.754


def test_confirmation_gate_refuses_a_cap_other_than_the_adopted_one(tmp_path):
    files = _files(tmp_path, lambda z, a: (0.0, 0.3))
    with pytest.raises(SystemExit, match="adopted specification and no-worse cap"):  # amendment 2 adopted the 1.645 SE cap
        G.evaluate(files, mode="confirmation", draws=20, with_beside=False, cap="margin")
    res = G.evaluate(files, mode="development", draws=50, with_beside=False, cap="margin_plus_1645se")
    assert res["no_worse_cap"] == "margin_plus_1645se" and res["gate_result"]["no_worse_cap"] == "margin_plus_1645se"
    assert set(res["no_harm_pass_probability"]) >= {"margin", "margin_plus_1645se", "twice_margin"}
    assert "county_only" in res["verdict_beside"] and "state_only" in res["verdict_beside"]


# ---- D-327 final pre-score changes


def test_code_and_data_manifests_follow_the_import_closure_and_agree_with_the_backtest():
    files = U.code_files(ROOT)
    assert set(U.CODE_MANIFEST) <= set(files)
    for rel in ("pipeline/protocol_v2.py", "pipeline/sealed.py", "model/src/stats.ts", "model/src/rng.ts", "model/src/forecastEval.ts",
                "model/index.ts", "cli/calibration-pool.ts", "cli/county-successors.ts", "adapters/national/census_bps.py"):
        assert rel in files, rel
    js = (f"import('{(ROOT / 'cli/e188-unlock.ts').as_posix()}').then((m) => console.log(JSON.stringify([m.e188CodeFiles({json.dumps(str(ROOT))}), "
          f"m.e188DataFiles({json.dumps(str(ROOT))})])))")
    ts = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, cwd=ROOT).stdout)
    assert ts == [files, U.data_files(ROOT)]
    data = U.data_files(ROOT)
    assert "data/raw_asof/e137/st1980a.txt" in data and "data/processed/permits_county_annual.parquet" in data
    assert not any("sealed" in d or "locked" in d or "reserve" in d for d in data)  # protected files are never named or hashed


def test_trough_guard_sets_k_to_zero_below_normal_with_negative_momentum():
    assert P.guarded_k(2.5, -0.1, "normal", "below_normal_negative_g") == 0.0
    assert P.guarded_k(2.5, 0.1, "normal", "below_normal_negative_g") == 2.5  # momentum toward normal is kept
    assert P.guarded_k(2.5, -0.1, "above", "below_normal_negative_g") == 2.5  # above normal: as registered
    assert P.guarded_k(2.5, -0.1, None, "below_normal_negative_g") == 2.5  # no regime: as registered
    assert P.guarded_k(2.5, -0.1, "normal", "off") == 2.5
    # state rows: a state below its normal and falling keeps its level (k = 0); the guard is off by default
    ser = {"10": {y: (1000.0 if y < 2000 else 300.0 - 20 * (y - 2000)) for y in range(1980, 2026)}}
    (o, _s, E0), = P.state_rows(ser, "h1_5", [2008])
    (_o, _s, Eg), = P.state_rows(ser, "h1_5", [2008], guard="below_normal_negative_g")
    assert P.state_regime(ser["10"], 2008) == "normal"
    assert Eg["champion"] == pytest.approx(Eg["no_C4"]) and E0["champion"] != pytest.approx(E0["no_C4"])


def test_trough_guard_in_the_build_changes_only_guarded_states():
    panel, types = _panel()
    panel = {g: {y: (a, b, c * (1 + 0.3 * math.sin(y / 3))) for y, (a, b, c) in ser.items()} for g, ser in panel.items()}  # moving totals
    sser = {"01": {y: (2000.0 if y < 2003 else 500.0) for y in range(1980, 2026)}, "02": {y: 1000.0 + 20 * (y - 1980) for y in range(1980, 2026)}}
    base = P.build_window("development", "h1_5", panel, types, sser, "c5_within", "last3_vs_normal", "state_demeaned")
    doc = P.build_window("development", "h1_5", panel, types, sser, "c5_within", "last3_vs_normal", "state_demeaned", "below_normal_negative_g")
    assert doc["c4_trough_guard"] == "below_normal_negative_g" and "c4_trough_guard" not in base
    guarded = 0
    for o, e in doc["origins"].items():
        for st, kk in e["k_state"].items():
            reg = P.state_regime(sser[st], int(o))
            want = 0.0 if (reg == "normal" and e["g"][st] < 0) else doc["k"]
            assert kk == want
            guarded += kk == 0.0
        if all(v == doc["k"] for v in e["k_state"].values()):
            assert [r[5:9] for r in e["rows"]] == [r[5:9] for r in base["origins"][o]["rows"]] or e["beta"] != base["origins"][o]["beta"]
    assert guarded > 0  # the synthetic panel has guarded state-origins


def test_production_regime_and_guard_cover_the_four_states():
    panel, types = _panel(states=("01", "02"))
    sser = {s: {y: 1000.0 + 300 * math.sin(y / 2.0 + int(s)) for y in range(1980, 2026)} for s in ("01", "02")}
    sall = {**sser, "53": {y: 500.0 for y in range(1980, 2026)}}  # a left-out state: an input for its own regime only
    doc = P.production_doc(panel, types, sser, panel, "c5_within", "last3_vs_normal", "state_demeaned", "below_normal_negative_g", sall)
    assert set(doc["state_pick"]) == {"01", "02", "53"} and set(doc["state_regime_at_origin"]) == {"01", "02", "53"}
    assert doc["c4_trough_guard"] == "below_normal_negative_g" and doc["c5_gap"] == "state_demeaned"


def test_start_marker_is_committed_and_pushed_and_a_deleted_marker_still_refuses(tmp_path, monkeypatch):
    """D-327: the marker is committed and pushed before any computation; deleting it (or git clean) does not re-arm."""
    from pipeline import e188_score as S
    remote, root = tmp_path / "remote.git", tmp_path / "work"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    root.mkdir()
    git = ["git", "-C", str(root), "-c", "core.hooksPath=/dev/null"]
    subprocess.run([*git, "init", "-q", "-b", "main"], check=True)
    subprocess.run([*git, "config", "user.name", "fixture"], check=True)
    subprocess.run([*git, "config", "core.hooksPath", "/dev/null"], check=True)
    (root / "README").write_text("x\n")
    subprocess.run([*git, "add", "README"], check=True)
    subprocess.run([*git, "-c", "user.email=", "commit", "-q", "-m", "init"], check=True)
    subprocess.run([*git, "remote", "add", "origin", str(remote)], check=True)
    subprocess.run([*git, "push", "-q", "-u", "origin", "main"], check=True)
    assert not S.marker_in_history(root) and S.confirmation_preflight(root) is None
    sha = S.write_start_marker(root, {"specification_id": "c5_within"}, None)
    head = S.commit_start_marker(root)
    assert S.marker_in_history(root) and len(head) == 40
    pushed = subprocess.run(["git", "-C", str(remote), "rev-parse", "main"], capture_output=True, text=True, check=True).stdout.strip()
    assert pushed == head  # on the remote before any computation
    assert hashlib.sha256((root / S.STARTED).read_bytes()).hexdigest() == sha
    with pytest.raises(SystemExit, match="exists"):
        S.confirmation_preflight(root)
    (root / S.STARTED).unlink()  # deleted from the working tree: the history still refuses
    with pytest.raises(SystemExit, match="is in the git history"):
        S.confirmation_preflight(root)
