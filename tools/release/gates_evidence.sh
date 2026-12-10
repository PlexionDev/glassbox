#!/bin/bash
# Gate evidence from GitHub, read-only (gh api GET calls only; it switches nothing on and changes no setting).
# Run after the repository is public and the gates are on. Writes docs/GATES-EVIDENCE.md: the date, visibility,
# license GitHub detects, the security settings (secret scanning, push protection, Dependabot security updates),
# open alerts by severity (code scanning, Dependabot, secret scanning), and the latest CodeQL and CI runs with links.
# Exit 1 unless every gate shows: public, an allowed license detected, secret scanning and push protection on,
# a successful CodeQL run on the default branch, and no open critical or high alert of any kind.
# usage: tools/release/gates_evidence.sh [owner/repo]   (default: the origin remote)
set -u
cd "$(dirname "$0")/../.."
REPO=${1:-$(gh repo view --json nameWithOwner --jq .nameWithOwner)}
OUT=${GATES_EVIDENCE_OUT:-docs/GATES-EVIDENCE.md}
api() { gh api -X GET "$@" 2>/dev/null; }
count() { # open alerts of one kind: "total critical+high", or "unavailable unavailable" when GitHub refuses the read
  local kind=$1 sevfield=$2 body
  if body=$(api --paginate "repos/$REPO/$kind/alerts" -f state=open -f per_page=100 --jq ".[] | ($sevfield // \"none\")"); then
    printf '%s\n' "$body" | python3 -c "
import sys; s=[l.strip().lower() for l in sys.stdin if l.strip()]
print(len(s), sum(x in ('critical','high','error') for x in s))"
  else echo "unavailable unavailable"; fi
}
VIS=$(api "repos/$REPO" --jq .visibility || echo unknown)
LIC=$(api "repos/$REPO" --jq '.license.spdx_id // "none"' || echo unknown)
DEF=$(api "repos/$REPO" --jq .default_branch || echo main)
SA=$(api "repos/$REPO" --jq '.security_and_analysis // {} | to_entries | map("\(.key)=\(.value.status)") | join(", ")' || echo unknown)
SS=$(api "repos/$REPO" --jq '.security_and_analysis.secret_scanning.status // "unknown"' || echo unknown)
PP=$(api "repos/$REPO" --jq '.security_and_analysis.secret_scanning_push_protection.status // "unknown"' || echo unknown)
read -r CS_N CS_H < <(count code-scanning '.rule.security_severity_level // .rule.severity')
read -r DB_N DB_H < <(count dependabot '.security_advisory.severity')
read -r SC_N _ < <(count secret-scanning '"high"')
CQ=$(api "repos/$REPO/actions/workflows/codeql.yml/runs" -f branch="$DEF" -f per_page=1 \
  --jq '.workflow_runs[0] | "\(.conclusion // .status) \(.created_at) \(.html_url)"' || echo "none")
CI=$(api "repos/$REPO/actions/workflows/ci.yml/runs" -f branch="$DEF" -f per_page=1 \
  --jq '.workflow_runs[0] | "\(.conclusion // .status) \(.created_at) \(.html_url)"' || echo "none")
DBY=$([ -f .github/dependabot.yml ] && echo "configured ($(grep -cE '^\s*-\s*package-ecosystem:' .github/dependabot.yml) ecosystems)" || echo missing)

ok() { [ "$1" = yes ] && echo PASS || echo FAIL; }
G1=$([ "$VIS" = public ] && echo yes || echo no)
G2=no; for l in Apache-2.0 MIT BSD-3-Clause BSD-2-Clause; do [ "$LIC" = "$l" ] && G2=yes; done
G3=$([ "$SS" = enabled ] && [ "$PP" = enabled ] && [ "$SC_N" = 0 ] && echo yes || echo no)
G4=$([ "${CQ%% *}" = success ] && [ "$CS_H" = 0 ] && echo yes || echo no)
G5=$([ "$DB_H" = 0 ] && [ "$DBY" != missing ] && echo yes || echo no)
{
  echo "# Gate evidence (read from GitHub)"
  echo
  echo "Read $(date '+%Y-%m-%d %H:%M %Z') from github.com/$REPO by tools/release/gates_evidence.sh (read-only API calls). Rerun it to refresh."
  echo
  echo "| Gate | Result | Evidence |"
  echo "|---|---|---|"
  echo "| Public repository | $(ok $G1) | visibility: $VIS |"
  echo "| License detected by GitHub | $(ok $G2) | $LIC |"
  echo "| Secret scanning and push protection, zero open alerts | $(ok $G3) | secret scanning: $SS; push protection: $PP; open secret alerts: $SC_N |"
  echo "| CodeQL ran, no open critical or high finding | $(ok $G4) | latest run on $DEF: $CQ; open code-scanning alerts: $CS_N (critical or high: $CS_H) |"
  echo "| Dependabot, no open critical or high alert | $(ok $G5) | dependabot.yml $DBY; open Dependabot alerts: $DB_N (critical or high: $DB_H) |"
  echo
  echo "Latest CI run on $DEF: $CI"
  echo
  echo "Security settings as GitHub reports them: $SA"
} > "$OUT"
cat "$OUT"
[ "$G1$G2$G3$G4$G5" = yesyesyesyesyes ]
