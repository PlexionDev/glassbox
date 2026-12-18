"""Replication archive of the published state figures, the offline rebuild of any state, and the citable dataset (D-536).

What:   build    `make archive`. Copies the exact input tables every published state run reads (replication/tables.json,
                 the register: each table's sources, licence and whether its terms allow redistribution) from
                 data/processed into one versioned folder, outputs/replication/glassbox-replication-<version>/, with
                 the committed quantiles of every published state run, the citable CSV and its data dictionary, the
                 citation file, the licence and source terms of every table, MANIFEST.json and SHA256SUMS; then packs
                 the folder into one reproducible .tar.gz (sorted names, zero timestamps and owners) and writes the
                 committed record replication/archive_manifest.json (every table's bytes and SHA-256, every state's
                 published run). A table whose terms do not allow redistribution is not copied: it is listed with the
                 command that fetches it. Writes nothing public: no upload, no release, no tag.
        verify   Checks an archive folder: every file against SHA256SUMS, every table against the committed record.
        rebuild  `make rebuild-state STATE=oh`. Remakes one state's published run from the archive's tables only
                 (node cli/run.ts with the published command and --data-dir <archive>/tables; no network), then
                 compares every published figure, every quantile, with the committed quantile file
                 (tools/repro_quantiles.py check). Stated tolerance: none; every quantile must be identical.
        csv      Writes glassbox_state_scenarios.csv (every working state by current law and every benchmark scenario,
                 P10, P50 and P90 and the scenario's plain label) from the committed quantile files, to --out (default
                 outputs/replication/). The same table goes into the archive; its SHA-256 is pinned in the committed
                 record, and make test checks it. It is not committed itself: the Rules Gate keeps data files out of
                 the repository except small extracts (R4).
Why:    Econometrician's item 3 and funder's item 6 (judges' round 2): the published figures of every state, not only
        Pennsylvania and New Hampshire, rebuilt exactly and offline from one archive, and a dataset a researcher can cite.
The one input outside the archive: a run reads the ADU uptake hold-out list (the California counties kept out of every
        ADU fit) from the locked test set, which is published with the repository at submission (D-558), not in the
        archive. The run reads it through one named input, GLASSBOX_ADU_HOLDOUT_FILE (cli/adu-lock.ts); this tool never
        opens, copies or hashes it.
Usage:  uv run --frozen python -m tools.replication_archive build [--out DIR] [--no-tar]
        uv run --frozen python -m tools.replication_archive csv [--out DIR]
        uv run --frozen python -m tools.replication_archive verify [ARCHIVE]
        uv run --frozen python -m tools.replication_archive rebuild --state oh [--archive DIR] [--adu-holdout FILE]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import yaml

from tools import repro_quantiles
from tools.bulk_archives import _gzip

ROOT = Path(__file__).resolve().parent.parent
REG_DIR = ROOT / "replication"
REGISTER = REG_DIR / "tables.json"
RECORD = REG_DIR / "archive_manifest.json"
CSV_NAME = "glassbox_state_scenarios.csv"
DICTIONARY = REG_DIR / "DATA_DICTIONARY.md"
CITATION = REG_DIR / "CITATION.cff"
README = REG_DIR / "README.md"
DATA = ROOT / "data" / "processed"
QUANT = ROOT / "validation" / "repro" / "quantiles"
CONFIG = ROOT / "app" / "bundles.config.json"
DISPLAY_RULES = ROOT / "app" / "display_rules.json"
ACCURACY = ROOT / "app" / "public" / "bundles" / "accuracy.json"
SOURCES = ROOT / "pipeline" / "sources.yaml"
OUT = ROOT / "outputs" / "replication"
HOLDOUT_ENV = "GLASSBOX_ADU_HOLDOUT_FILE"

SCENARIOS = [  # (id in the run, plain name, kind for the label rules in app/lib/resultLabels.ts)
    ("current_law", "Current law (no reform)", None),
    ("adu_benchmark", "ADU benchmark: one detached accessory dwelling unit allowed per single-family lot, no parking required", "adu"),
    ("missing_middle_benchmark", "Missing-middle benchmark: two to six homes allowed on single-family lots, up to three stories", "missing_middle"),
    ("parking_benchmark", "Parking benchmark: minimum parking requirements removed for buildings of two or more homes", "parking"),
    ("tod_benchmark", "Transit-oriented benchmark: higher density allowed within half a mile of major transit stops", "tod"),
    ("fee_benchmark", "Fee benchmark: development fees cut from $50,000 to $25,000 per home", "fees"),
    ("fee_companion_documented_fees", "Fee cut on documented local fees: the same 50% cut applied to each county's documented (or pooled) fee level", "fees"),
]
OPTIONAL = {"fee_companion_documented_fees"}  # a Pennsylvania-only companion: no row where a state's run has none
COLUMNS = ["state_fips", "state_abbr", "state_name", "scenario_id", "scenario_name", "measure", "p10", "p50", "p90", "status",
           "scenario_only", "label", "forecast_years", "run_id", "model_code_sha256", "rebuild_command", "figure_source"]
NO_FIGURE = ("no figure: the National Transit Database lists this state's rail stations by street address only, without map "
             "coordinates, so no station area can be counted, and a figure from bus stops alone would understate it; a gap in "
             "the data, not a finding that homes near transit would not be added")
FORECAST_YEARS = "2027-2031"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def register() -> dict:
    return json.loads(REGISTER.read_text())


def version() -> str:
    return register()["version"]


def states() -> list[dict]:
    """The working states: every state the app is built for (Montana is held back and is not among them)."""
    cfg = json.loads(CONFIG.read_text())
    held = {s["abbr"] for s in cfg.get("held_back", [])}
    return [s for s in cfg["states"] if s["abbr"] not in held]


def published_run(abbr: str) -> dict:
    return json.loads((QUANT / f"{abbr.lower()}.json").read_text())["run"]


def run_args(abbr: str) -> list[str]:
    """The published model command's arguments (after `node cli/run.ts`)."""
    cmd = published_run(abbr)["command"].split("&& ")[-1].split()
    if cmd[:2] != ["node", "cli/run.ts"]:
        raise ValueError(f"{abbr}: published command is not a cli/run.ts run: {cmd}")
    return cmd[2:]


def licences() -> dict[str, dict]:
    """Source id -> licence and terms, from the run's provenance record and the source registry."""
    out: dict[str, dict] = {}
    for s in yaml.safe_load(SOURCES.read_text())["sources"]:
        out[s["id"]] = {"publisher": s.get("publisher"), "license": s.get("license"), "terms_url": s.get("terms_url"),
                        "license_status": s.get("license_status")}
    prov = DATA / "provenance.json"
    if prov.exists():
        for s in json.loads(prov.read_text())["sources"]:
            out.setdefault(s["id"], {}).update({k: s[k] for k in ("publisher", "license") if s.get(k)})
    return out


# ---------------------------------------------------------------------------------------------------------- labels

def labels() -> dict[str, str]:
    """Each scenario kind's plain label, from the published label data (app/display_rules.json result_labels) and the
    committed ADU test record (bundles/accuracy.json, item locked_adu): never typed here, never read from a sealed file."""
    import re
    rules = json.loads(DISPLAY_RULES.read_text())["result_labels"]
    acc = json.loads(ACCURACY.read_text())
    it = next(x for x in acc["items"] if x.get("id") == "locked_adu")["value"]
    ratio = re.search(r"observed\s*÷\s*estimated\s+(\d+(?:\.\d+)?)", it["result"])
    band = re.search(r"within \[(\d+(?:\.\d+)?),\s*(\d+(?:\.\d+)?)\]", it["rule"])
    out = dict(rules["labels"])
    out["adu"] = rules["adu_label"].format(ratio=f"{float(ratio.group(1)):.2f}", low=band.group(1), high=band.group(2))
    return out


def csv_rows() -> list[dict]:
    lab = labels()
    rows = []
    for st in states():
        a = st["abbr"].lower()
        q = json.loads((QUANT / f"{a}.json").read_text())
        run, figs = q["run"], q["figures"]
        inc = figs["/scenarios/*/increment_vs_baseline/five_year_total"]
        by = {n: dict(zip(inc["quantiles"], v)) for n, v in zip(inc["name"], inc["values"])}
        base = figs["/baseline/five_year_total"]
        by["current_law"] = dict(zip(base["quantiles"], base["values"]))
        for sid, name, kind in SCENARIOS:
            if sid in OPTIONAL and sid not in by:
                continue
            v = by.get(sid)
            rows.append({
                "state_fips": st["fips"], "state_abbr": st["abbr"], "state_name": st["name"], "scenario_id": sid, "scenario_name": name,
                "measure": "homes permitted over the five years, current law" if sid == "current_law" else "homes added over the five years, against current law",
                "p10": v["p10"] if v else "", "p50": v["p50"] if v else "", "p90": v["p90"] if v else "",
                "status": "figure" if v else NO_FIGURE,
                "scenario_only": "yes" if kind in ("missing_middle", "parking", "tod", "fees") else "no",
                "label": lab[kind] if kind else "",
                "forecast_years": FORECAST_YEARS, "run_id": run["run_id"], "model_code_sha256": run["model_code_sha256"],
                "rebuild_command": f"make rebuild-state STATE={a}",
                "figure_source": f"validation/repro/quantiles/{a}.json",
            })
    return rows


def csv_text() -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(csv_rows())
    return buf.getvalue()


def write_csv(out: Path) -> int:
    text = csv_text()
    out.mkdir(parents=True, exist_ok=True)
    (out / CSV_NAME).write_text(text)
    print(f"{out / CSV_NAME}: {text.count(chr(10)) - 1} rows")
    return 0


# ---------------------------------------------------------------------------------------------------------- build

def archive_name() -> str:
    return f"glassbox-replication-v{version()}"


def record(tables: list[dict]) -> dict:
    reg = register()
    return {
        "about": "The committed record of the replication archive (tools/replication_archive.py build, D-536): every input table a "
                 "published state run reads, with its bytes and SHA-256, and every working state's published run. `make archive` "
                 "rewrites it; `verify` checks an archive against it.",
        "version": reg["version"],
        "archive": archive_name(),
        "sealed_input": reg["sealed_input"],
        "tables": tables,
        "withheld_tables": [t for t in reg["tables"] if not t["redistribute"]],
        "states": [{"abbr": s["abbr"], "fips": s["fips"], "name": s["name"], "run_id": published_run(s["abbr"])["run_id"],
                    "model_command": "node cli/run.ts " + " ".join(run_args(s["abbr"])),
                    "quantile_file": f"validation/repro/quantiles/{s['abbr'].lower()}.json",
                    "quantile_file_sha256": sha256(QUANT / f"{s['abbr'].lower()}.json")} for s in states()],
        "tolerance": "none: every quantile of every published figure identical",
        "csv": {"file": CSV_NAME, "rows": csv_text().count("\n") - 1, "sha256": hashlib.sha256(csv_text().encode()).hexdigest()},
    }


def licence_text(reg: dict) -> str:
    lic = licences()
    lines = ["# Licences and source terms of the archived tables", "",
             "Every table in `tables/` is a cleaned form of public data. Its sources, their publishers and the terms that allow it to be",
             "redistributed are below, from the project's source registry (pipeline/sources.yaml) and the run's provenance record",
             "(tables/provenance.json, which also gives every downloaded file's address, date and SHA-256). Credit the publishers",
             "when you reuse a table. The code is under the Apache License 2.0 (LICENSE in the repository).", ""]
    for t in reg["tables"]:
        lines += [f"## {t['file']}", "", f"- Redistributed in this archive: {'yes' if t['redistribute'] else 'no; fetch it with the command below'}",
                  f"- Why: {t['terms_note']}"]
        for sid in t["sources"]:
            s = lic.get(sid, {})
            lines.append(f"- Source `{sid}`: {s.get('publisher') or 'see the source registry'}; {s.get('license') or 'see the source registry'}")
        lines += [f"- Fetch command (needs network; results can differ when publishers revise their files): `{t['fetch']}`", ""]
    return "\n".join(lines)


def _tar(src: Path, dest: Path) -> None:
    with _gzip(dest) as gz, tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path in sorted(p for p in src.rglob("*") if p.is_file()):
            info = tarfile.TarInfo(f"{src.name}/{path.relative_to(src).as_posix()}")
            info.size, info.mtime, info.mode, info.uid, info.gid, info.uname, info.gname = path.stat().st_size, 0, 0o644, 0, 0, "", ""
            with path.open("rb") as f:
                tar.addfile(info, f)


def build(out: Path, tar: bool, write_record: bool = True, only: list[str] | None = None) -> Path:
    reg = register()
    dest = out / archive_name()
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "tables").mkdir(parents=True)
    tables = []
    for t in reg["tables"]:
        if not t["redistribute"] or (only and t["file"] not in only):
            continue
        src = DATA / t["file"]
        if not src.exists():
            raise FileNotFoundError(f"{src.relative_to(ROOT)} missing: build the live tables first (make data-live)")
        target = dest / "tables" / t["file"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
        tables.append({"file": t["file"], "bytes": target.stat().st_size, "sha256": sha256(target), "sources": t["sources"]})
    qdir = dest / "published" / "quantiles"
    qdir.mkdir(parents=True)
    for s in states():
        shutil.copyfile(QUANT / f"{s['abbr'].lower()}.json", qdir / f"{s['abbr'].lower()}.json")
    for f in (README, CITATION, DICTIONARY):
        shutil.copyfile(f, dest / f.name)
    (dest / CSV_NAME).write_text(csv_text())
    (dest / "LICENSES.md").write_text(licence_text(reg))
    rec = record(tables)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    (dest / "MANIFEST.json").write_text(json.dumps({**rec, "source_commit": commit or None,
                                                    "rebuild": "From a checkout of the source commit: make setup, then "
                                                               "make rebuild-state STATE=<abbr> ARCHIVE=<this folder>"}, indent=2) + "\n")
    files = sorted(p for p in dest.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    (dest / "SHA256SUMS").write_text("".join(f"{sha256(p)}  {p.relative_to(dest).as_posix()}\n" for p in files))
    if write_record and not only:
        RECORD.write_text(json.dumps(rec, indent=2) + "\n")
    if tar:
        _tar(dest, out / f"{archive_name()}.tar.gz")
    return dest


# ---------------------------------------------------------------------------------------------------------- verify

def verify(archive: Path, quiet: bool = False) -> list[str]:
    problems = []
    sums = archive / "SHA256SUMS"
    if not sums.exists():
        return [f"{archive}: no SHA256SUMS (not an archive folder; run make archive)"]
    for line in sums.read_text().splitlines():
        digest, rel = line.split("  ", 1)
        p = archive / rel
        if not p.exists():
            problems.append(f"{rel}: missing")
        elif sha256(p) != digest:
            problems.append(f"{rel}: SHA-256 differs from SHA256SUMS")
    rec = json.loads(RECORD.read_text())
    for t in rec["tables"]:
        p = archive / "tables" / t["file"]
        if p.exists() and sha256(p) != t["sha256"]:
            problems.append(f"tables/{t['file']}: not the table of the committed record ({RECORD.relative_to(ROOT)})")
    if not quiet:
        print(f"verify {archive}: " + ("every file matches SHA256SUMS and the committed record" if not problems else f"{len(problems)} problems"))
        for p in problems:
            print(f"  {p}")
    return problems


# ---------------------------------------------------------------------------------------------------------- rebuild

def rebuild(abbr: str, archive: Path, holdout: Path | None, out_dir: Path, tolerance: float = 0.0) -> int:
    abbr = abbr.lower()
    if abbr.upper() not in {s["abbr"] for s in states()}:
        print(f"rebuild: {abbr} is not a working state (app/bundles.config.json; Montana is held back)", file=sys.stderr)
        return 2
    tables = archive / "tables"
    if not tables.is_dir():
        print(f"rebuild: {archive} has no tables/ folder: run `make archive` (or unpack the archive) first", file=sys.stderr)
        return 2
    missing = [t["file"] for t in json.loads(RECORD.read_text())["tables"] if not (tables / t["file"]).exists()]
    if missing:
        print(f"rebuild: the archive lacks {', '.join(missing)}", file=sys.stderr)
        return 2
    probs = verify(archive, quiet=True)
    if probs:
        print("rebuild: the archive does not match its checksums:\n  " + "\n  ".join(probs), file=sys.stderr)
        return 1
    env = dict(os.environ)
    if holdout is not None:
        env[HOLDOUT_ENV] = str(holdout.resolve())
    target = out_dir / abbr
    target.mkdir(parents=True, exist_ok=True)
    cmd = ["node", "cli/run.ts", *run_args(abbr), "--data-dir", str(tables.resolve()), "--out-dir", str(target)]
    print(f"rebuild {abbr.upper()}: {' '.join(cmd)}")
    r = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-2000:] + r.stderr[-4000:], file=sys.stderr)
        print(f"rebuild {abbr.upper()}: FAIL (the run stopped)")
        return 1
    fips = next(s["fips"] for s in states() if s["abbr"].lower() == abbr)
    code = repro_quantiles.check(target / f"run_{fips}.json", abbr, tolerance)
    print(f"rebuild {abbr.upper()}: {'PASS' if code == 0 else 'FAIL'} against validation/repro/quantiles/{abbr}.json "
          f"(tolerance: {'none, every quantile identical' if tolerance == 0 else f'{tolerance:.2%}'})")
    return code


def default_archive() -> Path:
    return OUT / archive_name()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--out", type=Path, default=OUT)
    b.add_argument("--no-tar", action="store_true", help="the folder only, no .tar.gz")
    v = sub.add_parser("verify")
    v.add_argument("archive", type=Path, nargs="?")
    r = sub.add_parser("rebuild")
    r.add_argument("--state", required=True, help="two-letter state code, e.g. oh")
    r.add_argument("--archive", type=Path)
    r.add_argument("--adu-holdout", type=Path, help=f"the sealed ADU uptake hold-out list (sets {HOLDOUT_ENV}); default: its place in the repository")
    r.add_argument("--out-dir", type=Path, default=ROOT / "outputs" / "rebuild")
    r.add_argument("--tolerance", type=float, default=0.0)
    c = sub.add_parser("csv")
    c.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    if a.cmd == "build":
        dest = build(a.out, not a.no_tar)
        print(f"archive: {dest.relative_to(ROOT) if dest.is_relative_to(ROOT) else dest}" + ("" if a.no_tar else f" and {dest.name}.tar.gz"))
        print(f"record: {RECORD.relative_to(ROOT)}")
        return 0
    if a.cmd == "verify":
        return 1 if verify(a.archive or default_archive()) else 0
    if a.cmd == "rebuild":
        return rebuild(a.state, a.archive or default_archive(), a.adu_holdout, a.out_dir, a.tolerance)
    return write_csv(a.out)


if __name__ == "__main__":
    sys.exit(main())
