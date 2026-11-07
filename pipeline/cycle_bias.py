"""E-108b (D-146): baseline bias over the housing cycle, for criterion 4 of `make humming` (reported, not gating).

What:   Runs the held-out county back-test on start years 2005-2020 by the E-105 code path (cli/baseline-backtest.ts with
        early permits from data/asof/ca_adu_2017, range widths leave-one-origin-out from validation/baseline_backtest.json;
        sealed county-years dropped at load, D-087; production settings) and reports the median signed log error of
        five-year county totals, log((actual + 1) / (model median + 1)), + = model too low, overall and by county type,
        for each window:
          full cycle   start years 2005-2020 (every start year with five outcome years);
          bust         start years 2005-2009 (outcome windows 2006-2014: the crash and the trough);
          expansion    start years 2010-2019 (outcome windows 2011-2024);
          E-058 set    start years 2010-2014, 2016, 2018, 2019 (the existing criterion 4 figure, unchanged).
        Start year 2020 (outcomes 2021-2025) is in the full cycle only. Each figure has a state-cluster bootstrap 95%
        interval (2,000 replicates, seed 143; states drawn with replacement, all their counties and start years kept
        together), the rows, the states (independent cases) and the state x start-year folds.
        Check: the E-058 subset reproduces validation/baseline_benchmarks.json's model bias overall and by type exactly
        (three decimals); the script refuses to write otherwise.
Why:    Paul (2026-10-17): report bias over the full cycle and within each phase, keeping the existing figure visible,
        and state that the model does not anticipate cycle turns.
Output: validation/baseline_cycle_bias.json (aggregates only); the rows go to outputs/e108b/ (git-ignored).
Usage:  uv run --frozen python -m pipeline.cycle_bias [--rows <existing back-test output>]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import subprocess
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/e108b"
DEST = ROOT / "validation/baseline_cycle_bias.json"
EP = "data/asof/ca_adu_2017/permits_county_annual.parquet"
CAL = "validation/baseline_backtest.json"
ORIGINS = list(range(2005, 2021))
E058 = [2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019]
WINDOWS = {
    "full_cycle": {"label": "full cycle (start years 2005-2020)", "origins": ORIGINS},
    "bust": {"label": "bust phase (start years 2005-2009; outcomes 2006-2014)", "origins": list(range(2005, 2010))},
    "expansion": {"label": "expansion phase (start years 2010-2019; outcomes 2011-2024)", "origins": list(range(2010, 2020))},
    "e058_existing": {"label": "existing figure: E-058 start years 2010-2014, 2016, 2018, 2019 (unchanged; sets the status)", "origins": E058},
}
TYPES = ["rural", "suburban", "urban"]
REPS, SEED = 2000, 143
COMMAND = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, ORIGINS)), "--early-permits", EP,
           "--calibrate-from", CAL, "--loo", "--rows", "yes", "--row-decimals", "6", "--pre-d324"]  # --pre-d324: the freeze-3 rows file, as written (D-324)


def le(a: float, m: float) -> float:
    return math.log((a + 1) / (m + 1))


def cluster_median_ci(errs: list[float], states: list[str], key: str) -> list[float]:
    by: dict[str, list[float]] = {}
    for e, s in zip(errs, states):
        by.setdefault(s, []).append(e)
    groups = list(by.values())
    rng = random.Random(f"{SEED}|{key}")
    meds = []
    for _ in range(REPS):
        pool = [e for _j in range(len(groups)) for e in groups[rng.randrange(len(groups))]]
        meds.append(median(pool))
    meds.sort()
    q = lambda p: meds[min(len(meds) - 1, max(0, round(p * (len(meds) - 1))))]
    return [round(q(0.025), 3), round(q(0.975), 3)]


def summarise(rows: list[dict], key: str, upper: bool = False) -> dict:
    """upper: the back-test's median (upper middle of an even count, cli/baseline-backtest.ts), used for the E-058 window
    so it equals the published figure exactly (E-117: the urban subset's 630 rows sit at a rounding edge)."""
    errs = [le(r["a"], r["m"]) for r in rows]
    states = [r["s"] for r in rows]
    m = sorted(errs)[len(errs) // 2] if upper else median(errs)
    return {"median_signed_log_error": round(m, 3), "ci95_state_cluster": cluster_median_ci(errs, states, key),
            "n_rows": len(rows), "n_states": len(set(states)), "n_folds": len({(r["s"], r["o"]) for r in rows})}


def year_list(years: list[int]) -> str:
    """2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019 -> '2010–2014, 2016, 2018 and 2019'."""
    runs: list[list[int]] = []
    for y in sorted(years):
        if runs and y == runs[-1][-1] + 1:
            runs[-1].append(y)
        else:
            runs.append([y])
    parts = [f"{r[0]}–{r[-1]}" if len(r) > 1 else str(r[0]) for r in runs]
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def lean(v: float) -> str:
    """A median signed log error (+ = model too low) as the share the median county's total ran under or over the actual."""
    under = round(100 * (1 - math.exp(-v)))
    if under > 0:
        return f"about {under}% under the actual"
    over = round(100 * (math.exp(-v) - 1))
    return f"about {over}% over the actual" if over > 0 else "neither under nor over the actual: about 0%"


def disclosure(cyc: dict) -> str:
    """Paul (2026-10-19): wherever the baseline bias is disclosed, the expansion-period figure (the E-058 start years,
    which set humming criterion 4) and the full-cycle figure, each with its start years, from this file."""
    w = cyc["windows"]
    exp_, full, bust = w["e058_existing"], w["full_cycle"], w["bust"]
    return (f"In back-tests over expansion years (start years {year_list(exp_['start_years'])}, the E-058 back-test's), the no-reform baseline's median "
            f"county five-year total ran {lean(exp_['overall']['median_signed_log_error'])}; over the full housing cycle (start years "
            f"{year_list(full['start_years'])}), which includes the {year_list(bust['start_years'])} bust when it ran high, it ran "
            f"{lean(full['overall']['median_signed_log_error'])} (validation/baseline_cycle_bias.json, E-108b).")


def short_disclosure(cyc: dict) -> str:
    """The same two figures in one clause, for tables and notes."""
    w = cyc["windows"]
    return (f"the no-reform baseline's median county five-year total ran {lean(w['e058_existing']['overall']['median_signed_log_error'])} "
            f"in expansion-year back-tests (start years {year_list(w['e058_existing']['start_years'])}, the E-058 back-test's) and "
            f"{lean(w['full_cycle']['overall']['median_signed_log_error'])} over the full cycle (start years {year_list(w['full_cycle']['start_years'])}; "
            "validation/baseline_cycle_bias.json)")


CARD = ROOT / "validation/calibration_card.json"
CARD_WEAKNESS = "E-058 / E-105 / E-115 / E-117"
CARD_TAIL = (" The expansion lean comes from holding a county's recent level flat through a decade-long expansion that no county's "
             "own history anticipated; the same feature ran high in the downturn.")


def write_card(cyc: dict) -> None:
    """The calibration card's plain bias text (the cycle statement's `plain` and the known-weakness entry's opening),
    generated here whenever the cycle file is written (Paul, 2026-10-19)."""
    card = json.loads(CARD.read_text())
    text = disclosure(cyc)
    card["baseline_cycle_statement"]["plain"] = text
    for v in card.values():
        for x in v if isinstance(v, list) else []:
            if isinstance(x, dict) and x.get("id") == CARD_WEAKNESS:
                rest = x["disclosure"].split(CARD_TAIL, 1)
                if len(rest) != 2:
                    raise SystemExit(f"{CARD.relative_to(ROOT)}: {CARD_WEAKNESS} disclosure lacks its fixed tail")
                x["disclosure"] = text + CARD_TAIL + rest[1]
    CARD.write_text(json.dumps(card, indent=1, ensure_ascii=False) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", help="reuse an existing back-test output written by COMMAND")
    a = ap.parse_args()
    if a.rows:
        out = Path(a.rows)
    else:
        OUT.mkdir(parents=True, exist_ok=True)
        out = OUT / "backtest_2005_2020.json"
        p = subprocess.run([*COMMAND, "--out", str(out.relative_to(ROOT))], cwd=ROOT, capture_output=True, text=True)
        if p.returncode != 0:
            raise SystemExit(f"back-test failed:\n{p.stderr[-3000:]}")
    raw = out.read_bytes()
    bt = json.loads(raw)
    st = bt["settings"]
    if (st.get("origins") != ORIGINS or (st.get("calibration") or {}).get("file") != CAL or "leave-one-origin-out" not in (st.get("calibration") or {}).get("mode", "")
            or not (st.get("sealed_excluded") or {}).get("county_years_dropped")):
        raise SystemExit(f"{out}: not written by COMMAND (origins 2005-2020, {CAL} leave-one-origin-out, sealed county-years dropped)")
    rows = bt["rows"]
    got = {o for o in (r["o"] for r in rows)}
    windows = {}
    for w, spec in WINDOWS.items():
        sub = [r for r in rows if r["o"] in spec["origins"]]
        windows[w] = {"label": spec["label"], "start_years": sorted({r["o"] for r in sub}),
                      "overall": summarise(sub, f"{w}|all", w == "e058_existing"), **{t: summarise([r for r in sub if r["t"] == t], f"{w}|{t}", w == "e058_existing") for t in TYPES}}
    bb = json.loads((ROOT / "validation/baseline_benchmarks.json").read_text())
    want = {"overall": bb["all"]["forecasters"]["model"]["bias_median_signed"]} | {t: bb["by_type"][t]["forecasters"]["model"]["bias_median_signed"] for t in TYPES}
    have = {k: windows["e058_existing"][k]["median_signed_log_error"] for k in want}
    if have != want:
        raise SystemExit(f"E-058 subset does not reproduce validation/baseline_benchmarks.json: {have} vs {want}")
    bust, exp_, full = (windows[k]["overall"]["median_signed_log_error"] for k in ("bust", "expansion", "full_cycle"))
    doc = {
        "description": __doc__.split("\n\n")[0], "experiment": "E-108b", "decision": "D-146",
        "error": "log((actual + 1) / (model median + 1)) on five-year county totals; + = model too low; median over county x start-year rows",
        "phases": {k: v["label"] for k, v in WINDOWS.items()},
        "phase_note": "Start years define the phases: a start year's five-year outcome window follows it; 2020 is in the full cycle only. The phases' outcome windows overlap in 2011-2014 (2009 starts run 2010-2014, mostly recovery years). Range widths for every start year come from the E-058 rows whose outcome windows do not overlap it, so the 2005-2009 widths use later years' errors; the medians barely depend on them",
        "command": " ".join(COMMAND) + " --out <rows file>", "rows_file_sha256": hashlib.sha256(raw).hexdigest(),
        "start_years_scored": sorted(got), "sealed": bt["settings"].get("sealed_excluded"),
        "check_e058_reproduces_baseline_benchmarks": True,
        "statement": ("The baseline does not anticipate turns in the housing cycle: it ran high in the 2005–2009 bust and low in the "
                      f"2010s expansion; over the full cycle the bias is {full:+.3f} (median log error, + = model too low; "
                      f"bust {bust:+.3f}, expansion {exp_:+.3f})."),
        "windows": windows,
    }
    DEST.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    write_card(doc)
    print(doc["statement"])
    for w, v in windows.items():
        print(w, {k: (v[k]["median_signed_log_error"], v[k]["ci95_state_cluster"], v[k]["n_rows"], v[k]["n_states"]) for k in ["overall", *TYPES]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
