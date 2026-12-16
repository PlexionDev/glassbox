"""The committed quantiles of every published run and the measured offline route (tools/repro_quantiles.py,
tools/offline_record.py; replication review, findings 2 and 3; decision record "offline reproduce route").

Reads committed files only; no network, no full run file. When the published runs are remade, `make repro-quantiles`
(with the full runs under outputs/) and `make offline-record` must be run again, or these tests fail.
"""

import json
from pathlib import Path

from tools import offline_record as O
from tools import repro_quantiles as Q

ROOT = Path(__file__).resolve().parents[2]


def test_every_published_run_has_quantiles_that_agree_with_its_extract():
    assert Q.verify() == []


def _quantile_files() -> list[Path]:
    """The published runs' quantile files, by label (never a listing of the folder: a held-back state's file is sealed)."""
    return [Q.OUT / f"{r['label']}.json" for r in Q.published()]


def test_quantile_files_stay_compact():
    # Each file stands in for a full run of about 13 MB; a compact file is a few percent of that. The cap is per file
    # (and per file on average), so adding states does not trip it (statesb merge: 45 states, 109 files).
    files = _quantile_files()
    total = sum(f.stat().st_size for f in files)
    assert all(f.stat().st_size < 250_000 for f in files), "a quantile file is meant to replace a 13 MB full run, not copy it"
    assert total < 80_000 * len(files), f"{total:,} bytes over {len(files)} files: the quantile files are meant to stay compact"


def test_published_runs_come_from_the_config_and_leave_out_held_back_states(monkeypatch):
    """D-536 follow-up: verify, build and check read files by the configuration's names only (working states, the bill
    runs, the app run records); no held-back state's file is opened and neither folder is listed."""
    from tools import published_names as N
    cfg = json.loads((ROOT / "app/bundles.config.json").read_text())
    held = {s["abbr"].lower() for s in cfg["held_back"]}
    working = [s["abbr"].lower() for s in cfg["states"] if s["abbr"].lower() not in held]
    assert held and N.held_back_abbrs() == held and N.working_states() == working
    assert N.published_run_stems() == working + list(N.BILL_RUNS)
    assert all(N.held_back(f"{a}.json") and N.held_back(f"{a}_lenses.json") for a in held) and not N.held_back("pa.json")

    def no_listing(self, *a, **k):
        raise AssertionError(f"{self}: a folder was listed")
    monkeypatch.setattr(Path, "glob", no_listing)
    monkeypatch.setattr(Path, "iterdir", no_listing)
    opened: list[str] = []
    real = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: (opened.append(self.name), real(self, *a, **k))[1])
    runs = Q.published()
    labels = {r["label"] for r in runs}
    assert set(working) <= labels and not labels & held
    assert Q.verify() == []
    seen = list(opened)  # a copy: held_back() reads the config through the patched read_text, which appends to opened
    assert not any(N.held_back(n) for n in seen), "a held-back state's file was opened"
    src = (ROOT / "tools/repro_quantiles.py").read_text() + (ROOT / "tools/offline_record.py").read_text()
    assert "RUNS.glob" not in src and "OUT.glob" not in src


def test_house_district_12_range_under_hb2186_is_committed():
    figs = Q.ungroup(Q.load("app-pa-hb2186")["figures"])
    hits = [q for p, q in figs.items() if "/district_increments/lower/" in p and "adu_all_types" in p and p.endswith("homes_added_five_year")]
    assert hits and all({"p10", "p50", "p90"} <= set(q) for q in hits)


def test_the_offline_record_covers_every_offline_state_run_and_states_its_reason():
    rec = json.loads(O.RECORD.read_text())
    want = {r["label"] for r in O.offline_runs()}
    assert {r["label"] for r in rec["runs"]} | {r["label"] for r in rec["offline_state_runs_needing_live_tables"]} == want
    assert all(r["needs"] for r in rec["offline_state_runs_needing_live_tables"])
    for r in rec["runs"]:
        assert r["offline_command"].startswith(Q.OFFLINE_PREFIX) and "data-live" not in r["offline_command"]
        assert r["current_law_identical"], f"{r['label']}: the offline route must give the published current-law figures"
        assert "current_law_note" not in r, r["label"]  # no explained exception: current law is identical or the check fails
        assert r["largest_statewide_reform_p50_difference"] <= 0.035, r["label"]  # the README states the measured margin
        assert len(r["offline_figures_sha256"]) == 64
        assert Q.load(r["label"])["run"]["run_id"] == r["published_run_id"]
    assert "reference" in rec["reason"] and "percentile" in rec["reason"]
    assert set(rec["runs_without_offline_route"]).isdisjoint(want)


def test_offline_check_passes_the_published_figures_and_refuses_an_unmeasured_change(tmp_path, capsys):
    rec = json.loads(O.RECORD.read_text())
    run = rec["runs"][0]
    figs = Q.ungroup(Q.load(run["label"])["figures"])
    doc = _doc_from(figs)
    assert Q.figures(doc) == figs  # the helper rebuilds exactly the committed figures
    f = tmp_path / "run.json"
    f.write_text(json.dumps(doc))
    assert Q.check(f, run["label"], 0.0, offline=True) == 0  # the published figures themselves: identical
    assert "result: identical" in capsys.readouterr().out
    reform = next(p for p in figs if not Q.current_law(p) and "p50" in figs[p])
    figs[reform] = {**figs[reform], "p50": figs[reform]["p50"] + 1}
    f.write_text(json.dumps(_doc_from(figs)))
    assert Q.check(f, run["label"], 0.0, offline=True) == 1  # neither the published nor the measured offline result
    out = capsys.readouterr().out
    assert "current law" in out and "does NOT equal the measured offline result" in out


def _doc_from(figs: dict) -> dict:
    """A run-shaped document holding exactly these figures at their pointers."""
    doc: dict = {}
    for ptr, q in figs.items():
        node = doc
        parts = ptr.split("/")[1:]
        for i, p in enumerate(parts):
            key = int(p) if p.isdigit() else p
            last = i == len(parts) - 1
            nxt = parts[i + 1] if not last else None
            if isinstance(node, list):
                while len(node) <= key:
                    node.append({})
                if last:
                    node[key] = dict(q)
                else:
                    if not node[key]:
                        node[key] = [] if nxt.isdigit() else {}
                    node = node[key]
            else:
                if last:
                    node[key] = dict(q)
                else:
                    node = node.setdefault(key, [] if nxt.isdigit() else {})
    return doc


def test_every_benchmark_has_a_stated_tolerance_that_covers_its_measured_difference():
    rec = json.loads(O.RECORD.read_text())
    tol = {(t["benchmark"], t["state"]): t for t in rec["tolerances"]}
    assert {s for _, s in tol} == set(O.OFFLINE_STATES.values())
    for t in tol.values():
        assert abs(t["measured_difference"]) <= t["tolerance"] + 1e-12
        assert (t["tolerance"] == 0) == (t["measured_difference"] == 0)
    for st in O.OFFLINE_STATES.values():
        assert tol[("Current law (baseline)", st)]["tolerance"] == 0
    readme = (ROOT / "README.md").read_text()
    for t in tol.values():
        assert f"| {t['benchmark']} | {t['state']} | {t['published_p50']:,} | {t['offline_p50']:,} |" in readme, t


def test_current_law_parking_and_fees_reproduce_exactly_offline_in_both_states():
    """New Hampshire's current law carries two ledger laws whose inputs the extracts hold (Florida anchor rows, every risk
    index county, every insurance ZIP), so its current law, parking and fee benchmarks reproduce exactly, as Pennsylvania's do."""
    rec = json.loads(O.RECORD.read_text())
    tol = {(t["benchmark"], t["state"]): t for t in rec["tolerances"]}
    for st in O.OFFLINE_STATES.values():
        for b in ("Current law (baseline)", "Parking requirements", "Development fees"):
            assert tol[(b, st)]["measured_difference"] == 0 and tol[(b, st)]["tolerance"] == 0, (b, st)
    assert {r["label"] for r in rec["runs"]} >= {"nh", "app-nh-current", "pa_levers"}
