"""D-157 guard scan: committed records must not attach numbers to Washington, North Carolina, Michigan or Montana.

What:   Scans the narrative and experiment records (validation/experiments.json strings and numbers keyed by a masked
        state; docs/*.md, CLAUDE.md, README.md, validation/*.md and validation/scorecards/*.md text) for a masked state
        followed by a number, and the golden comparison files (validation/golden/**, validation/experiments/**/*golden*
        .json) for numbers under a masked state's key other than field counts. Each hit is reduced to a signature with
        every digit replaced by '#', so the scan never shows a value; signatures listed in ALLOWED are known
        non-production uses (court citations, bill numbers, back-test or data counts).
Why:    New records must not reintroduce masked-state production values (Paul, 2026-10-18).
Usage:  uv run python tools/no_inspection_scan.py   (exit 1 on any unlisted hit; prints signatures only)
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
PAT = re.compile(TOK + r"(\"?\s*[:=]?\s*\"?\s*)(" + NUM + r")")
KEY = re.compile(r"^(WA|NC|MI|MT|Washington|North Carolina|Michigan|Montana|53|37|26|30|run_53|run_37|run_26|run_30)$")
# Field counts in golden field diffs (how many fields moved), never output values.
COUNT_KEYS = {"changed", "fields_moved", "existing_fields", "added_fields", "quantile_objects_added", "new", "changed_allowed",
              "draws", "sensitivity_draws", "seconds", "counties", "n"}
MASK = lambda s: re.sub(r"\d", "#", s)


def _files(patterns: list[str]) -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z", *patterns], cwd=ROOT, capture_output=True, text=True).stdout.split("\0")
    return sorted({f for f in out if f})


def _text_hits(f: str, text: str) -> list[str]:
    return [f"{f} | {MASK(text[max(0, m.start() - 30): m.end()])}".replace("\n", " ") for m in PAT.finditer(text)]


def hits() -> list[str]:
    out: list[str] = []
    for f in _files(["docs/*.md", "CLAUDE.md", "README.md", "validation/*.md", "validation/scorecards/*.md"]):
        out += _text_hits(f, (ROOT / f).read_text())
    exp = json.loads((ROOT / "validation/experiments.json").read_text())

    def walk(x, path):
        if isinstance(x, dict):
            for k, v in x.items():
                if KEY.match(str(k)) and (isinstance(v, (int, float)) and not isinstance(v, bool) or isinstance(v, str) and re.search(r"\d", v) and "withheld under D-157" not in v):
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
        if not f.endswith(".json") or ("golden" not in f and not f.startswith("validation/golden/")):
            continue
        d = json.loads((ROOT / f).read_text())

        def gwalk(x, path, inside):
            if isinstance(x, dict):
                for k, v in x.items():
                    gwalk(v, path + [k], inside or bool(KEY.match(str(k))))
            elif isinstance(x, list):
                for v in x:
                    gwalk(v, path + ["[]"], inside)
            elif inside and isinstance(x, (int, float)) and not isinstance(x, bool):
                if not (set(path) & COUNT_KEYS) and "by_block" not in path and "by_class" not in path and "changed_paths_by_group" not in path:
                    out.append(f"{f} | number at {MASK('/'.join(map(str, path)))}")

        gwalk(d, [], False)
    return out


ALLOWED_FILE = ROOT / "validation/no_inspection_scan_allowed.json"


def main() -> int:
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
