"""D-157 guard scan: committed records must not attach numbers to Washington, North Carolina, Michigan or Montana.

What:   Scans the narrative and experiment records (validation/experiments.json strings and numbers keyed by a masked
        state; docs/*.md, CLAUDE.md, README.md, validation/*.md and validation/scorecards/*.md text) for a masked state
        followed by a number, and the golden comparison files (validation/golden/**, validation/experiments/**/*golden*
        .json) for numbers under a masked state's key other than field counts. Each hit is reduced to a signature with
        every digit replaced by '#', so the scan never shows a value; signatures listed in ALLOWED are known
        non-production uses (court citations, bill numbers, back-test or data counts).
Why:    New records must not reintroduce masked-state production values (Paul, 2026-10-18).
        Reads committed (git ls-files) records only: a new record is checked once it is staged.
Usage:  uv run python tools/no_inspection_scan.py   (exit 1 on any unlisted hit; prints signatures only)
        uv run python tools/no_inspection_scan.py --list   (every signature, digit-masked)
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOK = r"(?<![A-Za-z])(WA|NC|MI|MT|Washington|North Carolina|Michigan|Montana)(?![A-Za-z])"
NUM = r"[+−-]?\d(?:[\d,]*\d)?(?:\.\d+)?%?"
STATES_ANY = r"(?<![A-Za-z])(?:WA|NC|MI|MT|Washington|North Carolina|Michigan|Montana)(?![A-Za-z])"
# (1) state, optional possessive or ")", a short gap with no other state and no digit, then a number;
# (2) a number, optional "in"/"for", then the state.
PAT = re.compile(TOK + r"(?:['’]s|\))?(\"?\s*[:=]?\s*\"?\s*(?:(?!" + STATES_ANY + r")[^.;\n|\d]){0,40}?)(" + NUM + r")")
REV = re.compile(r"(?<![\d,.])(" + NUM + r")\s*(?:homes\s*)?(?:in |for )?\(?" + TOK)
DATE = re.compile(r"^(\d{4}-\d{2}(-\d{2})?|(19|20)\d{2})$")  # dates and bare years
KEY = re.compile(r"^(WA|NC|MI|MT|Washington|North Carolina|Michigan|Montana|53|37|26|30|run_53|run_37|run_26|run_30)$"
                 r"|(^|_)(WA|NC|MI|MT)(_|$)|^(53|37|26|30)\d{3}$")
VALUE_STR = re.compile(r"(→|->)|^\s*[+−-]?\d[\d,]*(\.\d+)?%?\s*$")
# Field counts in golden field diffs (how many fields moved), never output values.
COUNT_KEYS = {"changed", "fields_moved", "existing_fields", "added_fields", "quantile_objects_added", "new", "changed_allowed",
              "draws", "sensitivity_draws", "seconds", "counties", "n"}
MASK = lambda s: re.sub(r"\d", "#", s)


def _files(patterns: list[str]) -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z", *patterns], cwd=ROOT, capture_output=True, text=True).stdout.split("\0")
    return sorted({f for f in out if f})


def _text_hits(f: str, text: str) -> list[str]:
    out = []
    for pat in (PAT, REV):
        for m in pat.finditer(text):
            num = m.group(3) if pat is PAT else m.group(1)
            start = m.start(3) if pat is PAT else m.start(1)
            if DATE.match(num) or "D-" in text[max(0, start - 2):start + 1]:  # dates; the D-157 redaction note itself
                continue
            out.append(f"{f} | {MASK(text[max(0, m.start() - 30): m.end()])}".replace("\n", " "))
    return out


def json_hits(f: str, d) -> list[str]:
    """Numbers (or value-like strings) under a masked state's key, except count fields (checked on the leaf key)."""
    out: list[str] = []

    def gwalk(x, path, inside):
        if isinstance(x, dict):
            for k, v in x.items():
                gwalk(v, path + [str(k)], inside or bool(KEY.search(str(k))))
        elif isinstance(x, list):
            for v in x:
                gwalk(v, path + ["[]"], inside)
        elif inside and path and path[-1] not in COUNT_KEYS and not set(path) & {"by_block", "by_class", "changed_paths_by_group"}:
            if isinstance(x, (int, float)) and not isinstance(x, bool) or isinstance(x, str) and "withheld under D-157" not in x and VALUE_STR.search(x):
                out.append(f"{f} | value at {MASK('/'.join(path))}")

    gwalk(d, [], False)
    return out


def hits() -> list[str]:
    out: list[str] = []
    for f in _files(["docs/*.md", "CLAUDE.md", "README.md", "validation/*.md", "validation/scorecards/*.md"]):
        out += _text_hits(f, (ROOT / f).read_text())
    exp = json.loads((ROOT / "validation/experiments.json").read_text())

    def walk(x, path):
        if isinstance(x, dict):
            for k, v in x.items():
                if KEY.search(str(k)) and (isinstance(v, (int, float)) and not isinstance(v, bool) or isinstance(v, str) and re.search(r"\d", v) and "withheld under D-157" not in v):
                    out.append(f"validation/experiments.json | key {MASK('/'.join(map(str, path + [k])))}")
                walk(v, path + [k])
        elif isinstance(x, list):
            for v in x:
                walk(v, path + ["[]"])
        elif isinstance(x, str):
            out.extend(_text_hits("validation/experiments.json", x))

    for e in exp["experiments"]:
        walk(e, [e.get("id", "?")])
    for f in _files(["validation/golden/*", "validation/experiments/*"]):
        if not f.endswith(".json"):
            continue
        out.extend(json_hits(f, json.loads((ROOT / f).read_text())))
    return out


ALLOWED_FILE = ROOT / "validation/no_inspection_scan_allowed.json"


def main() -> int:
    rule = json.loads((ROOT / "validation/no_inspection.json").read_text())
    if not rule["states"]:  # D-284: the rule is lifted; nothing is masked any more
        print(f"no-inspection rule lifted ({rule.get('lifted', {}).get('decision', 'no masked state')}): nothing to scan")
        return 0
    allowed = set(json.loads(ALLOWED_FILE.read_text())["allowed"])
    bad = [h for h in hits() if h not in allowed]
    for h in bad:
        print(h)
    print(f"{len(bad)} unlisted masked-state number(s) (D-157)")
    return 1 if bad else 0


if __name__ == "__main__":
    if "--list" in sys.argv:
        for h in sorted(set(hits())):
            print(h)
        raise SystemExit(0)
    raise SystemExit(main())
