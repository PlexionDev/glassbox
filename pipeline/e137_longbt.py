"""E-137 (D-177) stage 1: a longer back-test (start years 1990 on) and as-of state cycle signals that need no ACS.

What:   fetch     downloads, through pipeline.http (R7; project User-Agent only), into data/raw_asof/e137/ (git-ignored):
                    BPS state annual files st1980a ... st2025a (Census Building Permits Survey, state totals);
                    BPS state monthly year-to-date files for April, st{yy}04y, 1990 ... 2026 (as posted);
                    BPS county annual files co1990a ... co1999a (checked against the as-of early-permit table);
                    FHFA all-transactions house price index by state (hpi_at_state.csv, quarterly, current vintage);
                    Census HVS Annual Statistics Table 3 (rental vacancy by state), every annual report 1995 ... 2025;
                    Treasury daily par yield curve files 1990 ... 2026 (the constant-maturity yields H.15 reports).
                  Each file's URL, bytes, SHA-256, access date and, for BPS files, the server's posting time.
        build     validation/experiments/e137/{provenance,state_series,signals}.json: the state permit series, the
                  state-level back-test rows (start years 1990-2019, plus 2020-2025 for signals and fits; 2021-2025 have no full outcome window) and four signals,
                  each as public on the start year's information date (1 June of the year after the start year, when
                  the start year's annual county permits are public; pipeline/retrocast.py SERIES).
        diagnose  validation/experiments/e137/diagnosis.json: independent expansion and bust episodes in 1990-2019
                  (states x cycles: early 1990s, 2001, 2007-09) and the rolling-origin feasibility answer.
Signals (state s, start year o, information date I = 1 June o+1; all public before I):
        mom   monthly permits: log((Y(o+1) + 1) / (Y(o) + 1)), Y(t) = units authorised January-April of year t in the
              April year-to-date state file of year t (posted in May of year t; posting times recorded and checked
              against I).
        hpi   FHFA state all-transactions index, annual mean of four quarters A(y); growth G(y) = log A(y) - log A(y-1);
              x = G(o-1) - mean G(o-15 ... o-1) (the state's own 15-year mean growth). One year of lag beyond
              publication, as E-121: no archived FHFA vintage is used (the current file is revised as repeat sales
              arrive), so the year o quarters are not used.
        rvr   HVS rental vacancy, E-123's definition: x = mean(rate(V-1), rate(V)) - mean(rate(max(1986, V-14)) ... rate(V))
              from the one annual report V public on I (the later of 1 June V+1 and the file's saved or footnoted
              date). Reports before 1995 are not online, so start years 1990-1994 have no rvr signal (excluded, not
              substituted by a later vintage).
        rate  national 10-year Treasury yield: mean of daily yields January-April o+1 minus the mean of year o
              (percentage points). Not revised; the same for every state.
State permits (no ACS): units_total = 1 + 2 + 3-4 + 5+ unit structures (imputed totals). For years before 1990 the
        state annual file; from 1990 the sum of the state's counties in the BPS county files (the as-of early table
        for 1990-1999, data/processed for 2000 on). Sealed county-years (D-087, D-151) never enter: a state-year
        containing a sealed county-year is dropped from every BPS STATE file at parse (only that it exists is used),
        and a state row whose span (three start-level years, start year, five outcome years) touches a sealed county-year
        is built from the counties that have no sealed year in the span; Montana rows touching 2024 have no counties
        left and are dropped. Monthly signals for a state-year with a sealed county are missing.
No-inspection rule (D-157): this module writes state rows for every state into validation/experiments/e137/ (fit
        inputs, as other back-test files), but it never prints a value for Washington, North Carolina, Michigan or
        Montana; the diagnosis reports pooled counts only.
Usage:  uv run python -m pipeline.e137_longbt fetch | build | diagnose
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import statistics as st
from pathlib import Path

import polars as pl

from adapters.national import census_bps as bps
from adapters.national import census_hvs_state_rvr_asof as hvs
from pipeline import sealed
from pipeline.http import download, fetch_bytes, sha256_of

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw_asof/e137"
VAL = ROOT / "validation/experiments/e137"
BPS_STATE = "https://www2.census.gov/econ/bps/State/"
BPS_COUNTY = "https://www2.census.gov/econ/bps/County/"
FHFA_STATE = "https://www.fhfa.gov/hpi/download/quarterly_datasets/hpi_at_state.csv"
TREASURY = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
            "{y}/all?type=daily_treasury_yield_curve&field_tdr_date_value={y}&page&_format=csv")
HVS_REPORTS = tuple(range(1995, 2026))
STATE_ANNUAL_YEARS = tuple(range(1980, 2026))
MONTHLY_YEARS = tuple(range(1990, 2027))
TREASURY_YEARS = tuple(range(1990, 2027))
START_YEARS = tuple(range(1990, 2020))  # scored back-test start years (outcomes through 2024)
EXTRA_YEARS = tuple(range(2020, 2026))  # signals only (headlines use 2025)
H = 5
SL = 3  # start-level years (assumptions/baseline.yaml start_level_years)
OWN_MEAN_YEARS = 15
PERMITS_PUBLIC_MONTH = 6
STATES = sorted(hvs.STATE_NAMES)  # 50 states and DC
POSTAL = {"AL": "01", "AK": "02", "AZ": "04", "AR": "05", "CA": "06", "CO": "08", "CT": "09", "DE": "10", "DC": "11", "FL": "12",
          "GA": "13", "HI": "15", "ID": "16", "IL": "17", "IN": "18", "IA": "19", "KS": "20", "KY": "21", "LA": "22", "ME": "23",
          "MD": "24", "MA": "25", "MI": "26", "MN": "27", "MS": "28", "MO": "29", "MT": "30", "NE": "31", "NV": "32", "NH": "33",
          "NJ": "34", "NM": "35", "NY": "36", "NC": "37", "ND": "38", "OH": "39", "OK": "40", "OR": "41", "PA": "42", "RI": "44",
          "SC": "45", "SD": "46", "TN": "47", "TX": "48", "UT": "49", "VT": "50", "VA": "51", "WA": "53", "WV": "54", "WI": "55", "WY": "56"}
MASKED = {"53", "37", "26", "30"}  # no-inspection rule: never print these states' values
CT = "09"


def info_date(o: int) -> dt.date:
    return dt.date(o + 1, PERMITS_PUBLIC_MONTH, 1)


def hvs_name(v: int) -> str:
    return f"ann{v % 100:02d}t3.txt" if v <= 2004 else hvs.file_name(v)


def hvs_url(v: int) -> str:
    return f"{hvs.BASE}annual{v % 100:02d}/{hvs_name(v)}"


def plan() -> list[dict]:
    """Every file to fetch: {group, file, url}."""
    out = [{"group": "bps_state_annual", "file": f"st{y}a.txt", "url": f"{BPS_STATE}st{y}a.txt"} for y in STATE_ANNUAL_YEARS]
    out += [{"group": "bps_state_monthly_ytd", "file": f"st{y % 100:02d}04y.txt", "url": f"{BPS_STATE}st{y % 100:02d}04y.txt"} for y in MONTHLY_YEARS]
    out += [{"group": "bps_county_annual", "file": f"co{y}a.txt", "url": f"{BPS_COUNTY}co{y}a.txt"} for y in range(1990, 2000)]
    out += [{"group": "fhfa_hpi_state", "file": "hpi_at_state.csv", "url": FHFA_STATE}]
    out += [{"group": "hvs_table3", "file": hvs_name(v), "url": hvs_url(v), "report": v} for v in HVS_REPORTS]
    out += [{"group": "treasury_daily", "file": f"daily_treasury_yield_curve_{y}.csv", "url": TREASURY.format(y=y)} for y in TREASURY_YEARS]
    return out


def _listing_times(url: str) -> dict[str, str]:
    """Posting times on a Census directory listing: {file: 'YYYY-MM-DD HH:MM'}."""
    txt = re.sub(r"<[^>]+>", " ", fetch_bytes(url).decode("latin-1"))
    return {m.group(1): m.group(2) for m in re.finditer(r"\b((?:st|co)\d{4,6}[acy]\.txt)\s+(\d{4}-\d\d-\d\d \d\d:\d\d)", txt)}


def cmd_fetch() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    logf = RAW / "fetch_log.json"
    old = {r["file"]: r for r in json.loads(logf.read_text())} if logf.exists() else {}
    posted = {**_listing_times(BPS_STATE), **_listing_times(BPS_COUNTY)}
    log = []
    for p in plan():
        dest = RAW / p["file"]
        if dest.exists() and p["file"] in old and old[p["file"]]["sha256"] == sha256_of(dest):
            r = old[p["file"]]
        else:
            r = {**p, **download(p["url"], dest), "accessed": dt.date.today().isoformat()}
        if p["group"].startswith("bps_"):
            r["server_posted"] = posted.get(p["file"])
        if p["group"] == "hvs_table3":
            saved, source = hvs.file_date(dest), hvs.clean(RAW, p["report"])["source_date"] if p["report"] >= 2005 else None
            r["file_saved"] = saved.isoformat() if saved else None
            r["source_date"] = source.isoformat() if source else None
            r["public_from"] = hvs.public_date(p["report"], saved, source).isoformat()
        log.append(r)
    logf.write_text(json.dumps(log, indent=1))
    print(f"{len(log)} files in {RAW.relative_to(ROOT)}")


def _log() -> list[dict]:
    log = json.loads((RAW / "fetch_log.json").read_text())
    for r in log:
        if sha256_of(RAW / r["file"]) != r["sha256"]:
            raise SystemExit(f"{r['file']}: SHA-256 changed since fetch")
    return log


# ---------------------------------------------------------------------------------------------------------------------
# Parsing (sealed state-years dropped at parse: only their existence is used)
# ---------------------------------------------------------------------------------------------------------------------

def state_year_sealed(st_fips: str, year: int) -> bool:
    """True if any county-year of the state in `year` is sealed (D-151: the state total would contain it)."""
    return any((r["prefix"][:2] == st_fips) and year >= r["from"] for r in sealed.sealed_rules())


def parse_state_file(path: Path, year: int) -> dict[str, float]:
    """{state FIPS: units_total} from a BPS state file (annual or year-to-date); sealed state-years dropped."""
    out: dict[str, float] = {}
    for line in path.read_text(encoding="latin-1").splitlines():
        rec = [x.strip() for x in line.split(",")]
        if len(rec) < 18 or not rec[0].isdigit() or not rec[1].isdigit():
            continue
        s = rec[1].zfill(2)
        if s not in STATES or state_year_sealed(s, year):
            continue
        out[s] = float(sum(int(rec[6 + 3 * i]) for i in range(4)))  # units of 1, 2, 3-4, 5+ (imputed; columns bldgs, units, value)
    return out


def county_permits(log: list[dict]) -> pl.DataFrame:
    """County units 1990-2025: the fetched BPS county files for 1990-1999 as published (every row, including codes the
    as-of early table leaves out, such as Dade County FL 12025 before 1997 and the 'statewide' 999 rows, so state sums
    are complete; Connecticut's old counties) and data/processed for 2000 on; sealed county-years dropped at load."""
    cast = [pl.col("geoid").cast(pl.Utf8), pl.col("year").cast(pl.Int64), pl.col("units_total").cast(pl.Float64)]
    main = sealed.read_county_permits(sealed.PERMITS, ["geoid", "year", "units_total"]).select(cast)
    rows = [r for f in log if f["group"] == "bps_county_annual" for r in bps.parse_file(RAW / f["file"])]
    early = (pl.DataFrame(rows).with_columns(units_total=pl.sum_horizontal(f"units_{g}" for g in bps.GROUPS))
             .select(cast).filter(pl.col("year") < main["year"].min()))
    df = sealed.drop_sealed(pl.concat([early, main])).with_columns(pl.col("geoid").str.slice(0, 2).alias("state"))
    sealed.assert_no_sealed(df, "E-137 county permits")
    return df


def check_early_counties(log: list[dict]) -> dict:
    """The fetched 1990-1999 county files against the as-of early table (E-058): rows in both must be equal."""
    rows = [r for f in log if f["group"] == "bps_county_annual" for r in bps.parse_file(RAW / f["file"])]
    cast = [pl.col("geoid").cast(pl.Utf8), pl.col("year").cast(pl.Int64), pl.col("units_total").cast(pl.Float64)]
    df = sealed.drop_sealed(pl.DataFrame(rows).with_columns(units_total=pl.sum_horizontal(f"units_{g}" for g in bps.GROUPS))
                            .filter(pl.col("state_fips") != CT).select(cast))
    # the as-of early table (BPS county files 1990-1999 as built for E-058), sealed county-years dropped at load
    early = sealed.read_county_permits(ROOT / "data/asof/ca_adu_2017/permits_county_annual.parquet", ["geoid", "year", "units_total"]).filter(pl.col("year") < 2000).select(cast)
    both = df.join(early, on=["geoid", "year"], suffix="_early")
    only = df.join(early, on=["geoid", "year"], how="anti")
    return {"rows_fetched_excluding_connecticut": df.height, "rows_early_table": early.height, "rows_in_both": both.height,
            "rows_in_both_with_different_units": both.filter(pl.col("units_total") != pl.col("units_total_early")).height,
            "rows_only_in_fetched_files": only.height, "rows_only_in_early_table": early.join(df, on=["geoid", "year"], how="anti").height,
            "fetched_only_geoids": sorted(set(only["geoid"].to_list())),
            "note": "rows only in the fetched files are codes the early table drops (old county codes, e.g. Dade County FL 12025 "
                    "before 1997, and 'county 999' statewide rows); state sums here use every fetched row"}


def state_annual_files(log: list[dict]) -> dict[int, dict[str, float]]:
    return {int(f["file"][2:6]): parse_state_file(RAW / f["file"], int(f["file"][2:6])) for f in log if f["group"] == "bps_state_annual"}


def monthly_ytd(log: list[dict]) -> tuple[dict[int, dict[str, float]], dict[int, str | None]]:
    out, posted = {}, {}
    for f in log:
        if f["group"] != "bps_state_monthly_ytd":
            continue
        yy = int(f["file"][2:4])
        y = 1900 + yy if yy >= 50 else 2000 + yy
        out[y] = parse_state_file(RAW / f["file"], y)
        posted[y] = f.get("server_posted")
    return out, posted


def fhfa_growth(log: list[dict]) -> dict[str, dict[int, float]]:
    """{state FIPS: {year: log growth of the annual mean index}} (years with all four quarters)."""
    q: dict[tuple[str, int], list[float]] = {}
    for line in (RAW / "hpi_at_state.csv").read_text().splitlines():
        p = line.split(",")
        if len(p) != 4 or p[0] not in POSTAL:
            continue
        q.setdefault((POSTAL[p[0]], int(p[1])), []).append(float(p[3]))
    ann = {k: sum(v) / 4 for k, v in q.items() if len(v) == 4}
    g: dict[str, dict[int, float]] = {}
    for (s, y), a in ann.items():
        if (s, y - 1) in ann:
            g.setdefault(s, {})[y] = math.log(a) - math.log(ann[(s, y - 1)])
    return g


def treasury_daily(log: list[dict]) -> list[tuple[dt.date, float]]:
    out = []
    for f in log:
        if f["group"] != "treasury_daily":
            continue
        d = pl.read_csv(RAW / f["file"], infer_schema=False, null_values=["", "N/A"])
        for a, b in zip(d["Date"], d["10 Yr"]):
            if b is not None:
                out.append((dt.datetime.strptime(a, "%m/%d/%Y").date(), float(b)))
    return sorted(set(out))


_OLD_YEAR = re.compile(r"^((?:19|20)\d\d)([/\\]r\d?)?$")
_NORM = {re.sub(r"[^a-z]", "", n.lower()): f for f, n in hvs.STATE_NAMES.items()}


def parse_old_hvs(path: Path, v: int) -> dict:
    """Reports 1995-2004 (fixed-width text, blocks of year columns; revised columns '1989/r' or '1989\\r' replace the
    original; state names may be cut short, e.g. 'Connecticu', and are matched by prefix). Same output as the adapter."""
    head: list | None = None
    rates: dict[str, dict[int, float]] = {}
    revised: set[int] = set()
    for line in path.read_text(encoding="latin-1").splitlines():
        toks = line.split()
        if toks and all(_OLD_YEAR.match(t) for t in toks):
            head = [(int(_OLD_YEAR.match(t).group(1)), bool(_OLD_YEAR.match(t).group(2))) for t in toks]
            continue
        m = re.match(r"^([A-Za-z][A-Za-z .]*?)[\s.]*(\d[\d.\s]*)$", line.rstrip())
        if not m or head is None:
            continue
        key = re.sub(r"[^a-z]", "", m.group(1).lower())
        # exact name, or a prefix only for names cut at the column width (keys of 9+ letters, e.g. "connecticu")
        hits = [_NORM[key]] if key in _NORM else [f for n, f in _NORM.items() if n.startswith(key)] if len(key) >= 9 else []
        if len(hits) != 1:
            continue
        vals = m.group(2).split()
        if len(vals) != len(head):
            raise ValueError(f"HVS report {v}: {m.group(1)!r} has {len(vals)} values for {len(head)} columns")
        d = rates.setdefault(hits[0], {})
        for (yr, rev), x in zip(head, vals):
            if rev:
                revised.add(yr)
            if rev or yr not in d:
                d[yr] = float(x)
    if len(rates) != 51 or any(min(d) != 1986 or max(d) != v or len(d) != v - 1985 for d in rates.values()):
        raise ValueError(f"HVS report {v}: incomplete table ({len(rates)} states and DC)")
    return {"rates": rates, "revised_years": sorted(revised), "last_year": v, "source_date": None}


def hvs_tables(log: list[dict]) -> tuple[dict[int, dict], dict[int, dt.date]]:
    tabs, pub = {}, {}
    for f in log:
        if f["group"] != "hvs_table3":
            continue
        v = f["report"]
        tabs[v] = parse_old_hvs(RAW / f["file"], v) if v <= 2004 else hvs.clean(RAW, v)
        pub[v] = dt.date.fromisoformat(f["public_from"])
    return tabs, pub


def hvs_revisions(tabs: dict[int, dict]) -> list[dict]:
    """Each report against the next one, over the years they share (reported; the signal never mixes reports)."""
    out = []
    for v in sorted(tabs)[:-1]:
        a, b = tabs[v]["rates"], tabs[v + 1]["rates"]
        d = [abs(a[s][y] - b[s][y]) for s in STATES for y in range(1986, v + 1)]
        out.append({"report": v, "next": v + 1, "values": len(d), "changed": sum(x > 1e-9 for x in d), "max_abs_change": round(max(d), 3)})
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Build: state series, state rows, signals
# ---------------------------------------------------------------------------------------------------------------------

def state_rows(log: list[dict]) -> tuple[list[dict], dict]:
    """State back-test rows: o, s, L (start-level annual mean), A (five-year outcome, None without one), last1, n_counties
    (counties used: all, or those unsealed in the row's span), source of the start-level years."""
    ann = state_annual_files(log)
    cp = county_permits(log)
    by = {(g, y): u for g, y, u in cp.select("geoid", "year", "units_total").iter_rows()}
    counties: dict[str, set[str]] = {}
    for g, y in by:
        counties.setdefault(g[:2], set()).add(g)
    rules = sealed.sealed_rules()
    rows = []
    for o in START_YEARS + EXTRA_YEARS:
        span = list(range(o - SL + 1, o + 1 + H))
        for s in STATES:
            # counties of the state with no sealed year in the row's span (Montana from 2024: none left)
            cset = {g for g in counties.get(s, ()) if not any(sealed.is_sealed(g, y) for y in span)}

            def units(y: int) -> float | None:
                if y > 2025:
                    return None
                if y < 1990:
                    return ann.get(y, {}).get(s)
                if not cset:
                    return None
                vals = [by[(g, y)] for g in cset if (g, y) in by]
                return float(sum(vals)) if vals else None  # no county record that year: missing, not zero
            lvl = [units(y) for y in range(o - SL + 1, o + 1)]
            if any(x is None for x in lvl):
                continue
            fut = [units(y) for y in range(o + 1, o + 1 + H)]
            A = sum(fut) if all(x is not None for x in fut) else None
            rows.append({"o": o, "s": s, "L": round(sum(lvl) / SL, 2), "last1": lvl[-1], "A": A,
                         "counties": "all" if cset == counties.get(s, set()) else "unsealed_in_span"})
    # state file vs county sums (unsealed states, 1990-2025): consistency of the two permit sources
    ratio = []
    for y in range(1990, 2026):
        for s in STATES:
            a = ann.get(y, {}).get(s)
            if a is None or any(r["prefix"][:2] == s for r in rules):
                continue
            c = sum(by.get((g, y), 0.0) for g in counties.get(s, ()))
            if a > 0:
                ratio.append(c / a)
    chk = {"state_years": len(ratio), "median_county_sum_over_state_file": round(st.median(ratio), 4),
           "p05": round(sorted(ratio)[int(0.05 * len(ratio))], 4), "p95": round(sorted(ratio)[int(0.95 * len(ratio))], 4),
           "note": "states with any sealing rule left out; pre-1990 years come from the state file, so a ratio away from 1 would put a level step at 1990"}
    return rows, chk


def own_mean(xs: dict[int, float], years: range) -> float | None:
    v = [xs[y] for y in years if y in xs]
    return sum(v) / len(v) if len(v) == len(years) else None


MIGRATION = "2016-09-30"  # Census re-posted every BPS file up to mid-2016 on this day; their own release dates are not on the listing


def april_public(year: int, posted: str | None) -> bool:
    """The April year-to-date file of `year` counts as public on 1 June of `year` if the listing shows it posted before
    then, or if it is one of the files re-posted in the 2016 migration (year <= 2016): the April release came out on
    18-26 May in every year the listing dates (2017-2024; 28 May in 2026), so a pre-2016 April file is taken as public
    by 1 June (documented assumption). A file posted on or after 1 June (2025: 25 June) is not used for that year."""
    if posted is None:
        return False
    if posted.startswith(MIGRATION) and year <= 2016:
        return True
    return dt.date.fromisoformat(posted[:10]) < dt.date(year, PERMITS_PUBLIC_MONTH, 1)


def signals(log: list[dict]) -> dict:
    ytd, posted = monthly_ytd(log)
    g = fhfa_growth(log)
    tre = treasury_daily(log)
    tabs, pub = hvs_tables(log)
    out = {}
    for o in START_YEARS + EXTRA_YEARS:
        I = info_date(o)
        ent: dict = {"information_date": I.isoformat(), "states": {}}
        # monthly: April year-to-date files of o and o+1; both must be posted before I (posting time recorded)
        pt = posted.get(o + 1)
        ok_month = april_public(o + 1, pt)
        ent["april_file_posted"] = pt
        # rates
        jan_apr = [y for d, y in tre if d.year == o + 1 and d.month <= 4]
        yr = [y for d, y in tre if d.year == o]
        rate = round(sum(jan_apr) / len(jan_apr) - sum(yr) / len(yr), 4) if jan_apr and yr and len(yr) >= 240 else None
        ent["rate"] = rate
        # HVS report public on I
        vs = [v for v, p in pub.items() if p <= I and v >= o - 1]
        V = max(vs) if vs else None
        ent["hvs_report"] = V
        for s in STATES:
            x: dict = {}
            a, b = ytd.get(o, {}).get(s), ytd.get(o + 1, {}).get(s)
            x["mom"] = round(math.log((b + 1) / (a + 1)), 4) if a is not None and b is not None and ok_month else None
            gs = g.get(s, {})
            m = own_mean(gs, range(o - OWN_MEAN_YEARS, o))
            x["hpi"] = round(gs[o - 1] - m, 4) if (o - 1) in gs and m is not None else None
            if V is not None and V >= 1995:
                r = tabs[V]["rates"].get(s, {})
                yrs = range(max(1986, V - OWN_MEAN_YEARS + 1), V + 1)
                if all(y in r for y in yrs) and (V - 1) in r:
                    x["rvr"] = round((r[V - 1] + r[V]) / 2 - sum(r[y] for y in yrs) / len(yrs), 4)
                else:
                    x["rvr"] = None
            else:
                x["rvr"] = None
            x["rate"] = rate
            ent["states"][s] = x
        out[str(o)] = ent
    return out


def cmd_build() -> None:
    log = _log()
    VAL.mkdir(parents=True, exist_ok=True)
    rows, chk = state_rows(log)
    sig = signals(log)
    early = check_early_counties(log)
    _, posted = monthly_ytd(log)
    late = {y: p for y, p in posted.items() if not april_public(y, p)}
    (VAL / "state_series.json").write_text(json.dumps({
        "description": "E-137 state back-test rows: o = start year (last annual permit year; outcomes o+1..o+5), s = state FIPS, "
                       "L = mean annual units over o-2..o, last1 = units in o, A = units o+1..o+5 (null if not all public or sealed), "
                       "counties = all, or those with no sealed county-year in the row's span (D-087, D-151). Pre-1990 years: BPS state "
                       "annual file; 1990 on: sum of BPS county files. No ACS.",
        "source_consistency": chk, "early_county_files_vs_asof_table": early,
        "rows": rows}, indent=0) + "\n")
    (VAL / "signals.json").write_text(json.dumps({
        "description": "E-137 as-of state signals by start year (see pipeline/e137_longbt.py header for definitions and lags); "
                       "null = not public on the information date, sealed, or excluded (rvr before report 1995)",
        "april_files_posted_on_or_after_1_june": late, "hvs_revisions_report_vs_next": hvs_revisions(hvs_tables(log)[0]),
        "by_start_year": sig}, indent=0) + "\n")
    prov = {"description": "E-137 raw files (data/raw_asof/e137/, git-ignored; `uv run python -m pipeline.e137_longbt fetch`). "
                           "BPS server_posted is the Census directory listing time (files before 2016 were re-posted 2016-09-30).",
            "terms": {"census_bps": "U.S. Census Bureau, public domain (17 U.S.C. 105), https://www.census.gov/about/policies/open-gov/open-data.html",
                      "census_hvs": "U.S. Census Bureau CPS/HVS, public domain (17 U.S.C. 105)",
                      "fhfa_hpi": "Federal Housing Finance Agency, public domain (17 U.S.C. 105), https://www.fhfa.gov/data/hpi",
                      "treasury": "U.S. Department of the Treasury, public domain, https://home.treasury.gov/subfooter/site-policies-and-notices"},
            "not_used": {"freddie_mac_pmms": "terms bar redistribution (cycle_rules)",
                         "fhfa_mirs": "FHFA Monthly Interest Rate Survey: its historical tables on fhfa.gov end in 2018-2019 (checked 2026-10-18), so they cannot reach the 2020s start years or headline runs; Treasury yields used instead",
                         "bls_state_employment": "optional; CES state series are benchmark-revised every year and no keyless archive of past vintages is used, so a real-time series would rest on today's revised data; left out",
                         "acs": "not needed: the state cycle signals and state rows use BPS, FHFA, HVS and Treasury only"},
            "files": log}
    (VAL / "provenance.json").write_text(json.dumps(prov, indent=1) + "\n")
    n_out = sum(r["A"] is not None for r in rows if r["o"] in START_YEARS)
    print(f"state rows {len(rows)} ({n_out} with outcomes, start years 1990-2019); source check {chk}; early county check {early}; late April files {late}")
    for k in ("mom", "hpi", "rvr", "rate"):
        have = sum(sig[str(o)]["states"][s][k] is not None for o in START_YEARS for s in STATES)
        print(k, "available state-start-years", have, "of", len(START_YEARS) * len(STATES))


# ---------------------------------------------------------------------------------------------------------------------
# Diagnosis: episodes and feasibility (counts only; no fitted signal)
# ---------------------------------------------------------------------------------------------------------------------

CYCLES = {"early_1990s": {"peak": (1984, 1990), "trough": (1989, 1993)},
          "2001": {"peak": (1997, 2001), "trough": (2000, 2003)},
          "2007_09": {"peak": (2003, 2007), "trough": (2007, 2011)}}
BUST_DROP = math.log(1 / 0.7)  # a peak-to-trough fall of at least 30% in annual units
EXP_RISE = math.log(1.3)  # a trough-to-next-peak rise of at least 30%
ROW_BAND = 0.22  # a back-test row is a bust (expansion) row if log(A / 5L) < -0.22 (> +0.22): about 20% below (25% above)


def annual_state_series(log: list[dict]) -> dict[str, dict[int, float]]:
    """Unsealed annual state units (state file before 1990, county sums from 1990, unsealed counties only)."""
    ann = state_annual_files(log)
    cp = county_permits(log)
    sums = cp.group_by("state", "year").agg(pl.col("units_total").sum())
    out: dict[str, dict[int, float]] = {s: {} for s in STATES}
    for s, y, u in sums.iter_rows():
        if s in out:
            out[s][int(y)] = float(u)
    for y, d in ann.items():
        for s, u in d.items():
            if y < 1990:
                out[s][y] = u
    # a state-year with any sealed county is a partial sum: left out of episode dating
    for s in STATES:
        for y in list(out[s]):
            if state_year_sealed(s, y):
                del out[s][y]
    return out


def cmd_diagnose() -> None:
    log = _log()
    ser = annual_state_series(log)
    rows = json.loads((VAL / "state_series.json").read_text())["rows"]
    episodes = {}
    for c, w in CYCLES.items():
        busts, exps = [], []
        for s in STATES:
            u = ser[s]
            pk = [y for y in range(w["peak"][0], w["peak"][1] + 1) if y in u]
            if not pk:
                continue
            py = max(pk, key=lambda y: u[y])
            tr = [y for y in range(max(py + 1, w["trough"][0]), w["trough"][1] + 1) if y in u]
            if not tr:
                continue
            ty = min(tr, key=lambda y: u[y])
            drop = math.log((u[py] + 1) / (u[ty] + 1))
            if drop >= BUST_DROP:
                busts.append(s)
                after = [u[y] for y in range(ty + 1, min(ty + 8, 2025) + 1) if y in u]
                if after and math.log((max(after) + 1) / (u[ty] + 1)) >= EXP_RISE:
                    exps.append(s)
        episodes[c] = {"bust_states": len(busts), "recovery_expansion_states": len(exps)}
    # also the expansion after 2011 (trough 2009-2011 to 2015-2022)
    rec = 0
    for s in STATES:
        u = ser[s]
        tr = [y for y in range(2009, 2012) if y in u]
        nx = [y for y in range(2015, 2023) if y in u]
        if tr and nx and math.log((max(u[y] for y in nx) + 1) / (min(u[y] for y in tr) + 1)) >= EXP_RISE:
            rec += 1
    episodes["2007_09"]["recovery_expansion_states_2011_2022"] = rec
    # back-test rows by phase (state level), and rolling-origin training sets
    sc = [r for r in rows if r["o"] in START_YEARS and r["A"] is not None]
    lab = {(r["o"], r["s"]): ("bust" if math.log((r["A"] + 1) / (5 * r["L"] + 1)) < -ROW_BAND else
                              "expansion" if math.log((r["A"] + 1) / (5 * r["L"] + 1)) > ROW_BAND else "flat") for r in sc}
    by_o = {o: {k: sum(1 for (oo, _), v in lab.items() if oo == o and v == k) for k in ("bust", "expansion", "flat")} for o in START_YEARS}
    # independent episodes in a training set: a run of consecutive start years of one state with the same label counts once
    def runs(keys: set[tuple[int, str]], kind: str) -> int:
        n = 0
        for s in STATES:
            ys = sorted(o for (o, ss) in keys if ss == s and lab[(o, ss)] == kind)
            n += sum(1 for i, y in enumerate(ys) if i == 0 or y != ys[i - 1] + 1)
        return n
    def cycles_in(keys, kind):
        """Spells of start years holding rows of `kind` (a gap of more than two years starts a new spell)."""
        yrs = sorted({o for (o, s) in keys if lab[(o, s)] == kind})
        groups, cur = [], []
        for y in yrs:
            if cur and y - cur[-1] > 2:
                groups.append(cur); cur = []
            cur.append(y)
        if cur:
            groups.append(cur)
        return [[g[0], g[-1]] for g in groups]
    roll = {}
    for o in range(2005, 2020):
        keys = {k for k in lab if k[0] <= o - H}
        roll[o] = {"training_start_years": [1990, o - H], "rows": len(keys),
                   "bust_rows": sum(lab[k] == "bust" for k in keys), "expansion_rows": sum(lab[k] == "expansion" for k in keys),
                   "bust_episodes": runs(keys, "bust"), "expansion_episodes": runs(keys, "expansion"),
                   "bust_start_year_spells": cycles_in(keys, "bust"), "expansion_start_year_spells": cycles_in(keys, "expansion")}
    MIN_EP = 10
    feas_bust = all(roll[o]["bust_episodes"] >= MIN_EP and roll[o]["expansion_episodes"] >= MIN_EP for o in range(2005, 2010))
    feas_exp = all(roll[o]["bust_episodes"] >= MIN_EP and roll[o]["expansion_episodes"] >= MIN_EP for o in range(2010, 2020))
    n_cycles_bust_training_2005 = len(roll[2005]["bust_start_year_spells"])
    out = {
        "description": "E-137 stage 1 diagnosis (counts only; no signal fitted, no forecast scored). States = 50 and DC; sealed "
                       "county-years excluded from every series (D-087, D-151); WA, NC, MI, MT appear in pooled counts only.",
        "episode_rule": {"bust": f"peak year in the cycle's peak window to the lowest later year in its trough window, fall >= 30% in annual units",
                         "expansion": "after a bust trough, a rise >= 30% to the highest year within seven years (2007-09: trough 2009-2011 to peak 2015-2022)",
                         "cycles": CYCLES},
        "episodes_states_x_cycles": episodes,
        "episodes_total": {"bust": sum(e["bust_states"] for e in episodes.values()),
                           "expansion": sum(e["recovery_expansion_states"] for e in episodes.values()) - episodes["2007_09"]["recovery_expansion_states"] + rec},
        "row_rule": f"state back-test row (start year o): bust if log((A+1)/(5L+1)) < -{ROW_BAND}, expansion if > +{ROW_BAND}, else flat; "
                    "an episode in a training set = a run of consecutive start years of one state with the same label",
        "rows_by_start_year": by_o,
        "rolling_origin": roll,
        "feasibility_rule": f"(fixed before any fit) a state-level cycle model can be fitted on both phases out of sample with rolling "
                            f"origin if, for every scored start year 2005-2019, its training rows (start years 1990..o-5, outcomes "
                            f"public by o) hold at least {MIN_EP} independent bust episodes and {MIN_EP} expansion episodes",
        "feasible_bust_phase_2005_2009": feas_bust, "feasible_expansion_phase_2010_2019": feas_exp,
        "national_bust_cycles_in_training_for_2005": n_cycles_bust_training_2005,
    }
    r05 = roll[2005]
    out["answer"] = (
        f"{'Yes' if feas_bust and feas_exp else 'No'}, by the rule fixed above, but thinly for the bust. Start years 1990-2019 give "
        f"{out['episodes_total']['bust']} state bust episodes ({episodes['early_1990s']['bust_states']} early 1990s, "
        f"{episodes['2001']['bust_states']} in 2001, {episodes['2007_09']['bust_states']} in 2007-09) and {out['episodes_total']['expansion']} "
        f"expansions. With rolling origin, the first bust start year (2005) trains on start years 1990-2000: {r05['bust_rows']} bust "
        f"rows in {r05['bust_episodes']} state episodes and {r05['expansion_rows']} expansion rows in {r05['expansion_episodes']} episodes, "
        f"but every bust row there comes from ONE national cycle (the early 1990s, start years 1990-1996); a national signal "
        f"(the rate) has about one bust observation before 2005. From start year 2010 on, training holds both national busts.")
    out["caveats"] = [
        "the 2001 recession produced almost no state permit busts (housing kept growing), so it adds expansion-to-flat contrast, not busts",
        "state episodes inside one national cycle share the national shock; they are independent in their local severity, not in timing",
        "the bust test (start years 2005-2009) is therefore a test of whether early-1990s state busts carry over to 2006-2011",
    ]
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "diagnosis.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("episodes_states_x_cycles", "episodes_total", "feasible_bust_phase_2005_2009", "feasible_expansion_phase_2010_2019", "national_bust_cycles_in_training_for_2005", "answer")}, indent=1))
    for o in range(2005, 2020):
        r = roll[o]
        print(o, r["rows"], "bust", r["bust_rows"], r["bust_episodes"], r["bust_start_year_spells"], "exp", r["expansion_rows"], r["expansion_episodes"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["fetch", "build", "diagnose"])
    a = ap.parse_args()
    {"fetch": cmd_fetch, "build": cmd_build, "diagnose": cmd_diagnose}[a.cmd]()


if __name__ == "__main__":
    main()
