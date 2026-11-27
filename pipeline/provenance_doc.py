"""Data Provenance registry table (docs/DATA_PROVENANCE.md): `uv run python -m pipeline.provenance_doc`.

What:   Writes the table of every source registered in pipeline/sources.yaml (the model's and validation's downloads)
        into docs/DATA_PROVENANCE.md, between its markers. Each row is copied from the registry: name, publisher and
        address, version or vintage, access date, licence or terms. (The law corpus's table is written by the law
        package itself, so model-side code never reads the law package; D-186.)
Why:    The provenance document must list every dataset the tool uses (Data Provenance template). Copying from the
        registry the pipeline itself reads keeps the document and the downloads from drifting apart; a test fails if
        the committed table differs from a fresh render. Decision, experiment and rule codes in a registry field are
        written as the plain name of their record (pipeline/record_names.py, D-438).
Inputs: pipeline/sources.yaml, docs/DATA_PROVENANCE.md.
Output: docs/DATA_PROVENANCE.md (only the text between the markers changes).
Usage:  uv run python -m pipeline.provenance_doc [--check]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

from pipeline.record_names import plain_refs

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs/DATA_PROVENANCE.md"
MARKS = ("<!-- registry:begin (generated from pipeline/sources.yaml by pipeline/provenance_doc.py; do not edit) -->",
         "<!-- registry:end -->")


def plain_dashes(s: str) -> str:
    """No en or em dash in the document (D-366): figures take "to", words joined without spaces a hyphen, the rest a comma."""
    s = re.sub(r"(\d)\s*[\u2013\u2014]\s*(\d)", r"\1 to \2", s)
    s = re.sub(r"([A-Za-z])[\u2013\u2014](?=[A-Za-z])", r"\1-", s)
    return re.sub(r"\s*[\u2013\u2014]\s*", ", ", s)


def cell(v) -> str:
    return plain_dashes(plain_refs(" ".join(str(v if v is not None else "none").split()))).replace("|", "\\|")


def registry_table() -> str:
    reg = yaml.safe_load((ROOT / "pipeline/sources.yaml").read_text())
    rows = reg["sources"] if isinstance(reg, dict) and "sources" in reg else reg
    items = rows.values() if isinstance(rows, dict) else rows
    out = ["| ID | Dataset | Publisher and address | Version / vintage | Access date | Licence / terms |",
           "| --- | --- | --- | --- | --- | --- |"]
    for s in items:
        out.append(f"| `{cell(s['id'])}` | {cell(s.get('name'))} | {cell(s.get('publisher'))}, {cell(s.get('url'))} | "
                   f"{cell(s.get('version'))} | {cell(s.get('access_date'))} | {cell(s.get('license'))} |")
    return "\n".join(out)


def between(text: str, marks: tuple[str, str], body: str) -> str:
    """`text` with the part between the two marker lines replaced by `body`."""
    begin, end = marks
    i, j = text.find(begin), text.find(end)
    if i < 0 or j < i:
        raise SystemExit(f"{DOC.relative_to(ROOT)}: markers not found: {begin}")
    return text[: i + len(begin)] + "\n" + body + "\n" + text[j:]


def render(text: str) -> str:
    return between(text, MARKS, registry_table())


def main(render=render) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="exit 1 if the committed table differs from a fresh render")
    a = ap.parse_args()
    text = DOC.read_text()
    new = render(text)
    if a.check:
        if new != text:
            print("docs/DATA_PROVENANCE.md: a generated table is stale; rerun its generator (see the table's marker)")
            return 1
        return 0
    DOC.write_text(new)
    return 0


if __name__ == "__main__":
    sys.exit(main())
