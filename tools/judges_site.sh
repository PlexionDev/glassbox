#!/bin/bash
# make judges-site: the judges' public copy of the tool, built and checked, NOT uploaded.
#   1. builds the static app (app/, the same build as make app's site) at the site root;
#   2. copies it to outputs/judges-site/ (git-ignored), following links, so the upload folder holds plain files only;
#   3. writes BUILD.txt (commit, model freeze label, file count) and SHA256SUMS beside it, outside the upload folder;
#   4. runs tools/judges_site_scan.py: fails on local paths, emails other than the two bot addresses, keys or tokens,
#      and any reference to the sign-in-protected test site.
# The site needs no sign-in service and no server: plain files, any static host. Uploading is a separate, manual step
# done by hand after the go; nothing here creates a hosting project or deploys.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=outputs/judges-site
VITE_BASE=/ npm --prefix app run build --silent >/dev/null
rm -rf "$OUT" outputs/judges-site.meta
mkdir -p outputs outputs/judges-site.meta
cp -RL app/dist "$OUT"
COMMIT=$(git rev-parse HEAD 2>/dev/null || echo unknown)
DIRTY=$([ -z "$(git status --porcelain --untracked-files=no 2>/dev/null)" ] && echo clean || echo "uncommitted changes")
FILES=$(find "$OUT" -type f | wc -l | tr -d ' ')
KB=$(du -sk "$OUT" | cut -f1)
{
  echo "commit: $COMMIT ($DIRTY)"
  echo "files: $FILES"
  echo "size_kb: $KB"
} > outputs/judges-site.meta/BUILD.txt
(cd "$OUT" && find . -type f -print0 | sort -z | xargs -0 shasum -a 256) > outputs/judges-site.meta/SHA256SUMS
echo "judges-site: built $FILES files, ${KB} KB from $COMMIT ($DIRTY) -> $OUT"
uv run --frozen python tools/judges_site_scan.py "$OUT"
