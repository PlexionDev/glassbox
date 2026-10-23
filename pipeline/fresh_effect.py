"""Fresh-case effect estimator: the donor list, the guarded synthetic control and the runner the fresh-case spec names.

What:   The D-083 fresh cases (Raleigh, Grand Rapids) are scored on their forecast; their actual effect is estimated by
        the method fixed in validation/retrocasts/fresh_effect_spec.json (D-229, amended before any pre-registration,
        D-274). This module is that method's code:
          donors <case>    the donor list, from PRE-PERIOD rows only (2000 through the year before the reform year):
                           cities of the case's Census region in the BPS place files with a complete pre-period record
                           and a pre-period mean of the scored series of at least DONOR_RULES min_pre_mean units; minus
                           every place in a state with a sealed, fresh or reserve case, every tuning-case place, and
                           every place under a reform in validation/retrocasts/fresh_donor_exclusions.json in force in
                           the pre-period's last 3 years or the scored years; the pool_cap places nearest the treated
                           city in pre-period mean (log scale), ties by key. Each variant's synthetic-control blend is
                           the nearest donors of that pool by pre-period index path, below the number of fit years
                           (pipeline/effect_estimation.py SC_GUARD). Before the cap, a city missing any scored year is
                           dropped, from year coverage only (identifier columns of the scored-year files, sealed rows
                           skipped, no value read), and an exclusion or tuning entry of the region that matches no
                           permit record refuses the build (D-277). Written to validation/retrocasts/<case>/
                           effect_donors.json with its SHA-256 (no outcome year is read, so no outcome is in it).
          estimate <case>  both estimators (two base variants, the D-084 gate with the synthetic-control guard), the
                           in-time placebo (reported) and the label. Refuses until the case's outcome gate is open
                           (pipeline.retrocast.may_load_outcomes) and its score exists, and unless the donor list
                           matches its file and the current spec.
        The donor rules here do not use outcomes: they read pre-period rows, the case file's definition (place,
        structure, reform date, scored years) and the exclusion list.
Why:    The red-team review (H3) found the spec's estimator, donor list and overfit guard missing from the code; without
        them an exact pre-fit could pass condition (a) and set the label by design.
Never:  reads a value from a BPS file for a year at or after the reform year before the case is scored (the coverage
        check reads identifier columns only, with sealed rows skipped), or a pre-period file holding any unscored sealed
        year (it refuses instead); prints no forecast or outcome value.
Usage:  uv run python -m pipeline.fresh_effect {donors|estimate} <case>
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import sys
from pathlib import Path

from pipeline import effect_estimation as E
from pipeline import retrocast as R

SPEC = R.CASE_OUT / "fresh_effect_spec.json"
EXCLUSIONS = R.CASE_OUT / "fresh_donor_exclusions.json"
DONOR_FILE = "effect_donors.json"
FIRST_YEAR = 2000
DONOR_RULES = {"version": "fresh-donors-1", "min_pre_mean": 5.0, "pool_cap": 60, "recent_pre_years": 3,
               "excluded_states": {"37": "North Carolina", "26": "Michigan", "53": "Washington", "30": "Montana"}}
# D-277 (ruling 3): the estimate is blocked only if fewer comparison cities than this remain: the spec's placebo minimum
# (at least 9 eligible space placebos, pipeline/effect_estimation.py GATE placebo_min_eligible).
MIN_DONORS = E.GATE["placebo_min_eligible"]
MEASURES = {"2-4": ("units_2", "units_34"), "1": ("units_1",), "5+": ("units_5p",)}


class Refused(SystemExit):
    """A gate refused; nothing was read or written."""


# ---------------------------------------------------------------- pure rules (tested on synthetic series)

def reform_window(case: dict) -> tuple[int, list[int], list[int]]:
    """(reform year, pre-period years, scored years) from the case file's definition."""
    ry = dt.date.fromisoformat(case["reform_date"]).year
    y0, y1 = case["outcome"]["years"]
    return ry, list(range(FIRST_YEAR, ry)), list(range(int(y0), int(y1) + 1))


def excluded_reforms(doc: dict, pre: list[int], scored: list[int], recent: int = DONOR_RULES["recent_pre_years"]) -> list[dict]:
    """Reforms of the exclusion list in force in the pre-period's last `recent` years or the scored years. Refuses a
    draft list or an entry not checked against its official text."""
    if "status" in doc:
        raise Refused(f"{EXCLUSIONS.name}: status {str(doc['status'])[:80]!r}: check each entry against its official text and remove the status first")
    window = set(pre[-recent:]) | set(scored)
    out = []
    for r in doc.get("reforms", []):
        if not ((r.get("verified") is True and r.get("citation")) or ruled_conservative(r)):
            raise Refused(f"{EXCLUSIONS.name}: {r.get('id')}: not checked against its official text (and no ruling to exclude it unverified)")
        until = r.get("in_force_to") or 9999
        if any(int(r["in_force_from"]) <= y <= int(until) for y in window):
            out.append(r)
    return out


CONSERVATIVE = "unverified reform, excluded conservatively"
RULED_CONSERVATIVE = frozenset({"chicago_adu_2021", "gainesville_2022"})  # the two entries ruling 4 names


def ruled_conservative(r: dict) -> bool:
    """D-277 (Paul, 2026-10-22, ruling 4): an entry whose reform could not be checked against its official text is still
    excluded when the ruling says so; it carries the ruling and the label, and is disclosed."""
    return (r.get("id") in RULED_CONSERVATIVE and r.get("verified") is False and r.get("label") == CONSERVATIVE
            and str(r.get("ruling", "")).startswith("D-277"))


def entry_places(r: dict) -> list[str] | None:
    """The 5-digit FIPS place codes an entry names (`fips_place` or `fips_places`); None = the whole state."""
    if r.get("fips_places"):
        return list(r["fips_places"])
    return [r["fips_place"]] if r.get("fips_place") else None


def unmatched_entries(entries: list[dict], tuning: dict[str, str], series: dict, keys_of: dict[str, set[str]], region, region_of) -> list[str]:
    """D-277 (ruling 2): every exclusion entry and tuning place in the case's region must match a permit record of the
    region's pre-period files (a place code that matches nothing would let the place through silently)."""
    bad = []
    for r in entries:
        if region_of(r["state"]) != region:
            continue
        if r.get("bps_keys"):  # a county-level permit office, resolved from its county FIPS code (bps_key_basis)
            bad += [f"{r['id']} (BPS key {k})" for k in r["bps_keys"] if k not in series]
            continue
        places = entry_places(r)
        if places is None:
            if not any(k[:2] == r["state"] for k in series):
                bad.append(f"{r['id']} (state {r['state']})")
            continue
        bad += [f"{r['id']} ({r['state']}{fp})" for fp in places if not keys_of.get(r["state"] + fp)]
    bad += [f"tuning place {g} ({c})" for g, c in sorted(tuning.items()) if region_of(g[:2]) == region and not keys_of.get(g)]
    return bad


def pool(treated_pre: dict[int, float], candidates: dict[str, dict[int, float]], pre: list[int], *, drop: set[str],
         cap: int = DONOR_RULES["pool_cap"], min_mean: float = DONOR_RULES["min_pre_mean"]) -> list[dict]:
    """Donor pool (pre-period only): complete pre-period records, mean at least min_mean, keys not in `drop`; the cap
    nearest the treated unit in log pre-period mean, ties by key."""
    tm = sum(treated_pre[y] for y in pre) / len(pre)
    if tm <= 0:
        raise ValueError("treated series has no positive pre-period mean")
    rows = []
    for k in sorted(candidates):
        s = candidates[k]
        if k in drop or not all(y in s for y in pre):
            continue
        m = sum(s[y] for y in pre) / len(pre)
        if m >= min_mean:
            rows.append({"key": k, "pre_mean": round(m, 3), "log_distance": round(abs(math.log(m) - math.log(tm)), 6)})
    return sorted(rows, key=lambda r: (r["log_distance"], r["key"]))[:cap]


def variants(reform_year: int, pre: list[int]) -> dict[str, dict]:
    """The spec's two base variants: base = the last 3 pre-reform years, synthetic control fitted over the whole
    pre-period; the anticipation variant moves both one year earlier (its fit ends a year before the reform year - 1)."""
    return {"main": {"base": pre[-3:], "sc_fit": pre},
            "anticipation_free": {"base": pre[-4:-1], "sc_fit": pre[:-1]}}


def sc_subsets(treated_pre: dict[int, float], donors: dict[str, dict[int, float]], pre: list[int], reform_year: int) -> dict[str, list[str]]:
    """Each variant's synthetic-control donors (nearest by pre-period index path, under the guard's cap): fixed with the
    donor list, from pre-period rows only."""
    return {name: sorted(E.nearest_path_donors(treated_pre, donors, v["sc_fit"], E.sc_donor_cap(len(v["sc_fit"]))))
            for name, v in variants(reform_year, pre).items()}


def estimate_from_series(treated: dict[int, float], donors: dict[str, dict[int, float]], pre: list[int], scored: list[int],
                         reform_year: int) -> dict:
    """Both estimators in both variants under the guard, the D-084 gate and the in-time placebo (reported only: the spec
    gives it no decision rule)."""
    years = pre + scored
    runs = {name: E.run_variant(sc_treated=treated, sc_donors=donors, sc_pre=v["sc_fit"], sc_post=scored,
                                did_treated={"treated": treated}, did_controls=donors, did_groups={k: [k] for k in donors},
                                did_years=years, did_pre=pre, base=v["base"], scored=scored, did_stat="mean_post_att", sc_guard=E.SC_GUARD)
            for name, v in variants(reform_year, pre).items()}
    g = E.gate(runs)
    fake = reform_year - 4
    fit, ev = [y for y in pre if y < fake], [y for y in pre if y >= fake]
    floor = E.SC_GUARD["rmspe_floor"]
    core = E.synth_core(treated, E.nearest_path_donors(treated, donors, fit, E.sc_donor_cap(len(fit))), fit, ev, floor)
    time_placebo = {"fake_reform": fake, "fit_years": [fit[0], fit[-1]], "post_pre_ratio": round(core["ratio"], 3) if core["ratio"] is not None else None,
                    "effect_units": round(E._effect(treated, core, ev), 1), "design": E.sc_design(core, fit),
                    "treated_post_pre_ratio": runs["main"]["synthetic_control"]["post_pre_ratio"], "use": "reported only (no decision rule in the spec)"}
    return {"result_label": g["label"], "gate": g, "variants": {k: E._public(v) for k, v in runs.items()}, "synthetic_placebo_time": time_placebo,
            "guard": dict(E.SC_GUARD), "comparison_with_model": "only under 'estimated effect' (spec model_comparison); not drawn here"}


# ---------------------------------------------------------------- reading BPS place files (pre-period, or after scoring)

def _seal_refusal(region: tuple[str, str], years: list[int]) -> str | None:
    from adapters.national import census_bps_place as bp
    for x in R.unscored_seals():
        if bp._region(x.get("state") or x["geoid"][:2]) == region and any(y >= int(x["first_sealed_year"]) for y in years):
            return x["case_id"]
    return None


def region_series(case: dict, region: tuple[str, str], years: list[int], *, after_score: bool = False) -> tuple[dict[str, dict[int, float]], dict[str, set[str]], list[dict]]:
    """The scored series (the case's structure) by BPS key (state + BPS ID) and year, the keys of each FIPS place (from
    the files that carry FIPS place codes), and one record per file. Refuses, before any download, a year at or after
    the reform year unless the case is scored (after_score), and any year whose region file holds an unscored seal."""
    from adapters.national import census_bps_place as bp
    ry = dt.date.fromisoformat(case["reform_date"]).year
    if not after_score and any(y >= ry for y in years):
        raise Refused(f"{case['id']}: years from {ry} on are outcome years: the donor list reads pre-period rows only")
    if after_score and not (R.may_load_outcomes(case["id"]) and (R.CASE_OUT / case["id"] / "score.json").exists()):
        raise Refused(f"{case['id']}: the outcome gate is shut or the case is not scored: effect estimation waits for the score")
    sealed = _seal_refusal(region, years)
    if sealed:
        raise Refused(f"{case['id']}: the {region[0]} region files for these years hold sealed years of {sealed}: not read")
    cols = MEASURES.get(str((case.get("place") or {}).get("structure")))
    if not cols:
        raise Refused(f"{case['id']}: place.structure {case.get('place', {}).get('structure')!r} has no scored-series columns")
    raw, recs = R._fetch(f"bps_place_fresh_effect_{case['id']}", [(f"https://www2.census.gov/econ/bps/Place/{region[0]}%20Region/{region[1]}{y}a.txt", f"{region[1]}{y}a.txt") for y in years])
    series: dict[str, dict[int, float]] = {}
    keys_of: dict[str, set[str]] = {}
    for y in years:
        for r in bp._rows(raw / f"{region[1]}{y}a.txt"):
            k = r["state_fips"] + r["bps_id"]
            series.setdefault(k, {}).setdefault(y, 0.0)
            series[k][y] += sum(r[c] for c in cols)
            if r["fips_place"].strip("0"):
                keys_of.setdefault(r["state_fips"] + r["fips_place"].zfill(5), set()).add(k)
    return series, keys_of, [{"url": x.get("url"), "sha256": x.get("sha256")} for x in recs]


def keys_from_lines(lines, drop, require: tuple[str, ...] = (), dropped: dict | None = None) -> set[str]:
    """Coverage only (D-277, ruling 3): the BPS keys (state + BPS ID) with a row in one place file, read from the
    identifier columns alone (survey year, state, BPS ID, FIPS place); no value column is parsed. Rows of a sealed place
    in its sealed years, and rows sharing a sealed row's BPS ID, are skipped; a seal in force that matches no row
    refuses the file (pipeline.retrocast D-102 rule)."""
    import csv
    reader = csv.reader(lines)
    header = next(reader, None) or []
    if "FIPS Place" not in header:
        raise Refused("a BPS place file without a FIPS Place column: sealed rows cannot be identified, so it is not read")
    fc = header.index("FIPS Place")
    ids = []
    for rec in reader:
        if len(rec) >= 30 and rec[0].strip().isdigit():
            y = int(rec[0])
            ids.append((y if 1900 <= y <= 2100 else 1900 + y // 100, rec[1].strip().zfill(2), rec[2].strip(), rec[fc].strip().zfill(5)))
    if len({i[0] for i in ids}) > 1:
        raise Refused("a BPS place file with more than one survey year: sealed rows cannot be dated, so it is not read")
    sealed = {(st, bid): drop(y, st, fp) for y, st, bid, fp in ids if drop(y, st, fp) is not None}
    missing = sorted(set(require) - set(sealed.values()))
    if missing:
        raise Refused(f"no row matched the seal of {', '.join(missing)}: the file is not read")
    if dropped is not None:
        for y, st, bid, fp in ids:
            if (st, bid) in sealed:
                dropped[sealed[(st, bid)]] = dropped.get(sealed[(st, bid)], 0) + 1
    return {st + bid for y, st, bid, fp in ids if (st, bid) not in sealed}


def scored_year_coverage(case: dict, region: tuple[str, str], scored: list[int]) -> tuple[set[str], list[dict]]:
    """D-277 (ruling 3): the BPS keys with a row in every scored year, from year coverage only: each scored-year region
    file is read into memory, its identifier columns only (keys_from_lines), every sealed place's rows dropped on their
    identifiers. No value of any year is read, so no outcome is. Returns (keys, one record per file: url, sha256)."""
    import io
    from adapters.national import census_bps_place as bp
    seals = [x for x in R.place_seals() if bp._region(x["state"]) == region]
    drop = R._seal_drop(seals)
    covered: set[str] | None = None
    files = []
    for y in scored:
        url = f"https://www2.census.gov/econ/bps/Place/{region[0]}%20Region/{region[1]}{y}a.txt"
        data = R._fetch_bytes(url)
        sha = hashlib.sha256(data).hexdigest()
        in_force = tuple(sorted({x["case_id"] for x in seals if y >= x["from"]}))
        dropped: dict[str, int] = {}
        try:
            keys = keys_from_lines(io.StringIO(data.decode("latin-1"), newline=""), drop, in_force, dropped)
        finally:
            del data  # held in memory only; the release archive keeps the bytes as fetched (hashed, never parsed there)
        files.append({"url": url, "sha256": sha, "storage": "memory", "keys_kept": len(keys), "sealed_rows_dropped": dropped})
        covered = keys if covered is None else covered & keys
    # D-102 audit trail: every read of a region file holding sealed years is logged (identifiers only, never a value).
    R.log_sealed_read(case["id"], "D-277", "coverage only: comparison cities with a row in every scored year (identifier columns; no value read)", region[0], files)
    return covered or set(), [{"url": f["url"], "sha256": f["sha256"]} for f in files]


def _tuning_places() -> dict[str, str]:
    out = {}
    for f in sorted(R.CASES.glob("*.json")):
        c = json.loads(f.read_text())
        if c.get("label") == "tuning" and (c.get("place") or {}).get("geoid"):
            out[c["place"]["geoid"]] = c["id"]
    return out


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build_donors(case_id: str) -> dict:
    """The donor list (see the module header), from pre-period rows only."""
    from adapters.national import census_bps_place as bp
    spec = json.loads(SPEC.read_text())
    if case_id not in spec.get("cases", {}):
        raise Refused(f"{case_id}: not a case of {SPEC.name}")
    case = R.load_case(case_id)
    ry, pre, scored = reform_window(case)
    doc = json.loads(EXCLUSIONS.read_text())
    reforms = excluded_reforms(doc, pre, scored)
    region = bp._region(case["state"])
    series, keys_of, files = region_series(case, region, pre)
    bad = unmatched_entries(doc.get("reforms", []), _tuning_places(), series, keys_of, region, bp._region)
    if bad:
        raise Refused(f"{case_id}: exclusion or tuning entries match no permit record in the {region[0]} region files: {'; '.join(bad)} (D-277)")
    geoid = case["place"]["geoid"]
    tkeys = keys_of.get(geoid)
    if not tkeys:
        raise Refused(f"{case_id}: the treated place {geoid} has no BPS key in the pre-period files")
    treated = treated_series(series, tkeys, pre, case_id)
    drop = set(tkeys)
    drop |= {k for k in series if k[:2] in DONOR_RULES["excluded_states"]}
    tuning = _tuning_places()
    drop |= {k for g in tuning for k in keys_of.get(g, set())}
    drop |= {k for r in reforms if r.get("bps_keys") for k in r["bps_keys"]}  # county-level permit offices (D-277)
    drop |= {k for r in reforms if not r.get("bps_keys") and not entry_places(r) for k in series if k[:2] == r["state"]}  # statewide: every key of the state
    drop |= {k for r in reforms if entry_places(r) for fp in entry_places(r) for k in keys_of.get(r["state"] + fp, set())}
    # D-277 (ruling 3): a comparison city missing any scored year is dropped before the cap, from year coverage only.
    covered, coverage_files = scored_year_coverage(case, region, scored)
    uncovered = {k for k in series if k not in drop and k not in covered}
    rows = pool(treated, series, pre, drop=drop | uncovered)
    if len(rows) < MIN_DONORS:
        raise Refused(f"{case_id}: {len(rows)} comparison cities remain, fewer than the spec's minimum of {MIN_DONORS} (D-277)")
    donors = {r["key"]: series[r["key"]] for r in rows}
    record = {"case_id": case_id, "decision": "D-274", "rules": {**DONOR_RULES, "excluded_states": sorted(DONOR_RULES["excluded_states"])},
              "spec_sha256": sha256_file(SPEC), "exclusions_sha256": sha256_file(EXCLUSIONS), "region": region[0],
              "pre_period": [pre[0], pre[-1]], "reform_year": ry, "scored_years": [scored[0], scored[-1]],
              "treated": {"geoid": geoid, "bps_keys": sorted(tkeys)},
              "excluded": {"tuning_places": sorted(tuning), "reforms": [r["id"] for r in reforms],
                           "missing_a_scored_year": len(uncovered),
                           "coverage_check": "year coverage only (identifier columns of the scored-year files; no value read; D-277)"},
              "minimum_donors": MIN_DONORS, "coverage_files": coverage_files,
              "pool": rows, "synthetic_control_donors": sc_subsets(treated, donors, pre, ry), "files": files,
              "note": "Built from pre-period rows only; post-period rows are outcomes, read only after the score (spec donors.fixed)."}
    return record


def write_donors(case_id: str) -> dict:
    rec = build_donors(case_id)
    out = R.CASE_OUT / case_id / DONOR_FILE
    if out.exists():
        raise Refused(f"{out.relative_to(R.ROOT)} exists: the donor list is written once, before pre-registration")
    out.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
    return {"path": str(out.relative_to(R.ROOT)), "sha256": sha256_file(out), "donors": len(rec["pool"])}


def check_donor_record(rec: dict, case: dict) -> None:
    """The donor list is this case's, under the current spec and exclusion list, for the case's current definition
    (reform year, windows, place), and from pre-period years only."""
    case_id = case["id"]
    if rec.get("case_id") != case_id or rec.get("spec_sha256") != sha256_file(SPEC) or rec.get("exclusions_sha256") != sha256_file(EXCLUSIONS):
        raise Refused(f"{case_id}: {DONOR_FILE} was not built for this case under the current {SPEC.name} and {EXCLUSIONS.name}")
    ry, pre, scored = reform_window(case)
    if [rec.get("reform_year"), rec.get("pre_period"), rec.get("scored_years"), (rec.get("treated") or {}).get("geoid")] != [ry, [pre[0], pre[-1]], [scored[0], scored[-1]], case["place"]["geoid"]]:
        raise Refused(f"{case_id}: {DONOR_FILE} does not match the case file's reform year, windows or place")
    if not rec.get("pool") or rec["pre_period"][1] >= rec["reform_year"]:
        raise Refused(f"{case_id}: {DONOR_FILE} is empty or reaches past the pre-period")


def treated_series(series: dict[str, dict[int, float]], keys, years: list[int], case_id: str) -> dict[int, float]:
    """The treated place's series over `years`; refuses a year in which none of its BPS keys has a row (never a zero)."""
    gaps = [y for y in years if not any(y in series.get(k, {}) for k in keys)]
    if gaps:
        raise Refused(f"{case_id}: the treated place has no BPS row in {gaps}: not filled with zeros")
    return {y: sum(series.get(k, {}).get(y, 0.0) for k in keys) for y in years}


def estimate(case_id: str) -> dict:
    from adapters.national import census_bps_place as bp
    case = R.load_case(case_id)
    rec = json.loads((R.CASE_OUT / case_id / DONOR_FILE).read_text())
    check_donor_record(rec, case)
    ry, pre, scored = reform_window(case)
    series, _, files = region_series(case, bp._region(case["state"]), pre + scored, after_score=True)
    keys = [r["key"] for r in rec["pool"]]
    missing = [k for k in keys if not all(y in series.get(k, {}) for y in pre + scored)]
    donors = {k: series[k] for k in keys if k not in missing}  # a donor without a full record is dropped and listed
    treated = treated_series(series, rec["treated"]["bps_keys"], pre + scored, case_id)
    if len(donors) < MIN_DONORS:  # D-277 (ruling 3): blocked only if fewer than the minimum remain
        raise Refused(f"{case_id}: {len(donors)} donors with a full record remain, fewer than the spec's minimum of {MIN_DONORS} (D-277)")
    res = estimate_from_series(treated, donors, pre, scored, ry)
    used = {k: v["synthetic_control"]["design"]["donors_used"] for k, v in res["variants"].items()}
    # D-277: with no donor dropped, each blend must be the registered one; with a donor dropped for a missing year, each
    # blend must be the one the registered rule chooses from the remaining donors (pre-period rows only).
    expected = rec["synthetic_control_donors"] if not missing else sc_subsets({y: treated[y] for y in pre}, {k: {y: v[y] for y in pre} for k, v in donors.items()}, pre, ry)
    if used != expected:
        raise Refused(f"{case_id}: the synthetic-control donors differ from those the registered rule gives")
    return {"case": case_id, "donors": {"file": DONOR_FILE, "sha256": sha256_file(R.CASE_OUT / case_id / DONOR_FILE), "dropped_incomplete": missing,
                                        "synthetic_control_donors_as_registered": used == rec["synthetic_control_donors"]},
            "files": files, **res}


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in ("donors", "estimate"):
        print(__doc__.split("Usage:")[1].strip())
        return 2
    cmd, case_id = sys.argv[1], sys.argv[2]
    if cmd == "donors":
        print(json.dumps(write_donors(case_id), indent=1))
        return 0
    out = R.CASE_OUT / case_id / "effect_estimation.json"
    if out.exists():
        raise Refused(f"{out.relative_to(R.ROOT)} exists: the fresh-case effect is estimated once")
    res = estimate(case_id)
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({"case": case_id, "label": res["result_label"], "failed": res["gate"]["failed_conditions"]}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
