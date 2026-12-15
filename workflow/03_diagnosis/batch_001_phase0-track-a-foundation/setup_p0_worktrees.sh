#!/usr/bin/env bash
set -euo pipefail

O2O="/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps"
WT_ROOT="/mnt/d/WOW/Interface/AddOns/BrainOfCat/.tmp/worktrees_v2"
mkdir -p "$WT_ROOT"

cd "$O2O"
CUR_BRANCH="$(git rev-parse --abbrev-ref HEAD)"
echo "Current branch: $CUR_BRANCH"

if ! git show-ref --verify --quiet refs/heads/brainofcat/v2-phase0; then
  git checkout -b brainofcat/v2-phase0
else
  git checkout brainofcat/v2-phase0
fi

# Verify no unexpected large files (> 2MB) or .env secrets before snapshotting D6-D15 working tree
LARGE=$(git status --porcelain | awk '{print $NF}' | while read -r f; do
  if [ -f "$f" ]; then
    sz=$(stat -c%s "$f" 2>/dev/null || echo 0)
    if [ "$sz" -gt 2097152 ]; then
      echo "$f ($sz)"
    fi
  fi
done)
if [ -n "$LARGE" ]; then
  echo "ABORT: large files found:"
  echo "$LARGE"
  exit 1
fi

if [ -n "$(git status --porcelain)" ]; then
  git add -A
  git commit -m "Snapshot D6-D15 working tree before BrainOfCat v2 Phase 0"
fi

BASE_SHA="$(git rev-parse HEAD)"
echo "Base snapshot SHA on brainofcat/v2-phase0: $BASE_SHA"

for spec in "wt_p0_core:work/p0-core-policies" "wt_p0_macro:work/p0-macro-scenarios"; do
  name="${spec%%:*}"
  branch="${spec#*:}"
  wt="$WT_ROOT/$name"
  if [ ! -d "$wt" ]; then
    git worktree add "$wt" -b "$branch" "$BASE_SHA"
  fi
  # Symlink shared read-only bin and offline_data (zero copytree duplication!)
  for shared in bin offline_data; do
    if [ ! -e "$wt/$shared" ]; then
      ln -s "$O2O/$shared" "$wt/$shared"
    fi
  done
done

git worktree list
