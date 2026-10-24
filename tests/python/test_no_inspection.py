"""D-157 no-inspection rule: report generators never emit numbers for Washington, North Carolina, Michigan or Montana.

Each test seeds outputs with sentinel values (distinctive numbers) for a masked state and checks that the sentinels
never appear in what the tool stores or prints; a control state shows the seeding works.
Assertions on committed files compare booleans only, so a failing test never prints a masked state's values.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from pipeline import all_states, no_inspection, scorecard

ROOT = Path(__file__).resolve().parents[2]
SENTINEL = -917253.5
FIXTURE = ROOT / "tests/fixtures/no_inspection_fixture.json"  # D-284: the live rule is lifted; the machinery is tested on this


def _fixture(monkeypatch):
    monkeypatch.setenv(no_inspection.RULE_ENV, str(FIXTURE))
SENT = ("917253", "917,253")


def _leaks(text: str) -> list[str]:
    return [s for s in SENT if s in text]


def _run(p10: float) -> dict:
    rng = {"p10": p10, "p50": 10.0, "p90": 20.0}
    return {"baseline": {"five_year_total": rng}, "scenarios": [{"scenario": "adu_benchmark", "increment_vs_baseline": {"five_year_total": rng}}],
            "napkin_check": {"ok": False, "ratio_to_recent_pace": 917253.25}}


def test_the_live_rule_is_lifted_and_the_seals_stay(monkeypatch):
    """D-284: no state is masked; the lift names the four states and keeps the Spokane and Montana seals."""
    rule = json.loads((ROOT / "validation/no_inspection.json").read_text())
    assert rule["decision"] == "D-157" and rule["states"] == [] and rule["lifted"]["decision"] == "D-284"
    assert {s["fips"]: s["abbr"] for s in rule["lifted"]["states_lifted"]} == {"53": "WA", "37": "NC", "26": "MI", "30": "MT"}
    assert no_inspection.masked_fips() == frozenset() and not no_inspection.is_masked("53063")
    fresh = json.loads((ROOT / "validation/retrocasts/fresh_cases.json").read_text())
    seals = {x["case_id"]: x for x in fresh["sealed_places"]}
    assert seals["spokane_boca_2022"]["geoid"] == "5367000"
    assert seals["montana_sb323_duplexes_2023"]["state"] == seals["montana_sb528_adu_2023"]["state"] == "30"
    assert "validation/no_inspection.json" in (ROOT / "cli/no-inspection.ts").read_text()


def test_one_list_shared_with_typescript_on_the_fixture(monkeypatch):
    _fixture(monkeypatch)
    assert no_inspection.masked_fips() == frozenset({"53", "37", "26", "30"})
    assert no_inspection.is_masked("53063") and not no_inspection.is_masked("42003")
    assert "GLASSBOX_NO_INSPECTION_FILE" in (ROOT / "cli/no-inspection.ts").read_text()


def test_all_states_health_rows_are_pass_fail_only(monkeypatch):
    _fixture(monkeypatch)
    probs = all_states.problems(_run(SENTINEL))
    assert _leaks(json.dumps(probs)), "control: raw problems quote the sentinel"
    for st in ("53", "37", "26", "30"):
        row = all_states.public(st, {"ok": False, "seconds": 1.0, "problems": probs})
        assert row["ok"] is False and row["problems"] == [no_inspection.MASKED_PROBLEM]
        assert not _leaks(json.dumps(row))
        crashed = all_states.public(st, {"ok": False, "seconds": 1.0, "problems": [f"run failed: value {SENTINEL}"]})
        assert not _leaks(json.dumps(crashed))
        assert all_states.public(st, {"ok": True, "seconds": 1.0, "problems": []})["problems"] == []
    assert _leaks(json.dumps(all_states.public("42", {"ok": False, "seconds": 1.0, "problems": probs})))


def test_committed_health_file_is_masked():
    doc = json.loads((ROOT / "validation/all_states_health.json").read_text())
    for st in no_inspection.masked_fips():
        ok = doc["states"][st]["problems"] in ([], [no_inspection.MASKED_PROBLEM])
        assert ok, f"all_states_health {st}: problems not masked"


def test_scorecard_masks_health_problems(monkeypatch):
    _fixture(monkeypatch)
    health = {"passed": 49, "total": 51, "states": {
        "53": {"ok": False, "seconds": 1.0, "problems": [f"negative baseline p10 {SENTINEL}"]},
        "42": {"ok": False, "seconds": 1.0, "problems": ["negative baseline p10 -5"]}}}
    real = scorecard._load
    monkeypatch.setattr(scorecard, "_load", lambda p: health if Path(p).name == "all_states_health.json" else real(p))
    card = scorecard.build()
    text = json.dumps(card) + scorecard.render(card, None)
    assert not _leaks(text)
    assert "negative baseline p10 -5" in text  # control: other states keep their detail


def _write_runs(d: Path, value: float) -> None:
    d.mkdir(parents=True)
    for st in ("53", "42"):
        (d / f"run_{st}.json").write_text(json.dumps({"run_id": "x", "baseline": {"five_year_total": {"p50": value if st == "53" else 1.0}}, "extra": value}))


def test_golden_diff_tools_never_print_masked_values(tmp_path, monkeypatch):
    _fixture(monkeypatch)  # the subprocesses inherit it
    before, after = tmp_path / "before", tmp_path / "after"
    _write_runs(before, 1.0)
    _write_runs(after, -SENTINEL)
    p = subprocess.run([sys.executable, "tools/golden_field_diff.py", str(before), str(after)], cwd=ROOT, capture_output=True, text=True)
    assert not _leaks(p.stdout + p.stderr)
    assert "run_53.json" in p.stdout and "field list not shown" in p.stdout
    out = tmp_path / "e100.json"
    subprocess.run([sys.executable, "-m", "pipeline.e100_golden_diff", "--before", str(before), "--after", str(after), "--out", str(out)],
                   cwd=ROOT, check=True, capture_output=True, text=True)
    doc = json.loads(out.read_text())
    assert not _leaks(json.dumps(doc["states"]["run_53"]))
    assert all(str(x["after"]).startswith(no_inspection.MASK_PREFIX) for x in doc["states"]["run_53"]["other"])
    assert _leaks(json.dumps(doc["states"]["run_42"]))  # control: other states keep values


def test_golden_stored_summaries_are_masked_while_the_rule_holds():
    for mode in ("live", "fixtures"):
        for f in sorted((ROOT / "validation/golden" / mode).glob("run_*.json")):
            g = json.loads(f.read_text())
            if no_inspection.is_masked(g["state_fips"]):
                # booleans only, so a failure never prints the file's values (pytest shows compared operands)
                marked = str(g.get("summary_masked", "")).startswith("D-157")
                hashed = all(isinstance(v, str) and v.startswith(no_inspection.MASK_PREFIX) for v in g["summary"].values())
                del g
                assert marked, f"{mode}/{f.name}: no D-157 format marker"
                assert hashed, f"{mode}/{f.name}: summary holds values"
    status = json.loads((ROOT / "validation/golden/status_live.json").read_text())
    for st, r in status["states"].items():
        if no_inspection.is_masked(st):
            ok = all(v == "changed (masked, D-157)" for v in (r.get("changed") or {}).values())
            assert ok, f"status_live {st}: changed fields hold values"


def test_other_report_generators_read_no_masked_production_runs():
    # Humming reads committed validation outputs only (no production run, no golden file); the scorecard and the
    # external benchmark panel read Pennsylvania and New Hampshire runs only and assert it.
    hum = (ROOT / "pipeline/humming.py").read_text()
    assert "outputs/" not in hum.split('"""', 2)[2] and "golden/" not in hum
    assert not any(no_inspection.is_masked(s) for s in scorecard.STATES)
    from pipeline import external_benchmarks
    assert not any(no_inspection.is_masked(Path(v).stem.removeprefix("run_")) for v in external_benchmarks.RUNS.values())


def test_committed_records_attach_no_number_to_a_masked_state():
    # tools/no_inspection_scan.py: every masked-state-plus-number hit in the records is a listed non-production use.
    # D-284: once the rule is lifted nothing is masked and the scan says so (its matcher stays tested below).
    from tools import no_inspection_scan as scan
    if not no_inspection.masked_fips():
        assert scan.main() == 0
        return
    allowed = set(json.loads(scan.ALLOWED_FILE.read_text())["allowed"])
    unlisted = [h for h in scan.hits() if h not in allowed]  # signatures are digit-masked: no value can print
    assert not unlisted, f"{len(unlisted)} unlisted masked-state number(s); run tools/no_inspection_scan.py"


def test_scan_catches_new_production_values():
    from tools import no_inspection_scan as scan
    allowed = set(json.loads(scan.ALLOWED_FILE.read_text())["allowed"])
    for text in ("golden live baseline p50: WA 917,253 -> 917,260", "Washington 917,253 (−9.3%)", "North Carolina: 917253",
                 "Michigan +12.5%", "\"MT\": 917253", "917,253 in Washington", "Washington's median 917,253", "(WA) rose 9.3%",
                 "WA ADU median 917", "Washington: p50 917,253", "Montana — 917,253", "FL, OH, TX, WA within 5%"):
        sig = scan._text_hits("validation/experiments.json", text)
        assert sig and not (set(sig) & allowed) and not any(_leaks(s) for s in sig)


def test_redaction_map_holds_hashes_not_values():
    doc = json.loads((ROOT / "validation/no_inspection_redactions.json").read_text())
    assert doc["decision"] == "D-157" and doc["total"] == sum(doc["counts"].values())
    for r in doc["redactions"]:
        assert set(r) == {"hash", "state_fips", "file", "location", "source_commit"}
        assert r["hash"].startswith(no_inspection.MASK_PREFIX) and len(r["hash"]) == len(no_inspection.MASK_PREFIX) + 16
        ok = r["hash"] in (ROOT / r["file"]).read_text()  # boolean only: a failure must not print the file
        assert ok, f"hash missing in {r['file']}"


def test_scan_json_walk_catches_masked_keys_and_value_strings():
    from tools import no_inspection_scan as scan
    seeded = {"states": {"53": {"p50": 917253, "counties": 39}, "WA_2025": "917,253 -> 917,260", "run_37": {"before": "917253"},
              "42": {"p50": 1}, "run_26": {"by_block": {"baseline": 4}, "fields_moved": 12}, "26163": {"x": 917253.5}}}
    sig = scan.json_hits("validation/experiments/e999/result.json", seeded)
    assert not any(_leaks(s) for s in sig)
    wanted = {"states/##/p##", "states/WA_####", "states/run_##/before", "states/#####/x"}
    got = {s.split("value at ", 1)[1] for s in sig}
    assert wanted <= got and not any(g.endswith(("counties", "fields_moved", "baseline")) for g in got)
