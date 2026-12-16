"""Committed quantiles of every published run, and the check a rerun is compared with (replication review, finding 3).

What:   build   For every published run (docs/generated/runs/<name>.json for the names in tools/published_names.py, through `_extract.full_run_sha256`, and every run of
                validation/app_run_records.json), finds its full run file under the search folders (default outputs/)
                by SHA-256, and writes validation/repro/quantiles/<label>.json: every five-year figure of the run at
                state, county and House and Senate district level (current law and every reform scenario), with every
                quantile the full run stores: P5 to P95 in steps of 5 for the statewide figures, P10, P50 and P90 for
                county and district figures (the full run keeps only those three for an area). Each file names the run
                (run ID, model code, command, data mode) and the full run's size and SHA-256, so a reader can check a
                figure, a range or a hash without the full run file (about 13 MB for a Pennsylvania bill run).
        check   Compares a rerun (a run file you made) with the committed quantiles of the published run it remakes
                (found by its model command, or named with --label): every figure, every quantile, and prints how many
                are identical and the largest difference. Exit 0 when every quantile is identical, or when every
                difference is within --tolerance (a relative difference, for example 0.015); 1 otherwise. With --offline
                (a run made from the committed extracts by `make data`), exit 0 when every current-law quantile equals
                the published one and every figure equals the measured offline result in validation/repro/offline_record.json
                (tools/offline_record.py), which states and explains each reform difference.
        verify  Without full runs (make test): every published run has a quantile file for exactly its full run's
                SHA-256, and every value the committed extract or bundle states for the same JSON Pointer is equal.
Why:    The full run files are over the Rules Gate's 5 MB file limit, so they are not committed; without these files a
        district range such as House District 12's (2 to 64 under HB 2186) could not be checked against any committed
        file, only rerun.
Usage:  uv run --frozen python -m tools.repro_quantiles build [--search DIR ...]
        uv run --frozen python -m tools.repro_quantiles check outputs/run_42.json [--label pa] [--tolerance 0.015 | --offline]
        uv run --frozen python -m tools.repro_quantiles verify
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

try:
    from tools.published_names import published_run_stems
except ImportError:  # run as a script (python tools/<name>.py)
    from published_names import published_run_stems

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/repro/quantiles"
RUNS = ROOT / "docs/generated/runs"
APP_RECORDS = ROOT / "validation/app_run_records.json"
LIVE_PREFIX = "make setup && make data-live && "
OFFLINE_PREFIX = "make setup && make data && "
# Blocks of a full run that hold no five-year figure the app, the briefs or the documents publish as a headline.
SKIP = ("/yearly_outputs", "/long_range_context", "/rent_price_effects", "/sensitivity", "/value_gap", "/demographics",
        "/hazards", "/economy_conditions", "/demand_absorption", "/eligible_lots", "/zoning_single_family_only_share",
        "/lever_settings", "/local_implementation", "/adu_types_variant")
FIGURE = re.compile(r"(five_year_total|homes_added_five_year|baseline_homes_permitted_five_year)$")
QKEY = re.compile(r"p\d\d")


def _esc(k: str) -> str:
    return k.replace("~", "~0").replace("/", "~1")


def _qs(node: dict) -> dict[str, float]:
    q = {k: v for k, v in node.items() if QKEY.fullmatch(k) and isinstance(v, (int, float))}
    q.update({k: v for k, v in (node.get("quantiles") or {}).items() if QKEY.fullmatch(k) and isinstance(v, (int, float))})
    return dict(sorted(q.items()))


def figures(doc: dict) -> dict[str, dict[str, float]]:
    """Every published five-year figure of a run: JSON Pointer -> {pNN: value}."""
    out: dict[str, dict[str, float]] = {}

    def walk(x, ptr: str) -> None:
        if isinstance(x, dict):
            if isinstance(x.get("p50"), (int, float)) and FIGURE.search(ptr) and not ptr.startswith(SKIP):
                out[ptr] = _qs(x)
            for k, v in x.items():
                walk(v, f"{ptr}/{_esc(k)}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f"{ptr}/{i}")

    walk(doc, "")
    return out


def _item_id(doc: dict, parts: list[str], i: int) -> str:
    """A readable name for a list item: its geoid, district or scenario field, else its index."""
    node = doc
    for p in parts[: i + 1]:
        node = node[int(p)] if isinstance(node, list) else node[p.replace("~1", "/").replace("~0", "~")]
    if isinstance(node, dict):
        for k in ("geoid", "district", "scenario", "id"):
            if isinstance(node.get(k), str):
                return node[k]
    return parts[i]


def grouped(doc: dict) -> dict[str, dict]:
    """Figures grouped by pointer pattern (list indexes as *), each group with its quantile keys, item names and values."""
    groups: dict[str, dict] = {}
    for ptr, q in figures(doc).items():
        parts = ptr.split("/")[1:]
        idx = [i for i, p in enumerate(parts) if p.isdigit()]
        pattern = "/" + "/".join("*" if i in idx else p for i, p in enumerate(parts))
        g = groups.setdefault(pattern, {"keys": [], "items": []})
        g["items"].append(({"index": "/".join(parts[i] for i in idx), "name": "/".join(_item_id(doc, parts, i) for i in idx)}, q))
    out = {}
    for pattern, g in sorted(groups.items()):
        keys = sorted({k for _, q in g["items"] for k in q})
        rows = [[q.get(k) for k in keys] for _, q in g["items"]]
        if "*" not in pattern:
            out[pattern] = {"quantiles": keys, "values": rows[0]}
        else:
            out[pattern] = {"quantiles": keys, "index": [m["index"] for m, _ in g["items"]], "name": [m["name"] for m, _ in g["items"]], "values": rows}
    return out


def ungroup(groups: dict[str, dict]) -> dict[str, dict[str, float]]:
    out = {}
    for pattern, g in groups.items():
        if "index" not in g:
            out[pattern] = {k: v for k, v in zip(g["quantiles"], g["values"]) if v is not None}
            continue
        for idx, row in zip(g["index"], g["values"]):
            it = iter(idx.split("/"))
            ptr = "/".join(next(it) if p == "*" else p for p in pattern.split("/"))
            out[ptr] = {k: v for k, v in zip(g["quantiles"], row) if v is not None}
    return out


def published() -> list[dict]:
    """Every published run: label, committed record, full run SHA-256 and size."""
    runs = []
    # D-536 follow-up: by name from the configuration (working states and the bill runs), never a listing of the folder,
    # so a held-back state's sealed run file is never opened
    for stem in sorted(published_run_stems()):
        f = RUNS / f"{stem}.json"
        if not f.is_file():
            continue
        doc = json.loads(f.read_text())
        ex = doc.get("_extract") if isinstance(doc, dict) else None
        if not ex or "full_run_sha256" not in ex:
            continue
        runs.append({"label": f.stem, "record": f.relative_to(ROOT).as_posix(), "sha256": ex["full_run_sha256"], "bytes": ex["full_run_bytes"],
                     "run_id": doc.get("run_id"), "command": (doc.get("reproduce") or {}).get("command")})
    if APP_RECORDS.exists():
        for r in json.loads(APP_RECORDS.read_text())["runs"]:
            parts = [x.replace("funnel_geo", "funnel") for x in Path(r["path"]).parent.parts[1:] if x not in ("app-runs", "runs")]
            label = "app-" + "-".join(parts)
            runs.append({"label": label, "record": f"{APP_RECORDS.relative_to(ROOT).as_posix()} ({r['path']})", "sha256": r["sha256"],
                         "bytes": r["bytes"], "run_id": r["run_id"], "command": (r.get("reproduce") or {}).get("command")})
    return runs


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def find_full_runs(want: list[dict], roots: list[Path]) -> dict[str, Path]:
    by_size: dict[int, set[str]] = {}
    for r in want:
        by_size.setdefault(r["bytes"], set()).add(r["sha256"])
    found: dict[str, Path] = {}
    for root in roots:
        for dp, _dn, fn in os.walk(root):
            for n in fn:
                if not n.endswith(".json"):
                    continue
                p = Path(dp) / n
                try:
                    size = p.stat().st_size
                except OSError:
                    continue
                if size in by_size:
                    h = _sha(p)
                    if h in by_size[size] and h not in found:
                        found[h] = p
    return found


def build(roots: list[Path], allow_missing: bool) -> int:
    want = published()
    found = find_full_runs(want, roots)
    missing = [r["label"] for r in want if r["sha256"] not in found]
    if missing and not allow_missing:
        print(f"repro-quantiles: no full run file with the published SHA-256 under {', '.join(map(str, roots))} for: {', '.join(missing)}", file=sys.stderr)
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    total = 0
    for r in want:
        p = found.get(r["sha256"])
        if p is None:
            continue
        doc = json.loads(p.read_text())
        rep = doc.get("reproduce") or {}
        cmd = rep.get("command") or r["command"]
        body = {
            "about": "Every published five-year figure of one published run, with every quantile the full run stores (statewide: P5 to P95 in steps "
                     "of 5; counties and districts: P10, P50, P90). Written by tools/repro_quantiles.py build from the full run file, which is not "
                     "committed (over the 5 MB file limit). Each group is a JSON Pointer pattern of the full run (* = a list index); 'index' gives "
                     "the indexes, 'name' the county geoid, district or scenario, 'values' the quantiles in the order of 'quantiles'.",
            "run": {"label": r["label"], "record": r["record"], "run_id": doc.get("run_id"), "model_code_sha256": rep.get("model_code_sha256"),
                    "data_mode": rep.get("data_mode"), "command": cmd,
                    "offline_command": OFFLINE_PREFIX + cmd[len(LIVE_PREFIX):] if cmd and cmd.startswith(LIVE_PREFIX) else cmd,
                    "full_run_bytes": r["bytes"], "full_run_sha256": r["sha256"]},
            "figures": grouped(doc),
        }
        text = json.dumps(body, indent=None, separators=(",", ":"), sort_keys=False) + "\n"
        # one group per line, so a reader (and a diff) can find a figure
        text = text.replace(',"/', ',\n"/').replace('{"/', '{\n"/')
        (OUT / f"{r['label']}.json").write_text(text)
        total += len(text.encode())
    # D-536 follow-up: the folder is not listed (a held-back state's file there is sealed), so a quantile file of a run
    # no longer published is not removed here; delete it by name with its decision row
    print(f"repro-quantiles: {len(want) - len(missing)} runs, {total / 1e6:.2f} MB in {OUT.relative_to(ROOT)}"
          + (f"; missing: {', '.join(missing)}" if missing else ""))
    return 0


def current_law(ptr: str) -> bool:
    """A current-law figure (no reform): the statewide and county baseline and each district's baseline."""
    return ptr.startswith("/baseline/") or ptr.endswith("/baseline_homes_permitted_five_year")


def figures_sha256(doc: dict) -> str:
    """SHA-256 of every figure and quantile of a run (canonical JSON): the measured offline result's fingerprint."""
    return hashlib.sha256(json.dumps(figures(doc), sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def load(label: str) -> dict:
    return json.loads((OUT / f"{label}.json").read_text())


def _body(cmd: str | None) -> str | None:
    if not cmd:
        return None
    for p in (LIVE_PREFIX, OFFLINE_PREFIX, "make setup && make data FIXTURES=1 && "):
        if cmd.startswith(p):
            return cmd[len(p):]
    return cmd


def check(path: Path, label: str | None, tolerance: float, offline: bool = False) -> int:
    doc = json.loads(path.read_text())
    if label is None:
        body = _body((doc.get("reproduce") or {}).get("command"))
        hits = [lab for lab in sorted(r["label"] for r in published()) if (OUT / f"{lab}.json").is_file() and _body(load(lab)["run"]["command"]) == body]
        if not hits:
            print(f"repro-check: no published run has the model command `{body}`; name one with --label", file=sys.stderr)
            return 2
        label = hits[0]
    ref = load(label)
    pub, new = ungroup(ref["figures"]), figures(doc)
    same = diff = absent = 0
    worst = (0.0, "", "", 0, 0)
    for ptr, q in pub.items():
        if ptr not in new:
            absent += 1
            continue
        for k, v in q.items():
            w = new[ptr].get(k)
            if w == v:
                same += 1
                continue
            diff += 1
            rel = abs((w or 0) - v) / max(abs(v), 1)
            if rel > worst[0]:
                worst = (rel, ptr, k, v, w)
    mode = (doc.get("reproduce") or {}).get("data_mode")
    print(f"repro-check: {path} against {OUT.relative_to(ROOT)}/{label}.json (published run {ref['run']['run_id']}; this run's data mode: {mode})")
    print(f"  {same:,} quantiles identical, {diff:,} differ, {absent:,} published figures not in this run")
    if diff and not offline:
        print(f"  largest relative difference {worst[0]:.4%}: {worst[1]} {worst[2]} published {worst[3]:,} rerun {worst[4]:,}")
    if offline and not (diff == 0 and absent == 0):
        return _check_offline(doc, label, pub, new, absent)
    ok = absent == 0 and (diff == 0 or worst[0] <= tolerance)
    print("  result: " + ("identical" if diff == 0 and absent == 0 else f"within {tolerance:.2%}" if ok else "differs"))
    return 0 if ok else 1


def _check_offline(doc: dict, label: str, pub: dict, new: dict, absent: int) -> int:
    rec_path = ROOT / "validation/repro/offline_record.json"
    rec = json.loads(rec_path.read_text())
    run = next((r for r in rec["runs"] if r["label"] == label), None)
    if run is None:
        print(f"  result: {label} has no offline route ({rec_path.relative_to(ROOT)}: {rec['other_states']})")
        return 2
    law = [p for p in pub if current_law(p)]
    law_same = sum(pub[p] == new.get(p) for p in law)
    print(f"  current law: {law_same:,} of {len(law):,} figures identical to the published run (every quantile)")
    same_as_measured = figures_sha256(doc) == run["offline_figures_sha256"]
    print(f"  every figure {'equals' if same_as_measured else 'does NOT equal'} the measured offline result "
          f"(largest statewide reform difference from the published run {run['largest_statewide_reform_p50_difference']:.2%}; "
          f"reason: {rec_path.relative_to(ROOT)}, \"reason\")")
    ok = absent == 0 and law_same == len(law) and same_as_measured
    print("  result: " + ("offline route reproduced" if ok else "differs from the measured offline result"))
    return 0 if ok else 1


def _ptr_get(doc, ptr: str):
    node = doc
    for p in ptr.split("/")[1:]:
        p = p.replace("~1", "/").replace("~0", "~")
        node = node[int(p)] if isinstance(node, list) else node[p]
    return node


def verify() -> list[str]:
    """Problems: a published run without its quantile file, a file for another SHA-256, or a value that disagrees with
    the committed extract at the same pointer. Reads committed files only."""
    problems = []
    want = published()
    # D-536 follow-up: files are read by the published runs' labels only; the folder is never listed
    for r in want:
        f = OUT / f"{r['label']}.json"
        if not f.exists():
            problems.append(f"{r['label']}: no quantile file (run `make repro-quantiles` with the full runs under outputs/)")
            continue
        q = json.loads(f.read_text())
        if q["run"]["full_run_sha256"] != r["sha256"]:
            problems.append(f"{r['label']}: quantile file is for full run {q['run']['full_run_sha256'][:12]}, the published run is {r['sha256'][:12]}")
            continue
        if q["run"]["run_id"] != r["run_id"]:
            problems.append(f"{r['label']}: run ID {q['run']['run_id']} is not the published {r['run_id']}")
        if not r["record"].startswith("docs/"):
            continue
        ext = json.loads((ROOT / r["record"]).read_text())
        for ptr, qs in ungroup(q["figures"]).items():
            try:
                node = _ptr_get(ext, ptr)
            except (KeyError, IndexError, ValueError, TypeError):
                continue  # the extract keeps only the fields the briefs read
            for k, v in _qs(node).items() if isinstance(node, dict) else []:
                if qs.get(k) != v:
                    problems.append(f"{r['label']}: {ptr} {k} is {qs.get(k)} here and {v} in {r['record']}")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--search", type=Path, nargs="*", default=[ROOT / "outputs"], help="folders holding the full run files")
    b.add_argument("--allow-missing", action="store_true")
    c = sub.add_parser("check")
    c.add_argument("run", type=Path)
    c.add_argument("--label")
    c.add_argument("--tolerance", type=float, default=0.0)
    c.add_argument("--offline", action="store_true", help="a run made from the committed extracts: compare with the measured offline result")
    sub.add_parser("verify")
    a = ap.parse_args()
    if a.cmd == "build":
        return build(a.search, a.allow_missing)
    if a.cmd == "check":
        return check(a.run, a.label, a.tolerance, a.offline)
    probs = verify()
    for p in probs:
        print(p)
    print(f"repro-quantiles verify: {'ok' if not probs else f'{len(probs)} problems'}")
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
