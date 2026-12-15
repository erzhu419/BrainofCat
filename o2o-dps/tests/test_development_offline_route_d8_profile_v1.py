from __future__ import annotations

from copy import deepcopy

import pytest

from o2o_dps.offline_route_campaign_profile_v1 import D8_PROFILE
from o2o_dps.offline_route_d6_selection_v1 import (
    FIXED_HORIZON,
    HELDOUT,
    SELECTION,
    OfflineRouteD6SelectionV1Error,
    build_d6_two_wave_endpoint_row_v1,
    build_two_wave_selection_contract_from_manifests_v1,
    select_d6_successor_candidate_v1,
)
from o2o_dps.offline_wave_policy_v1 import LANE_GCD
from o2o_dps.offline_wave_searched_program_v1 import (
    SearchedWaveGapBehaviorV1,
    SearchedWaveProgramV1,
    SearchedWaveStepKindV1,
    SearchedWaveStepV1,
    SearchedWaveTargetKindV1,
    SearchedWaveTargetV1,
)
from o2o_dps.sim_bridge import ActionRef
import scripts.development_offline_route_d6_remote_v1 as remote


def _manifest(index: int, role: str) -> dict:
    program = SearchedWaveProgramV1(
        program_id=f"program-{index}",
        parent_program_id=None,
        source_refs=("test-donor",),
        applied_edit_ids=(),
        gap_behavior=SearchedWaveGapBehaviorV1.WAIT_UNTIL_STEP,
        steps=(
            SearchedWaveStepV1(
                step_id="first-action",
                kind=SearchedWaveStepKindV1.ACTION,
                at_or_after_ms=500 + index * 100,
                max_lateness_ms=250,
                proposal_source="test-donor",
                action_key="warrior.bloodthirst",
                action_ref=ActionRef(spell_id=23894),
                lane=LANE_GCD,
                target=SearchedWaveTargetV1(SearchedWaveTargetKindV1.CURRENT),
            ),
        ),
        tail_gcd_priority=("warrior.bloodthirst",),
        tail_queue_priority=(),
        tail_off_gcd_once=(),
    )
    return {
        "candidate_id": f"d8-{role.lower()}-{index:02d}",
        "role": role,
        "behavior_key": program.behavior_key(),
        "program": program.to_dict(),
    }


def _contract() -> dict:
    plans = remote.campaign_plans_v1(D8_PROFILE)
    return build_two_wave_selection_contract_from_manifests_v1(
        campaign_id=D8_PROFILE.campaign_id,
        predecessor_wave_id="wave69",
        successor_wave_id="wave70",
        route_cooldown_schedule_id="kots-wave69-frozen",
        retention_candidate=_manifest(0, "RETENTION"),
        searched_candidate_manifests=[
            _manifest(index, "SEARCHED") for index in range(1, 17)
        ],
        selection_seed_pairs=plans[SELECTION].seed_pairs,
        heldout_seed_pairs=plans[HELDOUT].seed_pairs,
        gate_gap_ms=10_375,
        successor_horizon_ms=6_109,
    )


def test_d8_profile_freezes_17_lanes_and_32_plus_48_new_seed_pairs():
    plans = remote.campaign_plans_v1(D8_PROFILE)
    receipt = remote.plan_receipt_v1((SELECTION, HELDOUT), profile=D8_PROFILE)

    assert D8_PROFILE.profile_id == "d900-d8-offline-donor-v1"
    assert plans[SELECTION].seed_pairs[0] == (2_026_102_301, 2_026_202_301)
    assert plans[SELECTION].seed_pairs[-1] == (2_026_102_332, 2_026_202_332)
    assert plans[HELDOUT].seed_pairs[0] == (2_026_102_349, 2_026_202_349)
    assert plans[HELDOUT].seed_pairs[-1] == (2_026_102_396, 2_026_202_396)
    assert receipt["candidate_counts"] == {
        "searched": 16,
        "retention": 1,
        "selection_total": 17,
        "heldout_total": 2,
    }
    assert sorted(receipt["phase_plans"][SELECTION]["jobs_by_node"].values()) == [
        5, 5, 5, 5, 6, 6
    ]
    assert receipt["phase_plans"][SELECTION][
        "maximum_concurrent_seed_processes_per_node"
    ] == 1
    assert receipt["phase_plans"][SELECTION][
        "maximum_concurrent_candidate_processes_per_node"
    ] == 16

    specs = remote.build_seed_shard_specs_v1(plans[SELECTION])
    node001 = [spec for spec in specs if spec.node == "node001"]
    assert len(node001) == 6
    command = remote.build_node_batch_command_v1(
        plans[SELECTION],
        node001,
        authority_sha256="a" * 64,
        selection_receipt_sha256=None,
    )
    assert command.count("--expected-lane-count 17") == 6
    assert command.count("--lane-workers 16") == 6


def test_d8_direct_manifest_contract_and_authority_accept_exact_panel():
    contract = _contract()
    assert contract["candidate_counts"] == {
        "retention": 1,
        "searched": 16,
        "total": 17,
    }
    authority = remote.build_campaign_authority_v1(
        selection_contract=contract,
        native_route_case={"native_execution_ready": True},
        profile=D8_PROFILE,
    )
    assert remote.validate_campaign_authority_v1(
        authority, profile=D8_PROFILE
    ) == authority

    short = deepcopy(authority)
    short["selection_contract"]["candidate_manifests"].pop()
    short["selection_contract"]["candidate_counts"] = {
        "retention": 1,
        "searched": 15,
        "total": 16,
    }
    with pytest.raises(ValueError, match="candidate counts"):
        remote.validate_campaign_authority_v1(short, profile=D8_PROFILE)

    duplicate = deepcopy(authority)
    duplicate["selection_contract"]["candidate_manifests"][-1]["behavior_key"] = (
        duplicate["selection_contract"]["candidate_manifests"][0]["behavior_key"]
    )
    with pytest.raises(ValueError, match="behaviors must be distinct"):
        remote.validate_campaign_authority_v1(duplicate, profile=D8_PROFILE)


def test_d8_17_lane_selection_adjudicates_exact_32_pair_coverage():
    contract = _contract()
    rows = [
        build_d6_two_wave_endpoint_row_v1(
            cohort=SELECTION,
            candidate_id=manifest["candidate_id"],
            behavior_key=manifest["behavior_key"],
            simulator_seed=pair["simulator_seed"],
            teammate_seed=pair["teammate_seed"],
            technical_valid=True,
            replay_status="COMPLETE",
            successor_cleared=False,
            successor_residual_required_health_fraction=0.2,
            successor_focal_effective_damage=100.0,
            route_terminal_status=FIXED_HORIZON,
            route_terminal_elapsed_ms=15_000 + 10_375 + 6_109,
            actual_predecessor_all_dead_ms=15_000,
            actual_gate_unlock_ms=15_000 + 10_375,
        )
        for manifest in contract["candidate_manifests"]
        for pair in contract["paired_seed_cohorts"][SELECTION]
    ]
    receipt = select_d6_successor_candidate_v1(
        contract=contract, selection_rows=rows
    )
    assert len(rows) == 17 * 32
    assert len(receipt["candidate_summaries"]) == 17
    assert receipt["frozen_candidate"]["candidate_id"] == contract[
        "retention_candidate_id"
    ]


def test_d8_direct_manifests_reject_retention_duplicate_behavior():
    plans = remote.campaign_plans_v1(D8_PROFILE)
    duplicate = _manifest(0, "SEARCHED")
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="distinct behaviors"):
        build_two_wave_selection_contract_from_manifests_v1(
            campaign_id=D8_PROFILE.campaign_id,
            predecessor_wave_id="wave69",
            successor_wave_id="wave70",
            route_cooldown_schedule_id="kots-wave69-frozen",
            retention_candidate=_manifest(0, "RETENTION"),
            searched_candidate_manifests=[
                duplicate,
                *(_manifest(index, "SEARCHED") for index in range(1, 16)),
            ],
            selection_seed_pairs=plans[SELECTION].seed_pairs,
            heldout_seed_pairs=plans[HELDOUT].seed_pairs,
            gate_gap_ms=10_375,
            successor_horizon_ms=6_109,
        )
