"""New Hampshire fiscal inputs staged for the regeneration (D-404; pipeline/fiscal_nh_staging.py): the per-pupil and
effective-rate rules on synthetic inputs, then the committed file: every town has both inputs with its label, the
county fallbacks say why, the state sites' refusal is the recorded reason, and no budget figure is present."""

import json
from pathlib import Path

import pytest

from pipeline import fiscal_nh_staging as S

ROOT = Path(__file__).resolve().parents[2]
STAGED = ROOT / "validation/fiscal/staged_inputs_33.json"


def test_per_pupil_unified_and_elementary_secondary_by_grade_span():
    dpp = {"33001": {"per_pupil": 20000}, "33002": {"per_pupil": 10000}, "33003": {"per_pupil": 23000}}
    blocks = [
        {"town": "A", "under18": 10, "hu": 5, "unified": "33001", "elementary": None, "secondary": None},
        {"town": "B", "under18": 13, "hu": 5, "unified": None, "elementary": "33002", "secondary": "33003"},
        {"town": "C", "under18": 0, "hu": 4, "unified": "33001", "elementary": None, "secondary": None},
        {"town": "C", "under18": 0, "hu": 4, "unified": "33002", "elementary": None, "secondary": None},
    ]
    t = S.town_per_pupil(blocks, dpp)
    assert t["A"]["value"] == 20000 and t["A"]["label"] == "measured at the district level"
    assert t["B"]["value"] == round((10000 * 9 + 23000 * 4) / 13)
    assert t["C"]["value"] == 15000 and "housing units" in t["C"]["basis"]


def test_effective_rate_uses_the_county_where_the_town_is_unusable(monkeypatch):
    cells = {"b25103": {"3300100001": (3000.0, 400.0), "3300100002": (3000.0, 4000.0), "33001": (4000.0, 100.0)},
             "b25077": {"3300100001": (300000.0, 10000.0), "3300100002": (300000.0, 10000.0), "33001": (200000.0, 5000.0)}}
    monkeypatch.setattr(S, "acs_cells", lambda table, col: cells[table])
    r = S.town_tax_rates({"3300100001": "One", "3300100002": "Two"})
    assert r["3300100001"] == {"value": 0.01, "label": "estimated", "why": S.RATE_WHY, "from": "town"}
    assert r["3300100002"]["value"] == 0.02 and r["3300100002"]["from"] == "county" and "margin of error" in r["3300100002"]["county_because"]
    assert S.RATE_WHY == "effective rate from median taxes paid over median home value, not the statutory rate"


@pytest.mark.skipif(not STAGED.exists(), reason="staged inputs not built")
def test_committed_staged_inputs():
    d = json.loads(STAGED.read_text())
    assert "robots.txt answers HTTP 403" in d["why_not_state_sources"] and "no manual download" in d["why_not_state_sources"]
    assert len(d["towns"]) == 260
    for t, x in d["towns"].items():
        pp, rt = x["per_pupil_current_spending"], x["effective_property_tax_rate"]
        assert pp["label"] in ("measured at the district level", "county value") and 5000 < pp["value"] < 80000, t
        assert rt["label"] in ("estimated", "estimated (county value)") and rt["why"] == S.RATE_WHY and 0 < rt["value"] < 0.05, t
        assert (rt["from"] == "county") == ("county_because" in rt), t
        if pp["label"] == "measured at the district level":
            assert abs(sum(pp["districts"].values()) - 1) < 1e-3, t
    # staged inputs only: no budget figure (revenue, costs or net) is computed before the regenerated run exists
    text = STAGED.read_text()
    for k in ("annual_revenue", "annual_costs", "annual_net", "one_time_five_year"):
        assert k not in text
