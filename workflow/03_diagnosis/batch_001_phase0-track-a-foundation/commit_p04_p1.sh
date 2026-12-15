#!/usr/bin/env bash
set -euo pipefail
cd /mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps
git diff --check
git status --short
git add -A
git commit -m "Phase 0.4 + Phase 1.0: Close final 4 P0s + build Track A 8-lane evaluator and HPC coordinator"
git rev-parse HEAD
git log -n 4 --oneline
