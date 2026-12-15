"""One frozen D15 scene/seed shard; candidates run serially on a CPU node.

The teammate store is opened once. Each controller receives a fresh native
environment with the same frozen build, targets and declared initial state.
Only compact endpoints return to the scheduler; the first failed controller
may leave a private diagnostic beside the server artifacts.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import nullcontext
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
import json
import multiprocessing
from multiprocessing.util import Finalize
from pathlib import Path
import sys
from time import perf_counter
from types import SimpleNamespace
from typing import Any, Mapping
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.causal_action_program_v1 import (
    CausalActionProgramV1, ImportedReactiveProgramBindingV1,
    ImportedReactiveSelectorV1, ProgramOriginV1,
)
from o2o_dps.chronicle_external_teammate_response_model_v1 import ABLATION_D, DynamicTeamRuntimeV1
from o2o_dps import offline_route_d15_selection_v1 as selection
from o2o_dps.offline_route_baseline_program_v1 import (
    ImportedBaselineWaveProgramV1, ImportedBaselineWaveProgramSessionV1,
)
from o2o_dps.offline_route_execution_phenotype_v1 import (
    build_successor_execution_phenotype_v1,
    unavailable_successor_execution_phenotype_v1,
)
from o2o_dps.offline_route_program_v1 import route_wave_program_from_dict_v1
from o2o_dps.offline_wave_feedback_fragments_v1 import FragmentWaveProgramV1
from o2o_dps.offline_wave_feedback_fragment_runtime_v1 import build_fragment_wave_program_runtime_v1
from o2o_dps.offline_wave_policy_v1 import OfflineWaveRuntimeBindingV1
from o2o_dps.offline_wave_source_fragment_program_v1 import (
    SourceFragmentWaveProgramV1, build_source_fragment_wave_program_runtime_v1,
)
from o2o_dps.responsive_action_program_replay_v1 import NativeDynamicV4ResponsiveActionProgramReplayV1
from o2o_dps.responsive_incantagos_driven_bridge_v1 import IncantagosDevelopmentDrivenBridgeV1
from o2o_dps.responsive_team_hpc_result_loader_v1 import CurrentSourceDeclarationV1
from o2o_dps.responsive_team_runtime_store_v1 import open_responsive_team_runtime_store_v1
from o2o_dps.sim_bridge import ActionRef
from o2o_dps.sim_bridge_dynamic_v4 import dynamic_target_semantics_config_from_wire_v4
from o2o_dps.sim_bridge_dynamic_v5 import (
    CooldownCheckpointV1, PlayerStateCheckpointV1, SimulatorBridgeDynamicV5,
)
from o2o_dps.upper_kara_imported_incumbent_program_v1 import OBSERVATION_CONTRACT_ID_V1
from o2o_dps.upper_kara_incantagos_v4_cat_binding_v1 import build_incantagos_v4_prefix_projector_v1
from o2o_dps.upper_kara_resolved_dynamic_v4_adapter_v1 import ResolvedDynamicTargetIndexV1
from o2o_dps.upper_kara_responsive_incantagos_case_v1 import CompiledResponsiveIncantagosCaseV1
from o2o_dps.wave_action_sequence_search_v1 import ReplayStatusV1, ScheduleReplayOutcomeV1

SCHEMA = "development_offline_route_d15_native_seed/v1"
_ACTION_KINDS = frozenset(("TERMINAL_GCD", "QUEUE_SET", "OPTIONAL_OFF_GCD_EXECUTED"))


@dataclass(frozen=True)
class RestoredD15NativeSceneV1:
    case: CompiledResponsiveIncantagosCaseV1
    fixed_registry_view: Any
    player_checkpoint: PlayerStateCheckpointV1 | None
    summary: Mapping[str, Any]


def restore_frozen_d15_native_scene_v1(frozen: Mapping[str, Any]) -> RestoredD15NativeSceneV1:
    """Restore the published standalone case without rereading Stage5 data."""
    if frozen["schema"] != "development_offline_route_d15_scenarios/v1/standalone_case":
        raise ValueError("D15 native seed needs the frozen standalone scene schema")
    config = dynamic_target_semantics_config_from_wire_v4(frozen["dynamic_config"])
    guids = tuple(frozen["native_target_guids"])
    registry = tuple(ResolvedDynamicTargetIndexV1(**row) for row in frozen["occurrence_index_registry"])
    if tuple(row.target_guid for row in registry) != guids or tuple(row.target_index for row in registry) != tuple(range(len(guids))):
        raise ValueError("D15 frozen native target indexes differ from the fixed occurrence registry")
    intro = dict(frozen["target_introduced_at_ms_by_guid"])
    actors = tuple(deepcopy(row) for row in frozen["actors"])
    initial_health = {row.target_index: row.current_health for row in config.target_health}
    runtime = DynamicTeamRuntimeV1(actors=actors,
        target_health_by_guid={guid: initial_health[index] for index, guid in enumerate(guids)},
        target_introduced_at_ms_by_guid=intro, authoritative_target_introduction=True)
    case = CompiledResponsiveIncantagosCaseV1(request=deepcopy(frozen["request"]),
        dynamic_config=config, runtime=runtime, native_target_guids=guids,
        target_introduced_at_ms_by_guid=intro, actors=actors,
        candidate_player_guid=frozen["candidate_player_guid"],
        teammate_player_guids=tuple(frozen["teammate_player_guids"]),
        team_only_sidecar=(), receipt=deepcopy(frozen["responsive_case_receipt"]))
    summary = deepcopy(frozen["summary"])
    checkpoint = None
    start = summary.get("player_start_state")
    if start is not None:
        wire = start["player_state"]
        checkpoint = PlayerStateCheckpointV1(
            rage_current=wire["rage_current"], stance=wire["stance"],
            gcd_remaining_ms=wire["gcd_remaining_ms"],
            cooldowns=tuple(CooldownCheckpointV1(row["action"]["spell_id"], row["remaining_ms"],
                row["action"].get("tag", 0)) for row in wire["cooldowns"]),
            mh_swing_remaining_ms=wire["mh_swing_remaining_ms"],
            oh_swing_remaining_ms=wire["oh_swing_remaining_ms"],
            queued_next_swing=wire["queued_next_swing"],
            self_auras_and_procs=tuple(wire["self_auras_and_procs"]),
            candidate_owned_debuffs=tuple(wire["candidate_owned_debuffs"]))
        actual_rage = case.request["raid"]["parties"][0]["players"][0]["warrior"]["options"].get("startingRage", 0)
        if actual_rage != checkpoint.rage_current:
            raise ValueError("D15 frozen request rage differs from its declared checkpoint")
    return RestoredD15NativeSceneV1(case, SimpleNamespace(occurrence_index_registry=registry), checkpoint, summary)


def build_d15_native_candidate_runtime_v1(manifest: Mapping[str, Any], binding: OfflineWaveRuntimeBindingV1):
    source = route_wave_program_from_dict_v1(manifest["program"])
    if isinstance(source, FragmentWaveProgramV1):
        causal, resolver = build_fragment_wave_program_runtime_v1(source, binding)
        return causal, resolver, True, "INDEPENDENT_FRAGMENT"
    if isinstance(source, SourceFragmentWaveProgramV1):
        causal, resolver = build_source_fragment_wave_program_runtime_v1(source, binding)
        return causal, resolver, False, "SOURCE_FRAGMENT"
    if not isinstance(source, ImportedBaselineWaveProgramV1):
        raise ValueError("D15 native seed supports imported, fragment and source-fragment programs")
    binding_id = f"d15-native-source::{binding.runtime_wave_id}::{manifest['candidate_id']}"
    resolver = ImportedReactiveProgramBindingV1(binding_id, source.program_id,
        OBSERVATION_CONTRACT_ID_V1,
        lambda: ImportedBaselineWaveProgramSessionV1(source, runtime_binding=binding))
    causal = CausalActionProgramV1(program_id=binding_id,
        selector=ImportedReactiveSelectorV1(binding_id, source.program_id, OBSERVATION_CONTRACT_ID_V1),
        origin=ProgramOriginV1.IMPORTED_REACTIVE_INCUMBENT)
    return causal, resolver, False, source.baseline_id


def _token(raw: Mapping[str, Any]) -> str:
    action = ActionRef.from_wire(raw)
    kind, value = next((kind, getattr(action, field)) for kind, field in (
        ("spell", "spell_id"), ("item", "item_id"), ("other", "other_id")) if getattr(action, field))
    return f"{kind}:{value}:tag:{action.tag}"


def compact_d15_native_hits_v1(receipts: Any) -> dict[str, Any]:
    """Reduce real applied candidate hits, including white swings and misses."""
    damage, count, outcomes, landed, head = 0.0, 0, Counter(), Counter(), []
    for receipt in receipts:
        row = asdict(receipt) if not isinstance(receipt, Mapping) else receipt
        damage += row["applied_damage"]
        count += 1
        outcomes[row["outcome"]] += 1
        if row["applied_damage"] > 0:
            landed[_token(row["action"])] += 1
        if len(head) < 12:
            head.append({key: deepcopy(row[key]) for key in (
                "time_ms", "target_index", "action", "outcome", "status", "applied_damage")})
    return {"focal_effective_damage": damage, "actual_damage_event_count": count,
        "actual_damage_outcome_counts": dict(outcomes), "landed_hit_counts_by_action": dict(landed),
        "first_damage_events": head}


def compact_d15_native_execution_v1(outcome: ScheduleReplayOutcomeV1, hits: Mapping[str, Any],
        restored: RestoredD15NativeSceneV1, *, controller: str, session: Any,
        native_start: Mapping[str, Any]) -> dict[str, Any]:
    accepted = [row for row in outcome.receipts if row.get("kind") in _ACTION_KINDS]
    targets = {row["decision_index"]: row["simulator_target_index"] for row in outcome.receipts
               if row.get("kind") == "SET_TARGET"}
    return {"controller": controller, "accepted_action_count": len(accepted),
        "accepted_lane_counts": dict(Counter(row["kind"] for row in accepted)),
        "accepted_action_counts": dict(Counter(_token(row["action"]) for row in accepted)),
        "first_accepted_actions": [{"kind": row["kind"], "time_ms": row["state_time_ms"],
            "action": deepcopy(row["action"]), "native_target_index": targets.get(row["decision_index"])}
            for row in accepted[:24]],
        **deepcopy(dict(hits)),
        "target_registry": [row.to_dict() for row in restored.fixed_registry_view.occurrence_index_registry],
        "native_terminal_target_states": [{key: row.get(key) for key in (
            "target_index", "current_health", "dead", "death_time_ms")}
            for row in outcome.state.get("dynamic_target_semantics", {}).get("targets", ())],
        "domain_fallback_calls": getattr(session, "domain_fallback_calls", None),
        "guard_transition_counts": dict(Counter(row["kind"] for row in getattr(session, "audit_events", ())
            if row.get("kind") in ("FRAGMENT_ENTRY_SKIPPED", "FRAGMENT_EXIT_GUARD_SATISFIED"))),
        "native_pre_event_load": deepcopy(dict(native_start))}


def _run_candidate_v1(*, restored: RestoredD15NativeSceneV1, manifest: Mapping[str, Any],
        loaded: Any, runtime_inputs: Mapping[str, Any], simulator_seed: int, teammate_seed: int):
    case = replace(restored.case, runtime=deepcopy(restored.case.runtime))
    runtime_binding = OfflineWaveRuntimeBindingV1(restored.summary["wave_id"], case.native_target_guids,
                                                 tuple(range(len(case.native_target_guids))))
    program, binding, independent, controller = build_d15_native_candidate_runtime_v1(manifest, runtime_binding)
    sessions, hits, native_start = [], {}, {}
    original_factory = binding.resolver_factory

    def tracked_factory():
        session = original_factory()
        sessions.append(session)
        return session

    binding = replace(binding, resolver_factory=tracked_factory)

    class CandidateBridge(SimulatorBridgeDynamicV5):
        def load_dynamic_v5(self, request, seed, config, player_state):
            result = super().load_dynamic_v5(request, seed, config, player_state)
            state = result.state
            native_start.update({"time_ms": state["time_ms"], "rage_current": state["power"]["current"],
                **{key: state[key] for key in ("gcd_remaining_ms", "mh_swing_remaining_ms", "oh_swing_remaining_ms")},
                "requested_checkpoint": player_state.to_wire(),
                "cooldowns": [{"action": asdict(row.action), "ready_in_ms": row.ready_in_ms}
                    for row in self.actions() if row.action.spell_id in {cd.spell_id for cd in player_state.cooldowns}]})
            return result

        def __exit__(self, exc_type, exc, traceback):
            try:
                hits.update(compact_d15_native_hits_v1(self.dynamic_candidate_damage_receipts(cursor=0).receipts))
            except Exception as error:
                hits["capture_error"] = f"{type(error).__name__}: {error}"
            return super().__exit__(exc_type, exc, traceback)

    def bridge_factory():
        return IncantagosDevelopmentDrivenBridgeV1(
            bridge=CandidateBridge(runtime_inputs["bridge"], cwd=runtime_inputs["simulator_root"],
                environment={"GOMAXPROCS": "1"}), case=case, loaded_model=loaded,
            teammate_seed=teammate_seed, player_state=restored.player_checkpoint)

    replay = NativeDynamicV4ResponsiveActionProgramReplayV1(bridge_factory=bridge_factory,
        case_factory=lambda _seed: case,
        observation_projector_factory=lambda current: build_incantagos_v4_prefix_projector_v1(
            restored.fixed_registry_view, current, authoritative_attackability=True),
        imported_bindings=(binding,))
    with (patch.object(ImportedBaselineWaveProgramSessionV1, "__init__",
            side_effect=RuntimeError("independent D15 fragment invoked imported Cat/Contra resolver"))
          if independent else nullcontext()):
        outcome = replay.replay(simulator_seed, program, max_decisions=runtime_inputs["max_decisions"])
    if len(sessions) != 1:
        hits["capture_error"] = f"D15 replay opened {len(sessions)} controller sessions, expected one"
    session = sessions[0] if sessions else None
    return outcome, hits, session, controller, native_start


def _open_model_v1(inputs: Mapping[str, Any], restored: RestoredD15NativeSceneV1):
    membership = restored.case.receipt["source"]["source_membership_evidence"]
    return open_responsive_team_runtime_store_v1(inputs["runtime_store"],
        expected_result_content_sha256=inputs["result_sha256"],
        expected_model_content_sha256=inputs["model_sha256"], variant_id=ABLATION_D,
        current_source=CurrentSourceDeclarationV1(stage5_content_sha256=inputs["stage5_content_sha256"],
            component_id=inputs["component_id"], declared_held_out=membership.get("model_training_held_out", False)))


@dataclass
class _SeedWorkerContextV1:
    restored: RestoredD15NativeSceneV1
    inputs: Mapping[str, Any]
    scene: Mapping[str, Any]
    loaded: Any
    simulator_seed: int
    teammate_seed: int
    cohort: str
    diagnostic_claim: Any = None
    diagnostic_written: bool = False


_WORKER_CONTEXT: _SeedWorkerContextV1 | None = None


def _initialize_seed_lane_worker_v1(scene, inputs, simulator_seed, teammate_seed, cohort, diagnostic_claim):
    global _WORKER_CONTEXT
    restored = restore_frozen_d15_native_scene_v1(scene["frozen_case_v1"])
    loaded = _open_model_v1(inputs, restored)
    _WORKER_CONTEXT = _SeedWorkerContextV1(restored, inputs, scene, loaded,
        simulator_seed, teammate_seed, cohort, diagnostic_claim)
    # A child owns its SQLite/model connection until this one pool exits.
    Finalize(loaded.model, loaded.model.close, exitpriority=10)


def _evaluate_candidate_v1(context: _SeedWorkerContextV1, manifest: Mapping[str, Any]):
    restored, inputs = context.restored, context.inputs
    lane_started = perf_counter()
    try:
        outcome, hits, session, controller, native_start = _run_candidate_v1(restored=restored,
            manifest=manifest, loaded=context.loaded, runtime_inputs=inputs,
            simulator_seed=context.simulator_seed, teammate_seed=context.teammate_seed)
    except Exception as error:
        outcome = ScheduleReplayOutcomeV1(context.simulator_seed, ReplayStatusV1.INVALID, {},
            invalid_reason=f"{type(error).__name__}: {error}")
        hits, session, controller, native_start = {}, None, "UNRESOLVED", {}
    reason = outcome.invalid_reason
    metrics, residual, phenotype = None, None, None
    try:
        if outcome.status is not ReplayStatusV1.COMPLETE:
            raise ValueError(reason or f"native replay status {outcome.status.value}")
        if "capture_error" in hits or "focal_effective_damage" not in hits:
            raise ValueError(hits.get("capture_error", "native applied hit receipts were not captured"))
        indexes = tuple(range(len(restored.case.native_target_guids)))
        metrics = selection.d15_native_wave_metrics_v1(outcome.state, target_indexes=indexes,
            unlock_at_ms=0, focal_effective_damage=hits["focal_effective_damage"])
        required = {row["target_index"]: row for row in outcome.state["dynamic_target_semantics"]["targets"]}
        residual = sum(required[i]["current_health"] for i in indexes) / sum(
            row.current_health for row in restored.case.dynamic_config.target_health)
        phenotype = build_successor_execution_phenotype_v1(outcome,
            getattr(session, "audit_events", ()), successor_unlock_ms=0)
        reason = None
    except Exception as error:
        reason = f"{type(error).__name__}: {error}"
        phenotype = unavailable_successor_execution_phenotype_v1(reason)
    compact = compact_d15_native_execution_v1(outcome, hits, restored, controller=controller,
        session=session, native_start=native_start)
    row = selection.build_d15_single_wave_endpoint_row_v1(contract=context.scene["contract"], manifest=manifest,
        cohort=context.cohort, simulator_seed=context.simulator_seed, teammate_seed=context.teammate_seed,
        technical_valid=reason is None, replay_status=outcome.status.value,
        metrics=metrics, successor_residual_required_health_fraction=residual,
        successor_execution_phenotype=phenotype, invalid_reason=reason,
        native_execution_summary=compact)
    row["wall_seconds"] = round(perf_counter() - lane_started, 3)
    diagnostic_dir = inputs.get("failed_diagnostics_directory")
    write_diagnostic = False
    if reason is not None and diagnostic_dir:
        if context.diagnostic_claim is not None:
            with context.diagnostic_claim.get_lock():
                if not context.diagnostic_claim.value:
                    context.diagnostic_claim.value = True
                    write_diagnostic = True
        elif not context.diagnostic_written:
            context.diagnostic_written = write_diagnostic = True
    if write_diagnostic:
        path = Path(diagnostic_dir) / f"{context.scene['scene_id']}-seed-{context.simulator_seed}-first-failure.native.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"candidate_id": manifest["candidate_id"], "reason": reason,
            "state": outcome.state, "receipts": outcome.receipts,
            "controller_audit": getattr(session, "audit_events", ()),
            "native_execution_summary": compact}, allow_nan=False, separators=(",", ":")), encoding="utf-8")
        row["private_node_diagnostic_path"] = str(path)
    return row


def _run_seed_lane_index_v1(index: int):
    if _WORKER_CONTEXT is None:
        raise RuntimeError("D15 seed lane worker not initialized")
    return index, _evaluate_candidate_v1(_WORKER_CONTEXT, _WORKER_CONTEXT.scene["panel"]["manifests"][index])


def _progress_v1(current: int, total: int, started: float):
    print("SCHEDULEURM_PROGRESS " + json.dumps({"current": current, "total": total,
        "unit": "lane", "elapsed_seconds": round(perf_counter() - started, 3)}), flush=True)


def run_d15_native_scene_seed_v1(*, campaign_path, scene_id: str, simulator_seed: int,
        teammate_seed: int, output_path=None, cohort: str = selection.SELECTION,
        lane_workers: int = 1) -> dict[str, Any]:
    started = perf_counter()
    campaign = json.loads(Path(campaign_path).read_text(encoding="utf-8"))
    scene = next(row for row in campaign["scenes"] if row["scene_id"] == scene_id)
    inputs, manifests = campaign["runtime_inputs"], scene["panel"]["manifests"]
    if type(lane_workers) is not int or not 1 <= lane_workers <= 4:
        raise ValueError("D15 seed shard supports one to four lane workers")
    rows = [None] * len(manifests)
    completed, last_progress = 0, started
    _progress_v1(0, len(manifests), started)
    if lane_workers == 1:
        restored = restore_frozen_d15_native_scene_v1(scene["frozen_case_v1"])
        loaded = _open_model_v1(inputs, restored)
        context = _SeedWorkerContextV1(restored, inputs, scene, loaded, simulator_seed, teammate_seed, cohort)
        try:
            for index, manifest in enumerate(manifests):
                rows[index] = _evaluate_candidate_v1(context, manifest)
                completed += 1
                if perf_counter() - last_progress >= 30 or completed == len(manifests):
                    _progress_v1(completed, len(manifests), started)
                    last_progress = perf_counter()
        finally:
            loaded.model.close()
    else:
        # Native execution is node-only. One pool per shard; no candidate pool
        # nesting, and no SQLite connection is opened before the fork.
        process_context = multiprocessing.get_context("fork")
        diagnostic_claim = process_context.Value("b", False)
        with ProcessPoolExecutor(max_workers=lane_workers, mp_context=process_context,
                initializer=_initialize_seed_lane_worker_v1,
                initargs=(scene, inputs, simulator_seed, teammate_seed, cohort, diagnostic_claim)) as pool:
            pending = [pool.submit(_run_seed_lane_index_v1, index) for index in range(len(manifests))]
            for future in as_completed(pending):
                index, row = future.result()
                rows[index] = row
                completed += 1
                if perf_counter() - last_progress >= 30 or completed == len(manifests):
                    _progress_v1(completed, len(manifests), started)
                    last_progress = perf_counter()
    result = {"schema": SCHEMA, "campaign_id": campaign["campaign_id"], "scene_id": scene_id,
        "simulator_seed": simulator_seed, "teammate_seed": teammate_seed, "cohort": cohort,
        "elapsed_s": round(perf_counter() - started, 3), "rows": rows,
        "lane_workers": lane_workers,
        "candidate_count": len(rows), "technically_valid_candidate_count": sum(row["technical_valid"] for row in rows)}
    if output_path is not None:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, allow_nan=False, separators=(",", ":")), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", required=True)
    parser.add_argument("--scene-id", required=True)
    parser.add_argument("--simulator-seed", required=True, type=int)
    parser.add_argument("--teammate-seed", required=True, type=int)
    parser.add_argument("--cohort", choices=(selection.SELECTION, selection.HELDOUT), default=selection.SELECTION)
    parser.add_argument("--lane-workers", type=int, default=1)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    result = run_d15_native_scene_seed_v1(campaign_path=args.campaign, scene_id=args.scene_id,
        simulator_seed=args.simulator_seed, teammate_seed=args.teammate_seed,
        cohort=args.cohort, output_path=args.output, lane_workers=args.lane_workers)
    print(f"DONE scene={result['scene_id']} seed={args.simulator_seed} rows={result['candidate_count']} valid={result['technically_valid_candidate_count']}", flush=True)


if __name__ == "__main__":
    main()
