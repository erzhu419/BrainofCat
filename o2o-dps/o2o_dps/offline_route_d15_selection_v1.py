"""Same-context paired personal-DPS selection, with separate team outcomes.

An observed historical boundary is right censoring, not an enrage or a wipe.
The objective is the focal player's effective damage per actual active second;
team clear-by-bound, residual HP and paired true kill clocks remain distinct.
The existing endpoint/seed contract is transport, not the D15 objective rule.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import math
import random
import statistics
from typing import Any, Mapping, Sequence

from .offline_route_d13_search_v1 import FULL_SOURCE_IDS, baseline_manifests_v1
from .offline_route_d6_selection_v1 import (
    HELDOUT, SELECTION, OfflineRouteD6SelectionV1Error,
    _compare, _contract_parts, _disjoint_components, _number, _positive_int,
    _seed_pairs, _text, _validated_rows,
)
from .offline_route_execution_phenotype_v1 import validate_successor_execution_phenotype_v1
from .offline_route_mean_selection_v1 import MEAN_SELECTION_PROTOCOL_V1, _percentile
from .offline_route_program_v1 import route_wave_program_from_dict_v1


SCHEMA = "offline_route_d15_personal_dps_selection/v1"
SELECTION_SCHEMA = f"{SCHEMA}/selection"
HELDOUT_SCHEMA = f"{SCHEMA}/heldout"
SINGLE_WAVE_CONTRACT_SCHEMA = f"{SCHEMA}/single_wave_contract"
SINGLE_WAVE_ROW_SCHEMA = f"{SCHEMA}/single_wave_row"
HISTORICAL_BOUNDARY = "HISTORICAL_OBSERVATION_BOUNDARY"
SIMULATION_LIMIT = "CONTROLLED_SIMULATION_LIMIT"
PROTOCOL_V1 = {**deepcopy(MEAN_SELECTION_PROTOCOL_V1),
    "schema": f"{SCHEMA}/protocol",
    "selection_objective": "HIGHEST_FEASIBLE_MEAN_FOCAL_EFFECTIVE_DPS",
    "heldout_method": "PAIRED_PERCENTILE_BOOTSTRAP_MEAN_FOCAL_EFFECTIVE_DPS_DELTA",
    "promotion_damage_gate": "PAIRED_MEAN_FOCAL_DPS_CI_LOWER_STRICTLY_GT_ZERO",
    "secondary_metrics": ["FOCAL_EFFECTIVE_DAMAGE", "CLEAR_BY_BOUNDARY", "RESIDUAL_HEALTH",
                          "PAIRED_BOTH_CLEAR_KILLCLOCK", "ACCEPTED_ACTION_SEQUENCE_NOOP"],
}


def d15_native_wave_metrics_v1(state: Mapping[str, Any], *, target_indexes: Sequence[int],
        unlock_at_ms: int, focal_effective_damage: float) -> dict[str, Any]:
    """Measure the required wave from native deaths, not the final replay clock.

    A replay can keep observing after the last required enemy dies. Only actual
    death_time_ms determines a true clear duration; a live wave is right-censored
    at state.time_ms and receives no invented kill clock.
    """
    now = state.get("time_ms")
    if type(now) is not int or type(unlock_at_ms) is not int or not 0 <= unlock_at_ms <= now:
        raise OfflineRouteD6SelectionV1Error("D15 native observation must follow the measured wave unlock")
    if not target_indexes or len(set(target_indexes)) != len(target_indexes):
        raise OfflineRouteD6SelectionV1Error("D15 needs distinct required native target indexes")
    targets = {row["target_index"]: row for row in state.get("dynamic_target_semantics", {}).get("targets", ())}
    if not set(target_indexes) <= targets.keys():
        raise OfflineRouteD6SelectionV1Error("D15 native state is missing a required wave target")
    required = [targets[index] for index in target_indexes]
    if any(type(row.get("dead")) is not bool for row in required):
        raise OfflineRouteD6SelectionV1Error("D15 native state lacks actual target death status")
    if isinstance(focal_effective_damage, bool) or not isinstance(focal_effective_damage, (int, float)) \
            or not math.isfinite(focal_effective_damage) or focal_effective_damage < 0:
        raise OfflineRouteD6SelectionV1Error("D15 needs measured nonnegative focal effective damage")
    cleared = all(row["dead"] for row in required)
    killclock = None
    if cleared:
        deaths = [row.get("death_time_ms") for row in required]
        if any(type(death) is not int or not unlock_at_ms <= death <= now for death in deaths):
            raise OfflineRouteD6SelectionV1Error("D15 clear needs actual native death times within the observed wave")
        killclock = max(deaths) - unlock_at_ms
    active = killclock if cleared else now - unlock_at_ms
    return {"successor_active_elapsed_ms": active, "successor_cleared": cleared,
        "actual_successor_killclock_ms": killclock, "observation_elapsed_ms": now - unlock_at_ms,
        "killclock_right_censored": not cleared,
        "successor_focal_effective_damage": float(focal_effective_damage),
        "focal_effective_dps": focal_effective_damage * 1000.0 / active if active else None}


def _context(value: Mapping[str, Any], *, wave_id: str, horizon_ms: int) -> dict[str, Any]:
    fields = {"wave_id", "build_identity", "start_context", "horizon_ms", "horizon_semantics"}
    if not isinstance(value, Mapping) or set(value) != fields:
        raise OfflineRouteD6SelectionV1Error("D15 needs explicit wave/build/start/horizon context")
    if value["wave_id"] != wave_id or value["horizon_ms"] != horizon_ms:
        raise OfflineRouteD6SelectionV1Error("D15 evaluation context differs from the frozen wave/horizon")
    if not isinstance(value["build_identity"], Mapping) or not value["build_identity"]:
        raise OfflineRouteD6SelectionV1Error("D15 needs an existing explicit build identity")
    if not isinstance(value["start_context"], Mapping) or not value["start_context"]:
        raise OfflineRouteD6SelectionV1Error("D15 needs explicit initial state/buff assumptions")
    if value["horizon_semantics"] not in (HISTORICAL_BOUNDARY, SIMULATION_LIMIT):
        raise OfflineRouteD6SelectionV1Error("D15 horizon semantics must identify an observation/simulation bound")
    return deepcopy(dict(value))


def _parts(contract: Mapping[str, Any], evaluation_context: Mapping[str, Any]) -> tuple[Any, ...]:
    campaign, manifests, cohorts, gap, horizon, retention_id = _contract_parts(contract)
    if retention_id != FULL_SOURCE_IDS[0] or not set(FULL_SOURCE_IDS) <= {
            manifest["candidate_id"] for manifest in manifests}:
        raise OfflineRouteD6SelectionV1Error("D15 requires unchanged complete Cat and both Contra references")
    baseline_manifests_v1({"manifests": manifests})
    context = _context(evaluation_context,
        wave_id=contract["route"]["successor_wave_id"], horizon_ms=horizon)
    return campaign, manifests, cohorts, gap, horizon, retention_id, context


def _metric_rows(*, rows: Sequence[Mapping[str, Any]], cohort: str,
                 manifests: Sequence[Mapping[str, Any]], pairs: Sequence[tuple[int, int]],
                 gap: int, horizon: int, context: Mapping[str, Any]) -> list[dict[str, Any]]:
    normalized = _validated_rows(rows=rows, cohort=cohort, manifests=manifests,
        seed_pairs=pairs, gate_gap_ms=gap, successor_horizon_ms=horizon)
    raw_by_key = {(row["candidate_id"], row["simulator_seed"], row["teammate_seed"]): row for row in rows}
    for row in normalized:
        raw = raw_by_key[(row["candidate_id"], row["simulator_seed"], row["teammate_seed"])]
        if raw.get("evaluation_context") != context:
            raise OfflineRouteD6SelectionV1Error("D15 paired rows must match wave/build/start/buff/horizon context")
        elapsed = raw.get("successor_active_elapsed_ms")
        if row["technical_valid"]:
            if type(elapsed) is not int or not 0 <= elapsed <= horizon:
                raise OfflineRouteD6SelectionV1Error("D15 needs measured successor_active_elapsed_ms")
            observed = row["route_terminal"]["elapsed_ms"] - row["actual_gate_unlock_ms"]
            if elapsed > observed or (not row["successor_cleared"] and elapsed != horizon):
                raise OfflineRouteD6SelectionV1Error("D15 active elapsed disagrees with observed clear/censoring bound")
        else:
            elapsed = None
        phenotype = raw.get("successor_execution_phenotype")
        captured = (validate_successor_execution_phenotype_v1(phenotype)
                    if phenotype is not None else None)
        row.update(successor_active_elapsed_ms=elapsed,
            focal_effective_dps=(row["successor_focal_effective_damage"] * 1000.0 / elapsed
                if row["technical_valid"] and elapsed else None),
            actual_successor_killclock_ms=elapsed if row["successor_cleared"] is True else None,
            killclock_right_censored=row["successor_cleared"] is False,
            captured_sequence_key=captured["key"] if captured and captured["status"] == "CAPTURED" else None)
    return normalized


def _metric_summaries(manifests: Sequence[Mapping[str, Any]], rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    summaries = []
    for manifest in manifests:
        selected = sorted((row for row in rows if row["candidate_id"] == manifest["candidate_id"]),
                          key=lambda row: (row["simulator_seed"], row["teammate_seed"]))
        valid = [row for row in selected if row["technical_valid"]]
        all_valid = len(valid) == len(selected)
        summary = {"candidate_id": manifest["candidate_id"], "behavior_key": manifest["behavior_key"],
            "role": manifest["role"], "required_seed_pair_count": len(selected),
            "technical_valid_seed_count": len(valid), "technical_invalid_seed_count": len(selected) - len(valid),
            "all_seed_endpoints_technically_valid": all_valid,
            "successor_clear_count": sum(row["successor_cleared"] for row in valid) if all_valid else None,
            "successor_completion_rate": sum(row["successor_cleared"] for row in valid) / len(selected) if all_valid else None,
            "mean_successor_residual_required_health_fraction": statistics.fmean(
                row["successor_residual_required_health_fraction"] for row in valid) if all_valid else None,
            "mean_successor_focal_effective_damage": statistics.fmean(
                row["successor_focal_effective_damage"] for row in valid) if all_valid else None,
            "paired_seed_endpoints": [{key: row[key] for key in (
                "simulator_seed", "teammate_seed", "technical_valid", "successor_cleared",
                "successor_residual_required_health_fraction", "successor_focal_effective_damage")}
                for row in selected], "invalid_rows_deleted": False, "invalid_rows_imputed": False}
        available = all(row["focal_effective_dps"] is not None for row in selected)
        summary.update(all_seed_focal_rates_available=available,
            mean_successor_focal_effective_dps=statistics.fmean(row["focal_effective_dps"] for row in selected)
                if available else None,
            right_censored_seed_count=sum(row["killclock_right_censored"] is True for row in selected),
            zero_observed_duration_seed_count=sum(row["successor_active_elapsed_ms"] == 0 for row in selected),
            paired_d15_metrics=[{key: row[key] for key in (
                "simulator_seed", "teammate_seed", "technical_valid", "successor_cleared",
                "successor_residual_required_health_fraction", "successor_focal_effective_damage",
                "successor_active_elapsed_ms", "focal_effective_dps", "actual_successor_killclock_ms",
                "killclock_right_censored", "captured_sequence_key")}
                | {"replay_status": row["replay_status"],
                   "technical_invalid_reason": row.get("technical_invalid_reason")}
                for row in selected])
        summaries.append(summary)
    return summaries


def _comparison(candidate: Mapping[str, Any], baseline: Mapping[str, Any], *, reference: bool = False) -> dict[str, Any]:
    if not baseline["all_seed_endpoints_technically_valid"]:
        return {"completion_gate_passed": False, "residual_health_gate_passed": False,
            "objective_gate_passed": False, "feasible_vs_retention": False,
            "paired_support": None, "paired_support_gate_passed": False,
            "paired_support_required_for_nomination": False, "eligible_for_heldout_nomination": False,
            "mean_focal_effective_dps_delta": None, "paired_focal_dps_deltas": None,
            "ineligible_reason": "TECHNICAL_INVALID_BASELINE_RETAINED"}
    comparison = _compare(dict(candidate), dict(baseline), retention_reference=reference)
    rates_available = candidate["all_seed_focal_rates_available"] and baseline["all_seed_focal_rates_available"]
    comparison["paired_support_required_for_nomination"] = False
    if not rates_available:
        comparison.update(objective_gate_passed=False, eligible_for_heldout_nomination=False,
            mean_focal_effective_dps_delta=None, paired_focal_dps_deltas=None,
            ineligible_reason="TECHNICAL_INVALID_OR_ZERO_DURATION_RATE_RETAINED")
        return comparison
    baseline_by_pair = {(row["simulator_seed"], row["teammate_seed"]): row for row in baseline["paired_d15_metrics"]}
    pairs, clear_transitions = [], Counter()
    for row in candidate["paired_d15_metrics"]:
        other = baseline_by_pair[(row["simulator_seed"], row["teammate_seed"])]
        both_clear = row["successor_cleared"] and other["successor_cleared"]
        clear_transitions[f"{int(other['successor_cleared'])}->{int(row['successor_cleared'])}"] += 1
        same_sequence = (row["captured_sequence_key"] == other["captured_sequence_key"]
            if row["captured_sequence_key"] is not None and other["captured_sequence_key"] is not None else None)
        damage_delta = row["successor_focal_effective_damage"] - other["successor_focal_effective_damage"]
        same_endpoint = (damage_delta == 0 and row["successor_active_elapsed_ms"] == other["successor_active_elapsed_ms"]
            and row["successor_cleared"] == other["successor_cleared"] and
            row["successor_residual_required_health_fraction"] == other["successor_residual_required_health_fraction"])
        pairs.append({"simulator_seed": row["simulator_seed"], "teammate_seed": row["teammate_seed"],
            "focal_effective_damage_delta": damage_delta,
            "focal_effective_dps_delta": row["focal_effective_dps"] - other["focal_effective_dps"],
            "focal_effective_dps_relative_delta": row["focal_effective_dps"] / other["focal_effective_dps"] - 1
                if other["focal_effective_dps"] > 0 else None,
            "killclock_delta_ms_both_clear": row["actual_successor_killclock_ms"] - other["actual_successor_killclock_ms"]
                if both_clear else None,
            "accepted_action_sequence_equal": same_sequence,
            "observed_endpoint_and_accepted_sequence_noop": same_endpoint and same_sequence is True,
            "damage_tie_is_not_execution_noop": damage_delta == 0 and same_sequence is not True})
    delta = statistics.fmean(row["focal_effective_dps_delta"] for row in pairs)
    eligible = reference or (comparison["feasible_vs_retention"] and delta > 0)
    kill_deltas = [row["killclock_delta_ms_both_clear"] for row in pairs if row["killclock_delta_ms_both_clear"] is not None]
    comparison.update(objective_gate_passed=delta > 0, eligible_for_heldout_nomination=eligible,
        mean_focal_effective_dps_delta=delta, paired_focal_dps_deltas=pairs,
        mean_focal_effective_dps_relative_delta_vs_baseline=(
            candidate["mean_successor_focal_effective_dps"] / baseline["mean_successor_focal_effective_dps"] - 1
            if baseline["mean_successor_focal_effective_dps"] > 0 else None),
        clear_by_bound_transitions=dict(clear_transitions),
        paired_both_clear_count=len(kill_deltas),
        mean_killclock_delta_ms_both_clear=statistics.fmean(kill_deltas) if kill_deltas else None,
        observed_noop_pair_count=sum(row["observed_endpoint_and_accepted_sequence_noop"] for row in pairs),
        accepted_sequence_comparable_pair_count=sum(row["accepted_action_sequence_equal"] is not None for row in pairs),
        ineligible_reason=None if eligible else "AGGREGATE_SAFETY_GATE_FAILED" if not comparison["feasible_vs_retention"]
            else "MEAN_FOCAL_DPS_NOT_STRICTLY_IMPROVED")
    return comparison


def _compared(summaries: Sequence[Mapping[str, Any]], retention_id: str) -> list[dict[str, Any]]:
    by_id = {row["candidate_id"]: row for row in summaries}
    result = []
    for summary in summaries:
        row = deepcopy(dict(summary))
        row["comparison_vs_retention"] = _comparison(summary, by_id[retention_id],
            reference=summary["candidate_id"] == retention_id)
        row["comparisons_vs_complete_sources"] = {baseline: _comparison(summary, by_id[baseline],
            reference=summary["candidate_id"] == baseline) for baseline in FULL_SOURCE_IDS}
        result.append(row)
    return result


def select_d15_successor_candidate_v1(*, contract: Mapping[str, Any], selection_rows: Sequence[Mapping[str, Any]],
                                     evaluation_context: Mapping[str, Any]) -> dict[str, Any]:
    """Nominate one same-context personal-DPS winner; never read heldout rows."""
    campaign, manifests, cohorts, gap, horizon, retention_id, context = _parts(contract, evaluation_context)
    rows = _metric_rows(rows=selection_rows, cohort=SELECTION, manifests=manifests,
                        pairs=cohorts[SELECTION], gap=gap, horizon=horizon, context=context)
    summaries = _metric_summaries(manifests, rows)
    retention = next(row for row in summaries if row["candidate_id"] == retention_id)
    if not retention["all_seed_focal_rates_available"]:
        raise OfflineRouteD6SelectionV1Error("D15 Cat reference has invalid or undefined personal-DPS evidence")
    compared = _compared(summaries, retention_id)
    eligible = sorted((row for row in compared if row["comparison_vs_retention"]["eligible_for_heldout_nomination"]),
        key=lambda row: (-row["mean_successor_focal_effective_dps"], row["behavior_key"], row["candidate_id"]))
    winner = eligible[0]
    searched = winner["candidate_id"] not in FULL_SOURCE_IDS
    return {"schema": SELECTION_SCHEMA, "campaign_id": campaign, "objective_protocol": deepcopy(PROTOCOL_V1),
        "evaluation_context": context, "status": "D15_ONE_CANDIDATE_FROZEN_FOR_HELDOUT" if searched
            else "D15_COMPLETE_BASELINE_RETAINED_NO_SEARCHED_DPS_IMPROVEMENT",
        "frozen_candidate": deepcopy(next(row for row in manifests if row["candidate_id"] == winner["candidate_id"])),
        "selection_score": winner, "retention_score": next(row for row in compared if row["candidate_id"] == retention_id),
        "candidate_summaries": compared, "selection_seed_pair_count": len(cohorts[SELECTION]),
        "complete_source_candidate_ids": list(FULL_SOURCE_IDS), "historical_boundary_is_wipe": False,
        "cross_context_ranking_performed": False, "heldout_rows_consumed": 0, "heldout_can_reselect": False,
        "invalid_rows_deleted": False, "invalid_rows_imputed": False}


def _bootstrap(comparison: Mapping[str, Any]) -> dict[str, Any]:
    deltas = [row["focal_effective_dps_delta"] for row in comparison["paired_focal_dps_deltas"]]
    rng = random.Random(PROTOCOL_V1["bootstrap_rng_seed"])
    means = sorted(statistics.fmean(rng.choices(deltas, k=len(deltas)))
                   for _ in range(PROTOCOL_V1["bootstrap_draw_count"]))
    tail = (1 - PROTOCOL_V1["confidence_level"]) / 2
    lower, upper = _percentile(means, tail), _percentile(means, 1 - tail)
    return {"method": PROTOCOL_V1["heldout_method"], "seed_pair_count": len(deltas),
        "mean_focal_effective_dps_delta": statistics.fmean(deltas),
        "confidence_interval_lower": lower, "confidence_interval_upper": upper,
        "confidence_level": PROTOCOL_V1["confidence_level"],
        "bootstrap_draw_count": PROTOCOL_V1["bootstrap_draw_count"],
        "bootstrap_rng_seed": PROTOCOL_V1["bootstrap_rng_seed"], "gate_passed": lower > 0}


def evaluate_d15_frozen_candidate_heldout_v1(*, contract: Mapping[str, Any], selection_receipt: Mapping[str, Any],
        heldout_rows: Sequence[Mapping[str, Any]], evaluation_context: Mapping[str, Any]) -> dict[str, Any]:
    """Confirm the frozen nominee and three unchanged sources on 512 fresh pairs."""
    campaign, manifests, cohorts, gap, horizon, retention_id, context = _parts(contract, evaluation_context)
    if len(cohorts[HELDOUT]) != PROTOCOL_V1["heldout_seed_pair_count"]:
        raise OfflineRouteD6SelectionV1Error("D15 heldout requires 512 frozen fresh paired seeds")
    if (selection_receipt.get("schema") != SELECTION_SCHEMA or selection_receipt.get("campaign_id") != campaign
        or selection_receipt.get("objective_protocol") != PROTOCOL_V1
        or selection_receipt.get("evaluation_context") != context or selection_receipt.get("heldout_rows_consumed") != 0
        or selection_receipt.get("heldout_can_reselect") is not False):
        raise OfflineRouteD6SelectionV1Error("invalid D15 frozen selection receipt")
    by_id = {row["candidate_id"]: row for row in manifests}
    frozen = selection_receipt.get("frozen_candidate")
    if not isinstance(frozen, Mapping) or frozen.get("candidate_id") not in by_id or dict(frozen) != by_id[frozen["candidate_id"]]:
        raise OfflineRouteD6SelectionV1Error("D15 frozen candidate differs from contract")
    frozen_id = frozen["candidate_id"]
    wanted = set(FULL_SOURCE_IDS) | {frozen_id}
    heldout_manifests = [row for row in manifests if row["candidate_id"] in wanted]
    rows = _metric_rows(rows=heldout_rows, cohort=HELDOUT, manifests=heldout_manifests,
                        pairs=cohorts[HELDOUT], gap=gap, horizon=horizon, context=context)
    summaries = _metric_summaries(heldout_manifests, rows)
    by_summary_id = {row["candidate_id"]: row for row in _compared(summaries, retention_id)}
    candidate = by_summary_id[frozen_id]
    comparison = candidate["comparison_vs_retention"]
    support = _bootstrap(comparison) if comparison.get("paired_focal_dps_deltas") is not None else None
    promoted = (frozen_id not in FULL_SOURCE_IDS and comparison["feasible_vs_retention"]
        and comparison["objective_gate_passed"] and support is not None and support["gate_passed"])
    comparison.update(paired_mean_focal_dps_support=support, eligible_for_promotion=promoted)
    if comparison["eligible_for_heldout_nomination"] and support is not None and not support["gate_passed"]:
        comparison["ineligible_reason"] = "PAIRED_MEAN_FOCAL_DPS_CONFIDENCE_INTERVAL_NOT_POSITIVE"
    return {"schema": HELDOUT_SCHEMA, "campaign_id": campaign, "objective_protocol": deepcopy(PROTOCOL_V1),
        "evaluation_context": context, "frozen_candidate": deepcopy(dict(frozen)),
        "frozen_candidate_score": candidate, "retention_score": by_summary_id[retention_id],
        "comparison_vs_retention": comparison, "comparisons_vs_complete_sources": candidate["comparisons_vs_complete_sources"],
        "complete_source_candidate_ids": list(FULL_SOURCE_IDS), "heldout_seed_pair_count": len(cohorts[HELDOUT]),
        "promotion_decision": "PROMOTED" if promoted else "NOT_PROMOTED",
        "historical_boundary_is_wipe": False, "selection_reopened": False, "heldout_can_reselect": False,
        "invalid_rows_deleted": False, "invalid_rows_imputed": False}


def build_d15_single_wave_contract_v1(*, campaign_id: str, scenario_id: str,
        evaluation_context: Mapping[str, Any], candidate_panel: Mapping[str, Any],
        selection_seed_pairs: Sequence[tuple[int, int]],
        heldout_seed_pairs: Sequence[tuple[int, int]] = ()) -> dict[str, Any]:
    """Freeze one real scene and paired panel, with no invented predecessor.

    Training-only runs may predeclare no heldout cohort. Confirmation requires
    512 separately frozen pairs before calling the heldout evaluator.
    """
    campaign = _text(campaign_id, "campaign_id")
    scenario = _text(scenario_id, "scenario_id")
    context = _context(evaluation_context,
        wave_id=_text(evaluation_context.get("wave_id"), "wave_id"),
        horizon_ms=_positive_int(evaluation_context.get("horizon_ms"), "horizon_ms"))
    manifests = deepcopy(list(candidate_panel["manifests"]))
    if not manifests or len({row["candidate_id"] for row in manifests}) != len(manifests):
        raise OfflineRouteD6SelectionV1Error("D15 single-wave panel needs distinct candidate identities")
    for manifest in manifests:
        program = route_wave_program_from_dict_v1(manifest["program"])
        if program.program_id != manifest["candidate_id"] or program.behavior_key() != manifest["behavior_key"]:
            raise OfflineRouteD6SelectionV1Error("D15 single-wave manifest differs from its exact program")
        expected_role = "RETENTION" if manifest["candidate_id"] == FULL_SOURCE_IDS[0] else "SEARCHED"
        if manifest.get("role") != expected_role:
            raise OfflineRouteD6SelectionV1Error("D15 single-wave panel must retain complete Cat as the reference")
    if not set(FULL_SOURCE_IDS) <= {row["candidate_id"] for row in manifests}:
        raise OfflineRouteD6SelectionV1Error("D15 single-wave panel must preserve all three complete sources")
    baseline_manifests_v1({"manifests": manifests})
    selection = _seed_pairs(selection_seed_pairs, "selection_seed_pairs")
    heldout = _seed_pairs(heldout_seed_pairs, "heldout_seed_pairs") if heldout_seed_pairs else ()
    if heldout:
        _disjoint_components(selection, heldout)
    return {"schema": SINGLE_WAVE_CONTRACT_SCHEMA, "campaign_id": campaign, "scenario_id": scenario,
        "evaluation_context": context, "candidate_manifests": manifests,
        "retention_candidate_id": FULL_SOURCE_IDS[0], "objective_protocol": deepcopy(PROTOCOL_V1),
        "paired_seed_cohorts": {cohort: [{"simulator_seed": a, "teammate_seed": b} for a, b in pairs]
            for cohort, pairs in ((SELECTION, selection), (HELDOUT, heldout))}}


def _single_parts(contract: Mapping[str, Any]) -> tuple[Any, ...]:
    if contract.get("schema") != SINGLE_WAVE_CONTRACT_SCHEMA or contract.get("objective_protocol") != PROTOCOL_V1:
        raise OfflineRouteD6SelectionV1Error("invalid D15 single-wave contract or objective protocol")
    context = contract["evaluation_context"]
    context = _context(context, wave_id=context["wave_id"], horizon_ms=context["horizon_ms"])
    cohorts = contract["paired_seed_cohorts"]
    selection = _seed_pairs(cohorts[SELECTION], "selection_seed_pairs")
    heldout = _seed_pairs(cohorts[HELDOUT], "heldout_seed_pairs") if cohorts[HELDOUT] else ()
    if heldout:
        _disjoint_components(selection, heldout)
    manifests = contract["candidate_manifests"]
    if contract["retention_candidate_id"] != FULL_SOURCE_IDS[0] or not set(FULL_SOURCE_IDS) <= {
            manifest["candidate_id"] for manifest in manifests}:
        raise OfflineRouteD6SelectionV1Error("D15 single-wave contract lost a complete baseline")
    return (contract["campaign_id"], contract["scenario_id"], context, manifests,
            {SELECTION: selection, HELDOUT: heldout})


def build_d15_single_wave_endpoint_row_v1(*, contract: Mapping[str, Any], manifest: Mapping[str, Any],
        cohort: str, simulator_seed: int, teammate_seed: int, technical_valid: bool,
        replay_status: str, metrics: Mapping[str, Any] | None,
        successor_residual_required_health_fraction: float | None,
        successor_execution_phenotype: Mapping[str, Any] | None = None,
        native_execution_summary: Mapping[str, Any] | None = None,
        invalid_reason: str | None = None) -> dict[str, Any]:
    """Build one standalone endpoint; aggregation checks frozen seed coverage.

    This permits a separately labelled spent-seed preflight to use the same row
    shape, without silently admitting that preflight to the formal cohort.
    Bounded native summaries are retained but never treated as exact NOOPs.
    """
    if cohort not in (SELECTION, HELDOUT) or type(technical_valid) is not bool:
        raise OfflineRouteD6SelectionV1Error("D15 endpoint needs an explicit cohort and validity")
    if any(type(seed) is not int or seed < 0 for seed in (simulator_seed, teammate_seed)):
        raise OfflineRouteD6SelectionV1Error("D15 endpoint needs a nonnegative paired seed")
    context = contract["evaluation_context"]
    phenotype = (validate_successor_execution_phenotype_v1(successor_execution_phenotype)
                 if successor_execution_phenotype is not None else None)
    row = {"schema": SINGLE_WAVE_ROW_SCHEMA, "campaign_id": contract["campaign_id"],
        "scenario_id": contract["scenario_id"], "candidate_id": manifest["candidate_id"],
        "behavior_key": manifest["behavior_key"], "cohort": cohort,
        "simulator_seed": simulator_seed, "teammate_seed": teammate_seed,
        "evaluation_context": deepcopy(dict(context)), "technical_valid": technical_valid,
        "replay_status": _text(replay_status, "replay_status")}
    fields = ("successor_cleared", "successor_active_elapsed_ms", "actual_successor_killclock_ms",
              "observation_elapsed_ms", "killclock_right_censored", "successor_focal_effective_damage", "focal_effective_dps")
    if technical_valid:
        if not isinstance(metrics, Mapping):
            raise OfflineRouteD6SelectionV1Error("D15 valid endpoint requires measured native wave metrics")
        measured = {field: metrics[field] for field in fields}
        cleared, active, observed = (measured[field] for field in (
            "successor_cleared", "successor_active_elapsed_ms", "observation_elapsed_ms"))
        if type(cleared) is not bool or type(active) is not int or type(observed) is not int \
                or not 0 <= active <= observed <= context["horizon_ms"]:
            raise OfflineRouteD6SelectionV1Error("D15 standalone wave clock is outside its measured bound")
        if measured["killclock_right_censored"] is not (not cleared) or (
                cleared and measured["actual_successor_killclock_ms"] != active) or (
                not cleared and (measured["actual_successor_killclock_ms"] is not None
                                or active != context["horizon_ms"])):
            raise OfflineRouteD6SelectionV1Error("D15 standalone clear/clock/censoring metrics disagree")
        damage = _number(measured["successor_focal_effective_damage"], "focal_effective_damage")
        residual = _number(successor_residual_required_health_fraction, "residual_required_health_fraction")
        if damage < 0 or not 0 <= residual <= 1 or (cleared and residual > 1e-12):
            raise OfflineRouteD6SelectionV1Error("D15 standalone damage/residual/clear metrics disagree")
        measured["focal_effective_dps"] = damage * 1000 / active if active else None
        row.update(measured, successor_residual_required_health_fraction=residual)
    else:
        row.update({field: None for field in fields}, successor_residual_required_health_fraction=None,
                   technical_invalid_reason=invalid_reason or "NATIVE_REPLAY_INVALID")
    row["captured_sequence_key"] = phenotype["key"] if phenotype and phenotype["status"] == "CAPTURED" else None
    if phenotype is not None:
        row["successor_execution_phenotype"] = deepcopy(phenotype)
    if native_execution_summary is not None:
        row["native_execution_summary"] = deepcopy(dict(native_execution_summary))
    return row


def _single_rows(contract: Mapping[str, Any], rows: Sequence[Mapping[str, Any]], *, cohort: str,
                 manifests: Sequence[Mapping[str, Any]], pairs: Sequence[tuple[int, int]]) -> list[dict[str, Any]]:
    by_id = {row["candidate_id"]: row for row in manifests}
    expected = {(candidate_id, a, b) for candidate_id in by_id for a, b in pairs}
    normalized, seen = [], set()
    for raw in rows:
        if raw.get("schema") != SINGLE_WAVE_ROW_SCHEMA or raw.get("cohort") != cohort:
            raise OfflineRouteD6SelectionV1Error("D15 standalone rows have the wrong schema/cohort")
        if raw.get("scenario_id") != contract["scenario_id"] or raw.get("campaign_id") != contract["campaign_id"] \
                or raw.get("evaluation_context") != contract["evaluation_context"]:
            raise OfflineRouteD6SelectionV1Error("D15 standalone paired rows must match scene/wave/build/start/buff/horizon")
        candidate_id = raw["candidate_id"]
        key = (candidate_id, raw["simulator_seed"], raw["teammate_seed"])
        if key not in expected or key in seen:
            raise OfflineRouteD6SelectionV1Error("D15 standalone row is duplicate or outside the frozen candidate/paired cohort")
        if raw.get("behavior_key") != by_id[candidate_id]["behavior_key"]:
            raise OfflineRouteD6SelectionV1Error("D15 standalone row changed its exact frozen program")
        seen.add(key)
        normalized.append(build_d15_single_wave_endpoint_row_v1(contract=contract, manifest=by_id[candidate_id],
            cohort=cohort, simulator_seed=raw["simulator_seed"], teammate_seed=raw["teammate_seed"],
            technical_valid=raw["technical_valid"], replay_status=raw["replay_status"], metrics=raw,
            successor_residual_required_health_fraction=raw["successor_residual_required_health_fraction"],
            successor_execution_phenotype=raw.get("successor_execution_phenotype"),
            native_execution_summary=raw.get("native_execution_summary"),
            invalid_reason=raw.get("technical_invalid_reason")))
    if seen != expected:
        raise OfflineRouteD6SelectionV1Error("D15 standalone requires exact candidate/paired seed coverage")
    return normalized


def select_d15_single_wave_candidate_v1(*, contract: Mapping[str, Any],
                                       selection_rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Rank the complete same-scene panel by personal DPS under clear/HP safety."""
    campaign, scenario, context, manifests, cohorts = _single_parts(contract)
    rows = _single_rows(contract, selection_rows, cohort=SELECTION, manifests=manifests, pairs=cohorts[SELECTION])
    summaries = _metric_summaries(manifests, rows)
    retention_id = FULL_SOURCE_IDS[0]
    retention = next(row for row in summaries if row["candidate_id"] == retention_id)
    if not retention["all_seed_focal_rates_available"]:
        raise OfflineRouteD6SelectionV1Error("D15 Cat reference has invalid or undefined personal-DPS evidence")
    compared = _compared(summaries, retention_id)
    eligible = sorted((row for row in compared if row["comparison_vs_retention"]["eligible_for_heldout_nomination"]),
        key=lambda row: (-row["mean_successor_focal_effective_dps"], row["behavior_key"], row["candidate_id"]))
    winner = eligible[0]
    return {"schema": f"{SCHEMA}/single_wave_selection", "campaign_id": campaign, "scenario_id": scenario,
        "objective_protocol": deepcopy(PROTOCOL_V1), "evaluation_context": context,
        "status": "D15_ONE_CANDIDATE_FROZEN_FOR_HELDOUT" if winner["candidate_id"] not in FULL_SOURCE_IDS
            else "D15_COMPLETE_BASELINE_RETAINED_NO_SEARCHED_DPS_IMPROVEMENT",
        "frozen_candidate": deepcopy(next(row for row in manifests if row["candidate_id"] == winner["candidate_id"])),
        "selection_score": winner, "retention_score": next(row for row in compared if row["candidate_id"] == retention_id),
        "candidate_summaries": compared, "selection_seed_pair_count": len(cohorts[SELECTION]),
        "complete_source_candidate_ids": list(FULL_SOURCE_IDS), "historical_boundary_is_wipe": False,
        "cross_context_ranking_performed": False, "heldout_rows_consumed": 0, "heldout_can_reselect": False,
        "invalid_rows_deleted": False, "invalid_rows_imputed": False}


def evaluate_d15_single_wave_frozen_heldout_v1(*, contract: Mapping[str, Any],
        selection_receipt: Mapping[str, Any], heldout_rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Independent 512-pair confirmation of one real standalone wave nominee."""
    campaign, scenario, context, manifests, cohorts = _single_parts(contract)
    if len(cohorts[HELDOUT]) != PROTOCOL_V1["heldout_seed_pair_count"]:
        raise OfflineRouteD6SelectionV1Error("D15 single-wave heldout requires 512 frozen fresh paired seeds")
    if (selection_receipt.get("schema") != f"{SCHEMA}/single_wave_selection"
        or selection_receipt.get("campaign_id") != campaign or selection_receipt.get("scenario_id") != scenario
        or selection_receipt.get("objective_protocol") != PROTOCOL_V1
        or selection_receipt.get("evaluation_context") != context or selection_receipt.get("heldout_rows_consumed") != 0
        or selection_receipt.get("heldout_can_reselect") is not False):
        raise OfflineRouteD6SelectionV1Error("invalid D15 single-wave frozen selection receipt")
    by_id = {row["candidate_id"]: row for row in manifests}
    frozen = selection_receipt.get("frozen_candidate")
    if not isinstance(frozen, Mapping) or frozen.get("candidate_id") not in by_id or dict(frozen) != by_id[frozen["candidate_id"]]:
        raise OfflineRouteD6SelectionV1Error("D15 single-wave frozen candidate differs from contract")
    frozen_id = frozen["candidate_id"]
    wanted = set(FULL_SOURCE_IDS) | {frozen_id}
    heldout_manifests = [row for row in manifests if row["candidate_id"] in wanted]
    rows = _single_rows(contract, heldout_rows, cohort=HELDOUT, manifests=heldout_manifests, pairs=cohorts[HELDOUT])
    summaries = _metric_summaries(heldout_manifests, rows)
    by_summary_id = {row["candidate_id"]: row for row in _compared(summaries, FULL_SOURCE_IDS[0])}
    candidate = by_summary_id[frozen_id]
    comparison = candidate["comparison_vs_retention"]
    support = _bootstrap(comparison) if comparison.get("paired_focal_dps_deltas") is not None else None
    promoted = (frozen_id not in FULL_SOURCE_IDS and comparison["feasible_vs_retention"]
        and comparison["objective_gate_passed"] and support is not None and support["gate_passed"])
    comparison.update(paired_mean_focal_dps_support=support, eligible_for_promotion=promoted)
    return {"schema": f"{SCHEMA}/single_wave_heldout", "campaign_id": campaign, "scenario_id": scenario,
        "objective_protocol": deepcopy(PROTOCOL_V1), "evaluation_context": context,
        "frozen_candidate": deepcopy(dict(frozen)), "frozen_candidate_score": candidate,
        "retention_score": by_summary_id[FULL_SOURCE_IDS[0]], "comparison_vs_retention": comparison,
        "comparisons_vs_complete_sources": candidate["comparisons_vs_complete_sources"],
        "complete_source_candidate_ids": list(FULL_SOURCE_IDS), "heldout_seed_pair_count": len(cohorts[HELDOUT]),
        "promotion_decision": "PROMOTED" if promoted else "NOT_PROMOTED",
        "historical_boundary_is_wipe": False, "selection_reopened": False, "heldout_can_reselect": False,
        "invalid_rows_deleted": False, "invalid_rows_imputed": False}
