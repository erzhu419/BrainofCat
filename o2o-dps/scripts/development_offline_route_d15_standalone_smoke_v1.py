"""Four real waves x two declared buff contexts, on one spent smoke seed.

Run only beside server-side Stage5/model artifacts. Four fork workers execute
Cat and donor-only inferred controllers on each independently frozen registry.
Full native observations, receipts and hit streams remain on the node. Compact
receipts establish implementation behavior, not performance or promotion.
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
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

from o2o_dps.causal_action_program_v1 import (
    CausalActionProgramV1, ImportedReactiveProgramBindingV1, ImportedReactiveSelectorV1, ProgramOriginV1,
)
from o2o_dps.chronicle_external_teammate_response_model_v1 import ABLATION_D
from o2o_dps.deployed_contra_runtime_binding_v1 import load_deployed_contra_runtime_binding_v1
from o2o_dps.offline_route_baseline_program_v1 import (
    CAT, ImportedBaselineWaveProgramSessionV1, freeze_native_inventory_baseline_programs_from_named_route_v1,
)
from o2o_dps.offline_route_d15_selection_v1 import d15_native_wave_metrics_v1
from o2o_dps.offline_wave_feedback_fragments_v1 import fragment_wave_program_from_dict_v1
from o2o_dps.offline_wave_feedback_fragment_runtime_v1 import build_fragment_wave_program_runtime_v1
from o2o_dps.offline_wave_policy_v1 import OfflineWaveRuntimeBindingV1
from o2o_dps.responsive_action_program_replay_v1 import NativeDynamicV4ResponsiveActionProgramReplayV1
from o2o_dps.responsive_incantagos_driven_bridge_v1 import IncantagosDevelopmentDrivenBridgeV1
from o2o_dps.responsive_team_hpc_result_loader_v1 import CurrentSourceDeclarationV1
from o2o_dps.responsive_team_runtime_store_v1 import open_responsive_team_runtime_store_v1
from o2o_dps.sim_bridge import ActionRef
from o2o_dps.sim_bridge_dynamic_v5 import SimulatorBridgeDynamicV5, PlayerStateCheckpointV1
from o2o_dps.upper_kara_imported_incumbent_program_v1 import OBSERVATION_CONTRACT_ID_V1
from o2o_dps.upper_kara_incantagos_v4_cat_binding_v1 import build_incantagos_v4_prefix_projector_v1
from scripts import development_offline_route_d6_remote_v1 as remote
from scripts import development_offline_route_d12_smoke_v1 as common
from scripts.development_offline_route_d15_scenarios_v1 import (
    BUFF_HYPOTHESES, NORMAL_SHOUT, D15WaveScenarioV1, build_d15_wave_scenarios_v1,
)

PREPARATION_FILENAME = "d15-contextual-search-preparation-v1.json"
SPENT_SEED = 2026113001
SHOUT = ActionRef(spell_id=25289)
_ACTION_KINDS = frozenset(("TERMINAL_GCD", "QUEUE_SET", "OPTIONAL_OFF_GCD_EXECUTED"))


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _action_token(raw: Mapping[str, Any]) -> str:
    action = ActionRef.from_wire(raw)
    kind, value = next((kind, getattr(action, field)) for kind, field in (
        ("spell", "spell_id"), ("item", "item_id"), ("other", "other_id")) if getattr(action, field))
    return f"{kind}:{value}:tag:{action.tag}"


def select_standalone_guides_v1(source_pool: Mapping[str, Any], *, limit: int = 2) -> tuple[Mapping[str, Any], ...]:
    """Pick pool-order donor guides that can act before execute, not by score."""
    selected = []
    for manifest in source_pool["parent_manifests"]:
        program = fragment_wave_program_from_dict_v1(manifest["program"])
        if not any(rule.action_ref.spell_id != 20662 for rule in program.tail.gcd_rules):
            continue
        if "source_guide" not in manifest:
            raise ValueError("D15 standalone smoke requires contextual donor provenance")
        selected.append(deepcopy(manifest))
        if len(selected) == limit:
            break
    if not selected:
        raise ValueError("D15 standalone smoke needs an inferred donor with a pre-execute action")
    return tuple(selected)


@dataclass(frozen=True)
class _LaneV1:
    scenario_index: int
    candidate_id: str
    imported_program: Any = None
    guide_manifest: Mapping[str, Any] | None = None
    frozen_baseline_panel: Mapping[str, Any] | None = None
    player_checkpoint: PlayerStateCheckpointV1 | None = None


@dataclass(frozen=True)
class _ContextV1:
    args: argparse.Namespace
    scenarios: tuple[D15WaveScenarioV1, ...]
    lanes: tuple[_LaneV1, ...]
    evidence_dir: Path


_CONTEXT: _ContextV1 | None = None


def build_standalone_lanes_v1(scenarios: Sequence[D15WaveScenarioV1], *,
        pools_by_wave_id: Mapping[str, Mapping[str, Any]], metadata: Mapping[str, Any],
        exact_build: Mapping[str, Any], metadata_artifact_identity: str,
        deployed_runtime_binding: Mapping[str, Any],
        baseline_names: Sequence[str] = (CAT,)) -> tuple[_LaneV1, ...]:
    lanes = []
    for index, scenario in enumerate(scenarios):
        options = scenario.case.request["raid"]["parties"][0]["players"][0]["warrior"]["options"]
        checkpoint = getattr(scenario, "player_checkpoint", None)
        if checkpoint is None and options.get("startingRage", 0) != 100:
            raise ValueError("D15 standalone smoke requires declared controlled 100 starting rage")
        if checkpoint is not None and options.get("startingRage", 0) != checkpoint.rage_current:
            raise ValueError("D15 declared starting rage differs from its explicit checkpoint")
        sources = freeze_native_inventory_baseline_programs_from_named_route_v1(
            scenario.frozen_case_v1(), metadata=metadata, exact_build=exact_build,
            source_metadata_artifact_sha256=metadata_artifact_identity,
            deployed_runtime_binding=deployed_runtime_binding)
        lanes.extend(_LaneV1(index, sources[name].program_id, imported_program=sources[name],
                            frozen_baseline_panel=sources, player_checkpoint=checkpoint)
                     for name in baseline_names)
        lanes.extend(_LaneV1(index, row["candidate_id"], guide_manifest=row, player_checkpoint=checkpoint)
                     for row in select_standalone_guides_v1(pools_by_wave_id[scenario.wave_id]))
    return tuple(lanes)


def compact_standalone_lane_v1(*, scenario: Any, lane: _LaneV1, outcome: Any,
        observations: Sequence[Mapping[str, Any]], damage_capture: Mapping[str, Any],
        session: Any, evidence_path: Path) -> dict[str, Any]:
    accepted = [row for row in outcome.receipts if row.get("kind") in _ACTION_KINDS]
    hits = damage_capture.get("receipts", ())
    action_counts = Counter(_action_token(row["action"]) for row in accepted)
    outcome_counts = Counter(row["outcome"] for row in hits)
    hit_counts = Counter(_action_token(row["action"]) for row in hits if row.get("applied_damage", 0) > 0)
    shout = [row for row in accepted if row["kind"] == "TERMINAL_GCD"
             and ActionRef.from_wire(row["action"]) == SHOUT]
    initial = observations[0]["state"] if observations else {}
    shout_auras = [row for row in initial.get("auras", ())
                  if ActionRef.from_wire(row["action"]) == SHOUT]
    initial_remaining = [row["remaining_ms"] for row in shout_auras]
    actions = []
    for row in accepted[:12]:
        position = row["decision_index"]
        observed = observations[position] if position < len(observations) else {}
        actions.append({"kind": row["kind"], "time_ms": row["state_time_ms"],
            "action": ActionRef.from_wire(row["action"]).to_wire(),
            "native_target_index": observed.get("selected_native_target_index")})
    return {"scenario_id": scenario.scenario_id, "wave_id": scenario.wave_id,
        "candidate_id": lane.candidate_id,
        "controller": lane.imported_program.baseline_id if lane.imported_program is not None else (
            "CONTROLLED_MECHANISM_PROBE" if lane.guide_manifest.get("role") == "MECHANISM_PROBE"
            else "INFERRED_OFFLINE_GUIDE"),
        "buff_hypothesis": scenario.buff_hypothesis, "status": outcome.status.value,
        "elapsed_ms": outcome.elapsed_ms, "target_count": len(scenario.occurrence_index_registry),
        "target_registry": [{"target_index": row.target_index, "target_guid": row.target_guid}
                            for row in scenario.occurrence_index_registry],
        "accepted_lane_counts": dict(Counter(row["kind"] for row in accepted)),
        "accepted_action_counts": dict(action_counts), "actual_damage_outcome_counts": dict(outcome_counts),
        "landed_hit_counts_by_action": dict(hit_counts), "actual_damage_event_count": len(hits),
        "accepted_battle_shout_count": len(shout),
        "accepted_battle_shout_times_ms": [row["state_time_ms"] for row in shout],
        "initial_battle_shout_aura_remaining_ms": initial_remaining,
        "initial_rage": initial.get("power", {}).get("current"),
        "domain_fallback_calls": session.domain_fallback_calls,
        "first_accepted_actions": actions,
        "first_damage_events": [{key: deepcopy(row[key]) for key in (
            "time_ms", "target_index", "action", "outcome", "status", "applied_damage")}
            for row in hits[:12]],
        "guard_transition_counts": dict(Counter(row["kind"] for row in session.audit_events
            if row.get("kind") in ("FRAGMENT_ENTRY_SKIPPED", "FRAGMENT_EXIT_GUARD_SATISFIED"))),
        "private_node_evidence_path": str(evidence_path),
        "performance_comparison_authorized": False, "selection_or_promotion_allowed": False}


def validate_standalone_lane_v1(result: Mapping[str, Any], *, independent: bool) -> None:
    if result["status"] != "COMPLETE":
        raise RuntimeError("D15 standalone replay did not finish its native wave")
    if result["domain_fallback_calls"] != 0:
        raise RuntimeError("D15 standalone replay invoked an out-of-wave fallback")
    if not result["accepted_lane_counts"].get("TERMINAL_GCD", 0):
        raise RuntimeError("D15 standalone replay accepted no native GCD")
    if result["actual_damage_event_count"] < 1:
        raise RuntimeError("D15 standalone replay has no actual native damage stream")
    if result["buff_hypothesis"] == NORMAL_SHOUT:
        remaining = result["initial_battle_shout_aura_remaining_ms"]
        if not any(value == -1 or value > 5000 for value in remaining):
            raise RuntimeError("configured normal Battle Shout is absent from initial native aura state")
        if result["accepted_battle_shout_count"]:
            raise RuntimeError("warm standalone controller unnecessarily recast Battle Shout")
    if independent and result["controller"] not in {"INFERRED_OFFLINE_GUIDE", "CONTROLLED_MECHANISM_PROBE"}:
        raise RuntimeError("independent standalone proof received a source controller")


def _run_lane_index_v1(index: int) -> dict[str, Any]:
    context = _CONTEXT
    if context is None:
        raise RuntimeError("D15 fork smoke context not initialized")
    lane, started = context.lanes[index], perf_counter()
    scenario = context.scenarios[lane.scenario_index]
    case = replace(scenario.case, runtime=deepcopy(scenario.case.runtime))
    runtime_binding = OfflineWaveRuntimeBindingV1(scenario.wave_id, case.native_target_guids,
                                                 tuple(range(len(case.native_target_guids))))
    if lane.imported_program is not None:
        binding_id = f"d15-smoke-source::{scenario.scenario_id}::{lane.candidate_id}"
        binding = ImportedReactiveProgramBindingV1(binding_id, lane.candidate_id,
            OBSERVATION_CONTRACT_ID_V1, lambda: ImportedBaselineWaveProgramSessionV1(
                lane.imported_program, runtime_binding=runtime_binding))
        program = CausalActionProgramV1(program_id=binding_id,
            selector=ImportedReactiveSelectorV1(binding_id, lane.candidate_id, OBSERVATION_CONTRACT_ID_V1),
            origin=ProgramOriginV1.IMPORTED_REACTIVE_INCUMBENT)
    else:
        program, binding = build_fragment_wave_program_runtime_v1(
            fragment_wave_program_from_dict_v1(lane.guide_manifest["program"]), runtime_binding)
    sessions, observations, damage_capture, wrappers, native_start = [], [], {}, [], {}

    class ObservedSession:
        def __init__(self, session: Any):
            self.session = session

        def __call__(self, observation: Any, available: tuple[Any, ...]) -> Any:
            decision = self.session(observation, available)
            policy_target = decision.target_index
            if policy_target is None:
                policy_target = observation.state.get("target_index")
            native_target = (observation.policy_to_simulator_target_index[policy_target]
                if isinstance(policy_target, int) and 0 <= policy_target < len(observation.policy_to_simulator_target_index)
                else None)
            observations.append({"state": deepcopy(observation.state),
                "policy_to_simulator_target_index": list(observation.policy_to_simulator_target_index),
                "selected_native_target_index": native_target,
                "available_actions": [asdict(row) for row in available]})
            return decision

        def __getattr__(self, name: str) -> Any:
            return getattr(self.session, name)

    original_factory = binding.resolver_factory

    def tracked_factory() -> Any:
        session = original_factory()
        sessions.append(session)
        return ObservedSession(session)

    binding = replace(binding, resolver_factory=tracked_factory)
    loaded = open_responsive_team_runtime_store_v1(context.args.runtime_store,
        expected_result_content_sha256=context.args.result_sha256,
        expected_model_content_sha256=context.args.model_sha256, variant_id=ABLATION_D,
        current_source=CurrentSourceDeclarationV1(stage5_content_sha256=context.args.stage5_content_sha256,
            component_id=context.args.component_id, declared_held_out=True))

    class DiagnosticBridge(SimulatorBridgeDynamicV5):
        def load_dynamic_v5(self, request: Any, seed: int, config: Any, player_state: Any) -> Any:
            result = super().load_dynamic_v5(request, seed, config, player_state)
            native_start.update(state=deepcopy(result.state),
                available_actions=[asdict(row) for row in self.actions()])
            return result

        def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> Any:
            try:
                damage_capture.update(asdict(self.dynamic_candidate_damage_receipts(cursor=0)))
            except Exception as error:
                damage_capture["error"] = f"{type(error).__name__}: {error}"
            return super().__exit__(exc_type, exc, traceback)

    def bridge_factory() -> Any:
        wrapper = IncantagosDevelopmentDrivenBridgeV1(
            bridge=DiagnosticBridge(context.args.bridge, cwd=context.args.simulator_root,
                                   environment={"GOMAXPROCS": "1"}),
            case=case, loaded_model=loaded, teammate_seed=SPENT_SEED + 100000,
            player_state=lane.player_checkpoint)
        wrappers.append(wrapper)
        return wrapper

    replay = NativeDynamicV4ResponsiveActionProgramReplayV1(
        bridge_factory=bridge_factory,
        case_factory=lambda _seed: case,
        observation_projector_factory=lambda current: build_incantagos_v4_prefix_projector_v1(
            scenario.fixed_case, current, authoritative_attackability=True),
        imported_bindings=(binding,))
    common._smoke_progress_v1("D15_STANDALONE_SMOKE_STARTED", lane.candidate_id, scenario_id=scenario.scenario_id)
    try:
        with (patch.object(ImportedBaselineWaveProgramSessionV1, "__init__",
                side_effect=RuntimeError("independent donor invoked an imported Cat/Contra resolver"))
              if lane.guide_manifest is not None else nullcontext()):
            outcome = replay.replay(SPENT_SEED, program, max_decisions=context.args.max_decisions)
    finally:
        loaded.model.close()
    evidence_path = context.evidence_dir / f"lane-{index:03d}.native.json"
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    damage_response = (wrappers[0].session.adapter.damage_response_diagnostic_v1()
        if wrappers and wrappers[0].session is not None else {})
    evidence_path.write_text(json.dumps({"scenario": scenario.summary_v1(),
        "candidate_id": lane.candidate_id, "native_state": outcome.state,
        "frozen_baseline_panel": {name: source.to_dict() for name, source in lane.frozen_baseline_panel.items()}
            if lane.frozen_baseline_panel is not None else None,
        "inferred_guide_manifest": lane.guide_manifest,
        "observations": observations, "receipts": outcome.receipts, "damage_capture": damage_capture,
        "replay_status": outcome.status.value, "replay_invalid_reason": outcome.invalid_reason,
        "controller_audit": sessions[0].audit_events if sessions else [],
        "native_start": native_start, "team_damage_response": damage_response},
        allow_nan=False, separators=(",", ":")), encoding="utf-8")
    if outcome.status.value != "COMPLETE":
        raise RuntimeError(f"D15 standalone native replay failed: {outcome.invalid_reason}; evidence={evidence_path}")
    if len(sessions) != 1:
        raise RuntimeError("D15 standalone lane must open exactly one controller")
    if "error" in damage_capture:
        raise RuntimeError(f"D15 native hit capture failed: {damage_capture['error']}; evidence={evidence_path}")
    result = compact_standalone_lane_v1(scenario=scenario, lane=lane, outcome=outcome,
        observations=observations, damage_capture=damage_capture, session=sessions[0], evidence_path=evidence_path)
    result["team_damage_response"] = damage_response
    if lane.player_checkpoint is not None:
        state = native_start["state"]
        result["controlled_native_load"] = {
            "state_time_ms": state["time_ms"], "rage_current": state["power"]["current"],
            **{name: state[name] for name in ("gcd_remaining_ms", "mh_swing_remaining_ms", "oh_swing_remaining_ms")},
            "requested_checkpoint": lane.player_checkpoint.to_wire(),
            "cooldowns": [{"action": row["action"], "ready_in_ms": row["ready_in_ms"]}
                for row in native_start["available_actions"]
                if row["action"].get("spell_id") in {cd.spell_id for cd in lane.player_checkpoint.cooldowns}]}
    result["native_terminal_target_states"] = [
        {key: row.get(key) for key in ("target_index", "current_health", "dead", "death_time_ms")}
        for row in outcome.state["dynamic_target_semantics"]["targets"]]
    result["wave_metrics"] = d15_native_wave_metrics_v1(outcome.state,
        target_indexes=tuple(range(len(case.native_target_guids))), unlock_at_ms=0,
        focal_effective_damage=sum(row["applied_damage"] for row in damage_capture["receipts"]))
    validate_standalone_lane_v1(result, independent=lane.guide_manifest is not None)
    result["wall_seconds"] = round(perf_counter() - started, 3)
    common._smoke_progress_v1("D15_STANDALONE_SMOKE_COMPLETE", lane.candidate_id,
        scenario_id=scenario.scenario_id, wall_seconds=result["wall_seconds"])
    return result


def run_standalone_smoke_on_node_v1(*, buff_hypotheses=BUFF_HYPOTHESES) -> dict[str, Any]:
    global _CONTEXT
    results = Path(remote.RUNTIME) / remote.RESULTS_RELATIVE
    preparation = _read(results / PREPARATION_FILENAME)
    authority_path = results / preparation["source_authority_filename"]
    args = common.smoke_args_v1(authority_path, _read(authority_path))
    metadata, exact_build = _read(Path(args.metadata)), _read(Path(args.exact_build))
    scenarios = build_d15_wave_scenarios_v1(stage5_path=preparation["stage5_paths"][0],
        metadata=metadata, exact_build=exact_build, buff_hypotheses=buff_hypotheses)
    lanes = build_standalone_lanes_v1(scenarios,
        pools_by_wave_id=preparation["pools_by_wave_id"], metadata=metadata, exact_build=exact_build,
        metadata_artifact_identity=Path(args.metadata).stem,
        deployed_runtime_binding=load_deployed_contra_runtime_binding_v1(Path(args.deployed_runtime_binding)))
    _CONTEXT = _ContextV1(args, scenarios, lanes,
        results / "d15-standalone-private-aura-corrected-node-evidence")
    try:
        with ProcessPoolExecutor(max_workers=4, mp_context=multiprocessing.get_context("fork")) as pool:
            futures = [pool.submit(_run_lane_index_v1, index) for index in range(len(lanes))]
            outputs = [future.result() for future in futures]
    finally:
        _CONTEXT = None
    return {"schema": "development_offline_route_d15_standalone_smoke/v1",
        "status": "D15_SPENT_SEED_STANDALONE_NATIVE_SMOKE_PASS",
        "scenario_count": len(scenarios), "real_wave_count": len({row.wave_id for row in scenarios}),
        "buff_hypotheses": list(buff_hypotheses), "native_lane_count": len(outputs),
        "maximum_parallel_lanes": 4, "simulator_seed": SPENT_SEED, "teammate_seed": SPENT_SEED + 100000,
        "fresh_evaluation_evidence": False, "performance_comparison_authorized": False,
        "selection_or_promotion_allowed": False,
        "independent_imported_source_resolver_forbidden": True,
        "native_full_evidence_retained_on_node": True, "lanes": outputs}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node-worker", action="store_true", required=True)
    parser.parse_args()
    print(json.dumps(run_standalone_smoke_on_node_v1(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
