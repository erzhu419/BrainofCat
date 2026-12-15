from __future__ import annotations

from copy import deepcopy

import pytest

from o2o_dps.offline_route_d6_selection_v1 import (
    FIXED_HORIZON,
    HELDOUT,
    SELECTION,
    SUCCESSOR_CLEAR,
    TECHNICAL_INVALID,
    OfflineRouteD6SelectionV1Error,
    build_d6_two_wave_endpoint_row_v1,
    build_d6_two_wave_selection_contract_v1,
    evaluate_d6_frozen_candidate_heldout_v1,
    select_d6_successor_candidate_v1,
)
from o2o_dps.offline_wave_d6_candidate_panel_v1 import (
    build_d6_single_wave_candidate_panel_v1,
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


HORIZON = 6_109
GAP = 10_375
SELECTION_PAIRS = tuple((101 + index, 201 + index) for index in range(6))
HELDOUT_PAIRS = tuple((301 + index, 401 + index) for index in range(6))


def _action(ordinal: int, at_ms: int, key: str, spell_id: int, lane: str):
    return SearchedWaveStepV1(
        step_id=f"step-{ordinal}",
        kind=SearchedWaveStepKindV1.ACTION,
        at_or_after_ms=at_ms,
        max_lateness_ms=500,
        proposal_source="test-guide",
        action_key=key,
        action_ref=ActionRef(spell_id=spell_id),
        lane=lane,
        target=SearchedWaveTargetV1(SearchedWaveTargetKindV1.CURRENT),
    )


def _parent() -> SearchedWaveProgramV1:
    return SearchedWaveProgramV1(
        program_id="wave70-guide",
        parent_program_id=None,
        source_refs=("stage5-wave70",),
        applied_edit_ids=(),
        gap_behavior=SearchedWaveGapBehaviorV1.TAIL_FILL_UNTIL_STEP,
        steps=(
            _action(0, 700, "warrior.charge", 11578, LANE_GCD),
            _action(1, 2_000, "warrior.bloodrage", 2687, LANE_OFF_GCD),
            _action(2, 3_400, "warrior.bloodthirst", 23894, LANE_GCD),
            _action(3, 5_000, "warrior.heroic_strike", 25286, LANE_QUEUE),
            _action(4, 5_800, "warrior.execute", 20662, LANE_GCD),
        ),
        tail_gcd_priority=(
            "warrior.execute",
            "warrior.bloodthirst",
            "warrior.whirlwind",
        ),
        tail_queue_priority=("warrior.heroic_strike", "warrior.cleave"),
        tail_off_gcd_once=("warrior.bloodrage", "item.kiss_of_the_spider"),
    )


@pytest.fixture(scope="module")
def contract():
    parent = _parent()
    panel = build_d6_single_wave_candidate_panel_v1(parent, horizon_ms=HORIZON)
    retention = {
        "candidate_id": "d5-retention-wave70",
        "behavior_key": parent.behavior_key(),
        "program": parent.to_dict(),
    }
    return build_d6_two_wave_selection_contract_v1(
        campaign_id="d6-two-wave-test",
        predecessor_wave_id="wave69",
        successor_wave_id="wave70",
        route_cooldown_schedule_id="kots-wave69-frozen",
        retention_candidate=retention,
        candidate_panel=panel,
        selection_seed_pairs=SELECTION_PAIRS,
        heldout_seed_pairs=HELDOUT_PAIRS,
        gate_gap_ms=GAP,
        successor_horizon_ms=HORIZON,
    )


def _row(
    manifest,
    pair,
    *,
    cohort=SELECTION,
    cleared=False,
    residual=0.2,
    focal=100.0,
    valid=True,
    predecessor_dead=15_000,
):
    return build_d6_two_wave_endpoint_row_v1(
        cohort=cohort,
        candidate_id=manifest["candidate_id"],
        behavior_key=manifest["behavior_key"],
        simulator_seed=pair[0],
        teammate_seed=pair[1],
        technical_valid=valid,
        replay_status="COMPLETE" if valid else "BRIDGE_ERROR",
        successor_cleared=(cleared if valid else None),
        successor_residual_required_health_fraction=(residual if valid else None),
        successor_focal_effective_damage=(focal if valid else None),
        route_terminal_status=(
            SUCCESSOR_CLEAR if cleared else FIXED_HORIZON
        )
        if valid
        else TECHNICAL_INVALID,
        route_terminal_elapsed_ms=predecessor_dead + GAP + HORIZON,
        actual_predecessor_all_dead_ms=predecessor_dead,
        actual_gate_unlock_ms=predecessor_dead + GAP,
    )


def _selection_rows(contract, overrides=None):
    overrides = overrides or {}
    rows = []
    for ordinal, manifest in enumerate(contract["candidate_manifests"]):
        settings = {
            "cleared": False,
            "residual": 0.20,
            "focal": 100.0 + ordinal / 1000.0,
        }
        settings.update(overrides.get(manifest["candidate_id"], {}))
        for seed_index, raw_pair in enumerate(
            contract["paired_seed_cohorts"][SELECTION]
        ):
            pair = (raw_pair["simulator_seed"], raw_pair["teammate_seed"])
            rows.append(
                _row(
                    manifest,
                    pair,
                    predecessor_dead=15_000 + seed_index * 100,
                    **settings,
                )
            )
    return rows


def test_contract_freezes_one_retention_plus_256_successor_candidates(contract):
    assert contract["candidate_counts"] == {
        "retention": 1,
        "searched": 256,
        "total": 257,
    }
    assert len(contract["candidate_manifests"]) == 257
    assert contract["predecessor_program_frozen"] is True
    assert contract["route_cooldown_schedule_frozen"] is True
    assert contract["heldout_can_reselect"] is False


def test_selects_after_completion_and_residual_gates_then_focal_objective(contract):
    retention = contract["candidate_manifests"][0]
    searched_a = contract["candidate_manifests"][1]
    searched_b = contract["candidate_manifests"][2]
    searched_bad = contract["candidate_manifests"][3]
    rows = _selection_rows(
        contract,
        {
            retention["candidate_id"]: {"residual": 0.20, "focal": 100.0},
            searched_a["candidate_id"]: {"residual": 0.19, "focal": 300.0},
            searched_b["candidate_id"]: {"residual": 0.18, "focal": 250.0},
            searched_bad["candidate_id"]: {"residual": 0.21, "focal": 900.0},
        },
    )
    receipt = select_d6_successor_candidate_v1(
        contract=contract, selection_rows=rows
    )
    assert receipt["frozen_candidate"]["candidate_id"] == searched_a["candidate_id"]
    assert (
        receipt["selection_score"]["comparison_vs_retention"]
        ["paired_support"]["paired_win_count"]
        == len(SELECTION_PAIRS)
    )
    bad = next(
        row
        for row in receipt["candidate_summaries"]
        if row["candidate_id"] == searched_bad["candidate_id"]
    )
    assert bad["comparison_vs_retention"]["residual_health_gate_passed"] is False
    assert receipt["heldout_rows_consumed"] == 0


def test_valid_incomplete_horizons_are_kept_but_invalid_rows_are_not_imputed(contract):
    invalid = contract["candidate_manifests"][1]
    rows = _selection_rows(contract)
    for index, row in enumerate(rows):
        if row["candidate_id"] == invalid["candidate_id"] and row[
            "simulator_seed"
        ] == SELECTION_PAIRS[0][0]:
            rows[index] = _row(
                invalid,
                SELECTION_PAIRS[0],
                valid=False,
                predecessor_dead=15_000,
            )
            rows[index]["actual_predecessor_all_dead_ms"] = None
            rows[index]["actual_gate_unlock_ms"] = None
            break
    receipt = select_d6_successor_candidate_v1(
        contract=contract, selection_rows=rows
    )
    invalid_summary = next(
        row
        for row in receipt["candidate_summaries"]
        if row["candidate_id"] == invalid["candidate_id"]
    )
    assert invalid_summary["technical_invalid_seed_count"] == 1
    assert invalid_summary["successor_completion_rate"] is None
    assert invalid_summary["mean_successor_focal_effective_damage"] is None
    assert invalid_summary["comparison_vs_retention"]["ineligible_reason"] == (
        "TECHNICAL_INVALID_ROW_RETAINED"
    )
    retention = receipt["retention_score"]
    assert retention["successor_clear_count"] == 0
    assert retention["successor_completion_rate"] == 0.0
    assert retention["technical_valid_seed_count"] == len(SELECTION_PAIRS)


def test_rejects_missing_pair_and_candidate_dependent_gate_timing(contract):
    rows = _selection_rows(contract)
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="exact paired seed"):
        select_d6_successor_candidate_v1(
            contract=contract, selection_rows=rows[:-1]
        )

    contaminated = deepcopy(rows)
    victim = contaminated[-1]
    victim["actual_predecessor_all_dead_ms"] += 1
    victim["actual_gate_unlock_ms"] += 1
    victim["route_terminal"]["elapsed_ms"] += 1
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="contaminated"):
        select_d6_successor_candidate_v1(
            contract=contract, selection_rows=contaminated
        )


def test_rejects_gate_that_is_not_actual_death_plus_frozen_gap(contract):
    rows = _selection_rows(contract)
    rows[-1]["actual_gate_unlock_ms"] += 1
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="frozen gap"):
        select_d6_successor_candidate_v1(contract=contract, selection_rows=rows)


def test_heldout_reports_only_frozen_winner_and_retention_without_reselection(contract):
    manifests = contract["candidate_manifests"]
    winner = manifests[1]
    selection = select_d6_successor_candidate_v1(
        contract=contract,
        selection_rows=_selection_rows(
            contract,
            {
                winner["candidate_id"]: {"residual": 0.1, "focal": 500.0},
            },
        ),
    )
    assert selection["frozen_candidate"]["candidate_id"] == winner["candidate_id"]
    retention = manifests[0]
    heldout = []
    for seed_index, pair in enumerate(HELDOUT_PAIRS):
        predecessor_dead = 16_000 + seed_index * 100
        heldout.extend(
            [
                _row(
                    retention,
                    pair,
                    cohort=HELDOUT,
                    residual=0.0,
                    focal=900.0,
                    cleared=True,
                    predecessor_dead=predecessor_dead,
                ),
                _row(
                    winner,
                    pair,
                    cohort=HELDOUT,
                    residual=0.4,
                    focal=50.0,
                    predecessor_dead=predecessor_dead,
                ),
            ]
        )
    receipt = evaluate_d6_frozen_candidate_heldout_v1(
        contract=contract,
        selection_receipt=selection,
        heldout_rows=heldout,
    )
    assert receipt["frozen_candidate"]["candidate_id"] == winner["candidate_id"]
    assert receipt["comparison_vs_retention"]["feasible_vs_retention"] is False
    assert receipt["promotion_decision"] == "NOT_PROMOTED"
    assert receipt["status"] == "FROZEN_D6_SUCCESSOR_NOT_PROMOTED"
    assert receipt["selection_reopened"] is False
    assert receipt["heldout_can_reselect"] is False

    extra = heldout + [
        _row(
            manifests[2],
            HELDOUT_PAIRS[0],
            cohort=HELDOUT,
            predecessor_dead=16_000,
        )
    ]
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="unknown candidate"):
        evaluate_d6_frozen_candidate_heldout_v1(
            contract=contract,
            selection_receipt=selection,
            heldout_rows=extra,
        )


def test_tie_break_is_behavior_then_candidate_id(contract):
    rows = _selection_rows(
        contract,
        {
            row["candidate_id"]: {"focal": 100.0, "residual": 0.2}
            for row in contract["candidate_manifests"]
        },
    )
    receipt = select_d6_successor_candidate_v1(
        contract=contract, selection_rows=rows
    )
    assert receipt["frozen_candidate"]["candidate_id"] == contract[
        "retention_candidate_id"
    ]
    assert receipt["status"] == (
        "D6_SELECTION_RETAINED_BASELINE_NO_SUPPORTED_IMPROVEMENT"
    )


def test_one_win_and_eleven_ties_is_insufficient_paired_support(contract):
    sparse_contract = deepcopy(contract)
    sparse_pairs = tuple((1_001 + index, 2_001 + index) for index in range(12))
    sparse_contract["paired_seed_cohorts"][SELECTION] = [
        {"simulator_seed": simulator, "teammate_seed": teammate}
        for simulator, teammate in sparse_pairs
    ]
    equal = {
        row["candidate_id"]: {"focal": 100.0, "residual": 0.2}
        for row in sparse_contract["candidate_manifests"]
    }
    rows = _selection_rows(sparse_contract, equal)
    searched = sparse_contract["candidate_manifests"][1]
    winning_row = next(
        row
        for row in rows
        if row["candidate_id"] == searched["candidate_id"]
        and row["simulator_seed"] == sparse_pairs[0][0]
    )
    winning_row["successor_focal_effective_damage"] = 101.0

    receipt = select_d6_successor_candidate_v1(
        contract=sparse_contract, selection_rows=rows
    )

    searched_summary = next(
        row
        for row in receipt["candidate_summaries"]
        if row["candidate_id"] == searched["candidate_id"]
    )
    support = searched_summary["comparison_vs_retention"]["paired_support"]
    assert support["paired_win_count"] == 1
    assert support["paired_tie_count"] == 11
    assert support["paired_loss_count"] == 0
    assert support["one_sided_exact_sign_pvalue"] == 0.5
    assert support["gate_passed"] is False
    assert receipt["frozen_candidate"]["candidate_id"] == sparse_contract[
        "retention_candidate_id"
    ]
    assert receipt["nomination_decision"] == (
        "RETENTION_FROZEN_NO_SEARCHED_CANDIDATE_PASSING_ALL_GATES"
    )


def test_sign_support_cannot_nominate_when_mean_focal_objective_is_lower(contract):
    objective_contract = deepcopy(contract)
    objective_pairs = tuple((5_001 + index, 6_001 + index) for index in range(12))
    objective_contract["paired_seed_cohorts"][SELECTION] = [
        {"simulator_seed": simulator, "teammate_seed": teammate}
        for simulator, teammate in objective_pairs
    ]
    equal = {
        row["candidate_id"]: {"focal": 100.0, "residual": 0.2}
        for row in objective_contract["candidate_manifests"]
    }
    rows = _selection_rows(objective_contract, equal)
    searched = objective_contract["candidate_manifests"][1]
    searched_rows = [
        row for row in rows if row["candidate_id"] == searched["candidate_id"]
    ]
    for index, row in enumerate(searched_rows):
        row["successor_focal_effective_damage"] = 100.01 if index < 10 else 0.0

    receipt = select_d6_successor_candidate_v1(
        contract=objective_contract, selection_rows=rows
    )

    searched_summary = next(
        row
        for row in receipt["candidate_summaries"]
        if row["candidate_id"] == searched["candidate_id"]
    )
    comparison = searched_summary["comparison_vs_retention"]
    assert comparison["paired_support_gate_passed"] is True
    assert comparison["mean_successor_focal_effective_damage_delta_vs_retention"] < 0
    assert comparison["objective_gate_passed"] is False
    assert comparison["eligible_for_heldout_nomination"] is False
    assert comparison["ineligible_reason"] == (
        "MEAN_FOCAL_OBJECTIVE_NOT_STRICTLY_IMPROVED"
    )
    assert receipt["frozen_candidate"]["candidate_id"] == objective_contract[
        "retention_candidate_id"
    ]


def test_heldout_zero_wins_in_48_pairs_is_explicitly_not_promoted(contract):
    winner = contract["candidate_manifests"][1]
    selection = select_d6_successor_candidate_v1(
        contract=contract,
        selection_rows=_selection_rows(
            contract,
            {
                contract["retention_candidate_id"]: {
                    "residual": 0.2,
                    "focal": 100.0,
                },
                winner["candidate_id"]: {"residual": 0.2, "focal": 101.0},
            },
        ),
    )
    assert selection["frozen_candidate"]["candidate_id"] == winner["candidate_id"]

    heldout_contract = deepcopy(contract)
    heldout_pairs = tuple((3_001 + index, 4_001 + index) for index in range(48))
    heldout_contract["paired_seed_cohorts"][HELDOUT] = [
        {"simulator_seed": simulator, "teammate_seed": teammate}
        for simulator, teammate in heldout_pairs
    ]
    retention = heldout_contract["candidate_manifests"][0]
    rows = []
    for seed_index, pair in enumerate(heldout_pairs):
        predecessor_dead = 16_000 + seed_index
        rows.extend(
            [
                _row(
                    retention,
                    pair,
                    cohort=HELDOUT,
                    residual=0.2,
                    focal=100.0,
                    predecessor_dead=predecessor_dead,
                ),
                _row(
                    winner,
                    pair,
                    cohort=HELDOUT,
                    residual=0.2,
                    focal=100.0,
                    predecessor_dead=predecessor_dead,
                ),
            ]
        )

    receipt = evaluate_d6_frozen_candidate_heldout_v1(
        contract=heldout_contract,
        selection_receipt=selection,
        heldout_rows=rows,
    )

    support = receipt["comparison_vs_retention"]["paired_support"]
    assert support["paired_win_count"] == 0
    assert support["paired_tie_count"] == 48
    assert support["decisive_pair_count"] == 0
    assert support["one_sided_exact_sign_pvalue"] is None
    assert receipt["promotion_decision"] == "NOT_PROMOTED"
    assert receipt["selection_reopened"] is False


def test_heldout_sign_support_cannot_promote_a_negative_mean_objective(contract):
    retention = contract["candidate_manifests"][0]
    winner = contract["candidate_manifests"][1]
    selection = select_d6_successor_candidate_v1(
        contract=contract,
        selection_rows=_selection_rows(
            contract,
            {
                retention["candidate_id"]: {"residual": 0.2, "focal": 100.0},
                winner["candidate_id"]: {"residual": 0.2, "focal": 101.0},
            },
        ),
    )
    heldout_contract = deepcopy(contract)
    heldout_pairs = tuple((7_001 + index, 8_001 + index) for index in range(12))
    heldout_contract["paired_seed_cohorts"][HELDOUT] = [
        {"simulator_seed": simulator, "teammate_seed": teammate}
        for simulator, teammate in heldout_pairs
    ]
    rows = []
    for seed_index, pair in enumerate(heldout_pairs):
        predecessor_dead = 16_000 + seed_index
        rows.extend(
            [
                _row(
                    retention,
                    pair,
                    cohort=HELDOUT,
                    residual=0.2,
                    focal=100.0,
                    predecessor_dead=predecessor_dead,
                ),
                _row(
                    winner,
                    pair,
                    cohort=HELDOUT,
                    residual=0.2,
                    focal=100.01 if seed_index < 10 else 0.0,
                    predecessor_dead=predecessor_dead,
                ),
            ]
        )

    receipt = evaluate_d6_frozen_candidate_heldout_v1(
        contract=heldout_contract,
        selection_receipt=selection,
        heldout_rows=rows,
    )

    comparison = receipt["comparison_vs_retention"]
    assert comparison["paired_support_gate_passed"] is True
    assert comparison["objective_gate_passed"] is False
    assert comparison["mean_successor_focal_effective_damage_delta_vs_retention"] < 0
    assert receipt["promotion_decision"] == "NOT_PROMOTED"
    assert receipt["selection_reopened"] is False


def test_heldout_repeated_paired_wins_promote_without_reselection(contract):
    retention = contract["candidate_manifests"][0]
    winner = contract["candidate_manifests"][1]
    selection = select_d6_successor_candidate_v1(
        contract=contract,
        selection_rows=_selection_rows(
            contract,
            {
                retention["candidate_id"]: {"residual": 0.2, "focal": 100.0},
                winner["candidate_id"]: {"residual": 0.2, "focal": 101.0},
            },
        ),
    )
    heldout = []
    for seed_index, pair in enumerate(HELDOUT_PAIRS):
        predecessor_dead = 16_000 + seed_index
        heldout.extend(
            [
                _row(
                    retention,
                    pair,
                    cohort=HELDOUT,
                    residual=0.2,
                    focal=100.0,
                    predecessor_dead=predecessor_dead,
                ),
                _row(
                    winner,
                    pair,
                    cohort=HELDOUT,
                    residual=0.2,
                    focal=101.0,
                    predecessor_dead=predecessor_dead,
                ),
            ]
        )

    receipt = evaluate_d6_frozen_candidate_heldout_v1(
        contract=contract,
        selection_receipt=selection,
        heldout_rows=heldout,
    )

    assert receipt["promotion_decision"] == "PROMOTED"
    assert receipt["status"] == "FROZEN_D6_SUCCESSOR_PROMOTED"
    assert receipt["comparison_vs_retention"]["paired_support"][
        "paired_win_count"
    ] == len(HELDOUT_PAIRS)
    assert receipt["selection_reopened"] is False


def test_invalid_row_builder_forbids_metric_imputation():
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="no imputed"):
        build_d6_two_wave_endpoint_row_v1(
            cohort=SELECTION,
            candidate_id="bad",
            behavior_key="behavior",
            simulator_seed=1,
            teammate_seed=2,
            technical_valid=False,
            replay_status="FAILED",
            successor_cleared=False,
            successor_residual_required_health_fraction=1.0,
            successor_focal_effective_damage=0.0,
            route_terminal_status=TECHNICAL_INVALID,
            route_terminal_elapsed_ms=1,
            actual_predecessor_all_dead_ms=0,
            actual_gate_unlock_ms=0,
        )


def test_invalid_row_may_lack_a_gate_without_fabricating_boundary_times(contract):
    invalid = contract["candidate_manifests"][1]
    row = build_d6_two_wave_endpoint_row_v1(
        cohort=SELECTION,
        candidate_id=invalid["candidate_id"],
        behavior_key=invalid["behavior_key"],
        simulator_seed=SELECTION_PAIRS[0][0],
        teammate_seed=SELECTION_PAIRS[0][1],
        technical_valid=False,
        replay_status="LOAD_FAILED_BEFORE_GATE",
        successor_cleared=None,
        successor_residual_required_health_fraction=None,
        successor_focal_effective_damage=None,
        route_terminal_status=TECHNICAL_INVALID,
        route_terminal_elapsed_ms=0,
        actual_predecessor_all_dead_ms=None,
        actual_gate_unlock_ms=None,
    )

    assert row["actual_predecessor_all_dead_ms"] is None
    assert row["actual_gate_unlock_ms"] is None


def test_fixed_horizon_is_relative_to_actual_gate_unlock(contract):
    rows = _selection_rows(contract)
    victim = rows[-1]
    victim["route_terminal"]["elapsed_ms"] -= 1

    with pytest.raises(OfflineRouteD6SelectionV1Error, match="successor horizon"):
        select_d6_successor_candidate_v1(contract=contract, selection_rows=rows)
