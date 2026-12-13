"""σ-shape panel extract for the D-226 disclosure (E-167).

What:   Copies the sensitivity panel's sigma_shape blocks for Pennsylvania live (outputs/golden/live/run_42.json, written by
        `make golden`) into validation/experiments/e167/sigma_shape_panel.json, with the panel's lowest and highest change,
        so limit 43 and the D-226 record can anchor them (R14).
Why:    The full golden output is not committed; the anchored figures need a committed source that follows a regeneration.
Usage:  uv run --frozen python tools/sigma_shape_panel.py  (after `make golden`)
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "outputs/golden/live/run_42.json"  # Pennsylvania only; no masked state is read
# D-488: the panel after σ's draws were centred on the fitted value; the D-226 record keeps the earlier file
# (validation/experiments/e167/sigma_shape_panel.json), which its decision row anchors.
OUT = ROOT / "validation/experiments/e167/sigma_shape_panel_d488.json"


def main() -> None:
    run = json.loads(SRC.read_text())
    assert run["state_fips"] == "42", "this extract reads Pennsylvania only"
    rows = [{"scenario": k, **{f: v["sigma_shape"][f] for f in ("p50_production", "p50_e166_lognormal", "change_pct")}}
            for k, v in run["sensitivity"]["scenarios"].items() if "sigma_shape" in v]
    changes = [r["change_pct"] for r in rows]
    out = {"experiment": "E-167", "decision": "D-226; remade under D-488", "state_fips": "42", "mode": "live", "run_id": run["run_id"],
           "method": next(v["sigma_shape"]["method"] for v in run["sensitivity"]["scenarios"].values() if "sigma_shape" in v),
           "rows": rows, "min_change_pct": min(changes), "max_change_pct": max(changes)}
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(rows)} rows")


if __name__ == "__main__":
    main()
