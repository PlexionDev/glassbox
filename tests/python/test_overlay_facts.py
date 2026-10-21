"""D-253 (Paul, 2026-10-21): "facts allowed, settings blocked". Overlays may set case facts only; every model setting
comes from production. Field names and classes only: no overlay value, outcome or sealed note is read here."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from pipeline import override_settings as ov

ROOT = Path(__file__).resolve().parents[2]
CLASSES = json.loads(ov.CLASSES.read_text())
FRESH = [c["id"] for c in json.loads((ROOT / "validation/retrocasts/fresh_cases.json").read_text())["cases"]]


def case_folders() -> list[str]:
    return sorted(p.parent.name for p in (ROOT / "validation/retrocasts").glob("*/overlay.yaml"))


def test_no_overlay_sets_a_model_setting():
    """Fresh cases and every future retrocast: an overlay field that is not a case fact fails. The six cases scored before
    D-252 (labelled 'override settings, not production') and the smoke case (never scored) are the only exceptions."""
    bad = {c: ov.overlay_classes(c)["setting"] for c in case_folders() if c not in ov.SCORED_BEFORE_D252 | ov.SMOKE}
    bad = {c: s for c, s in bad.items() if s}
    assert not bad, f"overlays set model settings (D-253): {bad}"


def test_fresh_overlays_pass_as_classified_with_pending_fields_marked():
    expected_pending = {"raleigh_missing_middle_2021": ["place_sf_only_share"],
                        "grand_rapids_housing_now_2018": ["parking_spaces_required_per_unit", "place_sf_only_share"]}
    for c in FRESH:
        k = ov.overlay_classes(c)
        assert k["setting"] == [], (c, k)
        assert sorted(k["pending"]) == sorted(expected_pending[c]), (c, k)
        status = str((yaml.safe_load((ROOT / f"validation/retrocasts/{c}/overlay.yaml").read_text()) or {}).get("status", ""))
        if k["pending"]:
            assert status.startswith("pending") and "D-253" in status, f"{c}: pending fields need the overlay marked pending (blocks pre-registration)"


def test_every_overlay_field_is_classified_in_the_field_table():
    doc = (ROOT / "docs/FRESH-CASE-OVERLAY-FIELDS.md").read_text()
    for c in FRESH:
        for i in sum(ov.overlay_classes(c).values(), []):
            assert f"`{i}`" in doc, (c, i)
    for i in CLASSES["settings"]:
        assert i not in CLASSES["facts"]


def test_fresh_cases_never_take_the_override_flag():
    src = (ROOT / "cli/override-settings.ts").read_text()
    assert "never allowed for a fresh case" in src and "fresh: !!caseId && freshIds.includes(caseId)" in (ROOT / "cli/run.ts").read_text()
