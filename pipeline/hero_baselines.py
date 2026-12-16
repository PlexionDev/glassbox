"""Publish current-law baselines for the hero prototype's national view (Paul, 2026-10-25): every state at production draws.

What:   Reads the production runs made at the model-freeze-3 tag for every state and DC (`node cli/run.ts --state <code>
        --sensitivity skip`: the published settings and seed, 5,000 draws; the sensitivity panel does not touch the
        baseline) and, for each state, the A13 all-states check run (`--live`, 1,000 draws, same settings and seed).
        1. Reproduction check: where a published run extract already exists (Pennsylvania, New Hampshire), the new run's
           run ID and baseline (P10, P50, P90 and every grid value it carries) must equal it exactly.
        2. Simulation-error check: the Monte Carlo standard error of each run's median, from its own percentile grid
           (order statistic: SE = 1 / (2 f(m) sqrt(n)), with the density at the median f(m) = 0.10 / (P55 - P45));
           a state is flagged when |median(5,000) - median(1,000)| > 3 x sqrt(SE(5,000)^2 + SE(1,000)^2). Both runs
           share a seed, so their draws are not independent and this bound is conservative (it flags less often).
        3. Writes, for every state not flagged and not already published, docs/generated/runs/<abbr>.json in the compact
           form of the published PA and NH extracts (run ID, state, reproduce block, forecast years, the baseline's
           five-year total; `_extract` with the full run's size and SHA-256), and the check record
           validation/hero/baseline_publish.json. Flagged states are not written.
Why:    One number per state across the app, at the published precision, with no model change.
Run:    uv run --frozen python -m pipeline.hero_baselines [--run] [--write] [--runs outputs/hero_baselines] [--check outputs/all_states]
        (make freeze-regenerate runs it with --run --write after the published run extracts, pipeline/freeze_regenerate.py)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "docs" / "generated" / "runs"
RECORD = ROOT / "validation" / "hero" / "baseline_publish.json"
FREEZE3_HASH = json.loads((ROOT / "validation" / "freeze_regeneration.json").read_text())["expected_model_code_sha256"]
# D-336 (Paul, 2026-11-07, "Adopt register"): the D-336 range layer changed model/src after the freeze-3 tag (freeze-3's
# medians unchanged), so the published runs are runs of the current model code; freeze-3's hash is kept in the record.


def _model_hash() -> str:
    from pipeline.freeze_regenerate import model_code_hash
    return model_code_hash(ROOT)


FREEZE_HASH = _model_hash()
CODE = {
    "AL": "01", "AK": "02", "AZ": "04", "AR": "05", "CA": "06", "CO": "08", "CT": "09", "DE": "10", "DC": "11", "FL": "12",
    "GA": "13", "HI": "15", "ID": "16", "IL": "17", "IN": "18", "IA": "19", "KS": "20", "KY": "21", "LA": "22", "ME": "23",
    "MD": "24", "MA": "25", "MI": "26", "MN": "27", "MS": "28", "MO": "29", "MT": "30", "NE": "31", "NV": "32", "NH": "33",
    "NJ": "34", "NM": "35", "NY": "36", "NC": "37", "ND": "38", "OH": "39", "OK": "40", "OR": "41", "PA": "42", "RI": "44",
    "SC": "45", "SD": "46", "TN": "47", "TX": "48", "UT": "49", "VT": "50", "VA": "51", "WA": "53", "WV": "54", "WI": "55",
    "WY": "56",
}
# D-536 follow-up 2: a held-back state (Montana, the sealed test; app/bundles.config.json held_back) is neither rerun nor
# opened here, so its sealed run files stay unread. Its committed extract is left as it is.
from tools.published_names import held_back_abbrs  # noqa: E402
CODE = {k: v for k, v in CODE.items() if k.lower() not in held_back_abbrs()}


def se_median(q: dict, n: int) -> float:
    g = q["quantiles"]
    return (g["p55"] - g["p45"]) / (0.2 * math.sqrt(n))


HELD_BACK = "MT"  # Montana: held back and sealed; never run, read or written here in any mode (D-535)


def state_codes(only: str | None) -> dict[str, str]:
    """The states this run covers: every state and DC but Montana, or the --only list. Montana is refused outright, and a
    default call leaves it out, so no call of this script runs, reads or writes Montana's run file or extract."""
    if only is None:
        return {k: v for k, v in CODE.items() if k != HELD_BACK}
    want = [s.strip().upper() for s in only.split(",") if s.strip()]
    if HELD_BACK in want:
        raise SystemExit("--only: Montana is held back and sealed; its run file is never read or written here")
    bad = [s for s in want if s not in CODE]
    if bad:
        raise SystemExit(f"--only: unknown states {bad}")
    return {s: CODE[s] for s in want}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="outputs/hero_baselines", help="folder with the 5,000-draw run_<code>.json files")
    ap.add_argument("--run", action="store_true", help="first make the 5,000-draw runs in --runs (cli/run.ts, 4 at a time)")
    ap.add_argument("--check", default="outputs/all_states", help="folder with the A13 all-states check runs (1,000 draws); "
                    "a state without one is not compared (recorded as such)")
    ap.add_argument("--write", action="store_true", help="write the extracts of the states not flagged")
    # D-424: the folder holding the published extracts the rerun is checked against (a check only; nothing is read from
    # it into an output). The freeze regeneration moves docs/generated/runs aside and passes its moved-aside copy, so the
    # record's published_reproduced reads the same in a rebuild from nothing as in place.
    ap.add_argument("--published", default=None, help="folder of the published extracts to compare with (default docs/generated/runs)")
    ap.add_argument("--only", default=None, help="comma-separated state abbreviations (D-535): run, compare and write only "
                    "these; Montana is refused (sealed), and the check record is left as it is")
    ap.add_argument("--same-or-stop", action="store_true", help="with --write: an extract that already exists must come out "
                    "byte for byte the same; any difference stops the run before anything is written (D-535)")
    a = ap.parse_args()
    codes = state_codes(a.only)
    runs_dir = Path(a.runs) if Path(a.runs).is_absolute() else ROOT / a.runs
    check_dir = Path(a.check) if Path(a.check).is_absolute() else ROOT / a.check
    if a.run:
        import subprocess
        from concurrent.futures import ThreadPoolExecutor
        runs_dir.mkdir(parents=True, exist_ok=True)

        def one(code: str) -> int:
            return subprocess.run(["node", "cli/run.ts", "--state", code, "--sensitivity", "skip", "--out-dir", str(runs_dir)],
                                  cwd=ROOT, capture_output=True).returncode
        with ThreadPoolExecutor(4) as ex:
            bad = [c for c, rc in zip(codes.values(), ex.map(one, codes.values())) if rc]
        if bad:
            raise SystemExit(f"runs failed for state codes {bad}")
    rows, written = [], []
    for abbr, code in sorted(codes.items()):
        f5 = runs_dir / f"run_{code}.json"
        raw = f5.read_bytes()
        r5 = json.loads(raw)
        f1 = check_dir / f"run_{code}.json"
        r1 = json.loads(f1.read_text()) if f1.is_file() else None
        for r, what in ((r5, "5,000-draw run"), (r1, "check run")):
            if r is not None and (r["reproduce"]["model_code_sha256"] != FREEZE_HASH or r["state_fips"] != code):
                raise SystemExit(f"{abbr}: {what} is not a freeze-3 run of this state")
        if r1 is not None and r5["run_id"] != r1["run_id"]:
            raise SystemExit(f"{abbr}: run IDs differ ({r5['run_id']} vs {r1['run_id']}): settings are not the same")
        q5 = r5["baseline"]["five_year_total"]
        row = {"abbr": abbr, "run_id": r5["run_id"], "median_5000": q5["p50"], "compared": r1 is not None, "flagged": False,
               "relative_difference": None, "z": None, "full_run_sha256": hashlib.sha256(raw).hexdigest()}
        if r1 is not None:  # without a check run (a fresh freeze worktree) the state is published uncompared, recorded so
            q1 = r1["baseline"]["five_year_total"]
            s5, s1 = se_median(q5, 5000), se_median(q1, 1000)
            sd = math.sqrt(s5 ** 2 + s1 ** 2)
            diff = q5["p50"] - q1["p50"]
            row.update({"median_1000": q1["p50"], "difference": diff, "relative_difference": round(diff / q1["p50"], 5) if q1["p50"] else None,
                        "se_5000": round(s5, 1), "se_1000": round(s1, 1), "bound_3se": round(3 * sd, 1),
                        "z": round(diff / sd, 2) if sd else None, "flagged": abs(diff) > 3 * sd})
        pub = RUNS / f"{abbr.lower()}.json"
        cmp_pub = (ROOT / a.published if a.published else RUNS) / f"{abbr.lower()}.json"
        if a.published == "none":  # D-439: a model version change, so the published extracts are the earlier model's
            row["published_reproduced"] = None
        elif cmp_pub.exists():
            p = json.loads(cmp_pub.read_text())
            pq = p["baseline"]["five_year_total"]
            same = p["run_id"] == r5["run_id"] and all(q5[k] == pq[k] for k in ("p10", "p50", "p90")) \
                and all(q5["quantiles"][k] == v for k, v in (pq.get("quantiles") or {}).items())
            row["published_reproduced"] = same
            if not same:
                raise SystemExit(f"{abbr}: the rerun does not reproduce the published extract {cmp_pub.relative_to(ROOT)}")
        # D-424: a hero extract is written from the run whether or not one is published (its figures were just checked
        # equal), so its run-file hash, size and reproduce command are the run's own, as a rebuild from nothing gives; a
        # brief extract (Pennsylvania, New Hampshire: pipeline.briefs --extract) is left as it is
        own = not pub.exists() or "current-law baseline of the published production run" in str((json.loads(pub.read_text()).get("_extract") or {}).get("what", ""))
        if a.write and not row["flagged"] and own:
            ext = {
                "_extract": {"what": "current-law baseline of the published production run for the hero prototype's national view (pipeline/hero_baselines.py, Paul 2026-10-25); same JSON Pointers as the full run",
                             "full_run_bytes": len(raw), "full_run_sha256": row["full_run_sha256"],
                             "remake": f"node cli/run.ts --state {code} --sensitivity skip (model-freeze-3 medians and ranges; D-345)"},
                "baseline": {"five_year_total": {"p10": q5["p10"], "p50": q5["p50"], "p90": q5["p90"],
                                                 "quantiles": {"p05": q5["quantiles"]["p05"], "p95": q5["quantiles"]["p95"]}},
                             **({"ranges": {k: r5["baseline"]["ranges"][k] for k in ("decision", "label")}} if "ranges" in r5["baseline"] else {})},
                "forecast_years": r5["forecast_years"],
                "reproduce": r5["reproduce"],
                "run_id": r5["run_id"],
                "state_fips": r5["state_fips"],
            }
            text = json.dumps(ext, indent=1, ensure_ascii=False) + "\n"
            if a.same_or_stop and pub.exists() and pub.read_text() != text:
                raise SystemExit(f"{abbr}: the rebuilt extract differs from the committed {pub.relative_to(ROOT)}; nothing more written")
            if not (a.same_or_stop and pub.exists()):
                pub.write_text(text)
            written.append(abbr)
        rows.append(row)
    if a.only is not None:  # a partial publish leaves the all-states check record untouched (it is not read either)
        print(f"{len(rows)} states (--only); flagged {[r['abbr'] for r in rows if r['flagged']] or 'none'}; written {len(written)}: {', '.join(written)}")
        return
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    RECORD.write_text(json.dumps({
        "decision": "Paul, 2026-10-25: re-run the other 49 states' current-law baselines at 5,000 draws at model-freeze-3 and publish them",
        "method": "Monte Carlo standard error of the median from each run's percentile grid, SE = (P55 - P45) / (0.2 sqrt(n)); flag when |median(5,000) - median(1,000)| > 3 x sqrt(SE5^2 + SE1^2); both runs share the seed, so the bound is conservative",
        "freeze_tag": "model-freeze-3", "model_code_sha256": FREEZE_HASH, "freeze3_model_code_sha256": FREEZE3_HASH,
        "ranges": "D-345: freeze-3 medians and ranges, county and state alike (the E-189 fallback; the D-336 county layer is not published)",
        "states": rows,
    }, indent=1) + "\n")
    flagged = [r["abbr"] for r in rows if r["flagged"]]
    big = max(rows, key=lambda r: abs(r["relative_difference"] or 0))
    rel = f"{big['abbr']} {big['relative_difference']:+.2%} (z {big['z']})" if big["relative_difference"] is not None else "not compared"
    print(f"{len(rows)} states; compared {sum(r['compared'] for r in rows)}; flagged {flagged or 'none'}; written {len(written)}; "
          f"largest relative difference {rel}")
    if flagged:
        raise SystemExit(f"flagged states not published: {flagged}")


if __name__ == "__main__":
    main()
