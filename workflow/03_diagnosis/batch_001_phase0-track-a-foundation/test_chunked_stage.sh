#!/usr/bin/env bash
set -euo pipefail
cd /mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps
python3 -B - <<'PY'
import sys, time, tarfile, tempfile, subprocess, shlex
from pathlib import Path
sys.path.insert(0, str(Path.home() / ".claude/skills/scheduler"))
import scheduler
from scripts import development_track_a_phase1_remote_v1 as tr

t0 = time.monotonic()
names = tr.sources_v1()
rev = tr.source_sha256_v1()
plan = tr.Plan(revision=rev)
dest = str(plan.base / "sources.tar.gz")
src = str(plan.base / "src")
with tempfile.TemporaryDirectory() as d:
    bundle = Path(d) / "sources.tar.gz"
    with tarfile.open(bundle, "w:gz") as tar:
        for n in names:
            tar.add(tr.ROOT / n, arcname=n, recursive=False)
    data = bundle.read_bytes()
    print(f"packed {len(data)} bytes in {time.monotonic()-t0:.2f}s")
    v0 = scheduler._ssh_base_arg_variants("node001")[0]
    tmp = dest + ".tmp"
    r0 = subprocess.run([*v0, f"mkdir -p {shlex.quote(src)} && : > {shlex.quote(tmp)}"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=30)
    assert r0.returncode == 0, r0.stderr
    chunk = 256 * 1024
    for i in range(0, len(data), chunk):
        part = data[i:i+chunk]
        r = subprocess.run([*v0, f"cat >> {shlex.quote(tmp)}"], input=part, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60)
        assert r.returncode == 0, f"chunk {i} rc={r.returncode} err={r.stderr}"
    r_mv = subprocess.run([*v0, f"mv {shlex.quote(tmp)} {shlex.quote(dest)} && tar -xzf {shlex.quote(dest)} -C {shlex.quote(src)}"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60)
    assert r_mv.returncode == 0, r_mv.stderr
    print(f"uploaded & extracted in {time.monotonic()-t0:.2f}s")
res = tr._invoke(scheduler, plan, "verify")
print("VERIFY:", res)
PY
