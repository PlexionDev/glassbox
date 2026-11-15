"""Freeze-time regeneration (D-229): every published run, brief and bundle remade at the freeze tag, and checked.

What:   Refuses until the freeze tag exists (an annotated model-freeze-<n> tag on HEAD) and the working tree is clean.
        Then checks that the law corpus can build the durability report (law_preflight; `make law-data` acquires it),
        and remakes, from that commit only (the production sensitivity cache first: `make sensitivity`):
          1. the brief runs (pipeline.brief_runs: every run the briefs cite, and the lever pin panel), after removing
             the old full runs so none survives from an earlier commit, and the HB 2185 reach-uncertain file
             (pipeline.reach_uncertain --reuse; D-234: it was missing, so the published copy could not be remade);
          2. the durability report the briefs read (make law-loopholes -> docs/generated/runs/pa_durability.json), the
             lens results and the freeze-5 lens bundle from the stored lever runs (make lenses-publish, make lenses-f5);
          3. the published run extracts and the briefs with their PDFs (pipeline.briefs --extract), the generated blocks of
             the hand-written documents, run IDs included (pipeline.doc_blocks; D-234), all checked by R14/R16
             (tools/brief_check.py), and the nested-reach test on the remade bill runs (it may not be skipped);
          4. the app bundles (app/scripts/build-bundles.ts --run), after removing the old app runs, with the district
             shapes and tables they copy remade first (districts.app_shapes, PA and NH; D-270), then the hero prototype's
             extract (app/scripts/build-hero-bundles.ts). Between steps 3's extracts and R14, the hero prototype's
             published baselines for every state (pipeline.hero_baselines --run --write; Paul, 2026-10-25).
        The published folders (docs/generated/runs, app/public/bundles) are moved aside first, so every published file
        must be remade at the tag: one that is not fails the step (it would be a stale file). Then every
        model_code_sha256 in them must equal the hash of model/src at the tag (the same hash cli/run.ts writes) and
        every bundle must carry the freeze tag. Writes validation/freeze_regeneration.json (tag, commit, expected
        hash, files checked, pass). Nothing is committed; the regenerated files are reviewed and committed on the
        freeze branch. The moved-aside folders stay in outputs/freeze_regenerate/previous for comparison.
Why:    Published files made before the tag carry a pre-tag code hash (red-team H6), so nobody could tell from them
        which model produced the numbers.
        Dry run (--dry-run; D-270): the same steps and checks on HEAD with no freeze tag, to rehearse the freeze without
        creating a tag: the tag check is replaced by a clean-tree check, the bundle tag check is skipped (no tag exists),
        and the record goes to outputs/freeze_regenerate/dry_run.json, never validation/. The published folders are
        remade in place, and so are the briefs (docs/generated) and the generated blocks of the hand-written documents: restore
        them afterwards (`git checkout -- docs app/public/bundles && git clean -fd -- docs/generated app/public/bundles`).
Usage:  make freeze-regenerate   (only at the freeze; about an hour)
        make freeze-regenerate-dry-run   (rehearsal; no tag)
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from pipeline import freeze_manifest
from pipeline.freeze_tag import require_freeze_tag, tree_clean

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / "validation/freeze_regeneration.json"
DRY_RECORD = ROOT / "outputs/freeze_regenerate/dry_run.json"
PUBLISHED = ("docs/generated/runs", "app/public/bundles")
STALE = ("outputs/briefs/runs", "outputs/app-runs")
PREVIOUS = ROOT / "outputs/freeze_regenerate/previous"
STEPS = (
    ["make", "sensitivity"],  # the production sensitivity cache for this commit's assumptions text (live runs read it only)
    [sys.executable, "-m", "pipeline.brief_runs"],
    # D-234: docs/generated/runs/pa_hb2185_reach_uncertain.json, as make briefs-runs; its full run is checked against the
    # HB 2185 extract published at the tag, which main() has moved aside (the extract itself is remade by the next step).
    [sys.executable, "-m", "pipeline.reach_uncertain", "--reuse", "--committed", "outputs/freeze_regenerate/previous/docs/generated/runs/pa_hb2185.json"],
    ["make", "law-loopholes"],
    ["make", "lenses-publish"],  # D-237 (V6): docs/generated/runs/<abbr>_lenses.json, from the full runs remade above
    # D-424: the freeze-5 lens bundle (app/public/bundles/pa/lenses/, D-397) from the stored lever runs; the briefs read its
    # state file since D-411, and the published bundles were moved aside, so it is remade before the briefs and bundles
    ["make", "lenses-f5"],
    [sys.executable, "-m", "pipeline.briefs", "--extract"],
    # Paul, 2026-10-25: the hero prototype's published current-law baselines for every state (docs/generated/runs/<abbr>.json,
    # 5,000 draws); after the brief extracts, so PA's and NH's must be reproduced exactly; before R14 checks them.
    [sys.executable, "-m", "pipeline.hero_baselines", "--run", "--write"],
    [sys.executable, "-m", "pipeline.doc_blocks"],  # D-234: the hand-written documents' generated blocks, run IDs included
    [sys.executable, "tools/brief_check.py"],
    ["env", "GLASSBOX_REQUIRE_BILL_RUNS=1", "node", "--test", "tests/model/district-increments.test.ts"],
    # D-270 (found by the dry run): the district bundles copy shapes.json and districts.json from outputs/app-districts,
    # which no step made, so a fresh freeze worktree could not remake them; remade here from data/processed/districts.
    [sys.executable, "-m", "districts.app_shapes", "--state", "PA"],
    [sys.executable, "-m", "districts.app_shapes", "--state", "NH"],
    ["node", "app/scripts/build-bundles.ts", "--run"],
    # the hero prototype's compact extract (app/public/bundles/hero.json), from the bill runs and published baselines above
    ["node", "app/scripts/build-hero-bundles.ts", "--outputs", "outputs"],
)


def model_code_hash(root: Path = ROOT) -> str:
    """sha256 over model/src/*.ts in name order, first 16 hex digits: what cli/run.ts writes as model_code_sha256."""
    h = hashlib.sha256()
    for f in sorted(p for p in (root / "model/src").iterdir() if p.name.endswith(".ts")):
        h.update(f.read_bytes())
    return h.hexdigest()[:16]


def _hashes(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            if k in ("model_code_sha256", "model_version") and isinstance(v, str):
                yield f"{path}/{k}", v
            else:
                yield from _hashes(v, f"{path}/{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _hashes(v, f"{path}/{i}")


def verify(expected: str, root: Path = ROOT, dirs=PUBLISHED, tag: str | None = None, before: list[str] | None = None) -> dict:
    """Every code hash in the published runs and bundles equals `expected` (a published set with no hash at all fails);
    every bundle answers file carries `tag`; every file published before (`before`) was remade."""
    checked, bad, untagged = 0, [], []
    now = []
    for d in dirs:
        for f in sorted((root / d).rglob("*.json")):
            now.append(str(f.relative_to(root)))
            doc = json.loads(f.read_text())
            for ptr, v in _hashes(doc):
                checked += 1
                if v != expected:
                    bad.append(f"{f.relative_to(root)}#{ptr}")
            if tag is not None and f.name == "answers.json" and doc.get("freeze_tag", (doc.get("manifest") or {}).get("freeze_tag")) not in (tag, None):
                untagged.append(str(f.relative_to(root)))
            if tag is not None and f.name == "manifest.json" and doc.get("freeze_tag") != tag:
                untagged.append(str(f.relative_to(root)))
    missing = sorted(set(before or []) - set(now))
    return {"expected_model_code_sha256": expected, "hashes_checked": checked, "mismatched": bad, "not_tagged": untagged,
            "not_regenerated": missing, "pass": checked > 0 and not bad and not untagged and not missing}


# Preflight (D-270, found by the freeze-3 dry run): the durability step (make law-loopholes) reads the acquired law corpus
# (data/law/<st>/latest.json), which must carry the reach rows of every encoded bill (HB 2185: 53 Pa.C.S. Chapter 6,
# D-274); a fresh worktree or an old corpus has none. The check runs before any published folder is moved.
LAW_PREFLIGHT = ["make", "law-preflight"]  # the Makefile names the law package (model code never does)


def law_preflight(run=subprocess.run) -> None:
    p = run(LAW_PREFLIGHT, cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        why = ((p.stderr or "") + (p.stdout or "")).strip().splitlines()[-1:] or ["no message"]
        raise SystemExit(f"freeze-regenerate: refused before any published file was moved: the law corpus (data/law) cannot build the "
                         f"durability report ({why[0]}). Acquire it with `make law-data` (the law package's own acquisition, through "
                         "the source guard), then rerun")


def main(run=subprocess.run, dry_run: bool = False) -> int:
    if dry_run:  # rehearsal without a tag (D-270): everything else as at the freeze
        if not tree_clean(ROOT):
            raise SystemExit("freeze-regenerate --dry-run: refused: tracked files differ from HEAD (commit or discard them)")
        tag = None
    else:
        tag = require_freeze_tag("make freeze-regenerate")
    commit = run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    freeze_manifest.require("make freeze-regenerate", ROOT)  # D-280: the pinned inputs, before anything is moved
    law_preflight(run)
    for d in STALE:
        shutil.rmtree(ROOT / d, ignore_errors=True)
    # The published files as committed at the tag (not the folders, which an interrupted attempt may have half-remade).
    before = sorted(x for x in run(["git", "ls-files", "--", *PUBLISHED], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
                    if x.endswith(".json"))
    if PREVIOUS.exists():
        raise SystemExit(f"{PREVIOUS.relative_to(ROOT)} exists from an earlier attempt: compare or move it aside by hand, then rerun")
    for d in PUBLISHED:  # moved aside: every published file must be remade at the tag
        if (ROOT / d).exists():
            (PREVIOUS / d).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(ROOT / d), str(PREVIOUS / d))
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    for cmd in STEPS:
        run(cmd, cwd=ROOT, check=True)
    res = {"decision": "D-229", "freeze_tag": tag, "commit": commit, **verify(model_code_hash(), ROOT, tag=tag, before=before)}
    record = RECORD
    if dry_run:
        res |= {"dry_run": True, "decision": "D-229; dry run D-270", "bundle_tag_check": "skipped: no tag exists in a dry run"}
        record = DRY_RECORD
        record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps(res, indent=1) + "\n")
    if not res["pass"]:
        raise SystemExit(f"freeze regeneration: {len(res['mismatched'])} published code hashes differ from the tag's model "
                         f"({res['expected_model_code_sha256']}), {len(res['not_regenerated'])} not remade, {len(res['not_tagged'])} "
                         f"not tagged; see {record.relative_to(ROOT)}")
    print(f"freeze regeneration at {tag or 'HEAD (dry run, no tag)'}: {res['hashes_checked']} code hashes match {res['expected_model_code_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(dry_run="--dry-run" in sys.argv[1:]))
