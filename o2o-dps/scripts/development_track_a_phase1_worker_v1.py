"""Run one paired Track A scenario and publish its validated shard atomically."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.track_a_phase1_pilot_v1 import (
    BRIDGE_SHA256, DEFAULT_PROBES, LANES, PROBES, SCENARIOS, run_shard, validate_shard,
)


def verify_bridge(path: Path) -> None:
    if not path.is_file() or not os.access(path, os.X_OK):
        raise ValueError(f"Missing executable v29 bridge at {path}")
    if hashlib.sha256(path.read_bytes()).hexdigest() != BRIDGE_SHA256:
        raise ValueError(f"v29 bridge SHA-256 mismatch at {path}")


def read_verified(path: Path, scenario_id: str, seed: int, lanes=LANES, probes=DEFAULT_PROBES) -> dict:
    shard = json.loads(path.read_bytes())
    if not isinstance(shard, dict):
        raise ValueError("Expected a Phase 1 shard object")
    validate_shard(shard, scenario_id, seed, lanes=lanes, probes=probes)
    return shard


def write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.",
                                         mode="w", encoding="utf-8", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(content)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _select(value: str, choices: tuple[str, ...]) -> tuple[str, ...]:
    if value == "all":
        return choices
    values = [part.strip() for part in value.split(",")]
    if len(values) != len(set(values)) or set(values).difference(choices):
        raise ValueError(f"Expected distinct names from {','.join(choices)} or all")
    return tuple(item for item in choices if item in values)


def select_probes(value: str) -> tuple[str, ...]:
    return () if value == "none" else _select(value, PROBES)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario-id", choices=SCENARIOS, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--lanes", default="all", help="all or comma-separated lane IDs")
    parser.add_argument("--bridge", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--force", action="store_true")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--probes", "--ablation-probes", type=select_probes, nargs="?", const="all",
                       default=DEFAULT_PROBES, help="Enable these probes (default H1,H3), all, or none")
    group.add_argument("--probe-ablation", action="append",
                       help="Disable named probes, e.g. H1,H2. Repeatable.")
    args = parser.parse_args(argv)
    try:
        lanes = _select(args.lanes, LANES)
        if args.probe_ablation:
            disabled = _select(",".join(args.probe_ablation), PROBES)
            probes = tuple(h for h in PROBES if h not in disabled)
        else:
            probes = args.probes
    except ValueError as error:
        parser.error(str(error))

    os.environ["GOMAXPROCS"] = "1"
    start = time.monotonic()
    bridge = args.bridge.resolve()
    verify_bridge(bridge)
    identity = (args.scenario_id, args.seed)
    if not args.force and args.output.is_file():
        try:
            read_verified(args.output, *identity, lanes=lanes, probes=probes)
        except (ValueError, TypeError, KeyError, AttributeError, IndexError) as error:
            print(f"Recomputing stale or incomplete shard ({error})", file=sys.stderr)
        else:
            print(json.dumps({"status": "RESUMED", "output": str(args.output)}))
            return 0
    shard = run_shard(*identity, bridge=bridge, lanes=lanes, probes=probes)
    validate_shard(shard, *identity, lanes=lanes, probes=probes)
    write_atomic(args.output, json.dumps(shard, separators=(",", ":"), allow_nan=False) + "\n")
    print(json.dumps({"status": "COMPLETE", "output": str(args.output),
                      "bytes": args.output.stat().st_size, "seconds": time.monotonic() - start}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
