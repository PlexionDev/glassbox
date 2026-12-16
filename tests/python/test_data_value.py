"""D-538: what better data would buy. The committed page data agrees with the published bundles; the reading is the
existing sensitivity step's, unchanged; the catalogue's inputs are labelled and costed as estimates."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from pipeline import data_value as dv
from pipeline import forecast_log_page as flp

ROOT = Path(__file__).resolve().parents[2]
COMMITTED = json.loads((ROOT / dv.OUT).read_text())


def _answers(abbr: str) -> dict:
    return json.loads((ROOT / f"app/public/bundles/{abbr.lower()}/answers.json").read_text())


def test_kansas_leads_and_every_working_state_is_covered():
    abbrs = [s["abbr"] for s in COMMITTED["states"]]
    assert abbrs[0] == "KS"
    assert set(abbrs) == {a for a in dv.ORDER if (ROOT / f"app/public/bundles/{a.lower()}/answers.json").exists()}


def test_committed_page_matches_the_published_runs_and_figures():
    """Each source run is the one its answers bundle records (same SHA-256), and each range today is the figure the
    app shows for that choice: rebuild with make data-value after the runs change."""
    for s in COMMITTED["sources"]:
        r = _answers(s["state"])["runs"][s["run"]]
        assert (s["run_id"], s["sha256"]) == (r["run_id"], r["run_json_sha256"]), f"{s['state']} {s['run']}: stale; run make data-value"
    for st in COMMITTED["states"]:
        choices = {c["id"]: c for c in _answers(st["abbr"])["choices"]}
        assert st["rows"], st["abbr"]
        for r in st["rows"]:
            c = choices[r["choice"]]
            want = {k: c["conditions"]["typical"]["five_year"][k] for k in ("p10", "p50", "p90")}
            assert r["range"] == want, f"{st['abbr']} {r['choice']}: range differs from the bundle; run make data-value"
            assert r["label"] == c["label"] and r["read_first"] == (c.get("read_first") or c.get("headline_caution"))


def test_narrowed_ranges_sit_inside_todays_and_keep_the_middle():
    for st in COMMITTED["states"]:
        for r in st["rows"]:
            b = r["best"]
            if not b:
                continue
            q = r["range"]
            assert q["p10"] - 1 <= b["range"]["p10"] <= b["range"]["p50"] <= b["range"]["p90"] <= q["p90"] + 1
            assert b["range"]["p50"] == q["p50"] and 0 <= b["narrowing"] < 1
            assert abs(b["narrowing"] - (1 - math.sqrt(1 - b["share"]))) < 1e-3
            # the best measurable input is the one with the largest share among the measurable ones
            assert all(o["share"] <= b["share"] for o in r["others"])


def test_bills_carry_their_status_and_scenarios_their_labels():
    pa = next(s for s in COMMITTED["states"] if s["abbr"] == "PA")
    for r in pa["rows"]:
        if r["kind"] == "bill":
            assert r["status"] == dv.DEAD
        if r["choice"] in ("hb2186", "sb1346"):
            assert r["read_first"].startswith("Likely high")
    for st in COMMITTED["states"]:
        for r in st["rows"]:
            if r["choice"] == "parking":
                assert "no past reform to test against" in r["read_first"].lower()
            if r["choice"] == "tod":
                assert "the one direct US study found no effect" in r["read_first"]
            if r["choice"] == "fees":
                assert "fails its check against published studies" in r["read_first"]


def test_catalogue_inputs_are_named_collected_and_costed_as_estimates():
    cat = dv.load_yaml(dv.CATALOGUE)
    assert "our own rough estimate" in cat["cost_note"] and "None is an agency figure" in cat["cost_note"]
    for st, ag in cat["agencies"].items():
        assert set(ag) == set(cat["roles"]), st
    for pid, m in cat["inputs"].items():
        assert m["name"]
        if m["measurable_now"]:
            assert m["collector"] in cat["roles"] and m["cost"].startswith("$") and m["measure"] and m["borrowed"], pid


def test_after_law_inputs_are_never_offered_as_a_dataset():
    cat = dv.load_yaml(dv.CATALOGUE)
    later = {k for k, m in cat["inputs"].items() if not m["measurable_now"]}
    for st in COMMITTED["states"]:
        for r in st["rows"]:
            assert not r["best"] or r["best"]["id"] not in later
            assert all(x["id"] in later for x in r["after_law"])


def test_entry_reading_on_synthetic_shares():
    cat = dv.load_yaml(dv.CATALOGUE)
    choice = {"id": "adu", "kind": "reform", "label": "ADU benchmark", "read_first": "Likely high: test.",
              "conditions": {"typical": {"five_year": {"p10": 100, "p50": 500, "p90": 1500}}}}
    shares = [{"id": "adu_ramp_years", "share": 0.5}, {"id": "parking_cost_per_space", "share": 0.36}, {"id": "not_catalogued", "share": 0.9}]
    e = dv.entry_for(choice, "KS", "Kansas", shares, 0.1, cat, None)
    assert e["best"]["id"] == "parking_cost_per_space"  # the after-law input is larger but cannot be measured now
    assert e["best"]["range"] == {"p10": 180, "p50": 500, "p90": 1300} and e["best"]["narrowing"] == pytest.approx(0.2)
    assert e["after_law"][0]["id"] == "adu_ramp_years"
    assert e["best"]["collector"] == "Kansas Housing Resources Corporation"
    assert "from 100 to 1,500 to about 180 to 1,300, about 20% narrower" in e["sentence"]


def test_rounding_and_quantiles():
    assert [dv.round_shown(x) for x in (42, 324, 2085, 14107, 138620)] == [42, 320, 2100, 14100, 139000]
    assert dv.pct_words(0.01) == "under 5%" and dv.pct_words(0.23) == "about 25%"
    tri = {"type": "triangular", "min": 0.0, "mode": 1.0, "max": 2.0}
    assert dv.quantile(tri, 0.5) == pytest.approx(1.0)
    assert dv.quantile({"type": "uniform", "min": 1.0, "max": 2.0}, 0.3) == pytest.approx(1.3)
    tp = {"type": "two_piece_uniform", "min": 5000, "median": 10000, "max": 52000}
    assert dv.quantile(tp, 0.25) == pytest.approx(7500) and dv.quantile(tp, 0.75) == pytest.approx(31000)


def test_kansas_check_record_names_the_published_run():
    p = ROOT / dv.CHECK
    if not p.exists():
        pytest.skip("the Kansas check has not been run on this tree (make data-value-check)")
    chk = json.loads(p.read_text())
    ks = next(s for s in COMMITTED["sources"] if s["state"] == "KS" and s["run"] == "current")
    assert chk["published_run"]["sha256"] == ks["sha256"], "the Kansas check is for another run: run make data-value-check"
    assert COMMITTED.get("kansas_check") == chk["summary"]
    for r in chk["rows"]:
        assert len(r["pinned_widths"]) == len(dv.CHECK_QUANTILES)


def test_committed_forecast_log_page_is_the_builders_output():
    assert json.loads((ROOT / flp.OUT).read_text()) == json.loads(json.dumps(flp.build(ROOT))), "run make forecast-scores"


def test_reforms_keep_the_configured_order_never_a_ranking():
    """Each state's rows follow its answers bundle's configured choice order, never a sort by figure or by narrowing,
    and transit-oriented density is never first (its median can sit above the ADU median, so any sort could lead with
    it). The build loops over the configured choices; only the inputs inside one reform are ordered by their share."""
    for st in COMMITTED["states"]:
        configured = [c["id"] for c in _answers(st["abbr"])["choices"]]
        shown = [r["choice"] for r in st["rows"]]
        assert shown == [c for c in configured if c in shown], st["abbr"]
        assert shown and shown[0] != "tod", st["abbr"]
    src = (ROOT / "pipeline/data_value.py").read_text()
    assert "rows.sort" not in src and "sorted(rows" not in src and "states.sort" not in src
