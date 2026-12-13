"""The assumption text the published runs were made from (D-488 (sigma lane) follow-up 2).

What:   Writes validation/published_assumptions_text.json: the SHA-256 of each assumptions/*.yaml file's current text.
Why:    A run's ID hashes the full text of the assumption files, comments included, but its reproduce block records only
        the version names. A comment-only edit (the D-486 to D-488 renumbering) therefore left every published figure
        and every recorded field unchanged while no published command reproduced its run ID any more.
        tests/python/test_published_assumptions_text.py fails as soon as the text differs from this record.
When:   Run only after every published run has been regenerated from the current assumption files.
Usage:  uv run --frozen python tools/published_assumptions_text.py
Reads only the current files (never a past version of any assumption file).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "validation/published_assumptions_text.json"


def current() -> dict[str, str]:
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((ROOT / "assumptions").glob("*.yaml"))}


def main() -> int:
    OUT.write_text(json.dumps({
        "what": "SHA-256 of each assumptions/*.yaml file's full text (comments included) as of the published runs; every"
                " run ID hashes this text. Regenerate every published run before updating this record.",
        "decision": "D-488 (sigma lane) follow-up 2",
        "files": current()}, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
