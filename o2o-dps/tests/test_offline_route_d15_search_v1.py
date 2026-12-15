from copy import deepcopy
from dataclasses import replace
from itertools import islice

import pytest

from o2o_dps.causal_guard_v1 import ObservableCausalGuardV1
from o2o_dps.offline_route_d15_search_v1 import (
    FULL_SOURCE_IDS, _mixed_donor_pairs, _mixed_two_proposals, _wait_fallback_proposals,
    build_d15_block_panel_v1, derive_d15_campaign_authority_v1,
    diverse_finalists_v1, select_d15_elites_v1,
)
from o2o_dps.offline_route_program_v1 import route_wave_program_from_dict_v1
from o2o_dps.offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, FragmentWaveProgramV1, GuardedActionV1,
)
from o2o_dps.offline_wave_source_fragment_program_v1 import SourceFragmentWaveProgramV1
from o2o_dps.sim_bridge import ActionRef
from test_offline_route_d13_search_v1 import _inputs
from test_offline_route_d7_campaign_authority_v1 import _base_authority
from test_offline_wave_feedback_fragment_runtime_v1 import _session, _obs, _available, _accept


BT, WW, EXECUTE = (ActionRef(spell_id=spell) for spell in (23894, 1680, 20662))


def _fragment(name, action, **fields):
    return FeedbackFragmentV1(name, gcd_rules=(GuardedActionV1(action),), **fields)


def _panel(generation=1, parents=None, budget=128):
    baselines, pool, nominee, _old = _inputs()
    for index, manifest in enumerate(pool["parent_manifests"]):
        manifest["source_guide"] = {"player_guid": f"player-{index}", "observed_wave": f"wave-{index}"}
    return build_d15_block_panel_v1(generation, parents or [nominee, *pool["parent_manifests"]],
                                   pool, baselines, candidate_budget=budget)


def _summary(panel, *, independent_loses=True):
    groups, scores = [], []
    for index, row in enumerate(panel["manifests"]):
        program = route_wave_program_from_dict_v1(row["program"])
        mean = 10000 - index
        if independent_loses and isinstance(program, FragmentWaveProgramV1):
            mean -= 5000
        scores.append({"candidate_id": row["candidate_id"],
            "mean_successor_focal_effective_damage": mean,
            "mean_successor_focal_effective_dps": mean / 10,
            "all_seed_endpoints_technically_valid": True,
            "comparison_vs_retention": {"feasible_vs_retention": False,
                "eligible_for_heldout_nomination": False}})
        groups.append({"group_id": f"native-{index}", "member_candidate_ids": [row["candidate_id"]]})
    return {"selection_receipt": {"candidate_summaries": scores},
            "runtime_equivalence_groups": {"groups": groups}}


def test_mixed_donor_pairs_cover_different_actions_and_both_orders_before_diagonal():
    pool = (_fragment("bt", BT), _fragment("bt-rage", BT,
        entry_guard=ObservableCausalGuardV1(rage_gte=40)),
        _fragment("ww", WW), _fragment("execute", EXECUTE))
    pairs = list(_mixed_donor_pairs(pool))
    actions = [tuple(fragment.gcd_rules[0].action_ref for fragment in pair) for pair in pairs]
    assert len(actions) == 9  # Six directed mixed choices, then three repeats.
    assert all(left != right for left, right in actions[:6])
    assert actions[1] == tuple(reversed(actions[0]))
    assert set(actions[:6]) == {(a, b) for a in (BT, WW, EXECUTE)
                               for b in (BT, WW, EXECUTE) if a != b}
    assert all(left == right for left, right in actions[6:])
    assert list(_mixed_donor_pairs(pool, 2)) != pairs


def test_two_position_proposals_do_not_require_a_full_round_to_reach_reverse():
    pool = (_fragment("bt", BT), _fragment("ww", WW), _fragment("execute", EXECUTE))
    parent = FragmentWaveProgramV1("parent", (pool[2], pool[2], pool[2]), pool[0])
    proposals = list(islice(_mixed_two_proposals(parent, pool, 0), 6))
    first, second = proposals[:2]
    assert first[0].fragments[:2] == (pool[0], pool[1])
    assert second[0].fragments[:2] == (pool[1], pool[0])
    assert first[2] == second[2] == (0, 1)
    assert any(row[2] == (0, 2) for row in proposals)  # Not adjacent-only edits.


def test_wait_only_and_fallback_are_executable_alternatives_not_a_forced_runtime_change():
    primary = _fragment("wait-execute", EXECUTE, max_elapsed_ms=2000)
    filler = _fragment("bt", BT)
    parent = FragmentWaveProgramV1("parent", (primary,), filler)
    proposals = list(_wait_fallback_proposals(parent, (primary, filler), 0))
    wait_program = next(program for program, label, _ in proposals if label.startswith("wait-only"))
    fallback_program = next(program for program, label, _ in proposals
                            if label.startswith("fallback-bt-at"))
    wait_session = _session(wait_program.fragments[0], tail=filler)
    fallback_session = _session(fallback_program.fragments[0], tail=filler)
    available = _available(EXECUTE, BT, illegal=(EXECUTE,))
    waiting = wait_session(_obs(0), available)
    fallback = fallback_session(_obs(0), available)
    assert waiting.gcd_action is None and waiting.wait_ms == 100
    assert fallback.gcd_action == BT
    _accept(wait_session, waiting, "TERMINAL_WAIT")
    _accept(fallback_session, fallback)
    assert wait_session.accepted_gcd_count == 0
    assert fallback_session.accepted_gcd_count == 1
    assert wait_session(_obs(100), _available(EXECUTE, BT)).gcd_action == EXECUTE


def test_panel_keeps_exact_parents_sources_provenance_and_joint_neighborhoods():
    baselines, pool, nominee, _old = _inputs()
    pool["parent_manifests"][0]["source_guide"] = {"player_guid": "observed-player", "wave_id": "donor-wave"}
    parents = [nominee, *pool["parent_manifests"]]
    before = deepcopy((baselines, pool, parents))
    panel = build_d15_block_panel_v1(1, parents, pool, baselines)
    assert (baselines, pool, parents) == before
    assert panel == build_d15_block_panel_v1(1, parents, pool, baselines)
    assert len(panel["manifests"]) == 131
    assert len({row["behavior_key"] for row in panel["manifests"]}) == 131
    assert tuple(row["candidate_id"] for row in panel["manifests"][:3]) == FULL_SOURCE_IDS
    by_id = {row["candidate_id"]: row for row in panel["manifests"]}
    for parent in parents:
        assert by_id[parent["candidate_id"]] == parent
    assert any(row.get("source_guide", {}).get("player_guid") == "observed-player"
               and "search_lineage" in row for row in panel["manifests"])
    coverage = panel["coverage"]
    assert {"replace_two", "joint_short_chain", "wait_or_fallback", "two_opt_reversal",
            "queue_resource", "joint_feedback", "checkpoint_shift", "block_entry_state"} <= set(
                coverage["operation_family_candidate_counts"])
    assert coverage["independent_mutation_slots_used"] >= coverage["independent_mutation_slot_minimum"]
    assert coverage["heldout_rows_consumed"] == 0
    for row in panel["manifests"]:
        program = route_wave_program_from_dict_v1(row["program"])
        assert program.behavior_key() == row["behavior_key"]
        if isinstance(program, SourceFragmentWaveProgramV1):
            assert all(not fragment.off_gcd_once for fragment in program.fragments)
            checkpoints = [entry.after_accepted_gcd_count for entry in program.block_entries]
            assert checkpoints == sorted(checkpoints)
            assert len(program.block_entries) == len(program.fragments)


def test_small_budget_still_reaches_a_mixed_pair_and_reverse_in_the_same_turn():
    panel = _panel(budget=16)
    operations = [row for row in panel["coverage"]["candidate_operations"]
                  if row["operation_family"] == "replace_two"]
    assert len(operations) >= 2
    assert operations[0]["parent_program_id"] == operations[1]["parent_program_id"]
    assert operations[0]["edited_positions"] == operations[1]["edited_positions"]
    programs = {row["candidate_id"]: route_wave_program_from_dict_v1(row["program"])
                for row in panel["manifests"]}
    left, right = operations[0]["edited_positions"]
    first, second = (programs[row["candidate_id"]] for row in operations[:2])
    assert first.fragments[left].gcd_rules != first.fragments[right].gcd_rules
    assert first.fragments[left] == second.fragments[right]
    assert first.fragments[right] == second.fragments[left]
    assert panel["coverage"]["independent_mutation_slots_used"] >= panel["coverage"]["independent_mutation_slot_minimum"]


def test_a_single_action_guide_keeps_its_independent_budget_when_it_has_no_two_positions():
    baselines, pool, _nominee, _old = _inputs()
    parent = FragmentWaveProgramV1("single-action-guide", (_fragment("bt", BT),), _fragment("ww", WW))
    manifest = {"candidate_id": parent.program_id, "role": "SEARCHED",
                "behavior_key": parent.behavior_key(), "program": parent.to_dict()}
    pool["parent_manifests"] = [manifest]
    panel = build_d15_block_panel_v1(1, [manifest], pool, baselines, candidate_budget=8)
    assert panel["candidate_count"] == 8
    assert panel["coverage"]["independent_mutation_slots_used"] >= panel["coverage"]["independent_mutation_slot_minimum"]


def test_training_preserves_lower_scoring_independent_branches_but_finalists_have_no_quota():
    panel = _panel()
    summary = _summary(panel)
    before = deepcopy((panel, summary))
    elites = select_d15_elites_v1(summary, panel)
    assert (panel, summary) == before
    assert len(elites["parent_manifests"]) == 8
    assert elites["coverage"]["independent_branch_slots_retained"] == 2
    assert len(set(elites["coverage"]["elite_native_group_ids"])) == 8
    finalists = diverse_finalists_v1(summary, panel)
    assert finalists["manifests"][:3] == panel["manifests"][:3]
    assert all(isinstance(route_wave_program_from_dict_v1(row["program"]), SourceFragmentWaveProgramV1)
               for row in finalists["manifests"][3:])
    assert finalists["coverage"]["branch_quota_used_for_finalists"] is False
    summary["heldout_receipt"] = "previous 512 must not be consulted"
    assert select_d15_elites_v1(summary, panel) == elites
    assert diverse_finalists_v1(summary, panel) == finalists
    second = _panel(2, elites["parent_manifests"])
    by_id = {row["candidate_id"]: row for row in second["manifests"]}
    assert all(by_id[row["candidate_id"]] == row for row in elites["parent_manifests"])
    assert second["coverage"]["independent_guide_seeded_every_generation"] is True
    assert second["coverage"]["independent_mutation_slots_used"] >= second["coverage"]["independent_mutation_slot_minimum"]


def test_independent_guides_are_reseeded_even_when_supplied_elites_are_all_sources():
    first = _panel()
    finalists = diverse_finalists_v1(_summary(first), first)
    second = _panel(3, finalists["manifests"][3:])
    programs = [route_wave_program_from_dict_v1(row["program"]) for row in second["manifests"][3:]]
    assert any(isinstance(program, FragmentWaveProgramV1) for program in programs)
    assert second["coverage"]["search_branch_candidate_counts"]["independent"] >= 32


def test_contextual_d15_source_pool_integrates_without_losing_observed_provenance():
    from o2o_dps.offline_route_d15_source_pool_v1 import build_d15_source_pool_v1
    from test_offline_route_d15_source_pool_v1 import _player, _record

    record = _record(spells=(23894, 1680, 20662))
    record["players"].extend((_player("B", (45961, 23894)), _player("C", (1680, 23894))))
    pool = build_d15_source_pool_v1((record,), anchor_wave_id="anchor")
    baselines, _old_pool, nominee, _old = _inputs()
    before = deepcopy(pool)
    panel = build_d15_block_panel_v1(1, [nominee], pool, baselines)
    assert pool == before
    by_id = {row["candidate_id"]: row for row in panel["manifests"]}
    assert all(by_id[row["candidate_id"]] == row for row in pool["parent_manifests"])
    assert panel["coverage"]["source_pool_coverage"] == pool["coverage"]
    assert {row["source_guide"]["player_guid"] for row in panel["manifests"] if "source_guide" in row} == {"A", "B", "C"}
    assert panel["coverage"]["independent_mutation_slots_used"] >= panel["coverage"]["independent_mutation_slot_minimum"]


def test_elites_and_finalists_rank_personal_dps_not_total_damage():
    panel = _panel()
    summary = _summary(panel)
    scores = summary["selection_receipt"]["candidate_summaries"]
    preferred = scores[12]
    preferred["mean_successor_focal_effective_damage"] = 1
    preferred["mean_successor_focal_effective_dps"] = 100000
    wrong = scores[-1]
    wrong["mean_successor_focal_effective_damage"] = 1000000000
    wrong["mean_successor_focal_effective_dps"] = 1
    assert select_d15_elites_v1(summary, panel)["parent_manifests"][0]["candidate_id"] == preferred["candidate_id"]
    assert diverse_finalists_v1(summary, panel)["manifests"][3]["candidate_id"] == preferred["candidate_id"]


def test_raw_damage_only_summary_is_not_silently_used_as_d15_personal_dps():
    panel = _panel()
    summary = _summary(panel)
    for row in summary["selection_receipt"]["candidate_summaries"]:
        row.pop("mean_successor_focal_effective_dps")
    finalists = diverse_finalists_v1(summary, panel)
    assert [row["candidate_id"] for row in finalists["manifests"]] == list(FULL_SOURCE_IDS)
    assert finalists["coverage"]["finalist_count_available"] == 0


def test_source_equivalent_and_invalid_candidates_do_not_take_training_slots():
    panel = _panel()
    summary = _summary(panel)
    source_row = next(index for index, row in enumerate(panel["manifests"])
        if isinstance(route_wave_program_from_dict_v1(row["program"]), SourceFragmentWaveProgramV1))
    summary["runtime_equivalence_groups"]["groups"][0]["member_candidate_ids"].append(
        panel["manifests"][source_row]["candidate_id"])
    summary["runtime_equivalence_groups"]["groups"][source_row]["member_candidate_ids"] = []
    summary["selection_receipt"]["candidate_summaries"][source_row + 1]["all_seed_endpoints_technically_valid"] = False
    ids = select_d15_elites_v1(summary, panel)["coverage"]["elite_candidate_ids"]
    assert panel["manifests"][source_row]["candidate_id"] not in ids
    assert panel["manifests"][source_row + 1]["candidate_id"] not in ids


def test_insufficient_budget_or_native_groups_are_reported_without_changing_inputs():
    baselines, pool, nominee, _old = _inputs()
    with pytest.raises(ValueError, match="retain"):
        build_d15_block_panel_v1(1, [nominee, *pool["parent_manifests"]], pool, baselines, candidate_budget=1)
    panel = _panel()
    summary = _summary(panel)
    summary["runtime_equivalence_groups"]["groups"] = [{"group_id": "same-cat",
        "member_candidate_ids": [row["candidate_id"] for row in panel["manifests"]]}]
    elites = select_d15_elites_v1(summary, panel)
    assert elites["parent_manifests"] == []
    assert elites["coverage"]["search_parent_status"] == "NO_NON_SOURCE_NATIVE_PARENT_RETAIN_FULL_BASELINES"
    finalists = diverse_finalists_v1(summary, panel)
    assert [row["candidate_id"] for row in finalists["manifests"]] == list(FULL_SOURCE_IDS)
    assert finalists["coverage"]["finalist_status"] == "NO_NON_SOURCE_NATIVE_FINALIST_RETAIN_FULL_BASELINES"


def test_short_wave_uses_available_native_groups_without_manufacturing_eight():
    panel = _panel()
    summary = _summary(panel)
    source_ids = set(FULL_SOURCE_IDS)
    groups = summary["runtime_equivalence_groups"]["groups"]
    source_groups = [group for group in groups if set(group["member_candidate_ids"]) & source_ids]
    nonsource_ids = [row["candidate_id"] for row in panel["manifests"] if row["candidate_id"] not in source_ids]
    summary["runtime_equivalence_groups"]["groups"] = [*source_groups,
        {"group_id": "actual-short-wave-a", "member_candidate_ids": nonsource_ids[::2]},
        {"group_id": "actual-short-wave-b", "member_candidate_ids": nonsource_ids[1::2]}]
    elites = select_d15_elites_v1(summary, panel)
    assert len(elites["parent_manifests"]) == 2
    assert elites["coverage"]["elite_count_requested"] == 8
    assert len(set(elites["coverage"]["elite_native_group_ids"])) == 2
    finalists = diverse_finalists_v1(summary, panel)
    assert len(finalists["manifests"]) == 5
    assert finalists["coverage"]["finalist_count_available"] == 2
    assert len(set(finalists["coverage"]["finalist_native_group_ids"])) == 2


def test_authority_compiles_against_an_existing_explicit_registered_profile_not_a_new_d15_campaign():
    from o2o_dps.offline_route_campaign_profile_v1 import (
        D14_GENERATION_PROFILES, profile_for_authority_v1,
    )
    from o2o_dps.offline_route_mean_selection_v1 import MEAN_SELECTION_PROTOCOL_V1

    profile = D14_GENERATION_PROFILES[0]
    base = _base_authority()
    before = deepcopy(base)
    authority = derive_d15_campaign_authority_v1(base, _panel(), profile=profile)
    assert base == before
    assert authority["native_route_case"] == base["native_route_case"]
    assert authority["selection_contract"]["retention_candidate_id"] == FULL_SOURCE_IDS[0]
    assert authority["selection_contract"]["candidate_counts"]["total"] == 131
    assert authority["derivation_receipt"]["earlier_512_pairs_used_for_tuning"] is False
    assert authority["derivation_receipt"]["schema"].startswith("offline_route_d15_")
    assert profile_for_authority_v1(authority) == profile
    assert authority["mean_evaluation_protocol"] == MEAN_SELECTION_PROTOCOL_V1
    assert authority["selection_contract"]["campaign_id"] == profile.campaign_id
    assert authority["selection_contract"]["paired_seed_cohorts"]["selection"] == [
        {"simulator_seed": left, "teammate_seed": right}
        for left, right in profile.selection.seed_pairs(profile.partner_seed_offset)]


def test_authority_does_not_silently_register_an_unknown_d15_profile_or_change_lane_count():
    from o2o_dps.offline_route_campaign_profile_v1 import D13_PROFILE, D14_GENERATION_PROFILES

    panel = _panel()
    unregistered = replace(D14_GENERATION_PROFILES[0], profile_id="unregistered-d15",
                           campaign_id="unregistered-d15")
    with pytest.raises(ValueError, match="supported profile"):
        derive_d15_campaign_authority_v1(_base_authority(), panel, profile=unregistered)
    with pytest.raises(ValueError, match="frozen lane count"):
        derive_d15_campaign_authority_v1(_base_authority(), panel, profile=D13_PROFILE)
