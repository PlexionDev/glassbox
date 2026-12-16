"""Validation protocol v2 (docs/MODEL-V2-SPEC.md P7, docs/VALIDATION-PROTOCOL-V2.md, D-260): shared scoring helpers,
the evidence-adequacy check and the registration check.

What:   The rules live in validation/protocol_v2.json; this module applies them.
          Scoring:     weighted interval score on log(units + 1) with its decomposition (width, under, over), median log
                       error, shares below P10 and above P90, 80% coverage and zeros (scoreboard A); the scoreboard B
                       measurement model (estimate = true effect + identification bias + sampling error) with the
                       trend-violation multiples.
          Dependence:  moving-block bootstrap over origins (blocks of at least 5 years) of paired loss differences,
                       a two-stage episode bootstrap (5-year calendar blocks, then episodes), leave-one-macro-episode-out,
                       independent-period counts.
          Verdicts:    non-inferiority (one-sided 95% upper bound on deterioration below the declared margin), the
                       response-layer gain gate, calibration (75-85% in adequately supported groups), each PASS / FAIL /
                       INSUFFICIENT EVIDENCE, and the D-211 reading beside each (D-243).
          Adequacy:    before registration, from counts, origins and episode structure only (never an outcome, forecast
                       or score): can this test set reach a PASS at all?
          Eligible lots: version 2.2 (D-297) checks a registration's `eligible_lot_test` against the protocol's
                       components and thresholds and scores them (eligible_lot_result: Wilson bounds, coverage, MAE).
          Check:       a registration fails unless it references protocol_v2.json (path, version, SHA-256) and declares
                       its labels, holdout, margins and development set, keeps sealed data out of development, and its
                       stored adequacy result matches the recomputation and says a PASS is possible.
Why:    Every experiment registered after D-243 is judged under protocol v2; checking registrations automatically
        (make test: tests/python/test_protocol_v2.py scans every new registration) keeps that from depending on memory.
        The adequacy check is the lesson of P2 item 7 (D-251), whose registered test could only end "insufficient evidence".
Inputs: validation/protocol_v2.json, validation/experiments.json, registration files. No data file, no outcome, no network.
Usage:  uv run --frozen python -m pipeline.protocol_v2 adequacy <draft.json> [--write]
        uv run --frozen python -m pipeline.protocol_v2 check <registration.json>
        uv run --frozen python -m pipeline.protocol_v2 scan
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROTOCOL_PATH = "validation/protocol_v2.json"
PASS, FAIL, INSUFFICIENT = "PASS", "FAIL", "INSUFFICIENT EVIDENCE"


def load_protocol(root: Path = ROOT) -> dict:
    return json.loads((root / PROTOCOL_PATH).read_text())


def protocol_sha256(root: Path = ROOT) -> str:
    return hashlib.sha256((root / PROTOCOL_PATH).read_bytes()).hexdigest()


ARCHIVE_DIR = "validation/protocol_archive"


def cited_protocol(reg: dict, root: Path = ROOT) -> tuple[dict, str] | None:
    """The protocol a registration is checked against (D-294): the protocol version and SHA-256 it cites. The current
    file when it cites the current version; otherwise the archived file (validation/protocol_archive/, kept byte for
    byte) whose version and SHA-256 both match. None when no such file exists."""
    cur = load_protocol(root)
    if not isinstance(reg, dict) or reg.get("protocol_version") in (None, cur["version"]):
        return cur, protocol_sha256(root)
    for f in sorted((root / ARCHIVE_DIR).glob("*.json")) if (root / ARCHIVE_DIR).is_dir() else []:
        raw = f.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        if sha == reg.get("protocol_sha256"):
            old = json.loads(raw)
            if old.get("version") == reg.get("protocol_version"):
                return old, sha
    return None


# --------------------------------------------------------------------------- scoring (scoreboard A)


def quantile(sorted_draws: list[float], p: float) -> float:
    """Linear-interpolation quantile of sorted draws (the eval contract's central_range rule)."""
    n = len(sorted_draws)
    if n == 0:
        raise ValueError("no draws")
    h = (n - 1) * p
    lo = math.floor(h)
    hi = min(lo + 1, n - 1)
    return sorted_draws[lo] + (h - lo) * (sorted_draws[hi] - sorted_draws[lo])


def quantiles_from_draws(draws: list[float], levels: tuple[float, ...] = (0.1, 0.25, 0.5, 0.75, 0.9)) -> dict[float, float]:
    s = sorted(draws)
    return {p: quantile(s, p) for p in levels}


def wis(y: float, q: dict[float, float], log_scale: bool = True) -> dict:
    """Weighted interval score over the median and the central 50% and 80% ranges, with its decomposition.

    q holds quantiles at 0.1, 0.25, 0.5, 0.75 and 0.9. On log(units + 1) when log_scale (counts are floored at 0).
    width + under + over = wis; under = forecast too low (actual above), over = forecast too high (actual below).
    """
    f = (lambda v: math.log1p(max(0.0, v))) if log_scale else (lambda v: v)
    yy, m = f(y), f(q[0.5])
    k = 2
    width = under = over = 0.0
    for alpha, lo_p, hi_p in ((0.5, 0.25, 0.75), (0.2, 0.1, 0.9)):
        lo, hi = f(q[lo_p]), f(q[hi_p])
        if lo > hi:
            raise ValueError("quantiles out of order")
        width += (alpha / 2) * (hi - lo)
        under += max(0.0, yy - hi)
        over += max(0.0, lo - yy)
    under += 0.5 * max(0.0, yy - m)
    over += 0.5 * max(0.0, m - yy)
    d = k + 0.5
    out = {"width": width / d, "under": under / d, "over": over / d}
    out["wis"] = out["width"] + out["under"] + out["over"]
    return out


def interval_score_80_log(y: float, p10: float, p90: float) -> float:
    """The eval contract's interval_score_80_log, reported beside WIS for the D-211 reading."""
    yy, lo, hi = math.log1p(max(0.0, y)), math.log1p(max(0.0, p10)), math.log1p(max(0.0, p90))
    return (hi - lo) + 10 * max(0.0, lo - yy) + 10 * max(0.0, yy - hi)


def median(v: list[float]) -> float:
    s = sorted(v)
    n = len(s)
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def score_rows(rows: list[dict]) -> dict:
    """Scoreboard A metrics over rows {"y": actual, "q": {0.1: .., 0.25: .., 0.5: .., 0.75: .., 0.9: ..}}, equal weights."""
    if not rows:
        return {"n": 0}
    parts = [wis(r["y"], r["q"]) for r in rows]
    n = len(rows)
    below = [r["y"] < r["q"][0.1] for r in rows]
    above = [r["y"] > r["q"][0.9] for r in rows]
    zeros = [r for r in rows if r["y"] == 0]
    return {
        "n": n,
        "wis": sum(p["wis"] for p in parts) / n,
        "wis_width": sum(p["width"] for p in parts) / n,
        "wis_under": sum(p["under"] for p in parts) / n,
        "wis_over": sum(p["over"] for p in parts) / n,
        "is80_log": sum(interval_score_80_log(r["y"], r["q"][0.1], r["q"][0.9]) for r in rows) / n,
        "median_log_error": median([math.log((r["y"] + 1) / (max(0.0, r["q"][0.5]) + 1)) for r in rows]),
        "share_below_p10": sum(below) / n,
        "share_above_p90": sum(above) / n,
        "coverage_80": 1 - (sum(below) + sum(above)) / n,
        "zeros": {
            "n": len(zeros),
            "share": len(zeros) / n,
            "coverage_80": (sum(1 for r in zeros if r["q"][0.1] <= 0) / len(zeros)) if zeros else None,
            "share_median_zero": sum(1 for r in rows if r["q"][0.5] == 0) / n,
        },
    }


# --------------------------------------------------------------------------- scoreboard B


def effect_estimate_draws(model_draws: list[float], se: float, delta: float, multiple: float, seed: int) -> list[float]:
    """The distribution the model implies for an independent estimate: model effect + bias + sampling error.

    Bias ~ Uniform(-M delta, +M delta) (delta = largest absolute pre-reform placebo effect), error ~ Normal(0, se^2).
    """
    rng = random.Random(seed)
    b = multiple * abs(delta)
    return [m + (rng.uniform(-b, b) if b > 0 else 0.0) + rng.gauss(0.0, se) for m in model_draws]


def score_b_episode(model_draws: list[float], estimate: float, se: float, delta: float, multiple: float, seed: int) -> dict:
    """Scoreboard B score of one episode (effects on their own scale, no log): WIS and its parts, error, inside 80%."""
    q = quantiles_from_draws(effect_estimate_draws(model_draws, se, delta, multiple, seed))
    s = wis(estimate, q, log_scale=False)
    return s | {"error": estimate - q[0.5], "inside_80": q[0.1] <= estimate <= q[0.9]}


# --------------------------------------------------------------------------- dependence


def independent_periods(origins: list[int], horizon: int, block_years: int) -> int:
    """Origins that can be chosen with every pair at least max(block_years, horizon) apart (greedy from the earliest)."""
    gap = max(block_years, horizon)
    n, last = 0, None
    for o in sorted(set(origins)):
        if last is None or o - last >= gap:
            n, last = n + 1, o
    return n


def macro_touched(windows: list[tuple[int, int]], macro: list[dict]) -> list[str]:
    """Macro episodes whose years overlap any outcome window [a, b]."""
    return [m["id"] for m in macro if any(a <= m["years"][1] and b >= m["years"][0] for a, b in windows)]


def calendar_block(year: int, block_years: int) -> int:
    return 1990 + ((year - 1990) // block_years) * block_years


def _ratio(c: list[float], b: list[float]) -> float:
    sb = sum(b)
    return sum(c) / sb if sb > 0 else math.inf


def block_bootstrap(rows: list[dict], stat, block_years: int, draws: int, seed: int) -> list[float]:
    """Circular moving-block bootstrap over origins: each replicate draws blocks of block_years consecutive origins
    (every row at those origins kept together) until it has as many origins as the span; returns stat(rows) per draw."""
    if block_years < 5:
        raise ValueError("protocol v2: blocks of at least 5 years")
    by_o: dict[int, list[dict]] = {}
    for r in rows:
        by_o.setdefault(r["origin"], []).append(r)
    span = list(range(min(by_o), max(by_o) + 1))
    n = len(span)
    rng = random.Random(seed)
    out = []
    for _ in range(draws):
        picked: list[int] = []
        while len(picked) < n:
            s = rng.randrange(n)
            picked += [span[(s + j) % n] for j in range(block_years)]
        sample = [r for o in picked[:n] for r in by_o.get(o, [])]
        out.append(stat(sample) if sample else math.nan)
    return out


def episode_bootstrap(episodes: list[dict], stat, block_years: int, draws: int, seed: int) -> list[float]:
    """Two-stage bootstrap: 5-year calendar blocks of reform year, then episodes within each drawn block."""
    blocks: dict[int, list[dict]] = {}
    for e in episodes:
        blocks.setdefault(calendar_block(e["reform_year"], block_years), []).append(e)
    keys = sorted(blocks)
    rng = random.Random(seed)
    out = []
    for _ in range(draws):
        sample = []
        for _k in keys:
            bl = blocks[keys[rng.randrange(len(keys))]]
            sample += [bl[rng.randrange(len(bl))] for _ in bl]
        out.append(stat(sample))
    return out


def one_sided(draws: list[float], confidence: float, side: str) -> float:
    v = sorted(x for x in draws if not math.isnan(x))
    if not v:
        return math.nan
    return quantile(v, confidence if side == "upper" else 1 - confidence)


def lomeo(rows: list[dict], stat, horizon: int, macro: list[dict]) -> dict[str, float | None]:
    """Leave-one-macro-episode-out: per touched macro episode, stat over rows whose outcome window avoids it (a row's
    window is its "window" pair if given, else origin+1..origin+horizon)."""
    wins = [tuple(r["window"]) if "window" in r else (r["origin"] + 1, r["origin"] + horizon) for r in rows]
    out: dict[str, float | None] = {}
    for mid in macro_touched(list(set(wins)), macro):
        m = next(x for x in macro if x["id"] == mid)
        keep = [r for r, (a, b) in zip(rows, wins) if not (a <= m["years"][1] and b >= m["years"][0])]
        out[mid] = stat(keep) if keep else None
    return out


def clustered_se(d: list[float], clusters: list[str]) -> float:
    """State-clustered standard error of a mean (the eval contract's state_cluster_se)."""
    n = len(d)
    mean = sum(d) / n
    g: dict[str, float] = {}
    for x, c in zip(d, clusters):
        g[c] = g.get(c, 0.0) + (x - mean)
    G = len(g)
    return math.sqrt((G / (G - 1)) * sum(v * v for v in g.values())) / n if G > 1 else math.nan


# --------------------------------------------------------------------------- verdicts


def combine(results: list[str]) -> str:
    if FAIL in results:
        return FAIL
    if INSUFFICIENT in results:
        return INSUFFICIENT
    return PASS


NI_STATS = ("wis", "bias", "coverage")


def _ni_stat(metric: str):
    """Deterioration statistic for a metric. wis: rows carry losses "cand", "bench" (relative change of means);
    bias: rows carry log errors "cand", "bench" (change in |median log error|); coverage: rows carry 0/1 inside-80%
    flags "cand", "bench" (change in distance from 80%, in points)."""
    if metric == "wis":
        return lambda rs: _ratio([r["cand"] for r in rs], [r["bench"] for r in rs]) - 1
    if metric == "bias":
        return lambda rs: abs(median([r["cand"] for r in rs])) - abs(median([r["bench"] for r in rs]))
    if metric == "coverage":
        def cov(rs):
            n = len(rs)
            return 100 * (abs(sum(r["cand"] for r in rs) / n - 0.8) - abs(sum(r["bench"] for r in rs) / n - 0.8))
        return cov
    raise ValueError(f"metric must be one of {NI_STATS}")


def noninferiority(rows: list[dict], margin: float, *, metric: str = "wis", horizon: int, adequate: bool,
                   seed: int, protocol: dict | None = None) -> dict:
    """v2 non-inferiority on paired rows {"origin", "state", "cand", "bench"} (see _ni_stat for what they carry).

    PASS if the one-sided 95% upper bound of the deterioration (moving-block bootstrap over origins) is below the
    margin; INSUFFICIENT EVIDENCE if the caller's counts are short or the rows span fewer independent periods than the
    time-series minimum. D-211's reading is computed beside.
    """
    p = protocol or load_protocol()
    dep = p["dependence"]
    stat = _ni_stat(metric)
    if not rows:
        return {"result": INSUFFICIENT, "point": None, "upper_bound": None, "margin": margin, "metric": metric,
                "independent_periods": 0, "d211": None}
    point = stat(rows)
    boots = block_bootstrap(rows, stat, dep["block_years"], dep["bootstrap_draws"], seed)
    ucb = one_sided(boots, dep["confidence"], "upper")
    ip = independent_periods([r["origin"] for r in rows], horizon, dep["block_years"])
    enough = adequate and ip >= p["minimum_counts"]["time_series"]["independent_periods"]
    result = INSUFFICIENT if not enough else (PASS if ucb < margin else FAIL)
    return {"result": result, "point": point, "upper_bound": ucb, "margin": margin, "metric": metric,
            "independent_periods": ip, "d211": d211_reading(rows, margin, metric, seed)}


def state_bootstrap(rows: list[dict], stat, draws: int, seed: int) -> list[float]:
    """State-cluster bootstrap: resample states with replacement, every row of a drawn state kept together."""
    by_s: dict[str, list[dict]] = {}
    for r in rows:
        by_s.setdefault(str(r["state"]), []).append(r)
    keys = sorted(by_s)
    rng = random.Random(seed)
    return [stat([r for _ in keys for r in by_s[keys[rng.randrange(len(keys))]]]) for _ in range(draws)]


def d211_reading(rows: list[dict], margin: float, metric: str, seed: int = 211, draws: int = 2000) -> dict:
    """D-211: fails if worse by more than the fixed margin, or by more than 2 state-clustered SEs of the paired change.
    For wis the SE is the clustered SE of per-row relative differences; for bias and coverage (not means of rows) it is
    the standard deviation of a state-cluster bootstrap of the statistic."""
    if metric == "wis":
        mb = sum(r["bench"] for r in rows) / len(rows)
        d = [(r["cand"] - r["bench"]) / mb for r in rows]
        change, se = sum(d) / len(d), clustered_se(d, [r["state"] for r in rows])
    else:
        change = _ni_stat(metric)(rows)
        v = [x for x in state_bootstrap(rows, _ni_stat(metric), draws, seed) if not math.isnan(x)]
        mu = sum(v) / len(v) if v else math.nan
        se = math.sqrt(sum((x - mu) ** 2 for x in v) / (len(v) - 1)) if len(v) > 1 else math.nan
    ok = change <= margin and not (change > 0 and not math.isnan(se) and change > 2 * se)
    return {"result": "pass" if ok else "fail", "change": change, "se": se, "margin": margin}


def gain_gate(episodes: list[dict], *, adequate: bool, seed: int, protocol: dict | None = None) -> dict:
    """Response-layer gain on held-out episodes {"id", "reform_year", "post_years", "cand", "bench"} (mean WIS per
    episode, equal episode weights): point gain = 1 - mean(cand) / mean(bench) >= 5%, one-sided 95% lower bound > 0
    (two-stage episode bootstrap), and the gain above zero leaving out each macro episode the post windows touch."""
    p = protocol or load_protocol()
    dep, g = p["dependence"], p["response_gate"]
    stat = lambda es: 1 - _ratio([e["cand"] for e in es], [e["bench"] for e in es]) if es else math.nan
    point = stat(episodes)
    lcb = one_sided(episode_bootstrap(episodes, stat, dep["block_years"], dep["bootstrap_draws"], seed), dep["confidence"], "lower")
    loo = lomeo([e | {"window": (min(e["post_years"]), max(e["post_years"]))} for e in episodes], stat, 0, dep["macro_episodes"])
    primary = INSUFFICIENT if not adequate else (PASS if point >= g["min_gain"] else FAIL)
    if not adequate or any(v is None for v in loo.values()):
        above = INSUFFICIENT
    else:
        above = PASS if lcb > 0 and all(v > 0 for v in loo.values()) else FAIL
    return {"primary_gain": {"result": primary, "gain": point, "min_gain": g["min_gain"]},
            "gain_above_zero": {"result": above, "lower_bound": lcb, "leave_one_macro_episode_out": loo}}


def scoreboard_b_result(episodes: list[dict], verdict, seed: int, protocol: dict | None = None) -> dict:
    """Scoreboard B over episodes {"id", "model_draws", "estimate", "se", "delta"} at every trend-violation multiple.

    verdict(scores) maps the per-episode scores at one multiple to PASS / FAIL / INSUFFICIENT EVIDENCE (the test's own
    rule, for example a gain or non-inferiority against a benchmark's scores). The result is the verdict at the primary
    multiple, or INSUFFICIENT EVIDENCE if the verdict at 0.5 or 2 differs from it (sensitive to the trend)."""
    p = protocol or load_protocol()
    b = p["scoreboards"]["B"]
    by_m = {}
    for m in b["trend_violation_multiples"]:
        scores = {e["id"]: score_b_episode(e["model_draws"], e["estimate"], e["se"], e["delta"], m, seed) for e in episodes}
        by_m[m] = {"scores": scores, "result": verdict(scores)}
    prim = by_m[b["primary_multiple"]]["result"]
    sensitive = any(by_m[m]["result"] != prim for m in (0.5, 2) if m in by_m)
    return {"result": INSUFFICIENT if sensitive else prim, "sensitive_to_trend": sensitive, "by_multiple": by_m}


def calibration(groups: dict[str, dict], protocol: dict | None = None) -> dict:
    """Calibration on {group: {"coverage_80", "rows", "clusters", "independent_periods"}}; key "pooled" required."""
    p = protocol or load_protocol()
    lo, hi = p["calibration"]["target_80"]
    mins = p["minimum_counts"]["calibration_group"]
    out = {}
    for k, g in groups.items():
        ok = g["rows"] >= mins["rows"] and g["clusters"] >= mins["clusters"] and g["independent_periods"] >= mins["independent_periods"]
        out[k] = {"supported": ok, "coverage_80": g["coverage_80"],
                  "result": INSUFFICIENT if not ok else (PASS if lo <= g["coverage_80"] <= hi else FAIL),
                  "d211": "pass" if 0.70 <= g["coverage_80"] <= 0.90 else "outside 70-90% (D-211 margin and 2-SE guard apply)"}
    if "pooled" not in out:
        raise ValueError("calibration needs the pooled test set")
    if not out["pooled"]["supported"]:
        result = INSUFFICIENT
    else:
        result = FAIL if any(g["result"] == FAIL for g in out.values()) else PASS
    return {"result": result, "groups": out}


def scorecard_entry(name: str, v2: dict, d211: dict | str) -> dict:
    """D-243: a scorecard row carries both standards, each labelled."""
    return {"name": name, "standards": {"protocol_v2": v2, "D-211": d211}}


# --------------------------------------------------------------------------- adequacy (counts and structure only)


def _component(name: str, checks: dict[str, tuple[int, int]], notes: list[str] | None = None) -> dict:
    short = {k: {"have": h, "need": n} for k, (h, n) in checks.items()}
    ok = all(h >= n for h, n in checks.values())
    return {"component": name, "can_meet_minimums": ok, "counts": short, "notes": notes or []}


def fips(v) -> str:
    """A state FIPS code as a 2-digit string (ints and short strings normalised)."""
    return str(v).zfill(2)


def _states(v) -> list[str]:
    return [fips(x) for x in v] if isinstance(v, list) else []


def _loo_feasible(windows: list[tuple[int, int]], macro: list[dict]) -> bool:
    """Every touched macro episode leaves at least one window when left out."""
    touched = macro_touched(windows, macro)
    return all(any(not (a <= m["years"][1] and b >= m["years"][0]) for a, b in windows)
               for m in macro if m["id"] in touched)


def _ts_component(name: str, origins: list[int], h: int, last: int, rows: int, states: int, p: dict) -> dict:
    dep, m = p["dependence"], p["minimum_counts"]["time_series"]
    ok_o = [o for o in origins if o + h <= last]
    notes = [f"{len(origins) - len(ok_o)} origins have outcome windows past {last}: not scorable"] if len(ok_o) < len(origins) else []
    wins = [(o + 1, o + h) for o in ok_o]
    c = _component(name, {"independent_periods": (independent_periods(ok_o, h, dep["block_years"]), m["independent_periods"]),
                          "macro_episodes_covered": (len(macro_touched(wins, dep["macro_episodes"])), m["macro_episodes_covered"]),
                          "states": (states, m["states"]), "rows": (rows, m["rows"])}, notes)
    if wins and not _loo_feasible(wins, dep["macro_episodes"]):
        c["can_meet_minimums"] = False
        c["notes"].append("a macro episode touches every outcome window: leave-one-macro-episode-out impossible")
    return c


TS_SUBSETS = ("all_years", "building_type")
CROSS_SECTION = "cross_section_state_clusters"  # version 2.4 (D-389)


def cross_section_components(ts: dict, p: dict) -> list[dict]:
    """Version 2.4 (D-389): one-period cross-section with state clusters. Per tranche (test_set.tranches; the whole
    test set when none is listed): states and rows, then each group's rows and clusters (states). Counts only."""
    if "cross_section" not in p.get("minimum_counts", {}):
        return [_component("cross_section", {"protocol_version_2_4": (0, 1)}, ["the cited protocol has no cross_section rule"])]
    m = p["minimum_counts"]["cross_section"]
    tranches = ts.get("tranches") if isinstance(ts.get("tranches"), dict) and ts.get("tranches") else \
        {"all": {"state_fips": ts.get("state_fips"), "rows": ts.get("rows", 0), "groups": ts.get("groups") or {}}}
    out = []
    for name, t in tranches.items():
        t = t if isinstance(t, dict) else {}
        out.append(_component(f"cross_section:{name}", {"states": (len(_states(t.get("state_fips"))), m["states"]),
                                                        "rows": (int(t.get("rows", 0)), m["rows"])}))
        for g, gv in sorted((t.get("groups") or {}).items()):
            gv = gv if isinstance(gv, dict) else {}
            out.append(_component(f"cross_section:{name}:{g}", {"rows": (int(gv.get("rows", 0)), m["group_rows"]),
                                                                 "clusters": (int(gv.get("clusters", 0)), m["group_clusters"])}))
    return out



def adequacy(reg: dict, protocol: dict | None = None, sha: str | None = None) -> dict:
    """Can this test set reach a PASS? Reads only counts, origins, horizon and episode structure from the draft."""
    p = protocol or load_protocol()
    dep, mins = p["dependence"], p["minimum_counts"]
    ts, ho = reg.get("test_set", {}), reg.get("holdout", {})
    h, last = int(ts.get("horizon_years", 5)), int(ts.get("last_outcome_year", 0))
    origins = [o for o in ts.get("origins", []) if isinstance(o, int)]
    ip = independent_periods([o for o in origins if o + h <= last], h, dep["block_years"])
    macro = dep["macro_episodes"]
    comps = []
    gate = reg.get("gate")
    subsets = sorted({n.get("subset") for n in reg.get("noninferiority", []) if isinstance(n, dict)} - {None})
    if gate == "response_layer" or set(subsets) & set(TS_SUBSETS):
        comps.append(_ts_component("time_series", origins, h, last, int(ts.get("rows", 0)), len(_states(ts.get("state_fips"))), p))
    for sub in subsets:
        if sub in TS_SUBSETS or sub == "reform":
            continue
        sd = (ts.get("subsets") or {}).get(sub)
        if not isinstance(sd, dict):
            comps.append(_component(f"time_series:{sub}", {"declared": (0, 1)}, [f"subset {sub}: no origins, rows and states declared in test_set.subsets"]))
            continue
        comps.append(_ts_component(f"time_series:{sub}", [o for o in sd.get("origins", []) if isinstance(o, int)], h, last,
                                   int(sd.get("rows", 0)), int(sd.get("states", 0)), p))
    if gate == "response_layer" or "reform" in subsets:
        cat = {e["id"]: e for e in p["reform_episode_catalog"]["episodes"]}
        status_ok = {"candidate", "candidate_qualified"} | ({"sealed"} if reg.get("blind_test") == "P9" else set())
        eps, ep_notes = [], []
        for e in ho.get("episodes", []) if isinstance(ho.get("episodes"), list) else []:
            if not isinstance(e, dict):
                continue
            ry = e.get("reform_year")
            post = [y for y in e.get("post_years", []) if isinstance(y, int) and isinstance(ry, int) and ry < y <= last]
            known = cat.get(e.get("id"))
            if e.get("status") not in status_ok:
                ep_notes.append(f"{e.get('id')}: status {e.get('status')} cannot be held out")
            elif known and (known["status"] != e.get("status") or known["reform_year"] != ry):
                ep_notes.append(f"{e.get('id')}: status or reform year differs from the catalog")
            elif e.get("status") == "candidate_qualified" and not e.get("qualification"):
                ep_notes.append(f"{e.get('id')}: qualified candidate without a declared qualification")
            elif len(post) < p["holdout"]["min_post_years"]:
                ep_notes.append(f"{e.get('id')}: {len(post)} observed post years after {ry} (needs {p['holdout']['min_post_years']})")
            else:
                eps.append(e | {"post_years": post})
        m = mins["reform_episodes"]
        st = {s for e in eps for s in _states(e.get("states"))}
        blocks = {calendar_block(e["reform_year"], dep["block_years"]) for e in eps}
        wins = [(min(e["post_years"]), max(e["post_years"])) for e in eps]
        c = _component("reform_episodes", {"held_out_episodes": (len(eps), m["held_out_episodes"]),
                                           "states": (len(st), m["states"]),
                                           "origin_blocks": (len(blocks), m["origin_blocks"]),
                                           "macro_episodes_covered": (len(macro_touched(wins, macro)), m["macro_episodes_covered"])},
                       ep_notes)
        if wins and not _loo_feasible(wins, macro):
            c["can_meet_minimums"] = False
            c["notes"].append("a macro episode touches every episode's post window: leave-one-macro-episode-out impossible")
        comps.append(c)
    if (gate == "response_layer" or reg.get("calibration_gating")) and ts.get("design") != CROSS_SECTION:  # 2.4: groups counted per tranche
        m = mins["calibration_group"]
        pooled = _component("calibration_pooled", {"rows": (int(ts.get("rows", 0)), m["rows"]),
                                                   "clusters": (len(_states(ts.get("state_fips"))), m["clusters"]),
                                                   "independent_periods": (ip, m["independent_periods"])})
        groups = {}
        for k, g in (ts.get("groups") or {}).items():
            if not isinstance(g, dict):
                continue
            gi = independent_periods([o for o in g.get("origins", origins) if o + h <= last], h, dep["block_years"])
            groups[k] = (int(g.get("rows", 0)) >= m["rows"] and int(g.get("clusters", 0)) >= m["clusters"]
                         and gi >= m["independent_periods"])
        pooled["groups_supported"] = groups
        pooled["notes"].append("groups below the minimum report INSUFFICIENT EVIDENCE and do not count toward the gate")
        comps.append(pooled)
    if ts.get("design") == CROSS_SECTION or gate == "cross_section":
        comps += cross_section_components(ts, p)
    if "B" in (reg.get("gating") or []):
        m = mins["scoreboard_b"]
        est = [e for e in reg.get("scoreboard_b_estimates", []) if isinstance(e, dict)]
        comps.append(_component("scoreboard_b", {"episodes": (len(est), m["episodes"]),
                                                 "states": (len({s for e in est for s in _states(e.get("states"))}), m["states"])}))
    possible = None if gate == "report_only" else all(c["can_meet_minimums"] for c in comps)
    return {"protocol_sha256": sha or protocol_sha256(), "independent_periods": ip,
            "macro_episodes_touched": macro_touched([(o + 1, o + h) for o in origins if o + h <= last], macro),
            "components": comps, "pass_possible": possible}


# --------------------------------------------------------------------------- registration check


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def required_cap(metric: str, level: str) -> str | None:
    """The D-211 cap a margin may not exceed without approval, from the test's metric and level."""
    if metric == "wis":
        return {"county": "wis_county", "state": "wis_state", "retrocast": "wis_retrocast"}.get(level)
    if metric == "bias":
        return "bias" if level in ("county", "state", "retrocast") else None
    if metric == "coverage":
        return {"county": "coverage_points_county", "state": "coverage_points_state"}.get(level)
    return None


def sealed_ids(p: dict) -> set[str]:
    masked = set(p["sealing"]["masked_state_fips"])
    return set(p["sealing"]["sealed_cases"]) | {e["id"] for e in p["reform_episode_catalog"]["episodes"]
                                                if e["status"] == "sealed" or masked & set(_states(e["states"]))}


def check_registration(reg: dict, protocol: dict | None = None, root: Path = ROOT) -> list[str]:
    """Errors that keep a registration from being in force under protocol v2 (empty list = passes). Without an explicit
    `protocol`, a registration is checked against the protocol version and SHA-256 it cites (D-294)."""
    if not isinstance(reg, dict):
        return ["a registration is a JSON object"]
    if protocol is None or (reg.get("protocol_version") not in (None, protocol.get("version"))):
        found = cited_protocol(reg, root)
        if found is None:
            return [f"cites protocol version {reg.get('protocol_version')} with SHA-256 {reg.get('protocol_sha256')}: "
                    f"neither validation/protocol_v2.json nor an archived protocol in {ARCHIVE_DIR}/ matches"]
        p, p_sha = found
    else:
        p, p_sha = protocol, protocol_sha256(root)
    sch = p["registration_schema"]
    errs = [f"missing `{k}`" for k in sch["required"] if k not in reg]
    for k, t in (("test_set", dict), ("holdout", dict), ("margins", dict), ("development", dict),
                 ("noninferiority", list), ("place_specific_exceptions", list), ("scoreboards", list)):
        if k in reg and not isinstance(reg[k], t):
            errs.append(f"`{k}` must be a {'JSON object' if t is dict else 'list'}")
            reg = {**reg, k: t()}
    if reg.get("protocol") != PROTOCOL_PATH:
        errs.append(f"`protocol` must be {PROTOCOL_PATH}")
    if reg.get("protocol_version") != p["version"]:
        errs.append(f"`protocol_version` must be {p['version']}")
    if "protocol_sha256" in reg and reg["protocol_sha256"] not in {p_sha, *p["superseded_hashes"]}:
        errs.append("`protocol_sha256` does not match the protocol version it cites (validation/protocol_v2.json or its archive)")
    m = re.fullmatch(r"E-(\d+)", str(reg.get("experiment", "")))
    if not m or int(m.group(1)) < int(p["first_v2_experiment"][2:]):
        errs.append(f"`experiment` must be an E-id from {p['first_v2_experiment']} on")
    labels = ("historical_forecast", "conditional_hindcast", "sensitivity_test")
    label = reg.get("label") if isinstance(reg.get("label"), str) else None
    if label not in labels:
        errs.append("`label` must be historical_forecast, conditional_hindcast or sensitivity_test")
    paths = reg.get("supplied_paths") or []
    if not isinstance(paths, list):
        errs.append("`supplied_paths` is a list")
        paths = []
    if label == "conditional_hindcast" and not paths:
        errs.append("a conditional hindcast lists its `supplied_paths`")
    if label in ("historical_forecast", "sensitivity_test") and paths:
        errs.append(f"a {label} supplies no realized path")
    if reg.get("vintage_label") not in p["labels"]["vintage_labels"]:
        errs.append("`vintage_label` must be strict or revised-history diagnostic")
    gate = reg.get("gate") if isinstance(reg.get("gate"), str) else None
    if gate not in sch["gates"]:
        errs.append(f"`gate` must be one of {sch['gates']}")
    if label == "sensitivity_test" and gate != "report_only":
        errs.append("a sensitivity test is report_only: no scoreboard result or adoption verdict")
    boards = set(x for x in reg.get("scoreboards", []) if isinstance(x, str))
    if not boards or not boards <= {"A", "B"}:
        errs.append("`scoreboards` lists A and/or B")
    gating = reg.get("gating", ["A"])
    if not isinstance(gating, list) or not set(gating) <= boards:
        errs.append("`gating` scoreboards must be among `scoreboards`")
    if not isinstance(reg.get("seed"), int) or isinstance(reg.get("seed"), bool):
        errs.append("`seed` is an integer")
    blind = reg.get("blind_test") == "P9"
    masked = set(p["sealing"]["masked_state_fips"])
    sealed = sealed_ids(p)
    ts = reg.get("test_set", {})
    errs += [f"test_set: missing `{k}`" for k in sch["test_set_required"] if k not in ts]
    if ts and not (isinstance(ts.get("origins"), list) and ts["origins"] and all(isinstance(o, int) and not isinstance(o, bool) for o in ts["origins"])):
        errs.append("test_set: `origins` is a non-empty list of years")
    if "state_fips" in ts:
        if not isinstance(ts["state_fips"], list) or not ts["state_fips"]:
            errs.append("test_set: `state_fips` lists the scored states")
        elif masked & set(_states(ts["state_fips"])) and not blind:
            errs.append("test_set: scores a masked state (WA, NC, MI, MT); only a P9 blind test may (D-157)")
        if isinstance(ts["state_fips"], list) and not blind:
            need = {c["geoid"] for c in p["sealing"].get("sealed_counties", []) if c["geoid"][:2] in set(_states(ts["state_fips"]))}
            have = set(ts.get("excluded_counties") or []) if isinstance(ts.get("excluded_counties", []), list) else set()
            if need - have:
                errs.append(f"test_set: scores a state with sealed counties {sorted(need - have)}; list them in `excluded_counties` (D-294)")
    if not isinstance(ts.get("groups", {}), dict):
        errs.append("test_set: `groups` is a JSON object")
    else:
        for k, g in (ts.get("groups") or {}).items():
            if not isinstance(g, dict):
                errs.append(f"test_set group {k}: a JSON object")
                continue
            errs += [f"test_set group {k}: missing `{f}`" for f in sch["group_required"] if f not in g]
    ho = reg.get("holdout", {})
    errs += [f"holdout: missing `{k}`" for k in sch["holdout_required"] if k not in ho]
    if ho and ho.get("unit") not in sch["holdout_units"]:
        errs.append(f"holdout: `unit` must be one of {sch['holdout_units']}")
    if not isinstance(ho.get("states", []), list):
        errs.append("holdout: `states` is a list")
    cat = {e["id"]: e for e in p["reform_episode_catalog"]["episodes"]}
    eps = [e for e in ho.get("episodes", [])] if isinstance(ho.get("episodes", []), list) else []
    if not isinstance(ho.get("episodes", []), list):
        errs.append("holdout: `episodes` is a list")
    held = [e.get("id") for e in eps if isinstance(e, dict)]
    if len(held) != len(set(held)):
        errs.append("holdout: an episode is listed twice")
    statewide = set()
    for e in eps:
        if not isinstance(e, dict):
            errs.append("holdout: each episode is a JSON object")
            continue
        errs += [f"holdout episode {e.get('id')}: missing `{f}`" for f in sch["episode_required"] if f not in e]
        if not isinstance(e.get("states"), list):
            errs.append(f"holdout episode {e.get('id')}: `states` is a list of state FIPS codes")
        ry = e.get("reform_year")
        if not isinstance(e.get("post_years"), list) or not all(isinstance(y, int) and isinstance(ry, int) and y > ry for y in e.get("post_years") or [0]):
            errs.append(f"holdout episode {e.get('id')}: `post_years` are years after `reform_year`")
        known = cat.get(e.get("id"))
        if known and known["status"] != e.get("status"):
            errs.append(f"holdout episode {e.get('id')}: status {e.get('status')} differs from the catalog's {known['status']}")
        if known and known["reform_year"] != ry:
            errs.append(f"holdout episode {e.get('id')}: reform year {ry} differs from the catalog's {known['reform_year']}")
        if e.get("status") == "tuning":
            errs.append(f"holdout episode {e.get('id')}: a tuning case is development data forever")
        if e.get("status") == "seen" or (known and known["status"] == "seen"):
            errs.append(f"holdout episode {e.get('id')}: its outcomes were read in development (seen, D-294); it can never be held out")
        if (e.get("status") == "sealed" or e.get("id") in sealed or masked & set(_states(e.get("states")))) and not blind:
            errs.append(f"holdout episode {e.get('id')}: sealed or masked; only a P9 blind test may hold it")
        if e.get("market") == "state":
            statewide |= set(_states(e.get("states")))
    if ho.get("unit") == "state":
        statewide |= set(_states(ho.get("states")))
    nis = reg.get("noninferiority", [])
    if gate == "response_layer":
        if ho.get("unit") != "reform_episode" or not held:
            errs.append("response_layer: the holdout unit is whole reform episodes, listed")
        if reg.get("place_specific_exceptions") != []:
            errs.append("response_layer: `place_specific_exceptions` must be an empty list (no place-specific exceptions)")
        have = {(n.get("subset"), n.get("metric"), n.get("level")) for n in nis if isinstance(n, dict)}
        for need in p["response_gate"]["required_noninferiority"]:
            if tuple(need) not in have:
                errs.append(f"response_layer: a no-harm (non-inferiority) test on {need[0]} {need[1]} at {need[2]} level")
    dev = reg.get("development", {})
    if "episodes" not in dev or "states" not in dev or not isinstance(dev.get("episodes"), list) or not isinstance(dev.get("states"), list):
        errs.append("`development` declares its `episodes` and `states` (lists)")
    else:
        if set(dev["episodes"]) & set(held):
            errs.append("development and holdout share an episode")
        if set(dev["episodes"]) & sealed:
            errs.append("development uses a sealed case (never allowed)")
        if set(_states(dev["states"])) & masked:
            errs.append("development uses a masked state (WA, NC, MI, MT; never allowed)")
        if set(dev.get("counties") or []) & {c["geoid"] for c in p["sealing"].get("sealed_counties", [])}:
            errs.append("development uses a sealed county (never allowed, D-294)")
        if set(_states(dev["states"])) & statewide:
            errs.append("development and holdout share a state held out whole")
    for e in reg.get("scoreboard_b_estimates") or []:
        if isinstance(e, dict) and (e.get("episode") in sealed or e.get("id") in sealed
                                    or masked & set(_states(e.get("states")))) and not blind:
            errs.append(f"scoreboard B estimate {e.get('episode', e.get('id'))}: sealed or masked; only a P9 blind test may use it")
    if reg.get("blind_test") not in (None, "P9"):
        errs.append("`blind_test` is \"P9\" or absent")
    if dev.get("uses_sealed_or_locked", False):
        errs.append("development uses sealed or locked data (never allowed)")
    allowed_exc = {"statute_scope", "sealing", "holdout", "data_gap"}
    for x in reg.get("place_specific_exceptions") or []:
        if not isinstance(x, dict) or x.get("category") not in allowed_exc:
            errs.append(f"place-specific exception {x}: only {sorted(allowed_exc)} (D-136)")
    caps = p["noninferiority"]["margin_caps"]
    margins = reg.get("margins", {})
    if gate in ("response_layer", "noninferiority") and not nis:
        errs.append("a gated registration declares its non-inferiority tests")
    subsets_ok = set(p["scoreboards"]["A"]["subsets"])
    for n in nis:
        if not isinstance(n, dict):
            errs.append("each non-inferiority test is a JSON object")
            continue
        errs += [f"non-inferiority {n.get('id')}: missing `{f}`" for f in sch["noninferiority_required"] if f not in n]
        if n.get("metric") not in NI_STATS:
            errs.append(f"non-inferiority {n.get('id')}: `metric` one of {NI_STATS}")
        if n.get("subset") not in subsets_ok:
            errs.append(f"non-inferiority {n.get('id')}: `subset` one of {sorted(subsets_ok)}")
        mg = margins.get(n.get("margin")) if isinstance(n.get("margin"), str) else None
        if not isinstance(mg, dict):
            errs.append(f"non-inferiority {n.get('id')}: `margin` must name a declared entry of `margins`")
            continue
        if not _num(mg.get("value")) or mg["value"] <= 0:
            errs.append(f"margin {n['margin']}: a positive number")
        want_scale = "relative" if n.get("metric") == "wis" else "absolute"
        if mg.get("scale") != want_scale:
            errs.append(f"margin {n['margin']}: scale {want_scale} for {n.get('metric')} (coverage in points, bias in log points)")
        cap = required_cap(n.get("metric"), n.get("level"))
        if cap is None:
            errs.append(f"non-inferiority {n.get('id')}: `level` county, state or retrocast (no coverage cap for retrocasts)")
        elif _num(mg.get("value")) and mg["value"] > caps[cap] and not (mg.get("justification") and mg.get("approved_by")):
            errs.append(f"margin {n['margin']}: above the D-211 cap {cap} = {caps[cap]} without justification and approved_by")
    if gate == "cross_section" or ts.get("design") == CROSS_SECTION:
        errs += check_cross_section(reg, p)
    if "eligible_lot_test" in reg:
        errs += check_eligible_lot_test(reg, p)
    if "adequacy" in reg:
        try:
            fresh = adequacy(reg, p, p_sha)
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            errs.append(f"adequacy could not be recomputed: {e}")
        else:
            stored = reg["adequacy"]
            if not isinstance(stored, dict) or stored.get("pass_possible") != fresh["pass_possible"] or \
                    stored.get("components") != fresh["components"]:
                errs.append("`adequacy` does not match the recomputed check (run `adequacy --write` before registering)")
            if fresh["pass_possible"] is False:
                bad = [c["component"] for c in fresh["components"] if not c["can_meet_minimums"]]
                errs.append(f"adequacy: a PASS is impossible ({', '.join(bad)} below the minimum counts); "
                            "this test could only end INSUFFICIENT EVIDENCE")
    return errs


def check_cross_section(reg: dict, p: dict) -> list[str]:
    """Version 2.4 (D-389): the fields a one-period cross-section with state clusters must declare."""
    if "cross_section" not in p:
        return ["gate cross_section needs protocol version 2.4 or later"]
    errs = []
    ts = reg.get("test_set") if isinstance(reg.get("test_set"), dict) else {}
    if ts.get("design") != CROSS_SECTION:
        errs.append(f"cross_section: test_set.design must be {CROSS_SECTION!r}")
    if reg.get("gate") != "cross_section":
        errs.append("cross_section: the gate is \"cross_section\"")
    if len(ts.get("origins") or []) != 1 or ts.get("horizon_years") != 1:
        errs.append("cross_section: one origin and horizon_years 1 (one outcome period)")
    tr = ts.get("tranches")
    if tr is not None:
        if not isinstance(tr, dict) or not tr:
            errs.append("cross_section: test_set.tranches maps each tranche to its states, rows and groups")
        else:
            seen: dict[str, str] = {}
            for k, t in tr.items():
                if not isinstance(t, dict) or not isinstance(t.get("state_fips"), list) or "rows" not in t:
                    errs.append(f"cross_section: tranche {k} lists state_fips and rows")
                    continue
                for st in _states(t["state_fips"]):
                    if st in seen:
                        errs.append(f"cross_section: state {st} is in tranches {seen[st]} and {k}")
                    seen[st] = k
    comps = (reg.get("cross_section_test") or {}).get("components") if isinstance(reg.get("cross_section_test"), dict) else None
    if not isinstance(comps, list) or not comps:
        errs.append("cross_section: cross_section_test.components lists the test's components")
    else:
        for c in comps:
            if not isinstance(c, dict) or not all(k in c for k in ("id", "metric", "gating", "rule")) or not isinstance(c.get("gating"), bool):
                errs.append(f"cross_section: component {c if not isinstance(c, dict) else c.get('id')} needs id, metric, gating (true or false) and rule")
        if not any(isinstance(c, dict) and c.get("gating") is True for c in comps):
            errs.append("cross_section: at least one gating component")
    return errs


# --------------------------------------------------------------------------- eligible-lot count accuracy (version 2.2)


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    """Wilson score interval for k successes in n trials (95% by default)."""
    if n <= 0:
        return 0.0, 1.0
    ph = k / n
    den = 1 + z * z / n
    mid = (ph + z * z / (2 * n)) / den
    half = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return max(0.0, mid - half), min(1.0, mid + half)


def check_eligible_lot_test(reg: dict, p: dict) -> list[str]:
    """Errors in a registration's `eligible_lot_test` (version 2.2, D-297): the components, their gating flags and
    thresholds must be the protocol's, and every judgment value must have low <= central <= high."""
    spec = p.get("eligible_lot_test")
    if not spec:
        return [f"`eligible_lot_test` needs protocol version 2.2 or later (cited version {p.get('version')} has none)"]
    elt = reg["eligible_lot_test"]
    if not isinstance(elt, dict) or not isinstance(elt.get("components"), list):
        return ["`eligible_lot_test.components` is a list"]
    errs = []
    got = {c.get("id"): c for c in elt["components"] if isinstance(c, dict)}
    if set(got) != set(spec["components"]):
        errs.append(f"eligible_lot_test: components must be exactly {sorted(spec['components'])}")
    for cid, want in spec["components"].items():
        c = got.get(cid)
        if c is None:
            continue
        if c.get("gating") is not want["gating"]:
            errs.append(f"eligible_lot_test {cid}: gating must be {want['gating']}")
        th = {k: v for k, v in want.items() if k not in ("what", "gating")}
        if th and c.get("protocol_thresholds") != th:
            errs.append(f"eligible_lot_test {cid}: `protocol_thresholds` must equal the protocol's {th}")
    jv = reg.get("judgment_values")
    vals = jv.get("values") if isinstance(jv, dict) else None
    if not isinstance(vals, list) or not vals:
        errs.append("eligible_lot_test: `judgment_values.values` lists every judgment value with low, central and high (S1)")
    else:
        for v in vals:
            if not isinstance(v, dict) or not all(k in v for k in ("id", "low", "central", "high")):
                errs.append(f"judgment value {v.get('id') if isinstance(v, dict) else v}: needs id, low, central and high")
            elif all(_num(v[k]) for k in ("low", "central", "high")) and not v["low"] <= v["central"] <= v["high"]:
                errs.append(f"judgment value {v['id']}: low <= central <= high")
    return errs


def eligible_lot_result(results: dict, protocol: dict | None = None) -> dict:
    """Score the eligible-lot components (version 2.2) from counts and shares, never from a registration's own claims.
    results: {"A1": {step: {"checked": n, "correct": k}}, "A2": {step: {"checked": n, "missed": m}},
              "A3": {proxy: [{"measured", "p10", "p50", "p90"}]}, "A4": [{"measured", "p10", "p50", "p90"}]}.
    A missing component is INSUFFICIENT EVIDENCE."""
    spec = (protocol or load_protocol())["eligible_lot_test"]["components"]
    out: dict[str, dict] = {}
    s1 = spec["A1"]
    steps = {}
    for step, r in (results.get("A1") or {}).items():
        n, k = r["checked"], r["correct"]
        lo = wilson(k, n)[0]
        steps[step] = {"n": n, "point": round(k / n, 4) if n else None, "wilson95_lower": round(lo, 4),
                       "result": INSUFFICIENT if n < s1["min_lots"] else
                       PASS if k / n >= s1["point_min"] and lo >= s1["wilson95_lower_min"] else FAIL}
    out["A1"] = {"steps": steps, "result": combine([x["result"] for x in steps.values()]) if steps else INSUFFICIENT}
    s2 = spec["A2"]
    steps = {}
    for step, r in (results.get("A2") or {}).items():
        n, m = r["checked"], r["missed"]
        hi = wilson(m, n)[1]
        steps[step] = {"n": n, "rate": round(m / n, 4) if n else None, "wilson95_upper": round(hi, 4),
                       "result": INSUFFICIENT if n == 0 else PASS if m / n <= s2["rate_max"] and hi <= s2["wilson95_upper_max"] else FAIL}
    out["A2"] = {"steps": steps, "result": combine([x["result"] for x in steps.values()]) if steps else INSUFFICIENT}
    s3 = spec["A3"]
    proxies = {}
    for proxy, rows in (results.get("A3") or {}).items():
        n = len(rows)
        cov = sum(r["p10"] <= r["measured"] <= r["p90"] for r in rows) / n if n else None
        mae = sum(abs(r["measured"] - r["p50"]) for r in rows) / n if n else None
        cap = s3["mae_max_hoa"] if proxy == "hoa" else s3["mae_max"]
        proxies[proxy] = {"n": n, "coverage80": cov, "mae": mae,
                          "result": INSUFFICIENT if n < s3["min_counties"] else
                          PASS if s3["coverage80"][0] <= cov <= s3["coverage80"][1] and mae <= cap else FAIL}
    out["A3"] = {"proxies": proxies, "result": combine([x["result"] for x in proxies.values()]) if proxies else INSUFFICIENT}
    s4 = spec["A4"]
    rows = results.get("A4") or []
    n = len(rows)
    if n < s4["min_counties"]:
        out["A4"] = {"n": n, "result": INSUFFICIENT}
    else:
        mal = median([abs(math.log(r["p50"] / r["measured"])) for r in rows])
        cov = sum(r["p10"] <= r["measured"] <= r["p90"] for r in rows) / n
        out["A4"] = {"n": n, "median_abs_log_ratio": mal, "coverage80": cov,
                     "result": PASS if mal <= s4["median_abs_log_ratio_max"] and s4["coverage80"][0] <= cov <= s4["coverage80"][1] else FAIL}
    gating = [c for c, w in spec.items() if w["gating"]]
    return {"components": out, "result": combine([out[c]["result"] for c in gating])}


# --------------------------------------------------------------------------- repository scan


def registration_files(root: Path = ROOT, protocol: dict | None = None) -> list[str]:
    """Every registration file protocol v2 covers: validation/registrations/*.json and any other *prereg*.json or
    *registration*.json under validation/ that is not a pre-v2 registration or a timestamp proof. Episode-search
    registrations (validation/episode_search/, D-300) register a search of legal records, not an experiment, so they
    are not covered."""
    p = protocol or load_protocol(root)
    old = set(p["pre_v2_registrations"])
    out = set()
    for f in (root / "validation").rglob("*.json"):
        rel = f.relative_to(root).as_posix()
        name = f.name
        if rel.startswith("validation/episode_search/"):
            continue
        if rel.startswith("validation/registrations/") or (("prereg" in name or "registration" in name)
                                                           and not name.endswith("_timestamp.json")):
            if rel not in old:
                out.add(rel)
    return sorted(out)


NESTED_KEY = "registration_v2"


def registration_of(doc):
    """The v2 registration a file carries: the whole file, or, for a fresh-case pre-registration (prereg.json, whose
    top-level `label` is D-083's "fresh"), its `registration_v2` object (D-270). A file without that object is checked
    whole, so nesting cannot hide a file from the check."""
    return doc[NESTED_KEY] if isinstance(doc, dict) and isinstance(doc.get(NESTED_KEY), dict) else doc


# D-409: registrations by kind. Protocol v2's schema is for forecast pre-registrations (a candidate against a benchmark
# over origins). A one-time evidence check, scored once, has no candidate or benchmark; it is checked against its own
# rules instead (check_evidence_registration). Each one is listed by path with the reason; every other registration is
# a forecast pre-registration and meets the full schema.
EVIDENCE_CHECKS = {
    "validation/registrations/e194_registration.json": "E-194: the Market lens's five-year balance against later real rent growth on fresh counties, scored once (D-397)",
}


def check_evidence_registration(reg: dict, root: Path = ROOT) -> list[str]:
    """An evidence check's own rules: it names its experiment, the protocol file and its SHA-256; its test set is a
    county pool built through the guard calls (pipeline.sealed.is_sealed in any year 2010 to 2025 and
    pipeline.crossval.locked), with the dropped counts recorded and equal to the pool file's; and no county of the
    pool is sealed in any of those years (checked here through pipeline.sealed.is_sealed)."""
    from pipeline import sealed
    errs = []
    if not re.fullmatch(r"E-\d+", str(reg.get("experiment", ""))):
        errs.append("missing `experiment`")
    if reg.get("protocol") != PROTOCOL_PATH or not re.fullmatch(r"[0-9a-f]{64}", str(reg.get("protocol_sha256", ""))):
        errs.append(f"`protocol` must be {PROTOCOL_PATH} with its `protocol_sha256`")
    for k in ("measure", "outcome", "test", "holdout", "guards", "scoring"):
        if k not in reg:
            errs.append(f"missing `{k}`")
    ts = reg.get("test_set") or {}
    rule = str(ts.get("pool_rule", ""))
    if "pipeline.sealed.is_sealed" not in rule or "pipeline.crossval.locked" not in rule:
        errs.append("test_set: `pool_rule` must drop counties through pipeline.sealed.is_sealed and pipeline.crossval.locked")
    pool_rel = ts.get("pool_file")
    if not pool_rel or not (root / pool_rel).is_file():
        return errs + ["test_set: `pool_file` missing or not found"]
    pool = json.loads((root / pool_rel).read_text())
    if pool.get("experiment") != reg.get("experiment"):
        errs.append(f"test_set: {pool_rel} is for {pool.get('experiment')}")
    if ts.get("dropped") != pool.get("dropped") or not {"sealed", "locked"} <= set(pool.get("dropped") or {}):
        errs.append("test_set: the dropped counts (sealed, locked) must be recorded and equal the pool file's")
    counties = [str(c) for c in pool.get("counties", [])]
    if ts.get("rows") != len(counties) or pool.get("kept") != len(counties):
        errs.append("test_set: `rows` must equal the pool's county count")
    bad = sorted({c for c in counties for y in range(2010, 2026) if sealed.is_sealed(c, y)})
    if bad:
        errs.append(f"test_set: sealed counties in the pool: {bad}")
    return errs


# D-538: a forecast log registered as a test (scored once per item as each Census annual file is posted, after the
# submission). It has no candidate, origins or holdout episodes, so it is checked against its own rules instead
# (check_forecast_log_registration). Each one is listed by path with the reason.
FORECAST_LOGS = {
    "validation/registrations/e202_registration.json": "E-202: the published current-law state ranges scored against the Census annual state permit files as each is posted; nothing scored before submission (D-538)",
}
GUARD_IDS = ("G-A", "G-B", "G-C", "G-D", "G-E", "G-F", "G-G")


def check_forecast_log_registration(reg: dict, root: Path = ROOT) -> list[str]:
    """A forecast log's own rules: it names its experiment and is marked REGISTERED; its scorer code exists; it reads the
    append-only forecast ledger and its scoring terms; outcomes come only through pipeline.http; its test set names its
    exclusions, Montana among them; its pass bar states the gate; it carries all seven guards G-A to G-G; and scoring
    runs only on named branches, once per item."""
    errs = []
    if not re.fullmatch(r"E-\d+", str(reg.get("experiment", ""))):
        errs.append("missing `experiment`")
    if not str(reg.get("status", "")).startswith("REGISTERED"):
        errs.append("`status` must start with REGISTERED")
    code = (reg.get("scorer") or {}).get("code")
    if not code or not (root / code).is_file():
        errs.append("scorer: `code` missing or not found")
    fc = reg.get("forecasts") or {}
    if "validation/forecast_ledger.jsonl" not in str(fc.get("ledger", "")) or "validation/forecast_ledger_scoring.jsonl" not in str(fc.get("terms", "")):
        errs.append("forecasts: must read validation/forecast_ledger.jsonl and validation/forecast_ledger_scoring.jsonl")
    if "pipeline.http" not in str((reg.get("outcome_data") or {}).get("access", "")):
        errs.append("outcome_data: `access` must be only through pipeline.http")
    ts = reg.get("test_set") or {}
    if not ts.get("rule") or "Montana" not in str(ts.get("excluded", "")):
        errs.append("test_set: `rule` and `excluded` (naming Montana) are required")
    if not (reg.get("pass_bar") or {}).get("gate"):
        errs.append("pass_bar: missing `gate`")
    missing = [g for g in GUARD_IDS if g not in (reg.get("guards") or {})]
    if missing:
        errs.append(f"guards: missing {missing}")
    sc = reg.get("scoring") or {}
    if not sc.get("branches") or not sc.get("once"):
        errs.append("scoring: `branches` and `once` are required")
    return errs


STRUCTURAL_KIND = "structural change, not a test"


def structural_problems(e: dict, root: Path = ROOT) -> list[str]:
    """D-439: an experiment of kind "structural change, not a test" is registered (with its timestamps) but carries no
    score: no validation or test role, no pass or fail decision, no score fields, no protocol registration and no result
    file. Anything that would score it must be registered as a test of its own."""
    errs = []
    if not e.get("registered"):
        errs.append("a structural change keeps its registration date (`registered`)")
    if e.get("role") in ("validation", "test"):
        errs.append(f"a structural change cannot have role {e['role']!r}")
    if str(e.get("decision", "")).lower() in ("pass", "fail", "insufficient evidence", "reject"):
        errs.append(f"a structural change carries no score (decision {e['decision']!r})")
    for k in ("protocol", "registration", "registration_sha256", "score", "verdict", "result"):
        if k in e:
            errs.append(f"a structural change carries no score field ({k})")
    n = str(e.get("id", ""))[2:]
    for rp in (root / f"validation/accuracy/e{n}/result.json", root / f"validation/accuracy/e{n}_result.json"):
        if rp.exists():
            errs.append(f"a structural change has a result file ({rp.relative_to(root)})")
    return errs


def scan(root: Path = ROOT) -> list[str]:
    """Errors across the repository: every covered registration file and every v2 experiment entry."""
    p = load_protocol(root)
    errs = []
    for rel in registration_files(root, p):
        try:
            reg = registration_of(json.loads((root / rel).read_text()))
        except json.JSONDecodeError:
            errs.append(f"{rel}: not valid JSON")
            continue
        if rel in FORECAST_LOGS:
            check = lambda r: check_forecast_log_registration(r, root)
        elif rel in EVIDENCE_CHECKS:
            check = lambda r: check_evidence_registration(r, root)
        else:
            check = lambda r: check_registration(r, None, root)
        errs += [f"{rel}: {e}" for e in check(reg)]
    first = int(p["first_v2_experiment"][2:])
    log = json.loads((root / "validation/experiments.json").read_text())
    for e in log["experiments"]:
        m = re.fullmatch(r"E-(\d+)", str(e.get("id", "")))
        if not m or int(m.group(1)) < first:
            continue
        if e.get("kind") == STRUCTURAL_KIND:  # D-439: a disclosed structural change, registered but never scored
            errs += [f"{e['id']}: {x}" for x in structural_problems(e, root)]
            continue
        if not (e.get("registered") or e.get("role") in ("validation", "test")):
            continue
        rel = e.get("registration")
        if rel in FORECAST_LOGS:  # D-538: checked against its own rules with the registration files above
            reg = registration_of(json.loads((root / rel).read_text()))
            if reg.get("experiment") != e["id"]:
                errs.append(f"{e['id']}: registration {rel} is for {reg.get('experiment')}")
            continue
        if e.get("protocol") != PROTOCOL_PATH or not rel:
            errs.append(f"{e['id']}: registered after D-243 without `protocol` ({PROTOCOL_PATH}) and `registration`")
            continue
        path = root / rel
        if not path.exists():
            errs.append(f"{e['id']}: registration {rel} not found")
            continue
        reg = registration_of(json.loads(path.read_text()))
        if reg.get("experiment") != e["id"]:
            errs.append(f"{e['id']}: registration {rel} is for {reg.get('experiment')}")
        if rel not in registration_files(root, p):
            errs += [f"{rel}: {x}" for x in check_registration(reg, None, root)]
    return errs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("adequacy")
    a.add_argument("draft")
    a.add_argument("--write", action="store_true", help="store the result in the draft's `adequacy` field")
    c = sub.add_parser("check")
    c.add_argument("registration")
    sub.add_parser("scan")
    args = ap.parse_args()
    if args.cmd == "adequacy":
        path = Path(args.draft)
        reg = json.loads(path.read_text())
        res = adequacy(reg)
        print(json.dumps(res, indent=1))
        if args.write:
            reg["adequacy"] = res
            path.write_text(json.dumps(reg, indent=1, ensure_ascii=False) + "\n")
        return 0 if res["pass_possible"] is not False else 1
    if args.cmd == "check":
        errs = check_registration(registration_of(json.loads(Path(args.registration).read_text())))
    else:
        errs = scan()
    for e in errs:
        print(f"FAIL {e}")
    print("protocol v2: " + ("ok" if not errs else f"{len(errs)} problem(s)"))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
