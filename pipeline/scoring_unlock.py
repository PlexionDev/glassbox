"""Shared scoring unlock for every scorer from E-189 on (D-338; docs/TEST-GUARDS.md, guards G-F and G-G).

What:   A scorer calls require_scoring_unlock() before it reads a single held-out row. It refuses (ScoringRefused,
        a PermissionError) unless every one of these holds, and reports every reason that fails, not only the first:
          1. the unlock file exists and is a JSON object with
               experiment          "E-nnn", the experiment the scorer was told it scores;
               decision            "D-nnn", the decision record that allows the score;
               scoring_commit      the 40-hex commit to be scored, present in this repository;
               dry_run_commit      the 40-hex commit of the dry run (G-F);
               registration        the repository path of the registration;
               registration_sha256 the registration file's SHA-256 now;
          2. the registration passes the G-A to G-G lint (tools/prereg_lint.py, the R20 check) and is not a draft;
          3. G-G: validation/reviews/<scoring_commit>.json exists with commit (that commit), reviewer, date
             (YYYY-MM-DD), findings (a list) and verdict "cleared for scoring";
          4. G-F: dry_run_commit equals the registration's guards.G-F.dry_run_commit and is a commit in this repository;
          5. the current branch tracks phase3/cross-validation (on any remote); or, when the registration names its
             scoring branches (scoring.branches, freeze-5 scorers, D-419), the local branch and its upstream are one of
             those pairs and neither is main or phase3/cross-validation;
          6. the tree is clean: no modified, staged or untracked file (git-ignored outputs excepted);
          7. HEAD is scoring_commit, or descends from it through commits that touch only the review record, the unlock
             and the paths the scorer passes in allowed_after (its start marker, say), and rows appended at the end of
             docs/AI-USE-LOG.md (R11; amendment 2 of E-189, D-344; refused if the log is in the code manifest). Any
             other change after the
             reviewed commit is unreviewed code, and refuses.
        Nothing here writes a file, commits or pushes; the scorer owns those steps and its dry run proves them.
Why:    An internal review (2026-11-07): E-188's scoring path was never run end to end before the real score (two
        aborted starts, one at gitleaks and one at a push from a branch tracking main), and the scored commit carried
        a change no one had reviewed.
Interface (E-189 and later):
        from pipeline.scoring_unlock import require_scoring_unlock, ScoringRefused
        info = require_scoring_unlock("validation/accuracy/e189_scoring_unlock.json", experiment="E-189",
                                      allowed_after=("validation/accuracy/e189_scoring_started.json",))
        info -> {"experiment", "decision", "scoring_commit", "dry_run_commit", "registration", "registration_sha256",
                 "review_record", "head"}
        CLI:   uv run --frozen python -m pipeline.scoring_unlock check UNLOCK --experiment E-189 [--allow PATH ...]
               uv run --frozen python -m pipeline.scoring_unlock review-fields COMMIT   (the review record's shape)
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REVIEW_DIR = "validation/reviews"
TRACKED_BRANCH = "phase3/cross-validation"
CLEARED = "cleared for scoring"
_SHA40 = re.compile(r"[0-9a-f]{40}")


# D-419: branches a freeze-5 scorer may never score on or push to: main and the freeze-3.x integration branch keep the
# freeze-3.3 model code (D-377), so a scoring commit on either would carry freeze-5 code onto them.
PROTECTED_BRANCHES = ("main", TRACKED_BRANCH)


def branch_problems(local: str, upstream: str, named: object) -> list[str]:
    """A freeze-5 scorer's branch rule (D-419): the local branch and its upstream must be one of the registration's
    scoring.branches pairs ({"local": "f5/spokane", "upstream": "origin/f5/spokane"}, ...), and neither the local
    branch nor the branch it pushes to may be main or phase3/cross-validation (refused outright)."""
    out = []
    target = upstream.split("/", 1)[1] if "/" in upstream else upstream
    for b, what in ((local, "the local branch"), (target, "the push target")):
        if b in PROTECTED_BRANCHES:
            out.append(f"{what} is {b!r}: a freeze-5 scorer never scores on or pushes to main or {TRACKED_BRANCH} (D-377, D-419)")
    pairs = [(x.get("local"), x.get("upstream")) for x in named if isinstance(x, dict)] if isinstance(named, list) else []
    if not pairs:
        out.append("the registration's scoring.branches lists no local and upstream pair")
    elif (local, upstream) not in pairs:
        out.append(f"the branch {local or 'none'!r} tracking {upstream or 'nothing'!r} is not one of the registration's scoring branches {pairs}")
    return out


class ScoringRefused(PermissionError):
    """The scoring unlock is not valid; nothing may be scored."""


def _lint():
    spec = importlib.util.spec_from_file_location("prereg_lint", ROOT / "tools/prereg_lint.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def _commit(root: Path, sha: str) -> bool:
    return _git(root, "cat-file", "-e", f"{sha}^{{commit}}").returncode == 0


def review_path(commit: str) -> str:
    return f"{REVIEW_DIR}/{commit}.json"


def review_problems(root: Path, commit: str) -> list[str]:
    """G-G: problems with the review record of one commit (empty: cleared)."""
    rel = review_path(commit)
    p = root / rel
    if not p.is_file():
        return [f"no review record at {rel} (G-G: the coordinator writes it after an independent review)"]
    try:
        rec = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return [f"{rel} is not JSON"]
    if not isinstance(rec, dict):
        return [f"{rel} is not a JSON object"]
    out = []
    if rec.get("commit") != commit:
        out.append(f"{rel}: commit field is not {commit}")
    if not (isinstance(rec.get("reviewer"), str) and rec["reviewer"].strip()):
        out.append(f"{rel}: no reviewer")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(rec.get("date", ""))):
        out.append(f"{rel}: date must be YYYY-MM-DD")
    if not isinstance(rec.get("findings"), list):
        out.append(f"{rel}: findings must be a list (empty when there were none)")
    if rec.get("verdict") != CLEARED:
        out.append(f"{rel}: verdict is not {CLEARED!r}")
    return out


AI_LOG = "docs/AI-USE-LOG.md"  # Rules Gate R11: every AI co-authored commit changes it


def ai_log_append_problem(root: Path, base: str, code_manifest: tuple[str, ...] = ()) -> str | None:
    """None if docs/AI-USE-LOG.md at HEAD only adds lines at the end of the file as it was at `base` (no existing line
    changed or removed) and the log is not in the experiment's code manifest; else the reason (E-189 amendment 2, D-344).
    An honest review and unlock commit is AI co-authored, so R11 makes it append a row."""
    if AI_LOG in code_manifest:
        return f"{AI_LOG} is in the code manifest, so no change to it is allowed after the reviewed commit"
    old = _git(root, "show", f"{base}:{AI_LOG}")
    new = _git(root, "show", f"HEAD:{AI_LOG}")
    if old.returncode or new.returncode:
        return f"{AI_LOG} is missing at the reviewed commit or at HEAD"
    a, b = old.stdout, new.stdout
    if a and not a.endswith("\n"):
        a += "\n"  # a last line without a newline may gain one; nothing else
    if not b.startswith(a) or b == a:
        return f"{AI_LOG} changed after the reviewed commit other than by rows appended at the end"
    if any(not ln.startswith("| ") for ln in b[len(a):].splitlines() if ln.strip()):
        return f"{AI_LOG}: an appended line after the reviewed commit is not a table row"
    return None


def unlock_problems(unlock: str, *, experiment: str, allowed_after: tuple[str, ...] = (),
                    root: Path = ROOT, code_manifest: tuple[str, ...] = ()) -> list[str]:
    """Every reason the unlock is not valid for this checkout (empty list: valid)."""
    f = root / unlock
    if not f.is_file():
        return [f"{unlock} does not exist"]
    try:
        rec = json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return [f"{unlock} is not JSON"]
    if not isinstance(rec, dict):
        return [f"{unlock} is not a JSON object"]
    out: list[str] = []
    if rec.get("experiment") != experiment:
        out.append(f"unlock names experiment {rec.get('experiment')!r}, not {experiment!r}")
    if not re.fullmatch(r"D-\d{3}", str(rec.get("decision", ""))):
        out.append("unlock has no decision record (D-nnn)")
    sha = str(rec.get("scoring_commit", ""))
    sha_ok = bool(_SHA40.fullmatch(sha)) and _commit(root, sha)
    if not sha_ok:
        out.append("unlock scoring_commit is not a 40-hex commit in this repository")
    # the registration and its guards (R20 lint; a draft is never scored)
    reg_rel = str(rec.get("registration", ""))
    reg = None
    if not reg_rel or not (root / reg_rel).is_file():
        out.append(f"unlock registration {reg_rel!r} is not a file here")
    else:
        raw = (root / reg_rel).read_bytes()
        if rec.get("registration_sha256") != hashlib.sha256(raw).hexdigest():
            out.append("unlock registration_sha256 is not the registration file's SHA-256")
        try:
            reg = json.loads(raw.decode("utf-8"))
        except ValueError:
            out.append(f"{reg_rel} is not JSON")
        if isinstance(reg, dict):
            lint = _lint()
            if lint.scope(reg_rel, reg) == "draft":
                out.append(f"{reg_rel} is a draft; a draft is never scored")
            out += [f"{reg_rel}: {p}" for p in lint.lint_record(reg, lambda s: _commit(root, s))]
            if reg.get("experiment") != experiment:
                out.append(f"{reg_rel} registers {reg.get('experiment')!r}, not {experiment!r}")
    # G-G: the reviewed commit
    if sha_ok:
        out += review_problems(root, sha)
    # G-F: the dry run is recorded
    dry = str(rec.get("dry_run_commit", ""))
    reg_dry = ((reg or {}).get("guards") or {}).get("G-F", {}) if isinstance(reg, dict) else {}
    reg_dry = reg_dry.get("dry_run_commit") if isinstance(reg_dry, dict) else None
    if not (_SHA40.fullmatch(dry) and _commit(root, dry)):
        out.append("unlock dry_run_commit is not a 40-hex commit in this repository (G-F)")
    elif dry != reg_dry:
        out.append("unlock dry_run_commit is not the registration's G-F dry_run_commit")
    # branch tracking: freeze-3.x scorers track phase3/cross-validation; a registration naming its own scoring
    # branches (scoring.branches, freeze-5 scorers, D-419) is checked against those instead (branch_problems)
    up = _git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    upstream = up.stdout.strip() if up.returncode == 0 else ""
    named = ((reg or {}).get("scoring") or {}).get("branches") if isinstance(reg, dict) else None
    if named is not None:
        local = _git(root, "symbolic-ref", "--short", "HEAD").stdout.strip()
        out += branch_problems(local, upstream, named)
    elif not upstream.endswith("/" + TRACKED_BRANCH):
        out.append(f"the branch tracks {upstream or 'nothing'!r}, not {TRACKED_BRANCH}")
    # clean tree
    if _git(root, "status", "--porcelain").stdout.strip():
        out.append("the tree is not clean (modified, staged or untracked files)")
    # HEAD is the reviewed commit, or only the review record, the unlock and the allowed paths changed since
    head = _git(root, "rev-parse", "HEAD").stdout.strip()
    if sha_ok and head != sha:
        if _git(root, "merge-base", "--is-ancestor", sha, "HEAD").returncode != 0:
            out.append("scoring_commit is not HEAD nor an ancestor of HEAD")
        else:
            allowed = {review_path(sha), unlock, *allowed_after}
            changed = [p for p in _git(root, "diff", "--name-only", sha, "HEAD").stdout.split("\n") if p]
            other = [p for p in changed if p not in allowed]
            if AI_LOG in other:  # appended rows only (R11), never a code-manifest file (amendment 2, D-344)
                why = ai_log_append_problem(root, sha, tuple(code_manifest))
                if why:
                    out.append(why)
                other = [p for p in other if p != AI_LOG]
            if other:
                out.append(f"files changed after the reviewed commit (unreviewed): {other[:5]}")
    return out


def require_scoring_unlock(unlock: str, *, experiment: str, allowed_after: tuple[str, ...] = (),
                           root: Path = ROOT, code_manifest: tuple[str, ...] = ()) -> dict:
    """Raise ScoringRefused unless the unlock is valid; else return what it binds (the scorer records it)."""
    probs = unlock_problems(unlock, experiment=experiment, allowed_after=tuple(allowed_after), root=root,
                            code_manifest=tuple(code_manifest))
    if probs:
        raise ScoringRefused(f"{experiment} scoring refused:\n  " + "\n  ".join(probs))
    rec = json.loads((root / unlock).read_text(encoding="utf-8"))
    keep = ("experiment", "decision", "scoring_commit", "dry_run_commit", "registration", "registration_sha256")
    return {k: rec[k] for k in keep} | {"review_record": review_path(rec["scoring_commit"]),
                                        "head": _git(root, "rev-parse", "HEAD").stdout.strip()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pipeline.scoring_unlock", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="is the unlock valid for this checkout?")
    c.add_argument("unlock")
    c.add_argument("--experiment", required=True)
    c.add_argument("--allow", action="append", default=[], help="a path the scorer may add after the reviewed commit")
    r = sub.add_parser("review-fields", help="print the shape of a review record for a commit (writes nothing)")
    r.add_argument("commit")
    a = ap.parse_args(argv)
    if a.cmd == "review-fields":
        print(json.dumps({"path": review_path(a.commit), "record": {"commit": a.commit, "reviewer": "<name>",
                          "date": "YYYY-MM-DD", "findings": [], "verdict": CLEARED}}, indent=1))
        return 0
    probs = unlock_problems(a.unlock, experiment=a.experiment, allowed_after=tuple(a.allow))
    print("valid" if not probs else "refused:\n  " + "\n  ".join(probs))
    return 0 if not probs else 1


if __name__ == "__main__":
    raise SystemExit(main())
