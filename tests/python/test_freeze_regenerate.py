"""make freeze-regenerate (D-229): refuses before the freeze tag; remakes runs, briefs and bundles; checks code hashes."""

import json
import subprocess
from pathlib import Path

import pytest

from pipeline import freeze_regenerate as G
from pipeline import freeze_tag as F


def test_refuses_before_the_freeze_tag(monkeypatch):
    monkeypatch.setattr(F, "freeze_tag_at_head", lambda root=None: None)

    def no_run(*a, **k):
        raise AssertionError("nothing runs before the freeze tag")
    with pytest.raises(SystemExit, match="refused until the freeze tag exists"):
        G.main(run=no_run)


def test_steps_remake_runs_briefs_and_bundles():
    flat = [" ".join(c[1:]) for c in G.STEPS]
    assert any("pipeline.brief_runs" in c for c in flat) and any("pipeline.briefs --extract" in c for c in flat)
    assert any("build-bundles.ts --run" in c for c in flat) and any("brief_check" in c for c in flat)
    assert any("law-loopholes" in c for c in flat) and any("GLASSBOX_REQUIRE_BILL_RUNS=1" in c for c in flat)
    assert set(G.PUBLISHED) == {"docs/generated/runs", "app/public/bundles"}


def test_the_hash_matches_what_cli_run_writes():
    """Same recipe as cli/run.ts (sha256 over model/src/*.ts in name order, 16 hex digits)."""
    src = (G.ROOT / "cli/run.ts").read_text()
    assert 'readdirSync("model/src").filter((n) => n.endsWith(".ts")).sort()' in src and 'codeHash.digest("hex").slice(0, 16)' in src
    assert len(G.model_code_hash()) == 16


def test_verify_flags_a_pre_tag_hash(tmp_path):
    runs, bundles = tmp_path / "docs/generated/runs", tmp_path / "app/public/bundles/pa"
    runs.mkdir(parents=True); bundles.mkdir(parents=True)
    (runs / "pa.json").write_text(json.dumps({"reproduce": {"model_code_sha256": "aaaa"}}))
    (bundles / "answers.json").write_text(json.dumps({"choices": [{"reproduce": {"model_code_sha256": "aaaa"}}], "model_version": "aaaa"}))
    assert G.verify("aaaa", tmp_path)["pass"] and G.verify("aaaa", tmp_path)["hashes_checked"] == 3
    (runs / "nh.json").write_text(json.dumps({"reproduce": {"model_code_sha256": "bbbb"}}))
    r = G.verify("aaaa", tmp_path)
    assert not r["pass"] and r["mismatched"] == ["docs/generated/runs/nh.json#/reproduce/model_code_sha256"]
    assert not G.verify("aaaa", tmp_path / "empty")["pass"]


def test_verify_flags_stale_untagged_and_missing_files(tmp_path):
    b = tmp_path / "app/public/bundles/pa"
    b.mkdir(parents=True); (tmp_path / "docs/generated/runs").mkdir(parents=True)
    (b / "answers.json").write_text(json.dumps({"reproduce": {"model_code_sha256": "aaaa"}}))
    (b / "manifest.json").write_text(json.dumps({"model_version": "aaaa", "freeze_tag": "not frozen"}))
    r = G.verify("aaaa", tmp_path, tag="model-freeze-1", before=["docs/generated/runs/pa_durability.json"])
    assert not r["pass"] and r["not_tagged"] == ["app/public/bundles/pa/manifest.json"]
    assert r["not_regenerated"] == ["docs/generated/runs/pa_durability.json"]
    (b / "manifest.json").write_text(json.dumps({"model_version": "aaaa", "freeze_tag": "model-freeze-1"}))
    assert G.verify("aaaa", tmp_path, tag="model-freeze-1", before=[])["pass"]


def test_the_sensitivity_cache_is_rebuilt_after_the_live_path_runs_and_before_the_others():
    """Live runs read the sensitivity cache only; any assumptions-text edit changes its key (D-232). D-424: the live-path
    runs (lever grid, combined bills, district parts) are made with no panel in the cache (D-406 item 5), so they come
    before `make sensitivity`; every run that reads the panel (brief runs and the rest) comes after it."""
    flat = [" ".join(c) for c in G.STEPS]
    sens = flat.index("make sensitivity")
    live = [i for i, c in enumerate(flat) if "lever-grid.ts" in c or "combo-runs.ts" in c or ("cli/run.ts" in c and "--live" in c)]
    assert live and max(live) < sens < next(i for i, c in enumerate(flat) if "pipeline.brief_runs" in c)


def test_freeze_five_builds_read_only_upstream_files():
    """D-424: from an empty published folder, each builder runs after the steps that make what it reads: the answers
    before the workspace, the funnel (areas list) before the lever file, the lever file before the combined bills and the
    funnel at every setting, the lens bundle before the answers' lens line, the extracts before the public budgets."""
    flat = [" ".join(c) for c in G.STEPS]
    at = lambda s: next(i for i, c in enumerate(flat) if s in c)  # noqa: E731
    chain = [at("lever-grid.ts"), at("make sensitivity"), at("pipeline.brief_runs"), at("pipeline.reach_uncertain"), at("make lenses-publish"),
             at("build-bundles.ts --run"), at("build-workspace.ts"), at("pipeline.funnel_geo"), at("build-levers.ts"), at("build-combos.ts"),
             at("pipeline.funnel_levers"), at("pack-funnel.ts"), at("make lenses-f5"), at("build-bundles.ts --lenses-only"),
             at("pipeline.briefs --extract"), at("pipeline.hero_baselines"), at("pipeline.fiscal "), at("build-fiscal.ts"), at("tools/brief_check.py")]
    assert chain == sorted(chain)
    assert at("pipeline.kb_place_data") < at("pipeline.pencils_observed")
    assert {"outputs/levers", "outputs/combos", "outputs/funnel_geo/runs"} <= set(G.STALE)
    assert G.BUNDLES[:2] == ["env", f"GLASSBOX_BUILD_DATE={G.FREEZE_BUILD_DATE}"]


def test_a_failed_step_puts_the_run_folders_back(monkeypatch, tmp_path):
    """D-424: the run folders the steps remake are moved aside, never deleted; a failed step restores them."""
    monkeypatch.setattr(G.freeze_manifest, "require", lambda *a, **k: None)
    monkeypatch.setattr(G, "tree_clean", lambda root=None: True)
    monkeypatch.setattr(G, "ROOT", tmp_path)
    monkeypatch.setattr(G, "PARTA_INPUTS", ())
    monkeypatch.setattr(G, "PREVIOUS", tmp_path / "outputs/freeze_regenerate/previous")
    keep = tmp_path / "outputs/funnel_geo/runs/hb2186/run_42.json"
    keep.parent.mkdir(parents=True)
    keep.write_text("{}")

    def fake_run(cmd, **k):
        if cmd[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(cmd, 0, "c0ffee\n", "")
        if cmd[:2] == ["git", "ls-files"] or cmd == G.LAW_PREFLIGHT:
            return subprocess.CompletedProcess(cmd, 0, "", "")
        (tmp_path / "outputs/funnel_geo/runs/half").mkdir(parents=True, exist_ok=True)
        raise subprocess.CalledProcessError(1, cmd)
    with pytest.raises(subprocess.CalledProcessError):
        G.main(run=fake_run, dry_run=True)
    assert keep.read_text() == "{}" and not (tmp_path / "outputs/funnel_geo/runs/half").exists()


def test_steps_remake_everything_make_briefs_runs_writes():
    """D-234: every Python step of `make briefs-runs` (which writes docs/generated/runs) is also a freeze-regenerate
    step, so no published run file can be dropped silently at the freeze."""
    import re
    from pathlib import Path

    from pipeline import freeze_regenerate as FR
    make = (Path(FR.ROOT) / "Makefile").read_text()
    block = re.search(r"^briefs-runs:\n((?:\t.*\n)+)", make, re.M).group(1)
    wanted = {m.group(1) for m in re.finditer(r"python -m (pipeline\.[\w.]+)", block)}
    have = {c[c.index("-m") + 1] for c in FR.STEPS if "-m" in c}
    assert wanted and wanted <= have, f"missing from freeze-regenerate: {sorted(wanted - have)}"
    assert any(c[:2] == ["make", "law-loopholes"] for c in FR.STEPS)  # writes docs/generated/runs/pa_durability.json


def test_reach_uncertain_step_checks_against_the_moved_aside_extract():
    """D-234: the published HB 2185 extract is moved aside before the steps run and remade only after the reach file,
    so the reach step must compare its full run with the moved-aside copy (otherwise the file it reads is missing)."""
    from pipeline import freeze_regenerate as FR
    step = next(c for c in FR.STEPS if "pipeline.reach_uncertain" in c)
    path = step[step.index("--committed") + 1]
    assert (FR.ROOT / path) == FR.PREVIOUS / "docs/generated/runs/pa_hb2185.json"
    briefs = next(i for i, c in enumerate(FR.STEPS) if "pipeline.briefs" in c)
    assert FR.STEPS.index(step) < briefs and FR.STEPS.index(step) > next(i for i, c in enumerate(FR.STEPS) if "pipeline.brief_runs" in c)


def test_every_quoted_run_id_is_generated_and_matches_its_run_file():
    """D-234: a run ID quoted in a document is either inside a generated block (pipeline/doc_blocks.py) or in a document
    pipeline/briefs.py generates, and equals the run_id of the committed run file its anchor cites; freeze-regenerate
    refreshes the blocks before the R14 check."""
    import json
    import re

    from pipeline import freeze_regenerate as FR
    root = FR.ROOT
    span = re.compile(r'<span class="n" data-src="([a-z0-9_]+)" data-path="/run_id" data-rule="str">([0-9a-f]+)</span>')
    found = 0
    for doc in sorted((root / "docs").glob("*.md")):
        text = doc.read_text()
        if not span.search(text):
            continue
        sources = json.loads(re.match(r"<!-- glassbox-sources: (\{.*?\}) -->", text).group(1))
        generated_doc = "Generated by pipeline/briefs.py" in text.split("\n", 2)[1]
        blocks = [m.span() for m in re.finditer(r"<!-- gen:[a-z0-9_]+ start -->.*?<!-- gen:[a-z0-9_]+ end -->", text, re.S)]
        for m in span.finditer(text):
            found += 1
            assert generated_doc or any(a <= m.start() < b for a, b in blocks), f"{doc.name}: typed run ID {m.group(2)}"
            run = json.loads((root / sources[m.group(1)]).read_text())
            assert run["run_id"] == m.group(2), f"{doc.name}: {m.group(1)} quotes {m.group(2)}, run file has {run['run_id']}"
    assert found
    names = [c[c.index("-m") + 1] if "-m" in c else c[-1] for c in FR.STEPS]
    assert names.index("pipeline.doc_blocks") < names.index("tools/brief_check.py")


def test_dry_run_rehearses_without_a_tag_and_never_writes_the_freeze_record(monkeypatch, tmp_path):
    """D-270: no tag needed or created; the record goes to outputs/, the bundle tag check is skipped."""
    monkeypatch.setattr(G.freeze_manifest, "require", lambda *a, **k: None)  # D-280: tested on its own
    monkeypatch.setattr(F, "freeze_tag_at_head", lambda root=None: (_ for _ in ()).throw(AssertionError("tag looked up")))
    monkeypatch.setattr(G, "tree_clean", lambda root=None: True)
    monkeypatch.setattr(G, "ROOT", tmp_path)
    monkeypatch.setattr(G, "PARTA_INPUTS", ())  # D-424: tested on its own
    monkeypatch.setattr(G, "PREVIOUS", tmp_path / "outputs/freeze_regenerate/previous")
    monkeypatch.setattr(G, "RECORD", tmp_path / "validation/freeze_regeneration.json")
    monkeypatch.setattr(G, "DRY_RECORD", tmp_path / "outputs/freeze_regenerate/dry_run.json")
    monkeypatch.setattr(G, "model_code_hash", lambda root=None: "aaaa")
    ran = []

    def fake_run(cmd, **k):
        if cmd[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(cmd, 0, "c0ffee\n", "")
        if cmd[:2] == ["git", "ls-files"] or cmd == G.LAW_PREFLIGHT:
            return subprocess.CompletedProcess(cmd, 0, "", "")
        ran.append(cmd)
        if cmd == G.STEPS[-1]:
            b = tmp_path / "app/public/bundles/pa"
            b.mkdir(parents=True, exist_ok=True)
            (b / "manifest.json").write_text(json.dumps({"model_version": "aaaa", "freeze_tag": "not frozen"}))
        return subprocess.CompletedProcess(cmd, 0, "", "")
    assert G.main(run=fake_run, dry_run=True) == 0
    assert ran == list(G.STEPS)
    rec = json.loads((tmp_path / "outputs/freeze_regenerate/dry_run.json").read_text())
    assert rec["dry_run"] and rec["freeze_tag"] is None and rec["pass"]
    assert not (tmp_path / "validation/freeze_regeneration.json").exists()


def test_dry_run_refuses_a_dirty_tree(monkeypatch):
    monkeypatch.setattr(G, "tree_clean", lambda root=None: False)
    with pytest.raises(SystemExit, match="dry-run: refused"):
        G.main(run=lambda *a, **k: (_ for _ in ()).throw(AssertionError("ran")), dry_run=True)


def test_district_shapes_are_remade_before_the_bundles():
    """D-270: the dry run found the district bundles' shapes.json and districts.json not remade (they come from
    outputs/app-districts, which no step wrote)."""
    i = G.STEPS.index(G.BUNDLES)
    shapes = [k for k, c in enumerate(G.STEPS) if "districts.app_shapes" in c]
    # D-463: one budgeted --all step covers every state with district bundles (D-424), within the size budget
    assert shapes and max(shapes) < i and all("--all" in G.STEPS[k] and "--state" not in G.STEPS[k] for k in shapes)


def test_a_law_corpus_without_the_bills_reach_rows_refuses_before_anything_moves(monkeypatch, tmp_path):
    """D-270: the durability step needs the acquired law corpus; a missing or old one fails loudly, first."""
    monkeypatch.setattr(G.freeze_manifest, "require", lambda *a, **k: None)  # D-280: tested on its own
    monkeypatch.setattr(G, "tree_clean", lambda root=None: True)
    monkeypatch.setattr(G, "ROOT", tmp_path)
    monkeypatch.setattr(G, "PARTA_INPUTS", ())  # D-424: tested on its own
    monkeypatch.setattr(G, "PREVIOUS", tmp_path / "outputs/freeze_regenerate/previous")

    def fake_run(cmd, **k):
        if cmd[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(cmd, 0, "c0ffee\n", "")
        if cmd == G.LAW_PREFLIGHT:
            return subprocess.CompletedProcess(cmd, 1, "", "loopholes: no reach rows for 53 Pa.C.S. Chapter 6 as proposed by HB 2185 PN 2841\n")
        raise AssertionError(f"ran {cmd}")
    with pytest.raises(SystemExit, match="make law-data.*|law corpus") as e:
        G.main(run=fake_run, dry_run=True)
    assert "no reach rows" in str(e.value) and not (tmp_path / "outputs/freeze_regenerate").exists()


def test_a_missing_or_changed_pinned_input_refuses_before_anything_moves(monkeypatch, tmp_path):
    """D-280: freeze-regenerate checks the freeze manifest first (the rebuilt frequent-bus-stop table)."""
    import hashlib
    from pipeline import freeze_manifest as M
    (tmp_path / "validation/freeze3").mkdir(parents=True)
    (tmp_path / "data").mkdir()
    (tmp_path / M.MANIFEST).write_text(json.dumps({"pinned_inputs": [{"path": "data/t.bin", "sha256": hashlib.sha256(b"x").hexdigest(), "basis": "test"}]}))
    assert "missing" in M.problems(tmp_path)[0]
    (tmp_path / "data/t.bin").write_bytes(b"y")
    assert "not the pinned" in M.problems(tmp_path)[0]
    (tmp_path / "data/t.bin").write_bytes(b"x")
    assert M.problems(tmp_path) == []
    (tmp_path / "data/t.bin").write_bytes(b"y")
    monkeypatch.setattr(G, "tree_clean", lambda root=None: True)
    monkeypatch.setattr(G, "ROOT", tmp_path)

    def fake_run(cmd, **k):
        if cmd[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(cmd, 0, "c0ffee\n", "")
        raise AssertionError(f"ran {cmd}")
    with pytest.raises(SystemExit, match="pinned input of the freeze manifest"):
        G.main(run=fake_run, dry_run=True)


def test_the_committed_manifest_pins_the_present_table():
    from pipeline import freeze_manifest as M
    if not (M.ROOT / "data/processed/frequent_bus_stops.parquet").exists():
        pytest.skip("data/processed not present")
    from pipeline.run import built_from_fixtures
    if built_from_fixtures("frequent_bus_stops"):  # make data FIXTURES=1 (CI): the 1-row sample table, not the pinned one
        pytest.skip("frequent_bus_stops.parquet here is the offline fixture table; the manifest pins the published one (D-322)")
    assert M.problems() == []


def test_hero_baselines_and_extract_are_remade_after_the_brief_extracts_and_before_r14():
    """Paul, 2026-10-25: a regeneration rebuilds all 51 published baselines (docs/generated/runs/<abbr>.json) after the
    brief extracts (PA and NH must be reproduced), before the R14 check, and the hero extract after the app bundles."""
    from pipeline import freeze_regenerate as FR
    names = [c[c.index("-m") + 1] if "-m" in c else (c[1] if c[0] == "node" else c[-1]) for c in FR.STEPS]
    hb = names.index("pipeline.hero_baselines")
    assert names.index("pipeline.briefs") < hb < names.index("tools/brief_check.py")
    assert "--run" in FR.STEPS[hb] and "--write" in FR.STEPS[hb]  # D-424: plus --published (the moved-aside extracts)
    assert names.index("app/scripts/build-bundles.ts") < names.index("app/scripts/build-hero-bundles.ts")


def test_missing_part_a_inputs_refuse_before_anything_moves(monkeypatch, tmp_path):
    """D-424: the funnel step needs make parta's tables; a freeze never fetches, so it refuses before moving anything."""
    monkeypatch.setattr(G.freeze_manifest, "require", lambda *a, **k: None)
    monkeypatch.setattr(G, "tree_clean", lambda root=None: True)
    monkeypatch.setattr(G, "ROOT", tmp_path)
    monkeypatch.setattr(G, "PREVIOUS", tmp_path / "outputs/freeze_regenerate/previous")

    def fake_run(cmd, **k):
        if cmd[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(cmd, 0, "c0ffee\n", "")
        if cmd == G.LAW_PREFLIGHT:
            return subprocess.CompletedProcess(cmd, 0, "", "")
        raise AssertionError(f"ran {cmd}")
    with pytest.raises(SystemExit, match="Part A inputs are missing"):
        G.main(run=fake_run, dry_run=True)
    assert not (tmp_path / "outputs/freeze_regenerate/previous").exists()


def test_hero_baselines_are_checked_against_the_moved_aside_extracts():
    """D-424: the hero step compares its runs with the published extracts main() moved aside (a check only), so its
    record reads the same in a rebuild from nothing as in place."""
    step = next(c for c in G.STEPS if "pipeline.hero_baselines" in c)
    assert (G.ROOT / step[step.index("--published") + 1]) == G.PREVIOUS / "docs/generated/runs"


def test_version_change_skips_only_the_two_reproduction_checks():
    """D-452: --version-change replaces only the reach file's and the hero baselines' comparison with the earlier model's
    published files; every other step is the same command."""
    from pipeline import freeze_regenerate as F
    vc = F.version_change_steps()
    assert len(vc) == len(F.STEPS) + 1 and "pipeline.version_change_comparison" in vc[-1]  # the replacement check, last
    changed = [(a, b) for a, b in zip(F.STEPS, vc) if list(a) != b]
    assert len(changed) == 2
    assert any("pipeline.reach_uncertain" in b and b[b.index("--committed") + 1] == "none" for _, b in changed)
    assert any("pipeline.hero_baselines" in b and b[b.index("--published") + 1] == "none" for _, b in changed)
    assert not any("ks_sb418" in c for cmd in F.STEPS for c in cmd)


def test_version_change_comparison_fails_on_a_moved_figure_without_a_reason(tmp_path):
    """D-452: the check that replaces the two skipped ones lists every published headline figure old and new, and fails
    when a moved figure has no reason (or a file is published on one side only)."""
    import json as _j
    from pipeline import version_change_comparison as V
    b, a = tmp_path / "b", tmp_path / "a"
    b.mkdir(); a.mkdir()
    run = lambda m, s: {"baseline": {"five_year_total": {"p10": m - 1, "p50": m, "p90": m + 1}}, "scenarios": [{"scenario": "adu_benchmark", "increment_vs_baseline": {"five_year_total": {"p10": s, "p50": s, "p90": s}}}]}
    (b / "ks.json").write_text(_j.dumps(run(100, 5))); (a / "ks.json").write_text(_j.dumps(run(110, 5)))
    res = V.compare(b, a, [])
    assert res["moved"] == 3 and len(res["problems"]) == 3 and all(r["reason"] == "" for r in res["rows"])
    ok = V.compare(b, a, [{"state": "ks", "figure": r"current_law\|p\d0", "reason": "law ledger (D-439)"}])
    assert ok["problems"] == [] and ok["unchanged"] == 3
    (a / "ok.json").write_text(_j.dumps(run(1, 1)))
    assert any("one side only" in p for p in V.compare(b, a, [{"state": "*", "figure": ".*", "reason": "x"}])["problems"])
