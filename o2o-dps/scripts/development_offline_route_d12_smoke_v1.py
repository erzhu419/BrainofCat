"""Linux-fork native lanes on a spent seed; no selection/promotion evidence."""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import dataclass, replace
import json
import multiprocessing
from pathlib import Path
import sys
from time import perf_counter
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.causal_guard_v1 import ObservableCausalGuardV1
from o2o_dps.offline_route_authority_runtime_v1 import restore_native_route_case_authority_v1
from o2o_dps.offline_route_campaign_profile_v1 import D10_PROFILE, D12_GENERATION_PROFILES
from o2o_dps.offline_wave_feedback_fragments_v1 import fragment_wave_program_from_dict_v1
from scripts import development_offline_route_d6_native_seed_v1 as native
from scripts import development_offline_route_d6_remote_v1 as remote


SPENT_SEED = 2026102563


@dataclass(frozen=True)
class _SmokeContextV1:
    args: argparse.Namespace
    base: Any
    manifests: tuple[Mapping[str, Any], ...]
    successor_wave_id: str


_SMOKE_CONTEXT_V1: _SmokeContextV1 | None = None


def smoke_manifests_v1(authority: Mapping[str, Any], old_authority: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    """Actual retention, exact no-edit parent, old-wire control, phase probe."""
    manifests = authority["selection_contract"]["candidate_manifests"]
    retention = next(row for row in manifests if row["role"] == "RETENTION")
    unchanged = next(row for row in manifests if row["candidate_id"] == "d12-g1-fragment-candidate-0002")
    control = next(row for row in old_authority["selection_contract"]["candidate_manifests"]
                   if row["candidate_id"] == "d10-fragment-candidate-0042")
    if unchanged["behavior_key"] != control["behavior_key"]:
        raise ValueError("D12 exact old parent does not match the D10 behavior")
    # A deliberately labeled diagnostic clone guarantees an observable entry
    # branch at the known wave's healthy initial state. It is not a new panel
    # candidate and cannot be nominated by this smoke test.
    program = fragment_wave_program_from_dict_v1(unchanged["program"])
    if not program.fragments:
        raise ValueError("phase smoke needs a finite exact-parent fragment")
    first = replace(program.fragments[0], entry_guard=ObservableCausalGuardV1(
        target_index=0, target_hp_pct_lte=20))
    probe = replace(program, program_id="diagnostic-only-d12-execute-entry-smoke",
        parent_program_id=program.program_id, fragments=(first, *program.fragments[1:]))
    phase = {"candidate_id": probe.program_id, "role": "SEARCHED",
             "behavior_key": probe.behavior_key(), "program": probe.to_dict()}
    return tuple(deepcopy(row) for row in (retention, unchanged, control, phase))


def smoke_args_v1(authority_path: Path, authority: Mapping[str, Any]) -> argparse.Namespace:
    argv = list(remote._d2_argv()[2:])
    index = argv.index("--seed-count")
    del argv[index:index + 2]
    for flag, value in (("--simulator-seed", SPENT_SEED), ("--teammate-seed", SPENT_SEED + 100_000),
                        ("--lane-workers", 1), ("--bridge", remote.D6_BRIDGE_REMOTE)):
        argv[argv.index(flag) + 1] = str(value)
    profile = D12_GENERATION_PROFILES[0]
    argv.extend(("--phase", "selection", "--implementation-revision", profile.implementation_revision,
        "--runner-interface-revision", profile.runner_interface_revision,
        "--campaign-authority", str(authority_path),
        # Direct _run_lane_v1 restores the already-frozen authority in memory;
        # it does not invoke the production shard's artifact digest loader.
        "--campaign-authority-sha256", "UNUSED_DIRECT_SPENT_SEED_DIAGNOSTIC",
        "--campaign-id", authority["selection_contract"]["campaign_id"],
        "--expected-lane-count", "7", "--compact-output-only"))
    return native.build_argument_parser_v1().parse_args(argv)


def compact_diagnostic_v1(*, endpoint: Mapping[str, Any], outcome: Any,
                          observations: Any, wave_audits: Mapping[str, Any],
                          successor_wave_id: str, **_unused: Any) -> dict[str, Any]:
    unlock = endpoint.get("actual_gate_unlock_ms")
    cutoff = unlock if type(unlock) is int else 0
    receipts = [row for row in outcome.receipts if type(row.get("state_time_ms")) is int
                and row["state_time_ms"] >= cutoff]
    accepted = Counter(row["kind"] for row in receipts
                       if row.get("kind") in {"TERMINAL_GCD", "QUEUE_SET", "OPTIONAL_OFF_GCD_EXECUTED"})
    wait_ms = 0
    starts = {i: observation.visibility_cutoff_ms for i, (observation, _) in enumerate(observations)}
    for row in outcome.receipts:
        if row.get("kind") != "TERMINAL_WAIT":
            continue
        index = row["decision_index"]
        start = starts[index]
        # Native route WAIT receipts retain the pre-wait timestamp. The next
        # observed checkpoint (or terminal endpoint) supplies actual elapsed
        # time, including an event interrupt shorter than configured wait_ms.
        end = starts[index + 1] if index + 1 in starts else outcome.elapsed_ms
        wait_ms += max(0, end - max(cutoff, start))
    events = [row for row in wave_audits.get(successor_wave_id, ())
              if row.get("kind") in {"FRAGMENT_ENTRY_SKIPPED", "FRAGMENT_EXIT_GUARD_SATISFIED"}]
    fallback_calls = next((row.get("domain_fallback_calls")
        for row in wave_audits.get(successor_wave_id, ())
        if row.get("kind") == "ROUTE_WAVE_SESSION_DIAGNOSTIC"), None)
    return {
        "accepted_gcd_count": accepted["TERMINAL_GCD"], "accepted_queue_set_count": accepted["QUEUE_SET"],
        "accepted_off_gcd_count": accepted["OPTIONAL_OFF_GCD_EXECUTED"],
        "successor_domain_fallback_calls": fallback_calls,
        "successor_actual_terminal_wait_ms": wait_ms,
        "guard_transition_counts": dict(Counter(row["kind"] for row in events)),
        "guard_transition_reasons": [{"kind": row["kind"], "fragment_index": row["fragment_index"],
            "state_time_ms": row["state_time_ms"], "failed_predicates": row.get("failed_predicates", []),
            "observed": row.get("observed", {})} for row in events[:8]],
    }


def compact_endpoint_v1(row: Mapping[str, Any]) -> dict[str, Any]:
    return {"candidate_id": row["candidate_id"], "technical_valid": row["technical_valid"],
        "route_terminal_status": row["route_terminal"]["status"],
        "route_terminal_elapsed_ms": row["route_terminal"]["elapsed_ms"],
        **{name: row[name] for name in ("successor_cleared", "successor_focal_effective_damage",
            "successor_residual_required_health_fraction", "actual_gate_unlock_ms")}}


def _smoke_progress_v1(event: str, candidate_id: str, **fields: Any) -> None:
    sys.stderr.write(json.dumps({"event": event, "candidate_id": candidate_id, **fields}) + "\n")
    sys.stderr.flush()


def _run_smoke_lane_index_v1(lane_index: int) -> dict[str, Any]:
    context = _SMOKE_CONTEXT_V1
    if context is None:
        raise RuntimeError("fork smoke context is not initialized")
    manifest = context.manifests[lane_index]
    diagnostic: dict[str, Any] = {}

    def capture(**kwargs: Any) -> None:
        diagnostic.update(compact_diagnostic_v1(successor_wave_id=context.successor_wave_id, **kwargs))

    started = perf_counter()
    candidate_id = manifest["candidate_id"]
    _smoke_progress_v1("D12_NATIVE_SMOKE_LANE_STARTED", candidate_id)
    try:
        row = native._run_lane_v1(args=context.args, base_compiled=context.base, manifest=manifest,
                                  diagnostic_callback=capture)
        if row.get("technical_valid") is not True:
            raise RuntimeError(f"native smoke invalid: {row.get('technical_invalid_reason')}: "
                               f"{row.get('replay_invalid_reason')}")
        if lane_index >= 4 and (diagnostic.get("accepted_gcd_count", 0) < 1
                                or diagnostic.get("successor_domain_fallback_calls") != 0):
            raise RuntimeError(f"source baseline lacks accepted native GCDs or has fallback: {diagnostic}")
        lane = {**compact_endpoint_v1(row),
                "wall_seconds": round(perf_counter() - started, 3), **diagnostic}
        _smoke_progress_v1("D12_NATIVE_SMOKE_LANE_COMPLETE", candidate_id,
                          accepted_gcd_count=lane["accepted_gcd_count"], wall_seconds=lane["wall_seconds"])
        return lane
    except Exception as error:
        _smoke_progress_v1("D12_NATIVE_SMOKE_LANE_FAILED", candidate_id, error=str(error)[-400:])
        raise RuntimeError(f"native smoke candidate {candidate_id} failed: {error}") from error


def run_smoke_lanes_v1(args: argparse.Namespace, base: Any,
                       manifests: Sequence[Mapping[str, Any]], *,
                       successor_wave_id: str) -> list[dict[str, Any]]:
    """Four Linux fork workers; inherit the restored case without serialization."""
    global _SMOKE_CONTEXT_V1
    _SMOKE_CONTEXT_V1 = _SmokeContextV1(args, base, tuple(manifests), successor_wave_id)
    try:
        with ProcessPoolExecutor(max_workers=4, mp_context=multiprocessing.get_context("fork")) as pool:
            futures = [pool.submit(_run_smoke_lane_index_v1, index) for index in range(len(manifests))]
            return [future.result() for future in futures]
    finally:
        _SMOKE_CONTEXT_V1 = None


def run_native_smoke_on_node_v1() -> dict[str, Any]:
    from scripts.development_offline_route_d12_remote_v1 import freeze_baselines_on_node_v1

    profile = D12_GENERATION_PROFILES[0]
    results = Path(remote.RUNTIME) / remote.RESULTS_RELATIVE
    authority_path = results / profile.authority_filename
    authority = json.loads(authority_path.read_text(encoding="utf-8"))
    old = json.loads((results / D10_PROFILE.authority_filename).read_text(encoding="utf-8"))
    args = smoke_args_v1(authority_path, authority)
    base = restore_native_route_case_authority_v1(authority["native_route_case"])
    successor = base.route_program.cells[1].wave_id
    baselines = freeze_baselines_on_node_v1()["manifests"]
    if len(baselines) != 3:
        raise ValueError("native smoke requires all three full source-controller baselines")
    lanes = run_smoke_lanes_v1(args, base,
        (*smoke_manifests_v1(authority, old), *baselines), successor_wave_id=successor)
    comparison_fields = ("route_terminal_status", "successor_cleared", "successor_focal_effective_damage",
        "successor_residual_required_health_fraction", "actual_gate_unlock_ms", "route_terminal_elapsed_ms",
        "accepted_gcd_count", "accepted_queue_set_count", "accepted_off_gcd_count",
        "successor_actual_terminal_wait_ms")
    if any(lanes[1][field] != lanes[2][field] for field in comparison_fields):
        raise RuntimeError("exact old-parent wire changed native endpoints or accepted execution")
    if not lanes[3]["guard_transition_counts"]:
        raise RuntimeError("known spent-seed phase probe produced no observable guard transition")
    return {"status": "D12_SPENT_SEED_NATIVE_SMOKE_PASS", "simulator_seed": SPENT_SEED,
        "teammate_seed": SPENT_SEED + 100_000, "fresh_evaluation_evidence": False,
        "selection_or_promotion_allowed": False, "exact_old_parent_native_equivalence": True,
        "all_three_source_baselines_native_execution_verified": True,
        "phase_probe_is_diagnostic_only_not_frozen_panel_candidate": True, "lanes": lanes}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node-worker", action="store_true", required=True)
    parser.parse_args()
    print(json.dumps(run_native_smoke_on_node_v1(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
