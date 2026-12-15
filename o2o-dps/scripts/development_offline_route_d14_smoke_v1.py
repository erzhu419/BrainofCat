"""Node-local spent-seed proof of state-triggered, separated replacement blocks.

Native endpoint and accepted execution sequences stay on the node. This finite
five-lane probe is an implementation check, never search or promotion evidence.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager, nullcontext
from copy import deepcopy
from dataclasses import dataclass, replace
import json
import multiprocessing
from pathlib import Path
import sys
from time import perf_counter
from typing import Any, Mapping, Sequence
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.causal_guard_v1 import ObservableCausalGuardV1
from o2o_dps.offline_route_authority_runtime_v1 import restore_native_route_case_authority_v1
from o2o_dps.offline_route_baseline_program_v1 import (
    IMPORTED_BASELINE_WAVE_PROGRAM_SCHEMA_V1, ImportedBaselineWaveProgramSessionV1,
    imported_baseline_wave_program_from_dict_v1,
)
from o2o_dps.offline_route_campaign_profile_v1 import D14_GENERATION_PROFILES
from o2o_dps.offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, FragmentWaveProgramV1, feedback_fragment_from_dict_v1,
)
from o2o_dps.offline_wave_source_fragment_program_v1 import (
    SourceFragmentBlockEntryV1, SourceFragmentWaveProgramV1,
)
from o2o_dps.sim_bridge import ActionRef
from scripts import development_offline_route_d6_native_seed_v1 as native
from scripts import development_offline_route_d6_remote_v1 as remote
from scripts import development_offline_route_d12_items_smoke_v1 as items
from scripts import development_offline_route_d12_smoke_v1 as common
from scripts import development_offline_route_d13_smoke_v1 as previous

SPENT_SEED = 2026113001
AUTHORITY_FILENAME = D14_GENERATION_PROFILES[0].authority_filename
SOURCE_POOL_FILENAME = "d900-d12-confirmed-source-pool-v1.json"
_PRIVATE_FIELDS = previous._PRIVATE_FIELDS
_ACTION_KINDS = frozenset({"TERMINAL_GCD", "QUEUE_SET", "OPTIONAL_OFF_GCD_EXECUTED"})


def _manifest(program: Any) -> dict[str, Any]:
    return {"candidate_id": program.program_id, "role": "SEARCHED",
            "behavior_key": program.behavior_key(), "program": program.to_dict()}


def checkpoint_smoke_manifests_v1(authority: Mapping[str, Any],
        source_pool: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    candidates = authority["selection_contract"]["candidate_manifests"]
    raw = next(row for row in candidates
        if row["program"].get("schema") == IMPORTED_BASELINE_WAVE_PROGRAM_SCHEMA_V1
        and row["program"]["baseline_id"] == "CAT")
    source = imported_baseline_wave_program_from_dict_v1(raw["program"])
    donors = [feedback_fragment_from_dict_v1(wire) for wire in source_pool["fragments"]]

    def donor(spell_id: int) -> FeedbackFragmentV1:
        found = next((fragment for fragment in donors
            if len(fragment.gcd_rules) == 1
            and fragment.gcd_rules[0].action_ref == ActionRef(spell_id=spell_id)
            and any(ref.startswith("chronicle:") for ref in fragment.source_refs)), None)
        if found is None:
            raise ValueError(f"D14 checkpoint smoke requires a confirmed-GO donor for {spell_id}")
        return replace(found, off_gcd_once=(), queue_rules=(), accepted_gcd_limit=1,
                       max_elapsed_ms=5000, entry_guard=None, exit_guard=None)

    slam, sunder, bloodthirst, whirlwind = (donor(spell) for spell in (45961, 11597, 23894, 1680))
    empty = SourceFragmentWaveProgramV1("diagnostic-only-d14-empty-CAT", source)
    late = SourceFragmentWaveProgramV1("diagnostic-only-d14-after-source-gcd-Slam", source,
        fragments=(slam,), block_entries=(SourceFragmentBlockEntryV1(1,
            ObservableCausalGuardV1(action_ready=ActionRef(spell_id=45961))),))
    separated = SourceFragmentWaveProgramV1("diagnostic-only-d14-separated-Sunder-Slam", source,
        fragments=(sunder, slam), block_entries=(
            SourceFragmentBlockEntryV1(1, ObservableCausalGuardV1(action_ready=ActionRef(spell_id=11597))),
            SourceFragmentBlockEntryV1(3, ObservableCausalGuardV1(action_ready=ActionRef(spell_id=45961)))))
    # Entire combat controller comes from confirmed offline fragments. There is
    # no imported Cat resolver, source suffix, or domain fallback in this lane.
    tail = FeedbackFragmentV1("diagnostic-only-d14-offline-whole-tail",
        gcd_rules=(*bloodthirst.gcd_rules, *whirlwind.gcd_rules, *slam.gcd_rules),
        source_refs=tuple(dict.fromkeys(ref for fragment in (bloodthirst, whirlwind, slam)
                                       for ref in fragment.source_refs)))
    independent = FragmentWaveProgramV1("diagnostic-only-d14-independent-offline-whole",
        fragments=(slam,), tail=tail, source_refs=tuple(dict.fromkeys((*slam.source_refs, *tail.source_refs))))
    return tuple(deepcopy(row) for row in (raw, _manifest(empty), _manifest(late),
                                           _manifest(separated), _manifest(independent)))


def capture_checkpoint_diagnostic_v1(*, endpoint: Mapping[str, Any], outcome: Any,
        observations: Sequence[Any], wave_audits: Mapping[str, Any], successor_wave_id: str,
        successor_horizon_ms: int, raw_source_calls: Sequence[Mapping[str, Any]],
        **_unused: Any) -> dict[str, Any]:
    base = items.compact_items_diagnostic_v1(endpoint=endpoint, outcome=outcome,
        observations=observations, wave_audits=wave_audits, successor_wave_id=successor_wave_id,
        successor_horizon_ms=successor_horizon_ms, raw_source_calls=raw_source_calls)
    cutoff = endpoint["actual_gate_unlock_ms"]
    native_actions = Counter(previous._action_token(row) for row in outcome.receipts
        if row.get("kind") in _ACTION_KINDS and row.get("state_time_ms", -1) >= cutoff)
    audit = wave_audits.get(successor_wave_id, ())
    activations = [{name: deepcopy(row[name]) for name in (
        "fragment_index", "fragment_id", "state_time_ms", "accepted_gcd_count",
        "source_accepted_gcd_count", "after_accepted_gcd_count", "guard") if name in row}
        for row in audit if row.get("kind") == "SOURCE_FRAGMENT_BLOCK_ACTIVATED"]
    claimed, actions = Counter(), []
    for row in audit:
        if row.get("kind") not in {"SEARCHED_PROPOSAL_EXECUTION_CONFIRMED",
                                   "SEARCHED_PROPOSAL_ACTION_NOT_EXECUTED"}:
            continue
        for accepted in row.get("accepted_actions", ()):
            token = previous._action_token(accepted)
            claimed[token] += 1
            if claimed[token] > native_actions[token]:
                raise RuntimeError("checkpoint ownership claims an action absent from native receipts")
            if accepted["kind"] == "TERMINAL_GCD":
                actions.append({"state_time_ms": accepted["state_time_ms"],
                    "action": deepcopy(accepted["action"]),
                    "owner_kind": accepted.get("owner_kind", row.get("proposal_kind")),
                    "fragment_index": row.get("fragment_index")})
    result = {name: base[name] for name in ("accepted_item_count_by_id",
        "successor_accepted_gcd_count", "successor_accepted_queue_set_count",
        "successor_accepted_off_gcd_count", "successor_domain_fallback_calls",
        "successor_duration_ms", "successor_endpoint_within_horizon")}
    result.update(block_activations=activations, accepted_gcd_actions=actions,
        source_child_audit_count=sum(str(row.get("kind", "")).startswith("SOURCE_CHILD_") for row in audit))
    result[_PRIVATE_FIELDS[0]] = {key: deepcopy(value) for key, value in endpoint.items()
        if key not in {"candidate_id", "behavior_key", "successor_execution_phenotype"}}
    result[_PRIVATE_FIELDS[1]] = previous.accepted_execution_sequence_v1(outcome.receipts, observations)
    return result


@dataclass(frozen=True)
class _CheckpointSmokeContextV1:
    args: argparse.Namespace
    base: Any
    manifests: tuple[Mapping[str, Any], ...]
    successor_wave_id: str
    successor_horizon_ms: int


_CHECKPOINT_SMOKE_CONTEXT_V1: _CheckpointSmokeContextV1 | None = None


@contextmanager
def forbid_successor_source_resolver_v1(successor_wave_id: str):
    original = ImportedBaselineWaveProgramSessionV1.__init__

    def checked(session: Any, program: Any, *, runtime_binding: Any) -> None:
        if runtime_binding.runtime_wave_id == successor_wave_id:
            raise RuntimeError("independent offline whole controller invoked an imported source resolver")
        original(session, program, runtime_binding=runtime_binding)

    with patch.object(ImportedBaselineWaveProgramSessionV1, "__init__", checked):
        yield


def _run_checkpoint_smoke_lane_index_v1(index: int) -> dict[str, Any]:
    context = _CHECKPOINT_SMOKE_CONTEXT_V1
    if context is None:
        raise RuntimeError("fork checkpoint smoke context is not initialized")
    manifest, started = context.manifests[index], perf_counter()
    diagnostic: dict[str, Any] = {}
    raw_calls: list[dict[str, Any]] = []

    def capture(**kwargs: Any) -> None:
        if kwargs["endpoint"]["technical_valid"] is True:
            diagnostic.update(capture_checkpoint_diagnostic_v1(
                successor_wave_id=context.successor_wave_id,
                successor_horizon_ms=context.successor_horizon_ms,
                raw_source_calls=raw_calls, **kwargs))

    candidate_id = manifest["candidate_id"]
    common._smoke_progress_v1("D14_CHECKPOINT_SMOKE_LANE_STARTED", candidate_id)
    try:
        with items.observe_raw_source_items_v1(raw_calls), (
                forbid_successor_source_resolver_v1(context.successor_wave_id) if index == 4 else nullcontext()):
            row = native._run_lane_v1(args=context.args, base_compiled=context.base,
                manifest=manifest, diagnostic_callback=capture)
        if row["technical_valid"] is not True:
            raise RuntimeError(f"native checkpoint smoke invalid: {row.get('technical_invalid_reason')}: "
                               f"{row.get('replay_invalid_reason')}")
        if (diagnostic["successor_accepted_gcd_count"] < 1
                or diagnostic["successor_domain_fallback_calls"] != 0
                or diagnostic["successor_endpoint_within_horizon"] is not True):
            raise RuntimeError("checkpoint smoke requires accepted native GCDs, zero fallback and bounded horizon")
        result = {**common.compact_endpoint_v1(row), **diagnostic,
                  "wall_seconds": round(perf_counter() - started, 3)}
        common._smoke_progress_v1("D14_CHECKPOINT_SMOKE_LANE_COMPLETE", candidate_id,
                                  wall_seconds=result["wall_seconds"])
        return result
    except Exception as error:
        common._smoke_progress_v1("D14_CHECKPOINT_SMOKE_LANE_FAILED", candidate_id, error=str(error)[-400:])
        raise RuntimeError(f"native checkpoint smoke candidate {candidate_id} failed: {error}") from error


def run_checkpoint_smoke_lanes_v1(args: argparse.Namespace, base: Any,
        manifests: Sequence[Mapping[str, Any]], *, successor_wave_id: str,
        successor_horizon_ms: int) -> list[dict[str, Any]]:
    global _CHECKPOINT_SMOKE_CONTEXT_V1
    _CHECKPOINT_SMOKE_CONTEXT_V1 = _CheckpointSmokeContextV1(args, base,
        tuple(manifests), successor_wave_id, successor_horizon_ms)
    try:
        with ProcessPoolExecutor(max_workers=4, mp_context=multiprocessing.get_context("fork")) as pool:
            futures = [pool.submit(_run_checkpoint_smoke_lane_index_v1, index)
                       for index in range(len(manifests))]
            return [future.result() for future in futures]
    finally:
        _CHECKPOINT_SMOKE_CONTEXT_V1 = None


def adjudicate_checkpoint_smoke_v1(lanes: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    if len(lanes) != 5:
        raise ValueError("D14 checkpoint smoke requires Cat/empty plus three changed probes")
    raw, empty, late, separated, independent = lanes
    if any(raw[field] != empty[field] for field in _PRIVATE_FIELDS):
        raise RuntimeError("Cat empty checkpoint wrapper changed native endpoints or accepted execution")
    late_activations = late["block_activations"]
    late_actions = [row for row in late["accepted_gcd_actions"] if row["owner_kind"] == "FRAGMENT_GCD"]
    if (len(late_activations) != 1 or late_activations[0]["accepted_gcd_count"] < 1
            or late_activations[0]["source_accepted_gcd_count"] < 1
            or not any(row["action"] == {"spell_id": 45961} for row in late_actions)
            or not any(row["owner_kind"] == "SOURCE_GCD"
                       and row["state_time_ms"] <= late_activations[0]["state_time_ms"]
                       for row in late["accepted_gcd_actions"])):
        raise RuntimeError("late Slam block needs real source acceptance before activation and native Slam acceptance")
    activations = separated["block_activations"]
    fragment_actions = [row for row in separated["accepted_gcd_actions"]
                        if row["owner_kind"] == "FRAGMENT_GCD"]
    first = next((row for row in fragment_actions
                  if row["fragment_index"] == 0 and row["action"] == {"spell_id": 11597}), None)
    second = next((row for row in fragment_actions
                   if row["fragment_index"] == 1 and row["action"] == {"spell_id": 45961}), None)
    source_between = first is not None and second is not None and any(
        row["owner_kind"] == "SOURCE_GCD"
        and first["state_time_ms"] < row["state_time_ms"] < second["state_time_ms"]
        for row in separated["accepted_gcd_actions"])
    if (len(activations) != 2 or [row["fragment_index"] for row in activations] != [0, 1]
            or activations[0]["accepted_gcd_count"] < 1
            or activations[1]["accepted_gcd_count"] < 3
            or activations[1]["source_accepted_gcd_count"] <= activations[0]["source_accepted_gcd_count"]
            or not source_between):
        raise RuntimeError("two separated blocks need both native actions with accepted source GCD between them")
    if (independent["source_child_audit_count"] != 0 or independent["block_activations"]
            or not any(row["owner_kind"] == "SEARCHED_PROGRAM_STEP"
                       and row["action"] == {"spell_id": 45961}
                       for row in independent["accepted_gcd_actions"])):
        raise RuntimeError("independent offline whole controller must execute its own fragment without source resolver")
    if any(lane["accepted_item_count_by_id"].get("23041", 0) < 1
           for lane in (raw, empty, late, separated)):
        raise RuntimeError("state-triggered Cat replacement dropped its native equipped trinket")
    return {"status": "D14_SPENT_SEED_NATIVE_CHECKPOINT_SMOKE_PASS",
        "simulator_seed": SPENT_SEED, "teammate_seed": SPENT_SEED + 100_000,
        "fresh_evaluation_evidence": False, "selection_or_promotion_allowed": False,
        "maximum_parallel_lanes": 4, "technical_valid_lane_count": 5,
        "technical_invalid_lane_count": 0,
        "cat_empty_native_endpoints_equal": True, "cat_empty_accepted_execution_sequence_equal": True,
        "midwave_activation_verified": True,
        "multiple_blocks_verified": True,
        "independent_log_program_verified": True,
        "cat_native_equipped_item_preserved": True,
        "lanes": [{key: deepcopy(value) for key, value in lane.items()
                   if key not in _PRIVATE_FIELDS} for lane in lanes]}


def run_native_checkpoint_smoke_on_node_v1(authority_path: Path | None = None,
        source_pool_path: Path | None = None) -> dict[str, Any]:
    results = Path(remote.RUNTIME) / remote.RESULTS_RELATIVE
    authority_path = authority_path or results / AUTHORITY_FILENAME
    source_pool_path = source_pool_path or results / SOURCE_POOL_FILENAME
    authority = json.loads(authority_path.read_text(encoding="utf-8"))
    source_pool = json.loads(source_pool_path.read_text(encoding="utf-8"))
    manifests = checkpoint_smoke_manifests_v1(authority, source_pool)
    args = common.smoke_args_v1(authority_path, authority)
    args.simulator_seed, args.teammate_seed = SPENT_SEED, SPENT_SEED + 100_000
    args.expected_lane_count = len(manifests)
    args.implementation_revision = authority["implementation_revision"]
    base = restore_native_route_case_authority_v1(authority["native_route_case"])
    lanes = run_checkpoint_smoke_lanes_v1(args, base, manifests,
        successor_wave_id=base.route_program.cells[1].wave_id,
        successor_horizon_ms=base.route_gates.gates[-1].successor_horizon_ms)
    return adjudicate_checkpoint_smoke_v1(lanes)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node-worker", action="store_true", required=True)
    parser.add_argument("--campaign-authority", type=Path)
    parser.add_argument("--source-pool", type=Path)
    args = parser.parse_args()
    print(json.dumps(run_native_checkpoint_smoke_on_node_v1(
        args.campaign_authority, args.source_pool), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
