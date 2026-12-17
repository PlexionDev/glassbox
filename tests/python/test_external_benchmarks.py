"""External benchmark panel (W3, D-108): every demo-state headline has a benchmark row or an explicit
'no comparable published projection' row, and the panel is internally consistent."""

import json
from pathlib import Path

import pytest

from pipeline.external_benchmarks import BEGIN, BEGIN_S, END, END_S, INHERITS_LOW_BIAS, _golden_key, render_searched, render_table

ROOT = Path(__file__).resolve().parents[2]
PANEL = json.loads((ROOT / "validation/external_benchmarks.json").read_text())
ROWS = PANEL["rows"]
DEMO_STATES = ("42", "33")


def _headlines(state: str) -> set[str]:
    """Headlines in the run output: baseline, net homes and each scenario increment (golden run summary keys)."""
    summary = json.loads((ROOT / f"validation/golden/live/run_{state}.json").read_text())["summary"]
    keys = {k.removesuffix("_five_year_p50") for k in summary if k.endswith("_five_year_p50")}
    assert "baseline_p50" in summary and "net_homes_p50" in summary
    return keys | {"baseline", "net_homes"}


@pytest.mark.parametrize("state", DEMO_STATES)
def test_every_demo_state_headline_has_a_row(state):
    covered = {r["headline"] for r in ROWS if r["state"] == state and r["bill"] is None}
    missing = _headlines(state) - covered
    assert not missing, f"state {state}: headlines without a benchmark row: {sorted(missing)}"


def test_every_pennsylvania_bill_has_a_row():
    bills = {}
    for f in (ROOT / "bills/definitions").glob("*.json"):
        d = json.loads(f.read_text())
        if d.get("bill") and d.get("overlay", {}).get("state_fips") == "42":
            bills[d["bill"]] = d["overlay"]["scenario"]
    assert len(bills) >= 4
    rows = {r["bill"]: r for r in ROWS if r["bill"]}
    for bill, scenario in bills.items():
        assert bill in rows, f"{bill} has no benchmark row"
        assert rows[bill]["headline"] == scenario


def test_each_row_compares_or_says_what_was_searched():
    for r in ROWS:
        g = r["glassbox"]
        assert g["p10"] <= g["p50"] <= g["p90"] and g["run_id"] and g["command"].startswith("make setup")
        if r["no_comparable_published_projection"]:
            assert r["searched"] and r["gap_explanation"], r["id"]
        else:
            assert r["comparisons"], r["id"]
        for c in r["comparisons"]:
            assert c["source"] in PANEL["sources"] and c["gap_explanation"] and c["published_definition"], r["id"]
            assert c["gap_kind"] in {"agreement", "definition", "horizon", "method", "disagreement"}
            if c["comparable_five_year"] is None:
                assert c["ratio_glassbox_p50_to_published"] is None and c["comparability"] == "side_by_side"
            else:
                assert c["conversion_to_2027_2031"] and c["comparability"] == "converted"
                assert abs(c["ratio_glassbox_p50_to_published"] - g["p50"] / c["comparable_five_year"]) < 1e-3, r["id"]


def test_low_bias_note_on_rows_that_inherit_it():
    for r in ROWS:
        inherits = r["headline"] in INHERITS_LOW_BIAS
        assert bool(r["limit_23"]) == inherits, r["id"]


def test_sources_are_cited_with_terms_and_short_quotes():
    for sid, s in PANEL["sources"].items():
        for k in ("publisher", "title", "date", "url", "citation_terms", "quote"):
            assert s.get(k), f"{sid}: {k}"
        assert s["url"].startswith("https://")
        assert len(s["quote"].split()) < 15, f"{sid}: quote must be under 15 words"


def test_doc_table_matches_the_json_and_is_linked():
    md = (ROOT / "docs/EXTERNAL-BENCHMARKS.md").read_text()
    table = md[md.index(BEGIN) + len(BEGIN):md.index(END)].strip()
    assert table == render_table(PANEL)
    assert md[md.index(BEGIN_S) + len(BEGIN_S):md.index(END_S)].strip() == render_searched(PANEL)
    assert "docs/EXTERNAL-BENCHMARKS.md" in (ROOT / "docs/MODEL_AND_ASSUMPTIONS.md").read_text()


def test_figures_match_the_production_runs_when_present():
    """Where the runs that built the panel are in outputs/, their figures must match (skipped on a clean checkout)."""
    runs = {}
    for f in [ROOT / "outputs/run_42.json", ROOT / "outputs/run_33.json",
              ROOT / "outputs/bill_sb1346/run_42.json", ROOT / "outputs/bill_hb2185/run_42.json",
              ROOT / "outputs/bill_hb2185_statewide/run_42.json"]:
        if f.exists():
            d = json.loads(f.read_text())
            runs[d["run_id"]] = d
    checked = 0
    for r in ROWS:
        run = runs.get(r["glassbox"]["run_id"])
        if run is None:
            continue
        if r["headline"] == "baseline":
            want = run["baseline"]["five_year_total"]
        elif r["headline"] == "net_homes":
            want = run["value_gap"]["net_homes_five_year"]["total"]
        else:
            want = next(s for s in run["scenarios"] if s["scenario"] == r["headline"])["increment_vs_baseline"]["five_year_total"]
        assert {k: r["glassbox"][k] for k in ("p10", "p50", "p90")} == {k: want[k] for k in ("p10", "p50", "p90")}, r["id"]  # runs also carry quantiles (E-108)
        checked += 1
    if not checked:
        pytest.skip("production runs not in outputs/")


def test_panel_is_current_with_the_golden_runs():
    """Each row stores its headline's golden live P50 at build time; if the golden runs move, rebuild the panel."""
    for r in ROWS:
        summary = json.loads((ROOT / f"validation/golden/live/run_{r['state']}.json").read_text())["summary"]
        assert r["golden_live_p50_at_build"] == summary[_golden_key(r["headline"])], (
            f"{r['id']}: golden run moved since the panel was built; rerun pipeline.external_benchmarks")


def test_bill_rows_lead_with_their_published_extract():
    """Coordinator's ruling (D-532 follow-up): each ADU bill row leads with the figure the app shows, read from the bill's
    published extract with its run ID and command; the detached-only figure stays as a labelled like-for-like line with
    its own run ID and command; the statewide HB 2185 what-if says it has no published extract."""
    from pipeline.external_benchmarks import EXTRACT_HEADLINE, LIKE_FOR_LIKE_LABEL, WHAT_IF_LABEL
    by_bill = {r["bill"]: r for r in ROWS if r["bill"]}
    for bill, (name, path, _) in EXTRACT_HEADLINE.items():
        ex = json.loads((ROOT / f"docs/generated/runs/{name}.json").read_text())  # by name only
        node = ex
        for k in path:
            node = node[k]
        g = by_bill[bill]["glassbox"]
        assert {k: g[k] for k in ("p10", "p50", "p90")} == {k: node[k] for k in ("p10", "p50", "p90")}, bill
        # lane oneid: the row names the one canonical run of these figures (validation/run_ids.json), not the extract's copy ID
        from pipeline.run_ids import canonical, canonical_command
        assert g["run_id"] == canonical(ex["run_id"]), bill
        assert g["command"] == canonical_command(ex["run_id"], ex["reproduce"]["command"]), bill
        lfl = by_bill[bill]["like_for_like"]
        assert LIKE_FOR_LIKE_LABEL in lfl["label"] and lfl["run_id"] and lfl["command"].startswith("make setup"), bill
        assert lfl["p10"] <= lfl["p50"] <= lfl["p90"] and lfl["p50"] != g["p50"], bill
    statewide = next(r for r in ROWS if r["id"] == "PA-HB2185statewide")
    assert WHAT_IF_LABEL in statewide["glassbox"]["label"]
    md = (ROOT / "docs/EXTERNAL-BENCHMARKS.md").read_text()
    assert md.count(LIKE_FOR_LIKE_LABEL) == len(EXTRACT_HEADLINE)
