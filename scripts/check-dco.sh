#!/usr/bin/env bash
# Lists commits in a range that lack a "Signed-off-by:" line matching their author.
# Usage: scripts/check-dco.sh <range>    e.g. scripts/check-dco.sh origin/main..HEAD
set -euo pipefail
range=${1:?usage: scripts/check-dco.sh <revision range>}
missing=0
while read -r sha; do
  author=$(git log -1 --format='%an <%ae>' "$sha")
  if ! git log -1 --format='%B' "$sha" | grep -qiF "Signed-off-by: $author"; then
    echo "missing sign-off: $(git log -1 --format='%h %s' "$sha")"
    missing=$((missing + 1))
  fi
done < <(git rev-list --no-merges "$range")
if [ "$missing" -gt 0 ]; then
  echo "$missing commit(s) without a DCO sign-off. Fix with: git rebase --signoff <base>" >&2
  exit 1
fi
echo "all commits signed off"
