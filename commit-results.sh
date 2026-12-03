#!/bin/bash
# Commits a results directory to main: ./commit-results.sh <source dir> <target dir in repo> <message>
# The results are copied onto the newest main (other runs push results too), so there is nothing
# to merge; when another push came in between, it starts again. Fails when it cannot push.
set -u
SRC=$1; DEST=$2; MSG=$3
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
for attempt in 1 2 3 4 5; do
  git fetch -q origin main && git reset -q --hard origin/main || { sleep 5; continue; }
  rm -rf "$DEST" && mkdir -p "$DEST" && cp -R "$SRC"/. "$DEST"/
  git add -A "$DEST"
  git diff --cached --quiet && { echo "no changes to commit"; exit 0; }
  git commit -qm "$MSG"
  git push -q origin HEAD:main && { echo "pushed $(git rev-parse --short HEAD) (attempt $attempt)"; exit 0; }
  echo "push failed (attempt $attempt), trying again"
  sleep $((attempt * 5))
done
echo "could not push the results"
exit 1
