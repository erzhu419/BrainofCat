"""Restore one compact D6 route authority into executable runtime objects.

The authority is built once beside the large Stage-5 partition.  Seed shards
must not reopen that partition or regenerate candidates; they restore the
native target environment and substitute only the already-frozen successor
program selected for the lane.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from typing import Any, Mapping

from .chronicle_external_teammate_response_model_v1 import (
    ACTOR_LIFECYCLE_SCHEMA,
    DynamicTeamActorLifecycleConfigV1,
    DynamicTeamActorWavePhaseV1,
    DynamicTeamRuntimeV1,
)
from .offline_route_cooldown_opportunity_v1 import (
    offline_route_cooldown_resource_from_dict_v1,
)
from .offline_route_native_case_v1 import (
    DEPENDENT_GATE_CAPABILITY_V1,
    CompiledResponsiveRouteNativeCaseV1,
    DependentRouteWaveStartV1,
)
from .offline_route_program_v1 import (
    ROUTE_PROGRAM_SCHEMA,
    FrozenResponsiveRouteCellV1,
    FrozenResponsiveRouteProgramV1,
    route_wave_behavior_key_v1,
    route_wave_program_from_dict_v1,
)
from .offline_wave_policy_v1 import (
    RUNTIME_BINDING_SCHEMA,
    OfflineWaveRuntimeBindingV1,
)
from .sim_bridge import ActionRef
from .sim_bridge_dynamic_v4 import (
    dynamic_target_semantics_config_from_wire_v4,
)
from .sim_bridge_dynamic_v6 import (
    ROUTE_DEATH_GATE_SCHEMA_V1,
    RouteDeathGateConfigV1,
    RouteDeathGateV1,
)
from .upper_kara_resolved_dynamic_v4_adapter_v1 import (
    ResolvedDynamicTargetIndexV1,
)
from .upper_kara_responsive_incantagos_case_v1 import (
    CompiledResponsiveIncantagosCaseV1,
)


JSONMap = dict[str, Any]
NATIVE_CASE_SCHEMA = (
    "development_d900_route_d6_authority_builder/v1/native_route_case"
)
NATIVE_CASE_STATUS = "EXECUTION_READY_DEVELOPMENT_ONLY"


class OfflineRouteAuthorityRuntimeV1Error(ValueError):
    """A compact route authority is incomplete or internally inconsistent."""


def _mapping(value: object, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise OfflineRouteAuthorityRuntimeV1Error(f"{label} must be an object")
    return value


def _array(value: object, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise OfflineRouteAuthorityRuntimeV1Error(f"{label} must be an array")
    return value


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise OfflineRouteAuthorityRuntimeV1Error(
            f"{label} must be nonempty text"
        )
    return value.strip()


def _nonnegative_int(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise OfflineRouteAuthorityRuntimeV1Error(
            f"{label} must be a nonnegative integer"
        )
    return value


def _positive_int(value: object, label: str) -> int:
    result = _nonnegative_int(value, label)
    if result == 0:
        raise OfflineRouteAuthorityRuntimeV1Error(f"{label} must be positive")
    return result


def _runtime_binding_from_wire_v1(value: object) -> OfflineWaveRuntimeBindingV1:
    raw = _mapping(value, "route runtime binding")
    expected = {
        "schema",
        "runtime_wave_id",
        "source_target_guids",
        "target_indexes",
        "target_bindings",
    }
    if set(raw) != expected or raw.get("schema") != RUNTIME_BINDING_SCHEMA:
        raise OfflineRouteAuthorityRuntimeV1Error(
            "route runtime binding field set or schema differs"
        )
    guids = tuple(
        _text(row, "source_target_guid")
        for row in _array(raw.get("source_target_guids"), "source_target_guids")
    )
    indexes = tuple(
        _nonnegative_int(row, "target_index")
        for row in _array(raw.get("target_indexes"), "target_indexes")
    )
    binding = OfflineWaveRuntimeBindingV1(
        runtime_wave_id=_text(raw.get("runtime_wave_id"), "runtime_wave_id"),
        source_target_guids=guids,
        target_indexes=indexes,
    )
    if raw.get("target_bindings") != binding.to_dict()["target_bindings"]:
        raise OfflineRouteAuthorityRuntimeV1Error(
            "route runtime target_bindings differ from their compact arrays"
        )
    return binding


def _route_program_from_wire_v1(
    value: object,
) -> FrozenResponsiveRouteProgramV1:
    raw = _mapping(value, "route template")
    expected = {
        "schema",
        "route_program_id",
        "source_refs",
        "cells",
        "route_owned_action_refs",
        "cooldown_resources",
        "contract",
    }
    if set(raw) != expected or raw.get("schema") != ROUTE_PROGRAM_SCHEMA:
        raise OfflineRouteAuthorityRuntimeV1Error(
            "route template field set or schema differs"
        )
    contract = raw.get("contract")
    if contract != {
        "one_native_session_per_seed": True,
        "one_independent_program_per_wave": True,
        "cat_fallback_allowed": False,
        "future_wave_fields_visible": False,
        "wave_completion_from_visible_target_death_only": True,
        "route_resource_has_single_owner": True,
        "seed_indexed_program_shape_allowed": False,
    }:
        raise OfflineRouteAuthorityRuntimeV1Error(
            "route template execution contract differs"
        )
    cells: list[FrozenResponsiveRouteCellV1] = []
    for index, value in enumerate(_array(raw.get("cells"), "route cells")):
        cell = _mapping(value, f"route cell {index}")
        if set(cell) != {"wave_id", "searched_program", "runtime_binding"}:
            raise OfflineRouteAuthorityRuntimeV1Error(
                f"route cell {index} field set differs"
            )
        cells.append(
            FrozenResponsiveRouteCellV1(
                wave_id=_text(cell.get("wave_id"), "wave_id"),
                searched_program=route_wave_program_from_dict_v1(
                    _mapping(cell.get("searched_program"), "searched_program")
                ),
                runtime_binding=_runtime_binding_from_wire_v1(
                    cell.get("runtime_binding")
                ),
            )
        )
    try:
        owned = tuple(
            ActionRef.from_wire(_mapping(row, "route-owned action"))
            for row in _array(
                raw.get("route_owned_action_refs"), "route_owned_action_refs"
            )
        )
    except (TypeError, ValueError) as error:
        raise OfflineRouteAuthorityRuntimeV1Error(
            f"invalid route-owned action: {error}"
        ) from error
    resources = tuple(
        offline_route_cooldown_resource_from_dict_v1(row)
        for row in _array(raw.get("cooldown_resources"), "cooldown_resources")
    )
    return FrozenResponsiveRouteProgramV1(
        route_program_id=_text(
            raw.get("route_program_id"), "route_program_id"
        ),
        source_refs=tuple(
            _text(row, "source_ref")
            for row in _array(raw.get("source_refs"), "source_refs")
        ),
        cells=tuple(cells),
        route_owned_action_refs=owned,
        cooldown_resources=resources,
    )


def _actor_lifecycle_from_wire_v1(
    value: object,
) -> DynamicTeamActorLifecycleConfigV1:
    raw = _mapping(value, "actor lifecycle")
    if set(raw) != {
        "schema",
        "transition_source",
        "gap_actor_whitelist",
        "wave_phases",
    } or (
        raw.get("schema") != ACTOR_LIFECYCLE_SCHEMA
        or raw.get("transition_source") != "LIVE_ROUTE_DEATH_GATE_STATE"
        or raw.get("gap_actor_whitelist") != []
    ):
        raise OfflineRouteAuthorityRuntimeV1Error(
            "actor lifecycle schema or transition contract differs"
        )
    phases = []
    for index, value in enumerate(
        _array(raw.get("wave_phases"), "actor wave phases")
    ):
        phase = _mapping(value, f"actor wave phase {index}")
        if set(phase) != {"phase_index", "wave_id", "actor_guids"}:
            raise OfflineRouteAuthorityRuntimeV1Error(
                f"actor wave phase {index} field set differs"
            )
        phases.append(
            DynamicTeamActorWavePhaseV1(
                phase_index=_nonnegative_int(
                    phase.get("phase_index"), "phase_index"
                ),
                wave_id=_text(phase.get("wave_id"), "wave_id"),
                actor_guids=tuple(
                    _text(row, "actor_guid")
                    for row in _array(
                        phase.get("actor_guids"), "actor_guids"
                    )
                ),
            )
        )
    return DynamicTeamActorLifecycleConfigV1(wave_phases=tuple(phases))


def _route_gates_from_wire_v1(value: object) -> RouteDeathGateConfigV1:
    raw = _mapping(value, "route gates")
    if raw.get("schema") != ROUTE_DEATH_GATE_SCHEMA_V1 or set(raw) - {
        "schema",
        "gates",
        "initial_fresh_pull",
    }:
        raise OfflineRouteAuthorityRuntimeV1Error(
            "route gate schema or field set differs"
        )
    initial = raw.get("initial_fresh_pull", False)
    if not isinstance(initial, bool):
        raise OfflineRouteAuthorityRuntimeV1Error(
            "initial_fresh_pull must be boolean"
        )
    gates: list[RouteDeathGateV1] = []
    for index, value in enumerate(_array(raw.get("gates"), "route gates")):
        gate = _mapping(value, f"route gate {index}")
        required = {
            "gate_index",
            "predecessor_target_indexes",
            "unlock_target_indexes",
            "gap_ms",
        }
        if not required.issubset(gate) or set(gate) - required - {
            "successor_horizon_ms",
            "successor_fresh_pull",
        }:
            raise OfflineRouteAuthorityRuntimeV1Error(
                f"route gate {index} field set differs"
            )
        successor_fresh_pull = gate.get("successor_fresh_pull", False)
        if not isinstance(successor_fresh_pull, bool):
            raise OfflineRouteAuthorityRuntimeV1Error(
                "successor_fresh_pull must be boolean"
            )
        horizon = gate.get("successor_horizon_ms")
        gates.append(
            RouteDeathGateV1(
                gate_index=_nonnegative_int(gate.get("gate_index"), "gate_index"),
                predecessor_target_indexes=tuple(
                    _nonnegative_int(row, "predecessor_target_index")
                    for row in _array(
                        gate.get("predecessor_target_indexes"),
                        "predecessor_target_indexes",
                    )
                ),
                unlock_target_indexes=tuple(
                    _nonnegative_int(row, "unlock_target_index")
                    for row in _array(
                        gate.get("unlock_target_indexes"),
                        "unlock_target_indexes",
                    )
                ),
                gap_ms=_nonnegative_int(gate.get("gap_ms"), "gap_ms"),
                successor_horizon_ms=(
                    None
                    if horizon is None
                    else _positive_int(horizon, "successor_horizon_ms")
                ),
                successor_fresh_pull=successor_fresh_pull,
            )
        )
    return RouteDeathGateConfigV1(
        gates=tuple(gates), initial_fresh_pull=initial
    )


def _dependent_gate_from_wire_v1(
    value: object,
) -> DependentRouteWaveStartV1:
    raw = _mapping(value, "dependent wave start")
    required = {
        "trigger",
        "predecessor_wave_id",
        "predecessor_target_indexes",
        "successor_wave_id",
        "successor_target_indexes",
        "observed_gap_after_all_dead_ms",
        "runtime_unlock_formula",
        "source_absolute_start_ms_descriptive_only",
        "required_native_capability",
    }
    if set(raw) != required or (
        raw.get("trigger")
        != "ALL_PREDECESSOR_TARGETS_DEAD_PLUS_OBSERVED_GAP"
        or raw.get("required_native_capability")
        != DEPENDENT_GATE_CAPABILITY_V1
    ):
        raise OfflineRouteAuthorityRuntimeV1Error(
            "dependent wave start contract differs"
        )
    return DependentRouteWaveStartV1(
        predecessor_wave_id=_text(
            raw.get("predecessor_wave_id"), "predecessor_wave_id"
        ),
        predecessor_target_indexes=tuple(
            _nonnegative_int(row, "predecessor_target_index")
            for row in _array(
                raw.get("predecessor_target_indexes"),
                "predecessor_target_indexes",
            )
        ),
        successor_wave_id=_text(
            raw.get("successor_wave_id"), "successor_wave_id"
        ),
        successor_target_indexes=tuple(
            _nonnegative_int(row, "successor_target_index")
            for row in _array(
                raw.get("successor_target_indexes"),
                "successor_target_indexes",
            )
        ),
        observed_gap_after_all_dead_ms=_positive_int(
            raw.get("observed_gap_after_all_dead_ms"),
            "observed_gap_after_all_dead_ms",
        ),
        source_absolute_start_ms=_positive_int(
            raw.get("source_absolute_start_ms_descriptive_only"),
            "source_absolute_start_ms_descriptive_only",
        ),
    )


def _occurrence_registry_from_wire_v1(
    value: object,
) -> tuple[ResolvedDynamicTargetIndexV1, ...]:
    result = []
    for index, value in enumerate(
        _array(value, "occurrence index registry")
    ):
        row = _mapping(value, f"occurrence index {index}")
        if set(row) != {
            "target_index",
            "occurrence_id",
            "target_guid",
            "identity_kind",
            "creature_entry_id",
        }:
            raise OfflineRouteAuthorityRuntimeV1Error(
                f"occurrence index {index} field set differs"
            )
        entry = row.get("creature_entry_id")
        if entry is not None:
            entry = _positive_int(entry, "creature_entry_id")
        result.append(
            ResolvedDynamicTargetIndexV1(
                target_index=_nonnegative_int(
                    row.get("target_index"), "target_index"
                ),
                occurrence_id=_text(row.get("occurrence_id"), "occurrence_id"),
                target_guid=_text(row.get("target_guid"), "target_guid"),
                identity_kind=_text(row.get("identity_kind"), "identity_kind"),
                creature_entry_id=entry,
            )
        )
    return tuple(result)


def restore_native_route_case_authority_v1(
    value: Mapping[str, Any],
) -> CompiledResponsiveRouteNativeCaseV1:
    """Restore the compact authority without reopening Stage-5 data."""

    raw = _mapping(value, "native route case authority")
    if (
        raw.get("schema") != NATIVE_CASE_SCHEMA
        or raw.get("status") != NATIVE_CASE_STATUS
        or raw.get("native_execution_ready") is not True
    ):
        raise OfflineRouteAuthorityRuntimeV1Error(
            "native route authority is not execution-ready development data"
        )
    dynamic = dynamic_target_semantics_config_from_wire_v4(
        _mapping(raw.get("dynamic_config"), "dynamic_config")
    )
    lifecycle = _actor_lifecycle_from_wire_v1(raw.get("actor_lifecycle"))
    route_gates = _route_gates_from_wire_v1(raw.get("route_gates"))
    route_gates.validate_against(dynamic)
    registry = _occurrence_registry_from_wire_v1(
        raw.get("occurrence_index_registry")
    )
    native_guids = tuple(row.target_guid for row in registry)
    runtime_raw = _mapping(
        raw.get("runtime_initialization"), "runtime_initialization"
    )
    if set(runtime_raw) != {
        "target_health_by_guid",
        "target_introduced_at_ms_by_guid",
        "authoritative_target_introduction",
        "candidate_player_guid",
        "teammate_player_guids",
    } or runtime_raw.get("authoritative_target_introduction") is not True:
        raise OfflineRouteAuthorityRuntimeV1Error(
            "runtime initialization contract differs"
        )
    health = dict(_mapping(runtime_raw.get("target_health_by_guid"), "health"))
    introductions = dict(
        _mapping(
            runtime_raw.get("target_introduced_at_ms_by_guid"),
            "target introductions",
        )
    )
    if set(health) != set(native_guids) or set(introductions) != set(native_guids):
        raise OfflineRouteAuthorityRuntimeV1Error(
            "runtime target registries differ from occurrence registry"
        )
    actors = tuple(
        deepcopy(dict(_mapping(row, "runtime actor")))
        for row in _array(raw.get("actors"), "actors")
    )
    candidate_guid = _text(
        runtime_raw.get("candidate_player_guid"), "candidate_player_guid"
    )
    teammate_guids = tuple(
        _text(row, "teammate_player_guid")
        for row in _array(
            runtime_raw.get("teammate_player_guids"), "teammate_player_guids"
        )
    )
    runtime = DynamicTeamRuntimeV1(
        actors=actors,
        target_health_by_guid=health,
        target_introduced_at_ms_by_guid=introductions,
        authoritative_target_introduction=True,
        actor_lifecycle=lifecycle,
    )
    route_program = _route_program_from_wire_v1(raw.get("route_template"))
    case = CompiledResponsiveIncantagosCaseV1(
        request=deepcopy(dict(_mapping(raw.get("request"), "request"))),
        dynamic_config=dynamic,
        runtime=runtime,
        native_target_guids=native_guids,
        target_introduced_at_ms_by_guid=introductions,
        actors=actors,
        candidate_player_guid=candidate_guid,
        teammate_player_guids=teammate_guids,
        team_only_sidecar=(),
        receipt=deepcopy(
            dict(_mapping(raw.get("responsive_case_receipt"), "case receipt"))
        ),
    )
    offsets = tuple(
        _nonnegative_int(row, "source wave start offset")
        for row in _array(
            raw.get("source_wave_start_offsets_ms_descriptive_only"),
            "source wave start offsets",
        )
    )
    compiled = CompiledResponsiveRouteNativeCaseV1(
        case=case,
        route_program=route_program,
        occurrence_index_registry=registry,
        source_wave_start_offsets_ms=offsets,
        dependent_wave_start=_dependent_gate_from_wire_v1(
            raw.get("dependent_wave_start")
        ),
        route_gates=route_gates,
        actor_lifecycle=lifecycle,
        receipt=deepcopy(
            dict(_mapping(raw.get("compile_receipt"), "compile receipt"))
        ),
    )
    if compiled.receipt.get("native_execution_ready") is not True:
        raise OfflineRouteAuthorityRuntimeV1Error(
            "restored compile receipt is not execution-ready"
        )
    return compiled


def substitute_successor_candidate_v1(
    compiled: CompiledResponsiveRouteNativeCaseV1,
    manifest: Mapping[str, Any],
) -> CompiledResponsiveRouteNativeCaseV1:
    """Return one lane case with only the successor-wave program replaced."""

    if not isinstance(compiled, CompiledResponsiveRouteNativeCaseV1):
        raise TypeError("compiled must be CompiledResponsiveRouteNativeCaseV1")
    raw = _mapping(manifest, "candidate manifest")
    candidate_id = _text(raw.get("candidate_id"), "candidate_id")
    behavior_key = _text(raw.get("behavior_key"), "behavior_key")
    if raw.get("role") not in {"RETENTION", "SEARCHED"}:
        raise OfflineRouteAuthorityRuntimeV1Error(
            "candidate manifest role is unsupported"
        )
    successor = route_wave_program_from_dict_v1(
        _mapping(raw.get("program"), "candidate program")
    )
    if (
        successor.program_id != candidate_id
        or route_wave_behavior_key_v1(successor) != behavior_key
    ):
        raise OfflineRouteAuthorityRuntimeV1Error(
            "candidate identity or behavior key differs from its program"
        )
    template = compiled.route_program
    if len(template.cells) != 2:
        raise OfflineRouteAuthorityRuntimeV1Error(
            "D6 candidate substitution requires exactly two route cells"
        )
    route = FrozenResponsiveRouteProgramV1(
        route_program_id=f"{template.route_program_id}::{candidate_id}",
        source_refs=tuple(dict.fromkeys((*template.source_refs, candidate_id))),
        cells=(
            template.cells[0],
            replace(template.cells[1], searched_program=successor),
        ),
        route_owned_action_refs=template.route_owned_action_refs,
        cooldown_resources=template.cooldown_resources,
    )
    return replace(compiled, route_program=route)


__all__ = (
    "NATIVE_CASE_SCHEMA",
    "NATIVE_CASE_STATUS",
    "OfflineRouteAuthorityRuntimeV1Error",
    "restore_native_route_case_authority_v1",
    "substitute_successor_candidate_v1",
)
