"""Data Provenance generated tables (pipeline/provenance_doc.py; the law corpus's, pipeline/law/provenance.py): the
committed tables match the registries.

No network; reads committed files only.
"""

import json
from pathlib import Path

import yaml

from pipeline import provenance_doc
from pipeline.law import provenance as law_provenance

ROOT = Path(__file__).resolve().parents[2]


def test_registry_tables_match_the_registries():
    text = (ROOT / "docs/DATA_PROVENANCE.md").read_text()
    assert provenance_doc.render(text) == text, "run: uv run python -m pipeline.provenance_doc"
    assert law_provenance.render(text) == text, "run: uv run python -m pipeline.law.provenance"


def test_every_registered_source_is_listed():
    text = (ROOT / "docs/DATA_PROVENANCE.md").read_text()
    reg = yaml.safe_load((ROOT / "pipeline/sources.yaml").read_text())
    rows = reg["sources"] if isinstance(reg, dict) and "sources" in reg else reg
    ids = [s["id"] for s in (rows.values() if isinstance(rows, dict) else rows)]
    law = [s["id"] for s in json.loads((ROOT / "pipeline/law/sources.json").read_text())["sources"]]
    for i in ids + law:
        assert f"| `{i}` |" in text, i
