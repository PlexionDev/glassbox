"""Published headline figures before and after an approved model version change (D-452).

What:   With `freeze_regenerate --version-change`, the two checks that compare remade runs with the earlier model's
        published files are skipped (they fail by construction after a model change). This replaces them: it reads every
        published run extract as it was before the regeneration (the moved-aside copy) and as remade, and lists each
        headline figure (P10, P50 and P90 of every five-year total: the current-law path, every scenario's and lever
        block's increment) old next to new, with the change and a reason. Reasons come from hand-written rules
        (validation/version_change/<name>_reasons.json: state, figure pattern, reason, each tied to a merged decision);
        the first rule that matches a moved figure gives its reason. Any moved figure with no reason fails the run, and
        so does a figure present on one side only. Writes validation/version_change/<name>_comparison.json.
Why:    A skipped check must be replaced, not dropped (coordinator, 2026-12-03): every published figure that moves under
        the new model is listed and explained before the merge.
Usage:  uv run --frozen python -m pipeline.version_change_comparison --name v6 [--before outputs/freeze_regenerate/previous/docs/generated/runs]
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "validation" / "version_change"
QS = ("p10", "p50", "p90")


def headline_figures(doc: dict) -> dict[str, int]:
    """Every published five-year headline in one run extract, as 'figure|quantile' -> value."""
    out: dict[str, int] = {}

    def add(name: str, r: dict | None) -> None:
        if isinstance(r, dict) and all(isinstance(r.get(q), (int, float)) for q in QS):
            for q in QS:
                out[f"{name}|{q}"] = r[q]

    add("current_law", (doc.get("baseline") or {}).get("five_year_total"))
    for s in doc.get("scenarios") or []:
        if isinstance(s, dict) and s.get("scenario"):
            add(s["scenario"], (s.get("increment_vs_baseline") or {}).get("five_year_total"))
    for k, v in doc.items():
        if k.endswith("_scenario") and isinstance(v, dict):
            add(k, (v.get("increment_vs_baseline") or {}).get("five_year_total"))
    return out


def reason_for(rules: list[dict], state: str, figure: str) -> str:
    for r in rules:
        if r["state"] in ("*", state) and re.fullmatch(r["figure"], figure):
            return r["reason"]
    return ""


def compare(before: Path, after: Path, rules: list[dict], decision: str = "D-452") -> dict:
    rows, problems = [], []
    names = sorted({p.name for p in before.glob("*.json")} | {p.name for p in after.glob("*.json")})
    for n in names:
        b, a = before / n, after / n
        if not (b.exists() and a.exists()):
            problems.append(f"{n}: published on one side only ({'before' if b.exists() else 'after'})")
            continue
        fb, fa = headline_figures(json.loads(b.read_text())), headline_figures(json.loads(a.read_text()))
        if not fb and not fa:
            continue
        state = n.removesuffix(".json")
        for k in sorted(set(fb) | set(fa)):
            old, new = fb.get(k), fa.get(k)
            row = {"file": f"docs/generated/runs/{n}", "figure": k, "old": old, "new": new,
                   "change": (new - old) if old is not None and new is not None else None}
            if old != new:
                row["reason"] = reason_for(rules, state, k) if old is not None and new is not None else ""
                if not row["reason"]:
                    problems.append(f"{n} {k}: {old} -> {new} has no reason")
            rows.append(row)
    moved = [r for r in rows if r["old"] != r["new"]]
    return {"decision": decision, "what": "every published headline figure (five-year P10, P50, P90) before and after the model version change, with the reason for each move",
            "figures": len(rows), "moved": len(moved), "unchanged": len(rows) - len(moved), "problems": problems, "rows": moved,
            "unchanged_figures": [f"{r['file']}#{r['figure']}" for r in rows if r["old"] == r["new"]]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--before", default="outputs/freeze_regenerate/previous/docs/generated/runs")
    ap.add_argument("--after", default="docs/generated/runs")
    a = ap.parse_args(argv)
    reasons = json.loads((OUT_DIR / f"{a.name}_reasons.json").read_text())
    # D-486: the comparison names the reasons file's own decision (v6's is D-452)
    res = compare(ROOT / a.before, ROOT / a.after, reasons["rules"], reasons.get("decision", "D-452"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{a.name}_comparison.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    print(f"{res['figures']} published headline figures, {res['moved']} moved, {len(res['problems'])} problem(s)")
    if res["problems"]:
        for p in res["problems"][:30]:
            print("  " + p)
        raise SystemExit("version change comparison: a moved figure has no reason (or a file is on one side only)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
