"""Rebuild the economic evidence page from released summaries, entirely offline.

    python3 -m tools.economic_evidence [--check]

Check the arithmetic of published interval scores and compare the stored
PA sensitivity runs. No model run, tuning, new verdict or raw outcomes
are needed. Read only fixed paths, never paths named inside an input record.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

from tools.reach_evidence import build_reach

ROOT = Path(__file__).resolve().parents[1]
BUNDLES = "app/public/bundles/"
OUTPUT = BUNDLES + "economic_evidence.json"
CARD = "validation/calibration_card.json"
RUNS = "validation/spread/result.json"
EVIDENCE = BUNDLES + "evidence.json"
SCORECARD = BUNDLES + "scorecard.json"
SPREAD = BUNDLES + "spread.json"
VALUE = BUNDLES + "data_value.json"

FACTORS = {
    "adu_attached_lots_hb2186": "Count rowhouse and twin lots",
    "sb1346_big_cities": "Include Philadelphia and Pittsburgh",
    "adu_size_cap_hb2186": "Apply the House size cap",
    "adu_size_cap_sb1346": "Apply the Senate size cap",
    "adu_noise_centre": "Center county variation on the median",
    "adu_noise_sd": "Spread of county variation",
    "adu_transfer_split": "ADU transfer share by type",
    "lot_state_pooling": "Turn off statewide pooling of lot estimates",
}


def check(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def validate_range(forecast: dict) -> None:
    lo, mid, hi = (forecast[k] for k in ("p10", "p50", "p90"))
    check(all(type(x) is int for x in (lo, mid, hi)) and 0 <= lo <= mid <= hi,
          "Invalid permit range")


def interval_parts(forecast: dict, actual: int) -> dict:
    """Interval score at the published coverage target. Both tails use 2 / (1 - 0.80) = 10."""
    validate_range(forecast)
    check(type(actual) is int and actual >= 0, "Invalid observed count")
    lo, hi = forecast["p10"], forecast["p90"]
    miss = max(0, lo - actual, actual - hi)
    return {
        "width": hi - lo,
        "miss": miss,
        "miss_side": "below" if actual < lo else "above" if actual > hi else "inside",
        "inside": miss == 0,
        "penalty": 10 * miss,
        "score": hi - lo + 10 * miss,
    }


def improvement(row: dict) -> float:
    """Positive means the reform range scored better. Each case has one vote."""
    return 100 * (row["baseline_score"] - row["score"]) / row["baseline_score"]


def summarize(rows: list[dict]) -> dict:
    values = [improvement(r) for r in rows]
    known = all(r["baseline_inside"] is not None for r in rows)
    return {
        "n": len(rows),
        "inside": sum(r["inside"] for r in rows),
        "baseline_inside": sum(r["baseline_inside"] for r in rows) if known else None,
        "wins": sum(v > 0 for v in values),
        "ties": sum(v == 0 for v in values),
        "losses": sum(v < 0 for v in values),
        "median_improvement_pct": round(median(values), 6),
    }


# These are scored model outputs, with no new source observations. The archive
# preserves both branches for verification. Read only the original frozen arm.
ARCHIVE = "tools/evidence/register_episodes.json"
RECORD = "validation/revision1/frozen_episode_scores.json"


def comparisons(root: Path, sources: dict) -> dict:
    def read(path: str) -> bytes:
        data = (root / path).read_bytes()
        sources[path] = hashlib.sha256(data).hexdigest()
        return data

    origin = json.loads(read(RECORD))["source"]
    raw = read(ARCHIVE)
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + bytes([0]) + raw).hexdigest()
    check(blob == origin["git_blob"] == "9c7c99af79a2f7f1a1e2d511c9281a09a689d26e"
          and origin["commit"] == "263808c6c96f65e6f022a25238b7627297c70c37"
          and sources[ARCHIVE] == "ef3a8b438376a86ef6bef29af2fa6fa7e493061996073452ff21d538582976f5",
          "Original episode record changed")
    pairs = {}
    for case_id, episode in json.loads(raw).items():
        if case_id == "bloomington_plexes_2021":  # Explicitly bounded, never scored.
            continue
        arm = episode["frozen"]
        pairs[case_id] = (arm["with_reform"], arm["no_reform_baseline"], episode["actual"],
                      f"{ARCHIVE}#/{case_id}/frozen/no_reform_baseline")
    return pairs


def paired_cases(evidence: dict, card: dict, scorecard: dict, pairs: dict | None = None) -> dict:
    """Cross-check released cases by ID, independently of their display order."""
    register = card["register_v2_episodes"]
    blind = {r["case"]: i for i, r in enumerate(card["fresh_cases"]["cases"])}
    tests = {r["key"]: r["result"] for r in scorecard["tests"]}
    check(tests["register_v2_episodes"]["raw"] == register["label"], "Register status mismatch")
    expected = set(register["episodes"]) | set(blind)
    if pairs is None:
        pairs = comparisons(ROOT, {})
    check(set(pairs) == set(register["episodes"]) and not set(pairs).intersection(blind)
          and len(blind) == len(card["fresh_cases"]["cases"]), "Comparison cohort changed")
    records = {r["id"]: i for i, r in enumerate(card["accuracy_record"]["rows"])
               if r["role"] in ("held_out", "blind") and "interval_score_80" in r}
    source_rows = evidence["calibration"]["rows"]
    selected = [r for r in source_rows if r["held_out"]]
    check(len(expected) == len(selected) and set(records) == expected ==
          {r["case"] for r in selected}, "Missing, extra or repeated held-out case")

    cases = []
    for entry in selected:
        key = entry["case"]
        record = card["accuracy_record"]["rows"][records[key]]
        benchmark = record["naive_benchmark"]
        if key in blind:
            original = card["fresh_cases"]["cases"][blind[key]]
            source = f"{CARD}#/fresh_cases/cases/{blind[key]}"
            check(original["quantity"]["measure"] == "with_reform_2_4" and
                  tests[original["experiment"]]["raw"] == record["verdict"] == original["verdict"],
                  f"{key}: blind test mismatch")
            role, outcome = "blind", "Homes in buildings with two to four units"
            baseline = benchmark["interval_score_80"]["no_reform_baseline_distribution"]
            check(baseline == original["benchmark_interval_scores_80"]["no_reform_baseline_distribution"],
                  f"{key}: no-reform distribution mismatch")
            # The card publishes the score but does not establish the endpoints
            # or whether the comparison range contained the observed count.
            baseline_inside = None
            no_effect = None
        else:
            original = register["episodes"][key]
            source = f"{CARD}#/register_v2_episodes/episodes/{key}"
            check(original["family"].casefold() == entry["family"].casefold() and
                  original["settings"] == entry["settings"], f"{key}: register mismatch")
            role, outcome = "held_out", "All homes permitted"
            baseline = benchmark["interval_score_80"]
            baseline_inside = benchmark["inside_80pct"]
            archived, null, observed, pointer = pairs[key]
            check(all(archived[k] == original["forecast_80pct"][k] for k in ("p10", "p50", "p90"))
                  and observed == original["actual"], f"{key}: historical record mismatch")
            counter = {k: null[k] for k in ("p10", "p50", "p90")}
            null_parts = interval_parts(counter, observed)
            check(null_parts["score"] == baseline and baseline_inside == null_parts["inside"],
                  f"{key}: reconstructed no-effect score mismatch")
            no_effect = {"forecast": counter, "source": pointer, **null_parts}

        forecast, actual = original["forecast_80pct"], original["actual"]
        parts = interval_parts(forecast, actual)
        score = parts["score"]
        check(entry["source"] == source and entry["role"] == record["role"] == role and
              entry["years"] == f'{record["scored_first"]} to {record["scored_last"]}' and
              entry["forecast"] == forecast and entry["actual"] == actual and
              parts["inside"] == original["inside_80pct"] == record["inside_80pct"] == entry["inside_80"] and
              score == entry["range_score"] == record["interval_score_80"] and
              baseline == entry["no_reform_range_score"] and baseline > 0 and int(baseline) == baseline and
              (score < baseline) == entry["reform_range_beat_no_reform_range"],
              f"{key}: paired score or source mismatch")
        row = {k: entry[k] for k in ("case", "name", "family", "years", "settings", "source")}
        row.update(parts, role=role, outcome=outcome, forecast=forecast, actual=actual,
                   score_source=f"{CARD}#/accuracy_record/rows/{records[key]}",
                   baseline_score=int(baseline), baseline_inside=baseline_inside,
                   no_effect=no_effect,
                   difference=score - int(baseline),
                   result="win" if score < baseline else "loss" if score > baseline else "tie")
        row["improvement_pct"] = round(improvement(row), 6)
        cases.append(row)

    # Drop one at a time to show how fragile this mixed-case median is.
    for row in cases:
        row["without_case_median_pct"] = round(median(improvement(r) for r in cases if r is not row), 6)
    omitted = [r["without_case_median_pct"] for r in cases]
    summary = summarize(cases)
    summary["leave_one_out_median_pct"] = [min(omitted), max(omitted)]
    held = [r for r in cases if r["role"] == "held_out"]
    check(len(held) == register["scored"] and sum(r["inside"] for r in held) == register["inside_80pct"],
          "Register count mismatch")

    def groups(field: str) -> list[dict]:
        return [{"label": label, **summarize([r for r in cases if r[field] == label])}
                for label in dict.fromkeys(r[field] for r in cases)]

    return {
        "summary": summary,
        "by_outcome": groups("outcome"),
        "by_family": groups("family"),
        "cases": cases,
        "design": {
            "register_n": register["scored"],
            "register_minimum": register["minimum_for_a_v2_verdict"],
            "register_status": tests["register_v2_episodes"]["text"],
            "blind_n": len(blind),
            "tuning_excluded": len(source_rows) - len(cases),
        },
    }


def bill_sensitivity(key: str, detail: dict, headline: dict) -> dict:
    """Separate production, seed repeats, single changes and combinations."""
    rows = detail["rows"]
    production, = [r for r in rows if r["kind"] == "production"]
    defaults, published = production["choices"], detail["published"]
    center = published["p50"]
    check(production["figures"][key] == published and center == headline["published_p50"]
          and detail["production_reproduces_published"] and center > 0,
          f"{key}: production range mismatch")

    singles, combinations, seeds = [], [], []
    designs = set()
    for index, row in enumerate(rows):
        choices, kind = row["choices"], row["kind"]
        check(choices.keys() == defaults.keys(), f"{key}: incomplete design")
        changes = {k: v for k, v in choices.items() if v != defaults[k]}
        forecast = row["figures"][key] if "figures" in row else None
        failed = forecast is None
        check(failed == ("failed" in row) and failed == (choices.get("sb1346_big_cities") == "included"),
              f"{key}: failure pattern changed, revisit missing runs")
        if not failed:
            validate_range(forecast)
        if kind == "seed":
            check(not changes and not failed, f"{key}: invalid seed repeat")
            seeds.append(forecast["p50"])
            continue
        design = tuple(sorted(changes.items()))
        check(design not in designs, f"{key}: duplicate choices")
        designs.add(design)
        if kind == "production":
            continue
        run = {"row": index, "run_id": row.get("run_id"), "forecast": forecast}
        if kind == "one_at_a_time":
            check(len(changes) == 1, f"{key}: single change row varies multiple choices")
            factor, value = design[0]
            delta = None if failed else forecast["p50"] - center
            singles.append({
                **run, "factor": factor, "label": FACTORS[factor],
                "from": defaults[factor], "to": value, "delta": delta,
                "delta_pct": None if failed else round(100 * delta / center, 6),
            })
        else:
            check(kind == "random" and len(changes) >= 2, f"{key}: invalid combination")
            combinations.append({**run, "changes": changes})

    effects = {(s["factor"], s["to"]): s["delta"] for s in singles if s["forecast"]}
    single_values = [center + v for v in effects.values()]
    completed = [c for c in combinations if c["forecast"]]
    joint_values = [c["forecast"]["p50"] for c in completed]
    # The sampling frame behind the published spread includes production once.
    # Here "joint" always excludes production to isolate multiple changes.
    done = 1 + len(seeds) + len(single_values) + len(completed)
    counts = {"planned": len(rows), "done": done, "failed": len(rows) - done}
    check(all(counts[k] == detail["runs"][k] == headline[k] for k in counts)
          and detail["runs"]["one_at_a_time"] == len(single_values)
          and detail["runs"]["representative"] == headline["representative"] == 1 + len(completed)
          and sorted([center, *seeds]) == detail["simulation_noise_medians"]
          and min([center, *joint_values]) == headline["min"]
          and max([center, *joint_values]) == headline["max"],
          f"{key}: sensitivity counts or ranges disagree with release")

    gaps = []
    for run in completed:
        changed = list(run["changes"].items())
        check(all(c in effects for c in changed), f"{key}: no matching single change")
        gaps.append(run["forecast"]["p50"] - center - sum(effects[c] for c in changed))
    single = {
        "planned": len(singles), "done": len(single_values), "failed": len(singles) - len(single_values),
        "min": min(single_values), "max": max(single_values),
    }
    joint = {
        "planned": len(combinations), "done": len(completed), "failed": len(combinations) - len(completed),
        "min": min(joint_values), "max": max(joint_values), "median": median(joint_values),
        "min_run": min(completed, key=lambda r: r["forecast"]["p50"]),
        "max_run": max(completed, key=lambda r: r["forecast"]["p50"]),
        "within_10pct": sum(10 * abs(v - center) <= center for v in joint_values),
        "below_single_min": sum(v < single["min"] for v in joint_values),
        "above_single_max": sum(v > single["max"] for v in joint_values),
        "nonadditivity": {"min": min(gaps), "max": max(gaps), "median_abs": median(map(abs, gaps))},
    }
    return {
        "id": key, "name": headline["name"], "label": headline["label"], "published": published,
        "run_id": production["run_id"], **counts, "seed_medians": sorted(seeds),
        "single": single, "one_at_a_time": singles, "joint": joint,
    }


def borrowed_input(data: dict) -> dict:
    """Keep a single comparable Kansas panel and the measured sensitivity separate."""
    state, = [s for s in data["states"] if s["abbr"] == "KS"]
    row, = [r for r in state["rows"] if r["choice"] == "adu"]
    best = row["best"]
    check(row["panel_basis"] is None and best["id"] == "yield_dispersion"
          and best["borrowed"] == "fitted to California ADU permits", "Kansas input scope changed")
    before, after = row["range"], best["range"]
    validate_range(before)
    validate_range(after)
    check(before["p50"] == after["p50"] and 0 < best["narrowing"] < 1
          and 0 < row["checked_narrowing"] < 1 and after["p90"] - after["p10"] < before["p90"] - before["p10"],
          "Invalid Kansas sensitivity comparison")
    review = data["kansas_check"]
    return {"state": state["name"], "choice": row["choice"], "before": before, "approximation": after,
            "estimated_reduction": best["narrowing"], "measured_reduction": row["checked_narrowing"],
            "source": VALUE, "input": best["name"], "borrowed": best["borrowed"],
            "within_ten_points": review["within_10_points"], "tested": review["reforms"]}


def build(root: Path = ROOT) -> dict:
    raw = {path: (root / path).read_bytes() for path in (CARD, RUNS, EVIDENCE, SCORECARD, SPREAD)}
    sources = {path: hashlib.sha256(data).hexdigest() for path, data in raw.items()}
    card, runs, evidence, scorecard, spread = map(json.loads, raw.values())
    check(sources[CARD] == evidence["sources"][CARD] == scorecard["sources"]["card"]["sha256"],
          "Calibration card differs from the released evidence or scorecard")
    check(spread["source"] == RUNS and sources[RUNS] == spread["source_sha256"], "Sensitivity runs differ from the released spread")
    value = (root / VALUE).read_bytes()
    sources[VALUE] = hashlib.sha256(value).hexdigest()
    check("model-freeze-3" in card["register_v2_episodes"]["description"] and
          all("model-freeze-3" in row["label"] for row in card["fresh_cases"]["cases"]),
          "Historical test version changed")
    headlines = {h["id"]: h for h in spread["headlines"]}
    return {
        "schema_version": "1.0",
        "sources": sources,
        **paired_cases(evidence, card, scorecard, comparisons(root, sources)),
        "model_code_sha256": runs["model_code_sha256"],
        "bills": [bill_sensitivity(k, runs["headlines"][k], headlines[k]) for k in ("hb2186", "sb1346")],
        "reach": build_reach(root),
        "historical_version": "freeze-3",
        "borrowed": borrowed_input(json.loads(value)),
        "limits": [
            "Earlier frozen forecasts, some using revised histories, cannot validate the current model or isolate the effect of a law.",
            "The register counts all permitted homes. One case used override settings. The two blind city tests used a different outcome and scoring rule. Combining them gives no new registered verdict.",
            "Both scores use the same observed count. For the two blind tests the published calibration card gives the no-effect score without the range endpoints. No-effect coverage is unknown for those tests.",
            "Positive improvement means a lower interval score than current law. The median gives each case equal weight. Omitting one case at a time measures sensitivity, without a confidence level.",
            "Joint results count completed combinations only. Their spread describes sensitivity of medians. The choices have no assigned probabilities. Failed Senate combinations all included the two large cities.",
            "Differences from adding single changes include nonlinearities of medians and simulation noise. They cannot identify causal interactions.",
        ],
    }


def render(bundle: dict) -> bytes:
    # The offline verifier needs the full input list. Public reports cite the
    # Methods sensitivity summary, which records the raw study and its digest.
    # Verify both input chains before exporting that single public reference.
    sources = bundle["sources"].copy()
    reach_sources = bundle["reach"]["sources"].copy()
    check(sources.pop(RUNS) == reach_sources.pop(RUNS), "Reach sensitivity source differs")
    reach_sources[SPREAD] = sources[SPREAD]
    report = {**bundle, "sources": sources, "reach": {**bundle["reach"], "sources": reach_sources}}
    return (json.dumps(report, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare with the saved bundle without writing.")
    args = parser.parse_args()
    target = ROOT / OUTPUT
    expected = render(build(ROOT))
    if args.check:
        if not target.is_file() or target.read_bytes() != expected:
            raise SystemExit(f"Missing or stale {OUTPUT}. Run python3 -m tools.economic_evidence")
        print(f"Verified {OUTPUT}")
    else:
        target.write_bytes(expected)
        print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
