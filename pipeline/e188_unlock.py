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
            series rule in force;
          D-327 (final pre-score): code_manifest names every file of the import closure (code_files), data_manifest
            the SHA-256 of every input file (data_files; None for an absent optional file), c4_trough_guard is bound,
            merge_sha must be HEAD (or the parent of the start-marker commit, which may add only the unlock and the
            marker), and the tracked tree must be clean;
          D-327 (amendment 2): state_regime (the regime-conditioned state shock, "off" or "last3_vs_normal"), c5_gap
            (the gap C5's pull is applied to, "raw" or "state_demeaned") and no_worse_cap (the gate's point cap,
            "margin" of amendment 1 or "margin_plus_1645se" of amendment 2), each the value in force.
        Anything else stays locked. Every reader re-checks the unlock when it runs, so a file edited after the unlock
        was written refuses the run. The unlock file is written only at the scoring commit (registration section 6);
        `python -m pipeline.e188_unlock fields` prints what it must hold for this checkout, without writing it.
        The adopted specification: the registered rule until an amendment adopts another. An amendment adopts when it
        carries "status" beginning "ADOPTED", a decided "decision" (D-nnn, nothing after it) and
        "adopted_specification" (one of SPECIFICATIONS); "adopted_state_splice" (STATE_SPLICES),
        "adopted_state_regime" (STATE_REGIMES), "adopted_c5_gap" (C5_GAPS) and "adopted_no_worse_cap" (NO_WORSE_CAPS)
        likewise (SPEC_FIELDS). c5_gap "state_demeaned" is allowed only with c5_within.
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
# The files that compute the score (D-328). The unlock must name at least these and (D-327) every file of their import
# closure (code_files below); any further file it names must match too.
CODE_MANIFEST = ("model/src/e188.ts", "model/src/baseline.ts", "pipeline/e188_pools.py", "pipeline/e188_gate.py",
                 "pipeline/e188_score.py", "cli/baseline-backtest.ts", "pipeline/e188_unlock.py", "cli/e188-unlock.ts",
                 "pipeline/e137_longbt.py")
# D-327: the roots of the import closure. Python: the scorer and every module it runs; TypeScript: the back-test the
# scorer runs and its unlock reader. The closure follows first-party imports only (a file that exists in the repository).
PY_ROOTS = ("pipeline/e188_score.py", "pipeline/e188_pools.py", "pipeline/e188_gate.py", "pipeline/e188_unlock.py")
TS_ROOTS = ("cli/baseline-backtest.ts", "cli/e188-unlock.ts")
# D-327: the input data the score reads, besides the BPS raw files listed in validation/accuracy/e188_inputs.json. Sealed,
# locked and reserve files are never named or hashed (they are read only through pipeline/sealed.py's guard).
DATA_MANIFEST = ("data/processed/permits_county_annual.parquet", "data/processed/acs5_housing.parquet",
                 "data/processed/county_land_area.parquet", "data/asof/ca_adu_2017/permits_county_annual.parquet",
                 "validation/county_successors.json", "validation/accuracy/e188_inputs.json", "assumptions/baseline.yaml")
STARTED = "validation/accuracy/e188_scoring_started.json"  # the start marker (pipeline/e188_score.py)
_OLD_MARKER = re.compile(r"validation/accuracy/e188_scoring_started_[0-9a-f]{12}\.json")  # a marker set aside by a recovery
# Specification ID -> the pipeline/e188_pools.py build flags that select it. The registered rule and the two
# alternatives D-327 chooses between (A3 c5_half, A4 c5_within; docs/FREEZE-4-AMENDMENT-2-DIAGNOSIS.md).
SPECIFICATIONS = {"registered": [], "c5_half": ["--alt", "c5_half"], "c5_within": ["--alt", "c5_within"]}
# State series rule -> pools flags (docs/FREEZE-4-AMENDMENT-2-DIAGNOSIS.md section 9; off by default).
STATE_SPLICES = {"registered": [], "ratio_1993": ["--state-splice", "ratio_1993"]}
# D-327 (amendment 2): the regime-conditioned state shock (off by default) and the C5 gap form -> pools flags.
STATE_REGIMES = {"off": [], "last3_vs_normal": ["--state-regime", "last3_vs_normal"]}
C5_GAPS = {"raw": [], "state_demeaned": ["--c5-gap", "state_demeaned"]}
# D-327 (final pre-score change): C4's trough guard, k = 0 for a state at or below normal with negative momentum.
C4_TROUGH_GUARDS = {"off": [], "below_normal_negative_g": ["--c4-trough-guard", "below_normal_negative_g"]}
# D-327 (amendment 2): the no-worse point cap the gate applies. "margin" is amendment 1's rule (D > m); the gate reads
# the adopted one (pipeline/e188_gate.py) and the unlock binds it.
NO_WORSE_CAPS = {"margin": "D_k > m_k (amendment 1, D-325)", "margin_plus_1645se": "D_k > m_k + 1.645 SE_k (amendment 2, D-327)"}
# The specification elements, their amendment keys, allowed values and defaults (the registered rule).
SPEC_FIELDS = (("specification_id", "adopted_specification", SPECIFICATIONS, "registered"),
               ("state_splice", "adopted_state_splice", STATE_SPLICES, "registered"),
               ("state_regime", "adopted_state_regime", STATE_REGIMES, "off"),
               ("c5_gap", "adopted_c5_gap", C5_GAPS, "raw"),
               ("no_worse_cap", "adopted_no_worse_cap", NO_WORSE_CAPS, "margin"),
               ("c4_trough_guard", "adopted_c4_trough_guard", C4_TROUGH_GUARDS, "off"))


class ConfirmationRefused(PermissionError):
    """An E-188 confirmation origin was requested before a valid scoring unlock."""


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


_PY_FROM = re.compile(r"^[ \t]*from[ \t]+([\w.]+)[ \t]+import[ \t]+(\([^)]*\)|[^\n#]*)", re.M)
_PY_IMPORT = re.compile(r"^[ \t]*import[ \t]+([^\n#]+)", re.M)
_TS_IMPORT = re.compile(r"""(?:\bfrom|\bimport)\s*\(?\s*["'](\.{1,2}/[^"']+)["']""")


def _py_module_files(root: Path, mod: str) -> list[str]:
    """Repository files a Python module name stands for: the module file or package __init__, and each enclosing
    package's __init__.py."""
    parts = mod.split(".")
    out = []
    for i in range(1, len(parts)):
        init = "/".join(parts[:i]) + "/__init__.py"
        if (root / init).is_file():
            out.append(init)
    for cand in ("/".join(parts) + ".py", "/".join(parts) + "/__init__.py"):
        if (root / cand).is_file():
            out.append(cand)
            break
    return out


def code_files(root: Path = ROOT) -> list[str]:
    """D-327: CODE_MANIFEST plus the first-party import closure of PY_ROOTS and TS_ROOTS, sorted (cli/e188-unlock.ts
    e188CodeFiles gives the same list). Text rules, the same in both readers: Python `from A.B import c, d` (c and d too,
    where they are modules) and `import A.B`; TypeScript relative specifiers after `from` or `import`."""
    seen: set[str] = set()
    todo = [*PY_ROOTS, *TS_ROOTS]
    while todo:
        rel = todo.pop()
        if rel in seen or not (root / rel).is_file():
            continue
        seen.add(rel)
        text = (root / rel).read_text(encoding="utf-8")
        if rel.endswith(".py"):
            for m in _PY_FROM.finditer(text):
                base = m.group(1)
                todo += _py_module_files(root, base)
                for name in re.split(r"[\s,()]+", m.group(2)):
                    nm = name.strip()
                    if re.fullmatch(r"\w+", nm) and nm not in ("as", "import"):
                        todo += _py_module_files(root, f"{base}.{nm}")
            for m in _PY_IMPORT.finditer(text):
                for part in m.group(1).split(","):
                    toks = part.split()
                    if toks and re.fullmatch(r"[\w.]+", toks[0]):
                        todo += _py_module_files(root, toks[0])
        elif rel.endswith(".ts"):
            d = Path(rel).parent
            for m in _TS_IMPORT.finditer(text):
                cand = (d / m.group(1)).as_posix()
                norm = []
                for seg in cand.split("/"):
                    if seg == "..":
                        if norm:
                            norm.pop()
                    elif seg not in (".", ""):
                        norm.append(seg)
                todo.append("/".join(norm))
    return sorted(seen | set(CODE_MANIFEST))


def data_files(root: Path = ROOT) -> list[str]:
    """D-327: DATA_MANIFEST plus every BPS raw file validation/accuracy/e188_inputs.json lists, sorted."""
    inp = root / "validation/accuracy/e188_inputs.json"
    raw = [f["path"] for f in json.loads(inp.read_text())["files"]] if inp.is_file() else []
    return sorted({*DATA_MANIFEST, *raw})


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def amendment_files(root: Path = ROOT) -> list[str]:
    """Every E-188 amendment file present (drafts included), in amendment order, as repository paths."""
    d = root / AMENDMENT_DIR
    if not d.is_dir():
        return []
    found = [(int(m.group(1)), p.name) for p in d.iterdir() if p.is_file() and (m := AMENDMENT_RE.match(p.name))]
    return [f"{AMENDMENT_DIR}/{name}" for _n, name in sorted(found)]


def _decided(rec: dict) -> bool:
    return str(rec.get("status", "")).upper().startswith("ADOPTED") and bool(re.fullmatch(r"D-\d{3}", str(rec.get("decision", ""))))


def _spec_check(out: dict, rel: str) -> None:
    if out["c5_gap"] != "raw" and out["specification_id"] != "c5_within":
        raise ValueError(f"{rel}: c5_gap {out['c5_gap']!r} applies only to specification c5_within (not {out['specification_id']!r})")


def adopted_specification(root: Path = ROOT) -> dict:
    """{"specification_id", "state_splice", "state_regime", "c5_gap", "no_worse_cap", "source"}: the rule in force.
    Raises ValueError on an adopted amendment that names an unknown value (refused rather than guessed)."""
    out: dict = {f: d for f, _k, _a, d in SPEC_FIELDS} | {"source": None}
    for rel in amendment_files(root):
        rec = json.loads((root / rel).read_text())
        if not isinstance(rec, dict) or not _decided(rec):
            continue
        for f, key, allowed, _d in SPEC_FIELDS:
            if key in rec:
                val = rec[key]
                if val not in allowed:
                    raise ValueError(f"{rel}: {key} {val!r} is not one of {sorted(allowed)}")
                out[f], out["source"] = val, rel
    _spec_check(out, "adopted specification")
    return out


def amendment_specification(rel: str, root: Path = ROOT) -> dict:
    """The specification one amendment file names, whatever its status (a draft included): for the development reading
    of a drafted specification only (pipeline/e188_score.py --development --amendment-spec). Never the rule in force."""
    rec = json.loads((root / rel).read_text())
    out: dict = {f: d for f, _k, _a, d in SPEC_FIELDS} | {"source": rel, "status": rec.get("status")}
    for f, key, allowed, _d in SPEC_FIELDS:
        if key in rec:
            if rec[key] not in allowed:
                raise ValueError(f"{rel}: {key} {rec[key]!r} is not one of {sorted(allowed)}")
            out[f] = rec[key]
    _spec_check(out, rel)
    return out


def pools_flags(spec: dict) -> list[str]:
    """The pipeline/e188_pools.py build flags for a specification (adopted_specification's form)."""
    return [*SPECIFICATIONS[spec["specification_id"]], *STATE_SPLICES[spec["state_splice"]],
            *STATE_REGIMES[spec.get("state_regime", "off")], *C5_GAPS[spec.get("c5_gap", "raw")],
            *C4_TROUGH_GUARDS[spec.get("c4_trough_guard", "off")]]


def expected_fields(root: Path = ROOT) -> dict:
    """What a valid unlock must bind for this checkout now (experiment, decision and merge_sha are added at the scoring
    commit). Never writes the unlock."""
    spec = adopted_specification(root)
    return {"registration_sha256": _sha(root / REGISTRATION), "protocol_sha256": _sha(root / PROTOCOL),
            "amendment_sha256": {rel: _sha(root / rel) for rel in amendment_files(root)},
            "code_manifest": {rel: _sha(root / rel) for rel in code_files(root)},
            "data_manifest": {rel: _sha(root / rel) if (root / rel).is_file() else None for rel in data_files(root)},
            **{f: spec[f] for f, _k, _a, _d in SPEC_FIELDS}}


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
    need = code_files(root)
    for rel in need:
        if rel not in cm:
            return f"unlock code_manifest does not name {rel}"
    for rel in [*need, *sorted(k for k in cm if k not in need)]:
        p = root / rel
        if not p.is_file() or cm[rel] != _sha(p):
            return f"unlock code_manifest for {rel} is not the file's SHA-256"
    dm = rec.get("data_manifest")
    if not isinstance(dm, dict):
        return "unlock has no data_manifest record"
    dneed = data_files(root)
    for rel in dneed:
        if rel not in dm:
            return f"unlock data_manifest does not name {rel}"
    for rel in [*dneed, *sorted(k for k in dm if k not in dneed)]:
        p = root / rel
        if not p.is_file() or dm[rel] != _sha(p):
            return f"unlock data_manifest for {rel} is not the file's SHA-256"
    try:
        spec = adopted_specification(root)
    except ValueError as e:
        return f"adopted specification unreadable: {e}"
    if rec.get("specification_id") != spec["specification_id"]:
        return f"unlock specification_id is not the adopted specification ({spec['specification_id']})"
    if rec.get("state_splice") != spec["state_splice"]:
        return f"unlock state_splice is not the adopted state series rule ({spec['state_splice']})"
    if rec.get("state_regime") != spec["state_regime"]:
        return f"unlock state_regime is not the adopted state shock regime rule ({spec['state_regime']})"
    if rec.get("c5_gap") != spec["c5_gap"]:
        return f"unlock c5_gap is not the adopted C5 gap form ({spec['c5_gap']})"
    if rec.get("no_worse_cap") != spec["no_worse_cap"]:
        return f"unlock no_worse_cap is not the adopted no-worse cap ({spec['no_worse_cap']})"
    if rec.get("c4_trough_guard") != spec["c4_trough_guard"]:
        return f"unlock c4_trough_guard is not the adopted C4 trough guard ({spec['c4_trough_guard']})"
    if _git(root, "cat-file", "-e", f"{sha}^{{commit}}").returncode:
        return "unlock merge_sha is not a commit in this repository"
    # D-327: merge_sha is HEAD, or HEAD is the start-marker commit on top of it (it may add only the unlock and the marker)
    head = _git(root, "rev-parse", "HEAD").stdout.strip()
    if head != sha:
        parent = _git(root, "rev-parse", "HEAD^").stdout.strip()
        changed = set(_git(root, "diff", "--name-only", sha, "HEAD").stdout.split())
        if parent != sha or not changed or not all(f in (UNLOCK, STARTED) or _OLD_MARKER.fullmatch(f) for f in changed):
            return "unlock merge_sha is not HEAD (nor the parent of a start-marker commit that adds only the unlock and the marker)"
    if _git(root, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        return "the git tree is not clean (tracked files modified)"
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
