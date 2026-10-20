"""The model freeze tag (D-229).

What:   An annotated git tag named model-freeze-<n> (digits only; model-freeze-candidate-<n> is not a freeze) pointing
        at HEAD. Steps that may run only on the frozen model (the locked-set score, item 11; the freeze-time
        regeneration) call `require_freeze_tag` before reading anything else. The TypeScript twin is cli/freeze-tag.ts.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FREEZE_TAG = re.compile(r"^model-freeze-\d+$")


def freeze_tag_at_head(root: Path | None = None) -> str | None:
    """The annotated model-freeze-<n> tag on HEAD, or None (lightweight and candidate tags do not count)."""
    cwd = root or ROOT
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()
    refs = subprocess.run(["git", "for-each-ref", "refs/tags/model-freeze-*", "--format=%(objecttype) %(*objectname) %(refname:short)"],
                          cwd=cwd, capture_output=True, text=True, check=True).stdout.split("\n")
    for line in refs:
        parts = line.split()
        if len(parts) == 3 and parts[0] == "tag" and parts[1] == head and FREEZE_TAG.match(parts[2]):
            return parts[2]
    return None


def tree_clean(root: Path | None = None) -> bool:
    """No tracked file differs from HEAD (untracked files are ignored)."""
    return subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=root or ROOT, capture_output=True,
                          text=True, check=True).stdout.strip() == ""


def require_freeze_tag(what: str, root: Path | None = None) -> str:
    """The freeze tag, only when HEAD carries it and no tracked file differs from it (a dirty tree is not the frozen model)."""
    tag = freeze_tag_at_head(root)
    if not tag:
        raise SystemExit(f"{what}: refused until the freeze tag exists (an annotated model-freeze-<n> tag on HEAD; "
                         "candidate tags do not count; D-229)")
    if not tree_clean(root):
        raise SystemExit(f"{what}: refused: tracked files differ from the freeze commit {tag} (commit or discard them; D-229)")
    return tag
