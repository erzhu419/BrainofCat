"""Stage, verify and run Track A on the shared scheduleurm CPU filesystem.

Run stage, canary, submit, status and reduce in order. Repeat the same optional
--scenarios, --seeds, --first-seed and --probes arguments for submit, status and reduce.
The S4 canary has a separate seed and output. Any source change creates a new
deployment and requires a new canary. --dry-run never contacts the scheduler.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from dataclasses import asdict, dataclass
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import shlex
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.track_a_phase1_control_v1 import PRIOR_SEED
from o2o_dps.track_a_phase1_pilot_v1 import (
    BRIDGE_SHA256, DEFAULT_PROBES, PROBES, SCENARIOS, reduce_shards, render_report,
)
from scripts import development_offline_route_d6_remote_v1 as remote
from scripts.development_track_a_phase1_worker_v1 import read_verified, select_probes, verify_bridge, write_atomic

MODULE = "scripts.development_track_a_phase1_remote_v1"
WORKER = "scripts/development_track_a_phase1_worker_v1.py"
DATA = ("configs/track_a/mvp_scenarios_dec2026_v1.json",
        "mechanics/registry/turtle_1_18_1/warrior_fury.json")
SUMMARY = "phase1_8lane_summary.json"
REPORT = "phase1_8lane_report.md"
CANARY_SEED = 2046120000
ACTIVE = {"queued", "launching", "running"}
RAM_MB = 2048
JSON_PREFIX = "TRACK_A_JSON:"


def sources_v1() -> tuple[str, ...]:
    paths = {p.relative_to(ROOT).as_posix() for package in ("scripts", "o2o_dps")
             for p in (ROOT / package).rglob("*.py") if "__pycache__" not in p.parts}
    paths.update(DATA)
    for name in paths:
        path = ROOT / name
        if not path.is_file() or path.resolve() != path:
            raise ValueError(f"Expected a regular source file at {path}")
    return tuple(sorted(paths))


def source_sha256_v1() -> str:
    digest = hashlib.sha256()
    for name in sources_v1():
        digest.update(name.encode() + b"\0" + hashlib.sha256((ROOT / name).read_bytes()).digest())
    return digest.hexdigest()


@dataclass(frozen=True)
class Plan:
    revision: str
    scenarios: tuple[str, ...] = SCENARIOS
    seeds: int = 64
    first_seed: int = CANARY_SEED + 1
    probes: tuple[str, ...] = DEFAULT_PROBES

    def __post_init__(self):
        if (not self.scenarios or len(self.scenarios) != len(set(self.scenarios))
                or set(self.scenarios).difference(SCENARIOS)):
            raise ValueError(f"Expected distinct scenarios from {SCENARIOS}")
        if self.probes != tuple(p for p in PROBES if p in self.probes):
            raise ValueError(f"Expected distinct probes in order from {PROBES}")
        seeds = range(self.first_seed, self.first_seed + self.seeds)
        if self.seeds < 1 or self.first_seed < 1 or CANARY_SEED in seeds or PRIOR_SEED in seeds:
            raise ValueError("Use positive seed counts and a fresh range excluding the canary and planner")

    @property
    def base(self) -> PurePosixPath:
        return PurePosixPath(remote.RUNTIME) / "results/track-a-phase1" / self.revision

    @property
    def probe_suffix(self) -> str:
        return "" if self.probes == DEFAULT_PROBES else "-probes-" + ("-".join(self.probes) or "none")

    @property
    def shard_dir(self) -> PurePosixPath:
        return self.base / ("shards" + self.probe_suffix)

    @property
    def family(self) -> str:
        return f"BrainOfCat/track-a-phase1-{self.revision[:16]}{self.probe_suffix}"

    def shards(self, canary=False):
        if canary:
            yield "canary", "S4", CANARY_SEED
            return
        for scenario in self.scenarios:
            for seed in range(self.first_seed, self.first_seed + self.seeds):
                yield f"{scenario}.{seed}", scenario, seed


def build_task_specs_v1(plan: Plan, *, canary=False, nodes=remote.NODES, skip=()) -> list[dict]:
    tasks = []
    for name, scenario, seed in plan.shards(canary):
        if name in skip:
            continue
        source = plan.base / "src"
        cmd = shlex.join([remote.REMOTE_PYTHON, "-u", "-B", str(source / WORKER),
                          "--scenario-id", scenario, "--seed", str(seed), "--lanes", "all",
                          *(["--probes", ",".join(plan.probes) or "none"] if plan.probe_suffix else []),
                          "--bridge", remote.D6_BRIDGE_REMOTE,
                          "--output", str(plan.shard_dir / f"{name}.json")])
        tasks.append({"description": f"Track A 8 lanes {scenario} paired seed {seed}",
                      "cmd": cmd, "cwd": str(source), "project": "BrainOfCat",
                      "resource_family": plan.family, "signature": f"{plan.family}/{name}",
                      "cpu": 1, "ram_mb": RAM_MB, "vram": 0, "priority": "normal",
                      "preferred_node": nodes[len(tasks) % len(nodes)], "allowed_nodes": list(nodes),
                      "skip_launch_staging": True, "env_spec": "none",
                      "env": {"GOMAXPROCS": "1", "OMP_NUM_THREADS": "1",
                              "PYTHONDONTWRITEBYTECODE": "1"}})
    return tasks


def _control(scheduler, command: str, timeout: int = 90) -> tuple[str, str]:
    rc, stdout, stderr = remote._run_control_command_v1(
        scheduler, remote.NODES[0], command, timeout=timeout)
    if rc:
        raise RuntimeError(f"Track A remote command failed ({rc}) "
                           f"stdout={stdout[-2500:]!r} stderr={stderr[-2500:]!r}")
    return stdout, stderr


def _invoke(scheduler, plan: Plan, operation: str) -> dict:
    code = (f"import json; from {MODULE} import Plan, on_node_v1; "
            f'print(); print("{JSON_PREFIX}" + json.dumps(on_node_v1(Plan(**{asdict(plan)!r}), '
            f"{operation!r}), allow_nan=False))")
    cmd = shlex.join([remote.REMOTE_PYTHON, "-B", "-c", code])
    stdout, stderr = _control(scheduler, f"cd {shlex.quote(str(plan.base / 'src'))} && {cmd}",
                              timeout=600 if operation == "reduce" else 90)
    lines = [line for line in stdout.splitlines() if line.startswith(JSON_PREFIX)]
    if len(lines) != 1:
        raise RuntimeError(f"Expected one {JSON_PREFIX} line for {operation}, got {len(lines)} "
                           f"stdout={stdout[-2500:]!r} stderr={stderr[-2500:]!r}")
    payload = lines[0][len(JSON_PREFIX):]
    if len(payload.encode()) > 2_000_000:
        raise ValueError("Remote response exceeds the compact summary limit")
    return json.loads(payload)


def _upload_file_ssh_v1(scheduler, local_path: Path, remote_path: str) -> None:
    """Send binary data on stdin so login banners cannot interfere with the transfer."""
    payload = local_path.read_bytes()
    temporary = shlex.quote(f"{remote_path}.tmp")
    command = f"cat > {temporary} && mv {temporary} {shlex.quote(remote_path)}"
    node = remote.NODES[0]
    while True:
        for ssh_args in scheduler._ssh_base_arg_variants(node):
            try:
                result = subprocess.run([*ssh_args, command], input=payload,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=180)
            except subprocess.TimeoutExpired:
                continue
            if result.returncode == 0:
                return
            if result.returncode != 255:
                raise RuntimeError(f"Track A SSH upload failed ({result.returncode}) "
                                   f"{result.stderr[-2500:].decode(errors='replace')}")
        remote._pause_after_transport_error_v1(node)


def stage_sources_v1(scheduler, plan: Plan) -> dict:
    names = sources_v1()
    destination = str(plan.base / "sources.tar.gz")
    source = str(plan.base / "src")
    _control(scheduler, shlex.join(["mkdir", "-p", source]))
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".track-a-stage-") as folder:
        bundle = Path(folder) / "sources.tar.gz"
        with tarfile.open(bundle, "w:gz") as tar:
            for name in names:
                tar.add(ROOT / name, arcname=name, recursive=False)
        size = bundle.stat().st_size
        _upload_file_ssh_v1(scheduler, bundle, destination)
    _control(scheduler, shlex.join(["tar", "-xzf", destination, "-C", source]))
    return {**_invoke(scheduler, plan, "verify"), "source_file_count": len(names),
            "bundle_bytes": size, "raw_data_transferred": False, "submitted_count": 0}


def on_node_v1(plan: Plan, operation: str) -> dict:
    """Validate every expected shard locally on the shared filesystem."""
    if source_sha256_v1() != plan.revision:
        raise ValueError("Staged source digest differs from the coordinator")
    verify_bridge(Path(remote.D6_BRIDGE_REMOTE))
    if operation == "verify":
        return {"status": "STAGED", "revision": plan.revision, "bridge_sha256": BRIDGE_SHA256}
    if operation not in ("canary", "status", "reduce"):
        raise ValueError("Unknown node operation")
    shards = Path(plan.shard_dir)
    complete, invalid, rows = [], [], []
    for name, scenario, seed in [*plan.shards(True), *plan.shards()]:
        if operation == "canary" and name != "canary":
            continue
        path = shards / f"{name}.json"
        if not path.is_file():
            continue
        try:
            shard = read_verified(path, scenario, seed, probes=plan.probes)
        except (ValueError, KeyError, AttributeError, TypeError, IndexError):
            invalid.append(name)
            continue
        complete.append(name)
        if operation == "reduce" and name != "canary":
            rows.append(shard)
    passed = "canary" in complete
    required = len(plan.scenarios) * plan.seeds
    if operation != "reduce":
        return {"canary_passed": passed, "completed": complete, "invalid": invalid,
                "completed_shards": len(complete) - int(passed), "required_shards": required}
    if not passed or len(rows) != required:
        raise ValueError(f"Cannot reduce {len(rows)}/{required} shards, canary={passed}, invalid={invalid[:5]}")
    summary = reduce_shards(rows)
    result = {SUMMARY: json.dumps(summary, allow_nan=False, separators=(",", ":")) + "\n",
              REPORT: render_report(summary)}
    destination = Path(plan.base) / f"{'-'.join(plan.scenarios)}.{plan.first_seed}.{plan.seeds}{plan.probe_suffix}"
    for filename, content in result.items():
        write_atomic(destination / filename, content)
    return result


def _tasks(scheduler, plan: Plan) -> list[dict]:
    signatures = {f"{plan.family}/{name}" for name, _, _ in [*plan.shards(True), *plan.shards()]}
    return [r for r in scheduler.load_state()["tasks"] if r.get("signature") in signatures]


def status_v1(scheduler, plan: Plan) -> dict:
    state = _invoke(scheduler, plan, "status")
    state.pop("completed")
    tasks = _tasks(scheduler, plan)
    return {**state, "scheduler": dict(Counter(t["status"] for t in tasks)),
            "running": dict(Counter(t.get("node") for t in tasks if t["status"] == "running")),
            "failed_examples": [{k: t.get(k) for k in ("id", "signature", "node", "log_path")}
                                for t in tasks if t["status"] == "failed"][:3]}


def _available_nodes(scheduler) -> list[str]:
    with ThreadPoolExecutor(max_workers=len(remote.NODES)) as pool:
        probes = pool.map(scheduler.probe_node, remote.NODES)
        nodes = [node for node, probe in zip(remote.NODES, probes)
                 if probe.get("alive") and probe.get("free_cpu", 0) >= 1
                 and probe.get("free_ram_mb", 0) >= RAM_MB]
    if not nodes:
        raise RuntimeError("No available scheduleurm CPU node")
    return nodes


def submit_v1(scheduler, plan: Plan, *, canary=False) -> dict:
    state = _invoke(scheduler, plan, "canary" if canary else "status")
    if not canary and not state["canary_passed"]:
        raise ValueError("A valid eight-lane S4 canary on this revision is required before submit")
    active = [t for t in _tasks(scheduler, plan) if t["status"] in ACTIVE]
    skip = set(state["completed"]) | {t["signature"].rsplit("/", 1)[1] for t in active}
    if all(name in skip for name, _, _ in plan.shards(canary)):
        return {"submitted_count": 0, "task_ids": [t["id"] for t in active
                if canary == t["signature"].endswith("/canary")]}
    tasks = build_task_specs_v1(plan, canary=canary, nodes=_available_nodes(scheduler), skip=skip)
    common = dict(intent_label=plan.family, intent_ttl=900, lock_timeout=60)
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".track-a-submit-") as folder:
        path = Path(folder) / "tasks.jsonl"
        path.write_text("".join(json.dumps(task) + "\n" for task in tasks), encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf):
            scheduler.cmd_submit_jsonl(argparse.Namespace(
                file=str(path), stdin=False, trusted=True, json=True, **common))
        receipt = json.loads(buf.getvalue())
    ids = [task["id"] for task in receipt["submitted"]]
    if len(ids) != len(tasks) or len(set(ids)) != len(ids):
        raise RuntimeError("Incomplete scheduleurm submission receipt")
    with redirect_stdout(sys.stderr):
        scheduler.cmd_dispatch(argparse.Namespace(algorithm=None, hard_rule_mode=None,
            dispatch_task_ids=ids, bulk_window=True, **common))
    return {"submitted_count": len(ids), "task_ids": ids}


def canary_v1(scheduler, plan: Plan, *, timeout: int = 900) -> dict:
    receipt = submit_v1(scheduler, plan, canary=True)
    deadline = time.monotonic() + timeout
    while True:
        if _invoke(scheduler, plan, "canary")["canary_passed"]:
            return {**receipt, "status": "CANARY_PASS", "scenario_id": "S4", "seed": CANARY_SEED}
        for task in _tasks(scheduler, plan):
            if task.get("id") in receipt["task_ids"] and task["status"] not in ACTIVE:
                raise RuntimeError(f"Canary ended without a valid shard, inspect {task.get('log_path')}")
        if time.monotonic() >= deadline:
            raise TimeoutError(f"No verified canary by deadline for {receipt['task_ids']}")
        time.sleep(5)


def reduce_v1(scheduler, plan: Plan, output_dir: Path) -> dict:
    result = _invoke(scheduler, plan, "reduce")
    if set(result) != {SUMMARY, REPORT}:
        raise ValueError("Expected only the Phase 1 summary and report")
    for name, content in result.items():
        write_atomic(output_dir / name, content)
    return {"status": "REDUCED", "files": [str(output_dir / name) for name in result]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("stage", "canary", "submit", "status", "reduce"))
    parser.add_argument("--scenarios", default=",".join(SCENARIOS))
    parser.add_argument("--seeds", type=int, default=64)
    parser.add_argument("--first-seed", type=int, default=CANARY_SEED + 1)
    parser.add_argument("--probes", type=select_probes, default=DEFAULT_PROBES,
                        help="Comma-separated H1..H5 (default H1,H3), all, or none")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--canary-timeout", type=int, default=900)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    plan = Plan(source_sha256_v1(), tuple(s.strip() for s in args.scenarios.split(",")),
                args.seeds, args.first_seed, args.probes)
    if args.dry_run:
        specs = (build_task_specs_v1(plan, canary=args.operation == "canary")
                 if args.operation in ("canary", "submit") else [])
        result = {"operation": args.operation, "dry_run": True, **asdict(plan),
                  "planned_shards": len(specs), "example": specs[0] if specs else None,
                  "source_file_count": len(sources_v1()), "bridge_sha256": BRIDGE_SHA256}
    else:
        sys.path.insert(0, str(Path.home() / "mine_code/scheduleurm/skill"))
        import scheduler
        if args.operation == "stage":
            result = stage_sources_v1(scheduler, plan)
        elif args.operation == "canary":
            result = canary_v1(scheduler, plan, timeout=args.canary_timeout)
        elif args.operation == "submit":
            result = submit_v1(scheduler, plan)
        elif args.operation == "status":
            result = status_v1(scheduler, plan)
        else:
            output = args.output_dir or ROOT / "results/track-a-phase1" / plan.probe_suffix.lstrip("-")
            result = reduce_v1(scheduler, plan, output)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
