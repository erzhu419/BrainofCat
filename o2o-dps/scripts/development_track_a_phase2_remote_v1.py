"""Phase 2 scheduleurm coordinator. Run stage, canary, submit, status, reduce.

Use identical arguments for the five operations. --dry-run has no network
effects. Stage copies matching node001 runtime files and uploads only the
remaining source, bridge and policy bytes to a revision-specific directory.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from contextlib import redirect_stdout
from dataclasses import asdict, dataclass
from hashlib import sha256
import io
import json
import math
from pathlib import Path, PurePosixPath
import shlex
import subprocess
import sys
import tarfile
import tempfile
import time
import zlib

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.track_a_native_capabilities_v1 import validate_track_a_seed
from o2o_dps.track_a_phase1_control_v1 import PRIOR_SEED
from o2o_dps.track_a_phase2_bridge_v1 import CAPSULE_MANIFEST, resolve_bridge, verify_bridge_sha256
from o2o_dps.track_a_phase2_environment_v1 import SCENARIOS
from o2o_dps.track_a_phase2_runner_v1 import reduce_phase2_shards
from scripts import development_track_a_phase1_remote_v1 as p1
from scripts.development_track_a_phase2_worker_v1 import (
    PREFIX, SHARD_TIMEOUT_S, add_settings, digest, read_verified, requires_v30, settings, watchdog, write_atomic,
)

remote = p1.remote
MODULE = "scripts.development_track_a_phase2_remote_v1"
WORKER = "scripts/development_track_a_phase2_worker_v1.py"
CANARY_SEED = 3046120000
SUMMARY = "phase2_summary.json"


@dataclass(frozen=True)
class Plan:
    revision: str
    mode: str
    scenarios: tuple[str, ...]
    seeds: int
    first_seed: int
    bridge_hash: str
    policy_hash: str | None
    params: dict
    shard_timeout_s: float = SHARD_TIMEOUT_S

    def __post_init__(self):
        allowed = ("S5", "S6") if self.mode == "diag_2x2" else SCENARIOS
        if not self.scenarios or len(set(self.scenarios)) != len(self.scenarios) or set(self.scenarios) - set(allowed):
            raise ValueError(f"expected distinct scenarios from {allowed}")
        validate_track_a_seed(self.first_seed)
        if type(self.seeds) is not int or self.seeds <= 0:
            raise ValueError("expected a positive seed count")
        validate_track_a_seed(self.first_seed + self.seeds - 1)
        seeds = range(self.first_seed, self.first_seed + self.seeds)
        if CANARY_SEED in seeds or PRIOR_SEED in seeds:
            raise ValueError("exclude canary and planner seeds")
        if not math.isfinite(self.shard_timeout_s) or self.shard_timeout_s <= 0:
            raise ValueError("shard timeout must be finite and positive")
        verify_bridge_sha256(self.bridge_hash, require_v30=requires_v30(self.scenarios, self.params),
                             platform="linux")
        if self.params["base"] == "both" and self.mode == "option_collect":
            raise ValueError("collect one base expert per option shard")

    @property
    def base(self):
        return PurePosixPath(remote.RUNTIME) / "results/track-a-phase2" / self.revision

    @property
    def family(self):
        return f"BrainOfCat/track-a-phase2-{self.revision[:20]}"

    def shards(self, canary=False):
        if canary:
            yield "canary", self.scenarios[0], CANARY_SEED
            return
        for sid in self.scenarios:
            for seed in range(self.first_seed, self.first_seed + self.seeds):
                yield f"{sid}.{seed}", sid, seed


def _sources(bridge, policy):
    paths = {name: ROOT / name for name in p1.sources_v1()}
    paths[CAPSULE_MANIFEST] = ROOT / CAPSULE_MANIFEST
    fixture = "configs/track_a/s6_per_target_background_v2.json"
    if (ROOT / fixture).is_file():
        paths[fixture] = ROOT / fixture
    paths["solver"] = bridge
    if policy:
        paths["policy.json"] = policy
    return paths


def _revision(manifest, mode, scenarios, seeds, first_seed, params):
    return sha256(json.dumps([manifest, mode, scenarios, seeds, first_seed, params],
                             sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _flags(params):
    for k, v in params.items():
        if v is None or k == "r1c_empirical_armor":
            continue
        if k == "s6_empirical_armor" and v and not params["r1c_empirical_armor"]:
            # An omitted switch retains the v29 route's native armor owner.
            continue
        name = k.replace("_", "-")
        if isinstance(v, bool):
            if v:
                yield "--" + name
            elif k not in ("legacy_coupled_ticks", "allow_1t_precast", "require_s6_fixture"):
                yield "--no-" + name
        else:
            yield "--" + name
            yield str(v)


def build_task_specs_v1(plan, *, canary=False, nodes=remote.NODES, skip=()):
    src = plan.base / "src"
    tasks = []
    for name, sid, seed in plan.shards(canary):
        if name in skip:
            continue
        argv = [remote.REMOTE_PYTHON, "-B", "-u", str(src / WORKER), "--scenario-id", sid,
                "--seed", str(seed), "--bridge", str(src / "solver"), "--bridge-sha256", plan.bridge_hash,
                "--shard-timeout-s", str(plan.shard_timeout_s),
                "--mode", plan.mode, "--output", str(plan.base / "shards" / f"{name}.json"),
                *_flags(plan.params)]
        if plan.policy_hash:
            argv.extend(["--policy-artifact", str(src / "policy.json"), "--policy-sha256", plan.policy_hash])
        tasks.append({
            "description": f"Track A {plan.mode} {sid} seed {seed}", "cmd": shlex.join(argv),
            "cwd": str(src), "project": "BrainOfCat", "resource_family": plan.family,
            "signature": f"{plan.family}/{name}", "cpu": 1, "ram_mb": p1.RAM_MB, "vram": 0,
            "priority": "normal", "preferred_node": nodes[len(tasks) % len(nodes)],
            "allowed_nodes": list(nodes), "skip_launch_staging": True, "env_spec": "none",
            "env": {"GOMAXPROCS": "1", "OMP_NUM_THREADS": "1", "PYTHONDONTWRITEBYTECODE": "1"},
        })
    return tasks


def _response(stdout):
    payloads = [line[len(PREFIX):] for line in stdout.splitlines() if line.startswith(PREFIX)]
    if len(payloads) != 1:
        raise ValueError(f"expected one {PREFIX} reply")
    return json.loads(payloads[0])


def _transport(operation, attempt, *, timeout, max_attempts=8, deadline=None):
    """Bound retries across every SSH route. Only timeouts and rc=255 are transient."""
    started = time.monotonic()
    deadline = min(started + 300, deadline) if deadline is not None else started + 300
    last = "deadline elapsed before first attempt"
    attempts = 0
    for index in range(max_attempts):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        attempts += 1
        try:
            # scheduleurm can try several SSH routes within one run_on call.
            with watchdog(remaining, f"Track A SSH {operation}"):
                rc, stdout, stderr = attempt(index, min(timeout, remaining))
        except TimeoutError as error:
            last = str(error)
        except subprocess.TimeoutExpired as error:
            last = f"timeout after {error.timeout:g}s stderr={(error.stderr or b'')[-1000:]!r}"
        else:
            if rc == 0:
                return stdout, stderr
            last = f"rc={rc} stdout={stdout[-1000:]!r} stderr={stderr[-1000:]!r}"
            if rc != 255:
                raise RuntimeError(f"Track A {operation} failed {last}")
        if attempts < max_attempts:
            time.sleep(max(0, min(2 ** index, 15, deadline - time.monotonic())))
    raise RuntimeError(f"Track A SSH {operation} exhausted after {attempts} attempts "
                       f"in {time.monotonic() - started:.2f}s on {remote.NODES[0]}: {last}")


def _control(scheduler, command, timeout=90, **limits):
    def attempt(index, budget):
        return scheduler.run_on(remote.NODES[0], command, timeout=budget, check=False)

    return _transport("control", attempt, timeout=timeout, **limits)


def _upload_file_ssh_v1(scheduler, local_path, remote_path, **limits):
    payload = local_path.read_bytes()
    temporary = shlex.quote(f"{remote_path}.tmp")
    command = f"cat > {temporary} && mv {temporary} {shlex.quote(remote_path)}"
    variants = tuple(scheduler._ssh_base_arg_variants(remote.NODES[0]))
    if not variants:
        raise RuntimeError("no SSH routes available for Track A upload")

    def attempt(index, budget):
        result = subprocess.run([*variants[index % len(variants)], command], input=payload,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=budget)
        return result.returncode, "", result.stderr.decode(errors="replace")

    _transport("upload", attempt, timeout=180, **limits)


def _rpc(scheduler, src, code, timeout=120, *, deadline=None):
    command = shlex.join([remote.REMOTE_PYTHON, "-B", "-c", code])
    stdout, _ = _control(scheduler, f"cd {shlex.quote(str(src))} && {command}",
                         timeout=timeout, deadline=deadline)
    return _response(stdout)


def _invoke(scheduler, plan, operation, *, deadline=None):
    code = (f"import json; from {MODULE} import Plan, on_node_v1; "
            f"result=on_node_v1(Plan(**{asdict(plan)!r}),{operation!r}); "
            f"print(); print({PREFIX!r}+json.dumps(result,allow_nan=False))")
    return _rpc(scheduler, plan.base / "src", code, 300 if operation == "reduce" else 120,
                deadline=deadline)


_COPY = """
from pathlib import Path
import json, hashlib, shutil
manifest = json.loads(Path('../manifest.json').read_bytes())
missing = []
for name, expected in manifest.items():
    out = Path(name)
    old = runtime / ('bin/' + bridge_name if name == 'solver' else name)
    def matches(path):
        return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == expected
    if matches(out):
        continue
    if name != 'policy.json' and matches(old):
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(old, out)
    else:
        missing.append(name)
print()
print('TRACK_A_JSON:' + json.dumps(missing))
"""


def stage_sources_v1(scheduler, plan, paths, manifest):
    src = plan.base / "src"
    _control(scheduler, shlex.join(["mkdir", "-p", str(src)]))
    with tempfile.TemporaryDirectory() as folder:
        local = Path(folder) / "manifest.json"
        local.write_text(json.dumps(manifest, separators=(",", ":")))
        _upload_file_ssh_v1(scheduler, local, str(plan.base / local.name))
        prelude = (f"from pathlib import Path\nruntime=Path({str(remote.RUNTIME)!r})\n"
                   f"bridge_name={paths['solver'].name!r}\n")
        missing = _rpc(scheduler, src, prelude + _COPY)
        if len(missing) != len(set(missing)) or set(missing) - paths.keys():
            raise ValueError("unexpected delta request from staging node")
        size = 0
        if missing:
            archive = Path(folder) / "delta.tar.gz"
            destination = str(plan.base / archive.name)
            with tarfile.open(archive, "w:gz", dereference=True) as tar:
                for name in missing:
                    tar.add(paths[name], arcname=name, recursive=False)
            size = archive.stat().st_size
            _upload_file_ssh_v1(scheduler, archive, destination)
            _control(scheduler, shlex.join(["tar", "-xzf", destination, "-C", str(src)]))
        _control(scheduler, shlex.join(["chmod", "u+x", str(src / "solver")]))
    return {**_invoke(scheduler, plan, "verify"), "uploaded_files": len(missing),
            "bundle_bytes": size, "reused_files": len(paths) - len(missing), "submitted_count": 0}


def on_node_v1(plan, operation):
    base = Path(plan.base)
    manifest = json.loads((base / "manifest.json").read_bytes())
    if (_revision(manifest, plan.mode, plan.scenarios, plan.seeds, plan.first_seed, plan.params) != plan.revision
            or any(digest(ROOT / name) != expected for name, expected in manifest.items())
            or manifest["solver"] != plan.bridge_hash or manifest.get("policy.json") != plan.policy_hash):
        raise ValueError("staged runtime differs from local manifest")
    if operation == "verify":
        return {"status": "STAGED", "revision": plan.revision, "bridge_sha256": plan.bridge_hash}
    complete, invalid, rows = [], [], []
    for name, sid, seed in [*plan.shards(True), *plan.shards()]:
        if operation == "canary" and name != "canary":
            continue
        path = base / "shards" / f"{name}.json"
        if not path.is_file():
            continue
        try:
            row = read_verified(path, sid, seed, plan.mode, plan.bridge_hash, plan.policy_hash, plan.params)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            invalid.append(name)
            continue
        complete.append(name)
        if operation == "reduce" and name != "canary":
            rows.append(row)
    required = len(plan.scenarios) * plan.seeds
    passed = "canary" in complete
    if operation != "reduce":
        return {"canary_passed": passed, "completed": complete, "invalid": invalid,
                "completed_shards": len(complete) - int(passed), "required_shards": required}
    if not passed or len(rows) != required or invalid:
        raise ValueError(f"cannot reduce {len(rows)}/{required} shards, canary={passed}, invalid={invalid[:5]}")
    result = json.dumps(reduce_phase2_shards(rows), allow_nan=False, separators=(",", ":")) + "\n"
    write_atomic(base / SUMMARY, result)
    return {"payload": base64.b64encode(zlib.compress(result.encode())).decode(),
            "sha256": digest(base / SUMMARY)}


def submit_v1(scheduler, plan, *, canary=False):
    status = _invoke(scheduler, plan, "canary" if canary else "status")
    if not canary and not status["canary_passed"]:
        raise ValueError("complete the one-item canary for this revision first")
    active = [t for t in p1._tasks(scheduler, plan) if t["status"] in p1.ACTIVE]
    skip = set(status["completed"]) | {t["signature"].rsplit("/", 1)[-1] for t in active}
    if all(name in skip for name, _, _ in plan.shards(canary)):
        return {"submitted_count": 0, "task_ids": [t["id"] for t in active
                if canary == t["signature"].endswith("/canary")]}
    tasks = build_task_specs_v1(plan, canary=canary, nodes=p1._available_nodes(scheduler), skip=skip)
    common = dict(intent_label=plan.family, intent_ttl=900, lock_timeout=60)
    with tempfile.TemporaryDirectory() as folder:
        spec = Path(folder) / "tasks.jsonl"
        spec.write_text("".join(json.dumps(t) + "\n" for t in tasks))
        output = io.StringIO()
        with redirect_stdout(output):
            scheduler.cmd_submit_jsonl(argparse.Namespace(
                file=str(spec), stdin=False, trusted=True, json=True, **common))
    ids = [t["id"] for t in json.loads(output.getvalue())["submitted"]]
    if len(ids) != len(tasks) or len(set(ids)) != len(tasks):
        raise RuntimeError("incomplete scheduleurm submission receipt")
    with redirect_stdout(sys.stderr):
        scheduler.cmd_dispatch(argparse.Namespace(algorithm=None, hard_rule_mode=None,
                               dispatch_task_ids=ids, bulk_window=True, **common))
    return {"submitted_count": len(ids), "task_ids": ids}


def canary_v1(scheduler, plan, timeout):
    submitted = submit_v1(scheduler, plan, canary=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _invoke(scheduler, plan, "canary", deadline=deadline)["canary_passed"]:
            return {**submitted, "status": "CANARY_PASS", "scenario": plan.scenarios[0]}
        for task in p1._tasks(scheduler, plan):
            if task["id"] in submitted["task_ids"] and task["status"] not in p1.ACTIVE:
                if _invoke(scheduler, plan, "canary", deadline=deadline)["canary_passed"]:
                    return {**submitted, "status": "CANARY_PASS", "scenario": plan.scenarios[0]}
                raise RuntimeError(f"canary ended without a valid result, inspect {task.get('log_path')}")
        time.sleep(max(0, min(5, deadline - time.monotonic())))
    raise TimeoutError("no verified canary before the deadline")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    add_settings(parser)
    parser.add_argument("operation", choices=("stage", "canary", "submit", "status", "reduce"))
    parser.add_argument("--bridge", type=Path)
    parser.add_argument("--scenarios")
    parser.add_argument("--seeds", type=int, default=64)
    parser.add_argument("--first-seed", type=int, default=CANARY_SEED + 1)
    parser.add_argument("--canary-timeout", type=int, default=900)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    defaults = ("S5", "S6") if args.mode == "diag_2x2" else SCENARIOS
    scenarios = tuple(s.strip() for s in args.scenarios.split(",")) if args.scenarios else defaults
    params = settings(args)
    bridge = resolve_bridge(args.bridge, require_v30=requires_v30(scenarios, params), platform="linux")
    paths = _sources(bridge, args.policy_artifact)
    manifest = {name: digest(path) for name, path in paths.items()}
    revision = _revision(manifest, args.mode, scenarios, args.seeds, args.first_seed, params)
    plan = Plan(revision, args.mode, scenarios, args.seeds, args.first_seed, manifest["solver"],
                manifest.get("policy.json"), params, args.shard_timeout_s)
    if args.dry_run:
        specs = (build_task_specs_v1(plan, canary=args.operation == "canary")
                 if args.operation in ("canary", "submit") else [])
        result = {"dry_run": True, "operation": args.operation, "planned_shards": len(specs),
                  "bridge": str(bridge), "bridge_sha256": plan.bridge_hash,
                  "example": specs[0] if specs else None}
    else:
        sys.path.insert(0, str(Path.home() / "mine_code/scheduleurm/skill"))
        import scheduler
        if args.operation == "stage":
            result = stage_sources_v1(scheduler, plan, paths, manifest)
        elif args.operation == "canary":
            result = canary_v1(scheduler, plan, args.canary_timeout)
        elif args.operation == "submit":
            result = submit_v1(scheduler, plan)
        elif args.operation == "status":
            result = _invoke(scheduler, plan, "status")
            result["scheduler"] = dict(Counter(t["status"] for t in p1._tasks(scheduler, plan)))
        else:
            response = _invoke(scheduler, plan, "reduce")
            content = zlib.decompress(base64.b64decode(response["payload"], validate=True))
            if sha256(content).hexdigest() != response["sha256"]:
                raise ValueError("summary transport digest mismatch")
            output = (args.output_dir or ROOT / "results/track-a-phase2" / revision) / SUMMARY
            write_atomic(output, content.decode())
            result = {"status": "REDUCED", "file": str(output)}
    print(PREFIX + json.dumps({**result, "revision": revision}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
