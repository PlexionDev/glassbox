"""Phase B (D-288): before/after diff of run files, freeze-3 code against the shared-lot code, same data and seed.

Usage: python tools/phaseb_before_after.py <scratch_dir> <out_json> <out_md>
<scratch_dir>/runs, /econ and /states hold <case>.before/run_<fips>.json and <case>.after/run_<fips>.json; /retro holds
<case>.before, <case>.after (registered command, both codes) and <case>.diag (after, --shared-lots-diagnostic). Reproduce metadata (run id, code
hashes, commands, timings) is set aside; every other leaf is compared exactly.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SKIP = {"reproduce", "run_id", "scenario_ms", "timings_ms", "timing_ms", "runtime_seconds", "profile"}
SINGLE = {"pa_hb2185": "HB 2185 (missing middle, unit cap 4, market parking: one lever)", "pa_current": "Pennsylvania current law and the five benchmark presets (each one lever)",
          "nh_current": "New Hampshire current law and the five benchmark presets (each one lever)"}
COMBINED = {"pa_hb2186": "HB 2186 (every ADU type)", "pa_sb1346": "SB 1346 (every ADU type on the lots it reaches, plus the 14-day clause)",
            "nh_alltypes": "New Hampshire, every ADU type (the NH starter ADU bill's setting)"}


def leaves(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            if k in SKIP:
                continue
            yield from leaves(v, f"{path}.{k}" if path else k)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            key = v.get("geoid") or v.get("district") or v.get("name") if isinstance(v, dict) else None
            yield from leaves(v, f"{path}[{key if key is not None else i}]")
    else:
        yield path, x


def diff(a: dict, b: dict) -> list[dict]:
    la, lb = dict(leaves(a)), dict(leaves(b))
    out = []
    for k in sorted(set(la) | set(lb)):
        if la.get(k, "<absent>") != lb.get(k, "<absent>"):
            out.append({"path": k, "before": la.get(k, "<absent>"), "after": lb.get(k, "<absent>")})
    return out


def run_file(d: Path) -> dict:
    fs = sorted(d.glob("run_*.json"))
    if len(fs) != 1:
        raise SystemExit(f"{d}: expected one run file, found {len(fs)}")
    return json.loads(fs[0].read_text())


def p50(r: dict) -> float | None:
    a = r.get("adu_all_types_scenario")
    return a["increment_vs_baseline"]["five_year_total"] if a else None


def main() -> int:
    root, out_json, out_md = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    runs = root / "runs"
    res = {"decision": "D-288", "about": "Phase B before/after: every run-file figure that differs between the freeze-3 code (origin/phase3/cross-validation 9958878f) and the shared-lot code (stageB/shared-lots), same data, seed and draws; --sensitivity skip; reproduce metadata set aside. Not yet approved: published briefs and bundles are not regenerated (Paul approves this list first).",
           "single_lever": {}, "combined": {}}
    for case, label in {**SINGLE, **COMBINED}.items():
        b, a = runs / f"{case}.before", runs / f"{case}.after"
        if not b.exists() or not a.exists():
            continue
        d = diff(run_file(b), run_file(a))
        if case in SINGLE:
            res["single_lever"][case] = {"label": label, "identical": not d, "differences": d}
        else:
            res["combined"][case] = {"label": label, "changed_values": len(d), "differences": d}
    econ = {}
    for case in ("pa_hb2186", "pa_sb1346"):
        b, a = root / "econ" / f"{case}.before", root / "econ" / f"{case}.after"
        if b.exists() and a.exists():
            d = diff(run_file(b), run_file(a))
            econ[case] = {"label": COMBINED[case] + ", app bundle setting (--economy typical: three economies)", "changed_values": len(d), "differences": d}
    res["combined_app_bundle_runs"] = econ
    states = {}
    for b in sorted((root / "states").glob("s*.before")):
        st = b.name[1:3]
        a = root / "states" / f"s{st}.after"
        if not a.exists() or not list(b.glob("run_*.json")) or not list(a.glob("run_*.json")):
            states[st] = {"status": "no run file (state not run on both codes)"}
            continue
        rb, ra = run_file(b), run_file(a)
        d = diff(rb, ra)
        other = [x for x in d if not x["path"].startswith(("adu_all_types_scenario", "district_increments"))]
        tb, ta = p50(rb), p50(ra)
        states[st] = {"all_types_five_year_before": {k: tb[k] for k in ("p10", "p50", "p90")} if tb else None,
                      "all_types_five_year_after": {k: ta[k] for k in ("p10", "p50", "p90")} if ta else None,
                      "p50_change_pct": round(100 * (ta["p50"] / tb["p50"] - 1), 2) if tb and ta and tb["p50"] else None,
                      "changed_values": len(d), "changes_outside_all_types_and_districts": other}
    res["all_states_all_types_live_1000_draws"] = {"about": "every state with --live (1,000 draws, the judge sweep's setting) and --adu-headline all_types; diagnostic scale, not published figures", "states": states}
    retro = {}
    for b in sorted((root / "retro").glob("*.before")):
        c = b.name[:-7]
        a, g = root / "retro" / f"{c}.after", root / "retro" / f"{c}.diag"
        try:
            rb, ra, rg = run_file(b), run_file(a), run_file(g)
        except SystemExit as e:
            retro[c] = {"status": str(e)}
            continue
        diag = None
        for blk in (rg.get("place") or {}).values() if isinstance(rg.get("place"), dict) else []:
            if isinstance(blk, dict) and "shared_lots_diagnostic" in blk:
                diag = blk
        rec = json.loads((Path(__file__).resolve().parents[1] / f"validation/retrocasts/{c}/quantiles.json").read_text())["forecast"]["registered_80pct"]
        retro[c] = {"label": "diagnostic only (D-288): the registered record is frozen and unchanged",
                    "registered_record_80pct": rec,
                    "current_code_registered_command_identical_before_after": not diff(rb, ra),
                    "diagnostic_flag_changes_only_its_block": all(x["path"].startswith("place.structure_2_4.shared_lots_diagnostic") for x in diff(ra, rg)),
                    "current_code_with_reform_five_year_total": (diag or {}).get("with_reform_five_year_total"),
                    "shared_lots_diagnostic": (diag or {}).get("shared_lots_diagnostic")}
    res["retrocast_diagnostics"] = retro
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    lines = ["# Phase B before/after (D-288)", "", res["about"], "", "## Single-lever runs", ""]
    for c, r in res["single_lever"].items():
        lines.append(f"- {r['label']}: {'identical' if r['identical'] else str(len(r['differences'])) + ' differences'}")
    lines += ["", "## Combined results", ""]
    for c, r in res["combined"].items():
        lines += [f"### {r['label']}", "", f"{r['changed_values']} values change. Five-year totals and parts (P10 / P50 / P90):", "", "| Figure | Before | After |", "|---|---|---|"]
        for x in r["differences"]:
            p = x["path"]
            if p.startswith("adu_all_types_scenario.increment_vs_baseline.five_year_total.p") and "quantiles" not in p or p.startswith("adu_all_types_scenario.parts."):
                lines.append(f"| {p} | {x['before']} | {x['after']} |")
        lines.append("")
    for c, r in res["combined"].items():
        d = r["differences"]
        cty = [x for x in d if ".counties[" in x["path"] and x["path"].endswith("five_year_total.p50")]
        dis = [x for x in d if "homes_added_five_year.adu_all_types.homes_added_five_year.p50" in x["path"]]
        lines += [f"- {r['label']}: {len(cty)} county medians and {len(dis)} district medians change"
                  + (f", largest {max(abs(x['after'] - x['before']) for x in cty + dis)} homes" if cty + dis else "") + "."]
    lines += ["", "District medians can move either way by a home: each district's range is a quantile of its own draws, and the package lowers every county-draw while the order of draws shifts.", "",
              "## App bundle runs (--economy typical)", ""]
    for c, r in res["combined_app_bundle_runs"].items():
        lines.append(f"- {r['label']}: {r['changed_values']} values change (the changes above, under each of the three economies).")
    st = res["all_states_all_types_live_1000_draws"]["states"]
    ok = {k: v for k, v in st.items() if v.get("p50_change_pct") is not None}
    lines += ["", "## Every state, all ADU types (1,000 draws, diagnostic scale)", "", "| State | P50 before | P50 after | Change |", "|---|---|---|---|"]
    for k, v in sorted(ok.items(), key=lambda kv: kv[1]["p50_change_pct"]):
        lines.append(f"| {k} | {v['all_types_five_year_before']['p50']} | {v['all_types_five_year_after']['p50']} | {v['p50_change_pct']}% |")
    other = [k for k, v in st.items() if v.get("changes_outside_all_types_and_districts")]
    lines += ["", f"Changes outside the all-types block and its district rows: {'none' if not other else ', '.join(other)}.", "", "## Retrocasts (diagnostic only; records frozen)", ""]
    for c, r in res["retrocast_diagnostics"].items():
        if "status" in r:
            lines.append(f"- {c}: {r['status']}")
            continue
        if not r.get("shared_lots_diagnostic") or not r.get("current_code_with_reform_five_year_total"):
            lines.append(f"- {c}: no diagnostic block found")
            continue
        g = r["shared_lots_diagnostic"]["with_reform_five_year_total"]
        cur = r["current_code_with_reform_five_year_total"]
        lines.append(f"- {c}: registered record {r['registered_record_80pct']['p50']} (frozen); today's code, record command {cur['p50']} (identical before and after: {r['current_code_registered_command_identical_before_after']}; the diagnostic flag changes only its own block: {r['diagnostic_flag_changes_only_its_block']}); shared-lot diagnostic {g['p50']} ({g['p10']} to {g['p90']}).")
    lines += ["", "Raleigh (blind test) uses the same components but was not run: blind-test results stay untouched."]
    out_md.write_text("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
