"""E-188 refusing reader (docs/FREEZE-4-REGISTRATION.md section 6; D-326): the one gate for confirmation origins.

What:   Origins 1995 to 2004 are the E-188 confirmation set. Every E-188 reader (pipeline/e188_pools.py,
        pipeline/e188_score.py, cli/baseline-backtest.ts through cli/e188-unlock.ts) refuses them unless
        validation/accuracy/e188_scoring_unlock.json exists and is valid:
          experiment "E-188"; decision "D-nnn"; merge_sha, a 40-hex commit that exists in this repository and is an
          ancestor of HEAD (the implementation merge into phase3/cross-validation, so the checkout contains it);
          registration_sha256 equal to the SHA-256 of validation/accuracy/e188_registration.json now; protocol_sha256
          equal to the SHA-256 of validation/protocol_v2.json now and to the registration's protocol_sha256.
        Anything else stays locked. The unlock file is written only at the scoring commit (registration section 6).
Why:    The confirmation set is scored once; no reader may compute an error, outcome or score at those origins before.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UNLOCK = "validation/accuracy/e188_scoring_unlock.json"
REGISTRATION = "validation/accuracy/e188_registration.json"
PROTOCOL = "validation/protocol_v2.json"
CONFIRMATION = tuple(range(1995, 2005))


class ConfirmationRefused(PermissionError):
    """An E-188 confirmation origin was requested before a valid scoring unlock."""


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def unlock_problem(root: Path = ROOT) -> str | None:
    """None if the scoring unlock is valid, else why not."""
    f = root / UNLOCK
    if not f.exists():
        return f"{UNLOCK} does not exist"
    try:
        rec = json.loads(f.read_text())
    except ValueError:
        return f"{UNLOCK} is not JSON"
    sha = str(rec.get("merge_sha", ""))
    if rec.get("experiment") != "E-188":
        return "unlock does not name experiment E-188"
    if not re.fullmatch(r"D-\d{3}", str(rec.get("decision", ""))):
        return "unlock has no decision record (D-nnn)"
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        return "unlock merge_sha is not a 40-hex commit"
    reg = json.loads((root / REGISTRATION).read_text())
    if rec.get("registration_sha256") != _sha(root / REGISTRATION):
        return "unlock registration_sha256 is not the registration file's SHA-256"
    if rec.get("protocol_sha256") != _sha(root / PROTOCOL) or rec.get("protocol_sha256") != reg.get("protocol_sha256"):
        return "unlock protocol_sha256 does not match the protocol file and the registration"
    if subprocess.run(["git", "-C", str(root), "cat-file", "-e", f"{sha}^{{commit}}"], capture_output=True).returncode:
        return "unlock merge_sha is not a commit in this repository"
    if subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", sha, "HEAD"], capture_output=True).returncode:
        return "unlock merge_sha is not an ancestor of HEAD (not the current merge)"
    return None


def refuse_confirmation(origins, what: str, root: Path = ROOT) -> None:
    """Raise ConfirmationRefused if any origin is in 1995-2004 and the scoring unlock is not valid."""
    hit = sorted({int(o) for o in origins} & set(CONFIRMATION))
    if not hit:
        return
    why = unlock_problem(root)
    if why:
        raise ConfirmationRefused(f"{what}: origins {hit[0]}-{hit[-1]} are the E-188 confirmation set; refused ({why})")
