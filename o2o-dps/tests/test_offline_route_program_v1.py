from __future__ import annotations

from dataclasses import replace

import pytest

from o2o_dps.causal_action_program_v1 import ProgramOriginV1
from o2o_dps.causal_guard_v1 import ObservableCausalGuardV1, SKIP_PLAN
from o2o_dps.offline_route_cooldown_opportunity_v1 import (
    OfflineRouteCooldownResourceV1,
    RouteCooldownOpportunityV1,
)
from o2o_dps.offline_route_program_v1 import (
    FrozenResponsiveRouteCellV1,
    FrozenResponsiveRouteProgramV1,
    OfflineRouteProgramV1Error,
    ResponsiveRouteProgramSessionV1,
    build_responsive_route_program_runtime_v1,
    strip_route_owned_actions_v1,
)
from o2o_dps.offline_wave_policy_v1 import LANE_GCD, LANE_OFF_GCD, OfflineWaveRuntimeBindingV1
from o2o_dps.offline_wave_searched_program_v1 import (
    SearchedWaveGapBehaviorV1,
    SearchedWaveProgramV1,
    SearchedWaveStepKindV1,
    SearchedWaveStepV1,
    SearchedWaveTargetKindV1,
    SearchedWaveTargetV1,
)
from o2o_dps.policy_observation_causal_projection_v1 import CausalLiveStateProjectionV1
from o2o_dps.sim_bridge import ActionRef, AvailableAction


BLOODTHIRST = ActionRef(spell_id=23894)
WHIRLWIND = ActionRef(spell_id=1680)
SPIDER = ActionRef(item_id=22954)


def _step(
    step_id: str,
    key: str,
    action: ActionRef,
    *,
    lane: str = LANE_GCD,
    at_ms: int = 0,
) -> SearchedWaveStepV1:
    return SearchedWaveStepV1(
        step_id=step_id,
        kind=SearchedWaveStepKindV1.ACTION,
        at_or_after_ms=at_ms,
        max_lateness_ms=500,
        proposal_source="TEST",
        action_key=key,
        action_ref=action,
        lane=lane,
        target=SearchedWaveTargetV1(SearchedWaveTargetKindV1.INDEX, 0),
        guard=None,
    )


def _program(
    program_id: str,
    action: ActionRef,
    key: str,
    *,
    extra_steps: tuple[SearchedWaveStepV1, ...] = (),
    tail_off_gcd_once: tuple[str, ...] = (),
) -> SearchedWaveProgramV1:
    return SearchedWaveProgramV1(
        program_id=program_id,
        parent_program_id=None,
        source_refs=(f"source:{program_id}",),
        applied_edit_ids=(),
        gap_behavior=SearchedWaveGapBehaviorV1.TAIL_FILL_UNTIL_STEP,
        steps=(_step(f"{program_id}:main", key, action), *extra_steps),
        tail_gcd_priority=(key,),
        tail_queue_priority=(),
        tail_off_gcd_once=tail_off_gcd_once,
    )


def _cell(
    wave_id: str,
    target_index: int,
    target_guid: str,
    program: SearchedWaveProgramV1,
) -> FrozenResponsiveRouteCellV1:
    return FrozenResponsiveRouteCellV1(
        wave_id=wave_id,
        searched_program=program,
        runtime_binding=OfflineWaveRuntimeBindingV1(
            runtime_wave_id=wave_id,
            source_target_guids=(target_guid,),
            target_indexes=(target_index,),
        ),
    )


def _route(
    *,
    first: SearchedWaveProgramV1 | None = None,
    second: SearchedWaveProgramV1 | None = None,
    owned: tuple[ActionRef, ...] = (),
    resources: tuple[OfflineRouteCooldownResourceV1, ...] = (),
) -> FrozenResponsiveRouteProgramV1:
    return FrozenResponsiveRouteProgramV1(
        route_program_id="route-test",
        source_refs=("chronicle-instance",),
        cells=(
            _cell(
                "wave-a",
                0,
                "Creature-A",
                first or _program("program-a", BLOODTHIRST, "warrior.bloodthirst"),
            ),
            _cell(
                "wave-b",
                1,
                "Creature-B",
                second or _program("program-b", WHIRLWIND, "warrior.whirlwind"),
            ),
        ),
        route_owned_action_refs=owned,
        cooldown_resources=resources,
    )


def _observation(
    time_ms: int,
    *,
    first_dead: bool = False,
    first_attackable: bool = True,
    second_dead: bool = False,
    second_attackable: bool = False,
    rage: float = 50.0,
    precombat_active: bool = False,
    precombat_relative_time_ms: int | None = None,
) -> CausalLiveStateProjectionV1:
    precombat: dict[str, object] = {"active": precombat_active}
    if precombat_relative_time_ms is not None:
        precombat["relative_time_ms"] = precombat_relative_time_ms
    return CausalLiveStateProjectionV1(
        state={
            "time_ms": time_ms,
            "target_index": 0 if not first_dead else 1,
            "power": {"type": "rage", "current": rage, "maximum": 100.0},
            "precombat": precombat,
            "dynamic_target_semantics": {
                "targets": [
                    {
                        "target_index": 0,
                        "current_health": 0.0 if first_dead else 100.0,
                        "maximum_health": 100.0,
                        "attackable": first_attackable and not first_dead,
                        "dead": first_dead,
                    },
                    {
                        "target_index": 1,
                        "current_health": 0.0 if second_dead else 100.0,
                        "maximum_health": 100.0,
                        "attackable": second_attackable and not second_dead,
                        "dead": second_dead,
                    },
                ]
            },
        },
        policy_to_simulator_target_index=(0, 1),
        visibility_cutoff_ms=time_ms,
    )


def _available(*actions: ActionRef) -> tuple[AvailableAction, ...]:
    return tuple(
        AvailableAction(
            index=index,
            action=action,
            label=str(action.to_wire()),
            legal=True,
            ready_in_ms=0,
            triggers_gcd=action != SPIDER,
        )
        for index, action in enumerate(actions)
    )


def _receipt(
    kind: str,
    action: ActionRef | None,
    decision_index: int,
) -> tuple[dict[str, object], ...]:
    row: dict[str, object] = {
        "kind": kind,
        "state_time_ms": decision_index + 1,
        "decision_index": decision_index,
    }
    if action is not None:
        row["action"] = action.to_wire()
    return (row,)


def test_route_advances_only_after_visible_death_and_opens_fresh_wave_clock() -> None:
    session = ResponsiveRouteProgramSessionV1(_route())

    first = session(
        _observation(100), _available(BLOODTHIRST, WHIRLWIND)
    )
    assert first.gcd_action == BLOODTHIRST
    session.record_last_execution_receipt_v1(
        first, _receipt("TERMINAL_GCD", BLOODTHIRST, 0)
    )

    gap = session(
        _observation(
            200,
            first_dead=True,
            first_attackable=False,
            second_attackable=False,
        ),
        _available(BLOODTHIRST, WHIRLWIND),
    )
    assert gap.target_index is None
    assert gap.start_attack is False
    assert gap.wait_ms == 100
    session.record_last_execution_receipt_v1(
        gap, _receipt("TERMINAL_WAIT", None, 1)
    )

    second = session(
        _observation(
            500,
            first_dead=True,
            first_attackable=False,
            second_attackable=True,
        ),
        _available(BLOODTHIRST, WHIRLWIND),
    )
    assert second.gcd_action == WHIRLWIND
    # The bridge uses global decision 2; wave B's child proposal is local 0.
    session.record_last_execution_receipt_v1(
        second, _receipt("TERMINAL_GCD", WHIRLWIND, 2)
    )

    assert session.completed_wave_ids == ("wave-a",)
    assert session.active_wave_id == "wave-b"
    assert session.wave_sessions[0].committed_step_ids == ("program-a:main",)
    assert session.wave_sessions[1].committed_step_ids == ("program-b:main",)
    assert session.domain_fallback_calls == 0
    assert any(
        row["kind"] == "ROUTE_WAVE_COMPLETED"
        and row["wave_id"] == "wave-a"
        for row in session.audit_events
    )


def test_future_active_target_does_not_preempt_current_wave() -> None:
    session = ResponsiveRouteProgramSessionV1(_route())

    decision = session(
        _observation(0, first_attackable=True, second_attackable=True),
        _available(BLOODTHIRST, WHIRLWIND),
    )

    assert decision.gcd_action == BLOODTHIRST
    assert session.active_wave_id == "wave-a"


def test_feedback_fragment_roundtrip_and_route_receipt_progression() -> None:
    from o2o_dps.offline_wave_feedback_fragments_v1 import (
        FeedbackFragmentV1, FragmentWaveProgramV1, GuardedActionV1,
    )
    from o2o_dps.offline_route_authority_runtime_v1 import _route_program_from_wire_v1
    from o2o_dps.offline_route_program_v1 import route_wave_behavior_key_v1

    opener = FeedbackFragmentV1(
        fragment_id="open-ww", source_refs=("confirmed-offline",),
        gcd_rules=(GuardedActionV1(WHIRLWIND),),
        accepted_gcd_limit=1, max_elapsed_ms=1500,
    )
    tail = FeedbackFragmentV1(
        fragment_id="reserve-bt", source_refs=("source-branch",),
        gcd_rules=(GuardedActionV1(BLOODTHIRST),),
        accepted_gcd_limit=1, max_elapsed_ms=5000,
    )
    program = FragmentWaveProgramV1(
        program_id="fragment-child", fragments=(opener,), tail=tail,
        source_refs=("test",),
    )
    route = _route(second=program)
    restored = _route_program_from_wire_v1(route.to_dict())
    assert restored == route
    assert route_wave_behavior_key_v1(program) == program.behavior_key()
    session = ResponsiveRouteProgramSessionV1(restored)
    state = _observation(100, first_dead=True, first_attackable=False, second_attackable=True)
    decision = session(state, _available(WHIRLWIND, BLOODTHIRST))
    assert decision.gcd_action == WHIRLWIND
    session.record_last_execution_receipt_v1(decision, _receipt("TERMINAL_GCD", WHIRLWIND, 0))
    next_decision = session(
        _observation(1600, first_dead=True, first_attackable=False, second_attackable=True),
        _available(WHIRLWIND, BLOODTHIRST),
    )
    assert next_decision.gcd_action == BLOODTHIRST


def test_route_cell_state_uses_simulator_indexes_from_noncontiguous_policy_map() -> None:
    route = FrozenResponsiveRouteProgramV1(
        route_program_id="noncontiguous-route-test",
        source_refs=("chronicle-instance",),
        cells=(
            _cell(
                "wave-a",
                0,
                "Creature-A",
                _program("program-a", BLOODTHIRST, "warrior.bloodthirst"),
            ),
            _cell(
                "wave-b",
                1,
                "Creature-B",
                _program("program-b", WHIRLWIND, "warrior.whirlwind"),
            ),
            _cell(
                "wave-c",
                2,
                "Creature-C",
                _program("program-c", WHIRLWIND, "warrior.whirlwind"),
            ),
        ),
    )
    session = ResponsiveRouteProgramSessionV1(route)
    observation = CausalLiveStateProjectionV1(
        state={
            "time_ms": 100,
            "target_index": 1,
            "power": {"type": "rage", "current": 50.0, "maximum": 100.0},
            "precombat": {"active": False},
            "dynamic_target_semantics": {
                "targets": [
                    {
                        "target_index": 0,
                        "current_health": 0.0,
                        "maximum_health": 100.0,
                        "attackable": False,
                        "dead": True,
                    },
                    {
                        "target_index": 1,
                        "current_health": 100.0,
                        "maximum_health": 100.0,
                        "attackable": True,
                        "dead": False,
                    },
                ]
            },
        },
        policy_to_simulator_target_index=(0, 2),
        visibility_cutoff_ms=100,
    )

    decision = session(observation, _available(BLOODTHIRST, WHIRLWIND))

    assert session.completed_wave_ids == ("wave-a",)
    assert session.active_wave_id == "wave-b"
    assert decision.wait_ms == 100
    assert decision.gcd_action is None


def test_route_owned_resource_is_stripped_from_step_and_tail() -> None:
    source = _program(
        "source-a",
        BLOODTHIRST,
        "warrior.bloodthirst",
        extra_steps=(
            _step(
                "spider",
                "item.kiss_of_the_spider",
                SPIDER,
                lane=LANE_OFF_GCD,
                at_ms=100,
            ),
        ),
        tail_off_gcd_once=("item.kiss_of_the_spider",),
    )

    compiled = strip_route_owned_actions_v1(
        source, (SPIDER,), new_program_id="source-a-route-owned"
    )

    assert [step.step_id for step in compiled.steps] == ["source-a:main"]
    assert compiled.tail_off_gcd_once == ()
    assert compiled.parent_program_id == source.program_id
    assert compiled.applied_edit_ids == source.applied_edit_ids
    assert "ROUTE_RESOURCE_OWNER_STRIP" in compiled.source_refs


def test_unstripped_route_resource_is_rejected() -> None:
    unstripped = _program(
        "source-a",
        BLOODTHIRST,
        "warrior.bloodthirst",
        extra_steps=(
            _step(
                "spider", "item.kiss_of_the_spider", SPIDER, lane=LANE_OFF_GCD
            ),
        ),
    )

    with pytest.raises(OfflineRouteProgramV1Error, match="route-owned"):
        _route(first=unstripped, owned=(SPIDER,))


def test_route_cooldown_preempts_wave_program_and_commits_from_native_receipt() -> None:
    guard = ObservableCausalGuardV1(
        action_ready=SPIDER,
        false_semantics=SKIP_PLAN,
    )
    resource = OfflineRouteCooldownResourceV1(
        resource_id="item.kiss_of_the_spider",
        opportunities=(
            RouteCooldownOpportunityV1(
                opportunity_id="spider-wave-a",
                wave_id="wave-a",
                action_ref=SPIDER,
                window_start_ms=0,
                window_end_ms=500,
                guard=guard,
            ),
        ),
    )
    session = ResponsiveRouteProgramSessionV1(
        _route(owned=(SPIDER,), resources=(resource,)),
        cooldown_sessions=(resource.open_session(),),
    )

    decision = session(
        _observation(0), _available(SPIDER, BLOODTHIRST, WHIRLWIND)
    )
    assert [prefix.action for prefix in decision.optional_off_gcd_prefixes] == [
        SPIDER
    ]
    session.record_last_execution_receipt_v1(
        decision, _receipt("OPTIONAL_OFF_GCD_EXECUTED", SPIDER, 0)
    )
    followup = session(
        _observation(1), _available(SPIDER, BLOODTHIRST, WHIRLWIND)
    )
    assert followup.gcd_action == BLOODTHIRST


def test_first_wave_precombat_cooldown_uses_visible_relative_clock() -> None:
    guard = ObservableCausalGuardV1(
        action_ready=SPIDER,
        false_semantics=SKIP_PLAN,
    )
    resource = OfflineRouteCooldownResourceV1(
        resource_id="item.kiss_of_the_spider",
        opportunities=(
            RouteCooldownOpportunityV1(
                "prepull-spider", "wave-a", SPIDER, -1_500, -500, guard
            ),
        ),
    )
    cooldown_session = resource.open_session()
    session = ResponsiveRouteProgramSessionV1(
        _route(owned=(SPIDER,), resources=(resource,)),
        cooldown_sessions=(cooldown_session,),
    )

    decision = session(
        _observation(
            0,
            first_attackable=False,
            precombat_active=True,
            precombat_relative_time_ms=-1_000,
        ),
        _available(SPIDER, BLOODTHIRST, WHIRLWIND),
    )

    assert [prefix.action for prefix in decision.optional_off_gcd_prefixes] == [
        SPIDER
    ]
    session.record_last_execution_receipt_v1(
        decision, _receipt("OPTIONAL_OFF_GCD_EXECUTED", SPIDER, 0)
    )
    assert cooldown_session.committed_opportunity_id == "prepull-spider"


def test_precombat_without_relative_clock_waits_without_guessing() -> None:
    guard = ObservableCausalGuardV1(
        action_ready=SPIDER,
        false_semantics=SKIP_PLAN,
    )
    resource = OfflineRouteCooldownResourceV1(
        resource_id="item.kiss_of_the_spider",
        opportunities=(
            RouteCooldownOpportunityV1(
                "prepull-spider", "wave-a", SPIDER, -1_500, -500, guard
            ),
        ),
    )
    cooldown_session = resource.open_session()
    session = ResponsiveRouteProgramSessionV1(
        _route(owned=(SPIDER,), resources=(resource,)),
        cooldown_sessions=(cooldown_session,),
    )

    decision = session(
        _observation(
            0,
            first_attackable=False,
            precombat_active=True,
        ),
        _available(SPIDER, BLOODTHIRST, WHIRLWIND),
    )

    assert decision.wait_ms == 100
    assert cooldown_session.audit_events == ()


def test_route_session_requires_one_session_per_frozen_resource() -> None:
    resource = OfflineRouteCooldownResourceV1.no_use(
        "item.kiss_of_the_spider"
    )
    route = _route(owned=(SPIDER,), resources=(resource,))

    with pytest.raises(ValueError, match="session count"):
        ResponsiveRouteProgramSessionV1(route)


def test_route_session_rejects_a_different_resource_with_the_same_protocol() -> None:
    frozen = OfflineRouteCooldownResourceV1.no_use(
        "item.kiss_of_the_spider"
    )
    wrong = OfflineRouteCooldownResourceV1.no_use("warrior.death_wish")
    route = _route(owned=(SPIDER,), resources=(frozen,))

    with pytest.raises(ValueError, match="resource/order"):
        ResponsiveRouteProgramSessionV1(
            route,
            cooldown_sessions=(wrong.open_session(),),
        )


def test_builder_opens_fresh_route_and_resource_sessions() -> None:
    guard = ObservableCausalGuardV1(
        action_ready=SPIDER,
        false_semantics=SKIP_PLAN,
    )
    resource = OfflineRouteCooldownResourceV1(
        resource_id="item.kiss_of_the_spider",
        opportunities=(
            RouteCooldownOpportunityV1(
                "use-b", "wave-b", SPIDER, 0, 100, guard
            ),
        ),
    )
    route = _route(owned=(SPIDER,), resources=(resource,))

    program, binding = build_responsive_route_program_runtime_v1(route)

    assert program.origin is ProgramOriginV1.SEARCHED_REACTIVE
    assert binding.open_session() is not binding.open_session()
    assert route.to_dict()["contract"]["cat_fallback_allowed"] is False


def test_route_rejects_overlapping_target_ownership() -> None:
    route = _route()
    overlapping = replace(
        route.cells[1],
        runtime_binding=OfflineWaveRuntimeBindingV1(
            runtime_wave_id="wave-b",
            source_target_guids=("Creature-B",),
            target_indexes=(0,),
        ),
    )

    with pytest.raises(ValueError, match="disjoint target"):
        replace(route, cells=(route.cells[0], overlapping))


def test_cooldown_opportunity_must_follow_route_order() -> None:
    guard = ObservableCausalGuardV1(
        action_ready=SPIDER,
        false_semantics=SKIP_PLAN,
    )
    resource = OfflineRouteCooldownResourceV1(
        resource_id="item.kiss_of_the_spider",
        opportunities=(
            RouteCooldownOpportunityV1("late", "wave-b", SPIDER, 0, 100, guard),
            RouteCooldownOpportunityV1("back", "wave-a", SPIDER, 0, 100, guard),
        ),
    )

    with pytest.raises(ValueError, match="route and window order"):
        _route(owned=(SPIDER,), resources=(resource,))


def test_one_action_cannot_have_two_route_cooldown_resource_owners() -> None:
    guard = ObservableCausalGuardV1(
        action_ready=SPIDER,
        false_semantics=SKIP_PLAN,
    )
    first = OfflineRouteCooldownResourceV1(
        resource_id="first-resource",
        opportunities=(
            RouteCooldownOpportunityV1(
                "first-use", "wave-a", SPIDER, 0, 100, guard
            ),
        ),
    )
    second = OfflineRouteCooldownResourceV1(
        resource_id="second-resource",
        opportunities=(
            RouteCooldownOpportunityV1(
                "second-use", "wave-b", SPIDER, 0, 100, guard
            ),
        ),
    )

    with pytest.raises(OfflineRouteProgramV1Error, match="multiple route"):
        _route(owned=(SPIDER,), resources=(first, second))
