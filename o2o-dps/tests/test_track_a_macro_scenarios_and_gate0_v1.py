"""December fixture invariants, causal replay and live Linux v29 regression."""
from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path

import pytest

from o2o_dps.continuous_route_replay_v1 import (
    ContinuousRouteReplayStatusV1,
    ContinuousRouteReplayV1Error,
    FrozenContinuousRouteCellV1,
    FrozenContinuousRouteLaneV1,
    NativeContinuousRouteReplayV1,
    evaluate_continuous_held_out_route_v1,
)
from o2o_dps.sim_bridge import ActionRef, BackgroundDamageEventV1
from o2o_dps.sim_bridge_dynamic_v4 import SimulatorBridgeDynamicV4
from o2o_dps.track_a_mvp_scenarios_v1 import (
    CausalMEOccurrenceQueueV1,
    compile_causal_me_triggers,
    get_scenario,
    load_mvp_scenarios_v1,
    validate_mvp_scenarios_v1,
)
from o2o_dps.track_a_native_regression_v1 import (
    _BRIDGE,
    _smoke_encounter,
    run_gate0_native_regression,
)
from o2o_dps.wave_action_schedule_v1 import ScheduledActionPlan
from o2o_dps.wave_cooldown_package_measurement_v1 import CooldownActionBindingV1


ROOT = Path(__file__).resolve().parents[1]


def test_manifest_focal_builds_and_observed_gear_changes():
    data = load_mvp_scenarios_v1()
    validate_mvp_scenarios_v1()
    source = data["provenance"]
    assert source["manifest_sha256"] == "562738d3767a6fff98aa677fd8f05fb13d7a18e4b69ba6035668e3efb6f63716"
    assert (source["wow_build"], source["wow_client"]) == (7272, "1.18.1")
    assert set(data["profiles"]) == {"N_trash", "N_boss", "J_route", "J_anomalus"}
    for key, profile in data["profiles"].items():
        expected = ("Narcissly", "0x000000000066ADAE", "Human") if key.startswith("N_") else (
            "姬塔狂暴战", "0x000000000031704D", "Tauren"
        )
        assert (profile["player"], profile["guid"], profile["race"]) == expected
        assert len(profile["items"]) == len(profile["enchants"]) == 19
        assert profile["items"][15:17] == [55127, 0]
        assert profile["enchants"][15] == 1900
        assert profile["talent_trees"] == [
            "352000023320100000", "05055000503110500", "0000000000000000000"
        ]
        assert profile["talents_code"] == "21/30/0"
    assert data["profiles"]["J_anomalus"]["enchants"][2] == 2485
    assert [w["trinkets"] for w in data["scenarios"]["R1-A"]["waves"]] == [
        [21670, 55131], [21670, 55131], [21670, 23206], [23206, 55131], [23206, 23041],
    ]
    route = data["scenarios"]["R1-B"]["waves"]
    assert all(w["trinkets"] == [23041, 55131] for w in route)
    assert [w["buff_stacks"]["12292"] for w in route[1:3]] == [5, 5]


@pytest.mark.parametrize("sid,duration,damage,frames,gaps,counts", [
    ("S4", 21437, 46551, [11], [], [5]),
    ("S5", 64788, 89271, [23], [], [1]),
    ("S6", 79806, 165467, [12], [], [25]),
    ("R1-B", 157934, 201996, [10, 11, 12, 13, 14, 15], [5037, 2565, 1914, 4657, 10760], [1, 1, 3, 3, 5, 38]),
    ("R1-A", 175773, 232763, [20, 21, 22, 23, 24], [7155, 952, 8376, 23194], [2, 1, 5, 6, 7]),
])
def test_route_clocks_targets_and_focal_calibration(sid, duration, damage, frames, gaps, counts):
    scenario = get_scenario(sid)
    assert scenario["end_ms"] - scenario["start_ms"] == scenario["duration_ms"] == duration
    assert scenario["frames"] == frames
    assert scenario["inter_wave_gaps_ms"] == gaps
    assert [len(w["targets"]) for w in scenario["waves"]] == counts
    assert sum(w["focal_damage"] for w in scenario["waves"]) == damage
    assert all(t < 0 for t in scenario["initial_cooldown_offsets_ms"].values())
    for wave in scenario["waves"]:
        assert sum(r["damage"] for r in wave["focal_skill_damage"]) == wave["focal_damage"]
        for target in wave["targets"]:
            boss = wave["boss_guid"] == target["guid"]
            assert target["is_boss"] is boss
            assert target["classification"] == ("WORLDBOSS" if boss else "ELITE")
            if target["despawn_at_boss_end"]:
                assert target["slain_ms"] is target["hp_point"] is None
                assert target["censored_damage"] > 0
        for row in wave["raid_damage_trajectory"]:
            bg = row["raid_damage"] - row["focal_damage"]
            assert row["background_damage"] == bg
            assert row["background_dps"] == pytest.approx(
                bg * 1000 / (row["end_ms"] - row["start_ms"]), abs=0.00051
            )


def test_summon_ownership_affinities_and_boss_despawns():
    for sid, count, npc, hp, censored in (
        ("S6", 13, 59984, 32734, 0), ("R1-B", 26, 59982, 32834, 10)
    ):
        wave = get_scenario(sid)["waves"][-1]
        summons = [t for t in wave["targets"] if t["guid"].startswith("0xF140")]
        assert len(summons) == count
        assert all(t["owner_guid"] == wave["boss_guid"] and t["npc_id"] is None for t in summons)
        assert sum(t["despawn_at_boss_end"] for t in summons) == censored
        affinity, = [t for t in wave["targets"] if t["npc_id"] == npc]
        assert affinity["hp_point"] == hp
        if npc == 59982:
            assert (affinity["arrival_ms"], affinity["first_damage_event_ms"]) == (56930, 53507)
    echo = get_scenario("R1-A")["waves"][-1]
    assert sum(t["censored_damage"] or 0 for t in echo["targets"]) == 199545
    assert sum(t["despawn_at_boss_end"] for t in echo["targets"]) == 4


def test_s5_expose_replaces_sunder_and_background_excludes_focal():
    wave = get_scenario("S5")["waves"][0]
    ramp = wave["armor_debuff_ramp"]
    assert len(ramp) == 17
    assert [(r["offset_ms"], r["stacks"]) for r in ramp if r["spell_id"] == 11597] == [
        (2375, 1), (3079, 2), (4989, 3), (8023, 4), (11302, 0),
        (43555, 1), (44898, 2), (46424, 3), (46510, 4), (51064, 5),
    ]
    assert [(r["offset_ms"], r["stacks"]) for r in ramp if r["spell_id"] == 11198] == [
        (11303, 1), (41322, 0)
    ]
    assert wave["raid_damage_trajectory"][0]["background_dps"] == 8355.8
    assert wave["raid_damage_trajectory"][-1]["background_damage"] == 191416
    assert {r["spell_id"]: r["damage"] for r in wave["focal_skill_damage"]}[45961] == 19899


def test_causal_me_uses_live_wave_elapsed_and_never_dispatches_prefix_or_procs():
    data = load_mvp_scenarios_v1()
    references = {"S4": ["阿强赶快送"], "S5": ["联盟张柏芝", "永无信仰"],
                  "S6": ["挥剑断情"], "R1-B": ["Wsilence", "张楚嵐"], "R1-A": []}
    for sid, scenario in data["scenarios"].items():
        schedules = scenario["expert_schedules"]
        assert schedules[0]["guid"] == scenario["focal_guid"]
        assert [row["player"] for row in schedules[1:]] == references[sid]
        for row in schedules:
            assert (row["phase"], row["kind"]) == ("M_E", "retrospective_empirical")
            triggers = compile_causal_me_triggers(sid, player=row["player"])
            assert len(triggers) == sum(e["go_ms"] >= 0 for e in row["events"])
            for trigger in triggers:
                assert set(vars(trigger)) == {"frame", "at_or_after_ms", "spell_id", "item_id"}
                assert trigger.spell_id not in {12723, 26481, 51145}
                kwargs = dict(frame=trigger.frame, elapsed_ms=trigger.at_or_after_ms,
                              ready=True, legal_target_available=True, phase_eligible=True)
                assert trigger.eligible(**kwargs)
                for field in ("ready", "legal_target_available", "phase_eligible"):
                    assert not trigger.eligible(**{**kwargs, field: False})
                assert not trigger.eligible(**{**kwargs, "elapsed_ms": trigger.at_or_after_ms - 1})
    assert compile_causal_me_triggers("S4")[0].at_or_after_ms == 3437
    assert compile_causal_me_triggers("S4", player="阿强赶快送")[0].spell_id == 26480
    potion, = [t for t in compile_causal_me_triggers("R1-A") if t.item_id == 13442]
    assert (potion.frame, potion.at_or_after_ms) == (24, 13790)


def test_loader_fails_on_drift_and_returns_independent_copies():
    data = load_mvp_scenarios_v1()
    data["scenarios"]["S4"]["waves"][0]["targets"][0]["is_boss"] = True
    with pytest.raises(ValueError):
        validate_mvp_scenarios_v1(data)
    assert not get_scenario("S4")["waves"][0]["targets"][0]["is_boss"]
    with pytest.raises(KeyError):
        get_scenario("unknown")
    data = load_mvp_scenarios_v1()
    data["profiles"]["N_trash"]["enchants"][0] += 1
    with pytest.raises(ValueError):
        validate_mvp_scenarios_v1(data)


def test_registry_v29_cooldowns_and_activation_ids():
    registry = json.loads((ROOT / "mechanics/registry/turtle_1_18_1/warrior_fury.json").read_text())
    rows = {r["key"]: r["implementation"] for r in registry["mechanics"]}
    for key, spell, seconds, on_gcd in (
        ("warrior.sweeping_strikes", 12292, 30, False),
        ("warrior.berserker_rage", 18499, 30, True),
        ("warrior.recklessness", 1719, 1800, True),
        ("item.goblin_sapper_charge", 13241, 300, False),
        ("item.mighty_rage_potion", 17528, 120, False),
    ):
        row = rows[key]
        assert (row["spell_id"], row["cooldown_seconds"], row["triggers_gcd"]) == (spell, seconds, on_gcd)
    assert rows["item.goblin_sapper_charge"]["shared_cooldown_seconds"] == 60
    assert rows["item.mighty_rage_potion"]["shared_cooldown_seconds"] == 120
    assert rows["warrior.sweeping_strikes"]["charges"] == 5


def test_live_online_replay_rearms_all_five_r1b_sweeping_opportunities():
    # Use the six observed R1-B clocks on the controlled two-target native
    # smoke encounter. This isolates rearming from historical DPS calibration.
    request, config = _smoke_encounter(track_a=True)
    scenario = get_scenario("R1-B")
    request["encounter"]["duration"] = scenario["duration_ms"] / 1000
    config = replace(config, idle_advance_horizon_ms=scenario["duration_ms"])
    triggers = [t for t in compile_causal_me_triggers("R1-B") if t.spell_id == 12292]
    cells = tuple(
        FrozenContinuousRouteCellV1(
            w["encounter_id"], w["route_start_ms"], 1,
            tuple(ScheduledActionPlan(1 + t.at_or_after_ms, wait_ms=1)
                  for t in triggers if t.frame == w["frame"]),
        )
        for w in scenario["waves"]
    )
    items = request["raid"]["parties"][0]["players"][0]["equipment"]["items"]
    equipment = tuple((f"slot_{i:02d}", item["id"]) for i, item in enumerate(items) if item.get("id"))
    lane = FrozenContinuousRouteLaneV1("live", cells, equipment, (("sweeping_strikes", 1),), (2,))
    sweep = CooldownActionBindingV1(ActionRef(spell_id=12292), "sweep", "sweep", 30000, "SPELL")
    frames = {w["encounter_id"]: w["frame"] for w in scenario["waves"]}

    choose_sweep = CausalMEOccurrenceQueueV1(
        triggers, frames, phase_eligible=lambda d: len(d.attackable_target_indexes) > 1,
    )

    replay = NativeContinuousRouteReplayV1(
        lambda: SimulatorBridgeDynamicV4(_BRIDGE, cwd=ROOT),
        lambda bridge, seed: bridge.load_dynamic_v4(request, seed, config), lane,
        cooldown_bindings=(sweep,), route_clock_zero_ms=0, schedule_mode="online_reschedule",
        development_checkpoints=True,
        initial_cooldown_offsets_ms=scenario["initial_cooldown_offsets_ms"],
        online_cooldown_gate=choose_sweep,
    )
    outcome = replay.replay(19)
    assert outcome.status is ContinuousRouteReplayStatusV1.FRONTIER, outcome.invalid_reason
    assert len(outcome.cells) == 6
    assert len({w.environment_generation for w in outcome.state_witnesses}) == 1
    assert [u.route_time_ms for u in outcome.realized_uses] == [2264, 32532, 70862, 103588, 134073]
    assert all(u.ready_in_ms_after_accept == 30000 for u in outcome.realized_uses)


def test_live_route_potion_sapper_and_both_trinkets_survive_wave_boundaries():
    request, config = _smoke_encounter()
    request["encounter"]["duration"] = 160
    config = replace(config, idle_advance_horizon_ms=160000)
    player = request["raid"]["parties"][0]["players"][0]
    player.update(profession1="Engineering", consumes={
        "defaultPotion": "MightyRagePotion", "sapperExplosive": "SapperGoblinSapper",
    })
    equipment = tuple((f"slot_{i:02d}", item["id"])
                      for i, item in enumerate(player["equipment"]["items"]) if item.get("id"))
    bindings = tuple(
        CooldownActionBindingV1(ActionRef(item_id=item), key, group, duration, "ITEM")
        for item, key, group, duration in (
            (13442, "potion", "combat_potion", 120000),
            (10646, "sapper", "engineering_explosive", 300000),
            (23041, "trinket.slot_13", "runtime_trinket_item:slot_13", 120000),
            (21180, "trinket.slot_14", "runtime_trinket_item:slot_14", 120000),
        )
    )
    cells = tuple(
        FrozenContinuousRouteCellV1(str(i), t, 1, (ScheduledActionPlan(1, wait_ms=1),))
        for i, t in enumerate((0, 19999, 20000, 119999, 120000, 140000))
    )
    replay = NativeContinuousRouteReplayV1(
        lambda: SimulatorBridgeDynamicV4(_BRIDGE, cwd=ROOT),
        lambda bridge, seed: bridge.load_dynamic_v4(request, seed, config),
        FrozenContinuousRouteLaneV1("items", cells, equipment, (("flurry", 5),), (2,)),
        cooldown_bindings=bindings, route_clock_zero_ms=0, schedule_mode="online_reschedule",
        development_checkpoints=True,
        resource_quantities={"potion": 2, "sapper": 1},
        online_cooldown_gate=lambda d: d.ready and (d.action.item_id != 21180 or d.route_time_ms > 0),
    )
    outcome = replay.replay(19)
    assert outcome.status is ContinuousRouteReplayStatusV1.FRONTIER, outcome.invalid_reason
    assert [(u.route_time_ms, u.action.item_id) for u in outcome.realized_uses] == [
        (0, 13442), (0, 10646), (0, 23041), (20000, 21180),
        (120000, 13442), (120000, 23041), (140000, 21180),
    ]


def test_live_gate0_all_eight_cases_and_original_wave69_seed_pairs():
    report = run_gate0_native_regression()
    cases = report["cases"]
    assert report["passed"], json.dumps(report, ensure_ascii=False)
    assert set(cases) == {f"case_{i}" for i in range(1, 9)}
    assert all(case["passed"] for case in cases.values())
    assert cases["case_1"]["side_introduced"] and cases["case_1"]["hp_sync_errors"] == 0
    assert cases["case_2"]["side_damage"] == 0 and not cases["case_2"]["side_introduced"]
    assert cases["case_3"]["gcd_ms"] == 1500 and cases["case_3"]["d15_gcd_blocks"] == [18499, 1680]
    assert cases["case_4"]["primary_damage"] == 1 and cases["case_4"]["clear_ms"] == 900
    assert cases["case_5"]["shared_cd_ms"] == cases["case_5"]["slot_14_activated_at_ms"] == 20000
    for key in ("high", "low", "predecessor"):
        row = cases["case_6"][key]
        assert row["predecessor_rage"] == row["successor_rage"]
        assert row["gap_ms"] == 5037 and row["unlock_at_ms"] == 5362
        assert row["wake_source"] == "ROUTE_DEATH_GATE_UNLOCK"
    panel = cases["case_7"]
    assert report["provenance"] == panel["provenance"] == "development_smoke"
    assert panel["hp_sync_checks"] > 0
    assert all(seed["hp_sync_checks"] > 0 and seed["hp_sync_errors"] == 0 for seed in panel["seeds"])
    assert panel["controller"] == "CONTRA_NEW"
    assert panel["valid_seeds"] == panel["total_seeds"] == 32
    assert panel["hp_sync_errors"] == 0
    assert [(s["simulator_seed"], s["teammate_seed"]) for s in panel["seeds"]] == [
        (2026120101 + i, 2026220101 + i) for i in range(32)
    ]
    assert cases["case_8"]["weapon_id"] == 55127
    assert cases["case_8"]["retained_rage"] == 25
    assert cases["case_8"]["slam"]["secondary_spell_id"] == 12723
    assert cases["case_8"]["whirlwind"]["secondary_spell_id"] == 26654
    timing = cases["case_8"]["slam_timing"]
    assert timing["hasted_ms"] < timing["normal_ms"]
    assert timing["canceled_ms"] == 300


@pytest.mark.parametrize("mode", ["frozen_exact", "online_reschedule"])
def test_p0_02_live_v29_paired_gate_one_before_damage_deltas(mode):
    request, config = _smoke_encounter()
    player = request["raid"]["parties"][0]["players"][0]
    player["consumes"] = {"defaultPotion": "MightyRagePotion"}
    equipment = tuple((f"slot_{i:02d}", item["id"])
                      for i, item in enumerate(player["equipment"]["items"]) if item.get("id"))
    config = replace(config, background_damage_events=tuple(
        BackgroundDamageEventV1(i, 325, i, f"clear-{i}", 1_000_000) for i in (0, 1)
    ))
    potion = CooldownActionBindingV1(ActionRef(item_id=13442), "mighty", "combat_potion", 120000, "ITEM")
    cell = FrozenContinuousRouteCellV1("wave", 0, 1, (ScheduledActionPlan(1, wait_ms=500),))

    def lane(name, stock=1, history=None):
        return NativeContinuousRouteReplayV1(
            lambda: SimulatorBridgeDynamicV4(_BRIDGE, cwd=ROOT),
            lambda bridge, seed: bridge.load_dynamic_v4(request, seed, config),
            FrozenContinuousRouteLaneV1(name, (cell,), equipment, (("flurry", 5),), (2,)),
            cooldown_bindings=(potion,), route_clock_zero_ms=0, schedule_mode=mode,
            resource_quantities={} if stock is None else {"mighty": stock},
            initial_cooldown_offsets_ms=history,
        )

    candidate = lane("candidate")
    baseline = lane("baseline")
    result = candidate.replay(19)
    assert result.status is ContinuousRouteReplayStatusV1.COMPLETE, result.invalid_reason
    assert result.gate1_receipt is not None
    score = evaluate_continuous_held_out_route_v1(candidate, baseline, evaluation_seeds=(19,))
    assert score["summary"]["paired_seed_count"] == 1
    for unequal in (lane("baseline", 0), lane("baseline", None),
                    lane("baseline", history={17528: -40_000}),
                    lane("baseline", history={17546: -40_000})):
        with pytest.raises(ContinuousRouteReplayV1Error, match="Gate 1"):
            evaluate_continuous_held_out_route_v1(candidate, unequal, evaluation_seeds=(19,))


@pytest.mark.parametrize("mode", ["frozen_exact", "online_reschedule"])
def test_p0_02_live_track_a_profile_controls_scheduler_permissions_and_stock(mode):
    from o2o_dps.cat_warrior_evil_policy_v1 import WarriorEvilProfileV1
    from o2o_dps.track_a_capability_parity_receipt_v1 import TrackACapabilityParityReceiptV1
    from o2o_dps.track_a_historical_build_v1 import build_track_a_historical_v1
    from o2o_dps.track_a_native_capabilities_v1 import TrackAPressSessionV1

    build = build_track_a_historical_v1(
        juju_flurry=True, trinkets=(23570, 23041),
        background_damage_events=tuple(
            BackgroundDamageEventV1(i, 1200, i, f"clear-{i}", 100_000) for i in (0, 1)
        ),
    )
    profile = WarriorEvilProfileV1(
        sweeping_enabled=True, recklessness_enabled=True, death_wish_enabled=True,
        potion_enabled=True, sapper_enabled=True, juju_flurry_enabled=True,
    )
    stock = {"mighty_rage_potion": 1, "goblin_sapper_charge": 1, "juju_flurry": 2}
    history = {17546: -40_000, 24427: -30_000}
    receipts = {}
    for name in ("a", "b"):
        with SimulatorBridgeDynamicV4(_BRIDGE, cwd=ROOT) as bridge:
            session = TrackAPressSessionV1.load(
                bridge, build, 19, profile, lane_id=name, resource_quantities=stock,
                initial_cooldown_offsets_ms=history,
            )
            bridge.configure_press_clock(200)
            session.press(bridge, bridge.advance())
            receipts[name] = TrackACapabilityParityReceiptV1.from_session(session)

    equipment = tuple((f"slot_{i:02d}", item) for i, item in enumerate(receipts["a"].gear) if item)
    bindings = tuple(
        CooldownActionBindingV1(r.action, r.key, r.shared_group or r.key, r.personal_ms,
                                "ITEM" if r.action.item_id else "SPELL")
        for r in receipts["a"].resources
    )
    cell = FrozenContinuousRouteCellV1("wave", 0, 1, (ScheduledActionPlan(1, wait_ms=1500),))

    def lane(name, *, attached=True, permissions=bindings, quantities=stock):
        return NativeContinuousRouteReplayV1(
            lambda: SimulatorBridgeDynamicV4(_BRIDGE, cwd=ROOT),
            lambda bridge, seed: bridge.load_dynamic_v4(build.request, seed, build.dynamic),
            FrozenContinuousRouteLaneV1(name, (cell,), equipment, (("flurry", 5),), (2,)),
            cooldown_bindings=permissions, route_clock_zero_ms=0, schedule_mode=mode,
            resource_quantities=quantities, initial_cooldown_offsets_ms=history,
            capability_receipt=receipts[name] if attached else None,
        )

    def score(**changes):
        return evaluate_continuous_held_out_route_v1(
            lane("a", **changes), lane("b", **changes), evaluation_seeds=(19,),
        )

    result = score()
    assert result["summary"]["paired_seed_count"] == 1
    assert result["contract"]["gate1_verified_before_scoring"]
    for changes in ({"attached": False}, {"permissions": bindings[1:]},
                    {"quantities": {**stock, "juju_flurry": 1}}):
        with pytest.raises(ContinuousRouteReplayV1Error, match="Gate 1"):
            score(**changes)
