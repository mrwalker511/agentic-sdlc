#!/usr/bin/env bash
# Copy the practice template into a new folder and make it a git repo with one commit.
# Usage: scripts/make-practice-repo.sh ~/code/textkit-practice
set -euo pipefail
dest="${1:?give a destination folder}"
if [ -e "$dest" ]; then echo "$dest already exists" >&2; exit 1; fi
src_dir="$(cd "$(dirname "$0")/.." && pwd)/practice/template"
cp -R "$src_dir" "$dest"
git -C "$dest" init -q -b main
git -C "$dest" add -A
git -C "$dest" commit -q -m "Start textkit practice repo"
echo "Practice repo ready at $dest"
echo "Run a task:  sdlc run practice/tasks/1-slugify.md --repo $dest --config config/sdlc.yaml"
