"""E-188 pools (docs/FREEZE-4-REGISTRATION.md section 2; validation/accuracy/e188_registration.json; D-326).

What:   For every origin and both scored windows (years 1 to 5, h = 5, k = 2.0; years 2 to 6, h = 6, k = 2.5), from rows
        whose outcome windows close by the origin only:
          C4  the state momentum g(j, o) = log((last1_j + 1) / (last3_j + 1)), state j's units_total summed over its
              counties in the row set at o (every year o-4..o present and a county type; inputs only);
          C5  beta(o, h) by least absolute deviations on the grid -1.000..0.000 (step 0.005, no intercept, ties to the
              smaller |beta|) over fit rows (c, o') with a normal, 1995 <= o' <= o - h; y = log((A_u14 + 1) / (F4_u14 + 1));
              refitted for each variant from its own F4 (no_C5: beta = 0);
          M   every county median of the champion and of each ablation (no_C3, no_C4, no_C5; no_C1 and no_C2 share the
              champion's medians);
          C2  the county residual pools P(t, b, o): r = e - s(j, o'), e = log((A + 1) / (M + 1)), s the median of e over
              the state's counties at o', rows 1994 <= o' <= o - h, by county type t and as-of size band b (D-207 edges);
              centred on the pool median; fewer than 200 rows: the type pool, then the all-county pool;
              the no_C2 ablation's type-only pools of e (freeze-3's structure, from the champion's own errors);
              the state shock pool: long-history state rows 1984 <= o' <= o - h built as E-137 builds state totals
              (BPS state annual files before 1990, county sums from 1990; sealed state-years dropped at parse), error
              E = log((A_j + 1) / (F_j + 1)), F_j the variant's point rule on state units_total without C5, centred.
        Washington, North Carolina, Michigan and Montana are left out of every row, fit, pool and signal; sealed
        county-years are dropped at load through pipeline/sealed.py and never read. Medians are the usual sample median
        (mean of the two middle values for an even count); the freeze-3 arm keeps production's own centring.
Modes:  confirmation  scored origins 1995-2004, pools from 1994 on (refused without validation/accuracy/e188_scoring_unlock.json,
                      pipeline/e188_unlock.py);
        development   scored origins 2005-2020 (years 2 to 6: 2005-2019), already seen and labelled so. No origin in
                      1995-2004 is computed: county rows, fits and pools use origins from 2005 on, the state shock pool
                      origins 1984-1994 and from 2005 on (the registered rule with the confirmation origins removed);
        production    the production pools for cli/run.ts --baseline-e188 (years 2 to 6, every observed origin, data
                      through 2025), validation/baseline_range_errors_e188.json; refused unless
                      validation/accuracy/e188_result.json records a PASS.
Inputs: data/asof/ca_adu_2017/permits_county_annual.parquet (1990-1999), data/processed/permits_county_annual.parquet
        (2000 on), data/processed/{acs5_housing,county_land_area}.parquet, validation/county_successors.json,
        data/raw_asof/e137/ (BPS state files st1980a-st1999a and county files co1990a-co1999a, copied without a fetch;
        SHA-256s in validation/accuracy/e188_inputs.json, checked before use).
Output: outputs/e188/<mode>/pools_<window>.json.gz (git-ignored), read by cli/baseline-backtest.ts --e188.
Amendment 2 (DRAFT, D-327 pending; docs/FREEZE-4-AMENDMENT-2-DIAGNOSIS.md): --alt selects one of the point-rule
        alternatives examined on development only (ALTS below); the default "registered" is the registered rule and
        writes exactly what it wrote before. Every alternative changes only the C4 k or the C5 coefficient.
D-327:  amendment 2 adds --state-regime last3_vs_normal (the C2 state shock drawn from shock-pool rows whose state was in
        the same as-of regime, state_regime below; off by default) and --c5-gap state_demeaned (the C5 pull applied to the
        county gap minus its state median; c5_within only; default raw). The confirmation build must use the adopted values.
D-328:  a confirmation build must use the adopted specification (pipeline/e188_unlock.py adopted_specification: --alt and
        --state-splice equal to what a decided amendment adopts, the registered rule until then). --state-splice ratio_1993
        (off by default) puts the state series before 1994 on one BPS universe (ratio_splice below).
Usage:  uv run --frozen python -m pipeline.e188_pools build --mode development|confirmation [--window h1_5|h2_6] [--alt NAME]
          [--state-splice registered|ratio_1993]
        uv run --frozen python -m pipeline.e188_pools production
        uv run --frozen python -m pipeline.e188_pools record-inputs --source ~/Projects/permit-d-longbt/data/raw_asof/e137
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import statistics
from pathlib import Path

import polars as pl

from pipeline import sealed
from pipeline.e188_unlock import C4_TROUGH_GUARDS, C5_GAPS, CONFIRMATION, STATE_REGIMES, STATE_SPLICES, adopted_specification, refuse_confirmation

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = sealed.PERMITS  # the county permit table, read only through sealed.read_county_permits
EARLY = ROOT / "data/asof/ca_adu_2017" / sealed.PERMITS.name  # the 1990s as-of county table (E-058), same guard
INPUTS = ROOT / "validation/accuracy/e188_inputs.json"
RESULT = ROOT / "validation/accuracy/e188_result.json"
OUT = ROOT / "outputs/e188"
FOUR = {"53", "37", "26", "30"}  # WA, NC, MI, MT: never in any E-188 row, fit, pool or signal
Y0, Y1 = 1990, 2025
WINDOWS = {"h1_5": {"bridge": 0, "h": 5, "k": 2.0}, "h2_6": {"bridge": 1, "h": 6, "k": 2.5}}
FLOOR = 200
GRID = [-i / 200 for i in range(0, 201)]  # 0.000, -0.005, ..., -1.000 (ties go to the first, the smaller |beta|)
POINT_VARIANTS = ("champion", "no_C3", "no_C4", "no_C5")
FIT_VARIANTS = ("champion", "no_C3", "no_C4")
STATE_VARIANTS = ("champion", "no_C3", "no_C4")  # no_C5's state rule is the champion's (C5 is county only)
SUBURBAN, URBAN = 75.0, 750.0  # model/src/eligibility.ts COUNTY_TYPE_THRESHOLDS
# Amendment 2 (DRAFT, D-327 pending): the point-rule alternatives examined on development. Each changes only C4's k or
# C5's coefficient, for the champion and for every ablation built from it. "registered" is the registration's rule.
ALTS = {
    "registered": "the registered rule: C3, then C4 (k = 2 / 2.5), then C5 with beta fitted on each variant's own F4",
    "c4_only": "C5 removed (beta = 0 for every variant): only one of C4 and C5 is applied, C4 (no fitted parameter)",
    "c5_only": "C4 removed (k = 0 for every variant and for the state shock pool's point rule): only C5 is applied",
    "c5_half": "beta as registered, then multiplied by 1/2: equal weight of no pull and the fitted pull (the C4 rule for k)",
    "c5_within": "beta fitted by the registered LAD on y and gap each minus its state-origin median over the fit rows "
                 "(reversion identified within state and origin; the common part is the C2 state shock's), applied to the raw gap",
    "c5_preC4": "beta fitted against the level before C4 (y = log((A + 1) / (F3 + 1))), then applied after C4",
}
HALF = 0.5  # c5_half: the equal-weight combination of the two limiting rules (no pull, fitted pull); fixed, not estimated
# D-327 (amendment 2): the regime-conditioned state shock. Regime of state j at origin o, from the state series observable
# at o only: "above" if log(last3_j / N_j) > 0, N_j the mean annual units over 1980..o-3 (the state files start in 1980),
# last3_j the mean over o-2..o; "normal" (at or below) otherwise; None if a last-3 year or every normal year is missing.
# The threshold 0 is the definition of the normal, not a chosen value.
REGIME_FIRST_YEAR = 1980
REGIME_FLOOR = 60  # fewer same-regime state rows than this: the full registered pool (about six rows per tail decile)
# D-327 (final pre-score change, chosen after the development readings): the C4 trough guard. k = 0 for state j at origin o
# when j is at or below normal (state_regime "normal": log(last3 / N) <= 0, as-of) and its momentum g(j, o) < 0; k as
# registered otherwise, and wherever the regime is undefined. The momentum term otherwise extrapolates decline at troughs.


def guarded_k(k: float, g: float, regime: str | None, guard: str) -> float:
    """C4's k for one state and origin under the trough guard ("off": k as registered)."""
    if guard == "below_normal_negative_g" and regime == "normal" and g < 0:
        return 0.0
    return k


def mode_origins(mode: str, window: str) -> dict:
    """Scored origins, the first county pool origin, the first fit origin and the state pool rule for a mode."""
    if mode == "confirmation":
        return {"scored": list(CONFIRMATION), "pool_first": 1994, "fit_first": 1995, "skip": set()}
    if mode == "development":
        last = 2020 if window == "h1_5" else 2019
        return {"scored": list(range(2005, last + 1)), "pool_first": 2005, "fit_first": 2005, "skip": set(CONFIRMATION)}
    raise SystemExit(f"unknown mode {mode}")


# ------------------------------------------------------------------------------------------------------- inputs


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def e137_log() -> list[dict]:
    """The copied E-137 raw files, each checked against its recorded SHA-256 (validation/accuracy/e188_inputs.json)."""
    rec = json.loads(INPUTS.read_text())
    out = []
    for f in rec["files"]:
        p = ROOT / f["path"]
        if not p.exists() or sha256(p) != f["sha256"]:
            raise SystemExit(f"{f['path']}: missing or not the recorded SHA-256 (validation/accuracy/e188_inputs.json)")
        out.append({"group": f["group"], "file": p.name})
    return out


def successors() -> dict[str, dict[str, float]]:
    states = json.loads((ROOT / "validation/county_successors.json").read_text()).get("states", {})
    out: dict[str, dict[str, float]] = {}
    for s in states.values():
        out.update(s.get("successors", {}))
    return out


SERIES = ("u14", "u5", "ut")


def apply_successors(rows: list[dict], succ: dict[str, dict[str, float]]) -> list[dict]:
    """cli/county-successors.ts applyCountySuccessors, applied to each series: an old code's rows are mapped to its
    current counties by share for years in which the current county has no row of its own (its own row wins)."""
    own = [r for r in rows if r["geoid"] not in succ]
    has = {(r["geoid"], r["year"]) for r in own}
    mapped: dict[tuple[str, int], dict] = {}
    for r in rows:
        if r["geoid"] not in succ:
            continue
        for g, w in succ[r["geoid"]].items():
            k = (g, r["year"])
            if k in has:
                continue
            prev = mapped.get(k)
            new = {"geoid": g, "year": r["year"], "state": g[:2]}
            for s in SERIES:
                u = r[s]
                p = prev[s] if prev else None
                new[s] = (p if u is None else (p or 0.0) + u * w)
            mapped[k] = new
    return own + list(mapped.values())


def county_panel(include_four: bool = False) -> dict[str, dict[int, tuple[float, float, float]]]:
    """{geoid: {year: (u14, u5, units_total)}} for 1990-2025 (a county-year is present only with every series); sealed
    county-years dropped at load; successors mapped as production does; the four states left out (include_four:
    production normals only, never a row, fit, pool or signal, and never printed)."""
    cols = ["year", "state_fips", "geoid", "units_1", "units_2", "units_34", "units_5p", "units_total"]
    main = sealed.read_county_permits(PROCESSED, cols).with_columns(pl.col("year").cast(pl.Int64))
    early = sealed.read_county_permits(EARLY, cols).with_columns(pl.col("year").cast(pl.Int64)).filter(pl.col("year") < main["year"].min())
    df = sealed.drop_sealed(pl.concat([early, main]))
    sealed.assert_no_sealed(df, "E-188 county panel")
    df = df.with_columns(u14=(pl.col("units_1") + pl.col("units_2") + pl.col("units_34")).cast(pl.Float64),
                         u5=pl.col("units_5p").cast(pl.Float64), ut=pl.col("units_total").cast(pl.Float64))
    rows = [{"geoid": g, "year": int(y), "state": st, "u14": x, "u5": z, "ut": t}
            for g, y, st, x, z, t in df.select("geoid", "year", "state_fips", "u14", "u5", "ut").iter_rows()]
    out: dict[str, dict[int, tuple[float, float, float]]] = {}
    for r in apply_successors(rows, successors()):
        if (not include_four and r["state"] in FOUR) or not (Y0 <= r["year"] <= Y1) or any(r[k] is None for k in SERIES):
            continue
        out.setdefault(r["geoid"], {})[r["year"]] = (float(r["u14"]), float(r["u5"]), float(r["ut"]))
    return out


def county_types(geoids) -> dict[str, str]:
    """County type by homes per square mile of land (model/src/eligibility.ts countyTypeLookup); a county without an
    ACS row has no type (the registration's untyped rows) and is not an E-188 row."""
    acs = {g: h for g, h in pl.read_parquet(ROOT / "data/processed/acs5_housing.parquet", columns=["geoid", "housing_units"]).iter_rows()}
    land = {g: a for g, a in pl.read_parquet(ROOT / "data/processed/county_land_area.parquet", columns=["geoid", "land_sqmi"]).iter_rows()}
    out = {}
    for g in geoids:
        if g not in acs:
            continue
        hu, la = acs[g] or 0.0, land.get(g) or 0.0
        d = hu / la if la > 0 else 0.0
        out[g] = "urban" if d >= URBAN else "suburban" if d >= SUBURBAN else "rural"
    return out


SPLICE_YEAR = 1993  # ratio_1993: the last year of the BPS universe of about 17,000 places (about 19,000 from 1994)


def ratio_splice(ser: dict[str, dict[int, float]], state_file: dict[int, dict[str, float]]) -> tuple[dict[str, dict[int, float]], list[str]]:
    """The ratio_1993 state series (docs/FREEZE-4-AMENDMENT-2-DIAGNOSIS.md section 9; D-328, off by default): for every
    year up to 1993 the BPS state annual file (one universe throughout) times the state's ratio of the county-file sum to
    the state file in 1993; the county-file sums from 1994 on, as registered. A state without both 1993 values (a sealed
    state-year, a missing file) keeps the registered series; those states are returned beside."""
    out, kept = {}, []
    for st, v in ser.items():
        sf93 = state_file.get(SPLICE_YEAR, {}).get(st)
        co93 = v.get(SPLICE_YEAR)
        if not sf93 or co93 is None:
            out[st] = dict(v)
            kept.append(st)
            continue
        r = co93 / sf93
        out[st] = {y: (state_file[y][st] * r if y <= SPLICE_YEAR and st in state_file.get(y, {}) else u) for y, u in v.items()
                   if y > SPLICE_YEAR or st in state_file.get(y, {})}
    return out, sorted(kept)


def state_series(splice: str = "registered", include_four: bool = False) -> dict[str, dict[int, float]]:
    """Unsealed annual state units_total as E-137 builds them (pipeline/e137_longbt.annual_state_series): the state annual
    file before 1990, sums of the BPS county files from 1990; the four states left out. splice "ratio_1993" (off by
    default): ratio_splice above. include_four: production only, for the four states' own regime at the production origin
    (an input, never a pool row, fit or outcome)."""
    from pipeline import e137_longbt as e137
    if splice not in STATE_SPLICES:
        raise SystemExit(f"unknown --state-splice {splice}")
    log = e137_log()
    ser = e137.annual_state_series(log)
    if splice == "ratio_1993":
        files = e137.state_annual_files(log)
        ser, _kept = ratio_splice(ser, {y: d for y, d in files.items() if y <= SPLICE_YEAR})
    return {s: v for s, v in ser.items() if include_four or s not in FOUR}


# ------------------------------------------------------------------------------------------------------- rules


def c3(l1: float, l3: float, a5: float) -> float:
    """C3: log1p(F3) = (1/3)[log1p(5 last1) + log1p(5 last3) + log1p(5 avg5)]."""
    return math.expm1((math.log1p(5 * l1) + math.log1p(5 * l3) + math.log1p(5 * a5)) / 3)


def level(variant: str, l1: float, l3: float, a5: float) -> float:
    return 5 * l3 if variant == "no_C3" else c3(l1, l3, a5)


def shift(f: float, k: float, g: float) -> float:
    """C4 (and C5 with beta x gap in place of k g): max(0, (F + 1) exp(x) - 1)."""
    return max(0.0, (f + 1) * math.exp(k * g) - 1)


def lad_loss(gap: list[float], y: list[float], b: float) -> float:
    return math.fsum(abs(yi - b * xi) for xi, yi in zip(gap, y))


def lad_beta(gap: list[float], y: list[float]) -> float:
    """Least absolute deviations, no intercept, on GRID (0.000 to -1.000, step 0.005); ties go to the smaller |beta|.
    The loss is convex in beta, so the grid minimum lies next to the continuous minimiser (the |gap|-weighted median of
    y / gap, clamped to [-1, 0]); the loss is then evaluated on the grid points around it and, among equal losses, the
    one nearest 0 is taken."""
    pts = [(yi / xi, abs(xi)) for xi, yi in zip(gap, y) if xi != 0]
    if not gap:
        return 0.0
    if not pts:
        return 0.0  # every gap 0: the loss is the same for every beta, so the smallest |beta|
    pts.sort()
    half, acc, star = sum(w for _, w in pts) / 2, 0.0, pts[-1][0]
    for r, w in pts:
        acc += w
        if acc >= half:
            star = r
            break
    star = min(0.0, max(-1.0, star))
    i0 = max(0, min(200, int(math.floor(-star * 200))))
    cand = sorted({max(0, i0 - 1), i0, min(200, i0 + 1), min(200, i0 + 2)})
    losses = {i: lad_loss(gap, y, GRID[i]) for i in cand}
    lo = min(losses.values())
    tol = 1e-9 * max(1.0, abs(lo))
    best = min(i for i, x in losses.items() if x <= lo + tol)
    while best > 0 and lad_loss(gap, y, GRID[best - 1]) <= lo + tol:  # a flat stretch toward 0
        best -= 1
    return GRID[best]


def med(x: list[float]) -> float:
    return float(statistics.median(x))


def band(t5: float) -> int:
    return 1 if t5 < 20 else 2 if t5 <= 100 else 3 if t5 <= 1000 else 4


def centred(vals: list[float]) -> list[float]:
    m = med(vals)
    return sorted(round(v - m, 6) for v in vals)


# ------------------------------------------------------------------------------------------------------- build


class Builder:
    """Rows of one window: features at an origin (inputs only), the outcome where the window is observed, and F4 per
    variant. Callers check the refusing reader before asking for any origin."""

    def __init__(self, window: str, panel: dict, types: dict[str, str], alt: str = "registered", c5_gap: str = "raw",
                 guard: str = "off", sser: dict | None = None):
        if alt not in ALTS:
            raise SystemExit(f"unknown --alt {alt}")
        if c5_gap not in C5_GAPS or (c5_gap != "raw" and alt != "c5_within"):
            raise SystemExit(f"--c5-gap {c5_gap}: allowed only with --alt c5_within (amendment 2, D-327)")
        self.c5_gap = c5_gap
        self.gap_offset: dict[int, dict[str, float]] = {}
        if guard not in C4_TROUGH_GUARDS or (guard != "off" and sser is None):
            raise SystemExit(f"--c4-trough-guard {guard}: unknown, or no state series for the regime")
        self.guard, self.sser = guard, sser or {}
        self.k_state: dict[int, dict[str, float]] = {}  # C4's k per state and origin (the guard applied)
        self.w = {**WINDOWS[window], **({"k": 0.0} if alt == "c5_only" else {})}
        self.alt = alt
        self.panel, self.types = panel, types
        self.cache: dict[int, list[dict]] = {}

    def features(self, o: int) -> list[dict]:
        if o in self.cache:
            return self.cache[o]
        k, b = self.w["k"], self.w["bridge"]
        rows = []
        for gid in sorted(self.panel):
            ser = self.panel[gid]
            if gid not in self.types or any(y not in ser for y in range(o - 4, o + 1)):
                continue
            lv = {}
            for j, sname in enumerate(SERIES):
                x = [ser[y][j] for y in range(o - 4, o + 1)]
                lv[sname] = (x[-1], sum(x[-3:]) / 3, sum(x) / 5)
            hist = [ser[y][0] for y in range(Y0, o - 2) if y in ser]  # u14, 1990..o-3
            normal = sum(hist) / len(hist) if len(hist) >= 3 else None
            fy = range(o + 1 + b, o + 6 + b)
            out = all(y in ser for y in fy)
            rows.append({"g": gid, "s": gid[:2], "t": self.types[gid], "t5": sum(ser[y][2] for y in range(o - 4, o + 1)), "lv": lv, "normal": normal,
                         "A": sum(ser[y][2] for y in fy) if out else None, "A14": sum(ser[y][0] for y in fy) if out else None})
        g: dict[str, float] = {}
        for st in sorted({r["s"] for r in rows}):
            rs = [r for r in rows if r["s"] == st]
            g[st] = math.log((sum(r["lv"]["ut"][0] for r in rs) + 1) / (sum(r["lv"]["ut"][1] for r in rs) + 1))
        ks = {st: guarded_k(k, gv, state_regime(self.sser[st], o) if st in self.sser else None, self.guard) for st, gv in g.items()}
        self.k_state[o] = ks
        for r in rows:
            r["band"] = band(r["t5"])
            r["gs"] = g[r["s"]]
            r["k"] = ks[r["s"]]
            r["gap"] = 0.0 if r["normal"] is None else math.log1p(r["lv"]["u14"][1]) - math.log1p(r["normal"])
        # D-327 c5_gap "state_demeaned": the pull is applied to the county's gap minus the median gap of its state's counties
        # with a normal at o (inputs only), so the state-common gap gets no coefficient; the fit is unchanged (within the
        # state and origin a constant offset cancels). "raw": the gap itself (offset 0).
        off: dict[str, float] = {}
        if self.c5_gap == "state_demeaned":
            for st in sorted({r["s"] for r in rows}):
                gs = [r["gap"] for r in rows if r["s"] == st and r["normal"] is not None]
                off[st] = med(gs) if gs else 0.0
        self.gap_offset[o] = off
        for r in rows:
            r["gapA"] = r["gap"] - off.get(r["s"], 0.0) if r["normal"] is not None else 0.0
            r["F4"] = {v: {sname: shift(level(v, *r["lv"][sname]), 0.0 if v == "no_C4" else r["k"], r["gs"]) for sname in ("u14", "u5")} for v in FIT_VARIANTS}
        self.cache[o] = rows
        return rows

    @staticmethod
    def median_of(r: dict, v: str, beta: dict[str, float]) -> float:
        base = "champion" if v == "no_C5" else v
        bb = 0.0 if v == "no_C5" else beta[base]
        return shift(r["F4"][base]["u14"], bb, r["gapA"]) + r["F4"][base]["u5"]

    def fit(self, origins: list[int], v: str) -> tuple[float, int]:
        """beta for variant v (registration C5), with amendment 2's alternative applied (default: as registered)."""
        if self.alt == "c4_only":
            return 0.0, 0
        gap, y, key = [], [], []
        for x in origins:
            for r in self.features(x):
                if r["A"] is None or r["normal"] is None:
                    continue
                gap.append(r["gap"])
                base = level(v, *r["lv"]["u14"]) if self.alt == "c5_preC4" else r["F4"][v]["u14"]
                y.append(math.log((r["A14"] + 1) / (base + 1)))
                key.append((x, r["s"]))
        if self.alt == "c5_within":
            gap, y = within(gap, key), within(y, key)
        b = lad_beta(gap, y)
        return (b * HALF if self.alt == "c5_half" else b), len(gap)


def within(vals: list[float], key: list[tuple[int, str]]) -> list[float]:
    """Each value minus the median of its (origin, state) group (amendment 2 alternative c5_within)."""
    grp: dict[tuple[int, str], list[float]] = {}
    for x, kk in zip(vals, key):
        grp.setdefault(kk, []).append(x)
    m = {kk: med(v) for kk, v in grp.items()}
    return [x - m[kk] for x, kk in zip(vals, key)]


def state_regime(ser: dict[int, float], o: int) -> str | None:
    """D-327: "above" if the state's mean annual units over o-2..o exceed its mean over 1980..o-3 (log ratio above 0),
    "normal" otherwise; None if a year of o-2..o or every year of 1980..o-3 is missing. Reads years up to o only."""
    if any(y not in ser for y in range(o - 2, o + 1)):
        return None
    hist = [ser[y] for y in range(REGIME_FIRST_YEAR, o - 2) if y in ser]
    if not hist:
        return None
    l3, n = sum(ser[y] for y in range(o - 2, o + 1)) / 3, sum(hist) / len(hist)
    if l3 <= 0 or n <= 0:
        return "above" if l3 > n else "normal"
    return "above" if math.log(l3 / n) > 0 else "normal"


def regime_pools(srows: list[tuple], o: int, h: int, states, sser: dict[str, dict[int, float]]) -> dict:
    """D-327: per regime, the centred state shock pool of the rows (j, o') with o' <= o - h whose state was in that regime at
    o' (each regime pool centred on its own median, as the registered pool is); each scored state's pick: its own regime
    at o if that pool has at least REGIME_FLOOR rows, else "all" (the full registered pool)."""
    sel = [(x, st, E) for (x, st, E) in srows if x <= o - h]
    out: dict = {"pools": {}, "rows": {}, "regime_at_origin": {}, "pick": {}}
    for reg in ("above", "normal"):
        rr = [E for (x, st, E) in sel if state_regime(sser[st], x) == reg]
        out["rows"][reg] = len(rr)
        if len(rr) >= REGIME_FLOOR:
            out["pools"][reg] = {v: centred([E[v] for E in rr]) for v in STATE_VARIANTS}
            out["pools"][reg]["no_C5"] = out["pools"][reg]["champion"]
    for st in sorted(states):
        reg = state_regime(sser[st], o) if st in sser else None
        out["regime_at_origin"][st] = reg
        out["pick"][st] = reg if reg in out["pools"] else "all"
    return out


def state_rows(sser: dict[str, dict[int, float]], window: str, origins, alt: str = "registered", guard: str = "off") -> list[tuple[int, str, dict[str, float]]]:
    """Long-history state rows (j, o'): E = log((A_j + 1) / (F_j + 1)) per state variant, F_j the variant's point rule on
    state units_total without C5 (C3 or 5 last3, then C4 with the state's own g; alternative c5_only: k = 0)."""
    w = {**WINDOWS[window], **({"k": 0.0} if alt == "c5_only" else {})}
    out = []
    for st, ser in sorted(sser.items()):
        for o in origins:
            if any(y not in ser for y in range(o - 4, o + 6 + w["bridge"])):
                continue
            x = [ser[y] for y in range(o - 4, o + 1)]
            A = sum(ser[y] for y in range(o + 1 + w["bridge"], o + 6 + w["bridge"]))
            l3 = sum(x[-3:]) / 3
            g = math.log((x[-1] + 1) / (l3 + 1))
            kk = guarded_k(w["k"], g, state_regime(ser, o), guard)  # D-327 trough guard, the state's own regime at o
            E = {v: math.log((A + 1) / (shift(level(v, x[-1], l3, sum(x) / 5), 0.0 if v == "no_C4" else kk, g) + 1)) for v in STATE_VARIANTS}
            out.append((o, st, E))
    return out


def county_pools(resid: list[dict]) -> dict:
    """C2 county pools from residual rows {r, t, b}: by type and band, fewer than 200 rows -> the type pool -> all."""
    store, resolve, n = {}, {}, {}

    def put(key: str, vals: list[float]) -> str:
        if key not in store:
            store[key], n[key] = centred(vals), len(vals)
        return key
    for tt in ("rural", "suburban", "urban"):
        typ = [x["r"] for x in resid if x["t"] == tt]
        for bb in (1, 2, 3, 4):
            sel = [x["r"] for x in resid if x["t"] == tt and x["b"] == bb]
            if len(sel) >= FLOOR:
                resolve[f"{tt}|{bb}"] = put(f"{tt}|{bb}", sel)
            elif len(typ) >= FLOOR:
                resolve[f"{tt}|{bb}"] = put(f"{tt}|all", typ)
            else:
                resolve[f"{tt}|{bb}"] = put("all", [x["r"] for x in resid])
    return {"resolve": resolve, "n": n, "pools": store, "fallbacks": {k: v for k, v in resolve.items() if v != k}}


def residual_rows(rows: list[dict], medians: list[float]) -> tuple[list[dict], list[float]]:
    """e = log((A + 1) / (M + 1)) and r = e - s(j, o') over the rows with an outcome; returns residual rows and e."""
    have = [(r, m) for r, m in zip(rows, medians) if r["A"] is not None]
    e = [math.log((r["A"] + 1) / (m + 1)) for r, m in have]
    by_s: dict[str, list[float]] = {}
    for (r, _m), x in zip(have, e):
        by_s.setdefault(r["s"], []).append(x)
    s_med = {st: med(v) for st, v in by_s.items()}
    return [{"r": x - s_med[r["s"]], "t": r["t"], "b": r["band"], "e": x} for (r, _m), x in zip(have, e)], e


def build_window(mode: str, window: str, panel: dict, types: dict[str, str], sser: dict, alt: str = "registered",
                 regime: str = "off", c5_gap: str = "raw", guard: str = "off") -> dict:
    if regime not in STATE_REGIMES:
        raise SystemExit(f"unknown --state-regime {regime}")
    mo = mode_origins(mode, window)
    B = Builder(window, panel, types, alt, c5_gap, guard, sser)
    w = B.w
    h, k = w["h"], w["k"]
    scored = mo["scored"]

    def allowed(o: int) -> bool:
        return o not in mo["skip"]
    pool_os = [o for o in range(mo["pool_first"], max(scored) - h + 1) if allowed(o)]
    needed = sorted(set(pool_os) | set(scored))
    if mode == "development":
        assert not set(needed) & set(CONFIRMATION), "development reads no confirmation origin"
    else:
        refuse_confirmation(needed, f"pipeline/e188_pools.py ({mode}, {window})")
    beta: dict[int, dict[str, dict]] = {}
    meds: dict[int, dict[str, list[float]]] = {}
    for o in needed:
        rows = B.features(o)
        fit_os = [x for x in range(mo["fit_first"], o - h + 1) if allowed(x)]
        beta[o] = {}
        for v in FIT_VARIANTS:
            val, n = B.fit(fit_os, v)
            beta[o][v] = {"value": val, "fit_rows": n, "fit_origins": [fit_os[0], fit_os[-1]] if fit_os else []}
        bv = {v: beta[o][v]["value"] for v in FIT_VARIANTS}
        meds[o] = {v: [B.median_of(r, v, bv) for r in rows] for v in POINT_VARIANTS}
    resid = {x: {v: residual_rows(B.features(x), meds[x][v]) for v in POINT_VARIANTS} for x in pool_os}
    srows = state_rows(sser, window, [o for o in range(1984, max(scored) - h + 1) if allowed(o)], alt, guard)

    out_origins = {}
    for o in scored:
        rows = B.features(o)
        po = [x for x in pool_os if x <= o - h]
        entry: dict = {"g": {st: rows_g for st, rows_g in sorted({r["s"]: r["gs"] for r in rows}.items())}, "beta": beta[o],
                       **({"gap_offset": B.gap_offset[o]} if c5_gap != "raw" else {}),
                       **({"state_regime_at_origin": {st: state_regime(sser[st], o) if st in sser else None for st in sorted({r["s"] for r in rows})}}
                          if regime != "off" else {}),
                       "rows": [[r["g"], r["s"], r["t"], r["band"], r["t5"], *[meds[o][v][i] for v in POINT_VARIANTS], r["normal"]] for i, r in enumerate(rows)],
                       "kg_over_log2_share": (sum(abs(r["k"] * r["gs"]) > math.log(2) for r in rows) / len(rows)) if rows else None,
                       **({"k_state": B.k_state[o]} if guard != "off" else {})}
        if po:
            pools: dict = {"pool_origins": po, "county": {}, "type_e": {}, "state": {}}
            for v in POINT_VARIANTS:
                pools["county"][v] = county_pools([x for o2 in po for x in resid[o2][v][0]])
            ch = [x for o2 in po for x in resid[o2]["champion"][0]]
            for tt in ("rural", "suburban", "urban"):
                vals = [x["e"] for x in ch if x["t"] == tt]
                if vals:
                    pools["type_e"][tt] = centred(vals)
            sel = [E for (x, _st, E) in srows if x <= o - h]
            for v in STATE_VARIANTS:
                pools["state"][v] = centred([E[v] for E in sel])
            pools["state"]["no_C5"] = pools["state"]["champion"]
            pools["state_rows"] = len(sel)
            pools["state_pool_origins"] = sorted({x for (x, _st, _E) in srows if x <= o - h})
            if regime != "off":  # D-327: the regime-conditioned state shock; "state" stays the full registered pool
                rp = regime_pools(srows, o, h, {r["s"] for r in rows}, sser)
                pools["state_regime"], pools["state_pick"] = rp["pools"], rp["pick"]
                pools["state_regime_rows"], pools["state_regime_at_origin"] = rp["rows"], rp["regime_at_origin"]
            entry["pools"] = pools
        out_origins[str(o)] = entry
    return {"experiment": "E-188", "decision": "D-326", "mode": mode, "window": window, "h": h, "k": k, "bridge_years": w["bridge"],
            "label": "development (seen)" if mode == "development" else mode,
            "row_columns": ["geoid", "state", "type", "band", "t5", *[f"M_{v}" for v in POINT_VARIANTS], "normal_u14"],
            "pool_first_origin": mo["pool_first"], "fit_first_origin": mo["fit_first"], "excluded_origins": sorted(mo["skip"]),
            "excluded_states": sorted(FOUR), "floor": FLOOR, **({} if alt == "registered" else {"amendment_2_alternative": alt, "amendment_2_rule": ALTS[alt]}),
            **({} if regime == "off" else {"state_regime": regime, "state_regime_floor": REGIME_FLOOR}), **({} if c5_gap == "raw" else {"c5_gap": c5_gap}),
            **({} if guard == "off" else {"c4_trough_guard": guard}),
            "origins": out_origins}


def out_dir(mode: str, alt: str = "registered", name: str | None = None) -> Path:
    """outputs/e188/<mode>/ for the registered rule and for every confirmation build (whose rule is the adopted one, D-328);
    outputs/e188/<mode>_amend2/<name or alt>/ for an amendment 2 specification on development."""
    if mode == "confirmation" or (alt == "registered" and name is None):
        return OUT / mode
    return OUT / f"{mode}_amend2" / (name or alt)


def cmd_build(mode: str, windows: list[str], alt: str = "registered", splice: str = "registered", regime: str = "off",
              c5_gap: str = "raw", name: str | None = None, guard: str = "off") -> None:
    if mode == "confirmation":
        refuse_confirmation(CONFIRMATION, "pipeline/e188_pools.py build --mode confirmation")
        spec = adopted_specification(ROOT)  # D-328: the confirmation pools are the adopted specification's, nothing else
        if (alt, splice, regime, c5_gap, guard) != (spec["specification_id"], spec["state_splice"], spec["state_regime"], spec["c5_gap"], spec["c4_trough_guard"]):
            raise SystemExit(f"pipeline/e188_pools.py build --mode confirmation: --alt {alt} --state-splice {splice} --state-regime {regime} "
                             f"--c5-gap {c5_gap} --c4-trough-guard {guard} is not the adopted specification ({spec['specification_id']}, state series "
                             f"{spec['state_splice']}, state regime {spec['state_regime']}, C5 gap {spec['c5_gap']}, C4 guard {spec['c4_trough_guard']}; "
                             "pipeline/e188_unlock.py)")
        name = None
    if c5_gap != "raw" and alt != "c5_within":
        raise SystemExit(f"--c5-gap {c5_gap}: allowed only with --alt c5_within (amendment 2, D-327)")
    panel = county_panel()
    types = county_types(panel)
    sser = state_series(splice)
    d = out_dir(mode, alt, name)
    d.mkdir(parents=True, exist_ok=True)
    for wdw in windows:
        doc = build_window(mode, wdw, panel, types, sser, alt, regime, c5_gap, guard)
        if splice != "registered":
            doc["state_splice"] = splice
        doc["inputs"] = {"early_permits": {"file": str(EARLY.relative_to(ROOT)), "sha256": sha256(EARLY)},
                         "permits": {"file": str(PROCESSED.relative_to(ROOT)), "sha256": sha256(PROCESSED)},
                         "e137_raw": str(INPUTS.relative_to(ROOT)), "sealed": "dropped at load (pipeline/sealed.py), never read"}
        p = d / f"pools_{wdw}.json.gz"
        p.write_bytes(gzip.compress((json.dumps(doc) + "\n").encode(), compresslevel=6, mtime=0))
        print(f"wrote {p.relative_to(ROOT)} ({len(doc['origins'])} origins)")


PRODUCTION_FILE = ROOT / "validation/baseline_range_errors_e188.json"
PRODUCTION_ORIGIN = 2025  # data through 2025; production reports years 2 to 6 (2027-2031, one bridge year)


def production_doc(panel: dict, types: dict[str, str], sser: dict, panel_all: dict, alt: str = "registered", regime: str = "off",
                   c5_gap: str = "raw", guard: str = "off", sser_all: dict | None = None) -> dict:
    """The production pools: years 2 to 6 (k = 2.5), county residual pools and the state shock pool from every observed
    origin (1994 <= o' <= 2025 - 6), beta fitted on 1995 <= o' <= 2019, and each county's normal u14 at 2025."""
    window = "h2_6"
    B = Builder(window, panel, types, alt, c5_gap, guard, sser)
    w = B.w
    h = w["h"]
    sser_all = sser_all or sser
    pool_os = list(range(1994, PRODUCTION_ORIGIN - h + 1))
    beta = {o: B.fit(list(range(1995, o - h + 1)), "champion")[0] for o in [*pool_os, PRODUCTION_ORIGIN]}
    resid = [x for o in pool_os for x in residual_rows(B.features(o), [B.median_of(r, "champion", {"champion": beta[o]}) for r in B.features(o)])[0]]
    srows = state_rows(sser, window, range(1984, PRODUCTION_ORIGIN - h + 1), alt, guard)
    cp = county_pools(resid)
    reg = {}
    # D-327: every state's regime at the production origin, the four left-out states included (sser_all): their own state
    # series is an input here, never a pool row, so they draw from their regime's pool and get the trough guard as any state.
    at = {st: state_regime(v, PRODUCTION_ORIGIN) for st, v in sorted(sser_all.items())}
    if regime != "off":  # per regime pools and each state's pick at the production origin (states not listed: full pool)
        rp = regime_pools(srows, PRODUCTION_ORIGIN, h, sorted(sser_all), sser_all)
        reg = {"state_regime": regime, "state_pool_regime": {k: v["champion"] for k, v in rp["pools"].items()}, "state_pick": rp["pick"],
               "state_regime_rows": rp["rows"]}
    if guard != "off":
        reg |= {"c4_trough_guard": guard, "state_regime_at_origin": at}
    normal = {}
    for gid, ser in sorted(panel_all.items()):
        hist = [ser[y][0] for y in range(Y0, PRODUCTION_ORIGIN - 2) if y in ser]
        normal[gid] = round(sum(hist) / len(hist), 6) if len(hist) >= 3 else None
    return {"experiment": "E-188", "decision": "D-326", "kind": "production pools (two-level form, C2 with C1)", "window": window,
            "k": w["k"], "beta": beta[PRODUCTION_ORIGIN], "last_data_year": PRODUCTION_ORIGIN, "pool_origins": pool_os,
            "county_pools": {"resolve": cp["resolve"], "pools": cp["pools"]}, "state_pool": centred([E["champion"] for (_o, _s, E) in srows]),
            "normal_u14": normal, "sealed_excluded": {"rule": "pipeline/sealed.py at load"}, "excluded_states_from_pools": sorted(FOUR),
            **({} if alt == "registered" else {"amendment_2_alternative": alt}), **reg, **({} if c5_gap == "raw" else {"c5_gap": c5_gap})}


def cmd_production() -> None:
    """Production pools for cli/run.ts --baseline-e188, only after a PASS (registration section 5.5), with the adopted
    specification (pipeline/e188_unlock.py adopted_specification; D-327)."""
    if not RESULT.exists() or json.loads(RESULT.read_text()).get("verdict") != "PASS":
        raise SystemExit("pipeline/e188_pools.py production: refused; validation/accuracy/e188_result.json does not record a PASS (production stays at freeze-3)")
    refuse_confirmation(CONFIRMATION, "pipeline/e188_pools.py production")
    spec = adopted_specification(ROOT)
    panel = county_panel()
    doc = production_doc(panel, county_types(panel), state_series(spec["state_splice"]), county_panel(include_four=True), spec["specification_id"],
                         spec["state_regime"], spec["c5_gap"], spec["c4_trough_guard"], state_series(spec["state_splice"], include_four=True))
    # D-327: the production C5 gap offset uses typed counties only, as the pools build does (cli/run.ts reads this list)
    doc["typed_counties"] = sorted(county_types(county_panel(include_four=True)))
    doc["specification"] = spec
    PRODUCTION_FILE.write_text(json.dumps(doc) + "\n")
    print(f"wrote {PRODUCTION_FILE.relative_to(ROOT)}")


def cmd_record_inputs(source: Path) -> None:
    """Record the E-137 raw files copied (no fetch) from another checkout's data/raw_asof/e137 into this one: where they
    came from, the source fetch log's URL, access date and posting time, bytes, SHA-256 (checked equal to the fetch
    log's), and the schema (header fields and the field count of data rows; no permit value is read or kept)."""
    log = {r["file"]: r for r in json.loads((source / "fetch_log.json").read_text())}
    want = [f"st{y}a.txt" for y in range(1980, 2000)] + [f"co{y}a.txt" for y in range(1990, 2000)]
    files = []
    for name in want:
        p = ROOT / "data/raw_asof/e137" / name
        rec = log[name]
        h = sha256(p)
        if h != rec["sha256"] or h != sha256(source / name):
            raise SystemExit(f"{name}: SHA-256 differs from the source fetch log or the source file")
        lines = p.read_text(encoding="latin-1").splitlines()
        head = [x.strip() for x in lines[1].split(",")] if len(lines) > 1 else []
        nf = sorted({len(line.split(",")) for line in lines if line[:4].strip().isdigit()})
        files.append({"path": f"data/raw_asof/e137/{name}", "group": rec["group"], "url": rec["url"], "accessed": rec["accessed"],
                      "server_posted": rec.get("server_posted"), "bytes": p.stat().st_size, "sha256": h,
                      "schema": {"header_fields": head, "data_row_field_counts": nf}})
    doc = {"experiment": "E-188", "decision": "D-326",
           "description": "BPS state annual files st1980a-st1999a and county annual files co1990a-co1999a for the E-188 state shock pool "
                          "(registration C2), copied without a fetch from the E-137 build folder of another checkout; git-ignored data, "
                          "recorded here as frozen data is recorded. Only existence, schema and SHA-256 were checked when recorded; "
                          "no permit value was read.",
           "copied_from": str(source).replace(str(Path.home()), "~"), "source_fetch_log": "fetch_log.json (pipeline/e137_longbt.py fetch)",
           "files": files}
    INPUTS.write_text(json.dumps(doc, indent=1) + "\n")
    print(f"recorded {len(files)} files in {INPUTS.relative_to(ROOT)}")


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--mode", choices=["development", "confirmation"], required=True)
    b.add_argument("--window", choices=list(WINDOWS), action="append")
    b.add_argument("--alt", choices=list(ALTS), default="registered", help="amendment 2 (DRAFT, D-327 pending): point-rule alternative; default the registered rule")
    b.add_argument("--state-splice", choices=list(STATE_SPLICES), default="registered",
                   help="D-328 (off by default): the state series rule for the state shock pool; ratio_1993 is the fix of docs/FREEZE-4-AMENDMENT-2-DIAGNOSIS.md section 9")
    b.add_argument("--state-regime", choices=list(STATE_REGIMES), default="off",
                   help="D-327 (off by default): draw the C2 state shock from same-regime shock-pool rows (REGIME_FLOOR, else the full pool)")
    b.add_argument("--c5-gap", choices=list(C5_GAPS), default="raw",
                   help="D-327 (default raw): state_demeaned applies the C5 pull to the gap minus its state median (c5_within only)")
    b.add_argument("--c4-trough-guard", choices=list(C4_TROUGH_GUARDS), default="off",
                   help="D-327 (default off): k = 0 for a state at or below normal with negative momentum")
    b.add_argument("--name", default=None, help="development only: output folder name under outputs/e188/development_amend2/")
    sub.add_parser("production", help="the adopted specification's production pools (only after a PASS)")
    ri = sub.add_parser("record-inputs")
    ri.add_argument("--source", required=True, help="the other checkout's data/raw_asof/e137 folder (files already copied here)")
    return ap


def main() -> int:
    a = parser().parse_args()
    if a.cmd == "build":
        cmd_build(a.mode, a.window or list(WINDOWS), a.alt, a.state_splice, a.state_regime, a.c5_gap, a.name, a.c4_trough_guard)
    elif a.cmd == "record-inputs":
        cmd_record_inputs(Path(a.source).expanduser())
    else:
        cmd_production()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
