from copy import deepcopy

import pytest

from o2o_dps.offline_route_d6_selection_v1 import (
    HELDOUT, SELECTION, OfflineRouteD6SelectionV1Error,
    build_two_wave_selection_contract_from_manifests_v1, select_d6_successor_candidate_v1,
)
from o2o_dps.offline_route_mean_selection_v1 import (
    MEAN_SELECTION_PROTOCOL_V1, evaluate_mean_frozen_candidate_heldout_v1,
    select_mean_successor_candidate_v1,
)
from o2o_dps.offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, FragmentWaveProgramV1, GuardedActionV1,
)
from o2o_dps.sim_bridge import ActionRef
from test_offline_route_d6_selection_v1 import GAP, HORIZON, _row


@pytest.fixture(scope="module")
def contract():
    programs = [FragmentWaveProgramV1(f"mean-{i}", (),
        FeedbackFragmentV1(f"tail-{i}", gcd_rules=(GuardedActionV1(ActionRef(spell_id=spell)),)))
        for i, spell in enumerate((23894, 1680, 20662))]
    manifests = [{"candidate_id": p.program_id, "role": "RETENTION" if i == 0 else "SEARCHED",
        "behavior_key": p.behavior_key(), "program": p.to_dict()} for i, p in enumerate(programs)]
    return build_two_wave_selection_contract_from_manifests_v1(
        campaign_id="d12-mean-test", predecessor_wave_id="wave69", successor_wave_id="wave70",
        route_cooldown_schedule_id="fixed-route-cd", retention_candidate=manifests[0],
        searched_candidate_manifests=manifests[1:],
        selection_seed_pairs=tuple((1000 + i, 2000 + i) for i in range(32)),
        heldout_seed_pairs=tuple((3000 + i, 4000 + i) for i in range(512)),
        gate_gap_ms=GAP, successor_horizon_ms=HORIZON)


def _rows(contract, cohort, delta, *, candidate_id="mean-1", settings=None):
    settings = settings or {}
    manifests = contract["candidate_manifests"] if cohort == SELECTION else [
        row for row in contract["candidate_manifests"] if row["candidate_id"] in {"mean-0", candidate_id}]
    result = []
    for manifest in manifests:
        for i, raw_pair in enumerate(contract["paired_seed_cohorts"][cohort]):
            fields = {"focal": 100.0 + (delta(i) if manifest["candidate_id"] == candidate_id else 0.0)}
            fields.update(settings.get((manifest["candidate_id"], i), {}))
            result.append(_row(manifest, (raw_pair["simulator_seed"], raw_pair["teammate_seed"]),
                cohort=cohort, predecessor_dead=15000 + i, **fields))
    return result


def _selection(contract):
    return select_mean_successor_candidate_v1(contract=contract,
        selection_rows=_rows(contract, SELECTION, lambda i: 100.0 if i < 13 else -1.0))


def test_mean_training_and_confirmation_can_pass_when_composite_sign_fails(contract):
    rows = _rows(contract, SELECTION, lambda i: 100.0 if i < 13 else -1.0)
    old = select_d6_successor_candidate_v1(contract=contract, selection_rows=rows)
    assert old["frozen_candidate"]["candidate_id"] == "mean-0"
    selected = select_mean_successor_candidate_v1(contract=contract, selection_rows=rows)
    assert selected["frozen_candidate"]["candidate_id"] == "mean-1"
    assert selected["selection_score"]["comparison_vs_retention"]["paired_support_gate_passed"] is False
    assert selected["heldout_rows_consumed"] == 0
    heldout = evaluate_mean_frozen_candidate_heldout_v1(contract=contract, selection_receipt=selected,
        heldout_rows=_rows(contract, HELDOUT, lambda i: 100.0 if i < 205 else -1.0))
    comparison = heldout["comparison_vs_retention"]
    assert heldout["promotion_decision"] == "PROMOTED"
    assert comparison["paired_support_gate_passed"] is False
    assert comparison["paired_mean_damage_support"]["confidence_interval_lower"] > 0
    assert comparison["paired_mean_damage_support"]["paired_damage_win_rate"] < 0.5
    assert heldout["mean_evaluation_protocol"] == MEAN_SELECTION_PROTOCOL_V1
    assert heldout["selection_reopened"] is False


def test_uncertain_positive_mean_is_not_promoted(contract):
    heldout = evaluate_mean_frozen_candidate_heldout_v1(contract=contract,
        selection_receipt=_selection(contract),
        heldout_rows=_rows(contract, HELDOUT, lambda i: 10.0 if i < 258 else -10.0))
    comparison = heldout["comparison_vs_retention"]
    assert comparison["objective_gate_passed"] is True
    support = comparison["paired_mean_damage_support"]
    assert support["confidence_interval_lower"] < 0 < support["confidence_interval_upper"]
    assert heldout["promotion_decision"] == "NOT_PROMOTED"
    assert comparison["ineligible_reason"] == "PAIRED_MEAN_DAMAGE_CONFIDENCE_INTERVAL_NOT_POSITIVE"


def test_candidate_invalid_rows_are_retained_without_ci_or_imputation(contract):
    selection = select_mean_successor_candidate_v1(contract=contract,
        selection_rows=_rows(contract, SELECTION, lambda _: 100.0,
            settings={("mean-1", 0): {"valid": False}}))
    invalid = next(row for row in selection["candidate_summaries"] if row["candidate_id"] == "mean-1")
    assert invalid["technical_invalid_seed_count"] == 1
    assert invalid["mean_successor_focal_effective_damage"] is None
    assert selection["frozen_candidate"]["candidate_id"] == "mean-0"
    heldout = evaluate_mean_frozen_candidate_heldout_v1(contract=contract,
        selection_receipt=_selection(contract),
        heldout_rows=_rows(contract, HELDOUT, lambda _: 100.0,
            settings={("mean-1", 0): {"valid": False}}))
    assert heldout["frozen_candidate_score"]["technical_invalid_seed_count"] == 1
    assert heldout["comparison_vs_retention"]["paired_mean_damage_support"] is None
    assert heldout["promotion_decision"] == "NOT_PROMOTED"
    assert heldout["invalid_rows_deleted"] is heldout["invalid_rows_imputed"] is False


@pytest.mark.parametrize("regression", ("residual", "completion"))
def test_aggregate_safety_regression_blocks_positive_mean_ci(contract, regression):
    settings = ({("mean-1", 0): {"residual": 0.3}} if regression == "residual"
        else {("mean-0", 0): {"cleared": True, "residual": 0.0}})
    result = evaluate_mean_frozen_candidate_heldout_v1(contract=contract,
        selection_receipt=_selection(contract),
        heldout_rows=_rows(contract, HELDOUT, lambda _: 100.0, settings=settings))
    assert result["comparison_vs_retention"]["mean_confidence_gate_passed"] is True
    assert result["comparison_vs_retention"]["feasible_vs_retention"] is False
    assert result["promotion_decision"] == "NOT_PROMOTED"


def test_heldout_never_reselects_and_frozen_program_must_match(contract):
    selected = _selection(contract)
    rows = _rows(contract, HELDOUT, lambda _: -1.0)
    result = evaluate_mean_frozen_candidate_heldout_v1(contract=contract,
        selection_receipt=selected, heldout_rows=rows)
    assert result["frozen_candidate"]["candidate_id"] == "mean-1"
    assert result["promotion_decision"] == "NOT_PROMOTED"
    extra = deepcopy(rows[-1])
    extra["candidate_id"] = "mean-2"
    extra["behavior_key"] = contract["candidate_manifests"][2]["behavior_key"]
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="unknown candidate"):
        evaluate_mean_frozen_candidate_heldout_v1(contract=contract,
            selection_receipt=selected, heldout_rows=[*rows, extra])
    drift = deepcopy(selected)
    drift["frozen_candidate"]["program"]["tail"]["max_elapsed_ms"] += 1
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="differs from contract"):
        evaluate_mean_frozen_candidate_heldout_v1(contract=contract,
            selection_receipt=drift, heldout_rows=rows)


def test_exact_seed_coverage_frozen_protocol_and_order_independent_bootstrap(contract):
    selected = _selection(contract)
    rows = _rows(contract, HELDOUT, lambda i: float(i % 9) - 2.0)
    before = deepcopy((contract, selected, rows))
    result = evaluate_mean_frozen_candidate_heldout_v1(contract=contract,
        selection_receipt=selected, heldout_rows=rows)
    reverse = evaluate_mean_frozen_candidate_heldout_v1(contract=contract,
        selection_receipt=selected, heldout_rows=list(reversed(rows)))
    assert result == reverse
    assert (contract, selected, rows) == before
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="exact paired seed"):
        evaluate_mean_frozen_candidate_heldout_v1(contract=contract,
            selection_receipt=selected, heldout_rows=rows[:-1])
    changed_protocol = {**MEAN_SELECTION_PROTOCOL_V1, "bootstrap_draw_count": 1000}
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="frozen definition"):
        evaluate_mean_frozen_candidate_heldout_v1(contract=contract,
            selection_receipt=selected, heldout_rows=rows, protocol=changed_protocol)


def test_retention_invalid_selection_cannot_be_adjudicated(contract):
    with pytest.raises(OfflineRouteD6SelectionV1Error, match="retention has a technical-invalid"):
        select_mean_successor_candidate_v1(contract=contract,
            selection_rows=_rows(contract, SELECTION, lambda _: 1.0,
                settings={("mean-0", 0): {"valid": False}}))
