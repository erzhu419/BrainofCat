from __future__ import annotations

from copy import deepcopy

import pytest

from o2o_dps.causal_guard_v1 import ObservableCausalGuardV1, SKIP_PLAN
from o2o_dps.chronicle_external_teammate_response_model_v1 import (
    DynamicTeamRuntimeV1,
)
from o2o_dps.offline_route_authority_runtime_v1 import (
    OfflineRouteAuthorityRuntimeV1Error,
    restore_native_route_case_authority_v1,
    substitute_successor_candidate_v1,
)
from o2o_dps.offline_route_cooldown_opportunity_v1 import (
    OfflineRouteCooldownResourceV1,
    RouteCooldownOpportunityV1,
)
from o2o_dps.offline_route_native_case_v1 import (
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
from o2o_dps.sim_bridge import ActionRef
from o2o_dps.sim_bridge_dynamic_v2 import (
    DynamicAttackabilityEventV2,
    DynamicEffectiveArmorEventV2,
)
from o2o_dps.sim_bridge_dynamic_v4 import (
    DynamicTargetHealthV4,
    DynamicTargetSemanticsConfigV4,
)
from o2o_dps.upper_kara_responsive_incantagos_case_v1 import (
    SCHEMA as RESPONSIVE_SCHEMA,
    STATUS as RESPONSIVE_STATUS,
    CompiledResponsiveIncantagosCaseV1,
)
from scripts.development_d900_route_d6_authority_v1 import (
    KOTS,
    KOTS_RESOURCE_ID,
    KOTS_SCHEDULE_ID,
    OBSERVED_INTER_WAVE_GAP_MS,
    PREDECESSOR_SOURCE_HORIZON_MS,
    PREDECESSOR_WAVE_ID,
    ROUTE_HORIZON_MS,
    ROUTE_PROGRAM_ID,
    SUCCESSOR_SOURCE_HORIZON_MS,
    SUCCESSOR_SOURCE_START_MS,
    SUCCESSOR_WAVE_ID,
    serialize_native_route_case_v1,
)


FURY = "0x0000000000576754"
MAGE = "Player-1-MAGE"
ROGUE = "Player-1-ROGUE"
PRIEST = "Player-1-PRIEST"
BLOODTHIRST = ActionRef(spell_id=23894)


def _receipt(wave_id: str) -> dict:
    return {
        "schema": RESPONSIVE_SCHEMA,
        "status": RESPONSIVE_STATUS,
        "source": {
            "instance_id": "d900a97b-b53e-4444-943b-3e0f2be8d477",
            "encounter_id": f"encounter::{wave_id}",
            "wave_id": wave_id,
            "focal_player_guid": FURY,
            "source_membership_evidence": {
                "heldout_performance_evidence_eligible": False,
                "comparison_authorized": False,
                "model_training_held_out": False,
                "split": "TRAIN",
                "stage5_content_sha256": "a" * 64,
                "component_id": "d900-component",
            },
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
    duration_ms: int,
    actors: tuple[dict, ...],
) -> CompiledResponsiveIncantagosCaseV1:
    health = tuple(
        DynamicTargetHealthV4(index, 10_000 + index, 9_000 + index)
        for index in range(len(target_guids))
    )
    config = DynamicTargetSemanticsConfigV4(
        target_health=health,
        idle_advance_horizon_ms=duration_ms,
        background_damage_events=(),
        attackability_events=tuple(
            DynamicAttackabilityEventV2(index, 0, index, True)
            for index in range(len(target_guids))
        ),
        effective_armor_events=tuple(
            DynamicEffectiveArmorEventV2(index, 0, index, 3_100 + index)
            for index in range(len(target_guids))
        ),
        retarget_mode="NEXT_ALIVE_CYCLIC",
    )
    actor_rows = tuple(deepcopy(row) for row in actors)
    introductions = {guid: 0 for guid in target_guids}
    return CompiledResponsiveIncantagosCaseV1(
        request=_request(target_guids, duration_ms),
        dynamic_config=config,
        runtime=DynamicTeamRuntimeV1(
            actors=actor_rows,
            target_health_by_guid={
                guid: health[index].current_health
                for index, guid in enumerate(target_guids)
            },
            target_introduced_at_ms_by_guid=introductions,
        ),
        native_target_guids=target_guids,
        target_introduced_at_ms_by_guid=introductions,
        actors=actor_rows,
        candidate_player_guid=FURY,
        teammate_player_guids=tuple(
            row["player_guid"] for row in actor_rows if row["player_guid"] != FURY
        ),
        team_only_sidecar=(),
        receipt=_receipt(wave_id),
    )


def _program(program_id: str, *, at_ms: int = 0) -> SearchedWaveProgramV1:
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
                at_or_after_ms=at_ms,
                max_lateness_ms=500,
                proposal_source="TEST",
                action_key="warrior.bloodthirst",
                action_ref=BLOODTHIRST,
                lane=LANE_GCD,
                target=SearchedWaveTargetV1(
                    SearchedWaveTargetKindV1.INDEX, 0
                ),
                guard=None,
            ),
        ),
        tail_gcd_priority=("warrior.bloodthirst",),
        tail_queue_priority=(),
        tail_off_gcd_once=(),
    )


def _compiled_and_authority():
    first_actors = (
        {"player_guid": FURY, "class": "WARRIOR", "spec_key": "FURY"},
        {"player_guid": MAGE, "class": "MAGE", "spec_key": "FIRE"},
        {"player_guid": ROGUE, "class": "ROGUE", "spec_key": "COMBAT"},
    )
    second_actors = (
        first_actors[0],
        first_actors[1],
        {"player_guid": PRIEST, "class": "PRIEST", "spec_key": "SHADOW"},
    )
    resource = OfflineRouteCooldownResourceV1(
        resource_id=KOTS_RESOURCE_ID,
        opportunities=(
            RouteCooldownOpportunityV1(
                opportunity_id="d900-wave69-kots-4515-4765",
                wave_id=PREDECESSOR_WAVE_ID,
                action_ref=KOTS,
                window_start_ms=4_515,
                window_end_ms=4_765,
                guard=ObservableCausalGuardV1(
                    live_target_count_gte=1,
                    false_semantics=SKIP_PLAN,
                ),
            ),
        ),
    )
    route = FrozenResponsiveRouteProgramV1(
        route_program_id=ROUTE_PROGRAM_ID,
        source_refs=("stage5", "d5-searched-185"),
        cells=(
            FrozenResponsiveRouteCellV1(
                wave_id=PREDECESSOR_WAVE_ID,
                searched_program=_program("d900-wave69-d5-searched-185"),
                runtime_binding=OfflineWaveRuntimeBindingV1(
                    runtime_wave_id=PREDECESSOR_WAVE_ID,
                    source_target_guids=("mob-a", "mob-b"),
                    target_indexes=(0, 1),
                ),
            ),
            FrozenResponsiveRouteCellV1(
                wave_id=SUCCESSOR_WAVE_ID,
                searched_program=_program("d900-wave70-pi-d-retention"),
                runtime_binding=OfflineWaveRuntimeBindingV1(
                    runtime_wave_id=SUCCESSOR_WAVE_ID,
                    source_target_guids=("mob-c",),
                    target_indexes=(2,),
                ),
            ),
        ),
        route_owned_action_refs=(KOTS,),
        cooldown_resources=(resource,),
    )
    compiled = compile_responsive_route_native_case_v1(
        _case(
            PREDECESSOR_WAVE_ID,
            ("mob-a", "mob-b"),
            duration_ms=PREDECESSOR_SOURCE_HORIZON_MS,
            actors=first_actors,
        ),
        _case(
            SUCCESSOR_WAVE_ID,
            ("mob-c",),
            duration_ms=SUCCESSOR_SOURCE_HORIZON_MS,
            actors=second_actors,
        ),
        route_program=route,
        second_wave_start_ms=SUCCESSOR_SOURCE_START_MS,
        observed_inter_wave_gap_ms=OBSERVED_INTER_WAVE_GAP_MS,
        horizon_ms=ROUTE_HORIZON_MS,
        initial_fresh_pull_observed=True,
        successor_fresh_pull_observed=True,
    )
    authority = serialize_native_route_case_v1(
        compiled,
        route_cooldown_schedule_id=KOTS_SCHEDULE_ID,
    )
    return compiled, authority


def _candidate_manifest(*, role: str = "SEARCHED", at_ms: int = 125) -> dict:
    program = _program("d900-wave70-candidate-0001", at_ms=at_ms)
    return {
        "candidate_id": program.program_id,
        "behavior_key": program.behavior_key(),
        "role": role,
        "program": program.to_dict(),
    }


def test_restores_the_production_authority_writer_without_losing_runtime_state():
    source, authority = _compiled_and_authority()
    restored = restore_native_route_case_authority_v1(authority)

    assert restored.route_program.to_dict() == source.route_program.to_dict()
    assert restored.case.dynamic_config.to_wire() == source.case.dynamic_config.to_wire()
    assert restored.route_gates.to_wire() == source.route_gates.to_wire()
    assert restored.actor_lifecycle.to_wire() == source.actor_lifecycle.to_wire()
    assert restored.case.runtime.actor_lifecycle == restored.actor_lifecycle
    assert restored.case.runtime.health == {
        "mob-a": 9_000.0,
        "mob-b": 9_001.0,
        "mob-c": 9_000.0,
    }
    assert restored.case.runtime.target_introduced_at_ms_by_guid == {
        "mob-a": 0,
        "mob-b": 0,
        "mob-c": SUCCESSOR_SOURCE_START_MS,
    }
    assert restored.case.runtime.authoritative_target_introduction is True
    assert tuple(row.target_index for row in restored.occurrence_index_registry) == (
        0,
        1,
        2,
    )
    assert tuple(row.target_guid for row in restored.occurrence_index_registry) == (
        "mob-a",
        "mob-b",
        "mob-c",
    )
    assert restored.source_wave_start_offsets_ms == (
        0,
        SUCCESSOR_SOURCE_START_MS,
    )
    assert restored.dependent_wave_start.unlock_time_ms({0: 14_000, 1: 15_531}) == (
        SUCCESSOR_SOURCE_START_MS
    )
    assert restored.route_gates.initial_fresh_pull is True
    assert restored.route_gates.gates[0].successor_fresh_pull is True
    assert restored.route_gates.gates[0].successor_horizon_ms == (
        SUCCESSOR_SOURCE_HORIZON_MS
    )
    assert restored.route_program.route_owned_action_refs == (KOTS,)
    assert restored.route_program.cooldown_resources[0].to_dict() == (
        source.route_program.cooldown_resources[0].to_dict()
    )
    assert restored.native_execution_ready is True


def test_restore_deep_copies_mutable_authority_payloads():
    _, authority = _compiled_and_authority()
    restored = restore_native_route_case_authority_v1(authority)

    authority["actors"][0]["class"] = "MAGE"
    authority["request"]["raid"]["parties"][0]["players"][0]["name"] = "changed"
    authority["compile_receipt"]["native_execution_ready"] = False

    assert restored.case.actors[0]["class"] == "WARRIOR"
    assert restored.case.request["raid"]["parties"][0]["players"][0]["name"] == "Fury"
    assert restored.receipt["native_execution_ready"] is True


def test_successor_substitution_changes_only_the_second_program():
    source, authority = _compiled_and_authority()
    restored = restore_native_route_case_authority_v1(authority)
    manifest = _candidate_manifest()

    lane = substitute_successor_candidate_v1(restored, manifest)

    assert lane is not restored
    assert lane.case is restored.case
    assert lane.receipt is restored.receipt
    assert lane.route_program.cells[0] is restored.route_program.cells[0]
    assert lane.route_program.cells[0].searched_program == (
        source.route_program.cells[0].searched_program
    )
    assert lane.route_program.cells[1].runtime_binding == (
        restored.route_program.cells[1].runtime_binding
    )
    assert lane.route_program.cells[1].searched_program.to_dict() == manifest["program"]
    assert restored.route_program.cells[1].searched_program.program_id == (
        "d900-wave70-pi-d-retention"
    )
    assert lane.route_program.route_owned_action_refs == (KOTS,)
    assert lane.route_program.cooldown_resources == restored.route_program.cooldown_resources
    assert lane.route_program.route_program_id == (
        f"{ROUTE_PROGRAM_ID}::{manifest['candidate_id']}"
    )
    assert lane.route_program.source_refs == (
        *restored.route_program.source_refs,
        manifest["candidate_id"],
    )
    assert lane.occurrence_index_registry == restored.occurrence_index_registry
    assert lane.route_gates == restored.route_gates
    assert lane.actor_lifecycle == restored.actor_lifecycle


@pytest.mark.parametrize("role", ["RETENTION", "SEARCHED"])
def test_substitution_accepts_both_frozen_selection_roles(role: str):
    _, authority = _compiled_and_authority()
    restored = restore_native_route_case_authority_v1(authority)

    lane = substitute_successor_candidate_v1(
        restored, _candidate_manifest(role=role)
    )

    assert lane.route_program.cells[1].searched_program.program_id == (
        "d900-wave70-candidate-0001"
    )


def test_restore_rejects_runtime_target_registry_drift():
    _, authority = _compiled_and_authority()
    authority["runtime_initialization"]["target_health_by_guid"].pop("mob-c")

    with pytest.raises(
        OfflineRouteAuthorityRuntimeV1Error,
        match="target registries differ",
    ):
        restore_native_route_case_authority_v1(authority)


def test_restore_rejects_runtime_binding_join_drift():
    _, authority = _compiled_and_authority()
    binding = authority["route_template"]["cells"][1]["runtime_binding"]
    binding["target_bindings"][0]["runtime_target_index"] = 1

    with pytest.raises(
        OfflineRouteAuthorityRuntimeV1Error,
        match="target_bindings differ",
    ):
        restore_native_route_case_authority_v1(authority)


def test_restore_rejects_noncausal_actor_lifecycle_contract():
    _, authority = _compiled_and_authority()
    authority["actor_lifecycle"]["transition_source"] = "SOURCE_ABSOLUTE_TIME"

    with pytest.raises(
        OfflineRouteAuthorityRuntimeV1Error,
        match="actor lifecycle schema or transition contract differs",
    ):
        restore_native_route_case_authority_v1(authority)


def test_restore_rejects_compile_receipt_that_revokes_native_execution():
    _, authority = _compiled_and_authority()
    authority["compile_receipt"]["native_execution_ready"] = False

    with pytest.raises(
        OfflineRouteAuthorityRuntimeV1Error,
        match="compile receipt is not execution-ready",
    ):
        restore_native_route_case_authority_v1(authority)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (
            lambda manifest: manifest.__setitem__("role", "BASELINE"),
            "role is unsupported",
        ),
        (
            lambda manifest: manifest.__setitem__("candidate_id", "wrong-id"),
            "identity or behavior key differs",
        ),
        (
            lambda manifest: manifest.__setitem__("behavior_key", "wrong-key"),
            "identity or behavior key differs",
        ),
    ],
)
def test_substitution_rejects_manifest_identity_drift(mutate, message: str):
    _, authority = _compiled_and_authority()
    restored = restore_native_route_case_authority_v1(authority)
    manifest = _candidate_manifest()
    mutate(manifest)

    with pytest.raises(OfflineRouteAuthorityRuntimeV1Error, match=message):
        substitute_successor_candidate_v1(restored, manifest)
