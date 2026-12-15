from __future__ import annotations

from copy import deepcopy

import pytest

from o2o_dps.offline_route_native_case_v1 import (
    OfflineRouteNativeCaseV1Error,
    build_native_responsive_route_replay_v1,
    compile_responsive_route_native_case_v1,
)
from o2o_dps.offline_route_program_v1 import (
    FrozenResponsiveRouteCellV1,
    FrozenResponsiveRouteProgramV1,
)
from o2o_dps.offline_wave_policy_v1 import LANE_GCD, OfflineWaveRuntimeBindingV1
from o2o_dps.offline_wave_searched_program_v1 import (
    SearchedWaveGapBehaviorV1,
    SearchedWaveProgramV1,
    SearchedWaveStepKindV1,
    SearchedWaveStepV1,
    SearchedWaveTargetKindV1,
    SearchedWaveTargetV1,
)
from o2o_dps.chronicle_external_teammate_response_model_v1 import (
    DynamicTeamRuntimeV1,
)
from o2o_dps.sim_bridge import ActionRef, BackgroundDamageEventV1
from o2o_dps.sim_bridge_dynamic_v2 import (
    DynamicAttackabilityEventV2,
    DynamicEffectiveArmorEventV2,
)
from o2o_dps.sim_bridge_dynamic_v4 import (
    DynamicTargetHealthV4,
    DynamicTargetSemanticsConfigV4,
)
from o2o_dps.responsive_incantagos_development_session_v1 import (
    ResponsiveIncantagosDevelopmentSessionV1Error,
    _validate_development_boundaries,
)
from o2o_dps.upper_kara_responsive_incantagos_case_v1 import (
    SCHEMA as RESPONSIVE_SCHEMA,
    STATUS as RESPONSIVE_STATUS,
    CompiledResponsiveIncantagosCaseV1,
)


FURY = "Player-1-FURY"
MAGE = "Player-1-MAGE"
ROGUE = "Player-1-ROGUE"
PRIEST = "Player-1-PRIEST"
ACTORS = (
    {"player_guid": FURY, "class": "WARRIOR", "spec_key": "FURY"},
    {"player_guid": MAGE, "class": "MAGE", "spec_key": "FIRE"},
)


def _receipt(wave_id: str) -> dict:
    membership = {
        "heldout_performance_evidence_eligible": False,
        "comparison_authorized": False,
        "model_training_held_out": False,
        "split": "TRAIN",
        "stage5_content_sha256": "a" * 64,
        "component_id": "component-a",
    }
    return {
        "schema": RESPONSIVE_SCHEMA,
        "status": RESPONSIVE_STATUS,
        "source": {
            "instance_id": "upper-kara",
            "encounter_id": f"encounter-{wave_id}",
            "wave_id": wave_id,
            "focal_player_guid": FURY,
            "source_membership_evidence": membership,
        },
        "scientific_boundaries": {
            "development_only": True,
            "comparison_authorized": False,
            "policy_training_authorized": False,
            "deployment_authorized": False,
            "heldout_performance_evidence_eligible": False,
            "actor_roster_is_outcome_derived": True,
        },
    }


def _request(target_guids: tuple[str, ...], duration_ms: int) -> dict:
    return {
        "raid": {
            "parties": [
                {
                    "players": [
                        {
                            "name": "Fury",
                            "equipment": {"items": [{"id": 1}]},
                        }
                    ]
                }
            ]
        },
        "encounter": {
            "duration": duration_ms / 1000.0,
            "durationVariation": 0,
            "useHealth": True,
            "targets": [
                {"name": guid, "level": 63, "stats": [1000, 10_000]}
                for guid in target_guids
            ],
        },
        "simOptions": {"iterations": 1},
    }


def _case(
    wave_id: str,
    target_guids: tuple[str, ...],
    *,
    introductions: tuple[int, ...],
    duration_ms: int = 20_000,
    actors=ACTORS,
    background=(),
) -> CompiledResponsiveIncantagosCaseV1:
    health = tuple(
        DynamicTargetHealthV4(index, 10_000 + index, 9_000 + index)
        for index in range(len(target_guids))
    )
    attackability = []
    for index, introduced_at in enumerate(introductions):
        attackability.append(
            DynamicAttackabilityEventV2(
                len(attackability), 0, index, introduced_at == 0
            )
        )
        if introduced_at:
            attackability.append(
                DynamicAttackabilityEventV2(
                    len(attackability), introduced_at, index, True
                )
            )
    config = DynamicTargetSemanticsConfigV4(
        target_health=health,
        idle_advance_horizon_ms=duration_ms,
        background_damage_events=tuple(background),
        attackability_events=tuple(attackability),
        effective_armor_events=tuple(
            DynamicEffectiveArmorEventV2(index, 0, index, 3100 + index)
            for index in range(len(target_guids))
        ),
        retarget_mode="NEXT_ALIVE_CYCLIC",
    )
    intro_by_guid = dict(zip(target_guids, introductions))
    actor_tuple = tuple(deepcopy(actor) for actor in actors)
    return CompiledResponsiveIncantagosCaseV1(
        request=_request(target_guids, duration_ms),
        dynamic_config=config,
        runtime=DynamicTeamRuntimeV1(
            actors=actor_tuple,
            target_health_by_guid={
                guid: health[index].current_health
                for index, guid in enumerate(target_guids)
            },
            target_introduced_at_ms_by_guid=intro_by_guid,
        ),
        native_target_guids=target_guids,
        target_introduced_at_ms_by_guid=intro_by_guid,
        actors=actor_tuple,
        candidate_player_guid=FURY,
        teammate_player_guids=tuple(
            actor["player_guid"]
            for actor in actor_tuple
            if actor["player_guid"] != FURY
        ),
        team_only_sidecar=(),
        receipt=_receipt(wave_id),
    )


def _program(program_id: str, target_index: int) -> SearchedWaveProgramV1:
    action = ActionRef(spell_id=23894)
    return SearchedWaveProgramV1(
        program_id=program_id,
        parent_program_id=None,
        source_refs=(f"source:{program_id}",),
        applied_edit_ids=(),
        gap_behavior=SearchedWaveGapBehaviorV1.TAIL_FILL_UNTIL_STEP,
        steps=(
            SearchedWaveStepV1(
                step_id=f"{program_id}:0",
                kind=SearchedWaveStepKindV1.ACTION,
                at_or_after_ms=0,
                max_lateness_ms=500,
                proposal_source="TEST",
                action_key="warrior.bloodthirst",
                action_ref=action,
                lane=LANE_GCD,
                target=SearchedWaveTargetV1(
                    SearchedWaveTargetKindV1.INDEX, target_index
                ),
                guard=None,
            ),
        ),
        tail_gcd_priority=("warrior.bloodthirst",),
        tail_queue_priority=(),
        tail_off_gcd_once=(),
    )


def _route() -> FrozenResponsiveRouteProgramV1:
    return FrozenResponsiveRouteProgramV1(
        route_program_id="wave69-to-wave70",
        source_refs=("stage5",),
        cells=(
            FrozenResponsiveRouteCellV1(
                wave_id="wave69",
                searched_program=_program("d5-wave69", 0),
                runtime_binding=OfflineWaveRuntimeBindingV1(
                    runtime_wave_id="wave69",
                    source_target_guids=("mob-a", "mob-b"),
                    target_indexes=(0, 1),
                ),
            ),
            FrozenResponsiveRouteCellV1(
                wave_id="wave70",
                searched_program=_program("pi-d-wave70", 0),
                runtime_binding=OfflineWaveRuntimeBindingV1(
                    runtime_wave_id="wave70",
                    source_target_guids=("mob-c",),
                    target_indexes=(2,),
                ),
            ),
        ),
    )


def test_compiles_adjacent_waves_into_one_native_environment():
    compiled = compile_responsive_route_native_case_v1(
        _case("wave69", ("mob-a", "mob-b"), introductions=(0, 400)),
        _case("wave70", ("mob-c",), introductions=(0,)),
        route_program=_route(),
        second_wave_start_ms=25_906,
        observed_inter_wave_gap_ms=10_375,
        horizon_ms=40_000,
    )

    case = compiled.case
    assert case.native_target_guids == ("mob-a", "mob-b", "mob-c")
    assert case.target_introduced_at_ms_by_guid == {
        "mob-a": 0,
        "mob-b": 400,
        "mob-c": 25_906,
    }
    assert len(case.request["encounter"]["targets"]) == 3
    assert case.request["encounter"]["duration"] == 40.0
    assert case.dynamic_config.background_damage_events == ()
    assert [row.to_wire() for row in case.dynamic_config.attackability_events] == [
        {"schedule_index": 0, "time_ms": 0, "target_index": 0, "attackable": True},
        {"schedule_index": 1, "time_ms": 0, "target_index": 1, "attackable": False},
        {"schedule_index": 2, "time_ms": 0, "target_index": 2, "attackable": False},
        {"schedule_index": 3, "time_ms": 400, "target_index": 1, "attackable": True},
    ]
    assert [(row.time_ms, row.target_index) for row in case.dynamic_config.effective_armor_events] == [
        (0, 0),
        (0, 1),
        (0, 2),
    ]
    assert compiled.route_gates.to_wire() == {
        "schema": "o2o_route_death_gates/v1",
        "gates": [
            {
                "gate_index": 0,
                "predecessor_target_indexes": [0, 1],
                "unlock_target_indexes": [2],
                "gap_ms": 10_375,
                "successor_horizon_ms": 20_000,
            }
        ],
    }
    assert compiled.receipt["one_native_environment_per_seed_required"] is True
    assert compiled.receipt["native_execution_ready"] is True
    assert compiled.native_execution_ready is True
    assert case.receipt["schema"] == "offline_route_native_dynamic_v6_case/v1"
    assert case.receipt["schema"] != RESPONSIVE_SCHEMA
    assert compiled.dependent_wave_start.to_dict() == {
        "trigger": "ALL_PREDECESSOR_TARGETS_DEAD_PLUS_OBSERVED_GAP",
        "predecessor_wave_id": "wave69",
        "predecessor_target_indexes": [0, 1],
        "successor_wave_id": "wave70",
        "successor_target_indexes": [2],
        "observed_gap_after_all_dead_ms": 10_375,
        "runtime_unlock_formula": (
            "max(predecessor_target.death_time_ms) + "
            "observed_gap_after_all_dead_ms"
        ),
        "source_absolute_start_ms_descriptive_only": 25_906,
        "required_native_capability": (
            "ATTACKABILITY_AFTER_ALL_REQUIRED_TARGETS_DEAD_PLUS_DELAY_V1"
        ),
    }
    assert compiled.dependent_wave_start.unlock_time_ms(
        {0: 14_000, 1: 15_531}
    ) == 25_906
    assert compiled.dependent_wave_start.unlock_time_ms(
        {0: 14_000, 1: 17_000}
    ) == 27_375
    assert compiled.receipt["cat_fallback_allowed"] is False
    projector = compiled.build_prefix_projector()
    assert [
        (row.simulator_target_index, row.introduced_at_ms)
        for row in projector.introductions.targets
    ] == [(0, 0), (1, 400), (2, 25_906)]


def test_unions_per_wave_exact_trace_actors_without_claiming_per_wave_activity():
    first_actors = (
        *ACTORS,
        {"player_guid": ROGUE, "class": "ROGUE", "spec_key": "COMBAT"},
    )
    second_actors = (
        *ACTORS,
        {"player_guid": PRIEST, "class": "PRIEST", "spec_key": "SHADOW"},
    )
    compiled = compile_responsive_route_native_case_v1(
        _case(
            "wave69",
            ("mob-a", "mob-b"),
            introductions=(0, 0),
            actors=first_actors,
        ),
        _case(
            "wave70", ("mob-c",), introductions=(0,), actors=second_actors
        ),
        route_program=_route(),
        second_wave_start_ms=25_906,
        observed_inter_wave_gap_ms=10_375,
        horizon_ms=40_000,
    )

    assert tuple(actor["player_guid"] for actor in compiled.case.actors) == (
        FURY,
        MAGE,
        ROGUE,
        PRIEST,
    )
    assert compiled.case.teammate_player_guids == (MAGE, ROGUE, PRIEST)
    assert compiled.case.receipt["observed_exact_trace_actor_guids_by_wave"] == {
        "wave69": [FURY, MAGE, ROGUE],
        "wave70": [FURY, MAGE, PRIEST],
    }
    boundaries = compiled.case.receipt["scientific_boundaries"]
    assert (
        boundaries["per_wave_exact_trace_presence_proves_actor_active_roster"]
        is False
    )
    assert boundaries["union_actor_activity_windows_inferred"] is False


def test_rejects_shared_actor_metadata_drift():
    changed_actors = (
        ACTORS[0],
        {"player_guid": MAGE, "class": "MAGE", "spec_key": "FROST"},
    )
    with pytest.raises(OfflineRouteNativeCaseV1Error, match="actor metadata"):
        compile_responsive_route_native_case_v1(
            _case("wave69", ("mob-a", "mob-b"), introductions=(0, 0)),
            _case(
                "wave70",
                ("mob-c",),
                introductions=(0,),
                actors=changed_actors,
            ),
            route_program=_route(),
            second_wave_start_ms=25_906,
            observed_inter_wave_gap_ms=10_375,
            horizon_ms=40_000,
        )


def test_rejects_fixed_background_damage_in_responsive_input():
    event = BackgroundDamageEventV1(0, 100, 0, "fixed", 50.0)
    with pytest.raises(OfflineRouteNativeCaseV1Error, match="fixed background"):
        compile_responsive_route_native_case_v1(
            _case("wave69", ("mob-a", "mob-b"), introductions=(0, 0)),
            _case(
                "wave70", ("mob-c",), introductions=(0,), background=(event,)
            ),
            route_program=_route(),
            second_wave_start_ms=25_906,
            observed_inter_wave_gap_ms=10_375,
            horizon_ms=40_000,
        )


def test_native_replay_entrypoint_requires_a_loaded_responsive_model():
    compiled = compile_responsive_route_native_case_v1(
        _case("wave69", ("mob-a", "mob-b"), introductions=(0, 0)),
        _case("wave70", ("mob-c",), introductions=(0,)),
        route_program=_route(),
        second_wave_start_ms=25_906,
        observed_inter_wave_gap_ms=10_375,
        horizon_ms=40_000,
    )
    with pytest.raises(TypeError, match="loaded_model"):
        build_native_responsive_route_replay_v1(
            compiled,
            raw_bridge_factory=lambda: object(),
            loaded_model=object(),
            teammate_seed=17,
        )
    with pytest.raises(
        ResponsiveIncantagosDevelopmentSessionV1Error,
        match="schema or status",
    ):
        _validate_development_boundaries(compiled.case, object())
