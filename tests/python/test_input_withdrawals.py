"""D-444 input withdrawals: the registration exists before any run applies it, applies only when it says so (or a
measurement run asks), and accounts for every source the release-archive replay still finds refused."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REG = json.loads((ROOT / "validation/d444/input_withdrawals.json").read_text())
ARCHIVE = json.loads((ROOT / "validation/provenance_access_replay_archive.json").read_text())


def test_withdrawals_apply_only_when_registered_as_applied_or_measured(monkeypatch):
    from pipeline import withdrawn_inputs as W
    monkeypatch.delenv("GLASSBOX_D444_APPLY", raising=False)
    assert W.withdrawn_tables() == (set() if not REG["applied"] else {w["table"] for w in REG["withdrawn"] if "feeds" not in w})
    monkeypatch.setenv("GLASSBOX_D444_APPLY", "1")
    assert W.withdrawn_tables() == {"flood_insurance_county", "hazard_flood_county", "laus_county_annual", "ppi_residential_inputs_annual"}  # D-447: rail_stops re-sourced (resolved_by_ruling)


def test_every_withdrawal_states_its_replacement_and_what_moves():
    for w in REG["withdrawn"]:
        assert w["refused"] and w["replacement"] and w["figures_that_move"], w["table"]
        assert "channels_checked" in w or "feeds" in w, w["table"]


def test_every_source_still_refused_in_the_archive_replay_is_accounted_for():
    """A source with a refused URL in a release-archive shard is withdrawn, awaiting a ruling (not_resolved_here) or
    a law corpus source (no published figure reads it)."""
    law = {x["id"] for x in json.loads((ROOT / "pipeline/law/sources.json").read_text())["sources"]}
    named = ({w["source"] for w in REG["withdrawn"]} | {x["source"] for x in REG["not_resolved_here"] if "source" in x}
             | {x["source"] for x in REG.get("resolved_by_ruling", [])})
    left = sorted({r["id"] for r in ARCHIVE["refused"] if r["verdict"] == "refused"} - named - law)
    assert left == []
