"""Page data for the forecast log (D-538): app/public/bundles/forecast_log.json from validation/forecast_scores.jsonl.

What:   The latest line of each item in the append-only scores log (a "scored" line follows the "waiting" line of the
        same item; nothing is rewritten), grouped by state and by published version, newest version first. Figures
        are copied as stored; the page rounds them for display. Montana never appears (the scores log never holds it).
Usage:  uv run --frozen python -m pipeline.forecast_log_page   (part of make forecast-scores)
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from pipeline import forecast_scores as fs
from pipeline.run_ids import canonical

ROOT = Path(__file__).resolve().parent.parent
OUT = "app/public/bundles/forecast_log.json"
NAMES = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado", "CT": "Connecticut",
         "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
         "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
         "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "NE": "Nebraska",
         "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
         "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island",
         "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont",
         "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming"}
ITEM_KEYS = ("pointer", "quantity", "year", "years", "forecast_q", "due", "status", "actual", "actual_source", "scored_at",
             "inside_80", "wis_log", "benchmark_q", "benchmark_wis_log")


def build(root: Path = ROOT) -> dict:
    rows = fs.read_jsonl(root / fs.SCORES)
    latest: dict = {}
    for r in rows:
        latest[fs.key(r)] = r
    versions: dict = defaultdict(dict)
    order: dict = {}
    for i, r in enumerate(rows):
        order.setdefault((r["state"], r["run_id"], r["terms_sha256"]), i)
    for r in latest.values():
        # the version is registered by its committed file (file_sha256); the page names the run that file copies (one
        # run ID per figure, pipeline/run_ids.py)
        v = versions[r["state"]].setdefault((r["run_id"], r["terms_sha256"]), {"run_id": canonical(r["run_id"]), "file_sha256": r["terms_sha256"],
                                                                                   "fixed": r["fixed"], "items": []})
        v["items"].append({k: r[k] for k in ITEM_KEYS})
    states = []
    for st in sorted(versions, key=lambda s: NAMES.get(s, s)):
        vs = sorted(versions[st].items(), key=lambda kv: (kv[1]["fixed"] or "", order[(st, *kv[0])]), reverse=True)
        vs = [v for _, v in vs]
        for v in vs:
            v["items"].sort(key=lambda it: (it["year"] is not None, it["year"] or 0))
        states.append({"abbr": st, "name": NAMES.get(st, st), "versions": vs})
    items = list(latest.values())
    scored = [r for r in items if r["status"] == "scored"]
    due = sorted({r["due"] for r in items if r["status"] == "waiting"})
    # The recorded terms keep their own wording (validation, append-only); the page shows the range in the house wording.
    rule = next((r["rule"] for r in items), "").replace(
        "inside the 80% range (P10 to P90)", "inside the range, P10 to P90, that holds the outcome in four of every five of the model's simulated futures")
    return {
        "schema_version": "1", "decision": "D-538",
        "source": fs.SCORES, "terms": fs.TERMS, "ledger": fs.LEDGER, "command": "make forecast-scores",
        "rule": rule, "counts": fs.COUNTS,
        "summary": {"items": len(items), "scored": len(scored), "waiting": len(items) - len(scored),
                    "inside": sum(1 for r in scored if r["inside_80"]), "outside": sum(1 for r in scored if r["inside_80"] is False),
                    "next_due": due[0] if due else None, "states": sum(1 for s in states if s["abbr"] != "DC")},
        "held_back": "Montana is not listed: its figures are kept back for a later test of the model.",
        "not_here": ("Two county-level forecasts for 2027 from an earlier accuracy check are scored by that check's own "
                     "registered procedure (pipeline/e189_score.py), not by this log."),
        "states": states,
    }


def main() -> int:
    out = build()
    p = ROOT / OUT
    p.write_text(json.dumps(out, indent=1, sort_keys=False) + "\n")
    print(f"{OUT}: {out['summary']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
