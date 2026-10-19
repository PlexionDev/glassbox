"""Law corpus table in docs/DATA_PROVENANCE.md (law package, D-186): `uv run python -m pipeline.law.provenance`.

What:   Writes the table of every law-corpus source registered in pipeline/law/sources.json into
        docs/DATA_PROVENANCE.md, between its markers: publisher, what is collected, the access decision (downloaded after
        the terms and robots check, limited, or not used) and the dates terms and robots were checked.
Why:    The provenance document lists every source the project reads. The law package writes its own table so that
        model-side code never reads the law package (D-186 separation; packages/law/tests/contract.test.ts).
Inputs: pipeline/law/sources.json, docs/DATA_PROVENANCE.md.
Output: docs/DATA_PROVENANCE.md (only the text between the law-sources markers changes).
Usage:  uv run python -m pipeline.law.provenance [--check]
"""

from __future__ import annotations

import json
import sys

from pipeline.provenance_doc import ROOT, between, cell, main

MARKS = ("<!-- law-sources:begin (generated from pipeline/law/sources.json by pipeline/law/provenance.py; do not edit) -->",
         "<!-- law-sources:end -->")
ACCESS = {"automated": "downloaded (automated, after the terms and robots check)", "limited": "limited: not downloaded",
          "not_used": "not used"}


def law_table() -> str:
    src = json.loads((ROOT / "pipeline/law/sources.json").read_text())["sources"]
    out = ["| ID | Publisher | What | Access | Terms / robots checked |", "| --- | --- | --- | --- | --- |"]
    for s in src:
        out.append(f"| `{cell(s['id'])}` | {cell(s.get('publisher'))} | {cell(s.get('what'))} | {cell(ACCESS.get(s.get('access'), s.get('access')))} | "
                   f"{cell(s.get('terms_checked'))} / {cell(s.get('robots_checked'))} |")
    return "\n".join(out)


def render(text: str) -> str:
    return between(text, MARKS, law_table())


if __name__ == "__main__":
    sys.exit(main(render))
