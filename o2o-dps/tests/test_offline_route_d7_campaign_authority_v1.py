from __future__ import annotations

from copy import deepcopy

import pytest

from o2o_dps.offline_route_d6_selection_v1 import CONTRACT_SCHEMA
from o2o_dps.offline_route_d7_campaign_authority_v1 import (
    D6_AUTHORITY_SCHEMA,
    D6_CAMPAIGN_ID,
    D6_IMPLEMENTATION_REVISION,
    D6_NEGATIVE_EVIDENCE_STATUS,
    D7_AUTHORITY_RELATIVE_PATH,
    D7_CAMPAIGN_ID,
    D7_PROFILE,
    IMPLEMENTATION_REVISION,
    OfflineRouteD7CampaignAuthorityV1Error,
    derive_d7_campaign_authority_v1,
    validate_d7_campaign_authority_v1,
)
from o2o_dps.offline_wave_policy_v1 import LANE_GCD, LANE_OFF_GCD, LANE_QUEUE
from o2o_dps.offline_wave_searched_program_v1 import (
    SearchedWaveGapBehaviorV1,
    SearchedWaveProgramV1,
    SearchedWaveStepKindV1,
    SearchedWaveStepV1,
    SearchedWaveTargetKindV1,
    SearchedWaveTargetV1,
)
from o2o_dps.sim_bridge import ActionRef


PREDECESSOR_WAVE = "encounter-69:external-v2-wave:1"
SUCCESSOR_WAVE = "encounter-70:external-v2-wave:1"
HORIZON_MS = 4_800


def _action(
    ordinal: int,
    at_ms: int,
    key: str,
    action_ref: ActionRef,
    lane: str,
    *,
    self_target: bool = False,
) -> SearchedWaveStepV1:
    return SearchedWaveStepV1(
        step_id=f"retention-step-{ordinal:04d}",
        kind=SearchedWaveStepKindV1.ACTION,
        at_or_after_ms=at_ms,
        max_lateness_ms=500,
        proposal_source="OFFLINE_POLICY_ACTION_GUIDE",
        action_key=key,
        action_ref=action_ref,
        lane=lane,
        target=SearchedWaveTargetV1(
            SearchedWaveTargetKindV1.SELF
            if self_target
            else SearchedWaveTargetKindV1.INDEX,
            None if self_target else 2,
        ),
    )


def _retention_program() -> SearchedWaveProgramV1:
    return SearchedWaveProgramV1(
        program_id="d900-wave70-pi-d-retention-kots-stripped-v1",
        parent_program_id=None,
        source_refs=("chronicle.pi_d::wave-70", "stage5::full-wave-record"),
        applied_edit_ids=(),
        gap_behavior=SearchedWaveGapBehaviorV1.TAIL_FILL_UNTIL_STEP,
        steps=(
            _action(0, 100, "warrior.charge", ActionRef(spell_id=11578), LANE_GCD),
            _action(
                1,
                800,
                "warrior.bloodrage",
                ActionRef(spell_id=2687),
                LANE_OFF_GCD,
                self_target=True,
            ),
            _action(
                2,
                1_300,
                "warrior.bloodthirst",
                ActionRef(spell_id=23894),
                LANE_GCD,
            ),
            _action(
                3,
                2_200,
                "warrior.heroic_strike",
                ActionRef(spell_id=25286, tag=1),
                LANE_QUEUE,
            ),
            _action(
                4,
                3_100,
                "warrior.whirlwind",
                ActionRef(spell_id=1680),
                LANE_GCD,
            ),
            _action(
                5,
                4_000,
                "warrior.execute",
                ActionRef(spell_id=20662),
                LANE_GCD,
            ),
        ),
        tail_gcd_priority=(
            "warrior.execute",
            "warrior.whirlwind",
            "warrior.bloodthirst",
        ),
        tail_queue_priority=("warrior.heroic_strike", "warrior.cleave"),
        tail_off_gcd_once=("warrior.bloodrage",),
    )


def _base_authority() -> dict[str, object]:
    retention = _retention_program()
    retention_manifest = {
        "candidate_id": retention.program_id,
        "behavior_key": retention.behavior_key(),
        "role": "RETENTION",
        "program": retention.to_dict(),
    }
    route = {
        "predecessor_wave_id": PREDECESSOR_WAVE,
        "successor_wave_id": SUCCESSOR_WAVE,
        "gate_gap_ms": 10_375,
        "successor_horizon_ms": HORIZON_MS,
    }
    return {
        "schema": D6_AUTHORITY_SCHEMA,
        "implementation_revision": D6_IMPLEMENTATION_REVISION,
        "selection_contract": {
            "schema": CONTRACT_SCHEMA,
            "campaign_id": D6_CAMPAIGN_ID,
            "route": route,
            "route_cooldown_schedule_id": "d900-d6-kots-wave69-opportunity-v1",
            "retention_candidate_id": retention.program_id,
            "candidate_manifests": [retention_manifest],
        },
        "native_route_case": {
            "schema": "synthetic-native-route-case/v1",
            "native_execution_ready": True,
            "environment_sentinel": {
                "target_health": [91_000, 73_000],
                "teammate_model": "must-be-preserved",
            },
            "route_template": {
                "route_program_id": "d900-d6-wave69-wave70-route-template-v1",
                "cells": [
                    {
                        "wave_id": PREDECESSOR_WAVE,
                        "searched_program": {"program_id": "frozen-predecessor"},
                    },
                    {
                        "wave_id": SUCCESSOR_WAVE,
                        "searched_program": retention.to_dict(),
                    },
                ],
            },
        },
        "contracts": {"legacy_d6_sentinel": True},
        "builder_receipt": {"large_stage5_data_embedded": False},
    }


def test_profile_freezes_new_names_and_disjoint_seed_cohorts() -> None:
    selection_pairs = D7_PROFILE.selection.seed_pairs(
        D7_PROFILE.partner_seed_offset
    )
    heldout_pairs = D7_PROFILE.heldout.seed_pairs(D7_PROFILE.partner_seed_offset)
    assert D7_CAMPAIGN_ID == "d900-d7-balanced-two-wave-successor-search-v1"
    assert IMPLEMENTATION_REVISION == "d900-d7-one-seed-route-shard-v1"
    assert D7_AUTHORITY_RELATIVE_PATH.endswith(
        "d900-d7-balanced-two-wave-campaign-authority-v1.json"
    )
    assert [pair[0] for pair in selection_pairs] == list(
        range(2_026_102_201, 2_026_102_213)
    )
    assert [pair[0] for pair in heldout_pairs] == list(
        range(2_026_102_249, 2_026_102_297)
    )
    assert all(
        teammate == simulator + 100_000
        for simulator, teammate in (
            *selection_pairs,
            *heldout_pairs,
        )
    )
    assert not (set(selection_pairs) & set(heldout_pairs))


def test_derivation_preserves_environment_retention_and_rebuilds_balanced_panel() -> None:
    base = _base_authority()
    before = deepcopy(base)

    authority = derive_d7_campaign_authority_v1(base)

    assert base == before
    assert authority["native_route_case"] == base["native_route_case"]
    assert authority["native_route_case"] is not base["native_route_case"]
    contract = authority["selection_contract"]
    assert contract["campaign_id"] == D7_CAMPAIGN_ID
    assert contract["route"] == base["selection_contract"]["route"]
    assert contract["candidate_counts"] == {
        "retention": 1,
        "searched": 256,
        "total": 257,
    }
    assert contract["candidate_manifests"][0] == base["selection_contract"][
        "candidate_manifests"
    ][0]
    searched = contract["candidate_manifests"][1:]
    assert len(searched) == 256
    assert all("::d7-candidate-" in row["candidate_id"] for row in searched)
    coverage = authority["derivation_receipt"]["candidate_panel"][
        "coverage_receipt"
    ]
    assert coverage["gap_behavior_candidate_counts"] == {
        "WAIT_UNTIL_STEP": 128,
        "TAIL_FILL_UNTIL_STEP": 128,
    }
    assert coverage["gap_behavior_stratification_satisfied"] is True


def test_derivation_records_d6_negative_evidence_and_no_stage5_reopen() -> None:
    authority = derive_d7_campaign_authority_v1(_base_authority())
    receipt = authority["derivation_receipt"]

    assert receipt["d6_evidence_disposition"] == {
        "status": D6_NEGATIVE_EVIDENCE_STATUS,
        "searched_winner_promoted": False,
        "d6_authority_or_results_overwritten": False,
    }
    assert receipt["data_access"] == {
        "compact_d6_authority_loaded": True,
        "chronicle_stage5_or_raw_offline_data_reopened": False,
    }
    assert receipt["preserved_from_d6"] == {
        "native_route_case_without_mutation": True,
        "retention_manifest_without_mutation": True,
        "route_invariants_without_mutation": True,
        "route_cooldown_schedule_without_mutation": True,
    }
    assert authority == derive_d7_campaign_authority_v1(_base_authority())


def test_validator_rejects_mutated_environment_and_cohort() -> None:
    base = _base_authority()
    authority = derive_d7_campaign_authority_v1(base)

    mutated_environment = deepcopy(authority)
    mutated_environment["native_route_case"]["environment_sentinel"][
        "target_health"
    ][0] += 1
    with pytest.raises(
        OfflineRouteD7CampaignAuthorityV1Error,
        match="mutated the frozen D6 native environment",
    ):
        validate_d7_campaign_authority_v1(
            mutated_environment, base_authority=base
        )

    mutated_cohort = deepcopy(authority)
    mutated_cohort["selection_contract"]["paired_seed_cohorts"]["selection"][
        0
    ]["simulator_seed"] += 1
    with pytest.raises(
        OfflineRouteD7CampaignAuthorityV1Error,
        match="fails the remote coordinator contract",
    ):
        validate_d7_campaign_authority_v1(mutated_cohort, base_authority=base)
