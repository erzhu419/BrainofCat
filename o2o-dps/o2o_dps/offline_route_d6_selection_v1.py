"""Paired-seed selection for the D6 death-gated two-wave route.

The predecessor program and route-level cooldown schedule are frozen.  Only
the successor-wave program varies.  Consequently, within a paired seed every
candidate must observe the same predecessor-all-dead and gate-unlock times.
Invalid executions stay in the exact panel and make that candidate
ineligible; fixed-horizon executions remain valid evidence.
"""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
import math
import statistics
from typing import Any, Mapping, Sequence

from .offline_wave_d6_candidate_panel_v1 import (
    DEFAULT_CANDIDATE_BUDGET,
    validate_d6_single_wave_candidate_panel_v1,
)
from .offline_route_program_v1 import (
    route_wave_behavior_key_v1,
    route_wave_program_from_dict_v1,
)


JSONMap = dict[str, Any]

SCHEMA = "offline_route_d6_selection/v1"
CONTRACT_SCHEMA = f"{SCHEMA}/contract"
ROW_SCHEMA = f"{SCHEMA}/row"
SELECTION_SCHEMA = f"{SCHEMA}/selection"
HELDOUT_SCHEMA = f"{SCHEMA}/heldout"
SELECTION = "selection"
HELDOUT = "heldout"
COHORTS = (SELECTION, HELDOUT)

SUCCESSOR_CLEAR = "SUCCESSOR_CLEAR"
FIXED_HORIZON = "FIXED_HORIZON"
TECHNICAL_INVALID = "TECHNICAL_INVALID"

# D6 selection is exploratory: it may nominate one searched program for the
# separately frozen heldout cohort, but it cannot promote it.  We therefore use
# an exact one-sided paired sign gate without a 256-way correction here; the
# independent heldout cohort applies the same predeclared gate for promotion.
# Ties carry no directional evidence.  A completion/residual regression on a
# pair is a loss even when focal damage happened to increase on that pair.
PAIRED_SUPPORT_METHOD = "ONE_SIDED_EXACT_PAIRED_SIGN_TEST"
PAIRED_SUPPORT_ALPHA = 0.05
PAIRED_DELTA_EPSILON = 1e-12


def _paired_support_rule_v1() -> JSONMap:
    return {
        "method": PAIRED_SUPPORT_METHOD,
        "alternative": "CANDIDATE_BETTER_THAN_RETENTION",
        "alpha": PAIRED_SUPPORT_ALPHA,
        "ties": "EXCLUDED_FROM_EXACT_SIGN_TAIL",
        "paired_win": (
            "COMPLETION_NOT_WORSE_AND_RESIDUAL_NOT_WORSE_AND_"
            "FOCAL_EFFECTIVE_DAMAGE_STRICTLY_HIGHER"
        ),
        "paired_loss": (
            "COMPLETION_WORSE_OR_RESIDUAL_WORSE_OR_"
            "FOCAL_EFFECTIVE_DAMAGE_STRICTLY_LOWER"
        ),
        "zero_decisive_pairs_pass": False,
        "aggregate_objective_gate": (
            "MEAN_SUCCESSOR_FOCAL_EFFECTIVE_DAMAGE_STRICTLY_GT_RETENTION"
        ),
        "selection_interpretation": "NOMINATION_ONLY",
        "heldout_interpretation": "PROMOTION_DECISION_NO_RESELECTION",
    }


class OfflineRouteD6SelectionV1Error(ValueError):
    """D6 route evidence does not satisfy the frozen selection contract."""


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise OfflineRouteD6SelectionV1Error(f"{label} must be nonempty text")
    return value.strip()


def _nonnegative_int(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise OfflineRouteD6SelectionV1Error(
            f"{label} must be a nonnegative integer"
        )
    return value


def _positive_int(value: object, label: str) -> int:
    result = _nonnegative_int(value, label)
    if result == 0:
        raise OfflineRouteD6SelectionV1Error(f"{label} must be positive")
    return result


def _number(value: object, label: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
    ):
        raise OfflineRouteD6SelectionV1Error(f"{label} must be a finite number")
    return float(value)


def _seed_pair(value: object, label: str) -> tuple[int, int]:
    if isinstance(value, Mapping) and set(value) == {
        "simulator_seed",
        "teammate_seed",
    }:
        simulator = value["simulator_seed"]
        teammate = value["teammate_seed"]
    elif (
        isinstance(value, Sequence)
        and not isinstance(value, (str, bytes, bytearray))
        and len(value) == 2
    ):
        simulator, teammate = value
    else:
        raise OfflineRouteD6SelectionV1Error(f"{label} must be a paired seed")
    return (
        _nonnegative_int(simulator, f"{label}.simulator_seed"),
        _nonnegative_int(teammate, f"{label}.teammate_seed"),
    )


def _seed_pairs(value: object, label: str) -> tuple[tuple[int, int], ...]:
    if not isinstance(value, Sequence) or isinstance(
        value, (str, bytes, bytearray)
    ):
        raise OfflineRouteD6SelectionV1Error(f"{label} must be a sequence")
    pairs = tuple(
        _seed_pair(row, f"{label}[{index}]") for index, row in enumerate(value)
    )
    if not pairs or len(pairs) != len(set(pairs)):
        raise OfflineRouteD6SelectionV1Error(
            f"{label} must be nonempty and contain unique pairs"
        )
    if len({row[0] for row in pairs}) != len(pairs) or len(
        {row[1] for row in pairs}
    ) != len(pairs):
        raise OfflineRouteD6SelectionV1Error(
            f"{label} must not repeat either seed component"
        )
    return pairs


def _pair_rows(pairs: Sequence[tuple[int, int]]) -> list[JSONMap]:
    return [
        {"simulator_seed": simulator, "teammate_seed": teammate}
        for simulator, teammate in pairs
    ]


def _disjoint_components(
    left: Sequence[tuple[int, int]], right: Sequence[tuple[int, int]]
) -> None:
    if (
        set(left) & set(right)
        or {row[0] for row in left} & {row[0] for row in right}
        or {row[1] for row in left} & {row[1] for row in right}
    ):
        raise OfflineRouteD6SelectionV1Error(
            "selection and heldout seed components must be disjoint"
        )


def _retention_manifest(value: Mapping[str, Any]) -> JSONMap:
    if not isinstance(value, Mapping):
        raise OfflineRouteD6SelectionV1Error(
            "retention_candidate must be a mapping"
        )
    candidate_id = _text(value.get("candidate_id"), "retention candidate_id")
    behavior_key = _text(value.get("behavior_key"), "retention behavior_key")
    try:
        program = route_wave_program_from_dict_v1(value.get("program"))
    except (TypeError, ValueError) as error:
        raise OfflineRouteD6SelectionV1Error(
            "retention candidate has an invalid program"
        ) from error
    if route_wave_behavior_key_v1(program) != behavior_key:
        raise OfflineRouteD6SelectionV1Error(
            "retention behavior_key differs from its program"
        )
    return {
        "candidate_id": candidate_id,
        "behavior_key": behavior_key,
        "role": "RETENTION",
        "program": program.to_dict(),
    }


def _searched_manifest(value: Mapping[str, Any]) -> JSONMap:
    if not isinstance(value, Mapping) or value.get("role") != "SEARCHED":
        raise OfflineRouteD6SelectionV1Error(
            "searched candidate must be a SEARCHED manifest"
        )
    candidate_id = _text(value.get("candidate_id"), "searched candidate_id")
    behavior_key = _text(value.get("behavior_key"), "searched behavior_key")
    try:
        program = route_wave_program_from_dict_v1(value.get("program"))
    except (TypeError, ValueError) as error:
        raise OfflineRouteD6SelectionV1Error(
            f"searched candidate {candidate_id!r} has an invalid program"
        ) from error
    if route_wave_behavior_key_v1(program) != behavior_key:
        raise OfflineRouteD6SelectionV1Error(
            f"searched candidate {candidate_id!r} behavior_key differs from program"
        )
    return {
        "candidate_id": candidate_id,
        "behavior_key": behavior_key,
        "role": "SEARCHED",
        "program": program.to_dict(),
    }


def _build_two_wave_selection_contract_v1(
    *,
    campaign_id: str,
    predecessor_wave_id: str,
    successor_wave_id: str,
    route_cooldown_schedule_id: str,
    retention: JSONMap,
    searched: Sequence[JSONMap],
    selection_seed_pairs: Sequence[object],
    heldout_seed_pairs: Sequence[object],
    gate_gap_ms: int,
    successor_horizon_ms: int,
    require_unique_behavior: bool,
) -> JSONMap:
    searched_count = len(searched)
    if not searched_count:
        raise OfflineRouteD6SelectionV1Error("at least one searched candidate is required")
    manifests = [retention, *searched]
    ids = [row["candidate_id"] for row in manifests]
    if len(ids) != len(set(ids)):
        raise OfflineRouteD6SelectionV1Error(
            "retention and searched candidate IDs must be unique"
        )
    if require_unique_behavior and len({row["behavior_key"] for row in manifests}) != len(
        manifests
    ):
        raise OfflineRouteD6SelectionV1Error(
            "direct candidate manifests must have distinct behaviors"
        )
    selection_pairs = _seed_pairs(selection_seed_pairs, "selection_seed_pairs")
    heldout_pairs = _seed_pairs(heldout_seed_pairs, "heldout_seed_pairs")
    _disjoint_components(selection_pairs, heldout_pairs)
    predecessor = _text(predecessor_wave_id, "predecessor_wave_id")
    successor = _text(successor_wave_id, "successor_wave_id")
    if predecessor == successor:
        raise OfflineRouteD6SelectionV1Error("the two route waves must differ")
    return {
        "schema": CONTRACT_SCHEMA,
        "campaign_id": _text(campaign_id, "campaign_id"),
        "route": {
            "predecessor_wave_id": predecessor,
            "successor_wave_id": successor,
            "gate_gap_ms": _nonnegative_int(gate_gap_ms, "gate_gap_ms"),
            "successor_horizon_ms": _positive_int(
                successor_horizon_ms, "successor_horizon_ms"
            ),
        },
        "route_cooldown_schedule_id": _text(
            route_cooldown_schedule_id, "route_cooldown_schedule_id"
        ),
        "retention_candidate_id": retention["candidate_id"],
        "candidate_manifests": manifests,
        "candidate_counts": {
            "retention": 1,
            "searched": searched_count,
            "total": searched_count + 1,
        },
        "paired_seed_cohorts": {
            SELECTION: _pair_rows(selection_pairs),
            HELDOUT: _pair_rows(heldout_pairs),
        },
        "selection_rule": {
            "gate_1": "SUCCESSOR_COMPLETION_RATE_GTE_RETENTION",
            "gate_2": "MEAN_SUCCESSOR_RESIDUAL_REQUIRED_HEALTH_LTE_RETENTION",
            "objective": "MEAN_SUCCESSOR_FOCAL_EFFECTIVE_DAMAGE_DESC",
            "tie_break": "BEHAVIOR_KEY_ASC_THEN_CANDIDATE_ID_ASC",
        },
        "paired_support_rule": _paired_support_rule_v1(),
        "predecessor_program_frozen": True,
        "route_cooldown_schedule_frozen": True,
        "candidate_programs_frozen_before_seed_evaluation": True,
        "exact_paired_seed_coverage_required": True,
        "fixed_horizon_is_valid_evidence": True,
        "invalid_rows_deleted": False,
        "invalid_rows_imputed": False,
        "heldout_can_reselect": False,
    }


def build_d6_two_wave_selection_contract_v1(
    *,
    campaign_id: str,
    predecessor_wave_id: str,
    successor_wave_id: str,
    route_cooldown_schedule_id: str,
    retention_candidate: Mapping[str, Any],
    candidate_panel: Mapping[str, Any],
    selection_seed_pairs: Sequence[object],
    heldout_seed_pairs: Sequence[object],
    gate_gap_ms: int,
    successor_horizon_ms: int,
) -> JSONMap:
    """Preserve the frozen D6/D7 generator-panel contract of 256 searched programs."""

    try:
        panel = validate_d6_single_wave_candidate_panel_v1(candidate_panel)
    except (TypeError, ValueError) as error:
        raise OfflineRouteD6SelectionV1Error("invalid D6 candidate panel") from error
    if panel["candidate_budget"] != DEFAULT_CANDIDATE_BUDGET or len(
        panel["manifests"]
    ) != DEFAULT_CANDIDATE_BUDGET:
        raise OfflineRouteD6SelectionV1Error(
            "D6 selection requires exactly 256 searched candidates"
        )
    searched = [
        _searched_manifest({**row, "role": "SEARCHED"})
        for row in panel["manifests"]
    ]
    return _build_two_wave_selection_contract_v1(
        campaign_id=campaign_id,
        predecessor_wave_id=predecessor_wave_id,
        successor_wave_id=successor_wave_id,
        route_cooldown_schedule_id=route_cooldown_schedule_id,
        retention=_retention_manifest(retention_candidate),
        searched=searched,
        selection_seed_pairs=selection_seed_pairs,
        heldout_seed_pairs=heldout_seed_pairs,
        gate_gap_ms=gate_gap_ms,
        successor_horizon_ms=successor_horizon_ms,
        require_unique_behavior=False,
    )


def build_two_wave_selection_contract_from_manifests_v1(
    *,
    campaign_id: str,
    predecessor_wave_id: str,
    successor_wave_id: str,
    route_cooldown_schedule_id: str,
    retention_candidate: Mapping[str, Any],
    searched_candidate_manifests: Sequence[Mapping[str, Any]],
    selection_seed_pairs: Sequence[object],
    heldout_seed_pairs: Sequence[object],
    gate_gap_ms: int,
    successor_horizon_ms: int,
) -> JSONMap:
    """Freeze direct, behavior-distinct programs without a D6 panel generator."""

    if not isinstance(searched_candidate_manifests, Sequence) or isinstance(
        searched_candidate_manifests, (str, bytes, bytearray)
    ):
        raise OfflineRouteD6SelectionV1Error(
            "searched_candidate_manifests must be a sequence"
        )
    return _build_two_wave_selection_contract_v1(
        campaign_id=campaign_id,
        predecessor_wave_id=predecessor_wave_id,
        successor_wave_id=successor_wave_id,
        route_cooldown_schedule_id=route_cooldown_schedule_id,
        retention=_retention_manifest(retention_candidate),
        searched=[_searched_manifest(row) for row in searched_candidate_manifests],
        selection_seed_pairs=selection_seed_pairs,
        heldout_seed_pairs=heldout_seed_pairs,
        gate_gap_ms=gate_gap_ms,
        successor_horizon_ms=successor_horizon_ms,
        require_unique_behavior=True,
    )


def build_d6_two_wave_endpoint_row_v1(
    *,
    cohort: str,
    candidate_id: str,
    behavior_key: str,
    simulator_seed: int,
    teammate_seed: int,
    technical_valid: bool,
    replay_status: str,
    successor_cleared: bool | None,
    successor_residual_required_health_fraction: float | None,
    successor_focal_effective_damage: float | None,
    route_terminal_status: str,
    route_terminal_elapsed_ms: int,
    actual_predecessor_all_dead_ms: int | None,
    actual_gate_unlock_ms: int | None,
) -> JSONMap:
    """Build one retained terminal row, including invalid executions."""

    if cohort not in COHORTS:
        raise OfflineRouteD6SelectionV1Error("cohort must be selection or heldout")
    if not isinstance(technical_valid, bool):
        raise OfflineRouteD6SelectionV1Error("technical_valid must be boolean")
    status = _text(route_terminal_status, "route_terminal_status")
    if technical_valid:
        if not isinstance(successor_cleared, bool):
            raise OfflineRouteD6SelectionV1Error(
                "a technically valid row needs successor_cleared"
            )
        residual = _number(
            successor_residual_required_health_fraction,
            "successor_residual_required_health_fraction",
        )
        if residual < 0.0 or residual > 1.0:
            raise OfflineRouteD6SelectionV1Error(
                "successor residual required health fraction must be in [0, 1]"
            )
        focal = _number(
            successor_focal_effective_damage,
            "successor_focal_effective_damage",
        )
        if focal < 0.0:
            raise OfflineRouteD6SelectionV1Error(
                "successor focal effective damage must be nonnegative"
            )
        expected_status = SUCCESSOR_CLEAR if successor_cleared else FIXED_HORIZON
        if status != expected_status:
            raise OfflineRouteD6SelectionV1Error(
                "valid route terminal status disagrees with successor_cleared"
            )
    else:
        if any(
            value is not None
            for value in (
                successor_cleared,
                successor_residual_required_health_fraction,
                successor_focal_effective_damage,
            )
        ):
            raise OfflineRouteD6SelectionV1Error(
                "invalid rows retain no imputed successor metrics"
            )
        if status != TECHNICAL_INVALID:
            raise OfflineRouteD6SelectionV1Error(
                "invalid rows need TECHNICAL_INVALID terminal status"
            )
        residual = focal = None
    if actual_predecessor_all_dead_ms is None or actual_gate_unlock_ms is None:
        if technical_valid or not (
            actual_predecessor_all_dead_ms is None
            and actual_gate_unlock_ms is None
        ):
            raise OfflineRouteD6SelectionV1Error(
                "valid rows need both route boundary times; invalid rows may "
                "omit both but cannot partially impute them"
            )
        predecessor_dead = gate_unlock = None
    else:
        predecessor_dead = _nonnegative_int(
            actual_predecessor_all_dead_ms, "actual_predecessor_all_dead_ms"
        )
        gate_unlock = _nonnegative_int(
            actual_gate_unlock_ms, "actual_gate_unlock_ms"
        )
        if gate_unlock < predecessor_dead:
            raise OfflineRouteD6SelectionV1Error(
                "gate unlock cannot precede predecessor all-dead"
            )
    return {
        "schema": ROW_SCHEMA,
        "cohort": cohort,
        "candidate_id": _text(candidate_id, "candidate_id"),
        "behavior_key": _text(behavior_key, "behavior_key"),
        "simulator_seed": _nonnegative_int(simulator_seed, "simulator_seed"),
        "teammate_seed": _nonnegative_int(teammate_seed, "teammate_seed"),
        "technical_valid": technical_valid,
        "replay_status": _text(replay_status, "replay_status"),
        "successor_cleared": successor_cleared,
        "successor_residual_required_health_fraction": residual,
        "successor_focal_effective_damage": focal,
        "route_terminal": {
            "status": status,
            "elapsed_ms": _nonnegative_int(
                route_terminal_elapsed_ms, "route_terminal_elapsed_ms"
            ),
        },
        "actual_predecessor_all_dead_ms": predecessor_dead,
        "actual_gate_unlock_ms": gate_unlock,
        "invalid_row_deleted": False,
        "invalid_row_imputed": False,
    }


def _contract_parts(
    contract: Mapping[str, Any],
) -> tuple[str, list[JSONMap], dict[str, tuple[tuple[int, int], ...]], int, int, str]:
    if not isinstance(contract, Mapping) or contract.get("schema") != CONTRACT_SCHEMA:
        raise OfflineRouteD6SelectionV1Error("invalid D6 selection contract")
    manifests = contract.get("candidate_manifests")
    counts = contract.get("candidate_counts")
    if not isinstance(counts, Mapping):
        raise OfflineRouteD6SelectionV1Error("contract candidate counts are missing")
    searched_count = _positive_int(counts.get("searched"), "searched candidate count")
    if (
        not isinstance(manifests, list)
        or counts
        != {"retention": 1, "searched": searched_count, "total": searched_count + 1}
        or len(manifests) != searched_count + 1
    ):
        raise OfflineRouteD6SelectionV1Error("contract candidate panel drifted")
    normalized: list[JSONMap] = []
    for index, raw in enumerate(manifests):
        if not isinstance(raw, Mapping):
            raise OfflineRouteD6SelectionV1Error(
                f"candidate_manifests[{index}] must be a mapping"
            )
        candidate_id = _text(raw.get("candidate_id"), "candidate_id")
        behavior_key = _text(raw.get("behavior_key"), "behavior_key")
        role = raw.get("role")
        if role not in {"RETENTION", "SEARCHED"}:
            raise OfflineRouteD6SelectionV1Error("candidate role drifted")
        try:
            program = route_wave_program_from_dict_v1(raw.get("program"))
        except (TypeError, ValueError) as error:
            raise OfflineRouteD6SelectionV1Error(
                f"candidate {candidate_id!r} has an invalid program"
            ) from error
        if route_wave_behavior_key_v1(program) != behavior_key:
            raise OfflineRouteD6SelectionV1Error(
                f"candidate {candidate_id!r} behavior drifted"
            )
        normalized.append(deepcopy(dict(raw)))
    ids = [row["candidate_id"] for row in normalized]
    if len(ids) != len(set(ids)):
        raise OfflineRouteD6SelectionV1Error("contract candidate IDs repeat")
    retention_id = _text(
        contract.get("retention_candidate_id"), "retention_candidate_id"
    )
    if sum(row["role"] == "RETENTION" for row in normalized) != 1 or next(
        row for row in normalized if row["role"] == "RETENTION"
    )["candidate_id"] != retention_id:
        raise OfflineRouteD6SelectionV1Error("contract retention candidate drifted")
    raw_cohorts = contract.get("paired_seed_cohorts")
    if not isinstance(raw_cohorts, Mapping) or set(raw_cohorts) != set(COHORTS):
        raise OfflineRouteD6SelectionV1Error("contract seed cohorts drifted")
    cohorts = {
        cohort: _seed_pairs(raw_cohorts[cohort], f"contract.{cohort}")
        for cohort in COHORTS
    }
    _disjoint_components(cohorts[SELECTION], cohorts[HELDOUT])
    route = contract.get("route")
    if not isinstance(route, Mapping):
        raise OfflineRouteD6SelectionV1Error("contract route is missing")
    gap = _nonnegative_int(route.get("gate_gap_ms"), "gate_gap_ms")
    horizon = _positive_int(route.get("successor_horizon_ms"), "successor_horizon_ms")
    expected = {
        "predecessor_program_frozen": True,
        "route_cooldown_schedule_frozen": True,
        "candidate_programs_frozen_before_seed_evaluation": True,
        "exact_paired_seed_coverage_required": True,
        "fixed_horizon_is_valid_evidence": True,
        "invalid_rows_deleted": False,
        "invalid_rows_imputed": False,
        "heldout_can_reselect": False,
    }
    if any(contract.get(key) is not value for key, value in expected.items()):
        raise OfflineRouteD6SelectionV1Error("contract evidence flags drifted")
    predecessor_wave_id = _text(
        route.get("predecessor_wave_id"), "predecessor_wave_id"
    )
    successor_wave_id = _text(
        route.get("successor_wave_id"), "successor_wave_id"
    )
    if predecessor_wave_id == successor_wave_id:
        raise OfflineRouteD6SelectionV1Error("contract route waves must differ")
    _text(
        contract.get("route_cooldown_schedule_id"),
        "route_cooldown_schedule_id",
    )
    if contract.get("selection_rule") != {
        "gate_1": "SUCCESSOR_COMPLETION_RATE_GTE_RETENTION",
        "gate_2": "MEAN_SUCCESSOR_RESIDUAL_REQUIRED_HEALTH_LTE_RETENTION",
        "objective": "MEAN_SUCCESSOR_FOCAL_EFFECTIVE_DAMAGE_DESC",
        "tie_break": "BEHAVIOR_KEY_ASC_THEN_CANDIDATE_ID_ASC",
    }:
        raise OfflineRouteD6SelectionV1Error("contract selection rule drifted")
    paired_rule = contract.get("paired_support_rule")
    if paired_rule is not None and paired_rule != _paired_support_rule_v1():
        raise OfflineRouteD6SelectionV1Error("contract paired support rule drifted")
    return (
        _text(contract.get("campaign_id"), "campaign_id"),
        normalized,
        cohorts,
        gap,
        horizon,
        retention_id,
    )


def _validated_rows(
    *,
    rows: Sequence[Mapping[str, Any]],
    cohort: str,
    manifests: Sequence[JSONMap],
    seed_pairs: Sequence[tuple[int, int]],
    gate_gap_ms: int,
    successor_horizon_ms: int,
) -> list[JSONMap]:
    if not isinstance(rows, Sequence) or isinstance(
        rows, (str, bytes, bytearray)
    ):
        raise OfflineRouteD6SelectionV1Error("rows must be a sequence")
    manifest_by_id = {row["candidate_id"]: row for row in manifests}
    expected_pairs = set(seed_pairs)
    copied: list[JSONMap] = []
    seen: set[tuple[str, int, int]] = set()
    for raw in rows:
        if not isinstance(raw, Mapping) or raw.get("schema") != ROW_SCHEMA:
            raise OfflineRouteD6SelectionV1Error("evaluation row has wrong schema")
        row = build_d6_two_wave_endpoint_row_v1(
            cohort=raw.get("cohort"),
            candidate_id=raw.get("candidate_id"),
            behavior_key=raw.get("behavior_key"),
            simulator_seed=raw.get("simulator_seed"),
            teammate_seed=raw.get("teammate_seed"),
            technical_valid=raw.get("technical_valid"),
            replay_status=raw.get("replay_status"),
            successor_cleared=raw.get("successor_cleared"),
            successor_residual_required_health_fraction=raw.get(
                "successor_residual_required_health_fraction"
            ),
            successor_focal_effective_damage=raw.get(
                "successor_focal_effective_damage"
            ),
            route_terminal_status=(raw.get("route_terminal") or {}).get("status"),
            route_terminal_elapsed_ms=(raw.get("route_terminal") or {}).get(
                "elapsed_ms"
            ),
            actual_predecessor_all_dead_ms=raw.get(
                "actual_predecessor_all_dead_ms"
            ),
            actual_gate_unlock_ms=raw.get("actual_gate_unlock_ms"),
        )
        if row["cohort"] != cohort:
            raise OfflineRouteD6SelectionV1Error(f"{cohort} rows required")
        candidate_id = row["candidate_id"]
        if candidate_id not in manifest_by_id:
            raise OfflineRouteD6SelectionV1Error(
                f"row names unknown candidate {candidate_id!r}"
            )
        if row["behavior_key"] != manifest_by_id[candidate_id]["behavior_key"]:
            raise OfflineRouteD6SelectionV1Error("row behavior_key drifted")
        pair = (row["simulator_seed"], row["teammate_seed"])
        if pair not in expected_pairs:
            raise OfflineRouteD6SelectionV1Error("row is outside frozen cohort")
        key = (candidate_id, *pair)
        if key in seen:
            raise OfflineRouteD6SelectionV1Error("candidate repeats a paired seed")
        seen.add(key)
        predecessor_dead = row["actual_predecessor_all_dead_ms"]
        gate_unlock = row["actual_gate_unlock_ms"]
        if predecessor_dead is not None:
            if gate_unlock != predecessor_dead + gate_gap_ms:
                raise OfflineRouteD6SelectionV1Error(
                    "gate unlock does not equal actual predecessor all-dead plus frozen gap"
                )
            if row["technical_valid"]:
                terminal_elapsed = row["route_terminal"]["elapsed_ms"]
                successor_deadline = gate_unlock + successor_horizon_ms
                if row["successor_cleared"]:
                    if not gate_unlock <= terminal_elapsed <= successor_deadline:
                        raise OfflineRouteD6SelectionV1Error(
                            "successor clear lies outside its frozen relative horizon"
                        )
                elif terminal_elapsed != successor_deadline:
                    raise OfflineRouteD6SelectionV1Error(
                        "fixed-horizon endpoint is not gate unlock plus successor horizon"
                    )
        copied.append(row)
    expected = {
        (manifest["candidate_id"], *pair)
        for manifest in manifests
        for pair in seed_pairs
    }
    if seen != expected:
        raise OfflineRouteD6SelectionV1Error("exact paired seed coverage is required")

    by_pair: dict[tuple[int, int], set[tuple[int, int]]] = defaultdict(set)
    for row in copied:
        if not row["technical_valid"]:
            continue
        by_pair[(row["simulator_seed"], row["teammate_seed"])].add(
            (
                row["actual_predecessor_all_dead_ms"],
                row["actual_gate_unlock_ms"],
            )
        )
    if any(len(values) != 1 for values in by_pair.values()):
        raise OfflineRouteD6SelectionV1Error(
            "candidate contaminated predecessor death or gate-unlock timing"
        )
    return copied


def _summaries(
    manifests: Sequence[JSONMap], rows: Sequence[JSONMap]
) -> list[JSONMap]:
    grouped: dict[str, list[JSONMap]] = defaultdict(list)
    for row in rows:
        grouped[row["candidate_id"]].append(row)
    result: list[JSONMap] = []
    for manifest in manifests:
        candidate_rows = grouped[manifest["candidate_id"]]
        valid = [row for row in candidate_rows if row["technical_valid"]]
        all_valid = len(valid) == len(candidate_rows)
        result.append(
            {
                "candidate_id": manifest["candidate_id"],
                "behavior_key": manifest["behavior_key"],
                "role": manifest["role"],
                "required_seed_pair_count": len(candidate_rows),
                "technical_valid_seed_count": len(valid),
                "technical_invalid_seed_count": len(candidate_rows) - len(valid),
                "all_seed_endpoints_technically_valid": all_valid,
                "successor_clear_count": (
                    sum(row["successor_cleared"] is True for row in valid)
                    if all_valid
                    else None
                ),
                "successor_completion_rate": (
                    sum(row["successor_cleared"] is True for row in valid)
                    / len(valid)
                    if all_valid
                    else None
                ),
                "mean_successor_residual_required_health_fraction": (
                    float(
                        statistics.fmean(
                            row["successor_residual_required_health_fraction"]
                            for row in valid
                        )
                    )
                    if all_valid
                    else None
                ),
                "mean_successor_focal_effective_damage": (
                    float(
                        statistics.fmean(
                            row["successor_focal_effective_damage"] for row in valid
                        )
                    )
                    if all_valid
                    else None
                ),
                "route_terminals": [
                    {
                        "simulator_seed": row["simulator_seed"],
                        "teammate_seed": row["teammate_seed"],
                        "technical_valid": row["technical_valid"],
                        "replay_status": row["replay_status"],
                        "successor_cleared": row["successor_cleared"],
                        "route_terminal": deepcopy(row["route_terminal"]),
                        "actual_predecessor_all_dead_ms": row[
                            "actual_predecessor_all_dead_ms"
                        ],
                        "actual_gate_unlock_ms": row["actual_gate_unlock_ms"],
                    }
                    for row in sorted(
                        candidate_rows,
                        key=lambda item: (
                            item["simulator_seed"], item["teammate_seed"]
                        ),
                    )
                ],
                "paired_seed_endpoints": [
                    {
                        "simulator_seed": row["simulator_seed"],
                        "teammate_seed": row["teammate_seed"],
                        "technical_valid": row["technical_valid"],
                        "successor_cleared": row["successor_cleared"],
                        "successor_residual_required_health_fraction": row[
                            "successor_residual_required_health_fraction"
                        ],
                        "successor_focal_effective_damage": row[
                            "successor_focal_effective_damage"
                        ],
                    }
                    for row in sorted(
                        candidate_rows,
                        key=lambda item: (
                            item["simulator_seed"], item["teammate_seed"]
                        ),
                    )
                ],
                "invalid_rows_deleted": False,
                "invalid_rows_imputed": False,
            }
        )
    return result


def _exact_one_sided_sign_tail_v1(*, wins: int, losses: int) -> float | None:
    decisive = wins + losses
    if decisive == 0:
        return None
    return float(
        sum(math.comb(decisive, count) for count in range(wins, decisive + 1))
        / (2**decisive)
    )


def _paired_support_v1(candidate: JSONMap, retention: JSONMap) -> JSONMap:
    candidate_by_seed = {
        (row["simulator_seed"], row["teammate_seed"]): row
        for row in candidate["paired_seed_endpoints"]
    }
    retention_by_seed = {
        (row["simulator_seed"], row["teammate_seed"]): row
        for row in retention["paired_seed_endpoints"]
    }
    if set(candidate_by_seed) != set(retention_by_seed):
        raise OfflineRouteD6SelectionV1Error(
            "candidate and retention paired endpoint coverage differs"
        )
    if not candidate["all_seed_endpoints_technically_valid"]:
        return {
            "rule": _paired_support_rule_v1(),
            "seed_pair_count": len(candidate_by_seed),
            "paired_win_count": None,
            "paired_tie_count": None,
            "paired_loss_count": None,
            "decisive_pair_count": None,
            "one_sided_exact_sign_pvalue": None,
            "gate_passed": False,
            "ineligible_reason": "TECHNICAL_INVALID_ROW_RETAINED",
            "per_seed_deltas": [],
        }

    eps = PAIRED_DELTA_EPSILON
    comparisons: list[JSONMap] = []
    counts = {"WIN": 0, "TIE": 0, "LOSS": 0}
    for pair in sorted(candidate_by_seed):
        row = candidate_by_seed[pair]
        baseline = retention_by_seed[pair]
        if not baseline["technical_valid"]:
            raise OfflineRouteD6SelectionV1Error(
                "retention has a technical-invalid paired endpoint"
            )
        completion_delta = int(row["successor_cleared"]) - int(
            baseline["successor_cleared"]
        )
        residual_delta = (
            row["successor_residual_required_health_fraction"]
            - baseline["successor_residual_required_health_fraction"]
        )
        focal_delta = (
            row["successor_focal_effective_damage"]
            - baseline["successor_focal_effective_damage"]
        )
        completion_not_worse = completion_delta >= 0
        residual_not_worse = residual_delta <= eps
        if not completion_not_worse or not residual_not_worse or focal_delta < -eps:
            outcome = "LOSS"
        elif focal_delta > eps:
            outcome = "WIN"
        else:
            outcome = "TIE"
        counts[outcome] += 1
        comparisons.append(
            {
                "simulator_seed": pair[0],
                "teammate_seed": pair[1],
                "successor_completion_delta": completion_delta,
                "successor_residual_required_health_fraction_delta": residual_delta,
                "successor_focal_effective_damage_delta": focal_delta,
                "completion_not_worse": completion_not_worse,
                "residual_not_worse": residual_not_worse,
                "outcome": outcome,
            }
        )
    pvalue = _exact_one_sided_sign_tail_v1(
        wins=counts["WIN"], losses=counts["LOSS"]
    )
    gate_passed = pvalue is not None and pvalue <= PAIRED_SUPPORT_ALPHA
    return {
        "rule": _paired_support_rule_v1(),
        "seed_pair_count": len(comparisons),
        "paired_win_count": counts["WIN"],
        "paired_tie_count": counts["TIE"],
        "paired_loss_count": counts["LOSS"],
        "decisive_pair_count": counts["WIN"] + counts["LOSS"],
        "one_sided_exact_sign_pvalue": pvalue,
        "gate_passed": gate_passed,
        "ineligible_reason": None if gate_passed else "INSUFFICIENT_PAIRED_SUPPORT",
        "per_seed_deltas": comparisons,
    }


def _compare(
    candidate: JSONMap, retention: JSONMap, *, retention_reference: bool = False
) -> JSONMap:
    paired_support = _paired_support_v1(candidate, retention)
    if not candidate["all_seed_endpoints_technically_valid"]:
        return {
            "completion_gate_passed": False,
            "residual_health_gate_passed": False,
            "objective_gate_passed": False,
            "feasible_vs_retention": False,
            "paired_support": paired_support,
            "paired_support_gate_passed": False,
            "eligible_for_heldout_nomination": False,
            "ineligible_reason": "TECHNICAL_INVALID_ROW_RETAINED",
        }
    completion_delta = (
        candidate["successor_completion_rate"]
        - retention["successor_completion_rate"]
    )
    residual_delta = (
        candidate["mean_successor_residual_required_health_fraction"]
        - retention["mean_successor_residual_required_health_fraction"]
    )
    focal_delta = (
        candidate["mean_successor_focal_effective_damage"]
        - retention["mean_successor_focal_effective_damage"]
    )
    eps = PAIRED_DELTA_EPSILON
    feasible = completion_delta >= -eps and residual_delta <= eps
    objective_passed = focal_delta > eps
    support_passed = paired_support["gate_passed"]
    eligible = retention_reference or (
        feasible and support_passed and objective_passed
    )
    return {
        "successor_completion_rate_delta_vs_retention": completion_delta,
        "mean_successor_residual_health_fraction_delta_vs_retention": residual_delta,
        "mean_successor_focal_effective_damage_delta_vs_retention": focal_delta,
        "completion_gate_passed": completion_delta >= -eps,
        "residual_health_gate_passed": residual_delta <= eps,
        "objective_gate_passed": objective_passed,
        "feasible_vs_retention": feasible,
        "paired_support": paired_support,
        "paired_support_gate_passed": support_passed,
        "eligible_for_heldout_nomination": eligible,
        "ineligible_reason": (
            None
            if eligible
            else (
                "AGGREGATE_SAFETY_GATE_FAILED"
                if not feasible
                else (
                    "INSUFFICIENT_PAIRED_SUPPORT"
                    if not support_passed
                    else "MEAN_FOCAL_OBJECTIVE_NOT_STRICTLY_IMPROVED"
                )
            )
        ),
    }


def select_d6_successor_candidate_v1(
    *, contract: Mapping[str, Any], selection_rows: Sequence[Mapping[str, Any]]
) -> JSONMap:
    """Select one successor program without reading the frozen heldout cohort."""

    campaign, manifests, cohorts, gap, horizon, retention_id = _contract_parts(contract)
    rows = _validated_rows(
        rows=selection_rows,
        cohort=SELECTION,
        manifests=manifests,
        seed_pairs=cohorts[SELECTION],
        gate_gap_ms=gap,
        successor_horizon_ms=horizon,
    )
    summaries = _summaries(manifests, rows)
    by_id = {row["candidate_id"]: row for row in summaries}
    retention = by_id[retention_id]
    if not retention["all_seed_endpoints_technically_valid"]:
        raise OfflineRouteD6SelectionV1Error(
            "retention has a technical-invalid row; selection cannot be adjudicated"
        )
    compared: list[JSONMap] = []
    for summary in summaries:
        row = deepcopy(summary)
        row["comparison_vs_retention"] = _compare(
            summary,
            retention,
            retention_reference=summary["candidate_id"] == retention_id,
        )
        compared.append(row)
    nomination_eligible = [
        row
        for row in compared
        if row["comparison_vs_retention"]["eligible_for_heldout_nomination"]
    ]
    winner = min(
        nomination_eligible,
        key=lambda row: (
            -row["mean_successor_focal_effective_damage"],
            row["behavior_key"],
            row["candidate_id"],
        ),
    )
    manifest_by_id = {row["candidate_id"]: row for row in manifests}
    searched_advanced = winner["candidate_id"] != retention_id
    return {
        "schema": SELECTION_SCHEMA,
        "campaign_id": campaign,
        "status": (
            "ONE_D6_SUCCESSOR_CANDIDATE_FROZEN_FOR_HELDOUT"
            if searched_advanced
            else "D6_SELECTION_RETAINED_BASELINE_NO_SUPPORTED_IMPROVEMENT"
        ),
        "nomination_decision": (
            "SEARCHED_CANDIDATE_FROZEN_FOR_HELDOUT"
            if searched_advanced
            else "RETENTION_FROZEN_NO_SEARCHED_CANDIDATE_PASSING_ALL_GATES"
        ),
        "paired_support_rule": _paired_support_rule_v1(),
        "frozen_candidate": deepcopy(manifest_by_id[winner["candidate_id"]]),
        "selection_score": deepcopy(winner),
        "retention_score": deepcopy(
            next(row for row in compared if row["candidate_id"] == retention_id)
        ),
        "candidate_summaries": compared,
        "aggregate_feasible_candidate_ids": [
            row["candidate_id"]
            for row in sorted(
                (
                    row
                    for row in compared
                    if row["comparison_vs_retention"]["feasible_vs_retention"]
                ),
                key=lambda item: (
                    -item["mean_successor_focal_effective_damage"],
                    item["behavior_key"],
                    item["candidate_id"],
                ),
            )
        ],
        # Retained as the legacy aggregate-gate view; paired support is the
        # additional requirement for nomination below.
        "feasible_candidate_ids": [
            row["candidate_id"]
            for row in sorted(
                (
                    row
                    for row in compared
                    if row["comparison_vs_retention"]["feasible_vs_retention"]
                ),
                key=lambda item: (
                    -item["mean_successor_focal_effective_damage"],
                    item["behavior_key"],
                    item["candidate_id"],
                ),
            )
        ],
        "paired_support_nomination_eligible_candidate_ids": [
            row["candidate_id"]
            for row in sorted(
                nomination_eligible,
                key=lambda item: (
                    -item["mean_successor_focal_effective_damage"],
                    item["behavior_key"],
                    item["candidate_id"],
                ),
            )
        ],
        "selection_seed_pair_count": len(cohorts[SELECTION]),
        "heldout_rows_consumed": 0,
        "heldout_can_reselect": False,
        "invalid_rows_deleted": False,
        "invalid_rows_imputed": False,
    }


def evaluate_d6_frozen_candidate_heldout_v1(
    *,
    contract: Mapping[str, Any],
    selection_receipt: Mapping[str, Any],
    heldout_rows: Sequence[Mapping[str, Any]],
) -> JSONMap:
    """Report frozen winner versus retention; heldout cannot change the winner."""

    campaign, manifests, cohorts, gap, horizon, retention_id = _contract_parts(contract)
    if (
        not isinstance(selection_receipt, Mapping)
        or selection_receipt.get("schema") != SELECTION_SCHEMA
        or selection_receipt.get("campaign_id") != campaign
        or selection_receipt.get("status")
        not in {
            "ONE_D6_SUCCESSOR_CANDIDATE_FROZEN_FOR_HELDOUT",
            "D6_SELECTION_RETAINED_BASELINE_NO_SUPPORTED_IMPROVEMENT",
        }
        or selection_receipt.get("heldout_rows_consumed") != 0
        or selection_receipt.get("heldout_can_reselect") is not False
    ):
        raise OfflineRouteD6SelectionV1Error("invalid selection receipt")
    frozen = selection_receipt.get("frozen_candidate")
    if not isinstance(frozen, Mapping):
        raise OfflineRouteD6SelectionV1Error("selection receipt lacks frozen candidate")
    frozen_id = _text(frozen.get("candidate_id"), "frozen candidate_id")
    manifest_by_id = {row["candidate_id"]: row for row in manifests}
    if frozen_id not in manifest_by_id or dict(frozen) != manifest_by_id[frozen_id]:
        raise OfflineRouteD6SelectionV1Error("frozen candidate differs from contract")
    allowed_ids = {retention_id, frozen_id}
    heldout_manifests = [
        row for row in manifests if row["candidate_id"] in allowed_ids
    ]
    rows = _validated_rows(
        rows=heldout_rows,
        cohort=HELDOUT,
        manifests=heldout_manifests,
        seed_pairs=cohorts[HELDOUT],
        gate_gap_ms=gap,
        successor_horizon_ms=horizon,
    )
    summaries = _summaries(heldout_manifests, rows)
    by_id = {row["candidate_id"]: row for row in summaries}
    retention = by_id[retention_id]
    frozen_summary = by_id[frozen_id]
    comparison = (
        _compare(
            frozen_summary,
            retention,
            retention_reference=frozen_id == retention_id,
        )
        if retention["all_seed_endpoints_technically_valid"]
        else {
            "completion_gate_passed": False,
            "residual_health_gate_passed": False,
            "objective_gate_passed": False,
            "feasible_vs_retention": False,
            "paired_support": None,
            "paired_support_gate_passed": False,
            "eligible_for_heldout_nomination": False,
            "ineligible_reason": "TECHNICAL_INVALID_RETENTION_ROW_RETAINED",
        }
    )
    promoted = (
        frozen_id != retention_id
        and comparison["feasible_vs_retention"]
        and comparison["paired_support_gate_passed"]
        and comparison["objective_gate_passed"]
    )
    return {
        "schema": HELDOUT_SCHEMA,
        "campaign_id": campaign,
        "status": (
            "FROZEN_D6_SUCCESSOR_PROMOTED"
            if promoted
            else "FROZEN_D6_SUCCESSOR_NOT_PROMOTED"
        ),
        "promotion_decision": "PROMOTED" if promoted else "NOT_PROMOTED",
        "paired_support_rule": _paired_support_rule_v1(),
        "frozen_candidate": deepcopy(manifest_by_id[frozen_id]),
        "frozen_candidate_score": deepcopy(frozen_summary),
        "retention_score": deepcopy(retention),
        "comparison_vs_retention": comparison,
        "heldout_seed_pair_count": len(cohorts[HELDOUT]),
        "selection_reopened": False,
        "heldout_can_reselect": False,
        "invalid_rows_deleted": False,
        "invalid_rows_imputed": False,
    }


__all__ = (
    "FIXED_HORIZON",
    "HELDOUT",
    "HELDOUT_SCHEMA",
    "OfflineRouteD6SelectionV1Error",
    "ROW_SCHEMA",
    "SELECTION",
    "SELECTION_SCHEMA",
    "SUCCESSOR_CLEAR",
    "TECHNICAL_INVALID",
    "build_d6_two_wave_endpoint_row_v1",
    "build_d6_two_wave_selection_contract_v1",
    "build_two_wave_selection_contract_from_manifests_v1",
    "evaluate_d6_frozen_candidate_heldout_v1",
    "select_d6_successor_candidate_v1",
)
