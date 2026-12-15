"""Track A unit boundaries and mandatory, unmocked v29 external-press replay."""

from collections import Counter
from copy import deepcopy
from dataclasses import replace
import gzip
from hashlib import sha256
from itertools import islice
import json
from pathlib import Path

import pytest

from o2o_dps import chronicle_external_historical_fury_policy_v3 as chronicle
from o2o_dps import historical_named_warrior_episode_adapter_v1 as named
from o2o_dps import offline_wave_policy_v1 as wave
from o2o_dps.cat_fury_ordered_sink_executor_v5 import (
    CatSimulatorControlFacadeV5, CatSimulatorItemActionBindingV5,
)
from o2o_dps.cat_warrior_evil_policy_v1 import (
    WarriorEvilProfileV1, choose_cat_warrior_evil_action as cat,
)
from o2o_dps.contra260817_fury_full_policy_v3 import SOURCE_DEFAULT_PROFILE_V3
from o2o_dps.contra260817_fury_ordered_sink_executor_v4 import (
    Contra260817ItemActionBindingV4, ContraCastHistoryV4,
)
from o2o_dps.contra260817_xxkbz_policy_v1 import (
    ContraBurstStageV1, ContraXXKBZProfileV1, contra_xxkbz_mode,
    choose_contra_xxkbz_action as contra,
)
from o2o_dps.deployed_contra_runtime_binding_v1 import load_deployed_contra_runtime_binding_v1
from o2o_dps.development_wave_panel_v1 import DEFAULT_BINDING
from o2o_dps.exact_historical_fury_wowsims_request_v1 import compose_exact_historical_fury_wowsims_request_v1
from o2o_dps.expert_proposals import ACTION_KEY_TO_REF
from o2o_dps.offline_route_baseline_program_v1 import (
    CAT, CONTRA_NEW, ImportedBaselineWaveProgramSessionV1,
    freeze_native_inventory_baseline_programs_from_named_route_v1,
)
from o2o_dps.sim_bridge import ActionRef, AvailableAction, BackgroundDamageEventV1
from o2o_dps.sim_bridge_dynamic_v2 import DynamicAttackabilityEventV2, DynamicEffectiveArmorEventV2
from o2o_dps.sim_bridge_dynamic_v4 import SimulatorBridgeDynamicV4
from o2o_dps.sim_bridge_dynamic_v6 import RouteDeathGateConfigV1, RouteDeathGateV1, SimulatorBridgeDynamicV6
from o2o_dps.track_a_capability_parity_receipt_v1 import (
    TrackACapabilityParityReceiptV1, verify_track_a_capability_parity,
)
from o2o_dps.track_a_historical_build_v1 import TrackATargetV1, UTK_SNAPSHOTS, build_track_a_historical_v1
from o2o_dps.track_a_native_capabilities_v1 import (
    GCD_MS, ITEM_EFFECTS, NATIVE_ACTION_LANES, NATIVE_ACTION_REFS, TRINKET_ACTIVATION_MAP,
    SWEEPING_COST, SWEEPING_COOLDOWN_MS, TACTICAL_MASTERY_CAP,
    TrackAPressSessionV1, TrackAStateV1, canonical_cast_name, resolve_dynamic_inventory_readiness,
)

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "bin/o2obridge.seedfix-v29.route-fresh-pull.withdb.goamd64v1.linux-amd64"
CATALOG = ROOT / "offline_data/derived/historical_build_catalog/v1/catalog.jsonl.gz"
WW, SLAM, SS = "warrior.whirlwind", "warrior.slam", "warrior.sweeping_strikes"
HS, CLEAVE, EXECUTE = "warrior.heroic_strike", "warrior.cleave", "warrior.execute"
BATTLE, BERSERKER = "warrior.battle_stance", "warrior.berserker_stance"
DW, RECK, BR = "warrior.death_wish", "warrior.recklessness", "warrior.berserker_rage"
FLURRY = frozenset({"warrior.flurry"})
CAT_PROFILE = WarriorEvilProfileV1(
    sweeping_enabled=True, death_wish_enabled=True, death_wish_boss_only=False,
    recklessness_enabled=True, potion_enabled=True, sapper_enabled=True,
)
CONTRA_PROFILE = ContraXXKBZProfileV1(burst_enabled=True, stage1=ContraBurstStageV1(always=True))


def _action(key, cd=0, legal=True):
    return AvailableAction(
        0, NATIVE_ACTION_REFS[key], key, legal and cd == 0, cd, NATIVE_ACTION_LANES[key] == "gcd",
        result_bearing=key in {WW, SLAM, EXECUTE},
    )


def _state(*keys, ww_cd=None, **kwargs):
    actions = tuple(_action(k) for k in keys)
    if ww_cd is not None:
        actions += (_action(WW, ww_cd),)
    return TrackAStateV1(actions=actions, **kwargs)


@pytest.mark.parametrize("spell,key,lane", [
    (12292, SS, "off_gcd"), (18499, BR, "gcd"), (1719, RECK, "gcd"),
    (45961, SLAM, "gcd"), (12328, DW, "gcd"), (2687, "warrior.bloodrage", "off_gcd"),
])
def test_catalog_and_opt_in_chronicle_lanes(spell, key, lane):
    assert len(chronicle.ACTION_ONTOLOGY) == 15
    assert ACTION_KEY_TO_REF[key] == ActionRef(spell_id=spell)
    assert wave._LANE_BY_KEY[key] == named.action_spec({"id": spell}).lane == lane
    result = chronicle.classify_action_event(event_type="START", spell={"id": spell}, track_a=True)
    assert (result.action_key, result.lane) == (key, lane)
    if key in (SS, BR, RECK):
        assert chronicle.classify_action_event(event_type="START", spell={"id": spell}).action_key is None


@pytest.mark.parametrize("spell,item", [
    (26480, 21670), (29602, 23570), (24427, 20130), (17546, 13458),
    (17528, 13442), (13241, 10646), (28777, 23041), (28866, 22954), (45425, 61181),
])
def test_causal_item_evidence_and_typed_actuator(spell, item):
    observed = {"phase": "START", "spell": {"id": spell}}
    evidence = {"equipped_item_ids" if item in TRINKET_ACTIVATION_MAP else "consume_item_ids": [item]}
    key = ITEM_EFFECTS[spell][1]
    event = dict(event_type="START", spell=observed["spell"])
    assert named._classify_action(event)["policy_decision_label"] is False
    assert named._classify_action({**event, **evidence})["action_key"] == key
    assert chronicle.classify_action_event(**event, track_a=True).action_key is None
    assert chronicle.classify_action_event(**event, track_a=True, **evidence).action_key == key
    assert chronicle.classify_action_event(**event, track_a=True, **evidence, payload_item_id=999).action_key is None
    if spell in (26480, 29602, 24427, 17546):
        assert wave._canonical_action(observed) is None
    ref = TRINKET_ACTIVATION_MAP.get(item, ActionRef(item_id=item))
    assert wave._canonical_action(observed, **evidence)[:3] == (key, ref, "off_gcd")
    assert chronicle.TRACK_A_ACTIVATIONS_V4[spell] == ref


@pytest.mark.parametrize("spell", [12723, 26654, 26481, 51145])
def test_no_outcomes_as_casts(spell):
    for phase in ("START", "GO"):
        event = {"event_type": phase, "spell": {"id": spell}}
        assert chronicle.classify_action_event(**event, track_a=True).role == chronicle.ROLE_CONTROLLED_OUTCOME
        assert not named._classify_action(event)["policy_decision_label"]
        assert wave._canonical_action({**event, "phase": phase, "action_key": SS}) is None


def test_track_a_chronicle_clean_eligibility_and_anchored_inventory():
    from test_chronicle_external_historical_fury_policy_v3 import _append, _inventory_record, _player

    trace, transitions = [], []
    for i, (phase, spell) in enumerate([("START", 29602), ("GO", 29602), ("FAIL", 12292), ("START", 12292)]):
        _append(trace, transitions, event_type=phase, spell_id=spell, name="test", timestamp_ms=1000 + 10*i)
    player = _player(transitions)
    player["eligibility_observation"] = {"team_behavior_candidate_filter_passed": True,
                                         "historical_fury_candidate_filter_passed": False}
    record = _inventory_record(event_index=0, message_ordinal=0, item_id=23570)
    record["gear"][0]["slot_index"] = 12
    record["talents"]["summary"] = [21, 30, 0]
    index = chronicle.CharacterInventoryIndex([record])
    inputs = dict(instance_ref="instance-1", encounter_id="encounter-1")
    snap, _ = index.select(**inputs, player_guid=player["player"]["guid"], event_index=1)
    assert chronicle.track_a_eligible(player, snap)
    assert not chronicle.track_a_eligible(player, replace(snap, talent_summary=(17, 34, 0)))
    result = chronicle.process_player_transitions(
        player=player, trace=trace, inventory_index=index, track_a=True, **inputs,
    )
    assert [d.action_key for d in result.decisions] == ["item.jom_gabbar", SS]
    assert result.audit["paired_go_deduplicated"] == result.audit["failed_attempts_excluded"] == 1
    player["eligibility_observation"]["team_behavior_candidate_filter_passed"] = False
    assert not chronicle.track_a_eligible(player, snap)


def test_track_a_exact_catalog_admission_and_controlled_fields():
    with gzip.open(CATALOG, "rt") as stream:
        segment = json.loads(next(islice(stream, 1813, None)))
    controlled = build_track_a_historical_v1()
    controlled.player["profession2"] = "Blacksmithing"

    def compose(data):
        return compose_exact_historical_fury_wowsims_request_v1(
            data, catalog_path=CATALOG, catalog_line_number=1814, controlled_request=controlled.request,
        )

    result = compose(segment)
    player = result["request"]["raid"]["parties"][0]["players"][0]
    assert result["historical_runtime_executable"] and result["weapon_mode"] == "TWO_HAND"
    assert player["equipment"]["items"][14]["id"] == 22798 and player["equipment"]["items"][15] == {}
    assert player["warrior"]["options"]["ravagerRank"] == 2
    assert player["consumes"] == controlled.player["consumes"]
    assert (player["profession1"], player["profession2"]) == ("Engineering", "Blacksmithing")
    for change in ("offhand", "weapon", "summary", "warrior.sweepingStrikes", "warrior.deathWish"):
        bad = deepcopy(segment)
        slots = {row["inventory_slot"]: row for row in bad["equipment"]["slots"]}
        if change == "offhand":
            slots[17]["status"] = "UNKNOWN"
        elif change == "weapon":
            slots[16]["coverage"]["item"]["weapon_mode"] = "ONE_HAND"
        elif change == "summary":
            bad["talents"]["original_summary"] = [20, 31, 0]
        else:
            next(row for row in bad["talents"]["semantic_ranks"] if row["talent_id"] == change)["rank"] = 0
        with pytest.raises(ValueError, match="21/30/0"):
            compose(bad)


@pytest.mark.parametrize("actor", UTK_SNAPSHOTS)
def test_december_actor_slots_coverage_and_live_v6_load(actor):
    gate = RouteDeathGateConfigV1((RouteDeathGateV1(0, (0,), (1,), 100),))
    build = build_track_a_historical_v1(actor, route_gates=gate)
    player, snapshot = build.player, build.snapshot
    items = player["equipment"]["items"]
    assert len(items) == 17 and items[15] == {}
    for index, slot in enumerate((1, 2, 3, 15, 5, 9, 10, 6, 7, 8, 11, 12, 13, 14, 16, 17, 18)):
        assert items[index].get("id", 0) == snapshot.items[slot-1]
        assert items[index].get("enchant", 0) == snapshot.enchants[slot-1]
    assert player["talentsString"] == "3020502033201-0505000501501005"
    assert player["warrior"]["options"]["ravagerRank"] == 3
    assert player["consumes"]["mainHandImbue"] == "Windfury"
    assert player["profession1"] == "Engineering"
    assert build.request["raid"]["buffs"]["strengthOfEarthTotem"] == 2
    assert player["buffs"]["blessingOfKings"] is True
    warnings = " ".join(build.coverage_warnings)
    for item in {55127, 55131, 23073, 2485}.intersection(snapshot.items + snapshot.enchants):
        assert f"{item} STATIC_STATS_ONLY" in warnings
    with SimulatorBridgeDynamicV6(BRIDGE) as bridge:
        bridge.load(build.request, 19)
        state = bridge.load_dynamic_v6(build.request, 19, build.dynamic, gate).state
        assert state["num_targets"] == 1 and state["oh_swing_remaining_ms"] is None
        actions = {a.action: a for a in bridge.actions()}
        assert ACTION_KEY_TO_REF["warrior.bloodthirst"] not in actions
        for key in (SS, SLAM, DW, RECK, BR, "warrior.bloodrage", "item.mighty_rage_potion", "item.goblin_sapper_charge"):
            assert actions[NATIVE_ACTION_REFS[key]].triggers_gcd == (NATIVE_ACTION_LANES[key] == "gcd")
        assert actions[NATIVE_ACTION_REFS[SLAM]].result_bearing


def test_single_armor_owner_live_v29():
    events = (DynamicEffectiveArmorEventV2(0, 0, 0, 2486),)
    with pytest.raises(ValueError):
        build_track_a_historical_v1(armor_mode="native", effective_armor_events=events)
    with SimulatorBridgeDynamicV4(BRIDGE) as bridge:
        for rows, expected in [((), 605), (events, 2486)]:
            build = build_track_a_historical_v1(effective_armor_events=rows)
            assert all(value == (not rows) for value in build.request["raid"]["debuffs"].values())
            bridge.load_dynamic_v4(build.request, 19, build.dynamic)
            bridge.configure_press_clock(1000, 900)
            state = bridge.advance()
            assert state["time_ms"] == 900 and state["target_armor"] == expected


@pytest.mark.parametrize("item", TRINKET_ACTIVATION_MAP)
def test_live_v29_trinket_and_berserker_rage_lanes(item):
    build = build_track_a_historical_v1(
        trinkets=(item, 55131), stance="WarriorStanceBerserker",
    )
    with SimulatorBridgeDynamicV4(BRIDGE) as bridge:
        bridge.load_dynamic_v4(build.request, 19, build.dynamic)
        bridge.configure_press_clock(200)
        bridge.advance()
        equipped = {13: item, 14: 55131}
        assert resolve_dynamic_inventory_readiness(equipped, bridge.actions()) == {13: True, 14: False}
        activation = bridge.act(TRINKET_ACTIVATION_MAP[item])
        assert activation.casted and not activation.consumes_decision
        assert not resolve_dynamic_inventory_readiness(equipped, bridge.actions())[13]
        rage = bridge.act(NATIVE_ACTION_REFS[BR])
        assert rage.casted and rage.consumes_decision and rage.state["gcd_remaining_ms"] == 1500


def test_inventory_no_aliases_and_refresh_after_rejection_and_shared_cd():
    assert TRINKET_ACTIVATION_MAP == {
        23041: ActionRef(item_id=23041), 22954: ActionRef(item_id=22954),
        21670: ActionRef(item_id=21670), 21180: ActionRef(item_id=21180),
        23570: ActionRef(spell_id=29602), 20130: ActionRef(spell_id=24427),
    }
    equipped = {13: 23570, 14: 20130}
    jom, flask = _action("item.jom_gabbar"), _action("item.diamond_flask")
    for wrong in (replace(jom, triggers_gcd=True), replace(jom, legal=False),
                  replace(jom, action=ActionRef(item_id=23570)), replace(jom, ready_in_ms=1)):
        assert resolve_dynamic_inventory_readiness(equipped, (wrong, flask)) == {13: False, 14: True}
    for binding in (CatSimulatorItemActionBindingV5, Contra260817ItemActionBindingV4):
        assert binding("inventory:14", flask.action).action == flask.action
        with pytest.raises(ValueError, match="native trinket activation"):
            binding("inventory:13", ActionRef(item_id=23570))
    build = build_track_a_historical_v1(trinkets=(23570, 20130))
    with SimulatorBridgeDynamicV4(BRIDGE) as bridge:
        bridge.load_dynamic_v4(build.request, 19, build.dynamic)
        bridge.configure_press_clock(10_000)
        bridge.advance()
        controls = CatSimulatorControlFacadeV5(bridge, item_bindings=(
            CatSimulatorItemActionBindingV5("inventory:13", jom.action),
            CatSimulatorItemActionBindingV5("inventory:14", flask.action),
        ))
        assert controls.cat_use_inventory_item(13).accepted
        assert not controls.cat_use_inventory_item(14).accepted
        assert not any(resolve_dynamic_inventory_readiness(equipped, bridge.actions()).values())
        for _ in range(2):
            bridge.finish_press()
            raw = bridge.advance()
        assert raw["time_ms"] == 20_000
        assert controls.cat_use_inventory_item(14).accepted
        assert controls.used_locators == ("inventory:13", "inventory:14", "inventory:14")


def test_offline_mode_rechecks_typed_trinket_without_permanent_lock():
    from test_offline_wave_policy_v1 import _binding, _episode, _execution_receipt, _observation, _start

    policy = wave.compile_offline_wave_feedback_policy_v1(_episode([
        _start("unmapped", at_ms=0, index=0, spell_id=29602),
        _start(WW, at_ms=100, index=1),
    ]), equipped_item_ids=(23570,))
    session = wave.OfflineWaveFeedbackSessionV1(policy, _binding(policy), equipped={13: 23570})
    jom = _action("item.jom_gabbar")
    for time, cooldown, use in [(0, 0, True), (100, 119900, False), (500, 119500, False), (120000, 0, True)]:
        decision = session(_observation(time), (replace(jom, ready_in_ms=cooldown), _action(WW)))
        assert tuple(p.action for p in decision.optional_off_gcd_prefixes) == ((jom.action,) if use else ())
        session.record_last_execution_receipt_v1(decision, _execution_receipt(decision, state_time_ms=time))
    assert session.readiness_checks == 4


def test_contra_canonical_history_and_cancel():
    for cn, en, key in [("旋风斩", "Whirlwind", WW), ("猛击", "Slam", SLAM), ("嗜血", "Bloodthirst", "warrior.bloodthirst")]:
        assert canonical_cast_name(cn) == canonical_cast_name(en) == canonical_cast_name(key) == key
    assert canonical_cast_name("") == ""
    history = ContraCastHistoryV4()
    casting = {"time_ms": 200, "current_cast": {"action": {"spell_id": 45961}, "remaining_ms": 1800}}
    assert history.observe({"time_ms": 0}, "旋风斩") == WW
    assert history.observe(casting, SLAM) == WW
    history.cancel_slam()
    assert history.observe({"time_ms": 2200}) == WW and history.last_slam_completed_ms is None
    history.observe(dict(casting, time_ms=2300), "猛击")
    assert history.observe({"time_ms": 4200}) == SLAM and history.last_slam_completed_ms == 4100
    assert history.observe({"time_ms": 4300}, "战斗怒吼") == SLAM


def test_frozen_route_2h_evidence_and_guid_classifications():
    build = build_track_a_historical_v1(trinkets=(23570, 20130))
    targets = {"guid0": "WORLDBOSS", "guid1": "ELITE"}
    for target, guid in zip(build.request["encounter"]["targets"], targets):
        target["name"] = guid
    native = {
        "request": build.request, "dynamic_config": build.dynamic.to_wire(),
        "occurrence_index_registry": [{"target_index": i, "target_guid": g} for i, g in enumerate(targets)],
        "responsive_case_receipt": {"source": {"instance_id": "raid", "focal_player_guid": "N"}},
    }
    names = [str(row["id"]) for row in build.player["equipment"]["items"] if row.get("id")]
    exact = dict(request=build.request, equipped_item_names=names, source_identity={"player_guid": "N"})
    # The existing runtime artifact belongs to the shared checkout in a nested worktree.
    path = DEFAULT_BINDING
    if not path.is_file():
        path = (ROOT / "offline_data").resolve().parent / path.relative_to(ROOT)
    kwargs = dict(
        metadata={"id": "raid", "units": {g: {"name": g} for g in targets}},
        exact_build=exact, source_metadata_artifact_sha256="a" * 64,
        deployed_runtime_binding=load_deployed_contra_runtime_binding_v1(path),
        target_classifications_by_guid=targets,
    )
    freeze = freeze_native_inventory_baseline_programs_from_named_route_v1
    with pytest.raises((ValueError, RuntimeError), match="TWO_HAND"):
        freeze(native, **kwargs)
    exact.update(weapon_mode="TWO_HAND", offhand_status="OBSERVED_EMPTY")
    custom = replace(SOURCE_DEFAULT_PROFILE_V3, profile_id="explicit-burst", burst_enabled=True)
    with pytest.raises(ValueError, match="source-default"):
        freeze(native, **kwargs, contra_profile=custom)
    programs = freeze(native, **kwargs, contra_profile=custom, allow_custom_profile=True)
    for key in (CAT, CONTRA_NEW):
        config = json.loads(programs[key].adapter_authority_json)
        assert config["receipt"]["equipped_slot_names"][-3:] == ["55127", None, "55510"]
        assert [config["target_contexts"][str(i)]["target_classification"] for i in (0, 1)] == ["worldboss", "elite"]
        assert [ActionRef.from_wire(r["action"]).spell_id for r in config["inputs"]["item_action_bindings"]] == [29602, 24427]
    session = ImportedBaselineWaveProgramSessionV1(
        programs[CONTRA_NEW], runtime_binding=wave.OfflineWaveRuntimeBindingV1("test", tuple(targets), (0, 1)),
    )
    assert session._source.inputs.equipped_offhand_name is None
    assert session._source._adapter.profile == custom


@pytest.mark.parametrize("classification,max_hp,name,cat_boss,contra_boss", [
    ("WORLDBOSS", 1000, "", True, True), ("RAREELITE", 1000, "", True, False),
    ("ELITE", 300000, "", False, False), ("ELITE", 300001, "", True, False),
    ("ELITE", 1000, "拉格纳罗斯", True, False),
])
def test_distinct_boss_predicates(classification, max_hp, name, cat_boss, contra_boss):
    s = _state(DW, target_max_hp=max_hp, target_name=name, classification=classification, rage=12)
    assert (s.cat_is_boss, s.contra_is_boss) == (cat_boss, contra_boss)
    assert (cat(s, WarriorEvilProfileV1(death_wish_enabled=True)) == DW) is cat_boss
    assert (contra(s, ContraXXKBZProfileV1(burst_enabled=True)) == DW) is contra_boss


def test_cat_defaults_and_sweeping_wait_through_tactical_mastery():
    p = WarriorEvilProfileV1()
    assert (p.slam_value, p.sweeping_rage_cap) == (0.9, 50)
    assert not any((p.sweeping_enabled, p.death_wish_enabled, p.recklessness_enabled, p.sunder_enabled))
    assert p.trinket_13_enabled and p.trinket_14_enabled and p.hamstring_enabled
    s = _state(BATTLE, SS, BERSERKER, nearby_count=2, rage=30)
    assert cat(s) is None
    p = replace(p, sweeping_enabled=True)
    assert cat(s, p) == BATTLE
    assert cat(replace(s, rage=50), p) is None
    assert cat(replace(s, rage=90, in_combat=False), p) == BATTLE
    assert cat(replace(s, slam_remaining_ms=400), p) == "stop_cast"
    assert cat(replace(s, stance="battle", rage=25), p) is None
    assert cat(replace(s, stance="battle"), p) == SS
    assert cat(replace(s, stance="battle", buffs=frozenset({SS})), p) == BERSERKER
    assert cat(s, p, once=True) is None


def test_source_sweeping_attempts_and_native_legality():
    s = _state(BATTLE, SS, BERSERKER, "warrior.bloodrage", nearby_count=2, melee_count=2, rage=20)
    profile = WarriorEvilProfileV1(sweeping_enabled=True, sweeping_stance_mode="source_faithful")
    assert cat(s, profile) == BATTLE
    assert cat(replace(s, rage=19), profile) is None
    assert cat(replace(s, rage=10, dreadnaught_piece_count=2), profile) == BATTLE
    assert cat(replace(s, stance="battle", rage=25), profile) is None
    assert cat(replace(s, stance="battle", rage=30), profile) == SS
    assert cat(replace(s, stance="battle", rage=25), CAT_PROFILE) == "warrior.bloodrage"
    source = ContraXXKBZProfileV1(sweeping_stance_mode="source_faithful", bloodrage_enabled=False)
    assert contra(s, source) is None
    assert contra(replace(s, stance="battle", rage=25), source) == BERSERKER
    assert contra(replace(s, stance="battle", rage=30), source) == SS
    for p in (source, profile):
        with pytest.raises(ValueError, match="Sweeping stance"):
            replace(p, sweeping_stance_mode="unknown")


def test_p0_03_live_v29_preserves_high_rage_queue_in_execute_phase():
    build = build_track_a_historical_v1(
        "N_boss", target_health=(90_000,), stance="WarriorStanceBerserker",
        background_damage_events=(BackgroundDamageEventV1(0, 200, 0, "execute", 76_000),),
    )
    session = TrackAPressSessionV1(build.player, cat, {0: "WORLDBOSS"})
    with SimulatorBridgeDynamicV4(BRIDGE) as bridge:
        bridge.load_dynamic_v4(build.request, 19, build.dynamic)
        bridge.configure_press_clock(200)
        bridge.advance()
        assert bridge.act(NATIVE_ACTION_REFS[HS]).casted
        bridge.finish_press()
        raw = bridge.advance()
        assert raw["power"]["current"] == 100 and raw["target_health_percent"] < 20
        assert raw["swing_queue"]["status"] == "ACTIVE"
        after = session.press(bridge, raw)
        assert after["swing_queue"] == raw["swing_queue"]
        assert [a.key for a in session.accepted] == [WW]


@pytest.mark.parametrize("rage,queue", [(17, False), (33, False), (35, False), (36, True)])
def test_p0_04_live_v29_cleave_lua_reserve_is_independent_of_ravager(rage, queue):
    build = build_track_a_historical_v1(
        "N_trash", starting_rage=rage, stance="WarriorStanceBerserker",
    )
    profile = WarriorEvilProfileV1(whirlwind_enabled=False)
    session = TrackAPressSessionV1(build.player, lambda s: cat(s, profile), {0: "ELITE", 1: "ELITE"})
    with SimulatorBridgeDynamicV4(BRIDGE) as bridge:
        bridge.load_dynamic_v4(build.request, 19, build.dynamic)
        bridge.configure_press_clock(200)
        raw = bridge.advance()
        state = session.visible_state(raw, bridge.actions())
        assert state.ready(CLEAVE) and state.cleave_cost == 20
        session.press(bridge, raw)
        assert any(a.key == CLEAVE for a in session.accepted) is queue


def test_p0_04_live_v29_gear_derived_brotherhood_on_load_and_transition():
    # Same talent string on all actors, 58 rage at 60% HP with WW ready.
    # Contra's default profile queues HS on 3pc only (57 vs 68).
    profile = ContraXXKBZProfileV1(bloodrage_enabled=False)
    session = None
    with SimulatorBridgeDynamicV4(BRIDGE) as bridge:
        for actor, count in (("N_trash", 3), ("N_boss", 1), ("J_route", 3), ("J_anomalus", 2)):
            build = build_track_a_historical_v1(
                actor, target_health=(100_000,), starting_rage=58, stance="WarriorStanceBerserker",
                background_damage_events=(BackgroundDamageEventV1(0, 0, 0, "opening", 40_000),),
            )
            bridge.load_dynamic_v4(build.request, 19, build.dynamic)
            bridge.configure_press_clock(200)
            raw = bridge.advance()
            if session is None:
                session = TrackAPressSessionV1(build.player, lambda s: contra(s, profile), {0: "WORLDBOSS"})
            else:
                session.update_equipment(build.player["equipment"]["items"])
            state = session.visible_state(raw, bridge.actions())
            assert state.set_bonus_count == count
            assert (state.heroic_strike_cost, state.whirlwind_cost) == ((7, 20) if count == 3 else (12, 25))
            assert (cat(replace(state, rage=43)) == HS) is (count == 3)
            assert (cat(replace(state, rage=42)) == HS) is False
            assert (contra(state, profile) == HS) is (count == 3)
            assert (contra(state, replace(profile, set_bonus_count=6)) == HS) is (count == 3)


@pytest.mark.parametrize("death_ms", [2500, 6500])
def test_p0_05_live_v29_cat_retarget_delay_and_native_clock_carry(death_ms):
    build = build_track_a_historical_v1(
        "N_boss", trinkets=(23041, 23570), stance="WarriorStanceBerserker",
        background_damage_events=(BackgroundDamageEventV1(0, death_ms, 0, "first-kill", 100_000),),
    )
    observed = {}

    def select(s):
        observed.setdefault(s.now_ms, s)
        return cat(s)

    session = TrackAPressSessionV1(build.player, select, {0: "ELITE", 1: "ELITE"})
    with SimulatorBridgeDynamicV4(BRIDGE) as bridge:
        bridge.load_dynamic_v4(build.request, 19, build.dynamic)
        bridge.configure_press_clock(200)
        for _ in range(36):
            session.press(bridge, bridge.advance())
            bridge.finish_press()
    first, = [a for a in session.accepted if a.key.startswith("trinket.")]
    assert observed[death_ms+100].combat_age_ms == 100
    if death_ms == 2500:
        state = observed[3200]
        assert state.combat_age_ms == 700 and state.ready("trinket.13")
        assert (first.time_ms, first.target_index) == (5600, 1)
    else:
        assert first.target_index == 0 and first.time_ms < death_ms
        elapsed = 6600 - first.time_ms
        assert observed[6600].cd("trinket.13") == 120_000 - elapsed
        assert observed[6600].cd("trinket.14") == 20_000 - elapsed


def test_p0_06_masked_sunder_falls_through_to_next_legal_action():
    state = _state("warrior.sunder_armor", EXECUTE, rage=20, target_hp_pct=15)
    for choose, profile in ((cat, WarriorEvilProfileV1(sunder_enabled=True)),
                            (contra, ContraXXKBZProfileV1(sunder_enabled=True))):
        assert choose(state, profile) == "warrior.sunder_armor"
        assert choose(replace(state, manual_sunder_masked=True), profile) == EXECUTE


@pytest.mark.parametrize("count,key,cost", [(1, HS, 12), (2, CLEAVE, 20)])
def test_cat_strict_queue_rage_hp_and_offset(count, key, cost):
    threshold = 15 + cost + 25
    s = _state(HS, CLEAVE, ww_cd=1499, rage=threshold, nearby_count=count, target_hp_pct=20)
    assert cat(s) is None and cat(replace(s, queue=key)) is None
    assert cat(replace(s, rage=threshold+1)) == key
    assert cat(replace(s, actions=(_action(key), _action(WW, 1500)))) == key
    assert cat(replace(s, rage=100, target_hp_pct=19.9, queue=key)) is None
    assert cat(replace(s, rage=100, nearby_count=3-count, queue=key)) is None
    assert cat(replace(s, rage=100, queue=key), WarriorEvilProfileV1(heroic_strike_threshold=100)) is None
    assert cat(replace(s, rage=cost+15, queue=key)) is None
    assert cat(replace(s, rage=cost+14, queue=key)) == "cancel_queue"
    assert cat(replace(s, rage=cost+14, queue=key, queue_active=False)) is None


@pytest.mark.parametrize("flurry,remaining,expected", [
    (True, 899, None), (True, 900, SLAM), (True, 1999, SLAM),
    (True, 2000, SLAM), (False, 1800, None), (False, 1801, SLAM),
])
def test_cat_slam_timing(flurry, remaining, expected):
    s = _state(SLAM, rage=15, mh_swing_remaining_ms=remaining, buffs=FLURRY if flurry else frozenset())
    assert cat(s) == expected
    assert cat(replace(s, rage=14)) is None
    ready = replace(s, rage=25, actions=(_action(WW), _action(SLAM)))
    assert cat(ready) == (SLAM if flurry and remaining >= 2000 else WW)


@pytest.mark.parametrize("classification", ["ELITE", "WORLDBOSS"])
@pytest.mark.parametrize("early", [False, True])
def test_p0_03_cat_execute_interrupt_and_ww_flurry_priority(classification, early):
    profile = WarriorEvilProfileV1(execute_nonboss_enabled=early)
    special = early and classification == "ELITE"
    s = _state(EXECUTE, SLAM, rage=25, target_hp_pct=19.9, classification=classification)
    assert cat(replace(s, slam_remaining_ms=800), profile) == ("stop_cast" if special else None)
    assert cat(replace(s, slam_remaining_ms=800, target_hp_pct=20), profile) is None
    assert cat(s, profile) == EXECUTE
    assert cat(replace(s, target_hp_pct=20), profile) is None
    assert cat(s, replace(profile, execute_enabled=False)) is None
    ww = replace(s, actions=s.actions + (_action(WW),))
    assert cat(ww, profile) == (EXECUTE if special else WW)
    assert cat(replace(ww, nearby_count=2), profile) == WW
    assert cat(replace(ww, nearby_count=2, slam_remaining_ms=800), profile) == "stop_cast"
    flurry = replace(s, mh_swing_remaining_ms=2000, buffs=FLURRY)
    assert cat(flurry, profile) == (EXECUTE if special else SLAM)
    assert cat(replace(flurry, mh_swing_remaining_ms=1999), profile) == EXECUTE
    assert cat(replace(flurry, mh_swing_remaining_ms=899), profile) == EXECUTE


def test_cat_interrupts_burst_and_support():
    s = _state(WW, SLAM, EXECUTE, rage=25, slam_remaining_ms=800, nearby_count=2)
    assert cat(s) == "stop_cast"
    trinkets = _state("item.jom_gabbar", "item.slayers_crest", equipped={13: 23570, 14: 23041})
    assert cat(replace(trinkets, combat_age_ms=3000)) is None
    assert cat(replace(trinkets, combat_age_ms=3001)) == "trinket.13"
    assert cat(replace(trinkets, combat_age_ms=3001), WarriorEvilProfileV1(trinket_boss_only=True)) is None
    assert cat(_state(DW, RECK, rage=10), CAT_PROFILE) == DW
    assert cat(_state(DW, RECK, rage=9), CAT_PROFILE) == RECK
    assert cat(_state("warrior.battle_shout", rage=10)) == "warrior.battle_shout"
    assert cat(_state("warrior.bloodrage", ww_cd=1499, rage=15)) == "warrior.bloodrage"
    assert cat(_state(BR), WarriorEvilProfileV1(berserker_rage_enabled=True)) == BR
    assert cat(_state("warrior.sunder_armor", rage=20), WarriorEvilProfileV1(sunder_enabled=True)) == "warrior.sunder_armor"
    assert cat(_state("warrior.hamstring", ww_cd=1399, rage=10)) is None
    assert cat(_state("warrior.hamstring", ww_cd=1400, rage=10)) == "warrior.hamstring"


def test_contra_a_swing_chain_and_execute():
    s = _state(WW, SLAM, EXECUTE, now_ms=1300, last_mh_swing_ms=1000, last_slam_completed_ms=900,
               mh_swing_remaining_ms=701, rage=30, classification="WORLDBOSS", buffs=FLURRY)
    assert contra_xxkbz_mode(s) == "XXKBZ_A"
    assert contra(s) == SLAM
    assert contra(replace(s, mh_swing_remaining_ms=700)) is None
    assert contra(replace(s, last_slam_completed_ms=1000)) is None
    assert contra(replace(s, last_cast_name="猛击")) == WW
    assert contra(replace(s, last_cast_name=SLAM)) == WW
    assert contra(replace(s, now_ms=1299)) == WW
    assert contra(replace(s, target_hp_pct=20)) == WW
    assert contra(replace(s, target_hp_pct=15, rage=31)) == EXECUTE
    assert contra(replace(s, target_hp_pct=15, mh_swing_remaining_ms=2801)) == SLAM
    assert contra(replace(s, target_hp_pct=2, mh_swing_remaining_ms=2801)) == EXECUTE
    assert contra(replace(s, target_hp_pct=2, slam_remaining_ms=201)) == "stop_cast"
    assert contra(replace(s, target_hp_pct=2, slam_remaining_ms=200)) is None
    assert contra(replace(s, classification="ELITE", target_name="学徒训练假人")) == SLAM


@pytest.mark.parametrize("tier,cd,threshold", [(0, 4999, 68), (3, 4999, 57), (0, 5000, 48), (3, 5000, 37)])
def test_contra_a_set_heroic_strike_threshold(tier, cd, threshold):
    p = ContraXXKBZProfileV1(set_bonus_count=tier)
    s = _state(HS, ww_cd=cd, rage=threshold, classification="WORLDBOSS")
    assert contra(s, p) is None and contra(replace(s, rage=threshold+1), p) == HS


@pytest.mark.parametrize("count,hp,minimum,ww_cd", [
    (1, 51000, 500, 4000), (1, 25000, 800, 4000), (1, 24999, 2500, 1501),
    (2, 38000, 600, 301), (2, 15000, 2500, 301), (2, 14999, 2500, 2001),
])
def test_contra_trash_tiers(count, hp, minimum, ww_cd):
    s = _state(SLAM, EXECUTE, ww_cd=ww_cd, melee_count=count, rage=20, target_max_hp=hp,
               now_ms=2000, last_mh_swing_ms=1000, mh_swing_remaining_ms=minimum)
    assert contra(s) is None and contra(replace(s, mh_swing_remaining_ms=minimum+1)) == SLAM
    assert contra(replace(s, target_hp_pct=19, rage=62)) == EXECUTE
    assert contra(replace(s, target_hp_pct=19, slam_remaining_ms=201)) == "stop_cast"


def test_contra_b_sweep_and_aoe_priority():
    s = _state(SS, BATTLE, BERSERKER, rage=11, melee_count=2, target_max_hp=18000)
    assert contra_xxkbz_mode(s) == "XXKBZ_B"
    assert contra(s) == BATTLE
    for change in (dict(target_max_hp=17999), dict(rage=10), dict(rage=60), dict(classification="WORLDBOSS")):
        assert contra(replace(s, **change)) is None
    assert contra(replace(s, rage=70, in_combat=False)) == BATTLE
    assert contra(replace(s, stance="battle", rage=25)) is None
    assert contra(replace(s, stance="battle", rage=30)) == SS
    assert contra(replace(s, stance="battle", buffs=frozenset({SS}))) == BERSERKER
    trash = _state(CLEAVE, WW, rage=52, melee_count=2)
    assert contra(trash) == CLEAVE
    assert contra(replace(trash, rage=51)) == WW
    assert contra(replace(trash, classification="WORLDBOSS", rage=67)) == WW
    assert contra(replace(trash, slam_remaining_ms=501)) == "stop_cast"
    assert contra(replace(trash, slam_remaining_ms=500)) is None
    for boss, minimum, high in [(True, 47, 67), (False, 32, 52)]:
        state = _state(CLEAVE, ww_cd=2501, rage=minimum, melee_count=2,
                       classification="WORLDBOSS" if boss else "ELITE")
        assert contra(state) == CLEAVE
        assert contra(replace(state, rage=minimum-1)) is None
        close = replace(state, actions=(_action(CLEAVE), _action(WW, 2500)))
        assert contra(close) is None and contra(replace(close, rage=high)) == CLEAVE
    boss = _state(SLAM, ww_cd=301, rage=20, melee_count=2, classification="WORLDBOSS",
                  last_mh_swing_ms=100, now_ms=200, mh_swing_remaining_ms=501)
    assert contra(boss) == SLAM and contra(replace(boss, mh_swing_remaining_ms=500)) is None
    assert contra(replace(boss, actions=(_action(SLAM), _action(WW, 300)))) is None


def test_contra_two_stage_burst_and_slot_permissions():
    profile = ContraXXKBZProfileV1(
        burst_enabled=True,
        stage1=ContraBurstStageV1(trigger_buff="横扫攻击", recklessness_enabled=False),
        stage2=ContraBurstStageV1(boss_hp_threshold_pct=25),
    )
    s = _state(RECK, DW, rage=25)
    assert contra(s, profile) is None
    assert contra(replace(s, buffs=frozenset({SS})), profile) == DW
    assert contra(replace(s, classification="WORLDBOSS", target_hp_pct=25.1), profile) is None
    assert contra(replace(s, classification="WORLDBOSS", target_hp_pct=25), profile) == RECK
    assert contra(replace(s, buffs=frozenset({SS})), replace(profile, burst_enabled=False)) is None
    s = _state("racial.blood_fury", "item.jom_gabbar", "item.mighty_rage_potion",
               "item.goblin_sapper_charge", equipped={13: 23570})
    for key in ("racial.blood_fury", "trinket.13", "item.mighty_rage_potion", "item.goblin_sapper_charge"):
        assert contra(s, CONTRA_PROFILE) == key
        s = replace(s, actions=s.actions[1:])


_STOCK = {"mighty_rage_potion": 2, "goblin_sapper_charge": 1}


def _gate_probe(build, profile, lane_id="Cat", **options):
    with SimulatorBridgeDynamicV4(BRIDGE) as bridge:
        session = TrackAPressSessionV1.load(
            bridge, build, 19, profile, lane_id=lane_id,
            resource_quantities=options.pop("resource_quantities", _STOCK), **options,
        )
        bridge.configure_press_clock(1000, 900)
        raw = bridge.advance()
        session.press(bridge, raw)
        return TrackACapabilityParityReceiptV1.from_session(session), raw["target_armor"]


def test_gate_one_rejects_crippled_or_unobserved_baselines():
    build = build_track_a_historical_v1(trinkets=(23570, 23041))
    permissions = CAT_PROFILE.capability_permissions({13: 23570, 14: 23041})
    with pytest.raises(ValueError, match="from_session"):
        TrackACapabilityParityReceiptV1.from_build(
            "Cat", build, available_actions=(), permissions=permissions,
            target_classifications={"A": "ELITE", "B": "WORLDBOSS"}, readiness_checks=999,
        )
    with SimulatorBridgeDynamicV4(BRIDGE) as bridge:
        session = TrackAPressSessionV1.load(
            bridge, build, 19, CAT_PROFILE, lane_id="Cat", resource_quantities=_STOCK,
        )
        with pytest.raises(ValueError, match="readiness"):
            TrackACapabilityParityReceiptV1.from_session(session)
        session.target_classifications[0] = "WORLDBOSS"
        bridge.configure_press_clock(100)
        with pytest.raises(ValueError, match="scenario registry"):
            session.press(bridge, bridge.advance())
    ours, _ = _gate_probe(build, CAT_PROFILE, "Ours")
    cat_receipt, _ = _gate_probe(build, CAT_PROFILE)
    assert verify_track_a_capability_parity([ours, cat_receipt])
    assert json.loads(json.dumps(ours.to_dict())) == ours.to_dict()
    for changes in (
        dict(consumes=()), dict(raid_buffs=()), dict(professions=()), dict(readiness_checks=0),
        dict(target_classifications=(("A", "ELITE"), ("B", "ELITE"))), dict(armor_mode="empirical"),
        dict(talents=(17, 34, 0)), dict(gear=ours.gear[:-1]), dict(enchants=(0,)*17),
        dict(build_hash="0"*64), dict(trinket_bindings=()), dict(trinket_bindings=ours.trinket_bindings[:1]),
        *(dict(permissions=tuple(sorted({**permissions, key: not value}.items()))) for key, value in permissions.items()),
    ):
        with pytest.raises(ValueError):
            verify_track_a_capability_parity([replace(cat_receipt, **changes), ours])


def test_p0_01_live_v29_slot_and_boss_restrictions_and_ownership():
    build = build_track_a_historical_v1(trinkets=(23570, 23041))
    cat13, _ = _gate_probe(build, replace(CAT_PROFILE, trinket_14_enabled=False), "slot13")
    cat14, _ = _gate_probe(build, replace(CAT_PROFILE, trinket_13_enabled=False), "slot14")
    with pytest.raises(ValueError, match="permissions"):
        verify_track_a_capability_parity([cat13, cat14])
    unrestricted, _ = _gate_probe(build, CAT_PROFILE)
    for option in ("trinket_boss_only", "trinket_14_boss_only", "death_wish_boss_only"):
        restricted, _ = _gate_probe(build, replace(CAT_PROFILE, **{option: True}), "boss")
        with pytest.raises(ValueError, match="boss_only"):
            verify_track_a_capability_parity([unrestricted, restricted])
    macro, _ = _gate_probe(build, CAT_PROFILE, "M_E+Cat", macro_controllers={"death_wish": lambda s: False})
    assert macro.to_dict()["resources"]["death_wish"]["owner"] == "macro"
    assert dict(macro.evidence)["death_wish"].accepted == 0
    assert dict(unrestricted.evidence)["death_wish"].accepted == 1
    assert unrestricted.sweeping_stance_mode == "v29_30rage_adapted"
    source, _ = _gate_probe(build, replace(CAT_PROFILE, sweeping_stance_mode="source_faithful"), "source")
    assert source.sweeping_stance_mode == "source_faithful"


def test_p0_01_live_v29_authoritative_targets_and_complete_environment():
    build = build_track_a_historical_v1()
    first, armor = _gate_probe(build, CAT_PROFILE)
    other, higher_armor = _gate_probe(build_track_a_historical_v1(base_armor=6000), CONTRA_PROFILE, "Contra")
    assert (armor, higher_armor) == (605, 2605)
    with pytest.raises(ValueError, match="build_hash"):
        verify_track_a_capability_parity([first, other])
    target, second = build.target_registry
    for change in ({"guid": "different"}, {"name": "different"}, {"classification": "WORLDBOSS"}):
        different = build_track_a_historical_v1(target_registry=(replace(target, **change), second))
        altered, _ = _gate_probe(different, CAT_PROFILE, "other")
        with pytest.raises(ValueError, match="target_registry"):
            verify_track_a_capability_parity([first, altered])
    for change in ({"target_index": 1}, {"max_hp": 100001}, {"guid": second.guid}):
        with pytest.raises(ValueError, match="registry"):
            build_track_a_historical_v1(target_registry=(replace(target, **change), second))
    receipts = [
        _gate_probe(build_track_a_historical_v1(effective_armor_events=(
            DynamicEffectiveArmorEventV2(0, 0, 0, 605), DynamicEffectiveArmorEventV2(1, 2000, 0, x),
        )), CAT_PROFILE, str(x))[0] for x in (605, 1750)
    ]
    with pytest.raises(ValueError, match="build_hash"):
        verify_track_a_capability_parity(receipts)


@pytest.mark.parametrize("trigger", ["not_a_buff", "蜘蛛之吻", "死亡之愿", "种族天赋", "强效怒气药水"])
def test_p0_01_live_seed19_contra_rejects_unknown_unbound_or_cyclic_trigger(trigger):
    profile = replace(CONTRA_PROFILE, stage1=ContraBurstStageV1(trigger_buff=trigger), stage2=ContraBurstStageV1())
    with pytest.raises(ValueError, match="trigger"):
        _gate_probe(build_track_a_historical_v1("N_boss"), profile, "Contra")


def test_p0_01_live_sweeping_trigger_requires_a_reachable_multi_target_window():
    profile = replace(CONTRA_PROFILE, stage1=ContraBurstStageV1(trigger_buff=SS), stage2=ContraBurstStageV1())
    gates = RouteDeathGateConfigV1((RouteDeathGateV1(0, (0,), (1,), 5037),))
    with SimulatorBridgeDynamicV6(BRIDGE) as bridge:
        for build, p, history in (
            (build_track_a_historical_v1(route_gates=gates), profile, {}),
            (build_track_a_historical_v1(duration_ms=10_000), profile, {12292: -100}),
            (build_track_a_historical_v1(stance="WarriorStanceBerserker"),
             replace(profile, sweeping_stance_mode="source_faithful"), {}),
            (build_track_a_historical_v1(),
             replace(profile, sweeping_battle_stance=False, sweeping_in_combat_rage=False), {}),
        ):
            with pytest.raises(ValueError, match="unreachable Contra trigger"):
                TrackAPressSessionV1.load(bridge, build, 19, p, lane_id="Contra",
                                          resource_quantities=_STOCK, initial_cooldown_offsets_ms=history)


def test_p0_01_live_seed19_precombat_only_sweep_fails_unconditional_burst_parity():
    build = build_track_a_historical_v1()
    precombat = replace(CONTRA_PROFILE, sweeping_battle_stance=False, sweeping_in_combat_rage=False)
    receipts = []
    with SimulatorBridgeDynamicV4(BRIDGE) as bridge:
        for name, profile in (("normal", CONTRA_PROFILE), ("precombat", precombat)):
            session = TrackAPressSessionV1.load(
                bridge, build, 19, profile, lane_id=name, resource_quantities=_STOCK,
            )
            bridge.configure_press_clock(200)
            for _ in range(200):
                session.press(bridge, bridge.advance())
                bridge.finish_press()
            receipts.append(TrackACapabilityParityReceiptV1.from_session(session))
    normal, restricted = receipts
    assert dict(normal.permissions)["sweeping_strikes"]
    assert dict(normal.evidence)["sweeping_strikes"].accepted > 0
    assert not restricted.trigger_context.can_sweep(precombat, build.target_registry, 0, 0)
    assert not dict(restricted.permissions)["sweeping_strikes"]
    evidence = dict(restricted.evidence)["sweeping_strikes"]
    assert evidence.ready and evidence.eligible == evidence.accepted == 0
    with pytest.raises(ValueError, match="permissions"):
        verify_track_a_capability_parity(receipts)


def test_p0_01_live_primary_must_qualify_while_another_target_is_alive():
    build = build_track_a_historical_v1()
    boss, add = build.target_registry
    build = build_track_a_historical_v1(target_registry=(replace(boss, classification="WORLDBOSS"), add))
    contra_lane, _ = _gate_probe(build, CONTRA_PROFILE, "Contra")
    assert not dict(contra_lane.permissions)["sweeping_strikes"]
    with pytest.raises(ValueError, match="permissions"):
        verify_track_a_capability_parity([contra_lane, _gate_probe(build, CAT_PROFILE)[0]])
    triggered = replace(CONTRA_PROFILE, stage1=ContraBurstStageV1(trigger_buff=SS), stage2=ContraBurstStageV1())
    with pytest.raises(ValueError, match="unreachable Contra trigger"):
        _gate_probe(build, triggered, "Contra")
    # Enabling explicit selection provides a legal path to the add while the
    # boss is still alive. Auto-retarget alone removes the boss first.
    selected, _ = _gate_probe(build, triggered, "Contra", allow_explicit_retarget=True)
    assert selected.sweep_primaries == (1,) and selected.stages[0].reachable
    for profile in (CAT_PROFILE, CONTRA_PROFILE):
        single, _ = _gate_probe(build_track_a_historical_v1(target_health=(100_000,)), profile)
        assert not dict(single.permissions)["sweeping_strikes"]
        locked, _ = _gate_probe(build_track_a_historical_v1(duration_ms=10_000), profile,
                                initial_cooldown_offsets_ms={12292: -5000})
        assert not dict(locked.permissions)["sweeping_strikes"]


@pytest.mark.parametrize("boss_only", [True, False], ids=["boss-dies-first", "sweep-expires-first"])
def test_p0_01_live_seed19_crest_requires_a_compatible_sweeping_window(boss_only):
    registry = tuple(TrackATargetV1(
        str(i), i, "WORLDBOSS" if boss_only and i == 0 else "ELITE", f"target-{i}", 100_000,
    ) for i in range(3 if boss_only else 2))
    build = build_track_a_historical_v1(
        "N_boss", trinkets=(23206, 23041), target_registry=registry,
        target_health=[t.max_hp for t in registry],
        attackability_events=() if boss_only else (DynamicAttackabilityEventV2(0, 1000, 1, False),),
    )
    history = {} if boss_only else {28777: -100_000}
    stage = ContraBurstStageV1(
        boss_hp_threshold_pct=100 if boss_only else None, always=not boss_only,
        recklessness_enabled=False, death_wish_enabled=False, racials_enabled=False,
        potion_enabled=False, sapper_enabled=False,
    )
    ordinary = replace(CONTRA_PROFILE, stage1=stage, stage2=ContraBurstStageV1())
    with SimulatorBridgeDynamicV4(BRIDGE) as bridge:
        session = TrackAPressSessionV1.load(
            bridge, build, 19, ordinary, lane_id="ordinary", initial_cooldown_offsets_ms=history,
        )
        bridge.configure_press_clock(500, 250 if boss_only else 0)
        for _ in range(1 if boss_only else 41):
            session.press(bridge, bridge.advance())
            bridge.finish_press()
        assert [a.time_ms for a in session.accepted if a.key == "trinket.14"] == [250 if boss_only else 20_000]
        receipt = TrackACapabilityParityReceiptV1.from_session(session)
    assert receipt.sweep_primaries == ((1,) if boss_only else (0,))
    triggered = replace(ordinary, stage1=replace(stage, always=False, trigger_buff=SS))
    with pytest.raises(ValueError, match="unreachable Contra trigger"):
        _gate_probe(build, triggered, "triggered", initial_cooldown_offsets_ms=history)

    if boss_only:
        # Explicitly choosing the add keeps the boss available for the burst.
        valid, _ = _gate_probe(build, triggered, allow_explicit_retarget=True)
        # Explicit selection cannot undo the death that unlocked the adds.
        gated = build_track_a_historical_v1(
            "N_boss", trinkets=(23206, 23041), target_registry=registry,
            target_health=[t.max_hp for t in registry],
            route_gates=RouteDeathGateConfigV1((RouteDeathGateV1(0, (0,), (1, 2), 500),)),
        )
        with SimulatorBridgeDynamicV6(BRIDGE) as bridge, pytest.raises(ValueError, match="unreachable Contra trigger"):
            TrackAPressSessionV1.load(bridge, gated, 19, triggered, lane_id="gated", allow_explicit_retarget=True)
    else:
        # The aura can outlive the add. A second grant with an earlier clock
        # must not lend its timing to Crest.
        valid, _ = _gate_probe(build, triggered, initial_cooldown_offsets_ms={28777: -110_000})
        mixed = replace(triggered, stage1=replace(triggered.stage1, death_wish_enabled=True))
        partial, _ = _gate_probe(build, mixed, initial_cooldown_offsets_ms=history)
        assert partial.stages[0].resources == ("death_wish",)
        assert not dict(partial.permissions)["trinket_slot_14"]
    assert valid.stages[0].reachable and dict(valid.permissions)["trinket_slot_14"]


def test_p0_01_live_boss_only_compares_actual_eligible_target_sets():
    registry = (TrackATargetV1("boss", 0, "WORLDBOSS", "Boss", 100_000),
                TrackATargetV1("add", 1, "ELITE", "Add", 350_000))
    build = build_track_a_historical_v1(target_health=(100_000, 350_000), target_registry=registry)
    cat_lane, _ = _gate_probe(build, replace(CAT_PROFILE, sweeping_enabled=False, trinket_boss_only=True))
    contra_lane, _ = _gate_probe(build, replace(
        CONTRA_PROFILE, sweeping_enabled=False, stage1=replace(CONTRA_PROFILE.stage1, trinket_13_enabled=False),
    ), "Contra")
    assert cat_lane.boss_only == contra_lane.boss_only == ("trinket_slot_13",)
    assert cat_lane.permissions == contra_lane.permissions
    with pytest.raises(ValueError, match="target eligibility"):
        verify_track_a_capability_parity([cat_lane, contra_lane])


def test_gate_one_live_eight_lane_ownership_does_not_relax_budgets_or_restrictions():
    build = build_track_a_historical_v1()
    lanes = [_gate_probe(build, CONTRA_PROFILE if i % 2 else CAT_PROFILE, f"L{i+1}",
                         macro_controllers={"death_wish": lambda state: False} if i >= 2 else {})[0]
             for i in range(8)]
    assert verify_track_a_capability_parity(lanes)
    with pytest.raises(ValueError, match="owner"):
        verify_track_a_capability_parity(lanes, require_same_owner=True)
    with pytest.raises(ValueError, match="owner"):
        _gate_probe(build_track_a_historical_v1(trinkets=(23041, 23041)), CAT_PROFILE,
                    macro_controllers={"trinket_slot_13": lambda state: False})
    lane = lanes[-1]
    dw = next(row for row in lane.resources if row.key == "death_wish")
    for changes in (
        dict(resources=lane.resources + (replace(dw, owner="micro"),)),
        dict(resources=tuple(r for r in lane.resources if r != dw)),
        dict(macro_resources=()),
        *(dict(resources=tuple(replace(r, owner=owner) if r == dw else r for r in lane.resources))
          for owner in ("both", "", "micro")),
    ):
        with pytest.raises(ValueError, match="owner"):
            verify_track_a_capability_parity([*lanes[:-1], replace(lane, **changes)])
    for profile, options in (
        (replace(CAT_PROFILE, death_wish_boss_only=True), {}),
        (CAT_PROFILE, {"resource_quantities": {**_STOCK, "mighty_rage_potion": 3}}),
        (CAT_PROFILE, {"initial_cooldown_offsets_ms": {2687: -17731}}),
    ):
        mismatched, _ = _gate_probe(build, profile, "bad", macro_controllers={"death_wish": lambda s: True},
                                    **options)
        with pytest.raises(ValueError, match="differs"):
            verify_track_a_capability_parity([*lanes[:-1], mismatched])


def test_live_r1b_entry_history_blocks_short_spells_through_their_exact_expiry():
    build = build_track_a_historical_v1("J_route", stance="WarriorStanceBerserker")
    observed = []
    with SimulatorBridgeDynamicV4(BRIDGE) as bridge:
        session = TrackAPressSessionV1.load(
            bridge, build, 19, WarriorEvilProfileV1(berserker_rage_enabled=True),
            lane_id="history", initial_cooldown_offsets_ms={2687: -17731, 18499: -1234, 12292: -3456},
            macro_controllers={"bloodrage": lambda state: True}, observer=observed.append,
        )
        bridge.configure_press_clock(1000, 269)
        for _ in range(43):
            session.press(bridge, bridge.advance())
            bridge.finish_press()
    receipt = TrackACapabilityParityReceiptV1.from_session(session)
    rows = {r.key: r.initial_remaining_ms for r in receipt.resources}
    assert (rows["bloodrage"], rows["berserker_rage"], rows["sweeping_strikes"]) == (42269, 28766, 26544)
    assert all(not s.ready("warrior.bloodrage") for s in observed if s.now_ms < 42269)
    assert [a.time_ms for a in session.accepted if a.key == "warrior.bloodrage"] == [42269]


def test_live_me_consumes_occurrence_only_after_native_sweep_and_rage_bridge():
    from o2o_dps.continuous_route_replay_v1 import AcceptedCooldownUseAuditV1, OnlineCooldownOpportunityV1
    from o2o_dps.track_a_mvp_scenarios_v1 import CausalMEOccurrenceQueueV1, CausalMETriggerV1

    queue = CausalMEOccurrenceQueueV1((CausalMETriggerV1(11, 12292, None, 0),), {"S4": 11})
    receipts = []

    class SweepController:
        def prepare_sweeping(self, state):
            assert not receipts and state.melee_count == 2
            return True

        def __call__(self, state):
            assert state.ready(SS) and state.stance == "battle" and state.rage >= 30
            self.proposal = OnlineCooldownOpportunityV1(
                "S4", state.now_ms, state.now_ms, "sweeping_strikes", NATIVE_ACTION_REFS[SS],
                True, True, False, 0, 0, 0, None, state.rage, state.stance,
                state.gcd_remaining_ms, state.attackable_target_indexes,
            )
            return queue(self.proposal)

        def on_action_accepted(self, action_ref, now_ms, receipt):
            assert receipt.action == action_ref == self.proposal.action
            assert receipt.ready_in_ms == receipt.cooldown_duration_ms == 30_000
            queue.on_accepted(AcceptedCooldownUseAuditV1(
                "S4", "sweeping_strikes", action_ref, now_ms, now_ms,
                receipt.cooldown_duration_ms, receipt.ready_in_ms, self.proposal,
            ))
            receipts.append(receipt)

    controller = SweepController()
    build = build_track_a_historical_v1(stance="WarriorStanceBerserker", starting_rage=35)
    with SimulatorBridgeDynamicV4(BRIDGE) as bridge:
        session = TrackAPressSessionV1.load(
            bridge, build, 19, WarriorEvilProfileV1(sweeping_enabled=True),
            lane_id="L3_me_cat", macro_controllers={"sweeping_strikes": controller},
        )
        bridge.configure_press_clock(200)
        session.press(bridge, bridge.advance())
    assert [a.key for a in session.accepted][:3] == [BATTLE, "warrior.bloodrage", SS]
    assert len(receipts) == 1 and not queue(controller.proposal)
    receipt = TrackACapabilityParityReceiptV1.from_session(session)
    assert dict(receipt.evidence)["sweeping_strikes"].accepted == 1


def test_gate_one_live_stage_evidence_and_per_slot_readiness():
    build = build_track_a_historical_v1(trinkets=(23570, 23041))
    profile = replace(CONTRA_PROFILE, stage1=ContraBurstStageV1(
        trigger_buff=SS, death_wish_enabled=False, recklessness_enabled=False,
    ), stage2=ContraBurstStageV1())
    observed = []
    receipt, _ = _gate_probe(build, profile, "Contra", observer=observed.append)
    assert receipt.stages[0].reachable and receipt.stages[0].trigger == SS
    assert receipt.observations == len(observed)
    for slot in (13, 14):
        e = dict(receipt.evidence)[f"trinket_slot_{slot}"]
        assert e.ready == sum(s.ready(f"trinket.{slot}") for s in observed)
        assert e.eligible == sum(s.ready(f"trinket.{slot}") and SS in s.buffs for s in observed)
        assert e.eligible < e.ready < len(observed)
    assert dict(receipt.evidence)["trinket_slot_13"].accepted == 1
    assert dict(receipt.evidence)["trinket_slot_14"].accepted == 0
    altered = replace(profile, stage1=replace(profile.stage1, trigger_buff="not_a_buff"))
    with pytest.raises(ValueError, match="trigger"):
        verify_track_a_capability_parity([receipt, replace(receipt, profile=altered, policy="forged")])


def test_gate_one_inherits_boss_only_restrictions_through_a_trigger_buff():
    build = build_track_a_historical_v1(
        target_health=(100_000,),
        target_registry=(TrackATargetV1("boss", 0, "WORLDBOSS", "Boss", 100_000),),
    )
    profile = replace(
        CONTRA_PROFILE, stage1=ContraBurstStageV1(trigger_buff="死亡之愿"),
        stage2=ContraBurstStageV1(boss_hp_threshold_pct=90, trinket_13_enabled=False),
    )
    receipt, _ = _gate_probe(build, profile, "Contra")
    assert "trinket_slot_13" in receipt.boss_only
    assert all(stage.reachable for stage in receipt.stages)
    assert dict(receipt.evidence)["trinket_slot_13"].eligible == 0


def test_p1_06_live_nested_juju_quantity_and_unsupported_gnpp_locks_potion():
    build = build_track_a_historical_v1(juju_flurry=True)
    profile = replace(CAT_PROFILE, juju_flurry_enabled=True)
    receipt, _ = _gate_probe(build, profile, resource_quantities={**_STOCK, "juju_flurry": 2},
                             initial_cooldown_offsets_ms={17546: -40_000})
    result = receipt.to_dict()
    assert result["consumes"]["miscConsumes"] == {"jujuFlurry": True}
    assert result["unsupported_in_v29"] == [17546]
    assert result["greater_nature_protection_potion"]["shared_lock_ms"] == 120_000
    assert result["resources"]["juju_flurry"]["action"] == ActionRef(spell_id=16322).to_wire()
    assert result["resources"]["juju_flurry"]["personal_ms"] == 60_000
    assert result["evidence"]["juju_flurry"]["quantity_remaining"] == 1
    assert result["resources"]["mighty_rage_potion"]["initial_remaining_ms"] == 80_000
    assert result["evidence"]["mighty_rage_potion"]["ready"] == 0
    with pytest.raises(ValueError, match="activation binding"):
        _gate_probe(build_track_a_historical_v1(), profile, resource_quantities={**_STOCK, "juju_flurry": 1})


@pytest.mark.parametrize("armor", [605, 1750])
@pytest.mark.parametrize("profile", [
    WarriorEvilProfileV1(sunder_enabled=True),
    ContraXXKBZProfileV1(sunder_enabled=True),
])
def test_p0_06_live_v29_manual_sunder_blocked_through_overwrite_and_expiry(armor, profile):
    build = build_track_a_historical_v1(
        target_health=(1_000_000,), stance="WarriorStanceBerserker",
        effective_armor_events=(DynamicEffectiveArmorEventV2(0, 0, 0, armor),
                                DynamicEffectiveArmorEventV2(1, 5000, 0, armor)),
    )
    sunder = NATIVE_ACTION_REFS["warrior.sunder_armor"]
    with SimulatorBridgeDynamicV4(BRIDGE) as bridge:
        session = TrackAPressSessionV1.load(bridge, build, 19, profile, lane_id="probe")
        bridge.configure_press_clock(1000)
        for step in range(37):
            raw = bridge.advance()
            assert raw["time_ms"] == 1000 * step
            assert raw["target_armor"] == armor
            assert all(a.action != sunder for a in bridge.actions())
            if step == 0:
                with pytest.raises(ValueError, match="manual Sunder"):
                    bridge.act(sunder)
            raw = session.press(bridge, raw)
            assert raw["target_armor"] == armor
            bridge.finish_press()
        assert raw["dynamic_target_semantics"]["effective_armor_events_processed"] == 2
        assert not any(a.action == sunder for a in session.accepted)
        receipt = TrackACapabilityParityReceiptV1.from_session(session)
        assert receipt.manual_sunder_masked and receipt.armor_ownership == "empirical_events"


def _live_run(build, name, policy, profile, boss, paired):
    observed = []

    def observe(s):
        assert (s.cat_is_boss if policy is cat else s.contra_is_boss) is boss
        observed.append(s)

    with SimulatorBridgeDynamicV4(BRIDGE) as bridge:
        session = TrackAPressSessionV1.load(
            bridge, build, 19, profile, lane_id=name, observer=observe, resource_quantities=_STOCK,
        )
        assert bridge.state()["target_health_known"]
        bridge.configure_press_clock(200)
        for _ in range(1000):
            raw = bridge.advance()
            if raw["finished"]:
                break
            if not raw["press_clock"]["ready"]:
                continue
            raw = session.press(bridge, raw)
            if raw["finished"]:
                break
            bridge.finish_press()
            # The health-based bridge can run beyond encounter.duration.
            # Stop trash after two full trinket cycles, with no pending Slam.
            if not boss and raw["time_ms"] >= (152000 if paired else 65_000) and not raw.get("current_cast"):
                break
        else:
            pytest.fail("native press watchdog expired")
        session.observe_results(bridge)
        damage = bridge.dynamic_candidate_damage_receipts().receipts

    log = session.accepted
    assert session.technical_invalids == 0
    counts = Counter(a.key for a in log)
    hits = Counter(d.action.spell_id for d in damage if d.applied_damage > 0)
    results = {event.attempt_id: event for event in session.results}
    attempts = [a for a in log if a.attempt_id]
    assert len(results) == len(attempts) and all(a.attempt_id in results for a in attempts)
    slams = [a for a in log if a.key == SLAM]
    completed = [results[a.attempt_id] for a in slams if results[a.attempt_id].outcome != "CANCELED"]
    assert len(completed) >= 2 and hits[45961] and hits[1680]
    assert all(results[a.attempt_id].time_ms > a.time_ms for a in slams)
    assert session.last_slam_completed_ms == completed[-1].time_ms
    assert counts["stop_cast"] == len(slams) - len(completed)
    assert all(a.consumed_gcd and a.gcd_after_ms == GCD_MS for a in log if a.key in (DW, RECK, BR))
    assert counts[DW] and counts[RECK] and counts["item.goblin_sapper_charge"] and counts["item.mighty_rage_potion"]
    assert len(observed) > len(log)
    assert session.readiness_checks == sum(sum(s.inventory_ready.values()) for s in observed)
    trinkets = [(a.time_ms, a.key) for a in log if a.key.startswith("trinket.")]
    assert trinkets and (policy is not cat or trinkets[0][0] > 3000)
    if boss:
        assert raw["finished"] and raw["target_health"] == 0
        assert counts[EXECUTE] and hits[20662]
        if policy is cat:
            # P0-03: seed 19 N_boss used to interrupt four Slams during Execute.
            assert not counts["stop_cast"]
            assert any(s.slam_remaining_ms and s.target_hp_pct < 20 for s in observed)
        assert all(a.target_hp_pct < 20 for a in log if a.key == EXECUTE)
        assert not counts[CLEAVE] and not counts[SS]
    else:
        dance = [a.key for a in log if a.key in (BATTLE, SS, BERSERKER)]
        assert dance[:3] == [BATTLE, SS, BERSERKER]
        assert counts[CLEAVE] and hits[20569] and (hits[12723] or hits[26654])
        assert all(not a.consumed_gcd for a in log if a.key == SS)
        assert all(s.rage <= TACTICAL_MASTERY_CAP for prev, s in zip(observed, observed[1:])
                   if prev.now_ms == s.now_ms and prev.stance != s.stance)
        assert all(s.stance == "battle" and s.rage >= SWEEPING_COST for s in observed if policy(s, profile) == SS)
        assert any(s.cd(SS) == SWEEPING_COOLDOWN_MS for s in observed)
        if paired:
            assert [key for _, key in trinkets[:4]] == ["trinket.13", "trinket.14"] * 2
            for (t1, _), (t2, _) in zip(trinkets[::2], trinkets[1::2]):
                assert t2 >= t1 + 20_000
                assert any(s.now_ms == t1 and s.cd("trinket.14") == 20_000 and not s.ready("trinket.14")
                           for s in observed)
            for i in (0, 1):
                assert trinkets[i+2][0] >= trinkets[i][0] + 120_000
    print(name, "boss" if boss else "dual-active" if paired else "stock-trash",
          "checks", session.readiness_checks, "completed Slams", len(completed), "counts", dict(counts),
          "trinkets", trinkets, "native rejections", session.technical_invalids)
    return TrackACapabilityParityReceiptV1.from_session(session)


@pytest.mark.parametrize("actor,paired", [("N_trash", False), ("N_trash", True), ("N_boss", False)])
def test_live_v29_both_track_a_experts_and_parity(actor, paired):
    assert sha256(BRIDGE.read_bytes()).hexdigest() == "33f26bf9efddbb25ffa8c47849a598246b68903f83f1d441dfbded97f7eada43"
    boss = actor == "N_boss"
    build = build_track_a_historical_v1(
        actor, target_health=(90_000,) if boss else (295_000, 295_000), duration_ms=180_000,
        starting_rage=35, stance="WarriorStanceBerserker",
        target_registry=(TrackATargetV1("boss", 0, "WORLDBOSS", "Boss", 90_000),) if boss else None,
        trinkets=(23570, 23041) if paired else None,
    )
    lanes = [
        _live_run(build, "Cat_WarriorEvil", cat, CAT_PROFILE, boss, paired),
        _live_run(build, "Contra_XXKBZ", contra, CONTRA_PROFILE, boss, paired),
    ]
    assert verify_track_a_capability_parity(lanes)
