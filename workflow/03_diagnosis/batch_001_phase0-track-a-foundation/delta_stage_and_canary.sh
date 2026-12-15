#!/usr/bin/env bash
set -euo pipefail
cd /mnt/d/WOW/Interface/AddOns/BrainOfCat/o2o-dps
python3 -B - <<'PY'
import sys, time, tarfile, tempfile, subprocess, shlex, hashlib, json
from pathlib import Path
sys.path.insert(0, str(Path.home() / ".claude/skills/scheduler"))
import scheduler
from scripts import development_track_a_phase1_remote_v1 as tr
from scripts import development_offline_route_d6_remote_v1 as remote

t0 = time.monotonic()
names = tr.sources_v1()
rev = tr.source_sha256_v1()
plan = tr.Plan(revision=rev)
src = str(plan.base / "src")
local_hashes = {n: hashlib.sha256((tr.ROOT / n).read_bytes()).hexdigest() for n in names}

# 1. Ask node001 to hash existing files in remote.RUNTIME + plan.base/src and copy matching ones locally!
probe_code = f"""
import hashlib, json, shutil
from pathlib import Path
runtime = Path({remote.RUNTIME!r})
src = Path({src!r})
src.mkdir(parents=True, exist_ok=True)
existing = {{}}
for root in (src, runtime):
    for rel_dir in ("o2o_dps", "scripts", "mechanics", "configs"):
        base = root / rel_dir
        if not base.exists():
            continue
        for p in base.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                rel = p.relative_to(root).as_posix()
                if rel not in existing:
                    existing[rel] = (str(p), hashlib.sha256(p.read_bytes()).hexdigest())
print()
print("HASH_JSON:" + json.dumps({{k: v[1] for k, v in existing.items()}}))
"""
rc, out, err = remote._run_control_command_v1(
    scheduler, "node001", shlex.join([remote.REMOTE_PYTHON, "-B", "-c", probe_code]), timeout=90
)
assert rc == 0, f"probe failed rc={rc} err={err[-500:]}"
lines = [l for l in out.splitlines() if l.startswith("HASH_JSON:")]
assert len(lines) == 1, f"bad hash output: {out[-500:]}"
remote_hashes = json.loads(lines[0][len("HASH_JSON:"):])

to_copy = [n for n, h in local_hashes.items() if remote_hashes.get(n) == h]
to_upload = [n for n, h in local_hashes.items() if remote_hashes.get(n) != h]
print(f"Total={len(names)}, local_copy_on_node={len(to_copy)}, delta_upload={len(to_upload)} ({time.monotonic()-t0:.1f}s)")

# 2. Copy all SHA-matched files from remote.RUNTIME -> plan.base/src on node001
if to_copy:
    copy_code = f"""
import shutil
from pathlib import Path
runtime = Path({remote.RUNTIME!r})
src = Path({src!r})
copied = 0
for rel in {to_copy!r}:
    dst = src / rel
    if dst.is_file():
        continue
    s = runtime / rel
    if s.is_file():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(s, dst)
        copied += 1
print()
print("COPIED:" + str(copied))
"""
    rc, out, err = remote._run_control_command_v1(
        scheduler, "node001", shlex.join([remote.REMOTE_PYTHON, "-B", "-c", copy_code]), timeout=90
    )
    assert rc == 0, f"copy failed: {err[-500:]}"
    print("Node copy done:", [l for l in out.splitlines() if l.startswith("COPIED:")])

# 3. Upload ONLY the delta tarball in 64KB chunks with retry on rc=255/timeout
if to_upload:
    with tempfile.TemporaryDirectory() as d:
        bundle = Path(d) / "delta.tar.gz"
        with tarfile.open(bundle, "w:gz", compresslevel=9) as tar:
            for n in to_upload:
                tar.add(tr.ROOT / n, arcname=n, recursive=False)
        data = bundle.read_bytes()
        print(f"Delta bundle: {len(data)} bytes ({len(data)/1024:.1f} KB)")
        dest = str(plan.base / "delta.tar.gz")
        tmp = dest + ".tmp"
        v0 = scheduler._ssh_base_arg_variants("node001")[0]
        r0 = subprocess.run([*v0, f"mkdir -p {shlex.quote(src)} && : > {shlex.quote(tmp)}"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=30)
        assert r0.returncode == 0, r0.stderr
        chunk = 64 * 1024
        for idx, i in enumerate(range(0, len(data), chunk)):
            part = data[i:i+chunk]
            for attempt in range(8):
                try:
                    r = subprocess.run([*v0, f"cat >> {shlex.quote(tmp)}"], input=part, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=45)
                    if r.returncode == 0:
                        break
                    print(f"chunk {idx} attempt {attempt} rc={r.returncode}, retrying...", flush=True)
                except subprocess.TimeoutExpired:
                    print(f"chunk {idx} attempt {attempt} timeout, retrying...", flush=True)
                time.sleep(3)
            else:
                raise RuntimeError(f"Failed chunk {idx} after 8 attempts")
        rc, out, err = remote._run_control_command_v1(
            scheduler, "node001",
            f"mv {shlex.quote(tmp)} {shlex.quote(dest)} && tar -xzf {shlex.quote(dest)} -C {shlex.quote(src)}",
            timeout=90
        )
        assert rc == 0, f"extract failed: {err[-500:]}"
        print(f"Delta uploaded & extracted in {time.monotonic()-t0:.1f}s")

# 4. Run official node-side SHA-256 verification across ALL 630 files + v29 bridge!
ver = tr._invoke(scheduler, plan, "verify")
print("OFFICIAL VERIFY:", json.dumps(ver))
PY
echo "=== RUNNING OFFICIAL 1-ITEM HPC CANARY ==="
python3 -B scripts/development_track_a_phase1_remote_v1.py canary --canary-timeout 300
