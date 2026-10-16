"""Stage C second comparison (docs/TUNING-PROGRAM.md): the reform's estimated actual effect vs the model's, per case.

What:   Two estimators of a reform's effect on the scored permit series, each with placebo tests:
          - sibling-blend synthetic control: non-negative weights summing to 1 on donor places, fitted to the treated
            place's pre-reform series (each series indexed to its own pre-reform mean), giving a no-reform
            counterfactual after the reform; placebos in space (each donor treated in turn) and in time (a fake reform
            date inside the pre-period);
          - Callaway–Sant'Anna difference-in-differences (one treated cohort, never-treated donors, base period the
            last pre-reform year, outcome log(1 + units)): ATT by event time (an event study, with the pre-reform
            ATTs as the pre-trend check), turned into units through each treated unit's own level; placebo
            distribution from donors treated in turn.
        Then the comparison with the model: estimated no-reform counterfactual vs the model's baseline, and estimated
        effect vs the model's increment, over the scored years.
Cases:  ca_adu_2017 — California counties' 1-unit permits (BPS county table), reform 2017, effect over 2018–2019
          (the scored years, before the 2020 laws), donors: counties of other states except Oregon and New Hampshire
          (own ADU reforms in the window), Michigan (holds sealed Grand Rapids's county) and every sealed county.
        mpls_2040_2019 — Minneapolis units in 2–4 unit buildings: 2000–2018 from the as-of build, 2020–2024 only from
          the D-079 score record (2019 is left out: its region file also holds sealed Grand Rapids's year, D-078);
          donors: Northeast-region cities (the one BPS region holding no sealed place), full 2000–2024 records.
Why:    "Did the forecast contain what happened" (the score) does not say which part missed; comparing the estimated
        counterfactual and effect with the model's baseline and increment does (program §3 Stage C).
Output: validation/retrocasts/<case>/effect_estimation.json and event_study.svg
Usage:  uv run python -m pipeline.effect_estimation {ca_adu_2017|mpls_2040_2019}
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import polars as pl

from pipeline.retrocast import CASE_OUT, ROOT, _fetch, sealed_places

ITER = 600


# ---------------------------------------------------------------- estimators (pure Python, small problems)

def simplex_weights(y: list[float], X: list[list[float]], iters: int = ITER) -> list[float]:
    """min ||y − Σ w_j X_j||² over w ≥ 0, Σ w = 1 (Frank–Wolfe on the simplex). X: one series per donor."""
    J, T = len(X), len(y)
    w = [1.0 / J] * J
    for k in range(iters):
        fit = [sum(w[j] * X[j][t] for j in range(J)) for t in range(T)]
        r = [fit[t] - y[t] for t in range(T)]
        grad = [2 * sum(r[t] * X[j][t] for t in range(T)) for j in range(J)]
        s = min(range(J), key=lambda j: grad[j])
        d = [(1.0 if j == s else 0.0) - w[j] for j in range(J)]
        # exact line search for the quadratic along d
        Xd = [sum(d[j] * X[j][t] for j in range(J)) for t in range(T)]
        num = -sum(r[t] * Xd[t] for t in range(T))
        den = sum(v * v for v in Xd)
        gamma = max(0.0, min(1.0, num / den)) if den > 0 else 0.0
        if gamma == 0.0:
            break
        w = [w[j] + gamma * d[j] for j in range(J)]
    return w


def index_series(s: dict[int, float], pre: list[int]) -> dict[int, float] | None:
    m = sum(s[y] for y in pre) / len(pre)
    return {y: v / m for y, v in s.items()} if m > 0 else None


def synth(treated: dict[int, float], donors: dict[str, dict[int, float]], pre: list[int], post: list[int]) -> dict:
    ti = index_series(treated, pre)
    di = {k: v for k, v in ((k, index_series(s, pre)) for k, s in donors.items()) if v is not None}
    keys = sorted(di)
    w = simplex_weights([ti[y] for y in pre], [[di[k][y] for y in pre] for k in keys])
    cf = {y: sum(w[j] * di[keys[j]][y] for j in range(len(keys))) for y in pre + post}
    level = sum(treated[y] for y in pre) / len(pre)
    rmspe_pre = math.sqrt(sum((ti[y] - cf[y]) ** 2 for y in pre) / len(pre))
    rmspe_post = math.sqrt(sum((ti[y] - cf[y]) ** 2 for y in post) / len(post))
    return {"weights": {keys[j]: round(w[j], 4) for j in range(len(keys)) if w[j] > 0.005},
            "counterfactual_units": {y: round(cf[y] * level, 1) for y in post}, "actual_units": {y: treated[y] for y in post},
            "effect_units": round(sum(treated[y] - cf[y] * level for y in post), 1), "counterfactual_total": round(sum(cf[y] * level for y in post), 1),
            "rmspe_pre_index": round(rmspe_pre, 4), "rmspe_post_index": round(rmspe_post, 4), "post_pre_ratio": round(rmspe_post / rmspe_pre, 3) if rmspe_pre > 0 else None,
            "path_index": {y: [round(ti[y], 3), round(cf[y], 3)] for y in pre + post}}


def did(treated: dict[str, dict[int, float]], controls: dict[str, dict[int, float]], years: list[int], base: int | list[int], post: list[int]) -> dict:
    """Callaway–Sant'Anna with one cohort and never-treated controls: ATT(e) on log(1+y) against a base level — the mean
    of log(1+y) over the base years (the last pre-reform years; one year makes the base hostage to a single value)."""
    lg = lambda v: math.log1p(max(v, 0.0))
    bases = base if isinstance(base, list) else [base]
    def b(s: dict[int, float]) -> float:
        return sum(lg(s[y]) for y in bases) / len(bases)
    def mean_change(units: dict[str, dict[int, float]], y: int) -> float:
        return sum(lg(s[y]) - b(s) for s in units.values()) / len(units)
    att = {y: mean_change(treated, y) - mean_change(controls, y) for y in years if y not in bases}
    # In units: each treated unit's counterfactual = its base level carried by the controls' mean log change.
    cf = {y: sum(math.expm1(b(s) + mean_change(controls, y)) for s in treated.values()) for y in post}
    act = {y: sum(s[y] for s in treated.values()) for y in post}
    return {"att_log_by_year": {y: round(v, 4) for y, v in att.items()}, "counterfactual_units": {y: round(cf[y], 1) for y in post},
            "actual_units": act, "effect_units": round(sum(act[y] - cf[y] for y in post), 1), "counterfactual_total": round(sum(cf.values()), 1)}


def placebo_space(fn, donors: dict, n_max: int = 60) -> list[float]:
    """Each donor (up to n_max, in key order) treated in turn against the rest: the estimator's value for it."""
    out = []
    for k in sorted(donors)[:n_max]:
        rest = {j: v for j, v in donors.items() if j != k}
        try:
            out.append(fn(donors[k], rest, k))
        except (ZeroDivisionError, KeyError, TypeError):
            continue
    return out


def pctile(xs: list[float], v: float) -> float:
    """Share of placebo values at least as large in absolute value, the treated unit counted in (rank-based p-value)."""
    return round((1 + sum(1 for x in xs if abs(x) >= abs(v))) / (1 + len(xs)), 3)


# ---------------------------------------------------------------- charts (plain SVG)

def svg_event_study(title: str, att: dict[int, float], placebo: dict[int, list[float]], ref: int, path: Path) -> None:
    ys = sorted(att)
    lo = min(min(att.values()), min((min(v) for v in placebo.values() if v), default=0)) - 0.1
    hi = max(max(att.values()), max((max(v) for v in placebo.values() if v), default=0)) + 0.1
    W, H, L, B = 640, 300, 50, 40
    X = lambda y: L + (y - ys[0]) / max(1, ys[-1] - ys[0]) * (W - L - 20)
    Y = lambda v: H - B - (v - lo) / (hi - lo) * (H - B - 30)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="sans-serif" font-size="11">',
             f'<text x="{L}" y="18" font-size="13">{title}</text>',
             f'<line x1="{L}" y1="{Y(0):.1f}" x2="{W-20}" y2="{Y(0):.1f}" stroke="#999"/>',
             f'<line x1="{X(ref-0.5):.1f}" y1="30" x2="{X(ref-0.5):.1f}" y2="{H-B}" stroke="#bbb" stroke-dasharray="4 3"/>']
    for y in ys:
        p = sorted(placebo.get(y, []))
        if len(p) >= 10:
            a, b = p[len(p) // 20], p[(19 * len(p)) // 20]
            parts.append(f'<rect x="{X(y)-4:.1f}" y="{Y(b):.1f}" width="8" height="{max(1, Y(a)-Y(b)):.1f}" fill="#ddd"/>')
        parts.append(f'<circle cx="{X(y):.1f}" cy="{Y(att[y]):.1f}" r="3.5" fill="#1f4e79"/>')
        parts.append(f'<text x="{X(y)-12:.1f}" y="{H-B+15}">{y}</text>')
    parts.append(f'<text x="{L}" y="{H-8}">ATT on log(1 + permits) by year; grey bars: middle 90% of placebo (donor) estimates; dashed line: reform</text>')
    parts.append("</svg>")
    path.write_text("\n".join(parts) + "\n")


# ---------------------------------------------------------------- cases

def _sealed_counties() -> set[str]:
    out = set()
    for s in sealed_places():
        if s.get("geoid") == "2634000":
            out.add("26081")
    return out | {"53063", "37183", "37063", "26081"}  # Spokane, Wake, Durham, Kent counties (sealed cities' counties)


def ca_adu_2017() -> dict:
    years = list(range(2007, 2020))
    pre, post, base = list(range(2007, 2017)), [2018, 2019], [2014, 2015, 2016]
    p = pl.read_parquet(ROOT / "data/processed/permits_county_annual.parquet").filter(pl.col("year").is_between(2007, 2019))
    excl_states, excl_counties = {"41", "33", "26"}, _sealed_counties()
    p = p.filter(~pl.col("state_fips").is_in(list(excl_states)) & ~pl.col("geoid").is_in(list(excl_counties)))
    full = p.group_by("geoid").agg(n=pl.len(), m=pl.col("units_1").mean()).filter((pl.col("n") == len(years)) & (pl.col("m") >= 20))
    p = p.filter(pl.col("geoid").is_in(full["geoid"].to_list()))
    series: dict[str, dict[int, float]] = {}
    for g, y, u in p.select("geoid", "year", "units_1").iter_rows():
        series.setdefault(g, {})[int(y)] = float(u)
    treated = {g: s for g, s in series.items() if g.startswith("06")}
    controls = {g: s for g, s in series.items() if not g.startswith("06")}
    d = did(treated, controls, years, base, post)
    # placebo in space for DiD: each donor state treated in turn (its counties vs the rest)
    by_state: dict[str, dict[str, dict[int, float]]] = {}
    for g, s in controls.items():
        by_state.setdefault(g[:2], {})[g] = s
    placebo_att = {y: [] for y in years if y not in base}
    placebo_effect_share = []
    for st, cs in sorted(by_state.items()):
        rest = {g: s for g, s in controls.items() if g[:2] != st}
        r = did(cs, rest, years, base, post)
        for y, v in r["att_log_by_year"].items():
            placebo_att[y].append(v)
        placebo_effect_share.append(r["effect_units"] / max(1.0, r["counterfactual_total"]))
    # synthetic control at state level
    st_tot: dict[str, dict[int, float]] = {}
    for g, s in series.items():
        for y, v in s.items():
            st_tot.setdefault(g[:2], {}).setdefault(y, 0.0)
            st_tot[g[:2]][y] += v
    ca = st_tot.pop("06")
    sc = synth(ca, st_tot, pre, [2017, 2018, 2019])
    sc_scored = {"counterfactual_total": round(sum(sc["counterfactual_units"][y] for y in post), 1),
                 "effect_units": round(sum(ca[y] - sc["counterfactual_units"][y] for y in post), 1)}
    space = placebo_space(lambda t, rest, k: synth(t, rest, pre, [2017, 2018, 2019])["post_pre_ratio"] or 0.0, st_tot)
    fake = synth(ca, st_tot, list(range(2007, 2013)), [2013, 2014, 2015])
    pre_trend = {y: d["att_log_by_year"][y] for y in pre if y not in base}
    run = json.loads((ROOT / "outputs/retrocasts/ca_adu_2017/run_06.json").read_text())
    sy = run["score_years"]
    model = {"baseline_2018_2019": sy["baseline"], "adu_increment_net_2018_2019": sy["scenarios"]["adu_benchmark"]["increment_net"],
             "adu_gross_2018_2019": sy["scenarios"]["adu_benchmark"]["adu_permits_gross"],
             "note": "The model's baseline is all permits (units_total); the estimators use 1-unit permits, where detached ADUs are counted when BPS counts them at all (conversions are excluded by BPS definition), so the effect comparison is with the ADU increment, not the baseline level."}
    res = {"case": "ca_adu_2017", "outcome": "BPS 1-unit permits by county, 2007–2019", "treated_counties": len(treated), "control_counties": len(controls),
           "excluded": "Oregon and New Hampshire (own ADU reforms), Michigan (sealed Grand Rapids's county), sealed cities' counties",
           "did": d | {"pre_trend_att": pre_trend, "max_abs_pre_trend": round(max(abs(v) for v in pre_trend.values()), 4)},
           "did_placebo_states": {"n": len(placebo_effect_share), "treated_effect_share": round(d["effect_units"] / d["counterfactual_total"], 4),
                                  "share_of_placebos_as_large": pctile(placebo_effect_share, d["effect_units"] / d["counterfactual_total"])},
           "synthetic_control": sc | {"scored_years": sc_scored}, "synthetic_placebo_space": {"n": len(space), "treated_post_pre_ratio": sc["post_pre_ratio"],
                                                                                           "share_of_placebos_as_large": pctile(space, sc["post_pre_ratio"] or 0)},
           "synthetic_placebo_time": {"fake_reform": 2013, "post_pre_ratio": fake["post_pre_ratio"], "effect_units_2013_2015": fake["effect_units"]},
           "model": model}
    svg_event_study("California 2017 ADU laws: 1-unit permits, CA counties vs other states (base 2014–16)", d["att_log_by_year"],
                    placebo_att, 2017, CASE_OUT / "ca_adu_2017/event_study.svg")
    return res


def mpls_2040_2019() -> dict:
    from adapters.national import census_bps_place as bp
    case_dir = CASE_OUT / "mpls_2040_2019"
    score = json.loads((case_dir / "score.json").read_text())
    pre_years, post = list(range(2000, 2019)), list(range(2020, 2025))
    base = [2016, 2017, 2018]
    # Donor states with their own statewide 2–4 unit reforms in 2020–24 are left out (Maine LD 2003, Vermont HOME Act).
    reformed_states = {"23": "Maine LD 2003 (2–4 units, in effect 2023–24)", "50": "Vermont HOME Act (2023)"}
    asof = pl.read_parquet(ROOT / "data/asof/mpls_2040_2019/permits_place_annual.parquet").filter(pl.col("geoid") == "2743000")
    mpls = {int(r["year"]): float(r["units_2"] + r["units_34"]) for r in asof.iter_rows(named=True) if r["year"] >= 2000}
    mpls |= {int(y): float(v) for y, v in score["outcome_notes"]["by_year"].items()}  # D-079 rows only
    assert all(y in mpls for y in pre_years + post) and 2019 not in mpls
    # Donors: Northeast-region cities (no sealed place in that region), full 2000–2024 records, pre mean ≥ 10.
    if any(bp._region(s.get("state") or s["geoid"][:2])[1] == "ne" for s in sealed_places()):
        raise SystemExit("a Northeast place is sealed: donors would need another region")
    raw, _ = _fetch("bps_place_effect_ne", [(f"https://www2.census.gov/econ/bps/Place/Northeast%20Region/ne{y}a.txt", f"ne{y}a.txt") for y in range(2000, 2025)])
    donors: dict[str, dict[int, float]] = {}
    for y in range(2000, 2025):
        if y == 2019:
            continue
        for r in bp._rows(raw / f"ne{y}a.txt"):
            k = r["state_fips"] + r["bps_id"]
            donors.setdefault(k, {}).setdefault(y, 0.0)
            donors[k][y] += r["units_2"] + r["units_34"]
    yrs = pre_years + post
    donors = {k: s for k, s in donors.items() if k[:2] not in reformed_states and all(y in s for y in yrs) and sum(s[y] for y in pre_years) / len(pre_years) >= 10}
    pre_fit = list(range(2005, 2019))
    sc = synth({y: mpls[y] for y in yrs}, donors, pre_fit, post)
    d = did({"mpls": mpls}, donors, yrs, base, post)
    space_sc = placebo_space(lambda t, rest, k: synth(t, rest, pre_fit, post)["post_pre_ratio"] or 0.0, donors, n_max=len(donors))
    placebo_att = {y: [] for y in yrs if y not in base}
    placebo_eff = []
    mean_post = lambda r: sum(r["att_log_by_year"][y] for y in post) / len(post)
    for k in sorted(donors):
        rest = {j: v for j, v in donors.items() if j != k}
        r = did({k: donors[k]}, rest, yrs, base, post)
        for y, v in r["att_log_by_year"].items():
            placebo_att[y].append(v)
        placebo_eff.append(mean_post(r))
    fake = synth({y: mpls[y] for y in yrs}, donors, list(range(2005, 2014)), list(range(2014, 2019)))
    pre_trend = {y: d["att_log_by_year"][y] for y in range(2008, 2016)}
    run = json.loads((ROOT / "outputs/retrocasts/mpls_2040_2019/run_27.json").read_text())
    s24 = run["place"]["structure_2_4"]
    model = {"baseline_2020_2024": s24["baseline_five_year_total"], "missing_middle_added": s24["missing_middle_gross_units_added"],
             "parking": s24["parking_uplift_units"], "with_reform": s24["with_reform_five_year_total"]}
    actual = sum(mpls[y] for y in post)
    attribution = {"note": "Component medians do not add: baseline p50 + increment p50 = %d, while the with-reform median is %d; most of the scored miss (%d − %d) reflects the right skew of the combined forecast (the very wide city baseline range), not either component's centre." % (
        model["baseline_2020_2024"]["p50"] + model["missing_middle_added"]["p50"] + model["parking"]["p50"], model["with_reform"]["p50"], model["with_reform"]["p50"], actual)}
    for name, est in (("synthetic_control", sc), ("did_3yr_base", d)):
        cf = est["counterfactual_total"]
        attribution[name] = {"estimated_counterfactual": cf, "model_baseline_p50": model["baseline_2020_2024"]["p50"],
                             "baseline_gap_model_minus_estimate": round(model["baseline_2020_2024"]["p50"] - cf, 1),
                             "estimated_effect": round(actual - cf, 1), "model_increment_p50": model["missing_middle_added"]["p50"] + model["parking"]["p50"],
                             "effect_gap_model_minus_estimate": round(model["missing_middle_added"]["p50"] + model["parking"]["p50"] - (actual - cf), 1)}
    res = {"case": "mpls_2040_2019", "outcome": "units in 2–4 unit buildings, Minneapolis, BPS place files (2019 left out under D-078)",
           "rows_used": "Minneapolis 2000–2018 from the as-of build; 2020–2024 from score.json (D-079); Northeast-region donor cities 2000–2024 (no sealed place in that region); no Midwest file opened",
           "donors": len(donors), "actual_2020_2024": actual,
           "synthetic_control": sc, "synthetic_placebo_space": {"n": len(space_sc), "treated_post_pre_ratio": sc["post_pre_ratio"], "share_of_placebos_as_large": pctile(space_sc, sc["post_pre_ratio"] or 0)},
           "synthetic_placebo_time": {"fake_reform": 2014, "post_pre_ratio": fake["post_pre_ratio"], "effect_units_2014_2018": fake["effect_units"]},
           "did": d | {"pre_trend_att_2010_2017": pre_trend, "max_abs_pre_trend": round(max(abs(v) for v in pre_trend.values()), 4)},
           "did_placebo_space": {"n": len(placebo_eff), "treated_mean_post_att": round(mean_post(d), 4), "share_of_placebos_as_large": pctile(placebo_eff, mean_post(d))},
           "excluded_donor_states": reformed_states, "fit_window": "synthetic control fitted on 2005–2018 and evaluated on 2020–2024; 2019 is a gap year (D-078); difference-in-differences base = mean of 2016–2018",
           "model": model, "attribution": attribution}
    svg_event_study("Minneapolis 2040: units in 2–4 unit buildings vs Northeast cities (base 2016–18)", {y: v for y, v in d["att_log_by_year"].items() if y >= 2008},
                    {y: v for y, v in placebo_att.items() if y >= 2008}, 2020, case_dir / "event_study.svg")
    return res


def main() -> int:
    case = sys.argv[1]
    res = {"ca_adu_2017": ca_adu_2017, "mpls_2040_2019": mpls_2040_2019}[case]()
    (CASE_OUT / case / "effect_estimation.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k not in ("synthetic_control", "did")}, indent=1, ensure_ascii=False)[:4000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
