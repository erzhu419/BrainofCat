#!/usr/bin/env bash
set -euo pipefail
python3 -B - <<'PY'
import sys, subprocess
from pathlib import Path
sys.path.insert(0, str(Path.home() / ".claude/skills/scheduler"))
import scheduler
variants = scheduler._ssh_base_arg_variants("node001")
print("VARIANTS:", variants)
for v in variants:
    r = subprocess.run([*v, "cat > /tmp/_track_a_ssh_test && wc -c /tmp/_track_a_ssh_test && rm -f /tmp/_track_a_ssh_test"], input=b"hello12345", stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
    print("RC:", r.returncode, "OUT_TAIL:", r.stdout[-200:], "ERR:", r.stderr[-200:])
PY
