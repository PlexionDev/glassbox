"""Experiment log (docs/TUNING-PROGRAM.md §0, §1).

What:   One append-only record of every tuning move: ID, date, stage, hypothesis, data role used
        (tuning / validation / test), the change, before/after metrics, decision and the linked
        DECISIONS entry. Pre-registration: an experiment can be opened with its expected result and
        pass/fail rule *before* it runs (`prereg`), committed, then closed with the results
        (`close`); the git history of validation/experiments.json is the timestamp proof.
Why:    Tuning stays honest only if every look at the data and every change is written down, and a
        case once used for tuning is marked as tuning data forever.
Store:  validation/experiments.json (machine-readable); docs/EXPERIMENTS.md is generated from it.
Usage:  uv run python -m pipeline.experiments render
        uv run python -m pipeline.experiments prereg --stage C --title ... --hypothesis ... \
            --expected ... --rule ... --role test
        uv run python -m pipeline.experiments close E-012 --before '{...}' --after '{...}' \
            --decision keep --note ... [--decisions D-063]
        uv run python -m pipeline.experiments add ...   (open and close in one step, for tuning moves)
        Protocol v2 (D-243, D-260): from E-179 on, `prereg`, and `add` with role validation or test or with
        --expected/--rule, need --registration <file>,
        which must pass pipeline/protocol_v2.py `check` for the id being assigned (validation/protocol_v2.json).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / "validation/experiments.json"
DOC = ROOT / "docs/EXPERIMENTS.md"
ROLES = ("tuning", "validation", "test")
DECISIONS = ("keep", "reject", "pending")


def load() -> dict:
    return json.loads(STORE.read_text()) if STORE.exists() else {"experiments": []}


def save(log: dict) -> None:
    STORE.write_text(json.dumps(log, indent=1, ensure_ascii=False) + "\n")
    render(log)


def next_id(log: dict) -> str:
    """Max existing numeric E-id + 1 (never len-based: ids are not contiguous)."""
    nums = [int(m.group(1)) for e in log["experiments"] if (m := re.fullmatch(r"E-(\d+)", str(e.get("id", ""))))]
    return f"E-{max(nums, default=-1) + 1:03d}"


def _fmt(m: dict | None) -> str:
    if not m:
        return "—"
    return "; ".join(f"{k} {v}" for k, v in m.items())


def render(log: dict | None = None) -> None:
    log = log or load()
    out = [
        "# Experiment log",
        "",
        "Every tuning move under docs/TUNING-PROGRAM.md, newest last. Generated from `validation/experiments.json` "
        "by `uv run python -m pipeline.experiments render`; edit the JSON through the module, never this file. "
        "Data role: **tuning** (may be adjusted against), **validation** (chooses between candidate fixes), "
        "**test** (scored once). A case used for tuning stays tuning data. Pre-registered rows show the expected "
        "result and the pass/fail rule as committed before the run.",
        "",
        "| ID | Date | Stage | Data role | Hypothesis / change | Pre-registered expectation and rule | Before | After | Decision | DECISIONS |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for e in log["experiments"]:
        prereg = "—" if not e.get("expected") else f"{e['expected']} — rule: {e.get('rule', '—')} (registered {e.get('registered', '—')})"
        hyp = e.get("hypothesis", "")
        change = e.get("change", "")
        text = f"**{e['title']}.** {hyp}" + (f" Change: {change}" if change else "")
        decision = e.get("decision", "pending") + (f": {e['note']}" if e.get("note") else "")
        cells = [e["id"], e["date"], e.get("stage", "—"), e.get("role", "—"), text, prereg,
                 _fmt(e.get("before")), _fmt(e.get("after")), decision, e.get("decisions", "—")]
        out.append("| " + " | ".join(str(c).replace("|", "/").replace("\n", " ") for c in cells) + " |")
    DOC.write_text("\n".join(out) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("render")
    for name in ("prereg", "add"):
        p = sub.add_parser(name)
        p.add_argument("--stage", required=True)
        p.add_argument("--title", required=True)
        p.add_argument("--hypothesis", required=True)
        p.add_argument("--role", choices=ROLES, required=True)
        p.add_argument("--change", default="")
        p.add_argument("--expected", default="")
        p.add_argument("--rule", default="")
        p.add_argument("--decisions", default="")
        p.add_argument("--registration", default="", help="protocol v2 registration file (validation/protocol_v2.json)")
        if name == "add":
            p.add_argument("--before", default="{}")
            p.add_argument("--after", default="{}")
            p.add_argument("--decision", choices=DECISIONS, required=True)
            p.add_argument("--note", default="")
    c = sub.add_parser("close")
    c.add_argument("id")
    c.add_argument("--before", default="{}")
    c.add_argument("--after", default="{}")
    c.add_argument("--decision", choices=DECISIONS, required=True)
    c.add_argument("--note", default="")
    c.add_argument("--decisions", default="")
    a = ap.parse_args()
    log = load()
    today = dt.date.today().isoformat()
    if a.cmd == "render":
        render(log)
        return 0
    if a.cmd in ("prereg", "add"):
        e = {"id": next_id(log), "date": today, "stage": a.stage, "title": a.title, "hypothesis": a.hypothesis,
             "role": a.role, "change": a.change, "decisions": a.decisions}
        if a.expected or a.rule:
            e |= {"expected": a.expected, "rule": a.rule, "registered": today}
        from pipeline import protocol_v2 as P

        v2 = int(e["id"][2:]) >= int(P.load_protocol()["first_v2_experiment"][2:])
        if v2 and (a.cmd == "prereg" or a.role in ("validation", "test") or a.registration or a.expected or a.rule):
            if not a.registration:
                raise SystemExit("protocol v2: a registered experiment needs --registration <file> (validation/protocol_v2.json)")
            reg = json.loads(Path(a.registration).read_text())
            errs = (["registration is for " + str(reg.get("experiment")) + ", the next id is " + e["id"]]
                    if reg.get("experiment") != e["id"] else []) + P.check_registration(reg)
            if errs:
                raise SystemExit("protocol v2 check failed:\n  " + "\n  ".join(errs))
            e |= {"protocol": P.PROTOCOL_PATH, "registration": Path(a.registration).resolve().relative_to(ROOT).as_posix()}
        if a.cmd == "add":
            e |= {"before": json.loads(a.before), "after": json.loads(a.after), "decision": a.decision, "note": a.note}
        else:
            e["decision"] = "pending"
        log["experiments"].append(e)
        save(log)
        print(e["id"])
        return 0
    e = next((x for x in log["experiments"] if x["id"] == a.id), None)
    if e is None:
        raise SystemExit(f"no experiment {a.id}")
    if e.get("decision") not in (None, "pending"):
        raise SystemExit(f"{a.id} is already closed ({e['decision']}); log a new experiment instead")
    e |= {"before": json.loads(a.before), "after": json.loads(a.after), "decision": a.decision, "note": a.note,
          "closed": today}
    if a.decisions:
        e["decisions"] = a.decisions
    save(log)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
