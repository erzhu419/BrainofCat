from copy import deepcopy

import pytest

from o2o_dps.offline_route_d13_search_v1 import FULL_SOURCE_IDS, baseline_manifests_v1
from o2o_dps.offline_route_d15_selection_v1 import (
    HISTORICAL_BOUNDARY, d15_native_wave_metrics_v1,
    build_d15_single_wave_contract_v1, build_d15_single_wave_endpoint_row_v1,
    evaluate_d15_frozen_candidate_heldout_v1, select_d15_successor_candidate_v1,
    evaluate_d15_single_wave_frozen_heldout_v1, select_d15_single_wave_candidate_v1,
)
from o2o_dps.offline_route_d6_selection_v1 import (
    HELDOUT, SELECTION, OfflineRouteD6SelectionV1Error,
    build_two_wave_selection_contract_from_manifests_v1,
)
from o2o_dps.offline_route_execution_phenotype_v1 import SCHEMA as PHENOTYPE_SCHEMA
from test_offline_route_d13_search_v1 import _inputs
from test_offline_route_d6_selection_v1 import GAP, HORIZON, _row


NOMINEE = "d12-frozen-nominee"
CONTEXT = {"wave_id": "wave70", "build_identity": {"character": "focal", "gear_segment": "known-17-slot"},
    "start_context": {"reset": "CONTROLLED", "rage": 0, "buff": "PERSISTENT_SHOUT"},
    "horizon_ms": HORIZON, "horizon_semantics": HISTORICAL_BOUNDARY}


@pytest.fixture(scope="module")
def contract():
    baselines, _pool, nominee, _old = _inputs()
    refs = baseline_manifests_v1(baselines)
    return build_two_wave_selection_contract_from_manifests_v1(
        campaign_id="d15-personal-dps-test", predecessor_wave_id="wave69", successor_wave_id="wave70",
        route_cooldown_schedule_id="unchanged-route-cds", retention_candidate=refs[0],
        searched_candidate_manifests=[*refs[1:], nominee],
        selection_seed_pairs=tuple((1000 + i, 2000 + i) for i in range(3)),
        heldout_seed_pairs=tuple((3000 + i, 4000 + i) for i in range(512)),
        gate_gap_ms=GAP, successor_horizon_ms=HORIZON)


def _phenotype(key):
    return {"schema": PHENOTYPE_SCHEMA, "status": "CAPTURED", "key": key * 64,
        "accepted_action_count": 1, "accepted_explicit_action_count": 1,
        "accepted_tail_action_count": 0, "accepted_other_action_count": 0}


def _rows(contract, cohort=SELECTION, *, focal=120, elapsed=2000, cleared=True,
          residual=0, overrides=None, same_sequence=False):
    result = []
    for manifest in contract["candidate_manifests"]:
        for index, pair in enumerate(contract["paired_seed_cohorts"][cohort]):
            candidate = manifest["candidate_id"] == NOMINEE
            settings = {"focal": focal if candidate else 100 if manifest["candidate_id"] == FULL_SOURCE_IDS[0] else 60,
                "cleared": cleared, "residual": residual}
            settings.update((overrides or {}).get((manifest["candidate_id"], index), {}))
            active = elapsed if candidate else 2000
            if not settings["cleared"]:
                active = HORIZON
            active = settings.pop("active", active)
            row = _row(manifest, (pair["simulator_seed"], pair["teammate_seed"]), cohort=cohort, **settings)
            row.update(successor_active_elapsed_ms=active,
                evaluation_context=deepcopy(CONTEXT),
                successor_execution_phenotype=_phenotype("a" if not candidate or same_sequence else "b"))
            result.append(row)
    return result


def _selected(contract):
    return select_d15_successor_candidate_v1(contract=contract, selection_rows=_rows(contract), evaluation_context=CONTEXT)


def test_native_clock_uses_last_required_death_not_later_final_state():
    state = {"time_ms": 9000, "dynamic_target_semantics": {"targets": [
        {"target_index": 4, "dead": True, "death_time_ms": 6000},
        {"target_index": 5, "dead": True, "death_time_ms": 7000},
        {"target_index": 99, "dead": False, "death_time_ms": None}]}}
    before = deepcopy(state)
    metrics = d15_native_wave_metrics_v1(state, target_indexes=(4, 5), unlock_at_ms=4000, focal_effective_damage=300)
    assert state == before
    assert metrics["successor_active_elapsed_ms"] == metrics["actual_successor_killclock_ms"] == 3000
    assert metrics["observation_elapsed_ms"] == 5000 and metrics["focal_effective_dps"] == 100
    assert metrics["killclock_right_censored"] is False
    state["dynamic_target_semantics"]["targets"][1].update(dead=False, death_time_ms=None)
    censored = d15_native_wave_metrics_v1(state, target_indexes=(4, 5), unlock_at_ms=4000, focal_effective_damage=300)
    assert censored["successor_active_elapsed_ms"] == 5000
    assert censored["actual_successor_killclock_ms"] is None and censored["killclock_right_censored"] is True


def test_native_clear_does_not_guess_missing_death_times_from_horizon():
    state = {"time_ms": 9000, "dynamic_target_semantics": {"targets": [
        {"target_index": 4, "dead": True, "death_time_ms": None}]}}
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="actual native death times"):
        d15_native_wave_metrics_v1(state, target_indexes=(4,), unlock_at_ms=4000, focal_effective_damage=300)


def test_more_total_damage_over_longer_combat_does_not_win_a_personal_dps_objective(contract):
    result = select_d15_successor_candidate_v1(contract=contract,
        selection_rows=_rows(contract, focal=150, elapsed=4000), evaluation_context=CONTEXT)
    assert result["frozen_candidate"]["candidate_id"] == FULL_SOURCE_IDS[0]
    candidate = next(row for row in result["candidate_summaries"] if row["candidate_id"] == NOMINEE)
    assert candidate["mean_successor_focal_effective_damage"] == 150
    assert candidate["mean_successor_focal_effective_dps"] == 37.5
    assert candidate["comparison_vs_retention"]["mean_focal_effective_dps_delta"] == -12.5


def test_personal_dps_gain_can_win_with_less_total_damage_and_separate_killclock(contract):
    result = select_d15_successor_candidate_v1(contract=contract,
        selection_rows=_rows(contract, focal=80, elapsed=1000), evaluation_context=CONTEXT)
    assert result["frozen_candidate"]["candidate_id"] == NOMINEE
    compared = result["selection_score"]["comparison_vs_retention"]
    assert compared["mean_focal_effective_dps_delta"] == 30
    assert compared["mean_successor_focal_effective_damage_delta_vs_retention"] == -20
    assert compared["mean_killclock_delta_ms_both_clear"] == -1000
    assert set(result["selection_score"]["comparisons_vs_complete_sources"]) == set(FULL_SOURCE_IDS)


def test_faster_team_clear_alone_is_not_the_personal_objective(contract):
    result = select_d15_successor_candidate_v1(contract=contract,
        selection_rows=_rows(contract, focal=25, elapsed=1000), evaluation_context=CONTEXT)
    assert result["frozen_candidate"]["candidate_id"] == FULL_SOURCE_IDS[0]


def test_historical_endpoint_is_right_censoring_not_a_wipe_or_a_fake_kill_time(contract):
    result = select_d15_successor_candidate_v1(contract=contract,
        selection_rows=_rows(contract, focal=120, cleared=False, residual=0.2), evaluation_context=CONTEXT)
    compared = result["selection_score"]["comparison_vs_retention"]
    assert result["historical_boundary_is_wipe"] is False
    assert compared["paired_both_clear_count"] == 0 and compared["mean_killclock_delta_ms_both_clear"] is None
    assert result["selection_score"]["right_censored_seed_count"] == 3
    assert all(row["actual_successor_killclock_ms"] is None for row in result["selection_score"]["paired_d15_metrics"])


@pytest.mark.parametrize("field", ("wave_id", "build_identity", "start_context", "horizon_ms"))
def test_mismatched_wave_build_start_buff_or_deadline_cannot_enter_paired_comparison(contract, field):
    rows = _rows(contract)
    changed = rows[-1]["evaluation_context"]
    changed[field] = {"different": True} if isinstance(changed[field], dict) else "different"
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="must match"):
        select_d15_successor_candidate_v1(contract=contract, selection_rows=rows, evaluation_context=CONTEXT)


def test_damage_tie_is_not_a_noop_without_same_accepted_sequence(contract):
    changed = select_d15_successor_candidate_v1(contract=contract,
        selection_rows=_rows(contract, focal=100), evaluation_context=CONTEXT)
    candidate = next(row for row in changed["candidate_summaries"] if row["candidate_id"] == NOMINEE)
    assert candidate["comparison_vs_retention"]["observed_noop_pair_count"] == 0
    assert all(row["damage_tie_is_not_execution_noop"] for row in candidate["comparison_vs_retention"]["paired_focal_dps_deltas"])
    unchanged = select_d15_successor_candidate_v1(contract=contract,
        selection_rows=_rows(contract, focal=100, same_sequence=True), evaluation_context=CONTEXT)
    candidate = next(row for row in unchanged["candidate_summaries"] if row["candidate_id"] == NOMINEE)
    assert candidate["comparison_vs_retention"]["observed_noop_pair_count"] == 3


def test_true_zero_duration_is_not_imputed_to_an_arbitrary_positive_interval(contract):
    selected = select_d15_successor_candidate_v1(contract=contract,
        selection_rows=_rows(contract, elapsed=0), evaluation_context=CONTEXT)
    candidate = next(row for row in selected["candidate_summaries"] if row["candidate_id"] == NOMINEE)
    assert candidate["mean_successor_focal_effective_dps"] is None
    assert candidate["zero_observed_duration_seed_count"] == 3
    assert selected["frozen_candidate"]["candidate_id"] == FULL_SOURCE_IDS[0]


def test_fresh_512_confirmation_uses_paired_personal_dps_ci_not_raw_damage_ci(contract):
    selected = select_d15_successor_candidate_v1(contract=contract,
        selection_rows=_rows(contract, focal=80, elapsed=1000), evaluation_context=CONTEXT)
    rows = _rows(contract, HELDOUT, focal=80, elapsed=1000)
    before = deepcopy((contract, selected, rows))
    heldout = evaluate_d15_frozen_candidate_heldout_v1(contract=contract,
        selection_receipt=selected, heldout_rows=rows, evaluation_context=CONTEXT)
    assert (contract, selected, rows) == before
    assert heldout["promotion_decision"] == "PROMOTED"
    support = heldout["comparison_vs_retention"]["paired_mean_focal_dps_support"]
    assert support["mean_focal_effective_dps_delta"] == support["confidence_interval_lower"] == 30
    assert set(heldout["comparisons_vs_complete_sources"]) == set(FULL_SOURCE_IDS)
    assert heldout["selection_reopened"] is False


def test_invalid_rows_are_retained_and_missing_baseline_or_seed_is_not_imputed(contract):
    selected = _selected(contract)
    rows = _rows(contract, HELDOUT, overrides={(NOMINEE, 0): {"valid": False}})
    heldout = evaluate_d15_frozen_candidate_heldout_v1(contract=contract,
        selection_receipt=selected, heldout_rows=rows, evaluation_context=CONTEXT)
    assert heldout["promotion_decision"] == "NOT_PROMOTED"
    assert heldout["frozen_candidate_score"]["technical_invalid_seed_count"] == 1
    assert heldout["comparison_vs_retention"]["paired_mean_focal_dps_support"] is None
    assert heldout["invalid_rows_deleted"] is heldout["invalid_rows_imputed"] is False
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="exact paired seed"):
        evaluate_d15_frozen_candidate_heldout_v1(contract=contract, selection_receipt=selected,
            heldout_rows=_rows(contract, HELDOUT)[:-1], evaluation_context=CONTEXT)


def test_positive_personal_dps_ci_still_cannot_override_completion_safety(contract):
    selected = _selected(contract)
    rows = _rows(contract, HELDOUT, overrides={(NOMINEE, 0): {"cleared": False, "residual": 0.2}})
    heldout = evaluate_d15_frozen_candidate_heldout_v1(contract=contract,
        selection_receipt=selected, heldout_rows=rows, evaluation_context=CONTEXT)
    assert heldout["comparison_vs_retention"]["paired_mean_focal_dps_support"]["gate_passed"] is True
    assert heldout["comparison_vs_retention"]["completion_gate_passed"] is False
    assert heldout["promotion_decision"] == "NOT_PROMOTED"


def test_falling_back_to_a_complete_contra_baseline_is_not_a_new_brain_policy_improvement(contract):
    settings = {(FULL_SOURCE_IDS[1], index): {"focal": 180} for index in range(3)}
    selected = select_d15_successor_candidate_v1(contract=contract,
        selection_rows=_rows(contract, overrides=settings), evaluation_context=CONTEXT)
    assert selected["frozen_candidate"]["candidate_id"] == FULL_SOURCE_IDS[1]
    assert selected["status"] == "D15_COMPLETE_BASELINE_RETAINED_NO_SEARCHED_DPS_IMPROVEMENT"
    rows = [row for row in _rows(contract, HELDOUT, overrides={
        (FULL_SOURCE_IDS[1], index): {"focal": 180} for index in range(512)}) if row["candidate_id"] != NOMINEE]
    heldout = evaluate_d15_frozen_candidate_heldout_v1(contract=contract,
        selection_receipt=selected, heldout_rows=rows, evaluation_context=CONTEXT)
    assert heldout["comparison_vs_retention"]["paired_mean_focal_dps_support"]["gate_passed"] is True
    assert heldout["promotion_decision"] == "NOT_PROMOTED"


@pytest.fixture(scope="module")
def single_contract():
    baselines, _pool, nominee, _old = _inputs()
    return build_d15_single_wave_contract_v1(campaign_id="d15-real-wave32-test",
        scenario_id="actual-wave70-normal-shout", evaluation_context=CONTEXT,
        candidate_panel={"manifests": [*baseline_manifests_v1(baselines), nominee]},
        selection_seed_pairs=[(12000 + i, 22000 + i) for i in range(32)],
        heldout_seed_pairs=[(33000 + i, 44000 + i) for i in range(512)])


def _single_rows(contract, cohort=SELECTION, *, focal=120, elapsed=2000,
                 overrides=None, sequence=True):
    rows = []
    for manifest in contract["candidate_manifests"]:
        for index, pair in enumerate(contract["paired_seed_cohorts"][cohort]):
            candidate = manifest["candidate_id"] == NOMINEE
            settings = {"damage": focal if candidate else 100 if manifest["candidate_id"] == FULL_SOURCE_IDS[0] else 60,
                        "elapsed": elapsed if candidate else 2000, "cleared": True, "residual": 0,
                        "valid": True, "reason": None}
            settings.update((overrides or {}).get((manifest["candidate_id"], index), {}))
            active = settings["elapsed"] if settings["cleared"] else HORIZON
            measured = {"successor_cleared": settings["cleared"], "successor_active_elapsed_ms": active,
                "actual_successor_killclock_ms": active if settings["cleared"] else None,
                "observation_elapsed_ms": HORIZON, "killclock_right_censored": not settings["cleared"],
                "successor_focal_effective_damage": settings["damage"], "focal_effective_dps": 999999}
            rows.append(build_d15_single_wave_endpoint_row_v1(contract=contract, manifest=manifest,
                cohort=cohort, simulator_seed=pair["simulator_seed"], teammate_seed=pair["teammate_seed"],
                technical_valid=settings["valid"], replay_status="COMPLETE" if settings["valid"] else "INIT_FAILED",
                metrics=measured if settings["valid"] else None,
                successor_residual_required_health_fraction=settings["residual"] if settings["valid"] else None,
                successor_execution_phenotype=_phenotype("b" if candidate else "a") if sequence else None,
                invalid_reason=settings["reason"]))
    return rows


def test_real_single_wave_contract_freezes_context_full_sources_and_pairs_without_fake_predecessor(single_contract):
    assert set(single_contract["candidate_manifests"][i]["candidate_id"] for i in range(3)) == set(FULL_SOURCE_IDS)
    assert single_contract["scenario_id"] == "actual-wave70-normal-shout"
    assert single_contract["evaluation_context"] == CONTEXT
    assert len(single_contract["paired_seed_cohorts"][SELECTION]) == 32
    assert len(single_contract["paired_seed_cohorts"][HELDOUT]) == 512
    assert "route" not in single_contract
    assert not any("predecessor" in key or "gate" in key for key in single_contract)
    rows = _single_rows(single_contract, focal=150, elapsed=4000)
    assert not any("predecessor" in key or "gate" in key for key in rows[0])
    result = select_d15_single_wave_candidate_v1(contract=single_contract, selection_rows=rows)
    assert result["frozen_candidate"]["candidate_id"] == FULL_SOURCE_IDS[0]
    summary = next(row for row in result["candidate_summaries"] if row["candidate_id"] == NOMINEE)
    assert summary["mean_successor_focal_effective_dps"] == 37.5
    assert summary["mean_successor_focal_effective_damage"] == 150
    assert result["selection_seed_pair_count"] == 32
    assert result["heldout_rows_consumed"] == 0


def test_single_wave_rows_retain_native_failures_without_fabricating_metrics(single_contract):
    overrides = {(NOMINEE, 0): {"valid": False, "reason": "NATIVE_TARGET_INIT_MISSING"},
                 (FULL_SOURCE_IDS[2], 1): {"valid": False, "reason": "NATIVE_PARSE_FAILED"}}
    rows = _single_rows(single_contract, overrides=overrides)
    invalid = next(row for row in rows if row["candidate_id"] == NOMINEE and not row["technical_valid"])
    assert invalid["successor_active_elapsed_ms"] is None
    assert invalid["successor_focal_effective_damage"] is None
    assert invalid["successor_residual_required_health_fraction"] is None
    assert invalid["technical_invalid_reason"] == "NATIVE_TARGET_INIT_MISSING"
    result = select_d15_single_wave_candidate_v1(contract=single_contract, selection_rows=rows)
    by_id = {row["candidate_id"]: row for row in result["candidate_summaries"]}
    assert by_id[NOMINEE]["technical_invalid_seed_count"] == 1
    assert by_id[NOMINEE]["mean_successor_focal_effective_dps"] is None
    assert by_id[NOMINEE]["paired_d15_metrics"][0]["technical_invalid_reason"] == "NATIVE_TARGET_INIT_MISSING"
    assert by_id[FULL_SOURCE_IDS[0]]["comparisons_vs_complete_sources"][FULL_SOURCE_IDS[2]]["ineligible_reason"] == "TECHNICAL_INVALID_BASELINE_RETAINED"
    assert result["frozen_candidate"]["candidate_id"] == FULL_SOURCE_IDS[0]
    assert result["invalid_rows_deleted"] is result["invalid_rows_imputed"] is False


def test_single_wave_preflight_can_build_rows_but_cannot_enter_formal_selection(single_contract):
    rows = _single_rows(single_contract)
    original = rows[-1]
    preflight = build_d15_single_wave_endpoint_row_v1(contract=single_contract,
        manifest=single_contract["candidate_manifests"][-1], cohort=SELECTION,
        simulator_seed=902, teammate_seed=903, technical_valid=True, replay_status="COMPLETE",
        metrics=original, successor_residual_required_health_fraction=0,
        native_execution_summary={"accepted_actions_first24": [], "truncated": True})
    assert preflight["captured_sequence_key"] is None
    assert preflight["native_execution_summary"]["truncated"] is True
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="outside the frozen"):
        select_d15_single_wave_candidate_v1(contract=single_contract, selection_rows=[*rows[:-1], preflight])
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="exact candidate/paired"):
        select_d15_single_wave_candidate_v1(contract=single_contract, selection_rows=rows[:-1])


@pytest.mark.parametrize("field", ("scenario_id", "evaluation_context", "behavior_key"))
def test_single_wave_scene_context_and_exact_program_cannot_mix(single_contract, field):
    rows = _single_rows(single_contract)
    rows[-1][field] = {**CONTEXT, "start_context": {"buff": "OTHER"}} if field == "evaluation_context" else "different"
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="must match|exact frozen program"):
        select_d15_single_wave_candidate_v1(contract=single_contract, selection_rows=rows)


def test_single_wave_historical_limit_is_not_a_wipe_and_missing_sequence_is_not_a_noop(single_contract):
    changes = {(manifest["candidate_id"], i): {"cleared": False, "residual": 0.25}
               for manifest in single_contract["candidate_manifests"] for i in range(32)}
    result = select_d15_single_wave_candidate_v1(contract=single_contract,
        selection_rows=_single_rows(single_contract, overrides=changes, sequence=False))
    comparison = result["selection_score"]["comparison_vs_retention"]
    assert result["historical_boundary_is_wipe"] is False
    assert result["selection_score"]["right_censored_seed_count"] == 32
    assert comparison["paired_both_clear_count"] == 0
    assert comparison["mean_killclock_delta_ms_both_clear"] is None
    assert comparison["accepted_sequence_comparable_pair_count"] == 0
    assert comparison["observed_noop_pair_count"] == 0


def test_single_wave_clear_and_residual_safety_block_faster_personal_dps(single_contract):
    changes = {(NOMINEE, 0): {"cleared": False, "residual": 0.1}}
    result = select_d15_single_wave_candidate_v1(contract=single_contract,
        selection_rows=_single_rows(single_contract, focal=80, elapsed=1000, overrides=changes))
    assert result["frozen_candidate"]["candidate_id"] == FULL_SOURCE_IDS[0]
    comparison = next(row for row in result["candidate_summaries"] if row["candidate_id"] == NOMINEE)["comparison_vs_retention"]
    assert comparison["objective_gate_passed"] is True
    assert comparison["completion_gate_passed"] is comparison["residual_health_gate_passed"] is False


def test_single_wave_confirmed_fresh512_uses_personal_dps_not_damage_and_cannot_reselect(single_contract):
    selected = select_d15_single_wave_candidate_v1(contract=single_contract,
        selection_rows=_single_rows(single_contract, focal=80, elapsed=1000))
    assert selected["frozen_candidate"]["candidate_id"] == NOMINEE
    rows = _single_rows(single_contract, HELDOUT, focal=80, elapsed=1000)
    result = evaluate_d15_single_wave_frozen_heldout_v1(contract=single_contract,
        selection_receipt=selected, heldout_rows=rows)
    assert result["promotion_decision"] == "PROMOTED"
    assert result["comparison_vs_retention"]["mean_successor_focal_effective_damage_delta_vs_retention"] == -20
    assert result["comparison_vs_retention"]["paired_mean_focal_dps_support"]["confidence_interval_lower"] == 30
    assert set(result["comparisons_vs_complete_sources"]) == set(FULL_SOURCE_IDS)
    assert result["selection_reopened"] is result["heldout_can_reselect"] is False
    training_only = deepcopy(single_contract)
    training_only["paired_seed_cohorts"][HELDOUT] = []
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="512 frozen fresh"):
        evaluate_d15_single_wave_frozen_heldout_v1(contract=training_only,
            selection_receipt=selected, heldout_rows=[])


def test_single_wave_all_baselines_remain_real_eligible_candidates(single_contract):
    changes = {(FULL_SOURCE_IDS[1], i): {"damage": 180} for i in range(32)}
    result = select_d15_single_wave_candidate_v1(contract=single_contract,
        selection_rows=_single_rows(single_contract, overrides=changes))
    assert result["frozen_candidate"]["candidate_id"] == FULL_SOURCE_IDS[1]
    assert result["status"] == "D15_COMPLETE_BASELINE_RETAINED_NO_SEARCHED_DPS_IMPROVEMENT"
