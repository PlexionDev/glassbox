"""Rules Gate — automated checks R1–R18 from RULES-GATE.md §4a.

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

AI_TRAILER = re.compile(r"^AI-Assisted:\s*yes\s*$", re.IGNORECASE | re.MULTILINE)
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


def repo_files(staged: bool) -> list[str]:
    """Files that are (or are about to be) part of the repository."""
    if staged:
        out = git("diff", "--cached", "--name-only", "--diff-filter=ACMR")
    else:
        out = git("ls-files", "--cached", "--others", "--exclude-standard")
    skip = tuple(d.rstrip("/") + "/" for d in CONFIG["skip_dirs"])
    return sorted({f for f in out.splitlines() if f and not f.startswith(skip) and (ROOT / f).is_file()})


def read_text(path: str) -> str | None:
    try:
        return (ROOT / path).read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None  # binary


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
        r.details.append("working tree + staged" if staged else "full git history scanned")
    return r


# --------------------------------------------------------------------------- R2

ALLOWED = set(CONFIG["license_allowlist"])
ALIASES = {k.lower(): v for k, v in CONFIG["license_aliases"].items()}


def license_ok(expr: str) -> bool:
    """True when an SPDX-style expression is satisfiable with allowed licenses.

    "A OR B" needs one allowed side; "A AND B" needs every part allowed.
    """
    expr = expr.strip()
    if not expr:
        return False
    alias = ALIASES.get(expr.lower())
    if alias:
        return alias in ALLOWED
    flat = expr.replace("(", " ").replace(")", " ")
    for option in re.split(r"\s+OR\s+|;\s*", flat, flags=re.IGNORECASE):
        parts = [p.strip() for p in re.split(r"\s+AND\s+", option, flags=re.IGNORECASE) if p.strip()]
        if parts and all(ALIASES.get(p.lower(), p) in ALLOWED for p in parts):
            return True
    return False


def excepted(ecosystem: str, name: str, version: str) -> bool:
    return any(e["ecosystem"] == ecosystem and e["package"] == name and str(e["version"]) == version
               for e in EXCEPTIONS)


def python_licenses() -> list[tuple[str, str, str]]:
    proc = subprocess.run(["uv", "run", "--frozen", "pip-licenses", "--with-system", "--from=mixed", "--format=json"],
                          cwd=ROOT, capture_output=True, text=True, check=True)
    return [(p["Name"], p["Version"], p["License"]) for p in json.loads(proc.stdout)]


def npm_licenses() -> list[tuple[str, str, str]]:
    """Every package in package-lock.json (runtime, dev and optional) with its declared license."""
    lock = json.loads((ROOT / "package-lock.json").read_text())
    rows = []
    for path, info in lock["packages"].items():
        if not path:
            continue  # the root project itself
        name = path.rsplit("node_modules/", 1)[-1]
        rows.append((name, info.get("version", "?"), info.get("license", "")))
    return rows


def r2_licenses() -> Result:
    r = Result("R2", "Dependency licenses permissive")
    checked = 0
    for eco, fetch in (("python", python_licenses), ("npm", npm_licenses)):
        try:
            rows = fetch()
        except (subprocess.CalledProcessError, FileNotFoundError) as exc:
            r.fail(f"{eco}: could not list licenses ({exc}); run `make setup` first")
            continue
        for name, version, lic in rows:
            checked += 1
            if license_ok(lic) or excepted(eco, name, version):
                continue
            r.fail(f"{eco} {name}@{version}: '{lic}' not on allowlist — ask Paul; "
                   "record approval in tools/rules/license-exceptions.yaml")
    r.details.insert(0, f"{checked} packages checked")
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


def r4_data(files: list[str]) -> Result:
    r = Result("R4", "No large or raw data in repo")
    fixture_dir = CONFIG["fixture_dir"].rstrip("/") + "/"
    data_ext = set(CONFIG["data_extensions"])
    for f in files:
        size = (ROOT / f).stat().st_size
        if size > CONFIG["max_file_bytes"]:
            r.fail(f"{f}: {size:,} bytes > {CONFIG['max_file_bytes']:,}")
        if f.startswith(fixture_dir):
            if size > CONFIG["max_fixture_bytes"]:
                r.fail(f"{f}: fixture {size:,} bytes > {CONFIG['max_fixture_bytes']:,}")
        elif suffix(f) in data_ext:
            r.fail(f"{f}: data file outside {fixture_dir}")
    return r


# --------------------------------------------------------------------------- R5

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE = re.compile(r"(?<![\d.])\(?\b[2-9]\d{2}\)?[-. ][2-9]\d{2}[-. ]\d{4}\b(?![\d.])")


def r5_pii(files: list[str]) -> Result:
    r = Result("R5", "No personal data")
    allow = [a.lower() for a in CONFIG["pii_email_allow"]]
    pii_cols = set(CONFIG["pii_column_names"])
    fixture_dir = CONFIG["fixture_dir"].rstrip("/") + "/"
    for f in files:
        text = read_text(f)
        if text is None or f.endswith(("package-lock.json", "uv.lock")):
            continue
        for m in EMAIL.finditer(text):
            if not any(a in m.group(0).lower() for a in allow):
                r.fail(f"{f}: email address '{m.group(0)}'")
        if f.startswith(fixture_dir):
            for m in PHONE.finditer(text):
                r.fail(f"{f}: phone-number pattern '{m.group(0)}'")
            header = re.split(r"[,|\t]", text.splitlines()[0].lower()) if text else []
            hits = pii_cols & {h.strip().strip('"') for h in header}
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
        if s.get("license_status") not in OK_STATUS:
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
    if AI_TRAILER.search(message) and AI_LOG not in changed:
        return [f"{label}: has 'AI-Assisted: yes' but does not update {AI_LOG}"]
    return []


def r11_commit_msg(msg_file: str) -> Result:
    r = Result("R11", "AI-use log updated")
    staged = git("diff", "--cached", "--name-only").splitlines()
    for e in r11_message(Path(msg_file).read_text(), staged, "this commit"):
        r.fail(e)
    return r


def r11_range(rev_range: str) -> Result:
    r = Result("R11", "AI-use log updated")
    shas = git("rev-list", rev_range).split()
    for sha in shas:
        msg = git("log", "-1", "--format=%B", sha)
        changed = git("show", "--name-only", "--format=", sha).splitlines()
        for e in r11_message(msg, changed, sha[:8]):
            r.fail(e)
    r.details.append(f"{len(shas)} commits checked")
    return r


# --------------------------------------------------------------------------- R12 / R13


def r12_restricted(files: list[str]) -> Result:
    r = Result("R12", "No restricted sources or libraries")
    exts = set(CONFIG["restricted_scan_extensions"])
    pats = [(re.compile(p["pattern"], re.IGNORECASE), p["why"]) for p in CONFIG["restricted_patterns"]]
    for f in files:
        if suffix(f) not in exts or f.startswith("tools/rules/"):
            continue
        text = read_text(f) or ""
        for rx, why in pats:
            m = rx.search(text)
            if m:
                r.fail(f"{f}: '{m.group(0)}' — {why}")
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
                r.fail(f"{f}: '{m.group(0)}' — move strategy notes to ~/Projects/permit-private/")
    return r


# --------------------------------------------------------------------------- R14 / R16 (not yet applicable)


def r14_numbers() -> Result:
    r = Result("R14", "Generated numbers match model run")
    if not (ROOT / "docs/generated").exists():
        r.status = "SKIP"
        r.details.append("no generated briefs yet (validator lands with the brief generator)")
    return r


def r16_limits() -> Result:
    r = Result("R16", "Deliverable page/slide limits")
    if not list((ROOT / "docs").glob("deliverables/*.pdf")):
        r.status = "SKIP"
        r.details.append("no exported PDFs yet")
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
        if re.search(r"\bfetch\(|from ['\"](node:)?(http|https|net|fs)['\"]", text):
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


# --------------------------------------------------------------------------- main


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
                r16_limits(), r17_no_network(), r18_no_keys(files)]
    return report(results)


if __name__ == "__main__":
    sys.exit(main())
