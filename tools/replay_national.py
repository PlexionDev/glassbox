"""Replay the v1.0.0 national release offline and issue a JSON receipt.

Use the original processed directory or replication archive and a prepared
Glassbox checkout. Require identical inputs, published commands and all
five-year quantiles. See docs/REPLICATION.md and replication/archive_manifest.json.
No acquisition, refitting, reference generation, or held-back state runs.
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zlib

# Independent of the supplied snapshot and of 'make archive', which rewrites the record.
PINNED = {
    "replication/archive_manifest.json": "a3851580c99007d16f45803007907ac40398259843110c4b87096499a9c9f58a",
    "replication/tables.json": "f02cd41705ed9735179f717d3c19123f3fb44b740aee8b72c10c4ec35f3d7199",
    "app/bundles.config.json": "60145e97db1b5a126d319edd74ef37c0794044d19f563116f3a8204a225957dc",
    "tools/replication_archive.py": "a0f6cda7ab03677ab536b59dbce58faa3353211709ad2b5f9430eec33e329aa5",
    "tools/repro_quantiles.py": "9bcc50ed91a8705b98eb4906b5aaf50a33022b9f499f35ddc45df9d7963f3bdf",
    "tools/published_names.py": "2de94ad5978baa589d860b5b9fc975b5531f5ec981006f426fc65b87f64b0b4c",
    "tools/bulk_archives.py": "dcc708224c30c901dd1485fe81d22f9ac6ceccc7f7cfb058a78d72beb5612e68",
    "tests/model/no-network.ts": "e94035dc76049e5cee3aa2301eaf77c205699a573c280d6da0cc528c4f704371",
    "package-lock.json": "1fd9775ba603bb796c891c98975ae05c82729a9874f150f660402b2f2e79df49",
}
MODEL = "f8f9e6babeabb1b482ff9d2624a10f22b05f779e3a8699b07f3cba05cef4a553"
CLI = "686355afbe404550a99f675a110d51ca2d85375ebf87455db7a7612429abeb34"
ASSUMPTIONS = "87ac16392bacbf1fd6e74c3d34cb5973eb733e4f8846f14e46cc1e7c5d60d986"
EXTRACTS = "d225a352d4932daa556f4b93c80ca75fd5f783eb274f8ea60e5c4d9fb20bec2e"
GAPS = {"CO", "OH"}
ERRORS = (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError,
          ImportError, tarfile.TarError, EOFError, zlib.error, subprocess.SubprocessError)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def unique(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, "Duplicate JSON key")
        obj[key] = value
    return obj


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def write(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(path)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def regular(path):
    require(path.resolve() == path and path.is_file(), f"Missing file or unexpected link at {path.name}")
    return path


def fingerprint(root, paths, *, names=False):
    h = hashlib.sha256()
    for path in paths:
        data = regular(path).read_bytes()
        if names:
            h.update(path.relative_to(root).as_posix().encode() + b"\0")
            data = hashlib.sha256(data).digest()
        h.update(data)
    return h.hexdigest()


def check_source(root):
    for name, pin in PINNED.items():
        require(digest(regular(root / name)) == pin, f"Release SHA-256 mismatch for {name}")
    require(fingerprint(root, sorted((root / "model/src").glob("*.ts"))) == MODEL, "Model source differs")
    require(fingerprint(root, sorted((root / "cli").glob("*.ts")), names=True) == CLI, "CLI differs")
    files = sorted(p for p in (root / "assumptions").rglob("*") if p.suffix in (".json", ".yaml"))
    require(fingerprint(root, files, names=True) == ASSUMPTIONS, "Assumptions differ")


def command(s):
    require(s["abbr"] != "MT" and s["fips"] != "30", "State withheld")
    args = ["node", "cli/run.ts", "--state", s["fips"]]
    if s["abbr"] not in ("PA", "NH"):
        args += ["--sensitivity", "skip"]
    require(s["model_command"] == " ".join(args), f"{s['abbr']} command mismatch")
    return args


def references(root, summary):
    check_source(root)
    sys.path.insert(0, str(root))
    from tools import replication_archive as archive, repro_quantiles as quant
    require(archive.ROOT == quant.ROOT == root, "Python loaded a different checkout")
    rec = read(archive.RECORD)
    states = rec["states"]
    require(len({s["fips"] for s in states}) == len(states) == 50, "Expected 49 states and DC")
    require(len(rec["tables"]) == 29 and not rec["withheld_tables"], "Incomplete input record")
    tracked = {s["abbr"]: s["fips"] for s in archive.states()}
    require(tracked == {s["abbr"]: s["fips"] for s in states}, "State roster differs")
    require("MT" not in tracked and "30" not in tracked.values(), "State withheld")
    extracts = [root / "docs/generated/runs" / f"{s['abbr'].lower()}.json" for s in states]
    require(fingerprint(root, extracts) == EXTRACTS, "Reference run extracts differ")
    plan, nfig, nq = [], 0, 0
    for s, extract in zip(states, extracts, strict=True):
        code = s["abbr"].lower()
        args = command(s)
        p = regular(root / s["quantile_file"])
        require(digest(p) == s["quantile_file_sha256"], f"{code} published quantiles changed")
        q, doc = read(p), read(extract)
        r = q["run"]
        require(r["label"] == code and r["record"] == extract.relative_to(root).as_posix()
                and doc["state_fips"] == s["fips"] and doc["forecast_years"] == list(range(2027, 2032))
                and r["run_id"] == doc["run_id"] == s["run_id"]
                and r["command"] == doc["reproduce"]["command"] == quant.LIVE_PREFIX + " ".join(args)
                and r["model_code_sha256"] == doc["reproduce"]["model_code_sha256"] == MODEL[:16]
                and r["data_mode"] == doc["reproduce"]["data_mode"] == "mixed"
                and r["full_run_sha256"] == doc["_extract"]["full_run_sha256"]
                and r["full_run_bytes"] == doc["_extract"]["full_run_bytes"],
                f"{code} reference identity differs")
        rows = quant.ungroup(q["figures"])
        nfig += len(rows)
        nq += sum(map(len, rows.values()))
        plan.append((s, q, doc["reproduce"]))
    # Reconstruct in memory only. The project builder would write a new record.
    require(archive.record(rec["tables"]) == rec, "Release file or scenario CSV differs")
    gaps = [f"{r['state_abbr']}/{r['scenario_id']}" for r in archive.csv_rows() if r["status"] != "figure"]
    require(sorted(gaps) == ["CO/tod_benchmark", "OH/tod_benchmark"], "Transit gaps changed")
    summary["release"] = dict(archive=rec["archive"], reference_sha256=PINNED["replication/archive_manifest.json"],
                              model_sha256=MODEL, cli_sha256=CLI, assumptions_sha256=ASSUMPTIONS,
                              reference_extracts_sha256=EXTRACTS, jurisdictions=len(plan),
                              published_figures=nfig, published_quantiles=nq, unavailable=gaps,
                              tables=len(rec["tables"]), table_bytes=sum(t["bytes"] for t in rec["tables"]),
                              csv=rec["csv"])
    return archive, quant, rec, plan


def members(rec):
    sizes = {"tables/" + t["file"]: t["bytes"] for t in rec["tables"]}
    for s in rec["states"]:
        sizes[f"published/quantiles/{s['abbr'].lower()}.json"] = None
    for name in ("SHA256SUMS", "MANIFEST.json", "README.md", "LICENSES.md", "CITATION.cff",
                 "DATA_DICTIONARY.md", rec["csv"]["file"]):
        sizes[name] = None
    return sizes


def check_size(name, size, allowed):
    require(name in allowed and 0 < size <= (allowed[name] or 2_000_000),
            "Unrecognized or oversized archive member")
    require(allowed[name] in (None, size), f"Wrong byte count for {name}")


def unpack(source, dest, rec):
    """Only copy whitelisted regular files. Read through gzip EOF to verify its CRC."""
    allowed = members(rec)
    prefix = rec["archive"] + "/"
    seen = set()
    limit = sum(x or 2_000_000 for x in allowed.values()) + 1_000_000
    with tempfile.TemporaryFile(dir=dest) as raw:
        with gzip.open(source, "rb") as gz:
            while block := gz.read(1 << 20):
                require(raw.tell() + len(block) <= limit, "Oversized archive")
                raw.write(block)
        raw.seek(0)
        with tarfile.open(fileobj=raw, mode="r:") as tar:
            for item in tar:
                require(item.name.startswith(prefix) and item.isreg() and not item.issparse(),
                        "Unexpected archive path, link or member type")
                name = item.name[len(prefix):]
                require(name not in seen, "Duplicate archive member")
                check_size(name, item.size, allowed)
                seen.add(name)
                out = dest / name
                out.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(item) as src, out.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
            raw.seek(tar.offset)
            end = raw.read()
            require(len(end) >= 1024 and not any(end), "Truncated tar or unexpected trailing data")
    require(seen == set(allowed), "Incomplete archive")


def stage_archive(source, dest, rec, archive, summary):
    allowed = members(rec)
    if source.is_file():
        unpack(source, dest, rec)
    else:
        require(source.is_dir(), "Original archive directory or .tar.gz is missing")
        # Check inventory before reading contents. Never follow archive links.
        for p in source.rglob("*"):
            require(not p.is_symlink(), "Links are forbidden in the archive")
            if not p.is_dir():
                name = p.relative_to(source).as_posix()
                check_size(name, regular(p).stat().st_size, allowed)
        for name in allowed:
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(regular(source / name), target)
    coverage = set()
    for line in (dest / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        sha, sep, name = line.partition("  ")
        require(sep and re.fullmatch("[a-f0-9]{64}", sha) and name in allowed
                and name != "SHA256SUMS" and name not in coverage, "Invalid or duplicate SHA256SUMS entry")
        coverage.add(name)
        require(digest(dest / name) == sha, f"SHA256SUMS mismatch for {name}")
    require(coverage == allowed.keys() - {"SHA256SUMS"}, "Incomplete checksum coverage")
    meta = read(dest / "MANIFEST.json")
    commit = meta.pop("source_commit")
    require(commit is None or re.fullmatch("[a-f0-9]{40}", commit), "Invalid source_commit")
    require(meta.pop("rebuild") and meta == rec, "Archive manifest differs from release")
    for s in rec["states"]:
        file = dest / "published/quantiles" / f"{s['abbr'].lower()}.json"
        require(digest(file) == s["quantile_file_sha256"], "Archive quantiles differ from release")
    require(digest(dest / rec["csv"]["file"]) == rec["csv"]["sha256"], "Archive scenario CSV differs")
    require(not archive.verify(dest, quiet=True), "Repository archive verification failed")
    summary.update(archive_source_commit=commit, checked_archive_files=len(coverage),
                   sha256sums_sha256=digest(dest / "SHA256SUMS"))


def check_tables(source, dest, rec, summary):
    """Stage only registered files from processed/. Unrelated local tables cannot enter a run."""
    details = []
    for t in rec["tables"]:
        name = t["file"]
        src, dst = source / name, dest / name
        item = dict(file=name, expected_bytes=t["bytes"], expected_sha256=t["sha256"])
        if src.resolve() != src:
            item["status"] = "link"
        elif not src.is_file():
            item["status"] = "missing"
        else:
            item["bytes"] = src.stat().st_size
            if item["bytes"] == t["bytes"] and src != dst:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
            item["sha256"] = digest(dst if item["bytes"] == t["bytes"] else src)
            item["status"] = "verified" if (item["sha256"] == t["sha256"]
                                            and item["bytes"] == t["bytes"]) else "mismatch"
        details.append(item)
    stats = Counter(row["status"] for row in details)
    summary.update(tables=details, table_counts=dict(stats))
    require(stats["verified"] == len(details), f"Original processed snapshot incomplete or changed ({dict(stats)})")
    prov = read(dest / "provenance.json")
    require(prov["mode"] == "mixed" and prov["sources"], "Expected published mixed-mode provenance")


def check_gaps(doc, abbr):
    if abbr in GAPS:
        tod, = [row for row in doc["scenarios"] if row["scenario"] == "tod_benchmark"]
        require(tod["not_available"] and tod["increment_vs_baseline"]["five_year_total"] is None
                and [c["geoid"] for c in tod["counties"]] == [c["geoid"] for c in doc["baseline"]["counties"]]
                and all(c["five_year_total"] is None and c["not_available"] for c in tod["counties"]),
                f"{abbr} transit gap changed")


def compare(doc, profile, plan, quant):
    s, q, rep = plan
    meta = doc["reproduce"]
    issues = []
    for key in ("command", "model_code_sha256", "data_mode", "data_versions", "panel_flags",
                "settings", "assumptions_versions", "district_basis_places", "optional_tables"):
        if meta.get(key) != rep.get(key):
            issues.append(f"reproduce.{key}")
    if doc["run_id"] != s["run_id"] or doc["state_fips"] != s["fips"]:
        issues.append("run or state identity")
    if doc["forecast_years"] != list(range(2027, 2032)):
        issues.append("forecast years")
    if profile["run_id"] != doc["run_id"] or profile["state_fips"] != s["fips"] or profile["draws"] != 5000:
        issues.append("run profile or draw count")
    check_gaps(doc, s["abbr"])
    measured = quant.grouped(doc)
    old, new = quant.ungroup(q["figures"]), quant.ungroup(measured)
    if {k: {i: v for i, v in g.items() if i != "values"} for k, g in measured.items()} != {
            k: {i: v for i, v in g.items() if i != "values"} for k, g in q["figures"].items()}:
        issues.append("figure labels, indices or quantile keys")
    counts = Counter(identical=0, different=0, missing=0, extra=0)
    differences = []
    for ptr in sorted(old.keys() | new.keys()):
        left, right = old.get(ptr, {}), new.get(ptr, {})
        if right:
            # The project extractor merges the direct and nested values. Check both.
            node = quant._ptr_get(doc, ptr)
            for k in ("p10", "p50", "p90"):
                if k in left and (type(node.get(k)) is not int or node[k] != right.get(k)):
                    issues.append(f"{ptr}/{k} inconsistent direct value")
            if len(left) == 19 and node.get("quantiles") != right:
                issues.append(f"{ptr} incomplete nested distribution")
        for k in sorted(left.keys() | right.keys()):
            status = ("missing" if k not in right else "extra" if k not in left else
                      "identical" if type(right[k]) is int and right[k] == left[k] else "different")
            counts[status] += 1
            if status != "identical":
                differences.append(dict(pointer=ptr, quantile=k, status=status,
                                        published=left.get(k), replay=right.get(k)))
    return dict(status="failed" if issues or differences else "passed", issues=issues, quantiles=dict(counts),
                differences=differences, run_id=doc["run_id"], model=meta["model_code_sha256"],
                data_mode=meta["data_mode"], reported_command=meta["command"], draws=profile["draws"])


def environment():
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GLASSBOX_", "NODE_"))}
    env.update(GLASSBOX_OFFLINE="1", UV_OFFLINE="1", NODE_OPTIONS="--import=./tests/model/no-network.ts")
    return env


def runtime(root, work):
    # Keep the model's relative outputs/cache isolated without copying or listing validation/.
    for folder in ("assumptions", "bills", "cli", "model", "levers", "tests", "validation", "node_modules"):
        (work / folder).symlink_to(root / folder, target_is_directory=True)
    (work / "data").mkdir()
    (work / "data/frozen").symlink_to(root / "data/frozen", target_is_directory=True)
    for name in ("yaml", "hyparquet"):
        package = read(root / "node_modules" / name / "package.json")
        require(package["version"] == read(root / "package.json")["dependencies"][name],
                f"Prepare the checkout first. Node package {name} differs")
    version = subprocess.check_output(["node", "--version"], cwd=work, env=environment(), text=True).strip()
    require(version.startswith("v24."), "Use the project's Node 24 runtime")
    return version


def run_state(plan, work, out, quant):
    s, q, _ = plan
    code = s["abbr"].lower()
    target = out / code
    target.mkdir()
    argv = [*command(s), "--data-dir", "tables", "--out-dir", str(target)]
    row = dict(state=s["abbr"], published_run_id=s["run_id"], published_command=s["model_command"],
               reference_sha256=s["quantile_file_sha256"], published_file_sha256=q["run"]["full_run_sha256"])
    started = time.monotonic()
    try:
        with (target / "run.log").open("wb") as log:
            result = subprocess.run(argv, cwd=work, env=environment(), stdout=log, stderr=subprocess.STDOUT)
        require(result.returncode == 0, f"Model exit {result.returncode}. See {code}/run.log")
        file = regular(target / f"run_{s['fips']}.json")
        profile = read(regular(target / f"profile_{s['fips']}.json"))
        row.update(compare(read(file), profile, plan, quant), replay_file_sha256=digest(file))
    except ERRORS as exc:
        row.update(status="failed", error=str(exc))
    row["seconds"] = round(time.monotonic() - started, 2)
    write(target / "receipt.json", row)
    print(f"{code.upper()} {row['status']}", flush=True)
    return {k: v for k, v in row.items() if k != "differences"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="Prepared Glassbox checkout")
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--archive", type=Path, help="Original extracted archive or .tar.gz")
    choice.add_argument("--processed", type=Path, help="Original data/processed directory")
    parser.add_argument("--preflight-only", action="store_true", help="Verify inputs without running any state")
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--out", required=True, type=Path, help="New, unused receipt directory")
    args = parser.parse_args(argv)
    root, out = args.repo.resolve(), args.out.resolve()
    source = (args.archive or args.processed).resolve()
    if out.is_relative_to(source) or source.is_relative_to(out):
        parser.error("Keep the receipt directory separate from the inputs")
    try:
        out.mkdir(parents=True, exist_ok=False)
    except OSError:
        parser.error("Use a new writable output directory")
    summary = dict(status="blocked", mode="preflight" if args.preflight_only else "replay", states=[],
                   input_kind="archive" if args.archive else "processed", python=sys.version.split()[0])
    started = time.monotonic()
    try:
        if (root / ".git").exists() and shutil.which("git"):
            summary["checkout"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        sys.dont_write_bytecode = True
        archive, quant, rec, plan = references(root, summary)
        with tempfile.TemporaryDirectory(prefix="snapshot-", dir=out) as tmp:
            work = Path(tmp)
            tables = work / "tables"
            if args.archive:
                stage_archive(source, work, rec, archive, summary)
            check_tables(tables if args.archive else source, tables, rec, summary)
            summary["node"] = runtime(root, work)
            summary["status"] = "inputs_verified" if args.preflight_only else "running"
            write(out / "summary.json", summary)
            if not args.preflight_only:
                with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                    for row in pool.map(lambda p: run_state(p, work, out, quant), plan):
                        summary["states"].append(row)
                        write(out / "summary.json", summary)
                summary["status"] = "failed"
                check_source(root)
                check_tables(tables, tables, rec, summary)
                stats = Counter()
                for row in summary["states"]:
                    stats.update(row.get("quantiles", {}))
                summary["quantiles"] = dict(stats)
                if (len(summary["states"]) == 50 and all(r["status"] == "passed" for r in summary["states"])
                        and stats["identical"] == summary["release"]["published_quantiles"]):
                    summary["status"] = "passed"
    except ERRORS as exc:
        summary.update(status="failed" if summary["states"] else "blocked", error=str(exc))
    summary["seconds"] = round(time.monotonic() - started, 2)
    write(out / "summary.json", summary)
    print(f"{summary['status']}  {summary.get('error', '')}  {out / 'summary.json'}")
    return {"passed": 0, "inputs_verified": 0, "failed": 1, "blocked": 2}[summary["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
