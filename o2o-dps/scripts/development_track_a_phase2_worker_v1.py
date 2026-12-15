"""Run one paired Phase 2 shard, resuming only a matching complete result."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import math
from pathlib import Path
import signal
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.track_a_option_teacher_v2 import DEFAULT_MAX_ENTRIES
from o2o_dps.track_a_phase2_bridge_v1 import resolve_bridge, verify_bridge
from o2o_dps.track_a_phase2_environment_v1 import PROFILES, SCENARIOS, build_scene, s6_fixture_required
from o2o_dps.track_a_phase2_runner_v1 import (
    BASES, MODES, _ENV_FIELDS, _eval_seed, _requires_v30, run_phase2_shard, validate_shard,
)
from scripts.development_track_a_phase1_worker_v1 import write_atomic

PREFIX = "TRACK_A_JSON:"
SHARD_TIMEOUT_S = 600


def add_settings(parser):
    parser.add_argument("--mode", choices=MODES, default="phase2_matrix")
    parser.add_argument("--v30-profile", choices=PROFILES, default="v29")
    parser.add_argument("--entry-mode", choices=("fresh", "historical_entry"), default="fresh")
    parser.add_argument("--starting-rage", type=float, default=35.0)
    parser.add_argument("--armor-mode", choices=("native", "empirical"))
    parser.add_argument("--press-ms", type=int, default=250)
    parser.add_argument("--env-tick-ms", type=int, default=50)
    parser.add_argument("--press-phase-ms", type=int, default=0)
    parser.add_argument("--hysteresis-ms", type=int, default=1000)
    parser.add_argument("--ww-reserve-window-ms", type=int, default=1500)
    parser.add_argument("--base", choices=(*BASES, "both"), default="contra")
    parser.add_argument("--max-entries", type=int, default=DEFAULT_MAX_ENTRIES)
    parser.add_argument("--shard-timeout-s", type=float, default=SHARD_TIMEOUT_S)
    parser.add_argument("--policy-artifact", type=Path)
    parser.add_argument("--legacy-coupled-ticks", action="store_true")
    parser.add_argument("--allow-1t-precast", action="store_true")
    parser.add_argument("--require-s6-fixture", action="store_true", default=None)
    for flag in ("s6-empirical-armor", "s6-per-target-background", "h3b-ww", "h3b-cleave"):
        parser.add_argument("--" + flag, action=argparse.BooleanOptionalAction,
                            default=True if flag == "s6-per-target-background" else None)


def settings(args):
    parser = argparse.ArgumentParser(add_help=False)
    add_settings(parser)
    params = {k: getattr(args, k) for k in vars(parser.parse_args([]))
              if k not in ("mode", "policy_artifact", "shard_timeout_s")}
    # With legacy physics, only an explicit request changes R1-C's armor owner.
    params["r1c_empirical_armor"] = (args.v30_profile == "v29" and args.armor_mode is None
                                     and args.s6_empirical_armor is True)
    params["s6_empirical_armor"] = args.s6_empirical_armor is not False
    params["require_s6_fixture"] = s6_fixture_required(
        args.require_s6_fixture, args.s6_per_target_background, args.legacy_coupled_ticks)
    return params


def requires_v30(scenarios, params):
    """Preflight all requested scenes, including the ones outside the canary."""
    env = {k: params[k] for k in _ENV_FIELDS if k in params}
    requirements = [_requires_v30(build_scene(sid, **env)) for sid in scenarios]
    return any(requirements)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read_verified(path, sid, seed, mode, bridge_hash, policy_hash, params):
    _eval_seed(seed)
    shard = json.loads(path.read_bytes())
    validate_shard(shard)
    cfg = {"v30_calibration": None, "policy_sha256": policy_hash, **params}
    if (shard["scenario_id"], shard["seed"], shard["mode"], shard["bridge_sha256"], shard["config"]) != (
            sid, seed, mode, bridge_hash, cfg):
        raise ValueError("stale Phase 2 result")
    return shard


@contextmanager
def watchdog(seconds, subject):
    """Bound a POSIX CLI operation even if an inner library ignores its timeout."""
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError(f"{subject} timeout must be finite and positive")
    if not hasattr(signal, "setitimer") or threading.current_thread() is not threading.main_thread():
        yield
        return

    def expired(signum, frame):
        raise TimeoutError(f"{subject} exceeded {seconds:g}s watchdog")

    previous = signal.signal(signal.SIGALRM, expired)
    started = time.monotonic()
    timer, interval = signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
        if timer:
            signal.setitimer(signal.ITIMER_REAL, max(1e-6, timer - (time.monotonic() - started)), interval)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    add_settings(parser)
    parser.add_argument("--scenario-id", choices=SCENARIOS, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--bridge", type=Path)
    parser.add_argument("--bridge-sha256")
    parser.add_argument("--policy-sha256")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    _eval_seed(args.seed)
    try:
        with watchdog(args.shard_timeout_s, "Phase 2 shard"):
            return _run(args)
    except TimeoutError as error:
        failure = {"status": "TIMEOUT", "scenario_id": args.scenario_id, "seed": args.seed,
                   "mode": args.mode, "shard_timeout_s": args.shard_timeout_s, "error": str(error)}
        write_atomic(args.output.with_name(args.output.name + ".failure.json"), json.dumps(failure) + "\n")
        print(PREFIX + json.dumps(failure), file=sys.stderr)
        raise


def _run(args):
    params = settings(args)
    required = requires_v30((args.scenario_id,), params)
    args.bridge = resolve_bridge(args.bridge, require_v30=required)
    binary = verify_bridge(args.bridge, require_v30=required)
    policy = digest(args.policy_artifact) if args.policy_artifact else None
    if ((args.bridge_sha256 and args.bridge_sha256 != binary)
            or (args.policy_sha256 and args.policy_sha256 != policy)):
        raise ValueError("unexpected bridge or policy SHA-256")
    output = args.output
    resumed = False
    if not args.force and output.is_file():
        try:
            read_verified(output, args.scenario_id, args.seed, args.mode, binary, policy, params)
            resumed = True
        except (ValueError, TypeError, KeyError, AttributeError, IndexError):
            pass
    if not resumed:
        shard = run_phase2_shard(args.mode, args.scenario_id, args.seed, args.bridge,
                                 policy_artifact=args.policy_artifact, **params)
        if binary != shard["bridge_sha256"] or policy != shard["config"]["policy_sha256"]:
            raise ValueError("bridge or policy changed during execution")
        write_atomic(output, json.dumps(shard, separators=(",", ":"), allow_nan=False) + "\n")
    print(PREFIX + json.dumps({"status": "RESUMED" if resumed else "COMPLETE", "path": str(output),
                               "bridge_sha256": binary, "bytes": output.stat().st_size}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
