#!/usr/bin/env bash
set -euo pipefail
cd /mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps
python3 -B - <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, str(Path.home() / ".claude/skills/scheduler"))
import scheduler
from scripts import development_offline_route_d6_remote_v1 as remote
print("RUNTIME:", remote.RUNTIME)
print("REMOTE_PYTHON:", remote.REMOTE_PYTHON)
print("D6_BRIDGE_REMOTE:", remote.D6_BRIDGE_REMOTE)
rc, out, err = scheduler.run_on("node001", f"ls -ld {remote.RUNTIME} {remote.D6_BRIDGE_REMOTE} && sha256sum {remote.D6_BRIDGE_REMOTE}", timeout=30, check=False)
print("RC:", rc)
print("OUT_TAIL:", out[-800:])
print("ERR:", err[-400:])
PY
