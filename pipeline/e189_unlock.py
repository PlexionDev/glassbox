"""E-189 refusing reader (docs/E189-REGISTRATION.md section 8; D-337): the one gate in front of every 2026 permit value.

What:   No E-189 code fetches, opens or parses a 2026 Building Permits Survey file unless
        validation/accuracy/e189_scoring_unlock.json exists and is valid now (unlock_problem() is None). Valid means:
          experiment "E-189"; decision "D-nnn"; mode "score" (the real run) or "dry_run" (the dummy dataset only; the real
          scorer refuses a dry-run unlock and the dry run refuses a real one);
          registration_sha256 = SHA-256 of validation/registrations/e189_registration.json now; protocol_sha256 = SHA-256 of
            validation/protocol_v2.json now and the registration's protocol_sha256;
          code_manifest {path: SHA-256} naming at least every file of CODE_MANIFEST, each equal to the file now;
          arms {arm: {"forecast": path, "sha256": ...}} for exactly the registration's arms, each the registered forecast
            path, each file's SHA-256 now, and each frozen by a row of validation/forecast_ledger.jsonl with that SHA-256
            (pipeline/e189_forecasts.py ledger_row);
          shares_sha256 = SHA-256 of validation/accuracy/e189/shares.json now;
          component_audit_sha256 = SHA-256 of validation/accuracy/e189/component_audit.json now, and that audit lists
            every registered component with a per-phase development reading and no reading still pending (guard G-E);
          dry_run {"record": validation/accuracy/e189/dry_run.json, "sha256", "commit"}: the record of a dry run of the full
            scoring path that passed, naming the commit it ran on, with every CODE_MANIFEST file unchanged since that run
            (guard G-F); not needed in mode "dry_run";
          reviewed_commit, a 40-hex commit of this repository and an ancestor of HEAD, whose review record
            validation/reviews/<reviewed_commit>.json exists and names that commit (guard G-G); every file changed between
            reviewed_commit and HEAD is the unlock, the start marker or a review record (so the code scored is the code
            reviewed);
          the tracked tree is clean. The scorer (pipeline/e189_score.py) also refuses while the result or a start marker
          exists or the marker is in the git history (scored once).
        Every reader calls refuse() when it runs, so a file edited after the unlock refuses the run.
Why:    E-189 is a fresh check on 2026 county permits; it is scored once, by the code that was reviewed, against the
        forecasts frozen before any 2026 value was read. The E-188 lessons (D-333, D-335) are built in: the scoring path is
        dry-run end to end first, and the code scored must be a reviewed commit.
Usage:  uv run --frozen python -m pipeline.e189_unlock fields    # what a valid unlock must hold for this checkout
        uv run --frozen python -m pipeline.e189_unlock check
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UNLOCK = "validation/accuracy/e189_scoring_unlock.json"
STARTED = "validation/accuracy/e189_scoring_started.json"
RESULT = "validation/accuracy/e189_result.json"
REGISTRATION = "validation/registrations/e189_registration.json"
PROTOCOL = "validation/protocol_v2.json"
SHARES = "validation/accuracy/e189/shares.json"
AUDIT = "validation/accuracy/e189/component_audit.json"
DRY_RUN = "validation/accuracy/e189/dry_run.json"
REVIEWS = "validation/reviews"
# The files that read, compute or record the score. Sealed, locked and reserve files are never named or hashed: they are
# read only through pipeline/sealed.py's guard.
CODE_MANIFEST = ("pipeline/e189_score.py", "pipeline/e189_unlock.py", "pipeline/e189_shares.py", "pipeline/e189_forecasts.py",
                 "pipeline/g1_data.py", "pipeline/sealed.py", "pipeline/no_inspection.py", "pipeline/http.py",
                 "pipeline/source_access.py", "pipeline/forecast_ledger.py", "cli/run.ts")
MODES = ("score", "dry_run")


class OutcomeRefused(PermissionError):
    """A 2026 permit value was requested before a valid E-189 scoring unlock."""


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def registration(root: Path = ROOT) -> dict:
    return json.loads((root / REGISTRATION).read_text())


def audit_problem(root: Path = ROOT) -> str | None:
    """None if the component audit lists every registered component with a finished per-phase reading (guard G-E)."""
    p = root / AUDIT
    if not p.is_file():
        return f"{AUDIT} does not exist"
    a = json.loads(p.read_text())
    want = [c["id"] for c in registration(root)["arms_spec"]["d336"]["components"]]
    have = {c.get("id"): c for c in a.get("components", []) if isinstance(c, dict)}
    for cid in want:
        c = have.get(cid)
        if c is None:
            return f"{AUDIT} does not list component {cid}"
        if c.get("relevant") is False:
            if not str(c.get("why_not_relevant", "")).strip():
                return f"{AUDIT}: component {cid} is marked not relevant without a reason"
            continue
        ph = c.get("development_by_phase")
        if not isinstance(ph, dict) or set(ph) != {"expansion", "bust", "turn"}:
            return f"{AUDIT}: component {cid} has no development reading for each phase (expansion, bust, turn)"
        for k, v in ph.items():
            if not isinstance(v, dict) or "pending" in json.dumps(v).lower():
                return f"{AUDIT}: component {cid}, phase {k}: reading pending"
    return None


def review_problem(root: Path, commit: str) -> str | None:
    """None if validation/reviews/<commit>.json exists and names that commit (guard G-G)."""
    f = root / REVIEWS / f"{commit}.json"
    if not f.is_file():
        return f"no review record {REVIEWS}/{commit}.json (score only a reviewed commit)"
    try:
        rec = json.loads(f.read_text())
    except ValueError:
        return f"{REVIEWS}/{commit}.json is not JSON"
    if not isinstance(rec, dict) or rec.get("commit") != commit:
        return f"{REVIEWS}/{commit}.json does not name commit {commit}"
    return None


def expected_fields(root: Path = ROOT, mode: str = "score") -> dict:
    """What a valid unlock must bind for this checkout now (decision and reviewed_commit are added at the scoring commit)."""
    from pipeline import e189_forecasts as F
    reg = registration(root)
    out = {"experiment": "E-189", "mode": mode, "registration_sha256": sha(root / REGISTRATION), "protocol_sha256": sha(root / PROTOCOL),
           "code_manifest": {rel: sha(root / rel) for rel in CODE_MANIFEST},
           "arms": {a: {"forecast": F.forecast_path(a), "sha256": sha(root / F.forecast_path(a)) if (root / F.forecast_path(a)).is_file() else None}
                    for a in reg["arms"]},
           "shares_sha256": sha(root / SHARES), "component_audit_sha256": sha(root / AUDIT) if (root / AUDIT).is_file() else None}
    if mode == "score" and (root / DRY_RUN).is_file():
        d = json.loads((root / DRY_RUN).read_text())
        out["dry_run"] = {"record": DRY_RUN, "sha256": sha(root / DRY_RUN), "commit": d.get("commit")}
    return out


def unlock_problem(root: Path = ROOT, mode: str = "score") -> str | None:
    """None if the scoring unlock is valid for `mode`, else why not."""
    from pipeline import e189_forecasts as F
    f = root / UNLOCK
    if not f.exists():
        return f"{UNLOCK} does not exist"
    try:
        rec = json.loads(f.read_text())
    except ValueError:
        return f"{UNLOCK} is not JSON"
    if not isinstance(rec, dict) or rec.get("experiment") != "E-189":
        return "unlock does not name experiment E-189"
    if rec.get("mode") != mode:
        return f"unlock mode is {rec.get('mode')!r}, this run is {mode!r} (a dry-run unlock never scores, a scoring unlock never dry-runs)"
    if not re.fullmatch(r"D-\d{3}", str(rec.get("decision", ""))):
        return "unlock has no decision record (D-nnn)"
    reg = registration(root)
    if rec.get("registration_sha256") != sha(root / REGISTRATION):
        return "unlock registration_sha256 is not the registration file's SHA-256"
    if rec.get("protocol_sha256") != sha(root / PROTOCOL) or rec.get("protocol_sha256") != reg.get("protocol_sha256"):
        return "unlock protocol_sha256 does not match the protocol file and the registration"
    cm = rec.get("code_manifest")
    if not isinstance(cm, dict):
        return "unlock has no code_manifest"
    for rel in [*CODE_MANIFEST, *sorted(k for k in cm if k not in CODE_MANIFEST)]:
        p = root / rel
        if rel not in cm:
            return f"unlock code_manifest does not name {rel}"
        if not p.is_file() or cm[rel] != sha(p):
            return f"unlock code_manifest for {rel} is not the file's SHA-256"
    arms = rec.get("arms")
    if not isinstance(arms, dict) or sorted(arms) != sorted(reg["arms"]):
        return f"unlock arms must be exactly the registered arms {sorted(reg['arms'])}"
    for a, spec in arms.items():
        rel = F.forecast_path(a)
        if not isinstance(spec, dict) or spec.get("forecast") != rel:
            return f"unlock arm {a}: forecast must be {rel}"
        if not (root / rel).is_file() or spec.get("sha256") != sha(root / rel):
            return f"unlock arm {a}: {rel} is missing or its SHA-256 differs"
        if F.ledger_row(a, root) is None:
            return f"unlock arm {a}: {rel} is not frozen in validation/forecast_ledger.jsonl with this SHA-256"
    if rec.get("shares_sha256") != sha(root / SHARES):
        return "unlock shares_sha256 is not the share table's SHA-256"
    if (why := audit_problem(root)) is not None:
        return why
    if rec.get("component_audit_sha256") != sha(root / AUDIT):
        return "unlock component_audit_sha256 is not the audit's SHA-256"
    if mode == "score":
        dr = rec.get("dry_run")
        if not isinstance(dr, dict) or dr.get("record") != DRY_RUN or not (root / DRY_RUN).is_file() or dr.get("sha256") != sha(root / DRY_RUN):
            return f"unlock dry_run must name {DRY_RUN} with its SHA-256 (guard G-F)"
        d = json.loads((root / DRY_RUN).read_text())
        if d.get("result") != "pass" or not re.fullmatch(r"[0-9a-f]{40}", str(d.get("commit", ""))) or dr.get("commit") != d.get("commit"):
            return "the dry-run record is not a pass naming the 40-hex commit it ran on (guard G-F)"
        stale = [rel for rel in CODE_MANIFEST if (d.get("code_manifest") or {}).get(rel) != sha(root / rel)]
        if stale:
            return f"the dry run ran on other code ({stale[0]} changed since); dry-run again (guard G-F)"
    rc = str(rec.get("reviewed_commit", ""))
    if not re.fullmatch(r"[0-9a-f]{40}", rc):
        return "unlock reviewed_commit is not a 40-hex commit"
    if _git(root, "cat-file", "-e", f"{rc}^{{commit}}").returncode or _git(root, "merge-base", "--is-ancestor", rc, "HEAD").returncode:
        return "unlock reviewed_commit is not a commit in this repository's history of HEAD"
    if (why := review_problem(root, rc)) is not None:
        return why
    changed = [x for x in _git(root, "diff", "--name-only", rc, "HEAD").stdout.split() if x]
    allowed = re.compile(rf"^({re.escape(UNLOCK)}|{re.escape(STARTED)}|{re.escape(REVIEWS)}/[0-9a-f]{{40}}\.json)$")
    if bad := [x for x in changed if not allowed.match(x)]:
        return f"files changed since the reviewed commit besides the unlock, marker and review records: {bad[:5]}"
    if _git(root, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        return "the git tree is not clean (tracked files modified)"
    return None


def refuse(what: str, root: Path = ROOT, mode: str = "score") -> None:
    """Raise OutcomeRefused unless the unlock is valid for this mode."""
    why = unlock_problem(root, mode)
    if why:
        raise OutcomeRefused(f"{what}: 2026 permit values are read only after a valid E-189 scoring unlock; refused ({why})")


def main(argv: list[str]) -> int:
    if argv[1:2] == ["fields"]:
        print(json.dumps(expected_fields(mode=argv[2] if len(argv) > 2 else "score"), indent=1))
        return 0
    if argv[1:2] == ["check"]:
        why = unlock_problem(mode=argv[2] if len(argv) > 2 else "score")
        print("valid" if why is None else f"locked: {why}")
        return 0 if why is None else 1
    print("usage: python -m pipeline.e189_unlock fields [score|dry_run] | check [score|dry_run]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
