"""D-207: the proposed prospective 'no worse' rule (fixed practical margins) beside the current D-191 rule, on the six
experiments registered under D-191. PROPOSED, not in force; not applied retroactively; nothing is re-judged.

What:   For each 'no worse' check of E-146, E-147, E-148, E-149, E-150 and E-152, reads the committed result file and
        sets beside the D-191 verdict (change in the worse direction at most one state-clustered SE of the candidate's
        own paired change, as recorded in the file's gates) what the proposed rule would have said: the change in the
        worse direction at most the practical margin fixed in validation/experiments/d207/spec.json (before this
        table was computed). A pass is 'clear' when the change plus one SE is also within the margin. Target gates
        are read from the files and kept as registered.
        Worse direction: bias = rise in |median signed log error|; coverage = rise in |coverage - nominal|; scores
        (mean absolute log error, interval scores) = relative rise over production's level. An improvement needs no
        level. Levels not in a result file come from the committed production files named per row.
Why:    Paul (2026-10-19): "Propose (don't apply retroactively) a prospective version of the 'no worse' rule with
        practical margins fixed in advance, reported beside the current rule."
Inputs: validation/sentiment/E146..E150_result.json, validation/experiments/e152/result.json,
        validation/experiments/d207/spec.json, validation/noise_tolerances.json, validation/baseline_benchmarks.json,
        validation/humming.json (production levels for E-152 only).
Output: validation/experiments/d207/noworse_side_by_side.json. Deterministic.
Usage:  uv run --frozen python -m pipeline.noworse_proposal
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = "validation/experiments/d207/spec.json"
DEST = ROOT / "validation/experiments/d207/noworse_side_by_side.json"
SENT = ["E146", "E147", "E148", "E149", "E150"]
E152 = "validation/experiments/e152/result.json"
NOMINAL = {"80": 0.8, "50": 0.5}


def _load(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text())


def judge(kind: str, change: float, se: float | None, margin: float, level: float | None = None, floors_ok: bool = True) -> dict:
    """change: candidate minus production in the worse direction (> 0 = worse); for kind 'score' a rise is divided by
    production's level (a relative change). floors_ok: the checks the proposal keeps beside the margin (retrocasts:
    the 1.05 x C0 floor and no case leaving its 80% range). Returns the proposed verdict."""
    if kind == "score" and change > 0 and level is None:
        raise SystemExit("a worse score change needs production's level")
    rel = kind == "score" and level is not None
    worse = change / level if rel else change
    se_r = (se / level if rel else se) if se is not None else None
    ok = worse <= margin and floors_ok
    units = "relative to production's level" if rel else ("absolute (an improvement; production's level not in the file)" if kind == "score" else "absolute")
    mixed = kind == "score" and not rel  # log points against a relative margin: 'clear' is not defined
    return {"worse_change": round(worse, 5), "worse_change_units": units, "proposed_margin": margin, "proposed": "pass" if ok else "fail",
            "clear": None if mixed or se_r is None else bool(ok and worse + se_r <= margin), "floors_ok": floors_ok}


def item(gate: str, label: str, kind: str, change: float, se: float | None, d191: bool, margin: float, level: float | None = None,
         level_source: str | None = None, prod=None, cand=None, floors_ok: bool = True) -> dict:
    """d191_gate: the recorded verdict of the whole gate (from the file); d191_item: this item alone under the 1-SE rule
    (change in the worse direction <= its SE), shown so an item is not read as failing because another item failed."""
    return {"gate": gate, "item": label, "kind": kind, "production": prod, "candidate": cand, "change": round(change, 5),
            "se_paired": se, "d191_gate": "pass" if d191 else "fail", "d191_item": None if se is None else ("pass" if change <= se else "fail"),
            "level": level, "level_source": level_source, **judge(kind, change, se, margin, level, floors_ok)}


def sentiment(eid: str, m: dict) -> dict:
    r = _load(f"validation/sentiment/{eid}_result.json")
    g = r["gates"]
    its = []
    n1 = r["N1_county_annual_mae"]
    its.append(item("N1", "county annual mean absolute log error", "score", n1["change"], n1["se_state_bootstrap"], g["N1_county_annual_mae"],
                    m["score_county"]["margin"], n1["production"], "the result file", n1["production"], n1["candidate"]))
    n2 = r["N2_pooled_bias_county"]
    its.append(item("N2", "pooled |bias|, county annual", "bias", abs(n2["candidate"]) - abs(n2["production"]), n2["se_state_bootstrap"], g["N2_pooled_bias"],
                    m["bias"]["margin"], prod=n2["production"], cand=n2["candidate"]))
    for t, v in r["N3_bias_by_type"].items():
        its.append(item("N3", f"|bias|, {t}", "bias", abs(v["candidate"]) - abs(v["production"]), v["se_state_bootstrap"], g["N3_bias_by_type"],
                        m["bias"]["margin"], prod=v["production"], cand=v["candidate"]))
    for k, v in r["N4_coverage_deviation"].items():
        lvl, pct = k.split("_")
        its.append(item("N4", f"|coverage - nominal|, {lvl} {pct}%", "coverage", v["change"], v["se_state_bootstrap"], g["N4_coverage"],
                        m[f"coverage_{lvl}"]["margin"], prod=v["production"], cand=v["candidate"]))
    n5 = r["N5_retrocasts"]
    its.append(item("N5", "six retrocasts, mean interval score / actual", "score", n5["change"], n5["se_state_bootstrap"], g["N5_retrocasts"],
                    m["score_retrocasts"]["margin"], n5["production"], "the result file", n5["production"], n5["candidate"],
                    floors_ok=n5["ratio_to_C0"] <= 1.05 and not n5["left_80_range"]))
    target = {"T1 state annual mean absolute log error, years 1-2, falls by more than one SE": g["T1_target_improves_by_more_than_1se"]}
    return {"experiment": r["id"], "file": f"validation/sentiment/{eid}_result.json", "targets": target, "items": its, "d191_decision": r["decision"]}


def e152(m: dict) -> dict:
    r = _load(E152)
    g = r["gates"]
    bb = _load("validation/baseline_benchmarks.json")["all"]["forecasters"]["model"]
    c3 = _load("validation/humming.json")["criteria"][2]
    # D-324: criterion 3 is scored on the rolling table; the E-058 rows this proposal names are its old basis, beside it.
    hum = {p["benchmark_name"]: p["model"] for p in (c3.get("old_basis") or c3)["parts"]}
    its = [item("NW1", "county mean absolute log error", "score", r["county_mae"]["change"], r["county_mae"]["se_paired_state_clustered"], g["NW1_county_skill"],
                m["score_county"]["margin"], bb["mean_abs_log_error"], "current production level: validation/baseline_benchmarks.json all/forecasters/model (E-058 rows)"),
           item("NW2", "state mean absolute log error", "score", r["state_mae"]["change"], r["state_mae"]["se_paired_state_clustered"], g["NW2_state_skill"],
                m["score_state"]["margin"], hum["last1"], "current production level: validation/humming.json criterion 3, state level model (E-058 rows)")]
    for k, v in r["coverage"].items():
        lvl, pct = k.split("_")
        nom = NOMINAL[pct]
        its.append(item("NW3", f"|coverage - nominal|, {lvl} {pct}%", "coverage", abs(v["candidate"] - nom) - abs(v["production"] - nom),
                        v["se_paired_state_clustered"], g["NW3_coverage_80_50_county_state"], m[f"coverage_{lvl}"]["margin"], prod=v["production"], cand=v["candidate"]))
    its.append(item("NW4", "county 80% interval score", "score", r["county_interval_score_80"]["change"], r["county_interval_score_80"]["se_paired_state_clustered"],
                    g["NW4_county_interval_score_80"], m["score_county"]["margin"], bb["interval_score_80"], "current production level: validation/baseline_benchmarks.json all/forecasters/model (E-058 rows)"))
    rb = r["rural_bias"]
    its.append(item("NW5", "|bias|, rural", "bias", abs(rb["candidate"]) - abs(rb["production"]), rb["bootstrap_se"], g["NW5_rural_bias"], m["bias"]["margin"],
                    prod=rb["production"], cand=rb["candidate"]))
    rc = r["retrocasts"]
    c0 = [c["is_over_actual"] for c in rc["cases"] if c["candidate"] == "C0"]
    its.append(item("NW6", "six retrocasts, mean interval score / actual", "score", rc["mean_change_is_over_actual"], rc["se_paired_clustered_by_case_state"],
                    g["NW6_retrocasts"], m["score_retrocasts"]["margin"], round(sum(c0) / len(c0), 5), "mean of the file's C0 cases",
                    floors_ok=(sum(c0) / len(c0) + rc["mean_change_is_over_actual"]) / (sum(c0) / len(c0)) <= 1.05 and not rc["left_80_range"]))
    its.append(item("NW7", "downturn (2005-2009 starts) county mean absolute log error", "score", r["downturn"]["change"], r["downturn"]["se_paired_state_clustered"],
                    g["NW7_downturn_2005_2009_county_mae"], m["score_county"]["margin"]))
    targets = {k: v for k, v in g.items() if k.startswith("T")}
    return {"experiment": r["id"], "file": E152, "targets": targets, "items": its, "d191_decision": r["decision"],
            "not_compared": {"NW8 release rows unchanged": "a sameness check, not a tolerance; unchanged under either rule"}}


def build() -> dict:
    spec = _load(SPEC)
    m = spec["proposed_no_worse_rule"]["margins"]
    exps = [sentiment(e, m) for e in SENT] + [e152(m)]
    for x in exps:
        tg = all(x["targets"].values())
        nw191 = all(i["d191_gate"] == "pass" for i in x["items"])
        nwp = all(i["proposed"] == "pass" for i in x["items"])
        gates = {}
        for i in x["items"]:
            v = gates.setdefault(i["gate"], {"d191": i["d191_gate"], "proposed": "pass", "items": []})
            v["items"].append(i["item"])
            if i["proposed"] == "fail":
                v["proposed"] = "fail"
        x["gates"] = gates
        x["targets_pass"] = tg
        x["d191_no_worse_pass"] = nw191
        x["proposed_no_worse_pass"] = nwp
        x["outcome_d191"] = "adopt" if tg and nw191 else "reject"
        x["outcome_if_proposed_rule"] = "adopt" if tg and nwp else "reject"
    return {
        "description": "D-207: proposed prospective 'no worse' rule beside the current D-191 rule on the six experiments registered under D-191. PROPOSED, not in force; NOT APPLIED RETROACTIVELY: every recorded decision stands.",
        "decision": "D-207", "status": "PROPOSED, not in force; not applied retroactively",
        "spec": SPEC, "spec_sha256": hashlib.sha256((ROOT / SPEC).read_bytes()).hexdigest(),
        "rule_proposed": spec["proposed_no_worse_rule"]["rule"], "margins": m,
        "rule_d191": "change in the worse direction at most one state-clustered SE of the candidate's own paired change (D-191), verdicts as recorded in each result file's gates",
        "noise_basis": {"file": "validation/noise_tolerances.json", "placebo_se": _load("validation/noise_tolerances.json")["tolerances"]},
        "masked_states": "the result files' figures are pooled over all states as registered; no per-state figure is read or written (D-157)",
        "experiments": exps,
        "summary": {x["experiment"]: {"d191": x["outcome_d191"], "proposed": x["outcome_if_proposed_rule"]} for x in exps},
    }


def main() -> int:
    doc = build()
    DEST.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    for x in doc["experiments"]:
        print(x["experiment"], "targets", x["targets_pass"], "| D-191", x["outcome_d191"], "| proposed", x["outcome_if_proposed_rule"])
        for g, v in x["gates"].items():
            print("   ", g, "D-191", v["d191"], "proposed", v["proposed"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
