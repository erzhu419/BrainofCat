from copy import deepcopy
from dataclasses import replace

import pytest

from o2o_dps.causal_guard_v1 import ObservableCausalGuardV1
from o2o_dps.offline_route_d11_campaign_authority_v1 import (
    TIMEOUTS_MS, build_d11_fragment_panel_v1, derive_d11_campaign_authority_v1,
)
from o2o_dps.offline_wave_feedback_fragment_library_v1 import build_fury_source_fragment_library_v1
from o2o_dps.offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, FragmentWaveProgramV1, GuardedActionV1, GuardedQueueV1,
    fragment_wave_program_from_dict_v1,
)
from o2o_dps.sim_bridge import ActionRef
from test_offline_route_d10_campaign_authority_v1 import _groups
from test_offline_route_d7_campaign_authority_v1 import _base_authority


def _selection_summary():
    guard = ObservableCausalGuardV1(target_index=0, target_attackable_is=True)
    normal, execute, contra = build_fury_source_fragment_library_v1()[:3]
    program = FragmentWaveProgramV1("d10-fragment-candidate-0042", (
        FeedbackFragmentV1("offline-slam", gcd_rules=(GuardedActionV1(ActionRef(spell_id=45961), guard),),
            queue_rules=(GuardedQueueV1(ActionRef(spell_id=25286, tag=1), guard),),
            off_gcd_once=(GuardedActionV1(ActionRef(item_id=23041)),)),
        FeedbackFragmentV1("offline-execute", gcd_rules=(GuardedActionV1(ActionRef(spell_id=20662), guard),)),
    ), replace(normal, fragment_id="composed-tail", gcd_rules=normal.gcd_rules + execute.gcd_rules,
        queue_rules=contra.queue_rules), source_refs=("chronicle:seed-guid",))
    return {"selection_receipt": {
        "nomination_decision": "SEARCHED_CANDIDATE_FROZEN_FOR_HELDOUT",
        "frozen_candidate": {"candidate_id": program.program_id, "role": "SEARCHED", "program": program.to_dict()},
    }}


def _programs(panel):
    return {row["candidate_id"]: fragment_wave_program_from_dict_v1(row["program"])
            for row in panel["manifests"]}


def test_exact_seed_parent_all_source_parents_unique_and_order_independent():
    summary, groups = _selection_summary(), _groups()
    before = deepcopy((summary, groups))
    panel = build_d11_fragment_panel_v1(summary, groups)
    assert (summary, groups) == before
    assert panel == build_d11_fragment_panel_v1(summary, tuple(reversed(groups)))
    assert panel["candidate_count"] == 128
    assert len({row["behavior_key"] for row in panel["manifests"]}) == 128
    assert len(_programs(panel)) == 128
    seed = fragment_wave_program_from_dict_v1(summary["selection_receipt"]["frozen_candidate"]["program"])
    assert _programs(panel)[panel["manifests"][0]["candidate_id"]].behavior_key() == seed.behavior_key()
    coverage = panel["coverage"]
    assert len(coverage["source_parent_no_edit_candidate_ids"]) == 6
    assert coverage["seed_parent_from_d10_selection_only"] is True
    assert coverage["seed_parent_was_promoted"] is False
    for group in groups:
        candidate_id = coverage["source_parent_no_edit_candidate_ids"][f"d10-source-parent-{group['player_guid']}"]
        assert [f.gcd_rules[0].action_ref.spell_id for f in _programs(panel)[candidate_id].fragments] == [
            row["action_ref"]["spell_id"] for row in group["actions"]]


def test_both_positions_have_timeout_only_count_only_and_source_edits():
    panel = build_d11_fragment_panel_v1(_selection_summary(), _groups())
    programs = _programs(panel)
    seed = programs[panel["coverage"]["seed_parent_candidate_id"]]
    for position in (0, 1):
        assert {p.fragments[position].max_elapsed_ms for p in programs.values()
            if len(p.fragments) == 2 and p.fragments[1 - position] == seed.fragments[1 - position]
            and p.fragments[position].gcd_rules == seed.fragments[position].gcd_rules
            and p.fragments[position].queue_rules == seed.fragments[position].queue_rules
            and p.fragments[position].off_gcd_once == seed.fragments[position].off_gcd_once
            and p.fragments[position].accepted_gcd_limit == 1} >= set(TIMEOUTS_MS)
        assert {p.fragments[position].accepted_gcd_limit for p in programs.values()
            if len(p.fragments) == 2 and p.fragments[1 - position] == seed.fragments[1 - position]
            and p.fragments[position].gcd_rules == seed.fragments[position].gcd_rules
            and p.fragments[position].max_elapsed_ms == 5000} >= {1, 2, 3}
    operations = panel["coverage"]["candidate_operations"]
    assert {tuple(row["edited_positions"]) for row in operations if row["operation_family"] == "source_replace"} == {(0,), (1,)}
    assert panel["coverage"]["timeout_edit_candidate_counts_by_position"] == {"0": 4, "1": 4}
    assert {"swap", "delete", "insert", "replace_tail", "source_composed_prefix"} <= set(
        panel["coverage"]["operation_family_candidate_counts"])


def test_queue_variants_keep_attackability_and_joint_execute_timeout_coverage():
    panel = build_d11_fragment_panel_v1(_selection_summary(), _groups())
    programs = _programs(panel)
    choices = panel["coverage"]["opening_queue_choice_candidate_ids"]
    assert not programs[choices["keep"]].fragments[0].queue_rules
    cancel = programs[choices["cancel"]].fragments[0].queue_rules[0]
    assert cancel.action_ref is None and cancel.guard.target_attackable_is is True
    for floor in (20, 30, 45, 60):
        rule = programs[choices[f"heroic-rage-{floor}"]].fragments[0].queue_rules[0]
        assert rule.guard.rage_gte == floor
        assert rule.guard.target_attackable_is is True and rule.guard.target_index == 0
    for label in ("keep", "cancel", "heroic-rage-20", "heroic-rage-30", "heroic-rage-45", "heroic-rage-60"):
        rules = programs[choices[label]].fragments[0].queue_rules
        assert {p.fragments[1].max_elapsed_ms for p in programs.values()
                if len(p.fragments) == 2 and p.fragments[0].queue_rules == rules
                and p.fragments[1].gcd_rules[0].action_ref == ActionRef(spell_id=20662)} >= set(TIMEOUTS_MS)


def test_frozen_old_retention_native_case_route_and_fresh_cohorts():
    from o2o_dps.offline_route_campaign_profile_v1 import D10_PROFILE, D11_PROFILE
    base, summary, groups = _base_authority(), _selection_summary(), _groups()
    before = deepcopy((base, summary, groups))
    authority = derive_d11_campaign_authority_v1(base, summary, groups)
    assert (base, summary, groups) == before
    assert authority["native_route_case"] == base["native_route_case"]
    contract = authority["selection_contract"]
    assert contract["candidate_counts"] == {"retention": 1, "searched": 128, "total": 129}
    assert contract["candidate_manifests"][0] == base["selection_contract"]["candidate_manifests"][0]
    assert contract["route"] == base["selection_contract"]["route"]
    assert contract["campaign_id"] == D11_PROFILE.campaign_id
    cohorts = contract["paired_seed_cohorts"]
    selection = {row["simulator_seed"] for row in cohorts["selection"]}
    heldout = {row["simulator_seed"] for row in cohorts["heldout"]}
    old = {s for phase in (D10_PROFILE.selection, D10_PROFILE.heldout)
           for s, _ in phase.seed_pairs(D10_PROFILE.partner_seed_offset)}
    assert len(selection) == 32 and len(heldout) == 48
    assert selection.isdisjoint(heldout) and (selection | heldout).isdisjoint(old)
    assert min(selection) == 2026102601 and min(heldout) == 2026102649


def test_heldout_fields_do_not_select_or_change_panel():
    summary = _selection_summary()
    panel = build_d11_fragment_panel_v1(summary, _groups())
    summary["heldout_receipt"] = {"frozen_candidate": {"program": "not-a-program"}, "promotion_decision": "PROMOTED"}
    assert build_d11_fragment_panel_v1(summary, _groups()) == panel


def test_owned_source_actions_are_stripped_but_unavailable_donor_item_retained():
    groups = deepcopy(_groups())
    owned = ActionRef(item_id=23570)
    action = {**groups[0]["actions"][0], "lane": "off_gcd", "action_ref": owned.to_wire(),
              "source_ref": "chronicle:route-owned-go"}
    groups[0]["actions"] = (action, *groups[0]["actions"])
    panel = build_d11_fragment_panel_v1(_selection_summary(), groups, route_owned_action_refs=(owned,))
    assert panel["coverage"]["route_owned_source_go_actions_removed"][0]["action_ref"] == owned.to_wire()
    assert all(owned not in p.action_refs() for p in _programs(panel).values())
    assert ActionRef(item_id=23041) in _programs(panel)[panel["coverage"]["seed_parent_candidate_id"]].action_refs()


def test_only_frozen_selection_nominee_can_seed_d11():
    summary = _selection_summary()
    summary["selection_receipt"]["nomination_decision"] = "RETAIN_BASELINE"
    with pytest.raises(ValueError, match="frozen D10 selection"):
        build_d11_fragment_panel_v1(summary, _groups())
