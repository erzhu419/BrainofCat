from __future__ import annotations

from dataclasses import asdict, replace
from types import SimpleNamespace
import unittest

import pytest

from o2o_dps.continuous_route_replay_v1 import (
    ContinuousRouteReplayOutcomeV1,
    ContinuousRouteReplayStatusV1,
    ContinuousRouteReplayV1Error,
    ExplicitPerSeedRouteStartResolverV1,
    ExpectedAcceptedCooldownUseV1,
    FrozenContinuousRouteCellV1,
    FrozenContinuousRouteLaneV1,
    NativeContinuousRouteReplayV1,
    build_explicit_route_start_resolver_v1,
    build_frozen_burst_route_lane_v1,
    evaluate_continuous_held_out_route_v1,
    paired_route_timing_observation_from_outcomes_v1,
)
from o2o_dps.raid_cooldown_schedule_v1 import (
    TRASH,
    CooldownPackageAssignmentV1,
    CooldownPackageV1,
    CooldownUseV1,
    EncounterCooldownCellV1,
    RaidCooldownScheduleV1,
    allocate_raid_cooldown_packages_v1,
)
from o2o_dps.route_timing_calibration_v1 import (
    DownstreamStartShiftBoundsV1,
    RouteTimingShiftProfileV1,
)
from o2o_dps.sim_bridge import ActionRef, ActResult, AvailableAction, BackgroundDamageEventV1
from o2o_dps.cat_warrior_evil_policy_v1 import WarriorEvilProfileV1
from o2o_dps.track_a_capability_parity_receipt_v1 import TrackACapabilityParityReceiptV1
from o2o_dps.track_a_historical_build_v1 import TrackATargetV1, build_track_a_historical_v1
from o2o_dps.track_a_native_capabilities_v1 import TrackAPressSessionV1
from o2o_dps.sim_bridge_dynamic_v4 import SimulatorBridgeDynamicV4
from o2o_dps.track_a_native_regression_v1 import _smoke_encounter, _BRIDGE, _ROOT
from o2o_dps.track_a_mvp_scenarios_v1 import CausalMEOccurrenceQueueV1, compile_causal_me_triggers
from o2o_dps.trinket_cooldowns_v1 import TRINKET_CLOCKS
from o2o_dps.sim_bridge_dynamic_v6 import (
    RouteDeathGateConfigV1, RouteDeathGateV1, SimulatorBridgeDynamicV6,
    ROUTE_GATE_APPLIED, ROUTE_GATE_WAITING, RouteDeathGateTransitionReceiptV1,
)
from o2o_dps.upper_kara_burst_route_train_eval_v1 import (
    FrozenBurstRoutePlanV1,
    FrozenEncounterActionTableV1,
)
from o2o_dps.upper_kara_wave_local_search_contract_v1 import (
    ObservedTargetStateV1,
)
from o2o_dps.upper_kara_wave_target_gate_v1 import (
    ReactiveBossAddsTargetGateV1,
)
from o2o_dps.wave_action_schedule_v1 import EquipmentAction, ScheduledActionPlan
from o2o_dps.wave_cooldown_package_measurement_v1 import CooldownActionBindingV1


DW = ActionRef(spell_id=12_328)
BT = ActionRef(spell_id=23_894)
BERSERKER_STANCE = ActionRef(spell_id=2_458)
DIGEST = "continuous-route-fixture"


def _binding() -> CooldownActionBindingV1:
    return CooldownActionBindingV1(
        action=DW,
        resource_id="warrior.death_wish",
        cooldown_group="death_wish",
        cooldown_ms=180_000,
        action_kind="SPELL",
    )


def _cell_one(*, expected: bool = True, cast_dw: bool = True):
    uses = (
        ExpectedAcceptedCooldownUseV1(
            encounter_id="wave-1",
            resource_id="warrior.death_wish",
            action=DW,
            cooldown_ms=180_000,
            earliest_route_time_ms=10,
            latest_route_time_ms=10,
        ),
    ) if expected else ()
    return FrozenContinuousRouteCellV1(
        encounter_id="wave-1",
        raid_start_ms=10,
        pull_time_ms=10,
        schedule=(ScheduledActionPlan(
            at_or_after_ms=10,
            off_gcd_actions=(DW,) if cast_dw else (),
            gcd_action=BT,
        ),),
        expected_cooldown_uses=uses,
        package_id="loadout::resources__death_wish" if expected else None,
    )


def _cell_two():
    return FrozenContinuousRouteCellV1(
        encounter_id="wave-2",
        raid_start_ms=100,
        pull_time_ms=10,
        schedule=(ScheduledActionPlan(at_or_after_ms=10, wait_ms=1),),
    )


def _lane(
    *, expected: bool = True, cast_dw: bool = True, lane_id: str = "candidate"
):
    return FrozenContinuousRouteLaneV1(
        lane_id=lane_id,
        cells=(
            _cell_one(expected=expected, cast_dw=cast_dw),
            _cell_two(),
        ),
        static_equipment=(("slot_14", 19_019), ("slot_15", 19_363)),
        talents=(("flurry", 5),),
        training_seeds=(11, 13),
    )


class _Bridge:
    def __init__(
        self,
        *,
        omit_queue=False,
        cooldown_starts=True,
        cooldown_after_accept_ms=180_000,
        damage=100.0,
        digest=DIGEST,
    ):
        self.omit_queue = omit_queue
        self.cooldown_starts = cooldown_starts
        self.cooldown_after_accept_ms = cooldown_after_accept_ms
        self.damage = damage
        self.load_calls = 0
        self.close_calls = 0
        self.cooldowns = {DW: 0, BT: 0}
        self._state = {
            "time_ms": 0,
            "needs_input": True,
            "finished": False,
            "power": {"type": "rage", "current": 80.0, "maximum": 100.0},
            "stance": "BERSERKER",
            "gcd_remaining_ms": 0,
            "mh_swing_remaining_ms": 1_000,
            "mh_swing_duration_ms": 2_600,
            "oh_swing_remaining_ms": 500,
            "swing_queue": {"kind": "NONE", "status": "NONE"},
            "current_cast": None,
            "auras": [{
                "label": "Berserker Stance",
                "action": BERSERKER_STANCE.to_wire(),
                "stacks": 0,
                "remaining_ms": -1,
            }],
            "autoattack_active": True,
            "damage_done": 0.0,
            "dynamic_team_background": {
                "environment_generation": 7,
                "config_digest": digest,
                "simulated_damage_applied": 0.0,
            },
            "dynamic_target_semantics": {
                "environment_generation": 7,
                "config_digest": digest,
            },
        }

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close_calls += 1
        return False

    def load(self, seed):
        self.load_calls += 1
        return SimpleNamespace(state=self.state())

    def state(self):
        state = {
            **self._state,
            "power": dict(self._state["power"]),
            "auras": [dict(row) for row in self._state["auras"]],
            "dynamic_team_background": dict(
                self._state["dynamic_team_background"]
            ),
            "dynamic_target_semantics": dict(
                self._state["dynamic_target_semantics"]
            ),
        }
        if self.omit_queue:
            state.pop("swing_queue", None)
        else:
            state["swing_queue"] = dict(self._state["swing_queue"])
        return state

    def actions(self):
        return [
            AvailableAction(
                index=0,
                action=DW,
                label="Death Wish",
                legal=self.cooldowns[DW] == 0,
                ready_in_ms=self.cooldowns[DW],
                triggers_gcd=False,
                cooldown_duration_ms=180_000,
            ),
            AvailableAction(
                index=1,
                action=BT,
                label="Bloodthirst",
                legal=self.cooldowns[BT] == 0,
                ready_in_ms=self.cooldowns[BT],
                triggers_gcd=True,
                result_bearing=True,
                cooldown_duration_ms=6_000,
            ),
        ]

    def wait(self, wait_ms):
        before = self._state["time_ms"]
        self._advance_time(wait_ms)
        if wait_ms == 1 and before >= 80:
            self._state["finished"] = True
            self._state["needs_input"] = False
        return self.state()

    def advance(self):
        self._state["needs_input"] = True
        return self.state()

    def act(self, action, *, attempt_id=None):
        if action == DW:
            if self.cooldowns[DW] != 0:
                raise RuntimeError("Death Wish is on cooldown")
            if self.cooldown_starts:
                self.cooldowns[DW] = self.cooldown_after_accept_ms
            self._state["auras"].append({
                "label": "Death Wish",
                "action": DW.to_wire(),
                "stacks": 1,
                "remaining_ms": 30_000,
            })
            consumes = False
        elif action == BT:
            self.cooldowns[BT] = 6_000
            self._state["power"]["current"] = 60.0
            self._state["gcd_remaining_ms"] = 1_500
            self._state["mh_swing_remaining_ms"] = 900
            self._state["oh_swing_remaining_ms"] = 400
            self._state["swing_queue"] = {
                "kind": "CLEAVE",
                "status": "PENDING",
            }
            self._state["damage_done"] = self.damage
            self._state["dynamic_team_background"][
                "simulated_damage_applied"
            ] = self.damage
            consumes = True
        else:
            raise RuntimeError("unknown action")
        return ActResult(
            casted=True,
            consumes_decision=consumes,
            finished=False,
            needs_input=True,
            state=self.state(),
        )

    def _advance_time(self, duration):
        self._state["time_ms"] += duration
        self._state["gcd_remaining_ms"] = max(
            0, self._state["gcd_remaining_ms"] - duration
        )
        self._state["mh_swing_remaining_ms"] = max(
            0, self._state["mh_swing_remaining_ms"] - duration
        )
        if self._state["oh_swing_remaining_ms"] is not None:
            self._state["oh_swing_remaining_ms"] = max(
                0, self._state["oh_swing_remaining_ms"] - duration
            )
        for action in self.cooldowns:
            self.cooldowns[action] = max(0, self.cooldowns[action] - duration)
        for aura in self._state["auras"]:
            if aura["remaining_ms"] >= 0:
                aura["remaining_ms"] = max(0, aura["remaining_ms"] - duration)


class _ReactiveTargetBridge(_Bridge):
    """Small continuous-route fixture with two causally observed add waves."""

    def __init__(self, *, incomplete_observation=False):
        super().__init__()
        self.incomplete_observation = incomplete_observation
        self.target_history = []
        self._state["target_index"] = 0
        self._refresh_observations()

    def set_target(self, target_index):
        self._state["target_index"] = target_index
        self.target_history.append(target_index)
        return SimpleNamespace(
            target_index=target_index,
            state=self.state(),
        )

    def _advance_time(self, duration):
        super()._advance_time(duration)
        self._refresh_observations()

    def _refresh_observations(self):
        now = self._state["time_ms"]
        boss = ObservedTargetStateV1(True, True, False)
        if now < 15:
            add_one = ObservedTargetStateV1(False, False, False)
            add_two = ObservedTargetStateV1(False, False, False)
        elif now < 20:
            add_one = ObservedTargetStateV1(True, True, False)
            add_two = ObservedTargetStateV1(False, False, False)
        elif now < 25:
            add_one = ObservedTargetStateV1(True, False, True)
            add_two = ObservedTargetStateV1(False, False, False)
        else:
            add_one = ObservedTargetStateV1(True, False, True)
            add_two = ObservedTargetStateV1(True, True, False)
        observations = {0: boss, 1: add_one, 2: add_two}
        if self.incomplete_observation:
            observations.pop(2)
        self._state["boss_add_observations"] = observations


def _reactive_target_gate():
    return ReactiveBossAddsTargetGateV1(
        boss_target_index=0,
        add_target_indexes=(1, 2),
        observation_provider=lambda state: state["boss_add_observations"],
    )


def _reactive_target_lane():
    return FrozenContinuousRouteLaneV1(
        lane_id="reactive-targets",
        cells=(FrozenContinuousRouteCellV1(
            encounter_id="boss",
            raid_start_ms=10,
            pull_time_ms=10,
            schedule=(
                ScheduledActionPlan(
                    at_or_after_ms=10, target_index=0, wait_ms=5
                ),
                ScheduledActionPlan(
                    at_or_after_ms=15, target_index=1, wait_ms=5
                ),
                ScheduledActionPlan(
                    at_or_after_ms=20, target_index=0, wait_ms=5
                ),
                ScheduledActionPlan(
                    at_or_after_ms=25, target_index=2, wait_ms=1
                ),
            ),
            target_gate=_reactive_target_gate(),
        ),),
        static_equipment=(("slot_14", 19_019),),
        talents=(("flurry", 5),),
        training_seeds=(11,),
    )


def _native(lane, *, cell_start_resolver=None, **bridge_options):
    bridges = []

    def bridge_factory():
        bridge = _Bridge(**bridge_options)
        bridges.append(bridge)
        return bridge

    replay = NativeContinuousRouteReplayV1(
        bridge_factory,
        lambda bridge, seed: bridge.load(seed),
        lane,
        cooldown_bindings=(_binding(),),
        route_clock_zero_ms=0,
        cell_start_resolver=cell_start_resolver,
    )
    return replay, bridges


class ContinuousRouteReplayV1Tests(unittest.TestCase):
    def test_reactive_gate_reenters_adds_inside_one_continuous_boss_cell(self):
        lane = _reactive_target_lane()
        bridges = []

        def bridge_factory():
            bridge = _ReactiveTargetBridge()
            bridges.append(bridge)
            return bridge

        replay = NativeContinuousRouteReplayV1(
            bridge_factory,
            lambda bridge, seed: bridge.load(seed),
            lane,
            cooldown_bindings=(_binding(),),
            route_clock_zero_ms=0,
        )
        outcome = replay.replay(101)

        self.assertEqual(ContinuousRouteReplayStatusV1.FRONTIER, outcome.status)
        # Every switch was accepted by the live gate: boss -> first add -> boss
        # -> later add.  The final add selection proves non-monotone re-entry.
        self.assertEqual([0, 1, 0, 2], bridges[0].target_history)
        self.assertEqual(2, outcome.final_state["target_index"])

    def test_reactive_gate_incomplete_current_observation_fails_closed(self):
        lane = _reactive_target_lane()

        replay = NativeContinuousRouteReplayV1(
            lambda: _ReactiveTargetBridge(incomplete_observation=True),
            lambda bridge, seed: bridge.load(seed),
            lane,
            cooldown_bindings=(_binding(),),
            route_clock_zero_ms=0,
        )
        outcome = replay.replay(101)

        self.assertEqual(ContinuousRouteReplayStatusV1.INVALID, outcome.status)
        self.assertIn(
            "exactly the boss and every declared add target index",
            outcome.invalid_reason,
        )

    def test_builds_candidate_expectation_from_frozen_route_assignment(self):
        use = CooldownUseV1(
            resource_id="warrior.death_wish",
            cooldown_group="death_wish",
            cooldown_ms=180_000,
            use_at_ms=-2,
            action_kind="SPELL",
        )
        package = CooldownPackageV1(
            package_id="loadout::resources__death_wish",
            uses=(use,),
            marginal_value=25.0,
        )
        candidate_table = FrozenEncounterActionTableV1(
            encounter_id="wave-1",
            encounter_kind=TRASH,
            raid_start_ms=12,
            loadout_id="loadout",
            source_kind="PLANNER_SELECTED_RESOURCE_ARM",
            namespaced_package_id=package.package_id,
            source_package_id="resources__death_wish",
            pull_time_ms=10,
            starting_equipment=(("slot_14", 19_019),),
            talents=(("flurry", 5),),
            training_seeds=(11, 13),
            schedule=(ScheduledActionPlan(
                at_or_after_ms=8,
                off_gcd_actions=(DW,),
                gcd_action=BT,
            ),),
        )
        baseline_table = replace(
            candidate_table,
            loadout_id="no-resource",
            source_kind="NO_RESOURCE_NO_POTION_BASELINE",
            namespaced_package_id=None,
            source_package_id=None,
            schedule=(ScheduledActionPlan(at_or_after_ms=10, gcd_action=BT),),
        )
        later_table = replace(
            baseline_table,
            encounter_id="wave-2",
            raid_start_ms=100,
            schedule=(ScheduledActionPlan(at_or_after_ms=10, wait_ms=1),),
        )
        plan = FrozenBurstRoutePlanV1(
            planner_schedule=RaidCooldownScheduleV1(
                assignments=(CooldownPackageAssignmentV1(
                    encounter_id="wave-1",
                    encounter_kind=TRASH,
                    raid_start_ms=12,
                    package=package,
                ),),
                total_marginal_value=25.0,
                boss_independent_groups=("combat_potion",),
            ),
            encounters=(candidate_table, later_table),
            baselines=(baseline_table, later_table),
            persistent_effect_windows=(),
            route_persistent_effects_resolved=True,
        )

        candidate = build_frozen_burst_route_lane_v1(
            plan,
            lane_id="candidate",
            lane="candidate",
            cooldown_bindings=(_binding(),),
        )
        baseline = build_frozen_burst_route_lane_v1(
            plan,
            lane_id="baseline",
            lane="baseline",
            cooldown_bindings=(_binding(),),
        )
        expected = candidate.cells[0].expected_cooldown_uses
        self.assertEqual(1, len(expected))
        self.assertEqual(10, expected[0].earliest_route_time_ms)
        self.assertEqual(10, expected[0].latest_route_time_ms)
        self.assertEqual((), baseline.cells[0].expected_cooldown_uses)
        resolver = build_explicit_route_start_resolver_v1(
            plan,
            candidate,
            expected_route_case_id="upper-kara/route-1/build-a",
            profiles=(RouteTimingShiftProfileV1(
                route_case_id="upper-kara/route-1/build-a",
                source_encounter_id="wave-1",
                package_id=package.package_id,
                route_encounter_ids=("wave-1", "wave-2"),
                downstream=(DownstreamStartShiftBoundsV1(
                    "wave-2", 1, ((101, 0),)
                ),),
            ),),
        )
        self.assertEqual(12, resolver(101, candidate.cells[0]))
        self.assertEqual(100, resolver(101, candidate.cells[1]))

        with self.assertRaisesRegex(ValueError, "zero shifts must also be observed"):
            build_explicit_route_start_resolver_v1(
                plan,
                candidate,
                expected_route_case_id="upper-kara/route-1/build-a",
                profiles=(),
            )

    def test_explicit_profile_resolves_only_recorded_seed_shift(self):
        profile = RouteTimingShiftProfileV1(
            route_case_id="upper-kara/route-1/build-a",
            source_encounter_id="wave-1",
            package_id="loadout::resources__death_wish",
            route_encounter_ids=("wave-1", "wave-2"),
            downstream=(DownstreamStartShiftBoundsV1(
                encounter_id="wave-2",
                route_index=1,
                seed_shifts_ms=((101, -10), (103, -20)),
            ),),
        )
        resolver = ExplicitPerSeedRouteStartResolverV1(
            expected_route_case_id="upper-kara/route-1/build-a",
            route_encounter_ids=("wave-1", "wave-2"),
            baseline_start_ms=(10, 100),
            profiles=(profile,),
        )
        cells = _lane().cells
        self.assertEqual(10, resolver(101, cells[0]))
        self.assertEqual(90, resolver(101, cells[1]))
        self.assertEqual(80, resolver(103, cells[1]))
        with self.assertRaisesRegex(
            ContinuousRouteReplayV1Error, "no explicit paired shift"
        ):
            resolver(107, cells[1])

    def test_edge_dependent_and_multi_package_timing_fail_closed(self):
        route = ("wave-1", "wave-2", "boss")
        edge_dependent = RouteTimingShiftProfileV1(
            route_case_id="route",
            source_encounter_id="wave-1",
            package_id="fast-a",
            route_encounter_ids=route,
            downstream=(
                DownstreamStartShiftBoundsV1("wave-2", 1, ((101, -10),)),
                DownstreamStartShiftBoundsV1("boss", 2, ((101, 0),)),
            ),
        )
        with self.assertRaisesRegex(ValueError, "edge-dependent"):
            ExplicitPerSeedRouteStartResolverV1(
                expected_route_case_id="route",
                route_encounter_ids=route,
                baseline_start_ms=(0, 100, 200),
                profiles=(edge_dependent,),
            )

        first = replace(
            edge_dependent,
            downstream=(
                DownstreamStartShiftBoundsV1("wave-2", 1, ((101, -10),)),
                DownstreamStartShiftBoundsV1("boss", 2, ((101, -10),)),
            ),
        )
        second = RouteTimingShiftProfileV1(
            route_case_id="route",
            source_encounter_id="wave-2",
            package_id="fast-b",
            route_encounter_ids=route,
            downstream=(
                DownstreamStartShiftBoundsV1("boss", 2, ((101, -5),)),
            ),
        )
        with self.assertRaisesRegex(ValueError, "multi-package"):
            ExplicitPerSeedRouteStartResolverV1(
                expected_route_case_id="route",
                route_encounter_ids=route,
                baseline_start_ms=(0, 100, 200),
                profiles=(first, second),
            )

    def test_timing_observation_uses_resolved_pull_starts_and_accepted_package(self):
        candidate_lane = _lane(lane_id="candidate")
        baseline_lane = _lane(
            expected=False,
            cast_dw=False,
            lane_id="baseline",
        )
        candidate, _ = _native(
            candidate_lane,
            cell_start_resolver=lambda seed, cell: (
                90 if cell.encounter_id == "wave-2" else cell.raid_start_ms
            ),
        )
        baseline, _ = _native(baseline_lane)
        candidate_outcome = candidate.replay(101)
        baseline_outcome = baseline.replay(101)
        observation = paired_route_timing_observation_from_outcomes_v1(
            baseline_outcome,
            candidate_outcome,
            route_case_id="upper-kara/route-1/build-a",
            source_encounter_id="wave-1",
            package_id="loadout::resources__death_wish",
        )
        self.assertEqual((10, 100), tuple(
            row.start_ms for row in observation.baseline_starts
        ))
        self.assertEqual((10, 90), tuple(
            row.start_ms for row in observation.candidate_starts
        ))
        missing_accept = replace(
            candidate_outcome,
            cells=(
                replace(
                    candidate_outcome.cells[0],
                    accepted_cooldown_uses=(),
                ),
                candidate_outcome.cells[1],
            ),
        )
        with self.assertRaisesRegex(ValueError, "no actually accepted"):
            paired_route_timing_observation_from_outcomes_v1(
                baseline_outcome,
                missing_accept,
                route_case_id="upper-kara/route-1/build-a",
                source_encounter_id="wave-1",
                package_id="loadout::resources__death_wish",
            )

    def test_one_load_carries_player_state_and_verifies_accepted_cooldown(self):
        replay, bridges = _native(_lane())
        outcome = replay.replay(101)

        self.assertEqual(ContinuousRouteReplayStatusV1.COMPLETE, outcome.status)
        self.assertEqual(1, len(bridges))
        self.assertEqual(1, bridges[0].load_calls)
        self.assertEqual(1, bridges[0].close_calls)
        self.assertEqual(1, len(outcome.accepted_cooldown_uses))
        use = outcome.accepted_cooldown_uses[0]
        self.assertEqual("warrior.death_wish", use.resource_id)
        self.assertEqual(10, use.route_time_ms)
        self.assertEqual(180_000, use.ready_in_ms_after_accept)

        first_exit = outcome.cells[0].exit_state
        second_entry = outcome.cells[1].entry_state
        self.assertEqual(60.0, first_exit.rage_current)
        self.assertEqual(60.0, second_entry.rage_current)
        self.assertEqual({"kind": "CLEAVE", "status": "PENDING"}, second_entry.swing_queue)
        self.assertEqual(310, second_entry.oh_swing_remaining_ms)
        self.assertEqual(
            ["Berserker Stance", "Death Wish"],
            [row["label"] for row in second_entry.self_auras_and_procs],
        )
        death_wish_cd = next(
            row for row in second_entry.cooldowns
            if row["action"] == DW.to_wire()
        )
        self.assertEqual(179_910, death_wish_cd["ready_in_ms"])
        self.assertEqual(
            (("slot_14", 19_019), ("slot_15", 19_363)),
            second_entry.static_equipment,
        )
        self.assertEqual(
            {7}, {row.environment_generation for row in outcome.state_witnesses}
        )

    def test_missing_planned_cooldown_use_fails_closed(self):
        replay, _ = _native(_lane(expected=True, cast_dw=False))
        outcome = replay.replay(101)
        self.assertEqual(ContinuousRouteReplayStatusV1.INVALID, outcome.status)
        self.assertIn("differ from the frozen planner", outcome.invalid_reason)

    def test_unplanned_bound_cooldown_use_fails_closed(self):
        replay, _ = _native(_lane(expected=False, cast_dw=True, lane_id="baseline"))
        outcome = replay.replay(101)
        self.assertEqual(ContinuousRouteReplayStatusV1.INVALID, outcome.status)
        self.assertIn("differ from the frozen planner", outcome.invalid_reason)

    def test_accepted_action_without_native_cooldown_start_fails_closed(self):
        replay, _ = _native(_lane(), cooldown_starts=False)
        outcome = replay.replay(101)
        self.assertEqual(ContinuousRouteReplayStatusV1.INVALID, outcome.status)
        self.assertIn("did not start its full native clock", outcome.invalid_reason)

    def test_short_lock_does_not_count_as_the_planned_long_cooldown(self):
        replay, _ = _native(_lane(), cooldown_after_accept_ms=1_500)
        outcome = replay.replay(101)
        self.assertEqual(ContinuousRouteReplayStatusV1.INVALID, outcome.status)
        self.assertIn("ready_in_ms=1500", outcome.invalid_reason)

    def test_missing_queue_checkpoint_field_fails_closed(self):
        replay, _ = _native(_lane(), omit_queue=True)
        outcome = replay.replay(101)
        self.assertEqual(ContinuousRouteReplayStatusV1.INVALID, outcome.status)
        self.assertIn("swing_queue", outcome.invalid_reason)

    def test_runtime_weapon_swap_is_rejected_before_replay(self):
        with self.assertRaisesRegex(
            ContinuousRouteReplayV1Error, "runtime equipment/weapon swaps"
        ):
            FrozenContinuousRouteCellV1(
                encounter_id="wave-1",
                raid_start_ms=10,
                pull_time_ms=10,
                schedule=(ScheduledActionPlan(
                    at_or_after_ms=10,
                    equipment_action=EquipmentAction(
                        "main_hand", 19_363, True
                    ),
                    wait_ms=1,
                ),),
            )

    def test_paired_eval_uses_terminal_route_damage_and_never_cell_sums(self):
        candidate_lane = _lane(lane_id="candidate")
        baseline_lane = _lane(
            expected=False,
            cast_dw=False,
            lane_id="baseline",
        )
        candidate, candidate_bridges = _native(
            candidate_lane, damage=250.0
        )
        baseline, baseline_bridges = _native(
            baseline_lane, damage=200.0
        )

        result = evaluate_continuous_held_out_route_v1(
            candidate,
            baseline,
            evaluation_seeds=(101, 103),
        )
        self.assertEqual(
            "COMPLETE_CONTINUOUS_HELD_OUT_ROUTE_PAIRED_REPLAY",
            result["status"],
        )
        self.assertEqual(
            50.0,
            result["summary"][
                "mean_candidate_minus_baseline_route_effective_damage"
            ],
        )
        self.assertTrue(
            result["contract"]["independent_cell_damage_not_summed"]
        )
        self.assertEqual(2, len(candidate_bridges))
        self.assertEqual(2, len(baseline_bridges))
        self.assertTrue(all(row.load_calls == 1 for row in candidate_bridges))
        self.assertTrue(all(row.load_calls == 1 for row in baseline_bridges))

    def test_paired_eval_rejects_training_seed_overlap(self):
        candidate_lane = _lane(lane_id="candidate")
        baseline_lane = _lane(
            expected=False,
            cast_dw=False,
            lane_id="baseline",
        )
        candidate, _ = _native(candidate_lane)
        baseline, _ = _native(baseline_lane)
        with self.assertRaisesRegex(ValueError, "overlap"):
            evaluate_continuous_held_out_route_v1(
                candidate,
                baseline,
                evaluation_seeds=(11,),
            )

    def test_paired_eval_rejects_different_dynamic_environment_configs(self):
        candidate, _ = _native(_lane(lane_id="candidate"), digest="candidate")
        baseline, _ = _native(
            _lane(expected=False, cast_dw=False, lane_id="baseline"),
            digest="baseline",
        )
        with self.assertRaisesRegex(
            ContinuousRouteReplayV1Error, "different dynamic environment configs"
        ):
            evaluate_continuous_held_out_route_v1(
                candidate,
                baseline,
                evaluation_seeds=(101,),
            )


SWEEP = CooldownActionBindingV1(
    ActionRef(spell_id=12292), "sweep", "sweep", 30_000, "SPELL"
)
POTION = CooldownActionBindingV1(
    ActionRef(item_id=13442), "mighty", "combat_potion", 120_000, "ITEM"
)
PROTECTION = CooldownActionBindingV1(
    ActionRef(item_id=13458), "nature", "combat_potion", 120_000, "ITEM"
)
SAPPER = CooldownActionBindingV1(
    ActionRef(item_id=10646), "sapper", "engineering_explosive", 300_000, "ITEM"
)
CREST = CooldownActionBindingV1(
    ActionRef(item_id=23041), "trinket.slot_13", "runtime_trinket_item:slot_13", 120_000, "ITEM"
)
JOM = CooldownActionBindingV1(
    ActionRef(spell_id=29602), "trinket.slot_14", "runtime_trinket_item:slot_14", 120_000, "SPELL"
)


class _ClockBridge(_Bridge):
    """Expose independent native clocks so the route must enforce shared locks."""

    def __init__(self, bindings, *, initial=None):
        super().__init__()
        self._durations = {row.action: row.cooldown_ms for row in bindings}
        self.cooldowns = {action: 0 for action in self._durations}
        self.cooldowns.update(initial or {})

    def actions(self):
        return [
            AvailableAction(i, action, str(action), remaining == 0, remaining,
                            False, cooldown_duration_ms=self._durations[action])
            for i, (action, remaining) in enumerate(self.cooldowns.items())
        ]

    def act(self, action, *, attempt_id=None):
        self.cooldowns[action] = self._durations[action]
        return ActResult(True, False, False, True, self.state())

    def wait(self, wait_ms):
        self._advance_time(wait_ms)
        return self.state()


def _online_route(uses, *, bindings=None, equipment=None, initial=None, **options):
    bindings = bindings or tuple(dict.fromkeys(row for _, row in uses))
    cells = tuple(
        FrozenContinuousRouteCellV1(
            encounter_id=f"cell-{index}", raid_start_ms=at, pull_time_ms=10,
            schedule=(ScheduledActionPlan(at_or_after_ms=10, off_gcd_actions=(row.action,),
                                          wait_ms=1),),
        )
        for index, (at, row) in enumerate(uses)
    )
    lane = replace(_lane(), cells=cells,
                   static_equipment=equipment or (("slot_13", 23041), ("slot_14", 23570)))
    return NativeContinuousRouteReplayV1(
        lambda: _ClockBridge(bindings, initial=initial), lambda bridge, seed: bridge.load(seed),
        lane, cooldown_bindings=bindings, route_clock_zero_ms=0, schedule_mode="online_reschedule",
        development_checkpoints=True, **options,
    )


class _GatedBridge(_Bridge):
    """Synthetic input clocks with two distinct active target memberships."""

    gate = RouteDeathGateTransitionReceiptV1(
        0, (0,), (1,), 30, 70, 100, 100, ROUTE_GATE_APPLIED,
        1, None, None, None, None, None, False, False,
    )

    def state(self):
        state = super().state()
        live = int(state["time_ms"] >= self.gate.fired_at_ms)
        state["target_index"] = live
        state["dynamic_target_semantics"]["targets"] = [
            {"target_index": i, "attackable": i == live, "dead": i < live} for i in (0, 1)
        ]
        row = asdict(self.gate)
        if not live:
            row.update(status=ROUTE_GATE_WAITING, triggered_at_ms=None, unlock_at_ms=None)
        state["route_death_gates"] = {"gates": [row]}
        return state

    def wait(self, wait_ms):
        now = self._state["time_ms"]
        if now < 70 <= now + wait_ms:
            wait_ms = 100 - now
        return super().wait(wait_ms)

    def route_death_gate_state(self, state):
        return SimpleNamespace(gates=(SimpleNamespace(**state["route_death_gates"]["gates"][0]),))

    def route_death_gate_receipts(self):
        return SimpleNamespace(receipts=(self.gate,) if self._state["time_ms"] >= 100 else ())


class OnlineReplayTests(unittest.TestCase):
    def test_gate_holds_then_inserts_on_live_checkpoint_and_held_out_rechecks(self):
        observed = []

        def gate(decision):
            observed.append(decision)
            return decision.ready and decision.encounter_id == "wave-2"

        replay = NativeContinuousRouteReplayV1(
            _GatedBridge, lambda bridge, seed: bridge.load(seed), _lane(),
            cooldown_bindings=(_binding(),), route_clock_zero_ms=0,
            schedule_mode="online_reschedule", online_cooldown_gate=gate,
        )
        baseline, _ = _native(_lane(expected=False, cast_dw=False, lane_id="baseline"))
        report = evaluate_continuous_held_out_route_v1(replay, baseline, evaluation_seeds=(101,))
        row = report["seed_rows"][0]["candidate"]
        self.assertEqual("COMPLETE", row["status"], row["invalid_reason"])
        self.assertEqual([(10, 80.0, True), (100, 60.0, False)],
                         [(d.route_time_ms, d.rage, d.scheduled) for d in observed])
        self.assertEqual("wave-1", row["planned_uses"][0]["encounter_id"])
        self.assertEqual("wave-2", row["realized_uses"][0]["encounter_id"])
        self.assertEqual(100, row["realized_uses"][0]["decision"]["route_time_ms"])
        self.assertEqual(90, row["reschedule_deltas"][0]["delta_from_window_ms"])
        self.assertEqual(6, row["state_witness_count"])

    def test_online_gate_waits_until_schedule_and_records_skipped_uses(self):
        decisions = []

        def hold(decision):
            decisions.append((decision.route_time_ms, decision.encounter_elapsed_ms))
            return False

        cell = replace(_cell_one(), schedule=(
            ScheduledActionPlan(at_or_after_ms=50, off_gcd_actions=(DW,), gcd_action=BT),
        ))
        lane = replace(_lane(), cells=(cell, _cell_two()))
        replay = NativeContinuousRouteReplayV1(
            _GatedBridge, lambda bridge, seed: bridge.load(seed), lane,
            cooldown_bindings=(_binding(),), route_clock_zero_ms=0,
            schedule_mode="online_reschedule",
            online_cooldown_gate=hold,
        )
        outcome = replay.replay(101)
        self.assertEqual([(50, 40), (100, 0)], decisions)
        self.assertEqual((), outcome.realized_uses)
        self.assertEqual("skipped", outcome.reschedule_deltas[0]["change"])
        self.assertEqual(100, outcome.effective_damage)
        frozen, _ = _native(lane)
        self.assertIn("outside frozen window", frozen.replay(101).invalid_reason)

    def test_online_gcd_insertion_and_held_out_rejects_forged_uses(self):
        class InconsistentReplay(NativeContinuousRouteReplayV1):
            def replay(self, seed):
                valid = super().replay(seed)
                return replace(valid, accepted_cooldown_uses=())

        first = replace(_cell_one(expected=False), schedule=(ScheduledActionPlan(10, wait_ms=1),))
        lane = replace(_lane(), cells=(first, _cell_two()))
        replay = InconsistentReplay(
            _GatedBridge, lambda b, seed: b.load(seed), lane,
            cooldown_bindings=(CooldownActionBindingV1(BT, "bt", "bt", 6000, "SPELL"),),
            route_clock_zero_ms=0, schedule_mode="online_reschedule",
            online_cooldown_gate=lambda d: d.ready and d.triggers_gcd,
        )
        outcome = replay.replay(101)
        self.assertEqual(ContinuousRouteReplayStatusV1.COMPLETE, outcome.status, outcome.invalid_reason)
        self.assertEqual(BT, outcome.cells[0].accepted_cooldown_uses[0].action)
        baseline, _ = _native(_lane(expected=False, cast_dw=False, lane_id="baseline"))
        with self.assertRaisesRegex(ContinuousRouteReplayV1Error, "differs from cell receipts"):
            evaluate_continuous_held_out_route_v1(replay, baseline, evaluation_seeds=(101,))

    def test_multi_use_no_cross_seed_state_and_full_cooldown_starts(self):
        times = [2266, 32533, 70862, 103588, 134075]
        replay = _online_route([(t, SWEEP) for t in times],
                               initial_cooldown_offsets_ms={"12292": -37471})
        for seed in (101, 102):
            outcome = replay.replay(seed)
            self.assertEqual(ContinuousRouteReplayStatusV1.FRONTIER, outcome.status,
                             outcome.invalid_reason)
            self.assertEqual(times, [u.route_time_ms for u in outcome.realized_uses])
            self.assertTrue(all(u.ready_in_ms_after_accept == 30000 for u in outcome.realized_uses))
            self.assertEqual(["added"] * 5, [row["change"] for row in outcome.reschedule_deltas])

    def test_trinket_ownership_and_lock_including_spell_based_jom(self):
        wrong = _online_route([(0, JOM)], equipment=(("slot_14", 55131),)).replay(1)
        self.assertIn("not equipped", wrong.invalid_reason)
        early = _online_route([(0, CREST), (19_999, JOM)]).replay(1)
        self.assertIn("shared=offensive_trinket:1", early.invalid_reason)
        exact = _online_route([(0, CREST), (20_000, JOM)]).replay(1)
        self.assertEqual(2, len(exact.realized_uses), exact.invalid_reason)

    def test_potions_share_120_seconds_across_waves_and_consume_per_seed_budgets(self):
        counts = {"mighty": 1, "nature": 1}
        early = _online_route([(0, POTION), (119_999, PROTECTION)],
                              resource_quantities=counts).replay(1)
        self.assertIn("shared=combat_potion:1", early.invalid_reason)
        route = _online_route([(0, POTION), (120_000, PROTECTION), (240_000, POTION)],
                              resource_quantities=counts)
        for seed in (1, 2):
            outcome = route.replay(seed)
            self.assertEqual(2, len(outcome.realized_uses))
            self.assertIn("quantity budget", outcome.invalid_reason)
        self.assertIn("quantity budget", _online_route([(0, SAPPER)]).replay(1).invalid_reason)

    def test_history_blocks_until_ready_even_with_fresh_native_load(self):
        history = {"12292": -25924, "17528": -99700, "13241": -26067}
        held = _online_route([(4075, SWEEP)], initial_cooldown_offsets_ms=history).replay(1)
        self.assertIn("resource=1", held.invalid_reason)
        locked = _online_route([(20299, PROTECTION)], resource_quantities={"nature": 1},
                               initial_cooldown_offsets_ms=history).replay(1)
        self.assertIn("shared=combat_potion:1", locked.invalid_reason)
        active = {SWEEP.action: 4076}
        undocumented = _online_route([(4076, SWEEP)], initial=active).replay(1)
        self.assertIn("already active", undocumented.invalid_reason)
        explained = _online_route([(4076, SWEEP)], initial=active,
                                  initial_cooldown_offsets_ms=history).replay(1)
        self.assertEqual(1, len(explained.realized_uses), explained.invalid_reason)
        sapper = _online_route([(273933, SAPPER)], resource_quantities={"sapper": 1},
                               initial_cooldown_offsets_ms=history).replay(1)
        self.assertEqual(1, len(sapper.realized_uses), sapper.invalid_reason)

    def test_online_still_requires_native_start_and_audit_binding(self):
        for bindings, message in (((_binding(),), "full native clock"), ((), "binding")):
            replay = NativeContinuousRouteReplayV1(
                lambda: _GatedBridge(cooldown_starts=False), lambda b, seed: b.load(seed),
                _lane(expected=False), cooldown_bindings=bindings, route_clock_zero_ms=0,
                schedule_mode="online_reschedule",
            )
            self.assertIn(message, replay.replay(101).invalid_reason)

    def test_frozen_mode_cannot_silently_accept_online_controls(self):
        for options in ({"schedule_mode": "typo"}, {"initial_cooldown_offsets_ms": {"12328": -5}},
                        {"online_cooldown_gate": lambda _: False}):
            with self.assertRaises(ValueError):
                NativeContinuousRouteReplayV1(
                    _GatedBridge, lambda b, seed: b.load(seed), _lane(),
                    cooldown_bindings=(_binding(),), route_clock_zero_ms=0, **options,
                )


def _native_lane(request, cells):
    items = request["raid"]["parties"][0]["players"][0]["equipment"]["items"]
    equipment = tuple((f"slot_{i:02d}", item["id"]) for i, item in enumerate(items) if item.get("id"))
    return replace(_lane(), cells=tuple(cells), static_equipment=equipment)


def _checkpoints(*times):
    return FrozenContinuousRouteCellV1(
        "wave", 0, 1, tuple(ScheduledActionPlan(t + 1, wait_ms=1) for t in times),
    )


@pytest.mark.parametrize("late_predecessor", [False, True])
def test_p0_07_native_successor_waits_for_applied_gate_and_drops_predecessor_tail(late_predecessor):
    request, config = _smoke_encounter(route=True)
    request["raid"]["parties"][0]["players"][0]["consumes"] = {"defaultPotion": "MightyRagePotion"}
    config = replace(config, background_damage_events=(
        replace(config.background_damage_events[0], time_ms=11037),
    ))
    gates = RouteDeathGateConfigV1((RouteDeathGateV1(0, (0,), (1,), 5037),))
    lane = _native_lane(request, [
        _checkpoints(0, 20000) if late_predecessor else _checkpoints(0),
        FrozenContinuousRouteCellV1("successor", 10037, 1, (ScheduledActionPlan(1, wait_ms=15000),)),
    ])
    seen = []

    def choose(decision):
        seen.append((decision.encounter_id, decision.route_time_ms, decision.encounter_elapsed_ms,
                     decision.attackable_target_indexes))
        return decision.encounter_id == "successor" and decision.ready

    replay = NativeContinuousRouteReplayV1(
        lambda: SimulatorBridgeDynamicV6(_BRIDGE, cwd=_ROOT),
        lambda bridge, seed: bridge.load_dynamic_v6(request, seed, config, gates),
        lane, cooldown_bindings=(POTION,), route_clock_zero_ms=0,
        resource_quantities={"mighty": 1}, schedule_mode="online_reschedule",
        online_cooldown_gate=choose,
    )
    outcome = replay.replay(19)
    assert outcome.status is ContinuousRouteReplayStatusV1.COMPLETE, outcome.invalid_reason
    assert seen == [("wave", 0, 0, (0,)), ("successor", 16074, 0, (1,))]
    transition, = outcome.death_gate_receipts
    use, = outcome.realized_uses
    assert (transition.triggered_at_ms, transition.fired_at_ms, use.route_time_ms) == (11037, 16074, 16074)
    assert outcome.cells[1].raid_start_ms == transition.fired_at_ms

    # Scoring must independently reject a forged membership or missing receipt.
    valid = evaluate_continuous_held_out_route_v1(replay, replay, evaluation_seeds=(19,))
    assert valid["summary"]["paired_seed_count"] == 1
    changed = replace(use, decision=replace(use.decision, attackable_target_indexes=(0,)))
    bad_cell = replace(outcome.cells[1], accepted_cooldown_uses=(changed,))
    for forged in (
        replace(outcome, death_gate_receipts=()),
        replace(outcome, cells=(outcome.cells[0], bad_cell), accepted_cooldown_uses=(changed,)),
    ):
        replay.replay = lambda seed: forged
        with pytest.raises(ContinuousRouteReplayV1Error, match="death gate|owned encounter"):
            evaluate_continuous_held_out_route_v1(replay, replay, evaluation_seeds=(19,))


def test_p0_07_online_rejects_outcome_timing_and_ungated_transitions():
    with pytest.raises(ValueError, match="per-seed"):
        NativeContinuousRouteReplayV1(
            _Bridge, lambda b, seed: b.load(seed), _lane(), cooldown_bindings=(_binding(),),
            route_clock_zero_ms=0, schedule_mode="online_reschedule",
            cell_start_resolver=lambda seed, cell: 0 if seed == 19 else cell.raid_start_ms,
        )
    replay = NativeContinuousRouteReplayV1(
        _Bridge, lambda b, seed: b.load(seed), _lane(), cooldown_bindings=(_binding(),),
        route_clock_zero_ms=0, schedule_mode="online_reschedule",
    )
    assert "death gates" in replay.replay(19).invalid_reason
    smoke = _online_route([(0, SWEEP)])
    with pytest.raises(ContinuousRouteReplayV1Error, match="development checkpoints"):
        evaluate_continuous_held_out_route_v1(smoke, smoke, evaluation_seeds=(19,))


@pytest.mark.parametrize("item,personal,lock", [
    (21670, 180000, 0), (22954, 120000, 15000), (20130, 360000, 60000),
    (23041, 120000, 20000), (21180, 120000, 20000), (23570, 120000, 20000),
])
def test_p0_08_live_personal_and_shared_clocks_and_refresh_after_each_activation(item, personal, lock):
    request, config = _smoke_encounter()
    request["encounter"]["duration"] = 70
    config = replace(config, idle_advance_horizon_ms=70000)
    second = 21180 if item == 23041 else 23041
    items = request["raid"]["parties"][0]["players"][0]["equipment"]["items"]
    items[12:14] = [{"id": item}, {"id": second}]
    first = CooldownActionBindingV1(
        TRINKET_CLOCKS[item].action, "trinket.slot_13", "slot_13", personal, "TRINKET",
    )
    other = CooldownActionBindingV1(
        ActionRef(item_id=second), "trinket.slot_14", "slot_14", 120000, "TRINKET",
    )
    lane = _native_lane(request, [_checkpoints(0, lock - 1, lock) if lock else _checkpoints(0)])
    seen = []

    def choose(decision):
        if decision.action == other.action:
            seen.append((decision.native_ready_in_ms, decision.shared_ready_in_ms))
        return decision.ready

    replay = NativeContinuousRouteReplayV1(
        lambda: SimulatorBridgeDynamicV4(_BRIDGE, cwd=_ROOT),
        lambda bridge, seed: bridge.load_dynamic_v4(request, seed, config), lane,
        cooldown_bindings=(first, other), route_clock_zero_ms=0, schedule_mode="online_reschedule",
        online_cooldown_gate=choose,
    )
    outcome = replay.replay(19)
    assert outcome.status is ContinuousRouteReplayStatusV1.FRONTIER, outcome.invalid_reason
    assert seen == ([(lock, lock), (1, 1), (0, 0)] if lock else [(0, 0)])
    assert [(u.route_time_ms, u.ready_in_ms_after_accept) for u in outcome.realized_uses] == [
        (0, personal), (lock, 120000),
    ]


@pytest.mark.parametrize("effect,at,remaining", [
    (24427, -30000, 30000), (28866, -5000, 10000), (29602, -5000, 15000), (26480, -1, 0),
])
def test_p0_08_live_unequipped_trinket_history_applies_activators_lock(effect, at, remaining):
    request, config = _smoke_encounter()
    request["encounter"]["duration"] = 40
    config = replace(config, idle_advance_horizon_ms=40000)
    lane = _native_lane(request, [_checkpoints(0, remaining) if remaining else _checkpoints(0)])
    replay = NativeContinuousRouteReplayV1(
        lambda: SimulatorBridgeDynamicV4(_BRIDGE, cwd=_ROOT),
        lambda bridge, seed: bridge.load_dynamic_v4(request, seed, config), lane,
        cooldown_bindings=(CREST,), route_clock_zero_ms=0, schedule_mode="online_reschedule",
        initial_cooldown_offsets_ms={effect: at}, online_cooldown_gate=lambda d: d.ready,
    )
    outcome = replay.replay(19)
    assert outcome.status is ContinuousRouteReplayStatusV1.FRONTIER, outcome.invalid_reason
    assert outcome.gate1_receipt.permissions[0].shared_remaining_ms == remaining
    assert [u.route_time_ms for u in outcome.realized_uses] == [remaining]


def test_p0_08_earthstrike_effect_and_item_history_share_crest_deadline_across_consumers():
    clock = TRINKET_CLOCKS[21180]
    assert (clock.effect_spell_id, clock.action, clock.personal_ms, clock.shared_group,
            clock.shared_lock_ms) == (25891, ActionRef(item_id=21180), 120000, "offensive_trinket", 20000)
    build = build_track_a_historical_v1("N_boss")
    use = CooldownUseV1(CREST.resource_id, CREST.cooldown_group, 120000, 0,
                        "TRINKET", action=CREST.action)
    # Give the allocator a much larger reward for either premature activation.
    cells = tuple(EncounterCooldownCellV1(
        str(at), TRASH, at, (CooldownPackageV1("crest", (use,), 1 if at == 15000 else 99),),
    ) for at in (0, 14999, 15000))
    for history in ({21180: -5000}, {25891: -5000}):
        with SimulatorBridgeDynamicV4(_BRIDGE, cwd=_ROOT) as bridge:
            session = TrackAPressSessionV1.load(
                bridge, build, 19, WarriorEvilProfileV1(), lane_id="cat",
                initial_cooldown_offsets_ms=history,
            )
            bridge.configure_press_clock(200)
            for _ in range(76):
                session.press(bridge, bridge.advance())
                bridge.finish_press()
            receipt = TrackACapabilityParityReceiptV1.from_session(session)
            assert next(r.initial_remaining_ms for r in receipt.resources if r.action == CREST.action) == 15000
            assert [a.time_ms for a in session.accepted if a.action == CREST.action] == [15000]

        replay = NativeContinuousRouteReplayV1(
            lambda: SimulatorBridgeDynamicV4(_BRIDGE, cwd=_ROOT),
            lambda bridge, seed: bridge.load_dynamic_v4(build.request, seed, build.dynamic),
            _native_lane(build.request, [_checkpoints(0, 14999, 15000)]),
            cooldown_bindings=(CREST,), route_clock_zero_ms=0, schedule_mode="online_reschedule",
            initial_cooldown_offsets_ms=history, online_cooldown_gate=lambda d: d.ready,
        ).replay(19)
        assert replay.status is ContinuousRouteReplayStatusV1.FRONTIER, replay.invalid_reason
        assert replay.gate1_receipt.permissions[0].shared_remaining_ms == 15000
        assert [u.route_time_ms for u in replay.realized_uses] == [15000]
        plan = allocate_raid_cooldown_packages_v1(cells, initial_cooldown_offsets_ms=history)
        assert [r.raid_start_ms for r in plan.assignments] == [15000]


@pytest.mark.parametrize("mode", ["frozen_exact", "online_reschedule"])
def test_p0_09_expired_hidden_potion_rejected_before_first_audited_operation(mode):
    request, config = _smoke_encounter()
    request["raid"]["parties"][0]["players"][0]["consumes"] = {"defaultPotion": "MightyRagePotion"}
    request["encounter"]["duration"] = 130
    config = replace(config, idle_advance_horizon_ms=130000, background_damage_events=tuple(
        BackgroundDamageEventV1(i, 120500, i, f"clear-{i}", 1_000_000) for i in (0, 1)
    ))
    cell = FrozenContinuousRouteCellV1(
        "wave", 0, 1, (ScheduledActionPlan(120001, off_gcd_actions=(POTION.action,), wait_ms=1000),),
        (ExpectedAcceptedCooldownUseV1("wave", "mighty", POTION.action, 120000, 120000, 120000),),
    )
    hidden = []

    class EagerPotionBridge(SimulatorBridgeDynamicV4):
        def load_dynamic_v4(self, request, seed, config):
            super().load_dynamic_v4(request, seed, config)
            self.advance()
            assert self.act(POTION.action).casted
            self.wait(120000)
            state = self.advance()
            hidden.append((state["time_ms"], next(
                a.ready_in_ms for a in self.actions() if a.action == POTION.action
            )))
            return state

    def run(bridge_type):
        return NativeContinuousRouteReplayV1(
            lambda: bridge_type(_BRIDGE, cwd=_ROOT),
            lambda bridge, seed: bridge.load_dynamic_v4(request, seed, config),
            _native_lane(request, [cell]), cooldown_bindings=(POTION,), route_clock_zero_ms=0,
            schedule_mode=mode, resource_quantities={"mighty": 1},
        ).replay(19)

    clean = run(SimulatorBridgeDynamicV4)
    assert clean.status is ContinuousRouteReplayStatusV1.COMPLETE, clean.invalid_reason
    assert [u.route_time_ms for u in clean.realized_uses] == [120000]
    invalid = run(EagerPotionBridge)
    assert hidden == [(120000, 0)]
    assert invalid.status is ContinuousRouteReplayStatusV1.INVALID and not invalid.realized_uses
    assert "pristine native load" in invalid.invalid_reason


@pytest.mark.parametrize("mode", ["frozen_exact", "online_reschedule"])
def test_p0_09_zero_time_mighty_rage_cannot_hide_behind_historical_gnpp(mode):
    build = build_track_a_historical_v1(
        "N_boss", duration_ms=130000, background_damage_events=tuple(
            BackgroundDamageEventV1(i, 120500, i, f"clear-{i}", 1_000_000) for i in (0, 1)
        ),
    )
    profile = WarriorEvilProfileV1(potion_enabled=True, trinket_13_enabled=False, bloodrage_enabled=False)
    history, stock = {17546: -1000}, {"mighty_rage_potion": 1}
    potion = replace(POTION, resource_id="mighty_rage_potion")
    hidden = []

    class EagerPotionBridge(SimulatorBridgeDynamicV4):
        def load_dynamic_v4(self, request, seed, config):
            super().load_dynamic_v4(request, seed, config)
            self.advance()
            result = self.act(potion.action)
            assert result.casted
            assert any(a["action"].get("item_id") == 13442 for a in result.state["auras"])
            hidden.append((result.state["time_ms"], next(
                a.ready_in_ms for a in self.actions() if a.action == potion.action
            )))
            return result

    def lane(name, cast, bridge_type):
        with SimulatorBridgeDynamicV4(_BRIDGE, cwd=_ROOT) as bridge:
            session = TrackAPressSessionV1.load(
                bridge, build, 19, profile, lane_id=name, combat_start_ms=1000,
                initial_cooldown_offsets_ms=history, resource_quantities=stock,
            )
            bridge.configure_press_clock(200)
            session.press(bridge, bridge.advance())
            receipt = TrackACapabilityParityReceiptV1.from_session(session)
        # 119s after pull is simulator time 120s, exactly when GNPP's lock ends.
        cell = FrozenContinuousRouteCellV1(
            "wave", 0, 1, (ScheduledActionPlan(
                119001, off_gcd_actions=(potion.action,) if cast else (), wait_ms=1000,
            ),),
            (ExpectedAcceptedCooldownUseV1("wave", potion.resource_id, potion.action,
                                           120000, 119000, 119000),) if cast else (),
        )
        return NativeContinuousRouteReplayV1(
            lambda: bridge_type(_BRIDGE, cwd=_ROOT),
            lambda bridge, seed: bridge.load_dynamic_v4(build.request, seed, build.dynamic),
            replace(_native_lane(build.request, [cell]), lane_id=name),
            cooldown_bindings=(potion,), route_clock_zero_ms=1000, schedule_mode=mode,
            resource_quantities=stock, initial_cooldown_offsets_ms=history, capability_receipt=receipt,
        )

    def score(bridge_type):
        return evaluate_continuous_held_out_route_v1(
            lane("candidate", True, bridge_type), lane("baseline", False, bridge_type),
            evaluation_seeds=(19,),
        )

    clean = score(SimulatorBridgeDynamicV4)
    assert clean["summary"]["paired_seed_count"] == 1
    use, = clean["seed_rows"][0]["candidate"]["realized_uses"]
    assert use["simulator_time_ms"] == 120000
    with pytest.raises(ContinuousRouteReplayV1Error, match="Gate 1: undeclared active"):
        score(EagerPotionBridge)
    assert hidden == [(0, 120000), (0, 120000)]


@pytest.mark.parametrize("mode", ["frozen_exact", "online_reschedule"])
@pytest.mark.parametrize("effect", [17546, 17528])
def test_p0_09_history_cannot_supply_native_clock_provenance_without_an_aura(mode, effect):
    replay = NativeContinuousRouteReplayV1(
        lambda: _ClockBridge((POTION,), initial={POTION.action: 120000}), lambda b, seed: b.load(seed),
        replace(_lane(), cells=(_checkpoints(119000),)), cooldown_bindings=(POTION,),
        route_clock_zero_ms=1000, schedule_mode=mode, resource_quantities={"mighty": 1},
        initial_cooldown_offsets_ms={effect: -1000},
    )
    outcome = replay.replay(19)
    assert outcome.status is ContinuousRouteReplayStatusV1.INVALID
    assert "unexpected native load cooldown" in outcome.invalid_reason


def test_p0_09_scoring_rechecks_on_use_spell_aliases_even_when_unbound():
    replay, _ = _native(_lane())
    outcome = replay.replay(19)
    initial, *rest = outcome.state_witnesses
    for spell in (17528, 28777, 28866, 29602, 26480, 25891, 24427, 12328, 1719, 2687, 12292):
        aura = {"label": "on-use", "action": {"spell_id": spell}, "stacks": 0, "remaining_ms": 1}
        forged = replace(initial, self_auras_and_procs=(*initial.self_auras_and_procs, aura))
        replay.replay = lambda seed: replace(outcome, state_witnesses=(forged, *rest))
        with pytest.raises(ContinuousRouteReplayV1Error, match="Gate 1: undeclared active"):
            evaluate_continuous_held_out_route_v1(replay, replay, evaluation_seeds=(19,))


@pytest.mark.parametrize("mode", ["frozen_exact", "online_reschedule"])
def test_p0_09_live_loader_cannot_spend_inventory_with_one_millisecond_of_history(mode):
    request, config = _smoke_encounter()
    request["raid"]["parties"][0]["players"][0]["consumes"] = {"defaultPotion": "MightyRagePotion"}
    request["encounter"]["duration"] = 130
    config = replace(config, idle_advance_horizon_ms=130000)
    lane = _native_lane(request, [_checkpoints(120000)])

    def hidden_use(bridge, seed):
        bridge.load_dynamic_v4(request, seed, config)
        return bridge.act(POTION.action)

    replay = NativeContinuousRouteReplayV1(
        lambda: SimulatorBridgeDynamicV4(_BRIDGE, cwd=_ROOT), hidden_use, lane,
        cooldown_bindings=(POTION,), route_clock_zero_ms=0, schedule_mode=mode,
        resource_quantities={"mighty": 1}, initial_cooldown_offsets_ms={17528: -119999},
    )
    outcome = replay.replay(19)
    assert outcome.status is ContinuousRouteReplayStatusV1.INVALID
    assert "raw loader cannot issue act" in outcome.invalid_reason and not outcome.realized_uses

    class EagerPotionBridge(SimulatorBridgeDynamicV4):
        def load_dynamic_v4(self, request, seed, config):
            super().load_dynamic_v4(request, seed, config)
            self.advance()
            result = self.act(POTION.action)
            assert result.casted
            return result

    # A loader implementation that drinks internally can bypass command
    # interception. The independent native clock comparison must catch it.
    mismatch = NativeContinuousRouteReplayV1(
        lambda: EagerPotionBridge(_BRIDGE, cwd=_ROOT),
        lambda bridge, seed: bridge.load_dynamic_v4(request, seed, config), lane,
        cooldown_bindings=(POTION,), route_clock_zero_ms=0, schedule_mode=mode,
        resource_quantities={"mighty": 1}, initial_cooldown_offsets_ms={17528: -119999},
    ).replay(19)
    assert mismatch.status is ContinuousRouteReplayStatusV1.INVALID
    assert "120000ms, history implies 1ms" in mismatch.invalid_reason


def test_p1_04_live_dense_single_use_me_occurrences_and_rejected_proposals():
    request, config = _smoke_encounter(track_a=True)
    request["encounter"]["duration"] = 70
    config = replace(config, idle_advance_horizon_ms=70000)
    times = sorted(set(range(0, 65000, 500)) | {128, 30128, 32854, 60128, 63339})
    lane = _native_lane(request, [_checkpoints(*times)])
    queue = CausalMEOccurrenceQueueV1(compile_causal_me_triggers("R1-B"), {"wave": 15})
    replay = NativeContinuousRouteReplayV1(
        lambda: SimulatorBridgeDynamicV4(_BRIDGE, cwd=_ROOT),
        lambda bridge, seed: bridge.load_dynamic_v4(request, seed, config), lane,
        cooldown_bindings=(SWEEP,), route_clock_zero_ms=0, schedule_mode="online_reschedule",
        online_cooldown_gate=queue,
    )
    for seed in (19, 20):
        outcome = replay.replay(seed)
        assert outcome.status is ContinuousRouteReplayStatusV1.FRONTIER, outcome.invalid_reason
        assert [u.route_time_ms for u in outcome.realized_uses] == [128, 32854, 63339]
    first = outcome.realized_uses[0]
    assert queue(first.decision)
    with pytest.raises(ValueError, match="cooldown start"):
        queue.on_accepted(replace(first, ready_in_ms_after_accept=0))
    assert queue(first.decision)
    queue.on_accepted(first)
    assert not queue(replace(first.decision, encounter_elapsed_ms=30128, route_time_ms=30128))
    assert queue(outcome.realized_uses[1].decision)


def test_p1_04_rejected_native_attempt_is_retried_at_next_poll():
    class RejectFirst(_ClockBridge):
        def state(self):
            state = super().state()
            state["dynamic_target_semantics"]["targets"] = [
                {"target_index": 0, "attackable": True, "dead": False}
            ]
            return state

        def act(self, action, *, attempt_id=None):
            if self._state["time_ms"] == 128:
                return ActResult(False, False, False, True, self.state())
            return super().act(action, attempt_id=attempt_id)

    queue = CausalMEOccurrenceQueueV1(compile_causal_me_triggers("R1-B"), {"wave": 15})
    replay = NativeContinuousRouteReplayV1(
        lambda: RejectFirst((SWEEP,)), lambda bridge, seed: bridge.load(seed),
        replace(_lane(), cells=(_checkpoints(128, 129, 30129, 32854),)),
        cooldown_bindings=(SWEEP,), route_clock_zero_ms=0, schedule_mode="online_reschedule",
        online_cooldown_gate=queue,
    )
    outcome = replay.replay(19)
    assert outcome.status is ContinuousRouteReplayStatusV1.FRONTIER, outcome.invalid_reason
    assert [u.route_time_ms for u in outcome.realized_uses] == [129, 32854]
    assert [row["accepted"] for row in outcome.cells[0].receipts if "action" in row] == [False, True, True]


@pytest.mark.parametrize("mode", ["frozen_exact", "online_reschedule"])
@pytest.mark.parametrize("classifications,at,macro,allowed", [
    (("ELITE", "ELITE"), 0, False, False),          # Tier-L unauthorized pull Crest
    (("ELITE", "WORLDBOSS"), 4000, False, False),   # boss exists but isn't the primary
    (("ELITE", "WORLDBOSS"), 4000, True, False),    # macro ownership retains target restrictions
    (("WORLDBOSS", "ELITE"), 0, False, False),      # Cat's combat-age gate is still closed
    (("WORLDBOSS", "ELITE"), 0, True, True),        # macro owns trigger timing
    (("WORLDBOSS", "ELITE"), 4000, False, True),
])
def test_p0_02_scored_crest_uses_live_primary_and_policy_eligibility(mode, classifications, at, macro, allowed):
    build = build_track_a_historical_v1(
        "N_boss",
        target_registry=tuple(TrackATargetV1(f"guid{i}", i, kind, f"t{i}", 100_000)
                              for i, kind in enumerate(classifications)),
        background_damage_events=tuple(
            BackgroundDamageEventV1(i, 5000, i, f"clear-{i}", 100_000) for i in (0, 1)
        ),
    )
    profile = WarriorEvilProfileV1(trinket_boss_only=True, bloodrage_enabled=False)

    def lane(name, cast):
        with SimulatorBridgeDynamicV4(_BRIDGE, cwd=_ROOT) as bridge:
            session = TrackAPressSessionV1.load(
                bridge, build, 19, profile, lane_id=name,
                macro_controllers={"trinket_slot_13": lambda s: False} if macro else None,
            )
            bridge.configure_press_clock(200)
            session.press(bridge, bridge.advance())
            receipt = TrackACapabilityParityReceiptV1.from_session(session)
            assert dict(receipt.evidence)["trinket_slot_13"].eligible == 0
        cell = FrozenContinuousRouteCellV1(
            "wave", 0, 1,
            (ScheduledActionPlan(at + 1, off_gcd_actions=(CREST.action,) if cast else (), wait_ms=6000),),
            (ExpectedAcceptedCooldownUseV1("wave", CREST.resource_id, CREST.action, 120000, at, at),)
            if cast else (),
        )
        return NativeContinuousRouteReplayV1(
            lambda: SimulatorBridgeDynamicV4(_BRIDGE, cwd=_ROOT),
            lambda bridge, seed: bridge.load_dynamic_v4(build.request, seed, build.dynamic),
            replace(_native_lane(build.request, [cell]), lane_id=name),
            cooldown_bindings=(CREST,), route_clock_zero_ms=0, schedule_mode=mode,
            capability_receipt=receipt,
        )

    candidate, baseline = lane("candidate", True), lane("baseline", False)
    if not allowed:
        message = rf"Gate 1: unauthorized trinket.slot_13 activation at {at}ms"
        with pytest.raises(ContinuousRouteReplayV1Error, match=message):
            evaluate_continuous_held_out_route_v1(candidate, baseline, evaluation_seeds=(19,))
        return
    report = evaluate_continuous_held_out_route_v1(candidate, baseline, evaluation_seeds=(19,))
    assert report["summary"]["paired_seed_count"] == 1
    # Counters must be regenerated from the scored execution, never copied
    # from the independent single-press session that supplied the profile.
    row, = report["seed_rows"]
    for name, count in (("candidate", 1), ("baseline", 0)):
        assert row[name]["capability_receipt"]["evidence"]["trinket_slot_13"]["accepted"] == count


@pytest.mark.parametrize("mode", ["frozen_exact", "online_reschedule"])
def test_p0_02_scoring_rebuilds_receipts_and_final_clocks(mode):
    lane = _lane()
    replay = NativeContinuousRouteReplayV1(
        _GatedBridge if mode == "online_reschedule" else _Bridge,
        lambda bridge, seed: bridge.load(seed), lane,
        cooldown_bindings=(_binding(),), route_clock_zero_ms=0, schedule_mode=mode,
    )
    outcome = replay.replay(19)
    assert outcome.status is ContinuousRouteReplayStatusV1.COMPLETE, outcome.invalid_reason
    gate = outcome.gate1_receipt
    permission, = gate.permissions
    tampered = replace(gate, permissions=(replace(permission, personal_remaining_ms=1),))
    for forged in (replace(outcome, gate1_receipt=None), replace(outcome, gate1_receipt=tampered),
                   replace(outcome, initial_cooldown_offsets_ms=(("12328", -1),))):
        replay.replay = lambda seed: forged
        with pytest.raises(ContinuousRouteReplayV1Error, match="Gate 1"):
            evaluate_continuous_held_out_route_v1(replay, replay, evaluation_seeds=(19,))
    final = outcome.state_witnesses[-1]
    final = replace(final, cooldowns=tuple({**row, "ready_in_ms": 0} for row in final.cooldowns))
    replay.replay = lambda seed: replace(outcome, state_witnesses=(*outcome.state_witnesses[:-1], final))
    with pytest.raises(ContinuousRouteReplayV1Error, match="terminal native clock"):
        evaluate_continuous_held_out_route_v1(replay, replay, evaluation_seeds=(19,))


if __name__ == "__main__":
    unittest.main()
