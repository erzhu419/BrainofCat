"""Spent-seed source-floor equivalence and native short-block diagnostics.

Full endpoints and accepted execution sequences stay inside the node process;
only adjudicated equivalence, ownership and item/action counts are returned.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import dataclass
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
from o2o_dps.offline_route_baseline_program_v1 import (
    IMPORTED_BASELINE_WAVE_PROGRAM_SCHEMA_V1, imported_baseline_wave_program_from_dict_v1,
)
from o2o_dps.offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, GuardedActionV1, GuardedQueueV1, feedback_fragment_from_dict_v1,
)
from o2o_dps.offline_wave_source_fragment_program_v1 import (
    SOURCE_FRAGMENT_PROGRAM_SCHEMA_V1, SourceFragmentWaveProgramV1,
    source_fragment_wave_program_from_dict_v1,
)
from o2o_dps.sim_bridge import ActionRef
from scripts import development_offline_route_d6_native_seed_v1 as native
from scripts import development_offline_route_d6_remote_v1 as remote
from scripts import development_offline_route_d12_items_smoke_v1 as items
from scripts import development_offline_route_d12_smoke_v1 as smoke

AUTHORITY_FILENAME = "d900-d13-source-blocks-campaign-authority-v1.json"
SOURCE_POOL_FILENAME = "d900-d12-confirmed-source-pool-v1.json"
BASELINES = ("CAT", "CONTRA_NEW", "CONTRA_DEPLOYED")
_ACCEPTED_KINDS = frozenset({"SET_TARGET", "START_ATTACK", "START_ATTACK_ALREADY_ACTIVE",
    "STOP_CAST", "OPTIONAL_OFF_GCD_EXECUTED", "QUEUE_SET", "QUEUE_CANCEL",
    "QUEUE_CANCEL_ALREADY_CLEAR", "TERMINAL_GCD", "TERMINAL_WAIT",
    "TERMINAL_WAIT_EXTERNAL_PRESS_ABSTAIN"})
_ACTION_KINDS = frozenset({"TERMINAL_GCD", "QUEUE_SET", "OPTIONAL_OFF_GCD_EXECUTED"})
_PRIVATE_FIELDS = ("_endpoint_for_equivalence", "_accepted_sequence_for_equivalence")


def _manifest(program: Any) -> dict[str, Any]:
    return {"candidate_id": program.program_id, "role": "SEARCHED",
            "behavior_key": program.behavior_key(), "program": program.to_dict()}


def source_block_smoke_manifests_v1(authority: Mapping[str, Any],
        source_pool: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    """Three frozen raw sources, three exact empty wrappers, two scoped probes."""
    candidates = authority["selection_contract"]["candidate_manifests"]
    raw = [next(row for row in candidates
        if row["program"].get("schema") == IMPORTED_BASELINE_WAVE_PROGRAM_SCHEMA_V1
        and row["program"]["baseline_id"] == baseline) for baseline in BASELINES]
    sources = [imported_baseline_wave_program_from_dict_v1(row["program"]) for row in raw]
    empty = [_manifest(SourceFragmentWaveProgramV1(
        program_id=f"diagnostic-only-d13-empty::{baseline}", source_program=source))
        for baseline, source in zip(BASELINES, sources, strict=True)]
    confirmed_slam_refs = set(ref for wire in source_pool["fragments"]
        for fragment in (feedback_fragment_from_dict_v1(wire),)
        if any(rule.action_ref.spell_id == 45961 for rule in fragment.gcd_rules)
        for ref in fragment.source_refs if ref.startswith("chronicle:"))
    if not confirmed_slam_refs:
        raise ValueError("source-block smoke requires a confirmed-GO Slam donor")
    donor = None
    for row in candidates:
        if row["program"].get("schema") != SOURCE_FRAGMENT_PROGRAM_SCHEMA_V1:
            continue
        program = source_fragment_wave_program_from_dict_v1(row["program"])
        if (program.source_program.baseline_id == "CAT" and program.fragments
                and program.fragments[0].gcd_rules
                and program.fragments[0].gcd_rules[0].action_ref.spell_id == 45961
                and confirmed_slam_refs.intersection(program.fragments[0].source_refs)):
            donor = row
            break
    if donor is None:
        raise ValueError("frozen D13 authority lacks its Cat plus confirmed-GO Slam probe")
    wait_fragment = FeedbackFragmentV1("diagnostic-only-d13-queue-wait-300ms",
        gcd_rules=(GuardedActionV1(ActionRef(spell_id=45961),
            ObservableCausalGuardV1(rage_gte=100)),),
        queue_rules=(GuardedQueueV1(ActionRef(spell_id=25286, tag=1)),),
        max_elapsed_ms=300, source_refs=("D13_SPENT_SEED_QUEUE_WAIT_DIAGNOSTIC",))
    wait = _manifest(SourceFragmentWaveProgramV1(
        program_id="diagnostic-only-d13-Cat-queue-wait-300ms", source_program=sources[0],
        fragments=(wait_fragment,)))
    return tuple(deepcopy(row) for row in (*raw, *empty, donor, wait))


def _action_token(row: Mapping[str, Any]) -> tuple[Any, ...]:
    return (row.get("kind"), row.get("state_time_ms"),
            tuple(sorted(row.get("action", {}).items())))


def accepted_execution_sequence_v1(receipts: Sequence[Mapping[str, Any]],
        observations: Sequence[Any]) -> list[dict[str, Any]]:
    """Ordinal-free native operation sequence, including control and waits."""
    targets = {}
    for index, (observation, _) in enumerate(observations):
        policy_target = observation.state.get("target_index")
        mapping = observation.policy_to_simulator_target_index
        targets[index] = (mapping[policy_target] if type(policy_target) is int
            and 0 <= policy_target < len(mapping) else None)
    current_target, last_decision = None, None
    result = []
    for row in receipts:
        if row.get("kind") not in _ACCEPTED_KINDS:
            continue
        decision_index = row.get("decision_index")
        if decision_index != last_decision:
            current_target = targets.get(decision_index, current_target)
            last_decision = decision_index
        if row["kind"] == "SET_TARGET":
            current_target = row["simulator_target_index"]
        operation = {name: deepcopy(row[name]) for name in ("kind", "state_time_ms", "action",
            "accepted", "changed", "wait_ms", "queue_state_after_acceptance") if name in row}
        operation["simulator_target_index"] = current_target
        result.append(operation)
    return result


def capture_source_block_diagnostic_v1(*, endpoint: Mapping[str, Any], outcome: Any,
        observations: Sequence[Any], wave_audits: Mapping[str, Any], successor_wave_id: str,
        successor_horizon_ms: int, raw_source_calls: Sequence[Mapping[str, Any]],
        **_unused: Any) -> dict[str, Any]:
    base = items.compact_items_diagnostic_v1(endpoint=endpoint, outcome=outcome,
        observations=observations, wave_audits=wave_audits, successor_wave_id=successor_wave_id,
        successor_horizon_ms=successor_horizon_ms, raw_source_calls=raw_source_calls)
    unlock = endpoint["actual_gate_unlock_ms"]
    native_actions = Counter(_action_token(row) for row in outcome.receipts
        if row.get("kind") in _ACTION_KINDS and row.get("state_time_ms", -1) >= unlock)
    ownership: Counter[str] = Counter()
    audit = wave_audits.get(successor_wave_id, ())
    active_times = {row["state_time_ms"] for row in audit
        if row.get("kind") == "SOURCE_FRAGMENT_DECISION_SELECTED" and row.get("active_block") is True}
    claimed, block_gcd_tokens = Counter(), Counter()
    for row in audit:
        if row.get("kind") not in {"SEARCHED_PROPOSAL_EXECUTION_CONFIRMED",
                                   "SEARCHED_PROPOSAL_ACTION_NOT_EXECUTED"}:
            continue
        for accepted in row.get("accepted_actions", ()):
            token = _action_token(accepted)
            claimed[token] += 1
            if claimed[token] > native_actions[token]:
                raise RuntimeError("source/block ownership claims an action absent from native receipts")
            owner = accepted.get("owner_kind", "SOURCE")
            ownership[f"{owner}::{accepted['kind']}"] += 1
            if accepted["kind"] == "TERMINAL_GCD" and (
                    row.get("active_block") is True or owner == "FRAGMENT_GCD"):
                block_gcd_tokens[token] += 1
    waits = [row for row in outcome.receipts if row.get("kind") == "TERMINAL_WAIT"
        and row.get("state_time_ms") in active_times]
    gcds_during_block = [row for row in outcome.receipts if row.get("kind") == "TERMINAL_GCD"
        and row.get("state_time_ms") in active_times]
    first_block_ms = min(active_times, default=None)
    first_block_observation = next((observation for observation, _ in observations
        if observation.visibility_cutoff_ms == first_block_ms), None)
    compact = {name: base[name] for name in ("accepted_item_count_by_id",
        "successor_accepted_gcd_count", "successor_accepted_queue_set_count",
        "successor_accepted_off_gcd_count", "successor_domain_fallback_calls",
        "successor_duration_ms", "successor_endpoint_within_horizon")}
    compact.update(accepted_action_count_by_owner=dict(ownership),
        block_native_wait_count=len(waits),
        block_native_gcd_count=max(len(gcds_during_block), sum(block_gcd_tokens.values())),
        first_block_rage=(first_block_observation.state.get("power", {}).get("current")
            if first_block_observation is not None else None),
        source_item_raw_call_count=base["raw_source_item_call_count"])
    compact["_endpoint_for_equivalence"] = {key: deepcopy(value) for key, value in endpoint.items()
        if key not in {"candidate_id", "behavior_key", "successor_execution_phenotype"}}
    compact["_accepted_sequence_for_equivalence"] = accepted_execution_sequence_v1(
        outcome.receipts, observations)
    return compact


@dataclass(frozen=True)
class _SourceBlockSmokeContextV1:
    args: argparse.Namespace
    base: Any
    manifests: tuple[Mapping[str, Any], ...]
    successor_wave_id: str
    successor_horizon_ms: int


_SOURCE_BLOCK_SMOKE_CONTEXT_V1: _SourceBlockSmokeContextV1 | None = None


def _run_source_block_smoke_lane_index_v1(index: int) -> dict[str, Any]:
    context = _SOURCE_BLOCK_SMOKE_CONTEXT_V1
    if context is None:
        raise RuntimeError("fork source-block smoke context is not initialized")
    manifest = context.manifests[index]
    diagnostic: dict[str, Any] = {}
    raw_calls: list[dict[str, Any]] = []

    def capture(**kwargs: Any) -> None:
        if kwargs["endpoint"]["technical_valid"] is True:
            diagnostic.update(capture_source_block_diagnostic_v1(
                successor_wave_id=context.successor_wave_id,
                successor_horizon_ms=context.successor_horizon_ms,
                raw_source_calls=raw_calls, **kwargs))

    candidate_id, started = manifest["candidate_id"], perf_counter()
    smoke._smoke_progress_v1("D13_SOURCE_BLOCK_SMOKE_LANE_STARTED", candidate_id)
    try:
        with items.observe_raw_source_items_v1(raw_calls):
            row = native._run_lane_v1(args=context.args, base_compiled=context.base,
                manifest=manifest, diagnostic_callback=capture)
        if row["technical_valid"] is not True:
            raise RuntimeError(f"native source-block smoke invalid: {row.get('technical_invalid_reason')}: "
                               f"{row.get('replay_invalid_reason')}")
        if (diagnostic["successor_accepted_gcd_count"] < 1
                or diagnostic["successor_domain_fallback_calls"] != 0
                or diagnostic["successor_endpoint_within_horizon"] is not True):
            raise RuntimeError("source-block smoke requires accepted native GCDs, zero fallback and bounded horizon")
        result = {**smoke.compact_endpoint_v1(row), **diagnostic,
                  "wall_seconds": round(perf_counter() - started, 3)}
        smoke._smoke_progress_v1("D13_SOURCE_BLOCK_SMOKE_LANE_COMPLETE", candidate_id,
            wall_seconds=result["wall_seconds"])
        return result
    except Exception as error:
        smoke._smoke_progress_v1("D13_SOURCE_BLOCK_SMOKE_LANE_FAILED", candidate_id, error=str(error)[-400:])
        raise RuntimeError(f"native source-block smoke candidate {candidate_id} failed: {error}") from error


def run_source_block_smoke_lanes_v1(args: argparse.Namespace, base: Any,
        manifests: Sequence[Mapping[str, Any]], *, successor_wave_id: str,
        successor_horizon_ms: int) -> list[dict[str, Any]]:
    """Private node-local lane rows; adjudication removes execution sequences."""
    global _SOURCE_BLOCK_SMOKE_CONTEXT_V1
    _SOURCE_BLOCK_SMOKE_CONTEXT_V1 = _SourceBlockSmokeContextV1(args, base,
        tuple(manifests), successor_wave_id, successor_horizon_ms)
    try:
        with ProcessPoolExecutor(max_workers=4, mp_context=multiprocessing.get_context("fork")) as pool:
            futures = [pool.submit(_run_source_block_smoke_lane_index_v1, index)
                for index in range(len(manifests))]
            return [future.result() for future in futures]
    finally:
        _SOURCE_BLOCK_SMOKE_CONTEXT_V1 = None


def adjudicate_source_block_smoke_v1(lanes: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if len(lanes) != 8:
        raise ValueError("D13 source-block smoke requires three raw/empty pairs and two probes")
    equivalence = []
    for index, baseline in enumerate(BASELINES):
        raw, empty = lanes[index], lanes[index + 3]
        endpoints_equal = raw[_PRIVATE_FIELDS[0]] == empty[_PRIVATE_FIELDS[0]]
        execution_equal = raw[_PRIVATE_FIELDS[1]] == empty[_PRIVATE_FIELDS[1]]
        if not endpoints_equal or not execution_equal:
            raise RuntimeError(f"{baseline} empty wrapper changed native endpoints or accepted execution")
        equivalence.append({"baseline_id": baseline, "native_endpoints_equal": True,
            "accepted_execution_sequence_equal": True,
            "accepted_operation_count": len(raw[_PRIVATE_FIELDS[1]])})
    donor, wait = lanes[6:]
    if donor["accepted_action_count_by_owner"].get("FRAGMENT_GCD::TERMINAL_GCD", 0) < 1:
        raise RuntimeError("confirmed-GO donor block did not execute its native replacement GCD")
    if (wait["block_native_wait_count"] < 1 or wait["block_native_gcd_count"] != 0
            or wait["first_block_rage"] is None or wait["first_block_rage"] >= 100):
        raise RuntimeError("explicit queue/wait block did not reserve its window or leaked a source GCD")
    for index in (0, 3, 6, 7):
        if lanes[index]["accepted_item_count_by_id"].get("23041", 0) < 1:
            raise RuntimeError("Cat full source or replacement block dropped its native equipped trinket")
    return {"status": "D13_SPENT_SEED_NATIVE_SOURCE_BLOCK_SMOKE_PASS",
        "simulator_seed": smoke.SPENT_SEED, "teammate_seed": smoke.SPENT_SEED + 100_000,
        "fresh_evaluation_evidence": False, "selection_or_promotion_allowed": False,
        "maximum_parallel_lanes": 4, "technical_valid_lane_count": 8,
        "technical_invalid_lane_count": 0, "zero_block_source_equivalence": equivalence,
        "confirmed_go_block_native_gcd_verified": True,
        "explicit_wait_window_reserves_gcd_verified": True,
        "cat_native_equipped_item_preserved": True,
        "lanes": [{key: deepcopy(value) for key, value in lane.items()
            if key not in _PRIVATE_FIELDS} for lane in lanes]}


def run_native_source_block_smoke_on_node_v1() -> dict[str, Any]:
    results = Path(remote.RUNTIME) / remote.RESULTS_RELATIVE
    authority_path = results / AUTHORITY_FILENAME
    authority = json.loads(authority_path.read_text(encoding="utf-8"))
    source_pool = json.loads((results / SOURCE_POOL_FILENAME).read_text(encoding="utf-8"))
    manifests = source_block_smoke_manifests_v1(authority, source_pool)
    args = smoke.smoke_args_v1(authority_path, authority)
    args.expected_lane_count = len(manifests)
    args.implementation_revision = authority["implementation_revision"]
    base = restore_native_route_case_authority_v1(authority["native_route_case"])
    lanes = run_source_block_smoke_lanes_v1(args, base, manifests,
        successor_wave_id=base.route_program.cells[1].wave_id,
        successor_horizon_ms=base.route_gates.gates[-1].successor_horizon_ms)
    return adjudicate_source_block_smoke_v1(lanes)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node-worker", action="store_true", required=True)
    parser.parse_args()
    print(json.dumps(run_native_source_block_smoke_on_node_v1(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
