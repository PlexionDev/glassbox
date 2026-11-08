"""G1 transition dataset: national, state and county permit series by quarter, with real-time flags (D-209, E-155).

What:   Builds the data for G1, the short-horizon dynamic baseline (docs/G1-DESIGN.md). Design and data only: nothing
        here fits, scores or compares outcomes.
Why:    G1 models permit transitions national -> state -> county by quarter. The Census Building Permits Survey (BPS)
        publishes state monthly files from 1988, county monthly files from 2000 and county annual files from 1990;
        before January 2022 a county's monthly total is a tally of monthly reporters only, so county quarters are
        incomplete before 2022 and the county level is anchored on annual totals (docs/G1-DESIGN.md section 2).
Inputs: BPS ASCII files from https://www2.census.gov/econ/bps/ (public domain, 17 U.S.C. 105):
          State/st{YYMM}c.txt and st{YYMM}y.txt (monthly, current month and year to date), 1988-01 on;
          State/st{YYYY}a.txt (annual), 1980 on;
          County/co{YYMM}c.txt (monthly, current month), 2000-01 on; County/co{YYMM}y.txt for March, June, September
          and December (year to date at each quarter end); County/co{YYYY}a.txt (annual), 1990 on;
        the BPS methodology page and the county and state ASCII documentation (archived with SHA-256, docs/G1-DESIGN.md
        section 1 quotes them). Every request goes through pipeline.http (project User-Agent, bandwidth limits, D-190).
Outputs (git-ignored data; committed records):
        data/raw_asof/g1/                       raw files as posted (git-ignored)
        outputs/g1/g1_{national,state}_quarterly.parquet, g1_county_quarterly.parquet, g1_county_annual.parquet
        validation/g1/provenance.json           every file: URL, bytes, SHA-256, access date, server posting time
        validation/g1/data_summary.json         coverage, breaks and flags (no masked-state value, D-157)
Sealing (D-087, D-151): sealed county-years are dropped when a file is parsed and never read; a state-quarter whose
        state holds a sealed county in that year is dropped (its total would contain the sealed county), and the
        national series sums a fixed set of states that hold no sealed county in any year (constant composition), so
        no sealed value enters any aggregate. Locked set (validation/locked_test_set.json): its families are imputed
        estimates (eligible lots, lot room, sibling zoning, fees, California ADU uptake from HCD, demand absorption
        from ACS); none is a BPS series and none of their data is read here. County rows of counties listed in a
        county-keyed family are flagged `in_locked_family` and kept in the data; no G1 fit or score may use them
        (`fit_rows`, `assert_no_locked`; coordinator 2026-10-19, docs/G1-DESIGN.md section 12).
No-inspection (D-157): nothing printed or committed carries a value for the masked states (validation/no_inspection.json,
        read through pipeline.no_inspection); their coverage appears only as pass/fail.
Availability (origin safety, docs/G1-DESIGN.md section 7): every row carries `available`, the date its data were
        public: a monthly file's posting date where the listing dates the release (October 2016 on), else the first day
        of the third month after the reference month; annual files 1 June of the next year (E-137's rule).
Usage:  uv run python -m pipeline.g1_data fetch      # downloads (about 1,440 requests at >= 1 s each)
        uv run python -m pipeline.g1_data refetch-rejected   # re-downloads any file the server answered with a refusal page
        uv run python -m pipeline.g1_data build      # parses, writes outputs/g1/*.parquet and the summary
        uv run python -m pipeline.g1_data export     # outputs/g1/g1_inputs.json for cli/g1-backtest.ts (E-155 run)
Export: the back-test inputs: national and state quarterly series (units_cm, available) for the states that hold no
        sealed county in any year (the masked states, D-157, are exactly the ever-sealed states and are left out); county
        annual units from the champion's own table (data/processed/permits_county_annual.parquet, 2000 on, and the
        early-permits table for 1990-1999, as cli/baseline-backtest.ts --early-permits), read through the seal
        (pipeline.sealed.read_county_permits), so actuals and Connecticut's planning regions match the champion; each
        county's locked-family flag. Annual rows are available 1 June of the next year.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

import polars as pl

from pipeline import no_inspection, sealed
from pipeline.http import download, fetch_bytes

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw_asof/g1"
OUT = ROOT / "outputs/g1"
VAL = ROOT / "validation/g1"
BASE = "https://www2.census.gov/econ/bps/"
DOCS = {
    "methodology": "https://www.census.gov/construction/bps/methodology.html",
    "county_ascii_doc": BASE + "Documentation/cntyasc.pdf",
    "state_ascii_doc": BASE + "Documentation/stateasc.pdf",
}
LISTINGS = {"County": BASE + "County/", "State": BASE + "State/"}
STATE_MONTHLY_FROM = 1988
COUNTY_MONTHLY_FROM = 2000
STATE_ANNUAL_FROM = 1980
COUNTY_ANNUAL_FROM = 1990
QUARTER_END = (3, 6, 9, 12)
MASKED = set(no_inspection.masked_fips())  # D-157: values never printed or committed (one list)
STATES = {"01", "02", "04", "05", "06", "08", "09", "10", "11", "12", "13", "15", "16", "17", "18", "19", "20", "21", "22",
          "23", "24", "25", "26", "27", "28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "38", "39", "40", "41",
          "42", "44", "45", "46", "47", "48", "49", "50", "51", "53", "54", "55", "56"}
# Methodology breaks (BPS methodology page, archived 2026-10-19; docs/G1-DESIGN.md section 1). Each row is a regime
# indicator the model carries explicitly (G0 confirmed the same breaks, 2026-10-19).
BREAKS = [
    {"id": "universe_2004", "from": "2004-01", "what": "2004 universe, about 19,300 permit-issuing places (to 2013-12)"},
    {"id": "universe_2014", "from": "2014-01", "what": "2014 universe, about 20,100 places (to 2022-12)"},
    {"id": "monthly_census_2022", "from": "2022-01", "what": "monthly estimates tabulated from the whole universe with imputation; "
     "before, a probability sample (state and above) and a tally of monthly reporters (county and below)"},
    {"id": "universe_annual_2023", "from": "2023-01", "what": "universe updated annually each January"},
    {"id": "imputation_division_2025", "from": "2025-01", "what": "imputation factors by division and three large states "
     "(CA, FL, TX), inside/outside CBSA; before, by region"},
]
FIELDS = ["bldgs", "units", "value"]
GROUPS = ["1", "2", "34", "5p"]


# ---------------------------------------------------------------------------------------------------------------------
# Fetch
# ---------------------------------------------------------------------------------------------------------------------

def parse_listing(body: bytes) -> dict[str, str]:
    """{file name: server posting time 'YYYY-MM-DD HH:MM'} from the bytes of a www2.census.gov directory listing."""
    txt = re.sub(r"<[^>]+>", " ", body.decode("latin-1"))
    return {n: d for n, d in re.findall(r"(\S+\.txt)\s+(\d{4}-\d\d-\d\d \d\d:\d\d)", txt)}


def listing(url: str) -> dict[str, str]:
    """{file name: server posting time 'YYYY-MM-DD HH:MM'} from a www2.census.gov directory listing."""
    return parse_listing(fetch_bytes(url))


def plan(lists: dict[str, dict[str, str]]) -> list[dict]:
    """Every BPS file to fetch, restricted to what the listings show as posted."""
    out = []
    for folder, names in lists.items():
        for n in sorted(names):
            m = re.fullmatch(r"(st|co)(\d{2})(\d{2})([cy])\.txt", n)
            if m:
                yy, mm, kind = int(m.group(2)), int(m.group(3)), m.group(4)
                year = 1900 + yy if yy >= 80 else 2000 + yy
                if m.group(1) == "st" and year >= STATE_MONTHLY_FROM:
                    out.append({"group": f"state_monthly_{kind}", "folder": folder, "file": n, "year": year, "month": mm})
                elif m.group(1) == "co" and year >= COUNTY_MONTHLY_FROM and (kind == "c" or mm in QUARTER_END):
                    out.append({"group": f"county_monthly_{kind}", "folder": folder, "file": n, "year": year, "month": mm})
                continue
            m = re.fullmatch(r"(st|co)(\d{4})a\.txt", n)
            if m:
                year = int(m.group(2))
                if (m.group(1) == "st" and year >= STATE_ANNUAL_FROM) or (m.group(1) == "co" and year >= COUNTY_ANNUAL_FROM):
                    out.append({"group": f"{'state' if m.group(1) == 'st' else 'county'}_annual", "folder": folder, "file": n,
                                "year": year, "month": None})
    for p in out:
        p["url"] = f"{BASE}{p['folder']}/{p['file']}"
        p["posted"] = lists[p["folder"]][p["file"]]
    return out


def rejected(path: Path) -> bool:
    head = path.read_bytes()[:512].lower()
    return head.lstrip().startswith(b"<html") or b"request rejected" in head


def refetch(url: str, dest: Path, tries: int = 3) -> dict:
    """Plain re-download (no conditional GET) for a file the server refused; raises if every try is refused."""
    for _ in range(tries):
        b = fetch_bytes(url)
        if not (b[:512].lower().lstrip().startswith(b"<html") or b"request rejected" in b[:512].lower()):
            dest.write_bytes(b)
            return {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b), "refetched": True}
    raise RuntimeError(f"{url}: refused by the server {tries} times")


def cmd_refetch_rejected() -> None:
    """Re-download every fetched file that holds a server refusal page and update its provenance entry."""
    doc = json.loads((VAL / "provenance.json").read_text())
    n = 0
    for f in doc["files"]:
        dest = RAW / f["url"].split("/econ/bps/")[1]
        if rejected(dest):
            try:
                f.update(refetch(f["url"], dest))
                n += 1
            except RuntimeError as e:
                f["refused"] = True
                print(e)
    (VAL / "provenance.json").write_text(json.dumps(doc, indent=0) + "\n")
    print(f"re-fetched {n} refused files")


def cmd_fetch() -> None:
    today = dt.date.today().isoformat()
    (RAW / "docs").mkdir(parents=True, exist_ok=True)
    docs = []
    for key, url in DOCS.items():
        dest = RAW / "docs" / url.rsplit("/", 1)[1]
        docs.append({"id": key, "url": url, **download(url, dest), "accessed": today})
    lists = {folder: listing(url) for folder, url in LISTINGS.items()}
    files = []
    for p in plan(lists):
        dest = RAW / p["folder"] / p["file"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        files.append({**p, **download(p["url"], dest), "accessed": today})
        if rejected(dest):  # the server's firewall sometimes answers with an HTML refusal page: fetch again
            files[-1].update(refetch(p["url"], dest))

    VAL.mkdir(parents=True, exist_ok=True)
    keep = ("group", "file", "url", "posted", "sha256", "bytes", "accessed", "refetched")
    doc = {"description": "G1 (D-209, E-155): every file fetched by pipeline/g1_data.py fetch, as posted on www2.census.gov "
                          "(posting time from the directory listing). Public domain (17 U.S.C. 105); terms: "
                          "https://www.census.gov/about/policies/open-gov/open-data.html",
           "accessed": today,
           "docs": [{k: d.get(k) for k in ("id", "url", "sha256", "bytes", "accessed")} for d in docs],
           "files": [{k: f.get(k) for k in keep} for f in files]}
    (VAL / "provenance.json").write_text(json.dumps(doc, indent=0) + "\n")
    print(f"fetched {len(docs)} documents and {len(files)} BPS files; provenance in {VAL / 'provenance.json'}")


# ---------------------------------------------------------------------------------------------------------------------
# Parse (sealed county-years dropped at parse; values of sealed rows are never read)
# ---------------------------------------------------------------------------------------------------------------------

def _records(path: Path) -> list[list[str]]:
    out = []
    for line in path.read_text(encoding="latin-1").splitlines():
        rec = [x.strip() for x in line.split(",")]
        if len(rec) >= 17 and rec[0].isdigit() and rec[1].isdigit():
            out.append(rec)
    return out


def _measures(rec: list[str], first: int) -> dict[str, int]:
    """Twelve imputed measures from column `first`, then twelve reported-only measures (ASCII documentation, layout)."""
    vals: list[int | None] = [int(float(x or 0)) for x in rec[first:first + 24]]
    vals += [None] * (24 - len(vals))  # a file without the reported-only block leaves those measures empty
    out: dict = {}
    for i, g in enumerate(GROUPS):
        for j, f in enumerate(FIELDS):
            out[f"{f}_{g}"] = vals[3 * i + j]
            out[f"rep_{f}_{g}"] = vals[12 + 3 * i + j]
    out["units"] = sum(out[f"units_{g}"] for g in GROUPS)
    rep = [out[f"rep_units_{g}"] for g in GROUPS]
    out["rep_units"] = None if any(v is None for v in rep) else sum(rep)
    return out


def state_side_sealed(st: str, year: int) -> bool:
    """True if the state holds a sealed county-year in `year` (its total would contain it; D-151)."""
    return any(r["prefix"][:2] == st and year >= r["from"] for r in sealed.sealed_rules())


def ever_sealed_states() -> set[str]:
    return {r["prefix"][:2] for r in sealed.sealed_rules()}


def parse_state(path: Path, year: int) -> list[dict]:
    """State rows (50 states and DC); a sealed state-year is skipped before its measures are read."""
    rows = []
    for rec in _records(path):
        st = rec[1].zfill(2)
        if st not in STATES or state_side_sealed(st, year):
            continue
        rows.append({"state": st, **_measures(rec, 5)})
    return rows


def parse_county(path: Path, year: int) -> list[dict]:
    """County rows; a sealed county-year is skipped before its measures are read."""
    rows = []
    for rec in _records(path):
        st, co = rec[1].zfill(2), rec[2].zfill(3)
        geoid = st + co
        if st not in STATES or sealed.is_sealed(geoid, year):
            continue
        rows.append({"geoid": geoid, "state": st, **_measures(rec, 6)})
    return rows


# ---------------------------------------------------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------------------------------------------------

def _q(month: int) -> int:
    return (month - 1) // 3 + 1


def _year(yy: str) -> int:
    y = int(yy)
    return y + (1900 if y >= 80 else 2000)


def monthly_available(year: int, month: int, posted: str | None) -> str:
    """Date a monthly file was public: its posting date when the listing dates the first release (not the 2016-09-30
    bulk re-post), else the first day of the third month after the reference month. Conservative: of the 402 dated
    monthly files (October 2016 on), 364 were posted in the next month, 23 in the second month after the reference
    month and 13 later (the 2018-19 and 2025 federal shutdowns); G0 (2026-10-19): April year-to-date public by 1 June."""
    m = month + 3
    late = dt.date(year + (month + 6 - 1) // 12, (month + 6 - 1) % 12 + 1, 1).isoformat()
    # A posting more than six months after the reference month is a re-post (st0609c/y, 2018-05-23), not the first
    # release: treated like the 2016-09-30 bulk re-post (E-155 registration amendment 1, before scoring).
    if posted and not posted.startswith("2016-09-30") and posted[:10] < late:
        return posted[:10]
    return dt.date(year + (m - 1) // 12, (m - 1) % 12 + 1, 1).isoformat()


def annual_available(year: int) -> str:
    return dt.date(year + 1, 6, 1).isoformat()


def locked_counties() -> dict[str, list[str]]:
    lock = json.loads((ROOT / "validation/locked_test_set.json").read_text())["locked"]
    out: dict[str, list[str]] = {}
    for fam, units in lock.items():
        for u in units:
            if re.fullmatch(r"\d{5}", u):
                out.setdefault(u, []).append(fam)
    return out


def _with_prev_quarter(df: pl.DataFrame, keys: list[str]) -> pl.DataFrame:
    """Quarter from year-to-date differences, joined on the previous quarter explicitly (a missing quarter gives null,
    never a difference against the wrong quarter): Q1 = YTD(Mar); Qk = YTD(end k) - YTD(end k-1)."""
    prev = df.select([*keys, "year", (pl.col("quarter") + 1).alias("quarter"), pl.col("ytd_units").alias("ytd_prev")])  # undated: the later file dates the row
    out = df.join(prev, on=[*keys, "year", "quarter"], how="left")
    return out.with_columns(units_ytd_diff=pl.when(pl.col("quarter") == 1).then(pl.col("ytd_units"))
                            .otherwise(pl.col("ytd_units") - pl.col("ytd_prev"))).drop("ytd_prev")


def state_frames(files: list[dict]) -> tuple[pl.DataFrame, pl.DataFrame]:
    """(state quarterly, state annual). Sealed state-years never parsed (parse_state)."""
    by = lambda g: [f for f in files if f["group"] == g]  # noqa: E731
    srows = []
    for f in by("state_monthly_c"):
        y, m = _year(f["file"][2:4]), int(f["file"][4:6])
        av = monthly_available(y, m, f.get("posted"))
        if rejected(RAW / "State" / f["file"]):
            continue
        for r in parse_state(RAW / "State" / f["file"], y):
            srows.append({"year": y, "month": m, "state": r["state"], "units": r["units"], "rep_units": r["rep_units"],
                          "units_1": r["units_1"], "units_5p": r["units_5p"], "available": av})
    # A month whose current-month file the server refuses (pipeline provenance "refused") is rebuilt as the difference
    # of that month's and the previous month's year-to-date files (flagged; January = its year-to-date).
    have = {(r["year"], r["month"]) for r in srows}
    ytd_m: dict[tuple[int, int], dict[str, tuple[float, str]]] = {}
    for f in by("state_monthly_y"):
        y, m = _year(f["file"][2:4]), int(f["file"][4:6])
        if rejected(RAW / "State" / f["file"]):
            continue
        av = monthly_available(y, m, f.get("posted"))
        ytd_m[(y, m)] = {r["state"]: (r["units"], av) for r in parse_state(RAW / "State" / f["file"], y)}
    for f in by("state_monthly_c"):
        y, m = _year(f["file"][2:4]), int(f["file"][4:6])
        if (y, m) in have or (y, m) not in ytd_m or (m > 1 and (y, m - 1) not in ytd_m):
            continue
        for st, (u, av) in ytd_m[(y, m)].items():
            prev = ytd_m[(y, m - 1)].get(st, (None, av))[0] if m > 1 else 0
            if prev is None:
                continue
            srows.append({"year": y, "month": m, "state": st, "units": u - prev, "rep_units": None, "units_1": None, "units_5p": None,
                          "available": av, "from_ytd": True})
    for r in srows:
        r.setdefault("from_ytd", False)
    sm = pl.DataFrame(srows, infer_schema_length=None)
    yrows = []
    for f in by("state_monthly_y"):
        y, m = _year(f["file"][2:4]), int(f["file"][4:6])
        if m not in QUARTER_END or rejected(RAW / "State" / f["file"]):
            continue
        av = monthly_available(y, m, f.get("posted"))
        for r in parse_state(RAW / "State" / f["file"], y):
            yrows.append({"year": y, "quarter": _q(m), "state": r["state"], "ytd_units": r["units"], "available_ytd": av})
    sy = _with_prev_quarter(pl.DataFrame(yrows), ["state"])
    arows = []
    for f in by("state_annual"):
        y = int(f["file"][2:6])
        for r in parse_state(RAW / "State" / f["file"], y):
            arows.append({"year": y, "state": r["state"], "annual_units": r["units"], "available": annual_available(y)})
    sa = pl.DataFrame(arows)
    sq = (sm.with_columns(quarter=((pl.col("month") - 1) // 3 + 1))
          .group_by(["state", "year", "quarter"])
          .agg(pl.col("units").sum().alias("units_cm"), pl.col("rep_units").sum().alias("rep_units_cm"),
               pl.col("units_1").sum(), pl.col("units_5p").sum(), pl.col("available").max(), pl.len().alias("months"),
               pl.col("from_ytd").sum().alias("months_from_ytd"))
          .filter(pl.col("months") == 3).drop("months")
          .join(sy, on=["state", "year", "quarter"], how="left")
          .with_columns(available=pl.max_horizontal("available", "available_ytd")).drop("available_ytd")
          .sort(["state", "year", "quarter"])
          .with_columns(imputed_share=pl.when(pl.col("units_cm") > 0).then(1 - pl.col("rep_units_cm") / pl.col("units_cm")),
                        regime=pl.struct(["year", "quarter"]).map_elements(lambda r: _regime(r["year"], 3 * r["quarter"]), return_dtype=pl.Utf8),
                        sample_based=pl.col("year") < 2022))
    return sq, sa


def national_frame(sq: pl.DataFrame, nat_states: list[str]) -> pl.DataFrame:
    """Sum of the fixed never-sealed states; a quarter is kept only when every state has it; the year-to-date version
    is null unless every state has that too."""
    n = len(nat_states)
    return (sq.filter(pl.col("state").is_in(nat_states))
            .group_by(["year", "quarter"]).agg(pl.col("units_cm").sum(), pl.col("units_ytd_diff").sum(),
                                               pl.col("rep_units_cm").sum(), pl.col("available").max(),
                                               pl.len().alias("n_states"), pl.col("units_ytd_diff").is_not_null().sum().alias("n_ytd"))
            .filter(pl.col("n_states") == n)
            .with_columns(units_ytd_diff=pl.when(pl.col("n_ytd") == n).then(pl.col("units_ytd_diff")))  # null unless every state has it
            .drop("n_ytd").sort(["year", "quarter"])
            .with_columns(regime=pl.struct(["year", "quarter"]).map_elements(lambda r: _regime(r["year"], 3 * r["quarter"]), return_dtype=pl.Utf8)))


def _sum_duplicates(df: pl.DataFrame, keys: list[str]) -> pl.DataFrame:
    """Some files list one county code on two rows (Alaska 2012-2016: a borough and a municipality under one code);
    they are summed into one row per key, with the number of source rows kept."""
    vals = [c for c in df.columns if c not in keys]
    agg = [pl.when(pl.col(c).null_count() > 0).then(None).otherwise(pl.col(c).sum()).alias(c) for c in vals]  # a missing value stays missing
    return df.group_by(keys).agg(agg + [pl.len().alias("source_rows")])


def county_frames(files: list[dict]) -> tuple[pl.DataFrame, pl.DataFrame]:
    """(county quarterly, county annual). Sealed county-years never parsed (parse_county)."""
    by = lambda g: [f for f in files if f["group"] == g]  # noqa: E731
    crow = []
    for f in by("county_monthly_c"):
        y, m = _year(f["file"][2:4]), int(f["file"][4:6])
        av = monthly_available(y, m, f.get("posted"))
        for r in parse_county(RAW / "County" / f["file"], y):
            crow.append({"geoid": r["geoid"], "state": r["state"], "year": y, "quarter": _q(m), "units": r["units"],
                         "rep_units": r["rep_units"], "available": av})
    cm = _sum_duplicates(pl.DataFrame(crow), ["geoid", "state", "year", "quarter", "available"])
    cyr = []
    for f in by("county_monthly_y"):
        y, m = _year(f["file"][2:4]), int(f["file"][4:6])
        av = monthly_available(y, m, f.get("posted"))
        for r in parse_county(RAW / "County" / f["file"], y):
            cyr.append({"geoid": r["geoid"], "year": y, "quarter": _q(m), "ytd_units": r["units"], "available_ytd": av})
    cy = _sum_duplicates(pl.DataFrame(cyr), ["geoid", "year", "quarter", "available_ytd"])
    car = []
    for f in by("county_annual"):
        y = int(f["file"][2:6])
        for r in parse_county(RAW / "County" / f["file"], y):
            car.append({"geoid": r["geoid"], "state": r["state"], "year": y, "annual_units": r["units"],
                        "annual_rep_units": r["rep_units"], "annual_units_1": r["units_1"], "annual_units_5p": r["units_5p"],
                        "available": annual_available(y)})
    ca = _sum_duplicates(pl.DataFrame(car), ["geoid", "state", "year", "available"])
    lockmap = locked_counties()
    ca = ca.with_columns(
        annual_imputed_share=pl.when(pl.col("annual_units") > 0).then(1 - pl.col("annual_rep_units") / pl.col("annual_units")),
        in_locked_family=pl.col("geoid").map_elements(lambda g: ",".join(lockmap.get(g, [])), return_dtype=pl.Utf8))
    # Monthly coverage of the annual total: the December year-to-date over the annual file (pre-2022 tallies of
    # monthly reporters fall short where a county has annual-only places; methodology page).
    cov = (cy.filter(pl.col("quarter") == 4).drop("available_ytd").join(ca.select(["geoid", "year", "annual_units"]), on=["geoid", "year"], how="inner")
           .with_columns(monthly_coverage=pl.when(pl.col("annual_units") > 0).then(pl.col("ytd_units") / pl.col("annual_units")))
           .select(["geoid", "year", "monthly_coverage"]))
    cq = (cm.group_by(["geoid", "state", "year", "quarter"])
          .agg(pl.col("units").sum().alias("units_cm"), pl.col("rep_units").sum().alias("rep_units_cm"),
               pl.col("available").max(), pl.len().alias("months"))
          .with_columns(all_months=pl.col("months") == 3)  # a county absent from a monthly file had no monthly reporter
          .join(_with_prev_quarter(cy, ["geoid"]), on=["geoid", "year", "quarter"], how="left")
          .with_columns(available=pl.max_horizontal("available", "available_ytd")).drop("available_ytd")
          .sort(["geoid", "year", "quarter"])
          .with_columns(complete=pl.col("year") >= 2022, sample_tally=pl.col("year") < 2022,
                        imputed_share=pl.when(pl.col("units_cm") > 0).then(1 - pl.col("rep_units_cm") / pl.col("units_cm")),
                        regime=pl.struct(["year", "quarter"]).map_elements(lambda r: _regime(r["year"], 3 * r["quarter"]), return_dtype=pl.Utf8)))
    ca = ca.join(cov, on=["geoid", "year"], how="left")
    cq = cq.with_columns(in_locked_family=pl.col("geoid").map_elements(lambda g: ",".join(lockmap.get(g, [])), return_dtype=pl.Utf8))
    return cq, ca


# Fields of a year's annual file (public 1 June of the next year) must not ride on that year's quarterly rows, whose
# availability dates are months earlier (no look-ahead; they live in the annual frames with their own dates).
ANNUAL_ONLY = {"annual_units", "annual_rep_units", "monthly_coverage", "annual_imputed_share"}


def assert_no_annual_fields(df: pl.DataFrame, what: str) -> None:
    leak = ANNUAL_ONLY & set(df.columns)
    if leak:
        raise AssertionError(f"{what}: annual-file fields on quarterly rows: {sorted(leak)}")


def assert_no_locked(df: pl.DataFrame, what: str) -> None:
    """No G1 fit or score row may hold a county listed in a county-keyed locked family (coordinator, 2026-10-19):
    refused by the in_locked_family flag and, independently, by geoid against validation/locked_test_set.json."""
    bad = 0
    if "in_locked_family" in df.columns:
        bad += df.filter(pl.col("in_locked_family").fill_null("") != "").height
    if "geoid" in df.columns:
        bad += df.filter(pl.col("geoid").is_in(sorted(locked_counties()))).height
    if bad:
        raise AssertionError(f"{what}: {bad} locked-family county rows reached a G1 fit or score")


def fit_rows(df: pl.DataFrame, what: str) -> pl.DataFrame:
    """The county rows a G1 fit or score may use: sealed county-years and locked-family counties dropped, then
    asserted absent. Every G1 fit and scoring step reads county rows through this function."""
    out = sealed.drop_sealed(df)
    if "geoid" in out.columns:
        out = out.filter(~pl.col("geoid").is_in(sorted(locked_counties())))
    if "in_locked_family" in out.columns:
        out = out.filter(pl.col("in_locked_family").fill_null("") == "")
    sealed.assert_no_sealed(out, what)
    assert_no_locked(out, what)
    return out


def assert_unsealed_states(df: pl.DataFrame, what: str) -> None:
    """No state-year holding a sealed county may appear in a state frame (D-151)."""
    bad = [r for r in df.select(["state", "year"]).unique().iter_rows(named=True) if state_side_sealed(r["state"], r["year"])]
    if bad:
        raise AssertionError(f"{what}: {len(bad)} sealed state-years present (values not shown)")


def cmd_build() -> None:
    files = json.loads((VAL / "provenance.json").read_text())["files"]
    ev = ever_sealed_states()
    nat_states = sorted(STATES - ev)
    sq, sa = state_frames(files)
    nq = national_frame(sq, nat_states)
    cq, ca = county_frames(files)
    assert_unsealed_states(sq, "g1_state_quarterly")
    for df, what in ((sq, "g1_state_quarterly"), (nq, "g1_national_quarterly"), (cq, "g1_county_quarterly")):
        assert_no_annual_fields(df, what)
    assert_unsealed_states(sa, "g1_state_annual")
    sealed.assert_no_sealed(cq, "g1_county_quarterly")
    sealed.assert_no_sealed(ca, "g1_county_annual")
    OUT.mkdir(parents=True, exist_ok=True)
    sq.write_parquet(OUT / "g1_state_quarterly.parquet")
    sa.write_parquet(OUT / "g1_state_annual.parquet")
    nq.write_parquet(OUT / "g1_national_quarterly.parquet")
    cq.write_parquet(OUT / "g1_county_quarterly.parquet")
    ca.write_parquet(OUT / "g1_county_annual.parquet")
    summary = summarise(sq, nq, cq, ca, nat_states, ev)
    (VAL / "data_summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps({k: summary[k] for k in ("national", "state", "county_quarterly", "county_annual")}, indent=1))


def _regime(year: int, month: int) -> str:
    ym = f"{year:04d}-{month:02d}"
    cur = "pre_2004"
    for b in BREAKS:
        if ym >= b["from"]:
            cur = b["id"]
    return cur


def _q50(s: pl.Series) -> float | None:
    s = s.drop_nulls()
    return None if s.is_empty() else round(float(s.median()), 4)


def summarise(sq, nq, cq, ca, nat_states, ev) -> dict:
    """Coverage and flags. Masked states (D-157) appear only as pass/fail; no per-state value is recorded."""
    unmasked = lambda df: df.filter(~pl.col("state").is_in(sorted(MASKED)))
    pre = cq.filter(pl.col("year") < 2022)
    post = cq.filter(pl.col("year") >= 2022)
    ca_u = unmasked(ca)
    per = pl.when(pl.col("year") < 2022).then(pl.lit("2000-2021")).otherwise(pl.lit("2022 on"))
    by_regime = (ca_u.filter(pl.col("year") >= 2000).with_columns(r=per)
                 .group_by("r").agg(pl.len().alias("county_years"),
                                    pl.col("monthly_coverage").is_not_null().mean().round(4).alias("share_with_monthly_rows"),
                                    ((pl.col("monthly_coverage").fill_null(0) * pl.col("annual_units")).sum()
                                     / pl.col("annual_units").sum()).round(4).alias("unit_weighted_monthly_coverage"),
                                    pl.col("monthly_coverage").quantile(0.1).round(4).alias("coverage_p10_where_present"),
                                    pl.col("monthly_coverage").quantile(0.9).round(4).alias("coverage_p90_where_present"),
                                    pl.col("annual_imputed_share").mean().round(4).alias("mean_annual_imputed_share"))
                 .sort("r"))
    masked_ok = {s: "pass" if sq.filter(pl.col("state") == s).height > 0 and ca.filter(pl.col("state") == s).height > 0 else "fail"
                 for s in sorted(MASKED)}
    return {
        "description": "G1 transition dataset summary (pipeline/g1_data.py build; D-209, E-155). Design and data only: "
                       "nothing was fitted or scored. Masked states (D-157) appear as pass/fail only; sealed county-years "
                       "(D-087) and sealed state-years (D-151) were dropped at parse without reading their values.",
        "built": dt.date.today().isoformat(),
        "breaks": BREAKS,
        "national": {"composition": f"sum of {len(nat_states)} states (50 states and DC minus the {len(ev)} holding a sealed "
                                    "county in any year), fixed over time",
                     "quarters": nq.height, "first": f"{nq['year'].min()}Q{nq.filter(pl.col('year') == nq['year'].min())['quarter'].min()}",
                     "last": f"{nq['year'].max()}Q{nq.filter(pl.col('year') == nq['year'].max())['quarter'].max()}"},
        "state": {"state_quarters": sq.height, "states": sq["state"].n_unique(),
                  "first_year": int(sq["year"].min()), "last_year": int(sq["year"].max()),
                  "sealed_state_years_dropped": "yes (state holds a sealed county that year); count withheld for masked states",
                  "masked_state_series_present": masked_ok,
                  "real_time": "current-month files are first releases (not revised below the region level); posting "
                               "times date the release from 2016-10 on, earlier files were re-posted in bulk on 2016-09-30",
                  "median_imputed_share_2022_on_unmasked": _q50(unmasked(sq).filter(pl.col("year") >= 2022)["imputed_share"]),
                  "first_available": str(sq["available"].min()), "last_available": str(sq["available"].max())},
        "county_quarterly": {"county_quarters": cq.height, "counties": cq["geoid"].n_unique(),
                             "first_year": int(cq["year"].min()), "last_year": int(cq["year"].max()),
                             "pre_2022_rows_tally_of_monthly_reporters": pre.height, "rows_2022_on_complete": post.height,
                             "median_imputed_share_2022_on_unmasked": _q50(unmasked(post)["imputed_share"])},
        "county_annual": {"county_years": ca.height, "counties": ca["geoid"].n_unique(),
                          "first_year": int(ca["year"].min()), "last_year": int(ca["year"].max()),
                          "monthly_presence_by_period_unmasked": by_regime.to_dicts(),
                          "counties_in_a_locked_family": int(ca.filter(pl.col("in_locked_family") != "")["geoid"].n_unique()),
                          "unmasked_county_years": ca_u.height},
        "g0_metadata": "not yet available (stageG/g0 had reported E-154 only on 2026-10-19); G1 reads G0's reporting metadata when it lands (docs/G1-DESIGN.md section 12)",
        "locked_set": "no locked family is a BPS series; county rows of counties listed in a county-keyed family are flagged in_locked_family, kept in the data, and refused by every G1 fit and score (fit_rows, assert_no_locked)",
    }


EARLY = ROOT / "data/asof/ca_adu_2017" / sealed.PERMITS.name  # read only through sealed.read_county_permits


def cmd_export() -> None:
    sq = pl.read_parquet(OUT / "g1_state_quarterly.parquet")
    nq = pl.read_parquet(OUT / "g1_national_quarterly.parquet")
    keep = sorted(STATES - ever_sealed_states())
    assert not (set(keep) & MASKED)
    main = sealed.read_county_permits(columns=["geoid", "year", "units_total"])
    early = sealed.read_county_permits(EARLY, columns=["geoid", "year", "units_total"])
    early = early.filter(pl.col("year").cast(pl.Int64) < int(main["year"].cast(pl.Int64).min()))
    norm = lambda d: d.select(pl.col("geoid").cast(pl.Utf8), pl.col("year").cast(pl.Int64), pl.col("units_total").cast(pl.Float64))  # noqa: E731
    ca = pl.concat([norm(early), norm(main)])
    ca = ca.with_columns(state=pl.col("geoid").str.slice(0, 2)).filter(pl.col("state").is_in(keep))
    sealed.assert_no_sealed(ca, "g1 export")
    lock = locked_counties()
    counties: dict[str, dict] = {}
    for r in ca.sort(["geoid", "year"]).iter_rows(named=True):
        c = counties.setdefault(r["geoid"], {"state": r["state"], "locked": r["geoid"] in lock, "units": {}})
        c["units"][str(r["year"])] = r["units_total"]
    states = {st: [[r["year"], r["quarter"], r["units_cm"], r["available"]] for r in
                   sq.filter(pl.col("state") == st).sort(["year", "quarter"]).iter_rows(named=True)] for st in keep}
    doc = {"description": "G1 back-test inputs (pipeline/g1_data.py export; D-209, E-155). Quarterly rows [year, quarter, units "
                          "(sum of current-month files), available]; county annual units (champion table, sealed county-years "
                          "dropped), available 1 June of the next year; locked-family counties flagged (never fitted or scored).",
           "states_kept": keep, "annual_available_month_day": "06-01",
           "national": [[r["year"], r["quarter"], r["units_cm"], r["available"]] for r in nq.sort(["year", "quarter"]).iter_rows(named=True)],
           "states": states, "counties": counties,
           "sources": {"state_quarterly": "outputs/g1/g1_state_quarterly.parquet", "county_annual": [str(EARLY.relative_to(ROOT)), str(Path(sealed.PERMITS).relative_to(ROOT))]}}
    (OUT / "g1_inputs.json").write_text(json.dumps(doc) + "\n")
    print(f"exported {len(keep)} states, {len(counties)} counties ({sum(c['locked'] for c in counties.values())} locked-family, flagged)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("cmd", choices=["fetch", "refetch-rejected", "build", "export"])
    a = ap.parse_args()
    {"fetch": cmd_fetch, "refetch-rejected": cmd_refetch_rejected, "build": cmd_build, "export": cmd_export}[a.cmd]()


if __name__ == "__main__":
    main()
