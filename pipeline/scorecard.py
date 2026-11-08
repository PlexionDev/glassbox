"""Model scorecard (docs/TUNING-PROGRAM.md §1–§2): `make scorecard`.

What:   One table of every scorecard metric — range honesty (coverage), bias by county type, component
        accuracy, ADU uptake miss factor, retrocasts, placebos, transfer, internal consistency, napkin
        checks, speed and all-states health — each with its target, the measured value, a status
        (meets / misses / not yet measured) and the file it came from. Stamped with the run IDs of the
        state runs it read.
Why:    Tuning needs one place that shows every number against its aim, including the ones we have not
        measured yet (reported as such, never dropped). Targets are aims, not promises.
Inputs: validation/*.json (written by the validation scripts), outputs/run_<fips>.json and
        outputs/profile_<fips>.json (from `make app` or `node cli/run.ts`), validation/golden/status.json
        (from `make golden`), validation/calibration_card.json (scored retrocasts).
        validation/experiments/d207/eval_breakdowns.json (D-207 reporting rows: coverage and weighted interval
        score by horizon, county size, county type and cycle phase; not gating). Every coverage value is printed
        beside its target and band, e.g. "0.749 vs 80% target (band 70–90%)" (D-207).
Output: validation/scorecard.json and validation/scorecard.md; with --label X, also
        validation/scorecards/<X>.md (the per-stage record the program asks for).
Method: coverage of a leave-one-out error = share of held-out units whose error lies inside the
        10th–90th percentile of the other units' errors in the same class (that is how the model draws
        their ranges); bias = median signed error by county type; ratios as published by each check.
Usage:  uv run python -m pipeline.scorecard [--label stage-0]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path
from statistics import median

from pipeline.no_inspection import is_masked, mask_problems

ROOT = Path(__file__).resolve().parent.parent
V = ROOT / "validation"
OUT = ROOT / "outputs"
STATES = ("42", "33")  # demo states with full runs; more as the all-states check lands
if any(is_masked(s) for s in STATES):
    raise SystemExit("no-inspection state in the scorecard's run list (D-157)")


def _load(path: Path) -> dict | None:
    return json.loads(path.read_text()) if path.exists() else None


def _q(xs: list[float], p: float) -> float:
    s = sorted(xs)
    if not s:
        return math.nan
    k = (len(s) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def loo_coverage(rows: list[dict], key: str = "error", by: str = "class") -> dict:
    """Share of units whose error lies inside the P10–P90 of the other units' errors in the same class."""
    out, hits_all, n_all = {}, 0, 0
    for cls in sorted({r[by] for r in rows}):
        errs = [r[key] for r in rows if r[by] == cls and r.get(key) is not None]
        if len(errs) < 5:
            continue
        hits = sum(_q(errs[:i] + errs[i + 1:], 0.1) <= e <= _q(errs[:i] + errs[i + 1:], 0.9) for i, e in enumerate(errs))
        out[cls] = {"n": len(errs), "coverage": round(hits / len(errs), 3)}
        hits_all += hits
        n_all += len(errs)
    out["all"] = {"n": n_all, "coverage": round(hits_all / n_all, 3) if n_all else None}
    return out


def ranges_coverage(rows: list[dict], by: str = "class") -> dict:
    """E-119: share of held-out units inside production's own held-out 80% range (lot_count.production_ranges)."""
    out = {}
    for cls in sorted({r[by] for r in rows}):
        sub = [r for r in rows if r[by] == cls]
        out[cls] = {"n": len(sub), "coverage": round(sum(r["q10"] <= r["y"] <= r["q90"] for r in sub) / len(sub), 3)}
    out["all"] = {"n": len(rows), "coverage": round(sum(r["q10"] <= r["y"] <= r["q90"] for r in rows) / len(rows), 3) if rows else None}
    return out


def bias_by_class(rows: list[dict], key: str = "error", by: str = "class") -> dict:
    return {cls: {"n": len(v), "median_signed": round(median(v), 3)}
            for cls in sorted({r[by] for r in rows}) for v in [[r[key] for r in rows if r[by] == cls and r.get(key) is not None]] if v}


def cov_txt(v: float, level: int) -> str:
    """D-207 (Paul, 2026-10-19): a coverage figure printed exactly beside its target and band."""
    band = {80: "70–90%", 50: "40–60%"}[level]
    return f"{v:.3f} vs {level}% target (band {band})"


def status(value, lo=None, hi=None) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "not yet measured"
    ok = (lo is None or value >= lo) and (hi is None or value <= hi)
    return "meets" if ok else "misses"


def build() -> dict:
    rows: list[dict] = []

    def add(area: str, metric: str, target: str, value, st: str, source: str, detail=None, coverage_level: int | None = None):
        # D-207: coverage_level marks an 80% (or 50%) coverage figure, rendered beside its target and band
        rows.append({"area": area, "metric": metric, "target": target, "value": value, "status": st, "source": source, "detail": detail,
                     **({"coverage_level": coverage_level} if coverage_level else {})})

    lots = _load(V / "eligible_lots_validation.json")
    sigma = _load(V / "sigma_calibration.json")
    zoning = _load(V / "zoning_validation.json")
    fees = _load(V / "fee_validation.json")
    transfer = _load(V / "adu_transfer.json")
    rel_val = _load(V / "release_validation_states.json")
    golden = {m: g for m in ("fixtures", "live") if (g := _load(V / f"golden/status_{m}.json"))}
    retro = (_load(V / "calibration_card.json") or {}).get("retrocasts", [])  # scored cases (Stage C/E)

    # --- Range honesty: coverage of 80% ranges on held-out checks
    if lots:
        pr = lots["lot_count"].get("production_ranges")
        c = ranges_coverage(pr["hide_one_county"]) if pr else loo_coverage(lots["lot_count"]["errors"])
        add("Range honesty", "Eligible lots: held-out counties inside their 80% range" + (" (production's state-pooled ranges, E-119)" if pr else ""), "70–90%", c["all"]["coverage"],
            status(c["all"]["coverage"], 0.70, 0.90), "validation/eligible_lots_validation.json", c, coverage_level=80)
        c = loo_coverage(lots["lot_room"]["errors"])
        add("Range honesty", "Lot room: held-out counties inside their 80% range", "70–90%", c["all"]["coverage"],
            status(c["all"]["coverage"], 0.70, 0.90), "validation/eligible_lots_validation.json", c, coverage_level=80)
    if rel_val:
        for name, co in rel_val["cohorts"].items():
            if name == "55_64_to_65_74":
                continue  # placeholder pre-65 rate, not used by the model
            label = {"65_74_to_75_84": "owners 65–74 → 75–84", "75_plus_to_85_plus": "owners 75+ → 85+"}[name]
            ho = (rel_val.get("holdout") or {}).get("cohorts", {}).get(name)
            fr = (rel_val.get("holdout_fresh") or {}).get("cohorts", {}).get(name) or []
            if ho:  # E-128 (D-158): the 80% range production draws, per county; D-188: eight states pooled
                both = ho + fr
                cov = lambda rs: round(sum(r["lo80"] <= r["e"] <= r["hi80"] for r in rs) / len(rs), 3)
                v = cov(both)
                detail = {s: cov([r for r in both if r["state"] == s]) for s in sorted({r["state"] for r in both})}
                if fr:
                    detail = {"FL, OH, MN, AZ": cov(ho), "VT, NE, OK, NM": cov(fr), "by_state": detail}
                where = ("eight held-out states pooled (D-188): FL, OH, MN, AZ leave-one-state-out and VT, NE, OK, NM never in the fit" if fr
                         else "FL, OH, MN, AZ, leave-one-state-out; in the production fit since E-145")
                add("Range honesty", f"Releases, {label}: held-out counties inside the 80% range production draws ({where})",
                    "70–90%", v, status(v, 0.70, 0.90), "validation/release_validation_states.json", detail, coverage_level=80)
                continue
            v = co["share_of_counties_within_model_range"]
            add("Range honesty", f"Releases, {label}: fresh-state counties inside the model range (FL, OH, MN, AZ)",
                "70–90%", v, status(v, 0.70, 0.90), "validation/release_validation_states.json", co["by_state"], coverage_level=80)
    # Baseline: one benchmark table for the production model (E-058), so every baseline row reads the same file.
    bb = _load(V / "baseline_benchmarks.json")
    BB = "validation/baseline_benchmarks.json"
    # G0 (D-206, E-157): the primary figure uses origin-safe widths (rolling-origin pools: only outcomes observed by each
    # origin; origins 2016, 2018, 2019); the all-origin figure below uses later outcomes for the 2010-2014 widths.
    rb = _load(V / "baseline_benchmarks_rolling.json")
    if rb:
        m = rb["all"]["forecasters"]["model"]
        c = m["coverage_80"]
        add("Range honesty", f"Baseline: actual five-year county permits inside the 80% range, origin-safe widths (rolling-origin pools; origins "
            f"{', '.join(map(str, rb['settings']['origins']))})", "70–90%", c, status(c, 0.70, 0.90), "validation/baseline_benchmarks_rolling.json",
            {"se_by_state": m["coverage_80_se_by_state"], "by_origin": {o: x["forecasters"]["model"]["coverage_80"] for o, x in rb["by_origin"].items()}}, coverage_level=80)
        c = rb["statewide"]["coverage_80"]
        add("Range honesty", "Baseline: actual five-year state permits inside the 80% range, origin-safe widths (rolling-origin pools; rests on three "
            "start years, 2016, 2018 and 2019, whose errors are clustered by year, so the effective sample is small; D-220)", "70–90%", c,
            status(c, 0.70, 0.90), "validation/baseline_benchmarks_rolling.json", {"by_origin": rb["statewide"]["coverage_80_by_origin"]}, coverage_level=80)
        e159 = _load(V / "experiments/e159/result.json")
        if e159 is None:
            raise SystemExit("D-220: validation/experiments/e159/result.json is missing (the 2010-2020 state row reads it)")
        if e159:
            ov = e159["state_level_reported"]["overall"]["80"]
            add("Range honesty", "Baseline: actual five-year state permits inside the 80% range, start years 2010-2020 (E-159 champion rows; --loo widths), "
                "for information, not gating (D-220)", "70–90%", ov[0], "reported", "validation/experiments/e159/result.json", {"rows": ov[2]}, coverage_level=80)
    if bb:
        m = bb["all"]["forecasters"]["model"]
        c = m["coverage_80"]
        add("Range honesty", f"Baseline, all origins (shown beside; widths of origins 2010-2014 use LATER outcomes): actual five-year county permits inside the 80% range "
            f"(origins {', '.join(map(str, bb['settings']['origins']))})", "70–90%", c, "reported", BB,
            {"se_by_state": m["coverage_80_se_by_state"], "by_origin": {o: s["forecasters"]["model"]["coverage_80"] for o, s in bb["by_origin"].items()},
             "by_type": {k: v["forecasters"]["model"]["coverage_80"] for k, v in bb["by_type"].items()},
             "by_size_band": {k: v["forecasters"]["model"]["coverage_80"] for k, v in bb["by_size_band"].items()},
             "statewide": bb["statewide"]["coverage_80"], "statewide_by_origin": bb["statewide"]["coverage_80_by_origin"]}, coverage_level=80)
    else:
        add("Range honesty", "Baseline: held-out years inside the 80% range (back-test)", "70–90%", None, "not yet measured", "cli/baseline-backtest.ts")
    # D-345: E-189 (scored once, never edited): one partial year of 2026 county permits, report only (protocol v2:
    # INSUFFICIENT EVIDENCE by construction), so reported, never gating. Production publishes freeze-3's ranges since D-345.
    e189 = _load(V / "accuracy/e189_result.json")
    if e189:
        for arm, lab in (("freeze3", "freeze-3 ranges (published since D-345)"), ("d336", "D-336 county ranges (not published since D-345; E-189 read them inconsistent)")):
            a = e189["county"]["arms"][arm]
            add("Range honesty", f"Baseline, {lab}: 2026 year-to-date county permits (January to month {e189['month']}) inside the share-scaled 80% range "
                f"(E-189, one partial year, {e189['rows']['county']} counties in {e189['rows']['county_states']} states; not fully blind; protocol v2: INSUFFICIENT EVIDENCE by construction)",
                "70 to 90%", a["coverage80"], "reported", "validation/accuracy/e189_result.json", {"interval95": a["intervals95"].get("coverage80"), "wis": a["wis"]}, coverage_level=80)
    add("Range honesty", "ADU uptake: held-out counties inside the 80% range", "70–90%", None, "not yet measured",
        "Stage A item 1 (uptake ranges per county)")
    # D-207 (Paul, 2026-10-19): coverage and weighted interval score by horizon, county size, county type and cycle phase;
    # reporting rows (not gating), Washington, North Carolina, Michigan and Montana excluded (D-157).
    ev = _load(V / "experiments/d207/eval_breakdowns.json")
    if ev:
        names = {"horizon": "forecast horizon", "county_size": "county size (permits in the five years before the start year)",
                 "county_type": "county type", "cycle_phase": "cycle phase"}
        for dim, bins in ev["breakdowns"].items():
            for b in bins:
                add("Range honesty (D-207 breakdowns)", f"Baseline back-test, {names[dim]}: {b['bin']} (80% and 50% coverage, weighted interval score; "
                    f"WA, NC, MI, MT excluded; {b['n_obs']:,} rows, {b['n_independent_cases_states']} states)", "70–90% (reported, not gating)",
                    f"{cov_txt(b['coverage_80'], 80)}; 50%: {cov_txt(b['coverage_50'], 50)}; WIS {b['wis']['mean']:.3f} (SE {b['wis']['se']:.3f})",
                    "reported", "validation/experiments/d207/eval_breakdowns.json", b)

    # --- Bias by county type
    if lots:
        b = bias_by_class(lots["lot_count"]["errors"])
        worst = max(abs(x["median_signed"]) for x in b.values())
        add("Bias", "Eligible lots: median signed log error by county type", "within ±10% every type", round(worst, 3),
            status(worst, None, 0.10), "validation/eligible_lots_validation.json", b)
    if sigma:
        b = sigma["hide_one_county"]["by_class"]
        worst = max(abs(x["median_log_error"]) for x in b.values())
        add("Bias", "ADU uptake (California, hide-one-county): median signed log error by county type", "within ±10% every type",
            round(worst, 3), status(worst, None, math.log(1.1)), "validation/sigma_calibration.json",
            {k: {"n": x["n"], "median_signed_log": x["median_log_error"], "factor": round(math.exp(x["median_log_error"]), 2)} for k, x in b.items()})
    if bb:
        b = {k: v["forecasters"]["model"]["bias_median_signed"] for k, v in bb["by_type"].items()}
        worst = max(abs(x) for x in b.values())
        add("Bias", "Baseline: median signed log error by county type (back-test; + = model too low)", "within ±10% every type", round(worst, 3),
            status(worst, None, math.log(1.1)), BB, {"by_type": b, "by_origin": {o: x["model"] for o, x in bb["bias"]["by_origin"].items()},
                                                    "by_horizon_year": {h: x["median_signed"] for h, x in bb["bias"]["by_horizon_year_annual"].items()}})
        for metric, label in (("mean_abs_log_error", "mean absolute log error"), ("interval_score_80", "80% interval score")):
            vs = {k: v[metric] for k, v in bb["all"]["vs_model"].items() if v[metric]}
            loses = [k for k, x in vs.items() if x["verdict"] == "loses"]
            add("Component accuracy", f"Baseline vs simple benchmarks: {label}, five-year county totals (back-test, SE clustered by state)",
                "beats or ties every benchmark (else say so)", ", ".join(f"{x['verdict']} {k}" for k, x in vs.items()),
                "misses" if loses else "meets", BB,
                {"model": bb["all"]["forecasters"]["model"][metric], **{k: bb["all"]["forecasters"][k][metric] for k in vs},
                 "benchmark_minus_model": {k: [x["benchmark_minus_model"], x["se_clustered_by_state"], x["bootstrap_ci95"]] for k, x in vs.items()},
                 "statewide_median_error": bb["statewide"]["median_abs_log_error"]})

    # --- Component accuracy
    if lots:
        t = lots["lot_count"]["train_leave_one_out"]["all"]["typical_abs"]
        add("Component accuracy", "Eligible lots: typical (median absolute) hide-one-county error", "≤ 6%", t, status(t, None, 0.06),
            "validation/eligible_lots_validation.json",
            {"hide_one_state": lots["lot_count"]["train_hide_one_state"]["all"]["typical_abs"],
             "worst": lots["lot_count"]["train_leave_one_out"]["all"]["worst"]})
        t = lots["lot_room"]["train_leave_one_out"]["all"]["typical_abs"]
        add("Component accuracy", "Lot room: typical hide-one-county error (share points)", "report with worst cases", t, "reported",
            "validation/eligible_lots_validation.json", {"worst": lots["lot_room"]["train_leave_one_out"]["all"]["worst"]})
    if zoning:
        t = zoning["hide_one_state"]["all"]["typical_abs"]
        add("Component accuracy", "Zoning share (borrowed from siblings): typical hide-one-state error (share points)", "report with worst cases",
            t, "reported", "validation/zoning_validation.json", zoning["hide_one_state"])
    if fees:
        t = fees["complete_rows"]["summary"]["all"]["typical_abs"]
        add("Component accuracy", "Fees: typical hide-one-county error of the pooled fee prior, PA and TX tuning rows (USD per home; E-101)", "report with worst cases", t, "reported",
            "validation/fee_validation.json", {"n": fees["complete_rows"]["summary"]["all"]["n"], "note": fees.get("note")})

    # --- ADU uptake
    if sigma:
        t = sigma["hide_one_county"]["typical_abs_log_error"]
        f = round(math.exp(t), 2)
        add("ADU uptake", "Typical miss factor, hide-one-county (California tuning counties)", "≤ 1.8× (from ~2.4×)", f,
            status(f, None, 1.8), "validation/sigma_calibration.json",
            {"typical_abs_log": t, "p90_factor": round(math.exp(sigma["hide_one_county"]["p90_abs_log_error"]), 2)})

    # --- Retrocasts and placebos
    if retro:
        inside = [r["inside_80pct"] for r in retro]
        add("Retrocasts", f"Actual inside the 80% range (cases; share {cov_txt(sum(inside) / len(inside), 80)})", "most cases; direction right in all",
            f"{sum(inside)}/{len(inside)}", "reported", "validation/calibration_card.json",
            [{"case": r["case"], "label": r["label"], "inside_80pct": r["inside_80pct"], "log_error": r["log_error"]} for r in retro])
    else:
        add("Retrocasts", "Forecast vs actual reform effect, end to end", "inside 80% range in most; direction right in all", None,
            "not yet measured", "Stage C (harness in progress, D-063)")
    add("Placebos", "Effect at fake dates / untreated places", "near zero, inside noise", None, "not yet measured", "Stage C")

    # --- Transfer
    if transfer:
        # The scenario applies a transfer factor outside California, so observed ÷ modeled includes it. Since E-100
        # (D-137) each state's factor is pooled by county type; the row uses each state's LEAVE-ONE-STATE-OUT factor
        # (estimated without the state's own cells, validation/experiments/e100/cv.json), so the check stays out of
        # sample; the flat factor's mode (its yaml value) is used for any cell the E-100 file lacks.
        cv = _load(ROOT / "validation/experiments/e100/cv.json")
        loso = {(c["state"], c["type"]): c["pooled_loso_factor"] for c in (cv or {}).get("cv", {}).get("cells", [])}
        import yaml
        scen = yaml.safe_load((ROOT / "assumptions/scenarios.yaml").read_text())["parameters"]
        flat = next(x["value"] for x in scen if x["id"] == "adu_transfer_factor_outside_ca")
        code = {"oregon_2021_2023": "OR", "new_hampshire_2020_2022": "NH"}
        ratios = {f"{place} {cls} ({v['place_years']} place-years)": round(v["ratio_observed_over_estimated"] / loso.get((code[place], cls), flat), 2)
                  for place in code if place in transfer
                  for cls, v in transfer[place].items() if v.get("ratio_observed_over_estimated") is not None}
        inside = sum(0.5 <= r <= 2.0 for r in ratios.values())
        what = "each state's leave-one-state-out pooled factor (E-100)" if loso else f"the {flat} transfer factor"
        if ratios:
            add("Transfer", f"ADU out-of-state ratio (observed ÷ modeled, with {what}) within 0.5–2.0", "most cases, exceptions stated",
                f"{inside}/{len(ratios)}", "meets" if inside > len(ratios) / 2 else "misses", "validation/adu_transfer.json; validation/experiments/e100/cv.json", ratios)
        else:  # D-342: the Oregon and New Hampshire place data are removed (terms cannot be read), so no out-of-state check is left
            add("Transfer", "ADU out-of-state ratio (observed ÷ modeled) within 0.5 to 2.0", "most cases, exceptions stated",
                None, "not yet measured", "validation/adu_transfer.json removed_d342 (no cleared out-of-state evidence)",
                "the Oregon and New Hampshire cells are removed (D-342); no cleared out-of-state ADU evidence is in the repository, so the flat prior is untested out of state")

    # --- Internal consistency, napkin checks, speed (from the state runs)
    run_ids, napkin, speed = {}, {}, {}
    for st in STATES:
        run = _load(OUT / f"run_{st}.json")
        prof = _load(OUT / "profile" / f"profile_{st}.json") or _load(OUT / f"profile_{st}.json")  # `make profile`, else the last run
        if run:
            run_ids[st] = run["run_id"]
            napkin[st] = bool(run["napkin_check"]["ok"])
            counties = run["baseline"]["counties"]
            # county medians do not add to the state median; the draw-level identity is tested in tests/model.
            run_ids[st + "_counties"] = len(counties)
        if prof:
            speed[st] = {"total_s": round(prof["total_ms"] / 1000, 1), "draws": prof["draws"], "peak_rss_mb": prof["peak_rss_mb"],
                         "slowest_phase": max(prof["phases"], key=lambda p: p["ms"])}
    if napkin:
        ok = all(napkin.values())
        add("Napkin checks", "Headlines within arithmetic bounds and past reform ranges", "100% pass",
            f"{sum(napkin.values())}/{len(napkin)} states", "meets" if ok else "misses", "outputs/run_<fips>.json", napkin)
    if golden:
        passed, total = sum(g["passed"] for g in golden.values()), sum(g["total"] for g in golden.values())
        add("Internal consistency", "Golden runs reproduce exactly (same seed = same result)", "100% pass", f"{passed}/{total}",
            "meets" if passed == total else "misses", "validation/golden/status_<mode>.json",
            {m: {"passed": g["passed"], "total": g["total"]} for m, g in golden.items()})
    else:
        add("Internal consistency", "Golden runs reproduce exactly (same seed = same result)", "100% pass", None, "not yet measured", "make golden")
    add("Internal consistency", "Invariants and Σ counties = state (draw level)", "100% pass", "see `make test`", "reported",
        "tests/model (economic invariants, aggregation tests)")
    add("Internal consistency", "Σ districts = state", "100% pass", None, "not yet measured", "Phase 4 (district crosswalks)")
    if speed:
        worst = max(s["total_s"] for s in speed.values())
        add("Speed", "Full state build, command line (production draws, sensitivity panel computed)", "PA build < 2 min (Paul, D-064 amendment)",
            worst, "misses" if worst > 120 else "meets", "outputs/profile/profile_<fips>.json (`make profile`)", speed)
    live = {st: p for st in STATES if (p := _load(OUT / "live" / f"profile_{st}.json"))}
    if live:
        sl = max(p["scenario_ms"].get("slider: ADU after moving one assumption", 0) for p in live.values())
        # D-317: the live run also loads its report blocks (demographics, long-range context, district increments) from
        # the live cache when their inputs are unchanged; the detail says, per state, whether they were loaded or computed.
        add("Speed", "Live state run (1,000 draws, cached sensitivity panel and report blocks, D-317)", "≤ 5 s", max(round(p["total_ms"] / 1000, 1) for p in live.values()),
            "meets" if max(p["total_ms"] for p in live.values()) <= 5000 else "misses", "outputs/live/profile_<fips>.json (`node cli/run.ts --live`)",
            {st: {"total_s": round(p["total_ms"] / 1000, 1), "live_cache": (p.get("live_cache") or {}).get("blocks"), "load_avg_1m": p.get("load_avg_1m")} for st, p in live.items()})
        # D-317: the first live run after a code or input change computes the report blocks (cache cold); measured
        # medians are recorded in validation/compute/live_speed_d317.json.
        rec = _load(V / "compute" / "live_speed_d317.json") or {}
        if rec.get("d318_followup"):  # D-318 follow-up: re-timed after the yearly outputs (medians of 3, load under 4)
            cold = {st: {"load_avg_1m_cold": c["load_avg_1m_before_each_run"]["cold"]} for st, c in rec["d318_followup"]["states"].items()}
            cold_s = {st: round(c["cold_cache_off_ms"]["median"] / 1000, 1) for st, c in rec["d318_followup"]["states"].items()}
        else:
            cold = rec.get("states", {})
            cold_s = {st: round(c["total_ms"]["after_cold_cache_off"] / 1000, 1) for st, c in cold.items() if c.get("total_ms", {}).get("after_cold_cache_off")}
        if cold_s:
            add("Speed", "Live state run, first run after a code or input change (report-block cache cold)", "≤ 5 s", max(cold_s.values()),
                "meets" if max(cold_s.values()) <= 5 else "misses", "validation/compute/live_speed_d317.json (GLASSBOX_LIVE_CACHE=off node cli/run.ts --live)",
                {st: {"total_s": v, "load_avg_1m": cold[st].get("load_avg_1m_cold")} for st, v in cold_s.items()})
        else:
            add("Speed", "Live state run, first run after a code or input change (report-block cache cold)", "≤ 5 s", None, "not yet measured",
                "validation/compute/live_speed_d317.json")
        add("Speed", "Slider recompute: one scenario after moving one assumption (live draws, caches warm)", "≤ 300 ms (stretch ≤ 100 ms)", sl,
            "meets" if sl <= 300 else "misses", "outputs/live/profile_<fips>.json",
            {st: p["scenario_ms"] for st, p in live.items()})
    else:
        add("Speed", "Slider recompute", "≤ 300 ms (stretch ≤ 100 ms)", None, "not yet measured", "node cli/run.ts --live")
    stx = _load(V / "stress_tests.json")
    if stx:
        add("Internal consistency", "Stress tests: outputs move the right way and stay plausible (PA, NH)", "100% pass", f"{stx['passed']}/{stx['total']}",
            "meets" if stx["passed"] == stx["total"] else "misses", "validation/stress_tests.md",
            {st: {n: [k for k, ok in x["checks"].items() if not ok] for n, x in v["stresses"].items() if not x["pass"]} for st, v in stx["states"].items()})
    ah = _load(V / "all_states_health.json")
    if ah:
        add("All-states health", "Every scenario × every state runs with no impossible values (live draws)", "51/51", f"{ah['passed']}/{ah['total']}",
            "meets" if ah["passed"] == ah["total"] else "misses", "validation/all_states_health.json (`make all-states`)",
            {st: mask_problems(st, r["problems"]) for st, r in ah["states"].items() if not r["ok"]})  # D-157: pass/fail only
    else:
        add("All-states health", "Every scenario × every state runs with no impossible values", "51/51", None, "not yet measured", "make all-states")

    return {"generated": dt.datetime.now().isoformat(timespec="seconds"), "run_ids": run_ids, "rows": rows}


def render(card: dict, label: str | None) -> str:
    ids = ", ".join(f"{k} {v}" for k, v in card["run_ids"].items() if not k.endswith("_counties"))
    out = [f"# Model scorecard{f' — {label}' if label else ''}", "",
           f"Generated {card['generated']} by `make scorecard`. State runs: {ids or 'none'}. "
           "Targets are aims, not promises (docs/TUNING-PROGRAM.md §2); every metric is listed, measured or not.", "",
           "| Area | Metric | Target | Value | Status | Source |", "|---|---|---|---|---|---|"]
    for r in card["rows"]:
        v = r["value"]
        if r.get("coverage_level") and isinstance(v, float):
            v = cov_txt(v, r["coverage_level"])  # D-207: every coverage figure beside its target
        v = "—" if v is None else (f"{v:.3f}".rstrip("0").rstrip(".") if isinstance(v, float) else v)
        out.append(f"| {r['area']} | {r['metric']} | {r['target']} | {v} | {r['status']} | {r['source']} |")
    counts = {s: sum(r["status"] == s for r in card["rows"]) for s in ("meets", "misses", "reported", "not yet measured")}
    out += ["", "Summary: " + ", ".join(f"{n} {s}" for s, n in counts.items()) + "."]
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label")
    a = ap.parse_args()
    card = build()
    (V / "scorecard.json").write_text(json.dumps(card, indent=1, ensure_ascii=False) + "\n")
    md = render(card, a.label)
    (V / "scorecard.md").write_text(md)
    if a.label:
        (V / "scorecards").mkdir(exist_ok=True)
        (V / "scorecards" / f"{a.label}.md").write_text(md)
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
