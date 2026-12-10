"""Scan a static site build before it is uploaded as the judges' public copy (make judges-site).

What: walks every file of the build folder and fails on anything that must not be public:
  - a local path (/Users/..., /home/<name>/, C:\\Users\\...) or the private notes folder's name;
  - an email address other than the two allowed bot addresses (GitHub's and Anthropic's noreply addresses);
  - a key or token (cloud, GitHub, Slack, Anthropic and OpenAI key shapes, private key blocks, JWTs);
  - a reference to the sign-in-protected test site (its sign-in service, its host name or "test site" wording).
  Then runs gitleaks over the folder (no git history), which adds gitleaks' full rule set for keys.
Inputs: the build folder (default outputs/judges-site). Output: one line per finding (values redacted) and a summary
line; exit 1 on any finding, 2 if the folder is missing or gitleaks cannot run.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AT = "@"  # built at runtime: no literal address in the repo (R5)
ALLOWED_EMAILS = {"noreply" + AT + "github.com", "noreply" + AT + "anthropic.com"}

# Binary formats are not searched as text (images, fonts, archives); gitleaks still sees every file.
BINARY_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff", ".woff2", ".ttf", ".otf", ".pdf", ".gz",
              ".zst", ".br", ".zip", ".pbf", ".mvt", ".parquet", ".wasm", ".avif"}

CHECKS: list[tuple[str, re.Pattern[str]]] = [
    # A path not inside a web address: nothing word-like or a slash right before it.
    ("local path", re.compile(r"(?:(?<![\w.\-/])|(?<=file://))(?:/Users/[A-Za-z0-9._-]+|/home/[a-z][a-z0-9_-]+/)|\b[A-Za-z]:\\\\?Users\\\\?")),
    ("private folder", re.compile(r"permit-private")),
    ("key or token", re.compile(
        r"AKIA[0-9A-Z]{16}|ASIA[0-9A-Z]{16}"                       # AWS access keys
        r"|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}"  # GitHub tokens
        r"|xox[abprs]-[A-Za-z0-9-]{10,}"                              # Slack tokens
        r"|sk-ant-[A-Za-z0-9_-]{20,}|sk-(?:proj-)?[A-Za-z0-9]{32,}"   # Anthropic and OpenAI keys
        r"|AIza[0-9A-Za-z_-]{35}"                                     # Google API keys
        r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"                        # private key blocks
        r"|eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"  # JWTs
    )),
    ("test-site reference", re.compile(
        r"cloudflareaccess\.com|/cdn-cgi/access|CF_Authorization|pages\.dev|pr-review|\btest[ -]site\b|\blocked site\b",
        re.IGNORECASE)),
]
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+" + AT + r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
# Retina asset names (a name, the at sign, "2x.png") are not addresses.
NOT_EMAIL = re.compile(AT + r"\d+x\.(?:png|jpe?g|webp|gif|svg)$", re.IGNORECASE)


def redact(s: str) -> str:
    return s if len(s) <= 8 else s[:4] + "..." + f"({len(s)} chars)"


def scan_text(root: Path) -> tuple[list[str], int]:
    findings: list[str] = []
    n = 0
    for f in sorted(p for p in root.rglob("*") if p.is_file()):
        n += 1
        if f.suffix.lower() in BINARY_EXT:
            continue
        try:
            text = f.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue
        rel = f.relative_to(root)
        for kind, rx in CHECKS:
            for m in rx.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                findings.append(f"{rel}:{line}: {kind}: {redact(m.group(0))}")
        for m in EMAIL.finditer(text):
            addr = m.group(0)
            if addr.lower() in ALLOWED_EMAILS or NOT_EMAIL.search(addr):
                continue
            line = text.count("\n", 0, m.start()) + 1
            findings.append(f"{rel}:{line}: email address: {redact(addr)}")
    return findings, n


def scan_gitleaks(root: Path) -> list[str] | None:
    if not shutil.which("gitleaks"):
        return None
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "gitleaks.json"
        subprocess.run(["gitleaks", "dir", str(root), "--redact", "--no-banner", "--report-format", "json",
                        "--report-path", str(report)], capture_output=True, text=True)
        if not report.exists():
            return None
        found = json.loads(report.read_text() or "[]")
    return [f"{Path(x['File']).relative_to(root) if x['File'].startswith(str(root)) else x['File']}:{x.get('StartLine')}: "
            f"gitleaks {x.get('RuleID')}" for x in found]


def main(argv: list[str]) -> int:
    root = Path(argv[1] if len(argv) > 1 else "outputs/judges-site").resolve()
    if not root.is_dir():
        print(f"judges-site scan: no build folder at {root.name}; run make judges-site first")
        return 2
    findings, n = scan_text(root)
    gl = scan_gitleaks(root)
    if gl is None:
        print("judges-site scan: gitleaks did not run (install gitleaks 8.x)")
        return 2
    findings += gl
    for line in findings[:40]:
        print("  " + line)
    if len(findings) > 40:
        print(f"  ... and {len(findings) - 40} more")
    status = "PASS" if not findings else "FAIL"
    print(f"judges-site scan: {status}: {n} files, {len(findings)} findings "
          "(local paths, emails other than the two bot addresses, keys or tokens, test-site references, gitleaks)")
    return 0 if not findings else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
