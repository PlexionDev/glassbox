"""Registration lint for the test guards G-A to G-G (D-338; docs/TEST-GUARDS.md). Rules Gate check R20.

What:   Every registration from E-189 on must carry a "guards" block that covers G-A to G-G with the fields below.
        Registrations present at D-338 are grandfathered (tools/rules/config.yaml, prereg_lint), as are those of an
        earlier experiment or registered before D-338's date. Drafts are reported, not linted; the scoring unlock
        (pipeline/scoring_unlock.py) lints the registration it names and refuses a draft, so a draft is never scored.

          "guards": {
            "G-A": {"per_phase": {"metrics": [...], "unit": "origin" | "period", "units": [...],
                                  "phases": {"<phase>": [<unit>, ...], ...},
                                  "margins": <number> | {"<metric>": <number>, ...}}},
            "G-B": {"arms": [{"id": "<arm>", "changes": ["<change>", ...]}, ...],
                    "change_gates": {"<change>": "<its own gate>"}   (optional: a change with no single-change arm)},
            "G-C": {"primary_arm": "<arm>", "fallback_arm": "<arm>"},
            "G-D": {"coefficients": [{"name", "source": "estimated_capped", "cap", "horizons", "tested_horizons"}
                                     | {"name", "source": "reasoned_with_sensitivity", "value", "reason",
                                        "sensitivity", "horizons", "tested_horizons"}],
                    "none_reason": "<why no coefficient>"   (only when the list is empty)},
            "G-E": {"component_audit": [{"component", "phase", "readings": {"<metric>": <number>, ...}}, ...]},
            "G-F": {"dry_run_commit": "<40-hex commit in this repository>", "dataset": "<the dummy data>",
                    "steps": ["commit", "push", "gitleaks", "branch_tracking", "unlock"]},
            "G-G": {"review_record": "validation/reviews/<commit>.json", "required": true}
          }

        Cross-checks: every unit sits in exactly one phase (G-A); every change has its own arm or its own gate (G-B);
        the fallback is a declared arm other than the primary (G-C); a coefficient is applied only at horizons where it
        was estimated or tested (G-D); every change of G-B has an audit row for every phase of G-A, with a reading for
        every gating metric (G-E).
Why:    An internal review (2026-11-07) of E-188 found one bundled, hand-fixed and extrapolated change sank four good
        ones, a warning visible at one development origin was pooled away, passing components were never audited, the
        scoring path was never dry-run and the scored commit had no last review.

Usage:  uv run --frozen python tools/prereg_lint.py [PATH ...]     (no PATH: every registration in the repository)
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
from fnmatch import fnmatch
from pathlib import Path
from typing import Callable

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = yaml.safe_load((ROOT / "tools/rules/config.yaml").read_text())["prereg_lint"]
GUARDS = ("G-A", "G-B", "G-C", "G-D", "G-E", "G-F", "G-G")
COEF_SOURCES = ("estimated_capped", "reasoned_with_sensitivity")
DRY_RUN_STEPS = ("commit", "push", "gitleaks", "branch_tracking", "unlock")
REVIEW_TEMPLATE = CONFIG["review_dir"].rstrip("/") + "/<commit>.json"
SHA40 = re.compile(r"[0-9a-f]{40}")
_EXP = re.compile(r"\bE-(\d+)\b")


def is_registration(path: str) -> bool:
    """True when a repository path is a registration file R20 looks at (never a protected file)."""
    low = path.lower()
    if not low.endswith(".json") or any(fnmatch(low, p) for p in CONFIG["registration_exclude"]):
        return False
    return any(fnmatch(path, g) for g in CONFIG["registration_globs"])


def experiment_number(rec: dict) -> int | None:
    m = _EXP.search(str(rec.get("experiment", "")))
    return int(m.group(1)) if m else None


def scope(path: str, rec: object) -> str:
    """"lint", "grandfathered" or "draft"."""
    if path in set(CONFIG["grandfathered"]):
        return "grandfathered"
    if not isinstance(rec, dict):
        return "lint"
    n = experiment_number(rec)
    if n is not None and n < int(CONFIG["first_experiment"]):
        return "grandfathered"
    reg = str(rec.get("registered", ""))[:10]
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", reg) and reg < CONFIG["effective_date"]:
        return "grandfathered"
    if str(rec.get("status", "")).upper().startswith("DRAFT") or "draft" in Path(path).name.lower():
        return "draft"
    return "lint"


def git_commit_exists(root: Path = ROOT) -> Callable[[str], bool]:
    def exists(sha: str) -> bool:
        return subprocess.run(["git", "-C", str(root), "cat-file", "-e", f"{sha}^{{commit}}"],
                              capture_output=True).returncode == 0
    return exists


def _num(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _strs(x: object) -> bool:
    return isinstance(x, list) and bool(x) and all(isinstance(s, str) and s.strip() for s in x)


def _text(x: object) -> bool:
    return isinstance(x, str) and bool(x.strip())


def _ga(g: dict, out: list[str]) -> None:
    spec = g.get("per_phase")
    if not isinstance(spec, dict):
        out.append("G-A: no per_phase spec")
        return
    if not _strs(spec.get("metrics")):
        out.append("G-A: per_phase.metrics must list every gating metric")
    if spec.get("unit") not in ("origin", "period"):
        out.append("G-A: per_phase.unit must be 'origin' or 'period'")
    units, phases = spec.get("units"), spec.get("phases")
    if not isinstance(units, list) or not units:
        out.append("G-A: per_phase.units must list every origin or period")
        units = []
    if not isinstance(phases, dict) or not phases or not all(isinstance(v, list) and v for v in phases.values()):
        out.append("G-A: per_phase.phases must map each cycle phase to its origins or periods")
    else:
        seen: dict = {}
        for ph, us in phases.items():
            for u in us:
                if u in seen:
                    out.append(f"G-A: {u!r} is in phases {seen[u]!r} and {ph!r}")
                seen[u] = ph
        missing = [u for u in units if u not in seen]
        extra = [u for u in seen if u not in units]
        if missing:
            out.append(f"G-A: units with no phase: {missing}")
        if extra:
            out.append(f"G-A: phases name units not in per_phase.units: {extra}")
    m = spec.get("margins")
    metrics = spec.get("metrics") if _strs(spec.get("metrics")) else []
    if isinstance(m, dict):
        for k in metrics:
            if not _num(m.get(k)):
                out.append(f"G-A: no numeric margin for metric {k!r}")
    elif not _num(m):
        out.append("G-A: per_phase.margins must be a number or a margin per metric")


def _gb(g: dict, out: list[str]) -> tuple[list[str], list[str]]:
    """(changes, arm ids)."""
    arms = g.get("arms")
    if not isinstance(arms, list) or not arms:
        out.append("G-B: no arms list")
        return [], []
    ids, changes, singles = [], [], set()
    for i, a in enumerate(arms):
        if not isinstance(a, dict) or not _text(a.get("id")) or not isinstance(a.get("changes"), list):
            out.append(f"G-B: arm {i} needs an id and a changes list")
            continue
        if a["id"] in ids:
            out.append(f"G-B: arm id {a['id']!r} repeated")
        ids.append(a["id"])
        for c in a["changes"]:
            if c not in changes:
                changes.append(c)
        if len(a["changes"]) == 1:
            singles.add(a["changes"][0])
    gates = g.get("change_gates") or {}
    if not isinstance(gates, dict):
        out.append("G-B: change_gates must map a change to its own gate")
        gates = {}
    for c in changes:
        if c not in singles and not _text(gates.get(c)):
            out.append(f"G-B: change {c!r} has neither its own arm nor its own gate (bundled)")
    return changes, ids


def _gc(g: dict, ids: list[str], out: list[str]) -> None:
    fb, pr = g.get("fallback_arm"), g.get("primary_arm")
    if not _text(fb):
        out.append("G-C: no fallback_arm")
    elif ids and fb not in ids:
        out.append(f"G-C: fallback_arm {fb!r} is not an arm of G-B")
    if not _text(pr):
        out.append("G-C: no primary_arm")
    elif ids and pr not in ids:
        out.append(f"G-C: primary_arm {pr!r} is not an arm of G-B")
    if _text(fb) and fb == pr:
        out.append("G-C: fallback_arm is the primary arm")


def _gd(g: dict, out: list[str]) -> None:
    coefs = g.get("coefficients")
    if not isinstance(coefs, list):
        out.append("G-D: no coefficients list")
        return
    if not coefs and not _text(g.get("none_reason")):
        out.append("G-D: empty coefficients list needs none_reason")
    for i, c in enumerate(coefs):
        name = c.get("name") if isinstance(c, dict) else None
        tag = f"G-D: coefficient {name or i!r}"
        if not isinstance(c, dict) or not _text(name):
            out.append(f"G-D: coefficient {i} has no name")
            continue
        src = c.get("source")
        if src not in COEF_SOURCES:
            out.append(f"{tag}: source must be one of {list(COEF_SOURCES)} (a hand-fixed strength is not allowed)")
        elif src == "estimated_capped" and not _num(c.get("cap")):
            out.append(f"{tag}: estimated_capped needs a numeric cap")
        elif src == "reasoned_with_sensitivity":
            if not _num(c.get("value")) or not _text(c.get("reason")):
                out.append(f"{tag}: reasoned_with_sensitivity needs a value and a reason")
            sens = c.get("sensitivity")
            if not sens or not isinstance(sens, (list, dict)):
                out.append(f"{tag}: reasoned_with_sensitivity needs a sensitivity reading")
        hz, tested = c.get("horizons"), c.get("tested_horizons")
        if not isinstance(hz, list) or not hz or not isinstance(tested, list) or not tested:
            out.append(f"{tag}: needs horizons (where applied) and tested_horizons (where estimated or tested)")
        else:
            untested = [h for h in hz if h not in tested]
            if untested:
                out.append(f"{tag}: applied at untested horizons {untested} (extrapolation)")


def _ge(g: dict, ga: dict, changes: list[str], out: list[str]) -> None:
    rows = g.get("component_audit")
    if not isinstance(rows, list) or not rows:
        out.append("G-E: no component_audit table")
        return
    spec = ga.get("per_phase") if isinstance(ga, dict) else None
    spec = spec if isinstance(spec, dict) else {}
    phases = list(spec.get("phases", {})) if isinstance(spec.get("phases"), dict) else []
    metrics = spec.get("metrics") if _strs(spec.get("metrics")) else []
    have: set[tuple] = set()
    for i, r in enumerate(rows):
        if not isinstance(r, dict) or not _text(r.get("component")) or not _text(r.get("phase")):
            out.append(f"G-E: audit row {i} needs component and phase")
            continue
        rd = r.get("readings")
        if not isinstance(rd, dict) or not rd:
            out.append(f"G-E: audit row {r['component']}/{r['phase']} has no readings")
            continue
        for k in metrics:
            if not _num(rd.get(k)):
                out.append(f"G-E: audit row {r['component']}/{r['phase']} has no development reading for {k!r}")
        have.add((r["component"], r["phase"]))
    for c in changes:
        for ph in phases:
            if (c, ph) not in have:
                out.append(f"G-E: component {c!r} has no audit row for phase {ph!r}")


def _gf(g: dict, out: list[str], commit_exists: Callable[[str], bool]) -> None:
    sha = str(g.get("dry_run_commit", ""))
    if not SHA40.fullmatch(sha):
        out.append("G-F: dry_run_commit must be a 40-hex commit")
    elif not commit_exists(sha):
        out.append(f"G-F: dry_run_commit {sha[:12]} is not a commit in this repository")
    if not _text(g.get("dataset")):
        out.append("G-F: dataset must name the dummy data the dry run used")
    steps = g.get("steps")
    miss = [s for s in DRY_RUN_STEPS if not isinstance(steps, list) or s not in steps]
    if miss:
        out.append(f"G-F: dry run steps missing {miss}")


def _gg(g: dict, out: list[str]) -> None:
    if g.get("review_record") != REVIEW_TEMPLATE:
        out.append(f"G-G: review_record must be {REVIEW_TEMPLATE!r}")
    if g.get("required") is not True:
        out.append("G-G: required must be true")


def lint_record(rec: object, commit_exists: Callable[[str], bool] | None = None) -> list[str]:
    """Problems with one registration's guards block (empty list: it passes)."""
    commit_exists = commit_exists or git_commit_exists()
    if not isinstance(rec, dict):
        return ["registration is not a JSON object"]
    guards = rec.get("guards")
    if not isinstance(guards, dict):
        return ["no guards block (G-A to G-G, D-338)"]
    out: list[str] = []
    blocks = {}
    for gid in GUARDS:
        b = guards.get(gid)
        if not isinstance(b, dict):
            out.append(f"{gid}: missing")
        blocks[gid] = b if isinstance(b, dict) else None
    if blocks["G-A"] is not None:
        _ga(blocks["G-A"], out)
    changes: list[str] = []
    ids: list[str] = []
    if blocks["G-B"] is not None:
        changes, ids = _gb(blocks["G-B"], out)
    if blocks["G-C"] is not None:
        _gc(blocks["G-C"], ids, out)
    if blocks["G-D"] is not None:
        _gd(blocks["G-D"], out)
    if blocks["G-E"] is not None:
        _ge(blocks["G-E"], blocks["G-A"] or {}, changes, out)
    if blocks["G-F"] is not None:
        _gf(blocks["G-F"], out, commit_exists)
    if blocks["G-G"] is not None:
        _gg(blocks["G-G"], out)
    return out


def lint_text(path: str, text: str, commit_exists: Callable[[str], bool] | None = None) -> tuple[str, list[str]]:
    """(scope, problems) for one registration file's text."""
    try:
        rec = json.loads(text)
    except ValueError as e:
        return "lint", [f"not JSON ({e})"]
    sc = scope(path, rec)
    return sc, (lint_record(rec, commit_exists) if sc == "lint" else [])


class SealedListMissing(RuntimeError):
    """The sealed-path list cannot be built from the guards' sources: the lint refuses rather than list files."""


def sealed_paths(root: Path = ROOT) -> tuple[str, ...]:
    """The sealed and locked paths as the guards already define them, read from their sources, never from the sealed
    files: the repo-root .ignore (pipeline/sealed.py SEALED_FILE and pipeline/crossval.py LOCK_FILE, kept in step by
    tests/python/test_ignore_sealed.py) and pipeline/spokane_score.py SEALED_PATHS (parsed from its source, no import).
    Fails closed (SealedListMissing) when either source is missing, yields nothing, or the list lacks the sealed
    county-years file that pipeline/sealed.py names (D-494)."""
    ign, src, guard = root / ".ignore", root / "pipeline/spokane_score.py", root / "pipeline/sealed.py"
    for f in (ign, src, guard):
        if not f.is_file():
            raise SealedListMissing(f"{f.relative_to(root)} is missing: the sealed-path list cannot be built; refusing")
    from_ignore = [ln.strip().lstrip("/").rstrip("/") for ln in ign.read_text().splitlines()
                   if ln.strip() and not ln.lstrip().startswith(("#", "!"))]
    from_source: list[str] = []
    for node in ast.parse(src.read_text()).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "SEALED_PATHS" for t in node.targets):
            from_source = [str(v).rstrip("/") for v in ast.literal_eval(node.value)]
    if not from_ignore or not from_source:
        raise SealedListMissing(".ignore or pipeline/spokane_score.py SEALED_PATHS yields no sealed path; refusing")
    m = re.search(r'^SEALED_FILE\s*=\s*ROOT\s*/\s*"([^"]+)"', guard.read_text(), re.M)
    out = tuple(dict.fromkeys(from_ignore + from_source))
    if not m or m.group(1) not in out:
        raise SealedListMissing("the sealed-path list lacks pipeline/sealed.py SEALED_FILE; refusing")
    return out


def is_sealed_path(path: str, sealed: tuple[str, ...]) -> bool:
    return any(path == s or path.startswith(s + "/") for s in sealed)


def repo_registrations(root: Path = ROOT) -> list[str]:
    """Every registration git lists, the sealed paths excluded by pathspec (git never lists them, nothing reads them).
    Run with no file argument, the lint therefore never opens a file under a sealed folder (D-493)."""
    sealed = sealed_paths(root)
    out = subprocess.run(["git", "-C", str(root), "ls-files", "--cached", "--others", "--exclude-standard", "--", ".",
                          *(f":(exclude){s}" for s in sealed)], capture_output=True, text=True, check=True).stdout.split("\n")
    return sorted(f for f in out if f and not is_sealed_path(f, sealed) and is_registration(f) and (root / f).is_file())


def refusal(path: str, sealed: tuple[str, ...], root: Path = ROOT) -> str | None:
    """Why an explicitly named file may not be linted, or None. Decided before the file is opened (D-496): a path under
    a sealed folder (also after '..' and './' are normalised and a symlink is resolved, and ignoring letter case, as the
    macOS file system does) or outside the repository is refused. Resolving a symlink reads only the link, never a file."""
    root_abs = os.path.abspath(root)
    named = os.path.normpath(os.path.join(root_abs, path))
    real, real_root = os.path.realpath(named), os.path.realpath(root_abs)
    low = tuple(s.lower() for s in sealed)
    for c, base in ((named, root_abs), (real, real_root)):
        rel = os.path.relpath(c, base)
        if rel == ".." or rel.startswith(".." + os.sep):
            return "outside the repository: refused, not opened"
        if is_sealed_path(Path(rel).as_posix().lower(), low):
            return "under a sealed folder: refused, not opened"
    return None


def main(argv: list[str]) -> int:
    explicit = argv[1:]
    paths = explicit or repo_registrations()
    sealed = sealed_paths() if explicit else ()
    failed = 0
    for p in paths:
        why = refusal(p, sealed) if explicit else None
        if why:
            print(f"{'REFUSED':<13} {p}\n              {why}")
            failed += 1
            continue
        sc, probs = lint_text(p, (ROOT / p).read_text(encoding="utf-8"))
        print(f"{'FAIL' if probs else sc.upper() if sc != 'lint' else 'PASS':<13} {p}")
        for x in probs:
            print(f"              {x}")
        failed += bool(probs)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
