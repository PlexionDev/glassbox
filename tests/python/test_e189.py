"""E-189 (D-337): the refusing reader, the scorer's metrics and readings, the frozen records and the dry-run record.
No network: every outcome path is checked to refuse before any request, and the metrics run on synthetic numbers."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import math
import random

import pytest

from pipeline import e189_forecasts as F
from pipeline import e189_score as S
from pipeline import e189_shares as SH
from pipeline import e189_unlock as U

ROOT = Path(__file__).resolve().parents[2]
REG = json.loads((ROOT / U.REGISTRATION).read_text())
_WORDS = ["eng" + "ine", "pred" + "ict", "algo" + "rithm", "sm" + "art", "propri" + "etary", "guar" + "antee", "ma" + "gic", "black " + "box",
          "ai-" + "powered", "compe" + "titor", "out" + "reach"]  # split so the copy checks do not flag this list
BANNED = re.compile("|".join(_WORDS) + "|\u2014|\u2013", re.I)
E189_FILES = ["docs/E189-REGISTRATION.md", U.REGISTRATION, "pipeline/e189_score.py", "pipeline/e189_unlock.py",
              "pipeline/e189_shares.py", "pipeline/e189_forecasts.py", "pipeline/e189_component_audit.py", "tests/python/test_e189.py"]


# ---------------------------------------------------------------------------------------------------- registration

def test_registration_passes_protocol_v2():
    from pipeline import protocol_v2 as P
    assert P.check_registration(REG) == []
    assert REG["experiment"] == "E-189" and REG["gate"] == "report_only"
    cited = P.cited_protocol(REG)  # D-389: protocol 2.4 archives 2.3, the version E-189 was registered and scored under
    assert cited is not None and cited[1] == REG["protocol_sha256"] and cited[0]["version"] == REG["protocol_version"] == "2.3"


def test_guards_block_covers_g_a_to_g_g():
    assert sorted(REG["guards"]) == ["G-A", "G-B", "G-C", "G-D", "G-E", "G-F", "G-G"]
    assert "freeze-3 ranges" in REG["guards"]["G-C"]["note"]
    assert REG["guards"]["G-G"] == {**REG["guards"]["G-G"], "review_record": "validation/reviews/<commit>.json", "required": True}


def test_experiment_entry_points_at_the_registration():
    e = next(x for x in json.loads((ROOT / "validation/experiments.json").read_text())["experiments"] if x["id"] == "E-189")
    assert e["registration"] == U.REGISTRATION and "D-337" in e["decisions"]
    # D-345: closed after the one score (inconsistent; the fallback applied), figures read from the unedited result
    assert e["decision"] == "reject" and "D-345" in e["decisions"] and e["note"].startswith("INCONSISTENT (D-345)")
    assert e["after"]["result_sha256"] == E189_RESULT_SHA256


def test_no_banned_words_or_long_dashes_in_e189_files():
    for rel in E189_FILES:
        text = (ROOT / rel).read_text()
        assert not BANNED.search(text), f"{rel}: {BANNED.search(text).group(0)!r}"


# ------------------------------------------------------------------------------------------------- frozen records

def test_freeze3_forecast_is_frozen_and_registered():
    rel = F.forecast_path("freeze3")
    body = (ROOT / rel).read_bytes()
    assert hashlib.sha256(body).hexdigest() == REG["arms_spec"]["freeze3"]["sha256"]
    assert F.ledger_row("freeze3") is not None
    doc = json.loads(body)
    assert doc["origin"] == 2025 and doc["years"] == ["2026", "2027"] and doc["settings"]["first_report_year"] == 2026
    assert doc["settings"]["baseline_e188"] is None and doc["settings"]["pins"] == []
    c = next(iter(doc["counties"].values()))
    assert list(c["2026"]) == list(S.QK)
    assert all(c["2026"][a] <= c["2026"][b] for a, b in zip(S.QK, S.QK[1:]))


def test_d336_forecast_is_the_d341_production_arm():
    """D-341: county quantiles from the D-336 range draws with freeze-3's P50; state quantiles freeze-3's, byte for byte."""
    rel = F.forecast_path("d336")
    if not (ROOT / rel).exists():
        pytest.skip("the D-336 arm is not built yet")
    body = (ROOT / rel).read_bytes()
    assert hashlib.sha256(body).hexdigest() == REG["arms_spec"]["d336"]["sha256"]
    assert F.ledger_row("d336") is not None
    d = json.loads(body)
    f3 = json.loads((ROOT / F.forecast_path("freeze3")).read_text())
    assert d["arm"] == "d336" and d["settings"]["ranges"] == "d336_counties_freeze3_state" and "--baseline-ranges d336" in d["command"]
    assert d["states"] == f3["states"] and set(d["counties"]) == set(f3["counties"])
    wider = 0
    for g, c in d["counties"].items():
        for y in F.YEARS:
            assert c[y]["p50"] == f3["counties"][g][y]["p50"]
        wider += c["2026"]["p90"] != f3["counties"][g]["2026"]["p90"]
    assert wider > len(d["counties"]) // 2


def test_g_e_readings_come_from_the_component_audit_record():
    """G-E: every audit row's readings are the development record's (y1_5, expansion); the record reads development rows only."""
    ge = REG["guards"]["G-E"]
    if any(not isinstance(x, (int, float)) for r in ge["component_audit"] for x in r["readings"].values()):
        pytest.skip("G-E readings not filled yet")
    rec_path = ROOT / ge["record"]
    assert hashlib.sha256(rec_path.read_bytes()).hexdigest() == ge["record_sha256"]
    rec = json.loads(rec_path.read_text())
    assert all("development" in m["rows_label"] for m in rec["rows"].values())
    comps = {r["component"] for r in ge["component_audit"]}
    assert comps == {"D336_ranges", *(c["id"] for c in REG["arms_spec"]["d336"]["components"])}
    for r in ge["component_audit"]:
        want = rec["components"][r["component"]]["readings"]["y1_5"]["expansion"]
        assert r["readings"] == {k: want[k] for k in r["readings"]}


def test_forecast_ledger_still_checks():
    from pipeline import forecast_ledger
    assert forecast_ledger.check() == []


def test_shares_read_only_2015_2024_names():
    names = SH.input_files()
    assert len(names) == 130
    assert all(re.fullmatch(r"st(1[5-9]|2[0-4])(0[1-9]|1[0-2])y\.txt|st20(1[5-9]|2[0-4])a\.txt", n) for n in names)
    doc = json.loads((ROOT / U.SHARES).read_text())
    assert hashlib.sha256((ROOT / U.SHARES).read_bytes()).hexdigest() == REG["ytd_conversion"]["shares_sha256"]
    assert all(not re.search(r"(st|co)(25|26)\d\d", n) for n in doc["inputs"])
    for s, rows in doc["shares"].items():
        assert set(rows) == {str(m) for m in range(1, 13)}
        assert 0 < rows["1"]["share"] < rows["6"]["share"] < rows["12"]["share"] < 1.2


def test_share_table_rules():
    r = {"state": {s: {m: {} for m in range(1, 13)} for s in SH.STATES}, "national": {m: {y: 0.5 for y in SH.YEARS} for m in range(1, 13)}}
    for y in SH.YEARS:
        r["state"]["42"][9][y] = 0.70 + 0.01 * (y - 2015)
    for y in (2020, 2021, 2022):
        r["state"]["10"][9][y] = 0.9
    t = SH.share_table(r)
    assert t["42"]["9"]["share"] == pytest.approx(0.745) and t["42"]["9"]["basis"] == "state"
    assert t["10"]["9"]["share"] == 0.5 and t["10"]["9"]["basis"].startswith("national")
    assert t["42"]["9"]["share_2022_2024"] == pytest.approx(0.78)
    assert t["42"]["9"]["envelope"]["p10"] < t["42"]["9"]["share"] < t["42"]["9"]["envelope"]["p90"]


# ---------------------------------------------------------------------------------------------------- refusal

E189_RESULT_SHA256 = "199434be60c7844b6a0a7b1c6f6ad81e29cdbedbe016d957fe29f0ffe0c8ebb8"  # committed unedited at 4a70cdf0 (D-345)


def test_the_real_checkout_holds_the_one_result_and_refuses_any_rerun(monkeypatch):
    """Post-score invariant (D-345; replaces the pre-score check that no unlock, marker or result existed): E-189 was scored
    once; the result is the committed one, byte for byte; the unlock and the start marker are committed and unmodified;
    and the scorer refuses any rerun before any listing or download (both are made to fail the test if reached)."""
    monkeypatch.setenv("GLASSBOX_ARCHIVE", "1")  # score() turns the archive off; teardown restores the environment
    assert hashlib.sha256((ROOT / U.RESULT).read_bytes()).hexdigest() == E189_RESULT_SHA256
    committed = subprocess.run(["git", "-C", str(ROOT), "show", f"HEAD:{U.RESULT}"], capture_output=True, check=True).stdout
    assert hashlib.sha256(committed).hexdigest() == E189_RESULT_SHA256
    for rel in (U.RESULT, U.UNLOCK, U.STARTED):
        assert subprocess.run(["git", "-C", str(ROOT), "ls-files", "--error-unmatch", rel], capture_output=True).returncode == 0, f"{rel} is not committed"
        assert subprocess.run(["git", "-C", str(ROOT), "diff", "--quiet", "HEAD", "--", rel]).returncode == 0, f"{rel} differs from the commit"
    res = json.loads((ROOT / U.RESULT).read_text())
    assert res["experiment"] == "E-189" and res["mode"] == "score" and res["readings"]["primary"] == "inconsistent"
    assert res["start_marker"]["sha256"] == hashlib.sha256((ROOT / U.STARTED).read_bytes()).hexdigest()
    from pipeline import g1_data, http
    monkeypatch.setattr(g1_data, "listing", lambda *a, **k: pytest.fail("listing fetched after the score"))
    monkeypatch.setattr(http, "download", lambda *a, **k: pytest.fail("download after the score"))
    with pytest.raises(SystemExit, match="refused"):
        S.score(ROOT, "score", None)
    assert hashlib.sha256((ROOT / U.RESULT).read_bytes()).hexdigest() == E189_RESULT_SHA256


def test_registration_is_a_draft_until_g_e_and_g_f_are_filled():
    """R20 scope: a draft is never scored. The draft carries pending G-E readings (D-336 build) and G-F's commit."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("prereg_lint", ROOT / "tools/prereg_lint.py")
    lint = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lint)
    g = REG["guards"]
    if REG["status"].upper().startswith("DRAFT"):
        assert lint.scope(U.REGISTRATION, REG) == "draft"
        probs = lint.lint_record(REG)
        assert all(p.startswith(("G-E", "G-F")) for p in probs), probs
    else:
        assert lint.lint_record(REG) == []
    assert g["G-C"]["primary_arm"] == "d336" and g["G-C"]["fallback_arm"] == "freeze3"
    assert {a["id"] for a in g["G-B"]["arms"]} == set(REG["arms"])


def _root(tmp_path: Path) -> Path:
    """A copy of the files the E-189 checks read (no seal or locked file)."""
    r = tmp_path / "repo"
    for rel in [*U.CODE_MANIFEST, U.REGISTRATION, F.forecast_path("freeze3"), F.forecast_path("d336"), F.LEDGER]:
        (r / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, r / rel)
    return r


def test_e189_checks_on_top_of_the_shared_unlock(tmp_path, monkeypatch):
    r = _root(tmp_path)
    monkeypatch.setattr(U, "unlock_problems", lambda *a, **k: [])  # the shared helper has its own tests (D-338)
    rec = U.expected_fields(r, "dry_run") | {"decision": "D-337", "scoring_commit": "0" * 40}
    (r / U.UNLOCK).write_text(json.dumps(rec))
    assert U.unlock_problem(r, "dry_run") is None
    assert "mode" in U.unlock_problem(r, "score")  # a dry-run unlock never scores
    (r / F.forecast_path("d336")).write_text("{}\n")
    assert "SHA-256 differs" in U.unlock_problem(r, "dry_run")
    rec["arms"]["d336"] = U.sha(r / F.forecast_path("d336"))
    (r / U.UNLOCK).write_text(json.dumps(rec))
    assert "not frozen" in U.unlock_problem(r, "dry_run")
    real = U.expected_fields(r, "score") | {"decision": "D-337", "scoring_commit": "0" * 40}
    (r / U.UNLOCK).write_text(json.dumps(real))
    assert "dry run" in U.unlock_problem(r, "score")


# ------------------------------------------------------------------------------------------------------ metrics

def test_latest_month():
    c = {"co2603y.txt": "", "co2606y.txt": "", "co2609y.txt": ""}
    s = {"st2606y.txt": "", "st2607y.txt": "", "st2609y.txt": "", "st2610y.txt": ""}
    assert S.latest_month(c, s) == 9
    assert S.latest_month({}, s) is None


def test_wis_is_zero_for_a_point_mass_and_grows_with_error():
    q = [10.0] * 19
    assert S.wis_log(10.0, q) == pytest.approx(0)
    assert S.wis_log(30.0, q) > S.wis_log(12.0, q) > 0


def test_band_reading():
    band = tuple(REG["pass_bar"]["band"])
    assert band == (0.7, 0.9)
    assert S.band_reading(0.8, 0.75, 0.85, band) == "consistent"
    assert S.band_reading(0.6, 0.55, 0.65, band) == "inconsistent"
    assert S.band_reading(0.68, 0.62, 0.74, band) == "inconclusive"


def _synthetic(n_states=20, per=40, seed=3, width=1.0):
    rng = random.Random(seed)
    fc = {a: {"counties": {}, "states": {}} for a in ("freeze3", "d336")}
    obs = {"county": {}, "state": {}}
    shares = {"shares": {}}
    for i in range(n_states):
        s = f"{i + 1:02d}"
        shares["shares"][s] = {"9": {"share": 0.75, "share_2022_2024": 0.74, "envelope": {"p10": 0.7, "p25": 0.72, "p75": 0.78, "p90": 0.8}}}
        tot = 0
        for j in range(per):
            g = f"{s}{j:03d}"
            m = float(rng.randint(5, 500))
            z = ([-1.645, -1.2816, -1.0364, -0.8416, -0.6745, -0.5244, -0.3853, -0.2533, -0.1257, 0, 0.1257, 0.2533, 0.3853, 0.5244, 0.6745, 0.8416, 1.0364, 1.2816, 1.645])
            for a, w in (("freeze3", 0.5), ("d336", 0.5 * width)):
                fc[a]["counties"][g] = {"type": ["rural", "suburban", "urban"][j % 3], "t5": m * 5,
                                        "2026": {k: math.expm1(math.log1p(m) + w * zz) for k, zz in zip(S.QK, z)}}
            y = int(round(0.75 * math.expm1(math.log1p(m) + rng.gauss(0, 0.5))))
            obs["county"][g] = {"units": y, "rep_units": y}
            tot += y
        for a in fc:
            fc[a]["states"][s] = {"2026": {k: float(sum(fc[a]["counties"][f"{s}{j:03d}"]["2026"][k] for j in range(per))) for k in S.QK}}
        obs["state"][s] = {"units": tot, "rep_units": tot}
    return fc, shares, obs


def test_evaluate_on_synthetic_data_reads_consistent():
    fc, shares, obs = _synthetic()
    res = S.evaluate(REG, fc, shares, obs, 9, draws=200)
    c = res["county"]["arms"]["d336"]
    assert 0.7 < c["coverage80"] < 0.9 and res["rows"]["county"] == 800 and res["rows"]["county_states"] == 20
    assert res["readings"]["protocol_v2_result"] == "INSUFFICIENT EVIDENCE"
    assert res["readings"]["primary"] == "consistent" and res["readings"]["production"].startswith("D-336 ranges stay")
    assert set(res["groups"]) == {"county_type", "census_region", "size_band"}
    assert res["sensitivity"]["median_check_max_relative_p50_difference"] == pytest.approx(0, abs=1e-9)


def test_evaluate_reads_inconsistent_and_falls_back_to_freeze3_ranges():
    fc, shares, obs = _synthetic(width=0.25)  # D-336 ranges far too narrow
    res = S.evaluate(REG, fc, shares, obs, 9, draws=200)
    assert res["readings"]["primary"] == "inconsistent"
    assert "freeze-3 ranges" in res["readings"]["production"]


def test_evaluate_is_insufficient_below_the_minimum_counts():
    fc, shares, obs = _synthetic(n_states=5, per=10)
    res = S.evaluate(REG, fc, shares, obs, 9, draws=50)
    assert res["readings"]["primary"] == "INSUFFICIENT EVIDENCE"
    assert res["readings"]["production"].startswith("no change")


def test_zero_parsed_county_rows_read_insufficient_evidence():
    """Reviewer finding R1 (amendment 2): an outcome file that parses to no county row is INSUFFICIENT EVIDENCE, not a crash."""
    fc, shares, obs = _synthetic(n_states=5, per=10)
    res = S.evaluate(REG, fc, shares, {**obs, "county": {}, "state": {}}, 9, draws=50)
    assert res["rows"]["county"] == 0 and res["readings"]["primary"] == "INSUFFICIENT EVIDENCE"
    assert res["readings"]["production"].startswith("no change")
    assert res["per_phase"]["unaddressed_flags"] == []


# ---------------------------------------------------------------------------------------------------- dry run

def test_dry_run_record_passed_on_a_commit_of_this_history():
    p = ROOT / U.DRY_RUN
    if not p.exists():
        pytest.skip("no dry-run record yet (make e189-dry-run)")
    d = json.loads(p.read_text())
    assert d["result"] == "pass" and all(s["ok"] for s in d["steps"])
    # HEAD, or MERGE_HEAD while a merge is staged but not yet committed (tools run the suite before the merge commit)
    tips = ["HEAD"] + (["MERGE_HEAD"] if subprocess.run(["git", "-C", str(ROOT), "rev-parse", "-q", "--verify", "MERGE_HEAD"],
                                                     capture_output=True).returncode == 0 else [])
    assert any(subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", d["commit"], t]).returncode == 0 for t in tips)
    names = " ".join(s["step"] for s in d["steps"])
    for need in ("tracks origin/phase3/cross-validation", "gitleaks", "marker commit and push", "second run is refused", "never unlocks a real score"):
        assert need in names


def test_gitleaks_exception_is_narrow(tmp_path):
    """A SHA-256 keyed by a path is allowed only in the E-188 and E-189 manifests; any other finding there is still found."""
    exe = shutil.which("gitleaks")
    if not exe:
        pytest.skip("gitleaks not installed")
    hexval = hashlib.sha256(b"e189").hexdigest()
    key = "zq8RkT2v" + "Xw9LpN4s" + "Yb7HcM1d" + "Fg6JeA3u"  # a made-up key, split so this file is not itself a finding
    body = json.dumps({"code_manifest": {"pipeline/source_access.py": hexval}, "api_key": key}, indent=1)
    manifests = ("validation/accuracy/e189_scoring_unlock.json", "validation/accuracy/e189_scoring_started.json",
                 "validation/accuracy/e189/dry_run.json", "validation/accuracy/e189_result.json",
                 "validation/accuracy/e188_scoring_unlock.json")
    for rel in (*manifests, "validation/accuracy/other.json"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(body)
    shutil.copyfile(ROOT / ".gitleaks.toml", tmp_path / ".gitleaks.toml")
    rep = tmp_path.parent / f"{tmp_path.name}-report.json"
    subprocess.run([exe, "dir", ".", "--config", ".gitleaks.toml", "--no-banner", "--report-format", "json", "--report-path", str(rep),
                    "--exit-code", "0"], cwd=tmp_path, capture_output=True, check=True)
    found: dict[str, set] = {}
    for f in json.loads(rep.read_text()):
        found.setdefault(f["File"].removeprefix("./"), set()).add(f["Secret"])
    assert found["validation/accuracy/other.json"] == {hexval, key}
    for rel in manifests:
        assert found.get(rel) == {key}, rel


# ------------------------------------------------------------------------------------------------- amendment 1

def _closure(starts: list[str]) -> set[str]:
    """pipeline modules imported, at any depth and inside functions, from the start files (static, from the source)."""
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
    clo = _closure(["pipeline/e189_score.py", "pipeline/e189_unlock.py"])
    missing = sorted(clo - set(U.CODE_MANIFEST))
    assert not missing, f"modules the scorer imports but CODE_MANIFEST omits: {missing}"
    settings = set()
    for f in clo:
        settings |= set(re.findall(r"pipeline/[A-Za-z0-9_]+\.ya?ml", (ROOT / f).read_text()))
    assert settings <= set(U.CODE_MANIFEST), sorted(settings - set(U.CODE_MANIFEST))
    assert not any(("seal" in m and m != "pipeline/sealed.py") or "locked" in m or "reserve" in m for m in U.CODE_MANIFEST)


def test_scorer_turns_the_release_archive_off(monkeypatch):
    from pipeline import release_archive
    monkeypatch.setenv("GLASSBOX_ARCHIVE", "1")  # recorded, so teardown restores the environment archive_off() changes
    monkeypatch.setenv("GLASSBOX_ARCHIVE_DIR", "/nonexistent")
    monkeypatch.setenv("GLASSBOX_ARCHIVE_MANIFEST", "/nonexistent/m.json")  # archive would be on under pytest
    assert release_archive.enabled()
    assert S.archive_off()["release_archive"].startswith("off")
    assert not release_archive.enabled()
    assert "GLASSBOX_ARCHIVE=0" in (ROOT / "Makefile").read_text().split("e189-score:")[1].split("\n")[1]


def test_real_run_never_reads_a_fixture(tmp_path):
    with pytest.raises(SystemExit, match="never reads a fixture"):
        S.score(ROOT, "score", tmp_path)


def test_unlock_checks_arms_against_the_registration(tmp_path, monkeypatch):
    r = _root(tmp_path)
    monkeypatch.setattr(U, "unlock_problems", lambda *a, **k: [])
    rec = U.expected_fields(r, "dry_run") | {"decision": "D-337", "scoring_commit": "0" * 40}
    (r / U.UNLOCK).write_text(json.dumps(rec))
    assert U.unlock_problem(r, "dry_run") is None
    d = json.loads((r / F.forecast_path("freeze3")).read_text()) | {"arm": "d336"}  # another file, frozen in the ledger
    (r / F.forecast_path("d336")).write_text(json.dumps(d, sort_keys=True) + "\n")
    F.append_ledger("d336", r)
    rec["arms"]["d336"] = U.sha(r / F.forecast_path("d336"))
    (r / U.UNLOCK).write_text(json.dumps(rec))
    assert "arms_spec.d336.sha256" in (U.unlock_problem(r, "dry_run") or "")


def test_listing_parse_and_stub(tmp_path):
    from pipeline import g1_data
    body = b'<tr><td><a href="co2609y.txt">co2609y.txt</a></td><td align="right">2026-10-28 08:00  </td></tr>'
    assert g1_data.parse_listing(body) == {"co2609y.txt": "2026-10-28 08:00"}
    assert g1_data.parse_listing(b"<html>Request Rejected</html>") == {}


def test_amendment_1_is_machinery_only():
    am_path = ROOT / "validation/registrations/e189_registration_amendment_1.json"
    am = json.loads(am_path.read_text())
    assert am["pass_bar_unchanged"] is True and am["no_2026_value_read"] is True and am["decision"] == "D-343"
    # the nested copy is the registration as amendment 1 left it (byte for byte as serialised)
    copy = (json.dumps(am["registration_v2"], indent=1, ensure_ascii=False) + "\n").encode()
    assert hashlib.sha256(copy).hexdigest() == am["registration_sha256_after"]
    assert am["guards"] == am["registration_v2"]["guards"]
    e = next(x for x in json.loads((ROOT / "validation/experiments.json").read_text())["experiments"] if x["id"] == "E-189")
    assert e["amendment_before_score"]["amendment_1"]["sha256"] == hashlib.sha256(am_path.read_bytes()).hexdigest()
    for k in ("pass_bar", "arms", "arms_spec", "metrics", "ytd_conversion", "test_set", "exclusions", "gate"):
        assert am["registration_v2"][k] == REG[k], k
    assert {"file": "validation/registrations/e189_registration_amendment_1.json"}.items() <= REG["amendments"][0].items()
    assert REG["pass_bar"]["band"] == [0.7, 0.9] and REG["pass_bar"]["no_worse_points"] == 3


def test_amendment_2_is_machinery_only_and_current():
    am_path = ROOT / "validation/registrations/e189_registration_amendment_2.json"
    am = json.loads(am_path.read_text())
    a1 = json.loads((ROOT / "validation/registrations/e189_registration_amendment_1.json").read_text())
    assert am["pass_bar_unchanged"] is True and am["no_2026_value_read"] is True and am["decision"] == "D-344"
    assert am["registration_sha256_before"] == a1["registration_sha256_after"]
    assert am["registration_v2"] == REG and am["guards"] == REG["guards"]
    assert hashlib.sha256((ROOT / U.REGISTRATION).read_bytes()).hexdigest() == am["registration_sha256_after"]
    e = next(x for x in json.loads((ROOT / "validation/experiments.json").read_text())["experiments"] if x["id"] == "E-189")
    assert e["registration_sha256"] == am["registration_sha256_after"]
    assert e["amendment_before_score"]["amendment_2"]["sha256"] == hashlib.sha256(am_path.read_bytes()).hexdigest()
    for k in ("pass_bar", "arms", "arms_spec", "metrics", "ytd_conversion", "test_set", "exclusions", "gate"):
        assert a1["registration_v2"][k] == REG[k], k
    assert [x["amendment"] for x in REG["amendments"]] == [1, 2]
    assert "never rescored" in REG["scoring"]["result_push_rule_amendment_2"]


def test_ledger_replaces_rows_name_a_kept_row():
    # D-450: the E-200 records rebuilt on model version 6 name the first records' rows, which stay in the ledger
    rows = [json.loads(x) for x in (ROOT / "validation/forecast_ledger.jsonl").read_text().splitlines() if x.strip()]
    keys = {(r["run_id"], r["sha256"]) for r in rows}
    new = [r for r in rows if r["run_id"].startswith("e200-e200v6_")]
    assert len(new) == 2 and all((r["replaces"]["run_id"], r["replaces"]["sha256"]) in keys for r in new)
    assert all(r["model_code_sha256"] == "73d2bd9083e0c185" for r in new)
