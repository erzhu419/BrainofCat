#!/usr/bin/env bash
set -euo pipefail

O2O="/mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps"
WT_A="/mnt/d/WOW/Interface/AddOns/BrainOfCat/.tmp/worktrees_v2/wt_p0_core"
WT_B="/mnt/d/WOW/Interface/AddOns/BrainOfCat/.tmp/worktrees_v2/wt_p0_macro"

echo "=== CHECK WORKTREE A ==="
cd "$WT_A"
git status --short
# Stage everything EXCEPT bin/offline_data symlinks
git add -A -- ':!bin' ':!offline_data'
git diff --cached --stat
if ! git diff --cached --quiet; then
  git commit -m "Phase 0.2A: Track A build admission, P0 fixes, WarriorEvil & XXKBZ policies, Gate 1 receipt"
fi

echo "=== CHECK WORKTREE B ==="
cd "$WT_B"
git status --short
git add -A -- ':!bin' ':!offline_data'
git diff --cached --stat
if ! git diff --cached --quiet; then
  git commit -m "Phase 0.2B: Shared potion CD default, online continuous replay, Dec 2026 MVP scenarios, Gate 0 regression"
fi

echo "=== MERGE INTO brainofcat/v2-phase0 ==="
cd "$O2O"
git checkout brainofcat/v2-phase0
git merge --no-ff work/p0-core-policies -m "Merge Phase 0.2A (Track A core P0 fixes, WarriorEvil/XXKBZ, Gate 1)"
git merge --no-ff work/p0-macro-scenarios -m "Merge Phase 0.2B (Macro shared potion CD, online replay, Dec 2026 scenarios, Gate 0)"

echo "=== MERGED HEAD ==="
git log -n 5 --oneline
git status --short
