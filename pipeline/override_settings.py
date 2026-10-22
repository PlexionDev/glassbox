"""D-252 (Paul, 2026-10-21): retrocasts run on production settings only.

What:   (1) refuse(run, what): a run whose settings are not "production" (cli/override-settings.ts stamps reproduce.settings of any run
        made with --override-settings "override settings, not production"; a run file without the field predates D-252 and
        is refused too) can never be pre-registered, scored, published or recorded as a validation result.
        (2) labels: the scored tuning retrocasts ran with refit overlays that replaced or added settings before this
        rule. Their verdicts stand; each is labelled, with the settings named, in
        validation/retrocasts/override_settings_labels.json and in its calibration-card entry (`settings`). Labels only:
        no score or verdict changes (make eval-recompute recomputes them unchanged).
Usage:  uv run --frozen python -m pipeline.override_settings labels   # rewrite the labels (overlays of scored cases only)
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
LABEL = "override settings, not production"
LABELS = ROOT / "validation/retrocasts/override_settings_labels.json"
CARD = ROOT / "validation/calibration_card.json"


def refuse(run: dict, what: str) -> None:
    s = (run.get("reproduce") or {}).get("settings") or {}
    if s.get("status") != "production":
        raise SystemExit(f"{what}: this run's settings are {s.get('status') or 'not recorded (made before D-252)'!r}; "
                         f"only a production-settings run may be {what} (D-252)")


def production_ids() -> set[str]:
    ids: set[str] = set()
    for f in ROOT.glob("assumptions/*.yaml"):  # the files cli/run.ts loads (top level)
        d = yaml.safe_load(f.read_text())
        if isinstance(d, dict):
            ids |= {p["id"] for p in d.get("parameters") or []}
    return ids


def case_overrides(case_id: str, prod: set[str]) -> dict:
    o = yaml.safe_load((ROOT / f"validation/retrocasts/{case_id}/overlay.yaml").read_text())
    ids = [q["id"] for q in o.get("parameters") or []]
    return {"replaced": sorted(i for i in ids if i in prod), "added": sorted(i for i in ids if i not in prod)}


CLASSES = ROOT / "validation/overlay_field_classes.json"
SCORED_BEFORE_D252 = set(json.loads(LABELS.read_text())["cases"]) if LABELS.exists() else set()  # labelled override (D-252)
SMOKE = {"smoke_pittsburgh_2016"}  # harness check only: never pre-registered or scored


def overlay_files(case_id: str) -> list[Path]:
    """Every refit overlay file in a case folder (overlay.yaml and any other file --overlay could name)."""
    out = []
    for f in sorted((ROOT / f"validation/retrocasts/{case_id}").glob("*.yaml")):
        d = yaml.safe_load(f.read_text())
        if isinstance(d, dict) and str(d.get("version", "")).startswith("retrocast-refit"):
            out.append(f)
    return out


def overlay_classes(case_id: str, path: Path | None = None) -> dict[str, list[str]]:
    """D-253: each field of a case's overlay as fact, setting or pending (ambiguous, for Paul). A fact must be listed as
    one, not pending for the case, and read as a rule value, fixed (as cli/override-settings.ts and cli/run.ts)."""
    c = json.loads(CLASSES.read_text())
    pending = set(c["ambiguous_pending_paul"])
    o = yaml.safe_load((path or ROOT / f"validation/retrocasts/{case_id}/overlay.yaml").read_text()) or {}
    out: dict[str, list[str]] = {"fact": [], "setting": [], "pending": []}
    for q in o.get("parameters") or []:
        i = q["id"]
        if i in pending or f"{i}@{case_id}" in pending:
            out["pending"].append(i)
        elif i in c["facts"] and q.get("evidence") == "rule" and (q.get("distribution") or {}).get("type") == "fixed":
            out["fact"].append(i)
        else:
            out["setting"].append(i)
    return out


def overlay_pending_marked(path: Path) -> bool:
    st = str((yaml.safe_load(path.read_text()) or {}).get("status", ""))
    return st.startswith("pending") and "D-253" in st


def labels() -> None:
    card = json.loads(CARD.read_text())
    prod = production_ids()
    out = {"decision": "D-252", "label": LABEL,
           "what": "The scored tuning retrocasts ran with refit overlays that replaced production settings or added settings production does not have. Their verdicts stand; labels only. From D-252 every new retrocast runs on production settings.",
           "cases": {}}
    for r in card["retrocasts"]:  # scored cases only (the card lists no sealed case)
        ov = case_overrides(r["case"], prod)
        out["cases"][r["case"]] = {"label": LABEL, **ov, "verdict": "stands (labels only)"}
        r["settings"] = f"{LABEL} (D-252): replaced {', '.join(ov['replaced']) or 'none'}; added {', '.join(ov['added']) or 'none'}"
    LABELS.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    CARD.write_text(json.dumps(card, indent=1, ensure_ascii=False) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["labels"])
    ap.parse_args()
    labels()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
