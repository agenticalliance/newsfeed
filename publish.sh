#!/bin/sh
# Collect new headlines, rebuild the page and publish it to GitHub Pages.
# The gh-pages branch is replaced by a single fresh commit each time, so it keeps no history.
set -e
cd "$(dirname "$0")"
remote=$(git remote get-url origin)
# Use the GitHub CLI login, if there is one, so the repository search is not rate limited.
if [ -z "$GITHUB_TOKEN" ] && command -v gh >/dev/null 2>&1; then
  GITHUB_TOKEN=$(gh auth token 2>/dev/null) && export GITHUB_TOKEN
fi
# Pass --force to publish even when the run found nothing new.
out=$(python3 collect.py)
echo "$out"
case "$out" in
  *": 0 new items"*) [ "$1" = "--force" ] || { echo "Nothing new, not publishing."; exit 0; } ;;
esac
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp index.html assets/newsfeed-card.jpg assets/logo.png "$tmp"/
touch "$tmp/.nojekyll"
cd "$tmp"
git init -q -b gh-pages
git add -A
git commit -q -m "Publish newsfeed $(date -u +%Y-%m-%dT%H:%MZ)"
git push -q -f "$remote" gh-pages
echo "Published: https://agenticalliance.github.io/newsfeed/"
