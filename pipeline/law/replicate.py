"""Law corpus replication (D-201): committed text-hash manifests, and a check that the stored corpus reproduces them.

What:   manifest   writes packages/law/manifests/<st>.json for each jurisdiction's latest stored snapshot: the
                   snapshot date and SHA-256, and per record the SHA-256 of its text (statute sections, bill versions,
                   clauses). Small and committed, so anyone who re-acquires the corpus can compare.
        check      (make law-replicate) offline, for every jurisdiction with a stored snapshot:
                     1. each raw file named in provenance.json still has its recorded SHA-256;
                     2. the stored snapshot's text hashes equal the committed manifest;
                     3. generic adapters only: the snapshot rebuilt from raw/ into a scratch folder (the stored one is
                        never overwritten) has the same text hashes. Pennsylvania and New Hampshire have no offline
                        rebuild: for them the check covers raw checksums and the stored snapshot against the manifest
                        (text hashes and the whole snapshot's SHA-256), not text reproduced from raw/.
                   Exits 1 on any difference, naming it.
Why:    A law snapshot is evidence: its text must be reproducible from the files it was read from, and its hashes
        public, without committing the data itself (data/law is git-ignored).
Usage:  uv run python -m pipeline.law.replicate manifest | check [--only PA,NH]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

from pipeline.law.pa import ROOT, SOURCES, dumps

LAW = ROOT / "data" / "law"
MANIFESTS = ROOT / "packages" / "law" / "manifests"


def text_hashes(snap: dict) -> dict:
    """Per record, the SHA-256 of its text (the record kinds whose text is official)."""
    h = lambda t: hashlib.sha256((t or "").encode("utf-8")).hexdigest()  # noqa: E731
    r = snap["records"]
    return {"statute_section": {x["id"]: h(x["text"]) for x in r.get("statute_section", [])},
            "bill_version": {f"{b['id']} {v['version']}": h(v.get("text")) for b in r.get("bill", []) for v in b["versions"]},
            "clause": {x["id"]: h(x["text"]) for x in r.get("clause", [])}}


def latest(st: str) -> tuple[str, Path] | None:
    p = LAW / st / "latest.json"
    if not p.exists():
        return None
    lt = json.loads(p.read_text())
    return lt["snapshot_date"], LAW / st / lt["snapshot"]


def manifest_of(st: str) -> dict | None:
    got = latest(st)
    if got is None:
        return None
    date, path = got
    body = path.read_text()
    snap = json.loads(body)
    return {"jurisdiction": snap["jurisdiction"]["abbr"], "snapshot_date": date, "snapshot_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
            "tier": snap["coverage"]["tier"], "text_sha256": text_hashes(snap)}


def jurisdictions() -> list[dict]:
    return json.loads((ROOT / "pipeline" / "law" / "jurisdictions.json").read_text())["jurisdictions"]


def cmd_manifest(only: set[str] | None) -> int:
    MANIFESTS.mkdir(parents=True, exist_ok=True)
    n = 0
    for j in jurisdictions():
        if only and j["abbr"] not in only:
            continue
        m = manifest_of(j["abbr"].lower())
        if m is None:
            continue
        (MANIFESTS / f"{j['abbr'].lower()}.json").write_text(dumps(m))
        n += 1
    print(f"wrote {n} manifest(s) to {MANIFESTS}")
    return 0


def check_one(j: dict) -> list[str]:
    st = j["abbr"].lower()
    got = latest(st)
    mpath = MANIFESTS / f"{st}.json"
    if got is None:
        # D-424: a manifest whose jurisdiction the source guard refused at acquisition says so (not_acquired); that is a
        # disclosed exception, printed by cmd_check, not a difference. Any other manifest without a snapshot fails.
        if mpath.exists() and not json.loads(mpath.read_text()).get("not_acquired"):
            return [f"{j['abbr']}: no stored snapshot"]
        return []
    date, path = got
    errs = []
    folder = path.parent
    prov = json.loads((folder / "provenance.json").read_text()) if (folder / "provenance.json").exists() else {"downloads": []}
    for d in prov.get("downloads", []) + prov.get("access_files", []):
        f = folder / "raw" / d["path"]
        if not f.exists():
            errs.append(f"{j['abbr']}: raw/{d['path']} is missing")
        elif hashlib.sha256(f.read_bytes()).hexdigest() != d["sha256"]:
            errs.append(f"{j['abbr']}: raw/{d['path']} differs from its recorded SHA-256")
    if not mpath.exists():
        errs.append(f"{j['abbr']}: no committed manifest (run python -m pipeline.law.replicate manifest)")
        return errs
    want = json.loads(mpath.read_text())
    have = manifest_of(st)
    lt = json.loads((LAW / st / "latest.json").read_text())
    if lt.get("snapshot_sha256") and lt["snapshot_sha256"] != have["snapshot_sha256"]:
        errs.append(f"{j['abbr']}: the stored snapshot differs from the SHA-256 latest.json records")
    if want["snapshot_date"] != date:
        errs.append(f"{j['abbr']}: stored snapshot {date}, manifest {want['snapshot_date']} (re-run the manifest after a re-pull)")
    elif have["snapshot_sha256"] != want["snapshot_sha256"] and have["text_sha256"] == want["text_sha256"]:
        errs.append(f"{j['abbr']}: the stored snapshot's records other than text (reach, coverage, rules) differ from the manifest's snapshot SHA-256")
    elif have["text_sha256"] != want["text_sha256"]:
        diff = []
        for kind, a in have["text_sha256"].items():
            b = want["text_sha256"].get(kind, {})
            diff += [k for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
        errs.append(f"{j['abbr']}: stored text differs from the manifest ({len(diff)} record(s), e.g. {diff[:3]})")
    if j["adapter"] not in ("pa", "nh", "limited") and not json.loads(path.read_text())["coverage"].get("demoted"):
        from pipeline.law import jurisdictions as J
        with tempfile.TemporaryDirectory(prefix="glassbox-law-replicate-") as tmp:
            snap = J.build_one(j, json.loads(SOURCES.read_text()), date, into=Path(tmp))
        if text_hashes(snap) != want["text_sha256"]:
            errs.append(f"{j['abbr']}: the snapshot rebuilt from raw/ differs from the manifest")
    return errs


def cmd_check(only: set[str] | None) -> int:
    errs, n = [], 0
    for j in jurisdictions():
        if only and j["abbr"] not in only:
            continue
        e = check_one(j)
        errs += e
        n += 1
    for e in errs:
        print(f"FAIL {e}")
    for j in jurisdictions():
        mpath = MANIFESTS / f"{j['abbr'].lower()}.json"
        if (not only or j["abbr"] in only) and latest(j["abbr"].lower()) is None and mpath.exists():
            note = json.loads(mpath.read_text()).get("not_acquired")
            if note:
                print(f"DISCLOSED {j['abbr']}: no stored snapshot; {note['disclosure']}")
    print(f"law-replicate: {n} jurisdiction(s) checked; {len(errs)} difference(s)")
    return 1 if errs else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["manifest", "check"])
    ap.add_argument("--only")
    a = ap.parse_args(argv)
    only = set(a.only.split(",")) if a.only else None
    return cmd_manifest(only) if a.command == "manifest" else cmd_check(only)


if __name__ == "__main__":
    sys.exit(main())
