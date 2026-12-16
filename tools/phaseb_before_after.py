"""Phase B final before/after list (D-292): every published figure that changed, freeze-3 against the regenerated files.

What:   `build` compares every published JSON file (docs/generated/runs, app/public/bundles, bills/results,
        bills/definitions) as committed at the freeze-3 commit given by --before against the same file in the working
        tree after regeneration (D-292), number by number (JSON Pointer per value; reproduce metadata and timings set
        aside). It writes validation/phaseB/before_after.json and .md: a summary table first, then the full list.
        The retrocast section is diagnostic, not a published result and not a score: for Portland and Minneapolis it
        shows the record, today's code without Phase B (the record's command), today's code with Phase B
        (--shared-lots-diagnostic, J5) and the split of the difference (code changes since the record, then J5).
        The retrocast run extracts are copied into validation/phaseB/retro/ (--retro names the folder holding
        <case>.after/run_*.json and <case>.diag/run_*.json). The every-state section is carried from the D-288 list
        (diagnostic scale, 1,000 draws; model code, CLI and assumptions unchanged since), read from --states-from.
        `check` (R14 for this list) re-reads every number in the Markdown tables from its source: each figure row
        names its file and pointer and is re-resolved in git (freeze-3) and on disk (new); retrocast rows are re-read
        from the record and the extracts; state rows from the D-288 list; differences and percents are recomputed.
Usage:  uv run --frozen python tools/phaseb_before_after.py build --before <commit> --retro <dir> --states-from <commit>
        uv run --frozen python tools/phaseb_before_after.py check
"""
from __future__ import annotations

import argparse
import glob
import json
import re
import subprocess
from pathlib import Path

try:
    from tools.published_names import held_back
except ImportError:  # run as a script (python tools/<name>.py)
    from published_names import held_back

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "validation/phaseB"
PUBLISHED = ("docs/generated/runs", "app/public/bundles", "bills/results", "bills/definitions")
SKIP = {"reproduce", "run_id", "scenario_ms", "timings_ms", "timing_ms", "runtime_seconds", "profile", "generated_at", "built_at"}
CASES = {"portland_rip_2020": "Portland (Residential Infill Project, 2020)", "mpls_2040_2019": "Minneapolis (2040 Plan, 2019)"}
DIAG = "diagnostic, not a published result and not a score"
META = "/_extract/full_run_bytes"  # the byte size of the full run an extract was cut from: file metadata, not a figure
SINGLE_FILES = {"docs/generated/runs/pa.json", "docs/generated/runs/nh.json", "docs/generated/runs/pa_hb2185.json", "docs/generated/runs/pa_levers.json",
                "docs/generated/runs/lever_pins_42.json", "docs/generated/runs/pa_hb2185_reach_uncertain.json"}
FIGS = (("HB 2186, all ADU types, five-year P50 (brief run)", "docs/generated/runs/pa_hb2186.json", "/adu_all_types_scenario/increment_vs_baseline/five_year_total/p50"),
        ("SB 1346, all ADU types, five-year P50 (brief run)", "docs/generated/runs/pa_sb1346.json", "/adu_all_types_scenario/increment_vs_baseline/five_year_total/p50"),
        ("HB 2186, all ADU types, five-year P50 (bill results file)", "bills/results/pa_adu_runs.json", "/runs/HB 2186/total/p50"),
        ("SB 1346, all ADU types, five-year P50 (bill results file)", "bills/results/pa_adu_runs.json", "/runs/SB 1346/total/p50"))


def git_show(ref: str, path: str) -> str:
    return subprocess.run(["git", "show", f"{ref}:{path}"], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def git_files(ref: str) -> list[str]:
    out = subprocess.run(["git", "ls-tree", "-r", "--name-only", ref, "--", *PUBLISHED], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [x for x in out.split("\n") if x.endswith(".json")]


def esc(k) -> str:
    return str(k).replace("~", "~0").replace("/", "~1")


def numbers(x, ptr=""):
    if isinstance(x, dict):
        for k, v in x.items():
            if k not in SKIP:
                yield from numbers(v, f"{ptr}/{esc(k)}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from numbers(v, f"{ptr}/{i}")
    elif isinstance(x, (int, float)) and not isinstance(x, bool):
        yield ptr, x


def resolve(doc, ptr: str):
    for t in ptr.split("/")[1:]:
        t = t.replace("~1", "/").replace("~0", "~")
        doc = doc[int(t)] if isinstance(doc, list) else doc[t]
    return doc


def pct(b, a):
    return None if not b else round(100 * (a - b) / b, 2)


def diff(x, y):
    return round(y - x, 6)


def group(f: str, ptr: str) -> str:
    if "/counties/" in ptr or "/places/county/" in f:
        return "county"
    if "district" in ptr or any(f"/places/{c}/" in f for c in ("house", "senate", "congress")):
        return "district"
    return "state"


def build(a) -> int:
    ref = a.before
    files = sorted(set(git_files(ref)) | {str(q.relative_to(ROOT)) for d in PUBLISHED for q in (ROOT / d).rglob("*.json")})
    files = [f for f in files if not (f.startswith("docs/generated/runs/") and held_back(f))]  # D-536 follow-up: sealed
    rows, added, removed, same = [], [], [], 0
    for f in files:
        try:
            b = json.loads(git_show(ref, f))
        except subprocess.CalledProcessError:
            added.append(f)
            continue
        if not (ROOT / f).exists():
            removed.append(f)
            continue
        nb, na = dict(numbers(b)), dict(numbers(json.loads((ROOT / f).read_text())))
        ch = [(q, nb.get(q), na.get(q)) for q in sorted(set(nb) | set(na)) if nb.get(q) != na.get(q)]
        same += not ch
        for q, x, y in ch:
            rows.append({"file": f, "pointer": q, "freeze3": x, "new": y, "difference": None if x is None or y is None else diff(x, y),
                         "percent": None if x is None or y is None else pct(x, y), "group": group(f, q)})
    head = []
    for lab, f, q in FIGS:
        x, y = resolve(json.loads(git_show(ref, f)), q), resolve(json.loads((ROOT / f).read_text()), q)
        head.append({"label": lab, "file": f, "pointer": q, "freeze3": x, "new": y, "difference": diff(x, y), "percent": pct(x, y)})
    loc = [r for r in rows if r["group"] in ("county", "district") and r["pointer"].endswith("/p50") and r["difference"] is not None]
    nh = [r for r in rows if r["file"].startswith(("docs/generated/runs/nh", "app/public/bundles/nh")) and not r["pointer"].endswith(META)]
    single = [r for r in rows if r["file"] in SINGLE_FILES and not r["pointer"].endswith(META)]
    meta = [r for r in rows if r["pointer"].endswith(META)]
    states = json.loads(git_show(a.states_from, "validation/phaseB/before_after.json"))["all_states_all_types_live_1000_draws"]["states"]
    st = {k: v for k, v in states.items() if v.get("p50_change_pct") is not None}
    retro = {}
    (OUT / "retro").mkdir(parents=True, exist_ok=True)
    for c, name in CASES.items():
        ext = {}
        for v in ("after", "diag"):
            src = glob.glob(str(Path(a.retro) / f"{c}.{v}" / "run_*.json"))
            if len(src) != 1:
                raise SystemExit(f"{c}.{v}: expected one run file in {a.retro}")
            r = json.loads(Path(src[0]).read_text())
            ext[v] = {"about": f"Extract of the {c} retrocast run on today's code ({'the record command' if v == 'after' else 'the record command with --shared-lots-diagnostic'}): {DIAG}",
                      "run_id": r["run_id"], "reproduce": r["reproduce"], "place_structure_2_4": r["place"]["structure_2_4"]}
            (OUT / "retro" / f"{c}.{v}.json").write_text(json.dumps(ext[v], indent=1, ensure_ascii=False) + "\n")
        rec = json.loads((ROOT / f"validation/retrocasts/{c}/quantiles.json").read_text())["forecast"]["registered_80pct"]
        nob = ext["after"]["place_structure_2_4"]["with_reform_five_year_total"]
        wb = ext["diag"]["place_structure_2_4"]["shared_lots_diagnostic"]["with_reform_five_year_total"]
        split = {k: {"total": wb[k] - rec[k], "from_code_changes_since_record": nob[k] - rec[k], "from_j5": wb[k] - nob[k]} for k in ("p10", "p50", "p90")}
        assert all(s["total"] == s["from_code_changes_since_record"] + s["from_j5"] for s in split.values())
        retro[c] = {"label": f"{name}: {DIAG}", "record": rec, "today_without_phase_b": {k: nob[k] for k in ("p10", "p50", "p90")},
                    "today_with_phase_b_j5": {k: wb[k] for k in ("p10", "p50", "p90")},
                    "diagnostic_flag_leaves_record_figure_unchanged": ext["diag"]["place_structure_2_4"]["with_reform_five_year_total"] == nob, "split": split}
    res = {"decision": "D-292 (the final list of D-288)",
           "about": (f"Final Phase B before/after: every published figure that changed, freeze-3 (as committed at {ref[:8]}, before regeneration) "
                     "against the files regenerated from the merged code (D-292). Compared value by value; reproduce metadata and timings set aside."),
           "before_commit": ref, "files_compared": len(files) - len(added) - len(removed), "files_unchanged": same, "files_added": added, "files_removed": removed,
           "summary": head,
           "county_district_p50_changes": {"count": len(loc), "min": min((r["difference"] for r in loc), default=0), "max": max((r["difference"] for r in loc), default=0)},
           "nh_changed_values": sum(r["freeze3"] is not None and r["new"] is not None for r in nh), "nh_added_values": sum(r["freeze3"] is None for r in nh), "single_lever_files": sorted(SINGLE_FILES), "single_lever_changed_values": len(single), "file_size_values_changed": len(meta),
           "states_diagnostic": {"about": "carried from the D-288 list (every state, --live, 1,000 draws, all ADU types): diagnostic scale, not published figures; model code, CLI and assumptions unchanged since",
                                 "from_commit": a.states_from, "min_pct": min(v["p50_change_pct"] for v in st.values()), "max_pct": max(v["p50_change_pct"] for v in st.values()),
                                 "states": {k: {"before": v["all_types_five_year_before"]["p50"], "after": v["all_types_five_year_after"]["p50"], "pct": v["p50_change_pct"]} for k, v in st.items()}},
           "retrocast_diagnostics": retro, "changes": rows}
    (OUT / "before_after.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    (OUT / "before_after.md").write_text(render(res))
    return 0


def n(x) -> str:
    return "" if x is None else (f"{x:,}" if isinstance(x, int) else repr(x))  # floats exactly, so the check re-reads them


def p(x) -> str:
    return "" if x is None else f"{x}%"


def render(r: dict) -> str:
    L = ["# Phase B before/after, final (D-292)", "", r["about"], "",
         f"Published files compared: {n(r['files_compared'])}; unchanged: {n(r['files_unchanged'])}. Added: {', '.join(r['files_added']) or 'none'}. Removed: {', '.join(r['files_removed']) or 'none'}.", "",
         "## Summary", "", "| Figure | File | Pointer | Freeze-3 | New | Difference | Percent |", "|---|---|---|---|---|---|---|"]
    for h in r["summary"]:
        L.append(f"| {h['label']} | {h['file']} | {h['pointer']} | {n(h['freeze3'])} | {n(h['new'])} | {n(h['difference'])} | {p(h['percent'])} |")
    cd, sd = r["county_district_p50_changes"], r["states_diagnostic"]
    L += ["", "| Group | Result |", "|---|---|",
          f"| Counties and districts (medians) | {n(cd['count'])} change; difference from {n(cd['min'])} to {n(cd['max'])} homes |",
          f"| States, all ADU types (diagnostic scale, carried from the D-288 list) | {p(sd['min_pct'])} to {p(sd['max_pct'])} |",
          f"| New Hampshire published files | {n(r['nh_changed_values'])} figures change; {n(r['nh_added_values'])} values added (the single-stair site-feasibility line's quantile set) |",
          f"| Single-lever published files ({', '.join(f.split('/')[-1] for f in r['single_lever_files'])}) | {n(r['single_lever_changed_values'])} figures change |",
          f"| File-size metadata (_extract/full_run_bytes, in the full list) | {n(r['file_size_values_changed'])} values change |", "",
          "A blank Freeze-3 or New cell means the value is not in that file: run extracts keep only the paths their briefs cite, so the all-types parts now cite the shared-lot parts, "
          "and every line in the app bundles now carries the full quantile set (P05 to P95), so the ADU type lines and New Hampshire's site-feasibility line gain values.", "",
          "## Retrocasts: diagnostics", "",
          f"Each row is a {DIAG}. Registered records stay frozen. From the record to today's code without Phase B is the part from code changes since the record; "
          "the rest is J5 (these packages share no lots, so shared-lot removal contributes nothing). No published result pairs the parking repeal with missing middle.", "",
          "| Retrocast (diagnostic) | Quantile | Record | Today's code, without Phase B | Today's code, with Phase B (J5) | Split: from code changes since record | Split: from J5 | Total difference |",
          "|---|---|---|---|---|---|---|---|"]
    for x in r["retrocast_diagnostics"].values():
        for q in ("p50", "p10", "p90"):
            s = x["split"][q]
            L.append(f"| {x['label']} | {q.upper()} | {n(x['record'][q])} | {n(x['today_without_phase_b'][q])} | {n(x['today_with_phase_b_j5'][q])} | "
                     f"{n(s['from_code_changes_since_record'])} | {n(s['from_j5'])} | {n(s['total'])} |")
    L += ["", "Record: validation/retrocasts/(case)/quantiles.json, registered_80pct. Today's code: validation/phaseB/retro/(case).after.json and (case).diag.json, "
          "each run with its record's command, seed and draw count (with the override-settings label that D-252 requires of these overlays).", "",
          "## States, all ADU types (diagnostic scale, carried from the D-288 list)", "", "| State FIPS | P50 freeze-3 code | P50 Phase B | Percent |", "|---|---|---|---|"]
    for k, v in sorted(sd["states"].items(), key=lambda kv: (kv[1]["pct"], kv[0])):
        L.append(f"| {k} | {n(v['before'])} | {n(v['after'])} | {p(v['pct'])} |")
    L += ["", "## Full list", "", "| File | Pointer | Freeze-3 | New | Difference | Percent |", "|---|---|---|---|---|---|"]
    for x in r["changes"]:
        L.append(f"| {x['file']} | {x['pointer']} | {n(x['freeze3'])} | {n(x['new'])} | {n(x['difference'])} | {p(x['percent'])} |")
    return "\n".join(L) + "\n"


def check(_a) -> int:
    """R14 for this list: every number in the Markdown tables re-read from its source and recomputed."""
    r = json.loads((OUT / "before_after.json").read_text())
    ref, cache, bad, seen, sec = r["before_commit"], {}, [], 0, ""

    def doc(where, f):
        if (where, f) not in cache:
            cache[(where, f)] = json.loads(git_show(ref, f) if where == "b" else (ROOT / f).read_text())
        return cache[(where, f)]

    def get(where, f, q):
        try:
            return resolve(doc(where, f), q)
        except (KeyError, IndexError):
            return None

    states = json.loads(git_show(r["states_diagnostic"]["from_commit"], "validation/phaseB/before_after.json"))["all_states_all_types_live_1000_draws"]["states"]
    num = lambda s: None if s == "" else float(s.replace(",", "").rstrip("%"))
    for line in (OUT / "before_after.md").read_text().split("\n"):
        if line.startswith("## "):
            sec = line
        if not line.startswith("| ") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        try:
            if sec in ("## Summary", "## Full list") and len(cells) >= 6 and cells[-6].startswith(("docs/", "app/", "bills/")):
                f, q, fb, fa, fd, fp = cells[-6:]
                x, y = (get("b", f, q), get("a", f, q))
                both = x is not None and y is not None
                ok = (num(fb) == x and num(fa) == y and num(fd) == (diff(x, y) if both else None) and num(fp) == (pct(x, y) if both else None)) and (x, y) != (None, None)
            elif sec.startswith("## Retrocasts") and len(cells) == 8 and cells[1] in ("P10", "P50", "P90"):
                c = next(k for k, v in CASES.items() if cells[0].startswith(v))
                q = cells[1].lower()
                rec = json.loads((ROOT / f"validation/retrocasts/{c}/quantiles.json").read_text())["forecast"]["registered_80pct"][q]
                ex = lambda v: json.loads((OUT / "retro" / f"{c}.{v}.json").read_text())["place_structure_2_4"]
                nob, wb = ex("after")["with_reform_five_year_total"][q], ex("diag")["shared_lots_diagnostic"]["with_reform_five_year_total"][q]
                ok = [num(v) for v in cells[2:]] == [rec, nob, wb, nob - rec, wb - nob, wb - rec] and DIAG in cells[0]
            elif sec.startswith("## States") and re.fullmatch(r"\d\d", cells[0]):
                s = states[cells[0]]
                ok = [num(v) for v in cells[1:]] == [s["all_types_five_year_before"]["p50"], s["all_types_five_year_after"]["p50"], s["p50_change_pct"]]
            else:
                continue
        except (KeyError, IndexError, ValueError, StopIteration, subprocess.CalledProcessError) as e:
            ok, line = False, f"{line}  ({e!r})"
        seen += 1
        if not ok:
            bad.append(line)
    # The group lines of the summary, recomputed from the full list.
    rows = r["changes"]
    loc = [x["difference"] for x in rows if x["group"] in ("county", "district") and x["pointer"].endswith("/p50") and x["difference"] is not None]
    if r["county_district_p50_changes"] != {"count": len(loc), "min": min(loc, default=0), "max": max(loc, default=0)}:
        bad.append("county/district summary")
    if r["single_lever_changed_values"] != sum(x["file"] in SINGLE_FILES and not x["pointer"].endswith(META) for x in rows):
        bad.append("single-lever summary")
    for b in bad[:20]:
        print("MISMATCH", b)
    print(f"phaseb before/after check: {seen} table rows re-read from their sources, {len(bad)} mismatches")
    return 1 if bad or not seen else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    b = sp.add_parser("build")
    b.add_argument("--before", required=True)
    b.add_argument("--retro", required=True)
    b.add_argument("--states-from", required=True)
    sp.add_parser("check")
    a = ap.parse_args()
    return build(a) if a.cmd == "build" else check(a)


if __name__ == "__main__":
    raise SystemExit(main())
