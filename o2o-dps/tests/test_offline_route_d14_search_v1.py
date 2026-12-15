from copy import deepcopy
from dataclasses import replace

import pytest

from o2o_dps.offline_route_d14_search_v1 import (
    FULL_SOURCE_IDS, build_d14_block_panel_v1, derive_d14_campaign_authority_v1,
    diverse_finalists_v1, select_d14_elites_v1,
)
from o2o_dps.offline_route_program_v1 import route_wave_program_from_dict_v1
from o2o_dps.offline_wave_feedback_fragments_v1 import FragmentWaveProgramV1
from o2o_dps.offline_wave_source_fragment_program_v1 import SourceFragmentWaveProgramV1
from test_offline_route_d13_search_v1 import _inputs
from test_offline_route_d7_campaign_authority_v1 import _base_authority


def _panel(generation=1, parents=None, budget=128):
    baselines, pool, nominee, _old = _inputs()
    return build_d14_block_panel_v1(generation, parents or [nominee, *pool["parent_manifests"]],
                                    pool, baselines, candidate_budget=budget)


def _summary(panel):
    groups, scores = [], []
    for index, row in enumerate(panel["manifests"]):
        scores.append({"candidate_id": row["candidate_id"],
            "mean_successor_focal_effective_damage": 10000 - index,
            "all_seed_endpoints_technically_valid": True,
            "comparison_vs_retention": {"feasible_vs_retention": False,
                "eligible_for_heldout_nomination": index == 5}})
        groups.append({"group_id": f"native-{index}", "member_candidate_ids": [row["candidate_id"]]})
    return {"selection_receipt": {"candidate_summaries": scores},
            "runtime_equivalence_groups": {"groups": groups}}


def test_panel_keeps_complete_sources_and_exact_full_parents_without_mutation():
    baselines, pool, nominee, _old = _inputs()
    parents = [nominee, *pool["parent_manifests"]]
    before = deepcopy((baselines, pool, parents))
    panel = build_d14_block_panel_v1(1, parents, pool, baselines)
    assert (baselines, pool, parents) == before
    assert panel == build_d14_block_panel_v1(1, parents, pool, baselines)
    assert len(panel["manifests"]) == 131
    assert len({row["behavior_key"] for row in panel["manifests"]}) == 131
    assert tuple(row["candidate_id"] for row in panel["manifests"][:3]) == FULL_SOURCE_IDS
    assert [row["role"] for row in panel["manifests"][:3]] == ["RETENTION", "SEARCHED", "SEARCHED"]
    by_id = {row["candidate_id"]: row for row in panel["manifests"]}
    for parent in parents:
        assert by_id[parent["candidate_id"]] == parent
        assert panel["coverage"]["parent_no_edit_candidate_ids"][parent["candidate_id"]] == parent["candidate_id"]
    assert panel["coverage"]["heldout_rows_consumed"] == 0
    assert panel["coverage"]["source_pool_coverage"] == pool["coverage"]


def test_seed_and_whole_program_edit_families_include_wave_middle_and_offline_guides():
    panel = _panel()
    coverage = panel["coverage"]
    assert {"zero_edit", "whole_guide_source_blocks", "scheduled_multiblock_seed", "replace_one",
        "replace_two", "swap", "insert", "delete", "repeat", "replace_tail", "local_feedback",
        "state_guard", "queue_resource", "joint_feedback", "two_opt_reversal", "checkpoint_shift",
        "block_entry_state"} <= set(coverage["operation_family_candidate_counts"])
    programs = [route_wave_program_from_dict_v1(row["program"]) for row in panel["manifests"][3:]]
    assert any(isinstance(program, FragmentWaveProgramV1) for program in programs)
    scheduled = [program for program in programs if isinstance(program, SourceFragmentWaveProgramV1)
                 and program.block_entries]
    assert {0, 1, 2, 3} <= {entry.after_accepted_gcd_count for program in scheduled for entry in program.block_entries}
    assert any(entry.guard for program in scheduled for entry in program.block_entries)
    assert {source.baseline_id for source in (program.source_program for program in scheduled)} == {
        "CAT", "CONTRA_NEW", "CONTRA_DEPLOYED"}
    assert all(not fragment.off_gcd_once for program in scheduled for fragment in program.fragments)
    assert any(len(program.fragments) >= 4 for program in scheduled)
    assert any(any(fragment.off_gcd_once for fragment in program.fragments)
               for program in programs if isinstance(program, FragmentWaveProgramV1))
    # Schedule order stays valid through insertion/repetition/checkpoint moves.
    for program in scheduled:
        assert len(program.block_entries) == len(program.fragments)
        checkpoints = [entry.after_accepted_gcd_count for entry in program.block_entries]
        assert checkpoints == sorted(checkpoints)
        assert route_wave_program_from_dict_v1(program.to_dict()) == program
    assert any(any(position > 0 for position in row["edited_positions"])
               for row in coverage["candidate_operations"])


def test_next_generations_keep_exact_elites_and_rotate_donors():
    first = _panel()
    elites = select_d14_elites_v1(_summary(first), first)
    second = _panel(2, elites["parent_manifests"])
    third = _panel(3, elites["parent_manifests"])
    for parent in elites["parent_manifests"]:
        assert next(row for row in second["manifests"] if row["candidate_id"] == parent["candidate_id"]) == parent
    assert len(second["manifests"]) == 131
    assert second["coverage"]["source_pool_rotation_offsets_by_parent"] != third["coverage"]["source_pool_rotation_offsets_by_parent"]
    assert second["coverage"]["independent_whole_offline_guides_seeded"] is False
    assert second["coverage"]["parent_program_ids"] == [row["candidate_id"] for row in elites["parent_manifests"]]


def test_native_distinct_elites_ignore_future_heldout_and_retain_search_below_cat():
    panel = _panel()
    summary = _summary(panel)
    # The highest-scoring wire candidate is merely complete Cat at execution;
    # the following candidate is a duplicate native execution of candidate 5.
    summary["runtime_equivalence_groups"]["groups"][0]["member_candidate_ids"].append(panel["manifests"][3]["candidate_id"])
    summary["runtime_equivalence_groups"]["groups"][3]["member_candidate_ids"] = []
    summary["runtime_equivalence_groups"]["groups"][5]["member_candidate_ids"].append(panel["manifests"][4]["candidate_id"])
    summary["runtime_equivalence_groups"]["groups"][4]["member_candidate_ids"] = []
    summary["selection_receipt"]["candidate_summaries"][6]["all_seed_endpoints_technically_valid"] = False
    before = deepcopy((summary, panel))
    elites = select_d14_elites_v1(summary, panel)
    assert (summary, panel) == before
    ids = [row["candidate_id"] for row in elites["parent_manifests"]]
    assert len(ids) == len(set(elites["coverage"]["elite_native_group_ids"])) == 8
    assert panel["manifests"][3]["candidate_id"] not in ids
    assert panel["manifests"][6]["candidate_id"] not in ids
    assert not ({panel["manifests"][4]["candidate_id"], panel["manifests"][5]["candidate_id"]} <= set(ids))
    assert elites["coverage"]["positive_mean_delta_required_for_search_parent"] is False
    summary["heldout_receipt"] = "must not be read"
    assert select_d14_elites_v1(summary, panel) == elites
    finalists = diverse_finalists_v1(summary, panel)
    assert finalists["manifests"][:3] == panel["manifests"][:3]
    assert finalists["manifests"][3:] == elites["parent_manifests"]
    assert finalists["coverage"]["heldout_rows_consumed"] == 0


def test_insufficient_native_diversity_is_reported_before_next_generation():
    panel = _panel()
    summary = _summary(panel)
    summary["runtime_equivalence_groups"]["groups"] = [{"group_id": "same-as-cat",
        "member_candidate_ids": [row["candidate_id"] for row in panel["manifests"]]}]
    with pytest.raises(ValueError, match="only 0.*needs 8"):
        select_d14_elites_v1(summary, panel)


def test_invalid_actual_inputs_do_not_silently_change_exact_sources_or_parents():
    baselines, pool, nominee, _old = _inputs()
    bad = deepcopy(nominee)
    bad["candidate_id"] = "wrong-parent-id"
    with pytest.raises(ValueError, match="identity"):
        build_d14_block_panel_v1(1, [bad], pool, baselines)
    baselines["manifests"][0]["behavior_key"] = "wrong-Cat"
    with pytest.raises(ValueError, match="corrected frozen baseline"):
        build_d14_block_panel_v1(1, [nominee], pool, baselines)


def test_derived_authority_reuses_native_case_and_complete_cat_nomination_floor(monkeypatch):
    from o2o_dps import offline_route_campaign_profile_v1 as profiles
    from o2o_dps.offline_route_campaign_profile_v1 import D13_PROFILE

    profile = replace(D13_PROFILE, profile_id="d14-search-test", campaign_id="d14-search-test",
        selection=replace(D13_PROFILE.selection, first_seed=2026116001, seed_count=64, lane_count=131))
    monkeypatch.setattr(profiles, "CAMPAIGN_PROFILES_V1", (*profiles.CAMPAIGN_PROFILES_V1, profile))
    panel = _panel()
    base = _base_authority()
    before = deepcopy(base)
    authority = derive_d14_campaign_authority_v1(base, panel, profile=profile)
    assert base == before
    assert authority["native_route_case"] == base["native_route_case"]
    assert authority["selection_contract"]["retention_candidate_id"] == FULL_SOURCE_IDS[0]
    assert authority["selection_contract"]["candidate_counts"] == {"retention": 1, "searched": 130, "total": 131}
    assert authority["derivation_receipt"]["generation"] == 1
    assert authority["derivation_receipt"]["schema"].startswith("offline_route_d14_")
    assert authority["derivation_receipt"]["earlier_512_pairs_used_for_tuning"] is False
