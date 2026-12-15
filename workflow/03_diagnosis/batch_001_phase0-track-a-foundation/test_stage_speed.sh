#!/usr/bin/env bash
set -euo pipefail
cd /mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps
python3 -B - <<'PY'
import sys, time, tarfile, tempfile, subprocess, shlex
from pathlib import Path
sys.path.insert(0, str(Path.home() / ".claude/skills/scheduler"))
import scheduler
from scripts import development_track_a_phase1_remote_v1 as tr
from scripts import development_offline_route_d6_remote_v1 as remote

t0 = time.monotonic()
names = tr.sources_v1()
rev = tr.source_sha256_v1()
plan = tr.Plan(revision=rev)
print(f"files={len(names)}, rev={rev[:16]}, dt={time.monotonic()-t0:.2f}s")
with tempfile.TemporaryDirectory() as d:
    bundle = Path(d) / "sources.tar.gz"
    with tarfile.open(bundle, "w:gz") as tar:
        for n in names:
            tar.add(tr.ROOT / n, arcname=n, recursive=False)
    sz = bundle.stat().st_size
    print(f"bundle_bytes={sz} ({sz/1024/1024:.2f} MB), tar_dt={time.monotonic()-t0:.2f}s")
    t1 = time.monotonic()
    rc, out, err = scheduler.run_on("node001", shlex.join(["mkdir", "-p", str(plan.base / "src")]), timeout=30, check=False)
    print(f"mkdir rc={rc} dt={time.monotonic()-t1:.2f}s err={err[-200:]!r}")
    v0 = scheduler._ssh_base_arg_variants("node001")[0]
    t2 = time.monotonic()
    dest = str(plan.base / "sources.tar.gz")
    cmd = f"cat > {shlex.quote(dest + '.tmp')} && mv {shlex.quote(dest + '.tmp')} {shlex.quote(dest)}"
    r = subprocess.run([*v0, cmd], input=bundle.read_bytes(), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60)
    print(f"upload rc={r.returncode} dt={time.monotonic()-t2:.2f}s err={r.stderr[-300:]!r}")
PY
