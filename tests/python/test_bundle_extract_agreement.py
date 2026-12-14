"""The figures a reader sees in the app agree with the published run extracts (coordinator's ruling, 2026-12-12).

The canonical shipped record is the published extract docs/generated/runs/<name>.json (read by name only). The app's
answers bundle comes from the app's own typical-economy runs, so run IDs differ by design, but each headline's P10, P50
and P90 must agree after the shared rounding rule for whole homes ("int": round to a whole number). Covers current law,
HB 2186, SB 1346, HB 2185 and HB 2155 (no extract of its own: the parking scenario in pa.json, as the app labels it).
A disagreement is listed with both figures; it is never rounded away."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
Q = ("p10", "p50", "p90")


def _extract(name: str) -> dict:
    return json.loads((ROOT / f"docs/generated/runs/{name}.json").read_text())  # by name; never mt.json


def _scenario(ex: dict, name: str) -> dict:
    hits = [s for s in ex["scenarios"] if s.get("scenario") == name]
    assert len(hits) == 1, f"{name}: {len(hits)} scenarios in the extract"
    return hits[0]["increment_vs_baseline"]["five_year_total"]


def _int(x: float) -> int:  # the shared rule for whole homes (display rule "int")
    return int(round(x))


def pairs() -> list[tuple[str, dict, dict]]:
    app = json.loads((ROOT / "app/public/bundles/pa/answers.json").read_text())
    ch = {c["id"]: c["conditions"]["typical"] for c in app["choices"]}
    pa, hb2186, sb1346, hb2185 = (_extract(n) for n in ("pa", "pa_hb2186", "pa_sb1346", "pa_hb2185"))
    return [
        ("current law", ch["hb2186"]["baseline_five_year"], pa["baseline"]["five_year_total"]),
        ("HB 2186", ch["hb2186"]["five_year"], hb2186["adu_all_types_scenario"]["increment_vs_baseline"]["five_year_total"]),
        ("SB 1346", ch["sb1346"]["five_year"], sb1346["adu_all_types_scenario"]["increment_vs_baseline"]["five_year_total"]),
        ("HB 2185", ch["hb2185"]["five_year"], _scenario(hb2185, "missing_middle_benchmark")),
        ("HB 2155", ch["hb2155"]["five_year"], _scenario(pa, "parking_benchmark")),
    ]


def test_app_headlines_agree_with_the_extracts():
    bad = [f"{who} {q}: app {_int(a[q])}, extract {_int(e[q])}" for who, a, e in pairs() for q in Q if _int(a[q]) != _int(e[q])]
    assert not bad, "app figures differ from the published extracts:\n" + "\n".join(bad)


def test_every_bill_baseline_is_the_same_current_law():
    app = json.loads((ROOT / "app/public/bundles/pa/answers.json").read_text())
    bases = {tuple(_int(c["conditions"]["typical"]["baseline_five_year"][q]) for q in Q) for c in app["choices"] if c["kind"] == "bill"}
    assert len(bases) == 1, bases
