from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from o2o_dps.causal_action_program_v1 import (
    OptionalOffGcdPrefixV1, ProgramDecisionV1, ProgramPrefixOperationKindV1, QueueLaneOp,
)
from o2o_dps.causal_guard_v1 import ObservableCausalGuardV1, SKIP_PLAN
from o2o_dps.offline_route_baseline_program_v1 import (
    ImportedBaselineWaveProgramSessionV1, freeze_imported_baseline_wave_program_v1,
    imported_baseline_wave_program_from_dict_v1, freeze_d12_baseline_panel_on_node_v1,
    freeze_baseline_programs_from_named_route_v1,
    freeze_native_inventory_baseline_programs_from_named_route_v1,
)
from o2o_dps.offline_route_program_v1 import route_wave_program_from_dict_v1
from o2o_dps.fury_expert_guided_search_v1 import fury_state_from_simulator
from o2o_dps.offline_wave_d2_panel_v1 import CAT, CONTRA_NEW, CONTRA_DEPLOYED
from o2o_dps.offline_wave_policy_v1 import OfflineWaveRuntimeBindingV1
from o2o_dps.policy_observation_causal_projection_v1 import CausalLiveStateProjectionV1
from o2o_dps.sim_bridge import ActionRef, AvailableAction
from o2o_dps.upper_kara_incantagos_v4_cat_binding_v1 import IncantagosV4CatBindingV1
from test_contra260817_incantagos_v4_reactive_session_v1 import _session_inputs
from test_deployed_contra_incantagos_v4_session_v1 import _setup


BT = ActionRef(spell_id=23894)
BR = ActionRef(spell_id=2687)
CREST = ActionRef(item_id=23041)
KISS = ActionRef(item_id=22954)


def _fixture(baseline=CONTRA_NEW, *, owned=()):
    binding, inputs, observation, actions = _session_inputs()
    runtime = _setup()[1] if baseline == CONTRA_DEPLOYED else None
    if baseline == CONTRA_DEPLOYED:
        actions += (AvailableAction(20, ActionRef(spell_id=20569, tag=1), "Cleave", True, 0, False),)
    source_binding = (IncantagosV4CatBindingV1(deepcopy(dict(binding.request)),
        dict(binding.target_contexts), len(binding.native_target_guids), dict(binding.receipt))
        if baseline == CAT else binding)
    program = freeze_imported_baseline_wave_program_v1(program_id=f"baseline-{baseline}",
        baseline_id=baseline, policy_binding=source_binding,
        native_target_guids=binding.native_target_guids, inputs=inputs if baseline == CONTRA_NEW else None,
        deployed_runtime_binding=runtime, route_owned_action_refs=owned)
    wave = OfflineWaveRuntimeBindingV1("wave70", (binding.native_target_guids[0],), (3,))
    # Source registry index 0 is native route index 3. The visible predecessor
    # is deliberately retained in the route observation, never in source reads.
    state = deepcopy(observation.state)
    state["target_index"] = 1
    for block in ("dynamic_target_semantics", "dynamic_team_background"):
        rows = state.get(block, {}).get("targets")
        if isinstance(rows, list):
            predecessor = deepcopy(rows[0])
            predecessor["target_index"] = 0
            predecessor["dead"] = True
            predecessor["attackable"] = False
            source_target = deepcopy(rows[0])
            source_target["target_index"] = 1
            state[block]["targets"] = [predecessor, source_target]
    state["total_target_count"] = 2
    projection = CausalLiveStateProjectionV1(state, (0, 3), observation.visibility_cutoff_ms)
    return program, wave, projection, actions


@pytest.mark.parametrize("baseline", [CAT, CONTRA_NEW, CONTRA_DEPLOYED])
def test_full_source_session_roundtrip_and_wave_scope(baseline):
    program, wave, observation, actions = _fixture(baseline)
    assert imported_baseline_wave_program_from_dict_v1(program.to_dict()) == program
    assert route_wave_program_from_dict_v1(program.to_dict()) == program
    assert replace(program, program_id="renamed").behavior_key() == program.behavior_key()
    session = ImportedBaselineWaveProgramSessionV1(program, runtime_binding=wave)
    original = session._source._mapper if baseline != CONTRA_DEPLOYED else None
    seen = {}
    if original is not None:
        def mapper(state, available, request, target, *, last_gcd_action):
            seen["names"] = [row["name"] for row in request["encounter"]["targets"]]
            seen["targets"] = state["total_target_count"]
            return original(state, available, request, target, last_gcd_action=last_gcd_action)
        session._source._mapper = mapper
    decision = session(observation, actions)
    assert isinstance(decision, ProgramDecisionV1)
    if seen:
        assert seen == {"names": ["Ley-Watcher Incantagos"], "targets": 1}
    assert decision.target_index in (None, 1)
    assert session.domain_fallback_calls == 0
    session.record_last_execution_receipt_v1(decision, ({"kind": "TERMINAL_WAIT", "state_time_ms": 0},)
        if decision.wait_ms is not None else ({"kind": "TERMINAL_GCD", "action": decision.gcd_action.to_wire(), "state_time_ms": 0},))
    assert session.audit_events[-1]["proposal_kind"] == "IMPORTED_BASELINE"


def test_contra_replay_restores_verified_adapter_without_source_discovery():
    program, wave, observation, actions = _fixture()
    with patch("o2o_dps.contra260817_fury_full_policy_v3.verify_contra260817_source_package",
               side_effect=AssertionError("source rediscovered")), patch(
               "o2o_dps.contra260817_fury_full_policy_v3._stable_file_sha256",
               side_effect=AssertionError("source file reread")):
        session = ImportedBaselineWaveProgramSessionV1(program, runtime_binding=wave)
        assert session._source._adapter.source_identity_verified is True
        assert session(observation, actions).wait_ms == 100


def test_gcd_history_advances_only_from_matching_accepted_receipt():
    program, wave, observation, actions = _fixture()
    session = ImportedBaselineWaveProgramSessionV1(program, runtime_binding=wave)
    def propose(source, _observation, _actions):
        source.last_gcd_action = "warrior.bloodthirst"
        source._controls.autoattack_active = True
        return ProgramDecisionV1(start_attack=True, gcd_action=BT)
    with patch.object(session, "_source_call", lambda obs, available: propose(session._source, obs, available)):
        decision = session(observation, actions)
        assert session._source.last_gcd_action == ""
        assert session._source._controls.autoattack_active is False
        session.record_last_execution_receipt_v1(decision, ())
        assert session._source.last_gcd_action == ""
        decision = session(observation, actions)
        session.reject_last_execution_v1("native rejection")
        assert session._source.last_gcd_action == ""
        decision = session(observation, actions)
        session.record_last_execution_receipt_v1(decision, (
            {"kind": "START_ATTACK", "state_time_ms": 0},
            {"kind": "TERMINAL_GCD", "action": BT.to_wire(), "state_time_ms": 0}))
        assert session._source.last_gcd_action == "warrior.bloodthirst"
        assert session._source._controls.autoattack_active is True
        assert session.audit_events[-1]["accepted_actions"][0]["target_index"] == 1


def test_source_prefix_guards_remap_and_route_owned_prefixes_strip():
    program, wave, observation, actions = _fixture(owned=(ActionRef(item_id=22954),))
    session = ImportedBaselineWaveProgramSessionV1(program, runtime_binding=wave)
    def propose(source, _observation, _actions):
        return ProgramDecisionV1(optional_off_gcd_prefixes=tuple(
            OptionalOffGcdPrefixV1(action, ObservableCausalGuardV1(
                action_ready=action, target_index=0, target_attackable_is=True, false_semantics=SKIP_PLAN))
            for action in (BR, ActionRef(item_id=22954))), wait_ms=100)
    with patch.object(session, "_source_call", lambda obs, available: propose(session._source, obs, available)):
        decision = session(observation, actions)
    assert len(decision.optional_off_gcd_prefixes) == 1
    assert decision.optional_off_gcd_prefixes[0].guard.target_index == 1
    assert ActionRef(item_id=22954) not in program.action_refs()


def test_dead_predecessor_is_retargeted_before_source_controller():
    program, wave, observation, actions = _fixture()
    observation.state["target_index"] = 0
    session = ImportedBaselineWaveProgramSessionV1(program, runtime_binding=wave)
    with patch.object(session, "_source_call", side_effect=AssertionError("wrong source target")):
        decision = session(observation, actions)
    assert decision.target_index == 1 and decision.start_attack is True


@pytest.mark.parametrize("source_decision", (
    ProgramDecisionV1(gcd_action=BT),
    ProgramDecisionV1(queue_op=QueueLaneOp.SET,
        queue_action=ActionRef(spell_id=25286, tag=1), wait_ms=100),
    ProgramDecisionV1(optional_off_gcd_prefixes=(OptionalOffGcdPrefixV1(BR,
        ObservableCausalGuardV1(action_ready=BR, false_semantics=SKIP_PLAN)),), wait_ms=100),
))
def test_source_keep_target_is_explicit_for_native_accepted_action_join(source_decision):
    program, wave, observation, actions = _fixture()
    session = ImportedBaselineWaveProgramSessionV1(program, runtime_binding=wave)
    with patch.object(session, "_source_call", return_value=source_decision):
        decision = session(observation, actions)
    assert decision.target_index == observation.state["target_index"] == 1
    assert decision.prefix_order == (
        ProgramPrefixOperationKindV1.SET_TARGET, *source_decision.prefix_order)
    assert observation.policy_to_simulator_target_index[decision.target_index] == 3
    kind, action = ("TERMINAL_GCD", BT) if source_decision.gcd_action else (
        ("QUEUE_SET", source_decision.queue_action) if source_decision.queue_action else
        ("OPTIONAL_OFF_GCD_EXECUTED", BR))
    session.record_last_execution_receipt_v1(decision, ({"kind": kind,
        "action": action.to_wire(), "state_time_ms": 0},))
    assert session.audit_events[-1]["accepted_actions"][0]["target_index"] == 1


def test_node_freezer_reads_small_static_inputs_and_preserves_source_and_manifest_identity(tmp_path):
    binding, _, _, _ = _session_inputs()
    native_request = deepcopy(dict(binding.request))
    guids = binding.native_target_guids
    for target, guid in zip(native_request["encounter"]["targets"], guids):
        target["name"] = guid
    native = {"request": native_request,
        "responsive_case_receipt": {"source": {"instance_id": "fixture-instance",
            "focal_player_guid": "fixture-player"}},
        "occurrence_index_registry": [{"target_index": index, "target_guid": guid}
                                       for index, guid in enumerate(guids)],
        "dynamic_config": {"content_sha256": binding.dynamic_config_digest,
            "target_health": [{"target_index": index, "maximum_health": context.target_max_health,
                "current_health": context.target_max_health / 2}
                for index, context in binding.target_contexts.items()]},
        "route_template": {"route_owned_action_refs": [{"item_id": 22954}]}}
    metadata = {"id": "fixture-instance", "units": {guid: {"name": binding.target_contexts[index].target_name}
                                                         for index, guid in enumerate(guids)}}
    exact = {"request": deepcopy(native_request), "equipped_item_names": list(binding.equipped_item_names),
             "source_identity": {"instance_id": "fixture-instance", "player_guid": "fixture-player"}}
    metadata_path = tmp_path / ("a" * 64 + ".json")
    exact_path = tmp_path / "build.json"
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    exact_path.write_text(json.dumps(exact), encoding="utf-8")
    with patch("o2o_dps.offline_route_baseline_program_v1.load_deployed_contra_runtime_binding_v1",
               return_value=_setup()[1]):
        panel = freeze_d12_baseline_panel_on_node_v1({"native_route_case": native},
            SimpleNamespace(metadata=metadata_path, exact_build=exact_path,
                            deployed_runtime_binding=tmp_path / "frozen-runtime.json"))
    assert len(panel["manifests"]) == 3
    for manifest in panel["manifests"]:
        program = route_wave_program_from_dict_v1(manifest["program"])
        assert program.program_id == manifest["candidate_id"]
        assert program.behavior_key() == manifest["behavior_key"]
        assert ActionRef(item_id=22954) not in program.action_refs()
        config = json.loads(program.adapter_authority_json)
        assert config["target_contexts"]["0"]["target_max_health"] == 1000
        assert config["target_contexts"]["0"]["target_classification"] == "elite"
        assert config["request"]["raid"] == native_request["raid"]
    assert panel["coverage"]["stage5_reopened"] is False


@pytest.mark.parametrize("race, expected_tauren", (("RaceTauren", True), ("RaceOrc", False)))
def test_native_focal_race_reaches_original_deployed_whirlwind_range_branch(race, expected_tauren):
    program, wave, observation, actions = _fixture(CONTRA_DEPLOYED)
    config = json.loads(program.adapter_authority_json)
    player = config["request"]["raid"]["parties"][0]["players"][0]
    player["race"] = race
    player["distanceFromTarget"] = 5
    program = replace(program, adapter_authority_json=json.dumps(config))
    actions += (AvailableAction(21, ActionRef(spell_id=1680), "Whirlwind", True, 0, True),)
    mapped = fury_state_from_simulator(observation.state, actions, config["request"])
    assert mapped.race_is_tauren is expected_tauren
    session = ImportedBaselineWaveProgramSessionV1(program, runtime_binding=wave)
    assert session._source._source.xuanfeng is False
    decision = session(observation, actions)
    assert (decision.gcd_action == ActionRef(spell_id=1680)) is expected_tauren


def _cat_inventory_fixture(*, upper_item=23041, lower_item=22954, owned=(KISS,), bindings=None):
    program, wave, observation, actions = _fixture(CAT, owned=owned)
    config = json.loads(program.adapter_authority_json)
    items = config["request"]["raid"]["parties"][0]["players"][0]["equipment"]["items"]
    items[12], items[13] = {"id": upper_item}, {"id": lower_item}
    config["inputs"]["combat_elapsed_offset_s"] = 0.0
    config["inputs"]["item_action_bindings"] = bindings if bindings is not None else [
        {"locator": "inventory:13", "action": CREST.to_wire()}]
    program = replace(program, adapter_authority_json=json.dumps(config))
    state = deepcopy(observation.state)
    state["time_ms"] = 4000  # Original Cat's trinket branch requires >3 seconds.
    observation = replace(observation, state=state, visibility_cutoff_ms=4000)
    return program, wave, observation, actions


def _item_action(action=CREST, *, legal=True, ready_in_ms=0):
    return AvailableAction(70 if action == CREST else 71, action, "native equipped on-use item", legal, ready_in_ms, False,
        cooldown_duration_ms=120000)


def _capture_cat_source_states(session):
    seen = []
    original = session._source._adapter.propose

    def propose(state):
        seen.append(state)
        return original(state)

    session._source._adapter.propose = propose
    return seen


@pytest.mark.parametrize("legal, ready_in_ms, present, expected_use", (
    (True, 0, True, True),
    (False, 35000, True, False),
    (False, 0, True, False),
    (True, 0, False, False),
))
def test_cat_bound_inventory_uses_current_native_readiness(legal, ready_in_ms, present, expected_use):
    program, wave, observation, actions = _cat_inventory_fixture()
    if present:
        actions += (_item_action(legal=legal, ready_in_ms=ready_in_ms),)
    session = ImportedBaselineWaveProgramSessionV1(program, runtime_binding=wave)
    states = _capture_cat_source_states(session)
    decision = session(observation, actions)
    prefixes = tuple(row for row in decision.optional_off_gcd_prefixes if row.action.item_id)
    assert tuple(row.action for row in prefixes) == ((CREST,) if expected_use else ())
    if expected_use:
        assert prefixes[0].guard.action_ready == CREST
        assert states[-1].upper_trinket_supported is True
        assert states[-1].upper_trinket_cooldown_s == 0
        assert CREST in program.action_refs()
    elif ready_in_ms:
        assert states[-1].upper_trinket_cooldown_s == ready_in_ms / 1000
    assert KISS not in tuple(row.action for row in decision.optional_off_gcd_prefixes)


def test_cat_item_cooldown_refreshes_after_use_and_later_native_ready_reuses_item():
    program, wave, observation, actions = _cat_inventory_fixture()
    session = ImportedBaselineWaveProgramSessionV1(program, runtime_binding=wave)
    states = _capture_cat_source_states(session)
    first = session(observation, actions + (_item_action(),))
    assert CREST in tuple(row.action for row in first.optional_off_gcd_prefixes)
    with pytest.raises(RuntimeError, match="feedback before reentry"):
        session(observation, actions + (_item_action(),))
    session.record_last_execution_receipt_v1(first, ({"kind": "OPTIONAL_OFF_GCD_EXECUTED",
        "action": CREST.to_wire(), "state_time_ms": 4000},))
    second = session(observation, actions + (_item_action(legal=False, ready_in_ms=119900),))
    assert CREST not in tuple(row.action for row in second.optional_off_gcd_prefixes)
    assert states[-1].upper_trinket_cooldown_s == 119.9
    session.record_last_execution_receipt_v1(second, ())
    later = replace(observation, state={**observation.state, "time_ms": 124000}, visibility_cutoff_ms=124000)
    third = session(later, actions + (_item_action(),))
    assert CREST in tuple(row.action for row in third.optional_off_gcd_prefixes)
    assert states[-1].upper_trinket_cooldown_s == 0


def test_old_cat_descriptor_without_item_binding_does_not_gain_native_trinket():
    program, wave, observation, actions = _cat_inventory_fixture(bindings=[])
    before = program.to_dict()
    session = ImportedBaselineWaveProgramSessionV1(program, runtime_binding=wave)
    decision = session(observation, actions + (_item_action(),))
    assert not any(row.action.item_id for row in decision.optional_off_gcd_prefixes)
    assert session._source._inputs.upper_trinket_supported is False
    assert session._source._inputs.upper_trinket_cooldown_s == 1
    assert program.to_dict() == before


def test_cat_lower_inventory_slot_maps_to_its_equipped_crest_not_upper_slot():
    program, wave, observation, actions = _cat_inventory_fixture(upper_item=22954, lower_item=23041,
        bindings=[{"locator": "inventory:14", "action": CREST.to_wire()}])
    session = ImportedBaselineWaveProgramSessionV1(program, runtime_binding=wave)
    states = _capture_cat_source_states(session)
    decision = session(observation, actions + (_item_action(),))
    assert tuple(row.action for row in decision.optional_off_gcd_prefixes if row.action.item_id) == (CREST,)
    assert states[-1].upper_trinket_supported is False
    assert states[-1].lower_trinket_supported is True
    assert states[-1].lower_trinket_cooldown_s == 0


@pytest.mark.parametrize("time_ms, expected_use", ((0, False), (3000, False), (3001, True)))
def test_native_inventory_readiness_preserves_original_cat_three_second_gate(time_ms, expected_use):
    program, wave, observation, actions = _cat_inventory_fixture()
    observation = replace(observation, state={**observation.state, "time_ms": time_ms}, visibility_cutoff_ms=time_ms)
    session = ImportedBaselineWaveProgramSessionV1(program, runtime_binding=wave)
    decision = session(observation, actions + (_item_action(),))
    assert (CREST in tuple(row.action for row in decision.optional_off_gcd_prefixes)) is expected_use


def test_route_owned_equipped_item_cannot_be_repeated_by_cat_source():
    bindings = [{"locator": "inventory:13", "action": CREST.to_wire()},
                {"locator": "inventory:14", "action": KISS.to_wire()}]
    program, wave, observation, actions = _cat_inventory_fixture(bindings=bindings)
    session = ImportedBaselineWaveProgramSessionV1(program, runtime_binding=wave)
    decision = session(observation, actions + (_item_action(), _item_action(KISS)))
    assert tuple(row.action for row in decision.optional_off_gcd_prefixes if row.action.item_id) == (CREST,)
    assert KISS not in program.action_refs()


def _named_route_inventory_inputs(upper_item, lower_item):
    binding, _, _, _ = _session_inputs()
    request = deepcopy(dict(binding.request))
    items = request["raid"]["parties"][0]["players"][0]["equipment"]["items"]
    items[12], items[13] = {"id": upper_item}, {"id": lower_item}
    guids = binding.native_target_guids
    for target, guid in zip(request["encounter"]["targets"], guids):
        target["name"] = guid
    native = {"request": request,
        "responsive_case_receipt": {"source": {"instance_id": "fixture-instance",
            "focal_player_guid": "fixture-player"}},
        "occurrence_index_registry": [{"target_index": index, "target_guid": guid}
            for index, guid in enumerate(guids)],
        "dynamic_config": {"content_sha256": binding.dynamic_config_digest,
            "target_health": [{"target_index": index, "maximum_health": context.target_max_health,
                "current_health": context.target_max_health / 2}
                for index, context in binding.target_contexts.items()]}}
    return native, {
        "metadata": {"id": "fixture-instance", "units": {guid: {
            "name": binding.target_contexts[index].target_name} for index, guid in enumerate(guids)}},
        "exact_build": {"request": deepcopy(request), "equipped_item_names": list(binding.equipped_item_names),
            "source_identity": {"instance_id": "fixture-instance", "player_guid": "fixture-player"}},
        "source_metadata_artifact_sha256": "a" * 64,
        "deployed_runtime_binding": _setup()[1]}


@pytest.mark.parametrize("upper, lower, owned, expected_bindings", (
    (23041, 22954, (KISS,), (("inventory:13", CREST),)),
    (22954, 23041, (KISS,), (("inventory:14", CREST),)),
    (19406, 99999, (), ()),
    (23041, 22954, (), (("inventory:13", CREST), ("inventory:14", KISS))),
))
def test_native_inventory_freezer_binds_actual_slots_only(upper, lower, owned, expected_bindings):
    native, kwargs = _named_route_inventory_inputs(upper, lower)
    before = deepcopy(native)
    programs = freeze_native_inventory_baseline_programs_from_named_route_v1(
        native, **kwargs, route_owned_action_refs=owned)
    config = json.loads(programs[CAT].adapter_authority_json)
    actual = tuple((row["locator"], ActionRef.from_wire(row["action"]))
        for row in config["inputs"]["item_action_bindings"])
    assert actual == expected_bindings
    assert config["inputs"]["upper_trinket_supported"] is any(
        locator == "inventory:13" for locator, _action in expected_bindings)
    assert config["inputs"]["lower_trinket_supported"] is any(
        locator == "inventory:14" for locator, _action in expected_bindings)
    assert native == before
    assert config["request"]["raid"] == native["request"]["raid"]
    assert not any(row.item_id in (19406, 99999) for row in programs[CAT].action_refs())
    assert not set(owned).intersection(programs[CAT].action_refs())


def test_original_named_freezer_remains_frozen_without_native_inventory_rewrite():
    native, kwargs = _named_route_inventory_inputs(23041, 22954)
    programs = freeze_baseline_programs_from_named_route_v1(native, **kwargs, route_owned_action_refs=(KISS,))
    config = json.loads(programs[CAT].adapter_authority_json)
    assert config["inputs"]["item_action_bindings"] == []
    assert config["inputs"]["upper_trinket_supported"] is False
    assert config["inputs"]["lower_trinket_supported"] is False
