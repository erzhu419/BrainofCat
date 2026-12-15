from copy import deepcopy
from dataclasses import replace

import pytest

from o2o_dps.causal_guard_v1 import ObservableCausalGuardV1
from o2o_dps.offline_route_d12_search_v1 import (
    build_d12_fragment_panel_v1, choose_d12_elites_v1, derive_d12_campaign_authority_v1,
)
from o2o_dps.offline_wave_feedback_fragment_library_v1 import build_fury_source_fragment_library_v1
from o2o_dps.offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, FragmentWaveProgramV1, GuardedActionV1,
    fragment_wave_program_from_dict_v1,
)
from o2o_dps.sim_bridge import ActionRef
from test_offline_route_d7_campaign_authority_v1 import _base_authority


def _manifest(program):
    return {"candidate_id": program.program_id, "role": "SEARCHED",
            "behavior_key": program.behavior_key(), "program": program.to_dict()}


def _parents():
    normal, execute, contra = build_fury_source_fragment_library_v1()[:3]
    slam = FeedbackFragmentV1("offline-slam", gcd_rules=(GuardedActionV1(ActionRef(spell_id=45961),
        ObservableCausalGuardV1(target_index=0, target_attackable_is=True)),), source_refs=("chronicle:raid:donor",))
    return [_manifest(FragmentWaveProgramV1("p-first", (slam, execute, normal), contra,
        source_refs=("chronicle:raid:donor",))),
        _manifest(FragmentWaveProgramV1("p-second", (execute, normal), normal,
            source_refs=("cat.source-branch",)))]


def _programs(panel):
    return {row["candidate_id"]: fragment_wave_program_from_dict_v1(row["program"])
            for row in panel["manifests"]}


def _summary(manifests):
    rows = []
    for index, manifest in enumerate(manifests):
        rows.append({"candidate_id": manifest["candidate_id"],
                     "mean_successor_focal_effective_damage": 4000 - index,
                     "all_seed_endpoints_technically_valid": True,
                     "comparison_vs_retention": {"feasible_vs_retention": True,
                         "paired_support_gate_passed": False, "objective_gate_passed": False,
                         "eligible_for_heldout_nomination": False}})
    return {"selection_receipt": {"candidate_summaries": rows,
                                  "nomination_decision": "RETENTION_FROZEN"}}


def test_exact_parents_preserved_and_inputs_unchanged():
    parents, library = _parents(), build_fury_source_fragment_library_v1()
    before = deepcopy((parents, library))
    panel = build_d12_fragment_panel_v1(1, parents, library)
    assert (parents, library) == before
    assert panel == build_d12_fragment_panel_v1(1, parents, library)
    assert panel["candidate_count"] == 128
    assert len({row["behavior_key"] for row in panel["manifests"]}) == 128
    programs = _programs(panel)
    for parent in parents:
        exact_id = panel["coverage"]["parent_no_edit_candidate_ids"][parent["candidate_id"]]
        assert programs[exact_id].behavior_key() == parent["behavior_key"]
        assert programs[exact_id].parent_program_id == parent["candidate_id"]
        assert programs[exact_id].source_refs == tuple(parent["program"]["source_refs"])


def test_all_positions_and_structural_joint_state_families_participate():
    parents = _parents()
    panel = build_d12_fragment_panel_v1(1, parents, build_fury_source_fragment_library_v1())
    coverage = panel["coverage"]
    assert {"replace_one", "replace_two", "swap", "insert", "delete", "repeat", "replace_tail",
            "local_feedback", "state_guard", "queue_resource", "joint_feedback"} <= set(coverage["operation_family_candidate_counts"])
    for parent in parents:
        assert {f"{parent['candidate_id']}:{index}" for index in range(len(parent["program"]["fragments"]))} <= set(
            coverage["position_edit_candidate_counts"])
    operations = coverage["candidate_operations"]
    assert any(len(row["edited_positions"]) == 2 for row in operations if row["operation_family"] == "replace_two")
    assert any(len(row["edited_positions"]) == 2 for row in operations if row["operation_family"] == "joint_feedback")
    programs = _programs(panel)
    assert any(fragment.entry_guard or fragment.exit_guard
               for program in programs.values() for fragment in program.fragments)
    for row in operations:
        assert programs[row["candidate_id"]].parent_program_id == row["parent_program_id"]
        if row["operation_family"] == "joint_feedback":
            parent = fragment_wave_program_from_dict_v1(next(
                p["program"] for p in parents if p["candidate_id"] == row["parent_program_id"]))
            assert all(programs[row["candidate_id"]].fragments[position].behavior_dict()
                       != parent.fragments[position].behavior_dict() for position in row["edited_positions"])


def test_next_generation_uses_previous_elites_as_complete_exact_parents():
    first = build_d12_fragment_panel_v1(1, _parents(), build_fury_source_fragment_library_v1())
    elites = choose_d12_elites_v1(_summary(first["manifests"]), first["manifests"])
    assert len(elites["parent_manifests"]) == 8
    second = build_d12_fragment_panel_v1(2, elites["parent_manifests"], build_fury_source_fragment_library_v1())
    programs = _programs(second)
    assert len(second["coverage"]["parent_no_edit_candidate_ids"]) == 8
    assert set(second["coverage"]["parent_candidate_counts"]) == {
        parent["candidate_id"] for parent in elites["parent_manifests"]}
    for parent in elites["parent_manifests"]:
        candidate_id = second["coverage"]["parent_no_edit_candidate_ids"][parent["candidate_id"]]
        assert programs[candidate_id].behavior_key() == parent["behavior_key"]
        assert programs[candidate_id].parent_program_id == parent["candidate_id"]


def test_parent_choice_does_not_require_positive_mean_or_sign_support():
    panel = build_d12_fragment_panel_v1(1, _parents(), build_fury_source_fragment_library_v1())
    summary = _summary(panel["manifests"])
    before = deepcopy(summary)
    elites = choose_d12_elites_v1(summary, panel["manifests"])
    assert summary == before
    assert elites["parent_manifests"][0] == panel["manifests"][0]
    assert elites["coverage"]["sign_gate_required"] is False
    assert elites["coverage"]["positive_mean_delta_required"] is False
    summary["heldout_receipt"] = {"promotion_decision": "PROMOTED", "candidate_summaries": "invalid"}
    assert choose_d12_elites_v1(summary, panel["manifests"]) == elites
    invalid_id, unsafe_id = (panel["manifests"][index]["candidate_id"] for index in (0, 1))
    summary["selection_receipt"]["candidate_summaries"][0]["all_seed_endpoints_technically_valid"] = False
    summary["selection_receipt"]["candidate_summaries"][1]["comparison_vs_retention"]["feasible_vs_retention"] = False
    filtered = choose_d12_elites_v1(summary, panel["manifests"])
    assert {invalid_id, unsafe_id}.isdisjoint(row["candidate_id"] for row in filtered["parent_manifests"])


def test_elite_allocation_keeps_best_and_distinct_orders_not_threshold_only():
    parents = _parents()
    program = fragment_wave_program_from_dict_v1(parents[0]["program"])
    manifests = [_manifest(replace(program, program_id=f"threshold-{index}",
        fragments=(replace(program.fragments[0], max_elapsed_ms=500 + index * 100), *program.fragments[1:])))
        for index in range(8)]
    manifests.extend(parents)
    elites = choose_d12_elites_v1(_summary(manifests), manifests, max_elites=4)
    ids = [row["candidate_id"] for row in elites["parent_manifests"]]
    assert ids[:2] == ["threshold-0", "threshold-1"]
    assert "p-second" in ids
    assert elites["coverage"]["distinct_action_orders"] >= 2


def test_authority_preserves_retention_native_route_and_uses_caller_profile(monkeypatch):
    from o2o_dps import offline_route_campaign_profile_v1 as profiles
    from o2o_dps.offline_route_campaign_profile_v1 import D11_PROFILE, RouteCampaignCohortV1

    base = _base_authority()
    panel = build_d12_fragment_panel_v1(1, _parents(), build_fury_source_fragment_library_v1())
    profile = replace(D11_PROFILE,
        profile_id="d12-search-test", campaign_id="d12-search-test",
        selection=RouteCampaignCohortV1("selection", "d12-g1", 2026103001, 32, 129, 64),
        heldout=RouteCampaignCohortV1("heldout", "d12-final", 2026110001, 512, 2, 2))
    monkeypatch.setattr(profiles, "CAMPAIGN_PROFILES_V1", (*profiles.CAMPAIGN_PROFILES_V1, profile))
    before = deepcopy(base)
    authority = derive_d12_campaign_authority_v1(base, panel, profile=profile)
    assert base == before
    assert authority["native_route_case"] == base["native_route_case"]
    assert authority["selection_contract"]["route"] == base["selection_contract"]["route"]
    assert authority["selection_contract"]["candidate_manifests"][0] == base["selection_contract"]["candidate_manifests"][0]
    assert authority["selection_contract"]["candidate_counts"] == {"retention": 1, "searched": 128, "total": 129}
    assert len(authority["selection_contract"]["paired_seed_cohorts"]["heldout"]) == 512


def test_owned_actions_and_invalid_parent_identity_rejected():
    parents = _parents()
    with pytest.raises(ValueError, match="route-owned"):
        build_d12_fragment_panel_v1(1, parents, build_fury_source_fragment_library_v1(),
                                   route_owned_action_refs=(ActionRef(spell_id=45961),))
    parents[0]["candidate_id"] = "wrong"
    with pytest.raises(ValueError, match="matching"):
        build_d12_fragment_panel_v1(1, parents, build_fury_source_fragment_library_v1())


def test_finite_panels_rotate_donors_across_parents_families_and_generations():
    parents = _parents()
    normal = build_fury_source_fragment_library_v1()[0]
    library = tuple(replace(normal, fragment_id=f"offline-{index}", max_elapsed_ms=6000 + index * 100,
        source_refs=(f"chronicle:raid-{index}:wave-{index}:actor-{index}",)) for index in range(41))
    panels = [build_d12_fragment_panel_v1(generation, parents, library) for generation in (1, 2, 3)]
    donor_sets = [set(panel["coverage"]["donor_edit_library_fragment_ids"]) for panel in panels]
    assert len({frozenset(ids) for ids in donor_sets}) == 3
    assert len(set.union(*donor_sets)) >= 20
    for generation, panel in enumerate(panels, start=1):
        assert panel == build_d12_fragment_panel_v1(generation, parents, library)
        assert panel["coverage"]["donor_edit_library_source_wave_count"] >= 8
        programs = _programs(panel)
        for parent in parents:
            exact = programs[panel["coverage"]["parent_no_edit_candidate_ids"][parent["candidate_id"]]]
            assert exact.behavior_key() == parent["behavior_key"]
        for fragment_id in panel["coverage"]["donor_edit_library_fragment_ids"]:
            assert any(fragment.fragment_id == fragment_id for program in programs.values()
                       for fragment in (*program.fragments, program.tail))
