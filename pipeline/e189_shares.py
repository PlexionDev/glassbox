"""E-189 seasonal shares (docs/E189-REGISTRATION.md section 3; D-337): the year-to-date share of the annual total, by state
and month, from already-published years only.

What:   For each state j, year y in 2015-2024 and month m in 1-12: r(j, y, m) = YTD_j,y(m) / A_j,y, where YTD_j,y(m) is the
        state year-to-date file st{yy}{mm}y.txt as first posted (units authorized, all building sizes, the "estimates with
        imputation" block) and A_j,y the state annual file st{yyyy}a.txt (same block). The ratio carries both the seasonal
        pattern and the gap between year-to-date files and annual reports, which is the gap E-189 crosses (annual
        forecast, year-to-date outcome).
        Primary share s_j(m): the median of r(j, y, m) over 2015-2024, needing at least MIN_YEARS valid years; otherwise
        the national share (median over years of the ratio of sums over every state valid that year).
        Sensitivity share (reported only): the same over 2022-2024, the years after the 2022 monthly redesign (at least
        2 valid years, else national).
        Envelope (reported only, the partial-year adjustment): the 10th, 25th, 75th and 90th percentiles (type 7) of
        r(j, y, m) over 2015-2024, same fallback.
        A year is valid for a state when both files hold the state's row and A > 0. A file kept by the G1 fetch as a
        server refusal page (st1509y.txt) counts as missing. Sealed state-years are skipped
        before their measures are read (pipeline/g1_data.py parse_state, through pipeline/sealed.py).
Why:    The forecast is an annual total; the 2026 outcome is a partial year. Scaling the annual forecast by a share
        fixed from earlier years compares like with like without reading any 2026 value.
Inputs: the G1 raw files (pipeline/g1_data.py fetch, 2026-10-19), only the names listed by input_files(): state monthly
        year-to-date files 2015-01 to 2024-12 and state annual files 2015-2024. Each is checked against its SHA-256 in
        validation/g1/provenance.json before it is parsed. No file dated 2025 or later is named, opened or hashed.
Output: validation/accuracy/e189/shares.json.
Usage:  uv run --frozen python -m pipeline.e189_shares build --raw <G1 raw folder>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = "validation/accuracy/e189/shares.json"
PROVENANCE = "validation/g1/provenance.json"
YEARS = tuple(range(2015, 2025))
SENS_YEARS = (2022, 2023, 2024)
MIN_YEARS = 7
MIN_SENS_YEARS = 2
STATES = ("01", "02", "04", "05", "06", "08", "09", "10", "11", "12", "13", "15", "16", "17", "18", "19", "20", "21", "22",
          "23", "24", "25", "26", "27", "28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "38", "39", "40", "41",
          "42", "44", "45", "46", "47", "48", "49", "50", "51", "53", "54", "55", "56")


def input_files() -> list[str]:
    """The only files read: state year-to-date files 2015-01..2024-12 and state annual files 2015..2024."""
    names = [f"st{y % 100:02d}{m:02d}y.txt" for y in YEARS for m in range(1, 13)]
    return names + [f"st{y}a.txt" for y in YEARS]


def q7(xs: list[float], p: float) -> float:
    """Type-7 quantile (linear interpolation), as numpy's default."""
    s = sorted(xs)
    pos = p * (len(s) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def ratios(ytd: dict[tuple[int, int], dict[str, int]], annual: dict[int, dict[str, int]]) -> dict:
    """{state: {month: {year: ratio}}} and the national {month: {year: ratio}} over states valid that year."""
    per: dict = {s: {m: {} for m in range(1, 13)} for s in STATES}
    nat: dict = {m: {} for m in range(1, 13)}
    for y in YEARS:
        a = annual.get(y, {})
        for m in range(1, 13):
            t = ytd.get((y, m), {})
            num = den = 0
            for s in STATES:
                if s in t and s in a and a[s] > 0:
                    per[s][m][y] = t[s] / a[s]
                    num, den = num + t[s], den + a[s]
            if den > 0:
                nat[m][y] = num / den
    return {"state": per, "national": nat}


def share_table(r: dict) -> dict:
    """Primary, sensitivity and envelope shares by state and month (module header)."""
    nat = r["national"]
    out: dict = {}
    for s in STATES:
        rows = {}
        for m in range(1, 13):
            v = r["state"][s][m]
            prim = [v[y] for y in YEARS if y in v]
            sens = [v[y] for y in SENS_YEARS if y in v]
            nat_prim = [nat[m][y] for y in YEARS if y in nat[m]]
            nat_sens = [nat[m][y] for y in SENS_YEARS if y in nat[m]]
            use = prim if len(prim) >= MIN_YEARS else nat_prim
            use_s = sens if len(sens) >= MIN_SENS_YEARS else nat_sens
            rows[str(m)] = {"share": round(statistics.median(use), 6), "valid_years": len(prim),
                            "basis": "state" if len(prim) >= MIN_YEARS else "national (fewer than 7 valid state years)",
                            "share_2022_2024": round(statistics.median(use_s), 6),
                            "basis_2022_2024": "state" if len(sens) >= MIN_SENS_YEARS else "national",
                            "envelope": {k: round(q7(use, p), 6) for k, p in (("p10", 0.1), ("p25", 0.25), ("p75", 0.75), ("p90", 0.9))}}
        out[s] = rows
    return out


def build(raw: Path) -> dict:
    from pipeline import g1_data  # parse_state drops sealed state-years before reading their measures

    prov = {e["file"]: e for e in json.loads((ROOT / PROVENANCE).read_text())["files"]}
    used, ytd, annual, rejected = {}, {}, {}, []
    for name in input_files():
        p = raw / "State" / name
        e = prov.get(name)
        if e is None or not p.is_file():
            raise SystemExit(f"e189-shares: {name} is not in {PROVENANCE} or not under {raw}/State")
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        if sha != e["sha256"]:
            raise SystemExit(f"e189-shares: {name} SHA-256 differs from {PROVENANCE}")
        if g1_data.rejected(p):  # a server refusal page kept by the G1 fetch: that year is missing for that month
            rejected.append(name)
            continue
        if name.endswith("a.txt"):
            y = int(name[2:6])
            annual[y] = {row["state"]: row["units"] for row in g1_data.parse_state(p, y)}
        else:
            y, m = 2000 + int(name[2:4]), int(name[4:6])
            ytd[(y, m)] = {row["state"]: row["units"] for row in g1_data.parse_state(p, y)}
        used[name] = {"url": e["url"], "posted": e["posted"], "sha256": sha}
    table = share_table(ratios(ytd, annual))
    return {"experiment": "E-189", "decision": "D-337",
            "what": "year-to-date share of the annual total by state and month: median of YTD(m) / annual over 2015-2024 "
                    "(pipeline/e189_shares.py header); counties take their state's share",
            "years": list(YEARS), "sensitivity_years": list(SENS_YEARS), "min_years": MIN_YEARS,
            "measure": "units authorized, all building sizes (1, 2, 3-4, 5+), estimates with imputation",
            "inputs": used, "refusal_pages_skipped": rejected,
            "refusal_note": "a file the G1 fetch kept as a server refusal page counts as missing (no refetch: E-189 allows no "
                            "download before scoring); its year is not valid for that month",
            "shares": table}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build"])
    ap.add_argument("--raw", required=True, help="the G1 raw folder (holds State/)")
    a = ap.parse_args()
    doc = build(Path(a.raw).expanduser())
    (ROOT / OUT).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / OUT).write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    print(f"wrote {OUT} ({len(doc['inputs'])} input files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
