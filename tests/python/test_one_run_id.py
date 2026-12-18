"""One run ID per figure, everywhere a reader looks (lane oneid, D-552).

Each state's published figures exist twice: the app's run (with the economy panel) and the committed extract under
docs/generated/runs/ (made without that reporting panel). Their figures are equal, group by group of quantiles, but
their IDs differ, so validation/run_ids.json (pipeline/run_ids.py) names the app run as the one canonical ID and the
extract as its committed copy. This test fails when any surface a reader sees shows a committed copy's ID instead:
the bundles the app reads, docs/generated (the folder of run files itself is never listed or read here), the Overview,
the Policy Scenario Comparison, the evidence pages and the README. A copy ID may stay only where it names a file
rather than a figure: data-path attributes, provenance.json's committed_copies map, the hero bundle's
copy_run_id (the file's own ID, shown as "committed copy of run X"), the fiscal district parts file the draws were read from, and the promise page's ledger record, which explains on screen why its ID differs.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IDS = json.loads((ROOT / "validation/run_ids.json").read_text())["runs"]
COPIES = set(IDS)
DOCS = ["docs/MODEL_ASSUMPTIONS_OVERVIEW.md", "docs/POLICY_SCENARIO_COMPARISON.md", "docs/EVIDENCE-EFFECTS.md",
        "docs/EXTERNAL-BENCHMARKS.md", "README.md"]
# (file pattern, JSON pointer pattern) where a copy ID names a file or a ledger record, not a figure
ALLOWED = [
    (r"app/public/bundles/provenance\.json", r"/committed_copies/[0-9a-f]{12}(/.*)?"),
    (r"app/public/bundles/[a-z]{2}/fiscal_districts/[^/]+\.json", r"/parts_source/run_id"),
    (r"app/public/bundles/[a-z]{2}/fiscal_districts/[^/]+/[^/]+\.json", r"/parts_source/run_id"),
    (r"app/public/bundles/hero\.json", r"/runs/[^/]+/copy_run_id"),
    (r"app/public/bundles/promise\.json", r"/laws/\d+/(ledger_run_id|delivery/rows/\d+/run_id)"),
]
ID = re.compile(r"\b[0-9a-f]{12}\b")


def tracked(*paths: str) -> list[str]:
    # the exclusion pathspec keeps the run-file folder out of the listing (its file names are not to be listed)
    out = subprocess.run(["git", "ls-files", "--", *paths, ":!docs/generated/runs"], cwd=ROOT, capture_output=True,
                         text=True, check=True).stdout.split()
    return [p for p in out if not p.startswith("docs/generated/runs/")]


def visible(text: str) -> str:
    """The text a reader sees: comments and tags (with their attributes, such as data-path) removed."""
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", text, flags=re.S)
    return re.sub(r"<[^>]+>", " ", text)


def walk(node, ptr=""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield f"{ptr}/{k}", k
            yield from walk(v, f"{ptr}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk(v, f"{ptr}/{i}")
    elif isinstance(node, str):
        yield ptr, node


def allowed(rel: str, ptr: str) -> bool:
    return any(re.fullmatch(f, rel) and re.fullmatch(p, ptr) for f, p in ALLOWED)


def test_table_is_fresh_and_true():
    """Every alias names an app run with the same figures; pipeline.run_ids check rebuilds and compares the table."""
    r = subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.run_ids", "check"], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(IDS) >= 5
    for copy, e in IDS.items():
        assert e["run_id"] != copy and e["committed_copy"]["run_id"] == copy
        assert e["figures_compared"] > 0, copy
        assert (ROOT / e["committed_copy"]["file"]).is_file(), copy


def test_the_four_named_pairs_resolve_to_the_tool_ids():
    want = {"9dca9260bbef": "71dffcf468e1", "07c17bd9636c": "7b56d58fc3e1", "d9e850e5cb6c": "24e73bebca91",
            "a1c908a4dc5d": "d424139f12b9"}
    for copy, canon in want.items():
        assert IDS[copy]["run_id"] == canon, copy


def test_no_document_shows_a_committed_copy_id():
    files = tracked("docs/generated", *DOCS)
    assert any(f.startswith("docs/generated/hearing-cards/") for f in files)
    bad = []
    for rel in files:
        if not rel.endswith((".md", ".html")):
            continue
        shown = visible((ROOT / rel).read_text(errors="ignore"))
        for m in ID.finditer(shown):
            if m.group(0) in COPIES:
                bad.append(f"{rel}: {m.group(0)} (shown; the same figures are run {IDS[m.group(0)]['run_id']})")
    assert not bad, "\n".join(bad[:30])


def test_no_bundle_shows_a_committed_copy_id():
    files = [f for f in tracked("app/public/bundles") if f.endswith(".json")]
    assert "app/public/bundles/hero.json" in files
    bad = []
    for rel in files:
        raw = (ROOT / rel).read_text(errors="ignore")
        if not any(c in raw for c in COPIES):
            continue
        for ptr, s in walk(json.loads(raw)):
            for m in ID.finditer(s):
                if m.group(0) in COPIES and not allowed(rel, ptr):
                    bad.append(f"{rel}#{ptr}: {m.group(0)} (the same figures are run {IDS[m.group(0)]['run_id']})")
    assert not bad, "\n".join(bad[:30])


def test_each_bill_and_current_law_has_one_id_across_surfaces():
    """The Overview's run IDs, the tool's hero bundle and the provenance bundle name the same run for each figure."""
    ov = visible((ROOT / "docs/MODEL_ASSUMPTIONS_OVERVIEW.md").read_text())
    line = re.search(r"Run IDs: Pennsylvania\s+([0-9a-f]{12})\s*, New Hampshire\s+([0-9a-f]{12})\s*; the bill runs below "
                     r"add HB 2186\s+([0-9a-f]{12})\s*, SB 1346\s+([0-9a-f]{12})\s+and HB 2185\s+([0-9a-f]{12})", ov)
    assert line, "the Overview's run ID line changed shape"
    shown = dict(zip(["pa", "nh", "hb2186", "sb1346", "hb2185"], line.groups()))
    assert shown["pa"] == "d424139f12b9" and shown["hb2186"] == "71dffcf468e1"
    assert shown["sb1346"] == "7b56d58fc3e1" and shown["hb2185"] == "24e73bebca91"
    prov = json.loads((ROOT / "app/public/bundles/provenance.json").read_text())
    known = {r["run_id"] for r in prov["runs"]} if isinstance(prov["runs"], list) else set(prov["runs"])
    for k, v in shown.items():
        assert v not in COPIES, k
        assert v in known, f"{k}: run {v} has no provenance record a reader can open"


DATA_PATH = re.compile(r'data-path="([^"]*)"')


def test_no_document_source_tag_names_a_committed_copy_id():
    """r6fix (D-557; urban economist, round 6): the hidden source tags too. A figure's data-path in the Overview, the
    legislator table, the briefs and the hearing cards points at the tool's own run record (provenance.json
    /runs/<id>/run_id), never at a committed copy's ID."""
    files = [f for f in tracked("docs/generated", *DOCS) if f.endswith((".md", ".html"))]
    assert "docs/generated/legislator-comparison/legislator-table.md" in files
    bad = []
    for rel in files:
        for m in DATA_PATH.finditer((ROOT / rel).read_text(errors="ignore")):
            for c in ID.finditer(m.group(1)):
                if c.group(0) in COPIES:
                    bad.append(f"{rel}: data-path {m.group(1)}")
    assert not bad, "\n".join(bad[:30])


# run IDs that are no longer any surface's: the README once explained run IDs with them (econometrician, round 6)
RETIRED = {"c5abf58fb399", "746410975399"}


def test_readme_prose_names_only_current_run_ids():
    """r6fix (D-557): every 12-hex run ID the README's prose names is a run the provenance bundle records."""
    prov = json.loads((ROOT / "app/public/bundles/provenance.json").read_text())
    known = set(prov["runs"]) | {e["run_id"] for e in IDS.values()}
    text = visible((ROOT / "README.md").read_text())
    named = set(re.findall(r"`([0-9a-f]{12})`", text))
    assert not (named & RETIRED), sorted(named & RETIRED)
    assert not (named - known), sorted(named - known)
    assert "d424139f12b9" in named, "the run ID paragraph names Pennsylvania's current-law run"
