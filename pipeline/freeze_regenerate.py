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
             shapes and tables they copy remade first (districts.app_shapes --all, within its size budget; D-270, D-463), then the hero prototype's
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

from tools.published_names import held_back

from pipeline import freeze_manifest
from pipeline.freeze_tag import require_freeze_tag, tree_clean

ROOT = Path(__file__).resolve().parent.parent
RECORD = ROOT / "validation/freeze_regeneration.json"
DRY_RECORD = ROOT / "outputs/freeze_regenerate/dry_run.json"
PUBLISHED = ("docs/generated/runs", "app/public/bundles")
# D-424: also the sensitivity and live caches (a cached PA panel changes the live-path runs' files, so the rehearsal
# depended on what an earlier command left there) and the hero baselines' runs (kept runs were reused, not remade)
STALE = ("outputs/briefs/runs", "outputs/app-runs", "outputs/levers", "outputs/combos", "outputs/funnel_geo/runs", "outputs/fiscal_district_parts",
         "outputs/cache", "outputs/hero_baselines")
PREVIOUS = ROOT / "outputs/freeze_regenerate/previous"
# D-424: the official lever runs that hold the district parts the Pennsylvania district budgets read (pipeline/fiscal.py
# PART_RUN), run with the grid's flags and key and GLASSBOX_DISTRICT_PART_DRAWS (read only: no figure or run ID changes).
PART_RUNS = {"official_current": [], "official_hb2186": ["--adu-headline", "all_types"],
             "official_sb1346": ["--exclude-places", "4260000:42101,4261000:42003", "--approval-clock", "pa_sb1346", "--adu-headline", "all_types"],
             "official_hb2185": ["--set", "middle_max_units=4", "--reach-population", "hb2185", "--middle-parking", "market"]}
FISCAL_STATES = ("42", "33", "18", "20", "40")
PARTA_INPUTS = ("outputs/parta/blocks_pa.csv", "outputs/parta/proxy_inputs.json")
# D-424: the build date the answer and district bundles carry (app/scripts/build-bundles.ts GLASSBOX_BUILD_DATE): freeze-5's,
# so a rehearsal remakes them byte for byte on any day
FREEZE_BUILD_DATE = "2026-11-14"
BUNDLES = ["env", f"GLASSBOX_BUILD_DATE={FREEZE_BUILD_DATE}", "node", "app/scripts/build-bundles.ts", "--run"]
STEPS = (
    # D-424: every published file from upstream files only, so the rehearsal can start from an empty published folder.
    # Each builder reads runs, records, Part A, law and lens results, or a file an earlier step of this list made; none
    # reads a published file it could only get from a previous build. Order:
    #   1. the live-path runs (lever grid, combined bills, district parts), before `make sensitivity`: they read the
    #      sensitivity panel from the cache only and were made without one (D-406 item 5);
    #   2. the sensitivity cache, brief runs, reach file, durability report and lens results;
    #   3. the answer and district bundles (their lens line for now from the lens results), the workspace, the funnel
    #      (its areas list in outputs/funnel_geo/areas.json for the lever file), the lever file, the combined bills, the
    #      funnel at every lever setting, places and Pencils, the lens bundle, then the answers' lens line from it;
    #   4. the briefs, hero baselines, public budgets (they read the extracts), and the remaining bundles; R14 last.
    ["node", "app/scripts/lever-grid.ts", "--data-dir", "data/processed", "--jobs", "4", "--scenario-draws", "--eligibility", "--ledger"],
    ["node", "app/scripts/combo-runs.ts", "--data-dir", "data/processed"],
    # GLASSBOX_LIVE_CACHE=off: a live run that loads its district block from cli/live-cache.ts writes no parts
    *(["env", f"GLASSBOX_GRID_KEY={k}", f"GLASSBOX_DISTRICT_PART_DRAWS=outputs/fiscal_district_parts/{k}", "GLASSBOX_LIVE_CACHE=off", "node", "cli/run.ts",
       "--state", "42", "--live", "--draws", "5000", "--economy", "typical", *f, "--data-dir", "data/processed",
       "--out-dir", f"outputs/fiscal_district_parts/{k}"] for k, f in PART_RUNS.items()),
    ["make", "sensitivity"],  # the production sensitivity cache for this commit's assumptions text (live runs read it only)
    [sys.executable, "-m", "pipeline.brief_runs"],
    # D-234: docs/generated/runs/pa_hb2185_reach_uncertain.json, as make briefs-runs; its full run is checked against the
    # HB 2185 extract published at the tag, which main() has moved aside (a check only; the file is made from the runs).
    [sys.executable, "-m", "pipeline.reach_uncertain", "--reuse", "--committed", "outputs/freeze_regenerate/previous/docs/generated/runs/pa_hb2185.json"],
    ["make", "law-loopholes"],
    ["make", "lenses-publish"],  # D-237 (V6): docs/generated/runs/<abbr>_lenses.json, from the full runs remade above
    # D-270 (found by the dry run): the district bundles copy shapes.json and districts.json from outputs/app-districts,
    # which no step made, so a fresh freeze worktree could not remake them; remade here from data/processed/districts.
    # D-463: every state at the smallest tolerance within the size budget (--all, Montana sealed), the same shapes
    # tests/python/test_districts_states.py checks, so the district bundles copy shapes that pass it
    [sys.executable, "-m", "districts.app_shapes", "--all"],
    BUNDLES,  # answers and districts for every state (the lens line is rewritten after the lens bundle, below)
    # D-452: the yearly blocks the workspace cites (validation/yearly/pa_<run>_yearly_outputs.json, D-318, D-320), copied
    # from the bundle runs just made, which carry yearly_outputs as their last field
    ["node", "app/scripts/build-workspace.ts", "--extract-yearly", "outputs/app-runs"],
    ["node", "app/scripts/build-workspace.ts"],
    [sys.executable, "-m", "pipeline.funnel_runs"],  # outputs/funnel_geo/runs/<bill>/ from the grid's official runs
    ["node", "parta/l0.ts", "--draws", "5000", "--out", "outputs/funnel_geo/l0_draws.json"],
    [sys.executable, "-m", "pipeline.funnel_geo", "--grid"],  # also outputs/funnel_geo/areas.json for the lever file
    ["node", "app/scripts/build-levers.ts"],
    ["node", "app/scripts/build-combos.ts"],
    ["node", "app/scripts/funnel-lever-plan.ts"],  # the stored lever runs each funnel policy resolves to (D-414)
    [sys.executable, "-m", "pipeline.funnel_levers"],  # the funnel at every stored setting -> outputs/funnel_geo/plain/
    ["node", "app/scripts/pack-funnel.ts"],
    [sys.executable, "-m", "pipeline.kb_place_data", "build"],  # app/public/bundles/pa/places/ (the Pencils linking list)
    [sys.executable, "-m", "pipeline.pencils_observed"],
    [sys.executable, "-m", "pipeline.pencils_observed", "--state", "33"],  # New Hampshire's (app/public/bundles/nh/pencils/)
    # D-424: the freeze-5 lens bundle (app/public/bundles/pa/lenses/, D-397) from the stored lever runs, the lever file
    # and the funnel; then each answer's Five Lenses line from it (D-410)
    ["make", "lenses-f5"],
    ["node", "app/scripts/build-bundles.ts", "--lenses-only"],
    [sys.executable, "-m", "pipeline.briefs", "--extract"],
    # Paul, 2026-10-25: the hero prototype's published current-law baselines for every state (docs/generated/runs/<abbr>.json,
    # 5,000 draws); after the brief extracts, so PA's and NH's must be reproduced exactly; before R14 checks them.
    # checked against the moved-aside published extracts (a check only, as the reach step's --committed)
    [sys.executable, "-m", "pipeline.hero_baselines", "--run", "--write", "--published", "outputs/freeze_regenerate/previous/docs/generated/runs"],
    # the public budgets read the run extracts written by the two steps above
    *([sys.executable, "-m", "pipeline.fiscal", "--state", s, *(["--district-parts", "outputs/fiscal_district_parts"] if s == "42" else [])]
      for s in FISCAL_STATES),
    ["node", "app/scripts/build-fiscal.ts"],
    [sys.executable, "-m", "pipeline.doc_blocks"],  # D-234: the hand-written documents' generated blocks, run IDs included
    ["env", "GLASSBOX_REQUIRE_BILL_RUNS=1", "node", "--test", "tests/model/district-increments.test.ts"],
    # the state panels (make state-bundles), the next funnel, history, display figures, accuracy, market, bills
    # D-439 (model version 6): Kansas's SB 418 and HB 2088 are inside the current-law path (bills/ledger/ks.json); the panel
    # reads them from the current run's baseline_laws block, and cli/run.ts refuses the separate law run's flags.
    ["node", "app/scripts/build-state-panels.ts"],  # every state's panel (New Hampshire's too)
    ["node", "app/scripts/build-baseline-laws.ts"],  # D-439: what is already in the baseline, for each state with a law ledger
    ["node", "app/scripts/build-next-funnel.ts"],
    [sys.executable, "-m", "pipeline.workspace_history"],
    ["node", "app/scripts/build-display-figures.ts"],
    ["node", "app/scripts/build-accuracy.ts"],
    ["node", "app/scripts/build-scorecard.ts"],  # D-427: the test record page, from the committed result files
    [sys.executable, "-m", "pipeline.market_signals", "build"],
    ["make", "bills-bundle"],  # the Makefile names the law package (model code never does)
    # the hero prototype's compact extract (app/public/bundles/hero.json), from the bill runs and published baselines above
    ["node", "app/scripts/build-hero-bundles.ts", "--outputs", "outputs"],
    ["node", "app/scripts/build-outputs.ts", "--sample"],  # docs/generated/outputs: the output samples quote run IDs and bundle hashes
    [sys.executable, "-m", "pipeline.briefs"],  # the PDFs (local, not committed) printed again from the remade pages, for R14
    # D-452: the published bundles no step remade (found by the version 6 rerun), from committed records only, no network:
    # the bill pickers' file and the legislator files (D-442) and the sources view (D-443), last as it reads the others
    [sys.executable, "-m", "bills.watch", "run", "--offline"],
    [sys.executable, "-m", "bills.watch", "app"],
    [sys.executable, "-m", "bills.members", "build"],
    ["node", "app/scripts/build-provenance.ts"],
    [sys.executable, "tools/brief_check.py"],  # R14 last, over every remade file (main runs it after the restore guard)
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


def _sealed(rel: str) -> bool:
    """D-536 follow-up: a held-back state's file in docs/generated/runs/ is sealed; it is neither opened nor expected."""
    return Path(rel).as_posix().startswith("docs/generated/runs/") and held_back(rel)


def verify(expected: str, root: Path = ROOT, dirs=PUBLISHED, tag: str | None = None, before: list[str] | None = None) -> dict:
    """Every code hash in the published runs and bundles equals `expected` (a published set with no hash at all fails);
    every bundle answers file carries `tag`; every file published before (`before`) was remade."""
    checked, bad, untagged = 0, [], []
    now = []
    for d in dirs:
        for f in sorted((root / d).rglob("*.json")):
            if _sealed(str(f.relative_to(root))):
                continue  # D-536 follow-up: a held-back state's run file is sealed; skipped by name, never opened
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
    missing = sorted(set(x for x in before or [] if not _sealed(x)) - set(now))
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


# D-439 (model version 6, Paul's approval): with --version-change the two reproduction checks against the moved-aside
# published files (the HB 2185 reach file and the hero baselines) are skipped, since those files are the earlier model's;
# every other step and check is unchanged. Use only for an approved model version change.
VERSION_CHANGE_SKIPS = {"pipeline.reach_uncertain": ("--committed", "none"), "pipeline.hero_baselines": ("--published", "none")}


def version_change_steps(steps=STEPS, name: str = "v6") -> list[list[str]]:
    """STEPS with the two checks against the earlier model's files skipped, and the check that replaces them appended:
    every published headline figure before and after, each moved figure with a reason, or the run fails
    (pipeline/version_change_comparison.py -> validation/version_change/<name>_comparison.json; coordinator, 2026-12-03)."""
    out = []
    for cmd in steps:
        cmd = list(cmd)
        for mod, (flag, val) in VERSION_CHANGE_SKIPS.items():
            if mod in cmd and flag in cmd:
                cmd[cmd.index(flag) + 1] = val
        out.append(cmd)
    out.append(comparison_step(name))
    return out


def comparison_step(name: str = "v6") -> list[str]:
    return [sys.executable, "-m", "pipeline.version_change_comparison", "--name", name,
            "--before", str((PREVIOUS / "docs/generated/runs").relative_to(ROOT))]


def main(run=subprocess.run, dry_run: bool = False, version_change: bool = False, version_name: str = "v6") -> int:
    if dry_run:  # rehearsal without a tag (D-270): everything else as at the freeze
        if not tree_clean(ROOT):
            raise SystemExit("freeze-regenerate --dry-run: refused: tracked files differ from HEAD (commit or discard them)")
        tag = None
    else:
        tag = require_freeze_tag("make freeze-regenerate")
    commit = run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    freeze_manifest.require("make freeze-regenerate", ROOT)  # D-280: the pinned inputs, before anything is moved
    law_preflight(run)
    # D-424: the funnel step reads Part A's block and proxy tables (make parta, which fetches through the guard); a freeze
    # never fetches, so they must be present before anything is moved.
    missing = [str(p) for p in PARTA_INPUTS if not (ROOT / p).exists()]
    if missing:
        raise SystemExit(f"freeze-regenerate: refused before any published file was moved: the funnel's Part A inputs are missing ({', '.join(missing)}); run make parta first")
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
    # D-424: the run folders the steps remake are moved aside too, never deleted: if a step fails, each is put back as it
    # was (a half-remade folder is removed first), so a failed rehearsal leaves outputs/ as it found it.
    for d in STALE:
        if (ROOT / d).exists():
            (PREVIOUS / d).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(ROOT / d), str(PREVIOUS / d))
    steps = version_change_steps(name=version_name)[:-1] if version_change else list(STEPS)
    assert "tools/brief_check.py" in steps[-1]
    try:
        for cmd in steps[:-1]:
            run(cmd, cwd=ROOT, check=True)
    except BaseException:
        for d in STALE:
            if (PREVIOUS / d).exists():
                shutil.rmtree(ROOT / d, ignore_errors=True)
                (ROOT / d).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(PREVIOUS / d), str(ROOT / d))
        raise
    # R14, the last step, over every remade file (D-452: after the run folders are complete, so a failure here keeps the
    # remade runs for the fix and a rerun of this check; it still fails the regeneration)
    run(steps[-1], cwd=ROOT, check=True)
    if version_change:
        # D-452: the check that replaces the two skipped ones. It runs after the run folders are complete, so a moved figure
        # with no reason fails the regeneration (non-zero exit) without discarding the remade runs: add the reason to
        # validation/version_change/<name>_reasons.json and rerun this one step.
        run(comparison_step(version_name), cwd=ROOT, check=True)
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
    vc = next((x.split("=", 1)[1] if "=" in x else "v6" for x in sys.argv[1:] if x.startswith("--version-change")), None)
    raise SystemExit(main(dry_run="--dry-run" in sys.argv[1:], version_change=vc is not None, version_name=vc or "v6"))
