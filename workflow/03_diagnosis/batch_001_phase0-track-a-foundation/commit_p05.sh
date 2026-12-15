#!/usr/bin/env bash
set -euo pipefail
cd /mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps
git diff --check
git status --short
git add -A
git commit -m "Phase 0.5: Close final 4 audit items, native continuous R1-A/R1-B, MOTD-proof HPC transport, H1+H3 default probes"
git rev-parse HEAD
git log -n 3 --oneline
