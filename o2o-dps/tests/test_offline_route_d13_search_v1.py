from __future__ import annotations

from copy import deepcopy
from dataclasses import replace

import pytest

from o2o_dps.offline_route_campaign_profile_v1 import (
    D12_BASELINE_PROFILE, D12_GENERATION_PROFILES, D12_ITEM_BASELINE_PROFILE,
    D12_RERANK_PROFILE, D13_BASELINE_PROFILE, D13_PROFILE, D13_RERANK_PROFILE,
    profile_for_authority_v1, profile_for_campaign_id_v1,
)
from o2o_dps.offline_route_d13_search_v1 import (
    FULL_SOURCE_IDS, baseline_manifests_v1, build_d13_source_block_panel_v1,
    derive_d13_campaign_authority_v1, diverse_finalists_v1,
)
from o2o_dps.offline_route_mean_selection_v1 import MEAN_SELECTION_PROTOCOL_V1
from o2o_dps.offline_route_program_v1 import route_wave_program_from_dict_v1
from o2o_dps.offline_wave_d2_panel_v1 import CAT, CONTRA_NEW, CONTRA_DEPLOYED
from o2o_dps.offline_wave_feedback_fragment_library_v1 import build_fury_source_fragment_library_v1
from o2o_dps.offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, GuardedActionV1, fragment_wave_program_from_dict_v1,
)
from o2o_dps.offline_wave_source_fragment_program_v1 import SourceFragmentWaveProgramV1
from o2o_dps.sim_bridge import ActionRef
from scripts import development_offline_route_d6_remote_v1 as remote
from test_offline_route_baseline_program_v1 import _cat_inventory_fixture, _fixture
from test_offline_route_d7_campaign_authority_v1 import _base_authority, _retention_program
from test_offline_route_d12_search_v1 import _manifest, _parents


CREST = ActionRef(item_id=23041)


def _inputs():
    baselines = []
    for baseline, candidate_id in zip((CAT, CONTRA_NEW, CONTRA_DEPLOYED), FULL_SOURCE_IDS):
        source = (_cat_inventory_fixture()[0] if baseline == CAT else _fixture(baseline)[0])
        baselines.append(_manifest(replace(source, program_id=candidate_id)))
    parents = _parents()
    nominee = fragment_wave_program_from_dict_v1(parents[0]["program"])
    mixed = replace(nominee.fragments[0], off_gcd_once=(GuardedActionV1(CREST),))
    nominee = replace(nominee, program_id="d12-frozen-nominee", fragments=(mixed, *nominee.fragments[1:]))
    fragments = (*build_fury_source_fragment_library_v1(), mixed,
        FeedbackFragmentV1("offline-item-only", off_gcd_once=(GuardedActionV1(CREST),)))
    pool = {"fragments": [fragment.to_dict() for fragment in fragments],
        "parent_manifests": parents,
        "coverage": {"matched_wave_count": 2, "observed_actor_count": 2}}
    return {"manifests": baselines}, pool, _manifest(nominee), _manifest(_retention_program())


@pytest.fixture
def panel_inputs():
    return _inputs()


def test_panel_keeps_three_full_sources_two_references_and_128_actual_replacements(panel_inputs):
    before = deepcopy(panel_inputs)
    panel = build_d13_source_block_panel_v1(*panel_inputs)
    assert panel_inputs == before
    assert panel == build_d13_source_block_panel_v1(*panel_inputs)
    rows = panel["manifests"]
    assert len(rows) == len({row["behavior_key"] for row in rows}) == 133
    assert tuple(row["candidate_id"] for row in rows[:3]) == FULL_SOURCE_IDS
    assert [row["role"] for row in rows[:3]] == ["RETENTION", "SEARCHED", "SEARCHED"]
    assert rows[0]["behavior_key"] == panel_inputs[0]["manifests"][0]["behavior_key"]
    assert rows[3]["program"] == panel_inputs[2]["program"]
    assert rows[4]["program"] == panel_inputs[3]["program"]
    assert all(row["role"] == "SEARCHED" for row in rows[1:])
    assert panel["coverage"]["primary_floor"] == FULL_SOURCE_IDS[0]
    assert panel["coverage"]["zero_edit_complete_sources_always_retained"] is True
    for row in rows[5:]:
        program = route_wave_program_from_dict_v1(row["program"])
        assert isinstance(program, SourceFragmentWaveProgramV1)
        assert program.program_id == row["candidate_id"]
        assert program.behavior_key() == row["behavior_key"]
        assert program.fragments
        assert program.source_program.to_dict() == next(
            source["program"] for source in rows[:3]
            if source["candidate_id"] == program.source_program.program_id)
        assert all(not fragment.off_gcd_once for fragment in program.fragments)
        assert all(rule.action_ref != CREST for fragment in program.fragments
            for rule in (*fragment.gcd_rules, *fragment.queue_rules))
    assert any(CREST in route_wave_program_from_dict_v1(row["program"]).action_refs()
               for row in rows[5:])  # Source Cat still owns its actual equipped item.


def test_neighborhood_uses_multiple_sources_guides_and_structural_families(panel_inputs):
    panel = build_d13_source_block_panel_v1(*panel_inputs)
    coverage = panel["coverage"]
    assert {"confirmed_single_block", "exact_guide_blocks", "replace_one", "replace_two",
        "swap", "insert", "delete", "repeat", "local_feedback", "state_guard",
        "queue_resource", "joint_feedback"} <= set(coverage["operation_family_candidate_counts"])
    assert "replace_tail" not in coverage["operation_family_candidate_counts"]
    origins = coverage["candidate_origins"]
    assert len(origins) == 128
    assert {row["full_source"] for row in origins.values()} == {CAT, CONTRA_NEW, CONTRA_DEPLOYED}
    assert {"p-first", "p-second", "d12-frozen-nominee"} <= {
        row["guide_parent"] for row in origins.values()}
    assert len({row["guide_parent"] for row in origins.values()}) > 3
    assert coverage["library_skill_fragment_count"] == len(panel_inputs[1]["fragments"]) - 1
    assert coverage["source_pool_coverage"] == panel_inputs[1]["coverage"]
    # Generation is driven by guides and edits, not just one copied source loop.
    block_orders = {tuple(tuple(rule.action_ref.spell_id for rule in fragment.gcd_rules)
        for fragment in route_wave_program_from_dict_v1(row["program"]).fragments)
        for row in panel["manifests"][5:]}
    assert len(block_orders) >= 8


def _ranked_summary(panel):
    summaries, groups = [], []
    for index, row in enumerate(panel["manifests"]):
        group_id = f"native-{index}"
        if index in (3, 4, 5):
            group_id = "native-0"  # High-scoring wire variants of the full Cat behavior.
        elif index == 7:
            group_id = "native-6"
        summaries.append({"candidate_id": row["candidate_id"],
            "mean_successor_focal_effective_damage": 10000 - index,
            "all_seed_endpoints_technically_valid": index != 8})
        prior = next((group for group in groups if group["group_id"] == group_id), None)
        if prior is None:
            groups.append({"group_id": group_id, "member_candidate_ids": [row["candidate_id"]]})
        else:
            prior["member_candidate_ids"].append(row["candidate_id"])
    return {"selection_receipt": {"candidate_summaries": summaries},
        "runtime_equivalence_groups": {"groups": groups}}


def test_rerank_always_includes_full_sources_and_eight_distinct_native_groups(panel_inputs):
    panel = build_d13_source_block_panel_v1(*panel_inputs)
    summary = _ranked_summary(panel)
    before = deepcopy((summary, panel))
    result = diverse_finalists_v1(summary, panel)
    assert (summary, panel) == before
    assert result["manifests"][:3] == panel["manifests"][:3]
    selected = result["manifests"][3:]
    assert len(selected) == 8
    ids = {row["candidate_id"] for row in selected}
    assert panel["manifests"][6]["candidate_id"] in ids
    assert all(panel["manifests"][index]["candidate_id"] not in ids for index in (3, 4, 5, 7, 8))
    by_id = {candidate_id: group["group_id"]
        for group in summary["runtime_equivalence_groups"]["groups"]
        for candidate_id in group["member_candidate_ids"]}
    assert len({by_id[row["candidate_id"]] for row in selected}) == 8
    assert {by_id[row["candidate_id"]] for row in selected}.isdisjoint(by_id[row] for row in FULL_SOURCE_IDS)
    assert result["coverage"]["heldout_rows_consumed"] == 0
    summary["heldout_receipt"] = {"candidate_summaries": "must not be read"}
    assert diverse_finalists_v1(summary, panel) == result


def test_fewer_than_eight_new_native_groups_stops_before_rerank(panel_inputs):
    panel = build_d13_source_block_panel_v1(*panel_inputs)
    summary = _ranked_summary(panel)
    summary["runtime_equivalence_groups"]["groups"] = [{"group_id": "same-as-Cat",
        "member_candidate_ids": [row["candidate_id"] for row in panel["manifests"]]}]
    with pytest.raises(ValueError, match="fewer than eight"):
        diverse_finalists_v1(summary, panel)


def test_derived_authority_keeps_native_case_and_uses_full_cat_floor_and_fresh_mean_protocol(panel_inputs):
    base = _base_authority()
    before = deepcopy(base)
    panel = build_d13_source_block_panel_v1(*panel_inputs)
    authority = derive_d13_campaign_authority_v1(base, panel, profile=D13_PROFILE)
    assert base == before
    assert authority["native_route_case"] == base["native_route_case"]
    contract = authority["selection_contract"]
    assert contract["route"] == base["selection_contract"]["route"]
    assert contract["route_cooldown_schedule_id"] == base["selection_contract"]["route_cooldown_schedule_id"]
    assert contract["retention_candidate_id"] == FULL_SOURCE_IDS[0]
    assert contract["candidate_counts"] == {"retention": 1, "searched": 132, "total": 133}
    assert contract["candidate_manifests"] == panel["manifests"]
    assert authority["mean_evaluation_protocol"] == MEAN_SELECTION_PROTOCOL_V1
    assert profile_for_authority_v1(authority) == D13_PROFILE
    assert authority["derivation_receipt"]["earlier_512_pairs_used_for_tuning"] is False
    with pytest.raises(ValueError, match="lane count"):
        derive_d13_campaign_authority_v1(base, panel, profile=D13_RERANK_PROFILE)


def test_d13_cohorts_profiles_and_node_budget_are_fresh_and_old_d12_is_unchanged():
    for profile in (D13_PROFILE, D13_RERANK_PROFILE, D13_BASELINE_PROFILE):
        assert profile_for_campaign_id_v1(profile.campaign_id) == profile
        for plan in remote.campaign_plans_v1(profile).values():
            concurrency = remote._concurrent_seed_limit_v1(plan)
            assert concurrency * min(plan.lane_count, plan.lane_workers) <= 64
    assert (D13_PROFILE.selection.seed_count, D13_PROFILE.selection.lane_count) == (32, 133)
    assert (D13_RERANK_PROFILE.selection.seed_count, D13_RERANK_PROFILE.selection.lane_count) == (128, 11)
    assert (D13_RERANK_PROFILE.heldout.seed_count, D13_RERANK_PROFILE.heldout.lane_count) == (512, 2)
    cohorts = (D13_PROFILE.selection, D13_RERANK_PROFILE.selection, D13_RERANK_PROFILE.heldout)
    for left in range(3):
        for right in range(left + 1, 3):
            assert set(cohorts[left].seed_pairs(100000)).isdisjoint(cohorts[right].seed_pairs(100000))
    old_profiles = (*D12_GENERATION_PROFILES, D12_RERANK_PROFILE,
                    D12_BASELINE_PROFILE, D12_ITEM_BASELINE_PROFILE)
    old_pairs = {pair for profile in old_profiles for cohort in (profile.selection, profile.heldout)
                 for pair in cohort.seed_pairs(100000)}
    assert all(set(cohort.seed_pairs(100000)).isdisjoint(old_pairs) for cohort in cohorts)
    assert D13_BASELINE_PROFILE.selection.seed_pairs(100000) == D13_RERANK_PROFILE.heldout.seed_pairs(100000)
    assert all((profile.selection.first_seed, profile.selection.seed_count, profile.selection.lane_count)
        == (2026103001, 32, 129) for profile in D12_GENERATION_PROFILES)
    assert (D12_RERANK_PROFILE.selection.first_seed, D12_RERANK_PROFILE.selection.seed_count,
        D12_RERANK_PROFILE.selection.lane_count) == (2026103101, 128, 9)
    assert D12_RERANK_PROFILE.heldout.first_seed == 2026110001
    assert D12_ITEM_BASELINE_PROFILE.selection.first_seed == 2026110001


def test_corrected_full_source_identity_is_not_silently_replaced(panel_inputs):
    baselines = deepcopy(panel_inputs[0])
    baselines["manifests"][0]["behavior_key"] = "wrong-frozen-Cat"
    with pytest.raises(ValueError, match="corrected frozen baseline"):
        baseline_manifests_v1(baselines)


def test_legacy_reference_without_behavior_key_preserves_exact_program_and_computes_identity(panel_inputs):
    inputs = deepcopy(panel_inputs)
    for reference in inputs[2:]:
        del reference["behavior_key"]
    before = deepcopy(inputs)
    panel = build_d13_source_block_panel_v1(*inputs)
    assert inputs == before
    for actual, original in zip(panel["manifests"][3:5], before[2:]):
        assert actual["program"] == original["program"]
        assert actual["behavior_key"] == route_wave_program_from_dict_v1(original["program"]).behavior_key()
