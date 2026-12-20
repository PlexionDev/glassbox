"""Verify the Pennsylvania ADU reach sensitivity from stored public summaries.

The amendment bench stores second minus first for matched draws. Compare two
runs without a deadline, check the excluded-city control against the official
SB run, and reconcile the result with the reversed bill pair. Only the
all-types line has paired differences. No model, individual draws or new
legal interpretation are needed. Run python3 -m tools.reach_evidence.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PA = "app/public/bundles/pa/"
PAIR_FILE = "amend_pairs/adu_all_types_00.json"
BLOCK_FILE = "levers_blocks/00.json"
OUT, BOTH, SB = "adu_reach_out_noclock", "official_hb2186", "official_sb1346"
ALL, DET = "adu_all_types", "adu_benchmark"
ZERO = [0, 0, 0]


def _check(ok, label):
    if not ok:
        raise ValueError(f"PA ADU reach check failed for {label}")


def _one(rows, key):
    hits = [row for row in rows if row["id"] == key]
    _check(len(hits) == 1, key)
    return hits[0]


def _q(v):
    if isinstance(v, dict):
        v = [v[k] for k in ("p10", "p50", "p90")]
    _check(len(v) == 3 and all(type(x) is int for x in v) and v == sorted(v), "quantiles")
    return v


def _spread(head):
    """Count completed and failed settings without copying any failure logs."""
    records = head["rows"]
    counts = head["runs"]
    _check(counts["not_run"] == 0 and counts["planned"] == len(records), "spread plan")
    failed = included = 0
    for row in records:
        scope = row["choices"]["sb1346_big_cities"]
        _check(scope in ("excluded", "included"), "spread scope")
        good = "sb1346" in row.get("figures", {})
        bad = bool(row.get("failed"))
        _check(good != bad and bad == (scope == "included"), "spread outcome")
        included += scope == "included"
        failed += bad
    _check(0 < failed == counts["failed"] and len(records) - failed == counts["done"], "spread counts")
    return {"planned": len(records), "done": len(records) - failed, "failed": failed,
            "included_failed": included, "included_done": 0}


def build_reach(root: Path = ROOT) -> dict:
    """Read only checked-in summaries and return JSON-ready evidence with input digests."""
    sources = {}

    def load(path):
        raw = (root / path).read_bytes()
        sources[path] = hashlib.sha256(raw).hexdigest()
        return json.loads(raw)

    answers = load(PA + "answers.json")
    bench = load(PA + "amend.json")
    grid = load(PA + "levers.json")
    bill = load("bills/definitions/sb1346.json")
    spread = load("validation/spread/result.json")
    _check(answers["state_fips"] == "42" and not answers["fixture"]
           and answers["forecast_years"] == list(range(2027, 2032)), "scope")
    _check(bench["draws"] == grid["draws"] == 5000, "paired draw count")
    _check(PAIR_FILE in bench["pair_files"] and BLOCK_FILE in grid["block_files"], "shards")
    pairs = load(PA + PAIR_FILE)["pairs"]
    blocks = load(PA + BLOCK_FILE)["blocks"]
    version = bench["model_code_sha256"]
    _check(version and all(row["model_code_sha256"] == version for row in
                           (grid, spread, answers["runs"]["hb2186"], answers["runs"]["sb1346"])), "model code")

    # Check the actual command lines. Identical settings labels alone cannot
    # rule out an extra override, a different seed or a second policy change.
    places = bill["municipal_exclusions"]
    codes = ",".join(p["place_fips"] + ":" + p["county_fips"] for p in places)
    _check(codes == "4260000:42101,4261000:42003", "cities")
    deadline = _one(bill["clauses"], "approval_deadline")
    jurisdiction = _one(bill["clauses"], "jurisdiction")
    _check(deadline["values"]["deadline_days"] == 14 and deadline["values"]["deemed_approved"]
           and jurisdiction["model"]["value"] == codes and not bill["overlay"]["set"]
           and bill["overlay"]["flags"] == {"exclude-places": codes, "approval-clock": "pa_sb1346",
                                           "adu-headline": "all_types"}, "bill terms")
    base = "node cli/run.ts --state 42 --live --draws 5000 --economy typical"
    omit = f" --exclude-places {codes}"
    runs = {}
    for label, key, flags in (("excluded", OUT, omit), ("included", BOTH, ""),
                              ("official", SB, omit + " --approval-clock pa_sb1346")):
        stored = grid["runs"][key]
        meta = bench["runs"][key]
        _check(meta["scenario"] == ALL and not stored["held_out"] and meta["run_id"] == stored["run_id"]
               and stored["command"] == meta["command"] == base + flags + " --adu-headline all_types", key)
        _check(stored["settings"] == {"adu_min_size": 600, "adu_reach": "covered" if key == BOTH else "excluded",
                                     "adu_clock": "on" if key == SB else "off"}, "run settings")
        runs[label] = {"key": key, **{field: stored[field] for field in ("run_id", "command", "sha256")}}

    def state(key, scenario):
        cite = blocks[key][scenario]["state"]["added_five_year"]["typical"]
        _check(cite["run"] == key and cite["ptr"] ==
               f"/economy_conditions/conditions/typical/increments_five_year/{scenario}", "state source")
        return _q(cite["q"])

    # A second paired comparison isolates the clock. The reverse comparison
    # checks sign and quantile order without subtracting marginal percentiles.
    pair = pairs[OUT + "|" + BOTH]
    control = pairs[OUT + "|" + SB]
    reverse = pairs[BOTH + "|" + SB]

    def check_pair(a, b, c):
        _check(_q(b) == ZERO, "clock included in headline")
        _check(_q(c) == [-x for x in reversed(_q(a))], "reversed pair")

    check_pair(pair["state"], control["state"], reverse["state"])
    counties = set(pair["counties"])
    affected = {p["county_fips"] for p in places}
    _check(len(counties) == 67 and counties == set(control["counties"]) == set(reverse["counties"])
           and affected == {g for g in counties if pair["counties"][g] != ZERO}, "county scope")
    for g in counties:
        check_pair(*(row["counties"][g] for row in (pair, control, reverse)))
    for scenario in (ALL, DET):
        _check(state(OUT, scenario) == state(SB, scenario), "excluded control")
        a, b, c = (blocks[k][scenario]["counties"] for k in (OUT, BOTH, SB))
        _check(set(a) == set(b) == set(c) == counties and all(a[g]["q"] == c[g]["q"] for g in counties)
               and {g for g in counties if a[g]["q"] != b[g]["q"]} == affected, "county summaries")

    sb = _one(answers["choices"], "sb1346")
    hb = _one(answers["choices"], "hb2186")
    baseline = _q(sb["conditions"]["typical"]["baseline_five_year"])
    for choice, key in ((sb, SB), (hb, BOTH)):
        typical = choice["conditions"]["typical"]
        _check(choice["scenario"] == ALL and _q(typical["baseline_five_year"]) == baseline
               and _q(typical["five_year"]) == state(key, ALL)
               == _q(spread["headlines"][choice["id"]]["published"]), "published totals")

    clock = _one(sb["separate_lines"], "approval_clock")
    _check(not clock.get("in_headline"), "clock treatment")
    return {
        "draws": bench["draws"], "years": answers["forecast_years"], "economy": "typical",
        "baseline": baseline, "model_code_sha256": version, "runs": runs, "sources": sources,
        "all_types": {"excluded": state(OUT, ALL), "included": state(BOTH, ALL), "paired": pair["state"]},
        "detached": {"excluded": state(OUT, DET), "included": state(BOTH, DET), "paired": None},
        "cities": [{"city": p["name"].removesuffix(" city"), "county": p["county_name"],
                    "geoid": p["county_fips"], "paired": pair["counties"][p["county_fips"]]} for p in places],
        "counties": len(counties), "unchanged": len(counties - affected),
        "clock": {"days": deadline["values"]["deadline_days"], "excluded": _q(clock["five_year"]),
                  "included": None, "headline_change": control["state"]},
        "spread": _spread(spread["headlines"]["sb1346"]),
        "pair_pointer": "/pairs/" + OUT + "|" + BOTH,
        "limits": [
            "The two proposals expired. Whether the home rule provision covers both cities remains a question for counsel.",
            "The paired change covers ADU permissions with the deadline off in both runs. The deadline has its own line only outside the two cities.",
            "The Pittsburgh estimate reflects a change in Allegheny County coverage. County medians need not add to the state median.",
            "The standalone detached benchmark differs from the detached component on shared lots. The published pairs cover all types together.",
            "These are modelled permits relative to current law. ADU estimates may run high. The ranges describe simulated futures.",
        ],
    }


if __name__ == "__main__":
    print(json.dumps(build_reach(), sort_keys=True, indent=2))
