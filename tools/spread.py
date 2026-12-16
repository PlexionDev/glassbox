"""Every reasonable way to run it (D-542): run the registered choice grid, collect it, and write the page.

What:   Reads the registered list validation/spread/choices.json (committed before any grid run) and, for each headline,
        builds the documented set of runs: the production combination, every one-at-a-time alternative where listed,
        then a seeded random sample of the rest of the full grid. Each run is the published command with the choice's
        options added (`--set` pins and existing flags only), so the shipped model and its files are untouched.
        A side analysis: runs go to outputs/spread/runs/ (git-ignored); only their figures are copied into
        validation/spread/result.json, which no bundle, brief or document figure reads.
Usage:  uv run --frozen python -m tools.spread plan                   # list the runs (no model run)
        uv run --frozen python -m tools.spread run [-j 4] [--only H]  # run what is missing (resumable)
        uv run --frozen python -m tools.spread collect                # validation/spread/result.json
        uv run --frozen python -m tools.spread page                   # docs/SPREAD.md and docs/spread/spread.svg
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import random
import os
import subprocess
import threading
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHOICES = ROOT / "validation/spread/choices.json"
RESULT = ROOT / "validation/spread/result.json"
RUNS = ROOT / "outputs/spread/runs"
PAGE = ROOT / "docs/SPREAD.md"
SVG = ROOT / "docs/spread/spread.svg"
ANSWERS = ROOT / "app/public/bundles/pa/answers.json"
HERO = ROOT / "app/public/bundles/hero.json"
CONFIG = ROOT / "app/bundles.config.json"
LEDGER_DIR = ROOT / "bills/ledger"
PA_EXTRACT = ROOT / "docs/generated/runs/pa.json"  # the published Pennsylvania run extract (read by exact path only)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_choices() -> dict:
    return json.loads(CHOICES.read_text())


def ledger_states() -> set[str]:
    """Abbreviations with a law ledger file (bills/ledger/<abbr>.json); the law-ledger choice applies to them only."""
    return {p.stem.upper() for p in LEDGER_DIR.glob("*.json") if len(p.stem) == 2}


def states(reg: dict) -> list[tuple[str, str]]:
    """(abbr, fips) of the published state baselines, in hero order, minus the skipped states."""
    h = next(x for x in reg["headlines"] if x["id"] == "state_baseline")
    fips = {s["abbr"]: s["fips"] for s in json.loads(CONFIG.read_text())["states"]}
    abbrs = [b["abbr"] for b in json.loads(HERO.read_text())["baselines"]]
    return [(a, fips[a]) for a in abbrs if a not in h["skip_states"]]


def combo_key(choice_ids: list[str], combo: tuple[str, ...]) -> str:
    return "__".join(f"{c}={o}" for c, o in zip(choice_ids, combo))


def design(reg: dict, hid: str, index: int, choice_ids: list[str], n_runs: int, oat: bool) -> list[dict]:
    """The registered run set for one headline (or one state): production, one-at-a-time, then the seeded sample."""
    opts = [[o["id"] for o in reg["choices"][c]["options"]] for c in choice_ids]
    prod = tuple(next(o["id"] for o in reg["choices"][c]["options"] if o.get("production")) for c in choice_ids)
    grid = list(itertools.product(*opts))
    out = [{"combo": prod, "kind": "production"}]
    if len(grid) <= n_runs:
        out += [{"combo": g, "kind": "full_grid"} for g in grid if g != prod]
        return out
    seen = {prod}
    if oat:
        for i, c in enumerate(choice_ids):
            for o in opts[i]:
                if o != prod[i]:
                    g = prod[:i] + (o,) + prod[i + 1:]
                    out.append({"combo": g, "kind": "one_at_a_time"})
                    seen.add(g)
    rest = [g for g in grid if g not in seen]
    k = max(0, n_runs - len(out))
    rng = random.Random(reg["sampling"]["seed"] + index)
    out += [{"combo": g, "kind": "random"} for g in rng.sample(rest, min(k, len(rest)))]
    return out


def plan(reg: dict) -> list[dict]:
    """Every run: id, headline, state, combo, kind, args, out dir."""
    runs: list[dict] = []
    common = reg["common_args"]
    n = reg["sampling"]["runs"]
    oat = set(reg["sampling"]["one_at_a_time"])
    led = ledger_states()
    for index, h in enumerate(reg["headlines"]):
        hid = h["id"]
        if "read_from" in h:
            continue
        if hid == "state_baseline":
            for si, (abbr, fips) in enumerate(states(reg)):
                ids = [c for c in h["choices"] if c != "law_ledger" or abbr in led]
                for r in design(reg, f"{hid}:{abbr}", 1000 + si, ids, n[hid], False):
                    runs.append(_run(reg, hid, abbr, fips, ids, r, [a.replace("{fips}", fips) for a in h["base_args"]], common))
            continue
        ids = h["choices"]
        for r in design(reg, hid, index, ids, n[hid], hid in oat):
            runs.append(_run(reg, hid, "PA", "42", ids, r, h["base_args"], common))
        prod = runs[-len(design(reg, hid, index, ids, n[hid], hid in oat))]
        for seed in reg["simulation_noise"]["seeds"]:
            runs.append({**prod, "kind": "seed", "seed": seed, "key": f"seed={seed}",
                         "args": prod["args"] + [a.replace("{seed}", str(seed)) for a in reg["simulation_noise"]["args"]]})
    for r in runs:
        r["dir"] = str(RUNS / r["headline"] / r["state"] / r["key"])
    return runs


def _run(reg: dict, hid: str, abbr: str, fips: str, ids: list[str], r: dict, base: list[str], common: list[str]) -> dict:
    args = list(base)
    for c, o in zip(ids, r["combo"]):
        args += next(x for x in reg["choices"][c]["options"] if x["id"] == o)["args"]
    return {"headline": hid, "state": abbr, "fips": fips, "choices": dict(zip(ids, r["combo"])), "kind": r["kind"],
            "key": combo_key(ids, r["combo"]), "args": args + common}


def pointer(doc: dict, ptr: str):
    x = doc
    for p in ptr.strip("/").split("/"):
        x = x[int(p)] if isinstance(x, list) else x[p]
    return x


def figures_of(reg: dict, hid: str, run: dict) -> dict:
    """The figures the result file keeps from one run file (the headline, plus any figure read from the same runs)."""
    h = next(x for x in reg["headlines"] if x["id"] == hid)
    def q(v: dict) -> dict:
        return {k: v[k] for k in ("p10", "p50", "p90")}
    if "scenario_check" in h and pointer(run, h["scenario_check"][0]) != h["scenario_check"][1]:
        raise ValueError(f"{hid}: {h['scenario_check'][0]} is not {h['scenario_check'][1]}")
    out = {hid: q(pointer(run, h["run_pointer"]))}
    for extra in h.get("also_reads", []):
        if pointer(run, extra["scenario_check"][0]) != extra["scenario_check"][1]:
            raise ValueError(f"{extra['id']}: {extra['scenario_check'][0]} is not {extra['scenario_check'][1]}")
        out[extra["id"]] = q(pointer(run, extra["run_pointer"]))
    return out


_GATE = threading.Condition()
_ACTIVE = [0]


def _merge_gate_running() -> bool:
    return subprocess.run(["pgrep", "-f", r"merge5b?\.sh"], capture_output=True).returncode == 0


def _allowed(cap: int, active: int) -> int:
    """Coordinator's load rule (2026-12-12): up to `cap` at once while the 1-minute load is under 40; back to 1 above 60
    or while any process whose command line names merge5.sh or merge5b.sh runs; between 40 and 60, start nothing new beyond what is running."""
    load = os.getloadavg()[0]
    if load > 60 or _merge_gate_running():
        return 1
    if load < 40:
        return cap
    return max(1, active)


def run_gated(reg: dict, r: dict, cap: int) -> tuple[str, str]:
    with _GATE:
        while _ACTIVE[0] >= _allowed(cap, _ACTIVE[0]):
            _GATE.wait(30)
        _ACTIVE[0] += 1
    try:
        return run_one(reg, r)
    finally:
        with _GATE:
            _ACTIVE[0] -= 1
            _GATE.notify_all()


def run_one(reg: dict, r: dict) -> tuple[str, str]:
    d = Path(r["dir"])
    fig = d / "fig.json"
    if fig.exists():
        return r["dir"], "kept"
    d.mkdir(parents=True, exist_ok=True)
    cmd = ["node", "cli/run.ts", *r["args"], "--out-dir", str(d.relative_to(ROOT))]
    t = time.time()
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    (d / "log.txt").write_text(p.stdout[-4000:] + "\n--- stderr ---\n" + p.stderr[-4000:])
    out = d / f"run_{r['fips']}.json"
    if p.returncode != 0 or not out.exists():
        (d / "failed.json").write_text(json.dumps({"command": " ".join(cmd), "returncode": p.returncode, "stderr_tail": p.stderr[-1500:]}, indent=1) + "\n")
        return r["dir"], "failed"
    doc = json.loads(out.read_text())
    rec = {"command": " ".join(cmd), "run_id": doc["run_id"], "run_sha256": sha256(out), "seconds": round(time.time() - t),
           "figures": figures_of(reg, r["headline"], doc)}
    fig.write_text(json.dumps(rec, indent=1) + "\n")
    (d / "failed.json").unlink(missing_ok=True)
    for f in d.glob("*.json"):  # keep the small record only; the full run file is about 10 MB and reproducible
        if f.name not in ("fig.json",):
            f.unlink()
    return r["dir"], "done"


# ---------------------------------------------------------------- collect

def published(reg: dict, h: dict, state: str = "PA") -> dict:
    if h["id"] == "state_baseline":
        b = next(x for x in json.loads(HERO.read_text())["baselines"] if x["abbr"] == state)
        return {k: b[k] for k in ("p10", "p50", "p90")}
    f = h["figure"]
    c = next(x for x in json.loads((ROOT / f["bundle"]).read_text())["choices"] if x["id"] == f["choice"])
    v = c
    for p in f["pointer"].split("/"):
        v = v[p]
    return {k: v[k] for k in ("p10", "p50", "p90")}


def position(pub: float, rep: list[float], allv: list[float]) -> dict:
    """The registered position rule: percentile among the representative runs, edge below 10% or above 90%."""
    below = sum(1 for x in rep if x < pub)
    equal = sum(1 for x in rep if x == pub)
    pct = (below + 0.5 * equal) / len(rep)
    edge = "low" if pct < 0.10 else "high" if pct > 0.90 else None
    return {"percentile": round(pct, 4), "edge": edge, "lowest_of_all": pub <= min(allv), "highest_of_all": pub >= max(allv)}


def summarize(pub: dict, rows: list[dict], fid: str) -> dict:
    ok = [r for r in rows if r.get("figures")]
    rep = [r["figures"][fid]["p50"] for r in ok if r["kind"] in ("production", "random", "full_grid")]
    allv = [r["figures"][fid]["p50"] for r in ok if r["kind"] != "seed"]
    seeds = [r["figures"][fid]["p50"] for r in ok if r["kind"] in ("seed", "production")]
    prod = next((r for r in ok if r["kind"] == "production"), None)
    s = sorted(rep)
    pct = lambda q: s[min(len(s) - 1, max(0, round(q * (len(s) - 1))))]  # noqa: E731
    return {
        "published": pub,
        "production_reproduces_published": bool(prod) and prod["figures"][fid] == pub,
        "runs": {"planned": len(rows), "done": len(ok), "failed": sum(1 for r in rows if r.get("failed")),
                 "not_run": sum(1 for r in rows if r.get("not_run")),
                 "representative": len(rep), "one_at_a_time": sum(1 for r in ok if r["kind"] == "one_at_a_time")},
        "spread_of_medians": {"min": min(allv), "p10": pct(0.1), "median": pct(0.5), "p90": pct(0.9), "max": max(allv)} if s else None,
        "position": position(pub["p50"], rep, allv) if rep else None,
        "within_10pct_of_published": round(sum(1 for x in rep if abs(x - pub["p50"]) <= 0.1 * pub["p50"]) / len(rep), 4) if rep else None,
        "simulation_noise_medians": sorted(seeds),
    }


def collect(reg: dict) -> dict:
    runs = plan(reg)
    by: dict[tuple[str, str], list[dict]] = {}
    for r in runs:
        d = Path(r["dir"])
        fig = d / "fig.json"
        row = {"kind": r["kind"], "choices": r["choices"], "key": r["key"]}
        if r["kind"] == "seed":
            row["seed"] = r["seed"]
        if fig.exists():
            rec = json.loads(fig.read_text())
            row.update({"figures": rec["figures"], "run_id": rec["run_id"], "run_sha256": rec["run_sha256"], "command": rec["command"].replace(str(ROOT) + "/", "")})
        else:
            f = d / "failed.json"
            if f.exists():
                row["failed"] = json.loads(f.read_text())["stderr_tail"][-400:]
            else:
                row["not_run"] = "not reached before the freeze (one model run at a time under the load rule)"
        by.setdefault((r["headline"], r["state"]), []).append(row)
    heads = {h["id"]: h for h in reg["headlines"]}
    out: dict = {"what": "Every reasonable way to run it (D-542): a side analysis. Each headline's registered choices run with the shipped model; no published figure reads this file.",
                 "choices_sha256": sha256(CHOICES), "built_at_commit": _git("rev-parse", "HEAD"), "model_code_sha256": _model_hash(),
                 "headlines": {}, "states": {}, "beside_the_grid": beside(reg)}
    for (hid, st), rows in by.items():
        if hid == "state_baseline":
            out["states"][st] = {**summarize(published(reg, heads[hid], st), rows, hid), "rows": rows}
            continue
        out["headlines"][hid] = {**summarize(published(reg, heads[hid]), rows, hid), "label": heads[hid]["label"], "rows": rows}
        for extra in heads[hid].get("also_reads", []):
            eh = heads[extra["id"]]
            out["headlines"][extra["id"]] = {**summarize(published(reg, eh), rows, extra["id"]), "label": eh["label"], "read_from": hid}
    sts = out["states"]
    out["states_overview"] = {
        "count": len(sts),
        "all_reproduce_published": all(v["production_reproduces_published"] for v in sts.values() if v["runs"]["done"]),
        "edges": {k: v["position"]["edge"] for k, v in sts.items() if v["position"] and v["position"]["edge"]},
        "failed_runs": sum(v["runs"]["failed"] for v in sts.values()),
        "states_with_runs": sum(1 for v in sts.values() if v["runs"]["done"]),
        "runs_done": sum(v["runs"]["done"] for v in sts.values()),
        "runs_planned": sum(v["runs"]["planned"] for v in sts.values()),
    } if sts else None
    return out


def beside(reg: dict) -> list[dict]:
    """Figures for the choices not run, quoted as published (one at a time, the published panel's 1,000 draws)."""
    if not PA_EXTRACT.exists():
        return []
    s = json.loads(PA_EXTRACT.read_text()).get("sensitivity") or {}
    rows = []
    for b in s.get("baseline", []):
        if b["assumption"].startswith("trend persistence"):
            rows.append({"headline": "pa_baseline", "choice": b["assumption"], "p50": b["p50"], "source": "docs/generated/runs/pa.json /sensitivity/baseline (published panel, 1,000 draws, one at a time)"})
    conf = next((b["p50"] for b in s.get("baseline", []) if b["assumption"] == "as configured"), None)
    if conf is not None:
        rows.append({"headline": "pa_baseline", "choice": "as configured (the same panel's production figure)", "p50": conf, "source": "docs/generated/runs/pa.json /sensitivity/baseline"})
    for name, hid in (("adu", "adu detached (not the all-types headline)"), ("parking", "hb2155")):
        sh = (s.get("scenarios", {}).get(name) or {}).get("sigma_shape")
        if sh:
            rows.append({"headline": hid, "choice": "sigma draws: production shape vs lognormal alternative", "p50_production": sh.get("p50_production", sh.get("p50_production_triangle")), "p50_lognormal": sh["p50_e166_lognormal"], "source": f"docs/generated/runs/pa.json /sensitivity/scenarios/{name}/sigma_shape"})
    return rows


def _git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def _model_hash() -> str:
    h = hashlib.sha256()
    for f in sorted((ROOT / "model/src").glob("*.ts")):
        h.update(f.read_bytes())
    return h.hexdigest()[:16]


# ---------------------------------------------------------------- page

ORDER = ["hb2186", "sb1346", "hb2185", "hb2155", "pa_baseline"]


def fmt(x: float) -> str:
    return f"{round(x):,}"


def where_words(name: str, v: dict) -> str:
    """One plain sentence on where the published figure sits."""
    p = v["position"]
    pc = round(100 * p["percentile"])
    s = v["spread_of_medians"]
    base = (f"{name}: the published median, {fmt(v['published']['p50'])}, is above about {pc}% of the "
            f"{v['runs']['representative']} representative ways of running it (medians from {fmt(s['min'])} to {fmt(s['max'])}).")
    if p["edge"] == "low":
        base += " That is at the low edge: most reasonable ways of running it give a higher figure."
    elif p["edge"] == "high":
        base += " That is at the high edge: most reasonable ways of running it give a lower figure."
    elif p["percentile"] < 0.2:
        base += (" That is just inside the registered low edge (10%), not at it, but most reasonable ways of running it "
                 "give a higher figure; the published figure is near the bottom of the spread.")
    elif p["percentile"] > 0.8:
        base += (" That is just inside the registered high edge (90%), not at it, but most reasonable ways of running it "
                 "give a lower figure; the published figure is near the top of the spread.")
    else:
        base += " That is inside the spread, not at an edge."
    if v["runs"]["failed"]:
        fc: dict = {}
        for r in v.get("rows", []):
            if r.get("failed"):
                for c, o in r["choices"].items():
                    fc.setdefault((c, o), 0)
                    fc[(c, o)] += 1
        common = [f"{c.replace('_', ' ')} = {o.replace('_', ' ')}" for (c, o), k in fc.items() if k == v["runs"]["failed"]
                  and not all(r["choices"].get(c) == o for r in v.get("rows", []))]
        base += (f" {v['runs']['failed']} of the {v['runs']['planned']} planned runs could not run"
                 + (f" (every one has {', '.join(common)}: the shipped command line refuses that setting)" if common else "")
                 + "; they are listed with their error in the result file and are not in the spread.")
    if p["lowest_of_all"]:
        base += " No run gave a lower median."
    if p["highest_of_all"]:
        base += " No run gave a higher median."
    return base


def svg(res: dict, labels: dict[str, str]) -> str:
    """One simple chart: each dot is one way of running it, placed by how far its median is from the published one."""
    rows = [(labels[h], res["headlines"][h]) for h in ORDER if h in res["headlines"]]
    rows += [(f"{st} baseline", v) for st, v in sorted(res["states"].items())]
    vals = []
    for _, v in rows:
        pub = v["published"]["p50"]
        vals += [100 * (r - pub) / pub for r in _medians(v)]
    lim = max(10.0, min(100.0, max((abs(x) for x in vals), default=10) * 1.1))
    lim = 10 * -(-lim // 10)
    W, L, R, top, rh = 760, 190, 30, 64, 18
    H = top + rh * len(rows) + 60
    x = lambda p: L + (p + lim) / (2 * lim) * (W - L - R)  # noqa: E731
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="sans-serif" font-size="11">',
         "<title>Where each published figure sits among the reasonable ways of running it</title>",
         f'<rect x="0" y="0" width="{W}" height="{H}" fill="#ffffff"/>',
         f'<text x="{L}" y="20" font-size="13" font-weight="bold">Each dot is one reasonable way of running the model. The dark line is the published figure.</text>',
         f'<text x="{L}" y="38" fill="#555">Distance of each run\'s five-year median from the published median, in percent. Open dots: one choice moved at a time.</text>']
    step = 10 if lim <= 50 else 20
    for t in range(int(-lim), int(lim) + 1, step):
        o.append(f'<line x1="{x(t):.1f}" y1="{top - 6}" x2="{x(t):.1f}" y2="{top + rh * len(rows)}" stroke="{"#bbb" if t == 0 else "#eee"}"/>')
        o.append(f'<text x="{x(t):.1f}" y="{top + rh * len(rows) + 14}" text-anchor="middle" fill="#555">{t:+d}%</text>')
    for i, (name, v) in enumerate(rows):
        y = top + rh * i + rh / 2
        pub = v["published"]["p50"]
        o.append(f'<text x="{L - 8}" y="{y + 4:.1f}" text-anchor="end">{_esc(name)}</text>')
        for r in v["rows"] if "rows" in v else _rows_of(res, v):
            if not r.get("figures") or r["kind"] == "seed":
                continue
            fid = _fid(res, v)
            p = max(-lim, min(lim, 100 * (r["figures"][fid]["p50"] - pub) / pub))
            fill = "none" if r["kind"] == "one_at_a_time" else "#5b7fa6"
            o.append(f'<circle cx="{x(p):.1f}" cy="{y:.1f}" r="3" fill="{fill}" fill-opacity="0.55" stroke="#5b7fa6" stroke-width="0.8"/>')
        o.append(f'<line x1="{x(0):.1f}" y1="{y - 7:.1f}" x2="{x(0):.1f}" y2="{y + 7:.1f}" stroke="#1a1a1a" stroke-width="2.5"/>')
        if v["position"] and v["position"]["edge"]:
            o.append(f'<text x="{W - 4}" y="{y + 4:.1f}" text-anchor="end" fill="#a33" font-weight="bold">{v["position"]["edge"]} edge</text>')
    o.append(f'<text x="{L}" y="{H - 14}" fill="#555">Runs further out than {int(lim)}% are drawn at the edge of the chart. Source: validation/spread/result.json.</text>')
    o.append("</svg>")
    return "\n".join(o) + "\n"


def _fid(res: dict, v: dict) -> str:
    for k, x in res["headlines"].items():
        if x is v:
            return k
    return "state_baseline"


def _rows_of(res: dict, v: dict) -> list[dict]:
    return res["headlines"][v["read_from"]]["rows"]


def _medians(v: dict) -> list[float]:
    return [v["spread_of_medians"]["min"], v["spread_of_medians"]["max"]] if v["spread_of_medians"] else []


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def page(reg: dict, res: dict) -> str:
    heads = {h["id"]: h for h in reg["headlines"]}
    labels = {h: heads[h]["label"].split(" (")[0] if h.startswith(("hb", "sb")) else "PA baseline" for h in ORDER}
    SVG.parent.mkdir(parents=True, exist_ok=True)
    SVG.write_text(svg(res, labels))
    L = ["# Every reasonable way to run it", "",
         "A careful analyst could have made some choices differently: how many years of history to fit, how the starting level is set, how far the ADU rate borrows from other places, which lots a bill reaches. "
         "This page runs those choices with the model exactly as it ships and shows where each published figure sits among the results. "
         "It is a side analysis: no published figure is taken from it.", "",
         "The list of choices, each with its source or reason, was written down and committed before any of these runs "
         f"(validation/spread/choices.json, SHA-256 `{res['choices_sha256'][:16]}`). No choice was dropped after a result was seen. "
         "Every run is listed in validation/spread/result.json with its command and run ID.", "",
         "![Where each published figure sits](spread/spread.svg)", "", "## Where each published figure sits", ""]
    for h in ORDER:
        v = res["headlines"].get(h)
        if not v:
            continue
        lab = heads[h].get("label_required")
        lead = f"{heads[h]['label']}"
        L.append(f"**{lead}.**" + (f" Label: {lab}." if lab and not lab.endswith(".") else f" {lab}" if lab else "")
                 + (f" {heads[h]['status_words'][0].upper()}{heads[h]['status_words'][1:]}" if heads[h].get("status_words") else ""))
        L.append("")
        L.append(where_words(heads[h]["label"].split(" (")[0] if h != "pa_baseline" else "Pennsylvania's current-law baseline", v))
        L.append("")
        if h in ("hb2186", "sb1346"):
            L += [ADU_RECORD_SENTENCE, ""]
        moved = _biggest_moves(res, h)
        if moved:
            L.append("Moved one at a time, the choices that shift it most: " + "; ".join(moved) + ".")
            L.append("")
        noise = v["simulation_noise_medians"]
        if len(noise) > 1:
            L.append(f"Simulation alone (the same command with other random seeds) moves the median between {fmt(min(noise))} and {fmt(max(noise))}.")
            L.append("")
    L += disclosures(res)
    so = res.get("states_overview")
    if so:
        edges = so["edges"]
        L += ["## Every other state's current-law baseline", "",
              f"Each of the {so['count']} other published state baselines was run {reg['sampling']['runs']['state_baseline']} ways: the published command and a random sample from its full grid of choices. "
              + ("The published command reproduced every published figure exactly. " if so["all_reproduce_published"] else "Not every published command reproduced its figure; see the result file. ")
              + (f"The published baseline sits at an edge of its spread in {len(edges)} states: " + ", ".join(f"{k} ({e})" for k, e in sorted(edges.items())) + (". A high edge means most other reasonable ways of running it give less" if any(e == "high" for e in edges.values()) else "") + "." if edges else "No state's published baseline sits at an edge of its spread."), ""]
        L += state_direction(reg, res)
        if so["failed_runs"]:
            L += [f"{so['failed_runs']} state runs failed; each is listed with its error in the result file.", ""]
    bs = res.get("beside_the_grid") or []
    if bs:
        L += ["## Choices the command line cannot reach", "",
              "Two choices cannot be set without changing the shipped model, so they are not in the grid. The published Pennsylvania run's own panel moves them one at a time (1,000 draws), and those figures are quoted here as published:", ""]
        for b in bs:
            if "p50" in b:
                L.append(f"- Pennsylvania baseline, {b['choice']}: median {fmt(b['p50'])}.")
            else:
                L.append(f"- {b['headline']}, {b['choice']}: median {fmt(b['p50_production'])} with the production draws, {fmt(b['p50_lognormal'])} with the alternative.")
        L.append("")
    L += ["## The choices", "", "| Choice | Options (published first) | Source or reason |", "| --- | --- | --- |"]
    for cid, c in reg["choices"].items():
        L.append(f"| {c['label']} | {', '.join(o['id'] for o in c['options'])} | {_plain(c['source'])} |")
    L += ["", "Not run, with the reason, before any run:", ""]
    for n in reg["not_run"]:
        L.append(f"- {n['choice']}: {_plain(n['why'])}")
    L += ["", "## How to check it", "",
          "- `uv run --frozen python -m tools.spread plan` lists every run from the registered file; `run` makes them (resumable), `collect` writes the result file and `page` this page.",
          "- In each headline, the run with every choice at its published setting must reproduce the published P10, P50 and P90 exactly; the result file records whether it does.",
          "- The position rule (percentile among the published command and the random sample; an edge below 10% or above 90%) is in the registered file.", ""]
    return "\n".join(L)


def _oat(res: dict, hid: str, choice: str, option: str) -> float | None:
    """The one-at-a-time median with one choice moved to one option, or None if that run is not in the result."""
    v = res["headlines"].get(hid)
    for r in (v or {}).get("rows", []):
        if r["kind"] == "one_at_a_time" and r.get("figures") and r["choices"].get(choice) == option:
            return r["figures"][hid]["p50"]
    return None


# Coordinator's ruling (2026-12-12): one plain sentence under each ADU bill; the result cards keep "likely high" unchanged.
ADU_RECORD_SENTENCE = ("The spread shows how the figure moves under other reasonable modelling choices; most of them give more homes, "
                       "but the test record shows past ADU estimates already ran high against what was built, so those choices would move further from what was observed.")


def state_direction(reg: dict, res: dict) -> list[str]:
    """The plain direction of the state spreads: how many states have no other run above the published figure, and
    how far the other runs sit below it, choice by choice."""
    import statistics as st
    S = res.get("states") or {}
    rat, by = [], {}
    top = []
    for s, v in S.items():
        pub = v["published"]["p50"]
        others = [list(r["figures"].values())[0]["p50"] for r in v["rows"] if r["kind"] != "production" and r.get("figures")]
        if others and max(others) <= pub:
            top.append(s)
        for r in v["rows"]:
            if r["kind"] == "production" or not r.get("figures"):
                continue
            x = list(r["figures"].values())[0]["p50"] / pub
            rat.append(x)
            for c, o in r["choices"].items():
                by.setdefault((c, o), []).append(x)
    if len(rat) < 10:
        return []
    low = sum(x < 1 for x in rat) / len(rat)
    worst = sorted(((st.median(xs), c, o) for (c, o), xs in by.items() if len(xs) >= 20))[:2]
    names = {c: reg["choices"][c]["label"] for _, c, _ in worst if c in reg["choices"]}
    w = "; ".join(f"{names.get(c, c.replace('_', ' '))}: {o.replace('_', ' ')} (typically {100 * (1 - m):.0f}% lower)" for m, c, o in worst)
    return [f"The direction is one-sided: in {len(top)} of {len(S)} states no other way of running it gave a higher median, and "
            f"{100 * low:.0f}% of all {len(rat)} other runs give a lower median than the published one (typically "
            f"{100 * (1 - st.median(rat)):.0f}% lower). The published state baselines therefore sit at the high end of what "
            f"reasonable choices give. The choices that pull them down most: {w}. Each state has only eight runs, so its own "
            "position is coarse; the pattern across states is the firmer finding.", ""]


def disclosures(res: dict) -> list[str]:
    """Coordinator's decisions (2026-12-12): the two ADU choices disclosed in plain words; the published figures keep the
    adopted settings (model changes are stopped for the freeze)."""
    L: list[str] = []
    a, b = _oat(res, "hb2186", "adu_noise_centre", "median_1"), _oat(res, "sb1346", "adu_noise_centre", "median_1")
    c = _oat(res, "hb2186", "adu_attached_lots_hb2186", "on")
    if a is None and b is None and c is None:
        return L
    L += ["## Two ADU choices worth knowing", ""]
    if a is not None and b is not None:
        pa, pb = res["headlines"]["hb2186"]["published"]["p50"], res["headlines"]["sb1346"]["published"]["p50"]
        L += [f"- **How county-to-county ADU variation is centred.** The form written down before results were seen centred it on median 1; the mean 1 form was adopted after the results were seen. "
              f"Run with the registered median 1 form, HB 2186 comes out at a median of {fmt(a)} ({100 * (a - pa) / pa:+.0f}%) and SB 1346 at {fmt(b)} ({100 * (b - pb) / pb:+.0f}%). "
              "The published figures keep the adopted mean 1 form: model changes are stopped for the freeze."]
    if c is not None:
        pa = res["headlines"]["hb2186"]["published"]["p50"]
        L += [f"- **Rowhouse and twin lots under HB 2186.** The bill reaches any lot with a residential building, and the model can count rowhouse and twin lots, but the published run counts single-family detached lots only. "
              f"Counting them gives a median of {fmt(c)} ({100 * (c - pa) / pa:+.0f}%). Not adopted; shown here only."]
    return L + [""]


def _plain(s: str) -> str:
    import re
    s = re.sub(r"\s*\((?:[DE]-\d+(?:,\s*)?)+\)", "", s)
    s = re.sub(r"\b[DE]-\d+\b,?\s*", "", s)
    return s.replace("|", "/").replace("  ", " ")


def _biggest_moves(res: dict, h: dict) -> list[str]:
    v = res["headlines"][h]
    src = v["rows"] if "rows" in v else res["headlines"][v["read_from"]]["rows"]
    pub = v["published"]["p50"]
    reg = load_choices()
    oat = [r for r in src if r["kind"] == "one_at_a_time" and r.get("figures")]
    prod = next((r for r in src if r["kind"] == "production"), None)
    if not prod:
        return []
    moves = []
    for r in oat:
        c = next(k for k in r["choices"] if r["choices"][k] != prod["choices"][k])
        d = 100 * (r["figures"][h]["p50"] - pub) / pub
        moves.append((abs(d), f"{reg['choices'][c]['label']}: {r['choices'][c].replace('_', ' ')} ({d:+.0f}%, median {fmt(r['figures'][h]['p50'])})"))
    return [m for _, m in sorted(moves, reverse=True)[:3]]


def priority(runs: list[dict]) -> list[dict]:
    """Run order under the coordinator's load rule (one heavy model run at a time): Pennsylvania before the other
    states; within each, round-robin across headlines (or states) in plan order: every production run first, then the
    one-at-a-time runs, then the seed runs, then the random sample in its drawn order. Any prefix of a drawn random
    sample is itself a random sample, so a grid cut short by the freeze stays unbiased; unrun runs are listed as such."""
    rank = {"production": 0, "one_at_a_time": 1, "full_grid": 1, "seed": 2, "random": 3}
    groups: dict[tuple, list[dict]] = {}
    for r in runs:
        groups.setdefault((r["headline"] == "state_baseline", rank[r["kind"]], r["headline"], r["state"]), []).append(r)
    out: list[dict] = []
    for tier in sorted({(k[0], k[1]) for k in groups}):
        lists = [v for k, v in groups.items() if (k[0], k[1]) == tier]
        for i in range(max(len(x) for x in lists)):
            out += [x[i] for x in lists if i < len(x)]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["plan", "run", "collect", "page"])
    ap.add_argument("-j", type=int, default=1)
    ap.add_argument("--only", help="comma list of headline ids (state_baseline for the states)")
    a = ap.parse_args()
    reg = load_choices()
    if a.step == "plan":
        runs = plan(reg)
        from collections import Counter
        print(Counter((r["headline"], r["kind"]) for r in runs))
        print(len(runs), "runs")
        return
    if a.step == "run":
        runs = [r for r in plan(reg) if not a.only or r["headline"] in a.only.split(",")]
        todo = [r for r in priority(runs) if not (Path(r["dir"]) / "fig.json").exists()]
        print(f"{len(todo)} of {len(runs)} runs to make", flush=True)
        with ThreadPoolExecutor(a.j) as ex:
            futs = [ex.submit(run_gated, reg, r, a.j) for r in todo]
            for i, f in enumerate(as_completed(futs), 1):
                d, s = f.result()
                print(f"[{i}/{len(todo)}] {s} {Path(d).relative_to(RUNS)}", flush=True)
        return
    if a.step == "collect":
        res = collect(reg)
        RESULT.write_text(json.dumps(res, indent=1) + "\n")
        print(f"wrote {RESULT.relative_to(ROOT)}")
        return
    res = json.loads(RESULT.read_text())
    PAGE.write_text(page(reg, res))
    print(f"wrote {PAGE.relative_to(ROOT)} and {SVG.relative_to(ROOT)}")


if __name__ == "__main__":
    sys.exit(main())
