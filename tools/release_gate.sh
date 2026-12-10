#!/bin/bash
# make release-gate: the go-public checks in one command. Publishes nothing, deploys nothing, changes no setting.
#   1. LICENSE is an OSI-approved license the challenge allows (Apache-2.0, MIT, BSD-3-Clause or BSD-2-Clause)
#   2. Dependabot and CodeQL configurations exist (.github/dependabot.yml, .github/workflows/codeql.yml)
#   3. gitleaks over the full history of what would be published (HEAD and every origin branch), findings redacted
#   4. Semgrep (open-source rule packs, metrics off) over the code folders; reviewed false positives in
#      tools/release/semgrep-reviewed.txt (one "path:rule" per line)
#   5. OSV-Scanner over the three lock files (offline database, downloaded first)
#   6. SBOM: make sbom (CycloneDX for the Python environment and both npm trees, then a completeness check)
#   7. judges' copy: make judges-site (static build, then the scan for local paths, emails, keys and test-site references)
#   8. fresh clone of HEAD into a temporary folder, then make setup and make test there
# Steps 3 to 5 use the same commands as the private merge scans. While the blind tests are still sealed, steps 3 and 4
# leave the sealed paths out (SEALED_EXCLUSIONS=1, the default); after the freeze scoring, run with SEALED_EXCLUSIONS=0.
# Prints a pass/fail table and writes it, with every log, to outputs/release-gate/<time>/. Exit 1 if any step fails.
set -u
cd "$(dirname "$0")/.."
ROOT=$PWD
OUT=$ROOT/outputs/release-gate/$(date +%Y%m%dT%H%M%S); mkdir -p "$OUT"
SEALED_EXCLUSIONS=${SEALED_EXCLUSIONS:-1}
SKIP=${GATE_SKIP:-}   # space-separated step numbers to skip (for a quick rerun); a skipped step counts as not passed
COMMIT=$(git rev-parse HEAD)
DIRTY=$([ -z "$(git status --porcelain --untracked-files=no)" ] && echo clean || echo "UNCOMMITTED CHANGES (the clone tests HEAD only)")
ROWS=()
FAILED=0
row() { ROWS+=("| $1 | $2 | $3 |"); [ "$2" = PASS ] || FAILED=1; echo "[$2] $1: $3"; }
skip() { case " $SKIP " in *" $1 "*) row "$2" SKIPPED "skipped by GATE_SKIP"; return 0;; esac; return 1; }

# Sealed-path exclusions, as in the private merge scans (names only; nothing under these paths is read).
# gitleaks splits --log-opts on single spaces, so the list is joined with exactly one space and no leading space: an
# empty item makes git refuse the pathspec and gitleaks then reports "0 commits scanned, no leaks" (the scan never ran).
X='*sealed* *locked* *asof* *retrocast* *fresh_adu* *partc* *montana* *Montana*'
GLX="."; SGX=""
if [ "$SEALED_EXCLUSIONS" = 1 ]; then
  for p in $X; do GLX="$GLX :(exclude,glob)**/$p"; SGX="$SGX --exclude=$p"; done
  GLX="$GLX :(exclude)assumptions :(exclude)validation/retrocasts :(exclude)data/asof :(exclude)validation/fresh_adu"
fi

# 1. License
if ! skip 1 "1. License (OSI-approved, allowed by the rules)"; then
  L=$(python3 - <<'EOF'
import json, re
t = open("LICENSE").read()
kind = ("Apache-2.0" if "Apache License" in t and "Version 2.0" in t else
        "MIT" if "Permission is hereby granted, free of charge" in t else
        "BSD-3-Clause" if "Neither the name" in t and "Redistributions" in t else
        "BSD-2-Clause" if "Redistributions of source code" in t else "unknown")
decl = {json.load(open(p)).get("license") for p in ("package.json", "app/package.json")}
py = re.search(r'^license\s*=\s*(?:\{\s*text\s*=\s*)?"([^"]+)"', open("pyproject.toml").read(), re.M)
decl.add(py.group(1) if py else None)
print(kind, ",".join(sorted(str(d) for d in decl)))
EOF
)
  set -- $L
  if [ "$1" != unknown ] && [ "$2" = "$1" ]; then row "1. License (OSI-approved, allowed by the rules)" PASS "LICENSE is $1; package.json, app/package.json and pyproject.toml declare $2"
  else row "1. License (OSI-approved, allowed by the rules)" FAIL "LICENSE reads as ${1:-?}; declared: ${2:-?}"; fi
fi

# 2. Dependabot and CodeQL
if ! skip 2 "2. Dependabot and CodeQL configs"; then
  ECO=$(grep -cE '^\s*-\s*package-ecosystem:' .github/dependabot.yml 2>/dev/null || echo 0)
  CQ=$(grep -c 'github/codeql-action/analyze' .github/workflows/codeql.yml 2>/dev/null || echo 0)
  TRIG=$(awk '/^on:/{f=1;next} f&&/^[a-z]/{f=0} f&&/^  [a-z_]+:/{sub(":.*","");gsub(" ","");printf "%s ",$0}' .github/workflows/codeql.yml 2>/dev/null)
  if [ "$ECO" -gt 0 ] && [ "$CQ" -gt 0 ]; then
    row "2. Dependabot and CodeQL configs" PASS "dependabot.yml watches $ECO ecosystems; codeql.yml analyzes (triggers now: ${TRIG:-none}; restore push, pull_request and schedule once public)"
  else row "2. Dependabot and CodeQL configs" FAIL "dependabot ecosystems $ECO; codeql analyze steps $CQ"; fi
fi

# 3. gitleaks, full history of what would be published
if ! skip 3 "3. Secret scan, full history (gitleaks)"; then
  gitleaks git . --redact --no-banner --report-format json --report-path "$OUT/gitleaks.json" \
    --log-opts="HEAD --remotes=origin -- $GLX" >"$OUT/gitleaks.log" 2>&1
  LEAKS=$(python3 -c "import json;print(len(json.load(open('$OUT/gitleaks.json'))))" 2>/dev/null || echo ERR)
  NC=$(sed 's/\x1b\[[0-9;]*m//g' "$OUT/gitleaks.log" | grep -oE '[0-9]+ commits scanned' | head -1)
  # A scan that read no commits, or that git refused, is a failure, never a clean result.
  if [ "${NC%% *}" = "" ] || [ "${NC%% *}" = 0 ] || sed 's/\x1b\[[0-9;]*m//g' "$OUT/gitleaks.log" | grep -q ' ERR '; then LEAKS="did not run"; fi
  EX=$([ "$SEALED_EXCLUSIONS" = 1 ] && echo "sealed paths excluded" || echo "no exclusions")
  [ "$LEAKS" = 0 ] && row "3. Secret scan, full history (gitleaks)" PASS "0 secrets; ${NC:-commits scanned: see log}; HEAD and every origin branch; $EX" \
                   || row "3. Secret scan, full history (gitleaks)" FAIL "secrets: $LEAKS; ${NC:-}; $EX; report $OUT/gitleaks.json (redacted)"
fi

# 4. Semgrep
if ! skip 4 "4. Code scan (Semgrep)"; then
  FP=${SEMGREP_FP:-tools/release/semgrep-reviewed.txt}
  DIRS=$(for d in adapters app cli model pipeline scripts tools packages levers parta districts tests; do [ -d "$d" ] && echo "$d"; done)
  semgrep scan --metrics=off --quiet --config p/python --config p/typescript --config p/javascript --config p/react \
    --config p/owasp-top-ten --config p/command-injection --json -o "$OUT/semgrep.json" $SGX --exclude=node_modules \
    --exclude=app/public --exclude=app/dist --exclude='*.json' --exclude='*.yaml' --exclude='*.csv' $DIRS >"$OUT/semgrep.log" 2>&1
  NEW=$(python3 - "$OUT/semgrep.json" "$FP" 2>"$OUT/semgrep-new.txt" <<'EOF'
import json, sys, os
d = json.load(open(sys.argv[1]))
fp = set(open(sys.argv[2]).read().split()) if os.path.exists(sys.argv[2]) else set()
keys = [f"{x['path']}:{x['check_id'].split('.')[-1]}" for x in d["results"]]
new = [k for k in keys if k not in fp]
print(len(keys), len(new)); [print(n, file=sys.stderr) for n in new]
EOF
) || NEW="ERR ERR"
  set -- $NEW
  [ "$2" = 0 ] && row "4. Code scan (Semgrep)" PASS "$1 findings, all in the reviewed list ($FP); 0 new" \
               || row "4. Code scan (Semgrep)" FAIL "$1 findings, $2 new and unreviewed: $OUT/semgrep-new.txt"
fi

# 5. OSV-Scanner
if ! skip 5 "5. Package scan (OSV-Scanner)"; then
  osv-scanner scan --offline-vulnerabilities --download-offline-databases --format json \
    -L uv.lock -L package-lock.json -L app/package-lock.json >"$OUT/osv.json" 2>"$OUT/osv.log"
  read -r VULNS PKGS < <(python3 -c "
import json;d=json.load(open('$OUT/osv.json'))
print(sum(len(p.get('vulnerabilities',[])) for r in d.get('results',[]) for p in r['packages']), sum(len(r['packages']) for r in d.get('results',[])))" 2>/dev/null || echo "ERR ?")
  [ "$VULNS" = 0 ] && row "5. Package scan (OSV-Scanner)" PASS "0 known-vulnerable packages in uv.lock, package-lock.json, app/package-lock.json" \
                   || row "5. Package scan (OSV-Scanner)" FAIL "vulnerabilities: $VULNS; $OUT/osv.json"
fi

# 6. SBOM
if ! skip 6 "6. SBOM (CycloneDX)"; then
  if make sbom >"$OUT/sbom.log" 2>&1; then
    mkdir -p "$OUT/sbom" && cp outputs/sbom/*.json "$OUT/sbom/" 2>/dev/null
    row "6. SBOM (CycloneDX)" PASS "$(ls outputs/sbom/*.cdx.json | wc -l | tr -d ' ') SBOMs generated and checked complete (copies in $OUT/sbom); committed docs/sbom/glassbox.cdx.json is checked current by make test"
  else row "6. SBOM (CycloneDX)" FAIL "make sbom failed: $OUT/sbom.log"; fi
fi

# 7. Judges' copy
if ! skip 7 "7. Judges' copy scan"; then
  if bash tools/judges_site.sh >"$OUT/judges-site.log" 2>&1; then
    row "7. Judges' copy scan" PASS "$(tail -1 "$OUT/judges-site.log" | sed 's/^judges-site scan: PASS: //')"
  else row "7. Judges' copy scan" FAIL "$(tail -1 "$OUT/judges-site.log"); $OUT/judges-site.log"; fi
fi

# 8. Fresh clone, setup and tests
if ! skip 8 "8. Fresh clone: make setup, make test"; then
  TMP=$(mktemp -d "${TMPDIR:-/tmp}/glassbox-gate.XXXXXX")
  trap 'rm -rf "$TMP"' EXIT
  START=$(date +%s)
  if git clone -q --no-local --no-checkout "$(git rev-parse --git-common-dir)" "$TMP/glassbox" >"$OUT/fresh-clone.log" 2>&1 \
     && git -C "$TMP/glassbox" checkout -q "$COMMIT" >>"$OUT/fresh-clone.log" 2>&1 \
     && (cd "$TMP/glassbox" && make setup && make test) >>"$OUT/fresh-clone.log" 2>&1; then
    OK=1; else OK=0; fi
  MIN=$(( ($(date +%s) - START) / 60 ))
  SUM=$(grep -E "^(=+ )?[0-9]+ (passed|failed)|^ℹ (pass|fail) " "$OUT/fresh-clone.log" | sed -E 's/^=+ //; s/ =+$//; s/ in [0-9.]+s.*$//; s/^ℹ //' | tr '\n' ';' | sed 's/;$//; s/;/; /g')
  [ "$OK" = 1 ] && row "8. Fresh clone: make setup, make test" PASS "${MIN} min; $SUM" \
                || row "8. Fresh clone: make setup, make test" FAIL "${MIN} min; ${SUM:-no test summary}; $OUT/fresh-clone.log"
fi

{
  echo "# Release gate"
  echo
  echo "Commit $COMMIT ($DIRTY), $(date '+%Y-%m-%d %H:%M %Z'). Sealed-path exclusions: $([ "$SEALED_EXCLUSIONS" = 1 ] && echo on || echo off)."
  echo
  echo "| Check | Result | Detail |"
  echo "|---|---|---|"
  printf '%s\n' "${ROWS[@]}"
  echo
  echo "Overall: $([ $FAILED = 0 ] && echo PASS || echo FAIL)"
} > "$OUT/summary.md"
echo; cat "$OUT/summary.md"; echo; echo "Logs: $OUT"
exit $FAILED
