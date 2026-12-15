#!/usr/bin/env bash
set -euo pipefail
cd /mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps
git commit --amend -m "Phase 0.3: Close all 10 Tier-L P0 findings + P1-01/03/04/06/07 + stale 18499 tests"
echo "=== HEAD ==="
git rev-parse HEAD
git log -n 4 --oneline
echo "=== HPC FILES ==="
ls -1 scripts/*remote*.py o2o_dps/*hpc*.py 2>/dev/null || true
echo "=== SCHEDULER DOCTOR ==="
python3 "$HOME/.claude/skills/scheduler/scheduler.py" doctor --json 2>&1 | head -n 60 || true
