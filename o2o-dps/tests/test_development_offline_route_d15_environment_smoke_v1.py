from copy import deepcopy
from dataclasses import dataclass
from types import SimpleNamespace

import pytest

from o2o_dps.offline_wave_feedback_fragments_v1 import FeedbackFragmentV1, FragmentWaveProgramV1, GuardedActionV1
from o2o_dps.sim_bridge import ActionRef
from o2o_dps.sim_bridge_dynamic_v6 import ROUTE_GATE_APPLIED
from scripts import development_offline_route_d15_environment_smoke_v1 as env


@dataclass(frozen=True)
class Scene:
    scenario_id: str
    wave_id: str
    case: object
    fixed_case: object
    player_checkpoint: object = None
    start_profile_id: object = None


@dataclass(frozen=True)
class Case:
    request: dict


def test_controlled_profile_changes_request_and_explicit_state_without_mutating_source():
    request = {"raid": {"parties": [{"players": [{"warrior": {"options": {"startingRage": 100}}}]}]}}
    scene = Scene("source", "wave", Case(request), Case(deepcopy(request)))
    profile, checkpoint = env.START_PROFILES[1]
    changed = env.controlled_scenario_v1(scene, profile, checkpoint)
    assert changed.player_checkpoint is checkpoint
    assert changed.case.request["raid"]["parties"][0]["players"][0]["warrior"]["options"]["startingRage"] == 35
    assert scene.case.request["raid"]["parties"][0]["players"][0]["warrior"]["options"]["startingRage"] == 100
    assert changed.fixed_case.request == changed.case.request
    assert changed.scenario_id.endswith(profile)


def test_environment_lanes_include_all_full_sources_and_a_separately_identified_probe(monkeypatch):
    request = {"raid": {"parties": [{"players": [{"warrior": {"options": {"startingRage": 100}}}]}]}}
    waves = (env.scenarios.d6.SUCCESSOR_WAVE_ID, f"{env.scenarios.WAVE_SPECS[-1][1]}:external-v2-wave:1")
    scenes = tuple(Scene(wave, wave, Case(deepcopy(request)), Case(deepcopy(request))) for wave in waves)
    block = FeedbackFragmentV1("offline-bt", gcd_rules=(GuardedActionV1(ActionRef(spell_id=23894)),))
    program = FragmentWaveProgramV1("offline-guide", (block,), block)
    guide = {"candidate_id": program.program_id, "program": program.to_dict(), "source_guide": {"actor": "actual"}}
    seen = {}

    def build(selected, **kwargs):
        seen.update(kwargs)
        return [env.standalone._LaneV1(i, name, player_checkpoint=row.player_checkpoint)
                for i, row in enumerate(selected) for name in (*env.BASELINES, "offline-guide")]

    monkeypatch.setattr(env.standalone, "build_standalone_lanes_v1", build)
    selected, lanes = env.build_environment_lanes_v1(scenes,
        preparation_artifact={"pools_by_wave_id": {wave: {"parent_manifests": [guide]} for wave in waves}},
        metadata={}, exact_build={}, metadata_identity="already-known", deployed_binding={})
    assert len(selected) == 3 and len(lanes) == 13
    assert seen["baseline_names"] == env.BASELINES
    assert [row.player_checkpoint.rage_current for row in selected] == [0, 35, 35]
    assert lanes[-1].guide_manifest["role"] == "MECHANISM_PROBE"
    probe = fragment_wave_program_from_dict_v1(lanes[-1].guide_manifest["program"])
    assert probe.fragments[0].gcd_rules[0].action_ref.spell_id == 11597
    assert probe.tail == block


from o2o_dps.offline_wave_feedback_fragments_v1 import fragment_wave_program_from_dict_v1


def _lanes():
    expected = env.START_PROFILES[1][1].to_wire()
    load = {"state_time_ms": 0, "rage_current": 35, "gcd_remaining_ms": 700,
            "mh_swing_remaining_ms": 900, "oh_swing_remaining_ms": 400, "requested_checkpoint": expected}
    return [{"scenario_id": "same-wave-build-start", "controller": controller,
        "controlled_native_load": deepcopy(load), "wave_metrics": {"successor_active_elapsed_ms": 2500},
        "team_damage_response": {"zero_damage_candidate_go_count": 2, "nonunit_scale_native_damage_count": 7}}
        for controller in (*env.BASELINES, "INFERRED_OFFLINE_GUIDE", "CONTROLLED_MECHANISM_PROBE")]


def test_same_conditions_and_real_sunder_response_pass():
    result = env.adjudicate_environment_lanes_v1(_lanes())
    assert result["all_three_full_baselines_same_start"]
    assert result["zero_damage_sunder_prefix_go_count"] == 2
    assert result["armor_scaled_native_teammate_hit_count"] == 7
    assert not result["fresh_evaluation_evidence"] and not result["selection_or_promotion_allowed"]


def test_carried_capture_uses_native_target_index_and_records_first_observation_delay():
    raw = {"time_ms": 10700, "power": {"type": "rage", "current": 28},
        "target_index": 3, "target_health_known": True, "target_health": 1500, "target_health_max": 3000,
        "route_death_gates": {"environment_generation": 1, "gates": [{"gate_index": 0,
            "status": ROUTE_GATE_APPLIED, "unlock_at_ms": 10000, "unlock_target_indexes": [3]}]}}
    capture = env.carried_start_from_native_observations_v1([({"time_ms": 9000}, ()), (raw, ())], 10000)
    assert capture["boundary"]["observed_at_ms"] == 10700
    assert capture["boundary"]["observation_delay_ms"] == 700
    assert not capture["boundary"]["at_exact_native_unlock"]
    assert capture["fields"]["target.current_health"]["selected_native_target_index"] == 3
    assert capture["fields"]["player.rage_current"]["value"] == 28


@pytest.mark.parametrize("change,reason", [
    ("native_start", "differs"), ("missing_baseline", "panel"),
    ("unequal_start", "same start"), ("no_sunder_go", "Sunder probe"),
    ("no_armor_response", "Sunder probe"),
])
def test_unexercised_or_unmatched_proof_fails(change, reason):
    lanes = _lanes()
    if change == "native_start":
        lanes[0]["controlled_native_load"]["gcd_remaining_ms"] = 0
    elif change == "missing_baseline":
        lanes.pop(1)
    elif change == "unequal_start":
        lanes[0]["controlled_native_load"]["rage_current"] = 30
        lanes[0]["controlled_native_load"]["requested_checkpoint"]["rage_current"] = 30
    elif change == "no_sunder_go":
        lanes[-1]["team_damage_response"]["zero_damage_candidate_go_count"] = 0
    else:
        lanes[-1]["team_damage_response"]["nonunit_scale_native_damage_count"] = 0
    with pytest.raises(RuntimeError, match=reason):
        env.adjudicate_environment_lanes_v1(lanes)
