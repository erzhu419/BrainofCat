#!/usr/bin/env bash
set -euo pipefail
python3 -B - <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, str(Path.home() / ".claude/skills/scheduler"))
import scheduler
print("Testing scheduler.run_on node001...")
res = scheduler.run_on("node001", "pwd && ls -la scheduleurm_work/o2o-dps-hpc/results/track-a-phase1 2>&1 || true", timeout=30, check=False)
print("RESULT:", repr(res))
PY
