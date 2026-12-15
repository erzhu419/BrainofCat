"""Prove D15 controlled starts, armor response and actual wave clocks on nodes.

The one spent seed is a mechanism test, not a selection campaign. Raw native
observations stay on the CPU node; the caller receives bounded lane summaries.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import replace
import json
import multiprocessing
from pathlib import Path
import sys
from time import perf_counter
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from o2o_dps.deployed_contra_runtime_binding_v1 import load_deployed_contra_runtime_binding_v1
from o2o_dps.offline_route_baseline_program_v1 import CAT, CONTRA_NEW, CONTRA_DEPLOYED
from o2o_dps.offline_route_d15_start_state_v1 import capture_d15_native_carried_start_state_v1
from o2o_dps.offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, FragmentWaveProgramV1, GuardedActionV1, fragment_wave_program_from_dict_v1,
)
from o2o_dps.sim_bridge import ActionRef
from o2o_dps.sim_bridge_dynamic_v5 import CooldownCheckpointV1, PlayerStateCheckpointV1
from scripts import development_offline_route_d15_standalone_smoke_v1 as standalone
from scripts import development_offline_route_d15_scenarios_v1 as scenarios
from scripts import development_offline_route_d15_prepare_v1 as preparation
from scripts import development_offline_route_d6_native_seed_v1 as native
from scripts import development_offline_route_d6_remote_v1 as remote
from scripts import development_offline_route_d12_remote_v1 as files
from scripts import development_offline_route_d12_smoke_v1 as common


START_PROFILES = (
    ("CONTROLLED_ZERO_RAGE", PlayerStateCheckpointV1(0, "BERSERKER", 0, (), 500, 900, "NONE")),
    ("CONTROLLED_35_RAGE_PENDING_GCD_BT", PlayerStateCheckpointV1(
        35, "BERSERKER", 700, (CooldownCheckpointV1(23894, 1200),), 900, 400, "NONE")),
)
BASELINES = (CAT, CONTRA_NEW, CONTRA_DEPLOYED)
RESULT_FILENAME = "d15-controlled-environment-spent-seed-smoke-v1.json"
_ROUTE_CONTEXT: Any = None


def controlled_scenario_v1(scenario: Any, profile_id: str, checkpoint: PlayerStateCheckpointV1) -> Any:
    request = deepcopy(scenario.case.request)
    request["raid"]["parties"][0]["players"][0]["warrior"]["options"]["startingRage"] = checkpoint.rage_current
    return replace(scenario, scenario_id=f"{scenario.scenario_id}::{profile_id}",
        case=replace(scenario.case, request=request),
        fixed_case=replace(scenario.fixed_case, request=deepcopy(request)),
        player_checkpoint=checkpoint, start_profile_id=profile_id)


def build_environment_lanes_v1(base_scenarios: Sequence[Any], *, preparation_artifact: Mapping[str, Any],
        metadata: Mapping[str, Any], exact_build: Mapping[str, Any], metadata_identity: str,
        deployed_binding: Mapping[str, Any]) -> tuple[tuple[Any, ...], tuple[Any, ...]]:
    by_wave = {row.wave_id: row for row in base_scenarios}
    single = by_wave[scenarios.d6.SUCCESSOR_WAVE_ID]
    long_wave = by_wave[f"{scenarios.WAVE_SPECS[-1][1]}:external-v2-wave:1"]
    selected = tuple(controlled_scenario_v1(single, name, checkpoint) for name, checkpoint in START_PROFILES)
    selected += (controlled_scenario_v1(long_wave, *START_PROFILES[1]),)
    # Exactly one source-order offline guide per scene; scores are not read.
    pools = {wave: {"parent_manifests": standalone.select_standalone_guides_v1(pool, limit=1)}
             for wave, pool in preparation_artifact["pools_by_wave_id"].items()}
    lanes = list(standalone.build_standalone_lanes_v1(selected, pools_by_wave_id=pools,
        metadata=metadata, exact_build=exact_build, metadata_artifact_identity=metadata_identity,
        deployed_runtime_binding=deployed_binding, baseline_names=BASELINES))
    observed_guide = standalone.select_standalone_guides_v1(pools[long_wave.wave_id], limit=1)[0]
    tail = fragment_wave_program_from_dict_v1(observed_guide["program"]).tail
    sunder = FeedbackFragmentV1("controlled-sunder-three-cast-probe",
        gcd_rules=(GuardedActionV1(ActionRef(spell_id=11597)),), accepted_gcd_limit=3, max_elapsed_ms=5000)
    probe = FragmentWaveProgramV1("d15-controlled-sunder-mechanism-probe", (sunder,), tail)
    lanes.append(standalone._LaneV1(len(selected) - 1, probe.program_id,
        guide_manifest={"candidate_id": probe.program_id, "role": "MECHANISM_PROBE",
            "program": probe.to_dict(), "source_guide": {"tail_source": deepcopy(observed_guide["source_guide"])}},
        player_checkpoint=START_PROFILES[1][1]))
    return selected, tuple(lanes)


def adjudicate_environment_lanes_v1(lanes: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    groups: dict[str, list[Mapping[str, Any]]] = {}
    for row in lanes:
        groups.setdefault(row["scenario_id"], []).append(row)
        loaded = row["controlled_native_load"]
        expected = loaded["requested_checkpoint"]
        for actual, desired in ((loaded["state_time_ms"], 0), (loaded["rage_current"], expected["rage_current"]),
                (loaded["gcd_remaining_ms"], expected["gcd_remaining_ms"]),
                (loaded["mh_swing_remaining_ms"], expected["mh_swing_remaining_ms"]),
                (loaded["oh_swing_remaining_ms"], expected["oh_swing_remaining_ms"])):
            if actual != desired:
                raise RuntimeError("native controlled load differs from its explicit start input")
        if row["wave_metrics"]["successor_active_elapsed_ms"] <= 0:
            raise RuntimeError("actual wave duration was not captured")
    for group in groups.values():
        if not set(BASELINES) <= {row["controller"] for row in group}:
            raise RuntimeError("controlled scene lacks a complete Cat/Contra comparison panel")
        if len({json.dumps(row["controlled_native_load"]["requested_checkpoint"], sort_keys=True) for row in group}) != 1:
            raise RuntimeError("controllers did not receive the same start checkpoint")
    probe = next(row for row in lanes if row["controller"] == "CONTROLLED_MECHANISM_PROBE")
    response = probe["team_damage_response"]
    if response["zero_damage_candidate_go_count"] <= 0 or response["nonunit_scale_native_damage_count"] <= 0:
        raise RuntimeError("Sunder probe did not exercise both successful zero-damage GO and team armor response")
    return {"controlled_scene_count": len(groups), "native_lane_count": len(lanes),
        "all_three_full_baselines_same_start": True,
        "zero_damage_sunder_prefix_go_count": response["zero_damage_candidate_go_count"],
        "armor_scaled_native_teammate_hit_count": response["nonunit_scale_native_damage_count"],
        "raw_sampled_damage_preserved": True,
        "fresh_evaluation_evidence": False, "selection_or_promotion_allowed": False}


def run_controlled_environment_on_node_v1() -> dict[str, Any]:
    started = perf_counter()
    results = Path(remote.RUNTIME) / remote.RESULTS_RELATIVE
    prep = files._read(results / preparation.PREPARATION_FILENAME)
    authority_path = results / prep["source_authority_filename"]
    args = common.smoke_args_v1(authority_path, files._read(authority_path))
    metadata, build = files._read(Path(args.metadata)), files._read(Path(args.exact_build))
    base = scenarios.build_d15_wave_scenarios_v1(stage5_path=prep["stage5_paths"][0],
        metadata=metadata, exact_build=build, buff_hypotheses=(scenarios.NORMAL_SHOUT,))
    selected, lanes = build_environment_lanes_v1(base, preparation_artifact=prep, metadata=metadata,
        exact_build=build, metadata_identity=Path(args.metadata).stem,
        deployed_binding=load_deployed_contra_runtime_binding_v1(Path(args.deployed_runtime_binding)))
    standalone._CONTEXT = standalone._ContextV1(args, selected, lanes,
        results / "d15-controlled-environment-private-native-evidence")
    try:
        with ProcessPoolExecutor(max_workers=4, mp_context=multiprocessing.get_context("fork")) as pool:
            outputs = list(pool.map(standalone._run_lane_index_v1, range(len(lanes))))
    finally:
        standalone._CONTEXT = None
    summary = {"status": "D15_CONTROLLED_ENVIRONMENT_NATIVE_SMOKE_PASS",
        **adjudicate_environment_lanes_v1(outputs), "lanes": outputs,
        "maximum_parallel_lanes": 4, "native_full_evidence_retained_on_node": True,
        "simulator_seed": standalone.SPENT_SEED, "teammate_seed": standalone.SPENT_SEED + 100000,
        "wall_seconds": round(perf_counter() - started, 3)}
    files._write(results / RESULT_FILENAME, summary)
    return summary


def carried_start_from_native_observations_v1(observations: Sequence[Any], unlock_at_ms: int) -> dict[str, Any]:
    state, available = next((state, actions) for state, actions in observations
                            if state["time_ms"] >= unlock_at_ms)
    return capture_d15_native_carried_start_state_v1(state, available,
        wave_id=scenarios.d6.SUCCESSOR_WAVE_ID, gate_index=0)


def _run_carried_route_lane_v1(index: int) -> dict[str, Any]:
    from o2o_dps.offline_route_d15_selection_v1 import d15_native_wave_metrics_v1
    args, base, manifests, evidence_directory = _ROUTE_CONTEXT
    capture: dict[str, Any] = {}

    def callback(**kwargs: Any) -> None:
        endpoint, outcome = kwargs["endpoint"], kwargs["outcome"]
        if not endpoint["technical_valid"]:
            raise RuntimeError("D15 native carried route is invalid")
        unlock = endpoint["actual_gate_unlock_ms"]
        capture["start_state"] = carried_start_from_native_observations_v1(kwargs["native_observations"], unlock)
        capture["wave_metrics"] = d15_native_wave_metrics_v1(outcome.state,
            target_indexes=base.route_gates.gates[-1].unlock_target_indexes,
            unlock_at_ms=unlock, focal_effective_damage=endpoint["successor_focal_effective_damage"])
        files._write(evidence_directory / f"lane-{index:02d}.json", {
            "endpoint": endpoint, "start_state": capture["start_state"],
            "wave_metrics": capture["wave_metrics"], "receipts": outcome.receipts})

    row = native._run_lane_v1(args=args, base_compiled=base, manifest=manifests[index], diagnostic_callback=callback)
    return {"candidate_id": row["candidate_id"], "technical_valid": row["technical_valid"],
        "start_state": capture["start_state"], "wave_metrics": capture["wave_metrics"]}


def run_carried_route_on_node_v1() -> dict[str, Any]:
    global _ROUTE_CONTEXT
    started = perf_counter()
    results = Path(remote.RUNTIME) / remote.RESULTS_RELATIVE
    prep = files._read(results / preparation.PREPARATION_FILENAME)
    authority_path = results / prep["source_authority_filename"]
    authority = files._read(authority_path)
    args = common.smoke_args_v1(authority_path, authority)
    args.simulator_seed, args.teammate_seed = standalone.SPENT_SEED, standalone.SPENT_SEED + 100000
    base = scenarios.build_d15_adjacent_route_scenarios_v1(
        authority, buff_hypotheses=(scenarios.NORMAL_SHOUT,))[scenarios.NORMAL_SHOUT]
    manifests = preparation.route_smoke_manifests_v1(prep["panel"])[:5]
    _ROUTE_CONTEXT = (args, base, manifests, results / "d15-carried-start-private-native-evidence")
    try:
        with ProcessPoolExecutor(max_workers=4, mp_context=multiprocessing.get_context("fork")) as pool:
            outputs = list(pool.map(_run_carried_route_lane_v1, range(len(manifests))))
    finally:
        _ROUTE_CONTEXT = None
    summary = {"status": "D15_NATIVE_CARRIED_START_AND_ACTUAL_CLOCK_SMOKE_PASS",
        "native_lane_count": len(outputs), "lanes": outputs, "maximum_parallel_lanes": 4,
        "fresh_evaluation_evidence": False, "selection_or_promotion_allowed": False,
        "wall_seconds": round(perf_counter() - started, 3)}
    files._write(results / "d15-carried-start-spent-seed-smoke-v1.json", summary)
    return summary
