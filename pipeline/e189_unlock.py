"""E-189 refusing reader (docs/E189-REGISTRATION.md section 8; D-337): the one gate in front of every 2026 permit value.

What:   No E-189 code fetches, opens or parses a 2026 Building Permits Survey file unless the unlock
        validation/accuracy/e189_scoring_unlock.json is valid now (unlock_problem() is None). Valid means both:
          the shared unlock (pipeline/scoring_unlock.py, D-338) accepts it: experiment "E-189", decision "D-nnn",
          scoring_commit (the reviewed commit, with validation/reviews/<scoring_commit>.json cleared for scoring, G-G),
          dry_run_commit (equal to the registration's guards.G-F.dry_run_commit), registration and registration_sha256;
          the registration passes the G-A to G-G lint and is not a draft; the branch tracks phase3/cross-validation;
          the tree is clean; nothing but the review record, the unlock and the start marker changed after the
          scoring commit;
          and the E-189 checks here: registration is validation/registrations/e189_registration.json; mode is "score"
          (the real run) or "dry_run" (the dummy dataset only; the real scorer refuses a dry-run unlock and the dry run
          refuses a real one); arms {arm: SHA-256} names exactly the registered arms, each forecast file has that
          SHA-256 and is frozen by a row of validation/forecast_ledger.jsonl; in mode "score", the dry-run record
          validation/accuracy/e189/dry_run.json passed on the registration's dry_run_commit and no CODE_MANIFEST file
          changed since (G-F).
        Every reader calls refuse() when it runs, so a file edited after the unlock refuses the run. The scorer
        (pipeline/e189_score.py) also refuses while the result or a start marker exists or the marker is in the git
        history (scored once).
Why:    E-189 is a fresh check on 2026 county permits; it is scored once, by the code that was reviewed, against the
        forecasts frozen before any 2026 value was read (the E-188 lessons, D-333, D-335, D-338).
Usage:  uv run --frozen python -m pipeline.e189_unlock fields [score|dry_run]   # the E-189 fields for this checkout
        uv run --frozen python -m pipeline.e189_unlock check [score|dry_run]
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from pipeline.scoring_unlock import ScoringRefused, unlock_problems  # the shared unlock (D-338)

ROOT = Path(__file__).resolve().parent.parent
UNLOCK = "validation/accuracy/e189_scoring_unlock.json"
STARTED = "validation/accuracy/e189_scoring_started.json"
RESULT = "validation/accuracy/e189_result.json"
REGISTRATION = "validation/registrations/e189_registration.json"
PROTOCOL = "validation/protocol_v2.json"
SHARES = "validation/accuracy/e189/shares.json"
DRY_RUN = "validation/accuracy/e189/dry_run.json"
REVIEWS = "validation/reviews"
# The files that read, compute or record the score. Sealed, locked and reserve files are never named or hashed: they are
# read only through pipeline/sealed.py's guard.
# Amendment 1 (item 3): every pipeline module in the import closure of pipeline/e189_score.py and this file (imports at
# any depth, including those inside functions), the settings files they read, and the files that build or check the
# frozen records. tests/python/test_e189.py fails if the closure gains a module or settings file not listed here.
CODE_MANIFEST = ("pipeline/__init__.py", "pipeline/e189_score.py", "pipeline/e189_unlock.py", "pipeline/e189_shares.py",
                 "pipeline/e189_forecasts.py", "pipeline/g1_data.py", "pipeline/sealed.py", "pipeline/no_inspection.py",
                 "pipeline/http.py", "pipeline/source_access.py", "pipeline/citation_access.py", "pipeline/bandwidth.py",
                 "pipeline/release_archive.py", "pipeline/forecast_ledger.py", "pipeline/scoring_unlock.py",
                 "pipeline/per_phase.py", "pipeline/bandwidth.yaml", "pipeline/sources.yaml", "pipeline/access_extra.yaml",
                 "tools/prereg_lint.py", "cli/run.ts")
MODES = ("score", "dry_run")


class OutcomeRefused(ScoringRefused):
    """A 2026 permit value was requested before a valid E-189 scoring unlock."""


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def registration(root: Path = ROOT) -> dict:
    return json.loads((root / REGISTRATION).read_text())


def expected_fields(root: Path = ROOT, mode: str = "score") -> dict:
    """The E-189 part of a valid unlock for this checkout now; decision and scoring_commit are added at the scoring commit."""
    from pipeline import e189_forecasts as F
    reg = registration(root)
    dry = ((reg.get("guards") or {}).get("G-F") or {}).get("dry_run_commit")
    return {"experiment": "E-189", "mode": mode, "registration": REGISTRATION, "registration_sha256": sha(root / REGISTRATION),
            "dry_run_commit": dry,
            "arms": {a: sha(root / F.forecast_path(a)) if (root / F.forecast_path(a)).is_file() else None for a in reg["arms"]}}


def unlock_problem(root: Path = ROOT, mode: str = "score") -> str | None:
    """None if the scoring unlock is valid for `mode`, else every reason it is not."""
    from pipeline import e189_forecasts as F
    out = unlock_problems(UNLOCK, experiment="E-189", allowed_after=(STARTED,), root=root, code_manifest=CODE_MANIFEST)
    f = root / UNLOCK
    if f.is_file():
        try:
            rec = json.loads(f.read_text())
        except ValueError:
            rec = None
        if isinstance(rec, dict):
            if rec.get("registration") != REGISTRATION:
                out.append(f"unlock registration must be {REGISTRATION}")
            if rec.get("mode") != mode:
                out.append(f"unlock mode is {rec.get('mode')!r}, this run is {mode!r} (a dry-run unlock never scores, a scoring unlock never dry-runs)")
            reg = registration(root)
            arms = rec.get("arms")
            if not isinstance(arms, dict) or sorted(arms) != sorted(reg["arms"]):
                out.append(f"unlock arms must be exactly the registered arms {sorted(reg['arms'])}")
            else:
                for a, want in arms.items():
                    rel = F.forecast_path(a)
                    if not (root / rel).is_file() or want != sha(root / rel):
                        out.append(f"unlock arm {a}: {rel} is missing or its SHA-256 differs")
                    elif F.ledger_row(a, root) is None:
                        out.append(f"unlock arm {a}: {rel} is not frozen in validation/forecast_ledger.jsonl with this SHA-256")
                    elif ((reg.get("arms_spec") or {}).get(a) or {}).get("sha256") != want:
                        out.append(f"unlock arm {a}: {rel} SHA-256 differs from the registration's arms_spec.{a}.sha256")
            if mode == "score":
                d = json.loads((root / DRY_RUN).read_text()) if (root / DRY_RUN).is_file() else {}
                if d.get("result") != "pass" or d.get("commit") != rec.get("dry_run_commit"):
                    out.append(f"{DRY_RUN} is not a passing dry run on the unlock's dry_run_commit (G-F)")
                stale = [rel for rel in CODE_MANIFEST if (d.get("code_manifest") or {}).get(rel) != sha(root / rel)]
                if d and stale:
                    out.append(f"the dry run ran on other code ({stale[0]} changed since); dry-run again (G-F)")
    return "; ".join(out) if out else None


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
