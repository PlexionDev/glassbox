"""E-188 refusing reader (docs/FREEZE-4-REGISTRATION.md section 6; D-326, hardened under D-328): the one gate for
confirmation origins, and the binding of the specification that will run.

What:   Origins 1995 to 2004 are the E-188 confirmation set. Every E-188 reader (pipeline/e188_pools.py,
        pipeline/e188_score.py, cli/baseline-backtest.ts through cli/e188-unlock.ts) refuses them unless
        validation/accuracy/e188_scoring_unlock.json exists and is valid:
          experiment "E-188"; decision "D-nnn"; merge_sha, a 40-hex commit that exists in this repository and is an
          ancestor of HEAD (the implementation merge into phase3/cross-validation, so the checkout contains it);
          registration_sha256 equal to the SHA-256 of validation/accuracy/e188_registration.json now; protocol_sha256
          equal to the SHA-256 of validation/protocol_v2.json now and to the registration's protocol_sha256;
          D-328 (an internal review, 2026-11-07: the unlock bound neither the amendments nor the code nor the adopted rule):
          amendment_sha256, {path: SHA-256} of every E-188 amendment file present now
            (validation/accuracy/e188_amendment_<n>.json, drafts included), exactly that set and those SHA-256s;
          code_manifest, {path: SHA-256} naming at least every file of CODE_MANIFEST (the files that compute the
            score), each equal to the file's SHA-256 now;
          specification_id, the point rule in force (adopted_specification below), and state_splice, the state
            series rule in force.
        Anything else stays locked. Every reader re-checks the unlock when it runs, so a file edited after the unlock
        was written refuses the run. The unlock file is written only at the scoring commit (registration section 6);
        `python -m pipeline.e188_unlock fields` prints what it must hold for this checkout, without writing it.
        The adopted specification: the registered rule until an amendment adopts another. An amendment adopts when it
        carries "status" beginning "ADOPTED", a decided "decision" (D-nnn, nothing after it) and
        "adopted_specification" (one of SPECIFICATIONS); "adopted_state_splice" (one of STATE_SPLICES) likewise.
        A later amendment overrides an earlier one. A draft or pending amendment adopts nothing.
Why:    The confirmation set is scored once; no reader may compute an error, outcome or score at those origins before,
        and the run must be the specification that was adopted, with the code that was reviewed.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UNLOCK = "validation/accuracy/e188_scoring_unlock.json"
REGISTRATION = "validation/accuracy/e188_registration.json"
PROTOCOL = "validation/protocol_v2.json"
AMENDMENT_DIR = "validation/accuracy"
AMENDMENT_RE = re.compile(r"^e188_amendment_(\d+)\.json$")
CONFIRMATION = tuple(range(1995, 2005))
FIRST_UNLOCKED_ORIGIN = 2005  # every origin before this one needs a valid unlock in the back-test (D-328)
# The files that compute the score (D-328). The unlock must name at least these; any further file it names must match too.
CODE_MANIFEST = ("model/src/e188.ts", "model/src/baseline.ts", "pipeline/e188_pools.py", "pipeline/e188_gate.py",
                 "pipeline/e188_score.py", "cli/baseline-backtest.ts", "pipeline/e188_unlock.py", "cli/e188-unlock.ts",
                 "pipeline/e137_longbt.py")
# Specification ID -> the pipeline/e188_pools.py build flags that select it. The registered rule and the two
# alternatives D-327 chooses between (A3 c5_half, A4 c5_within; docs/FREEZE-4-AMENDMENT-2-DIAGNOSIS.md).
SPECIFICATIONS = {"registered": [], "c5_half": ["--alt", "c5_half"], "c5_within": ["--alt", "c5_within"]}
# State series rule -> pools flags (docs/FREEZE-4-AMENDMENT-2-DIAGNOSIS.md section 9; off by default).
STATE_SPLICES = {"registered": [], "ratio_1993": ["--state-splice", "ratio_1993"]}


class ConfirmationRefused(PermissionError):
    """An E-188 confirmation origin was requested before a valid scoring unlock."""


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def amendment_files(root: Path = ROOT) -> list[str]:
    """Every E-188 amendment file present (drafts included), in amendment order, as repository paths."""
    d = root / AMENDMENT_DIR
    if not d.is_dir():
        return []
    found = [(int(m.group(1)), p.name) for p in d.iterdir() if p.is_file() and (m := AMENDMENT_RE.match(p.name))]
    return [f"{AMENDMENT_DIR}/{name}" for _n, name in sorted(found)]


def _decided(rec: dict) -> bool:
    return str(rec.get("status", "")).upper().startswith("ADOPTED") and bool(re.fullmatch(r"D-\d{3}", str(rec.get("decision", ""))))


def adopted_specification(root: Path = ROOT) -> dict:
    """{"specification_id", "state_splice", "source"}: the rule in force. Raises ValueError on an adopted amendment that
    names an unknown specification or splice (refused rather than guessed)."""
    out = {"specification_id": "registered", "state_splice": "registered", "source": None}
    for rel in amendment_files(root):
        rec = json.loads((root / rel).read_text())
        if not isinstance(rec, dict) or not _decided(rec):
            continue
        if "adopted_specification" in rec:
            sid = rec["adopted_specification"]
            if sid not in SPECIFICATIONS:
                raise ValueError(f"{rel}: adopted_specification {sid!r} is not one of {sorted(SPECIFICATIONS)}")
            out["specification_id"], out["source"] = sid, rel
        if "adopted_state_splice" in rec:
            sp = rec["adopted_state_splice"]
            if sp not in STATE_SPLICES:
                raise ValueError(f"{rel}: adopted_state_splice {sp!r} is not one of {sorted(STATE_SPLICES)}")
            out["state_splice"], out["source"] = sp, rel
    return out


def pools_flags(spec: dict) -> list[str]:
    """The pipeline/e188_pools.py build flags for a specification (adopted_specification's form)."""
    return [*SPECIFICATIONS[spec["specification_id"]], *STATE_SPLICES[spec["state_splice"]]]


def expected_fields(root: Path = ROOT) -> dict:
    """What a valid unlock must bind for this checkout now (experiment, decision and merge_sha are added at the scoring
    commit). Never writes the unlock."""
    spec = adopted_specification(root)
    return {"registration_sha256": _sha(root / REGISTRATION), "protocol_sha256": _sha(root / PROTOCOL),
            "amendment_sha256": {rel: _sha(root / rel) for rel in amendment_files(root)},
            "code_manifest": {rel: _sha(root / rel) for rel in CODE_MANIFEST},
            "specification_id": spec["specification_id"], "state_splice": spec["state_splice"]}


def unlock_problem(root: Path = ROOT) -> str | None:
    """None if the scoring unlock is valid, else why not (cli/e188-unlock.ts gives the same answer)."""
    f = root / UNLOCK
    if not f.exists():
        return f"{UNLOCK} does not exist"
    try:
        rec = json.loads(f.read_text())
    except ValueError:
        return f"{UNLOCK} is not JSON"
    if not isinstance(rec, dict):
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
    am = rec.get("amendment_sha256")
    if not isinstance(am, dict):
        return "unlock has no amendment_sha256 record"
    present = amendment_files(root)
    for rel in present:
        if rel not in am:
            return f"unlock amendment_sha256 does not name {rel}"
        if am[rel] != _sha(root / rel):
            return f"unlock amendment_sha256 for {rel} is not the file's SHA-256"
    for rel in sorted(am):
        if rel not in present:
            return f"unlock amendment_sha256 names {rel}, which is not an amendment file here"
    cm = rec.get("code_manifest")
    if not isinstance(cm, dict):
        return "unlock has no code_manifest record"
    for rel in CODE_MANIFEST:
        if rel not in cm:
            return f"unlock code_manifest does not name {rel}"
    for rel in [*CODE_MANIFEST, *sorted(k for k in cm if k not in CODE_MANIFEST)]:
        p = root / rel
        if not p.is_file() or cm[rel] != _sha(p):
            return f"unlock code_manifest for {rel} is not the file's SHA-256"
    try:
        spec = adopted_specification(root)
    except ValueError as e:
        return f"adopted specification unreadable: {e}"
    if rec.get("specification_id") != spec["specification_id"]:
        return f"unlock specification_id is not the adopted specification ({spec['specification_id']})"
    if rec.get("state_splice") != spec["state_splice"]:
        return f"unlock state_splice is not the adopted state series rule ({spec['state_splice']})"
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


def main(argv: list[str]) -> int:
    if argv[1:] == ["fields"]:
        print(json.dumps(expected_fields(), indent=1))
        return 0
    if argv[1:] == ["check"]:
        why = unlock_problem()
        print("valid" if why is None else f"locked: {why}")
        return 0 if why is None else 1
    print("usage: python -m pipeline.e188_unlock fields | check", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
