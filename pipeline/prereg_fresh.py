"""Fresh-case pre-registrations at the model freeze: as-of inputs, their archives and the one freeze-time command.

What:   Raleigh (raleigh_missing_middle_2021) and Grand Rapids (grand_rapids_housing_now_2018) are pre-registered from
        the freeze candidate after freeze-checklist items 5-9 (docs/TUNING-PROGRAM.md, criterion 10; D-078, D-083).
        Commands:
          status          what each pre-registration needs and whether it is in place (no model output, no values).
          asof [case...]  builds each case's as-of inputs with `pipeline.retrocast build` into GLASSBOX_ASOF_DIR
                          (default outputs/asof, so a worktree whose data/asof is shared never writes there), checks
                          that every table is cut at the vintage public on the as-of date and that no sealed
                          county-year or sealed place-year is in it (row counts only), writes a byte-reproducible
                          archive <case>_asof_<date>.tar.gz and the committed record
                          validation/retrocasts/<case>/asof_archive.json (table and archive SHA-256s, source files,
                          seal checks). With --refit, also runs `pipeline.retrocast refit` into a scratch folder: new
                          refit files are added; a committed refit that differs is reported, never overwritten.
          share <case>    a city's share of homes in its primary county, from the as-of ACS 5-year release
                          (B25001, summary level 155, place within county): the D-102 primary-county form.
          run --model T   the freeze-time command (`make prereg-fresh MODEL=T`). Refuses, before any model run,
                          unless T is an annotated model-freeze-* tag on HEAD, checklist items 5-9 are marked done
                          (validation/freeze_checklist.json) and item 10 is not, the tree is clean, each case's
                          definition is approved (no "proposed" status), each case's effect donor list is committed
                          under the committed effect spec (D-274), neither case was ever pre-registered, each
                          as-of folder matches its committed record and holds no sealed row, and each refit matches
                          its record and the code it came from is unchanged, and each case's protocol v2 fields
                          (validation/retrocasts/fresh_v2_fields.json; prereg.json `registration_v2`) pass P7's
                          registration check (D-270). Then it pre-registers both cases
                          (`pipeline.retrocast prereg`, same commit), commits and pushes them, writes the copy-ready
                          email for Paul (commit hash, branch, push time, path, P10/P50/P90, SHA-256) and stamps each
                          pre-registration (`pipeline.retrocast timestamp`), then commits and pushes the proofs.
          stage --model T (D-280) the same gates, model runs and checks as `run`; then the two prereg.json files and the
                          email for Paul are moved to outputs/prereg_fresh/<T>/staged/ with a manifest of their SHA-256s;
                          nothing is committed, pushed or stamped (`make prereg-fresh-stage MODEL=T`).
          publish --model T --approved <sha256> (D-280) no model run: refuses unless the staged manifest's SHA-256 is the
                          approved one, it was staged at this freeze commit and every staged file still matches; then
                          commits, pushes and stamps exactly those files as `run` does (`make prereg-fresh-publish`).
          dry-run         the same `run` on a synthetic repository (synthetic cases, tables and forecasts; no real
                          county, no network), twice, and checks the two results are byte-identical.
Why:    The fresh score must test the final model (D-078) and be able to fail (D-083); one scripted command removes
        hand steps between the freeze tag and the pre-registration.
Never:  loads outcomes (no outcome loader is imported or called; `score` is not run) and prints no forecast value:
        Wake (NC) and Kent (MI) are in masked states (D-157), so model output goes to log files under outputs/, and
        the email text, which carries the forecast ranges Paul asked for, goes to a file for Paul only.
Usage:  uv run python -m pipeline.prereg_fresh {status|asof|share|run|dry-run} ...
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import polars as pl

from pipeline import retrocast as R
from pipeline import sealed as S

CASE_IDS = ("raleigh_missing_middle_2021", "grand_rapids_housing_now_2018")
CHECKLIST = "validation/freeze_checklist.json"
REQUIRED_DONE = (5, 6, 7, 8, 9)  # freeze criterion 10: "after items 5-9"
PREREG_ITEM = 10
ASOF_DEFAULT = "outputs/asof"
ARCHIVE_DIR = "outputs/asof_archive"
WORK_DIR = "outputs/prereg_fresh"
RECORD = "asof_archive.json"
REFIT_FILES = ("baseline_range_errors.json", "place_2_4_range_errors.json")
# The code a refit depends on: if any of these changed since the recorded refit, the refit is stale (re-run `asof --refit`).
REFIT_CODE_PATHS = ("cli", "model", "pipeline", "adapters", "assumptions", "validation/sealed_county_years.json",
                    "validation/retrocasts/fresh_cases.json", "package-lock.json", "uv.lock")
REMOTE = "origin"
SYNTH_TIME = dt.datetime(2026, 12, 1, 12, 0, 0, tzinfo=dt.timezone.utc)


class Refused(SystemExit):
    """A gate refused; nothing was run or written."""


def _root() -> Path:
    return R.ROOT


def _git(*args: str, check: bool = True) -> str:
    p = subprocess.run(["git", *args], cwd=_root(), capture_output=True, text=True)
    if check and p.returncode != 0:
        raise Refused(f"git {' '.join(args)} failed: {p.stderr.strip()}")
    return p.stdout.strip()


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def asof_root() -> Path:
    """The as-of folder root: GLASSBOX_ASOF_DIR (relative to the repository) or outputs/asof."""
    return _root() / os.environ.get("GLASSBOX_ASOF_DIR", ASOF_DEFAULT)


@contextlib.contextmanager
def _to_log(path: Path):
    """Send this process's stdout and stderr (and its children's) to `path`: model and back-test output may hold
    masked-state values (D-157), so it is logged, never shown."""
    path.parent.mkdir(parents=True, exist_ok=True)
    sys.stdout.flush()
    sys.stderr.flush()
    saved = os.dup(1), os.dup(2)
    with path.open("ab") as f:
        os.dup2(f.fileno(), 1)
        os.dup2(f.fileno(), 2)
        try:
            yield
        finally:
            sys.stdout.flush()
            sys.stderr.flush()
            os.dup2(saved[0], 1)
            os.dup2(saved[1], 2)
            os.close(saved[0])
            os.close(saved[1])


# --- Archive (byte-reproducible) ---------------------------------------------------------------------------------
def deterministic_archive(folder: Path, dest: Path) -> dict:
    """folder → dest (.tar.gz): members sorted, times 0, owner 0/"" , mode 0644, gzip header without name or time, so
    the same files always give the same bytes. Returns the archive's SHA-256, size and every member's SHA-256."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    members = []
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0, compresslevel=9) as gz:
        with tarfile.open(fileobj=gz, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            for p in sorted(x for x in folder.rglob("*") if x.is_file()):
                data = p.read_bytes()
                info = tarfile.TarInfo(f"{folder.name}/{p.relative_to(folder).as_posix()}")
                info.size, info.mtime, info.mode, info.uid, info.gid, info.uname, info.gname = len(data), 0, 0o644, 0, 0, "", ""
                tar.addfile(info, io.BytesIO(data))
                members.append({"name": info.name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
    dest.write_bytes(buf.getvalue())
    return {"file": dest.name, "sha256": sha256_file(dest), "bytes": dest.stat().st_size, "members": members}


def restore_archive(archive: Path, root: Path) -> None:
    """Unpack an archive made by `deterministic_archive` under root (regular files only, no absolute or parent paths)."""
    with tarfile.open(archive, "r:gz") as tar:
        for m in tar.getmembers():
            if not m.isfile() or m.name.startswith("/") or ".." in Path(m.name).parts:
                raise Refused(f"{archive.name}: unexpected member {m.name!r}")
        tar.extractall(root, filter="data")


# --- Vintage and seal checks (counts and years only, never values) ------------------------------------------------
def _place_first_sealed(case_id: str) -> int | None:
    fc = json.loads(R.FRESH.read_text())
    return next((int(s["first_sealed_year"]) for s in fc.get("sealed_places", []) if s["case_id"] == case_id), None)


# States whose county permit rows an as-of run reads besides its own: cli/run.ts REFERENCE_FIPS (06), the TOD anchor
# (24031), the missing-middle reference (41051) and the commercial-land anchor (12).
RUN_READS_STATES = ("06", "12", "24", "41")


def seal_and_vintage_check(case: dict, folder: Path) -> dict:
    """Every annual series cut at the last year public on the as-of date (pipeline.retrocast SERIES rules), the ACS
    release public then, no sealed county-year of this case (validation/sealed_county_years.json) and no sealed
    place-year in the folder. Other cases' sealed county-years may sit in the national table (the build copies it,
    D-151): they are counted, every fit drops them at load (D-087), and the check fails if they lie in a state the
    as-of run reads. Only row counts and years are read from the tables."""
    as_of = dt.date.fromisoformat(case["as_of_date"])
    man = json.loads((folder / "asof_manifest.json").read_text())
    expect = {t: R.last_published_year(as_of, m) for t, (m, _, _) in R.SERIES.items()}
    if case.get("place"):
        expect["permits_place_annual"] = R.last_published_year(as_of, R.SERIES["permits_county_annual"][0])
    vint = {t: man["last_year"].get(t) == y for t, y in expect.items()}
    permits = pl.read_parquet(folder / "permits_county_annual.parquet", columns=["geoid", "year"])
    rules = S.sealed_rules()
    own = [r for r in rules if r["case_id"] == case["id"]]
    expr = lambda rs: pl.any_horizontal([pl.lit(False)] + [pl.col("geoid").str.starts_with(r["prefix"]) & (pl.col("year") >= r["from"]) for r in rs])
    own_rows = permits.filter(expr(own)).height
    others = permits.filter(expr([r for r in rules if r["case_id"] != case["id"]]))
    other_states = sorted(set(others["geoid"].str.slice(0, 2).to_list()))
    max_permit_year = int(permits["year"].max())
    out = {"as_of_date": case["as_of_date"], "vintages_follow_as_of_rules": all(vint.values()),
           "vintage_mismatches": sorted(t for t, ok in vint.items() if not ok),
           "acs_vintage": man["acs_vintage"], "acs_vintage_public_on_as_of": man["acs_vintage"] == R.acs_vintage(as_of),
           "county_permits_last_year": max_permit_year, "own_sealed_county_year_rows": own_rows,
           "other_cases_sealed_county_year_rows": others.height, "other_cases_sealed_states": other_states,
           "not_real_time": {t: v["status"] for t, v in sorted(man["tables"].items()) if v["status"] != "real_time"}}
    ok = (out["vintages_follow_as_of_rules"] and out["acs_vintage_public_on_as_of"] and bool(own) and own_rows == 0
          and max_permit_year <= expect["permits_county_annual"] and not set(other_states) & {case["state"], *RUN_READS_STATES})
    place_file = folder / "permits_place_annual.parquet"
    if place_file.exists():
        first = _place_first_sealed(case["id"])
        geo = [c for c in ("geoid", "fips_place") if c in pl.read_parquet_schema(place_file)]
        pf = pl.read_parquet(place_file, columns=[*geo[:1], "year"])  # identifiers and years only, never a value
        years = pf["year"]
        own_place = bool(geo) and set(pf[geo[0]].cast(pl.Utf8).unique().to_list()) <= {case["place"]["geoid"], case["place"]["geoid"][2:]}
        out["place_last_year"], out["place_first_sealed_year"], out["place_rows_only_the_case_place"] = int(years.max()), first, own_place
        ok = ok and first is not None and int(years.max()) < first and own_place
    out["ok"] = ok
    return out


# --- As-of build, archive and record -------------------------------------------------------------------------------
def _record_path(case_id: str) -> Path:
    return R.CASE_OUT / case_id / RECORD


def _tables_digest(tables: dict) -> str:
    return hashlib.sha256(json.dumps({k: v["sha256"] for k, v in sorted(tables.items())}, sort_keys=True).encode()).hexdigest()


def _overlay_status(case_id: str) -> str | None:
    """The overlay's `status` (None once approved: the field is removed on approval); a malformed overlay counts as unapproved."""
    import yaml
    ov = yaml.safe_load((R.CASE_OUT / case_id / "overlay.yaml").read_text())
    if not isinstance(ov, dict):
        return "malformed overlay"
    return str(ov["status"]) if "status" in ov else None


def _overlay_sha(case_id: str) -> str | None:
    p = R.CASE_OUT / case_id / "overlay.yaml"
    return sha256_file(p) if p.exists() else None


def _refit(case_id: str, log: Path, replace: tuple[str, ...] = (), ruling: str | None = None, prior: dict | None = None) -> dict:
    """Refit into a scratch copy of the case folder; compare with the committed files. New files are copied in; a
    committed file that differs is left as it is and reported (status 'differs'), unless it is named in `replace`
    (a ruling to regenerate it, e.g. D-203): then it is overwritten and only its old and new SHA-256 are recorded."""
    case_dir = R.CASE_OUT / case_id
    (_root() / WORK_DIR).mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix=f"refit_{case_id}_", dir=_root() / WORK_DIR))
    (scratch / case_id).mkdir()
    for name in ("overlay.yaml",):
        if (case_dir / name).exists():
            shutil.copyfile(case_dir / name, scratch / case_id / name)
    saved = R.CASE_OUT
    R.CASE_OUT = scratch
    try:
        with _to_log(log):
            R.refit(case_id)
    finally:
        R.CASE_OUT = saved
    files, statuses = {}, {}
    replaced = None
    for name in REFIT_FILES:
        new = scratch / case_id / name
        if not new.exists():
            continue
        old = case_dir / name
        if not old.exists():
            case_dir.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(new, old)
            statuses[name] = "new"
        elif sha256_file(new) == sha256_file(old):
            statuses[name] = "matches committed"
        elif name in replace:
            replaced = {"old_sha256": sha256_file(old), "new_sha256": sha256_file(new), "ruling": ruling}
            shutil.copyfile(new, old)
            statuses[name] = "regenerated"
            print(f"{case_id}: {name} regenerated: old sha256 {replaced['old_sha256']}, new sha256 {replaced['new_sha256']}")
        else:
            statuses[name] = "differs"
        earlier = ((prior or {}).get("files", {}).get(name) or {}).get("replaced")
        if statuses[name] != "regenerated" and earlier and earlier.get("new_sha256") == sha256_file(old):
            replaced = earlier  # keep the record of a ruled replacement while the file is unchanged
        files[name] = {"sha256": sha256_file(old), **({"regenerated_sha256": sha256_file(new)} if statuses[name] == "differs" else {}),
                       **({"replaced": replaced} if statuses[name] == "regenerated" or (earlier and replaced is earlier) else {})}
    shutil.rmtree(scratch)
    head = _git("rev-parse", "HEAD")
    return {"files": files, "status": statuses, "ok": bool(files) and all(s != "differs" for s in statuses.values()),
            "code_commit": head, "code_paths": list(REFIT_CODE_PATHS), "code_dirty": bool(_git("status", "--porcelain", "--", *REFIT_CODE_PATHS)),
            "case_file_sha256": R._case_sha(case_id), "overlay_sha256": _overlay_sha(case_id)}


def build_asof(case_id: str, refit: bool = False, replace: tuple[str, ...] = (), ruling: str | None = None) -> dict:
    """Build, check, archive and record one case's as-of inputs (see the module docstring)."""
    R.ASOF_ROOT = asof_root()
    case = R.load_case(case_id)
    work = _root() / WORK_DIR
    log = work / f"asof_{case_id}.log"
    with _to_log(log):
        folder = R.build(case_id)
    check = seal_and_vintage_check(case, folder)
    if not check["ok"]:
        raise Refused(f"{case_id}: as-of folder fails its vintage or seal check (counts only): {json.dumps(check)}")
    man = json.loads((folder / "asof_manifest.json").read_text())
    old = json.loads(_record_path(case_id).read_text()) if _record_path(case_id).exists() else {}
    if not refit and old.get("tables_digest") == _tables_digest(man["tables"]) and old.get("as_of_date") == case["as_of_date"]:
        # A rebuild (e.g. in another checkout) that reproduces the recorded tables leaves the record and archive as they are.
        print(f"{case_id}: rebuilt tables match {RECORD} byte for byte; record left unchanged")
        return old
    prov = json.loads((folder / "provenance.json").read_text())
    built = dt.datetime.now(dt.timezone.utc)
    arch = deterministic_archive(folder, _root() / ARCHIVE_DIR / f"{case_id}_asof_{case['as_of_date']}.tar.gz")
    record = {
        "description": "As-of inputs of a fresh case (pipeline/prereg_fresh.py): every table as it stood on the as-of date, with its "
                       "SHA-256. A rebuild reproduces the tables byte for byte; the archive (git-ignored, outputs/asof_archive) is byte-reproducible "
                       "from a folder, and differs between rebuilds only in provenance.json's fetch times. "
                       "`make prereg-fresh` refuses if the folder it pre-registers from differs from these tables.",
        "case_id": case_id, "as_of_date": case["as_of_date"], "built_on": built.date().isoformat(),
        "build_code_commit": _git("rev-parse", "HEAD"),
        "build_command": f"GLASSBOX_ASOF_DIR={os.environ.get('GLASSBOX_ASOF_DIR', ASOF_DEFAULT)} uv run python -m pipeline.retrocast build {case_id}",
        "acs_vintage": man["acs_vintage"], "last_year": man["last_year"],
        "tables": {k: {"status": v["status"], "sha256": v["sha256"]} for k, v in sorted(man["tables"].items())},
        "tables_digest": _tables_digest(man["tables"]),
        "sources": [{"id": s["id"], "table": s.get("table"), "version": s["version"],
                     **({"files": [{k: f[k] for k in ("url", "sha256") if k in f} for f in s["files"]]} if s.get("files") else {})}
                    for s in prov["sources"]],
        "archive": {k: arch[k] for k in ("file", "sha256", "bytes")} | {"location": f"{ARCHIVE_DIR}/{arch['file']}"},
        "checks": check,
    }
    if old and old.get("tables_digest") != record["tables_digest"]:
        print(f"{case_id}: the rebuilt tables differ from the recorded ones (record updated; review before committing)", file=sys.stderr)
    if refit:
        record["refit"] = _refit(case_id, work / f"refit_{case_id}.log", replace, ruling, old.get("refit")) | {"as_of_tables_digest": record["tables_digest"]}
    elif old.get("refit") and old["refit"].get("as_of_tables_digest") == record["tables_digest"]:
        record["refit"] = old["refit"]
    _record_path(case_id).parent.mkdir(parents=True, exist_ok=True)
    _record_path(case_id).write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n")
    print(f"{case_id}: {len(record['tables'])} tables as of {case['as_of_date']}; checks ok; archive {arch['file']} sha256 {arch['sha256']}"
          + (f"; refit {record['refit']['status']}" if refit else ""))
    return record


def check_replace_ruling(refit: bool, ruling: str | None, argv: list[str], cases: list[str]) -> None:
    """--replace-refit needs --refit, cases named on the command line and a ruling whose DECISIONS.md row names each."""
    if not refit:
        raise Refused("--replace-refit needs --refit")
    if not all(c in argv for c in cases):
        raise Refused("--replace-refit: name the case(s) explicitly")
    rows = (_root() / "docs/DECISIONS.md").read_text().splitlines()
    if not ruling or not re.fullmatch(r"D-\d{3}", ruling) or not all(any(r.startswith(f"| {ruling} |") and c in r for r in rows) for c in cases):
        raise Refused("--replace-refit needs --ruling D-NNN whose docs/DECISIONS.md row names each case")


def place_county_share(case_id: str) -> dict:
    """Share of a city's homes in its primary county from the ACS 5-year release public on the as-of date (B25001
    housing units, summary level 155: place within county). Only shares are returned."""
    from adapters.national import census_acs_seq as ad
    case = R.load_case(case_id) if (R.CASES / f"{case_id}.json").exists() else None
    if not case:
        raise Refused(f"{case_id}: no case file")
    place = case["place"]
    v = R.acs_vintage(dt.date.fromisoformat(case["as_of_date"]))
    if v >= 2021:
        raise Refused("place_county_share reads the sequence-file releases (before 2021)")
    st = case["state"]
    src = {"fetch": {"vintage": v, "states": [st]}}
    raw, _ = R._fetch(f"acs5_seq_{v}", [(u, n) for u, n, _ in ad.requests(src)])
    raw, _ = R._fetch(f"acs5_seq_{v}", ad.files_after_lookup(raw, src))
    cells = ad._lookup_cells((raw / ad.LOOKUP).read_text(encoding="latin-1"), v)["b25001"]
    ab = ad.STATE_DIRS[st][1]
    parts: dict[str, str] = {}  # logrecno -> county FIPS
    import csv
    with (raw / f"g{v}5{ab}.csv").open(encoding="latin-1") as f:
        for r in csv.reader(f):
            if r[2] == "155" and r[3] == "00" and r[48].split("US")[1][:2] == st:
                g = r[48].split("US")[1]  # state + place + county
                if g[2:7] == place["geoid"][2:]:
                    parts[r[4]] = st + g[7:10]
    units: dict[str, float] = {}
    with zipfile_text(raw / ad._seq_name(v, st, cells["_seq"]), f"e{v}5{ab}{cells['_seq']:04d}000.txt") as text:
        for r in csv.reader(io.StringIO(text)):
            if r[5] in parts:
                units[parts[r[5]]] = float(r[cells["001"]])
    total = sum(units.values())
    if not total:
        raise Refused(f"{case_id}: no summary-level-155 rows found for place {place['geoid']}")
    return {"acs_vintage": v, "counties": sorted(units), "share": {c: round(u / total, 4) for c, u in sorted(units.items())},
            "source": f"ACS {v - 4}-{v} 5-year (public on the as-of date), B25001 housing units, summary level 155 (place within county)"}


@contextlib.contextmanager
def zipfile_text(path: Path, member: str):
    import zipfile
    with zipfile.ZipFile(path) as z:
        yield z.read(member).decode("latin-1")


# --- Gates for the freeze-time command ----------------------------------------------------------------------------
def gate_model_tag(model: str | None) -> str:
    """The freeze tag: given, named model-freeze-*, annotated, on HEAD."""
    if not model or not model.strip():
        raise Refused("a freeze tag is required: make prereg-fresh MODEL=<model-freeze-* tag>")
    if not model.startswith(R.FREEZE_TAG_PREFIX) or model.startswith(R.FREEZE_CANDIDATE_PREFIX):
        raise Refused(f"{model!r} is not a {R.FREEZE_TAG_PREFIX}* tag (candidate tags are not a freeze, D-229)")
    kind = _git("cat-file", "-t", f"refs/tags/{model}", check=False)
    if kind != "tag":
        raise Refused(f"{model}: no annotated tag of that name ({'lightweight tag' if kind else 'not found'})")
    head = _git("rev-parse", "HEAD")
    if _git("rev-parse", f"refs/tags/{model}^{{commit}}") != head:
        raise Refused(f"{model} does not point at HEAD {head[:8]}: check out the freeze commit itself")
    on_head = [t for t in _git("tag", "--points-at", "HEAD", "--list", f"{R.FREEZE_TAG_PREFIX}*").split("\n")
               if t and not t.startswith(R.FREEZE_CANDIDATE_PREFIX)]  # a candidate tag on the same commit is not a second freeze
    if on_head != [model] or R.freeze_tag_of(head, _root()) != model:
        raise Refused(f"HEAD {head[:8]} must carry exactly one {R.FREEZE_TAG_PREFIX}* tag, {model}; it carries {on_head}")
    return head


def gate_freeze_manifest() -> None:
    """D-280: every input the freeze manifest pins is present with its SHA-256 (before any model run)."""
    from pipeline import freeze_manifest
    try:
        freeze_manifest.require("make prereg-fresh", _root())
    except SystemExit as e:
        raise Refused(str(e)) from None


def gate_checklist() -> dict:
    """Items 5-9 marked done, each with evidence; item 10 (this pre-registration) not yet done."""
    p = _root() / CHECKLIST
    if not p.exists():
        raise Refused(f"{CHECKLIST} missing: the freeze checklist must record items 5-9 as done")
    items = {int(i["item"]): i for i in json.loads(p.read_text())["items"]}
    open_ = [n for n in REQUIRED_DONE if items.get(n, {}).get("status") != "done" or not str(items.get(n, {}).get("evidence", "")).strip()]
    if open_:
        raise Refused(f"freeze checklist items {open_} are not marked done with evidence ({CHECKLIST}); "
                      "Raleigh and Grand Rapids are pre-registered only after items 5-9")
    if items.get(PREREG_ITEM, {}).get("status") == "done":
        raise Refused(f"freeze checklist item {PREREG_ITEM} is already marked done: the fresh cases are pre-registered once")
    return items


EFFECT_SPEC = "validation/retrocasts/fresh_effect_spec.json"
EFFECT_SPEC_KEYS = ("estimators", "outcome_series", "pre_period", "scored_years", "base_years", "donors", "placebos", "gate", "labels", "model_comparison")


def gate_effect_spec() -> dict:
    """D-229: the effect-estimation specification is committed, unchanged and covers both cases before any
    pre-registration; its SHA-256 and commit are recorded with each registration."""
    path = _root() / EFFECT_SPEC
    if not path.exists():
        raise Refused(f"{EFFECT_SPEC} missing: the effect-estimation specification is registered before any pre-registration (D-229)")
    if not _git("ls-files", EFFECT_SPEC) or _git("status", "--porcelain", "--", EFFECT_SPEC):
        raise Refused(f"{EFFECT_SPEC}: commit it (unchanged) before pre-registering (D-229)")
    spec = json.loads(path.read_text())
    missing = [k for k in EFFECT_SPEC_KEYS if k not in spec.get("common", {})] + [c for c in CASE_IDS if c not in spec.get("cases", {})]
    if missing:
        raise Refused(f"{EFFECT_SPEC}: incomplete ({', '.join(missing)})")
    return {"path": EFFECT_SPEC, "sha256": sha256_file(path), "commit": _git("log", "-1", "--format=%H", "--", EFFECT_SPEC)}


V2_FIELDS = "validation/retrocasts/fresh_v2_fields.json"


def _seed() -> int:
    """The production seed (assumptions/baseline.yaml `seed`), which the as-of run uses."""
    import yaml
    base = yaml.safe_load((_root() / "assumptions/baseline.yaml").read_text())
    return int(next(x["value"] for x in base["parameters"] if x.get("id") == "seed"))


def v2_fields(case: dict, tables: dict, registered: str, freeze_tag: str | None) -> dict:
    """The protocol v2 registration of one fresh case (P7; D-270), stored as prereg.json `registration_v2`. Built from
    settings, the case file, the as-of tables' statuses and the protocol only: no model output, outcome or sealed value."""
    from pipeline import protocol_v2 as P2
    proto = P2.load_protocol(_root())
    spec = json.loads((_root() / V2_FIELDS).read_text())
    common, own = spec["common"], spec["cases"][case["id"]]
    first, last = (int(y) for y in case["outcome"]["years"])
    reform_year = int(case["reform_date"][:4])
    not_rt = sorted(t for t, v in tables.items() if v.get("status") != "real_time")
    draft = _root() / own["draft"]
    reg = {
        "protocol": P2.PROTOCOL_PATH, "protocol_version": proto["version"], "protocol_sha256": P2.protocol_sha256(_root()),
        "experiment": own["experiment"], "registered": registered, "decision": spec["decision"], "blind_test": common["blind_test"],
        "label": common["label"], "label_basis": common["label_basis"], "supplied_paths": [],
        "vintage_label": "revised-history diagnostic" if not_rt else "strict", "vintage_basis": {"rule": common["vintage_rule"], "tables_not_real_time": not_rt},
        "verdict": common["verdict"], "gate": common["gate"], "gate_basis": common["gate_basis"], "scoreboards": common["scoreboards"], "gating": common["gating"],
        "candidate": common["candidate"] + (f" ({freeze_tag})" if freeze_tag else ""), "benchmark": common["benchmark"],
        "test_set": {"outcome": f"{case['outcome']['source']}; quantity {case['forecast']['measure']} at {case['forecast']['geography']} level",
                     "origins": [int(case["as_of_date"][:4])], "horizon_years": last - first + 1, "scored_years": list(range(first, last + 1)),
                     "last_outcome_year": last, "rows": 1, "state_fips": [case["state"]], "groups": {}},
        "holdout": {"unit": "reform_episode", "states": [case["state"]],
                    "episodes": [{"id": case["id"], "states": [case["state"]], "reform_year": reform_year, "status": "sealed", "market": "city",
                                  "post_years": [y for y in range(first, last + 1) if y > reform_year],
                                  **({"note": f"the scored years also include the reform year {reform_year} (effective {case['reform_date']}), as approved"}
                                     if first <= reform_year else {})}]},
        "margins": {}, "noninferiority": [], "seed": _seed(),
        "development": {"episodes": [], "states": [], "uses_sealed_or_locked": False},
        "place_specific_exceptions": own["place_specific_exceptions"], "disclosures": own["disclosures"],
        "draft": {"path": own["draft"], "sha256": sha256_file(draft) if draft.exists() else None},
    }
    reg["adequacy"] = P2.adequacy(reg, proto)
    return reg


def v2_problems(reg: dict, case_id: str) -> list[str]:
    """P7's registration check, plus the case binding (the held-out episode is this case) and the ruling that D-083's rule
    decides while v2 is reported beside it (D-273)."""
    from pipeline import protocol_v2 as P2
    errs = P2.check_registration(reg, P2.load_protocol(_root()))
    if reg.get("gate") != "report_only" or reg.get("gating"):  # Paul 2026-10-22 (D-273): D-083 decides, v2 shown beside
        errs.append("the fresh cases' v2 fields are reported beside the D-083 verdict, never gating (gate report_only, gating [])")
    eps = (reg.get("holdout") or {}).get("episodes") or [{}]
    if len(eps) != 1 or eps[0].get("id") != case_id:
        errs.append(f"the held-out episode must be {case_id}")
    return errs


def gate_v2(case: dict, rec: dict, freeze_tag: str | None, registered: str) -> dict:
    """Before any model run: the case's v2 registration passes P7's check (D-270)."""
    if not (_root() / V2_FIELDS).exists():
        raise Refused(f"{V2_FIELDS} missing: the fresh pre-registrations carry protocol v2 fields (VALIDATION-PROTOCOL-V2 section 11)")
    reg = v2_fields(case, rec["tables"], registered, freeze_tag)
    errs = v2_problems(reg, case["id"])
    if errs:
        raise Refused(f"{case['id']}: protocol v2 registration check fails: {'; '.join(errs)}")
    return reg


EFFECT_DONORS = "effect_donors.json"


def gate_effect_donors(case_id: str, spec: dict, case: dict | None = None) -> dict:
    """D-274: the case's donor list (pipeline/fresh_effect.py donors, pre-period rows only) is committed, unchanged,
    built under the committed effect spec and from pre-period years only; its SHA-256 and commit are recorded."""
    rel = f"validation/retrocasts/{case_id}/{EFFECT_DONORS}"
    path = _root() / rel
    if not path.exists():
        raise Refused(f"{case_id}: no {rel}: build the donor list from pre-period rows (`uv run python -m pipeline.fresh_effect donors {case_id}`) and commit it before pre-registering (D-274)")
    if not _git("ls-files", rel) or _git("status", "--porcelain", "--", rel):
        raise Refused(f"{case_id}: {rel}: commit it (unchanged) before pre-registering (D-274)")
    rec = json.loads(path.read_text())
    if rec.get("case_id") != case_id or rec.get("spec_sha256") != spec["sha256"]:
        raise Refused(f"{case_id}: {rel} was not built for this case under the committed effect spec (D-274)")
    if not rec.get("pool") or not rec.get("synthetic_control_donors") or int(rec["pre_period"][1]) >= int(rec["reform_year"]):
        raise Refused(f"{case_id}: {rel} is empty or reaches past the pre-period (D-274)")
    if case is not None and int(rec["reform_year"]) != dt.date.fromisoformat(case["reform_date"]).year:
        raise Refused(f"{case_id}: {rel} was built for another reform year than the case file's (D-274)")
    excl = _root() / "validation/retrocasts/fresh_donor_exclusions.json"
    if "exclusions_sha256" in rec and (not excl.exists() or rec["exclusions_sha256"] != sha256_file(excl)):
        raise Refused(f"{case_id}: {rel} was built under another reform exclusion list (D-274)")
    return {"path": rel, "sha256": sha256_file(path), "commit": _git("log", "-1", "--format=%H", "--", rel)}


def gate_clean() -> None:
    dirty = _git("status", "--porcelain")
    if dirty:
        raise Refused("the working tree must be clean at the freeze commit:\n" + dirty)
    if not _git("symbolic-ref", "--short", "-q", "HEAD", check=False):
        raise Refused("HEAD is detached: check out a branch at the freeze commit (the pre-registration is pushed to it)")


def gate_case(case_id: str) -> dict:
    """Approved definition, fresh, never pre-registered."""
    path = R.CASES / f"{case_id}.json"
    if not path.exists():
        raise Refused(f"{case_id}: no case file {path.relative_to(_root())}")
    raw = json.loads(path.read_text())
    if "status" in raw:
        raise Refused(f"{case_id}: case file status {raw['status'][:80]!r}: the definition must be approved first")
    appr = raw.get("approved") or {}
    dec = str(appr.get("decision", ""))
    decisions = (_root() / "docs/DECISIONS.md").read_text() if (_root() / "docs/DECISIONS.md").exists() else ""
    if appr.get("by") != "Paul" or not str(appr.get("on", "")).strip() or not re.fullmatch(r"D-\d{3}", dec) or not any(ln.startswith(f"| {dec} |") and case_id in ln for ln in decisions.splitlines()):
        raise Refused(f"{case_id}: no approval record: the case file needs \"approved\": {{\"by\": \"Paul\", \"on\": <date>, "
                      "\"decision\": <a D- number whose docs/DECISIONS.md row names this case id>}")
    if not (R.CASE_OUT / case_id / "overlay.yaml").exists():
        raise Refused(f"{case_id}: no overlay.yaml (judgment values derived blind from pre-cutoff text, as D-088)")
    ov = _overlay_status(case_id)
    if ov is not None:
        raise Refused(f"{case_id}: overlay.yaml status {ov!r}: the overlay must be approved (status removed) first")
    case = R.load_case(case_id)
    if case["label"] != "fresh":
        raise Refused(f"{case_id}: label {case['label']!r}, expected fresh")
    fc = json.loads(R.FRESH.read_text())
    entry = next((c for c in fc["cases"] if c["id"] == case_id), None)
    if not entry or "exposure" not in entry:
        raise Refused(f"{case_id}: fresh_cases.json needs this case with its exposure table (D-083)")
    pending = str((entry.get("proposed_definition") or {}).get("status", ""))
    if pending.startswith("proposed"):
        raise Refused(f"{case_id}: fresh_cases.json proposed_definition is {pending!r}: Paul's approval is recorded first")
    rel = (R.CASE_OUT / case_id / "prereg.json").relative_to(_root())
    if (_root() / rel).exists() or _git("log", "--all", "--format=%H", "--", str(rel)):
        raise Refused(f"{case_id}: {rel} exists or existed: a case is pre-registered once")
    return case


def gate_asof(case: dict) -> dict:
    """The as-of folder matches the committed record (restored from the archive if missing) and passes the checks."""
    case_id = case["id"]
    rp = _record_path(case_id)
    if not rp.exists():
        raise Refused(f"{case_id}: no {RECORD}: run `make asof-fresh CASE={case_id}` and commit the record")
    rec = json.loads(rp.read_text())
    if rec["as_of_date"] != case["as_of_date"]:
        raise Refused(f"{case_id}: record as of {rec['as_of_date']}, case file as of {case['as_of_date']}: rebuild")
    folder = asof_root() / case_id
    if not folder.exists():
        arch = _root() / rec["archive"]["location"]
        if not arch.exists() or sha256_file(arch) != rec["archive"]["sha256"]:
            raise Refused(f"{case_id}: as-of folder {folder.relative_to(_root())} missing and no matching archive at {rec['archive']['location']}: "
                      f"rebuild it with `uv run python -m pipeline.prereg_fresh asof {case_id}` (it must reproduce the recorded tables)")
        restore_archive(arch, folder.parent)
    man = json.loads((folder / "asof_manifest.json").read_text())
    stray = sorted({p.stem for p in folder.glob("*.parquet")} ^ set(rec["tables"]))
    if stray:
        raise Refused(f"{case_id}: as-of folder tables differ in name from {RECORD}: {stray}")
    have = {k: sha256_file(folder / f"{k}.parquet") for k in man["tables"]}
    want = {k: v["sha256"] for k, v in rec["tables"].items()}
    if have != want or {k: v["sha256"] for k, v in man["tables"].items()} != want:
        bad = sorted(k for k in set(have) | set(want) if have.get(k) != want.get(k))
        raise Refused(f"{case_id}: as-of tables differ from {RECORD}: {bad}")
    check = seal_and_vintage_check(case, folder)
    if not check["ok"]:
        raise Refused(f"{case_id}: as-of folder fails its vintage or seal check: {json.dumps(check)}")
    return rec


def gate_refit(case: dict, rec: dict) -> None:
    """Committed refit files equal the recorded ones, made from these tables by code unchanged since."""
    case_id, ref = case["id"], rec.get("refit")
    if not ref or not ref.get("ok") or ref.get("code_dirty"):
        raise Refused(f"{case_id}: no clean refit recorded (or a regenerated refit differs from the committed one): "
                      f"run `make asof-fresh CASE={case_id}` and resolve before tagging the freeze")
    if ref.get("as_of_tables_digest") != rec["tables_digest"]:
        raise Refused(f"{case_id}: the recorded refit was made from other as-of tables")
    for name, f in ref["files"].items():
        p = R.CASE_OUT / case_id / name
        if not p.exists() or sha256_file(p) != f["sha256"]:
            raise Refused(f"{case_id}: {name} differs from the refit record")
    if _git("cat-file", "-t", ref["code_commit"], check=False) != "commit":
        raise Refused(f"{case_id}: refit code commit {ref['code_commit'][:8]} not in this repository")
    if ref.get("case_file_sha256") != R._case_sha(case_id) or ref.get("overlay_sha256", "missing") != _overlay_sha(case_id):
        raise Refused(f"{case_id}: the case file or overlay changed since the refit: re-run `make asof-fresh CASE={case_id}`")
    paths = sorted(set(REFIT_CODE_PATHS) | set(ref.get("code_paths", [])))  # a record cannot narrow the check
    changed = _git("diff", "--name-only", ref["code_commit"], "HEAD", "--", *paths)
    if changed:
        raise Refused(f"{case_id}: code used by the refit changed since {ref['code_commit'][:8]} ({len(changed.splitlines())} files): "
                      f"re-run `make asof-fresh CASE={case_id}` on the freeze candidate")


# --- The freeze-time command ------------------------------------------------------------------------------------
def _default_prereg(case_id: str, log: Path) -> None:
    env = {**os.environ, "GLASSBOX_ASOF_DIR": str(asof_root().relative_to(_root()))}
    with log.open("ab") as f:
        p = subprocess.run([sys.executable, "-m", "pipeline.retrocast", "prereg", case_id], cwd=_root(), env=env, stdout=f, stderr=f)
    if p.returncode != 0:
        raise Refused(f"{case_id}: prereg failed (exit {p.returncode}); its log {log.relative_to(_root())} may hold masked-state values (D-157)")


def _default_timestamp(case_id: str, log: Path) -> bool:
    with log.open("ab") as f:
        return subprocess.run([sys.executable, "-m", "pipeline.retrocast", "timestamp", case_id, "--remote", REMOTE],
                              cwd=_root(), stdout=f, stderr=f).returncode == 0


def _commit(paths: list[str], message: str, trailer: str | None) -> str:
    """Commit as the freeze commit's author address (the project address; no address is written in this file)."""
    _git("add", "--", *paths)
    msg = message + (f"\n\n{trailer}" if trailer else "")
    _git("-c", f"user.email={_git('log', '-1', '--format=%ae', 'HEAD')}", "commit", "-q", "-m", msg)
    return _git("rev-parse", "HEAD")


def _ai_log_row(day: str, what: str, check: str) -> None:
    tool = os.environ.get("PREREG_FRESH_TOOL", "make prereg-fresh (scripted)")
    p = _root() / "docs/AI-USE-LOG.md"
    with p.open("a") as f:
        f.write(f"| {day} | {tool} | {what} | {check} |\n")


def email_text(model: str, tag_commit: str, branch: str, pushed_at: str, regs: list[dict]) -> str:
    """Copy-ready plain-text email for Paul (no addresses in it)."""
    lines = [f"Subject: Glassbox fresh-case pre-registrations pushed ({model})", "",
             "Paul,", "",
             "Raleigh and Grand Rapids are pre-registered from the freeze candidate and pushed. No outcome data were loaded;",
             "Scoring waits until each timestamp proof is upgraded to a Bitcoin attestation (timestamp-verify), committed",
             "and pushed; a pending proof is refused (D-229).", "",
             f"Freeze tag: {model} (commit {tag_commit})",
             f"Branch: {branch}",
             f"Push time (UTC): {pushed_at}", ""]
    for r in regs:
        q = r["forecast_80pct"]
        lines += [f"Case: {r['case_id']}",
                  f"  Commit hash: {r['commit']}",
                  f"  Path: {r['path']}",
                  f"  P10 / P50 / P90: {q['p10']} / {q['p50']} / {q['p90']}",
                  f"  SHA-256: {r['sha256']}"] + ([f"  Effect-estimation spec: {r['effect_spec']['path']} (SHA-256 {r['effect_spec']['sha256']}, commit {r['effect_spec']['commit']})"]
                                                    if r.get("effect_spec") else []) \
            + ([f"  Effect donor list: {r['effect_donors']['path']} (SHA-256 {r['effect_donors']['sha256']}, commit {r['effect_donors']['commit']})"] if r.get("effect_donors") else []) + [""]
    return "\n".join(lines)


STAGED = "staged"  # D-280: <work>/staged holds what a publish will push, outside the tree


def _staged_dir(model: str) -> Path:
    return _root() / WORK_DIR / str(model) / STAGED


def verify_staged(model: str, approved: str | None, head: str) -> dict:
    """D-280: the staged manifest's SHA-256 is the one Paul approved, it was staged from this freeze commit, and every
    staged file still has the SHA-256 the manifest records. Returns the manifest."""
    d = _staged_dir(model)
    man_path = d / "manifest.json"
    if not man_path.exists():
        raise Refused(f"nothing staged for {model}: run `make prereg-fresh-stage MODEL={model}` first")
    if not approved or not re.fullmatch(r"[0-9a-f]{64}", approved):
        raise Refused("publish needs --approved <the staged manifest's full SHA-256, as Paul approved it>")
    if sha256_file(man_path) != approved:
        raise Refused(f"the staged manifest's SHA-256 {sha256_file(man_path)[:16]}... is not the approved {approved[:16]}...: nothing published")
    man = json.loads(man_path.read_text())
    if man.get("model") != model or man.get("freeze_commit") != head:
        raise Refused(f"the staged files were made from {man.get('model')} at {str(man.get('freeze_commit'))[:8]}, not {model} at {head[:8]}")
    want_files = {f"{c}/prereg.json" for c in CASE_IDS} | {"email_draft.txt"}
    if set(man.get("files", {})) != want_files or man.get("tree_paths") != {c: f"validation/retrocasts/{c}/prereg.json" for c in CASE_IDS}:
        raise Refused("the staged manifest does not list exactly the two pre-registrations and the email draft: nothing published")
    branch = _git("symbolic-ref", "--short", "HEAD")
    if man.get("branch") != branch:
        raise Refused(f"the staged files were made on branch {man.get('branch')}, not {branch}: check out the staged branch")
    for rel, want in man["files"].items():
        f = d / rel
        if not f.exists() or sha256_file(f) != want:
            raise Refused(f"staged file {rel} is missing or changed since staging (SHA-256 differs from the approved manifest): nothing published")
    return man


def run(model: str | None, *, prereg_fn=None, timestamp_fn=None, now=None, trailer: str | None = None, mode: str = "run",
        approved: str | None = None) -> dict:
    """The freeze-time command. Every gate runs before the first model run; see the module docstring.
    D-280 modes: "run" (pre-register, commit, push, stamp: the original one step), "stage" (the same model runs and
    checks, then the files to be pushed and the email for Paul are moved out of the tree with their SHA-256s, nothing
    committed or pushed), "publish" (no model run: the staged files, refused unless the staged manifest's SHA-256 is
    the one Paul approved and every file still matches it, are committed, pushed and stamped as "run" does)."""
    if mode not in ("run", "stage", "publish"):
        raise Refused(f"mode {mode!r}")
    now = now or (lambda: dt.datetime.now(dt.timezone.utc))
    prereg_fn, timestamp_fn = prereg_fn or _default_prereg, timestamp_fn or _default_timestamp
    head = gate_model_tag(model)
    gate_freeze_manifest()
    gate_checklist()
    gate_clean()
    effect_spec = gate_effect_spec()
    branch = _git("symbolic-ref", "--short", "HEAD")
    R.ASOF_ROOT = asof_root()
    cases = [gate_case(c) for c in CASE_IDS]
    donors = {c["id"]: gate_effect_donors(c["id"], effect_spec, c) for c in cases}
    records = {c["id"]: gate_asof(c) for c in cases}
    for c in cases:
        gate_refit(c, records[c["id"]])
    for c in cases:  # D-270: P7 section 11, each registration's v2 fields pass the check before any model run
        gate_v2(c, records[c["id"]], model, now().date().isoformat())
    work = _root() / WORK_DIR / str(model)
    hold = work / "hold"
    if mode == "publish":  # no model run: the approved staged files go into the hold
        man = verify_staged(model, approved, head)
        for case_id in CASE_IDS:
            (hold / case_id).mkdir(parents=True)
            shutil.copyfile(_staged_dir(model) / case_id / "prereg.json", hold / case_id / "prereg.json")
    else:
        earlier = sorted(str(x.relative_to(_root())) for x in (_root() / WORK_DIR).glob("*/prereg_*.log")) + \
            sorted(str(x.relative_to(_root())) for x in (_root() / WORK_DIR).glob("*/hold")) + \
            sorted(str(x.relative_to(_root())) for x in (_root() / WORK_DIR).glob(f"*/{STAGED}"))
        if earlier:
            raise Refused("an earlier pre-registration attempt left files (a forecast may already exist): "
                          f"{', '.join(earlier)}; report it to Paul and move them aside by hand before re-running (D-083: pre-registered once)")
        # Both cases from the same commit: prereg refuses a dirty validation/, so each file is held aside until both exist.
        for case_id in CASE_IDS:
            prereg_fn(case_id, work / f"prereg_{case_id}.log")
            p = R.CASE_OUT / case_id / "prereg.json"
            if not p.exists():
                raise Refused(f"{case_id}: prereg wrote no prereg.json")
            (hold / case_id).mkdir(parents=True)
            shutil.move(p, hold / case_id / "prereg.json")
    regs = []
    for case_id in CASE_IDS:
        p = R.CASE_OUT / case_id / "prereg.json"
        shutil.move(hold / case_id / "prereg.json", p)
        pre = json.loads(p.read_text())
        problems = [k for k, ok in {
            "prereg keys": all(k in pre for k in R.PREREG_KEYS) and pre.get("label") == "fresh" and pre.get("case_id") == case_id,
            "numeric p10/p50/p90": all(isinstance((pre.get("forecast_80pct") or {}).get(x), (int, float)) and not isinstance(pre["forecast_80pct"][x], bool)
                                       for x in ("p10", "p50", "p90")),
            "fresh fields": R._fresh_inputs_ok(pre),
            "code commit is the freeze commit": pre.get("code_commit") == head, "freeze tag": pre.get("freeze_tag") == model,
            "input tables are the recorded as-of tables": pre.get("input_tables_sha256") == {k: v["sha256"] for k, v in records[case_id]["tables"].items()},
            "case file": pre.get("case_file_sha256") == R._case_sha(case_id),
            "protocol v2 registration (D-270)": isinstance(pre.get("registration_v2"), dict) and not v2_problems(pre["registration_v2"], case_id)
                and pre["registration_v2"] == v2_fields(R.load_case(case_id), records[case_id]["tables"], pre["registration_v2"].get("registered"), model)}.items() if not ok]
        if problems:
            raise Refused(f"{case_id}: pre-registration check failed ({', '.join(problems)}); nothing committed")
        if mode == "publish" and sha256_file(p) != man["files"][f"{case_id}/prereg.json"]:  # D-280: what is committed is what was approved
            raise Refused(f"{case_id}: the file to commit differs from the approved staged file: nothing committed")
        regs.append({"case_id": case_id, "path": str(p.relative_to(_root())), "sha256": sha256_file(p), "forecast_80pct": pre["forecast_80pct"],
                     "effect_spec": effect_spec, "effect_donors": donors[case_id]})
    shutil.rmtree(hold)
    if mode == "stage":  # D-280: out of the tree with their SHA-256s; nothing committed or pushed
        d = _staged_dir(model)
        files = {}
        for r in regs:
            (d / r["case_id"]).mkdir(parents=True)
            shutil.move(_root() / r["path"], d / r["case_id"] / "prereg.json")
            files[f"{r['case_id']}/prereg.json"] = r["sha256"]
        (d / "email_draft.txt").write_text(email_text(model, head, branch, "(set when published)",
                                                      [{**r, "commit": "(set when published)"} for r in regs]))
        files["email_draft.txt"] = sha256_file(d / "email_draft.txt")
        if _git("status", "--porcelain"):  # before the manifest, so a failed stage leaves nothing that looks approvable
            raise Refused("staging left the tree changed: nothing may be committed by staging; no manifest written")
        (d / "manifest.json").write_text(json.dumps({"model": model, "freeze_commit": head, "branch": branch,
                                                    "staged_at": now().isoformat(timespec="seconds"), "decision": "D-280",
                                                    "tree_paths": {r["case_id"]: r["path"] for r in regs},
                                                    "effect_spec": effect_spec, "effect_donors": donors, "files": files}, indent=1) + "\n")
        summary = {"model": model, "freeze_commit": head, "staged": str(d.relative_to(_root())),
                   "manifest": str((d / "manifest.json").relative_to(_root())), "manifest_sha256": sha256_file(d / "manifest.json"),
                   "files": files, "effect_spec": effect_spec, "effect_donors": donors,
                   "publish": f"make prereg-fresh-publish MODEL={model} APPROVED=<manifest_sha256, after Paul's approval>"}
        print(json.dumps(summary, indent=1))
        print(f"{d.relative_to(_root())}/email_draft.txt holds the forecast ranges for Paul only; do not print it (D-157).")
        return summary
    day = now().date().isoformat()
    _ai_log_row(day, f"Pre-registered {', '.join(CASE_IDS)} from {model} with `make prereg-fresh`", "freeze gates passed; prereg.json fresh fields checked")
    commit = _commit([r["path"] for r in regs] + ["docs/AI-USE-LOG.md"],
                     f"Pre-register the fresh cases Raleigh and Grand Rapids from {model} (D-078, D-083)", trailer)
    push = subprocess.run(["git", "push", "--atomic", REMOTE, f"HEAD:refs/heads/{branch}", f"refs/tags/{model}"], cwd=_root(), capture_output=True, text=True)
    if push.returncode != 0:
        raise Refused(f"push failed (pre-registration committed locally as {commit[:8]}): {push.stderr.strip()}")
    pushed_at = now().isoformat(timespec="seconds")
    for r in regs:
        r["commit"] = commit
    email = work / "email.txt"
    email.write_text(email_text(model, head, branch, pushed_at, regs))
    stamped = {c: timestamp_fn(c, work / f"timestamp_{c}.log") for c in CASE_IDS}
    proof_commit = None
    if all(stamped.values()):
        paths = [str((R.CASE_OUT / c / n).relative_to(_root())) for c in CASE_IDS for n in ("prereg.json.ots", R.TIMESTAMP_RECORD)]
        _ai_log_row(day, "Timestamp proofs and records of the two fresh pre-registrations (D-083)", "tags prereg/<case> on the prereg commit; proofs commit to prereg.json SHA-256")
        proof_commit = _commit(paths + ["docs/AI-USE-LOG.md"], "Timestamp proofs of the fresh-case pre-registrations (D-083)", trailer)
        push = subprocess.run(["git", "push", REMOTE, f"HEAD:refs/heads/{branch}"], cwd=_root(), capture_output=True, text=True)
        if push.returncode != 0:
            raise Refused(f"pushing the proofs failed (committed locally as {proof_commit[:8]}): {push.stderr.strip()}")
    summary = {"model": model, "branch": branch, "prereg_commit": commit, "pushed_at": pushed_at, "proof_commit": proof_commit,
               "timestamped": stamped, "email": str(email.relative_to(_root())), "email_sha256": sha256_file(email),
               "prereg_sha256": {r["case_id"]: r["sha256"] for r in regs}, "effect_spec": regs[0]["effect_spec"] if regs else None,
               "effect_donors": {r["case_id"]: r["effect_donors"] for r in regs},
               "ots": "recorded pending; scoring requires the upgraded proof committed and pushed (timestamp-verify; D-229)"}
    print(json.dumps(summary, indent=1))
    print(f"The email text ({summary['email']}) holds the forecast ranges for Paul only; do not print it (D-157).")
    if not all(stamped.values()):
        raise Refused(f"timestamp failed for {[c for c, ok in stamped.items() if not ok]}: re-run "
                      "`uv run python -m pipeline.retrocast timestamp <case>`, then commit and push the proof and record")
    return summary


# --- Status (inventory) ---------------------------------------------------------------------------------------------
def status() -> list[dict]:
    """One row per requirement of the two pre-registrations: ready or missing, with the reason (no values)."""
    R.ASOF_ROOT = asof_root()
    rows: list[dict] = []

    def check(what: str, fn) -> object:
        try:
            out = fn()
            rows.append({"what": what, "ready": True, "detail": out if isinstance(out, str) else ""})
            return out
        except (SystemExit, OSError, KeyError, ValueError) as e:
            rows.append({"what": what, "ready": False, "detail": str(e)[:300]})
            return None

    check("freeze checklist items 5-9 marked done, item 10 open", lambda: gate_checklist() and "ok")
    check("freeze manifest: pinned inputs present with their SHA-256 (D-280)", lambda: gate_freeze_manifest() or "ok")
    check("effect-estimation specification committed (D-229)", lambda: gate_effect_spec()["sha256"][:12])
    tags = [t for t in _git("tag", "--list", f"{R.FREEZE_TAG_PREFIX}*").split("\n") if t and not t.startswith(R.FREEZE_CANDIDATE_PREFIX)]
    rows.append({"what": "annotated model-freeze-* tag", "ready": bool(tags), "detail": ", ".join(tags) or "none yet"})
    rows.append({"what": "signing key: not required (D-203: OpenTimestamps proof plus the pushed hash; prereg/<case> tags unsigned, recorded as such)",
                 "ready": True, "detail": "configured" if R.signing_key_configured() else "none (not required)"})
    rule = json.loads(R.FRESH.read_text()).get("pass_fail_rule", {})
    rows.append({"what": "pass/fail rule fixed with its four conditions (D-083)", "ready": bool(rule.get("interval_score_80_better_than_distribution")), "detail": ""})
    for case_id in CASE_IDS:
        check(f"{case_id}: case file present, definition approved, never pre-registered", lambda: gate_case(case_id) and "ok")
        check(f"{case_id}: effect donor list committed, pre-period only (D-274)", lambda: gate_effect_donors(case_id, gate_effect_spec())["sha256"][:12])
        path = R.CASES / f"{case_id}.json"
        if not path.exists():
            continue
        case = {**json.loads(path.read_text()), "id": case_id}

        def overlay() -> str:
            if not (R.CASE_OUT / case_id / "overlay.yaml").exists():
                raise Refused("no overlay.yaml (judgment values derived blind from pre-cutoff text, as D-088)")
            st = _overlay_status(case_id)
            if st is not None:
                raise Refused(f"overlay present, not approved: {st[:60]}")
            return "ok"

        def refit() -> str:
            rec = gate_asof(case)
            gate_refit(case, rec)
            return "ok"

        check(f"{case_id}: refit overlay present", overlay)
        check(f"{case_id}: protocol v2 registration fields pass P7's check (D-270)",
              lambda: gate_v2(R.load_case(case_id), json.loads(_record_path(case_id).read_text()), None, dt.date.today().isoformat()) and "ok")
        rec = check(f"{case_id}: as-of inputs built, archived, recorded and checked",
                    lambda: (lambda r: f"as of {r['as_of_date']}, archive sha256 {r['archive']['sha256'][:16]}")(gate_asof(case)))
        if rec:
            check(f"{case_id}: refit recorded, matching and current", refit)
    return rows


# --- Dry run on a synthetic repository ------------------------------------------------------------------------------
SYNTH_ENV = {"GIT_AUTHOR_NAME": "synthetic", "GIT_AUTHOR_EMAIL": "test", "GIT_COMMITTER_NAME": "synthetic", "GIT_COMMITTER_EMAIL": "test",
             "GIT_AUTHOR_DATE": "2026-12-01T12:00:00+00:00", "GIT_COMMITTER_DATE": "2026-12-01T12:00:00+00:00", "GIT_CONFIG_NOSYSTEM": "1",
             "GIT_CONFIG_GLOBAL": os.devnull}


def make_synthetic_repo(base: Path, *, checklist_done: tuple[int, ...] = (1, 2, 3, 4, 5, 6, 7, 8, 9)) -> Path:
    """A throwaway git repository with synthetic copies of everything the command reads: two fresh cases under the
    real case ids (state 99, county 99001/99002, invented numbers), their as-of folders, records and refit files, a
    freeze checklist, a model-freeze tag on HEAD and a bare remote. No real county and no network."""
    repo, remote = base / "repo", base / "remote.git"
    repo.mkdir(parents=True)
    env = {**os.environ, **SYNTH_ENV}
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True, env=env).stdout.strip()
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True, capture_output=True, env=env)
    git("init", "-q", "-b", "main")
    git("config", "commit.gpgsign", "false")
    git("config", "tag.gpgsign", "false")
    git("remote", "add", "origin", str(remote))
    (repo / ".gitignore").write_text("outputs/\ndata/\n")
    (repo / "docs").mkdir()
    (repo / "docs/AI-USE-LOG.md").write_text("| date | tool | what | check |\n|---|---|---|---|\n")
    (repo / "docs/DECISIONS.md").write_text(f"| D-900 | 2026-11-30 | synthetic approval of {CASE_IDS[0]} and {CASE_IDS[1]} | x | x |\n")
    v = repo / "validation"
    (v / "retrocasts/cases").mkdir(parents=True)
    # Protocol v2 (D-270): the real protocol and v2 settings, a synthetic seed.
    shutil.copyfile(R.ROOT / "validation/protocol_v2.json", v / "protocol_v2.json")
    shutil.copyfile(R.ROOT / V2_FIELDS, repo / V2_FIELDS)
    (repo / "assumptions").mkdir()
    (repo / "assumptions/baseline.yaml").write_text("parameters:\n  - id: seed\n    value: 99\n")
    # D-280: a synthetic pinned input and its freeze manifest (the data file is git-ignored, as the real one is).
    (repo / "data/processed").mkdir(parents=True)
    (repo / "data/processed/pinned.bin").write_bytes(b"synthetic pinned input\n")
    (v / "freeze3").mkdir()
    (v / "freeze3/freeze_manifest.json").write_text(json.dumps({"pinned_inputs": [{"path": "data/processed/pinned.bin",
        "sha256": hashlib.sha256(b"synthetic pinned input\n").hexdigest(), "basis": "synthetic"}]}, indent=1))
    (v / "sealed_county_years.json").write_text(json.dumps({"counties": [
        {"prefix": "99001", "from": 2021, "case_id": CASE_IDS[0]}, {"prefix": "99002", "from": 2018, "case_id": CASE_IDS[1]}]}, indent=1))
    rule = {"abs_log_error_max": 0.6931, "pit_range": [0.1, 0.9], "interval_score_80_better_than": ["no_reform_baseline_median", "last5_average_x_years"],
            "interval_score_80_better_than_distribution": ["no_reform_baseline_distribution"]}
    # case id → (as-of date, reform date, place, county, first forecast year, first sealed year)
    specs = {CASE_IDS[0]: ("2020-12-31", "2021-08-05", "9900100", "99001", 2021, 2021), CASE_IDS[1]: ("2018-12-17", "2018-12-18", "9900200", "99002", 2019, 2018)}
    (v / "retrocasts/fresh_effect_spec.json").write_text(json.dumps({"common": {k: "synthetic" for k in EFFECT_SPEC_KEYS},
                                                                    "cases": {c: {"region": "synthetic"} for c in CASE_IDS}}, indent=1))
    spec_sha = sha256_file(v / "retrocasts/fresh_effect_spec.json")
    (v / "retrocasts/fresh_cases.json").write_text(json.dumps({
        "cases": [{"id": c, "exposure": {"rows": [], "note": "synthetic"}} for c in CASE_IDS], "pass_fail_rule": rule,
        "sealed_places": [{"case_id": c, "geoid": s[2], "first_sealed_year": s[5]} for c, s in specs.items()]}, indent=1))
    items = [{"item": n, "text": f"synthetic item {n}", "status": "done" if n in checklist_done else "open",
              "evidence": f"synthetic evidence {n}" if n in checklist_done else ""} for n in range(1, 12)]
    (v / "freeze_checklist.json").write_text(json.dumps({"items": items}, indent=1))
    for c, (as_of, reform, place, county, start, _) in specs.items():
        (v / f"retrocasts/cases/{c}.json").write_text(json.dumps({
            "id": c, "label": "fresh", "reform": "synthetic", "reform_date": reform, "as_of_date": as_of, "state": "99",
            "place": {"geoid": place, "county": county, "single_county": True, "structure": "2-4"}, "horizon_start_year": start,
            "forecast": {"geography": "place", "measure": "with_reform_2_4"}, "scoring_rule": "synthetic",
            "outcome": {"loader": "synthetic", "years": [start, start + 4], "source": "synthetic"},
            "approved": {"by": "Paul", "on": "2026-11-30", "decision": "D-900"}}, indent=1))
        d = v / f"retrocasts/{c}"
        d.mkdir()
        for i, name in enumerate(REFIT_FILES):
            (d / name).write_text(json.dumps({"synthetic": i}) + "\n")
        (d / "overlay.yaml").write_text(f"version: retrocast-refit-{c}\nparameters: []\n")
        ry = int(reform[:4])
        (d / EFFECT_DONORS).write_text(json.dumps({"case_id": c, "spec_sha256": spec_sha, "pre_period": [2000, ry - 1], "reform_year": ry,
                                                   "pool": [{"key": "99synthetic", "pre_mean": 10.0, "log_distance": 0.0}],
                                                   "synthetic_control_donors": {"main": ["99synthetic"]}}, indent=1) + "\n")
    git("add", ".")
    git("commit", "-q", "-m", "synthetic base")
    # As-of folders (git-ignored) and their records, committed.
    for c, (as_of, reform, place, county, start, _) in specs.items():
        a = dt.date.fromisoformat(as_of)
        folder = repo / ASOF_DEFAULT / c
        folder.mkdir(parents=True)
        last = {t: R.last_published_year(a, m) for t, (m, _, _) in R.SERIES.items()} | {"permits_place_annual": R.last_published_year(a, 6)}
        tables = {}
        for t, y in last.items():
            if t == "permits_place_annual":
                df = pl.DataFrame({"geoid": [place] * 5, "year": list(range(y - 4, y + 1)), "units_2": [2, 4, 6, 8, 10], "units_34": [3, 3, 3, 3, 3]})
            else:
                df = pl.DataFrame({"geoid": [county] * 3, "year": [y - 2, y - 1, y], "value": [1.0, 2.0, 3.0]})
            df.write_parquet(folder / f"{t}.parquet", compression="snappy")
            tables[t] = {"status": "real_time", "sha256": sha256_file(folder / f"{t}.parquet")}
        (folder / "asof_manifest.json").write_text(json.dumps({"case_id": c, "as_of_date": as_of, "acs_vintage": R.acs_vintage(a), "last_year": last, "tables": tables}, indent=1))
        (folder / "provenance.json").write_text(json.dumps({"sources": []}))
        arch = deterministic_archive(folder, repo / ARCHIVE_DIR / f"{c}_asof_{as_of}.tar.gz")
        record = {"case_id": c, "as_of_date": as_of, "tables": tables, "tables_digest": _tables_digest(tables),
                  "archive": {"file": arch["file"], "sha256": arch["sha256"], "bytes": arch["bytes"], "location": f"{ARCHIVE_DIR}/{arch['file']}"},
                  "refit": {"files": {n: {"sha256": sha256_file(v / f"retrocasts/{c}/{n}")} for n in REFIT_FILES}, "ok": True, "code_dirty": False,
                            "code_commit": git("rev-parse", "HEAD"), "code_paths": list(REFIT_CODE_PATHS), "as_of_tables_digest": _tables_digest(tables),
                            "case_file_sha256": hashlib.sha256((v / f"retrocasts/cases/{c}.json").read_bytes()).hexdigest()[:16],
                            "overlay_sha256": sha256_file(v / f"retrocasts/{c}/overlay.yaml")}}
        (v / f"retrocasts/{c}/{RECORD}").write_text(json.dumps(record, indent=1) + "\n")
    git("add", ".")
    git("commit", "-q", "-m", "synthetic as-of records")
    git("tag", "-a", "model-freeze-synthetic", "-m", "synthetic freeze")
    git("push", "-q", "origin", "main")
    return repo


def synthetic_prereg(case_id: str, log: Path) -> None:
    """Stands in for `pipeline.retrocast prereg` in the dry run: a well-formed fresh prereg.json with invented
    numbers (no model run)."""
    if _git("status", "--porcelain", "--", *R.PREREG_CLEAN):  # as pipeline.retrocast prereg does
        raise Refused("commit code, assumption, validation and case changes before pre-registering")
    case = json.loads((R.CASES / f"{case_id}.json").read_text())
    rec = json.loads(_record_path(case_id).read_text())
    k = 1 + CASE_IDS.index(case_id)
    q = {"p10": 10.0 * k, "p50": 20.0 * k, "p90": 40.0 * k}
    fc = json.loads(R.FRESH.read_text())
    pre = {"case_id": case_id, "label": "fresh", "pass_fail_rule": fc["pass_fail_rule"],
           "benchmarks": {"no_reform_baseline_median": {"value": 15.0 * k}, "last5_average_x_years": {"value": 18.0 * k},
                          "no_reform_baseline_distribution": {"quantiles": {"p10": 8.0 * k, "p50": 15.0 * k, "p90": 30.0 * k}}},
           "freeze_tag": R.freeze_tag_of(_git("rev-parse", "HEAD"), _root()), "exposure": {"rows": []},
           "external_timestamp": {"tag": R.PREREG_TAG_PREFIX + case_id, "ots_proof": "prereg.json.ots"},
           "forecast_80pct": q, "scoring_rule": case["scoring_rule"], "run_id": f"synthetic-{k}", "code_commit": _git("rev-parse", "HEAD"),
           "case_file_sha256": R._case_sha(case_id), "input_tables_sha256": {t: v["sha256"] for t, v in rec["tables"].items()}}
    pre["registration_v2"] = v2_fields({**case, "id": case_id}, rec["tables"], SYNTH_TIME.date().isoformat(), pre["freeze_tag"])
    out = R.CASE_OUT / case_id / "prereg.json"
    out.write_text(json.dumps(pre, indent=1) + "\n")
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("synthetic prereg\n")


def synthetic_timestamp(case_id: str, log: Path) -> bool:
    """Stands in for `pipeline.retrocast timestamp`: an unsigned annotated tag on the prereg commit and a minimal
    proof header committing to prereg.json's SHA-256 (no OpenTimestamps client, no network)."""
    p = R.CASE_OUT / case_id / "prereg.json"
    commit = _git("log", "-1", "--format=%H", "--", str(p.relative_to(_root())))
    _git("tag", "-a", "--no-sign", "-m", f"synthetic prereg {case_id}", R.PREREG_TAG_PREFIX + case_id, commit)
    p.with_name("prereg.json.ots").write_bytes(R.OTS_MAGIC + b"\x01\x08" + hashlib.sha256(p.read_bytes()).digest() + b"\x00synthetic")
    (p.parent / R.TIMESTAMP_RECORD).write_text(json.dumps({"case_id": case_id, "prereg_commit": commit, "synthetic": True}, indent=1) + "\n")
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("synthetic timestamp\n")
    return True


@contextlib.contextmanager
def bound_to(repo: Path):
    """Point pipeline.retrocast and pipeline.sealed at another repository for the duration (dry run, tests)."""
    saved_r = {k: getattr(R, k) for k in ("ROOT", "CASES", "CASE_OUT", "FRESH", "ASOF_ROOT")}
    saved_s = S.SEALED_FILE
    saved_env = {k: os.environ.get(k) for k in SYNTH_ENV}
    R.ROOT, R.CASES, R.CASE_OUT = repo, repo / "validation/retrocasts/cases", repo / "validation/retrocasts"
    R.FRESH, R.ASOF_ROOT = repo / "validation/retrocasts/fresh_cases.json", repo / ASOF_DEFAULT
    S.SEALED_FILE = repo / "validation/sealed_county_years.json"
    os.environ.update(SYNTH_ENV)
    try:
        yield
    finally:
        for k, val in saved_r.items():
            setattr(R, k, val)
        S.SEALED_FILE = saved_s
        for k, val in saved_env.items():
            if val is None:
                os.environ.pop(k, None)
            else:
                os.environ.update({k: val})


def dry_run(base: Path) -> dict:
    """`run` on two identical synthetic repositories; the pre-registrations, email and archives must be byte-identical."""
    results = []
    for n in ("a", "b"):
        repo = make_synthetic_repo(base / n)
        with bound_to(repo), contextlib.redirect_stdout(io.StringIO()):
            s = run("model-freeze-synthetic", prereg_fn=synthetic_prereg, timestamp_fn=synthetic_timestamp, now=lambda: SYNTH_TIME)
        files = {p: sha256_file(repo / p) for p in [s["email"], *[f"validation/retrocasts/{c}/prereg.json" for c in CASE_IDS],
                                                     *[f"{ARCHIVE_DIR}/{x.name}" for x in sorted((repo / ARCHIVE_DIR).glob('*.tar.gz'))]]}
        results.append({"repo": str(repo), "prereg_commit": s["prereg_commit"], "proof_commit": s["proof_commit"], "files": files})
    same = results[0]["files"] == results[1]["files"] and results[0]["prereg_commit"] == results[1]["prereg_commit"]
    return {"byte_identical": same, "runs": results}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    a = sub.add_parser("asof")
    a.add_argument("cases", nargs="*", default=list(CASE_IDS))
    a.add_argument("--ruling", default=None, help="with --replace-refit: the D- number whose docs/DECISIONS.md row names each case")
    a.add_argument("--refit", action="store_true")
    a.add_argument("--replace-refit", action="append", default=[], choices=list(REFIT_FILES),
                   help="with --refit: overwrite this committed refit file if it no longer reproduces (only on a ruling; SHA-256s logged)")
    sh = sub.add_parser("share")
    sh.add_argument("case")
    r = sub.add_parser("run")
    r.add_argument("--model", default="")
    r.add_argument("--trailer", default=os.environ.get("PREREG_FRESH_TRAILER") or None)
    st = sub.add_parser("stage")
    st.add_argument("--model", default="")
    pb = sub.add_parser("publish")
    pb.add_argument("--model", default="")
    pb.add_argument("--approved", default="")
    pb.add_argument("--trailer", default=os.environ.get("PREREG_FRESH_TRAILER") or None)
    d = sub.add_parser("dry-run")
    d.add_argument("--out", default=None)
    args = ap.parse_args()
    if args.command == "status":
        for row in status():
            print(f"{'ready  ' if row['ready'] else 'MISSING'}  {row['what']}" + (f"  [{row['detail']}]" if row["detail"] else ""))
        return 0
    if args.command == "asof":
        if args.replace_refit:
            check_replace_ruling(args.refit, args.ruling, sys.argv[sys.argv.index("asof") + 1:], args.cases)
        for c in args.cases:
            build_asof(c, refit=args.refit, replace=tuple(args.replace_refit), ruling=args.ruling)
        return 0
    if args.command == "share":
        print(json.dumps(place_county_share(args.case), indent=1))
        return 0
    if args.command == "run":
        run(args.model, trailer=args.trailer)
        return 0
    if args.command == "stage":
        run(args.model, mode="stage")
        return 0
    if args.command == "publish":
        run(args.model, trailer=args.trailer, mode="publish", approved=args.approved)
        return 0
    base = Path(args.out) if args.out else Path(tempfile.mkdtemp(prefix="prereg_fresh_dry_"))
    res = dry_run(base)
    print(json.dumps(res, indent=1))
    return 0 if res["byte_identical"] else 1


if __name__ == "__main__":
    sys.exit(main())
