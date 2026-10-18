"""Outbound-request guard (Paul, 2026-10-18: "confirm the new no-email-in-headers guard covers every outbound request
path, not just the IRS fetch"). Extends test_pipeline.py::test_every_request_header_comes_from_the_shared_user_agent.

Every outbound call site in code we control must go through pipeline/http.py (download, request, open_url,
fetch_bytes), which always sends the project User-Agent and refuses email-like header values; and no header value,
string literal or settings read anywhere in our code may carry an email address. The scan covers every tracked (or
new, not ignored) Python, TypeScript/JavaScript, shell, Makefile and CI file. Allowlists name each exception and why.
"""

from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path

import pytest

from pipeline import http

ROOT = Path(__file__).resolve().parents[2]
AT = "@"  # built at runtime: no literal address in the repo (R5)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+" + AT + r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
HELPER = "pipeline/http.py"

# Python: modules that open connections. Only pipeline/http.py may import them.
NET_MODULES = {"requests", "httpx", "aiohttp", "urllib3", "http.client", "urllib.request", "ftplib", "smtplib", "telnetlib",
               "socket", "websocket", "websockets", "pycurl"}
NET_ATTRS = {"urlopen", "urlretrieve", "build_opener", "HTTPConnection", "HTTPSConnection", "create_connection"}
NET_CLIS = {"curl", "wget", "nc", "ncat", "ftp", "sftp", "scp", "rsync", "ssh", "telnet", "http", "httpie"}
PY_ALLOW = {
    # asserts that pytest blocks sockets (R17); opens nothing
    ("tests/python/test_no_network.py", "socket"),
    ("tests/python/test_no_network.py", "create_connection"),
}
# Third-party CLIs run by our code; what they send is stated, not changed (they are not ours to modify).
THIRD_PARTY = {
    "pipeline/retrocast.py": "OTS_CMD: uvx (fetches opentimestamps-client 0.7.2 from PyPI with uv's own agent) and the OpenTimestamps "
                             "client, which sends only a 32-byte SHA-256 digest to the public calendars with User-Agent "
                             "'OpenTimestamps-Client/0.7.2'; no email, no file content",
}
# TypeScript/JavaScript: browser or Node network calls. Each allowed file and why.
TS_NET = re.compile(r"\bfetch\s*\(|XMLHttpRequest|sendBeacon|new\s+WebSocket|new\s+EventSource|\baxios\b|\bundici\b"
                    r"""|from\s+["'](?:node:)?(?:http|https|net|tls|dgram|http2)["']|require\(\s*["'](?:node:)?(?:http|https|net|tls|http2)["']\s*\)""")
TS_ALLOW = {
    "app/lib/loader.ts": "fetchReader: the app reads its own static bundle from its own origin (BASE_URL/fixtures/...), no custom headers; "
                         "the browser sets its own agent; no telemetry",
    "tests/model/no-network.test.ts": "asserts that fetch is blocked in the model tests",
    "tests/model/no-network.ts": "imports node:net and node:tls only to replace their connect functions with ones that throw (R17)",
}
SHELL_NET = re.compile(r"(?<![\w.-])(curl|wget)(?![\w.-])")


def _files() -> list[str]:
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True,
                         check=True).stdout.split()
    return sorted({f for f in out if not f.startswith(("node_modules/", "app/node_modules/", "data/")) and (ROOT / f).is_file()})


FILES = _files()
PY = [f for f in FILES if f.endswith(".py")]
TS = [f for f in FILES if f.endswith((".ts", ".tsx", ".js", ".mjs", ".cjs", ".jsx")) and not f.endswith(".d.ts")]
SHELL = [f for f in FILES if f.endswith((".sh", ".yml", ".yaml")) and (f.startswith((".github/", "scripts/", ".githooks/")) or f.endswith(".sh"))
         or f in ("Makefile", ".githooks/pre-commit", ".githooks/commit-msg")]


def _dotted(n: ast.AST) -> str:
    parts = []
    while isinstance(n, ast.Attribute):
        parts.append(n.attr)
        n = n.value
    if isinstance(n, ast.Name):
        parts.append(n.id)
    return ".".join(reversed(parts))


def _py_findings(rel: str, src: str) -> list[str]:
    tree = ast.parse(src, filename=rel)
    found = []
    is_test = rel.startswith("tests/")
    for n in ast.walk(tree):
        mods = []
        if isinstance(n, ast.Import):
            mods = [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods = [n.module] + [f"{n.module}.{a.name}" for a in n.names]
        for m in mods:
            if m in NET_MODULES and (rel, m) not in PY_ALLOW:
                found.append(f"{rel}:{n.lineno}: imports {m} (outbound calls go through {HELPER})")
        if isinstance(n, ast.Attribute) and n.attr in NET_ATTRS and (rel, n.attr) not in PY_ALLOW:
            found.append(f"{rel}:{n.lineno}: {_dotted(n)} (outbound calls go through {HELPER})")
        if isinstance(n, ast.Call):
            name = _dotted(n.func)
            if name.split(".")[0] in ("subprocess", "os") and n.args:
                a0 = n.args[0]
                first = None
                if isinstance(a0, (ast.List, ast.Tuple)) and a0.elts and isinstance(a0.elts[0], ast.Constant):
                    first = a0.elts[0].value
                elif isinstance(a0, ast.Constant) and isinstance(a0.value, str):
                    first = a0.value.split()[0] if a0.value.split() else None
                if isinstance(first, str) and Path(first).name in NET_CLIS:
                    found.append(f"{rel}:{n.lineno}: runs {first} (outbound calls go through {HELPER})")
            for k in n.keywords:
                if k.arg == "headers" and not is_test:
                    found.append(f"{rel}:{n.lineno}: {name}(headers=...) (headers come from {HELPER}; pass extra_headers)")
            # settings that could carry an address (the old GLASSBOX_CONTACT_EMAIL path)
            if name in ("os.environ.get", "os.getenv", "environ.get", "getenv") and n.args and isinstance(n.args[0], ast.Constant) \
                    and re.search(r"MAIL|CONTACT", str(n.args[0].value), re.I) and not is_test:
                found.append(f"{rel}:{n.lineno}: reads setting {n.args[0].value}")
        if isinstance(n, ast.Subscript) and _dotted(n.value) in ("os.environ", "environ") and isinstance(n.slice, ast.Constant) \
                and re.search(r"MAIL|CONTACT", str(n.slice.value), re.I) and not is_test:
            found.append(f"{rel}:{n.lineno}: reads setting {n.slice.value}")
        if isinstance(n, ast.Dict) and not is_test:
            for k in n.keys:
                if isinstance(k, ast.Constant) and isinstance(k.value, str) and k.value.lower() == "user-agent":
                    found.append(f"{rel}:{n.lineno}: hand-written {k.value} header (set by {HELPER} only)")
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and not is_test and EMAIL.search(n.value):
            found.append(f"{rel}:{n.lineno}: email-like literal")
    return found


def test_scan_covers_the_code():
    assert HELPER in PY and "adapters/national/usfs_wildfire.py" in PY and "app/lib/loader.ts" in TS
    assert ".github/workflows/ci.yml" in SHELL and "Makefile" in SHELL and "scripts/setup.sh" in SHELL


def test_every_python_outbound_call_uses_the_shared_helper():
    found = []
    for rel in PY:
        if rel == HELPER:
            continue
        found += _py_findings(rel, (ROOT / rel).read_text(errors="ignore"))
    assert not found, "\n".join(found)


def test_the_helper_is_the_only_opener_and_always_sends_the_project_agent():
    src = (ROOT / HELPER).read_text()
    assert src.count("urllib.request.urlopen(") == 1 and src.count(".open(req") == 1  # open_url, the one place
    assert "def download(" in src and "open_url(url, timeout=timeout_s" in src  # download goes through open_url
    h = http.headers({"Range": "bytes=0-0", "Content-Type": "application/json"})
    assert h["User-Agent"] == http.USER_AGENT and AT not in h["User-Agent"]
    req = http.request("https://example.org/x", extra_headers={"Range": "bytes=0-0"})
    assert req.get_header("User-agent") == http.USER_AGENT


@pytest.mark.parametrize("extra", [{"User-Agent": "someone else"}, {"user-agent": "x"}, {"From": "x"},
                                   {"X-Contact": f"someone{AT}example.org"}, {"Referer": f"mailto:a.b{AT}c.co.uk"}])
def test_the_helper_refuses_agent_overrides_and_email_values(extra):
    with pytest.raises(ValueError):
        http.headers(extra)


def test_finder_catches_each_kind_of_bypass():
    """The scan itself is tested: each bypass pattern is reported."""
    bad = {
        "import urllib.request\nurllib.request.urlopen('https://x')": "urllib.request",
        "import urllib\nurllib.request.urlretrieve('https://x', 'f')": "urlretrieve",
        "import requests": "requests",
        "from http.client import HTTPSConnection": "http.client",
        "import subprocess\nsubprocess.run(['curl', '-o', 'f', 'https://x'])": "runs curl",
        "import os\nos.system('wget https://x')": "runs wget",
        "f(u, headers={'Accept': '*/*'})": "headers=",
        "h = {'User-Agent': 'me'}": "hand-written",
        "import os\nos.environ.get('GLASSBOX_CONTACT_EMAIL')": "reads setting",
        f"x = 'someone{AT}example.org'": "email-like",
    }
    for src, want in bad.items():
        assert any(want in f for f in _py_findings("pipeline/x.py", src)), src


def test_typescript_and_app_make_no_other_outbound_calls():
    found = []
    for rel in TS:
        text = (ROOT / rel).read_text(errors="ignore")
        if rel not in TS_ALLOW:
            found += [f"{rel}:{text[:m.start()].count(chr(10)) + 1}: {m.group(0)}" for m in TS_NET.finditer(text)]
        if not rel.startswith("tests/"):
            found += [f"{rel}: email-like literal" for _ in EMAIL.finditer(text)]
            found += [f"{rel}: User-Agent header" for _ in re.finditer(r"""["']user-agent["']""", text, re.I)]
    assert not found, "\n".join(found)
    loader = (ROOT / "app/lib/loader.ts").read_text()
    assert loader.count("await fetch(") == 1 and "headers" not in loader  # one same-origin fetch, no custom headers
    gate = (ROOT / "app/src/components/BundleGate.tsx").read_text()
    assert "BUNDLE_URL = `${import.meta.env.BASE_URL}" in gate  # the bundle comes from the app's own origin


def test_app_has_no_telemetry():
    pkgs = (ROOT / "app/package.json").read_text().lower()
    for t in ("sentry", "posthog", "plausible", "mixpanel", "segment", "amplitude", "datadog", "google-analytics", "gtag", "hotjar"):
        assert t not in pkgs, t
    src = "\n".join((ROOT / f).read_text(errors="ignore") for f in TS if f.startswith("app/"))
    assert "gtag(" not in src and "dataLayer" not in src and "sendBeacon" not in src
    html = (ROOT / "app/index.html").read_text()
    assert "<script src=\"http" not in html and "googletagmanager" not in html


def test_shell_makefile_and_ci_downloads_send_the_project_agent():
    found = []
    for rel in SHELL:
        for i, line in enumerate((ROOT / rel).read_text(errors="ignore").splitlines(), 1):
            code = line.split("#", 1)[0] if not line.lstrip().startswith("#") else ""
            if SHELL_NET.search(code) and f'-A "{http.USER_AGENT}"' not in code:
                found.append(f"{rel}:{i}: {code.strip()[:80]} (curl/wget must pass -A with the project agent)")
            if EMAIL.search(code):
                found.append(f"{rel}:{i}: email-like value")
    assert not found, "\n".join(found)


def test_third_party_clients_are_listed():
    from pipeline import retrocast
    assert retrocast.OTS_CMD == ("uvx", "--from", "opentimestamps-client==0.7.2", "ots") and set(THIRD_PARTY) == {"pipeline/retrocast.py"}
