"""What better data would buy (D-538): for each working state and each reform or scenario on its page, which single
borrowed input, if it were measured in the state, would narrow the range the most, and by about how much.

What:   build  Reads each state's published app runs (outputs/app-runs/<abbr>-<run>/run_<fips>.json; the run's SHA-256
               must equal the one its committed answers bundle records) and, for each choice in the bundle, the existing
               sensitivity step's variance shares for that choice's panel: the squared correlation of each input with
               the statewide result across the run's own draws. Measuring an input removes, on a straight-line reading,
               its share of the spread, so the range narrows by the factor sqrt(1 - share): the low and high ends move
               toward the middle figure by that factor. Only inputs a dataset could measure before any law passes are
               candidates (pipeline/data_value_inputs.yaml says which, and who would collect each and a rough cost);
               inputs about how builders respond after a reform are reported as what no data collected now can settle.
               No model, setting or run changes; nothing is chosen from outcomes. Output: app/public/bundles/data_value.json.
        check  The Kansas check of that reading (the lead example): for the top input of each Kansas reform, the run is
               repeated with the input held at five points across its range (its 10th, 30th, 50th, 70th and 90th
               percentiles, pinned with the model's own --set) and the average width of the five ranges is set beside
               the width the reading gave. Output: validation/data_value/kansas_check.json. About 25 minutes.
Usage:  uv run --frozen python -m pipeline.data_value build    (make data-value)
        uv run --frozen python -m pipeline.data_value check    (make data-value-check)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CATALOGUE = "pipeline/data_value_inputs.yaml"
CONFIG = "app/bundles.config.json"
OUT = "app/public/bundles/data_value.json"
CHECK = "validation/data_value/kansas_check.json"
ORDER = ["KS", "OK", "IN", "NH", "PA"]  # thin-data states first (Kansas leads), then the full-data states
DEAD = "died at the end of the 2025 to 2026 session; analyzed as a proposal."
METHOD = ("For each input, the existing sensitivity step measures how much of the spread in the statewide result moves with "
          "it across the model's own simulated futures (the squared correlation). Measuring the input in the state removes "
          "that part, so the range narrows by the square root of what is left, around the same middle figure. A "
          "straight-line reading: where the real value lands moves the middle figure too, which this does not say.")
CHECK_QUANTILES = (0.1, 0.3, 0.5, 0.7, 0.9)


def load_yaml(rel: str, root: Path = ROOT) -> dict:
    return yaml.safe_load((root / rel).read_text())


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def narrowed(q: dict, share: float) -> dict:
    """The range with one input's share of the spread removed: ends pulled toward the middle by sqrt(1 - share)."""
    k = math.sqrt(max(0.0, 1.0 - share))
    m = q["p50"]
    return {"p10": m - (m - q["p10"]) * k, "p50": m, "p90": m + (q["p90"] - m) * k, "factor": k}


def round_shown(n: float) -> int:
    """Nearest 10 under 1,000, nearest 100 under 100,000, nearest 1,000 above (under 100: whole numbers)."""
    a = abs(n)
    step = 1 if a < 100 else 10 if a < 1000 else 100 if a < 100000 else 1000
    return int(round(n / step) * step)


def fmt(n: float) -> str:
    return f"{round_shown(n):,}"


def pct5(x: float) -> int:
    """A share as a percent rounded to the nearest 5 (never shown as 0 when there is any narrowing: then 'under 5')."""
    return int(round(x * 100 / 5) * 5)


def pct_words(x: float) -> str:
    p = pct5(x)
    return "under 5%" if p == 0 and x > 0 else f"about {p}%"


def run_path(root: Path, cfg_runs_dir: str, abbr: str, run: str, fips: str) -> Path:
    return root / cfg_runs_dir / f"{abbr.lower()}-{run}" / f"run_{fips}.json"


def panel_for(cfg: dict, abbr: str, choice_id: str) -> tuple[str | None, str | None]:
    """The sensitivity panel a choice uses and the basis note (from app/bundles.config.json)."""
    st = next((s for s in cfg["states"] if s["abbr"] == abbr), None)
    choices = (st or {}).get("choices") or cfg["default_choices"]
    c = next((x for x in [*choices, *cfg["default_choices"]] if x["id"] == choice_id), None)
    return (c or {}).get("sensitivity"), (c or {}).get("sensitivity_basis")


def entry_for(choice: dict, abbr: str, state: str, shares: list[dict], other: float, cat: dict, basis: str | None) -> dict:
    q = choice["conditions"]["typical"]["five_year"]
    q = {k: q[k] for k in ("p10", "p50", "p90")}
    inputs = cat["inputs"]
    agencies = cat["agencies"][abbr]
    measurable, later = [], []
    for s in shares:
        meta = inputs.get(s["id"])
        if not meta or s["share"] <= 0:
            continue
        if meta.get("measurable_now"):
            n = narrowed(q, s["share"])
            measurable.append({"id": s["id"], "name": meta["name"], "share": round(s["share"], 4), "borrowed": meta["borrowed"],
                               "measure": meta["measure"], "collector": agencies[meta["collector"]], "collector_role": cat["roles"][meta["collector"]],
                               "with": meta.get("with"), "cost": meta["cost"],
                               "range": {k: round(n[k]) for k in ("p10", "p50", "p90")}, "narrowing": round(1 - n["factor"], 4)})
        else:
            later.append({"id": s["id"], "name": meta["name"], "share": round(s["share"], 4)})
    measurable.sort(key=lambda x: -x["share"])
    later.sort(key=lambda x: -x["share"])
    best = measurable[0] if measurable else None
    bill = choice.get("kind") == "bill"
    label = choice.get("read_first") or choice.get("headline_caution")
    e = {"state": state, "choice": choice["id"], "kind": choice.get("kind"), "label": choice["label"], "read_first": label,
         "status": DEAD if bill and "died at the end of the 2025 to 2026 session" in json.dumps(choice) else None,
         "range": q, "panel_basis": basis, "best": best, "others": measurable[1:3], "after_law": later[:2],
         "unexplained_share": round(other, 4)}
    e["sentence"] = sentence(e)
    return e


def sentence(e: dict) -> str:
    q, b = e["range"], e["best"]
    if not b:
        return "No input that data collected today could measure moves this range much."
    return (f"If {e['state']} measured this one input locally ({b['name'][0].lower() + b['name'][1:]}), the range would narrow from "
            f"{fmt(q['p10'])} to {fmt(q['p90'])} to about {fmt(b['range']['p10'])} to {fmt(b['range']['p90'])}, {pct_words(b['narrowing'])} narrower.")


def build(root: Path = ROOT, runs_dir: str | None = None) -> dict:
    cfg = json.loads((root / CONFIG).read_text())
    cat = load_yaml(CATALOGUE, root)
    rd = runs_dir or cfg["runs_dir"]
    states, sources = [], []
    for abbr in ORDER:
        ans_path = root / cfg["out_dir"] / abbr.lower() / "answers.json"
        if not ans_path.exists():
            continue
        ans = json.loads(ans_path.read_text())
        fips = ans["state_fips"]
        runs = {}
        for rid, r in ans["runs"].items():
            p = run_path(root, rd, abbr, rid, fips)
            if not p.exists():
                raise SystemExit(f"{p.relative_to(root)}: missing (the published app run behind {ans_path.relative_to(root)})")
            sha = sha256(p)
            if sha != r["run_json_sha256"]:
                raise SystemExit(f"{p.relative_to(root)}: SHA-256 {sha[:12]} is not the published run's {r['run_json_sha256'][:12]} ({ans_path.relative_to(root)})")
            runs[rid] = json.loads(p.read_text())
            sources.append({"state": abbr, "run": rid, "run_id": r["run_id"], "path": p.relative_to(root).as_posix(), "sha256": sha})
        rows = []
        for c in ans["choices"]:
            panel, basis = panel_for(cfg, abbr, c["id"])
            sc = ((runs[c["run"]].get("sensitivity") or {}).get("scenarios") or {}).get(panel or "")
            if not sc or "variance" not in sc or not c.get("conditions", {}).get("typical"):
                continue
            rows.append(entry_for(c, abbr, ans["state"], sc["variance"]["shares"], sc["variance"].get("other", 0.0), cat, basis))
        states.append({"abbr": abbr, "name": ans["state"], "data_tier": ans.get("data_tier"), "rows": rows})
    out = {"schema_version": "1", "decision": "D-538", "method": METHOD, "cost_note": cat["cost_note"].strip(),
           "catalogue": CATALOGUE, "command": "make data-value", "check": CHECK, "sources": sources, "states": states}
    chk = root / CHECK
    if chk.exists():
        c = json.loads(chk.read_text())
        ks_src = next((x for x in sources if x["state"] == "KS" and x["run"] == "current"), None)
        if ks_src and c.get("published_run", {}).get("sha256") == ks_src["sha256"]:
            out["kansas_check"] = c.get("summary")
            by = {(r["choice"], r["input"]): r for r in c["rows"]}
            for st in states:
                if st["abbr"] != "KS":
                    continue
                for r in st["rows"]:
                    hit = by.get((r["choice"], r["best"]["id"])) if r["best"] else None
                    if hit:
                        r["checked_narrowing"] = hit["narrowing_checked"]
    return out


# ------------------------------------------------------------------------------------------- the Kansas check

def quantile(dist: dict, p: float) -> float:
    """Quantile of an assumption's draw distribution (the types the checked inputs use)."""
    t = dist["type"]
    if t == "uniform":
        return dist["min"] + p * (dist["max"] - dist["min"])
    if t == "triangular":
        a, c, b = dist["min"], dist["mode"], dist["max"]
        f = (c - a) / (b - a)
        return a + math.sqrt(p * (b - a) * (c - a)) if p < f else b - math.sqrt((1 - p) * (b - a) * (b - c))
    if t == "two_piece_uniform":
        lo, m, hi = dist["min"], dist["median"], dist["max"]
        return lo + (p / 0.5) * (m - lo) if p < 0.5 else m + ((p - 0.5) / 0.5) * (hi - m)
    raise SystemExit(f"distribution {t}: not supported by the check")


def assumption(root: Path, pid: str) -> dict:
    for f in sorted((root / "assumptions").glob("*.yaml")):
        doc = yaml.safe_load(f.read_text()) or {}
        for p in doc.get("parameters") or []:
            if p.get("id") == pid:
                return p
    raise SystemExit(f"{pid}: not in assumptions/*.yaml")


def _pinned_run(root: Path, fips: str, pid: str, value: float, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    f = out / f"run_{fips}.json"
    if not f.exists():
        r = subprocess.run(["node", "cli/run.ts", "--state", fips, "--economy", "typical", "--sensitivity", "skip",
                            "--set", f"{pid}={value:.6g}", "--out-dir", str(out)], cwd=root, capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"node cli/run.ts --state {fips} --set {pid}={value:.6g}: {r.stderr[-800:]}")
    d = json.loads(f.read_text())
    return {s["scenario"]: s["increment_vs_baseline"]["five_year_total"] for s in d["scenarios"]}


def check(root: Path = ROOT, jobs: int = 5) -> dict:
    vb = build(root)
    ks = next(s for s in vb["states"] if s["abbr"] == "KS")
    ans = json.loads((root / "app/public/bundles/ks/answers.json").read_text())
    scen = {c["id"]: c["scenario"] for c in ans["choices"]}
    want = {}
    for r in ks["rows"]:
        if r["best"]:
            want.setdefault(r["best"]["id"], []).append(r)
    tasks = []
    for pid in want:
        a = assumption(root, pid)
        for p in CHECK_QUANTILES:
            v = quantile(a["distribution"], p)
            tasks.append((pid, p, v, root / "outputs/data_value/ks" / ans["runs"]["current"]["run_id"] / f"{pid}_p{int(p * 100):02d}"))
    with ThreadPoolExecutor(jobs) as ex:
        res = list(ex.map(lambda t: (t, _pinned_run(root, ans["state_fips"], t[0], t[2], t[3])), tasks))
    rows = []
    for pid, rs in want.items():
        for r in rs:
            widths = [out[scen[r["choice"]]]["p90"] - out[scen[r["choice"]]]["p10"] for (t, out) in res if t[0] == pid]
            now = r["range"]["p90"] - r["range"]["p10"]
            reading = r["best"]["range"]["p90"] - r["best"]["range"]["p10"]
            checked = sum(widths) / len(widths)
            rows.append({"choice": r["choice"], "label": r["label"], "input": pid, "width_now": now, "width_reading": round(reading),
                         "width_checked": round(checked), "narrowing_reading": round(1 - reading / now, 4) if now else None,
                         "narrowing_checked": round(1 - checked / now, 4) if now else None,
                         "pinned_at": {f"p{int(t[1] * 100):02d}": round(t[2], 6) for (t, _o) in res if t[0] == pid},
                         "pinned_widths": [round(w) for w in widths]})
    agree = [x for x in rows if x["narrowing_checked"] is not None and abs(x["narrowing_checked"] - x["narrowing_reading"]) <= 0.10]
    more = [x for x in rows if x["narrowing_checked"] is not None and x["narrowing_checked"] >= x["narrowing_reading"] - 0.02]
    gaps = [round(100 * (x["narrowing_checked"] - x["narrowing_reading"])) for x in rows if x["narrowing_checked"] is not None]
    out = {"decision": "D-538", "what": "Kansas check of the straight-line reading: each reform's top measurable input held at five points across its range "
                                         "with the model's own --set, other inputs drawn as published; the average width of the five ranges beside the reading's width",
           "commands": [f"node cli/run.ts --state {ans['state_fips']} --economy typical --sensitivity skip --set <input>=<value>"],
           "published_run": next(s for s in vb["sources"] if s["state"] == "KS" and s["run"] == "current"),
           "rows": rows,
           "summary": {"reforms": len(rows), "within_10_points": len(agree), "at_least_as_much": len(more),
                       "gap_points": [min(gaps), max(gaps)] if gaps else None,
                       "text": (f"In Kansas the model was re-run with each reform's input held at five points across its range. For {len(more)} of "
                                f"{len(rows)} reforms the range narrowed at least as much as this page shows"
                                + (f" (by {min(gaps)} to {max(gaps)} percentage points more)" if gaps and min(gaps) >= 0 else
                                   f" (the difference ran from {min(gaps)} to {max(gaps)} percentage points)" if gaps else "")
                                + f"; within 10 points for {len(agree)} of {len(rows)}. The reading shown is the cautious one.")}}
    p = root / CHECK
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=1) + "\n")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["build", "check"])
    a = ap.parse_args()
    if a.cmd == "check":
        print(json.dumps(check()["summary"]))
        a.cmd = "build"
    out = build()
    (ROOT / OUT).write_text(json.dumps(out, indent=1) + "\n")
    for s in out["states"]:
        for r in s["rows"]:
            print(f"{s['abbr']} {r['choice']}: {r['sentence']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
