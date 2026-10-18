"""Homeowners-insurance trend by state, 2022 to 2024, from ACS 1-year PUMS, partially pooled (E-136, D-176).

What:   For each state, the growth in the average yearly fire, hazard and flood insurance paid by owners of one-family
        detached homes between the 2022 and 2024 ACS 1-year samples (PUMS housing records, INSP), with its sampling
        error from the 80 replicate weights, shrunk toward the pooled mean across states (D-136: one mechanism, partial
        pooling). The model multiplies Treasury FIO's 2022 county premiums by the state's growth, so premiums are
        stated in 2024 dollars like the ACS 2020-2024 rents, values and taxes they are compared with.
Why:    Treasury FIO's county premiums end in 2022, and the 1.35 growth factor that carried them forward was judgment
        (Paul, 2026-10-18: bring the 2022 Treasury data forward with a sourced trend or newer state rate data).
Data:   https://www2.census.gov/programs-surveys/acs/data/pums/{2022,2024}/1-Year/csv_hus.zip (U.S. Census Bureau,
        public domain, 17 U.S.C. 105; https://www.census.gov/about/policies/open-gov/open-data.html). Only aggregates
        (state means, replicate means, counts) are written; no record is stored.
Method: universe = housing units (TYPEHUGQ 1), owner-occupied (TEN 1 or 2), one-family detached (BLD 02), INSP > 0
        (allocated values included); estimate = WGTP-weighted mean INSP per state and year (nominal dollars: 1-year
        files carry ADJHSG = 1); y_s = ln(mean_2024 / mean_2022); sampling variance v_s = 4/80 x sum_r (y_r - y)^2
        over the replicate weights WGTP1-80 (successive-difference replication; the two years are independent
        samples, so their variances add). Between-state variance tau^2 by DerSimonian-Laird (floor TAU2_FLOOR);
        mu = precision-weighted mean with weights 1 / (v_s + tau^2). Shrinkage weight B_s = tau^2 / (tau^2 + v_s);
        posterior mean mu + B_s (y_s - mu), posterior sd sqrt(B_s v_s + (1 - B_s)^2 var(mu)). The national row is the
        direct estimate over all states (owner-weighted), with its own replicate sd.
Output: assumptions/insurance_trend.json (read by cli/hazard-profiles.ts and cli/run.ts through model/src/localCosts.ts).
Usage:  uv run --frozen python -m pipeline.insurance_trend fetch     # downloads both zips (~500 MB) to data/raw/
        uv run --frozen python -m pipeline.insurance_trend build
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import zipfile
from pathlib import Path

import polars as pl

from pipeline import http

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw/acs_pums_1yr_insp"
OUT = ROOT / "assumptions/insurance_trend.json"
YEARS = (2022, 2024)
URL = "https://www2.census.gov/programs-surveys/acs/data/pums/{y}/1-Year/csv_hus.zip"
REPS = 80
TAU2_FLOOR = 0.0004  # smallest between-state variance of the log growth (sd 0.02), fixed before the build (E-136)
STATE_NAMES_SKIP = {"72"}  # Puerto Rico has its own files and is not a model state


def zip_path(y: int) -> Path:
    return RAW / f"csv_hus_{y}.zip"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def cmd_fetch() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for y in YEARS:
        print(http.download(URL.format(y=y), zip_path(y), timeout_s=1800))


def state_means(path: Path) -> pl.DataFrame:
    """Per state: weighted mean INSP (full weight and each replicate weight) and record count."""
    reps = [f"WGTP{r}" for r in range(1, REPS + 1)]
    frames = []
    with zipfile.ZipFile(path) as z:
        for name in sorted(n for n in z.namelist() if n.startswith("psam_hus") and n.endswith(".csv")):
            with z.open(name) as f:
                header = f.readline().decode().strip().split(",")
            st = "STATE" if "STATE" in header else "ST"
            cols = [st, "TYPEHUGQ", "TEN", "BLD", "INSP", "ADJHSG", "WGTP", *reps]
            with z.open(name) as f:
                df = pl.read_csv(f, columns=cols, schema_overrides={st: pl.Utf8, "BLD": pl.Utf8, "TEN": pl.Utf8, "TYPEHUGQ": pl.Utf8,
                                                                     **{c: pl.Float64 for c in ("INSP", "ADJHSG", "WGTP", *reps)}})
            frames.append(df.rename({st: "state"}))
    df = pl.concat(frames)
    df = df.filter(pl.col("TYPEHUGQ") == "1", pl.col("TEN").is_in(["1", "2"]), pl.col("BLD").cast(pl.Int32, strict=False) == 2,
                   pl.col("INSP") > 0, pl.col("WGTP") > 0)
    adj = df["ADJHSG"].unique().to_list()
    if adj != [1000000.0]:
        raise SystemExit(f"{path.name}: ADJHSG {adj}; a 1-year file should carry 1000000 (nominal dollars)")
    df = df.with_columns(pl.col("state").str.zfill(2)).filter(~pl.col("state").is_in(list(STATE_NAMES_SKIP)))
    agg = [pl.len().alias("n"), (pl.col("INSP") * pl.col("WGTP")).sum().alias("s0"), pl.col("WGTP").sum().alias("w0")]
    for r in reps:
        agg += [(pl.col("INSP") * pl.col(r)).sum().alias(f"s_{r}"), pl.col(r).sum().alias(f"w_{r}")]
    by_state = df.group_by("state").agg(agg)
    national = df.select(agg).with_columns(state=pl.lit("00"))
    return pl.concat([by_state, national.select(by_state.columns)])


def log_ratio(a: dict, b: dict) -> tuple[float, float]:
    """ln(mean_b / mean_a) and its replicate standard error (years independent)."""
    def lm(row: dict, key: str) -> float:
        s, w = (row["s0"], row["w0"]) if key == "0" else (row[f"s_{key}"], row[f"w_{key}"])
        return math.log(s / w)
    y = lm(b, "0") - lm(a, "0")
    va = 4 / REPS * sum((lm(a, f"WGTP{r}") - lm(a, "0")) ** 2 for r in range(1, REPS + 1))
    vb = 4 / REPS * sum((lm(b, f"WGTP{r}") - lm(b, "0")) ** 2 for r in range(1, REPS + 1))
    return y, math.sqrt(va + vb)


def pool(rows: dict[str, tuple[float, float]]) -> dict:
    """DerSimonian-Laird random effects; empirical-Bayes posteriors per state."""
    ys = {k: y for k, (y, _) in rows.items()}
    vs = {k: se * se for k, (_, se) in rows.items()}
    w = {k: 1 / v for k, v in vs.items()}
    sw = sum(w.values())
    mu_fe = sum(w[k] * ys[k] for k in ys) / sw
    q = sum(w[k] * (ys[k] - mu_fe) ** 2 for k in ys)
    c = sw - sum(x * x for x in w.values()) / sw
    tau2 = max(TAU2_FLOOR, (q - (len(ys) - 1)) / c)
    wr = {k: 1 / (vs[k] + tau2) for k in ys}
    mu = sum(wr[k] * ys[k] for k in ys) / sum(wr.values())
    var_mu = 1 / sum(wr.values())
    post = {}
    for k in ys:
        b = tau2 / (tau2 + vs[k])
        post[k] = {"weight": b, "mean": mu + b * (ys[k] - mu), "sd": math.sqrt(b * vs[k] + (1 - b) ** 2 * var_mu)}
    return {"tau2": tau2, "q": q, "mu": mu, "var_mu": var_mu, "post": post}


def cmd_build() -> None:
    means = {y: {r["state"]: r for r in state_means(zip_path(y)).iter_rows(named=True)} for y in YEARS}
    a, b = means[YEARS[0]], means[YEARS[1]]
    states = sorted(k for k in a if k in b and k != "00")
    raw = {k: log_ratio(a[k], b[k]) for k in states}
    p = pool(raw)
    ny, nse = log_ratio(a["00"], b["00"])
    r4 = lambda x: round(x, 4)
    out = {
        "description": "Homeowners-insurance growth 2022 to 2024 by state (ACS 1-year PUMS, INSP), partially pooled across states (E-136, D-176)",
        "method": ("WGTP-weighted mean INSP of owner-occupied one-family detached housing units with INSP > 0, per state and year (nominal); "
                   "log growth ln(mean_2024 / mean_2022), replicate-weight standard error (80 SDR replicates, years independent); "
                   "DerSimonian-Laird between-state variance tau^2 (floor 0.0004) and empirical-Bayes shrinkage toward the pooled mean, "
                   "weight tau^2 / (tau^2 + se^2). Per draw the model uses exp(mean + sd x ins_trend_z), z one standard normal shared by all states."),
        "universe": "TYPEHUGQ 1, TEN 1-2, BLD 02, INSP > 0 (allocated values included)",
        "from_year": YEARS[0], "to_year": YEARS[1],
        "sources": {str(y): {"url": URL.format(y=y), "sha256": sha256(zip_path(y)), "bytes": zip_path(y).stat().st_size} for y in YEARS},
        "built": dt.date.today().isoformat(),
        "license": "Public domain (U.S. Government work, 17 U.S.C. 105); aggregates only",
        "pooling": {"tau": r4(math.sqrt(p["tau2"])), "mu": r4(p["mu"]), "mu_sd": r4(math.sqrt(p["var_mu"])), "q": round(p["q"], 2), "states": len(states)},
        "national": {"mean_2022": round(a["00"]["s0"] / a["00"]["w0"], 1), "mean_2024": round(b["00"]["s0"] / b["00"]["w0"], 1),
                     "n_2022": a["00"]["n"], "n_2024": b["00"]["n"], "log_growth": r4(ny), "se": r4(nse), "mean": r4(ny), "sd": r4(nse)},
        "states": {k: {"mean_2022": round(a[k]["s0"] / a[k]["w0"], 1), "mean_2024": round(b[k]["s0"] / b[k]["w0"], 1), "n_2022": a[k]["n"], "n_2024": b[k]["n"],
                       "log_growth": r4(raw[k][0]), "se": r4(raw[k][1]), "weight": r4(p["post"][k]["weight"]),
                       "mean": r4(p["post"][k]["mean"]), "sd": r4(p["post"][k]["sd"])} for k in states},
    }
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("pooling", "national")}, indent=1))
    for k in ("42", "33", "06", "12", "48"):
        if k in out["states"]:
            print(k, out["states"][k])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch", "build"])
    {"fetch": cmd_fetch, "build": cmd_build}[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
