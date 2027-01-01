#!/bin/sh
# Collect new headlines, rebuild the page and publish it to GitHub Pages.
# The gh-pages branch is replaced by a single fresh commit each time, so it keeps no history.
set -e
cd "$(dirname "$0")"
remote=$(git remote get-url origin)
python3 collect.py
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
