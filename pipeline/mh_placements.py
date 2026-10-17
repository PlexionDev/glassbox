"""Manufactured-home placements: the net-homes line's baseline and its check against Census placements (E-088, D-124).

What:   Two outputs from three public-domain Census Manufactured Housing Survey (MHS) tables:
          validation/manufactured_placements.json        what a run reads: per state, new manufactured homes placed for
                                                         residential use per year (shipments 2021-2025 × the region's
                                                         placements ÷ shipments), with its range;
          validation/manufactured_placements_check.json  the check of that method against the last published state
                                                         placements (2009-2013), with the pre-registered pass rule.
Why:    Building permits (Census BPS) leave out manufactured homes, so net homes miss them. MHS counts them as shipments
        (to each state, every year) and placements (homes sold and placed for residential use: by state through 2013,
        by region since 2014). Shipments are not placements: some homes go to dealer stock, to non-residential use, or
        are placed in a later year. The run reports placements on their own labelled line, never in permit counts.
Method: Implied state placements in year y = state shipments_y × (region placements_y ÷ region shipments_y), the region
        shipments being the sum of its states' shipments. Baseline: the 2021-2025 mean shipments × a ratio drawn
        triangular (the region's lowest yearly 2021-2025 ratio, its five-year pooled ratio, and an upper end of 1.0;
        E-090), × exp(e), e ~ Normal(0, s), s = the spread (standard deviation) of the log error of the same method
        across states in 2009-2013, the last years with published state placements, taken by state size (E-090):
        states placing at least 500 homes a year use the spread of the evaluated states; smaller states use the spread
        of the states below that floor (all five years published). Upper end 1.0 (E-090): in 2009-2013 placements about
        equalled shipments (regional ratios 0.91-1.18 by year), and homes shipped to dealer stock are placed later, so
        over time placements cannot run much below shipments unless homes leave residential use; the current-survey
        ratios (0.48-0.80) likely run low. Small states (E-090): central placements 2021-2025 below the same 500-a-year
        floor that set the evaluated sample, so the spread applied to a state matches the size of the states it was
        measured on. Check (2009-2013): implied vs published state placements, five-year
        sums, on states with every year published (no "S") and at least 500 placements a year. Pass rule (registered
        in E-088 before the comparison was run): median |ln(implied ÷ published)| ≤ ln 1.25 and Spearman rank
        correlation ≥ 0.90; if fewer than 15 states qualify, the 500 floor drops to 300. Reported, not gating: the same
        errors for shipments taken as placements (the lever's chassis base), the national and regional ratio of
        placements to shipments by year, and Pennsylvania and New Hampshire.
Sources (US government works, public domain):
        https://www2.census.gov/programs-surveys/mhs/tables/time-series/annual_shipmentstostates.xlsx (shipments, 1994-)
        https://www2.census.gov/programs-surveys/mhs/tables/time-series/place_hist.xlsx  (placements by state, 1980-2013)
        https://www2.census.gov/programs-surveys/mhs/tables/time-series/Annual_Char.xlsx (placements by region, 2014-)
Usage:  uv run python -m pipeline.mh_placements [--shipments PATH --state-placements PATH --region-placements PATH]
        (without the paths each table is downloaded from census.gov)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import urllib.request
from datetime import date
from io import BytesIO
from pathlib import Path

import openpyxl

from pipeline import mh_shipments

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/manufactured_placements.json"
CHECK = ROOT / "validation/manufactured_placements_check.json"
BASE = "https://www2.census.gov/programs-surveys/mhs/tables/time-series/"
URLS = {"shipments": BASE + "annual_shipmentstostates.xlsx", "state_placements": BASE + "place_hist.xlsx",
        "region_placements": BASE + "Annual_Char.xlsx"}
CHECK_YEARS = [2009, 2010, 2011, 2012, 2013]  # the last five years with published state placements
BASE_YEARS = [2021, 2022, 2023, 2024, 2025]  # as the lever's shipments (validation/manufactured_shipments.json)
REGIONS = {
    "Northeast": ["09", "23", "25", "33", "34", "36", "42", "44", "50"],
    "Midwest": ["17", "18", "19", "20", "26", "27", "29", "31", "38", "39", "46", "55"],
    "South": ["01", "05", "10", "11", "12", "13", "21", "22", "24", "28", "37", "40", "45", "47", "48", "51", "54"],
    "West": ["02", "04", "06", "08", "15", "16", "30", "32", "35", "41", "49", "53", "56"],
}
REGION_OF = {f: r for r, fs in REGIONS.items() for f in fs}
# Pre-registered (E-088): evaluation floor, its fallback, and the pass thresholds.
MIN_PER_YEAR, MIN_PER_YEAR_FALLBACK, MIN_STATES = 500, 300, 15
MAX_MEDIAN_ABS_LOG_ERROR, MIN_SPEARMAN = math.log(1.25), 0.90
# E-090: the ratio's upper end (every shipment placed, the 2009-2013 level) and the small-state floor (placements a year).
RATIO_UPPER = 1.0
SMALL_STATE_FLOOR = MIN_PER_YEAR


def _num(v) -> float | None:
    """A table cell in thousands → homes; None for a suppressed ('S'), withheld ('X'/'Z') or blank cell."""
    if isinstance(v, (int, float)):
        return float(v) * 1000
    return None


def parse_state_placements(raw: bytes, years: list[int] = CHECK_YEARS) -> tuple[dict[str, dict], dict[str, dict]]:
    """place_hist.xlsx, first sheet: (states, regions), each {key: {year: homes or None}}. Year labels sit in the
    second row above each 'Total' column; state names in the second column, region names in the first."""
    ws = openpyxl.load_workbook(BytesIO(raw), data_only=True, read_only=True).worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    ycol = {}
    for r in rows[:6]:
        for j, c in enumerate(r):
            if isinstance(c, (int, float)) and 1980 <= c <= 2030:
                ycol[int(c)] = j
    if not all(y in ycol for y in years):
        raise SystemExit(f"place_hist: year columns {sorted(ycol)} lack some of {years}")
    names = {v: k for k, v in mh_shipments.FIPS.items()}
    states: dict[str, dict] = {}
    regions: dict[str, dict] = {}
    for r in rows:
        a = str(r[0]).strip() if r and r[0] is not None else ""
        b = str(r[1]).strip() if len(r) > 1 and r[1] is not None else ""
        if a in REGIONS:
            regions[a] = {str(y): _num(r[ycol[y]]) for y in years}
        elif b in mh_shipments.FIPS:
            states[mh_shipments.FIPS[b]] = {str(y): _num(r[ycol[y]]) for y in years}
    missing = sorted(names[f] for f in REGION_OF if f not in states and f != "11")
    if missing or set(regions) != set(REGIONS):
        raise SystemExit(f"place_hist: unexpected layout (missing states {missing}, regions {sorted(regions)})")
    return states, regions


def parse_region_placements(raw: bytes, years: list[int] = BASE_YEARS) -> dict[str, dict]:
    """Annual_Char.xlsx, sheet 'Characteristics': homes sold and placed for residential use by region, the 'Total'
    column under each year label ('2025 1' carries a footnote mark). The region total is the first row named for it."""
    wb = openpyxl.load_workbook(BytesIO(raw), data_only=True, read_only=True)
    ws = wb["Characteristics"]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    ycol = {}
    for r in rows[:8]:
        for j, c in enumerate(r):
            tok = str(c).split()[0] if c is not None and str(c).strip() else ""
            if tok.isdigit() and 2014 <= int(tok) <= 2030:
                ycol[int(tok)] = j
    if not all(y in ycol for y in years):
        raise SystemExit(f"Annual_Char: year columns {sorted(ycol)} lack some of {years}")
    out: dict[str, dict] = {}
    for r in rows:
        a = str(r[0]).strip() if r and r[0] is not None else ""
        if (a in REGIONS or a == "United States") and a not in out:
            vals = {str(y): _num(r[ycol[y]]) for y in years}
            if any(v is None for v in vals.values()):
                raise SystemExit(f"Annual_Char: {a} has a withheld total in {vals}")
            out[a] = vals
    if set(out) != set(REGIONS) | {"United States"}:
        raise SystemExit(f"Annual_Char: unexpected layout (rows {sorted(out)})")
    for y in years:  # the four region rows must add up to the national row (rounding to 0.1 thousand)
        tot = sum(out[r][str(y)] for r in REGIONS)
        if abs(tot - out["United States"][str(y)]) > 0.01 * out["United States"][str(y)] + 200:
            raise SystemExit(f"Annual_Char {y}: regions sum to {tot:.0f}, United States {out['United States'][str(y)]:.0f}")
    return out


def region_ratios(ship: dict[str, dict], place: dict[str, dict], years: list[int]) -> dict[str, dict]:
    """Region → {year: placements ÷ the sum of its states' shipments}."""
    out = {}
    for reg, fs in REGIONS.items():
        out[reg] = {}
        for y in years:
            s = sum(ship[f]["shipments"][str(y)] for f in fs if f in ship)
            p = place[reg][str(y)]
            out[reg][str(y)] = p / s if s > 0 and p is not None else None
    return out


def spearman(x: list[float], y: list[float]) -> float:
    """Rank correlation with average ranks for ties."""
    def ranks(v: list[float]) -> list[float]:
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return r
    rx, ry = ranks(x), ranks(y)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den > 0 else float("nan")


def check(ship: dict[str, dict], states: dict[str, dict], regions: dict[str, dict]) -> dict:
    """The 2009-2013 comparison of implied with published state placements (five-year sums)."""
    ratio = region_ratios(ship, regions, CHECK_YEARS)
    rows = []
    for f, place in sorted(states.items()):
        if f not in ship:
            continue
        reg = REGION_OF[f]
        published = None if any(place[str(y)] is None for y in CHECK_YEARS) else sum(place[str(y)] for y in CHECK_YEARS)
        shipped = sum(ship[f]["shipments"][str(y)] for y in CHECK_YEARS)
        if any(ratio[reg][str(y)] is None for y in CHECK_YEARS):
            raise SystemExit(f"{reg}: no placements ÷ shipments ratio in some of {CHECK_YEARS}")
        implied = sum(ship[f]["shipments"][str(y)] * ratio[reg][str(y)] for y in CHECK_YEARS)
        rows.append({"fips": f, "name": ship[f]["name"], "region": reg, "published_2009_2013": published,
                     "implied_2009_2013": round(implied), "shipments_2009_2013": shipped,
                     "log_error_implied": round(math.log(implied / published), 4) if published and implied > 0 else None,
                     "log_error_shipments_as_placements": round(math.log(shipped / published), 4) if published and shipped > 0 else None})
    floor = MIN_PER_YEAR
    def qualifies(r: dict, fl: int) -> bool:
        return bool(r["published_2009_2013"]) and r["published_2009_2013"] / len(CHECK_YEARS) >= fl and r["log_error_implied"] is not None
    ev = [r for r in rows if qualifies(r, floor)]
    if len(ev) < MIN_STATES:
        floor = MIN_PER_YEAR_FALLBACK
        ev = [r for r in rows if qualifies(r, floor)]
    for r in rows:
        r["evaluated"] = r in ev
    errs = [r["log_error_implied"] for r in ev]
    # E-090: the same errors for the states below the floor (every year published), the small-state spread.
    small = [r for r in rows if r not in ev and r["published_2009_2013"] and r["log_error_implied"] is not None]
    serrs = [r["log_error_implied"] for r in small]
    naive = [r["log_error_shipments_as_placements"] for r in ev]
    med_abs = statistics.median(abs(e) for e in errs) if errs else float("nan")
    rho = spearman([r["implied_2009_2013"] for r in ev], [r["published_2009_2013"] for r in ev]) if len(ev) > 2 else float("nan")
    within = lambda es, k: round(sum(abs(e) <= math.log(k) for e in es) / len(es), 3) if es else None  # noqa: E731
    return {
        "rows": rows,
        "evaluation": {
            "floor_placements_per_year": floor, "states_evaluated": len(ev),
            "median_abs_log_error": round(med_abs, 4), "median_abs_error_pct": round((math.exp(med_abs) - 1) * 100, 1),
            "median_log_error": round(statistics.median(errs), 4) if errs else None,
            "spearman": round(rho, 4),
            "share_within_25pct": within(errs, 1.25), "share_within_50pct": within(errs, 1.5),
            "log_error_sd": round(statistics.stdev(errs), 4) if len(errs) > 1 else None,
            "pass_rule": f"median |ln(implied / published)| <= ln 1.25 ({MAX_MEDIAN_ABS_LOG_ERROR:.4f}) and Spearman >= {MIN_SPEARMAN}",
            "passed": bool(errs) and med_abs <= MAX_MEDIAN_ABS_LOG_ERROR and rho >= MIN_SPEARMAN,
            "small_states": {
                "rule": f"all five years published and fewer than {floor} placements a year (E-090)",
                "states": len(small), "names": sorted(r["name"] for r in small),
                "log_error_sd": round(statistics.stdev(serrs), 4) if len(serrs) > 1 else None,
                "median_log_error": round(statistics.median(serrs), 4) if serrs else None,
                "median_abs_log_error": round(statistics.median(abs(e) for e in serrs), 4) if serrs else None,
                "mad_sd": round(1.4826 * statistics.median(abs(e - statistics.median(serrs)) for e in serrs), 4) if serrs else None,
            },
            "shipments_as_placements": {
                "median_log_error": round(statistics.median(naive), 4) if naive else None,
                "median_abs_log_error": round(statistics.median(abs(e) for e in naive), 4) if naive else None,
                "spearman": round(spearman([r["shipments_2009_2013"] for r in ev], [r["published_2009_2013"] for r in ev]), 4) if len(ev) > 2 else None,
            },
        },
        "region_ratio_2009_2013": {k: {y: round(v, 4) if v is not None else None for y, v in d.items()} for k, d in ratio.items()},
    }


def baseline(ship_now: dict[str, dict], region_now: dict[str, dict], split_sd: float, split_sd_small: float | None = None,
             small_floor: float = SMALL_STATE_FLOOR) -> dict:
    """Per state: placements per year implied for 2021-2025, the triangular ratio range the run draws from (upper end
    at least RATIO_UPPER, E-090) and the state-split spread by size (small: central placements below
    small_floor a year, the check's evaluation floor, use split_sd_small, never narrower than split_sd; E-090)."""
    sd_small = split_sd if split_sd_small is None else max(split_sd, split_sd_small)
    ratio = region_ratios(ship_now, region_now, BASE_YEARS)
    pooled = {}
    for reg, fs in REGIONS.items():
        s = sum(ship_now[f]["shipments"][str(y)] for f in fs if f in ship_now for y in BASE_YEARS)
        pooled[reg] = sum(region_now[reg][str(y)] for y in BASE_YEARS) / s
    out = {}
    for f in sorted(ship_now):
        reg = REGION_OF[f]
        rs = [ratio[reg][str(y)] for y in BASE_YEARS]
        mean_ship = sum(ship_now[f]["shipments"][str(y)] for y in BASE_YEARS) / len(BASE_YEARS)
        central = mean_ship * pooled[reg]
        small = central < small_floor
        out[f] = {"name": ship_now[f]["name"], "region": reg, "shipments_per_year_2021_2025": round(mean_ship, 1),
                  "ratio": {"min": round(min(rs), 4), "mode": round(pooled[reg], 4), "max": round(max(max(rs), RATIO_UPPER), 4)},
                  "ratio_max_current_survey": round(max(rs), 4),
                  "placements_per_year_central": round(central, 1),
                  "size_class": "small" if small else "large", "split_log_sd": sd_small if small else split_sd}
    us_ship = {str(y): sum(ship_now[f]["shipments"][str(y)] for f in ship_now) for y in BASE_YEARS}
    return {
        "states": out,
        "region_ratio_by_year": {k: {y: round(v, 4) for y, v in d.items()} for k, d in ratio.items()},
        "national_ratio_by_year": {y: round(region_now["United States"][y] / us_ship[y], 4) for y in us_ship},
        "state_split_log_sd": split_sd,
        "state_split_log_sd_small": sd_small,
        "ratio_upper": RATIO_UPPER,
        "ratio_upper_basis": "E-090: every shipment placed, the 2009-2013 level (regional placements ÷ shipments 0.91-1.18 "
                             "by year, about 1.0 pooled); homes shipped to dealer stock are placed later, so the "
                             "current-survey ratios (0.48-0.80) likely run low; above the region's highest 2021-2025 ratio",
        "small_state_rule": f"E-090: central placements 2021-2025 below {small_floor:g} a year (the floor of the "
                            "2009-2013 evaluated sample); these states take the log-error spread of the 2009-2013 states "
                            "below that floor (state_split_log_sd_small), the others the evaluated states' spread",
    }


def _get(name: str, path: str | None) -> bytes:
    if path:
        return Path(path).read_bytes()
    with urllib.request.urlopen(URLS[name], timeout=60) as r:  # noqa: S310 (fixed https URL)
        return r.read()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--shipments", help="saved annual_shipmentstostates.xlsx (default: download)")
    ap.add_argument("--state-placements", help="saved place_hist.xlsx (default: download)")
    ap.add_argument("--region-placements", help="saved Annual_Char.xlsx (default: download)")
    a = ap.parse_args()
    raw = {"shipments": _get("shipments", a.shipments), "state_placements": _get("state_placements", a.state_placements),
           "region_placements": _get("region_placements", a.region_placements)}
    ship_then = mh_shipments.parse(raw["shipments"], CHECK_YEARS)
    ship_now = mh_shipments.parse(raw["shipments"], BASE_YEARS)
    st, rg = parse_state_placements(raw["state_placements"])
    region_now = parse_region_placements(raw["region_placements"])
    chk = check(ship_then, st, rg)
    sd = chk["evaluation"]["log_error_sd"]
    if sd is None:
        raise SystemExit("too few evaluated states for a log-error spread")
    sources = {k: {"url": URLS[k], "sha256": hashlib.sha256(v).hexdigest()} for k, v in raw.items()}
    meta = {"source": "U.S. Census Bureau, Manufactured Housing Survey (HUD-sponsored; shipments from the Institute for "
                      "Building Technology & Safety); US government works, public domain",
            "sources": sources, "retrieved": date.today().isoformat(), "experiment": "E-088; E-090", "decision": "D-124; D-125"}
    ev = chk["evaluation"]
    base = baseline(ship_now, region_now, sd, ev["small_states"]["log_error_sd"], ev["floor_placements_per_year"])
    OUT.write_text(json.dumps({
        "what": "New manufactured homes placed for residential use per state and year, implied from 2021-2025 shipments "
                "and each region's placements ÷ shipments (the net-homes line, not in permit counts; E-088)",
        **meta, "years": BASE_YEARS,
        "method": "placements per year = mean 2021-2025 shipments × ratio (triangular: the region's lowest yearly "
                  "ratio, five-year pooled ratio, upper end 1.0, E-090) × exp(e), e ~ Normal(0, the state's "
                  "split_log_sd); split_log_sd = spread of the log error of this method across states of the same "
                  "size class, 2009-2013 (validation/manufactured_placements_check.json; small states E-090)",
        **base}, indent=1) + "\n")
    CHECK.write_text(json.dumps({
        "what": "Check of implied state placements (shipments × the region's placements ÷ shipments) against published "
                "MHS state placements, 2009-2013 (the last published years), and placements vs shipments (E-088)",
        **meta, "years": CHECK_YEARS,
        "note": "State placements were published through 2013 (MHS place_hist.xlsx; thousands, to 0.1); since 2014 MHS "
                "publishes placements by region only, so no later state check is possible. Shipments and placements "
                "of a year are not the same homes (a home may be placed in a later year).",
        "placements_vs_shipments_2021_2025": {"national": base["national_ratio_by_year"], "by_region": base["region_ratio_by_year"]},
        "pennsylvania_new_hampshire": {f: next((r for r in chk["rows"] if r["fips"] == f), None) for f in ("42", "33")},
        "implied_now_pennsylvania_new_hampshire": {f: base["states"][f] for f in ("42", "33")},
        **chk}, indent=1) + "\n")
    e = chk["evaluation"]
    print(f"wrote {OUT.relative_to(ROOT)}, {CHECK.relative_to(ROOT)}: {e['states_evaluated']} states evaluated, "
          f"median |log error| {e['median_abs_log_error']}, Spearman {e['spearman']}, passed {e['passed']}")


if __name__ == "__main__":
    main()
