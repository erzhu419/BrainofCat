from __future__ import annotations

from types import SimpleNamespace

import pytest

from o2o_dps.offline_route_program_v1 import FrozenResponsiveRouteCellV1
from o2o_dps.offline_wave_policy_v1 import (
    LANE_GCD,
    LANE_OFF_GCD,
    LANE_QUEUE,
    OfflineWaveRuntimeBindingV1,
)
from o2o_dps.offline_wave_searched_program_v1 import (
    SearchedWaveGapBehaviorV1,
    SearchedWaveProgramV1,
    SearchedWaveStepKindV1,
    SearchedWaveStepV1,
    SearchedWaveTargetKindV1,
    SearchedWaveTargetV1,
    searched_wave_program_from_dict_v1,
)
from o2o_dps.sim_bridge import ActionRef
from scripts import development_d900_route_d6_authority_v1 as builder
from scripts import development_offline_route_d6_remote_v1 as remote


def _action(
    step_id: str,
    at_ms: int,
    key: str,
    action: ActionRef,
    lane: str,
    *,
    target_index: int = 0,
    lateness_ms: int = 500,
) -> SearchedWaveStepV1:
    return SearchedWaveStepV1(
        step_id=step_id,
        kind=SearchedWaveStepKindV1.ACTION,
        at_or_after_ms=at_ms,
        max_lateness_ms=lateness_ms,
        proposal_source="TEST_SOURCE",
        action_key=key,
        action_ref=action,
        lane=lane,
        target=(
            SearchedWaveTargetV1(SearchedWaveTargetKindV1.SELF)
            if key == "warrior.bloodrage"
            else SearchedWaveTargetV1(
                SearchedWaveTargetKindV1.INDEX, target_index
            )
        ),
    )


def _program(
    program_id: str,
    source_wave_id: str,
    steps: tuple[SearchedWaveStepV1, ...],
    *,
    off_gcd_tail: tuple[str, ...] = (),
) -> SearchedWaveProgramV1:
    return SearchedWaveProgramV1(
        program_id=program_id,
        parent_program_id=None,
        source_refs=(f"source:{source_wave_id}",),
        applied_edit_ids=(),
        gap_behavior=SearchedWaveGapBehaviorV1.TAIL_FILL_UNTIL_STEP,
        steps=steps,
        tail_gcd_priority=(
            "warrior.execute",
            "warrior.bloodthirst",
            "warrior.whirlwind",
        ),
        tail_queue_priority=(
            "warrior.heroic_strike",
            "warrior.cleave",
        ),
        tail_off_gcd_once=off_gcd_tail,
    )


def _adjacent():
    first_program = _program(
        builder.D5_WINNER_ID,
        builder.PREDECESSOR_WAVE_ID,
        (
            _action(
                "bt",
                0,
                "warrior.bloodthirst",
                ActionRef(spell_id=23_894),
                LANE_GCD,
            ),
            _action(
                "kots",
                4_515,
                "item.kiss_of_the_spider",
                builder.KOTS,
                LANE_OFF_GCD,
                lateness_ms=250,
            ),
            _action(
                "cleave",
                5_015,
                "warrior.cleave",
                ActionRef(spell_id=20_569, tag=1),
                LANE_QUEUE,
            ),
        ),
        off_gcd_tail=("item.kiss_of_the_spider",),
    )
    second_program = _program(
        "wave70-pi-d",
        builder.SUCCESSOR_WAVE_ID,
        (
            _action(
                "charge",
                937,
                "warrior.charge",
                ActionRef(spell_id=11_578),
                LANE_GCD,
            ),
            _action(
                "bt",
                3_422,
                "warrior.bloodthirst",
                ActionRef(spell_id=23_894),
                LANE_GCD,
            ),
            _action(
                "hs",
                5_078,
                "warrior.heroic_strike",
                ActionRef(spell_id=25_286, tag=1),
                LANE_QUEUE,
            ),
            _action(
                "execute",
                5_875,
                "warrior.execute",
                ActionRef(spell_id=20_662),
                LANE_GCD,
            ),
        ),
    )
    first_cell = FrozenResponsiveRouteCellV1(
        wave_id=builder.PREDECESSOR_WAVE_ID,
        searched_program=first_program,
        runtime_binding=OfflineWaveRuntimeBindingV1(
            runtime_wave_id=builder.PREDECESSOR_WAVE_ID,
            source_target_guids=("a", "b", "c"),
            target_indexes=(0, 1, 2),
        ),
    )
    second_cell = FrozenResponsiveRouteCellV1(
        wave_id=builder.SUCCESSOR_WAVE_ID,
        searched_program=second_program,
        runtime_binding=OfflineWaveRuntimeBindingV1(
            runtime_wave_id=builder.SUCCESSOR_WAVE_ID,
            source_target_guids=("d",),
            target_indexes=(3,),
        ),
    )
    return SimpleNamespace(
        frozen_winner_id=builder.D5_WINNER_ID,
        first_cell=first_cell,
        next_wave=SimpleNamespace(
            cell=second_cell,
            source_policy=SimpleNamespace(policy_id="pi-d-wave70"),
        ),
    )


class _Dynamic:
    def __init__(self, horizon_ms: int, target_count: int = 1):
        self.idle_advance_horizon_ms = horizon_ms
        self.background_damage_events = ()
        self.target_health = tuple(
            SimpleNamespace(current_health=100.0 + index)
            for index in range(target_count)
        )

    def to_wire(self):
        return {
            "schema": "test-dynamic/v1",
            "background_damage_events": [],
            "target_health": [
                {
                    "target_index": index,
                    "maximum_health": row.current_health,
                    "current_health": row.current_health,
                }
                for index, row in enumerate(self.target_health)
            ],
        }


def _responsive(horizon_ms: int, guids: tuple[str, ...]):
    return SimpleNamespace(
        dynamic_config=_Dynamic(horizon_ms, len(guids)),
        native_target_guids=guids,
    )


def _charge_evidence(wave_id: str, *, start_ms: int = 900):
    return {
        "schema": f"{builder.SCHEMA}/successful_fresh_pull_charge_evidence",
        "wave_id": wave_id,
        "player_guid": builder.FOCAL_GUID,
        "charge_spell_id": builder.CHARGE_SPELL_ID,
        "client_start_observed": True,
        "server_go_observed": True,
        "charge_fail_observed": False,
        "same_target_pair_observed": True,
        "successful_charge_observed": True,
        "fresh_pull_observed": True,
        "pair": {
            "start": {
                "elapsed_ms": start_ms,
                "order_key": [0, start_ms, 1],
                "target_guid": "target",
            },
            "go": {
                "elapsed_ms": start_ms + 20,
                "order_key": [0, start_ms + 20, 2],
                "target_guid": "target",
            },
            "start_to_go_ms": 20,
        },
    }


def _charge_transition(event_type: str, elapsed_ms: int, ordinal: int):
    return {
        "trace_index": ordinal,
        "order_key": [0, elapsed_ms, ordinal],
        "state_before": {"wave_elapsed_ms": elapsed_ms},
        "current_event_label": {
            "event_type": event_type,
            "spell": {"id": builder.CHARGE_SPELL_ID, "name": "Charge"},
            "target": {
                "guid": "target-a",
                "voting_enemy_target": True,
            },
            "source_lane": "FRIENDLY_PLAYER",
            "attribution_kind": "DIRECT_FRIENDLY_PLAYER",
            "action": {"phase": event_type},
        },
        "feature_cutoff_is_strict_prefix": True,
        "current_event_present_in_state_before": False,
        "future_outcomes_in_state_before": False,
    }


def _charge_record(wave_id: str, event_types=("START", "GO")):
    transitions = [
        _charge_transition(event_type, 900 + index * 20, index)
        for index, event_type in enumerate(event_types)
    ]
    return {
        "wave": {"wave_id": wave_id},
        "players": [
            {
                "player": {"guid": builder.FOCAL_GUID},
                "prefix_transitions": transitions,
            }
        ],
    }


def _fake_native(route_program):
    native_case = SimpleNamespace(
        request={"encounter": {"targets": [{}, {}, {}, {}]}},
        dynamic_config=_Dynamic(builder.ROUTE_HORIZON_MS, 4),
        native_target_guids=("a", "b", "c", "d"),
        target_introduced_at_ms_by_guid={"a": 0, "b": 0, "c": 0, "d": 25_906},
        actors=(
            {"player_guid": builder.FOCAL_GUID},
            {"player_guid": "teammate"},
        ),
        candidate_player_guid=builder.FOCAL_GUID,
        teammate_player_guids=("teammate",),
        receipt={"schema": "test-responsive/v1"},
    )
    return SimpleNamespace(
        case=native_case,
        native_execution_ready=True,
        route_gates=SimpleNamespace(
            to_wire=lambda: {
                "schema": "o2o_route_death_gates/v1",
                "initial_fresh_pull": True,
                "gates": [
                    {
                        "gate_index": 0,
                        "predecessor_target_indexes": [0, 1, 2],
                        "unlock_target_indexes": [3],
                        "gap_ms": builder.OBSERVED_INTER_WAVE_GAP_MS,
                        "successor_horizon_ms": builder.SUCCESSOR_SOURCE_HORIZON_MS,
                        "successor_fresh_pull": True,
                    }
                ],
            }
        ),
        actor_lifecycle=SimpleNamespace(
            to_wire=lambda: {
                "schema": "dynamic_team_actor_lifecycle/v1",
                "wave_phases": [],
            }
        ),
        occurrence_index_registry=tuple(
            SimpleNamespace(
                to_dict=lambda index=index, guid=guid: {
                    "target_index": index,
                    "target_guid": guid,
                }
            )
            for index, guid in enumerate(("a", "b", "c", "d"))
        ),
        route_program=route_program,
        source_wave_start_offsets_ms=(0, builder.SUCCESSOR_SOURCE_START_MS),
        dependent_wave_start=SimpleNamespace(
            to_dict=lambda: {
                "observed_gap_after_all_dead_ms": builder.OBSERVED_INTER_WAVE_GAP_MS
            }
        ),
        receipt={"native_execution_ready": True},
    )


def test_assembly_freezes_kots_wave69_and_exact_256_successors(monkeypatch):
    calls = {}

    def compile_native(first_case, second_case, **kwargs):
        calls.update(kwargs)
        return _fake_native(kwargs["route_program"])

    monkeypatch.setattr(
        builder, "compile_responsive_route_native_case_v1", compile_native
    )
    authority = builder.assemble_d6_campaign_authority_v1(
        first_case=_responsive(
            builder.PREDECESSOR_SOURCE_HORIZON_MS, ("a", "b", "c")
        ),
        second_case=_responsive(
            builder.SUCCESSOR_SOURCE_HORIZON_MS, ("d",)
        ),
        adjacent_cells=_adjacent(),
        source_timing={
            "predecessor_all_dead_ms": builder.PREDECESSOR_SOURCE_HORIZON_MS,
            "successor_source_start_ms": builder.SUCCESSOR_SOURCE_START_MS,
            "observed_inter_wave_gap_ms": builder.OBSERVED_INTER_WAVE_GAP_MS,
            "successor_source_horizon_ms": builder.SUCCESSOR_SOURCE_HORIZON_MS,
        },
        selection_seed_pairs=remote.SELECTION_PLAN.seed_pairs,
        heldout_seed_pairs=remote.HELDOUT_PLAN.seed_pairs,
        campaign_id=remote.SELECTION_PLAN.campaign_id,
        initial_charge_evidence=_charge_evidence(
            builder.PREDECESSOR_WAVE_ID
        ),
        successor_charge_evidence=_charge_evidence(
            builder.SUCCESSOR_WAVE_ID
        ),
    )

    assert calls["second_wave_start_ms"] == 25_906
    assert calls["observed_inter_wave_gap_ms"] == 10_375
    assert calls["horizon_ms"] == 32_015
    assert calls["initial_fresh_pull_observed"] is True
    assert calls["successor_fresh_pull_observed"] is True
    route = calls["route_program"]
    opportunity = route.cooldown_resources[0].opportunities[0]
    assert route.route_owned_action_refs == (builder.KOTS,)
    assert (opportunity.wave_id, opportunity.window_start_ms, opportunity.window_end_ms) == (
        builder.PREDECESSOR_WAVE_ID,
        4_515,
        4_765,
    )
    assert all(
        not builder._program_has_action_v1(cell.searched_program, builder.KOTS)
        for cell in route.cells
    )

    contract = authority["selection_contract"]
    assert contract["candidate_counts"] == {
        "retention": 1,
        "searched": 256,
        "total": 257,
    }
    assert contract["paired_seed_cohorts"]["selection"] == [
        {"simulator_seed": simulator, "teammate_seed": teammate}
        for simulator, teammate in remote.SELECTION_PLAN.seed_pairs
    ]
    assert contract["paired_seed_cohorts"]["heldout"] == [
        {"simulator_seed": simulator, "teammate_seed": teammate}
        for simulator, teammate in remote.HELDOUT_PLAN.seed_pairs
    ]
    assert all(
        not builder._program_has_action_v1(
            searched_wave_program_from_dict_v1(row["program"]), builder.KOTS
        )
        for row in contract["candidate_manifests"]
    )
    assert authority["native_route_case"]["native_execution_ready"] is True
    assert authority["native_route_case"]["route_gates"][
        "initial_fresh_pull"
    ] is True
    assert authority["native_route_case"]["route_gates"]["gates"][0][
        "successor_fresh_pull"
    ] is True
    assert authority["builder_receipt"]["initial_fresh_pull_observed"] is True
    assert authority["builder_receipt"]["successor_fresh_pull_observed"] is True
    assert authority["builder_receipt"]["heavy_campaign_executed"] is False
    assert remote.validate_campaign_authority_v1(authority) == authority


def test_actual_case_builder_uses_generic_nonboss_resolver_for_n_targets(
    monkeypatch,
):
    calls = []
    monkeypatch.setattr(
        builder,
        "reduce_external_team_wave_record",
        lambda *args, **kwargs: {"reduction": True},
    )
    monkeypatch.setattr(
        builder,
        "audit_upper_kara_target_universe_v1",
        lambda *args, **kwargs: {"audit": True},
    )

    def resolve(encounter, audit):
        calls.append("generic-resolve")
        return {"resolution": True}

    def actionability(resolution):
        calls.append("generic-actionability")
        return {"full_environment_occurrence_ids": ["one", "two"]}

    monkeypatch.setattr(
        builder, "resolve_upper_kara_nonboss_trash_target_universe_v1", resolve
    )
    monkeypatch.setattr(
        builder,
        "build_upper_kara_nonboss_trash_actionability_contract_v1",
        actionability,
    )
    monkeypatch.setattr(
        builder,
        "build_compact_encounter_development_model_v1",
        lambda *args, **kwargs: {"compact": True},
    )

    def compile_generic(compact, contract, request, **kwargs):
        calls.append(("generic-compile", kwargs))
        return "fixed-two-target-case"

    monkeypatch.setattr(
        builder,
        "compile_resolved_nonboss_trash_dynamic_v4_case_v1",
        compile_generic,
    )
    monkeypatch.setattr(
        builder,
        "compile_responsive_trash_case_v1",
        lambda fixed, record, **kwargs: (fixed, record, kwargs),
    )
    result = builder._build_responsive_wave_case_v1(
        stage5_path="remote-stage5.jsonl.gz",
        metadata={"units": {}, "players": {}},
        exact_build={"request": {"player": "exact"}},
        encounter={"encounter_id": "encounter", "duration_ms": 6_109},
        wave_record={"wave": True},
        wave_id="wave",
        source_membership_evidence={"comparison_authorized": False},
    )

    assert calls[:2] == ["generic-resolve", "generic-actionability"]
    kind, kwargs = calls[2]
    assert kind == "generic-compile"
    assert kwargs["selected_armor_by_occurrence_id"] == {
        "one": 1_721,
        "two": 1_721,
    }
    assert kwargs["horizon_ms"] == 6_109
    assert kwargs["attackability_mode"] == builder.OBSERVED_ONSET_UNTIL_SIM_DEATH
    assert result[0] == "fixed-two-target-case"


def test_source_timing_is_derived_and_fails_closed_on_drift():
    first = {
        "route_start_offset_ms": 100,
        "targets": [
            {"death_offset_ms": 9_093},
            {"death_offset_ms": 12_796},
            {"death_offset_ms": 15_531},
        ],
    }
    second = {
        "route_start_offset_ms": 26_006,
        "duration_ms": 6_109,
    }
    assert builder._source_route_timing_v1(first, second) == {
        "predecessor_all_dead_ms": 15_531,
        "successor_source_start_ms": 25_906,
        "observed_inter_wave_gap_ms": 10_375,
        "successor_source_horizon_ms": 6_109,
    }

    second["duration_ms"] = 6_110
    with pytest.raises(builder.D900RouteD6AuthorityV1Error, match="timing drifted"):
        builder._source_route_timing_v1(first, second)


def test_fresh_pull_requires_paired_successful_charge_not_only_start():
    evidence = builder._successful_fresh_pull_charge_evidence_v1(
        _charge_record(builder.PREDECESSOR_WAVE_ID),
        expected_wave_id=builder.PREDECESSOR_WAVE_ID,
    )
    assert evidence["client_start_observed"] is True
    assert evidence["server_go_observed"] is True
    assert evidence["charge_fail_observed"] is False
    assert evidence["pair"]["start_to_go_ms"] == 20

    with pytest.raises(
        builder.D900RouteD6AuthorityV1Error,
        match="START->GO",
    ):
        builder._successful_fresh_pull_charge_evidence_v1(
            _charge_record(builder.PREDECESSOR_WAVE_ID, ("START",)),
            expected_wave_id=builder.PREDECESSOR_WAVE_ID,
        )


def test_fresh_pull_rejects_charge_fail_even_before_later_success():
    with pytest.raises(
        builder.D900RouteD6AuthorityV1Error,
        match="no Charge FAIL",
    ):
        builder._successful_fresh_pull_charge_evidence_v1(
            _charge_record(
                builder.SUCCESSOR_WAVE_ID,
                ("START", "FAIL", "START", "GO"),
            ),
            expected_wave_id=builder.SUCCESSOR_WAVE_ID,
        )
