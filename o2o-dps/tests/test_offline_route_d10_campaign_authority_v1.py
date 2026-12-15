from copy import deepcopy

import pytest

from o2o_dps.offline_route_d10_campaign_authority_v1 import (
    build_fragment_panel_v1, derive_d10_campaign_authority_v1,
)
from o2o_dps.offline_wave_feedback_fragments_v1 import fragment_wave_program_from_dict_v1
from o2o_dps.sim_bridge import ActionRef
from test_offline_route_d7_campaign_authority_v1 import _base_authority


def _groups():
    sequences = ((23894, 1680), (1680, 23894), (23894,), (1680,), (20662,), (1680, 20662, 23894))
    return tuple({
        "player_guid": f"fury-{actor}", "source_ref": f"chronicle:wave70:fury-{actor}",
        "actions": tuple({
            "accepted": True, "phase": "GO", "action_key": f"skill-{spell}",
            "lane": "gcd", "action_ref": ActionRef(spell_id=spell).to_wire(),
            "source_ref": f"chronicle:wave70:fury-{actor}:trace:{ordinal}",
            "target_guid": "enemy", "elapsed_ms": ordinal * 1500,
        } for ordinal, spell in enumerate(sequence)),
    } for actor, sequence in enumerate(sequences))


def test_round_robin_freezes_all_parent_guides_and_distinct_edit_families():
    groups = _groups()
    before = deepcopy(groups)
    panel = build_fragment_panel_v1(groups)
    assert groups == before
    assert panel == build_fragment_panel_v1(tuple(reversed(groups)))
    assert panel["candidate_count"] == 256
    manifests = panel["manifests"]
    assert len({row["behavior_key"] for row in manifests}) == 256
    assert len({row["candidate_id"] for row in manifests}) == 256
    programs = {row["candidate_id"]: fragment_wave_program_from_dict_v1(row["program"])
                for row in manifests}
    assert all(candidate_id == program.program_id for candidate_id, program in programs.items())
    coverage = panel["coverage"]
    assert coverage["confirmed_offline_actor_count"] == 6
    assert coverage["source_branch_fragment_count"] == 5
    assert coverage["offline_single_gcd_fragment_count"] == 10
    assert len(coverage["source_parent_no_edit_candidate_ids"]) == 6
    assert set(coverage["source_parent_candidate_counts"]) == set(coverage["source_parent_ids"])
    assert all(count > 1 for count in coverage["source_parent_candidate_counts"].values())
    assert set(coverage["operation_family_candidate_counts"]) == {
        "zero_edit", "source_replace", "replace", "swap", "insert", "delete", "replace_tail",
    }
    for group in groups:
        candidate_id = coverage["source_parent_no_edit_candidate_ids"][f"d10-source-parent-{group['player_guid']}"]
        program = programs[candidate_id]
        assert [fragment.gcd_rules[0].action_ref.spell_id for fragment in program.fragments] == [
            row["action_ref"]["spell_id"] for row in group["actions"]
        ]


def test_identical_donor_parents_share_no_edit_lane_without_losing_actor_alias():
    groups = list(_groups())
    groups[-1] = {**groups[-1], "actions": deepcopy(groups[0]["actions"])}
    panel = build_fragment_panel_v1(groups)
    aliases = panel["coverage"]["source_parent_no_edit_candidate_ids"]
    assert len(aliases) == 6
    assert aliases["d10-source-parent-fury-0"] == aliases["d10-source-parent-fury-5"]
    assert panel["coverage"]["operation_family_candidate_counts"]["zero_edit"] == 5


def test_unconfirmed_start_is_not_offline_success_guide():
    groups = deepcopy(_groups())
    groups[0]["actions"][0]["phase"] = "START"
    with pytest.raises(ValueError, match="confirmed GO"):
        build_fragment_panel_v1(groups)


def test_owned_resource_is_stripped_before_fragment_and_kept_in_receipt():
    groups = deepcopy(_groups())
    row = {**groups[0]["actions"][0], "lane": "off_gcd",
           "action_ref": ActionRef(item_id=23570).to_wire(), "source_ref": "chronicle:kots:GO"}
    groups[0]["actions"] = (row, *groups[0]["actions"])
    panel = build_fragment_panel_v1(groups, route_owned_action_refs=(ActionRef(item_id=23570),))
    assert panel["coverage"]["route_owned_source_go_actions_removed"] == [{
        "player_guid": "fury-0", "source_ref": "chronicle:kots:GO",
        "action_ref": ActionRef(item_id=23570).to_wire(),
    }]
    assert all(ActionRef(item_id=23570) not in fragment_wave_program_from_dict_v1(row["program"]).action_refs()
               for row in panel["manifests"])


def test_derivation_preserves_exact_old_retention_native_case_and_route():
    from o2o_dps.offline_route_campaign_profile_v1 import D10_PROFILE
    base = _base_authority()
    before = deepcopy(base)
    authority = derive_d10_campaign_authority_v1(base, _groups())
    assert base == before
    assert authority["native_route_case"] == base["native_route_case"]
    contract = authority["selection_contract"]
    assert contract["candidate_counts"] == {"retention": 1, "searched": 256, "total": 257}
    assert contract["candidate_manifests"][0] == base["selection_contract"]["candidate_manifests"][0]
    assert contract["route"] == base["selection_contract"]["route"]
    assert contract["campaign_id"] == D10_PROFILE.campaign_id
    assert len(contract["paired_seed_cohorts"]["selection"]) == 32
    assert len(contract["paired_seed_cohorts"]["heldout"]) == 48
    assert {row["simulator_seed"] for row in contract["paired_seed_cohorts"]["selection"]}.isdisjoint(
        row["simulator_seed"] for row in contract["paired_seed_cohorts"]["heldout"])
