"""Part A proxy inputs per PA county (E-185; docs/ACCURACY-PARTA-REGISTRATION.md §2, §3.1, §3.2; D-319).

What:   Builds the county-level inputs the funnel (pipeline/parta/funnel.py) needs, from public-domain or cleared files
        only, and fits the proxy parameters on development counties only (amendment 2: Bedford 42009, Forest 42053,
        Montgomery 42091):
          step 1  municipal shares of detached homes (ACS 2020-2024 B25024, county subdivisions), municipal population
                  (B01003) and land area (2020 blocks) for HB 2185's tiers; Philadelphia and Pittsburgh for SB 1346.
          step 2  AHS 2015-2023 pooled HOA share by geography and year-built band (owner-occupied single-family
                  detached), with replicate-weight standard errors; county band weights from ACS B25127.
          step 3  room-rule ratios at the low and high settings, measured by count queries in development counties.
          step 7  the 1990 block-group sewer logit (STF3A H024 on density, pre-1940 share and the urbanized-area
                  share, H005), fitted on development counties' block groups, with its coefficient covariance and
                  the hide-one-county residual spread; applied to 2020 block groups (ACS 2020-2024 B25001, B25034,
                  B25024; 2020 block land area; 1990 urbanized areas by 2020 block internal points).
          step 8  housing share of 2020 blocks whose internal point lies in a farmland preservation easement.
        Test-county measured values are never read: the reader (pipeline/parta/reader.py) gates every parcel count.
Output: outputs/parta/proxy_inputs.json (git-ignored; municipal and block-group rows) and validation/parta/proxy_fit.json
        (committed: the fitted parameters, AHS shares, development-county ratios and county overlay shares). No lot or
        person record in either.
Usage:  uv run --frozen python -m pipeline.parta.proxies
"""

from __future__ import annotations

import csv
import glob
import json
import math
import zipfile
from collections import defaultdict
from pathlib import Path

from pipeline.parta import reader
from pipeline.parta.geom import PA_SOUTH_FTUS, PolygonIndex, read_shapefile_zip

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/raw"
OUT = ROOT / "outputs/parta/proxy_inputs.json"  # git-ignored: municipal and block-group rows
FIT = ROOT / "validation/parta/proxy_fit.json"    # committed: fitted parameters and county shares
BLOCKS = ROOT / "outputs/parta/blocks_pa.csv"
AHS_DIR = ROOT / "outputs/parta/ahs"
SQM_PER_SQMI = 2589988.110336
PHILADELPHIA_CITY, PITTSBURGH_CITY = "4210160000", "4200361000"
BANDS = ("pre1960", "1960_1979", "1980_1999", "2000_on")
AHS_YEARS = (2015, 2017, 2019, 2021, 2023)
AHS_MIN_N = 100  # registration §3.1: metro geography only where its pooled sample has at least 100 homes in the band
FAY = 4 / 160    # AHS replicate variance factor (Fay's method, 160 replicates)


# --------------------------------------------------------------------------- ACS table-based files


def acs(table: str, prefixes: tuple[str, ...], cells: list[str]) -> dict[str, dict[str, float]]:
    """Rows of one ACS 2020-2024 table-based file whose GEO_ID starts with a prefix; estimates of the cells asked."""
    path = RAW / "parta_acs_tables" / f"acsdt5y2024-{table}.dat"
    out = {}
    with path.open() as f:
        head = f.readline().rstrip("\n").split("|")
        ix = [head.index(f"{table.upper()}_E{c}") for c in cells]
        for line in f:
            if line.startswith(prefixes):
                p = line.rstrip("\n").split("|")
                out[p[0]] = {c: float(p[i]) if p[i] not in ("", "-666666666", "-999999999", "-222222222", "-888888888") else 0.0 for c, i in zip(cells, ix)}
    return out


def blocks():
    with BLOCKS.open() as f:
        for r in csv.DictReader(f):
            yield r


# --------------------------------------------------------------------------- step 1


def step1() -> dict:
    det = acs("b25024", ("0600000US42",), ["001", "002"])
    pop = acs("b01003", ("0600000US42",), ["001"])
    land = defaultdict(float)
    for b in blocks():
        land[b["cousub"]] += int(b["aland_m2"])
    by_county: dict[str, list] = defaultdict(list)
    for geo, v in det.items():
        cs = geo[-10:]
        sqmi = land.get(cs, 0.0) / SQM_PER_SQMI
        p = pop.get(geo, {}).get("001", 0.0)
        by_county[cs[:5]].append({"cousub": cs, "detached": v["002"], "population": p, "land_sqmi": round(sqmi, 4),
                                  "density": round(p / sqmi, 2) if sqmi > 0 else None})
    return {c: municipal_shares(ms) for c, ms in by_county.items()}


def municipal_shares(ms: list[dict]) -> dict:
    """Each municipality's share of the county's detached homes (registration §2 step 1 test (a): they sum to 1)."""
    tot = sum(m["detached"] for m in ms)
    for m in ms:
        m["share"] = m["detached"] / tot if tot > 0 else 0.0
    return {"municipalities": sorted(ms, key=lambda m: m["cousub"]), "detached_total": tot}


def reached(m: dict, bill: str) -> bool:
    """reached_m from the reach map (the law reach goldens, docs/ACCURACY-PARTA-REGISTRATION.md §2 step 1) and HB 2185's tiers (§ 602(d)(1), duplex):
    SB 1346 leaves out first- and second-class cities (D-093, D-204); HB 2186 and HB 2185 reach every class as the
    tool reads them (D-175, D-228); HB 2185 applies to duplexes in a municipality of at least 5,000 residents or more
    than 300 residents per square mile (municipal density stands in for the zoning-district density)."""
    if bill == "SB 1346":
        return m["cousub"] not in (PHILADELPHIA_CITY, PITTSBURGH_CITY)
    if bill == "HB 2185":
        return m["population"] >= 5000 or (m["density"] or 0) > 300
    return True


# --------------------------------------------------------------------------- step 2


def _band(yr: str) -> str | None:
    try:
        y = int(yr.strip("'"))
    except ValueError:
        return None
    if y <= 0:
        return None
    return "pre1960" if y < 1960 else "1960_1979" if y < 1980 else "1980_1999" if y < 2000 else "2000_on"


def ahs_shares() -> dict:
    """Pooled weighted HOA shares (HOA = 1) of owner-occupied single-family detached homes in the Middle Atlantic
    division, by geography (Philadelphia metro 37980; division metro; division not metro) and year-built band, with
    replicate standard errors. Individual records stay in the local unzipped files and are never written."""
    import polars as pl

    rep = [f"REPWEIGHT{i}" for i in range(1, 161)]
    acc: dict[tuple[str, str], dict] = defaultdict(lambda: {"n": 0, "w": 0.0, "wy": 0.0, "rw": [0.0] * 160, "rwy": [0.0] * 160})
    for y in AHS_YEARS:
        f = glob.glob(str(AHS_DIR / str(y) / "*.csv"))
        if not f:
            with zipfile.ZipFile(RAW / "parta_ahs_puf" / f"ahs{y}_national_flat_csv.zip") as z:
                z.extractall(AHS_DIR / str(y))
            f = glob.glob(str(AHS_DIR / str(y) / "*.csv"))
        df = (pl.scan_csv(f[0], infer_schema_length=0)
              .select(["DIVISION", "OMB13CBSA", "TENURE", "BLD", "HOA", "YRBUILT", "WEIGHT", *rep])
              .with_columns([pl.col(c).str.strip_chars("'") for c in ("DIVISION", "OMB13CBSA", "TENURE", "BLD", "HOA", "YRBUILT")])
              .filter((pl.col("DIVISION") == "2") & (pl.col("TENURE") == "1") & (pl.col("BLD") == "02") & pl.col("HOA").is_in(["1", "2"]))
              .collect())
        for row in df.iter_rows(named=True):
            band = _band(row["YRBUILT"])
            if band is None:
                continue
            hoa = 1.0 if row["HOA"] == "1" else 0.0
            cbsa = row["OMB13CBSA"]
            geos = ["div_metro" if cbsa != "99999" else "div_nonmetro"] + (["phl"] if cbsa == "37980" else [])
            w = float(row["WEIGHT"])
            rws = [float(row[r]) for r in rep]
            for g in geos:
                a = acc[(g, band)]
                a["n"] += 1
                a["w"] += w
                a["wy"] += w * hoa
                for i in range(160):
                    a["rw"][i] += rws[i]
                    a["rwy"][i] += rws[i] * hoa
    out = {}
    for (g, band), a in sorted(acc.items()):
        s = a["wy"] / a["w"]
        reps = [a["rwy"][i] / a["rw"][i] for i in range(160) if a["rw"][i] > 0]
        se = math.sqrt(FAY * sum((r - s) ** 2 for r in reps))
        out.setdefault(g, {})[band] = {"n": a["n"], "share": round(s, 6), "se": round(se, 6)}
    return out


def county_geography() -> dict[str, str]:
    """AHS geography per PA county from the 2013 delineation: Philadelphia metro, other metro, not metro."""
    out = {}
    with (RAW / "parta_cbsa_2013" / "cbsa-est2015-alldata.csv").open(encoding="latin-1") as f:
        for r in csv.DictReader(f):
            st = r["STCOU"]
            if st.startswith("42") and len(st) == 5 and r["LSAD"] == "County or equivalent":
                out[st] = r["CBSA"]
    metro = set()
    with (RAW / "parta_cbsa_2013" / "cbsa-est2015-alldata.csv").open(encoding="latin-1") as f:
        for r in csv.DictReader(f):
            if r["LSAD"] == "Metropolitan Statistical Area":
                metro.add(r["CBSA"])
    return {c: ("phl" if cb == "37980" else "div_metro" if cb in metro else "div_nonmetro") for c, cb in out.items()}


def band_weights() -> dict[str, dict[str, float]]:
    """w_c,y: each PA county's share of occupied one-unit homes by year-built band (ACS B25127; owner and renter)."""
    owner = {"2000_on": ["004", "011"], "1980_1999": ["018"], "1960_1979": ["025"], "pre1960": ["032", "039"]}
    cells = sorted({c for v in owner.values() for c in v} | {f"{int(c) + 43:03d}" for v in owner.values() for c in v})
    rows = acs("b25127", ("0500000US42",), cells)
    out = {}
    for geo, v in rows.items():
        b = {k: sum(v[c] + v[f"{int(c) + 43:03d}"] for c in cs) for k, cs in owner.items()}
        t = sum(b.values())
        out[geo[-5:]] = {k: x / t for k, x in b.items()} if t > 0 else {k: 0.25 for k in b}
    return out


# --------------------------------------------------------------------------- step 7


def _dbf(path: Path):
    import shapefile

    r = shapefile.Reader(dbf=path.open("rb"))
    names = [f[0].strip("\x00 ") for f in r.fields[1:]]
    for rec in r.iterRecords():
        yield dict(zip(names, rec))


def bg1990() -> list[dict]:
    """1990 block groups (summary level 150): sewered share, water share, housing density, pre-1940 share, urbanized."""
    out = []
    for disc in sorted((RAW / "parta_census_1990_stf3a").glob("CD90_3A_*")):
        geo = {r["LOGRECNU"]: r for r in _dbf(disc / "stf300pa.dbf") if r["SUMLEV"] == "150"}
        h27 = {r["LOGRECNU"]: r for r in _dbf(disc / "stf327pa.dbf") if r["SUMLEV"] == "150"}
        for r in _dbf(disc / "stf329pa.dbf"):
            if r["SUMLEV"] != "150" or r["LOGRECNU"] not in geo:
                continue
            g, h = geo[r["LOGRECNU"]], h27.get(r["LOGRECNU"])
            hu = float(h["H0010001"]) if h else 0.0
            sew = [float(r[f"H024000{i}"]) for i in (1, 2, 3)]
            wat = [float(r[f"H023000{i}"]) for i in (1, 2, 3, 4)]
            yb = [float(r[f"H025000{i}"]) for i in range(1, 9)]
            land_sqmi = float(g["AREALAND"]) / 1000 / 2.589988110336  # thousandths of a square kilometre
            if hu <= 0 or sum(sew) <= 0 or land_sqmi <= 0:
                continue
            out.append({"county": "42" + g["CNTY"], "hu": hu, "sewered": sew[0] / sum(sew), "public_water": wat[0] / sum(wat),
                        "ln_density": math.log(hu / land_sqmi), "pre1940": yb[7] / sum(yb) if sum(yb) else 0.0,
                        "ua": (float(h["H0050001"]) / hu) if h else 0.0})
    return out


def _x(r: dict) -> list[float]:
    return [1.0, r["ln_density"], r["pre1940"], 1.0 if r["ua"] >= 0.5 else 0.0]


def fit_logit(rows: list[dict], y: str = "sewered", iters: int = 50) -> tuple[list[float], list[list[float]]]:
    """Grouped binomial logit by IRLS, block groups weighted by housing units; returns coefficients and the
    covariance (inverse information, scaled by the Pearson dispersion since block-group shares are overdispersed)."""
    k = 4
    b = [0.0] * k
    # A term with no variation in the rows (the urbanized-area indicator when only rural counties remain) is not
    # identified: it is held at 0 and its variance at 0, and the fit says so (the caller records it).
    free = [i for i in range(k) if i == 0 or len({_x(r)[i] for r in rows}) > 1]
    for _ in range(iters):
        H = [[0.0] * k for _ in range(k)]
        g = [0.0] * k
        for r in rows:
            x = _x(r)
            eta = sum(bi * xi for bi, xi in zip(b, x))
            p = 1 / (1 + math.exp(-eta))
            w = r["hu"] * p * (1 - p)
            for i in range(k):
                g[i] += r["hu"] * (r[y] - p) * x[i]
                for j in range(k):
                    H[i][j] += w * x[i] * x[j]
        sub = solve([[H[i][j] for j in free] for i in free], [g[i] for i in free])
        step = [0.0] * k
        for i, si in zip(free, sub):
            step[i] = si
        b = [bi + si for bi, si in zip(b, step)]
        if max(abs(s) for s in step) < 1e-10:
            break
    inv = inverse([[H[i][j] for j in free] for i in free])
    cov = [[0.0] * k for _ in range(k)]
    for a, i in enumerate(free):
        for c, j in enumerate(free):
            cov[i][j] = inv[a][c]
    chi2 = sum(r["hu"] * (r[y] - (p := 1 / (1 + math.exp(-sum(bi * xi for bi, xi in zip(b, _x(r))))))) ** 2 / max(p * (1 - p), 1e-9) for r in rows)
    disp = max(1.0, chi2 / max(1, len(rows) - k))
    return b, [[c * disp for c in row] for row in cov]


def solve(A: list[list[float]], v: list[float]) -> list[float]:
    n = len(v)
    M = [row[:] + [v[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[p] = M[p], M[c]
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]
                M[r] = [a - f * bb for a, bb in zip(M[r], M[c])]
    return [M[i][n] / M[i][i] for i in range(n)]


def inverse(A: list[list[float]]) -> list[list[float]]:
    n = len(A)
    cols = [solve(A, [1.0 if i == j else 0.0 for i in range(n)]) for j in range(n)]
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def county_share(rows: list[dict], b: list[float]) -> float:
    num = sum(r["hu"] / (1 + math.exp(-sum(bi * xi for bi, xi in zip(b, _x(r))))) for r in rows)
    return num / sum(r["hu"] for r in rows)


def step7() -> dict:
    dev = set(reader.split()["development"])
    allbg = bg1990()
    rows = [r for r in allbg if r["county"] in dev]  # fitted on development counties only
    b, cov = fit_logit(rows)
    # Hide-one-county: refit without each development county and compare its fitted and observed sewered share
    # on the log-odds scale (the residual spread the registration draws from).
    resid = []
    for c in sorted(dev):
        bb, _ = fit_logit([r for r in rows if r["county"] != c])
        mine = [r for r in rows if r["county"] == c]
        obs = sum(r["hu"] * r["sewered"] for r in mine) / sum(r["hu"] for r in mine)
        fit_share = county_share(mine, bb)
        lo = lambda p: math.log(max(min(p, 1 - 1e-6), 1e-6) / (1 - max(min(p, 1 - 1e-6), 1e-6)))
        resid.append({"county": c, "observed": round(obs, 4), "fitted": round(fit_share, 4), "log_odds_error": round(lo(obs) - lo(fit_share), 4)})
    # 2020 block groups: housing density, pre-1940 share and detached homes (ACS 2020-2024), land from 2020 blocks,
    # 1990 urbanized area by the housing-weighted share of the block group's 2020 block points inside a 1990 polygon.
    hu = acs("b25001", ("1500000US42",), ["001"])
    yb = acs("b25034", ("1500000US42",), ["001", "011"])
    det = acs("b25024", ("1500000US42",), ["002"])
    ua = [rings for attrs, rings in read_shapefile_zip(RAW / "parta_census_1990_ua" / "ua99_d90_shp.zip", "ua99_d90")]
    idx = PolygonIndex(ua, 0.25)
    land, in_ua, hu_blk = defaultdict(float), defaultdict(float), defaultdict(float)
    for blk in blocks():
        bg = blk["bg"]
        land[bg] += int(blk["aland_m2"])
        h = int(blk["hu"])
        hu_blk[bg] += h
        if h and idx.contains(float(blk["lon"]), float(blk["lat"])):
            in_ua[bg] += h
    bgs = defaultdict(list)
    for geo, v in hu.items():
        bg = geo[-12:]
        sqmi = land.get(bg, 0.0) / SQM_PER_SQMI
        if v["001"] <= 0 or sqmi <= 0:
            continue
        y = yb.get(geo, {"001": 0.0, "011": 0.0})
        bgs[bg[:5]].append({"bg": bg, "lots": det.get(geo, {}).get("002", 0.0), "hu": v["001"], "ln_density": math.log(v["001"] / sqmi),
                            "pre1940": y["011"] / y["001"] if y["001"] else 0.0, "ua": in_ua[bg] / hu_blk[bg] if hu_blk[bg] else 0.0})
    water_b, _ = fit_logit(rows, "public_water")
    return {"fit": {"counties": sorted(dev), "block_groups": len(rows), "coefficients": [round(x, 6) for x in b],
                    "covariance": [[round(x, 8) for x in r] for r in cov], "terms": ["intercept", "ln housing density", "pre-1940 share", "1990 urbanized area"],
                    "hide_one_county": resid, "water_coefficients": [round(x, 6) for x in water_b]},
            "block_groups_2020": {c: [{k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()} for r in rs] for c, rs in sorted(bgs.items())}}


# --------------------------------------------------------------------------- step 8


def step8() -> dict:
    polys = [rings for attrs, rings in read_shapefile_zip(RAW / "parta_pa_farmland_easements" / "FarmEasements202610.zip", "FarmEasements202610")]
    idx = PolygonIndex(polys, 20000.0)  # feet
    tot, inside = defaultdict(int), defaultdict(int)
    for blk in blocks():
        h = int(blk["hu"])
        if not h:
            continue
        tot[blk["county"]] += h
        x, y = PA_SOUTH_FTUS.forward(float(blk["lon"]), float(blk["lat"]))
        if idx.contains(x, y):
            inside[blk["county"]] += h
    return {c: {"housing": tot[c], "housing_in_easement": inside[c], "share": round(inside[c] / tot[c], 6) if tot[c] else 0.0} for c in sorted(tot)}


# --------------------------------------------------------------------------- step 3 (development counties)


def step3() -> dict:
    out = {}
    for g in reader.split()["development"]:
        m = reader.read_measured(g)["counts"]
        known = m["lot_known"]["count"]
        shares = {k: m[f"lot_ge_{k}"]["count"] / known for k in ("low", "central", "high")}
        out[g] = {"room_share": {k: round(v, 6) for k, v in shares.items()}, "ratio_low": round(shares["low"] / shares["central"], 6),
                  "ratio_high": round(shares["high"] / shares["central"], 6), "rho_fit": 1.0,
                  "rho_fit_basis": "width and open area not measured (the layer has no frontage or footprint field): full fit equals the room rule, rho_fit = 1"}
    return out


def main() -> None:
    res = {"what": "Part A proxy inputs per PA county (next version; E-185, D-319)", "split": reader.split(),
           "step1": step1(), "step2": {"ahs": ahs_shares(), "geography": county_geography(), "band_weights": band_weights()},
           "step3": step3(), "step7": step7(), "step8": step8()}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res) + "\n")
    fit = {"what": "Part A proxy parameters and county shares (next version; E-185, D-319); built by pipeline/parta/proxies.py",
           "split": res["split"], "step2": res["step2"], "step3": res["step3"], "step7_fit": res["step7"]["fit"], "step8": res["step8"]}
    FIT.parent.mkdir(parents=True, exist_ok=True)
    FIT.write_text(json.dumps(fit, indent=1) + "\n")
    print(OUT.relative_to(ROOT), FIT.relative_to(ROOT))


if __name__ == "__main__":
    main()
