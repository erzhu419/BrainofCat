"""Compile adjacent responsive waves into one native death-gated route load.

This adapter is deliberately narrow: both source waves must already be
development-only responsive cases for the same focal build.  It appends their
native targets to one request, records source timing only as descriptive
provenance, and binds the successor to ``all predecessor targets dead +
observed gap``.  Fixed background damage, observed activity-end closures, and
source-absolute successor timing are never carried into execution.

Exact per-wave actor sets are bound to the responsive scheduler lifecycle.
Cross-wave rage, combat, swing, and next-swing queue checkpoints remain
explicitly unidentified by the compact source.  Fresh-pull Charge windows are
enabled only through caller-supplied observations for the concrete route.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from .chronicle_external_teammate_response_model_v1 import (
    DynamicTeamActorLifecycleConfigV1,
    DynamicTeamActorWavePhaseV1,
    DynamicTeamRuntimeV1,
)
from .offline_route_program_v1 import (
    FrozenResponsiveRouteProgramV1,
)
from .sim_bridge_dynamic_v2 import (
    DynamicAttackabilityEventV2,
    DynamicEffectiveArmorEventV2,
)
from .sim_bridge_dynamic_v4 import (
    DynamicTargetHealthV4,
    DynamicTargetSemanticsConfigV4,
)
from .sim_bridge_dynamic_v6 import (
    RouteDeathGateConfigV1,
    RouteDeathGateV1,
)
from .upper_kara_incantagos_v4_cat_binding_v1 import (
    IncantagosV4PrefixProjectorV1,
)
from .upper_kara_resolved_dynamic_v4_adapter_v1 import (
    ResolvedDynamicTargetIndexV1,
)
from .upper_kara_responsive_incantagos_case_v1 import (
    SCHEMA as RESPONSIVE_CASE_SCHEMA,
    STATUS as RESPONSIVE_CASE_STATUS,
    CompiledResponsiveIncantagosCaseV1,
)


JSONMap = dict[str, Any]
SCHEMA = "offline_route_native_dynamic_v6_case/v1"
STATUS = "COMPLETE_DEVELOPMENT_ROUTE_NOT_COMPARISON_AUTHORIZED"


class OfflineRouteNativeCaseV1Error(ValueError):
    """The responsive cases cannot form one honest native route load."""


DEPENDENT_GATE_CAPABILITY_V1 = (
    "ATTACKABILITY_AFTER_ALL_REQUIRED_TARGETS_DEAD_PLUS_DELAY_V1"
)


def _mapping(value: object, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise OfflineRouteNativeCaseV1Error(f"{label} must be an object")
    return value


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise OfflineRouteNativeCaseV1Error(f"{label} must be nonempty text")
    return value.strip()


def _positive_integer(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise OfflineRouteNativeCaseV1Error(
            f"{label} must be a positive integer"
        )
    return value


def _case_source(case: CompiledResponsiveIncantagosCaseV1) -> Mapping[str, Any]:
    receipt = _mapping(case.receipt, "responsive case receipt")
    if (
        receipt.get("schema") != RESPONSIVE_CASE_SCHEMA
        or receipt.get("status") != RESPONSIVE_CASE_STATUS
    ):
        raise OfflineRouteNativeCaseV1Error(
            "input is not a development responsive case"
        )
    boundaries = _mapping(
        receipt.get("scientific_boundaries"), "responsive scientific boundaries"
    )
    if (
        boundaries.get("development_only") is not True
        or boundaries.get("comparison_authorized") is not False
        or boundaries.get("policy_training_authorized") is not False
        or boundaries.get("deployment_authorized") is not False
        or boundaries.get("heldout_performance_evidence_eligible") is not False
    ):
        raise OfflineRouteNativeCaseV1Error(
            "input responsive case is outside development-only scope"
        )
    return _mapping(receipt.get("source"), "responsive case source")


def _request_targets(case: CompiledResponsiveIncantagosCaseV1) -> list[Any]:
    request = _mapping(case.request, "responsive request")
    encounter = _mapping(request.get("encounter"), "responsive encounter")
    targets = encounter.get("targets")
    if not isinstance(targets, list) or not targets:
        raise OfflineRouteNativeCaseV1Error(
            "responsive request must contain native targets"
        )
    if len(targets) != len(case.native_target_guids):
        raise OfflineRouteNativeCaseV1Error(
            "responsive request target count differs from native registry"
        )
    return targets


def _request_without_route_varying_encounter_fields(
    request: Mapping[str, Any],
) -> JSONMap:
    result = deepcopy(dict(request))
    encounter = dict(_mapping(result.get("encounter"), "responsive encounter"))
    for field in ("targets", "duration", "durationVariation"):
        encounter.pop(field, None)
    result["encounter"] = encounter
    return result


def _actors_by_guid(case: CompiledResponsiveIncantagosCaseV1) -> dict[str, JSONMap]:
    result: dict[str, JSONMap] = {}
    for raw in case.actors:
        actor = deepcopy(dict(_mapping(raw, "responsive actor")))
        guid = _text(actor.get("player_guid"), "responsive actor player_guid")
        if guid in result:
            raise OfflineRouteNativeCaseV1Error(
                "responsive actor roster repeats a player GUID"
            )
        result[guid] = actor
    return result


def _validate_route_binding(
    route_program: FrozenResponsiveRouteProgramV1,
    cases: tuple[CompiledResponsiveIncantagosCaseV1, ...],
) -> None:
    if len(route_program.cells) != len(cases):
        raise OfflineRouteNativeCaseV1Error(
            "route program cell count differs from responsive case count"
        )
    next_index = 0
    for cell, case in zip(route_program.cells, cases):
        count = len(case.native_target_guids)
        expected_indexes = tuple(range(next_index, next_index + count))
        if cell.runtime_binding.target_indexes != expected_indexes:
            raise OfflineRouteNativeCaseV1Error(
                "route cell target indexes differ from the appended native registry"
            )
        if cell.runtime_binding.source_target_guids != case.native_target_guids:
            raise OfflineRouteNativeCaseV1Error(
                "route cell target GUIDs differ from its responsive case"
            )
        next_index += count


def _route_constant_armor_events(
    cases: tuple[CompiledResponsiveIncantagosCaseV1, ...],
) -> tuple[DynamicEffectiveArmorEventV2, ...]:
    """Retain one time-zero armor hypothesis per route target.

    A source-relative armor transition on the successor would be another
    absolute-time leak.  Candidate-driven armor changes remain native game
    mechanics and therefore do not belong in this fixed schedule.
    """

    rows: list[tuple[int, float]] = []
    target_offset = 0
    for case in cases:
        by_target: dict[int, list[DynamicEffectiveArmorEventV2]] = {}
        for event in case.dynamic_config.effective_armor_events:
            by_target.setdefault(event.target_index, []).append(event)
        expected = set(range(len(case.native_target_guids)))
        if set(by_target) != expected or any(
            len(events) != 1 or events[0].time_ms != 0
            for events in by_target.values()
        ):
            raise OfflineRouteNativeCaseV1Error(
                "route inputs require one time-zero constant armor hypothesis per target"
            )
        for local_index in range(len(case.native_target_guids)):
            rows.append(
                (
                    target_offset + local_index,
                    by_target[local_index][0].effective_armor,
                )
            )
        target_offset += len(case.native_target_guids)
    return tuple(
        DynamicEffectiveArmorEventV2(index, 0, target_index, armor)
        for index, (target_index, armor) in enumerate(rows)
    )


def _death_gated_attackability_events(
    *,
    first_case: CompiledResponsiveIncantagosCaseV1,
    second_case: CompiledResponsiveIncantagosCaseV1,
) -> tuple[DynamicAttackabilityEventV2, ...]:
    rows: list[tuple[int, int, bool]] = []
    for local_index, guid in enumerate(first_case.native_target_guids):
        introduced_at = first_case.target_introduced_at_ms_by_guid[guid]
        rows.append((0, local_index, introduced_at == 0))
        if introduced_at > 0:
            rows.append((introduced_at, local_index, True))
    successor_offset = len(first_case.native_target_guids)
    for local_index, _guid in enumerate(second_case.native_target_guids):
        rows.append((0, successor_offset + local_index, False))
    rows.sort(key=lambda row: (row[0], row[1]))
    return tuple(
        DynamicAttackabilityEventV2(index, time_ms, target_index, attackable)
        for index, (time_ms, target_index, attackable) in enumerate(rows)
    )


@dataclass(frozen=True)
class DependentRouteWaveStartV1:
    """Required runtime trigger for one successor wave.

    ``source_absolute_start_ms`` is retained only to reproduce the descriptive
    source timeline in a structural smoke case.  It is never the executable
    trigger for a candidate route.
    """

    predecessor_wave_id: str
    predecessor_target_indexes: tuple[int, ...]
    successor_wave_id: str
    successor_target_indexes: tuple[int, ...]
    observed_gap_after_all_dead_ms: int
    source_absolute_start_ms: int

    def __post_init__(self) -> None:
        for value, label in (
            (self.predecessor_wave_id, "predecessor_wave_id"),
            (self.successor_wave_id, "successor_wave_id"),
        ):
            _text(value, label)
        for values, label in (
            (self.predecessor_target_indexes, "predecessor_target_indexes"),
            (self.successor_target_indexes, "successor_target_indexes"),
        ):
            if (
                not values
                or any(
                    isinstance(index, bool)
                    or not isinstance(index, int)
                    or index < 0
                    for index in values
                )
                or len(set(values)) != len(values)
            ):
                raise OfflineRouteNativeCaseV1Error(
                    f"{label} must contain unique nonnegative indexes"
                )
        _positive_integer(
            self.observed_gap_after_all_dead_ms,
            "observed_gap_after_all_dead_ms",
        )
        _positive_integer(
            self.source_absolute_start_ms, "source_absolute_start_ms"
        )

    def to_dict(self) -> JSONMap:
        return {
            "trigger": "ALL_PREDECESSOR_TARGETS_DEAD_PLUS_OBSERVED_GAP",
            "predecessor_wave_id": self.predecessor_wave_id,
            "predecessor_target_indexes": list(
                self.predecessor_target_indexes
            ),
            "successor_wave_id": self.successor_wave_id,
            "successor_target_indexes": list(self.successor_target_indexes),
            "observed_gap_after_all_dead_ms": self.observed_gap_after_all_dead_ms,
            "runtime_unlock_formula": (
                "max(predecessor_target.death_time_ms) + "
                "observed_gap_after_all_dead_ms"
            ),
            "source_absolute_start_ms_descriptive_only": (
                self.source_absolute_start_ms
            ),
            "required_native_capability": DEPENDENT_GATE_CAPABILITY_V1,
        }

    def unlock_time_ms(
        self, death_time_ms_by_target_index: Mapping[int, int]
    ) -> int:
        """Resolve the successor start from one realized predecessor kill clock."""

        if not isinstance(death_time_ms_by_target_index, Mapping):
            raise TypeError("death_time_ms_by_target_index must be a mapping")
        deaths: list[int] = []
        for target_index in self.predecessor_target_indexes:
            value = death_time_ms_by_target_index.get(target_index)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise OfflineRouteNativeCaseV1Error(
                    "dependent route gate requires every predecessor death time"
                )
            deaths.append(value)
        return max(deaths) + self.observed_gap_after_all_dead_ms


@dataclass(frozen=True)
class CompiledResponsiveRouteNativeCaseV1:
    """One route program and one responsive dynamic-v6 environment."""

    case: CompiledResponsiveIncantagosCaseV1
    route_program: FrozenResponsiveRouteProgramV1
    occurrence_index_registry: tuple[ResolvedDynamicTargetIndexV1, ...]
    source_wave_start_offsets_ms: tuple[int, ...]
    dependent_wave_start: DependentRouteWaveStartV1
    route_gates: RouteDeathGateConfigV1
    actor_lifecycle: DynamicTeamActorLifecycleConfigV1
    receipt: JSONMap

    def __post_init__(self) -> None:
        if not isinstance(self.case, CompiledResponsiveIncantagosCaseV1):
            raise TypeError("case must be CompiledResponsiveIncantagosCaseV1")
        if not isinstance(self.route_program, FrozenResponsiveRouteProgramV1):
            raise TypeError("route_program must be FrozenResponsiveRouteProgramV1")
        if not isinstance(
            self.actor_lifecycle, DynamicTeamActorLifecycleConfigV1
        ):
            raise TypeError(
                "actor_lifecycle must be DynamicTeamActorLifecycleConfigV1"
            )
        if self.case.runtime.actor_lifecycle != self.actor_lifecycle:
            raise OfflineRouteNativeCaseV1Error(
                "compiled runtime differs from the route actor lifecycle"
            )
        if tuple(
            row.target_index for row in self.occurrence_index_registry
        ) != tuple(range(len(self.occurrence_index_registry))):
            raise OfflineRouteNativeCaseV1Error(
                "route occurrence registry must cover 0..N-1 in order"
            )
        if tuple(
            row.target_guid for row in self.occurrence_index_registry
        ) != self.case.native_target_guids:
            raise OfflineRouteNativeCaseV1Error(
                "route occurrence registry differs from compiled native targets"
            )

    @property
    def native_execution_ready(self) -> bool:
        return True

    def build_prefix_projector(self) -> IncantagosV4PrefixProjectorV1:
        """Reuse the causal future-target masking projector for this registry."""

        class _RegistryView:
            occurrence_index_registry = self.occurrence_index_registry

        return IncantagosV4PrefixProjectorV1(
            _RegistryView(), self.case, authoritative_attackability=True
        )


def compile_responsive_route_native_case_v1(
    first_case: CompiledResponsiveIncantagosCaseV1,
    second_case: CompiledResponsiveIncantagosCaseV1,
    *,
    route_program: FrozenResponsiveRouteProgramV1,
    second_wave_start_ms: int,
    observed_inter_wave_gap_ms: int,
    horizon_ms: int,
    initial_fresh_pull_observed: bool = False,
    successor_fresh_pull_observed: bool = False,
) -> CompiledResponsiveRouteNativeCaseV1:
    """Compile a route-shaped case plus its native dependent start gate."""

    if not isinstance(first_case, CompiledResponsiveIncantagosCaseV1) or not isinstance(
        second_case, CompiledResponsiveIncantagosCaseV1
    ):
        raise TypeError("first_case and second_case must be responsive cases")
    if not isinstance(route_program, FrozenResponsiveRouteProgramV1):
        raise TypeError("route_program must be FrozenResponsiveRouteProgramV1")
    second_start = _positive_integer(second_wave_start_ms, "second_wave_start_ms")
    observed_gap = _positive_integer(
        observed_inter_wave_gap_ms, "observed_inter_wave_gap_ms"
    )
    horizon = _positive_integer(horizon_ms, "horizon_ms")
    if not isinstance(initial_fresh_pull_observed, bool):
        raise TypeError("initial_fresh_pull_observed must be boolean")
    if not isinstance(successor_fresh_pull_observed, bool):
        raise TypeError("successor_fresh_pull_observed must be boolean")
    if second_start >= horizon:
        raise OfflineRouteNativeCaseV1Error(
            "second wave must begin before the route horizon"
        )
    cases = (first_case, second_case)
    offsets = (0, second_start)
    _validate_route_binding(route_program, cases)
    dependency = DependentRouteWaveStartV1(
        predecessor_wave_id=route_program.cells[0].wave_id,
        predecessor_target_indexes=route_program.cells[0].runtime_binding.target_indexes,
        successor_wave_id=route_program.cells[1].wave_id,
        successor_target_indexes=route_program.cells[1].runtime_binding.target_indexes,
        observed_gap_after_all_dead_ms=observed_gap,
        source_absolute_start_ms=second_start,
    )

    sources = tuple(_case_source(case) for case in cases)
    first_membership = deepcopy(
        dict(
            _mapping(
                sources[0].get("source_membership_evidence"),
                "first source membership evidence",
            )
        )
    )
    second_membership = _mapping(
        sources[1].get("source_membership_evidence"),
        "second source membership evidence",
    )
    for membership in (first_membership, second_membership):
        if (
            membership.get("heldout_performance_evidence_eligible") is not False
            or membership.get("comparison_authorized") is not False
        ):
            raise OfflineRouteNativeCaseV1Error(
                "route sources must remain performance-ineligible and noncomparison"
            )
    for field in ("model_training_held_out", "split", "stage5_content_sha256", "component_id"):
        if first_membership.get(field) != second_membership.get(field):
            raise OfflineRouteNativeCaseV1Error(
                f"route source memberships differ at {field}"
            )

    if first_case.candidate_player_guid != second_case.candidate_player_guid:
        raise OfflineRouteNativeCaseV1Error(
            "route waves name different candidate players"
        )
    first_actors = _actors_by_guid(first_case)
    second_actors = _actors_by_guid(second_case)
    candidate_guid = first_case.candidate_player_guid
    for case, actor_map in zip(cases, (first_actors, second_actors)):
        if candidate_guid not in actor_map:
            raise OfflineRouteNativeCaseV1Error(
                "route candidate must have exact-trace actor metadata in every wave"
            )
        if set(case.teammate_player_guids) != set(actor_map) - {candidate_guid}:
            raise OfflineRouteNativeCaseV1Error(
                "responsive case teammate registry differs from its exact-trace actors"
            )
    for guid in sorted(set(first_actors) & set(second_actors)):
        if first_actors[guid] != second_actors[guid]:
            raise OfflineRouteNativeCaseV1Error(
                f"shared actor metadata differs across route waves for {guid!r}"
            )
    union_actors_by_guid = dict(first_actors)
    union_actors_by_guid.update(
        (guid, actor)
        for guid, actor in second_actors.items()
        if guid not in union_actors_by_guid
    )
    actors = tuple(deepcopy(actor) for actor in union_actors_by_guid.values())
    teammate_guids = tuple(
        guid for guid in union_actors_by_guid if guid != candidate_guid
    )
    observed_actor_guids_by_wave = {
        route_program.cells[0].wave_id: tuple(first_actors),
        route_program.cells[1].wave_id: tuple(second_actors),
    }
    actor_lifecycle = DynamicTeamActorLifecycleConfigV1(
        wave_phases=tuple(
            DynamicTeamActorWavePhaseV1(
                phase_index=index,
                wave_id=cell.wave_id,
                actor_guids=observed_actor_guids_by_wave[cell.wave_id],
            )
            for index, cell in enumerate(route_program.cells)
        )
    )
    if set(actor_lifecycle.actor_guid_union) != set(union_actors_by_guid):
        raise OfflineRouteNativeCaseV1Error(
            "route actor lifecycle union differs from responsive actors"
        )

    first_request = _mapping(first_case.request, "first responsive request")
    second_request = _mapping(second_case.request, "second responsive request")
    if _request_without_route_varying_encounter_fields(
        first_request
    ) != _request_without_route_varying_encounter_fields(second_request):
        raise OfflineRouteNativeCaseV1Error(
            "route waves use different focal build or encounter controls"
        )
    request = deepcopy(dict(first_request))
    encounter = dict(_mapping(request.get("encounter"), "first responsive encounter"))
    request["encounter"] = encounter
    encounter["targets"] = deepcopy(
        _request_targets(first_case) + _request_targets(second_case)
    )
    encounter["duration"] = horizon / 1000.0
    encounter["durationVariation"] = 0
    encounter["useHealth"] = True

    first_config = first_case.dynamic_config
    second_config = second_case.dynamic_config
    for field in ("idle_advance_mode", "same_timestamp_order", "retarget_mode"):
        if getattr(first_config, field) != getattr(second_config, field):
            raise OfflineRouteNativeCaseV1Error(
                f"route dynamic configs differ at {field}"
            )
    if first_config.background_damage_events or second_config.background_damage_events:
        raise OfflineRouteNativeCaseV1Error(
            "responsive route inputs must not contain fixed background damage"
        )

    native_guids = first_case.native_target_guids + second_case.native_target_guids
    if len(set(native_guids)) != len(native_guids):
        raise OfflineRouteNativeCaseV1Error(
            "route native target GUIDs must be unique across waves"
        )
    introductions: dict[str, int] = {}
    for case, offset in zip(cases, offsets):
        for guid in case.native_target_guids:
            local = case.target_introduced_at_ms_by_guid.get(guid)
            if isinstance(local, bool) or not isinstance(local, int) or local < 0:
                raise OfflineRouteNativeCaseV1Error(
                    "responsive target introduction is invalid"
                )
            global_time = offset + local
            if global_time >= horizon:
                raise OfflineRouteNativeCaseV1Error(
                    "route target introduction must precede the horizon"
                )
            introductions[guid] = global_time
    if not any(value == 0 for value in introductions.values()):
        raise OfflineRouteNativeCaseV1Error(
            "route needs at least one target introduced at time zero"
        )

    target_health: list[DynamicTargetHealthV4] = []
    for case in cases:
        for row in case.dynamic_config.target_health:
            target_health.append(
                DynamicTargetHealthV4(
                    target_index=len(target_health),
                    maximum_health=row.maximum_health,
                    current_health=row.current_health,
                )
            )
    config = DynamicTargetSemanticsConfigV4(
        target_health=tuple(target_health),
        idle_advance_horizon_ms=horizon,
        background_damage_events=(),
        attackability_events=_death_gated_attackability_events(
            first_case=first_case,
            second_case=second_case,
        ),
        effective_armor_events=_route_constant_armor_events(cases),
        idle_advance_mode=first_config.idle_advance_mode,
        same_timestamp_order=first_config.same_timestamp_order,
        retarget_mode=first_config.retarget_mode,
    )
    health_by_guid = {
        guid: config.target_health[index].current_health
        for index, guid in enumerate(native_guids)
    }
    runtime = DynamicTeamRuntimeV1(
        actors=actors,
        target_health_by_guid=health_by_guid,
        target_introduced_at_ms_by_guid=introductions,
        authoritative_target_introduction=True,
        actor_lifecycle=actor_lifecycle,
    )
    route_gates = RouteDeathGateConfigV1(
        gates=(
            RouteDeathGateV1(
                gate_index=0,
                predecessor_target_indexes=dependency.predecessor_target_indexes,
                unlock_target_indexes=dependency.successor_target_indexes,
                gap_ms=dependency.observed_gap_after_all_dead_ms,
                # The successor endpoint is relative to the realized unlock,
                # never to its descriptive source timestamp or this route's
                # generous predecessor safety horizon.
                successor_horizon_ms=(
                    second_config.idle_advance_horizon_ms
                ),
                successor_fresh_pull=successor_fresh_pull_observed,
            ),
        ),
        initial_fresh_pull=initial_fresh_pull_observed,
    )
    route_gates.validate_against(config)
    registry: list[ResolvedDynamicTargetIndexV1] = []
    target_index = 0
    for cell, case in zip(route_program.cells, cases):
        for local_index, guid in enumerate(case.native_target_guids):
            registry.append(
                ResolvedDynamicTargetIndexV1(
                    target_index=target_index,
                    occurrence_id=f"{cell.wave_id}::target:{local_index}",
                    target_guid=guid,
                    identity_kind="ROUTE_SOURCE_NATIVE_TARGET_GUID",
                    creature_entry_id=None,
                )
            )
            target_index += 1

    route_sources = []
    for cell, source, offset in zip(route_program.cells, sources, offsets):
        route_sources.append(
            {
                "wave_id": cell.wave_id,
                "instance_id": source.get("instance_id"),
                "encounter_id": source.get("encounter_id"),
                "source_wave_id": source.get("wave_id"),
                "route_start_offset_ms": offset,
                "observed_exact_trace_actor_guids": list(
                    observed_actor_guids_by_wave[cell.wave_id]
                ),
                "source_membership_evidence": deepcopy(
                    dict(
                        _mapping(
                            source.get("source_membership_evidence"),
                            "route source membership evidence",
                        )
                    )
                ),
            }
        )
    receipt: JSONMap = {
        # A distinct schema makes the existing responsive-session validator
        # reject direct/manual execution as well as the public builder below.
        "schema": SCHEMA,
        "status": STATUS,
        "source": {
            "instance_id": sources[0].get("instance_id"),
            "encounter_id": f"responsive-route::{route_program.route_program_id}",
            "wave_id": route_program.route_program_id,
            "focal_player_guid": first_case.candidate_player_guid,
            "source_membership_evidence": first_membership,
            "route_sources": route_sources,
        },
        "route_compile": {
            "schema": SCHEMA,
            "status": STATUS,
            "route_program_id": route_program.route_program_id,
            "source_wave_start_offsets_ms_descriptive_only": list(offsets),
            "horizon_ms": horizon,
            "dependent_wave_start": dependency.to_dict(),
            "one_native_environment_per_seed_required": True,
            "native_execution_ready": True,
            "native_dependent_gate_bound": True,
            "native_execution_blocker": None,
            "actor_lifecycle": actor_lifecycle.to_wire(),
            "fresh_pull_charge_evidence": {
                "initial_wave_observed": initial_fresh_pull_observed,
                "successor_wave_observed": successor_fresh_pull_observed,
                "inferred_for_unobserved_route": False,
            },
            "source_absolute_schedule_is_descriptive_only": True,
            "fixed_background_event_count": 0,
            "observed_activity_end_closures_carried": False,
        },
        "responsive_dynamic_config_digest": config.content_sha256,
        "fixed_background_event_count_removed": 0,
        "responsive_fixed_background_event_count": 0,
        "union_actor_count": len(actors),
        "responsive_teammate_count": len(teammate_guids),
        "candidate_player_guid": candidate_guid,
        "union_actor_guids": list(union_actors_by_guid),
        "observed_exact_trace_actor_guids_by_wave": {
            wave_id: list(guids)
            for wave_id, guids in observed_actor_guids_by_wave.items()
        },
        "responsive_teammate_guids": list(teammate_guids),
        "actor_roster_selection": (
            "CONSISTENT_METADATA_UNION_OF_PER_WAVE_EXACT_TRACE_ACTORS"
        ),
        "native_target_guids": list(native_guids),
        "target_introduced_at_ms_by_guid": dict(introductions),
        "target_introduction_source": (
            "LIVE_NATIVE_ATTACKABILITY; SOURCE_ABSOLUTE_OFFSET_DESCRIPTIVE_ONLY"
        ),
        "team_only_sidecar_count": len(first_case.team_only_sidecar)
        + len(second_case.team_only_sidecar),
        "team_only_schedule_reallocated": False,
        "scientific_boundaries": {
            "development_only": True,
            "comparison_authorized": False,
            "policy_training_authorized": False,
            "deployment_authorized": False,
            "heldout_performance_evidence_eligible": False,
            "actor_roster_is_outcome_derived": True,
            "per_wave_exact_trace_presence_proves_actor_active_roster": False,
            "union_actor_activity_windows_inferred": False,
            "union_actor_runtime_requires_lifecycle_or_roster_assumption": True,
            "per_wave_actor_lifecycle_bound": True,
            "per_wave_actor_lifecycle_is_outcome_derived_hypothesis": True,
            "maximum_and_current_health_are_point_hypotheses": True,
            "target_armor_is_hypothesized_not_observed": True,
            "attackability_and_introduction_are_descriptive_outcome_proxies": True,
            "fixed_leave_one_out_damage_schedule_removed": True,
            "responsive_teammate_model_required_for_damage": True,
            "team_only_school_incompatible_targets_omitted_from_runtime": True,
            "team_only_damage_not_reallocated": True,
            "future_wave_fields_visible_to_policy": False,
            "observed_activity_end_closes_simulator_attackability": False,
            "native_resource_state_preservation_requires_dependent_gate": True,
            "cross_wave_combat_state_observed": False,
            "cross_wave_rage_checkpoint_observed": False,
            "cross_wave_swing_checkpoint_observed": False,
            "cross_wave_next_swing_queue_checkpoint_observed": False,
            "continuous_state_carry_is_development_hypothesis": True,
            "performance_execution_authorized": False,
        },
    }
    responsive = CompiledResponsiveIncantagosCaseV1(
        request=request,
        dynamic_config=config,
        runtime=runtime,
        native_target_guids=native_guids,
        target_introduced_at_ms_by_guid=dict(introductions),
        actors=actors,
        candidate_player_guid=candidate_guid,
        teammate_player_guids=teammate_guids,
        team_only_sidecar=tuple(
            deepcopy(row)
            for row in (*first_case.team_only_sidecar, *second_case.team_only_sidecar)
        ),
        receipt=receipt,
    )
    compiled_receipt: JSONMap = {
        "schema": SCHEMA,
        "status": STATUS,
        "route_program_id": route_program.route_program_id,
        "wave_ids": [cell.wave_id for cell in route_program.cells],
        "source_wave_start_offsets_ms_descriptive_only": list(offsets),
        "dependent_wave_start": dependency.to_dict(),
        "native_target_count": len(native_guids),
        "native_target_guids": list(native_guids),
        "union_actor_count": len(union_actors_by_guid),
        "union_actor_guids": list(union_actors_by_guid),
        "observed_exact_trace_actor_guids_by_wave": {
            wave_id: list(guids)
            for wave_id, guids in observed_actor_guids_by_wave.items()
        },
        "union_actor_activity_windows_inferred": False,
        "dynamic_config_sha256": config.content_sha256,
        "one_native_environment_per_seed_required": True,
        "native_execution_ready": True,
        "native_dependent_gate_bound": True,
        "native_execution_blocker": None,
        "actor_lifecycle": actor_lifecycle.to_wire(),
        "fresh_pull_charge_evidence": {
            "initial_wave_observed": initial_fresh_pull_observed,
            "successor_wave_observed": successor_fresh_pull_observed,
            "inferred_for_unobserved_route": False,
        },
        "source_absolute_schedule_is_descriptive_only": True,
        "cat_fallback_allowed": False,
        "future_wave_fields_visible_to_policy": False,
        "fixed_background_damage_used": False,
        "comparison_authorized": False,
        "deployment_authorized": False,
    }
    return CompiledResponsiveRouteNativeCaseV1(
        case=responsive,
        route_program=route_program,
        occurrence_index_registry=tuple(registry),
        source_wave_start_offsets_ms=offsets,
        dependent_wave_start=dependency,
        route_gates=route_gates,
        actor_lifecycle=actor_lifecycle,
        receipt=compiled_receipt,
    )


def build_native_responsive_route_replay_v1(
    compiled: CompiledResponsiveRouteNativeCaseV1,
    *,
    raw_bridge_factory: Callable[[], Any],
    loaded_model: Any,
    teammate_seed: int,
) -> Any:
    """Build the route-aware native-v6 replay after lifecycle compilation."""

    if not isinstance(compiled, CompiledResponsiveRouteNativeCaseV1):
        raise TypeError("compiled must be CompiledResponsiveRouteNativeCaseV1")
    if not callable(raw_bridge_factory):
        raise TypeError("raw_bridge_factory must be callable")
    if isinstance(teammate_seed, bool) or not isinstance(teammate_seed, int) or teammate_seed < 0:
        raise ValueError("teammate_seed must be a nonnegative integer")

    # Local import avoids a module cycle: the route-aware bridge consumes this
    # compiled case type, while this compatibility entry point exposes the
    # now-complete native execution path to existing callers.
    from .responsive_route_driven_bridge_v1 import (
        build_responsive_route_action_program_replay_v1,
    )

    return build_responsive_route_action_program_replay_v1(
        compiled,
        raw_bridge_factory=raw_bridge_factory,
        loaded_model=loaded_model,
        teammate_seed=teammate_seed,
    )


__all__ = (
    "CompiledResponsiveRouteNativeCaseV1",
    "DEPENDENT_GATE_CAPABILITY_V1",
    "DependentRouteWaveStartV1",
    "OfflineRouteNativeCaseV1Error",
    "SCHEMA",
    "STATUS",
    "build_native_responsive_route_replay_v1",
    "compile_responsive_route_native_case_v1",
)
