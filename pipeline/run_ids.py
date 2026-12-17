"""One run ID per figure: the run the app reads is the one every surface names.

What:   Each published run extract in docs/generated/runs/ (a state's current law and benchmarks, and the three
        Pennsylvania bills) was written by the same command as one of the app's runs, without `--economy typical`. That
        flag adds the economy panel (typical, expansion, downturn side by side) and changes the run ID; it changes no other
        figure. The two quantile files in validation/repro/quantiles/ (one per run) are equal, figure for figure.
        For the states' extracts the command also had `--sensitivity skip`, which leaves out the sensitivity panel
        (the app's run has it); no published figure changes either.
        This module pairs each extract with its app run and writes validation/run_ids.json. The app run is the canonical
        run: its file holds every figure any surface shows (the economy panel too), so every surface names its ID, and
        the extract is recorded as its committed copy (the file a reader can open without rebuilding).
Check:  `check` rebuilds the table and fails if the committed file differs, a pair's commands differ by more than the
        flag, or a pair's quantile files are not equal.
Usage:  uv run --frozen python -m pipeline.run_ids build | check
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLE = "validation/run_ids.json"
APP_RECORDS = "validation/app_run_records.json"
REGEN = "validation/regeneration_record.json"
QUANTILES = "validation/repro/quantiles"
# Flags that change a run's ID and add reporting blocks (the economy panel; the sensitivity tornado) but no published figure
REPORTING_FLAGS = (" --economy typical", " --sensitivity skip")


def bare(command: str) -> str:
    for f in REPORTING_FLAGS:
        command = command.replace(f, "")
    return command


def differs_by(a: str, b: str) -> list[str]:
    return [f.strip() + (" (app run only)" if f in a else " (committed copy only)") for f in REPORTING_FLAGS if (f in a) != (f in b)]


def build(root: Path = ROOT) -> dict:
    apps = {bare(r["reproduce"]["command"]): r for r in json.loads((root / APP_RECORDS).read_text())["runs"]}
    runs: dict[str, dict] = {}
    for f in json.loads((root / REGEN).read_text())["run_files"]:
        rel = f["file"]
        if not rel.startswith("docs/generated/runs/") or not f.get("run_id") or rel.endswith("/mt.json"):
            continue
        ext = json.loads((root / rel).read_text())
        cmd = (ext.get("reproduce") or {}).get("command")
        app = apps.get(bare(cmd)) if cmd else None
        if app is None:
            continue
        stem = Path(rel).stem
        qa = f"{QUANTILES}/app-{Path(app['path']).parent.name}.json"
        qe = f"{QUANTILES}/{stem}.json"
        a, e = json.loads((root / qa).read_text()), json.loads((root / qe).read_text())
        if a["run"]["run_id"] != app["run_id"] or e["run"]["run_id"] != ext["run_id"]:
            raise SystemExit(f"{stem}: quantile files name other runs")
        if a["figures"] != e["figures"]:
            raise SystemExit(f"{stem}: run {app['run_id']} and its extract {ext['run_id']} differ in their figures")
        runs[ext["run_id"]] = {
            "run_id": app["run_id"], "command": app["reproduce"]["command"], "file": app["path"], "sha256": app["sha256"],
            "quantiles": qa, "figures_compared": len(a["figures"]), "differs_by": differs_by(app["reproduce"]["command"], cmd),
            "committed_copy": {"run_id": ext["run_id"], "file": rel, "sha256": f["sha256"], "command": cmd, "quantiles": qe},
        }
    return {
        "about": ("One run ID per figure (pipeline/run_ids.py). Keyed by the run ID that a committed extract in "
                  "docs/generated/runs/ carries; run_id is the run every surface names: the app's run, made by the same "
                  "command with --economy typical, which adds the economy panel and changes the run ID but no other "
                  "figure. The two runs' quantile files are equal, group for group (figures_compared). The extract is that "
                  "run's committed copy."),
        "runs": dict(sorted(runs.items(), key=lambda kv: kv[1]["committed_copy"]["file"])),
    }


def dump(doc: dict) -> str:
    return json.dumps(doc, indent=1, ensure_ascii=False) + "\n"


_CACHE: dict[str, dict] = {}


def table(root: Path = ROOT) -> dict:
    key = str(root)
    if key not in _CACHE:
        p = root / TABLE
        _CACHE[key] = json.loads(p.read_text())["runs"] if p.is_file() else {}
    return _CACHE[key]


def canonical(run_id: str, root: Path = ROOT) -> str:
    """The run ID a surface shows for a figure whose source file carries run_id."""
    rec = table(root).get(run_id)
    return rec["run_id"] if rec else run_id


def canonical_command(run_id: str, command: str, root: Path = ROOT) -> str:
    rec = table(root).get(run_id)
    return rec["command"] if rec else command


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    mode = args[0] if args else "check"
    doc = build()
    if mode == "build":
        (ROOT / TABLE).write_text(dump(doc))
        print(f"wrote {TABLE}: {len(doc['runs'])} runs, each with its committed copy")
        return 0
    have = (ROOT / TABLE).read_text() if (ROOT / TABLE).is_file() else ""
    if have != dump(doc):
        print(f"{TABLE} is stale: run uv run --frozen python -m pipeline.run_ids build", file=sys.stderr)
        return 1
    print(f"{TABLE}: {len(doc['runs'])} runs, figures equal")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
