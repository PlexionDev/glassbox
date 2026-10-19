"""G2 (D-215): long-history state signals, each tested ALONE against the champion as a state drift (E-160 onward).

What:   Each signal x(s, o) (state s, last permit year o) enters the shared drift path (E-141; cli/baseline-backtest.ts
        --cycle-drift): annual log drift g = beta (x - xbar) on every county of state s, county draws x exp(g h) in
        forecast year h; x missing -> g = 0. xbar = mean of x over the fit rows. Fit (origin-safe): for scored state s
        and start year o, (a, beta) minimise sum |y - a - F(beta (x - xbar))| over OTHER states' E-137 rows with start
        years 1990 .. o - 5, y = log((A + 1) / (5 L + 1)), F(g) = log(mean_h exp(g h)), h = 1..5; beta on the
        registered grid; a = median residual, discarded; ties to the smaller |beta|, then the negative beta.
        Champion and candidate back-tests run the same command and seed (common random numbers); the candidate adds
        the drift file only. Scoring and gates: the experiment's registration (validation/experiments.json).
Signals:
  claims (E-160)  DOL ETA 539 weekly state UI initial claims (ar539.csv, c3 = IC, not seasonally adjusted):
                  x = log(IC(o) / IC(o - 1)), IC(t) = sum over weeks whose reflected week ending is in year t
                  (at least 50 weeks, else missing). Public domain; keyless; current values only (no vintages), so
                  the publication lag is used: a year's claims are taken as public from 15 February of the next year (the last week is published
                  in mid-January; 15 February is the margin). IC (c3) is attributed by the reflected week ending (c2) as registered;
                  the report week would move one week across year ends, and 53-week years add about 0.019 to x for every state
                  (not normalised): both negligible, disclosed.
No-inspection rule (D-157): masked states' inputs may enter fits (input fits); no masked figure is printed or
        committed; drift files keyed by county stay under outputs/g2/.
Usage:  uv run --frozen python -m pipeline.g2_signals <signal> fetch | fit | score | retro | gates
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import math
import statistics as st
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
E137 = ROOT / "validation/experiments/e137"
RAW = ROOT / "data/raw_asof/g2"
FIRST, H = 1990, 5
ORIGINS = list(range(2005, 2021))
EP = "data/asof/ca_adu_2017/permits_county_annual.parquet"  # 1990s county files (sealed rules start 2018: none apply)
def check_ep_sealed() -> None:  # sealed at the read: refuse if any sealed county-year is in the early file (D-087)
    import polars as pl
    from pipeline.sealed import assert_no_sealed; assert_no_sealed(pl.read_parquet(ROOT / EP, columns=["geoid", "year"]), "G2 early permits")
CAL = "validation/baseline_backtest.json"

SIGNALS = {
    "claims": {"experiment": "E-160", "grid": (-1.0, 0.5, 0.005), "seed": 160,
               "url": "https://oui.doleta.gov/unemploy/csv/ar539.csv", "file": "ar539.csv", "public": (1, 2, 15)},
    "qcew": {"experiment": "E-162", "grid": (-0.5, 1.0, 0.005), "seed": 162, "file": "qcew_state_2361_238.json", "public": (0, 10, 1),
             "url": "https://data.bls.gov/cew/data/files/{y}/csv/{y}_annual_singlefile.zip | https://data.bls.gov/cew/data/api/{y}/a/industry/{n}.csv"},
    "nrc": {"experiment": "E-163", "grid": (-0.5, 1.0, 0.005), "seed": 163, "file": "nrc_region_starts_comps.json", "public": (1, 4, 1),
            "url": "https://www.census.gov/construction/nrc/xls/{n}"},
    "fdic": {"experiment": "E-161", "grid": (-0.5, 1.0, 0.005), "seed": 161, "file": "fdic_cld_by_state.json", "public": (1, 4, 1),
             "url": "https://api.fdic.gov/banks/financials?filters=REPDTE:{y}1231&agg_by=STALP&agg_sum_fields=LNRECONS&agg_limit=100&limit=1&format=json"},
}
ABBR = {"AL": "01", "AK": "02", "AZ": "04", "AR": "05", "CA": "06", "CO": "08", "CT": "09", "DE": "10", "DC": "11", "FL": "12", "GA": "13",
        "HI": "15", "ID": "16", "IL": "17", "IN": "18", "IA": "19", "KS": "20", "KY": "21", "LA": "22", "ME": "23", "MD": "24", "MA": "25",
        "MI": "26", "MN": "27", "MS": "28", "MO": "29", "MT": "30", "NE": "31", "NV": "32", "NH": "33", "NJ": "34", "NM": "35", "NY": "36",
        "NC": "37", "ND": "38", "OH": "39", "OK": "40", "OR": "41", "PA": "42", "RI": "44", "SC": "45", "SD": "46", "TN": "47", "TX": "48",
        "UT": "49", "VT": "50", "VA": "51", "WA": "53", "WV": "54", "WI": "55", "WY": "56"}


def out_dir(sig: str) -> Path:
    return ROOT / "outputs/g2" / sig


def val_dir(sig: str) -> Path:
    return ROOT / "validation/experiments" / SIGNALS[sig]["experiment"].lower().replace("-", "")


# --------------------------------------------------------------------------- signal x


def fetch(sig: str) -> None:
    s = SIGNALS[sig]
    if sig == "fdic":
        return fetch_fdic()
    if sig == "qcew":
        return fetch_qcew()
    if sig == "nrc":
        return fetch_nrc()
    RAW.mkdir(parents=True, exist_ok=True)
    from pipeline.http import fetch_bytes  # project User-Agent, no personal data in headers
    body = fetch_bytes(s["url"], timeout=180)
    (RAW / s["file"]).write_bytes(body)
    meta = {"url": s["url"], "fetched": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest()}
    (RAW / f"{s['file']}.meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(meta)


def fetch_fdic() -> None:
    """One aggregated request per year: LNRECONS summed by headquarters state at 31 December, 1984-2024."""
    from pipeline.http import fetch_bytes
    s = SIGNALS["fdic"]
    RAW.mkdir(parents=True, exist_ok=True)
    out, shas = {}, {}
    for y in range(1984, 2025):
        body = fetch_bytes(s["url"].format(y=y), timeout=120)
        shas[str(y)] = hashlib.sha256(body).hexdigest()
        rows = json.loads(body)["data"]
        out[str(y)] = {r["data"]["STALP"]: r["data"]["sum_LNRECONS"] for r in rows if r["data"]["STALP"]}
    txt = json.dumps(out, sort_keys=True)
    (RAW / s["file"]).write_text(txt)
    meta = {"url": s["url"], "years": [1984, 2024], "fetched": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "sha256": hashlib.sha256(txt.encode()).hexdigest(), "response_sha256": shas}
    (RAW / f"{s['file']}.meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    print({k: meta[k] for k in ("fetched", "sha256")})


QCEW_CODES = ("2361", "238")


def _qcew_rows(rows, y: int, out: dict) -> None:
    """State (SS000), private (own 5), NAICS 2361 / 238 annual average employment; suppressed or zero -> missing."""
    for r in rows:
        a = r["area_fips"].strip('"')
        if len(a) != 5 or not a.endswith("000") or a.startswith("US") or a[:2] > "56":
            continue
        if r["own_code"].strip('"') != "5" or r["industry_code"].strip('"') not in QCEW_CODES:
            continue
        if str(r.get("year", "")).strip('"') not in (str(y), "") or r.get("qtr", "A").strip('"') not in ("A", ""):
            continue
        sup = r.get("disclosure_code", "").strip('"') == "N"
        v = None if sup else float(r["annual_avg_emplvl"] or 0)
        out.setdefault(a[:2], {}).setdefault(str(y), {})[r["industry_code"].strip('"')] = v


def fetch_qcew() -> None:
    """D-217: documented QCEW products only. 1990-2013 annual single files (a copy already fetched from the same
    product address is reused when GLASSBOX_RAW_DIR points at it), 2014-2024 annual CSV slices for 2361 and 238."""
    import io
    import os
    import zipfile
    from pipeline.http import download, fetch_bytes, sha256_of
    d = RAW / "qcew"
    d.mkdir(parents=True, exist_ok=True)
    cached = Path(os.environ.get("GLASSBOX_RAW_DIR", ROOT / "data/raw")) / "bls_qcew_county"
    out: dict = {}
    files: dict = {}
    for y in range(1990, 2014):
        z = cached / f"qcew_{y}_singlefile.zip"
        if not z.exists():
            z = d / f"{y}_annual_singlefile.zip"
            if not z.exists():
                download(f"https://data.bls.gov/cew/data/files/{y}/csv/{y}_annual_singlefile.zip", z, timeout_s=900)
        files[str(y)] = {"file": z.name, "sha256": sha256_of(z), "reused_from_existing_fetch": z.parent == cached}
        with zipfile.ZipFile(z) as zz:
            name = next(n for n in zz.namelist() if n.endswith(".csv"))
            with zz.open(name) as f:
                _qcew_rows(csv.DictReader(io.TextIOWrapper(f, encoding="utf-8", errors="replace")), y, out)
    for y in range(2014, 2025):
        for n in QCEW_CODES:
            body = fetch_bytes(f"https://data.bls.gov/cew/data/api/{y}/a/industry/{n}.csv", timeout=120)
            files[f"{y}_{n}"] = {"sha256": hashlib.sha256(body).hexdigest()}
            _qcew_rows(csv.DictReader(io.StringIO(body.decode("utf-8", errors="replace"))), y, out)
    txt = json.dumps(out, sort_keys=True)
    (RAW / SIGNALS["qcew"]["file"]).write_text(txt)
    meta = {"fetched": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "sha256": hashlib.sha256(txt.encode()).hexdigest(), "inputs": files}
    (RAW / f"{SIGNALS['qcew']['file']}.meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    print({k: meta[k] for k in ("fetched", "sha256")}, len(out))


def qcew_by_year() -> dict[str, dict[int, float]]:
    raw = json.loads((RAW / SIGNALS["qcew"]["file"]).read_text())
    out: dict[str, dict[int, float]] = defaultdict(dict)
    for s, ys in raw.items():
        for y, v in ys.items():
            if all(v.get(c) for c in QCEW_CODES):
                out[s][int(y)] = v["2361"] + v["238"]
    return out


REGION_COL = {"Northeast": 5, "Midwest": 7, "South": 9, "West": 11}  # 'Total' columns of the not seasonally adjusted sheet
REGION_OF = {**{s: "Northeast" for s in ("09", "23", "25", "33", "34", "36", "42", "44", "50")},
             **{s: "Midwest" for s in ("17", "18", "19", "20", "26", "27", "29", "31", "38", "39", "46", "55")},
             **{s: "South" for s in ("01", "05", "10", "11", "12", "13", "21", "22", "24", "28", "37", "40", "45", "47", "48", "51", "54")},
             **{s: "West" for s in ("02", "04", "06", "08", "15", "16", "30", "32", "35", "41", "49", "53", "56")}}


def fetch_nrc() -> None:
    """Census NRC starts and completions (Survey of Construction), monthly, not seasonally adjusted, by Census Region:
    calendar-year sums (a year with a missing month is left out)."""
    import io
    import warnings
    import openpyxl
    from pipeline.http import fetch_bytes
    s = SIGNALS["nrc"]
    RAW.mkdir(parents=True, exist_ok=True)
    out, shas = {}, {}
    for key, n in (("starts", "starts_cust.xlsx"), ("comps", "comps_cust.xlsx")):
        body = fetch_bytes(s["url"].format(n=n), timeout=120)
        shas[n] = hashlib.sha256(body).hexdigest()
        (RAW / n).write_bytes(body)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ws = openpyxl.load_workbook(io.BytesIO(body), read_only=True)["Not Seasonally Adjusted"]
        months: dict[tuple[str, int], list[float]] = defaultdict(list)
        for row in ws.iter_rows(min_row=7, values_only=True):
            if not isinstance(row[0], dt.datetime):
                continue
            for reg, col in REGION_COL.items():
                if isinstance(row[col], (int, float)):
                    months[(reg, row[0].year)].append(float(row[col]))
        out[key] = {reg: {str(y): round(sum(v), 3) for (r, y), v in months.items() if r == reg and len(v) == 12} for reg in REGION_COL}
    txt = json.dumps(out, sort_keys=True)
    (RAW / s["file"]).write_text(txt)
    meta = {"fetched": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "sha256": hashlib.sha256(txt.encode()).hexdigest(), "response_sha256": shas}
    (RAW / f"{s['file']}.meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    print({k: meta[k] for k in ("fetched", "sha256")})


def nrc_x() -> dict[tuple[int, str], float]:
    raw = json.loads((RAW / SIGNALS["nrc"]["file"]).read_text())
    out = {}
    for s, reg in REGION_OF.items():
        st_, co = raw["starts"][reg], raw["comps"][reg]
        for y, v in st_.items():
            c = co.get(y)
            if c and v > 0:
                out[(int(y), s)] = math.log(v / c)
    return out


def fdic_by_year() -> dict[str, dict[int, float]]:
    raw = json.loads((RAW / SIGNALS["fdic"]["file"]).read_text())
    out: dict[str, dict[int, float]] = defaultdict(dict)
    for y, by in raw.items():
        for ab, v in by.items():
            if (s := ABBR.get(ab)) is not None and v:
                out[s][int(y)] = float(v)
    return out


def claims_by_year() -> dict[str, dict[int, float]]:
    """state FIPS -> year -> sum of weekly initial claims (c3) over weeks whose reflected week ending is in the year;
    years with fewer than 50 weeks are left out."""
    tot: dict[tuple[str, int], float] = defaultdict(float)
    weeks: dict[tuple[str, int], int] = defaultdict(int)
    with (RAW / SIGNALS["claims"]["file"]).open(newline="") as f:
        for r in csv.DictReader(f):
            s = ABBR.get(r["st"])
            if s is None or not r["c2"] or not r["c3"]:
                continue
            y = int(r["c2"][:4])
            tot[(s, y)] += float(r["c3"])
            weeks[(s, y)] += 1
    out: dict[str, dict[int, float]] = defaultdict(dict)
    for (s, y), v in tot.items():
        if weeks[(s, y)] >= 50:
            out[s][y] = v
    return out


_X: dict[str, dict[tuple[int, str], float]] = {}


def x_table(sig: str) -> dict[tuple[int, str], float]:
    if sig not in _X:
        if sig == "claims":
            c = claims_by_year()
            _X[sig] = {(y, s): math.log(v / c[s][y - 1]) for s, ys in c.items() for y, v in ys.items() if c[s].get(y - 1, 0) > 0 and v > 0}
        elif sig == "qcew":
            c = qcew_by_year()  # x(o) = log(E(o - 1) / E(o - 2)): year o's averages are not public by 1 June o + 1
            _X[sig] = {(y + 1, s): math.log(v / c[s][y - 1]) for s, ys in c.items() for y, v in ys.items() if c[s].get(y - 1, 0) > 0 and v > 0}
        elif sig == "nrc":
            _X[sig] = nrc_x()  # x(o) = log(starts / completions) in year o, the state's Census Region (no authorizations)
        elif sig == "fdic":
            c = fdic_by_year()
            _X[sig] = {(y, s): math.log(v / c[s][y - 1]) for s, ys in c.items() for y, v in ys.items() if c[s].get(y - 1, 0) > 0 and v > 0}
        else:
            raise SystemExit(f"unknown signal {sig}")
    return _X[sig]


def x_of(sig: str, o: int, s: str) -> float | None:
    return x_table(sig).get((o, s))


# --------------------------------------------------------------------------- fit


def state_rows() -> list[dict]:
    return json.loads((E137 / "state_series.json").read_text())["rows"]


def grid(sig: str) -> list[float]:
    lo, hi, step = SIGNALS[sig]["grid"]
    return [round(lo + step * i, 4) for i in range(int(round((hi - lo) / step)) + 1)]


def F(g: float) -> float:
    if abs(g) < 1e-9:
        return 0.0
    return math.log(sum(math.exp(g * h) for h in range(1, H + 1)) / H)


def target(r: dict) -> float:
    return math.log((r["A"] + 1) / (5 * r["L"] + 1))


def fit(sig: str, rows: list[dict], last_o: int, skip_state: str | None) -> dict:
    """(a, beta, xbar) on OTHER states' rows of start years FIRST..last_o with outcomes and x (outcomes end by last_o + 5)."""
    tr = [(target(r), x) for r in rows if FIRST <= r["o"] <= last_o and r["A"] is not None and r["s"] != skip_state
          and (x := x_of(sig, r["o"], r["s"])) is not None]
    if not tr:
        return {"beta": 0.0, "a": 0.0, "xbar": 0.0, "n": 0, "at_grid_edge": False}
    xbar = sum(x for _, x in tr) / len(tr)
    import polars as pl  # every grid beta at once (the E-141 form)
    G = grid(sig)
    d = pl.DataFrame({"y": [y for y, _ in tr], "u": [x - xbar for _, x in tr]}).join(pl.DataFrame({"b": G}), how="cross")
    g = pl.col("b") * pl.col("u")
    Fg = (pl.when(g.abs() < 1e-6).then(3 * g + g * g)  # series form near 0 (H = 5)
          .otherwise((g.exp() * ((g * H).exp() - 1) / (H * (g.exp() - 1))).log()))
    d = d.with_columns(e=pl.col("y") - Fg).with_columns(a=pl.col("e").median().over("b"))
    v = d.group_by("b").agg(obj=(pl.col("e") - pl.col("a")).abs().sum(), a=pl.col("a").first())
    best = None
    for b, obj, a in sorted(v.iter_rows(), key=lambda t: (abs(t[0]), t[0])):
        if best is None or obj < best[0] - 1e-9 * max(1.0, best[0]):
            best = (obj, b, a)
    return {"beta": best[1], "a": round(best[2], 6), "xbar": round(xbar, 6), "n": len(tr), "at_grid_edge": best[1] in (G[0], G[-1])}


def counties_by_origin(rows_file: Path) -> dict[int, set[str]]:
    out: dict[int, set[str]] = defaultdict(set)
    for r in json.loads(rows_file.read_text())["rows"]:
        out[r["o"]].add(r["g"])
    return out


def cmd_fit(sig: str) -> None:
    rows = state_rows()
    states = sorted({r["s"] for r in rows})
    cbo = counties_by_origin(out_dir("champion") / "rows.json")
    folds, drift = {}, {}
    for o in ORIGINS:
        per = {s: fit(sig, rows, o - H, s) for s in states}
        g = {s: (round(per[s]["beta"] * (x - per[s]["xbar"]), 6) if (x := x_of(sig, o, s)) is not None else 0.0) for s in states}
        drift[str(o)] = {c: g[c[:2]] for c in sorted(cbo.get(o, ())) if c[:2] in g}
        bs = [v["beta"] for v in per.values()]
        folds[str(o)] = {"training_start_years": [FIRST, o - H], "beta_min_median_max": [min(bs), st.median(bs), max(bs)],
                         "xbar_median": st.median(v["xbar"] for v in per.values()), "n_median": st.median(v["n"] for v in per.values()),
                         "any_at_grid_edge": any(v["at_grid_edge"] for v in per.values()),
                         "states_without_signal": sum(1 for s in states if x_of(sig, o, s) is None),
                         "mean_drift_over_states": round(st.mean(g.values()), 5)}
    prod = fit(sig, rows, 2020, None)
    od = out_dir(sig)
    od.mkdir(parents=True, exist_ok=True)
    (od / "drift.json").write_text(json.dumps({"by_origin": drift}))
    vd = val_dir(sig)
    vd.mkdir(parents=True, exist_ok=True)
    (vd / "fits.json").write_text(json.dumps({
        "experiment": SIGNALS[sig]["experiment"], "decision": "D-215",
        "description": "Per scored start year, over held-out states (each fitted on other states' rows of start years 1990..o-5): beta (min, "
                       "median, max), median xbar, rows; mean drift over states. Production setting = all states, start years 1990-2020. "
                       "Summaries run over every state's signal inputs and leave-state-out fits (input fits, D-157); no outcome of a no-inspection state is shown.",
        "grid": list(SIGNALS[sig]["grid"]), "production_setting": prod, "folds": folds,
        "source_sha256": json.loads((RAW / f"{SIGNALS[sig]['file']}.meta.json").read_text())["sha256"]}, indent=1) + "\n")
    print("production", prod)
    for o, f in folds.items():
        print(o, f["beta_min_median_max"], f["mean_drift_over_states"], "edge" if f["any_at_grid_edge"] else "")


# --------------------------------------------------------------------------- back-tests


def backtest(name: str, drift: Path | None) -> None:
    check_ep_sealed()  # the back-test also drops sealed county-years itself (settings.sealed_excluded)
    od = out_dir(name)
    od.mkdir(parents=True, exist_ok=True)
    base = ["node", "cli/baseline-backtest.ts", "--early-permits", EP, "--calibrate-from", CAL]
    full = base + ["--origins", ",".join(map(str, ORIGINS)), "--loo", "--rows", "yes", "--row-decimals", "6", "--row-quantiles",
                   "--short-rows", str((od / "short.json").relative_to(ROOT)), "--short-years", "5",
                   "--state-quantile-rows", str((od / "state.json").relative_to(ROOT)), "--out", str((od / "rows.json").relative_to(ROOT))]
    safe = base + ["--origins", "2016,2018,2019", "--loo-rolling", "--rows", "no", "--out", str((od / "bench_rolling.json").relative_to(ROOT)),
                   "--humming-rows", str((od / "hr_rolling.json").relative_to(ROOT))]
    if drift is not None:
        full += ["--cycle-drift", str(drift.relative_to(ROOT))]
        safe += ["--cycle-drift", str(drift.relative_to(ROOT))]

    def run(cmd):
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode != 0:
            raise SystemExit(f"back-test failed: {' '.join(cmd)}\n{p.stderr[-3000:]}")
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(run, [full, safe]))


def cmd_champion() -> None:
    backtest("champion", None)


def cmd_score(sig: str) -> None:
    backtest(sig, out_dir(sig) / "drift.json")


# --------------------------------------------------------------------------- retrocasts


def retro(sig: str) -> None:
    from pipeline import e121_price_cost as E
    from pipeline.retrocast import extract, interval_score, load_case, run_command
    from pipeline.e141_mom_drift import state_counties

    def one(job):
        case_id, label = job
        case = load_case(case_id)
        rd = out_dir(sig) / "retro" / label / case_id
        rd.mkdir(parents=True, exist_ok=True)
        cmd = run_command(case, ROOT / f"data/asof/{case_id}", rd, ROOT / f"validation/retrocasts/{case_id}")
        meta = None
        if label != "champion":
            s, o = E.case_origin(case_id)
            f = fit(sig, state_rows(), o - H, s)
            x = x_of(sig, o, s)
            dy, m, d_ = SIGNALS[sig]["public"]  # the signal x(o) is public from this date of year o + dy (registration)
            public = dt.date.fromisoformat(case["as_of_date"]) >= dt.date(o + dy, m, d_)
            g = round(f["beta"] * (x - f["xbar"]), 6) if (x is not None and public) else 0.0
            p = out_dir(sig) / f"drift_case_{case_id}.json"
            p.write_text(json.dumps({"all": {c: g for c in state_counties(s, ROOT / f"data/asof/{case_id}")}}))
            cmd += ["--baseline-cycle-drift", str(p.relative_to(ROOT))]
            meta = {"last_permit_year": o, "beta": f["beta"], "signal_public_by_as_of": public, "drift_is_zero": g == 0.0}
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if r.returncode not in (0, 2):
            raise SystemExit(f"{case_id} {label}: run failed\n{(r.stderr or r.stdout)[-2000:]}")
        run = json.loads((rd / f"run_{case['state']}.json").read_text())
        q = extract(run, case["forecast"])
        y = E.actual(case_id)
        return {"case": case_id, "candidate": label, "is_over_actual": round(interval_score(q, y) / y, 4), "inside_80": q["p10"] <= y <= q["p90"], "drift_meta": meta}
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(one, [(c, n) for n in ["champion", sig] for c in E.CASES]))
    (out_dir(sig) / "retro.json").write_text(json.dumps(res, indent=1))


def main() -> int:
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    sig, cmd = sys.argv[1], sys.argv[2]
    if sig == "champion":
        cmd_champion()
    elif cmd == "fetch":
        fetch(sig)
    elif cmd == "fit":
        cmd_fit(sig)
    elif cmd == "score":
        cmd_score(sig)
    elif cmd == "retro":
        retro(sig)
    elif cmd == "gates":
        from pipeline.g2_score import main as gates
        return gates(sig)
    else:
        raise SystemExit(f"unknown command {cmd}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
