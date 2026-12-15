from __future__ import annotations

from copy import deepcopy

import pytest

from o2o_dps.offline_route_cell_compile_v1 import (
    OfflineRouteCellCompileV1Error,
    compile_d5_plus_stage5_route_cells_v1,
    compile_stage5_pi_d_searched_route_cell_v1,
)
from o2o_dps.offline_route_program_v1 import FrozenResponsiveRouteProgramV1
from o2o_dps.offline_wave_policy_v1 import OfflineWaveRuntimeBindingV1
from o2o_dps.offline_wave_searched_program_v1 import (
    SearchedWaveGapBehaviorV1,
    SearchedWaveProgramV1,
    SearchedWaveStepKindV1,
    SearchedWaveStepV1,
    SearchedWaveTargetKindV1,
    SearchedWaveTargetV1,
)
from o2o_dps.sim_bridge import ActionRef


PLAYER = "0x0000000000576754"
WAVE_69 = "encounter-69:external-v2-wave:1"
WAVE_70 = "encounter-70:external-v2-wave:1"
TARGET_69 = ("Creature-69-A", "Creature-69-B", "Creature-69-C")
TARGET_70 = "Creature-70-A"


def _transition(
    spell_id: int,
    *,
    elapsed_ms: int,
    serial: int,
    target_guid: str = TARGET_70,
) -> dict[str, object]:
    return {
        "order_key": [70, 1_788_532_200_000 + elapsed_ms, serial, 3, serial],
        "current_event_label": {
            "event_type": "START",
            "learning_role": "OBSERVED_ACTION_LABEL",
            "source_lane": "FRIENDLY_PLAYER",
            "action": {
                "phase": "START",
                "item_id": None,
                "cast_flags": 2,
                "cast_time_ms": 0,
                "channel_time_ms": 0,
            },
            "spell": {"id": spell_id, "name": f"spell-{spell_id}"},
            "target": {
                "guid": target_guid,
                "lane": "HOSTILE_CREATURE",
                "voting_enemy_target": True,
            },
        },
        "state_before": {"wave_elapsed_ms": elapsed_ms},
    }


def _wave_70_record() -> dict[str, object]:
    return {
        "schema": "chronicle_external_team_wave_model_wave/v2",
        "status": "DESCRIPTIVE_NONVOTING_NOT_COMPARISON",
        "wave": {
            "instance_id": "raid-d900",
            "encounter_id": "encounter-70",
            "encounter_ordinal": 70,
            "wave_id": WAVE_70,
            "wave_ordinal": 1,
        },
        "descriptive_outcome": {
            "reconstruction_binding": {
                "window": {
                    "boundary_duration_ms": 4_800,
                    "first_anchor": {
                        "offset_ms": 0,
                        "timestamp_ms": 1_788_532_200_000,
                    },
                    "last_boundary_anchor": {
                        "offset_ms": 4_800,
                        "timestamp_ms": 1_788_532_204_800,
                    },
                }
            }
        },
        "players": [
            {
                "player": {
                    "class": "WARRIOR",
                    "guid": PLAYER,
                    "level": 60,
                    "name": "Expert One",
                    "race": "Tauren",
                },
                "warrior_spec_lane": {
                    "evidence_status": "OBSERVED",
                    "exact_guid_match": True,
                    "fury_or_arms_conflict_free_observation": True,
                    "observed_spec": "Fury",
                },
                "prefix_transitions": [
                    _transition(11578, elapsed_ms=100, serial=1),
                    _transition(23894, elapsed_ms=1_400, serial=2),
                    _transition(25286, elapsed_ms=2_700, serial=3),
                    _transition(20662, elapsed_ms=4_100, serial=4),
                ],
            }
        ],
    }


def _inventory_summary() -> dict[str, object]:
    return {
        "schema": "offline_route_wave_inventory_wave/v1",
        "status": "FOCAL_CONTROLLABLE_START_ACTIONS_OBSERVED",
        "instance_id": "raid-d900",
        "encounter_id": "encounter-70",
        "encounter_ordinal": 70,
        "wave_id": WAVE_70,
        "wave_ordinal": 1,
        "focal": {
            "status": "EXACT_FOCAL_GUID_MATCH",
            "requested_guid": PLAYER,
            "player": {"guid": PLAYER},
            "spec": {"observed_spec": "Fury"},
        },
        "focal_controllable_start_actions": [
            {"at_ms": 100, "action_key": "warrior.charge"},
            {"at_ms": 1_400, "action_key": "warrior.bloodthirst"},
            {"at_ms": 2_700, "action_key": "warrior.heroic_strike"},
            {"at_ms": 4_100, "action_key": "warrior.execute"},
        ],
    }


def _d5_program() -> SearchedWaveProgramV1:
    return SearchedWaveProgramV1(
        program_id="d5-searched-185",
        parent_program_id="d3-combined-001",
        source_refs=(f"chronicle.pi_d::{WAVE_69}", "D5_SEARCH"),
        applied_edit_ids=(),
        gap_behavior=SearchedWaveGapBehaviorV1.TAIL_FILL_UNTIL_STEP,
        steps=(
            SearchedWaveStepV1(
                step_id="d5-step-0",
                kind=SearchedWaveStepKindV1.ACTION,
                at_or_after_ms=0,
                max_lateness_ms=1_000,
                proposal_source="D5_SEARCH",
                action_key="warrior.bloodthirst",
                action_ref=ActionRef(spell_id=23894),
                lane="gcd",
                target=SearchedWaveTargetV1(
                    SearchedWaveTargetKindV1.INDEX, 0
                ),
            ),
        ),
        tail_gcd_priority=("warrior.bloodthirst",),
        tail_queue_priority=("warrior.cleave",),
        tail_off_gcd_once=(),
    )


def _winner_wire() -> dict[str, object]:
    program = _d5_program()
    return {
        "schema": "offline_wave_d5_candidate_panel/v1/candidate",
        "candidate_id": program.program_id,
        "role": "SEARCHED",
        "proposal_arm": "SEARCHED",
        "behavior_key": program.behavior_key(),
        "program": program.to_dict(),
    }


def _d5_binding() -> OfflineWaveRuntimeBindingV1:
    return OfflineWaveRuntimeBindingV1(
        runtime_wave_id=WAVE_69,
        source_target_guids=TARGET_69,
        target_indexes=(0, 1, 2),
    )


def test_compiles_stage5_record_into_independent_pi_d_searched_base() -> None:
    compiled = compile_stage5_pi_d_searched_route_cell_v1(
        _wave_70_record(),
        player_guid=PLAYER.lower(),
        build_segment_ref="build-segment-d900",
        runtime_target_indexes=(3,),
        expected_wave_id=WAVE_70,
        inventory_summary=_inventory_summary(),
    )

    assert compiled.cell.wave_id == WAVE_70
    assert compiled.cell.runtime_binding.target_indexes == (3,)
    assert compiled.inventory_summary_validated is True
    assert compiled.searched_program.parent_program_id is None
    assert compiled.searched_program.source_refs == (
        compiled.source_policy.policy_id,
    )
    assert [step.action_key for step in compiled.searched_program.steps] == [
        "warrior.charge",
        "warrior.bloodthirst",
        "warrior.heroic_strike",
        "warrior.execute",
    ]
    assert compiled.to_dict()["contract"]["cat_fallback_allowed"] is False


def test_compiles_d5_winner_and_next_wave_into_two_route_cells() -> None:
    pair = compile_d5_plus_stage5_route_cells_v1(
        _winner_wire(),
        d5_runtime_binding=_d5_binding(),
        next_team_wave_record=_wave_70_record(),
        next_player_guid=PLAYER,
        next_build_segment_ref="build-segment-d900",
        next_runtime_target_indexes=(3,),
        expected_d5_candidate_id="d5-searched-185",
        expected_next_wave_id=WAVE_70,
        next_inventory_summary=_inventory_summary(),
    )

    assert [cell.wave_id for cell in pair.cells] == [WAVE_69, WAVE_70]
    assert pair.first_cell.searched_program.program_id == "d5-searched-185"
    assert pair.next_wave.searched_program.program_id.startswith(
        "pi-d-searched-base::"
    )
    route = FrozenResponsiveRouteProgramV1(
        route_program_id="d6-wave69-wave70",
        source_refs=("D5_FROZEN_WINNER", "STAGE5_WAVE70_PI_D"),
        cells=pair.cells,
    )
    assert route.to_dict()["contract"]["cat_fallback_allowed"] is False
    assert pair.to_dict()["contract"]["future_wave_fields_visible"] is False


def test_future_outcome_fields_cannot_change_compiled_runtime_behavior() -> None:
    clean = compile_stage5_pi_d_searched_route_cell_v1(
        _wave_70_record(),
        player_guid=PLAYER,
        build_segment_ref="build-segment-d900",
        runtime_target_indexes=(3,),
        inventory_summary=_inventory_summary(),
    )
    polluted_record = deepcopy(_wave_70_record())
    polluted_record["future_wave_outcome"] = {
        "will_clear": True,
        "future_target_health": 0,
    }
    polluted_record["players"][0]["prefix_transitions"][0]["state_before"][
        "future_target_health"
    ] = 0
    polluted_summary = deepcopy(_inventory_summary())
    polluted_summary["future_wave_outcome"] = {"best_action": "warrior.execute"}
    polluted = compile_stage5_pi_d_searched_route_cell_v1(
        polluted_record,
        player_guid=PLAYER,
        build_segment_ref="build-segment-d900",
        runtime_target_indexes=(3,),
        inventory_summary=polluted_summary,
    )

    assert (
        polluted.searched_program.behavior_key()
        == clean.searched_program.behavior_key()
    )
    assert polluted.cell.runtime_binding == clean.cell.runtime_binding


def test_rejects_stale_winner_summary_and_overlapping_route_targets() -> None:
    stale = _winner_wire()
    stale["behavior_key"] = "stale"
    with pytest.raises(OfflineRouteCellCompileV1Error, match="behavior key"):
        compile_d5_plus_stage5_route_cells_v1(
            stale,
            d5_runtime_binding=_d5_binding(),
            next_team_wave_record=_wave_70_record(),
            next_player_guid=PLAYER,
            next_build_segment_ref="build-segment-d900",
            next_runtime_target_indexes=(3,),
        )

    summary = _inventory_summary()
    summary["focal_controllable_start_actions"][1]["at_ms"] = 1_401
    with pytest.raises(OfflineRouteCellCompileV1Error, match="action sequence"):
        compile_stage5_pi_d_searched_route_cell_v1(
            _wave_70_record(),
            player_guid=PLAYER,
            build_segment_ref="build-segment-d900",
            runtime_target_indexes=(3,),
            inventory_summary=summary,
        )

    with pytest.raises(OfflineRouteCellCompileV1Error, match="disjoint"):
        compile_d5_plus_stage5_route_cells_v1(
            _winner_wire(),
            d5_runtime_binding=_d5_binding(),
            next_team_wave_record=_wave_70_record(),
            next_player_guid=PLAYER,
            next_build_segment_ref="build-segment-d900",
            next_runtime_target_indexes=(2,),
        )
