"""D-438: the submission documents read in plain words: no decision, experiment or Rules Gate code, and no en or em dash.

Disclosures, Data Provenance and the README name each record instead of its number (pipeline/record_names.py, from
app/lib/plain.ts RECORD_NAMES) and say once which file holds each kind of record. Comments, generated blocks and
generated tables count: the whole file is checked. No network; reads committed files only.
"""

import re
from pathlib import Path

import pytest

from pipeline.record_names import CODE, names, plain_refs

ROOT = Path(__file__).resolve().parents[2]
DOCS = ("docs/DISCLOSURES.md", "docs/DATA_PROVENANCE.md", "README.md")
ANY_CODE = re.compile(r"\b[DER]-\d+[a-z]?\b|\bR\d{1,2}\b")
DASH = re.compile("[–—]")


@pytest.mark.parametrize("doc", DOCS)
def test_no_code_and_no_dash(doc):
    text = (ROOT / doc).read_text()
    for n, line in enumerate(text.splitlines(), 1):
        assert not ANY_CODE.search(line), f"{doc}:{n}: internal code {ANY_CODE.search(line)[0]!r}; write the record's plain name (pipeline/record_names.py)"
        assert not DASH.search(line), f"{doc}:{n}: en or em dash; use 'to' between figures, a comma or a colon elsewhere"


@pytest.mark.parametrize("doc", DOCS)
def test_the_record_files_are_named(doc):
    text = (ROOT / doc).read_text()
    for f in ("DECISIONS.md", "EXPERIMENTS.md", "RULES-GATE.md"):
        assert f in text, f"{doc}: names no {f}, so its record names cannot be traced"


def test_plain_refs_names_every_code_and_refuses_an_unknown_one():
    assert plain_refs("(D-345; R14)") == '(decision record "county ranges back on one range model"; the Rules Gate\'s number check)'
    assert all(not CODE.search(v) for v in names().values())
    with pytest.raises(SystemExit):
        plain_refs("D-999")


def test_disclosures_list_the_private_repository_scans():
    text = (ROOT / "docs/DISCLOSURES.md").read_text()
    sec = text[text.index("# Security Scans While the Repository Is Private"):]
    sec = sec[: sec.index("\n# ", 1)]
    for tool, lic in (("gitleaks", "MIT"), ("Semgrep Community Edition", "LGPL-2.1"), ("OSV-Scanner", "Apache-2.0"),
                      ("bandit", "Apache-2.0"), ("Dependabot alerts and Dependabot security updates", "GitHub service")):
        row = next((r for r in sec.splitlines() if r.startswith(f"| {tool}")), None)
        assert row and lic in row, f"{tool}: row with its licence ({lic})"
    assert "--log-opts=--all" in sec and "--pre-commit" in sec, "gitleaks: full history and the pre-commit scan"
    assert "--offline" in sec, "OSV-Scanner runs offline"
    assert "secret scanning" in sec and "CodeQL" in sec and "will be turned on" in sec
