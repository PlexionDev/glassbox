"""D-428: no document cites a run from another model code. Every run file a document declares as a source (its
glassbox-sources line or meta tag) carries the model code of the regeneration record, and every model-code hash written
in the README or a submission document is that one (the decision, experiment and AI-use logs keep their history)."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from tools import brief_check as BC

ROOT = Path(__file__).resolve().parents[2]
CURRENT = json.loads((ROOT / "validation/regeneration_record.json").read_text())["model_code_sha256"]
LOGS = {"docs/DECISIONS.md", "docs/AI-USE-LOG.md", "docs/EXPERIMENTS.md"}  # records of what happened, old hashes included
DECL = (re.compile(r"^<!-- glassbox-sources: (\{.*?\}) -->"), re.compile(r"<meta name=\"glassbox-sources\" content=\"([^\"]*)\">"))


def _tracked(*pats: str) -> list[str]:
    return subprocess.run(["git", "ls-files", *pats], cwd=ROOT, check=True, capture_output=True, text=True).stdout.split()


def _sources(rel: str) -> dict[str, str]:
    text = (ROOT / rel).read_text()
    for rx in DECL:
        m = rx.search(text[:20000])
        if m:
            return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&"))
    return {}


def _model_code(data: dict) -> str | None:
    rep = data.get("reproduce") if isinstance(data.get("reproduce"), dict) else {}
    return rep.get("model_code_sha256") or data.get("model_code_sha256")


DOCS = [r for r in _tracked("README.md", "docs") if r.endswith((".md", ".html")) and r not in LOGS]

# D-455: the records allowed to be historical (cited although they name an earlier model code). Paul's ruling
# (2026-12-10): adding an entry needs Paul's written OK and a decision row. Each entry gives the record's original
# model code; the record must also carry historical: true and its original run ID.
HISTORICAL = {"validation/accuracy/e188_result.json": "fb5c3317d79fec80"}  # E-188, D-455
# never opened, listed or searched: the sealed and locked paths of the Rules Gate's test record check (all of data/
# included, so the as-of and parcel folders are never touched)
SEALED = tuple(BC.SCORECARD_SEALED)


def _listed_historical(rel: str, data: dict) -> bool:
    """True only for a listed record marked historical: true that carries its original run ID and model code; a listed
    record missing either, or naming another code, fails here rather than being skipped."""
    if rel not in HISTORICAL or data.get("historical") is not True:
        return False
    run_id, code = data.get("run_id"), _model_code(data)
    assert isinstance(run_id, str) and run_id, f"{rel}: historical record without its original run ID"
    assert isinstance(code, str) and code, f"{rel}: historical record without its original model code"
    assert code == HISTORICAL[rel], f"{rel}: model code {code} is not the listed original {HISTORICAL[rel]}"
    return True


def test_current_code_is_the_tagged_one():
    assert re.fullmatch(r"[0-9a-f]{16}", CURRENT)


@pytest.mark.parametrize("rel", [r for r in DOCS if _sources(r)])
def test_cited_runs_carry_the_current_model_code(rel):
    bad = []
    for name, src in _sources(rel).items():
        p = ROOT / src
        if not src.endswith(".json") or not p.exists():
            continue
        data = json.loads(p.read_text())
        if isinstance(data, dict) and data.get("registration"):
            continue  # D-452: a registered forecast (e.g. E-196's, scored once) stays at the model code that made it; it is a record
        if _listed_historical(src, data):  # D-455: a listed historical record names its own earlier model code on purpose
            continue
        code = _model_code(data)
        if code is not None and not CURRENT.startswith(code[:12]):
            bad.append(f"{name} -> {src} ({code})")
    assert not bad, f"{rel} cites runs from another model code: {bad}"


@pytest.mark.parametrize("rel", [r for r in DOCS if r.endswith(".md")])
def test_model_code_hashes_written_in_documents_are_current(rel):
    bad = []
    for n, line in enumerate((ROOT / rel).read_text().splitlines(), 1):
        # a hash written as the model code: "model code 641528e13168", "model code hash `641528e1316813cf`" (markup between)
        for h in re.findall(r"(?i)model code(?: hash| sha-?256)?[^0-9a-z]{0,6}(?:<[^>]*>)*[^0-9a-z]{0,3}([0-9a-f]{12,16})(?![0-9a-f])", line):
            if not CURRENT.startswith(h):
                bad.append(f"line {n}: {h}")
    assert not bad, f"{rel} names another model code: {bad[:5]}"


def test_readme_names_the_current_tag_and_code():
    rec = json.loads((ROOT / "validation/regeneration_record.json").read_text())
    text = (ROOT / "README.md").read_text()
    assert CURRENT in text
    tag = rec["tag"]["tag"] if isinstance(rec.get("tag"), dict) else rec.get("tag")
    assert f"`{tag}`" in text, f"README does not name the regeneration record's tag {tag}"
    assert not re.search(r"`freeze-3\.\d`|`freeze-4\b", text), "README names an earlier freeze tag as current"


def test_listed_historical_records_carry_run_id_and_original_code():
    for rel in HISTORICAL:
        data = json.loads((ROOT / rel).read_text())
        assert data.get("historical") is True, f"{rel}: listed as historical but not marked historical: true"
        assert _listed_historical(rel, data)


def test_no_unlisted_record_claims_to_be_historical():
    """D-455: only the listed records may be marked historical (a new one needs Paul's written OK). Scans every committed
    JSON record the documents cite and every committed JSON file under validation/, sealed and locked paths excluded."""
    files = set(_tracked("validation/*.json", "validation/**/*.json", *[f":(exclude){p}" for p in SEALED]))
    files |= {src for rel in DOCS for src in _sources(rel).values() if src.endswith(".json") and not src.startswith(SEALED)}
    bad = []
    for rel in sorted(files):
        p = ROOT / rel
        if rel.startswith(SEALED) or not p.is_file():
            continue
        raw = p.read_bytes()
        if b'"historical"' not in raw:
            continue
        data = json.loads(raw)
        if isinstance(data, dict) and data.get("historical") is True and rel not in HISTORICAL:
            bad.append(rel)
    assert not bad, f"marked historical but not on the D-455 list (adding one needs Paul's written OK): {bad}"
