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
               "socket", "ssl", "asyncio", "xmlrpc.client", "websocket", "websockets", "pycurl"}
NET_ATTRS = {"urlopen", "urlretrieve", "build_opener", "OpenerDirector", "HTTPConnection", "HTTPSConnection", "create_connection",
             "open_connection", "wrap_socket"}
NET_CLIS = {"curl", "wget", "nc", "ncat", "ftp", "sftp", "scp", "rsync", "ssh", "telnet", "http", "httpie", "uvx", "npx", "pip", "pip3",
            "gh", "npm"}
GIT_NET = {"push", "fetch", "pull", "clone", "ls-remote", "submodule"}
PROC_CALLS = {"subprocess.run", "subprocess.check_output", "subprocess.check_call", "subprocess.call", "subprocess.Popen",
              "subprocess.getoutput", "subprocess.getstatusoutput", "os.system", "os.popen", "os.execv", "os.execvp", "os.spawnv"}
PY_ALLOW = {
    # asserts that pytest blocks sockets (R17); opens nothing
    ("tests/python/test_no_network.py", "socket"),
    ("tests/python/test_no_network.py", "create_connection"),
    # this file's audit-hook test: urlopen is refused by the hook before any connection (and sockets are blocked)
    ("tests/python/test_outbound_guard.py", "urllib.request"),
    ("tests/python/test_outbound_guard.py", "urlopen"),
    # bandwidth tests (D-190): replace urllib's opener with an in-memory fake server; http.client only for its
    # IncompleteRead and HTTPMessage types. Nothing connects (and sockets are blocked)
    ("tests/python/test_bandwidth.py", "urllib.request"),
    ("tests/python/test_bandwidth.py", "http.client"),
    # release archive tests: the same in-memory fake server (urllib's opener replaced); nothing connects
    ("tests/python/test_release_archive.py", "urllib.request"),
    # D-444 TLS test: checks which CA context open_url hands urllib; build_opener is replaced with a function that raises
    # before any request, so nothing connects (and sockets are blocked)
    ("tests/python/test_source_access.py", "ssl"),
    ("tests/python/test_source_access.py", "urllib.request"),
    ("tests/python/test_source_access.py", "build_opener"),
}
# Third-party CLIs run by our Python code: (file, program) -> what it sends. Stated, not changed (not ours to modify).
THIRD_PARTY = {
    ("pipeline/retrocast.py", "uvx"): "OTS_CMD: uvx fetches opentimestamps-client 0.7.2 from PyPI (uv's own agent: uv version, OS, "
                                      "Python; no email); the OpenTimestamps client then sends only a 32-byte SHA-256 digest to the "
                                      "public calendars with User-Agent 'OpenTimestamps-Client/0.7.2' (stamp, upgrade); verify reads a "
                                      "local Bitcoin node if any; no email, no file content",
}
# git commands that reach a remote, by file: (file, git subcommand) -> what goes where. Only the project's own private
# remote (origin); git objects only, no other data.
GIT_REMOTE_ALLOW = {
    ("pipeline/forecast_scores.py", "clone"): "E-202 dry run only (D-538): clones this checkout into a throwaway local folder with "
                                              "the sealed paths left out (git clone of a local path, no remote reached)",
    ("pipeline/prereg_fresh.py", "push"): "pushes the fresh cases' pre-registration commit and its timestamp-proof commit to origin "
                                          "(the private repository), as `pipeline.retrocast timestamp` pushes its tag (D-083)",
    ("pipeline/e189_score.py", "clone"): "dry run only (D-337): clones this checkout into a throwaway local folder (git clone of a "
                                         "local path, no remote reached)",
    ("tools/f2_room_counts.py", "clone"): "E-192 dry run only (D-391): clones this checkout into a throwaway local folder (git clone "
                                          "of a local path, no remote reached)",
    ("pipeline/e193_score.py", "clone"): "dry run only (D-399): clones this checkout into a throwaway local folder (git clone of a "
                                         "local path, no remote reached)",
    ("tools/e194_market_balance.py", "clone"): "E-194 dry run only (D-397): clones this checkout into a throwaway local folder (git "
                                               "clone of a local path, no remote reached)",
    ("pipeline/spokane_score.py", "clone"): "E-196 dry run only (D-418): clones this checkout into a throwaway local folder (git "
                                            "clone of a local path, no remote reached)",
}
# Process calls whose command is built in a variable: each file and what the variable holds (checked by hand, 2026-10-18).
VARIABLE_CMD = {
    "tools/replication_archive.py": "cmd = node cli/run.ts with the state's published run arguments, --data-dir on the archive's own "
                                    "checksummed tables and a local --out-dir (offline rebuild from the archive) (D-536)",
    "tools/spread.py": "cmd = node cli/run.ts with the registry row's own arguments and a local --out-dir (local model runs for the "
                       "spread section; offline) (D-542)",
    "pipeline/fiscal_parts.py": "cmd = node cli/run.ts with the published run's own remake arguments (read from its committed extract), "
                                "--out-dir to the local parts folder, GLASSBOX_LIVE_CACHE off; a local model run, offline; Montana refused (D-545)",
    "tools/offline_record.py": "argv = node cli/run.ts plus the published run's own arguments (read from the committed quantile files), "
                               "run with GLASSBOX_OFFLINE=1 on the committed extracts; the data step is pipeline.run --fixtures (offline) (D-460)",
    "tests/python/test_make_data_offline.py": "python -c wrapper that disables sockets (pytest_socket) and then runs the two make data "
                                              "modules (pipeline.run --fixtures, pipeline.market_signals build), to prove they fetch nothing (D-460)",
    "pipeline/spokane_score.py": "cmd = pipeline.retrocast.run_command: node cli/run.ts on the E-196 as-of folder (offline); downloads "
                                 "only through pipeline.retrocast build and the outcome loader (pipeline.http); the dry run's throwaway "
                                 "clone pushes to its own local bare remote (D-418)",
    "pipeline/e193_score.py": "cmd = node tools/pencils_check.ts --origin O --rows FILE --out FILE (the E-193 layer, offline); the dry "
                              "run's git -C <throwaway clone> commit and push go to its own local bare remote (D-399)",
    "pipeline/e189_score.py": "cmd = git -C <checkout> ... (commit, push to origin with an explicit refspec, push --dry-run; the dry "
                              "run's throwaway clone pushes to its own local bare remote) or uv run python -m pipeline.e189_score / "
                              "pipeline.e189_unlock inside that clone (offline); outcome files through pipeline.http.download (D-337)",
    "pipeline/e189_forecasts.py": "cmd = node cli/run.ts --state S --e189-forecast FILE (the frozen E-189 forecasts; offline)",
    "pipeline/scoring_v4.py": "cmd = node cli/baseline-backtest.ts (D-324 calibration inputs and scored tables; offline)",
    "pipeline/e188_score.py": "cmd = node cli/baseline-backtest.ts or uv run python -m pipeline.e188_pools (D-326 E-188 runs; offline)",
    "pipeline/eval_forecasts.py": "cmd = node cli/baseline-backtest.ts or node cli/turbo-t3*.ts (P0 reproductions of stored scores; offline)",
    "pipeline/k1_e166.py": "cmd = node cli/run.ts (E-166 before and after runs; offline)",
    "pipeline/g2_signals.py": "cmd = node cli/baseline-backtest.ts (champion and drift back-tests) or retrocast.run_command() (offline)",
    "pipeline/e074_mm_retune.py": "cmd = node cli/run.ts with as-of flags (offline model run)",
    "pipeline/e074_rerun.py": "command() = node cli/run.ts --state S --sensitivity skip --e191-mm-rate 0.5; git rev-parse HEAD (D-431 E-074 rerun; offline)",
    "pipeline/e191_uptake.py": "cmd = node cli/run.ts with as-of flags or --state S, optionally --e191-mm-rate R (offline model runs, D-346)",
    "pipeline/e105_anchor.py": "cmd = node cli/baseline-backtest.ts or node cli/run.ts (retrocast.run_command) (offline)",
    "pipeline/e115_centre.py": "cmd = node cli/run.ts (retrocast.run_command, or the headline runs) (offline)",
    "pipeline/litbench.py": "cmd = node cli/run.ts (offline)",
    "tools/judge_sweep.py": "cmd = node cli/run.ts with lever and bill flags (D-236 judge sweep grid; offline)",
    "pipeline/economy_conditions.py": "args = node cli/run.ts --economy ... (offline headline and masked-state checks, E-134)",
    "pipeline/e117_family.py": "cmd = retrocast.run_command() or node cli/run.ts headlines (offline)",
    "pipeline/e119_lots.py": "cmd = node cli/run.ts headlines or retrocast.run_command() + --lot-state-pooling (offline)",
    "pipeline/e136_taxins.py": "cmd = retrocast.run_command() (the six tuning retrocasts as of their dates; offline)",
    "pipeline/e120_metro.py": "cmd = node cli/baseline-backtest.ts, retrocast.run_command() + --baseline-metro or node cli/run.ts "
                              "(offline); its OMB/Census CBSA delineation fetch uses pipeline.http.download",
    "pipeline/e121_price_cost.py": "cmd = node cli/baseline-backtest.ts, retrocast.run_command() + --baseline-cycle-drift or node "
                                   "cli/run.ts (offline)",
    "pipeline/e130_cycle_retest.py": "cmd = retrocast.run_command() + --baseline-cycle-drift, or node cli/run.ts headlines (offline); "
                                     "back-tests via e121_price_cost.backtest; no download (reuses E-121's fetched files)",
    "pipeline/stress_lockin.py": "cmd = node cli/run.ts with or without --stress-lockin (offline model runs, D-165)",
    "pipeline/e123_rental_vacancy.py": "cmd = node cli/baseline-backtest.ts (back-test and E-058 benchmark runs), retrocast.run_command() or node cli/run.ts headlines (offline); "
                                        "make humming and python -m pipeline.humming in a shadow tree (offline, local files); its HVS files are fetched through pipeline.http",
    "pipeline/e139_h1b.py": "cmd = node cli/baseline-backtest.ts (back-test and E-058 benchmark runs) or retrocast.run_command() + --baseline-cycle-drift (offline); "
                            "make humming and python -m pipeline.humming in a shadow tree (offline); its DOL and Census files are fetched through pipeline.http.download",
    "pipeline/e137_cycle.py": "cmd = node cli/baseline-backtest.ts --metro-first (state-first back-test and E-058 benchmark runs) (offline); "
                              "no download (reads the E-137 stage 1 files)",
    "pipeline/e142_not_started.py": "cmd = node cli/baseline-backtest.ts --cycle-drift (back-test and E-058 benchmark runs), retrocast.run_command() "
                                     "+ --baseline-cycle-drift or node cli/run.ts headlines (offline); its one Census file is fetched through pipeline.http.download",
    "pipeline/sentiment/tracka.py": "cmd = node cli/baseline-backtest.ts --short-rows [--cycle-drift] (local back-test, no network), retrocast.run_command() (node cli/run.ts, local)",
    "pipeline/e143_level.py": "cmd = node cli/baseline-backtest.ts --cycle-drift (level shape) via e141_mom_drift.backtest, retrocast.run_command() "
                              "+ --baseline-cycle-drift or node cli/run.ts headlines (offline); no download",
    "pipeline/noise_placebo.py": "cmd = retrocast.run_command() + --baseline-cycle-drift (placebo retrocasts, offline); back-tests via "
                                 "e141_mom_drift.backtest; no download",
    "pipeline/e141_mom_drift.py": "cmd = node cli/baseline-backtest.ts --cycle-drift (back-test and E-058 benchmark runs), retrocast.run_command() "
                                  "+ --baseline-cycle-drift or node cli/run.ts headlines (offline); no download (reads E-137's committed signals)",
    "pipeline/e152_lumpy.py": "cmd = node cli/baseline-backtest.ts (--split-5plus), retrocast.run_command() + --baseline-split, or node cli/run.ts "
                              "headlines (offline); git show of a committed file; no download",
    "pipeline/e133_centred.py": "cmd = retrocast.run_command() + --baseline-cycle-drift, or node cli/run.ts headlines (offline); "
                                "back-tests via e121_price_cost.backtest; no download (reuses the E-121 and E-123 signals)",
    "pipeline/e122_migration.py": "cmd = node cli/baseline-backtest.ts, retrocast.run_command() or node cli/run.ts (offline); its Census "
                                  "and IRS fetches use pipeline.http.download",
    "pipeline/retrocast.py": "c = run_command() (node cli/run.ts, offline); _run(cmd) runs git (local commands) and OTS_CMD, the listed third-party client",
    "pipeline/retrocast_quantiles.py": "c = the prereg's 'node cli/run.ts ...' reproduce command, run in a git-archive copy (offline)",
    "districts/profile.py": "python -c timing wrapper (resource + subprocess.run(argv)) around python -m districts.build, which fetches through pipeline.http",
    "validation/experiments/e085/collect_runs.py": "args = node cli/run.ts (offline)",
    "tools/rules_check.py": "cmd = gitleaks git/dir scan of the checkout (local)",
    "pipeline/brief_runs.py": "cmd = node cli/run.ts for the brief runs and lever pins (offline model runs, D-170)",
    "pipeline/briefs.py": "cmd = a local Chromium build printing a local HTML file to PDF, with background networking, "
                          "component updates and sync disabled (D-170)",
}
# Scope the replay exceptions to one use of each reviewed call. A second variable command in the same
# file must still be reviewed. Whitespace and quote style do not affect the syntax comparison.
OFFLINE_CALLS = {
    # uv run --frozen with pipeline.run --fixtures or node cli/run.ts from COMMANDS. UV_OFFLINE and GLASSBOX_OFFLINE are set.
    "tools/rehearse_offline.py": {
        "subprocess.run(args, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT)",
    },
    # command(s) constructs node cli/run.ts with a checked state, local tables and output. environment() blocks network access.
    "tools/replay_national.py": {
        "subprocess.run(argv, cwd=work, env=environment(), stdout=log, stderr=subprocess.STDOUT)",
    },
    # plan() builds node cli/run.ts from BILLS and checks both references. national.environment() loads no-network.ts.
    "tools/replay_proposals.py": {
        "subprocess.run(state['model_command'].split(), env=national.environment(), cwd=work, stdout=log, stderr=subprocess.STDOUT)",
    },
    # node with no-network.ts, argv(label) from CASES, fixed report flags and local fixture folders.
    "tools/sb1346_audit.py": {
        "subprocess.run(cmd, cwd=ROOT, env=env, check=True, stdout=subprocess.DEVNULL)",
    },
    # cmd runs the local walk test and report under Node with no-network.ts and GLASSBOX_OFFLINE.
    "tools/validate_current.py": {
        "subprocess.run(cmd + ['--test', 'tools/baseline_replay/walk.test.mjs'], check=True, **args)",
        "subprocess.check_output(cmd + ['tools/baseline_replay/walk.mjs'], **args)",
    },
    # node loads no-network.ts for both local trend scripts. The only variable operands are local file paths.
    "tools/verify_release.py": {
        "subprocess.run(node + ['tools/baseline_replay/national.mjs', str(archive)], cwd=ROOT, env=env, stdout=dest, check=True)",
        "subprocess.check_output(node + ['tools/baseline_replay/national_report.mjs', str(out / 'history.json')], cwd=ROOT, env=env)",
    },
}
# Shell, Makefile and CI: third-party tools that reach the network, and what they send (not ours to modify).
SHELL_THIRD_PARTY = {
    "Makefile": "uv sync --frozen (PyPI, uv's agent) and npm ci (npm registry, npm's agent): pinned lockfiles; make sbom: uvx "
                "cyclonedx-bom and npx @cyclonedx/cyclonedx-npm, pinned versions (PyPI / npm registry, the tools' own agents); no email",
    ".github/workflows/ci.yml": "GitHub actions (checkout, setup-node, setup-uv, upload-artifact; GitHub's runner); the SBOM tools run "
                                "through make sbom (see Makefile); no email",
    ".github/workflows/codeql.yml": "gh api repos/<repo> (GitHub API with the job token; gh's agent); no email",
}
SHELL_TOOLS = re.compile(r"(?<![\w.-])(uv sync|uvx|npm ci|npm install|npx --yes|npx -y|gh api|pip install|uses: actions/)")
# TypeScript/JavaScript: browser or Node network calls. Each allowed file, why, and how many calls it may hold.
TS_NET = re.compile(r"\bfetch\s*\(|XMLHttpRequest|sendBeacon|new\s+WebSocket|new\s+EventSource|\baxios\b|\bundici\b"
                    r"""|from\s+["'](?:node:)?(?:http|https|net|tls|dgram|http2)["']|require\(\s*["'](?:node:)?(?:http|https|net|tls|http2)["']\s*\)"""
                    r"""|import\(\s*["'](?:node:)?(?:http|https|net|tls|dgram|http2)["']\s*\)""")
TS_ALLOW = {
    "tests/app/record-lane.test.ts": ("names sendBeacon only to assert the record pages never send anything", None),
    "app/public/sw.js": ("offline mode: the service worker passes through GET requests for the app's own origin and path only "
                         "(it returns early for any other origin), caching each reply for offline use; no custom headers, no telemetry", ["fetch(", "fetch("]),
    "tests/app/offline.test.ts": ("names sendBeacon only to assert the offline worker never sends anything", None),
    "app/lib/loader.ts": ("fetchReader: the app reads its own static bundle from its own origin (BASE_URL/fixtures/...), no custom "
                          "headers; the browser sets its own agent; no telemetry", ["fetch("]),
    "app/src/components/MarketContext.tsx": ("the market context tab reads its own static file (BASE_URL/pulse/pulse.json) from its own origin, "
                                             "once per page, no custom headers, no telemetry (D-193)", ["fetch("]),
    "tools/f5_live_check.ts": ("D-412 live check: talks only to a headless Chromium's DevTools port on 127.0.0.1 (two fetch calls and "
                               "one WebSocket) and loads the app from a local address it refuses otherwise; no outside host", ["fetch(", "fetch(", "new WebSocket"]),
    "tests/model/no-network.test.ts": ("asserts that fetch is blocked in the model tests", None),
    "tests/model/no-network.ts": ("imports node:net and node:tls only to replace their connect functions with ones that throw (R17)", None),
    "packages/law/tests/no-network.ts": ("the law package's copy of tests/model/no-network.ts: replaces connect functions with ones that throw (R17, D-186)", None),
    "packages/lenses/tests/no-network.ts": ("the lenses package's copy of tests/model/no-network.ts: replaces connect functions with ones that throw (R17, D-237)", None),
}
SHELL_NET = re.compile(r"(?<![\w.-])(curl|wget)(?![\w.-])")


def _files() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True,
                         check=True).stdout.decode().split("\0")
    return sorted({f for f in out if f and not f.startswith(("node_modules/", "app/node_modules/", "data/", "app/dist/"))
                   and (ROOT / f).is_file()})


FILES = _files()
PY = [f for f in FILES if f.endswith(".py")]
TS = [f for f in FILES if f.endswith((".ts", ".tsx", ".js", ".mjs", ".cjs", ".jsx")) and not f.endswith(".d.ts")]
HTML = [f for f in FILES if f.startswith("app/") and f.endswith(".html")]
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


def _aliases(tree: ast.AST) -> dict[str, str]:
    """Local name -> dotted module path, for `import x as y` and `from x import y as z`."""
    al = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                al[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(n, ast.ImportFrom) and n.module:
            for a in n.names:
                al[a.asname or a.name] = f"{n.module}.{a.name}"
    return al


def _resolve(name: str, al: dict[str, str]) -> str:
    head, _, rest = name.partition(".")
    base = al.get(head, head)
    return f"{base}.{rest}" if rest else base


def _consts(tree: ast.Module) -> dict[str, ast.AST]:
    """Module-level NAME = <tuple/list/str literal> (to resolve commands such as OTS_CMD)."""
    out = {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) \
                and isinstance(n.value, (ast.Tuple, ast.List, ast.Constant)):
            out[n.targets[0].id] = n.value
    return out


def _argv(a0: ast.AST, consts: dict[str, ast.AST]) -> list[str | None] | None:
    """Leading argv words as strings (None for a word that is not a literal); None if the command is not resolvable."""
    if isinstance(a0, ast.Name) and a0.id in consts:
        a0 = consts[a0.id]
    if isinstance(a0, ast.Constant) and isinstance(a0.value, str):
        return a0.value.split()
    if not isinstance(a0, (ast.List, ast.Tuple)):
        return None
    words: list[str | None] = []
    for e in a0.elts:
        if isinstance(e, ast.Starred) and isinstance(e.value, ast.Name) and isinstance(consts.get(e.value.id), (ast.Tuple, ast.List)):
            words += [x.value if isinstance(x, ast.Constant) else None for x in consts[e.value.id].elts]
        elif isinstance(e, ast.Constant) and isinstance(e.value, str):
            words.append(e.value)
        elif _dotted(e) == "sys.executable":
            words.append("python")
        else:
            words.append(None)
    return words


def _py_findings(rel: str, src: str) -> list[str]:
    tree = ast.parse(src, filename=rel)
    al, consts = _aliases(tree), _consts(tree)
    found = []
    is_test = rel.startswith("tests/")
    offline_calls = {ast.dump(ast.parse(call, mode="eval").body) for call in OFFLINE_CALLS.get(rel, ())}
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
        if isinstance(n, ast.Name) and _resolve(n.id, al).rsplit(".", 1)[-1] in NET_ATTRS and n.id in al:
            found.append(f"{rel}:{n.lineno}: {n.id} = {al[n.id]} (outbound calls go through {HELPER})")
        if isinstance(n, ast.Call):
            name = _resolve(_dotted(n.func), al)
            arg0 = n.args[0] if n.args else None
            if name in ("importlib.import_module", "__import__", "import_module") and isinstance(arg0, ast.Constant) \
                    and str(arg0.value) in NET_MODULES:
                found.append(f"{rel}:{n.lineno}: dynamic import of {arg0.value}")
            if name == "getattr" and len(n.args) > 1 and isinstance(n.args[1], ast.Constant) and n.args[1].value in NET_ATTRS:
                found.append(f"{rel}:{n.lineno}: getattr(..., {n.args[1].value!r})")
            if name.rsplit(".", 1)[-1].startswith(("read_", "scan_")) and isinstance(arg0, ast.Constant) \
                    and str(arg0.value).startswith(("http://", "https://", "ftp://")):
                found.append(f"{rel}:{n.lineno}: {name} reads a URL directly (fetch through {HELPER})")
            if name in PROC_CALLS and arg0 is not None:
                words = _argv(arg0, consts)
                prog = Path(words[0]).name if words and words[0] else None
                if prog is None:
                    if offline_calls and (signature := ast.dump(n)) in offline_calls:
                        offline_calls.remove(signature)
                    elif rel not in VARIABLE_CMD and not is_test:
                        found.append(f"{rel}:{n.lineno}: {name} with a command that is not a literal (list it in VARIABLE_CMD with a reason)")
                elif prog in NET_CLIS and (rel, prog) not in THIRD_PARTY:
                    found.append(f"{rel}:{n.lineno}: runs {prog} (outbound calls go through {HELPER}, or list a third-party client)")
                elif prog == "git" and len(words) > 1 and words[1] in GIT_NET and (rel, words[1]) not in GIT_REMOTE_ALLOW:
                    found.append(f"{rel}:{n.lineno}: runs git {words[1]}")
                elif prog in ("python", "python3") and "-c" in words and rel not in VARIABLE_CMD:
                    found.append(f"{rel}:{n.lineno}: runs python -c (inline code the scan cannot see)")
            for k in n.keywords:
                if k.arg == "headers" and not is_test:
                    found.append(f"{rel}:{n.lineno}: {name}(headers=...) (headers come from {HELPER}; pass extra_headers)")
            # settings that could carry an address or an agent (the old GLASSBOX_CONTACT_EMAIL path)
            if name in ("os.environ.get", "os.getenv", "environ.get", "getenv") and isinstance(arg0, ast.Constant) \
                    and re.search(r"MAIL|CONTACT|AGENT|_UA\b", str(arg0.value), re.I) and not is_test:
                found.append(f"{rel}:{n.lineno}: reads setting {arg0.value}")
        if isinstance(n, ast.Subscript) and _dotted(n.value) in ("os.environ", "environ") and isinstance(n.slice, ast.Constant) \
                and re.search(r"MAIL|CONTACT|AGENT|_UA\b", str(n.slice.value), re.I) and not is_test:
            found.append(f"{rel}:{n.lineno}: reads setting {n.slice.value}")
        if isinstance(n, ast.Dict) and not is_test:
            for k in n.keys:
                if isinstance(k, ast.Constant) and isinstance(k.value, str) and k.value.lower() == "user-agent":
                    found.append(f"{rel}:{n.lineno}: hand-written {k.value} header (set by {HELPER} only)")
        if isinstance(n, ast.Constant) and isinstance(n.value, (str, bytes)) and not is_test \
                and EMAIL.search(n.value if isinstance(n.value, str) else n.value.decode("latin-1")):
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


def test_offline_replay_exceptions_are_call_specific():
    for rel, calls in OFFLINE_CALLS.items():
        assert rel not in VARIABLE_CMD
        for call in calls:
            src = "import subprocess\n" + call + "\n"
            assert not _py_findings(rel, src)
            assert _py_findings(rel, src + call)
            assert _py_findings(rel, src + "subprocess.run(other_command)")
            assert _py_findings(rel, src + "subprocess.run(['curl', address])")
            assert _py_findings(rel, "import subprocess\n" + call[:-1] + ", shell=True)")


def test_the_helper_is_the_only_opener_and_always_sends_the_project_agent():
    src = (ROOT / HELPER).read_text()
    assert src.count("urllib.request.urlopen(") == 1 and src.count(".open(req") == 1  # open_url, the one place
    assert "def download(" in src and "open_url(url, timeout=timeout_s" in src  # download goes through open_url
    # bandwidth protection (D-190) sits in open_url, before the one opener call, so every path inherits it
    body = src[src.index("def open_url("):src.index("def _content_length(")]
    assert body.index("meter.gate(url, src)") < body.index("meter.acquire(url)") < body.index("urllib.request.urlopen(")
    assert "return _Metered(resp, url, src, meter, release)" in body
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
        "from urllib.request import urlopen as fetch\nfetch('https://x')": "urlopen",
        "import urllib\nurllib.request.OpenerDirector().open('https://x')": "OpenerDirector",
        "import importlib\nimportlib.import_module('urllib.request')": "dynamic import",
        "__import__('http.client')": "dynamic import",
        "import urllib\ngetattr(urllib.request, 'urlopen')": "getattr",
        "import asyncio": "asyncio",
        "import polars as pl\npl.read_csv('https://x/y.csv')": "reads a URL",
        "import requests": "requests",
        "from http.client import HTTPSConnection": "http.client",
        "import subprocess\nsubprocess.run(['curl', '-o', 'f', 'https://x'])": "runs curl",
        "import subprocess as sp\nsp.run(['wget', 'https://x'])": "runs wget",
        "from subprocess import run\nrun(['curl', 'https://x'])": "runs curl",
        "import subprocess\nc = ['curl']\nsubprocess.run(c)": "runs curl",
        "import subprocess\ndef f(c):\n    subprocess.run(c)": "not a literal",
        "import subprocess\nCMD = ('uvx', 'thing')\nsubprocess.run([*CMD, 'x'])": "runs uvx",
        "import subprocess\nsubprocess.run(['git', 'push', 'origin'])": "git push",
        "import subprocess, sys\nsubprocess.run([sys.executable, '-c', 'import urllib.request'])": "python -c",
        "import os\nos.system('wget https://x')": "runs wget",
        "f(u, headers={'Accept': '*/*'})": "headers=",
        "h = {'User-Agent': 'me'}": "hand-written",
        "import os\nos.environ.get('GLASSBOX_CONTACT_EMAIL')": "reads setting",
        "import os\nos.getenv('GLASSBOX_USER_AGENT')": "reads setting",
        f"x = 'someone{AT}example.org'": "email-like",
        f"x = b'someone{AT}example.org'": "email-like",
    }
    for src, want in bad.items():
        assert any(want in f for f in _py_findings("pipeline/x.py", src)), src
    assert not _py_findings("pipeline/x.py", "import subprocess\nsubprocess.run(['node', 'cli/run.ts'])\nsubprocess.run(['git', 'rev-parse', 'HEAD'])")


def test_typescript_and_app_make_no_other_outbound_calls():
    found = []
    for rel in TS:
        text = (ROOT / rel).read_text(errors="ignore")
        hits = [m.group(0) for m in TS_NET.finditer(text)]
        allowed = TS_ALLOW.get(rel)
        if allowed is None:
            found += [f"{rel}: {h}" for h in hits]
        elif allowed[1] is not None:
            # the allowed calls exactly, nothing more (comments may name fetch in prose: they are stripped first)
            code = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
            if sorted(m.group(0) for m in TS_NET.finditer(code)) != sorted(allowed[1]):
                found.append(f"{rel}: network calls {sorted(m.group(0) for m in TS_NET.finditer(code))}, allowed {allowed[1]}")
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
    assert HTML and "app/index.html" in HTML
    for f in HTML:  # every page loads only its own files: no external script, style, image or frame
        html = (ROOT / f).read_text()
        assert not re.search(r"""(?:src|href)\s*=\s*["'](?:https?:)?//""", html), f
        assert "googletagmanager" not in html and "gtag(" not in html, f


def test_shell_makefile_and_ci_downloads_send_the_project_agent():
    found = []
    for rel in SHELL:
        for i, line in enumerate((ROOT / rel).read_text(errors="ignore").splitlines(), 1):
            code = "" if line.lstrip().startswith("#") else re.sub(r"\s#\s.*$", "", line)
            if SHELL_NET.search(code):
                if f'-A "{http.USER_AGENT}"' not in code:
                    found.append(f"{rel}:{i}: {code.strip()[:80]} (curl/wget must pass -A with the project agent)")
                if re.search(r"""(?:-H|--header)\s+["']?\s*(?:user-agent|from)\s*:""", code, re.I) or "--user-agent" in code:
                    found.append(f"{rel}:{i}: a second User-Agent or From header")
            if SHELL_TOOLS.search(code) and rel not in SHELL_THIRD_PARTY:
                found.append(f"{rel}:{i}: {SHELL_TOOLS.search(code).group(0)} (list the third-party tool with what it sends)")
            if EMAIL.search(code):
                found.append(f"{rel}:{i}: email-like value")
    assert not found, "\n".join(found)


def test_third_party_clients_are_listed():
    """Every module-level command constant that starts with a networked CLI is listed with what it sends; the
    OpenTimestamps command resolves through the scanner's own argv logic."""
    listed = set()
    for rel in PY:
        tree = ast.parse((ROOT / rel).read_text(errors="ignore"))
        for name, node in _consts(tree).items():
            words = _argv(node, {}) if isinstance(node, (ast.Tuple, ast.List)) else None
            if words and words[0] and Path(words[0]).name in NET_CLIS:
                assert (rel, Path(words[0]).name) in THIRD_PARTY, f"{rel}: {name} runs {words[0]}: list it with what it sends"
                listed.add((rel, Path(words[0]).name))
    assert listed == set(THIRD_PARTY)
    from pipeline import retrocast
    assert retrocast.OTS_CMD == ("uvx", "--from", "opentimestamps-client==0.7.2", "ots")


def test_runtime_audit_hook_refuses_requests_outside_the_helper():
    """pipeline/http.py installs an audit hook: a urllib request in this process without the project agent, or with an
    email-like header, raises before any connection (sockets are blocked in tests anyway, R17)."""
    import urllib.request

    with pytest.raises(RuntimeError, match="project User-Agent"):
        urllib.request.urlopen("https://example.org/", timeout=1)
    with pytest.raises(RuntimeError, match="project User-Agent"):
        urllib.request.urlopen(urllib.request.Request("https://example.org/", headers={"User-Agent": "other"}), timeout=1)
    with pytest.raises(RuntimeError, match="email-like"):
        urllib.request.urlopen(urllib.request.Request("https://example.org/", headers={"User-Agent": http.USER_AGENT,
                                                                                    "X-Contact": f"a{AT}b.org"}), timeout=1)
