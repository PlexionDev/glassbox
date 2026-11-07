"""E-188 gate evaluator (docs/FREEZE-4-REGISTRATION.md section 5; validation/accuracy/e188_registration.json `e188_gate`;
amendment 1, validation/accuracy/e188_amendment_1.json; D-323, D-325, implemented under D-326).

What:   From the back-test rows of both windows (cli/baseline-backtest.ts --e188-rows, years 1 to 5 and years 2 to 6):
          G1   the primary gain 1 - WIS(champion) / WIS(freeze-3), county mean WIS on log(units + 1) (protocol v2
               definition) over the origin-safe interval rows, with its one-sided 95% lower bound from a state-cluster
               paired bootstrap (2,000 draws, seed 20261107; a drawn state carries all its rows at every origin of both
               windows for both arms); it passes if the gain and its lower bound are above 0 in both windows.
          N1-N11 for each window (22 checks): deterioration D (protocol v2 definitions: bias |median e| of the champion
               minus freeze-3's, log points; coverage |cov - 80| minus freeze-3's, points; WIS and mean absolute log error
               relative, champion / freeze-3 - 1), SE = SD of the same bootstrap replicates, z = (D - m) / SE,
               p = 1 - Phi(z); Holm step-down at 0.05 over the 22 p-values. A check fails if Holm rejects its null OR its
               point deterioration exceeds the point cap in force: D > m (amendment 1, cap "margin") or, under amendment 2
               (D-327, cap "margin_plus_1645se"), D > m + 1.645 SE. The cap is read from the adopted specification
               (pipeline/e188_unlock.py adopted_specification, bound by the unlock); a confirmation run cannot override it.
               With the amendment 2 cap the rule works in practice as one one-sided 5% test of "deterioration at most m"
               per check (fail when z > 1.645), with no familywise control: any Holm rejection needs p <= 0.05 / k, so
               z >= 1.645, which the cap already fails. Holm is redundant under that cap; it is still computed and reported.
          Verdict: FAIL if G1 or any check fails, otherwise PASS. Beside the verdict (never deciding; D-327): the county-only
               reading (G1 and the county checks N1-N6, N8, N10) and the state-only reading (N7, N9, N11), because the
               state totals at the confirmation origins are not blind (an internal review computed state-total errors there). A run that cannot be computed as registered (missing
               rows, interval origins not those registered) is STOPPED and goes to Paul; nothing is re-specified.
        Beside, never deciding: for every check the protocol v2 reading (block bootstrap of origins, INSUFFICIENT
        EVIDENCE below the v2 minimums; mean absolute log error has no v2 test, so its reading uses the v2 relative rule
        on absolute errors and is labelled) and the D-211 reading; for G1 the gain leaving out each macro episode; the
        strictly unseen subset (windows ending by 2005); every ablation on the same rows, draws and checks; and the
        humming criteria 1 to 4 for freeze-3 and the champion (5 to 8 carried).
Rows:   point checks (bias, mean absolute log error) use each arm's point forecast (freeze-3: the median of its draws
        before range calibration; E-188 arms: M); state points are the sums of the county points over the same counties.
        Range checks (WIS, coverage) use the five-year-total quantiles p10, p25, p50, p75, p90 of the draws (state: of
        the per-draw sums) on the origin-safe interval rows. Every arm is scored on the same rows.
Usage:  uv run --frozen python -m pipeline.e188_gate --rows-y1-5 <rows.jsonl.gz> --rows-y2-6 <rows.jsonl.gz> --out <file>
        (pipeline/e188_score.py runs it once for the confirmation set; pipeline/e188_score.py --development for 2005-2020)
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import random
import statistics
from pathlib import Path

import polars as pl

from pipeline import protocol_v2 as v2

ROOT = Path(__file__).resolve().parent.parent
REG = ROOT / "validation/accuracy/e188_registration.json"
AMEND = ROOT / "validation/accuracy/e188_amendment_1.json"
AMEND2 = ROOT / "validation/accuracy/e188_amendment_2.json"
CAP_Z = 1.645  # amendment 2 (D-327): the point cap is the margin plus 1.645 of the check's own SE
CAPS = ("margin", "margin_plus_1645se")
STATE_CHECKS = ("N7", "N9", "N11")  # state-level checks; the rest (N1-N6, N8, N10) are county-level
SEED = 20261107
DRAWS = 2000
ALPHA = 0.05
BENCH = "freeze3"
CHAMP = "champion"
ARMS = ("champion", "no_C1", "no_C2", "no_C3", "no_C4", "no_C5")
BENCHMARKS = ("avg5", "last3", "last1", "drift", "trend10")
WINDOWS = {"y1_5": {"bridge": 0, "h": 5}, "y2_6": {"bridge": 1, "h": 6}}
QL = (0.1, 0.25, 0.5, 0.75, 0.9)
MARGINS = {"bias": 0.02, "wis_county": 0.01, "wis_state": 0.03, "cov_county": 2.0, "cov_state": 3.0, "mae_county": 0.01, "mae_state": 0.03}
# The 11 checks of each window (registration 5.3): id, metric, level, row group, margin key.
CHECKS = [("N1", "bias", "county", "phase=expansion", "bias"), ("N2", "bias", "county", "phase=bust", "bias"),
          ("N3", "bias", "county", "type=rural", "bias"), ("N4", "bias", "county", "type=suburban", "bias"),
          ("N5", "bias", "county", "type=urban", "bias"), ("N6", "wis", "county", "interval", "wis_county"),
          ("N7", "wis", "state", "interval", "wis_state"), ("N8", "coverage", "county", "interval", "cov_county"),
          ("N9", "coverage", "state", "interval", "cov_state"), ("N10", "mae", "county", "all", "mae_county"),
          ("N11", "mae", "state", "all", "mae_state")]
CONFIRMATION_INTERVAL_ORIGINS = {"y1_5": list(range(1999, 2005)), "y2_6": list(range(2000, 2005))}
CONFIRMATION_POINT_ORIGINS = list(range(1995, 2005))
UNSEEN_LAST_YEAR = 2005  # strictly unseen: windows ending by 2005


def phase(o: int, bridge: int) -> str:
    """Registration phase_rule (model/src/e188.ts windowPhase): bust if 3+ window years in 1990-1991 or 2006-2011."""
    n = sum(1 for y in range(o + 1 + bridge, o + 6 + bridge) if y in (1990, 1991) or 2006 <= y <= 2011)
    return "bust" if n >= 3 else "expansion" if n == 0 else "turn"


def logerr(a: float, f: float) -> float:
    return math.log((a + 1) / (max(0.0, f) + 1))


def qd(q: list[float]) -> dict[float, float]:
    return dict(zip(QL, q))


def norm_sf(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2))


def holm(pvals: dict[str, float], alpha: float = ALPHA) -> dict[str, bool]:
    """Holm step-down: sort ascending; reject the i-th smallest while p_(i) <= alpha / (m - i + 1); stop at the first not rejected."""
    order = sorted(pvals, key=lambda k: (pvals[k], k))
    m = len(order)
    rej = dict.fromkeys(pvals, False)
    for i, k in enumerate(order, start=1):
        if pvals[k] <= alpha / (m - i + 1):
            rej[k] = True
        else:
            break
    return rej


def wmedian(vals: list[float]) -> float:
    return float(statistics.median(vals))


# --------------------------------------------------------------------------------------------------- rows


def load_rows(path: Path) -> tuple[dict, list[dict], list[dict]]:
    meta, c, s = None, [], []
    with gzip.open(path, "rt") as f:
        for line in f:
            r = json.loads(line)
            if r["k"] == "meta":
                meta = r
            elif r["k"] == "c":
                c.append(r)
            else:
                s.append(r)
    if meta is None:
        raise SystemExit(f"{path}: no meta line")
    return meta, c, s


def window_rows(meta: dict, crows: list[dict], srows: list[dict], window: str, origins: set[int] | None) -> dict:
    """Point and interval rows of a window on which every arm has a value (the same rows for every arm)."""
    arms = (BENCH, *ARMS)
    b = WINDOWS[window]["bridge"]
    keep = lambda r: origins is None or r["o"] in origins  # noqa: E731
    pc = [r for r in crows if keep(r) and all(a in r["pt"] for a in arms)]
    ic = [r for r in pc if "q" in r and all(a in r["q"] for a in arms)]
    ps = [r for r in srows if keep(r) and all(a in r["pt"] for a in arms)]
    is_ = [r for r in ps if "q" in r and all(a in r["q"] for a in arms)]
    for r in pc:
        r["phase"] = phase(r["o"], b)
    return {"point_county": pc, "interval_county": ic, "point_state": ps, "interval_state": is_,
            "dropped": {"county_rows_missing_an_arm": sum(1 for r in crows if keep(r)) - len(pc),
                        "county_rows_without_ranges": len(pc) - len(ic)}}


def group(rows: dict, level: str, sel: str) -> list[dict]:
    if level == "state":
        return rows["interval_state"] if sel == "interval" else rows["point_state"]
    if sel == "interval":
        return rows["interval_county"]
    if sel == "all":
        return rows["point_county"]
    k, v = sel.split("=")
    return [r for r in rows["point_county"] if (r["phase"] if k == "phase" else r["t"]) == v]


def value(r: dict, metric: str, arm: str) -> float:
    if metric in ("bias", "mae"):
        e = logerr(r["a"], r["pt"][arm])
        return e if metric == "bias" else abs(e)
    if metric == "wis":
        return v2.wis(r["a"], qd(r["q"][arm]))["wis"]
    if metric == "coverage":
        q = r["q"][arm]
        return 1.0 if q[0] <= r["a"] <= q[4] else 0.0
    if metric == "coverage50":
        q = r["q"][arm]
        return 1.0 if q[1] <= r["a"] <= q[3] else 0.0
    raise ValueError(metric)


def stat(metric: str, cand: list[float], bench: list[float]) -> float:
    """Deterioration (protocol v2 definitions; mean absolute log error relative, as WIS)."""
    if metric == "bias":
        return abs(wmedian(cand)) - abs(wmedian(bench))
    if metric == "coverage":
        return 100 * (abs(sum(cand) / len(cand) - 0.8) - abs(sum(bench) / len(bench) - 0.8))
    return sum(cand) / sum(bench) - 1


# --------------------------------------------------------------------------------------------------- bootstrap


class Bootstrap:
    """State-cluster paired bootstrap shared by every statistic: replicate i draws the same multiset of states for every
    check, window and arm. Mean-type statistics from per-state sums; medians from a weighted median over sorted rows."""

    def __init__(self, states: list[str], draws: int = DRAWS, seed: int = SEED):
        self.states = sorted(set(states))
        rng = random.Random(seed)
        n = len(self.states)
        self.mult = []
        for _ in range(draws):
            m = dict.fromkeys(self.states, 0)
            for _j in range(n):
                m[self.states[rng.randrange(n)]] += 1
            self.mult.append(m)

    def sums(self, rows: list[dict], vals: list[float]) -> list[float]:
        per: dict[str, float] = {}
        for r, x in zip(rows, vals):
            per[r["s"]] = per.get(r["s"], 0.0) + x
        return [sum(m[s] * x for s, x in per.items()) for m in self.mult]

    def medians(self, keyed: dict[str, tuple[list[dict], list[float]]]) -> dict[str, list[float]]:
        """Weighted medians per key for every replicate (polars: rows sorted once, weights = state multiplicities)."""
        parts = []
        for key, (rows, vals) in keyed.items():
            parts.append(pl.DataFrame({"key": [key] * len(rows), "s": [r["s"] for r in rows], "v": vals}, schema={"key": pl.Utf8, "s": pl.Utf8, "v": pl.Float64}))
        df = pl.concat(parts).sort(["key", "v"])
        out: dict[str, list[float]] = {k: [] for k in keyed}
        for m in self.mult:
            d = (df.with_columns(w=pl.col("s").replace_strict(m, default=0, return_dtype=pl.Int64)).filter(pl.col("w") > 0)
                 .with_columns(cum=pl.col("w").cum_sum().over("key"), N=pl.col("w").sum().over("key")))
            g = (d.group_by("key", maintain_order=True)
                 .agg(v1=pl.col("v").filter(pl.col("cum") > (pl.col("N") - 1) // 2).first(), v2=pl.col("v").filter(pl.col("cum") > pl.col("N") // 2).first()))
            got = {k: (a + b) / 2 for k, a, b in g.iter_rows()}
            for k in keyed:
                out[k].append(got.get(k, math.nan))
        return out


def sd(x: list[float]) -> float:
    v = [y for y in x if not math.isnan(y)]
    return statistics.stdev(v) if len(v) > 1 else math.nan


def lower95(x: list[float]) -> float:
    return v2.one_sided(x, 0.95, "lower")


# --------------------------------------------------------------------------------------------------- evaluation


def bias_medians(W: dict[str, dict], boot: Bootstrap, arms) -> dict[str, list[float]]:
    """Bootstrap replicates of every bias check's median, for each arm and freeze-3, in one pass over the draws."""
    meds = {}
    for w, rows in W.items():
        for cid, metric, level, sel, _mk in CHECKS:
            rs = group(rows, level, sel)
            if metric == "bias" and rs:
                for a in (BENCH, *arms):
                    meds[f"{a}|{cid}_{w}"] = (rs, [value(r, "bias", a) for r in rs])
    return boot.medians(meds) if meds else {}


def family(W: dict[str, dict], boot: Bootstrap, arm: str, mb: dict[str, list[float]]) -> dict:
    """G1 and the 22 checks of one arm against freeze-3: point values and bootstrap replicates."""
    out = {"G1": {}, "checks": {}}
    for w, rows in W.items():
        ic = rows["interval_county"]
        if ic:
            c, b = [value(r, "wis", arm) for r in ic], [value(r, "wis", BENCH) for r in ic]
            bc, bb = boot.sums(ic, c), boot.sums(ic, b)
            out["G1"][w] = {"gain": 1 - sum(c) / sum(b), "replicates": [1 - x / y if y > 0 else math.nan for x, y in zip(bc, bb)], "rows": len(ic),
                            "wis_candidate": sum(c) / len(c), "wis_freeze3": sum(b) / len(b)}
        else:
            out["G1"][w] = {"gain": None, "replicates": [], "rows": 0}
        for cid, metric, level, sel, mk in CHECKS:
            rs = group(rows, level, sel)
            k = f"{cid}_{w}"
            if not rs:
                out["checks"][k] = {"rows": 0, "D": None, "replicates": [], "margin": MARGINS[mk]}
                continue
            c, b = [value(r, metric, arm) for r in rs], [value(r, metric, BENCH) for r in rs]
            D = stat(metric, c, b)
            if metric == "bias":
                reps = [abs(x) - abs(y) for x, y in zip(mb[f"{arm}|{k}"], mb[f"{BENCH}|{k}"])]
            elif metric == "coverage":
                n = boot.sums(rs, [1.0] * len(rs))
                reps = [100 * (abs(x / nn - 0.8) - abs(y / nn - 0.8)) if nn else math.nan for x, y, nn in zip(boot.sums(rs, c), boot.sums(rs, b), n)]
            else:
                reps = [x / y - 1 if y > 0 else math.nan for x, y in zip(boot.sums(rs, c), boot.sums(rs, b))]
            out["checks"][k] = {"metric": metric, "level": level, "rows_group": sel, "rows": len(rs), "states": len({r["s"] for r in rs}),
                                "D": D, "replicates": reps, "margin": MARGINS[mk], "candidate": _summary(metric, c), "freeze3": _summary(metric, b)}
    return out


def _summary(metric: str, x: list[float]) -> float:
    if metric == "bias":
        return wmedian(x)
    if metric == "coverage":
        return 100 * sum(x) / len(x)
    return sum(x) / len(x)


def cap_value(margin: float, se: float | None, cap: str) -> float:
    """The point deterioration above which a check fails, whatever Holm says: m (amendment 1) or m + 1.645 SE (amendment 2;
    a check with no SE keeps m)."""
    if cap == "margin":
        return margin
    if cap == "margin_plus_1645se":
        return margin + (CAP_Z * se if se and not math.isnan(se) else 0.0)
    raise ValueError(f"unknown no-worse cap {cap!r} (one of {CAPS})")


def pass_probability(checks: dict, cap: str) -> float:
    """Chance that a candidate with no true deterioration (D = 0) passes every check under the point cap, with the checks
    independent and each D normal with the given SE (Holm's rejections lie inside the 1.645 SE cap, and are negligible at
    D = 0 under the others)."""
    nd = statistics.NormalDist()
    p = 1.0
    for c in checks.values():
        se = c.get("se")
        if se is None or se <= 0:
            continue
        p *= nd.cdf(cap_value(c["margin"], se, cap) / se)
    return p


def split_readings(g1: dict, checks: dict) -> dict:
    """The county-only and state-only readings beside the verdict (D-327; never deciding)."""
    failed = [k for k, c in checks.items() if c.get("result") == "fail"]
    st = [k for k in failed if k.split("_")[0] in STATE_CHECKS]
    co = [k for k in failed if k not in st]
    g1p = all(g["pass"] for g in g1.values())
    return {"county_only": {"reading": "PASS" if g1p and not co else "FAIL", "G1_pass": g1p, "failed_checks": co,
                            "checks": "G1 and N1-N6, N8, N10 (blind: no county error at a confirmation origin had been computed)"},
            "state_only": {"reading": "PASS" if not st else "FAIL", "failed_checks": st,
                           "checks": "N7, N9, N11 (not blind: state totals and state-total errors at the confirmation origins were seen)"},
            "note": "beside the verdict, never deciding: the verdict uses the 22 registered checks and G1"}


def decide(fam: dict, cap: str = "margin") -> dict:
    """G1 rule, the Holm family and the point cap in force (amendment 1 "margin" or amendment 2 "margin_plus_1645se")."""
    g1 = {}
    for w, g in fam["G1"].items():
        lb = lower95(g["replicates"]) if g["replicates"] else math.nan
        g1[w] = {"gain": g["gain"], "lower95": lb, "rows": g["rows"], "wis_candidate": g.get("wis_candidate"), "wis_freeze3": g.get("wis_freeze3"),
                 "pass": bool(g["gain"] is not None and g["gain"] > 0 and lb > 0)}
    pv, checks = {}, {}
    for k, c in fam["checks"].items():
        if c["D"] is None:
            checks[k] = {**{x: c[x] for x in ("rows", "margin")}, "D": None, "result": "no rows"}
            continue
        se = sd(c["replicates"])
        m = c["margin"]
        if se and not math.isnan(se):
            z = (c["D"] - m) / se
            p = norm_sf(z)
        else:
            z, p = (math.inf, 0.0) if c["D"] > m else (-math.inf, 1.0)
        pv[k] = p
        checks[k] = {kk: c[kk] for kk in ("metric", "level", "rows_group", "rows", "states", "candidate", "freeze3")} | {"D": c["D"], "margin": m, "se": se, "z": z, "p": p}
    rej = holm(pv) if pv else {}
    for k, c in checks.items():
        if "p" not in c:
            continue
        c["holm_rejects"] = rej[k]
        c["point_cap"] = cap_value(c["margin"], c["se"], cap)
        c["point_cap_exceeded"] = c["D"] > c["point_cap"]
        c["result"] = "fail" if (rej[k] or c["point_cap_exceeded"]) else "pass"
    stops = [k for k, c in checks.items() if c.get("result") == "no rows"] + [f"G1_{w}" for w, g in g1.items() if g["gain"] is None]
    g1_pass = all(g["pass"] for g in g1.values())
    failed = [k for k, c in checks.items() if c.get("result") == "fail"]
    verdict = "STOPPED" if stops else ("PASS" if g1_pass and not failed else "FAIL")
    cap_txt = "D > m (amendment 1)" if cap == "margin" else ("D > m + 1.645 SE (amendment 2, D-327; in practice one one-sided 5% test per check, "
                                                             "no familywise control, Holm redundant)")
    return {"verdict": verdict, "stopped_because": stops, "G1": g1, "G1_pass": g1_pass, "failed_checks": failed, "checks": checks,
            "no_worse_cap": cap, "split_readings": split_readings(g1, checks),
            "rule": f"FAIL if G1 fails in either window or any of the 22 checks fails (Holm at 0.05 over the 22 one-sided tests of D <= m, or {cap_txt}); otherwise PASS"}


def beside(W: dict[str, dict], protocol: dict) -> dict:
    """The protocol v2 reading and the D-211 reading of every check (champion), and G1 leaving out each macro episode."""
    out = {}
    macro = protocol["dependence"]["macro_episodes"]
    for w, rows in W.items():
        h = WINDOWS[w]["h"]
        for cid, metric, level, sel, mk in CHECKS:
            rs = group(rows, level, sel)
            if not rs:
                continue
            m = MARGINS[mk]
            vm = "wis" if metric == "mae" else metric
            pr = [{"origin": r["o"], "state": r["s"], "cand": value(r, metric, CHAMP), "bench": value(r, metric, BENCH)} for r in rs]
            ni = v2.noninferiority(pr, m, metric=vm, horizon=h, adequate=True, seed=SEED, protocol=protocol)
            out[f"{cid}_{w}"] = {"v2": {k: ni[k] for k in ("result", "point", "upper_bound", "independent_periods")}, "d211": ni["d211"],
                                 **({"note": "protocol v2 has no mean-absolute-error test: its relative rule (as for WIS) on absolute log errors"} if metric == "mae" else {})}
        ic = rows["interval_county"]
        if ic:
            pr = [{"origin": r["o"], "state": r["s"], "window": [r["o"] + 1 + WINDOWS[w]["bridge"], r["o"] + 5 + WINDOWS[w]["bridge"]],
                   "cand": value(r, "wis", CHAMP), "bench": value(r, "wis", BENCH)} for r in ic]
            out[f"G1_{w}_leave_one_macro_episode_out"] = v2.lomeo(pr, lambda rr: 1 - sum(x["cand"] for x in rr) / sum(x["bench"] for x in rr), h + WINDOWS[w]["bridge"], macro)
    return out


def humming(W: dict[str, dict]) -> dict:
    """Criteria 1 to 4 as E-188 measures them (registration 5.1), for freeze-3 and the champion; 5 to 8 carried."""
    out: dict = {}
    for w, rows in W.items():
        ic, isr, pc, ps = rows["interval_county"], rows["interval_state"], rows["point_county"], rows["point_state"]
        h = WINDOWS[w]["h"]
        ip = v2.independent_periods([r["o"] for r in ic], h, 5) if ic else 0
        cw: dict = {}
        for arm in (BENCH, CHAMP):
            c1 = {}
            for lvl, rs in (("county", ic), ("state", isr)):
                if not rs:
                    continue
                c80 = sum(value(r, "coverage", arm) for r in rs) / len(rs)
                c50 = sum(value(r, "coverage50", arm) for r in rs) / len(rs)
                c1[lvl] = {"coverage_80": c80, "coverage_50": c50, "rows": len(rs), "clusters": len({r["s"] for r in rs}), "independent_periods": ip,
                           "d211_band_80_70_90": 0.70 <= c80 <= 0.90, "d211_band_50_40_60": 0.40 <= c50 <= 0.60,
                           "v2_75_85": ("INSUFFICIENT EVIDENCE" if not (len(rs) >= 100 and len({r["s"] for r in rs}) >= 10 and ip >= 3) else ("PASS" if 0.75 <= c80 <= 0.85 else "FAIL"))}
            c2 = {}
            if ic:
                for f in (arm, *BENCHMARKS):
                    rs = [r for r in ic if f in r["q"]]
                    if rs:
                        c2[f] = {"wis": sum(v2.wis(r["a"], qd(r["q"][f]))["wis"] for r in rs) / len(rs),
                                 "interval_score_80": sum(v2.interval_score_80_log(r["a"], r["q"][f][0], r["q"][f][4]) for r in rs) / len(rs), "rows": len(rs)}
            c3 = {}
            for lvl, rs, ref in (("state", ps, "last1"), ("county", pc, "last3")):
                if not rs:
                    continue
                d = [abs(logerr(r["a"], r["pt"][ref])) - abs(logerr(r["a"], r["pt"][arm])) for r in rs]
                se = v2.clustered_se(d, [r["s"] for r in rs])
                mean_d = sum(d) / len(d)
                c3[lvl] = {"benchmark": ref, "mae": sum(abs(logerr(r["a"], r["pt"][arm])) for r in rs) / len(rs),
                           "mae_benchmark": sum(abs(logerr(r["a"], r["pt"][ref])) for r in rs) / len(rs), "benchmark_minus_model": mean_d, "se_state_cluster": se,
                           "met": (mean_d > se) if lvl == "state" else (mean_d > -se)}
            c4 = {"overall": wmedian([logerr(r["a"], r["pt"][arm]) for r in pc]) if pc else None}
            for t in ("rural", "suburban", "urban"):
                x = [logerr(r["a"], r["pt"][arm]) for r in pc if r["t"] == t]
                c4[t] = wmedian(x) if x else None
            for ph in ("expansion", "bust", "turn"):
                x = [logerr(r["a"], r["pt"][arm]) for r in pc if r["phase"] == ph]
                c4[f"phase_{ph}"] = wmedian(x) if x else None
            c4["within_-0.105_+0.095"] = all(v is not None and -0.105 <= v <= 0.095 for k, v in c4.items() if k in ("overall", "rural", "suburban", "urban"))
            cw[arm] = {"1_calibration": c1, "2_sharpness": c2, "3_skill": c3, "4_bias": c4}
        out[w] = cw
    out["5_to_8"] = "5 reform effects: unchanged by E-188 (not measurable), carried; 6 blind tests: unchanged, not re-scored, carried; 7 robustness: seed panels on the champion are a separate run, placebo rows carried; 8 levers: carried"
    return out


def by_size_band(W: dict[str, dict]) -> dict:
    """Registration section 3: breakdowns by as-of size band (five-year total at the origin, D-207 edges), never by the
    actual: bias and mean absolute log error on the point rows, WIS and 80% coverage on the interval rows."""
    out = {}
    for w, rows in W.items():
        out[w] = {}
        for b in (1, 2, 3, 4):
            pc = [r for r in rows["point_county"] if r["b"] == b]
            ic = [r for r in rows["interval_county"] if r["b"] == b]
            out[w][str(b)] = {arm: {"rows": len(pc), "bias": wmedian([logerr(r["a"], r["pt"][arm]) for r in pc]) if pc else None,
                                    "mae": sum(abs(logerr(r["a"], r["pt"][arm])) for r in pc) / len(pc) if pc else None,
                                    "interval_rows": len(ic), "wis": sum(value(r, "wis", arm) for r in ic) / len(ic) if ic else None,
                                    "coverage_80": sum(value(r, "coverage", arm) for r in ic) / len(ic) if ic else None} for arm in (BENCH, *ARMS)}
    out["bands"] = "1: T5 < 20; 2: 20 to 100; 3: over 100 to 1,000; 4: over 1,000 (T5 = units_total over o-4..o)"
    return out


def restrict(W: dict[str, dict], last_year: int) -> dict[str, dict]:
    out = {}
    for w, rows in W.items():
        b = WINDOWS[w]["bridge"]
        ok = lambda r: r["o"] + 5 + b <= last_year  # noqa: E731
        out[w] = {k: ([r for r in v if ok(r)] if isinstance(v, list) else v) for k, v in rows.items()}
    return out


def strip(fam_or_dec: dict) -> dict:
    """Drop bootstrap replicates from a family (the report keeps point values, SEs and bounds)."""
    return {"G1": {w: {k: v for k, v in g.items() if k != "replicates"} for w, g in fam_or_dec["G1"].items()},
            "checks": {k: {kk: vv for kk, vv in c.items() if kk != "replicates"} for k, c in fam_or_dec["checks"].items()}}


def evaluate(files: dict[str, Path], *, mode: str, protocol: dict | None = None, draws: int = DRAWS, with_beside: bool = True,
             cap: str | None = None, spec: dict | None = None) -> dict:
    """cap: the no-worse point cap; spec: the specification the rows were built with (for the record and the
    disclosures). Confirmation: always the adopted specification and its cap (any other refuses); development: the given
    values, else the adopted ones."""
    from pipeline.e188_unlock import adopted_specification
    adopted = adopted_specification(ROOT)
    if mode == "confirmation" and (cap not in (None, adopted["no_worse_cap"]) or spec not in (None, adopted)):
        raise SystemExit(f"e188_gate: the confirmation gate uses the adopted specification and no-worse cap ({adopted['no_worse_cap']}); other values refused")
    spec = spec or adopted
    cap = cap or spec["no_worse_cap"]
    if cap not in CAPS:
        raise SystemExit(f"e188_gate: unknown no-worse cap {cap}")
    protocol = protocol or v2.load_protocol()
    W, metas, stops = {}, {}, []
    for w, f in files.items():
        meta, c, s = load_rows(f)
        metas[w] = {k: meta[k] for k in ("label", "window", "bridge_years", "origins", "draws", "pools_sha256", "checks") if k in meta} | {"file": str(f), "sha256": hashlib.sha256(Path(f).read_bytes()).hexdigest()}
        if meta.get("bridge_years") != WINDOWS[w]["bridge"]:
            raise SystemExit(f"{f}: bridge_years {meta.get('bridge_years')} is not window {w}")
        W[w] = window_rows(meta, c, s, w, None)
        if mode == "confirmation":
            got_i = sorted({r["o"] for r in W[w]["interval_county"]})
            got_p = sorted({r["o"] for r in W[w]["point_county"]})
            if got_i != CONFIRMATION_INTERVAL_ORIGINS[w]:
                stops.append(f"{w}: interval origins {got_i} are not the registered {CONFIRMATION_INTERVAL_ORIGINS[w]}")
            if got_p != CONFIRMATION_POINT_ORIGINS:
                stops.append(f"{w}: point origins {got_p} are not the registered 1995-2004")
    states = [r["s"] for rows in W.values() for k in ("point_county", "point_state") for r in rows[k]]
    boot = Bootstrap(states, draws=draws)
    mb = bias_medians(W, boot, ARMS)
    fams = {arm: family(W, boot, arm, mb) for arm in ARMS}
    dec = decide(fams[CHAMP], cap)
    if stops:
        dec["verdict"], dec["stopped_because"] = "STOPPED", dec["stopped_because"] + stops
    unseen_W = restrict(W, UNSEEN_LAST_YEAR)
    unseen = {}
    if any(rows["point_county"] for rows in unseen_W.values()):
        uf = family(unseen_W, boot, CHAMP, bias_medians(unseen_W, boot, (CHAMP,)))
        unseen = {"rule": "windows ending by 2005 (years 1 to 5: origins to 2000; years 2 to 6: origins to 1999); reported beside, not gating",
                  "G1": {w: {"gain": g["gain"], "rows": g["rows"], "lower95": lower95(g["replicates"]) if g["replicates"] else None} for w, g in uf["G1"].items()},
                  "checks": {k: {"D": c["D"], "margin": c["margin"], "rows": c["rows"], "se": sd(c["replicates"]) if c["replicates"] else None} for k, c in uf["checks"].items()}}
    abl = {}
    for arm in ARMS:
        if arm == CHAMP:
            continue
        d = decide(fams[arm], cap)
        abl[arm] = {"reading_only": True, "G1": d["G1"], "failed_checks": d["failed_checks"],
                    "checks": {k: {kk: c.get(kk) for kk in ("D", "margin", "se", "p", "result")} for k, c in d["checks"].items()}}
    return {
        "experiment": "E-188", "decision": "D-326", "mode": mode,
        "gate": "D-323 with amendment 1 (D-325)" + ("" if cap == "margin" else "; point cap of amendment 2 (D-327): D > m + 1.645 SE"),
        "no_worse_cap": cap,
        "verdict_beside": dec["split_readings"],
        "no_harm_pass_probability": {c: pass_probability(dec["checks"], c) for c in CAPS} | {
            "twice_margin": _p2m(dec["checks"]), "rule": "a candidate with no true deterioration (D = 0), the 22 checks independent, each D normal with this run's SE"},
        "label": "development (seen): origins 2005-2020, already seen; a reading of the code, never a verdict" if mode == "development" else "confirmation (scored once)",
        "state_level_label": "state totals seen at the benchmark level (registration 4.2)" if mode == "confirmation" else "development (seen)",
        "registration_sha256": hashlib.sha256(REG.read_bytes()).hexdigest(), "amendment_1_sha256": hashlib.sha256(AMEND.read_bytes()).hexdigest(),
        "amendment_2_sha256": hashlib.sha256(AMEND2.read_bytes()).hexdigest() if AMEND2.exists() else None,
        "protocol_sha256": v2.protocol_sha256(), "bootstrap": {"kind": "state-cluster paired", "draws": draws, "seed": SEED, "states": len(boot.states)},
        "inputs": metas, "rows": {w: {k: len(v) for k, v in rows.items() if isinstance(v, list)} | {"dropped": rows["dropped"]} for w, rows in W.items()},
        "verdict" if mode == "confirmation" else "development_reading": dec["verdict"], "gate_result": dec,
        "beside": beside(W, protocol) if with_beside else "not computed",
        "strictly_unseen_subset": unseen, "ablations": abl, "humming_criteria": humming(W), "by_size_band": by_size_band(W),
        "disclosures": ["the gate amendments of D-323 were made after results were seen", "the adoption basis rests on 2 independent periods (1 for the years 2 to 6 ranges), below protocol v2's minimum of 4 (amendment 1)",
                        "C5 is inactive by rule at origins before 2000 (years 1 to 5) and 2001 (years 2 to 6)",
                        *(DISCLOSURES_D327 if str(spec.get("source") or "").endswith("e188_amendment_2.json") else [])],
        "specification": spec,
    }


def _p2m(checks: dict) -> float:
    """The registered cap (twice the margin), for the pass-probability table."""
    nd = statistics.NormalDist()
    p = 1.0
    for c in checks.values():
        se = c.get("se")
        if se and se > 0:
            p *= nd.cdf(2 * c["margin"] / se)
    return p


# Amendment 2 (D-327) disclosures carried in every E-188 result (the result template).
DISCLOSURES_D327 = [
    "amendment 2 (D-327) was chosen after the development readings (origins 2005 to 2020) were seen: the point cap D > m + 1.645 SE, C5 fitted within state and origin (c5_within) and applied to the state-demeaned gap, the regime-conditioned state shock and the ratio_1993 state series splice",
    "the amendment 1 cap (D > m) was itself an error, found by an internal review (2026-11-07): with the development SEs a candidate with no true harm passes all 22 checks about 0.13% of the time",
    "c5_within departs from the selection rule committed in 5555f727 (which picked c5_half)",
    "development runs read 1995 to 2004 inputs and 1995 to 2000 state totals",
    "an internal reviewer computed state-total errors at origins 1995 to 2004 in an earlier review, so the state-level confirmation checks (N7, N9, N11) are not blind; the county-level checks are; the county-only and state-only readings are shown beside the verdict, which uses the 22 registered checks",
    "at confirmation C5's fitted beta may be near 0, because its fit windows (origins 1995 to 1999) are expansion windows; said in advance",
]


def clean(x):
    """JSON-safe: NaN and infinities become null."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    return x


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows-y1-5", required=True)
    ap.add_argument("--rows-y2-6", required=True)
    ap.add_argument("--mode", choices=["confirmation", "development"], required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cap", choices=list(CAPS), default=None, help="development only: the no-worse point cap (default: the adopted one)")
    a = ap.parse_args()
    res = evaluate({"y1_5": Path(a.rows_y1_5), "y2_6": Path(a.rows_y2_6)}, mode=a.mode, cap=a.cap)
    Path(a.out).write_text(json.dumps(clean(res), indent=1) + "\n")
    print(f"wrote {a.out}: {res.get('verdict', res.get('development_reading'))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
