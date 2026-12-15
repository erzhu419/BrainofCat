from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import sys
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from o2o_dps.sim_bridge import ActionRef
from o2o_dps.trinket_cooldowns_v1 import TRINKET_CLOCKS
from o2o_dps.raid_cooldown_schedule_v1 import (
    BOSS,
    TRASH,
    CooldownPackageV1,
    CooldownUseV1,
    EncounterCooldownCellV1,
    CooldownPackageAssignmentV1,
    RoutePersistentEffectV1,
    RoutePersistentStatPhaseV1,
    allocate_raid_cooldown_packages_v1,
    materialize_route_persistent_effect_intervals_v1,
    route_stat_deltas_at_ms_v1,
)


def _use(
    resource: str,
    group: str,
    cooldown_ms: int,
    use_at_ms: int = 0,
    kind: str = "SPELL",
) -> CooldownUseV1:
    return CooldownUseV1(resource, group, cooldown_ms, use_at_ms, kind)


def _package(
    name: str,
    value: float,
    *uses: CooldownUseV1,
    elapsed_delta_min: int = 0,
    elapsed_delta_max: int = 0,
) -> CooldownPackageV1:
    return CooldownPackageV1(
        name,
        tuple(uses),
        value,
        encounter_elapsed_ms_delta_min=elapsed_delta_min,
        encounter_elapsed_ms_delta_max=elapsed_delta_max,
    )


RAPID_GROWTH = RoutePersistentEffectV1(
    "rapid-growth",
    (
        RoutePersistentStatPhaseV1(
            "growth", 0, 120_000, (("strength", 30.0),)
        ),
        RoutePersistentStatPhaseV1(
            "deterioration",
            120_000,
            120_000,
            (("stamina", -25.0), ("strength", -25.0)),
        ),
    ),
)


class RaidCooldownScheduleV1Tests(unittest.TestCase):
    def test_joint_package_can_use_potion_death_wish_and_recklessness(self) -> None:
        result = allocate_raid_cooldown_packages_v1((
            EncounterCooldownCellV1(
                "large-pack",
                TRASH,
                60_000,
                (
                    _package(
                        "all-burst",
                        40,
                        _use("mighty-rage", "combat_potion", 120_000, -500, "POTION"),
                        _use("death-wish", "death_wish", 180_000, 0),
                        _use("recklessness", "recklessness", 1_800_000, 1_500),
                    ),
                ),
            ),
        ))
        self.assertEqual(result.assignments[0].package.package_id, "all-burst")
        self.assertEqual(len(result.assignments[0].package.uses), 3)
        self.assertTrue(result.to_dict()["assignments"][0]["absolute_uses"][0]["precombat"])

    def test_death_wish_remains_coupled_through_boss(self) -> None:
        death_wish = _use("death-wish", "death_wish", 180_000)
        cells = (
            EncounterCooldownCellV1("trash", TRASH, 0, (_package("dw-trash", 8, death_wish),)),
            EncounterCooldownCellV1("boss", BOSS, 60_000, (_package("dw-boss", 30, death_wish),)),
            EncounterCooldownCellV1("later", TRASH, 181_000, (_package("dw-later", 9, death_wish),)),
        )
        result = allocate_raid_cooldown_packages_v1(cells)
        self.assertEqual(
            [row.encounter_id for row in result.assignments],
            ["boss"],
        )

    @staticmethod
    def _potion_route() -> tuple[EncounterCooldownCellV1, ...]:
        potion = _use("mighty-rage", "combat_potion", 120_000, kind="POTION")
        return (
            EncounterCooldownCellV1("trash-a", TRASH, 0, (_package("pot-a", 5, potion),)),
            EncounterCooldownCellV1("boss", BOSS, 30_000, (_package("pot-boss", 20, potion),)),
            EncounterCooldownCellV1("trash-b", TRASH, 121_000, (_package("pot-b", 6, potion),)),
        )

    def test_potion_clock_is_shared_across_trash_and_boss_by_default(self) -> None:
        result = allocate_raid_cooldown_packages_v1(self._potion_route())
        self.assertEqual(result.boss_independent_groups, ())
        self.assertEqual([row.encounter_id for row in result.assignments], ["boss"])

    def test_explicit_boss_potion_isolation_preserves_trash_clock(self) -> None:
        result = allocate_raid_cooldown_packages_v1(
            self._potion_route(), boss_independent_groups=("combat_potion",)
        )
        self.assertEqual(result.boss_independent_groups, ("combat_potion",))
        self.assertEqual(
            [row.encounter_id for row in result.assignments],
            ["trash-a", "boss", "trash-b"],
        )

    def test_package_internal_shared_group_conflict_is_rejected(self) -> None:
        result = allocate_raid_cooldown_packages_v1((
            EncounterCooldownCellV1(
                "pack",
                TRASH,
                0,
                (
                    _package(
                        "two-potions-too-close",
                        100,
                        _use("rage", "combat_potion", 120_000, -1_000, "POTION"),
                        _use("haste", "combat_potion", 120_000, 0, "POTION"),
                    ),
                    _package("death-wish-only", 7, _use("dw", "death_wish", 180_000)),
                ),
            ),
        ))
        self.assertEqual(result.assignments[0].package.package_id, "death-wish-only")

    def test_offline_heuristic_cannot_enter_objective_as_measurement(self) -> None:
        with self.assertRaisesRegex(ValueError, "paired measurements"):
            CooldownPackageV1(
                "offline-common",
                (_use("death-wish", "death_wish", 180_000),),
                12,
                evidence_status="OFFLINE_GUIDE_ONLY",
            )

    def test_initial_cooldown_state_is_enforced(self) -> None:
        result = allocate_raid_cooldown_packages_v1(
            (
                EncounterCooldownCellV1(
                    "early",
                    TRASH,
                    10_000,
                    (_package("dw-early", 50, _use("dw", "death_wish", 180_000)),),
                ),
                EncounterCooldownCellV1(
                    "ready",
                    TRASH,
                    30_000,
                    (_package("dw-ready", 8, _use("dw", "death_wish", 180_000)),),
                ),
            ),
            initial_next_available_ms={"death_wish": 20_000},
        )
        self.assertEqual(result.assignments[0].encounter_id, "ready")

    def test_faster_policy_shifts_later_use_earlier_and_changes_allocation(self):
        death_wish = _use("death-wish", "death_wish", 180_000)
        result = allocate_raid_cooldown_packages_v1((
            EncounterCooldownCellV1(
                "early",
                TRASH,
                0,
                (_package(
                    "early-fast",
                    5,
                    death_wish,
                    elapsed_delta_min=-10_000,
                    elapsed_delta_max=-8_000,
                ),),
            ),
            EncounterCooldownCellV1(
                "later",
                TRASH,
                181_000,
                (_package("later", 10, death_wish),),
            ),
        ), route_time_shift_bounds={
            ("early", "early-fast"): (-10_000, -8_000),
        })
        self.assertEqual(
            [row.encounter_id for row in result.assignments],
            ["later"],
        )

    def test_slower_policy_can_make_later_cooldown_feasible(self):
        death_wish = _use("death-wish", "death_wish", 180_000)
        result = allocate_raid_cooldown_packages_v1((
            EncounterCooldownCellV1(
                "early",
                TRASH,
                0,
                (_package(
                    "early-slow",
                    5,
                    death_wish,
                    elapsed_delta_min=20_000,
                    elapsed_delta_max=22_000,
                ),),
            ),
            EncounterCooldownCellV1(
                "later",
                TRASH,
                170_000,
                (_package("later", 10, death_wish),),
            ),
        ), route_time_shift_bounds={
            ("early", "early-slow"): (20_000, 22_000),
        })
        self.assertEqual(
            [row.encounter_id for row in result.assignments],
            ["early", "later"],
        )
        later = result.assignments[1]
        self.assertEqual(later.route_start_shift_ms_min, 20_000)
        self.assertEqual(later.route_start_shift_ms_max, 22_000)
        wire = later.to_dict()
        self.assertEqual(wire["earliest_raid_start_ms"], 190_000)
        self.assertEqual(wire["latest_raid_start_ms"], 192_000)

    def test_nonzero_elapsed_delta_requires_calibrated_route_shift(self):
        with self.assertRaisesRegex(
            ValueError, "explicit calibrated route_time_shift_bounds"
        ):
            allocate_raid_cooldown_packages_v1((
                EncounterCooldownCellV1(
                    "early",
                    TRASH,
                    0,
                    (_package(
                        "faster",
                        5,
                        elapsed_delta_min=-200,
                        elapsed_delta_max=-100,
                    ),),
                ),
            ))

    def test_use_time_window_checks_earliest_and_advances_from_latest(self):
        first = CooldownUseV1(
            "first",
            "shared",
            100,
            20,
            "SPELL",
            earliest_use_at_ms=0,
        )
        second = CooldownUseV1(
            "second",
            "shared",
            100,
            125,
            "SPELL",
            earliest_use_at_ms=110,
        )
        result = allocate_raid_cooldown_packages_v1((
            EncounterCooldownCellV1(
                "wave-a", TRASH, 0, (_package("first", 5, first),)
            ),
            EncounterCooldownCellV1(
                "wave-b", TRASH, 0, (_package("second", 10, second),)
            ),
        ))
        self.assertEqual(
            [row.encounter_id for row in result.assignments],
            ["wave-b"],
        )

    def test_use_time_window_cannot_cross_pull_boundary(self):
        with self.assertRaisesRegex(ValueError, "cross the pull boundary"):
            CooldownUseV1(
                "mighty-rage",
                "combat_potion",
                120_000,
                20,
                "POTION",
                earliest_use_at_ms=-20,
            )

    def test_persistent_effect_contract_materializes_both_route_phases(self):
        use = CooldownUseV1(
            "rapid-growth",
            "rapid-growth",
            120_000,
            -2_000,
            "CONSUMABLE",
            RAPID_GROWTH,
        )
        assignment = CooldownPackageAssignmentV1(
            "wave-1",
            TRASH,
            10_000,
            _package("rapid", 8, use),
        )
        intervals = materialize_route_persistent_effect_intervals_v1(
            (assignment,)
        )
        self.assertEqual(
            [(row.starts_at_ms, row.ends_at_ms) for row in intervals],
            [(8_000, 128_000), (128_000, 248_000)],
        )
        self.assertEqual(route_stat_deltas_at_ms_v1(intervals, 8_000), {
            "strength": 30.0,
        })
        self.assertEqual(route_stat_deltas_at_ms_v1(intervals, 128_000), {
            "stamina": -25.0,
            "strength": -25.0,
        })
        self.assertEqual(route_stat_deltas_at_ms_v1(intervals, 248_000), {})

    def test_isolated_wave_marginal_with_persistent_effect_fails_closed(self):
        persistent = CooldownUseV1(
            "rapid-growth",
            "rapid-growth",
            120_000,
            0,
            "CONSUMABLE",
            RAPID_GROWTH,
        )
        with self.assertRaisesRegex(ValueError, "cross-encounter state-aware"):
            allocate_raid_cooldown_packages_v1((
                EncounterCooldownCellV1(
                    "wave-1",
                    TRASH,
                    0,
                    (_package("rapid", 8, persistent),),
                ),
            ))


class V29TrinketClockTests(unittest.TestCase):
    # Independent expectations from the native v29 activation probes.
    CASES = (
        (21670, ActionRef(item_id=21670), 180_000, 0),
        (22954, ActionRef(item_id=22954), 120_000, 15_000),
        (20130, ActionRef(spell_id=24427), 360_000, 60_000),
        (23041, ActionRef(item_id=23041), 120_000, 20_000),
        (21180, ActionRef(item_id=21180), 120_000, 20_000),
        (23570, ActionRef(spell_id=29602), 120_000, 20_000),
    )

    @staticmethod
    def _trinket(item, slot=13, at=0):
        spec = TRINKET_CLOCKS[item]
        return CooldownUseV1(
            f"trinket.slot_{slot}", f"runtime_trinket_item:slot_{slot}",
            spec.personal_ms, at, "TRINKET", action=spec.action,
        )

    def test_p0_08_live_v29_activation_projection_and_shared_clocks(self):
        from o2o_dps import track_a_native_regression_v1 as native
        from o2o_dps.contra_fury_burst_inventory_v1 import (
            build_contra_fury_burst_inventory_v1, resolve_contra_fury_burst_guide_v1,
        )
        from o2o_dps.contra_turtle_burst_loadout_v1 import build_contra_turtle_burst_loadouts_v1
        from o2o_dps.simulator_cooldown_binding_v1 import (
            project_contra_turtle_resource_specs_for_request_v1, resolve_simulator_cooldown_bindings_v1,
        )
        from o2o_dps.upper_kara_burst_package_search_v1 import select_burst_route_resources_v1

        for item, action, personal, shared in self.CASES:
            with self.subTest(item=item), native.SimulatorBridgeDynamicV4(
                native._BRIDGE, cwd=PROJECT_ROOT
            ) as bridge:
                request, config = native._smoke_encounter(track_a=True)
                other = 21180 if item == 23041 else 23041
                items = request["raid"]["parties"][0]["players"][0]["equipment"]["items"]
                items[12:14] = [{"id": item}, {"id": other}]
                bridge.load_dynamic_v4(request, 19, config)
                native._first_press(bridge)
                snapshot = tuple(bridge.actions())
                projection = project_contra_turtle_resource_specs_for_request_v1(request)
                resolved = resolve_simulator_cooldown_bindings_v1(
                    snapshot, resource_specs=projection.resource_specs,
                )
                selection = select_burst_route_resources_v1(
                    build_contra_turtle_burst_loadouts_v1(request)[0],
                    build_contra_fury_burst_inventory_v1(), projection, resolved, snapshot,
                )
                self.assertIn(ActionRef(spell_id=12292), {r.action for r in selection.audit_bindings})
                self.assertNotIn(ActionRef(spell_id=12292), {r.action for r in selection.route_bindings})
                binding = next(r for r in selection.route_bindings if r.resource_id == "trinket.slot_13")
                self.assertEqual((binding.action, binding.cooldown_ms), (action, personal))
                guide = resolve_contra_fury_burst_guide_v1(snapshot, trinket_item_ids={13: item})
                self.assertGreater(guide.action_priorities[action], 0)
                self.assertTrue(bridge.act(binding.action).casted)
                self.assertEqual(native._native_action(bridge, action).ready_in_ms, personal)
                second = native._native_action(bridge, ActionRef(item_id=other))
                self.assertEqual((second.ready_in_ms, second.legal), (shared, shared == 0))
                clock = TRINKET_CLOCKS[item]
                self.assertEqual((clock.action, clock.personal_ms, clock.shared_lock_ms),
                                 (action, personal, shared))
                self.assertEqual(clock.shared_group, "offensive_trinket" if shared else None)

    def test_p0_08_dp_boundaries_include_independent_badge_and_personal_clock_across_slots(self):
        for item, _, personal, shared in self.CASES:
            with self.subTest(item=item):
                other = 21180 if item == 23041 else 23041
                first = self._trinket(item)
                for second, deadline in ((self._trinket(other, 14), shared),
                                         (self._trinket(item, 14), personal)):
                    for at in ({0} if deadline == 0 else {deadline - 1, deadline}):
                        cells = (
                            EncounterCooldownCellV1("a", TRASH, 0, (_package("a", 2, first),)),
                            EncounterCooldownCellV1("b", BOSS, at, (_package("b", 1, second),)),
                        )
                        result = allocate_raid_cooldown_packages_v1(cells)
                        self.assertEqual(len(result.assignments), 1 if at < deadline else 2)
                # An offensive trinket never locks an independent Badge.
                if shared:
                    combo = _package("combo", 5, first, self._trinket(21670, 14))
                    result = allocate_raid_cooldown_packages_v1((
                        EncounterCooldownCellV1("wave", TRASH, 0, (combo,)),))
                    self.assertEqual(result.total_marginal_value, 5)

    def test_p0_08_dp_flask_history_blocks_crest_until_30000_and_flask_until_330000(self):
        for item, deadline in ((23041, 30_000), (20130, 330_000), (21670, 0)):
            with self.subTest(item=item):
                cells = tuple(
                    EncounterCooldownCellV1(str(at), TRASH, at,
                        (_package("use", 9 if at < deadline else 1, self._trinket(item)),))
                    for at in sorted({0, max(0, deadline - 1), deadline})
                )
                result = allocate_raid_cooldown_packages_v1(
                    cells, initial_cooldown_offsets_ms={24427: -30_000},
                )
                self.assertEqual([r.raid_start_ms for r in result.assignments], [deadline])
        with self.assertRaisesRegex(ValueError, "exact native activation"):
            replace(self._trinket(20130), action=ActionRef(item_id=20130))
        with self.assertRaisesRegex(ValueError, "personal cooldown"):
            replace(self._trinket(20130), cooldown_ms=120_000)

    def test_p1_03_measured_flask_keeps_typed_activation_through_allocation(self):
        from o2o_dps.wave_action_sequence_search_v1 import ReplayStatusV1, ScheduleReplayOutcomeV1
        from o2o_dps.wave_cooldown_package_measurement_v1 import (
            CooldownActionBindingV1, measure_cooldown_package_from_outcomes_v1,
        )
        flask = ActionRef(spell_id=24427)
        baseline = ScheduleReplayOutcomeV1(
            seed=19, status=ReplayStatusV1.COMPLETE, state={"time_ms": 1000, "damage_done": 1},
            available_actions=(), receipts=(),
        )
        candidate = replace(baseline, state={"time_ms": 1000, "damage_done": 3}, receipts=({
            "accepted": True, "state_time_before_ms": 500, "action": flask.to_wire(),
        },))
        measured = measure_cooldown_package_from_outcomes_v1(
            package_id="flask", baseline_outcomes=(baseline,), candidate_outcomes=(candidate,),
            bindings=(CooldownActionBindingV1(flask, "trinket.slot_13", "slot_13", 360_000, "SPELL"),),
        )
        use, = measured.package.uses
        self.assertEqual(use.action, flask)
        self.assertEqual(use.to_dict()["clock_durations_ms"]["offensive_trinket"], 60_000)
        result = allocate_raid_cooldown_packages_v1((
            EncounterCooldownCellV1("a", TRASH, 0, (measured.package,)),
            EncounterCooldownCellV1("b", BOSS, 60_499, (_package("crest", 1, self._trinket(23041, 14)),)),
        ))
        self.assertEqual([r.encounter_id for r in result.assignments], ["a"])


if __name__ == "__main__":
    unittest.main()
