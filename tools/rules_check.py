"""Rules Gate: automated checks R1 to R21 from RULES-GATE.md §4a.

What:   One script that blocks a commit (pre-commit hook), a push (CI) or a
        release when the change could break a challenge rule: secrets,
        licenses, data, PII, provenance, restricted sources, strategy text.
Why:    Several of these are pass/fail eligibility gates; checking them by
        hand is how they get missed.
Inputs: the git working tree, tools/rules/config.yaml,
        tools/rules/license-exceptions.yaml, pipeline/sources.yaml.
Output: a PASS/FAIL/SKIP line per check; exit code 1 if anything failed.

Usage:
  python tools/rules_check.py                 # full check (CI, `make rules-check`)
  python tools/rules_check.py --staged        # pre-commit: staged files only, no network
  python tools/rules_check.py --commit-msg F  # commit-msg hook (R11)
  python tools/rules_check.py --commits A..B  # R11 over a range of commits (CI)
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = yaml.safe_load((ROOT / "tools/rules/config.yaml").read_text())
EXCEPTIONS = yaml.safe_load((ROOT / "tools/rules/license-exceptions.yaml").read_text())["exceptions"] or []

AI_TRAILER = re.compile(r"^AI-Assisted:\s*yes\b", re.IGNORECASE | re.MULTILINE)
# A Claude co-author line also marks a commit as AI-assisted.
AI_COAUTHOR = re.compile(r"^Co-Authored-By:.*\b(Claude|Copilot|anthropic\.com)\b", re.IGNORECASE | re.MULTILINE)
AI_LOG = "docs/AI-USE-LOG.md"


@dataclass
class Result:
    rule: str
    title: str
    status: str = "PASS"  # PASS | FAIL | SKIP | INFO
    details: list[str] = field(default_factory=list)

    def fail(self, msg: str) -> None:
        self.status = "FAIL"
        self.details.append(msg)


# --------------------------------------------------------------------------- files


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


# In --staged mode every check reads the STAGED blob (what will be committed),
# not the working-tree file, which may differ.
STAGED = False


def repo_files(staged: bool) -> list[str]:
    """Files that are (or are about to be) part of the repository.

    Tracked/staged files are always checked, wherever they live; skip_dirs only
    hides untracked, git-ignored-style output folders in full mode.
    """
    if staged:
        return sorted(f for f in git("diff", "--cached", "--name-only", "--diff-filter=ACMR").splitlines() if f)
    tracked = {f for f in git("ls-files", "--cached").splitlines() if f and (ROOT / f).is_file()}
    skip = tuple(d.rstrip("/") + "/" for d in CONFIG["skip_dirs"])
    untracked = {f for f in git("ls-files", "--others", "--exclude-standard").splitlines()
                 if f and not f.startswith(skip) and (ROOT / f).is_file()}
    return sorted(tracked | untracked)


def file_bytes(path: str) -> bytes:
    if STAGED:
        return subprocess.run(["git", "show", f":{path}"], cwd=ROOT, check=True, capture_output=True).stdout
    return (ROOT / path).read_bytes()


def file_size(path: str) -> int:
    if STAGED:
        return int(git("cat-file", "-s", f":{path}").strip())
    return (ROOT / path).stat().st_size


def read_text(path: str) -> str | None:
    try:
        return file_bytes(path).decode("utf-8")
    except (UnicodeDecodeError, OSError, subprocess.CalledProcessError):
        return None  # binary or missing


def suffix(path: str) -> str:
    return Path(path).suffix.lower()


# --------------------------------------------------------------------------- R1


def r1_secrets(staged: bool) -> Result:
    r = Result("R1", "No secrets (gitleaks)")
    exe = shutil.which("gitleaks")
    if not exe:
        r.fail("gitleaks not installed — `brew install gitleaks` (CI installs a pinned release)")
        return r
    cmd = [exe, "git", "--staged", "--pre-commit", "--no-banner", "--redact"] if staged else [
        exe, "git", "--no-banner", "--redact", "--log-opts=--all"]
    proc = subprocess.run(cmd + ["."], cwd=ROOT, capture_output=True, text=True)
    if proc.returncode != 0:
        r.fail((proc.stdout + proc.stderr).strip()[-2000:])
    else:
        r.details.append("staged changes" if staged else "every commit in the git history (uncommitted edits are covered by the pre-commit hook)")
    return r


# --------------------------------------------------------------------------- R2

ALLOWED = set(CONFIG["license_allowlist"])
ALIASES = {k.lower(): v for k, v in CONFIG["license_aliases"].items()}


def license_ok(expr: str) -> bool:
    """True when a license expression is satisfiable with allowed licenses.

    Parses SPDX expressions with precedence (AND binds tighter than OR) and
    parentheses: "A OR B" needs one allowed side, "A AND B" needs both.
    pip-licenses joins several classifiers with ";" — treated as AND (every
    listed license applies) unless an exception entry says otherwise.
    Anything unparseable is not ok.
    """
    expr = expr.strip()
    if not expr:
        return False
    if expr.lower() in ALIASES:
        return ALIASES[expr.lower()] in ALLOWED
    parts = [p.strip() for p in expr.split(";")]
    if len(parts) > 1:
        return all(license_ok(p) for p in parts)
    tokens = re.findall(r"\(|\)|[^\s()]+", expr)
    pos = 0

    def peek() -> str | None:
        return tokens[pos] if pos < len(tokens) else None

    def take() -> str:
        nonlocal pos
        pos += 1
        return tokens[pos - 1]

    def atom() -> bool:
        tok = take()
        if tok == "(":
            val = or_expr()
            if take() != ")":
                raise ValueError("unbalanced parentheses")
            return val
        if tok.upper() in ("AND", "OR", "WITH", ")"):
            raise ValueError(f"unexpected {tok}")
        ok = ALIASES.get(tok.lower(), tok) in ALLOWED
        if (peek() or "").upper() == "WITH":  # license exceptions (e.g. LLVM-exception) are not on our list
            take(), take()
            ok = False
        return ok

    def and_expr() -> bool:
        val = atom()
        while (peek() or "").upper() == "AND":
            take()
            val = atom() and val
        return val

    def or_expr() -> bool:
        val = and_expr()
        while (peek() or "").upper() == "OR":
            take()
            val = and_expr() or val
        return val

    try:
        result = or_expr()
    except (ValueError, IndexError):
        return False
    return result and pos == len(tokens)


def _approved(e: dict) -> bool:
    who = str(e.get("approved_by", "")).strip()
    return bool(who) and not who.lower().startswith("pending")


def excepted(ecosystem: str, name: str, version: str) -> bool:
    """An APPROVED exception whose stated license is itself on the allowlist. Entries still pending Paul do not count,
    so an unapproved exception fails R2 (Paul, 2026-10-16)."""
    return any(e["ecosystem"] == ecosystem and e["package"] == name and str(e["version"]) == version
               and _approved(e) and license_ok(str(e.get("resolved_license", "")))
               for e in EXCEPTIONS)


def pending_exceptions() -> list[str]:
    return [f"{e['ecosystem']} {e['package']}@{e['version']}" for e in EXCEPTIONS
            if not str(e.get("approved_by", "")).strip() or str(e.get("approved_by", "")).lower().startswith("pending")]


def python_licenses() -> list[tuple[str, str, str]]:
    proc = subprocess.run(["uv", "run", "--frozen", "pip-licenses", "--with-system", "--from=mixed", "--format=json"],
                          cwd=ROOT, capture_output=True, text=True, check=True)
    return [(p["Name"], p["Version"], p["License"]) for p in json.loads(proc.stdout)]


COPYLEFT = re.compile(CONFIG.get("license_copyleft_pattern", r"GPL|MPL|EUPL|CC-BY|SSPL|CPAL|OSL|CDDL|EPL"), re.IGNORECASE)
UNSUPPORTED_LOCKFILES = ("yarn.lock", "pnpm-lock.yaml", "bun.lockb", "bun.lock", "poetry.lock", "Pipfile.lock", "pdm.lock", "pylock.toml")


def lockfiles() -> dict[str, list[str]]:
    """Every dependency lockfile in the repository (tracked, staged or untracked and not ignored), by kind."""
    names = git("ls-files", "--cached", "--others", "--exclude-standard").splitlines()
    out: dict[str, list[str]] = {"npm": [], "uv": [], "unsupported": []}
    for f in sorted(set(names)):
        base = f.rsplit("/", 1)[-1]
        if not (ROOT / f).is_file():
            continue
        if base in ("package-lock.json", "npm-shrinkwrap.json"):
            out["npm"].append(f)
        elif base == "uv.lock":
            out["uv"].append(f)
        elif base in UNSUPPORTED_LOCKFILES:
            out["unsupported"].append(f)
    return out


def license_text(value: object) -> str:
    """A package.json/lockfile license field as one string: str, {type}, or a list of either."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return license_text(value.get("type", ""))
    if isinstance(value, list):
        parts = [license_text(v) for v in value]
        return " AND ".join(parts) if parts and all(parts) else ""  # a list means every license applies (fail closed)
    return ""


def npm_lock_rows(lock: dict) -> list[tuple[str, str, str]]:
    """Every package in an npm lockfile (runtime, dev, optional and platform-specific) with its declared license."""
    if "packages" not in lock or int(lock.get("lockfileVersion", 0)) < 2:
        raise ValueError("lockfileVersion 2 or 3 with a 'packages' table is required (older lockfiles carry no license data the check can read)")
    rows = []
    for path, info in lock["packages"].items():
        if not path or info.get("link"):
            continue  # the root project itself, or a link to a folder in this repo
        name = path.rsplit("node_modules/", 1)[-1]
        rows.append((name, info.get("version", "?"), license_text(info.get("license", ""))))
    return rows


def npm_licenses(lockfile: str = "package-lock.json") -> list[tuple[str, str, str]]:
    return npm_lock_rows(json.loads((ROOT / lockfile).read_text()))


def uv_lock_packages(text: str) -> list[tuple[str, str]]:
    """(name, version) of every third-party package in a uv.lock (the project itself is left out)."""
    import tomllib
    out = []
    for p in tomllib.loads(text).get("package", []):
        src = p.get("source", {})
        if "virtual" in src or "editable" in src:
            continue
        out.append((p["name"], str(p.get("version", "?"))))
    return out


def norm_py(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def check_license(r: "Result", eco: str, where: str, name: str, version: str, lic: str) -> None:
    if license_ok(lic) or excepted(eco, name, version):
        return
    if not lic.strip() or lic.strip().upper() in ("UNKNOWN", "NONE") or lic.upper().startswith("SEE LICENSE"):
        why = "licence missing or unknown"
    elif COPYLEFT.search(lic):
        why = f"copyleft or share-alike licence '{lic}'"
    else:
        why = f"'{lic}' not on allowlist"
    r.fail(f"{where}: {eco} {name}@{version}: {why}; ask Paul, and record approval in tools/rules/license-exceptions.yaml")


def r2_licenses() -> Result:
    """Licenses of every dependency in every lockfile: package-lock.json files, uv.lock, and the installed Python set."""
    r = Result("R2", "Dependency licenses permissive")
    checked = 0
    locks = lockfiles()
    for f in locks["unsupported"]:
        r.fail(f"{f}: lockfile type not covered by the license check; use package-lock.json or uv.lock")
    if not locks["npm"]:
        r.fail("no package-lock.json found")
    for f in locks["npm"]:
        try:
            rows = npm_licenses(f)
        except (OSError, ValueError, AttributeError) as exc:
            r.fail(f"{f}: cannot read ({exc})")
            continue
        for name, version, lic in rows:
            checked += 1
            check_license(r, "npm", f, name, version, lic)
    try:
        py_rows = python_licenses()
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        r.fail(f"python: could not list licenses ({exc}); run `make setup` first")
        py_rows = []
    for name, version, lic in py_rows:
        checked += 1
        check_license(r, "python", "installed environment", name, version, lic)
    installed = {(norm_py(n), v) for n, v, _ in py_rows}
    for f in locks["uv"]:
        try:
            uv_pkgs = uv_lock_packages((ROOT / f).read_text())
        except (OSError, ValueError, KeyError) as exc:
            r.fail(f"{f}: cannot read ({exc})")
            continue
        for name, version in uv_pkgs:
            if (norm_py(name), version) in installed:
                continue  # its license was read from the installed package above
            checked += 1  # in the lockfile but not installed here (platform-specific): needs an explicit approval
            if not excepted("python", name, version):
                r.fail(f"{f}: python {name}@{version} is in the lockfile but not installed, so its licence cannot be read; "
                       "record its licence in tools/rules/license-exceptions.yaml")
    for p in pending_exceptions():
        r.details.append(f"PENDING APPROVAL: license exception for {p} awaits Paul (tools/rules/license-exceptions.yaml)")
    r.details.insert(0, f"{checked} packages checked across {len(locks['npm'])} npm lockfile(s) and {len(locks['uv'])} uv.lock")
    return r


# --------------------------------------------------------------------------- R3


def r3_own_license() -> Result:
    r = Result("R3", "Our license is Apache-2.0")
    lic = read_text("LICENSE") or ""
    if "Apache License" not in lic or "Version 2.0" not in lic:
        r.fail("LICENSE is not the Apache License 2.0 text")
    notice = read_text("NOTICE")
    if notice is None:
        r.fail("NOTICE missing")
    elif "[Project name]" in notice or "[yyyy]" in notice:
        r.fail("NOTICE still has template placeholders")
    if "Apache License 2.0" not in (read_text("README.md") or ""):
        r.fail("README does not state the Apache License 2.0 choice")
    return r


# --------------------------------------------------------------------------- R4


def frozen_manifest() -> dict[str, str]:
    """D-218: frozen file path -> SHA-256 recorded in the manifest, for files whose bytes (the staged blob in --staged
    mode) match it. Paths are repo-relative; computed once per run."""
    import hashlib
    global _FROZEN
    if _FROZEN is None:
        man = CONFIG["frozen_dir"].rstrip("/") + "/manifest.json"
        _FROZEN = {}
        try:
            entries = json.loads(file_bytes(man))["files"]
        except Exception:
            entries = []
        for e in entries:
            try:
                if hashlib.sha256(file_bytes(e["file"])).hexdigest() == e["sha256"]:
                    _FROZEN[e["file"]] = e["sha256"]
            except Exception:
                continue
    return _FROZEN


_FROZEN: dict[str, str] | None = None


def r4_data(files: list[str]) -> Result:
    r = Result("R4", "No large or raw data in repo")
    fixture_dir = CONFIG["fixture_dir"].rstrip("/") + "/"
    data_ext = set(CONFIG["data_extensions"])
    generated = tuple(d.rstrip("/") + "/" for d in CONFIG["skip_dirs"] if d.startswith(("data/", "outputs")))
    for f in files:
        if f.startswith(generated):
            r.fail(f"{f}: generated output must not be committed")
        size = file_size(f)
        if size > CONFIG["max_file_bytes"]:
            r.fail(f"{f}: {size:,} bytes > {CONFIG['max_file_bytes']:,}")
        if f.startswith(fixture_dir):
            if size > CONFIG["max_fixture_bytes"]:
                r.fail(f"{f}: fixture {size:,} bytes > {CONFIG['max_fixture_bytes']:,}")
        elif CONFIG.get("frozen_dir") and f.startswith(CONFIG["frozen_dir"].rstrip("/") + "/"):
            if f != CONFIG["frozen_dir"].rstrip("/") + "/manifest.json" and f not in frozen_manifest():
                r.fail(f"{f}: frozen file not listed with its SHA-256 in {CONFIG['frozen_dir']}/manifest.json (D-218)")
        elif suffix(f) in data_ext:
            r.fail(f"{f}: data file outside {fixture_dir}")
    return r


# --------------------------------------------------------------------------- R5

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE = re.compile(r"(?<![\d.])\(?\b[2-9]\d{2}\)?[-. ][2-9]\d{2}[-. ]\d{4}\b(?![\d.])")


def email_allowed(email: str, allow: list[str]) -> bool:
    e = email.lower()
    return any(e.endswith(a) if a.startswith("@") else e == a for a in allow)


def xlsx_text(path: str) -> str:
    """All cell text of a workbook, one row per line, cells joined by '|' (for R5)."""
    import io

    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(file_bytes(path)), read_only=True, data_only=True)
    lines = []
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            lines.append("|".join("" if v is None else str(v) for v in row))
    return "\n".join(lines)


def zip_text(path: str) -> str | None:
    """Text of every member of a zip fixture (for R5); None if any member is binary."""
    import io
    import zipfile
    parts = []
    with zipfile.ZipFile(io.BytesIO(file_bytes(path))) as z:
        for name in z.namelist():
            try:
                parts.append(z.read(name).decode("utf-8-sig"))
            except UnicodeDecodeError:
                return None
    return "\n".join(parts)


def gzip_text(path: str) -> str | None:
    """Text of a gzipped fixture (for R5); None if it is not text."""
    import gzip
    try:
        return gzip.decompress(file_bytes(path)).decode("utf-8-sig")
    except (UnicodeDecodeError, OSError):
        return None


def pdf_text(path: str) -> str:
    """Extracted text of every page of a PDF fixture (for R5)."""
    import io

    from pypdf import PdfReader
    return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(file_bytes(path))).pages)


def r5_pii(files: list[str]) -> Result:
    r = Result("R5", "No personal data")
    allow = [a.lower() for a in CONFIG["pii_email_allow"]]
    pii_cols = set(CONFIG["pii_column_names"])
    fixture_dir = CONFIG["fixture_dir"].rstrip("/") + "/"
    for f in files:
        if f.endswith(("package-lock.json", "uv.lock")):
            continue
        text = read_text(f)
        if text is None and f.startswith(fixture_dir) and suffix(f) == ".xlsx":
            text = xlsx_text(f)
        if text is None and f.startswith(fixture_dir) and suffix(f) == ".zip":
            text = zip_text(f)
        if text is None and f.startswith(fixture_dir) and suffix(f) == ".pdf":
            text = pdf_text(f)
        if text is None and f.startswith(fixture_dir) and suffix(f) == ".gz":
            text = gzip_text(f)
        if text is None:
            if f.startswith(fixture_dir):
                r.fail(f"{f}: binary fixture R5 cannot inspect — use a text format or teach R5 to read it")
            continue
        for m in EMAIL.finditer(text):
            if not email_allowed(m.group(0), allow):
                r.fail(f"{f}: email address '{m.group(0)}'")
        if f.startswith(fixture_dir):
            for m in PHONE.finditer(text):
                r.fail(f"{f}: phone-number pattern '{m.group(0)}'")
            for line in text.splitlines()[:10]:  # header rows sit near the top
                cells = {h.strip().strip('"').lower() for h in re.split(r"[,|\t]", line)}
                hits = pii_cols & cells
                if hits:
                    r.fail(f"{f}: PII column(s) {sorted(hits)}")
    return r


# --------------------------------------------------------------------------- R6 / R7

SOURCE_FIELDS = ["id", "name", "publisher", "url", "license", "license_status", "terms_url",
                 "version", "access_date", "access_method", "cleaning", "limitations"]
OK_STATUS = {"ok", "conditional-documented"}
OK_METHODS = {"http_download", "api_no_key"}


def load_sources() -> list[dict] | None:
    path = ROOT / "pipeline/sources.yaml"
    if not path.exists():
        return None
    return yaml.safe_load(path.read_text())["sources"]


def r6_provenance() -> Result:
    r = Result("R6", "Data provenance complete")
    sources = load_sources()
    if sources is None:
        r.fail("pipeline/sources.yaml missing")
        return r
    for s in sources:
        sid = s.get("id", "?")
        missing = [k for k in SOURCE_FIELDS if not s.get(k)]
        if missing:
            r.fail(f"{sid}: missing {missing}")
        if s.get("license_status") == "not-usable" and s.get("disabled"):
            pass  # D-299: kept in the registry for the record, refused by its loader and never cleared by the guard
        elif s.get("license_status") not in OK_STATUS:
            r.fail(f"{sid}: license_status '{s.get('license_status')}' not in {sorted(OK_STATUS)}")
        if s.get("license_status") == "conditional-documented" and not s.get("conditions"):
            r.fail(f"{sid}: conditional license needs a 'conditions' entry")
    r.details.append(f"{len(sources)} sources")
    return r


def r7_automated() -> Result:
    r = Result("R7", "Automated acquisition only")
    for s in load_sources() or []:
        if s.get("access_method") not in OK_METHODS:
            r.fail(f"{s.get('id')}: access_method '{s.get('access_method')}' (allowed: {sorted(OK_METHODS)})")
        if not str(s.get("url", "")).startswith("https://"):
            r.fail(f"{s.get('id')}: url must be an https link to the authoritative source")
    return r


# --------------------------------------------------------------------------- R10


def r10_languages(files: list[str]) -> Result:
    r = Result("R10", "Memory-safe languages only")
    bad = set(CONFIG["forbidden_source_extensions"])
    for f in files:
        if suffix(f) in bad:
            r.fail(f"{f}: {suffix(f)} source not allowed")
    return r


# --------------------------------------------------------------------------- R11


def r11_message(message: str, changed: list[str], label: str) -> list[str]:
    if (AI_TRAILER.search(message) or AI_COAUTHOR.search(message)) and AI_LOG not in changed:
        return [f"{label}: AI-assisted (trailer or AI co-author) but does not update {AI_LOG}"]
    return []


def r11_commit_msg(msg_file: str) -> Result:
    r = Result("R11", "AI-use log updated")
    staged = git("diff", "--cached", "--name-only").splitlines()
    for e in r11_message(Path(msg_file).read_text(), staged, "this commit"):
        r.fail(e)
    return r


def r11_range(rev_range: str) -> Result:
    r = Result("R11", "AI-use log updated")
    # Merge commits author nothing themselves; their parents are checked individually.
    shas = git("rev-list", "--no-merges", rev_range).split()
    for sha in shas:
        msg = git("log", "-1", "--format=%B", sha)
        changed = git("show", "--name-only", "--format=", sha).splitlines()
        for e in r11_message(msg, changed, sha[:8]):
            r.fail(e)
    r.details.append(f"{len(shas)} commits checked")
    return r


# --------------------------------------------------------------------------- R12 / R13


RESTRICTED = [(re.compile(p["pattern"], re.IGNORECASE), p["why"]) for p in CONFIG["restricted_patterns"]]


def r12_violations(path: str, text: str) -> list[str]:
    """Restricted-source rule for one file (RULES-GATE R12).

    - In the places that USE data (pipeline/sources.yaml, adapters/, model/,
      app/), a restricted source may never appear, in any file type.
    - In the data catalog (data-catalog/*.json), it may appear only on rows
      whose `status` is `restricted_not_used`: the catalog documents what we
      do not use.
    - In other code and config it is not allowed either; prose Markdown
      outside the forbidden places is not scanned (docs may say what we avoid).
    """
    forbidden = tuple(CONFIG["restricted_forbidden_paths"])
    catalog = CONFIG["restricted_catalog_dir"]
    allowed_status = CONFIG["restricted_allowed_status"]
    if path.startswith("tools/rules/"):
        return []
    hits = lambda t: [(m.group(0), why) for rx, why in RESTRICTED if (m := rx.search(t))]
    if path.startswith(forbidden) or path in forbidden:
        return [f"{path}: '{h}' — {why} (never allowed here)" for h, why in hits(text)]
    if path.startswith(catalog) and suffix(path) == ".json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return [f"{path}: not valid JSON"]
        rows = data if isinstance(data, list) else []
        out = []
        for i, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            found = hits(json.dumps(row, ensure_ascii=False))
            if found and row.get("status") != allowed_status:
                h, why = found[0]
                out.append(f"{path}: row {row.get('id', i)} names '{h}' but status is '{row.get('status')}' "
                           f"(only '{allowed_status}' rows may) — {why}")
        if not rows:
            out += [f"{path}: '{h}' — {why}" for h, why in hits(text)]
        return out
    if suffix(path) in set(CONFIG["restricted_scan_extensions"]) or Path(path).name in ("Makefile", "Dockerfile"):
        return [f"{path}: '{h}' — {why}" for h, why in hits(text)]
    return []


def r12_restricted(files: list[str]) -> Result:
    r = Result("R12", "No restricted sources or libraries")
    for f in files:
        for e in r12_violations(f, read_text(f) or ""):
            r.fail(e)
    return r


def r13_strategy(files: list[str]) -> Result:
    r = Result("R13", "No strategy content")
    exempt = set(CONFIG["strategy_exempt"])
    pats = [re.compile(p, re.IGNORECASE) for p in CONFIG["strategy_patterns"]]
    for f in files:
        if f in exempt:
            continue
        text = read_text(f)
        if text is None:
            continue
        for rx in pats:
            m = rx.search(text)
            if m:
                r.fail(f"{f}: '{m.group(0)}' — move strategy notes to <projects folder>/permit-private/")
    return r


# --------------------------------------------------------------------------- R19

BANNED_COPY = [re.compile(p, re.IGNORECASE) for p in CONFIG["banned_copy_patterns"]]
FORMER_NAME = [re.compile(p) for p in CONFIG.get("banned_copy_case_sensitive", [])]


def is_copy_file(path: str) -> bool:
    from fnmatch import fnmatch
    if path in CONFIG["copy_exempt"]:
        return False
    # "**/" means zero or more folders, so "cli/**/*.ts" also matches "cli/run.ts".
    globs = [g for pat in CONFIG["copy_scan_globs"] for g in (pat, pat.replace("**/", ""))]
    return any(fnmatch(path, g) for g in globs if not (g.startswith("*.") and "/" in path))


def is_technical_text(path: str) -> bool:
    """Methods docs where standard statistical terms are allowed; plain-English and UI copy are not."""
    from fnmatch import fnmatch
    def match(pats: list[str]) -> bool:
        return any(fnmatch(path, g) for pat in pats for g in (pat, pat.replace("**/", "")))
    return match(CONFIG.get("copy_technical_globs", [])) and not match(CONFIG.get("copy_plain_english", []))


def r19_copy_violations(path: str, text: str) -> list[str]:
    """Banned words in user-facing copy (CLAUDE.md §18). Allowed third-party names are removed first;
    in technical text, standard statistical terms (e.g. "prediction interval") are also removed."""
    for phrase in CONFIG["copy_allow_phrases"]:
        text = text.replace(phrase, "")
    if is_technical_text(path):
        for pat in CONFIG.get("copy_allow_technical_patterns", []):
            text = re.sub(pat, lambda m: " " * len(m.group(0)), text, flags=re.IGNORECASE)
    out = []
    for rx in BANNED_COPY:
        for m in rx.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            out.append(f"{path}:{line}: '{m.group(0)}' — use estimate / range / calculation / sources / traceable instead")
    for rx in FORMER_NAME:
        for m in rx.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            out.append(f"{path}:{line}: '{m.group(0)}' — former product name; use Glassbox (D-058)")
    return out


def r19_copy(files: list[str]) -> Result:
    r = Result("R19", "Copy guide: no banned words")
    for f in files:
        if is_copy_file(f):
            for e in r19_copy_violations(f, read_text(f) or ""):
                r.fail(e)
    return r


# --------------------------------------------------------------------------- R14 / R16


def _brief_check():
    """tools/brief_check.py (the R14 number validator), loaded by path: tools/ is not a package."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("brief_check", ROOT / "tools/brief_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def r14_numbers() -> Result:
    """Every number in docs/generated/ matches the run JSON it cites, or the check fails (D-170)."""
    r = Result("R14", "Generated numbers match model run")
    if not (ROOT / "docs/generated").exists():
        r.status = "SKIP"
        r.details.append("no generated briefs yet (validator lands with the brief generator)")
        return r
    problems, stats = _brief_check().check_tree(ROOT)
    for p in problems:
        r.fail(p)
    if stats["files"] == 0:
        r.fail("docs/generated/ holds no briefs")
    if r.status == "PASS":
        r.details.append(f"{stats['numbers']:,} anchored numbers in {stats['files']} files and {stats['pdfs']} PDFs match their run files")
    return r


def r16_limits() -> Result:
    r = Result("R16", "Deliverable page/slide limits")
    deliverables = list((ROOT / "docs").glob("deliverables/*.pdf"))
    generated = sorted((ROOT / "docs/generated").rglob("*.pdf")) if (ROOT / "docs/generated").exists() else []
    # D-426: the Overview and the comparison as make deliverable-pages prints them (11pt, one-inch margins)
    printed = sorted((ROOT / "outputs/deliverables").glob("*.pdf")) if (ROOT / "outputs/deliverables").is_dir() else []
    if not deliverables and not generated and not printed:
        r.status = "SKIP"
        r.details.append("no exported PDFs yet")
        return r
    if generated:
        brief_limits = CONFIG.get("generated_pdf_page_limits", {})
        # D-371: the dashboard output samples (docs/generated/outputs/<area>/<kind>.pdf) have their own table; a kind
        # whose length the outputs page does not state is listed with null (page count reported, no limit).
        output_limits = CONFIG.get("generated_outputs_pdf_page_limits", {})
        outputs_dir = ROOT / "docs/generated/outputs"
        pages = _brief_check().pdf_pages
        unlimited: dict[str, list[int]] = {}
        for pdf in generated:
            limits = output_limits if outputs_dir in pdf.parents else brief_limits
            if pdf.name not in limits:
                r.fail(f"{pdf.relative_to(ROOT)}: no page limit configured for '{pdf.name}' (tools/rules/config.yaml)")
                continue
            n = pages(pdf)
            limit = limits[pdf.name]
            if limit is None:
                unlimited.setdefault(pdf.name, []).append(n)
            elif n > limit:
                r.fail(f"{pdf.relative_to(ROOT)}: {n} pages > {limit}")
        if r.status == "PASS":
            r.details.append(f"{len(generated)} generated PDFs within their page limits")
        for name, counts in sorted(unlimited.items()):
            r.details.append(f"{name}: no stated length, {min(counts)} to {max(counts)} pages")
    if printed:
        limits = CONFIG.get("deliverable_pdf_page_limits", {})
        pages = _brief_check().pdf_pages
        for pdf in printed:
            if pdf.name not in limits:
                r.fail(f"{pdf.relative_to(ROOT)}: no page limit configured for '{pdf.name}' (tools/rules/config.yaml)")
                continue
            n = pages(pdf)
            if n > limits[pdf.name]:
                r.fail(f"{pdf.relative_to(ROOT)}: {n} pages > {limits[pdf.name]}")
            else:
                r.details.append(f"{pdf.relative_to(ROOT)}: {n} of {limits[pdf.name]} pages")
    if deliverables:
        r.details.append(f"{len(deliverables)} deliverable PDFs: limits checked at submission (SUBMISSION_CHECKLIST)")
    return r


# --------------------------------------------------------------------------- R17 / R18


def r17_no_network() -> Result:
    r = Result("R17", "No network calls from model or tests")
    pyproject = read_text("pyproject.toml") or ""
    if "--disable-socket" not in pyproject:
        r.fail("pytest is not configured with --disable-socket")
    setup = read_text("tests/model/no-network.ts") or ""
    if "Network access is disabled" not in setup or "tests/model/no-network.ts" not in (read_text("package.json") or ""):
        r.fail("node --test is not configured with --import tests/model/no-network.ts")
    for f in (ROOT / "model").rglob("*.ts"):
        text = f.read_text()
        if re.search(r"\bfetch\(|\brequire\(|\bimport\(|XMLHttpRequest|WebSocket|"
                     r"from ['\"](node:)?(https?|http2|net|tls|dgram|dns|fs|fs/promises|child_process|undici)['\"]", text):
            r.fail(f"{f.relative_to(ROOT)}: I/O or network import inside /model")
    return r


def r18_no_keys(files: list[str]) -> Result:
    r = Result("R18", "No API keys required")
    required = re.compile(r"os\.environ\[|process\.env\.[A-Z_]+!")
    for f in files:
        if suffix(f) in {".py", ".ts", ".tsx", ".js", ".mjs"} and not f.startswith("tools/"):
            m = required.search(read_text(f) or "")
            if m:
                r.fail(f"{f}: required environment variable ('{m.group(0)}') — keys must be optional")
    return r


# --------------------------------------------------------------------------- R20


def _prereg_lint():
    """tools/prereg_lint.py (the R20 registration lint, D-338), loaded by path: tools/ is not a package."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("prereg_lint", ROOT / "tools/prereg_lint.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def r20_guards(files: list[str]) -> Result:
    """Every registration from E-189 on carries the test guards G-A to G-G (D-338; docs/TEST-GUARDS.md)."""
    r = Result("R20", "Registrations carry test guards G-A to G-G")
    lint = _prereg_lint()
    counts = {"lint": 0, "grandfathered": 0, "draft": 0}
    for f in files:
        if not lint.is_registration(f):
            continue
        sc, problems = lint.lint_text(f, read_text(f) or "")
        counts[sc] += 1
        for p in problems:
            r.fail(f"{f}: {p}")
        if sc == "draft":
            r.details.append(f"{f}: draft, not linted (the scoring unlock refuses a draft)")
    if r.status == "PASS":
        r.details.append(f"{counts['lint']} registrations linted, {counts['grandfathered']} grandfathered (before D-338)")
    return r


# --------------------------------------------------------------------------- main


# --------------------------------------------------------------------------- R21

def r21_local_paths(staged: bool) -> Result:
    """No local absolute path (a developer's home folder or a temporary folder) in the repository (replication review,
    finding 6). `git grep` with exclusion pathspecs does the search, so the sealed paths are never read; records pinned
    by SHA-256 in a scored record are listed in config (local_path_pinned) with what pins them, reported, not failed."""
    r = Result("R21", "No local absolute paths")
    pats = CONFIG.get("local_path_patterns", [])
    pinned = CONFIG.get("local_path_pinned", {}) or {}
    excl = list(CONFIG.get("local_path_exclude_pathspecs", []))
    args = ["grep", "-l", "-I", "-E", *[x for p in pats for x in ("-e", p)], "--cached" if staged else "--untracked"]
    proc = subprocess.run(["git", *args, "--", ".", *excl], cwd=ROOT, capture_output=True, text=True)
    if proc.returncode not in (0, 1):
        r.fail(f"git grep failed: {proc.stderr.strip()[:200]}")
        return r
    kept = []
    for f in sorted(x for x in proc.stdout.splitlines() if x):
        if f in pinned:
            kept.append(f)
            continue
        r.fail(f"{f}: a local absolute path (/Users/<name>/, /home/<name>/, a Windows user folder or a temporary folder); use a repository-relative path")
    if kept and r.status == "PASS":
        r.details.append(f"{len(kept)} SHA-256-pinned scored records keep the path they were scored with (tools/rules/config.yaml local_path_pinned)")
    return r


def report(results: list[Result]) -> int:
    width = max(len(x.title) for x in results)
    for x in results:
        print(f"{x.status:<4}  {x.rule:<3}  {x.title:<{width}}")
        for d in x.details:
            print(f"            {d}")
    failed = [x.rule for x in results if x.status == "FAIL"]
    print("\nRules Gate:", "FAILED " + ", ".join(failed) if failed else "all applicable checks passed")
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--staged", action="store_true", help="pre-commit mode: staged files, no license scan")
    ap.add_argument("--commit-msg", metavar="FILE", help="commit-msg hook mode (R11 only)")
    ap.add_argument("--commits", metavar="RANGE", help="check R11 over a commit range")
    ap.add_argument("--skip-licenses", action="store_true", help="skip R2 (offline)")
    args = ap.parse_args()

    if args.commit_msg:
        return report([r11_commit_msg(args.commit_msg)])

    global STAGED
    STAGED = args.staged
    files = repo_files(args.staged)
    results = [r1_secrets(args.staged)]
    if not (args.staged or args.skip_licenses):
        results.append(r2_licenses())
    results += [r3_own_license(), r4_data(files), r5_pii(files), r6_provenance(), r7_automated(),
                Result("R8", "Tests pass on clean checkout", "INFO", ["enforced by CI job 'test'"]),
                Result("R9", "Reproducible setup", "INFO", ["enforced by CI job 'reproduce' (make all FIXTURES=1)"]),
                r10_languages(files)]
    if args.commits:
        results.append(r11_range(args.commits))
    results += [r12_restricted(files), r13_strategy(files), r14_numbers(),
                Result("R15", "Economic invariants", "INFO", ["run by `make test`"]),
                r16_limits(), r17_no_network(), r18_no_keys(files), r19_copy(files), r20_guards(files),
                r21_local_paths(args.staged)]
    return report(results)


if __name__ == "__main__":
    sys.exit(main())
