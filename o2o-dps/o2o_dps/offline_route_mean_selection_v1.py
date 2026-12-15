"""D12 mean-damage nomination and independently paired mean confirmation.

Training maximizes the feasible mean. Confirmation tests that mean's paired
bootstrap interval, while the earlier composite sign test remains diagnostic.
"""

from __future__ import annotations

from copy import deepcopy
import math
import random
import statistics
from typing import Any, Mapping, Sequence

from .offline_route_d6_selection_v1 import (
    HELDOUT, SELECTION, OfflineRouteD6SelectionV1Error,
    _compare, _contract_parts, _paired_support_rule_v1, _summaries, _validated_rows,
)


SCHEMA = "offline_route_mean_selection/v1"
SELECTION_SCHEMA = f"{SCHEMA}/selection"
HELDOUT_SCHEMA = f"{SCHEMA}/heldout"
MEAN_SELECTION_PROTOCOL_V1 = {
    "schema": f"{SCHEMA}/protocol",
    "selection_objective": "HIGHEST_FEASIBLE_MEAN_SUCCESSOR_FOCAL_EFFECTIVE_DAMAGE",
    "training_significance_gate": False,
    "heldout_method": "PAIRED_PERCENTILE_BOOTSTRAP_MEAN_DAMAGE_DELTA",
    "confidence_level": 0.95,
    "confidence_interval_sides": "TWO_SIDED",
    "bootstrap_draw_count": 20_000,
    "bootstrap_rng_seed": 2_026_102_801,
    "percentile_interpolation": "LINEAR_AT_P_TIMES_N_MINUS_ONE",
    "heldout_seed_pair_count": 512,
    "promotion_damage_gate": "PAIRED_MEAN_DAMAGE_CI_LOWER_STRICTLY_GT_ZERO",
    "aggregate_safety_epsilon": 1e-12,
    "secondary_metrics": ["PAIRED_DAMAGE_WIN_RATE", "COMPOSITE_PAIRED_SIGN_TEST"],
    "heldout_can_reselect": False,
}


def _protocol(protocol: Mapping[str, Any]) -> dict[str, Any]:
    if dict(protocol) != MEAN_SELECTION_PROTOCOL_V1:
        raise OfflineRouteD6SelectionV1Error("mean evaluation protocol differs from its frozen definition")
    return deepcopy(dict(protocol))


def _mean_comparison(candidate: dict[str, Any], retention: dict[str, Any], *,
                     retention_reference: bool = False) -> dict[str, Any]:
    comparison = _compare(candidate, retention, retention_reference=retention_reference)
    comparison["paired_support_required_for_nomination"] = False
    if not candidate["all_seed_endpoints_technically_valid"]:
        return comparison
    damage_delta = comparison["mean_successor_focal_effective_damage_delta_vs_retention"]
    objective = damage_delta > 0.0
    eligible = retention_reference or (comparison["feasible_vs_retention"] and objective)
    comparison.update(objective_gate_passed=objective,
        eligible_for_heldout_nomination=eligible,
        ineligible_reason=None if eligible else (
            "AGGREGATE_SAFETY_GATE_FAILED" if not comparison["feasible_vs_retention"]
            else "MEAN_FOCAL_OBJECTIVE_NOT_STRICTLY_IMPROVED"))
    return comparison


def _sort_key(row: Mapping[str, Any]) -> tuple[float, str, str]:
    return (-row["mean_successor_focal_effective_damage"], row["behavior_key"], row["candidate_id"])


def select_mean_successor_candidate_v1(*, contract: Mapping[str, Any],
    selection_rows: Sequence[Mapping[str, Any]],
    protocol: Mapping[str, Any] = MEAN_SELECTION_PROTOCOL_V1) -> dict[str, Any]:
    """Nominate the highest feasible mean without a training p-value gate."""
    frozen_protocol = _protocol(protocol)
    campaign, manifests, cohorts, gap, horizon, retention_id = _contract_parts(contract)
    rows = _validated_rows(rows=selection_rows, cohort=SELECTION, manifests=manifests,
        seed_pairs=cohorts[SELECTION], gate_gap_ms=gap, successor_horizon_ms=horizon)
    summaries = _summaries(manifests, rows)
    retention = next(row for row in summaries if row["candidate_id"] == retention_id)
    if not retention["all_seed_endpoints_technically_valid"]:
        raise OfflineRouteD6SelectionV1Error(
            "retention has a technical-invalid row; selection cannot be adjudicated")
    compared = []
    for summary in summaries:
        row = deepcopy(summary)
        row["comparison_vs_retention"] = _mean_comparison(summary, retention,
            retention_reference=summary["candidate_id"] == retention_id)
        compared.append(row)
    eligible = sorted((row for row in compared
        if row["comparison_vs_retention"]["eligible_for_heldout_nomination"]), key=_sort_key)
    winner = eligible[0]
    manifest_by_id = {row["candidate_id"]: row for row in manifests}
    searched = winner["candidate_id"] != retention_id
    feasible_ids = [row["candidate_id"] for row in sorted((row for row in compared
        if row["comparison_vs_retention"]["feasible_vs_retention"]), key=_sort_key)]
    return {
        "schema": SELECTION_SCHEMA, "campaign_id": campaign,
        "status": "ONE_D6_SUCCESSOR_CANDIDATE_FROZEN_FOR_HELDOUT" if searched
            else "D6_SELECTION_RETAINED_BASELINE_NO_SUPPORTED_IMPROVEMENT",
        "nomination_decision": "SEARCHED_CANDIDATE_FROZEN_FOR_HELDOUT" if searched
            else "RETENTION_FROZEN_NO_SEARCHED_CANDIDATE_PASSING_ALL_GATES",
        "mean_evaluation_protocol": frozen_protocol,
        "paired_support_rule": _paired_support_rule_v1(),
        "paired_support_is_secondary": True,
        "frozen_candidate": deepcopy(manifest_by_id[winner["candidate_id"]]),
        "selection_score": deepcopy(winner),
        "retention_score": deepcopy(next(row for row in compared if row["candidate_id"] == retention_id)),
        "candidate_summaries": compared,
        "aggregate_feasible_candidate_ids": feasible_ids,
        "feasible_candidate_ids": feasible_ids,
        "mean_nomination_eligible_candidate_ids": [row["candidate_id"] for row in eligible],
        # This legacy-named list remains the sign-supported diagnostic subset;
        # it is not the D12 optimizer's eligibility set.
        "paired_support_nomination_eligible_candidate_ids": [row["candidate_id"] for row in eligible
            if row["candidate_id"] == retention_id
            or row["comparison_vs_retention"]["paired_support_gate_passed"]],
        "selection_seed_pair_count": len(cohorts[SELECTION]),
        "heldout_rows_consumed": 0, "heldout_can_reselect": False,
        "invalid_rows_deleted": False, "invalid_rows_imputed": False,
    }


def _percentile(sorted_values: Sequence[float], p: float) -> float:
    position = p * (len(sorted_values) - 1)
    left = math.floor(position)
    right = math.ceil(position)
    return sorted_values[left] + (position - left) * (sorted_values[right] - sorted_values[left])


def _bootstrap_mean_support(comparison: Mapping[str, Any], protocol: Mapping[str, Any]) -> dict[str, Any]:
    deltas = [row["successor_focal_effective_damage_delta"]
              for row in comparison["paired_support"]["per_seed_deltas"]]
    rng = random.Random(protocol["bootstrap_rng_seed"])
    count = len(deltas)
    means = sorted(sum(rng.choices(deltas, k=count)) / count
                   for _ in range(protocol["bootstrap_draw_count"]))
    tail = (1.0 - protocol["confidence_level"]) / 2.0
    lower, upper = _percentile(means, tail), _percentile(means, 1.0 - tail)
    wins = sum(delta > 1e-12 for delta in deltas)
    losses = sum(delta < -1e-12 for delta in deltas)
    return {
        "method": protocol["heldout_method"], "seed_pair_count": count,
        "mean_damage_delta": statistics.fmean(deltas),
        "confidence_level": protocol["confidence_level"],
        "confidence_interval_lower": lower, "confidence_interval_upper": upper,
        "bootstrap_draw_count": protocol["bootstrap_draw_count"],
        "bootstrap_rng_seed": protocol["bootstrap_rng_seed"],
        "paired_damage_win_count": wins, "paired_damage_loss_count": losses,
        "paired_damage_tie_count": count - wins - losses,
        "paired_damage_win_rate": wins / count,
        "gate_passed": lower > 0.0,
    }


def evaluate_mean_frozen_candidate_heldout_v1(*, contract: Mapping[str, Any],
    selection_receipt: Mapping[str, Any], heldout_rows: Sequence[Mapping[str, Any]],
    protocol: Mapping[str, Any] = MEAN_SELECTION_PROTOCOL_V1) -> dict[str, Any]:
    """Confirm the frozen winner on 512 fresh pairs; never choose another."""
    frozen_protocol = _protocol(protocol)
    campaign, manifests, cohorts, gap, horizon, retention_id = _contract_parts(contract)
    if len(cohorts[HELDOUT]) != frozen_protocol["heldout_seed_pair_count"]:
        raise OfflineRouteD6SelectionV1Error("mean heldout requires the frozen 512 paired seeds")
    if (selection_receipt.get("schema") != SELECTION_SCHEMA
        or selection_receipt.get("campaign_id") != campaign
        or selection_receipt.get("status") not in {
            "ONE_D6_SUCCESSOR_CANDIDATE_FROZEN_FOR_HELDOUT",
            "D6_SELECTION_RETAINED_BASELINE_NO_SUPPORTED_IMPROVEMENT"}
        or selection_receipt.get("mean_evaluation_protocol") != frozen_protocol
        or selection_receipt.get("heldout_rows_consumed") != 0
        or selection_receipt.get("heldout_can_reselect") is not False):
        raise OfflineRouteD6SelectionV1Error("invalid mean selection receipt")
    frozen = selection_receipt.get("frozen_candidate")
    manifest_by_id = {row["candidate_id"]: row for row in manifests}
    if not isinstance(frozen, Mapping) or frozen.get("candidate_id") not in manifest_by_id:
        raise OfflineRouteD6SelectionV1Error("selection receipt lacks a frozen contract candidate")
    frozen_id = frozen["candidate_id"]
    if dict(frozen) != manifest_by_id[frozen_id]:
        raise OfflineRouteD6SelectionV1Error("frozen candidate differs from contract")
    heldout_manifests = [row for row in manifests if row["candidate_id"] in {retention_id, frozen_id}]
    rows = _validated_rows(rows=heldout_rows, cohort=HELDOUT, manifests=heldout_manifests,
        seed_pairs=cohorts[HELDOUT], gate_gap_ms=gap, successor_horizon_ms=horizon)
    summaries = _summaries(heldout_manifests, rows)
    by_id = {row["candidate_id"]: row for row in summaries}
    retention, candidate = by_id[retention_id], by_id[frozen_id]
    if retention["all_seed_endpoints_technically_valid"]:
        comparison = _mean_comparison(candidate, retention, retention_reference=frozen_id == retention_id)
    else:
        comparison = {"completion_gate_passed": False, "residual_health_gate_passed": False,
            "objective_gate_passed": False, "feasible_vs_retention": False,
            "paired_support": None, "paired_support_gate_passed": False,
            "eligible_for_heldout_nomination": False,
            "ineligible_reason": "TECHNICAL_INVALID_RETENTION_ROW_RETAINED"}
    support = (_bootstrap_mean_support(comparison, frozen_protocol)
        if candidate["all_seed_endpoints_technically_valid"]
        and retention["all_seed_endpoints_technically_valid"] else None)
    confidence_passed = support is not None and support["gate_passed"]
    promoted = (frozen_id != retention_id and comparison["feasible_vs_retention"]
                and comparison["objective_gate_passed"] and confidence_passed)
    comparison["paired_mean_damage_support"] = support
    comparison["mean_confidence_gate_passed"] = confidence_passed
    comparison["eligible_for_promotion"] = promoted
    if comparison["feasible_vs_retention"] and comparison["objective_gate_passed"] and not confidence_passed:
        comparison["ineligible_reason"] = "PAIRED_MEAN_DAMAGE_CONFIDENCE_INTERVAL_NOT_POSITIVE"
    return {
        "schema": HELDOUT_SCHEMA, "campaign_id": campaign,
        "status": "FROZEN_D6_SUCCESSOR_PROMOTED" if promoted else "FROZEN_D6_SUCCESSOR_NOT_PROMOTED",
        "promotion_decision": "PROMOTED" if promoted else "NOT_PROMOTED",
        "mean_evaluation_protocol": frozen_protocol,
        "paired_support_rule": _paired_support_rule_v1(), "paired_support_is_secondary": True,
        "frozen_candidate": deepcopy(manifest_by_id[frozen_id]),
        "frozen_candidate_score": deepcopy(candidate), "retention_score": deepcopy(retention),
        "comparison_vs_retention": comparison, "heldout_seed_pair_count": len(cohorts[HELDOUT]),
        "selection_reopened": False, "heldout_can_reselect": False,
        "invalid_rows_deleted": False, "invalid_rows_imputed": False,
    }
