from copy import deepcopy
from dataclasses import replace
import gzip
import json

import pytest

from o2o_dps.offline_route_d15_source_pool_v1 import (
    build_d15_source_pool_v1, collect_d15_source_pool_gzip_v1,
    refresh_d15_native_legality_guards_v1, normalize_existing_d15_source_pool_v1,
)
from o2o_dps import offline_route_d15_source_pool_v1 as source_pool_module
from o2o_dps.offline_wave_feedback_fragments_v1 import fragment_wave_program_from_dict_v1
from o2o_dps.offline_wave_feedback_fragment_runtime_v1 import FragmentWaveProgramSessionV1
from o2o_dps.offline_wave_policy_v1 import OfflineWaveRuntimeBindingV1
from o2o_dps.policy_observation_causal_projection_v1 import CausalLiveStateProjectionV1
from o2o_dps.sim_bridge import ActionRef, AvailableAction


BT, WW, EX, SHOUT = (ActionRef(spell_id=spell) for spell in (23894, 1680, 20662, 25289))
BERSERKER_RAGE = ActionRef(spell_id=18499)


def _player(guid, spells):
    transitions = []
    for index, spell in enumerate(spells):
        transitions.append({"trace_index": index,
            "current_event_present_in_state_before": False, "future_outcomes_in_state_before": False,
            "state_before": {"wave_elapsed_ms": index * 1600,
                "prefix_damage_amount_total": index * 3000,
                "actor_last_observed_target_guid": None if index == 0 else "enemy-0",
                "actor_recent_exact_trace_indices": list(range(max(0, index - 2), index)),
                "leave_one_player_out_background_before": {
                    "included_background_damage": index * 2000,
                    "prefix_elapsed_average_background_dps": None if index == 0 else 1250}},
            "current_event_label": {"event_type": "GO", "spell": {"id": spell, "name": "test"},
                "action": {"phase": "GO", "item_id": None},
                "source_lane": "FRIENDLY_PLAYER", "attribution_kind": "DIRECT_FRIENDLY_PLAYER",
                "target": {"guid": "enemy-0", "voting_enemy_target": True}}})
    return {"player": {"guid": guid, "class": "WARRIOR"},
        "warrior_spec_lane": {"partition_key": "WARRIOR_FURY", "observed_spec": "Fury",
            "evidence_status": "OBSERVED", "exact_guid_match": True,
            "fury_or_arms_conflict_free_observation": True}, "prefix_transitions": transitions}


def _record(wave="anchor", spells=(23894, 1680), *, instance="raid", guid="A", duration=6109, clean=True):
    return {"schema": "chronicle_external_team_wave_model_wave/v2",
        "wave": {"instance_id": instance, "wave_id": wave},
        "raid_provenance": {"contamination": {"candidate_filter_passed": clean}},
        "exact_trace": [{"event": {"target": {"guid": "enemy-0", "voting_enemy_target": True}}}],
        "descriptive_outcome": {"reconstruction_binding": {"window": {
            "first_anchor": {"timestamp_ms": 10000}, "last_boundary_anchor": {"timestamp_ms": 10000 + duration},
            "last_context_anchor": {"timestamp_ms": 10000 + duration}, "start_offset_ms": 0,
            "last_hostile_creature_boundary_offset_ms": duration,
            "last_observed_context_offset_ms": duration, "boundary_duration_ms": duration,
            "context_duration_ms": duration}}}, "players": [_player(guid, spells)]}


def _program(pool, index=0):
    return fragment_wave_program_from_dict_v1(pool["parent_manifests"][index]["program"])


def _session(program):
    return FragmentWaveProgramSessionV1(program,
        OfflineWaveRuntimeBindingV1("wave", ("enemy-0",), (10,)))


def _observation(ms, hp=100, auras=None, rage=100):
    return CausalLiveStateProjectionV1(state={"time_ms": ms, "target_index": 0,
        "power": {"type": "rage", "current": rage, "maximum": 100},
        "auras": [] if auras is None else auras,
        "swing_queue": {"kind": "NONE", "status": "NONE"}, "precombat": {"active": False},
        "dynamic_target_semantics": {"targets": [{"target_index": 0,
            "maximum_health": 100, "current_health": hp, "attackable": True, "dead": False}]}},
        policy_to_simulator_target_index=(10,), visibility_cutoff_ms=ms)


def _available(*actions, illegal=()):
    return tuple(AvailableAction(index, action, "test", action not in illegal, 0, True)
                 for index, action in enumerate(actions))


def _accept(session, decision):
    session.record_last_execution_receipt_v1(decision,
        ({"kind": "TERMINAL_GCD", "action": decision.gcd_action.to_wire(), "state_time_ms": 1},))


def test_actors_and_waves_are_balanced_not_first_guid_per_wave():
    anchor = _record()
    anchor["players"].extend((_player("B", (45961, 20662)), _player("C", (1680, 23894))))
    other = _record("other", (1680, 20662), guid="A")
    other["players"].append(_player("B", (23894, 45961)))
    pool = build_d15_source_pool_v1((anchor, other), anchor_wave_id="anchor", max_parents=3)
    assert {manifest["source_guide"]["player_guid"] for manifest in pool["parent_manifests"]} == {"A", "B", "C"}
    assert pool["coverage"]["source_parent_wave_count"] == 2
    assert pool["coverage"]["source_parent_actor_count"] == 3


def test_strict_prefix_context_and_actual_intervals_are_retained_not_future_fields():
    anchor = _record()
    anchor["players"][0]["prefix_transitions"][1]["state_before"].update({
        "future_death_time_ms": 99999, "rage": 70, "target_hp_pct": 42})
    pool = build_d15_source_pool_v1((anchor,), anchor_wave_id="anchor")
    guide = pool["parent_manifests"][0]["source_guide"]
    row = guide["confirmed_sequence"][1]
    assert row["observed_inter_action_ms"] == 1600
    assert row["prefix_context"]["prefix_damage_amount_total"] == 3000
    assert row["prefix_context"]["actor_recent_exact_trace_indices"] == [0]
    assert row["prefix_context"]["actor_recent_confirmed_go_actions"] == [{
        "action_ref": BT.to_wire(), "lane": "gcd", "elapsed_ms": 0, "target_guid": "enemy-0"}]
    assert row["prefix_context"]["leave_one_player_out_background_before"]["prefix_elapsed_average_background_dps"] == 1250
    assert {"rage", "current_target_health", "maximum_target_health", "buffs"} == set(guide["missing_observed_state_fields"])
    assert "future_death_time_ms" not in json.dumps(pool)
    assert "target_hp_pct" not in row["prefix_context"] and "rage" not in row["prefix_context"]
    assert guide["historical_elapsed_is_execution_schedule"] is False
    assert guide["observed_gaps_are_intentional_wait_labels"] is False


def test_suffix_uses_only_this_donor_observed_actions_not_cat_contra_tail():
    pool = build_d15_source_pool_v1((_record(spells=(45961, 7373)),), anchor_wave_id="anchor")
    program = _program(pool)
    assert {rule.action_ref.spell_id for rule in program.tail.gcd_rules} == {45961, 7373}
    assert not program.tail.queue_rules
    assert not any("cat" in ref.lower() or "contra" in ref.lower() for ref in program.tail.source_refs)
    assert pool["coverage"]["tail_is_source_plugin_composition"] is False
    assert pool["coverage"]["independent_controller_is_complete_observed_policy"] is False


def test_real_berserker_rage_go_is_a_finite_native_gcd_not_an_optional_prefix():
    record = _record(spells=(18499, 23894, 1680))
    pool = build_d15_source_pool_v1((record,), anchor_wave_id="anchor")
    program = _program(pool)
    assert [fragment.gcd_rules[0].action_ref for fragment in program.fragments] == [BERSERKER_RAGE, BT, WW]
    assert not any(rule.action_ref == BERSERKER_RAGE for fragment in program.fragments
                   for rule in fragment.off_gcd_once)
    assert BERSERKER_RAGE not in {rule.action_ref for rule in program.tail.gcd_rules}
    row = pool["parent_manifests"][0]["source_guide"]["confirmed_sequence"][0]
    assert row["lane"] == "gcd"
    assert "canonical_action_lane_before_native_alignment" not in row
    assert "action_lane_alignment_basis" not in row
    session = _session(program)
    first = session(_observation(0), _available(BERSERKER_RAGE, BT, WW))
    assert first.gcd_action == BERSERKER_RAGE and not first.optional_off_gcd_prefixes
    _accept(session, first)
    second = session(_observation(1500), _available(BERSERKER_RAGE, BT, WW))
    assert second.gcd_action == BT
    # The upstream ontology already agrees with native GCD metadata.
    from o2o_dps.offline_wave_policy_v1 import _LANE_BY_KEY
    assert _LANE_BY_KEY["warrior.berserker_rage"] == "gcd"


def test_existing_compact_pool_lane_repair_retains_go_order_source_actions_and_full_donor_tail(monkeypatch):
    record = _record(spells=(20600, 18499, 23894, 1680))
    with monkeypatch.context() as legacy:
        # Recreate the earlier serialized input explicitly, independent of
        # the current upstream ontology.
        def stale_lane(row):
            return dict(row, lane="off_gcd") if row["action_ref"] == BERSERKER_RAGE.to_wire() else dict(row)

        legacy.setattr(source_pool_module, "_native_action_lane_v1", stale_lane)
        old = build_d15_source_pool_v1((record,), anchor_wave_id="anchor")
    original = deepcopy(old)
    old_program = _program(old)
    assert [rule.action_ref.spell_id for rule in old_program.fragments[0].off_gcd_once] == [20600, 18499]
    repaired = normalize_existing_d15_source_pool_v1(old)
    assert old == original
    program = _program(repaired)
    assert program.action_refs() == old_program.action_refs()
    assert program.tail == old_program.tail
    assert [fragment.gcd_rules[0].action_ref for fragment in program.fragments] == [BERSERKER_RAGE, BT, WW]
    assert [rule.action_ref.spell_id for rule in program.fragments[0].off_gcd_once] == [20600]
    before = original["parent_manifests"][0]["source_guide"]["confirmed_sequence"]
    after = repaired["parent_manifests"][0]["source_guide"]["confirmed_sequence"]
    assert [row["source_ref"] for row in after] == [row["source_ref"] for row in before]
    assert [row["elapsed_ms"] for row in after] == [row["elapsed_ms"] for row in before]
    assert [row["action_ref"] for row in after] == [row["action_ref"] for row in before]
    assert [row["lane"] for row in after] == ["off_gcd", "gcd", "gcd", "gcd"]
    assert after[1]["canonical_action_lane_before_native_alignment"] == "off_gcd"
    assert after[1]["action_lane_alignment_basis"] == "NATIVE_AVAILABLE_ACTION_TRIGGERS_GCD_TRUE"
    for fragment in repaired["fragments"]:
        assert not any(rule["action_ref"].get("spell_id") == 18499 for rule in fragment["off_gcd_once"])
    alignment = repaired["coverage"]["native_lane_alignment"]
    assert alignment["moved_parent_off_gcd_rule_count"] == 1
    assert alignment["moved_library_off_gcd_rule_count"] == 1
    assert alignment["moved_confirmed_sequence_action_count"] == 1
    assert alignment["source_action_refs_preserved"] and alignment["cached_donor_tails_preserved"]
    assert alignment["raw_stage5_rescanned"] is False


def test_early_execute_does_not_seize_opening_and_can_return_in_live_execute_phase():
    pool = build_d15_source_pool_v1((_record(spells=(20662, 23894, 1680)),), anchor_wave_id="anchor")
    program, session = _program(pool), _session(_program(pool))
    assert program.fragments[0].entry_guard.action_ready == EX
    first = session(_observation(50000), _available(EX, BT, WW, illegal=(EX,)))
    assert first.gcd_action == BT and first.wait_ms is None
    _accept(session, first)
    second = session(_observation(51500), _available(EX, BT, WW, illegal=(EX,)))
    assert second.gcd_action == WW
    _accept(session, second)
    late = session(_observation(53000, hp=15), _available(EX, BT, WW))
    assert late.gcd_action == EX
    assert program.tail.gcd_rules[0].guard.action_ready == EX
    assert all(fragment.max_elapsed_ms <= 3000 for fragment in program.fragments)
    assert all(rule.guard is None or rule.guard.pull_relative_time_gte_ms is None
               for fragment in program.fragments for rule in fragment.gcd_rules)


def test_warm_battle_shout_skips_without_using_gcd_and_missing_buff_can_be_cast():
    pool = build_d15_source_pool_v1((_record(spells=(25289, 23894)),), anchor_wave_id="anchor")
    program = _program(pool)
    session = _session(program)
    decision = session(_observation(40000, auras=[{"action": SHOUT.to_wire(), "remaining_ms": 60000}]),
                       _available(SHOUT, BT))
    assert decision.gcd_action == BT
    assert session.fragment_index == 1 and session.accepted_gcd_count == 0
    fresh = _session(program)(_observation(40000), _available(SHOUT, BT))
    assert fresh.gcd_action == SHOUT
    assert all(rule.action_ref != SHOUT for rule in program.tail.gcd_rules)


def test_queue_go_is_inferred_request_and_reserves_observed_gcd_base_cost():
    pool = build_d15_source_pool_v1((_record(spells=(25286, 23894)),), anchor_wave_id="anchor")
    program = _program(pool)
    assert program.fragments[0].queue_rules[0].guard.rage_gte == 45
    guide = pool["parent_manifests"][0]["source_guide"]
    assert guide["queue_request_time_observed"] is False
    assert guide["queue_rage_reservation_status"] == "INFERRED_BASE_COST_NOT_OBSERVED_RAGE"


def test_longer_sequence_is_preserved_and_truncation_is_explicit():
    anchor = _record(spells=(23894, 1680, 45961, 7373, 23894, 1680, 20662))
    pool = build_d15_source_pool_v1((anchor,), anchor_wave_id="anchor")
    assert len(_program(pool).fragments) == 7
    short = build_d15_source_pool_v1((anchor,), anchor_wave_id="anchor", max_parent_gcd_actions=3)
    assert len(_program(short).fragments) == 3
    guide = short["parent_manifests"][0]["source_guide"]
    assert guide["source_prefix_truncated"] is True and guide["source_gcd_count"] == 7
    assert EX in _program(short).action_refs()


def test_missing_build_is_not_asserted_same_build_and_metadata_is_retained():
    anchor = _record()
    pool = build_d15_source_pool_v1((anchor,), anchor_wave_id="anchor")
    build = pool["parent_manifests"][0]["source_guide"]["donor_build_observation"]
    assert all(build[key] == {"status": "MISSING"} for key in ("equipment", "talents", "consumables"))
    assert build["matched_to_evaluation_build"] == "NOT_ESTABLISHED"
    anchor["players"][0]["player"]["talents"] = "observed-talents"
    observed = build_d15_source_pool_v1((anchor,), anchor_wave_id="anchor")
    assert observed["parent_manifests"][0]["source_guide"]["donor_build_observation"]["talents"] == {
        "status": "OBSERVED_METADATA", "value": "observed-talents"}
    assert observed["coverage"]["donor_build_matching_established"] is False


def test_owned_activations_start_fail_and_damage_are_not_guide_actions():
    anchor = _record(spells=(28866, 23894))
    for phase in ("START", "FAIL", "DMG"):
        row = deepcopy(anchor["players"][0]["prefix_transitions"][-1])
        row["trace_index"] += len(anchor["players"][0]["prefix_transitions"])
        row["current_event_label"]["event_type"] = phase
        anchor["players"][0]["prefix_transitions"].append(row)
    pool = build_d15_source_pool_v1((anchor,), anchor_wave_id="anchor",
        route_owned_action_refs=({"item_id": 22954},))
    assert pool["coverage"]["route_owned_go_actions_removed_count"] == 1
    assert len(pool["parent_manifests"][0]["source_guide"]["confirmed_sequence"]) == 1
    assert _program(pool).action_refs() == {BT}


def test_wave_limit_balances_later_instances_instead_of_first_partition_monopoly():
    anchor = _record()
    records = [anchor, *[_record(f"old-{i}", instance="raid", guid="A") for i in range(8)],
        *[_record(f"new-{i}", (1680, 23894), instance="second", guid="B") for i in range(8)]]
    pool = build_d15_source_pool_v1(records, anchor_wave_id="anchor", max_waves=4)
    assert len(pool["coverage"]["matched_waves"]) == 4
    assert [row["instance_id"] for row in pool["coverage"]["matched_waves"]].count("raid") == 2
    assert pool["coverage"]["matched_instance_count"] == 2


def test_multi_partition_collector_uses_bounded_per_partition_quotas(tmp_path):
    paths = [tmp_path / "first.gz", tmp_path / "second.gz"]
    records = [[_record(), _record("first-second", (45961,))],
        [_record("other", (1680, 23894), instance="other", guid="B"),
         _record("other-second", (20662, 23894), instance="other", guid="C")]]
    for path, partition in zip(paths, records):
        with gzip.open(path, "wt", encoding="utf-8") as stream:
            for record in partition:
                stream.write(json.dumps(record) + "\n")
            stream.write("NOT_READ_AFTER_MATCHED_PARTITION_QUOTA\n")
    pool = collect_d15_source_pool_gzip_v1(paths, anchor_wave_id="anchor", max_waves=4)
    assert pool["coverage"]["stage5_partition_count"] == 2
    assert pool["coverage"]["matched_wave_budget_per_partition"] == 2
    assert pool["coverage"]["matched_instance_count"] == 2
    assert pool["coverage"]["source_parent_actor_count"] == 3
    assert '"exact_trace":' not in json.dumps(pool)


def test_incompatible_waves_and_non_prefix_actions_are_rejected():
    anchor = _record()
    pool = build_d15_source_pool_v1((anchor, _record("dirty", clean=False),
        _record("long", duration=30000)), anchor_wave_id="anchor")
    assert pool["coverage"]["matched_wave_count"] == 1
    assert sum(pool["coverage"]["rejected_wave_counts"].values()) == 2
    anchor["players"][0]["prefix_transitions"][0]["future_outcomes_in_state_before"] = True
    with pytest.raises(ValueError, match="strict-prefix"):
        build_d15_source_pool_v1((anchor,), anchor_wave_id="anchor")


def test_utility_only_observation_is_not_claimed_as_complete_source_guide():
    with pytest.raises(ValueError, match="observed-action suffix"):
        build_d15_source_pool_v1((_record(spells=(25289, 11578)),), anchor_wave_id="anchor")


def test_next_live_target_keeps_ordinary_skills_and_execute_uses_current_native_legality():
    pool = build_d15_source_pool_v1((_record(spells=(23894, 20662)),), anchor_wave_id="anchor")
    program = _program(pool)
    session = FragmentWaveProgramSessionV1(program,
        OfflineWaveRuntimeBindingV1("wave", ("dead-first", "live-next"), (10, 11)))
    observation = _observation(60000, hp=80)
    observation = replace(observation, policy_to_simulator_target_index=(11,))
    decision = session(observation, _available(BT, EX, illegal=(EX,)))
    assert decision.gcd_action == BT and decision.target_index == 0
    _accept(session, decision)
    # The next finite Execute cannot reserve the healthy second target. It
    # skips and the current-target donor suffix keeps attacking normally.
    regular = session(replace(observation, state={**observation.state, "time_ms": 61500},
        visibility_cutoff_ms=61500), _available(BT, EX, illegal=(EX,)))
    assert regular.gcd_action == BT
    _accept(session, regular)
    executable = session(replace(observation, state={**observation.state, "time_ms": 63000},
        visibility_cutoff_ms=63000), _available(BT, EX))
    assert executable.gcd_action == EX
    assert pool["parent_manifests"][0]["source_guide"]["execute_phase_rule_status"] == (
        "INFERRED_NATIVE_CURRENT_SELECTED_TARGET_LEGALITY_NOT_OBSERVED_HP")


def test_compact_preparation_refresh_matches_current_fresh_pool_without_raw_re_read():
    pool = build_d15_source_pool_v1((_record(spells=(25289, 25286, 23894, 20662)),), anchor_wave_id="anchor")
    refreshed = refresh_d15_native_legality_guards_v1(pool)
    assert refreshed == pool
    assert refreshed is not pool and refreshed["parent_manifests"] is not pool["parent_manifests"]
    with pytest.raises(ValueError, match="D15 source pool"):
        refresh_d15_native_legality_guards_v1({"schema": "offline_route_d12_source_pool/v1"})
