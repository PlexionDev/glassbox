"""E-107 step 1 (D-147): why do the placebos match the real effects? A diagnosis of the scored tuning retrocasts' effect
estimates (D-084), written before E-107 is pre-registered.

What:   For each scored case (California 2017, New Hampshire 2017, Minneapolis 2040, Houston 2013, Portland RIP,
        Austin HOME) it reads the committed effect estimate (validation/retrocasts/<case>/effect_estimation.json; New
        Hampshire has none) and the pre-reform series of the treated unit, and flags each candidate cause with a rule
        fixed here:
          small treated unit   pre-reform mean of the scored measure < 100 units a year (counting noise >= 10%);
          short post window    fewer than 4 post-reform years scored;
          few / poor donors    fewer than 19 pre-fit-eligible synthetic-control placebos (so p cannot reach 0.05),
                               or pre-RMSPE > 0.10 (D-084 (a)), or an interpolating fit (pre-RMSPE < 0.005 with at
                               least as many donors as fit years: the 2x pre-fit cut then empties the placebo set);
          noisy outcome        SD of the DiD pre-trend ATTs >= 0.25 log points (year-to-year noise of the treated
                               unit against its donors; the treated unit's own year-to-year SD is reported but not
                               used, since it carries the national cycle the donors remove);
          small effect         the model's expected effect on the scored measure (ln(1 + increment p50 / baseline
                               p50)) is below the minimal detectable effect MDE = (1.645 + 0.84) x sigma / sqrt(L)
                               (two-sided 10% test, 80% power; sigma = DiD pre-trend SD, L = post years). The MDE
                               treats years as independent, so it is a lower bound and the flag is conservative.
        Also reported: the DiD pre-trend check (b) and whether the treated statistic sits inside the placebo bulk.
Why:    Paul (2026-10-17): consider pooling, longer windows and larger donor pools for the placebo problem; the
        diagnosis says which of these can help in which case before anything is pre-registered.
Data:   committed effect_estimation.json files; pre-reform rows only (as-of builds for the cities; the national county
        table, sealed county-years dropped at load (D-087), for California and New Hampshire before 2017). No
        post-reform outcome is read that was not already in a committed score or effect estimate; no sealed row.
Output: validation/experiments/e107/diagnosis.json
Usage:  uv run python -m pipeline.e107_diagnosis
"""

from __future__ import annotations

import json
import math

import polars as pl

from pipeline.retrocast import ROOT
from pipeline.sealed import read_county_permits

OUT = ROOT / "validation/experiments/e107/diagnosis.json"
Z = 1.645 + 0.84  # two-sided 10% test, 80% power
RULES = {"small_treated_max_mean": 100, "short_window_min_years": 4, "placebo_min_for_p05": 19, "sc_rmspe_pre_max": 0.10,
         "interpolating_rmspe": 0.005, "noisy_sd_log": 0.25}

# Expected effect on the scored measure: the model's increment median over its baseline median (scored years), from
# each case's committed effect_estimation.json `model` block (New Hampshire: D-101's statewide figure, reported not
# scored). California's baseline is all permits while the estimate uses 1-unit permits; the increment is set against
# the synthetic counterfactual of 1-unit permits instead (BPS counts detached ADUs only partly: an upper bound).
CASES = {
    "ca_adu_2017": {"measure": "units_1", "asof": None, "state": "06", "pre": range(2007, 2017)},
    "nh_adu_2017": {"measure": "units_1", "asof": None, "state": "33", "pre": range(2005, 2017)},
    "mpls_2040_2019": {"measure": "units_24", "asof": ("mpls_2040_2019", "2743000"), "pre": range(2005, 2019)},
    "houston_lot_size_2013": {"measure": "units_1", "asof": ("houston_lot_size_2013", "4835000"), "pre": range(1997, 2012)},
    "portland_rip_2020": {"measure": "units_24", "asof": ("portland_rip_2020", "4159000"), "pre": range(2005, 2020)},
    "austin_home_2023": {"measure": "units_24", "asof": ("austin_home_2023", "4805000"), "pre": range(2005, 2023)},
}


def _sd(xs: list[float]) -> float:
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / max(1, len(xs) - 1))


def _treated_pre(cfg: dict) -> dict[int, float]:
    yrs = list(cfg["pre"])
    if cfg["asof"]:
        case, geoid = cfg["asof"]
        p = pl.read_parquet(ROOT / f"data/asof/{case}/permits_place_annual.parquet").filter(pl.col("geoid") == geoid)
        rows = {int(r["year"]): r for r in p.iter_rows(named=True)}
        f = (lambda r: float(r["units_1"])) if cfg["measure"] == "units_1" else (lambda r: float(r["units_2"] + r["units_34"]))
        return {y: f(rows[y]) for y in yrs if y in rows}
    p = read_county_permits(columns=["geoid", "year", "state_fips", "units_1"]).filter(
        (pl.col("state_fips") == cfg["state"]) & pl.col("year").is_between(yrs[0], yrs[-1]))
    return {int(y): float(v) for y, v in p.group_by("year").agg(pl.col("units_1").sum()).iter_rows()}


def _nh_did_pre() -> tuple[float, float]:
    """New Hampshire has no effect estimate: a state-level DiD pre-trend SD (NH total vs the mean of other states,
    base 2014–16, years 2005–2013; Oregon, California and the sealed counties' states left out) and NH's pre mean."""
    p = read_county_permits(columns=["geoid", "year", "state_fips", "units_1"]).filter(pl.col("year").is_between(2005, 2016))
    st = p.filter(~pl.col("state_fips").is_in(["06", "41", "26", "37", "53", "30"])).group_by("state_fips", "year").agg(pl.col("units_1").sum())
    s: dict[str, dict[int, float]] = {}
    for f, y, v in st.iter_rows():
        s.setdefault(f, {})[int(y)] = float(v)
    s = {k: v for k, v in s.items() if len(v) == 12 and min(v.values()) > 0}
    lg = {k: {y: math.log(x) for y, x in v.items()} for k, v in s.items()}
    base = lambda d: sum(d[y] for y in (2014, 2015, 2016)) / 3
    nh = lg.pop("33")
    att = [(nh[y] - base(nh)) - sum(d[y] - base(d) for d in lg.values()) / len(lg) for y in range(2005, 2014)]
    return _sd(att), max(abs(a) for a in att)


def diagnose_case(case: str) -> dict:
    cfg = CASES[case]
    pre = _treated_pre(cfg)
    yrs = sorted(pre)
    level = sum(pre.values()) / len(pre)
    own_sd = _sd([math.log1p(pre[b]) - math.log1p(pre[a]) for a, b in zip(yrs, yrs[1:])])
    f = ROOT / f"validation/retrocasts/{case}/effect_estimation.json"
    out: dict = {"case": case, "measure": {"units_1": "units in 1-unit buildings", "units_24": "units in 2–4 unit buildings"}[cfg["measure"]],
                 "treated_unit": "state (sum of counties)" if cfg.get("state") else "city",
                 "treated_pre_mean_units_per_year": round(level, 1), "treated_pre_years": [yrs[0], yrs[-1]],
                 "treated_own_yoy_sd_log": round(own_sd, 3)}
    if not f.exists():  # New Hampshire: no effect estimate (statewide law, no untreated towns)
        sigma, max_pre = _nh_did_pre()
        L = 2
        expected = math.log1p(471 / (level * L))  # D-101 statewide ADU median 2018–19 against two pre-mean years
        mde = Z * sigma / math.sqrt(L)
        out |= {"effect_estimate": "not run (D-101: statewide law, no untreated towns, no comparison series)",
                "post_years_scored": L, "donors": None, "sc_eligible_placebos": None, "sc_rmspe_pre": None,
                "did_pre_trend_sd": round(sigma, 3), "did_max_abs_pre": round(max_pre, 3), "did_b_pass": None,
                "expected_effect_log": round(expected, 3), "expected_effect_source": "D-101 statewide ADU median 471 over 2018–19 (reported, not scored) against New Hampshire's 2005–16 mean 1-unit permits x 2",
                "mde_log": round(mde, 3), "expected_over_mde": round(expected / mde, 2)}
    else:
        d = json.loads(f.read_text())
        name, v = next(iter(d["variants"].items()))
        sc, dd = v["synthetic_control"], v["did"]
        L = len(dd["post_att_scored"])
        fit_years = sc["fit_years"][1] - sc["fit_years"][0] + 1
        donors = d.get("donors") or d.get("control_counties")
        n_sc_donors = sc["placebo_space"]["n_run"]
        m = d["model"]
        inc_key = next(k for k in m if k.startswith(("adu_increment", "missing_middle_added", "min_lot_size_added")))
        base_key = next(k for k in m if k.startswith("baseline"))
        inc = m[inc_key]["p50"]
        base = sc["counterfactual_scored_units"] if case == "ca_adu_2017" else m[base_key]["p50"]
        expected = math.log1p(inc / base)
        sigma = dd["pre_trend_sd"]
        mde = Z * sigma / math.sqrt(L)
        out |= {"effect_estimate": d["result_label"], "variant_read": name, "post_years_scored": L,
                "donors": donors, "sc_donor_units": n_sc_donors, "sc_fit_years": fit_years,
                "sc_eligible_placebos": sc["placebo_space"]["n_eligible_prefit"], "sc_rmspe_pre": sc["rmspe_pre_index"],
                "sc_placebo_p": sc["placebo_space"]["p_restricted"], "did_placebo_p": dd["placebo"]["p_restricted"],
                "did_pre_trend_sd": sigma, "did_max_abs_pre": dd["max_abs_pre_trend"], "did_min_abs_post": dd["min_abs_post_att"],
                "did_b_pass": v["conditions"]["b_did_pretrend"]["pass"],
                "expected_effect_log": round(expected, 3),
                "expected_effect_source": f"model {inc_key} p50 {inc} / " + ("synthetic 1-unit counterfactual (upper bound: BPS counts ADUs partly)" if case == "ca_adu_2017" else f"{base_key} p50") + f" {round(base)}",
                "mde_log": round(mde, 3), "expected_over_mde": round(expected / mde, 2)}
        t = d.get("synthetic_placebo_time")
        out["fake_date_placebo_exceeds_treated"] = t["exceeds_treated"] if t else None
    flags = {
        "small_treated_unit": level < RULES["small_treated_max_mean"],
        "short_post_window": out["post_years_scored"] < RULES["short_window_min_years"],
        "few_or_poor_donors": None if out["sc_rmspe_pre"] is None else (
            out["sc_eligible_placebos"] < RULES["placebo_min_for_p05"] or out["sc_rmspe_pre"] > RULES["sc_rmspe_pre_max"]
            or (out["sc_rmspe_pre"] < RULES["interpolating_rmspe"] and out["sc_donor_units"] >= out["sc_fit_years"])),
        "noisy_outcome": out["did_pre_trend_sd"] >= RULES["noisy_sd_log"],
        "effect_small_relative_to_noise": out["expected_over_mde"] < 1,
    }
    if out["sc_rmspe_pre"] is None:
        flags["few_or_poor_donors"] = True  # no comparison series at all
    out["flags"] = flags
    out["causes"] = [k for k, x in flags.items() if x]
    out["what_could_help"] = _help(flags, out)
    return out


def _help(flags: dict, out: dict) -> list[str]:
    h = []
    if flags["short_post_window"]:
        h.append("longer post window (more outcome years)")
    if flags["few_or_poor_donors"]:
        h.append("larger donor pool (national counties) with preselected best-matching donors, so the fit neither fails nor interpolates")
    if flags["small_treated_unit"] or flags["noisy_outcome"]:
        h.append("pooling cases (noise averages down by about 1/sqrt(cases)); a larger treated unit (county) cuts counting noise but dilutes the effect")
    if flags["effect_small_relative_to_noise"]:
        h.append("nothing in the design can make a small effect large: pooling and longer windows lower the detectable effect only by about 1/sqrt(cases x years)")
    return h


def main() -> int:
    cases = [diagnose_case(c) for c in CASES]
    tally = {k: [c["case"] for c in cases if c["flags"][k]] for k in cases[0]["flags"]}
    doc = {"experiment": "E-107", "decision": "D-147", "step": "diagnosis before pre-registration",
           "question": "Why do placebo effects match the real ones (HUMMING criterion 7: 5 of 5 cases)?",
           "rules": RULES | {"mde": "(1.645 + 0.84) x DiD pre-trend SD / sqrt(post years); independent years (a lower bound)"},
           "cases": cases, "tally": tally,
           "reading": [
               "Every case has at least two causes; no single change covers all six.",
               "Effects genuinely small relative to noise: in five cases the model's own expected effect is below the minimal detectable effect (expected / MDE: Houston 0.21, New Hampshire 0.44, California 0.46, Austin 0.50, Minneapolis 0.90). Even a correct model would not separate from placebos there.",
               "Noisy outcomes: the city cases (DiD pre-trend SD 0.31 Portland, 0.37 Houston, 0.95 Minneapolis, 1.02 Austin log points); Minneapolis is also a small unit (18 units a year in 2–4 unit buildings).",
               "Donors: Portland, Houston and Austin fit by interpolation (pre-RMSPE 0.000–0.002 with more donors than fit years), so the D-084 2x pre-fit cut leaves few eligible placebos (Portland 4) and the ratio statistic is unstable; Minneapolis fits poorly (0.24); New Hampshire has no comparison series at all.",
               "Short windows: California, New Hampshire and Austin have 2 scored years.",
               "Portland is the one case with power (expected / MDE 2.95): its placebos match because the measured change is negative (no increase to detect), not because the test is weak.",
               "What pooling and longer windows can do: the MDE falls by about 1/sqrt(cases x years). ADU pool (California, New Hampshire) with 6–7 post years: expected / MDE about 0.45 x sqrt(2) x sqrt(3) = 1.1 at best; missing-middle pool: Austin cannot lengthen, Portland pulls the pooled effect down. Separation is therefore possible but not expected in either pool.",
           ],
           "implication_for_design": "Pool by reform type (equal case weights) so noise averages down; extend post windows where outcome years exist; draw donors from national counties with a fixed preselection of the best-matching donors (stops interpolation and the empty placebo set); keep the treated unit's placebos of the same kind (counties for city reforms, whole states for state laws) so pooling does not understate noise. Expected outcome stated before any run: separation is unlikely where the expected effect is below the detectable effect even after pooling."}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    for c in cases:
        print(c["case"], c["causes"], "expected/MDE", c["expected_over_mde"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
