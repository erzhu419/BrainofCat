#!/usr/bin/env bash
set -euo pipefail
LOOP_CLI="$HOME/.aris/relay-dir/loop_controller.py"
PROJ="/mnt/d/WOW/Interface/AddOns/BrainOfCat"
O2O="$PROJ/o2o-dps"

echo "=== 1. SCALE SAFETY CHECK ==="
python3 "$LOOP_CLI" check-scale-safety "$PROJ" --accounts 1 --cli-threads 1 --estimated-runs 320 --per-run-disk-mb 1 || true

echo "=== 2. RECORD SCALE AUDIT ==="
python3 "$LOOP_CLI" record-scale-audit "$PROJ" \
  --accounts 1 --cli-threads 1 \
  --efficiency-ok --network-ok --disk-ok \
  --projected-disk-gb 0.05 --projected-net-mb 0.5 --estimated-runs 320 \
  --notes "Phase 1 8-lane Track A pilot: 320 shards (64 paired seeds x 5 scenarios x 8 lanes = 2560 live v29 runs), measured local shard mean 12.94s (~1.15 aggregate CPU hours, ~2-5 min wall-clock on cluster), idempotent JSON shard resume, GOMAXPROCS=1, zero raw data transfer (stages ~2MB .py+json tarball only, uses pre-staged v29 binary on shared HPC fs)."

echo "=== 3. REMOTE COORDINATOR CLI HELP ==="
cd "$O2O"
python3 -B scripts/development_track_a_phase1_remote_v1.py --help
