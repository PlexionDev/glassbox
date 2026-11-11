"""Lever library validation (D-103) and the limits-register table (D-104).

What:   Loads every levers/<id>.yaml, checks it against levers/schema/lever.schema.json (a small standard-library
        validator for the keywords the schema uses, as in tests/python/test_bills.py), then checks the rules the
        schema cannot express:
        - every mechanism input names something that exists: a parameter in assumptions/*.yaml (or in a lever's own
          file under assumptions/levers/), a parameter in a retrocast overlay, a flag of cli/run.ts, a scenario of
          model/src/benchmarks.ts, a stress test of pipeline/stress_tests.py or a bill definition; otherwise it is
          marked "needs_capability";
        - every range has a source (sourced / derived, with citation), points to a parameter that carries its own
          source, or is labelled "judgment"; "pending" only on P1/P2 skeletons; "not_quantified" only on
          disclosed-only levers;
        - priority and status agree (D levers are disclosed-only; already-modeled catalog rows are modeled);
        - a statute fact is "verified" only with a register id or a committed verification record;
        - no banned copy words (Rules Gate R19) and no restricted source.
Why:    The library is documentation plus a validated mapping. No model run reads it, so it cannot change results;
        it must still never point at a parameter or flag that does not exist.
Usage:  uv run python -m levers.validate                 # errors, or a count by priority and status
        uv run python -m levers.validate --limits-table  # the D-104 limits-register rows (markdown)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
LEVERS = ROOT / "levers"
SCHEMA = json.loads((LEVERS / "schema/lever.schema.json").read_text())

MECHANISMS = {
    "M1": "where you can build",
    "M2": "cost",
    "M3": "value and subsidy",
    "M4": "approval time and risk",
    "M5": "uptake and capacity",
    "M6": "existing stock",
    "M7": "demand",
}
# Restricted sources (Rules Gate R12 patterns in tools/rules/config.yaml, plus names from the shared Stage D rules that
# R12 does not pattern-match): never cited in the library. Case-sensitive extras; R12 patterns are case-insensitive.
RESTRICTED_EXTRA = [r"\bMercatus\b", r"National Association of Home Builders", r"\bS&P\b", r"\bICE\b", r"\bNHGIS\b",
                    r"Geocorr", r"\bIHME\b", r"Mapbox", r"Google Maps"]
SEALED_WORDS = ("spokane", "raleigh", "grand_rapids")
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


# --------------------------------------------------------------------------- schema


def _type_ok(value, t) -> bool:
    if isinstance(t, list):
        return any(_type_ok(value, x) for x in t)
    if t == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, TYPES[t])


def schema_errors(value, schema: dict | None = None, path: str = "$") -> list[str]:
    """Errors from the keywords the lever schema uses: type, enum, required, properties, additionalProperties,
    items, minItems, minLength, pattern, $ref."""
    schema = SCHEMA if schema is None else schema
    if "$ref" in schema:
        schema = SCHEMA["$defs"][schema["$ref"].split("/")[-1]]
    if "type" in schema and not _type_ok(value, schema["type"]):
        return [f"{path}: expected {schema['type']}"]
    errors = []
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} not in {schema['enum']}")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{path}: empty")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{path}: {value!r} does not match {schema['pattern']}")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{path}: too few items")
        for i, item in enumerate(value):
            errors += schema_errors(item, schema.get("items", {}), f"{path}[{i}]")
    if isinstance(value, dict):
        errors += [f"{path}: missing '{k}'" for k in schema.get("required", []) if k not in value]
        props = schema.get("properties", {})
        for k, v in value.items():
            if k in props:
                errors += schema_errors(v, props[k], f"{path}.{k}")
            elif schema.get("additionalProperties", True) is False:
                errors.append(f"{path}: unexpected '{k}'")
    return errors


# --------------------------------------------------------------------------- what exists in the repo


def assumption_ids() -> dict[str, str]:
    """Parameter id -> assumptions file (relative path): assumptions/*.yaml and the lever parameter files in
    assumptions/levers/*.yaml (read by cli/run.ts only when a lever's flag is given, e.g. E-078)."""
    out = {}
    for f in sorted((ROOT / "assumptions").glob("*.yaml")) + sorted((ROOT / "assumptions" / "levers").glob("*.yaml")):
        for p in yaml.safe_load(f.read_text()).get("parameters", []):
            out[p["id"]] = f.relative_to(ROOT).as_posix()
    return out


def overlay_ids(path: str) -> set[str]:
    f = ROOT / path
    if not path.startswith("validation/retrocasts/") or not f.is_file():
        return set()
    data = yaml.safe_load(f.read_text()) or {}
    return {p["id"] for p in data.get("parameters", []) if isinstance(p, dict) and "id" in p}


def cli_flags() -> set[str]:
    """Option names of cli/run.ts (its parseArgs options block)."""
    text = (ROOT / "cli/run.ts").read_text()
    block = text[text.index("parseArgs({ options: {"): text.index("} });", text.index("parseArgs({ options: {"))]
    return set(re.findall(r'^\s+"?([a-z][a-z0-9-]*)"?:\s*\{\s*type:', block, re.MULTILINE))


def scenario_names() -> set[str]:
    text = (ROOT / "model/src/benchmarks.ts").read_text()
    return set(re.findall(r'"([a-z_]+_benchmark)"', text)) | set(re.findall(r'summarize\("([a-z_]+)"', text))


def stress_test_names() -> set[str]:
    return set(re.findall(r'^\s+"([a-z0-9_]+)":\s*\{"args"', (ROOT / "pipeline/stress_tests.py").read_text(), re.MULTILINE))


def record_ids() -> set[str]:
    text = (ROOT / "docs/DECISIONS.md").read_text()
    ids = set(re.findall(r"^\| (D-\d{3}) \|", text, re.MULTILINE))
    ids |= {e["id"] for e in json.loads((ROOT / "validation/experiments.json").read_text())["experiments"]}
    return ids


def _rules_config() -> dict:
    return yaml.safe_load((ROOT / "tools/rules/config.yaml").read_text())


def banned_copy() -> list[re.Pattern]:
    return [re.compile(p, re.IGNORECASE) for p in _rules_config()["banned_copy_patterns"]]


def restricted_sources() -> list[re.Pattern]:
    return ([re.compile(p["pattern"], re.IGNORECASE) for p in _rules_config()["restricted_patterns"]]
            + [re.compile(p) for p in RESTRICTED_EXTRA])


# --------------------------------------------------------------------------- library


def lever_files() -> list[Path]:
    return sorted(LEVERS.glob("*.yaml"))


def load_all() -> list[dict]:
    return [yaml.safe_load(f.read_text()) for f in lever_files()]


def _dist_errors(d: dict, value, where: str) -> list[str]:
    t = d.get("type")
    need = {"fixed": [], "uniform": ["min", "max"], "triangular": ["min", "mode", "max"], "normal": ["mean", "sd"],
            "two_piece_uniform": ["min", "median", "max"]}[t]
    missing = [k for k in need if k not in d]
    if missing:
        return [f"{where}: {t} distribution needs {missing}"]
    if t in ("uniform", "triangular", "two_piece_uniform"):
        lo, hi = d["min"], d["max"]
        if not lo < hi or (t == "triangular" and not lo <= d["mode"] <= hi) or (t == "two_piece_uniform" and not lo <= d["median"] <= hi):
            return [f"{where}: {t} bounds out of order"]
        if not lo <= value <= hi:
            return [f"{where}: value {value} outside [{lo}, {hi}]"]
    if t == "normal" and not d["sd"] > 0:
        return [f"{where}: normal needs sd > 0"]
    return []


def lever_errors(lv: dict, ctx: dict, stem: str | None = None) -> list[str]:
    """Every problem with one lever entry (schema first; semantic rules only on a schema-valid entry)."""
    lid = lv.get("id", "?") if isinstance(lv, dict) else "?"
    errs = [f"{lid}: {e}" for e in schema_errors(lv)]
    if errs:
        return errs
    w = lid
    if stem is not None and stem != lid:
        errs.append(f"{w}: id must equal the file name ({stem})")
    pr, st = lv["priority"], lv["status"]
    # Priority and status agree.
    if pr == "D" and st != "disclosed_only":
        errs.append(f"{w}: priority D must have status disclosed_only")
    if st == "disclosed_only" and pr != "D":
        errs.append(f"{w}: status disclosed_only is for priority D only")
    if pr == "none" and st != "modeled":
        errs.append(f"{w}: priority none (catalog: already modeled) must have status modeled")
    if st != "modeled" and "not_modeled_reason" not in lv:
        errs.append(f"{w}: status {st} needs not_modeled_reason")
    if pr == "D" and "register" not in lv:
        errs.append(f"{w}: priority D needs a register row (D-104)")
    if pr != "D" and "register" in lv:
        errs.append(f"{w}: register rows are for priority D only")
    if lv["catalog"]["row"] is not None and lv["catalog"]["row"] not in ctx["catalog"]:
        errs.append(f"{w}: catalog row {lv['catalog']['row']!r} not found in docs/POLICY-LEVER-CATALOG.md")
    if lv["catalog"]["row"] is None and "note" not in lv["catalog"]:
        errs.append(f"{w}: a lever with no catalog row needs catalog.note")
    # Statute facts: verified only with a register id or a committed verification record.
    for i, j in enumerate(lv["jurisdictions"]):
        pt = j["primary_text"]
        if pt["status"] == "verified":
            if not (pt["register_id"] or pt["verified_by"]):
                errs.append(f"{w}: jurisdictions[{i}] verified needs register_id or verified_by")
            if pt["verified_by"] and not (ROOT / pt["verified_by"]).is_file():
                errs.append(f"{w}: jurisdictions[{i}] verified_by {pt['verified_by']} does not exist")
        elif pt["verified_by"]:
            errs.append(f"{w}: jurisdictions[{i}] unverified but names verified_by")
    # Mechanisms.
    seen = set()
    any_existing = False
    for m in lv["mechanisms"]:
        where = f"{w}:{m['mechanism']}"
        if m["mechanism"] in seen:
            errs.append(f"{where}: mechanism listed twice")
        seen.add(m["mechanism"])
        kinds = set()
        for inp in m["inputs"]:
            errs += _input_errors(inp, ctx, where)
            kinds.add(inp["kind"])
        any_existing |= bool(kinds - {"needs_capability"})
        errs += _range_errors(m["range"], kinds, pr, st, where)
    if lv.get("stress_scenario"):
        for inp in lv["stress_scenario"]["inputs"]:
            errs += _input_errors(inp, ctx, f"{w}:stress_scenario")
    if st == "modeled" and not any_existing:
        errs.append(f"{w}: a modeled lever must map to at least one existing parameter, flag or scenario")
    # Cross-check: an existing retrocast case, never a sealed one.
    rc = lv["cross_check"]["retrocast"]
    if rc is not None:
        if any(s in rc for s in SEALED_WORDS):
            errs.append(f"{w}: cross_check names a sealed case")
        elif not (ROOT / f"validation/retrocasts/cases/{rc}.json").is_file():
            errs.append(f"{w}: retrocast case {rc} does not exist")
    for r in lv.get("records", []):
        if r not in ctx["records"]:
            errs.append(f"{w}: record {r} not found in docs/DECISIONS.md or validation/experiments.json")
    # Copy rules on every string in the entry.
    text = "\n".join(_strings(lv))
    for rx in ctx["banned"]:
        for hit in rx.findall(text):
            errs.append(f"{w}: banned word {hit!r} (Rules Gate R19)")
    for rx in ctx["restricted"]:
        if rx.search(text):
            errs.append(f"{w}: restricted source {rx.pattern!r}")
    return errs


def _input_errors(inp: dict, ctx: dict, where: str) -> list[str]:
    k = inp["kind"]
    if k == "needs_capability":
        if "capability" not in inp or "id" in inp:
            return [f"{where}: needs_capability takes 'capability' text and no id"]
        return []
    if "id" not in inp or "capability" in inp:
        return [f"{where}: {k} input needs an id (and no 'capability')"]
    i = inp["id"]
    if k == "parameter":
        if i not in ctx["params"]:
            return [f"{where}: parameter {i} not in assumptions/*.yaml or assumptions/levers/*.yaml"]
        if "file" in inp and inp["file"] != ctx["params"][i]:
            return [f"{where}: parameter {i} is in {ctx['params'][i]}, not {inp['file']}"]
    elif k == "overlay_parameter":
        if "file" not in inp or i not in overlay_ids(inp["file"]):
            return [f"{where}: overlay parameter {i} not in {inp.get('file', '(no file)')}"]
    elif k == "flag" and i not in ctx["flags"]:
        return [f"{where}: --{i} is not a cli/run.ts option"]
    elif k == "scenario" and i not in ctx["scenarios"]:
        return [f"{where}: scenario {i} not in model/src/benchmarks.ts"]
    elif k == "stress_test" and i not in ctx["stress"]:
        return [f"{where}: stress test {i} not in pipeline/stress_tests.py"]
    elif k == "bill_definition" and not (i.startswith("bills/definitions/") and (ROOT / i).is_file()):
        return [f"{where}: bill definition {i} does not exist"]
    return []


def _range_errors(r: dict, kinds: set[str], pr: str, st: str, where: str) -> list[str]:
    b = r["basis"]
    if b == "parameter":
        return [] if kinds & {"parameter", "overlay_parameter"} else [f"{where}: range basis 'parameter' needs a parameter input"]
    if b in ("sourced", "derived", "judgment"):
        need = ["value", "distribution", "units"] + (["source", "citation"] if b != "judgment" else []) + (["rationale"] if b != "sourced" else [])
        missing = [k for k in need if k not in r]
        if missing:
            return [f"{where}: {b} range needs {missing}"]
        if b == "judgment" and r["distribution"]["type"] == "fixed":
            return [f"{where}: a judgment range must be a range, not fixed"]
        return _dist_errors(r["distribution"], r["value"], where)
    if b == "pending":
        ok = pr in ("P1", "P2") and st in ("partial", "not_modeled")
        out = [] if ok else [f"{where}: 'pending' ranges are for P1/P2 levers not yet modeled"]
        return out + ([] if "note" in r else [f"{where}: pending range needs a note"])
    if b == "not_quantified":
        out = [] if st == "disclosed_only" else [f"{where}: 'not_quantified' ranges are for disclosed-only levers"]
        return out + ([] if "note" in r else [f"{where}: not_quantified range needs a note"])
    return []


def _strings(x) -> list[str]:
    if isinstance(x, str):
        return [x]
    if isinstance(x, dict):
        return [s for v in x.values() for s in _strings(v)]
    if isinstance(x, list):
        return [s for v in x for s in _strings(v)]
    return []


def context() -> dict:
    return {
        "params": assumption_ids(), "flags": cli_flags(), "scenarios": scenario_names(), "stress": stress_test_names(),
        "records": record_ids(), "banned": banned_copy(), "restricted": restricted_sources(), "catalog": (ROOT / "docs/POLICY-LEVER-CATALOG.md").read_text(),
    }


def all_errors() -> list[str]:
    ctx = context()
    errs, ids = [], set()
    for f in lever_files():
        try:
            lv = yaml.safe_load(f.read_text())
        except yaml.YAMLError as e:
            errs.append(f"{f.name}: not valid YAML ({str(e).splitlines()[0]})")
            continue
        errs += lever_errors(lv, ctx, f.stem)
        if isinstance(lv, dict):
            if lv.get("id") in ids:
                errs.append(f"{lv['id']}: duplicate id")
            ids.add(lv.get("id"))
    return errs


# --------------------------------------------------------------------------- outputs


def counts(levers: list[dict]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for lv in levers:
        out.setdefault(lv["priority"], {}).setdefault(lv["status"], 0)
        out[lv["priority"]][lv["status"]] += 1
    return out


def limits_table(levers: list[dict]) -> str:
    """The D-104 limits register: one row per priority-D lever, in file order."""
    rows = ["| Lever | What it would change (mechanism) | Likely bias of leaving it out | Why it isn't modeled |",
            "| ----- | -------------------------------- | ----------------------------- | -------------------- |"]
    for lv in levers:
        if lv["priority"] != "D":
            continue
        mech = ", ".join(f"{m['mechanism']} {MECHANISMS[m['mechanism']]}" for m in lv["mechanisms"])
        b = lv["bias"]
        rows.append(f"| {lv['name']} (levers/{lv['id']}.yaml) | {mech}: {lv['register']['change']} | **{b['direction']}** {b['case']} "
                    f"| {lv['register']['why_not_modeled']} |")
    return "\n".join(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--limits-table", action="store_true")
    a = ap.parse_args()
    errs = all_errors()
    if errs:
        print("\n".join(errs))
        return 1
    levers = load_all()
    if a.limits_table:
        print(limits_table(levers))
        return 0
    c = counts(levers)
    statuses = ["modeled", "partial", "not_modeled", "disclosed_only"]
    print(f"{len(levers)} levers valid")
    print("| priority | " + " | ".join(statuses) + " | total |")
    for p in ["none", "P1", "P2", "D"]:
        row = [c.get(p, {}).get(s, 0) for s in statuses]
        print(f"| {p} | " + " | ".join(map(str, row)) + f" | {sum(row)} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
