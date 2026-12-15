from __future__ import annotations

from copy import deepcopy

import pytest

from o2o_dps.offline_route_campaign_profile_v1 import D8_PROFILE, D9_PROFILE
from o2o_dps.offline_route_d6_selection_v1 import (
    FIXED_HORIZON,
    HELDOUT,
    SELECTION,
    build_d6_two_wave_endpoint_row_v1,
    build_two_wave_selection_contract_from_manifests_v1,
    select_d6_successor_candidate_v1,
)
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
        program_id=f"d9-program-{index}",
        parent_program_id=None,
        source_refs=("test-factorial",),
        applied_edit_ids=(),
        gap_behavior=SearchedWaveGapBehaviorV1.TAIL_FILL_UNTIL_STEP,
        steps=(
            SearchedWaveStepV1(
                step_id="first-action",
                kind=SearchedWaveStepKindV1.ACTION,
                at_or_after_ms=500 + index * 100,
                max_lateness_ms=250,
                proposal_source="test-factorial",
                action_key="warrior.bloodthirst",
                action_ref=ActionRef(spell_id=23894),
                lane="gcd",
                target=SearchedWaveTargetV1(SearchedWaveTargetKindV1.CURRENT),
            ),
        ),
        tail_gcd_priority=("warrior.bloodthirst",),
        tail_queue_priority=(),
        tail_off_gcd_once=(),
    )
    return {
        "candidate_id": program.program_id,
        "role": role,
        "behavior_key": program.behavior_key(),
        "program": program.to_dict(),
    }


def _contract() -> dict:
    plans = remote.campaign_plans_v1(D9_PROFILE)
    return build_two_wave_selection_contract_from_manifests_v1(
        campaign_id=D9_PROFILE.campaign_id,
        predecessor_wave_id="wave69",
        successor_wave_id="wave70",
        route_cooldown_schedule_id="kots-wave69-frozen",
        retention_candidate=_manifest(0, "RETENTION"),
        searched_candidate_manifests=[
            _manifest(index, "SEARCHED") for index in range(1, 27)
        ],
        selection_seed_pairs=plans[SELECTION].seed_pairs,
        heldout_seed_pairs=plans[HELDOUT].seed_pairs,
        gate_gap_ms=10_375,
        successor_horizon_ms=6_109,
    )


def test_d9_profile_uses_fresh_one_seed_shards_and_retains_d8_identity():
    selection = remote.campaign_plans_v1(D9_PROFILE)[SELECTION]
    heldout = remote.campaign_plans_v1(D9_PROFILE)[HELDOUT]
    assert selection.seed_pairs[0] == (2_026_102_401, 2_026_202_401)
    assert selection.seed_pairs[-1] == (2_026_102_432, 2_026_202_432)
    assert heldout.seed_pairs[0] == (2_026_102_449, 2_026_202_449)
    assert heldout.seed_pairs[-1] == (2_026_102_496, 2_026_202_496)
    assert selection.lane_count == 27
    assert selection.lane_workers == 27
    assert len(remote.build_seed_shard_specs_v1(selection)) == 32
    assert D8_PROFILE.selection.lane_count == 17


def test_d9_contract_validates_distinct_frozen_candidates_and_tied_selection():
    contract = _contract()
    authority = remote.build_campaign_authority_v1(
        selection_contract=contract,
        native_route_case={"native_execution_ready": True},
        profile=D9_PROFILE,
    )
    assert remote.validate_campaign_authority_v1(
        authority, profile=D9_PROFILE
    ) == authority
    duplicate = deepcopy(authority)
    duplicate["selection_contract"]["candidate_manifests"][-1][
        "behavior_key"
    ] = duplicate["selection_contract"]["candidate_manifests"][0]["behavior_key"]
    with pytest.raises(ValueError, match="behaviors must be distinct"):
        remote.validate_campaign_authority_v1(duplicate, profile=D9_PROFILE)

    rows = [
        build_d6_two_wave_endpoint_row_v1(
            cohort=SELECTION,
            candidate_id=manifest["candidate_id"],
            behavior_key=manifest["behavior_key"],
            simulator_seed=pair["simulator_seed"],
            teammate_seed=pair["teammate_seed"],
            technical_valid=True,
            replay_status="FRONTIER",
            successor_cleared=False,
            successor_residual_required_health_fraction=0.2,
            successor_focal_effective_damage=100.0,
            route_terminal_status=FIXED_HORIZON,
            route_terminal_elapsed_ms=31_484,
            actual_predecessor_all_dead_ms=15_000,
            actual_gate_unlock_ms=25_375,
        )
        for manifest in contract["candidate_manifests"]
        for pair in contract["paired_seed_cohorts"][SELECTION]
    ]
    receipt = select_d6_successor_candidate_v1(contract=contract, selection_rows=rows)
    assert len(rows) == 27 * 32
    assert receipt["frozen_candidate"]["candidate_id"] == contract[
        "retention_candidate_id"
    ]
