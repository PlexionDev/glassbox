"""Paul's ruling (2026-11-30, item 2): while the rail stop layer is withdrawn, a transit-oriented figure that is zero in
every draw is not shown: "Not available yet: rail stop data missing", with no number, no range and no 0, in the briefs,
the Policy Scenario Comparison, the public budgets and the funnel.

The committed runs still carry rail stops, so the briefs are rendered from the committed run files with the
Pennsylvania transit scenario replaced the way a rail-missing run publishes it (cli/run.ts todPublish).
No network; reads committed files only.
"""

import copy
import json
import re
from pathlib import Path

from pipeline import briefs, fiscal
from pipeline.withdrawn_inputs import RAIL_NOT_AVAILABLE

ROOT = Path(__file__).resolve().parents[2]
NA = "Not available yet: rail stop data missing"


def test_one_text_in_both_languages():
    assert RAIL_NOT_AVAILABLE == NA
    ts = (ROOT / "cli/withdrawn-inputs.ts").read_text()
    assert f'export const RAIL_NOT_AVAILABLE = "{NA}";' in ts
    assert not re.search(r"[–—]|\b[DER]-\d", NA)


def _na_run(doc: dict) -> dict:
    out = copy.deepcopy(doc)
    for i, s in enumerate(out["scenarios"]):
        if s["scenario"] == "tod_benchmark":
            out["scenarios"][i] = {**s, "not_available": NA, "limits": [NA + ". The national map of rail stops could not be read from an allowed source."],
                                   "increment_vs_baseline": {"by_year": None, "five_year_total": None},
                                   "counties": [{"geoid": c["geoid"], "name": c["name"], "five_year_total": None, "not_available": NA} for c in s.get("counties", [])],
                                   "station_area_homes": None, "sensitivity": [{"variant": v["variant"], "five_year_total_p50": None} for v in s.get("sensitivity", [])]}
    return out


def test_briefs_and_comparison_give_the_reason_and_no_transit_figure():
    pa = "docs/generated/runs/pa.json"

    def load(name, rel):
        d = json.loads((ROOT / rel).read_text())
        return _na_run(d) if rel == pa else d

    out, _ = briefs.render_all(load)
    tod = [k for k in out if "/pa-tod/" in k and k.endswith(".md")]
    assert tod, "the Pennsylvania transit brief is rendered"
    for k in tod:
        t = out[k]
        assert NA in t, k
        assert not re.search(r"Added homes[^\n]*\b0\b", t), k
        assert "80%" not in t.split("Limits")[0], f"{k}: no range before the limits"
    state = out[f"{briefs.GEN}/pa-current-law/full.md"]
    assert NA in state
    psc = out[briefs.PSC_MD]
    row = next(line for line in psc.splitlines() if line.startswith("|") and "Transit-oriented" in line)
    assert NA in row and not re.search(r"\|\s*0\s*\|", row), row


def test_fiscal_names_a_benchmark_with_no_figure_and_builds_no_budget_for_it(tmp_path):
    ext = tmp_path / fiscal.EXTRACTS
    ext.mkdir(parents=True)
    base = json.loads((ROOT / fiscal.EXTRACTS / "pa.json").read_text())
    (ext / "pa.json").write_text(json.dumps(_na_run(base)))
    assert fiscal.scenarios_not_available("42", tmp_path) == {"tod_benchmark": NA.replace("Not available yet: ", "Not available: ")}
    keys = [s["key"] for s in fiscal.scenario_specs("42", tmp_path, {})]
    assert "tod_benchmark" not in keys and "current_law" in keys


def test_funnel_marks_a_transit_area_with_no_station_area_while_rail_is_missing():
    src = (ROOT / "pipeline/funnel_geo.py").read_text()
    assert 'out["not_available"] = RAIL_NOT_AVAILABLE' in src and 'rail_missing("42")' in src
    schema = json.loads((ROOT / "app/schemas/funnel-geo-area.schema.json").read_text())
    assert schema["$defs"]["block"]["properties"]["not_available"]["type"] == "string"
