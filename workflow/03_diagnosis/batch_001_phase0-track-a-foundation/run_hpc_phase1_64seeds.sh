#!/usr/bin/env bash
set -euo pipefail
cd /mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps

echo "=== 1. SUBMIT 320 SHARDS (64 PAIRED SEEDS x 5 SCENARIOS x 8 LANES = 2,560 LIVE v29 RUNS) ==="
python3 -B scripts/development_track_a_phase1_remote_v1.py submit --seeds 64

echo "=== 2. WAIT FOR ALL 320 SHARDS VIA SCHEDULER ==="
python3 "$HOME/.claude/skills/scheduler/scheduler.py" wait-for \
  --signature "BrainOfCat/track-a-phase1-48ef6a8b8e3d5023/*" \
  --poll 20 --timeout 3600

echo "=== 3. VERIFY STATUS ==="
python3 -B scripts/development_track_a_phase1_remote_v1.py status --seeds 64

echo "=== 4. REDUCE & PULL COMPACT SUMMARY + REPORT ==="
python3 -B scripts/development_track_a_phase1_remote_v1.py reduce \
  --seeds 64 \
  --output-dir results/track-a-phase1/hpc_64seed_H1_H3
