"""Offline freeze-6 policy diagnostics. Run with python3 -m tools.policy_diagnostics.

Use --replays outputs or --replays outputs/rehearsal-<id> for the matching
fixture runs. The script reads only named public files and writes JSON to stdout.
These are arithmetic, mechanism and proxy checks. No reform outcome is scored.
"""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import NormalDist, median, quantiles

ROOT = Path(__file__).resolve().parents[1]
MODEL = "f8f9e6babeabb1b4"
STATES = {"pa": "42", "nh": "33", "ri": "44"}
COUNTIES = {"42": 67, "33": 10, "44": 5}
FEE = "fee_benchmark"
LOCAL = "fee_companion_documented_fees"
RESPONSE = "implied_output_response_per_1pct_cost_cut"
LEVELS = ("p10", "p50", "p90")
NORMAL = NormalDist()
# These pins bind the independent Python calculation below to the v6 parameters.
PINS = {
    "assumptions/baseline.yaml": "b46d5bdc7f043f3ceace4e0318903e5b644207b3ca0bb6e4de277403ae48275f",
    "assumptions/scenarios.yaml": "45d79b17cffd4a18cec03d9c0fe5bc471bc1b970520e5cf71eacd0121947a656",
    "assumptions/benchmarks.yaml": "1aa3cec2b80482909cd9249d1484316325bd5c8683b821ee3f19890b7cb0eb9b",
    "validation/evidence/k01_output_response.json": "94a1b256892daae37c55784259a29141699e17ec740fdb54343431265b996b5d",
    "docs/generated/runs/pa.json": "2c8714e48140e7c9558d1c9f7dcf453678dcced2b4c5a23b8fbed1e9ab5d9980",
    "docs/generated/runs/nh.json": "15cb7b7f1d792f37d11842572d6cbed752e1b41bbeab556686f96e392ce1259e",
    "docs/generated/runs/ri.json": "bbaa043a13a35aa2fdf9aedaaf0aa596377912f711f5bee0a6fbff0cbde0f0f2",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def span(record):
    values = [record[k] for k in LEVELS]
    require(all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in values)
            and values == sorted(values), "Invalid or reversed P10/P50/P90")
    return dict(zip(LEVELS, values))


def index(rows, key):
    result = {r[key]: r for r in rows}
    require(len(result) == len(rows), f"Duplicate {key}")
    return result


def uniforms(name):
    """The named FNV-1a seed and Mulberry32 stream in params.ts and rng.ts."""
    mask = (1 << 32) - 1
    state = 0x811C9DC5
    for byte in name.encode("ascii"):
        state = ((state ^ byte) * 0x01000193) & mask
    state ^= 20261014
    for _ in range(5000):
        state = (state + 0x6D2B79F5) & mask
        x = ((state ^ (state >> 15)) * (state | 1)) & mask
        x ^= (x + (x ^ (x >> 7)) * (x | 61)) & mask
        yield (x ^ (x >> 14)) / (1 << 32)


def response(valuation, soft, land, share, sigma):
    """Finite change from cli/fee-response.ts using Python's normal distribution."""
    cost = (valuation * (1 + soft) + 50000) / (1 - land)
    cut = 25000 / cost
    after = NORMAL.cdf(NORMAL.inv_cdf(share) - math.log1p(-cut) / sigma)
    return (after / share - 1) / cut


def reconstruction(valuation):
    streams = map(uniforms, ("soft_cost_share", "land_share_of_cost",
                             "share_penciling_now", "yield_dispersion"))
    values = []
    for s, l, p, u in zip(*streams, strict=True):
        sigma = 0.29 + 0.56 * u if u < 0.5 else 0.57 + 2.86 * (u - 0.5)
        values.append(response(valuation, 0.20 + 0.03*s, 0.10 + 0.20*l, 0.30 + 0.30*p, sigma))
    q = quantiles(values, n=10, method="inclusive")
    return {"valuation_per_home": round(valuation, 2), "draws": len(values),
            "central_inputs": round(response(valuation, 0.215, 0.2, 0.45, 0.57), 2),
            "range": dict(zip(LEVELS, [round(q[i], 2) for i in (0, 4, 8)]))}


def valuations(read):
    """Total valuation divided by total permitted units, 2021–25, all sizes."""
    totals = {fips: [0, 0] for fips in COUNTIES}
    for year in range(2021, 2026):
        rows = read(f"data/sample/census_bps_county/co{year}a.txt").decode().splitlines()
        seen = set()
        for row in csv.reader(rows):
            if len(row) < 2 or row[1] not in totals:
                continue
            key = (row[1], row[2])
            require(key not in seen and row[0] == str(year), "Duplicate or misplaced county")
            seen.add(key)
            for j in (0, 1):
                totals[row[1]][j] += sum(int(row[col+j]) for col in (7, 10, 13, 16))
        for fips, count in COUNTIES.items():
            require(sum(s == fips for s, _ in seen) == count, f"{year} {fips} incomplete")
    return {s: value / units for s, (units, value) in totals.items()}


def literature(k1):
    group = k1["syntheses"][0]
    records = index(k1["studies"], "id")
    rows = [{k: records[s][k] for k in ("id", "title", "year", "estimate", "verified")}
            for s in group["studies"]]
    values = [r["estimate"] for r in rows]
    summary = {"n": len(values), "min": min(values), "median": median(values), "max": max(values)}
    require(all(group["result"][k] == v for k, v in summary.items()), "K1 synthesis mismatch")
    return {**summary, "distinct_papers": len({r["title"] for r in rows}), "estimates": rows,
            "interpretation": "Long-run US starts or permits per percent price rise. Two estimates "
            "share a paper. The 9.5 midpoint was checked at abstract level. The model compares "
            "output per percent cost cut. This is an indirect benchmark used in developing the "
            "assumption range. It cannot establish the causal effect of cutting a fee."}


def statewide(ref):
    def as_range(group, values):
        return span(dict(zip(group["quantiles"], values, strict=True)))

    base = ref["figures"]["/baseline/five_year_total"]
    scenarios = ref["figures"]["/scenarios/*/increment_vs_baseline/five_year_total"]
    rows = {s: as_range(scenarios, v) for s, v in zip(scenarios["name"], scenarios["values"], strict=True)}
    require(len(rows) == len(scenarios["name"]), "Repeated published scenario")
    return {"baseline": as_range(base, base["values"]), **rows}


def extract(run, state, sample):
    fips = STATES[state]
    meta = run["reproduce"]
    require(run["state_fips"] == fips and run["forecast_years"] == list(range(2027, 2032))
            and meta["model_code_sha256"] == MODEL and meta["settings"] == {"status": "production"}
            and meta["data_mode"] == ("fixtures" if sample else "mixed"), f"{state} run identity")
    command = f"node cli/run.ts --state {fips}" + (" --sensitivity skip" if state == "ri" else "")
    require(meta["command"].endswith(command), f"{state} command differs")
    rows = index(run.get("scenarios", []), "scenario")
    amounts = {s: span(r["increment_vs_baseline"]["five_year_total"]) for s, r in rows.items()}
    amounts["baseline"] = span(run["baseline"]["five_year_total"])
    return rows, amounts


def mechanisms(rows):
    fee = rows[FEE]
    require(fee["saving_per_home"] == 25000, "Unexpected fee reduction")
    curve = fee["decisive_assumption"]["five_year_total_p50_at"]
    require(curve["sigma_0.29"] > curve["sigma_0.57"] > curve["sigma_1.2"] >= 0,
            "Fee response did not decline across the three fixed spreads")
    result = {"added_units_by_fixed_sigma": curve}
    if LOCAL in rows:
        county = index(rows[LOCAL]["fee_level_by_county"], "geoid")
        require(set(county) == {r["geoid"] for r in fee["counties"]} and len(county) == 67,
                "County fee coverage mismatch")
        shares = [v["recorded_fee_coverage"] for v in county.values()]
        require(all(0 <= x <= 1 for x in shares), "Invalid recorded fee coverage")
        result["local_fee_inputs"] = {
            "counties": len(county), "with_any_documented_share": sum(x > 0 for x in shares),
            "median_savings_by_county_type_usd": {k: span(r)["p50"] for k, r in
                                                  rows[LOCAL]["saving_per_home_by_county_type"].items()}}
    return result


def compare_replay(path, state, published, calc, imputation):
    raw = path.read_bytes()
    run = json.loads(raw)
    rows, amounts = extract(run, state, True)
    require(set(amounts) == set(published), "Replay scenario set differs")
    require(span(rows[FEE][RESPONSE]) == calc["range"]
            and rows[FEE]["central_input_diagnostics"][RESPONSE] == calc["central_inputs"],
            "Replay fee response differs from independent reconstruction")
    require(run["baseline"]["census_imputed_permits"]["state"] == imputation,
            "Replay reporting metadata changed")
    return {"run_id": run["run_id"], "sha256": sha256(raw).hexdigest(),
            "response_matches_reconstruction": True, **mechanisms(rows),
            "statewide": amounts,
            "replay_minus_publication": {
                s: {k: amounts[s][k] - v[k] for k in LEVELS} for s, v in published.items()}}


def build(root=ROOT, replays=None):
    sources = {}

    def read(path):
        raw = (root / path).read_bytes()
        digest = sha256(raw).hexdigest()
        require(path not in PINS or digest == PINS[path], f"Frozen input changed: {path}")
        sources[path] = digest
        return raw

    for path in PINS:
        if path.endswith(".yaml"):
            read(path)
    k1 = literature(json.loads(read("validation/evidence/k01_output_response.json")))
    values = valuations(read)
    imputed = json.loads(read("validation/e200/imputed_permits.json"))
    historical = json.loads(read("validation/humming.json"))["criteria"][0]["eval_breakdowns"]
    protocol = json.loads(read("validation/protocol_v2.json"))
    eligible = protocol["reform_episode_catalog"]["eligible_held_out"]
    states = {}
    for label, fips in STATES.items():
        pub = json.loads(read(f"docs/generated/runs/{label}.json"))
        ref = json.loads(read(f"validation/repro/quantiles/{label}.json"))
        require(ref["run"]["run_id"] == pub["run_id"] and ref["run"]["model_code_sha256"] == MODEL,
                f"{label} quantile identity mismatch")
        published = statewide(ref)
        rows, amounts = extract(pub, label, False)
        require((set(amounts) == set(published) or (label == "ri" and set(amounts) == {"baseline"}))
                and all(published[s] == v for s, v in amounts.items()), "Publication mismatch")
        calc = reconstruction(values[fips])
        q = calc["range"]
        if FEE in rows:
            require(span(rows[FEE][RESPONSE]) == q, "Independent fee response differs from publication")
        imp = imputed["states"][fips]
        entry = states[label] = {
            "published_run_id": pub["run_id"], "published_statewide": published,
            "fee_response_reconstructed": calc,
            "published_response_matches": True if FEE in rows else None,
            "median_below_lowest_price_estimate": q["p50"] < k1["min"],
            "range_includes_price_median": q["p10"] <= k1["median"] <= q["p90"],
            "anchor_reporting": {k: imp[k] for k in
                                 ("counties", "counties_flagged", "imputed_share_of_anchor_units")}}
        if LOCAL in published:
            high, local = published[FEE]["p50"], published[LOCAL]["p50"]
            entry["same_half_cut"] = {
                "benchmark_fee_usd": 50000, "benchmark_added_median": high,
                "pooled_local_added_median": local, "difference_of_medians": local - high,
                "percent_change_of_medians": round(100 * (local / high - 1), 2),
                "interpretation": "County fees borrow from density-class estimates and use documented "
                "town fees where available. This compares two scenario medians. It does not estimate "
                "a paired difference distribution or an observed effect."}
        if replays is not None:
            filename = f"run_{fips}.json"
            path = replays / label / filename
            if not path.is_file():
                path = (replays / "external" if label == "ri" else replays) / filename
            entry["replay"] = compare_replay(path, label, published, calc, imp)

    return {
        "model_code_sha256": MODEL, "forecast_years": [2027, 2028, 2029, 2030, 2031],
        "scope": "Current-law totals and additional permitted homes by scenario. Statewide P10, P50 "
        "and P90 only. The independent calculation rebuilds the fee response per 1% cost cut using "
        "2021–25 sample valuations and 5,000 draws. It does not reconstruct unit counts. Rhode Island "
        "has no published response in the extract. Its published counts come from the quantile file.",
        "evidence_limit": {"protocol_version": protocol["version"], "eligible_episodes": eligible["count"],
                           "minimum": protocol["minimum_counts"]["reform_episodes"],
                           "interpretation": "No new outcome test or estimate of causal accuracy."},
        "price_benchmark": k1, "states": states,
        "anchor_note": "Census estimates for nonreporting places in 2023–25. Counties flagged above 5% imputed units.",
        "historical_baseline_only": {
            "note": "Earlier E-058 county five-year totals. These are overlapping breakdowns of "
            "historical baseline coverage. They cannot validate current policy increments.",
            "nominal": 0.80,
            "rows": [{k: r[k] for k in ("breakdown", "bin", "coverage_80", "n_obs", "ci95_80")}
                     for r in historical["rows"] if r["bin"] in ("under 20", "urban")]},
        "input_sha256": sources,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="Repository root")
    parser.add_argument("--replays", type=Path, help="Directory with all three fixture runs")
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.root, args.replays), indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError) as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()
