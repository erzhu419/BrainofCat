"""Continuous held-out replay with frozen or online cooldown scheduling.

The older route evaluator reloaded every wave and summed isolated terminal
damage.  That loses rage, swing clocks, queued attacks, active procs and long
cooldowns at every boundary.  This module deliberately uses one bridge load
and one live simulator session per ``(lane, seed)``.  Cell schedules are only
different views of that same stateful route.

V1 supports an immutable route equipment binding.  A searched runtime weapon
swap is rejected until the native bridge both mutates combat mechanics and
exports the resulting equipment state.  This is preferable to pretending that
the existing Python sidecar changes simulator weapons.
"""

from __future__ import annotations

from collections import Counter, defaultdict, deque
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from enum import Enum
import math
from typing import Any, Callable, Iterator, Mapping, Protocol, Sequence

from .sim_bridge import ActionRef, AvailableAction
from .route_timing_calibration_v1 import (
    PairedContinuousRouteTimingObservationV1,
    RouteEncounterStartV1,
    RouteTimingShiftProfileV1,
)
from .upper_kara_burst_route_train_eval_v1 import (
    FrozenBurstRoutePlanV1,
    FrozenEncounterActionTableV1,
)
from .upper_kara_wave_target_gate_v1 import RuntimeTargetGateV1
from .track_a_mvp_scenarios_v1 import ACTIVATION_ITEM_IDS_V1, CausalMEOccurrenceQueueV1
from .track_a_capability_parity_receipt_v1 import (
    ResourceEvidenceV1, TrackACapabilityParityReceiptV1, _validate_lane,
    native_build_hash, verify_track_a_capability_parity,
)
from .track_a_native_capabilities_v1 import (
    RESOURCE_ACTION_KEYS, TrackAPressSessionV1, TrackAStateV1, macro_allowed,
)
from .trinket_cooldowns_v1 import TRINKET_CLOCKS, TRINKET_ITEM_BY_EFFECT
from .sim_bridge_dynamic_v6 import ROUTE_GATE_APPLIED, RouteDeathGateTransitionReceiptV1
from .wave_action_schedule_v1 import (
    ScheduledActionPlan, ScheduledOperation, ScheduledOperationKind,
)
from .wave_action_sequence_search_v1 import (
    FURY_RESULT_BEARING_ACTION_REFS_V1,
    _WaveTargetGateTrackerV1,
    _advance_to_input,
    _execute_plan,
    _target_states,
)
from .wave_cooldown_package_measurement_v1 import CooldownActionBindingV1


JSONMap = dict[str, Any]


class ContinuousRouteReplayV1Error(RuntimeError):
    """A route cannot be replayed as one exact live simulator session."""


class ContinuousRouteReplayStatusV1(str, Enum):
    COMPLETE = "COMPLETE"
    FRONTIER = "FRONTIER"
    INVALID = "INVALID"


def _nonempty(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be nonempty text")
    return value


def _integer(value: Any, label: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ContinuousRouteReplayV1Error(
            f"{label} must be an integer >= {minimum}"
        )
    return value


def _number(value: Any, label: str, *, minimum: float = 0.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContinuousRouteReplayV1Error(f"{label} must be numeric")
    result = float(value)
    if not math.isfinite(result) or result < minimum:
        raise ContinuousRouteReplayV1Error(
            f"{label} must be finite and >= {minimum}"
        )
    return result


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ContinuousRouteReplayV1Error(f"{label} must be an object")
    return value


@dataclass(frozen=True)
class ExpectedAcceptedCooldownUseV1:
    encounter_id: str
    resource_id: str
    action: ActionRef
    cooldown_ms: int
    earliest_route_time_ms: int
    latest_route_time_ms: int

    def __post_init__(self) -> None:
        _nonempty(self.encounter_id, "encounter_id")
        _nonempty(self.resource_id, "resource_id")
        if not isinstance(self.action, ActionRef):
            raise TypeError("action must be ActionRef")
        if type(self.cooldown_ms) is not int or self.cooldown_ms <= 0:
            raise ValueError("cooldown_ms must be a positive integer")
        if type(self.earliest_route_time_ms) is not int or type(
            self.latest_route_time_ms
        ) is not int:
            raise ValueError("route cooldown-use bounds must be integers")
        if self.earliest_route_time_ms > self.latest_route_time_ms:
            raise ValueError("cooldown-use lower bound exceeds upper bound")

    def to_dict(self) -> JSONMap:
        return {
            "encounter_id": self.encounter_id,
            "resource_id": self.resource_id,
            "action": self.action.to_wire(),
            "cooldown_ms": self.cooldown_ms,
            "earliest_route_time_ms": self.earliest_route_time_ms,
            "latest_route_time_ms": self.latest_route_time_ms,
        }


@dataclass(frozen=True)
class FrozenContinuousRouteCellV1:
    encounter_id: str
    raid_start_ms: int
    pull_time_ms: int
    schedule: tuple[ScheduledActionPlan, ...]
    expected_cooldown_uses: tuple[ExpectedAcceptedCooldownUseV1, ...] = ()
    target_gate: RuntimeTargetGateV1 | None = None
    package_id: str | None = None

    def __post_init__(self) -> None:
        _nonempty(self.encounter_id, "encounter_id")
        if type(self.raid_start_ms) is not int or self.raid_start_ms < 0:
            raise ValueError("raid_start_ms must be a nonnegative integer")
        if type(self.pull_time_ms) is not int or self.pull_time_ms <= 0:
            raise ValueError("pull_time_ms must be a positive integer")
        if not isinstance(self.schedule, tuple) or any(
            not isinstance(row, ScheduledActionPlan) for row in self.schedule
        ):
            raise TypeError("schedule must be a tuple of ScheduledActionPlan")
        if any(row.equipment_action is not None for row in self.schedule):
            raise ContinuousRouteReplayV1Error(
                "continuous route v1 rejects runtime equipment/weapon swaps: "
                "the current native bridge does not export and mutate exact "
                "equipment combat state"
            )
        if not isinstance(self.expected_cooldown_uses, tuple) or any(
            not isinstance(row, ExpectedAcceptedCooldownUseV1)
            for row in self.expected_cooldown_uses
        ):
            raise TypeError(
                "expected_cooldown_uses must contain typed cooldown uses"
            )
        if any(
            row.encounter_id != self.encounter_id
            for row in self.expected_cooldown_uses
        ):
            raise ValueError("expected cooldown use belongs to a different cell")
        if self.target_gate is not None and not isinstance(
            self.target_gate, RuntimeTargetGateV1
        ):
            raise TypeError(
                "target_gate must implement RuntimeTargetGateV1 or be None"
            )
        if self.package_id is not None:
            _nonempty(self.package_id, "package_id")

    def root_time_ms(
        self, route_clock_zero_ms: int, *, raid_start_ms: int | None = None
    ) -> int:
        start = self.raid_start_ms if raid_start_ms is None else raid_start_ms
        return route_clock_zero_ms + start - self.pull_time_ms

    def first_live_time_ms(
        self, route_clock_zero_ms: int, *, raid_start_ms: int | None = None
    ) -> int:
        start = self.raid_start_ms if raid_start_ms is None else raid_start_ms
        pull = route_clock_zero_ms + start
        if not self.schedule:
            return pull
        root = self.root_time_ms(route_clock_zero_ms, raid_start_ms=start)
        return min(pull, *(root + row.at_or_after_ms for row in self.schedule))


@dataclass(frozen=True)
class FrozenContinuousRouteLaneV1:
    lane_id: str
    cells: tuple[FrozenContinuousRouteCellV1, ...]
    static_equipment: tuple[tuple[str, int], ...]
    talents: tuple[tuple[str, int], ...]
    training_seeds: tuple[int, ...]

    def __post_init__(self) -> None:
        _nonempty(self.lane_id, "lane_id")
        if not self.cells or any(
            not isinstance(row, FrozenContinuousRouteCellV1)
            for row in self.cells
        ):
            raise TypeError("cells must be a nonempty typed tuple")
        ids = [row.encounter_id for row in self.cells]
        if len(ids) != len(set(ids)):
            raise ValueError("continuous route encounter IDs must be unique")
        starts = [row.raid_start_ms for row in self.cells]
        if starts != sorted(starts):
            raise ValueError("continuous route cells must follow raid time")
        if not self.static_equipment or any(
            not isinstance(slot, str)
            or not slot
            or isinstance(item_id, bool)
            or not isinstance(item_id, int)
            or item_id < 0
            for slot, item_id in self.static_equipment
        ):
            raise ValueError("static_equipment must be an explicit slot/item binding")
        if len({slot for slot, _ in self.static_equipment}) != len(
            self.static_equipment
        ):
            raise ValueError("static_equipment repeats a slot")
        if any(
            not isinstance(name, str)
            or not name
            or isinstance(rank, bool)
            or not isinstance(rank, int)
            or rank < 0
            for name, rank in self.talents
        ):
            raise ValueError("talents must be explicit name/rank pairs")
        if not self.training_seeds or any(
            isinstance(seed, bool) or not isinstance(seed, int) or seed < 0
            for seed in self.training_seeds
        ):
            raise ValueError("training_seeds must contain nonnegative integers")
        if len(set(self.training_seeds)) != len(self.training_seeds):
            raise ValueError("training_seeds must be unique")

    @property
    def route_identity(self) -> tuple[Any, ...]:
        return (
            tuple((row.encounter_id, row.raid_start_ms) for row in self.cells),
            self.static_equipment,
            self.talents,
        )


@dataclass(frozen=True)
class RoutePlayerStateWitnessV1:
    boundary: str
    encounter_id: str | None
    time_ms: int
    environment_generation: int
    dynamic_config_digest: str
    rage_current: float
    rage_maximum: float
    stance: str
    gcd_remaining_ms: int
    mh_swing_remaining_ms: int
    mh_swing_duration_ms: int
    oh_swing_remaining_ms: int | None
    swing_queue: Mapping[str, Any]
    current_cast: Mapping[str, Any] | None
    self_auras_and_procs: tuple[Mapping[str, Any], ...]
    cooldowns: tuple[Mapping[str, Any], ...]
    static_equipment: tuple[tuple[str, int], ...]
    autoattack_active: bool
    cumulative_effective_damage: float
    attackable_target_indexes: tuple[int, ...] = ()
    build_hash: str = ""
    cumulative_damage: float = 0.0

    def to_dict(self) -> JSONMap:
        return {
            "boundary": self.boundary,
            "encounter_id": self.encounter_id,
            "time_ms": self.time_ms,
            "environment_generation": self.environment_generation,
            "dynamic_config_digest": self.dynamic_config_digest,
            "rage_current": self.rage_current,
            "rage_maximum": self.rage_maximum,
            "stance": self.stance,
            "gcd_remaining_ms": self.gcd_remaining_ms,
            "mh_swing_remaining_ms": self.mh_swing_remaining_ms,
            "mh_swing_duration_ms": self.mh_swing_duration_ms,
            "oh_swing_remaining_ms": self.oh_swing_remaining_ms,
            "swing_queue": deepcopy(dict(self.swing_queue)),
            "current_cast": (
                None if self.current_cast is None else deepcopy(dict(self.current_cast))
            ),
            "self_auras_and_procs": [
                deepcopy(dict(row)) for row in self.self_auras_and_procs
            ],
            "cooldowns": [deepcopy(dict(row)) for row in self.cooldowns],
            "equipment_state": {
                "source": "IMMUTABLE_ROUTE_REQUEST_BINDING",
                "slots": [
                    {"slot": slot, "item_id": item_id}
                    for slot, item_id in self.static_equipment
                ],
            },
            "autoattack_active": self.autoattack_active,
            "cumulative_effective_damage": self.cumulative_effective_damage,
            "cumulative_damage": self.cumulative_damage,
            "build_hash": self.build_hash,
            "attackable_target_indexes": list(self.attackable_target_indexes),
        }


@dataclass(frozen=True)
class OnlineCooldownOpportunityV1:
    """One pre-action observation. No future cells, end times or outcomes."""

    encounter_id: str
    route_time_ms: int
    encounter_elapsed_ms: int
    resource_id: str
    action: ActionRef
    scheduled: bool
    native_legal: bool
    triggers_gcd: bool
    native_ready_in_ms: int
    resource_ready_in_ms: int
    shared_ready_in_ms: int
    quantity_remaining: int | None
    rage: float
    stance: str
    gcd_remaining_ms: int
    attackable_target_indexes: tuple[int, ...]

    @property
    def ready(self) -> bool:
        return (
            self.native_legal and self.native_ready_in_ms == 0
            and self.resource_ready_in_ms == 0 and self.shared_ready_in_ms == 0
            and self.quantity_remaining != 0
        )

    def to_dict(self) -> JSONMap:
        return {
            **vars(self),
            "action": self.action.to_wire(),
            "attackable_target_indexes": list(self.attackable_target_indexes),
            "ready": self.ready,
        }


@dataclass(frozen=True)
class AcceptedCooldownUseAuditV1:
    encounter_id: str
    resource_id: str
    action: ActionRef
    simulator_time_ms: int
    route_time_ms: int
    cooldown_duration_ms: int
    ready_in_ms_after_accept: int
    decision: OnlineCooldownOpportunityV1 | None = None
    track_a_before: TrackAStateV1 | None = None

    def to_dict(self) -> JSONMap:
        return {
            "encounter_id": self.encounter_id,
            "resource_id": self.resource_id,
            "action": self.action.to_wire(),
            "simulator_time_ms": self.simulator_time_ms,
            "route_time_ms": self.route_time_ms,
            "cooldown_duration_ms": self.cooldown_duration_ms,
            "ready_in_ms_after_accept": self.ready_in_ms_after_accept,
            "accepted_and_cooldown_started": True,
            **({"decision": self.decision.to_dict()} if self.decision else {}),
            **({"target_index": self.track_a_before.target_index,
                "classification": self.track_a_before.classification,
                "combat_age_ms": self.track_a_before.combat_age_ms} if self.track_a_before else {}),
        }


@dataclass(frozen=True)
class ContinuousRouteCellOutcomeV1:
    encounter_id: str
    raid_start_ms: int
    package_id: str | None
    entry_state: RoutePlayerStateWitnessV1
    exit_state: RoutePlayerStateWitnessV1
    receipts: tuple[Mapping[str, Any], ...]
    accepted_cooldown_uses: tuple[AcceptedCooldownUseAuditV1, ...]

    def to_dict(self) -> JSONMap:
        return {
            "encounter_id": self.encounter_id,
            "raid_start_ms": self.raid_start_ms,
            "package_id": self.package_id,
            "entry_state": self.entry_state.to_dict(),
            "exit_state": self.exit_state.to_dict(),
            "receipts": [deepcopy(dict(row)) for row in self.receipts],
            "accepted_cooldown_uses": [
                row.to_dict() for row in self.accepted_cooldown_uses
            ],
        }


@dataclass(frozen=True)
class RouteResourcePermissionV1:
    """A scheduler permission bound to an actual native spellbook entry."""

    resource_id: str
    action: ActionRef
    action_kind: str
    triggers_gcd: bool
    native_legal: bool
    personal_ms: int
    shared_group: str | None
    shared_lock_ms: int
    quantity: int | None
    personal_remaining_ms: int
    shared_remaining_ms: int
    native_remaining_ms: int


@dataclass(frozen=True)
class RouteCapabilityParityReceiptV1:
    build_hash: str
    dynamic_config_digest: str
    route_clock_zero_ms: int
    initial_time_ms: int
    permissions: tuple[RouteResourcePermissionV1, ...]
    initial_cooldown_offsets_ms: tuple[tuple[str, int], ...]
    missing_quantities: tuple[str, ...]

    def to_dict(self) -> JSONMap:
        return {
            **asdict(self),
            "permissions": [
                {**asdict(row), "action": row.action.to_wire()} for row in self.permissions
            ],
            "initial_cooldown_offsets_ms": dict(self.initial_cooldown_offsets_ms),
        }


@dataclass(frozen=True)
class ContinuousRouteReplayOutcomeV1:
    seed: int
    lane_id: str
    status: ContinuousRouteReplayStatusV1
    final_state: Mapping[str, Any]
    state_witnesses: tuple[RoutePlayerStateWitnessV1, ...] = ()
    cells: tuple[ContinuousRouteCellOutcomeV1, ...] = ()
    accepted_cooldown_uses: tuple[AcceptedCooldownUseAuditV1, ...] = ()
    invalid_reason: str | None = None
    schedule_mode: str = "frozen_exact"
    planned_uses: tuple[ExpectedAcceptedCooldownUseV1, ...] = ()
    initial_cooldown_offsets_ms: tuple[tuple[str, int], ...] = ()
    gate1_receipt: RouteCapabilityParityReceiptV1 | None = None
    capability_receipt: TrackACapabilityParityReceiptV1 | None = None
    death_gate_receipts: tuple[RouteDeathGateTransitionReceiptV1, ...] = ()
    track_a_at_load: TrackAStateV1 | None = None

    def __post_init__(self) -> None:
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise TypeError("seed must be an integer")
        _nonempty(self.lane_id, "lane_id")
        if self.schedule_mode not in ("frozen_exact", "online_reschedule"):
            raise ValueError("unknown schedule_mode")
        if not isinstance(self.status, ContinuousRouteReplayStatusV1):
            raise TypeError("status must be ContinuousRouteReplayStatusV1")
        if not isinstance(self.final_state, Mapping):
            raise TypeError("final_state must be a mapping")
        if self.status is ContinuousRouteReplayStatusV1.INVALID:
            if not isinstance(self.invalid_reason, str) or not self.invalid_reason:
                raise ValueError("INVALID outcome requires invalid_reason")
        elif self.invalid_reason is not None:
            raise ValueError("only INVALID outcome may carry invalid_reason")

    @property
    def effective_damage(self) -> float:
        return _effective_damage(self.final_state)

    @property
    def elapsed_ms(self) -> int:
        return _integer(self.final_state.get("time_ms"), "final time_ms")

    @property
    def realized_uses(self) -> tuple[AcceptedCooldownUseAuditV1, ...]:
        return self.accepted_cooldown_uses

    @property
    def reschedule_deltas(self) -> list[JSONMap]:
        """Pair occurrences by resource in order, even across wave boundaries."""
        remaining = defaultdict(deque)
        for index, row in enumerate(self.planned_uses):
            remaining[row.resource_id].append(index)
        deltas = []
        for index, actual in enumerate(self.realized_uses):
            indexes = remaining[actual.resource_id]
            planned_index = indexes.popleft() if indexes else None
            change = {"resource_id": actual.resource_id, "planned_index": planned_index,
                      "realized_index": index, "realized_encounter_id": actual.encounter_id}
            if planned_index is None:
                deltas.append({**change, "change": "added"})
                continue
            plan = self.planned_uses[planned_index]
            nearest = max(plan.earliest_route_time_ms,
                          min(actual.route_time_ms, plan.latest_route_time_ms))
            delta = actual.route_time_ms - nearest
            if delta or actual.encounter_id != plan.encounter_id or index != planned_index:
                deltas.append({**change, "change": "rescheduled",
                               "planned_encounter_id": plan.encounter_id,
                               "delta_from_window_ms": delta})
        for resource_id, indexes in remaining.items():
            for index in indexes:
                deltas.append({"resource_id": resource_id, "planned_index": index,
                               "realized_index": None, "change": "skipped",
                               "planned_encounter_id": self.planned_uses[index].encounter_id})
        return deltas

    def compact_dict(self) -> JSONMap:
        complete = self.status is ContinuousRouteReplayStatusV1.COMPLETE
        return {
            "seed": self.seed,
            "lane_id": self.lane_id,
            "status": self.status.value,
            "effective_damage": self.effective_damage if complete else None,
            "elapsed_ms": self.elapsed_ms if complete else None,
            "invalid_reason": self.invalid_reason,
            "single_live_session": True,
            "schedule_mode": self.schedule_mode,
            "initial_cooldown_offsets_ms": dict(self.initial_cooldown_offsets_ms),
            "gate1_receipt": self.gate1_receipt.to_dict() if self.gate1_receipt else None,
            "capability_receipt": self.capability_receipt.to_dict() if self.capability_receipt else None,
            "death_gate_receipts": [asdict(row) for row in self.death_gate_receipts],
            "planned_uses": [row.to_dict() for row in self.planned_uses],
            "realized_uses": [row.to_dict() for row in self.realized_uses],
            "reschedule_deltas": self.reschedule_deltas,
            "state_witness_count": len(self.state_witnesses),
            "accepted_cooldown_uses": [
                row.to_dict() for row in self.accepted_cooldown_uses
            ],
        }


class ContinuousRouteReplayV1(Protocol):
    lane: FrozenContinuousRouteLaneV1

    def replay(self, seed: int) -> ContinuousRouteReplayOutcomeV1: ...


@dataclass(frozen=True)
class ExplicitPerSeedRouteStartResolverV1:
    """Apply one explicitly observed, allocator-safe timing perturbation.

    V1 intentionally refuses an edge-dependent profile and refuses the joint
    composition of two nonzero package profiles.  Neither case is represented
    by the current scalar route planner.  No missing seed is interpolated.
    """

    expected_route_case_id: str
    route_encounter_ids: tuple[str, ...]
    baseline_start_ms: tuple[int, ...]
    profiles: tuple[RouteTimingShiftProfileV1, ...]

    def __post_init__(self) -> None:
        _nonempty(self.expected_route_case_id, "expected_route_case_id")
        if not self.route_encounter_ids or len(self.route_encounter_ids) != len(
            set(self.route_encounter_ids)
        ):
            raise ValueError("route_encounter_ids must be nonempty and unique")
        if len(self.baseline_start_ms) != len(self.route_encounter_ids) or any(
            type(value) is not int or value < 0
            for value in self.baseline_start_ms
        ):
            raise ValueError(
                "baseline_start_ms must cover the ordered route with nonnegative integers"
            )
        if any(
            not isinstance(row, RouteTimingShiftProfileV1)
            for row in self.profiles
        ):
            raise TypeError("profiles must contain RouteTimingShiftProfileV1")
        keys = [row.package_key for row in self.profiles]
        if len(keys) != len(set(keys)):
            raise ValueError("timing profiles repeat a package key")
        if any(
            row.route_case_id != self.expected_route_case_id
            for row in self.profiles
        ):
            raise ValueError("timing profile has a different route_case_id")
        if any(
            row.route_encounter_ids != self.route_encounter_ids
            for row in self.profiles
        ):
            raise ValueError("timing profile has a different encounter route")
        edge_dependent = [
            row.package_key
            for row in self.profiles
            if not row.is_persistent_per_seed
        ]
        if edge_dependent:
            raise ValueError(
                "edge-dependent route timing cannot drive continuous replay v1: "
                + repr(edge_dependent)
            )
        nonzero = [row for row in self.profiles if not row.is_exact_zero]
        if len(nonzero) > 1:
            raise ValueError(
                "independent package profiles do not prove multi-package timing "
                "composition: " + repr([row.package_key for row in nonzero])
            )
        seed_panels = {row.seeds for row in self.profiles}
        if len(seed_panels) > 1:
            raise ValueError("timing profiles use different paired seed panels")

    @property
    def seeds(self) -> tuple[int, ...]:
        return self.profiles[0].seeds if self.profiles else ()

    def __call__(self, seed: int, cell: FrozenContinuousRouteCellV1) -> int:
        try:
            route_index = self.route_encounter_ids.index(cell.encounter_id)
        except ValueError as error:
            raise ContinuousRouteReplayV1Error(
                "timing resolver received an unknown route cell"
            ) from error
        if not self.profiles:
            return self.baseline_start_ms[route_index]
        if seed not in self.seeds:
            raise ContinuousRouteReplayV1Error(
                f"timing profile has no explicit paired shift for seed {seed}"
            )
        shift = 0
        for profile in self.profiles:
            if profile.is_exact_zero:
                continue
            source_index = profile.route_encounter_ids.index(
                profile.source_encounter_id
            )
            if route_index <= source_index:
                continue
            # Persistent-per-seed validation above makes every downstream row
            # identical for this seed; use the exact current-cell row anyway.
            downstream = next(
                row for row in profile.downstream
                if row.route_index == route_index
            )
            shift = dict(downstream.seed_shifts_ms)[seed]
        resolved = self.baseline_start_ms[route_index] + shift
        if resolved < 0:
            raise ContinuousRouteReplayV1Error(
                "explicit calibrated start shift moves a cell before route zero"
            )
        return resolved


def build_explicit_route_start_resolver_v1(
    plan: FrozenBurstRoutePlanV1,
    lane: FrozenContinuousRouteLaneV1,
    *,
    expected_route_case_id: str,
    profiles: Sequence[RouteTimingShiftProfileV1],
) -> ExplicitPerSeedRouteStartResolverV1:
    """Bind explicit profile seeds to the exact selected package route."""

    if not isinstance(plan, FrozenBurstRoutePlanV1):
        raise TypeError("plan must be FrozenBurstRoutePlanV1")
    if not isinstance(lane, FrozenContinuousRouteLaneV1):
        raise TypeError("lane must be FrozenContinuousRouteLaneV1")
    rows = tuple(profiles)
    assigned = {
        (row.encounter_id, row.package.package_id): row
        for row in plan.planner_schedule.assignments
    }
    unknown = [row.package_key for row in rows if row.package_key not in assigned]
    if unknown:
        raise ValueError(
            "timing profile does not describe a selected route package: "
            + repr(unknown)
        )
    for profile in rows:
        assignment = assigned[profile.package_key]
        measured_bounds = profile.persistent_shift_bounds()
        allocated_increment = (
            assignment.downstream_route_shift_ms_min
            - assignment.route_start_shift_ms_min,
            assignment.downstream_route_shift_ms_max
            - assignment.route_start_shift_ms_max,
        )
        if measured_bounds != allocated_increment:
            raise ValueError(
                "explicit timing profile differs from the shift increment used "
                "by the frozen route allocator for "
                f"{profile.package_key!r}: profile={measured_bounds!r}, "
                f"allocator={allocated_increment!r}"
            )
    supplied = {row.package_key for row in rows}
    route_ids = tuple(row.encounter_id for row in lane.cells)
    plan_ids = tuple(row.encounter_id for row in plan.encounters)
    if route_ids != plan_ids:
        raise ValueError("continuous lane differs from frozen plan encounter order")
    missing = [
        key
        for key in assigned
        if route_ids.index(key[0]) < len(route_ids) - 1
        and key not in supplied
    ]
    if missing:
        raise ValueError(
            "selected package with a downstream route edge lacks an explicit "
            "paired timing profile (zero shifts must also be observed): "
            + repr(missing)
        )
    return ExplicitPerSeedRouteStartResolverV1(
        expected_route_case_id=expected_route_case_id,
        route_encounter_ids=route_ids,
        baseline_start_ms=tuple(row.raid_start_ms for row in lane.cells),
        profiles=rows,
    )


def build_frozen_burst_route_lane_v1(
    plan: FrozenBurstRoutePlanV1,
    *,
    lane_id: str,
    lane: str,
    cooldown_bindings: Sequence[CooldownActionBindingV1],
    target_gates_by_encounter: Mapping[str, RuntimeTargetGateV1] | None = None,
) -> FrozenContinuousRouteLaneV1:
    """Bind selected/baseline tables to exact planner cooldown expectations."""

    if not isinstance(plan, FrozenBurstRoutePlanV1):
        raise TypeError("plan must be FrozenBurstRoutePlanV1")
    if lane not in {"candidate", "baseline"}:
        raise ValueError("lane must be candidate or baseline")
    bindings = tuple(cooldown_bindings)
    if any(not isinstance(row, CooldownActionBindingV1) for row in bindings):
        raise TypeError("cooldown_bindings must contain CooldownActionBindingV1")
    by_resource = {row.resource_id: row for row in bindings}
    if len(by_resource) != len(bindings):
        raise ValueError("continuous route v1 requires one action per resource_id")
    tables = plan.encounters if lane == "candidate" else plan.baselines
    if not tables:
        raise ValueError("frozen route has no action tables")
    assignments = {
        row.encounter_id: row for row in plan.planner_schedule.assignments
    }
    gates = dict(target_gates_by_encounter or {})
    unknown_gates = set(gates) - {row.encounter_id for row in tables}
    if unknown_gates:
        raise ValueError(f"target gates name unknown encounters: {sorted(unknown_gates)}")

    equipment = tables[0].starting_equipment
    talents = tables[0].talents
    if any(row.starting_equipment != equipment for row in tables):
        raise ContinuousRouteReplayV1Error(
            "continuous route tables disagree on immutable starting equipment"
        )
    if any(row.talents != talents for row in tables):
        raise ContinuousRouteReplayV1Error(
            "continuous route tables disagree on frozen talents"
        )

    cells: list[FrozenContinuousRouteCellV1] = []
    training: set[int] = set()
    for table in tables:
        if not isinstance(table, FrozenEncounterActionTableV1):
            raise TypeError("route table has the wrong type")
        training.update(table.training_seeds)
        expected: list[ExpectedAcceptedCooldownUseV1] = []
        if lane == "candidate":
            assignment = assignments.get(table.encounter_id)
            if table.namespaced_package_id is None:
                if assignment is not None:
                    raise ContinuousRouteReplayV1Error(
                        "planner assignment has no selected candidate action table"
                    )
            else:
                if (
                    assignment is None
                    or assignment.package.package_id != table.namespaced_package_id
                ):
                    raise ContinuousRouteReplayV1Error(
                        "selected action table differs from planner assignment"
                    )
                for use in assignment.package.uses:
                    binding = by_resource.get(use.resource_id)
                    if binding is None:
                        raise ContinuousRouteReplayV1Error(
                            f"no simulator action binds cooldown resource {use.resource_id!r}"
                        )
                    if use.action is not None and binding.action != use.action:
                        raise ContinuousRouteReplayV1Error(
                            "planner and simulator activation identities differ"
                        )
                    if binding.cooldown_ms != use.cooldown_ms:
                        raise ContinuousRouteReplayV1Error(
                            "planner and simulator cooldown durations differ for "
                            f"{use.resource_id!r}"
                        )
                    expected.append(ExpectedAcceptedCooldownUseV1(
                        encounter_id=table.encounter_id,
                        resource_id=use.resource_id,
                        action=binding.action,
                        cooldown_ms=use.cooldown_ms,
                        earliest_route_time_ms=(
                            assignment.raid_start_ms
                            + assignment.route_start_shift_ms_min
                            + use.use_window_start_ms
                        ),
                        latest_route_time_ms=(
                            assignment.raid_start_ms
                            + assignment.route_start_shift_ms_max
                            + use.use_at_ms
                        ),
                    ))
        cells.append(FrozenContinuousRouteCellV1(
            encounter_id=table.encounter_id,
            raid_start_ms=table.raid_start_ms,
            pull_time_ms=table.pull_time_ms,
            schedule=table.schedule,
            expected_cooldown_uses=tuple(expected),
            target_gate=gates.get(table.encounter_id),
            package_id=(
                table.namespaced_package_id if lane == "candidate" else None
            ),
        ))
    return FrozenContinuousRouteLaneV1(
        lane_id=lane_id,
        cells=tuple(cells),
        static_equipment=equipment,
        talents=talents,
        training_seeds=tuple(sorted(training)),
    )


# v29 uses spell identities for some item activations (notably Jom Gabbar).
_ITEM_BY_ACTIVATION = {
    **ACTIVATION_ITEM_IDS_V1, **TRINKET_ITEM_BY_EFFECT, 45425: 61181, 46102: 56113,
}
# sim/core/consumes.go makePotionActivationInternal plus observed Nature Protection.
_POTIONS = {
    858, 929, 1710, 3385, 3827, 3928, 4623, 5631, 5633, 6149,
    13442, 13443, 13444, 13446, 13455, 13458, 61181,
}
_MACRO_SPELLS = {1719, 2687, 12292, 12328, 18499, 20572, 20600, 26297}
_ON_USE_ITEMS = _POTIONS | set(_ITEM_BY_ACTIVATION.values())
_SHARED_MS = {"combat_potion": 120_000, "engineering_explosive": 60_000,
              "attack_speed_buff": 10_000}


def _item_id(action: ActionRef) -> int:
    return action.item_id or _ITEM_BY_ACTIVATION.get(action.spell_id, 0)


def _group(item_id: int, hint: str) -> str | None:
    if item_id in _POTIONS:
        return "combat_potion"
    if item_id == 12450:
        return "attack_speed_buff"
    if item_id == 10646:
        return "engineering_explosive"
    if item_id in TRINKET_CLOCKS:
        return TRINKET_CLOCKS[item_id].shared_group
    return hint


class _OnlineCooldownLedgerV1:
    """One seed's remaining inventory and absolute route-clock deadlines."""

    def __init__(
        self,
        bindings: Sequence[CooldownActionBindingV1],
        equipment: tuple[tuple[str, int], ...],
        quantities: Mapping[str, int],
        offsets: Mapping[str, int],
    ) -> None:
        self.bindings = {row.action: row for row in bindings}
        self.deadlines: dict[str, int] = {}
        self.shared: dict[str, int] = {}
        self.quantity = dict(quantities)
        self.group: dict[str, str | None] = {}
        self.lock_ms: dict[str, int] = {}
        slots = dict(equipment)
        # Simulator search tables enumerate equipment from 00. Chronicle
        # inventory exports use WoW's one-based 13/14 numbering.
        zero_based = "slot_00" in slots or ("slot_12" in slots and "slot_14" not in slots)
        trinkets = {
            slot: slots.get(f"slot_{slot - int(zero_based)}", slots.get(f"trinket_{slot}"))
            for slot in (13, 14)
        }
        for row in bindings:
            item = _item_id(row.action)
            key = row.resource_id
            hint = row.cooldown_group
            if (row.action_kind.upper() == "TRINKET" or key.startswith("trinket.")
                    or (item and item in trinkets.values())):
                hint = "trinket"
            elif row.action_kind.upper() == "POTION":
                hint = "combat_potion"
            group = self.group[key] = (None if row.action.spell_id in _MACRO_SPELLS
                                       else _group(item, hint))
            clock = TRINKET_CLOCKS.get(item)
            self.lock_ms[key] = (clock.shared_lock_ms if clock else
                                 _SHARED_MS.get(group, row.cooldown_ms) if group else 0)
            if clock or "trinket" in hint.lower():
                if not clock or (row.action, row.cooldown_ms) != (clock.action, clock.personal_ms):
                    raise ContinuousRouteReplayV1Error(f"{key} invalid native trinket binding or duration")
                expected_slot = next(
                    (slot for slot in trinkets if key in {f"trinket.slot_{slot}", f"trinket_slot_{slot}"}),
                    None,
                )
                if (not item or item not in trinkets.values()
                        or expected_slot and trinkets[expected_slot] != item):
                    raise ContinuousRouteReplayV1Error(f"{key} trinket is not equipped")
            elif item or group in _SHARED_MS or row.action_kind.upper() in {
                "ITEM", "CONSUMABLE", "POTION", "ENGINEERING_EXPLOSIVE",
            }:
                # Absence of a bag count is never proof of an unlimited supply.
                self.quantity.setdefault(key, 0)
                if item == 12450 and row.cooldown_ms != 60_000:
                    raise ContinuousRouteReplayV1Error("Juju Flurry requires its native 60s cooldown")

        # A preceding use of a different (even now unequipped) item can
        # still lock a shared group. Offsets are last GO relative to pull.
        for key, at in offsets.items():
            numeric = int(key) if key.isdecimal() else None
            item = _ITEM_BY_ACTIVATION.get(numeric, numeric)
            group = _group(item, "") if item else ""
            if group:
                lock = (TRINKET_CLOCKS[item].shared_lock_ms if item in TRINKET_CLOCKS
                        else _SHARED_MS[group])
                self._lock(group, at, lock)
            for row in bindings:
                if key == row.resource_id or (
                    numeric and (row.action.spell_id == numeric
                                 or item and _item_id(row.action) == item)
                ):
                    self._start(row, at)

    def _lock(self, group: str | None, at: int, cooldown: int) -> None:
        if group is None:
            return
        until = at + cooldown
        self.shared[group] = max(until, self.shared.get(group, until))

    def _start(self, row: CooldownActionBindingV1, at: int) -> None:
        until = at + row.cooldown_ms
        key = row.resource_id
        self.deadlines[key] = max(until, self.deadlines.get(key, until))
        self._lock(self.group[key], at, self.lock_ms[key])

    def remaining(self, key: str, now: int) -> tuple[int, int]:
        group = self.group[key]
        return (max(0, self.deadlines.get(key, now) - now),
                max(0, self.shared.get(group, now) - now) if group else 0)

    def observe(
        self, row: CooldownActionBindingV1, native: AvailableAction,
        state: Mapping[str, Any], encounter: str, zero: int, start: int, scheduled: bool,
    ) -> OnlineCooldownOpportunityV1:
        now = _integer(state["time_ms"], "decision time_ms") - zero
        own, shared = self.remaining(row.resource_id, now)
        return OnlineCooldownOpportunityV1(
            encounter_id=encounter, route_time_ms=now, encounter_elapsed_ms=now - start,
            resource_id=row.resource_id, action=row.action, scheduled=scheduled,
            native_legal=native.legal, triggers_gcd=native.triggers_gcd,
            native_ready_in_ms=native.ready_in_ms, resource_ready_in_ms=own,
            shared_ready_in_ms=shared, quantity_remaining=self.quantity.get(row.resource_id),
            rage=state["power"]["current"], stance=state["stance"],
            gcd_remaining_ms=state["gcd_remaining_ms"],
            attackable_target_indexes=_live_targets(state),
        )

    def check(self, decision: OnlineCooldownOpportunityV1) -> None:
        key = decision.resource_id
        row = self.bindings.get(decision.action)
        if not row or row.resource_id != key:
            raise ContinuousRouteReplayV1Error("unbound online cooldown")
        if decision.quantity_remaining != self.quantity.get(key) or self.quantity.get(key) == 0:
            raise ContinuousRouteReplayV1Error(f"{key} quantity budget exhausted or missing")
        own, shared = self.remaining(key, decision.route_time_ms)
        if (own, shared) != (decision.resource_ready_in_ms, decision.shared_ready_in_ms):
            raise ContinuousRouteReplayV1Error("reported resource clocks disagree with activation history")
        if own or shared or not decision.ready:
            raise ContinuousRouteReplayV1Error(
                f"{key} is not ready: native={decision.native_ready_in_ms}, "
                f"resource={own}, shared={self.group[key]}:{shared}"
            )

    def commit(self, use: AcceptedCooldownUseAuditV1) -> None:
        decision = use.decision
        row = self.bindings.get(use.action)
        if (not row or not decision or decision.action != use.action
                or decision.resource_id != use.resource_id
                or decision.encounter_id != use.encounter_id
                or decision.route_time_ms != use.route_time_ms
                or use.cooldown_duration_ms != row.cooldown_ms
                or use.ready_in_ms_after_accept != row.cooldown_ms):
            raise ContinuousRouteReplayV1Error("online activation lacks matching native evidence")
        self.check(decision)
        self._start(row, use.route_time_ms)
        if use.resource_id in self.quantity:
            self.quantity[use.resource_id] -= 1


class _RouteLoaderV1:
    """Expose one native load and read-only queries, never prefix activations."""

    def __init__(self, bridge: Any, seed: int) -> None:
        self._bridge = bridge
        self._seed = seed
        self.loaded = False
        self.state_at_load: JSONMap | None = None
        self.build_hash = ""
        self.player: Mapping[str, Any] | None = None
        self.target_names: tuple[str, ...] = ()
        self.checkpoint: Mapping[str, Any] | None = None

    def __getattr__(self, name: str) -> Any:
        if name in {"state", "actions"}:
            return getattr(self._bridge, name)
        if name not in {"load", "load_dynamic_v4", "load_dynamic_v5", "load_dynamic_v6"}:
            raise ContinuousRouteReplayV1Error(f"raw loader cannot issue {name} before cooldown audit")

        def load(*args: Any, **kwargs: Any) -> Any:
            if self.loaded:
                raise ContinuousRouteReplayV1Error("raw loader attempted a second route load")
            self.loaded = True
            request = args[0] if args else kwargs.get("request")
            if isinstance(request, Mapping):
                seed = args[1] if len(args) > 1 else kwargs.get("seed")
                dynamic = args[2] if len(args) > 2 else kwargs.get("dynamic", kwargs.get("config"))
                gates = args[3] if name == "load_dynamic_v6" and len(args) > 3 else kwargs.get("route_gates")
                environment = dynamic.to_wire() if dynamic else {}
                checkpoint_index = 4 if name == "load_dynamic_v6" else 3
                checkpoint = (args[checkpoint_index] if len(args) > checkpoint_index
                              else kwargs.get("player_state"))
                self.player = deepcopy(request["raid"]["parties"][0]["players"][0])
                self.target_names = tuple(t.get("name", "") for t in request["encounter"]["targets"])
                self.checkpoint = checkpoint.to_wire() if checkpoint is not None else None
                self.build_hash = native_build_hash(
                    request, environment, gates.to_wire() if gates else None,
                    self.checkpoint,
                )
            else:
                # Non-dynamic bridge protocol load(seed) binds equipment and
                # talents through the immutable lane, with a native config digest.
                seed = args[0] if args else kwargs.get("seed")
            if type(seed) is not int or seed != self._seed:
                raise ContinuousRouteReplayV1Error("raw loader changed the evaluation seed")
            result = getattr(self._bridge, name)(*args, **kwargs)
            raw = result if isinstance(result, Mapping) else getattr(result, "state", None)
            self.state_at_load = deepcopy(dict(_mapping(raw, "native route load state")))
            return result

        return load


def _verify_pristine_load(
    initial: RoutePlayerStateWitnessV1, receipt: RouteCapabilityParityReceiptV1,
    checkpoint: Mapping[str, Any] | None, *, development_checkpoints: bool = False,
) -> None:
    # A checkpoint may restore clocks. The simulator starts at time zero,
    # even when the pull has a positive route_clock_zero_ms offset.
    checkpoint = checkpoint or {}
    if (initial.time_ms != 0 or initial.cumulative_damage != 0
            or initial.cumulative_effective_damage != 0 or initial.current_cast is not None
            or initial.swing_queue.get("kind") != "NONE" or initial.swing_queue.get("status") != "NONE"
            or initial.gcd_remaining_ms != checkpoint.get("gcd_remaining_ms", 0)):
        raise ContinuousRouteReplayV1Error("Gate 1: route requires a pristine native load at 0ms")
    # A matching historical shared lock cannot prove that the loader did
    # not spend a different item. Scored native clocks require a checkpoint.
    restored = {ActionRef.from_wire(row["action"]): row["remaining_ms"]
                for row in checkpoint.get("cooldowns", ())}
    # Unscored synthetic checkpoints can model an action's own history.
    simulated = {r.action for r in receipt.permissions} if development_checkpoints else set()
    for row in initial.cooldowns:
        action = ActionRef.from_wire(row["action"])
        if action not in simulated and row["ready_in_ms"] != restored.get(action, 0):
            raise ContinuousRouteReplayV1Error(f"Gate 1: unexpected native load cooldown for {action}")


def _live_targets(state: Mapping[str, Any]) -> tuple[int, ...]:
    return tuple(row["target_index"] for row in _target_states(state)
                 if row.get("attackable") and not row.get("dead"))


class _WaveEnded(Exception):
    """Terminate a scheduled wait/guard as soon as its predecessor clears."""

    def __init__(self, state: Mapping[str, Any]) -> None:
        self.state = dict(state)


def _require_wave_membership(state: Mapping[str, Any], members: tuple[int, ...]) -> None:
    live = _live_targets(state)
    if not live or not set(live).issubset(members) or state.get("target_index") not in live:
        raise ContinuousRouteReplayV1Error("live targets do not belong to the unlocked encounter")


def _await_unlock(
    bridge: Any, state: JSONMap, gate_index: int,
) -> tuple[JSONMap, int]:
    """Wait on the predecessor, never on the recorded successor start."""
    while True:
        gate = bridge.route_death_gate_state(state).gates[gate_index]
        if state.get("finished"):
            raise ContinuousRouteReplayV1Error("route finished before the native successor unlock")
        if gate.status == ROUTE_GATE_APPLIED:
            if gate.unlock_at_ms is None or gate.unlock_at_ms > state["time_ms"]:
                raise ContinuousRouteReplayV1Error("invalid native unlock timestamp")
            # A relative successor horizon delays publication of the final
            # transition receipt. Its binding still reports UNLOCK_APPLIED
            # live, and scoring requires the completed receipt in both cases.
            if gate.successor_horizon_ms is None:
                receipts = bridge.route_death_gate_receipts().receipts
                if (len(receipts) != gate_index + 1
                        or receipts[-1].gate_index != gate_index
                        or receipts[-1].fired_at_ms != gate.unlock_at_ms
                        or receipts[-1].status != ROUTE_GATE_APPLIED):
                    raise ContinuousRouteReplayV1Error("missing native unlock receipt")
            dead = {row["target_index"] for row in _target_states(state) if row.get("dead")}
            if not dead.issuperset(gate.predecessor_target_indexes):
                raise ContinuousRouteReplayV1Error("native unlock has a living predecessor")
            _require_wave_membership(state, gate.unlock_target_indexes)
            return state, gate.unlock_at_ms
        # A wait longer than the gap can overshoot the new wave. Native idle
        # advance bridges the rest of the gap once the predecessor is dead.
        before = state["time_ms"]
        state = _advance_to_input(bridge, bridge.wait(gate.gap_ms + 1))
        if state["time_ms"] <= before and not state.get("finished"):
            raise ContinuousRouteReplayV1Error("waiting for native unlock made no progress")


def _execution_receipt(
    template: TrackACapabilityParityReceiptV1 | None, initial: RoutePlayerStateWitnessV1,
    loaded: TrackAStateV1 | None, uses: tuple[AcceptedCooldownUseAuditV1, ...],
) -> TrackACapabilityParityReceiptV1 | None:
    """Take policy and budget from the template, execution evidence from this replay only."""
    if template is None:
        return None
    if (loaded is None or loaded.now_ms != initial.time_ms or template.build_hash != initial.build_hash
            or loaded.attackable_target_indexes != initial.attackable_target_indexes
            or loaded.stance != initial.stance.lower() or loaded.rage != initial.rage_current
            or template.dynamic_config_digest != initial.dynamic_config_digest):
        raise ContinuousRouteReplayV1Error("Gate 1: disconnected Track A load")
    permissions = dict(template.permissions)
    resources = {r.action: r for r in template.resources if r.action}
    ready, eligible, accepted = Counter(), Counter(), Counter()
    # Observe load even on a lane that waits throughout. Subsequent observations
    # are taken immediately before a realized action, including same-tick uses.
    for use in (None, *uses):
        state = loaded if use is None else use.track_a_before
        if state is None or not 0 <= state.target_index < len(template.target_registry):
            raise ContinuousRouteReplayV1Error("Gate 1: missing Track A target observation")
        target = template.target_registry[state.target_index]
        if (state.target_max_hp != target.max_hp or state.classification != target.classification
                or state.target_name != target.name
                or state.equipped != {13: template.gear[12], 14: template.gear[13]}):
            raise ContinuousRouteReplayV1Error("Gate 1: target or equipment differs from policy receipt")
        micro = template.profile.eligible_resources(state)
        allowed = set()
        for row in template.resources:
            key = row.key
            if (state.now_ms < row.initial_remaining_ms or not state.ready(RESOURCE_ACTION_KEYS[key])
                    or row.quantity is not None and row.quantity <= accepted[key]):
                continue
            ready[key] += 1
            if (not permissions[key] or state.target_index not in state.attackable_target_indexes
                    or key == "sweeping_strikes" and state.target_index not in template.sweep_primaries):
                continue
            if row.owner == "micro" and key in micro:
                allowed.add(key)
            elif (row.owner == "macro" and use and row.action == use.action
                  and macro_allowed(template, permissions, key, state)):
                allowed.add(key)
        eligible.update(allowed)
        if use is None:
            continue
        resource = resources.get(use.action)
        decision = use.decision
        if (resource is None or resource.key not in allowed or decision is None or not decision.ready
                or (not decision.scheduled and resource.owner != "macro")
                or state.now_ms != use.simulator_time_ms or state.rage != decision.rage
                or state.stance != decision.stance.lower() or state.gcd_remaining_ms != decision.gcd_remaining_ms
                or state.attackable_target_indexes != decision.attackable_target_indexes):
            raise ContinuousRouteReplayV1Error(
                f"Gate 1: unauthorized {use.resource_id} activation at {use.simulator_time_ms}ms "
                f"on {state.classification} target {state.target_index}"
            )
        accepted[resource.key] += 1
    evidence = tuple((r.key, ResourceEvidenceV1(
        ready[r.key], eligible[r.key], accepted[r.key],
        r.quantity - accepted[r.key] if r.quantity is not None else None,
    )) for r in template.resources)
    return replace(
        template, environment_generation=initial.environment_generation, observations=len(uses) + 1,
        readiness_checks=ready["trinket_slot_13"] + ready["trinket_slot_14"], evidence=evidence,
    )


class _CooldownAuditedBridgeV1:
    def __init__(
        self,
        bridge: Any,
        bindings: Sequence[CooldownActionBindingV1],
        *,
        route_clock_zero_ms: int,
        ledger: _OnlineCooldownLedgerV1,
        gate: Callable[[OnlineCooldownOpportunityV1], bool] | None = None,
    ) -> None:
        self.ledger = ledger
        self.wave_index: int | None = None
        self.wave_members: tuple[int, ...] = ()
        self._gate = gate
        self._injected: set[ActionRef] = set()
        self.retry_on_rejection = (
            frozenset(row.action for row in bindings) if isinstance(gate, CausalMEOccurrenceQueueV1)
            else frozenset()
        )
        self._bridge = bridge
        self._by_action = {row.action: row for row in bindings}
        if len(self._by_action) != len(tuple(bindings)):
            raise ValueError("cooldown bindings repeat an ActionRef")
        self._route_clock_zero_ms = route_clock_zero_ms
        self.current_encounter_id: str | None = None
        self.current_start_ms = 0
        self.accepted: list[AcceptedCooldownUseAuditV1] = []
        self.track_a: TrackAPressSessionV1 | None = None

    def __getattr__(self, name: str) -> Any:
        return getattr(self._bridge, name)

    def set_target(self, target_index: int) -> Any:
        result = self._bridge.set_target(target_index)
        if self.track_a:
            # Preserve Cat's per-primary combat age through explicit retargets.
            self.track_a.visible_state(result.state, ())
        return result

    def check_wave(self, state: Mapping[str, Any]) -> None:
        if self.wave_index is None:
            return
        if state.get("finished"):
            raise _WaveEnded(state)
        gates = self._bridge.route_death_gate_state(state).gates
        if self.wave_index < len(gates) and gates[self.wave_index].triggered_at_ms is not None:
            raise _WaveEnded(state)
        if state.get("needs_input"):
            _require_wave_membership(state, self.wave_members)

    def advance(self) -> JSONMap:
        state = self._bridge.advance()
        self.check_wave(state)
        return state

    def wait(self, duration: int) -> JSONMap:
        if self.wave_index is None:
            return self._bridge.wait(duration)
        state = self._bridge.state()
        gates = self._bridge.route_death_gate_state(state).gates
        if self.wave_index == len(gates):
            return self._bridge.wait(duration)
        # Do not let a long plan or guard wait consume the successor's time.
        end = state["time_ms"] + duration
        while state["time_ms"] < end and not state.get("finished"):
            before = state["time_ms"]
            step = min(end - before, gates[self.wave_index].gap_ms + 1)
            state = _advance_to_input(self._bridge, self._bridge.wait(step))
            self.check_wave(state)
            if state["time_ms"] <= before and not state.get("finished"):
                raise ContinuousRouteReplayV1Error("native predecessor wait made no progress")
        return state

    def _selected(self, action: ActionRef, *, scheduled: bool) -> bool:
        assert self._gate is not None and self.current_encounter_id
        state = self._bridge.state()
        self.check_wave(state)
        native = next(row for row in self._bridge.actions() if row.action == action)
        decision = self.ledger.observe(
            self._by_action[action], native, state, self.current_encounter_id,
            self._route_clock_zero_ms, self.current_start_ms, scheduled,
        )
        selected = self._gate(decision)
        if type(selected) is not bool:
            raise TypeError("online_cooldown_gate must return a boolean")
        if selected and not scheduled:
            self._injected.add(action)
        return selected

    def select_operations(
        self, operations: tuple[ScheduledOperation, ...],
    ) -> Iterator[ScheduledOperation]:
        """Yield one action at a time so each gate sees actual earlier activations."""
        self._injected.clear()
        scheduled = {op.action for op in operations}
        terminal = None
        for op in operations:
            if op.kind in (ScheduledOperationKind.ACT_GCD, ScheduledOperationKind.WAIT):
                terminal = op
            elif op.action not in self._by_action or self._selected(op.action, scheduled=True):
                yield op

        gcd_actions = {row.action for row in self._bridge.actions() if row.triggers_gcd}
        for action in self._by_action:
            if action not in scheduled and action not in gcd_actions and self._selected(action, scheduled=False):
                yield ScheduledOperation(ScheduledOperationKind.ACT_OFF_GCD, action)

        gcd = None
        for action in self._by_action:
            if action not in scheduled and action in gcd_actions and self._selected(action, scheduled=False):
                if gcd:
                    if isinstance(self._gate, CausalMEOccurrenceQueueV1):
                        break
                    raise ContinuousRouteReplayV1Error("online gate chose multiple GCD actions")
                gcd = ScheduledOperation(ScheduledOperationKind.ACT_GCD, action)
        if gcd:
            yield gcd
        elif terminal and (terminal.action not in self._by_action
                           or self._selected(terminal.action, scheduled=True)):
            yield terminal

    def act(self, action: ActionRef, *, attempt_id: str | None = None) -> Any:
        if self.wave_index is not None:
            self.check_wave(self._bridge.state())
        binding = self._by_action.get(action)
        decision = None
        before = None
        actions = self._bridge.actions()
        native = {row.action: row for row in actions}[action]
        if binding is None:
            if _item_id(action) or action.spell_id in _MACRO_SPELLS:
                raise ContinuousRouteReplayV1Error(f"missing online cooldown binding: {action}")
            if not native.legal or native.ready_in_ms:
                raise ContinuousRouteReplayV1Error(f"native action is not ready: {action}")
        else:
            if self.current_encounter_id is None:
                raise ContinuousRouteReplayV1Error("cooldown outside a route cell")
            raw = self._bridge.state()
            decision = self.ledger.observe(
                binding, native, raw, self.current_encounter_id,
                self._route_clock_zero_ms, self.current_start_ms, action not in self._injected,
            )
            self.ledger.check(decision)
            if self.track_a:
                self.track_a.observe_results(self._bridge)
                for event in self._bridge.dynamic_damage_receipts().receipts:
                    if event.retargeted_to == raw["target_index"] and event.time_ms >= self.track_a._last_seen_ms:
                        self.track_a._retarget = (event.time_ms, event.retargeted_to)
                before = self.track_a.visible_state(raw, actions)
        result = self._bridge.act(action, attempt_id=attempt_id)
        if not bool(getattr(result, "casted", False)):
            return result
        if binding is None:
            # Ordinary rotational and stance clocks remain native-controlled.
            # Verify their starts too, without counting them as macro proposals.
            if native.cooldown_duration_ms:
                after = {row.action: row for row in self._bridge.actions()}
                if action not in after or after[action].ready_in_ms != native.cooldown_duration_ms:
                    raise ContinuousRouteReplayV1Error(f"native cooldown failed to start: {action}")
            return result
        if self.current_encounter_id is None:
            raise ContinuousRouteReplayV1Error(
                "a tracked cooldown was accepted outside a route cell"
            )
        after = {row.action: row for row in self._bridge.actions()}
        observed = after.get(action)
        if observed is None:
            raise ContinuousRouteReplayV1Error(
                "accepted cooldown action disappeared from the native spellbook"
            )
        if observed.cooldown_duration_ms != binding.cooldown_ms:
            raise ContinuousRouteReplayV1Error(
                f"accepted cooldown {binding.resource_id!r} reports duration "
                f"{observed.cooldown_duration_ms}, expected {binding.cooldown_ms}"
            )
        if observed.ready_in_ms != binding.cooldown_ms:
            raise ContinuousRouteReplayV1Error(
                f"accepted cooldown {binding.resource_id!r} did not start its "
                f"full native clock: ready_in_ms={observed.ready_in_ms}, "
                f"expected={binding.cooldown_ms}"
            )
        state = _mapping(getattr(result, "state", None), "act result state")
        time_ms = _integer(state.get("time_ms"), "accepted cooldown time_ms")
        use = AcceptedCooldownUseAuditV1(
            encounter_id=self.current_encounter_id,
            resource_id=binding.resource_id,
            action=action,
            simulator_time_ms=time_ms,
            route_time_ms=time_ms - self._route_clock_zero_ms,
            cooldown_duration_ms=observed.cooldown_duration_ms,
            ready_in_ms_after_accept=observed.ready_in_ms,
            decision=decision,
            track_a_before=before,
        )
        self.ledger.commit(use)
        self.accepted.append(use)
        if isinstance(self._gate, CausalMEOccurrenceQueueV1):
            self._gate.on_accepted(use)
        return result


class NativeContinuousRouteReplayV1:
    """Execute all frozen cells after exactly one caller-supplied route load.

    ``load_route`` may call a native dynamic-v4 load directly or may use
    ``ResponsiveTeamDrivenBridgeV1.load_dynamic_v4``.  Its return value must be
    either a state mapping or an object with a ``state`` mapping.

    In ``online_reschedule``, expected uses are references for comparison.
    Supply remaining bag counts by resource ID in ``resource_quantities``.
    History maps resource IDs or activation spell IDs to last GO times
    relative to route zero (negative ms, as recorded by Chronicle).
    Without a gate, execute the supplied proposals. With a gate, call it
    for each binding after each plan's wait and guard. Return True to use
    that resource now or False to hold it. A selected GCD takes the current
    terminal slot. The hook receives elapsed ms since the resolved pull,
    so wave-local time triggers travel with the pull. All actual casts are
    rechecked immediately before use.

    Multi-encounter online replay follows dynamic-v6 native gate receipts.
    Development checkpoints subdivide one synthetic encounter and cannot
    enter scoring. Scored Track A lanes also require a bound policy receipt
    per seed, with a scheduler binding for every permitted resource.
    """

    def __init__(
        self,
        bridge_factory: Callable[[], Any],
        load_route: Callable[[Any, int], Any],
        lane: FrozenContinuousRouteLaneV1,
        *,
        cooldown_bindings: Sequence[CooldownActionBindingV1],
        route_clock_zero_ms: int,
        schedule_mode: str = "frozen_exact",
        capability_receipt: (
            TrackACapabilityParityReceiptV1 | Mapping[int, TrackACapabilityParityReceiptV1] | None
        ) = None,
        development_checkpoints: bool = False,
        online_cooldown_gate: Callable[[OnlineCooldownOpportunityV1], bool] | None = None,
        resource_quantities: Mapping[str, int] | None = None,
        initial_cooldown_offsets_ms: Mapping[str | int, int] | None = None,
        cell_start_resolver: Callable[
            [int, FrozenContinuousRouteCellV1], int
        ] | None = None,
        result_bearing_action_refs: Sequence[ActionRef] = tuple(
            FURY_RESULT_BEARING_ACTION_REFS_V1
        ),
    ) -> None:
        if not callable(bridge_factory) or not callable(load_route):
            raise TypeError("bridge_factory and load_route must be callable")
        if not isinstance(lane, FrozenContinuousRouteLaneV1):
            raise TypeError("lane must be FrozenContinuousRouteLaneV1")
        bindings = tuple(cooldown_bindings)
        if any(not isinstance(row, CooldownActionBindingV1) for row in bindings):
            raise TypeError("cooldown_bindings must contain typed bindings")
        if len({row.action for row in bindings}) != len(bindings):
            raise ValueError("cooldown bindings repeat an ActionRef")
        resources = {row.resource_id for row in bindings}
        if schedule_mode not in ("frozen_exact", "online_reschedule"):
            raise ValueError("unknown schedule_mode")
        if schedule_mode == "frozen_exact":
            if online_cooldown_gate is not None:
                raise ValueError("online cooldown controls require online_reschedule")
        elif cell_start_resolver is not None:
            raise ValueError("online_reschedule forbids per-seed cell start resolvers")
        if online_cooldown_gate is not None and not callable(online_cooldown_gate):
            raise TypeError("online_cooldown_gate must be callable")
        if len(resources) != len(bindings):
            raise ValueError("cooldown bindings repeat a resource_id")
        items = [item for row in bindings if (item := _item_id(row.action))]
        if len(set(items)) != len(items):
            raise ValueError("cooldown bindings alias the same physical item")
        self._profiles = (
            dict(capability_receipt) if isinstance(capability_receipt, Mapping)
            else {capability_receipt.seed: capability_receipt} if capability_receipt is not None
            else {}
        )
        self._development_checkpoints = development_checkpoints
        self.schedule_mode = schedule_mode
        self._gate = online_cooldown_gate
        self._quantities = dict(resource_quantities or {})
        for key, count in self._quantities.items():
            if key not in resources or type(count) is not int or count < 0:
                raise ValueError("resource_quantities requires bound IDs and nonnegative integers")
        self._offsets: dict[str, int] = {}
        for key, offset in (initial_cooldown_offsets_ms or {}).items():
            name = str(key)
            if (type(key) not in (int, str) or name in self._offsets
                    or not (name in resources or name.isdecimal() and int(name) > 0)
                    or type(offset) is not int or offset >= 0):
                raise ValueError("initial_cooldown_offsets_ms requires unique IDs and negative GO times")
            self._offsets[name] = offset
        self._planned = tuple(use for cell in lane.cells for use in cell.expected_cooldown_uses)
        expected_resources = {use.resource_id for use in self._planned}
        if not expected_resources <= resources:
            raise ValueError("expected route cooldown lacks an audit binding")
        if type(route_clock_zero_ms) is not int or route_clock_zero_ms < 0:
            raise ValueError("route_clock_zero_ms must be a nonnegative integer")
        if cell_start_resolver is not None and not callable(cell_start_resolver):
            raise TypeError("cell_start_resolver must be callable or None")
        action_refs = tuple(result_bearing_action_refs)
        if any(not isinstance(row, ActionRef) for row in action_refs):
            raise TypeError("result_bearing_action_refs must contain ActionRef")
        if len(set(action_refs)) != len(action_refs):
            raise ValueError("result_bearing_action_refs must be unique")
        for cell in lane.cells:
            if cell.first_live_time_ms(route_clock_zero_ms) < 0:
                raise ValueError(
                    "route_clock_zero_ms does not cover first-cell precombat time"
                )
        self._bridge_factory = bridge_factory
        self._load_route = load_route
        self.lane = lane
        self._bindings = bindings
        self._route_clock_zero_ms = route_clock_zero_ms
        self._cell_start_resolver = cell_start_resolver
        self._result_bearing = frozenset(action_refs)
        if schedule_mode == "frozen_exact" and self._offsets:
            history = self._new_ledger()
            for use in self._planned:
                if any(history.remaining(use.resource_id, use.latest_route_time_ms)):
                    raise ValueError("initial history prevents the frozen cooldown use within its window")

    def _new_ledger(self) -> _OnlineCooldownLedgerV1:
        return _OnlineCooldownLedgerV1(
            self._bindings, self.lane.static_equipment, self._quantities, self._offsets
        )

    def _receipt(
        self, initial: RoutePlayerStateWitnessV1, ledger: _OnlineCooldownLedgerV1,
    ) -> RouteCapabilityParityReceiptV1:
        native = {ActionRef.from_wire(row["action"]): row for row in initial.cooldowns}
        permissions = []
        for binding in sorted(self._bindings, key=lambda row: row.resource_id):
            key = binding.resource_id
            row = native.get(binding.action)
            if row is None or row["cooldown_duration_ms"] != binding.cooldown_ms:
                raise ContinuousRouteReplayV1Error(
                    f"Gate 1: {key} is absent or has a different native cooldown"
                )
            personal, shared = ledger.remaining(key, initial.time_ms - self._route_clock_zero_ms)
            expected = max(personal, shared)
            remaining = _integer(row["ready_in_ms"], "native initial cooldown")
            # A fresh load can carry its history entirely in the external
            # ledger. An active native clock must match to millisecond precision.
            if remaining and remaining != expected:
                raise ContinuousRouteReplayV1Error(
                    f"Gate 1: {key} already active at {remaining}ms, history implies {expected}ms"
                )
            permissions.append(RouteResourcePermissionV1(
                key, binding.action, binding.action_kind.upper(), row["triggers_gcd"], row["legal"],
                binding.cooldown_ms, ledger.group[key], ledger.lock_ms[key],
                self._quantities.get(key), personal, shared, remaining,
            ))
        # v29 checkpoints cannot restore active self auras. Check both native
        # item IDs (e.g. Mighty Rage 13442) and effect spell IDs (17528).
        for aura in initial.self_auras_and_procs:
            action = ActionRef.from_wire(aura["action"])
            if (action in ledger.bindings or action.spell_id in _MACRO_SPELLS
                    or _item_id(action) in _ON_USE_ITEMS):
                raise ContinuousRouteReplayV1Error(f"Gate 1: undeclared active on-use aura for {action}")
        for grant in permissions:
            if grant.native_remaining_ms and grant.native_remaining_ms != grant.personal_remaining_ms:
                raise ContinuousRouteReplayV1Error(
                    f"Gate 1: unexpected native load cooldown for {grant.resource_id} from shared history alone"
                )
        return RouteCapabilityParityReceiptV1(
            initial.build_hash, initial.dynamic_config_digest, self._route_clock_zero_ms, initial.time_ms,
            tuple(permissions), tuple(sorted(self._offsets.items())),
            tuple(sorted(ledger.quantity.keys() - self._quantities.keys())),
        )

    def replay(self, seed: int) -> ContinuousRouteReplayOutcomeV1:
        if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
            raise ValueError("seed must be a nonnegative integer")
        witnesses: list[RoutePlayerStateWitnessV1] = []
        cell_outcomes: list[ContinuousRouteCellOutcomeV1] = []
        accepted: tuple[AcceptedCooldownUseAuditV1, ...] = ()
        last_state: Mapping[str, Any] = {"time_ms": 0, "damage_done": 0.0}
        audit_bridge: _CooldownAuditedBridgeV1 | None = None
        try:
            with self._bridge_factory() as raw_bridge:
                loader = _RouteLoaderV1(raw_bridge, seed)
                loaded = self._load_route(loader, seed)
                if not loader.loaded:
                    raise ContinuousRouteReplayV1Error("route must perform one audited load")
                raw_state = loaded if isinstance(loaded, Mapping) else getattr(
                    loaded, "state", None
                )
                if (loader.state_at_load is None or loader.state_at_load != raw_state
                        or loader.state_at_load != raw_bridge.state()):
                    raise ContinuousRouteReplayV1Error("raw loader changed the native route load state")
                state = loader.state_at_load
                if (state.get("total_damage") or state.get("current_time_ms")
                        or state.get("dynamic_idle_advance", {}).get("total_auto_advanced_ms")):
                    raise ContinuousRouteReplayV1Error("Gate 1: route requires a pristine native load at 0ms")
                bridge = _CooldownAuditedBridgeV1(
                    raw_bridge,
                    self._bindings,
                    route_clock_zero_ms=self._route_clock_zero_ms,
                    ledger=self._new_ledger(),
                    gate=(self._gate.new_run() if isinstance(self._gate, CausalMEOccurrenceQueueV1)
                          else self._gate),
                )
                audit_bridge = bridge
                last_state = state
                build_hash = loader.build_hash or native_build_hash(
                    {"equipment": self.lane.static_equipment, "talents": self.lane.talents},
                    {"config_digest": state["dynamic_team_background"]["config_digest"]},
                )
                initial = _capture_state_witness_v1(
                    bridge,
                    state,
                    boundary="ROUTE_LOADED",
                    encounter_id=None,
                    static_equipment=self.lane.static_equipment, build_hash=build_hash,
                )
                witnesses.append(initial)
                gate1 = self._receipt(initial, bridge.ledger)
                _verify_pristine_load(initial, gate1, loader.checkpoint,
                                      development_checkpoints=self._development_checkpoints)
                template = self._profiles.get(seed)
                track_a_at_load = None
                if template is not None:
                    try:
                        _validate_lane(template)
                    except ValueError as error:
                        raise ContinuousRouteReplayV1Error(f"Gate 1: {error}") from error
                    if (loader.player is None or template.seed != seed or template.policy != self.lane.lane_id
                            or template.build_hash != build_hash
                            or template.combat_start_ms != self._route_clock_zero_ms):
                        raise ContinuousRouteReplayV1Error("Gate 1: policy receipt differs from native route load")
                    targets = state["dynamic_target_semantics"]["targets"]
                    if (loader.target_names != tuple(t.name for t in template.target_registry)
                            or tuple((t.target_index, t.max_hp) for t in template.target_registry)
                            != tuple((t["target_index"], t["maximum_health"]) for t in targets)):
                        raise ContinuousRouteReplayV1Error("Gate 1: target registry differs from native route load")
                    # Reuse the press adapter's visible-state projection without
                    # loading another simulator or invoking the policy chooser.
                    bridge.track_a = TrackAPressSessionV1(
                        loader.player, lambda _: None,
                        {t.target_index: t.classification for t in template.target_registry},
                        target_names=dict(enumerate(loader.target_names)),
                        combat_start_ms=template.combat_start_ms,
                    )
                    if (bridge.track_a.gear != template.gear
                            or bridge.manual_sunder_masked != template.manual_sunder_masked):
                        raise ContinuousRouteReplayV1Error("Gate 1: native gear or armor differs from policy receipt")
                    track_a_at_load = bridge.track_a.visible_state(state, bridge.actions())
                state = _advance_to_input(bridge, state)
                last_state = state
                gates = ()
                if self.schedule_mode == "online_reschedule":
                    if "route_death_gates" in state:
                        gates = bridge.route_death_gate_state(state).gates
                        if len(gates) != len(self.lane.cells) - 1 or any(
                            prev.unlock_target_indexes != cur.predecessor_target_indexes
                            for prev, cur in zip(gates, gates[1:])
                        ):
                            raise ContinuousRouteReplayV1Error("native gates must form one edge per encounter")
                    elif len(self.lane.cells) > 1 and not self._development_checkpoints:
                        raise ContinuousRouteReplayV1Error("online encounters require native death gates")

                route_step_index = 0
                previous_last_scheduled_ms: int | None = None
                for index, cell in enumerate(self.lane.cells):
                    raid_start_ms = (
                        cell.raid_start_ms
                        if self._cell_start_resolver is None
                        else self._cell_start_resolver(seed, cell)
                    )
                    if gates and index:
                        state, unlock = _await_unlock(bridge, state, index - 1)
                        raid_start_ms = unlock - self._route_clock_zero_ms
                    if type(raid_start_ms) is not int or raid_start_ms < 0:
                        raise ContinuousRouteReplayV1Error(
                            "cell start resolver must return a nonnegative integer"
                        )
                    entry_time = cell.first_live_time_ms(
                        self._route_clock_zero_ms,
                        raid_start_ms=raid_start_ms,
                    )
                    if (
                        not gates and previous_last_scheduled_ms is not None
                        and entry_time < previous_last_scheduled_ms
                    ):
                        raise ContinuousRouteReplayV1Error(
                            "cell schedules overlap on the continuous route clock"
                        )
                    if gates and index:
                        # No pre-pull work may enter the successor before unlock.
                        entry_time = state["time_ms"]
                    else:
                        state = _wait_until_absolute_v1(bridge, state, entry_time)
                    if gates:
                        bridge.wave_index = index
                        bridge.wave_members = (gates[index - 1].unlock_target_indexes if index
                                               else gates[0].predecessor_target_indexes)
                        _require_wave_membership(state, bridge.wave_members)
                    if bool(state.get("finished")):
                        raise ContinuousRouteReplayV1Error(
                            f"route finished before cell {cell.encounter_id!r}"
                        )
                    entry = _capture_state_witness_v1(
                        bridge,
                        state,
                        boundary="CELL_ENTRY",
                        encounter_id=cell.encounter_id,
                        static_equipment=self.lane.static_equipment, build_hash=build_hash,
                    )
                    witnesses.append(entry)
                    tracker = (
                        _WaveTargetGateTrackerV1(cell.target_gate)
                        if cell.target_gate is not None
                        else None
                    )
                    if tracker is not None:
                        tracker.observe(state)
                    receipts: list[JSONMap] = []
                    accepted_start = len(bridge.accepted)
                    bridge.current_encounter_id = cell.encounter_id
                    bridge.current_start_ms = raid_start_ms
                    root_time = cell.root_time_ms(
                        self._route_clock_zero_ms,
                        raid_start_ms=raid_start_ms,
                    )
                    for plan in cell.schedule:
                        if bool(state.get("finished")):
                            break
                        route_step_index += 1
                        try:
                            bridge.check_wave(state)
                            state = _execute_plan(
                                bridge, state, plan,
                                root_time_ms=root_time,
                                step_index=route_step_index - 1,
                                receipts=receipts,
                                result_bearing_action_refs=self._result_bearing,
                                target_gate_tracker=tracker,
                                operation_selector=bridge.select_operations if self._gate is not None else None,
                                retry_on_rejection=bridge.retry_on_rejection,
                            )
                            state = _advance_to_input(bridge, state)
                            bridge.check_wave(state)
                        except _WaveEnded as boundary:
                            state = boundary.state
                            break
                        if tracker is not None:
                            tracker.observe(state)
                    bridge.wave_index = None
                    bridge.current_encounter_id = None
                    last_state = state
                    exit_state = _capture_state_witness_v1(
                        bridge,
                        state,
                        boundary="CELL_EXIT",
                        encounter_id=cell.encounter_id,
                        static_equipment=self.lane.static_equipment, build_hash=build_hash,
                    )
                    witnesses.append(exit_state)
                    cell_accepted = tuple(bridge.accepted[accepted_start:])
                    if self.schedule_mode == "frozen_exact":
                        _verify_expected_cooldown_uses_v1(
                            cell.expected_cooldown_uses, cell_accepted
                        )
                    cell_outcomes.append(ContinuousRouteCellOutcomeV1(
                        encounter_id=cell.encounter_id,
                        raid_start_ms=raid_start_ms,
                        package_id=cell.package_id,
                        entry_state=entry,
                        exit_state=exit_state,
                        receipts=tuple(receipts),
                        accepted_cooldown_uses=cell_accepted,
                    ))
                    scheduled = [
                        root_time + row.at_or_after_ms for row in cell.schedule
                    ]
                    previous_last_scheduled_ms = max(
                        [entry_time, *scheduled]
                    )
                accepted = tuple(bridge.accepted)
                if self.schedule_mode == "frozen_exact":
                    _verify_expected_cooldown_uses_v1(self._planned, accepted)
                final = _capture_state_witness_v1(
                    bridge,
                    state,
                    boundary="ROUTE_FINAL",
                    encounter_id=None,
                    static_equipment=self.lane.static_equipment, build_hash=build_hash,
                )
                witnesses.append(final)
                _validate_witness_chain_v1(witnesses)
                status = (
                    ContinuousRouteReplayStatusV1.COMPLETE
                    if bool(state.get("finished"))
                    else ContinuousRouteReplayStatusV1.FRONTIER
                )
                return ContinuousRouteReplayOutcomeV1(
                    seed=seed,
                    lane_id=self.lane.lane_id,
                    status=status,
                    final_state=deepcopy(dict(state)),
                    state_witnesses=tuple(witnesses),
                    cells=tuple(cell_outcomes),
                    accepted_cooldown_uses=accepted,
                    schedule_mode=self.schedule_mode,
                    planned_uses=self._planned,
                    initial_cooldown_offsets_ms=gate1.initial_cooldown_offsets_ms,
                    gate1_receipt=gate1,
                    capability_receipt=_execution_receipt(template, initial, track_a_at_load, accepted),
                    track_a_at_load=track_a_at_load,
                    death_gate_receipts=bridge.route_death_gate_receipts().receipts if gates else (),
                )
        except Exception as error:
            if audit_bridge is not None:
                accepted = tuple(audit_bridge.accepted)
            return ContinuousRouteReplayOutcomeV1(
                seed=seed,
                lane_id=self.lane.lane_id,
                status=ContinuousRouteReplayStatusV1.INVALID,
                final_state=deepcopy(dict(last_state)),
                state_witnesses=tuple(witnesses),
                cells=tuple(cell_outcomes),
                accepted_cooldown_uses=accepted,
                schedule_mode=self.schedule_mode,
                planned_uses=self._planned,
                initial_cooldown_offsets_ms=tuple(self._offsets.items()),
                invalid_reason=f"{type(error).__name__}: {error}",
            )


def _wait_until_absolute_v1(
    bridge: Any, state: Mapping[str, Any], target_time_ms: int
) -> JSONMap:
    current = dict(state)
    loops = 0
    while True:
        now = _integer(current.get("time_ms"), "route state time_ms")
        if now == target_time_ms:
            return current
        if now > target_time_ms:
            raise ContinuousRouteReplayV1Error(
                f"continuous route overshot cell entry {target_time_ms} at {now}"
            )
        if bool(current.get("finished")):
            return current
        if not bool(current.get("needs_input")):
            current = _advance_to_input(bridge, current)
        else:
            current = dict(bridge.wait(target_time_ms - now))
            current = _advance_to_input(bridge, current)
        loops += 1
        if loops > 100_000:
            raise ContinuousRouteReplayV1Error(
                "cell-entry wait exceeded 100000 simulator transitions"
            )


def _effective_damage(state: Mapping[str, Any]) -> float:
    lifecycle = state.get("dynamic_team_background")
    raw = (
        lifecycle.get("simulated_damage_applied")
        if isinstance(lifecycle, Mapping)
        else state.get("damage_done")
    )
    return _number(raw, "cumulative candidate effective damage")


def _capture_state_witness_v1(
    bridge: Any,
    state: Mapping[str, Any],
    *,
    boundary: str,
    encounter_id: str | None,
    static_equipment: tuple[tuple[str, int], ...],
    build_hash: str = "",
) -> RoutePlayerStateWitnessV1:
    now = _integer(state.get("time_ms"), "state.time_ms")
    power = _mapping(state.get("power"), "state.power")
    if power.get("type") != "rage":
        raise ContinuousRouteReplayV1Error("continuous Fury route requires rage")
    rage = _number(power.get("current"), "power.current")
    maximum = _number(power.get("maximum"), "power.maximum")
    if maximum <= 0 or rage > maximum:
        raise ContinuousRouteReplayV1Error("rage state is outside its maximum")
    stance = state.get("stance")
    if stance not in {"BATTLE", "DEFENSIVE", "BERSERKER"}:
        raise ContinuousRouteReplayV1Error("state lacks an exact Warrior stance")
    gcd = _integer(state.get("gcd_remaining_ms"), "gcd_remaining_ms")
    mh = _integer(state.get("mh_swing_remaining_ms"), "mh_swing_remaining_ms")
    mh_duration = _integer(
        state.get("mh_swing_duration_ms"), "mh_swing_duration_ms", minimum=1
    )
    if "oh_swing_remaining_ms" not in state:
        raise ContinuousRouteReplayV1Error(
            "state omits off-hand swing presence/absence"
        )
    oh_raw = state.get("oh_swing_remaining_ms")
    oh = None if oh_raw is None else _integer(oh_raw, "oh_swing_remaining_ms")
    queue = _mapping(state.get("swing_queue"), "state.swing_queue")
    if not isinstance(queue.get("kind"), str) or not isinstance(
        queue.get("status"), str
    ):
        raise ContinuousRouteReplayV1Error(
            "swing_queue lacks exact kind/status"
        )
    if not isinstance(state.get("autoattack_active"), bool):
        raise ContinuousRouteReplayV1Error("autoattack_active must be boolean")

    raw_auras = state.get("auras")
    if not isinstance(raw_auras, list):
        raise ContinuousRouteReplayV1Error("state.auras must be an explicit list")
    auras: list[Mapping[str, Any]] = []
    for index, raw in enumerate(raw_auras):
        aura = _mapping(raw, f"auras[{index}]")
        if not isinstance(aura.get("label"), str):
            raise ContinuousRouteReplayV1Error("aura label must be text")
        ActionRef.from_wire(_mapping(aura.get("action"), "aura action"))
        _integer(aura.get("stacks"), "aura stacks")
        # The native bridge uses -1 for NeverExpires (not a missing value).
        _integer(aura.get("remaining_ms"), "aura remaining_ms", minimum=-1)
        auras.append(deepcopy(dict(aura)))

    cast_raw = state.get("current_cast")
    current_cast: Mapping[str, Any] | None
    if cast_raw is None:
        current_cast = None
    else:
        cast = _mapping(cast_raw, "current_cast")
        ActionRef.from_wire(_mapping(cast.get("action"), "current_cast action"))
        _integer(cast.get("remaining_ms"), "current_cast remaining_ms")
        _integer(cast.get("duration_ms"), "current_cast duration_ms")
        current_cast = deepcopy(dict(cast))

    team = _mapping(
        state.get("dynamic_team_background"), "dynamic_team_background"
    )
    semantics = _mapping(
        state.get("dynamic_target_semantics"), "dynamic_target_semantics"
    )
    generation = _integer(
        team.get("environment_generation"), "environment_generation", minimum=1
    )
    if semantics.get("environment_generation") != generation:
        raise ContinuousRouteReplayV1Error(
            "dynamic state blocks disagree on environment generation"
        )
    digest = team.get("config_digest")
    if not isinstance(digest, str) or not digest:
        raise ContinuousRouteReplayV1Error("dynamic config digest is absent")
    if semantics.get("config_digest") != digest:
        raise ContinuousRouteReplayV1Error(
            "dynamic state blocks disagree on config digest"
        )

    available = bridge.actions()
    if not isinstance(available, list) or any(
        not isinstance(row, AvailableAction) for row in available
    ):
        raise ContinuousRouteReplayV1Error(
            "bridge.actions must return AvailableAction rows"
        )
    if len({row.action for row in available}) != len(available):
        raise ContinuousRouteReplayV1Error("native spellbook repeats an ActionRef")
    cooldowns = tuple(
        {
            "action": row.action.to_wire(),
            "label": row.label,
            "triggers_gcd": row.triggers_gcd,
            "legal": row.legal,
            "ready_in_ms": row.ready_in_ms,
            "cooldown_duration_ms": row.cooldown_duration_ms,
        }
        for row in sorted(
            (
                row
                for row in available
                if row.cooldown_duration_ms > 0 or row.ready_in_ms > 0
            ),
            key=lambda row: (
                row.action.spell_id,
                row.action.item_id,
                row.action.other_id,
                row.action.tag,
            ),
        )
    )
    return RoutePlayerStateWitnessV1(
        boundary=boundary,
        encounter_id=encounter_id,
        time_ms=now,
        environment_generation=generation,
        dynamic_config_digest=digest,
        rage_current=rage,
        rage_maximum=maximum,
        stance=stance,
        gcd_remaining_ms=gcd,
        mh_swing_remaining_ms=mh,
        mh_swing_duration_ms=mh_duration,
        oh_swing_remaining_ms=oh,
        swing_queue=deepcopy(dict(queue)),
        current_cast=current_cast,
        self_auras_and_procs=tuple(auras),
        cooldowns=cooldowns,
        static_equipment=static_equipment,
        autoattack_active=bool(state["autoattack_active"]),
        cumulative_effective_damage=_effective_damage(state),
        cumulative_damage=_number(state.get("damage_done", state.get("total_damage")),
                                  "cumulative candidate damage"),
        build_hash=build_hash,
        attackable_target_indexes=_live_targets(state),
    )


def _verify_expected_cooldown_uses_v1(
    expected: Sequence[ExpectedAcceptedCooldownUseV1],
    actual: Sequence[AcceptedCooldownUseAuditV1],
) -> None:
    expected_rows = tuple(expected)
    actual_rows = tuple(actual)
    expected_identity = tuple(
        (row.encounter_id, row.resource_id, row.action) for row in expected_rows
    )
    actual_identity = tuple(
        (row.encounter_id, row.resource_id, row.action) for row in actual_rows
    )
    if actual_identity != expected_identity:
        raise ContinuousRouteReplayV1Error(
            "accepted route cooldown uses differ from the frozen planner: "
            f"expected {expected_identity!r}, observed {actual_identity!r}"
        )
    for planned, observed in zip(expected_rows, actual_rows, strict=True):
        if not (
            planned.earliest_route_time_ms
            <= observed.route_time_ms
            <= planned.latest_route_time_ms
        ):
            raise ContinuousRouteReplayV1Error(
                f"accepted cooldown {planned.resource_id!r} at route time "
                f"{observed.route_time_ms} lies outside frozen window "
                f"[{planned.earliest_route_time_ms}, "
                f"{planned.latest_route_time_ms}]"
            )


def _validate_witness_chain_v1(
    witnesses: Sequence[RoutePlayerStateWitnessV1],
) -> None:
    rows = tuple(witnesses)
    if not rows:
        raise ContinuousRouteReplayV1Error("route produced no state witnesses")
    generation = rows[0].environment_generation
    digest = rows[0].dynamic_config_digest
    equipment = rows[0].static_equipment
    previous_time = -1
    for row in rows:
        if row.time_ms < previous_time:
            raise ContinuousRouteReplayV1Error("route state time moved backwards")
        if (
            row.environment_generation != generation
            or row.dynamic_config_digest != digest
            or row.build_hash != rows[0].build_hash
        ):
            raise ContinuousRouteReplayV1Error(
                "route cell boundary crossed an environment reload"
            )
        if row.static_equipment != equipment:
            raise ContinuousRouteReplayV1Error(
                "immutable route equipment changed across cells"
            )
        previous_time = row.time_ms


def _seed_panel(values: Sequence[int], label: str) -> tuple[int, ...]:
    rows = tuple(values)
    if not rows or any(
        isinstance(seed, bool) or not isinstance(seed, int) or seed < 0
        for seed in rows
    ):
        raise ValueError(f"{label} must contain nonnegative integers")
    if len(set(rows)) != len(rows):
        raise ValueError(f"{label} must be unique")
    return rows


def paired_route_timing_observation_from_outcomes_v1(
    baseline: ContinuousRouteReplayOutcomeV1,
    candidate: ContinuousRouteReplayOutcomeV1,
    *,
    route_case_id: str,
    source_encounter_id: str,
    package_id: str,
) -> PairedContinuousRouteTimingObservationV1:
    """Extract one paired timing row from two complete continuous replays.

    ``raid_start_ms`` is the cell's resolved encounter-start clock.  It is used
    instead of the precombat execution-entry witness because a package may be
    accepted before pull without changing the pull's causal prefix.
    """

    if not isinstance(baseline, ContinuousRouteReplayOutcomeV1) or not isinstance(
        candidate, ContinuousRouteReplayOutcomeV1
    ):
        raise TypeError("baseline and candidate must be continuous outcomes")
    _nonempty(route_case_id, "route_case_id")
    _nonempty(source_encounter_id, "source_encounter_id")
    _nonempty(package_id, "package_id")
    if baseline.seed != candidate.seed:
        raise ValueError("paired route timing outcomes use different seeds")
    if (
        baseline.status is not ContinuousRouteReplayStatusV1.COMPLETE
        or candidate.status is not ContinuousRouteReplayStatusV1.COMPLETE
    ):
        raise ValueError("paired route timing requires two complete routes")
    baseline_ids = tuple(row.encounter_id for row in baseline.cells)
    candidate_ids = tuple(row.encounter_id for row in candidate.cells)
    if not baseline_ids or candidate_ids != baseline_ids:
        raise ValueError(
            "paired route timing outcomes must contain the identical ordered route"
        )
    if source_encounter_id not in baseline_ids:
        raise ValueError("source_encounter_id is absent from route outcomes")
    _validate_witness_chain_v1(baseline.state_witnesses)
    _validate_witness_chain_v1(candidate.state_witnesses)
    baseline_digest = baseline.state_witnesses[0].dynamic_config_digest
    candidate_digest = candidate.state_witnesses[0].dynamic_config_digest
    if baseline_digest != candidate_digest:
        raise ValueError(
            "paired route timing outcomes use different frozen route configs"
        )
    baseline_source = next(
        row for row in baseline.cells if row.encounter_id == source_encounter_id
    )
    candidate_source = next(
        row for row in candidate.cells if row.encounter_id == source_encounter_id
    )
    if baseline_source.package_id is not None:
        raise ValueError("timing baseline unexpectedly carries a selected package")
    if candidate_source.package_id != package_id:
        raise ValueError(
            "candidate source cell does not bind the declared package_id"
        )
    if not candidate_source.accepted_cooldown_uses:
        raise ValueError(
            "declared timing package has no actually accepted cooldown use"
        )
    if any(
        row.encounter_id != source_encounter_id
        for row in candidate_source.accepted_cooldown_uses
    ):
        raise ValueError(
            "candidate source cell contains a cooldown accepted in another cell"
        )
    if tuple(candidate_source.accepted_cooldown_uses) != tuple(
        row
        for row in candidate.accepted_cooldown_uses
        if row.encounter_id == source_encounter_id
    ):
        raise ValueError(
            "candidate source cooldown evidence differs from the full route audit"
        )
    return PairedContinuousRouteTimingObservationV1(
        route_case_id=route_case_id,
        source_encounter_id=source_encounter_id,
        package_id=package_id,
        seed=baseline.seed,
        baseline_starts=tuple(
            RouteEncounterStartV1(row.encounter_id, row.raid_start_ms)
            for row in baseline.cells
        ),
        candidate_starts=tuple(
            RouteEncounterStartV1(row.encounter_id, row.raid_start_ms)
            for row in candidate.cells
        ),
    )


def evaluate_continuous_held_out_route_v1(
    candidate_replay: ContinuousRouteReplayV1,
    baseline_replay: ContinuousRouteReplayV1,
    *,
    evaluation_seeds: Sequence[int],
) -> JSONMap:
    """Paired held-out evaluation using final cumulative route damage only."""

    if not hasattr(candidate_replay, "lane") or not hasattr(
        baseline_replay, "lane"
    ):
        raise TypeError("continuous replay objects must expose their frozen lane")
    candidate_lane = candidate_replay.lane
    baseline_lane = baseline_replay.lane
    if not isinstance(candidate_lane, FrozenContinuousRouteLaneV1) or not isinstance(
        baseline_lane, FrozenContinuousRouteLaneV1
    ):
        raise TypeError("replay lane has the wrong type")
    if candidate_lane.route_identity != baseline_lane.route_identity:
        raise ValueError("candidate and baseline continuous route identities differ")
    seeds = _seed_panel(evaluation_seeds, "evaluation_seeds")
    training = set(candidate_lane.training_seeds) | set(
        baseline_lane.training_seeds
    )
    overlap = sorted(training & set(seeds))
    if overlap:
        raise ValueError(f"training and evaluation seeds overlap: {overlap}")

    if isinstance(candidate_replay, NativeContinuousRouteReplayV1) and isinstance(
        baseline_replay, NativeContinuousRouteReplayV1
    ):
        if (candidate_replay._quantities != baseline_replay._quantities
                or candidate_replay._offsets != baseline_replay._offsets):
            raise ContinuousRouteReplayV1Error("Gate 1: unequal resource stock or prior cooldown offsets")
        for replay in (candidate_replay, baseline_replay):
            if replay._development_checkpoints:
                raise ContinuousRouteReplayV1Error("development checkpoints cannot be scored")
            if replay._new_ledger().quantity.keys() != replay._quantities.keys():
                raise ContinuousRouteReplayV1Error("Gate 1: missing initial resource stock")

    rows: list[JSONMap] = []
    deltas: list[float] = []
    for seed in seeds:
        candidate = candidate_replay.replay(seed)
        baseline = baseline_replay.replay(seed)
        if not isinstance(candidate, ContinuousRouteReplayOutcomeV1) or not isinstance(
            baseline, ContinuousRouteReplayOutcomeV1
        ):
            raise TypeError("continuous replay returned the wrong outcome type")
        if candidate.seed != seed or baseline.seed != seed:
            raise ValueError("continuous replay returned a different seed")
        for outcome in (candidate, baseline):
            if outcome.invalid_reason and "Gate 1:" in outcome.invalid_reason:
                raise ContinuousRouteReplayV1Error(outcome.invalid_reason)
        if candidate.status is ContinuousRouteReplayStatusV1.COMPLETE:
            _validate_complete_lane_outcome_v1(candidate_replay, candidate)
        if baseline.status is ContinuousRouteReplayStatusV1.COMPLETE:
            _validate_complete_lane_outcome_v1(baseline_replay, baseline)
        complete = (
            candidate.status is ContinuousRouteReplayStatusV1.COMPLETE
            and baseline.status is ContinuousRouteReplayStatusV1.COMPLETE
        )
        if complete and (
            candidate.state_witnesses[0].dynamic_config_digest
            != baseline.state_witnesses[0].dynamic_config_digest
        ):
            raise ContinuousRouteReplayV1Error(
                "paired continuous lanes use different dynamic environment configs"
            )
        if complete:
            if candidate.gate1_receipt != baseline.gate1_receipt:
                raise ContinuousRouteReplayV1Error("Gate 1: unequal or missing route capability receipts")
            profiles = candidate.capability_receipt, baseline.capability_receipt
            if any(row is not None for row in profiles):
                try:
                    verify_track_a_capability_parity(profiles)
                except ValueError as error:
                    raise ContinuousRouteReplayV1Error(f"Gate 1: {error}") from error
        delta = (
            candidate.effective_damage - baseline.effective_damage
            if complete
            else None
        )
        if delta is not None:
            deltas.append(delta)
        rows.append({
            "seed": seed,
            "paired_complete": complete,
            "candidate": candidate.compact_dict(),
            "baseline": baseline.compact_dict(),
            "candidate_minus_baseline_route_effective_damage": delta,
            "candidate_minus_baseline_route_elapsed_ms": (
                candidate.elapsed_ms - baseline.elapsed_ms if complete else None
            ),
        })
    complete = all(row["paired_complete"] for row in rows)
    return {
        "schema": "continuous_held_out_route_replay/v1",
        "status": (
            "COMPLETE_CONTINUOUS_HELD_OUT_ROUTE_PAIRED_REPLAY"
            if complete
            else "INCOMPLETE_CONTINUOUS_HELD_OUT_ROUTE_PAIRED_REPLAY"
        ),
        "evaluation_seeds": list(seeds),
        "training_evaluation_seeds_disjoint": True,
        "seed_rows": rows,
        "summary": {
            "evaluation_seed_count": len(seeds),
            "paired_seed_count": len(deltas),
            "mean_candidate_minus_baseline_route_effective_damage": (
                sum(deltas) / len(deltas) if complete else None
            ),
        },
        "contract": {
            "one_native_environment_load_per_lane_seed": True,
            "route_state_preserved_between_cells": True,
            "route_value_uses_final_cumulative_damage": True,
            "independent_cell_damage_not_summed": True,
            "accepted_long_cooldown_uses_verified": True,
            "gate1_verified_before_scoring": True,
            "runtime_weapon_swaps_supported": False,
            "failed_lane_scored_as_zero": False,
        },
    }


def _validate_complete_lane_outcome_v1(
    replay: ContinuousRouteReplayV1,
    outcome: ContinuousRouteReplayOutcomeV1,
) -> None:
    lane = replay.lane
    if outcome.schedule_mode != getattr(replay, "schedule_mode", "frozen_exact"):
        raise ContinuousRouteReplayV1Error("outcome changed the requested schedule mode")
    if not isinstance(replay, NativeContinuousRouteReplayV1):
        raise ContinuousRouteReplayV1Error("Gate 1 requires verified native resource bindings")
    if replay._development_checkpoints:
        raise ContinuousRouteReplayV1Error("development checkpoints cannot be scored")
    ledger = replay._new_ledger()
    if outcome.lane_id != lane.lane_id:
        raise ContinuousRouteReplayV1Error(
            "complete replay outcome names a different lane"
        )
    expected_ids = tuple(row.encounter_id for row in lane.cells)
    observed_ids = tuple(row.encounter_id for row in outcome.cells)
    if observed_ids != expected_ids:
        raise ContinuousRouteReplayV1Error(
            "complete replay lacks the frozen route cell sequence"
        )
    _validate_witness_chain_v1(outcome.state_witnesses)
    boundaries = tuple(row for cell in outcome.cells for row in (cell.entry_state, cell.exit_state))
    if outcome.state_witnesses[1:-1] != boundaries:
        raise ContinuousRouteReplayV1Error("cell boundaries differ from native state witnesses")
    initial = outcome.state_witnesses[0]
    if initial.time_ms or initial.cumulative_damage or initial.cumulative_effective_damage:
        raise ContinuousRouteReplayV1Error("Gate 1: scored route lacks a pristine native load")
    receipt = outcome.gate1_receipt
    if (not receipt or not initial.build_hash or initial.boundary != "ROUTE_LOADED"
            or receipt != replay._receipt(initial, ledger) or receipt.missing_quantities
            or receipt.initial_cooldown_offsets_ms != outcome.initial_cooldown_offsets_ms):
        raise ContinuousRouteReplayV1Error("Gate 1: missing or inconsistent route capability receipt")
    profile = outcome.capability_receipt
    initial_spells = {row["action"].get("spell_id") for row in initial.cooldowns}
    if profile is None and (replay._profiles or (
        {12292, 12328} <= initial_spells and 23894 not in initial_spells
    )):
        raise ContinuousRouteReplayV1Error("Gate 1: missing bound Track A policy receipt")
    expected_profile = _execution_receipt(
        replay._profiles.get(outcome.seed), initial, outcome.track_a_at_load, outcome.accepted_cooldown_uses,
    )
    if profile != expected_profile or (profile is not None and (
        not isinstance(profile, TrackACapabilityParityReceiptV1)
        or profile.policy != lane.lane_id or profile.seed != outcome.seed
        or profile.build_hash != receipt.build_hash
        or profile.dynamic_config_digest != receipt.dynamic_config_digest
        or profile.combat_start_ms != receipt.route_clock_zero_ms
        or profile.initial_cooldown_offsets_ms != receipt.initial_cooldown_offsets_ms
    )):
        raise ContinuousRouteReplayV1Error("Gate 1: policy receipt differs from native route load")
    if profile is not None:
        permissions = dict(profile.permissions)
        bound = {row.action: row for row in receipt.permissions}
        for resource in profile.resources:
            binding = bound.get(resource.action)
            # A dormant binding is legal (e.g. boss-only on trash). Its
            # presence can never authorize an actual activation.
            if permissions.get(resource.key) and binding is None:
                raise ContinuousRouteReplayV1Error(
                    f"Gate 1: {resource.key} scheduler binding differs from profile permission"
                )
            if binding and (
                (binding.resource_id in permissions and binding.resource_id != resource.key)
                or binding.personal_ms != resource.personal_ms
                or binding.shared_group != resource.shared_group
                or binding.shared_lock_ms != resource.shared_lock_ms
                or binding.quantity != resource.quantity
                or max(binding.personal_remaining_ms, binding.shared_remaining_ms)
                != resource.initial_remaining_ms
            ):
                raise ContinuousRouteReplayV1Error(f"Gate 1: {resource.key} stock or clocks differ from profile")
    if outcome.schedule_mode == "online_reschedule":
        if replay._cell_start_resolver is not None:
            raise ContinuousRouteReplayV1Error("online scoring forbids per-seed cell start resolvers")
        _verify_native_ownership(outcome, lane, replay._route_clock_zero_ms)
    final = outcome.state_witnesses[-1]
    if final.boundary != "ROUTE_FINAL":
        raise ContinuousRouteReplayV1Error(
            "complete replay lacks its final route-state witness"
        )
    if final.time_ms != outcome.elapsed_ms or not math.isclose(
        final.cumulative_effective_damage,
        outcome.effective_damage,
        rel_tol=0,
        abs_tol=0,
    ):
        raise ContinuousRouteReplayV1Error(
            "final route-state witness differs from terminal simulator state"
        )
    for expected_cell, observed_cell in zip(
        lane.cells, outcome.cells, strict=True
    ):
        if (
            observed_cell.entry_state.encounter_id != expected_cell.encounter_id
            or observed_cell.exit_state.encounter_id != expected_cell.encounter_id
        ):
            raise ContinuousRouteReplayV1Error(
                "cell boundary witness belongs to a different encounter"
            )
        if outcome.schedule_mode == "frozen_exact":
            _verify_expected_cooldown_uses_v1(
                expected_cell.expected_cooldown_uses, observed_cell.accepted_cooldown_uses
            )
        activations = []
        for row in observed_cell.receipts:
            if not row.get("accepted") or not row.get("action"):
                continue
            action = ActionRef.from_wire(row["action"])
            if action in ledger.bindings:
                activations.append((action, row["state_time_after_ms"]))
            elif _item_id(action) or action.spell_id in _MACRO_SPELLS:
                raise ContinuousRouteReplayV1Error("Gate 1: unbound cooldown in operation receipts")
        if activations != [(use.action, use.simulator_time_ms)
                           for use in observed_cell.accepted_cooldown_uses]:
            raise ContinuousRouteReplayV1Error("cooldown evidence differs from operation receipts")
        previous = observed_cell.entry_state.time_ms
        for use in observed_cell.accepted_cooldown_uses:
            if (use.encounter_id != observed_cell.encounter_id
                    or not previous <= use.simulator_time_ms <= observed_cell.exit_state.time_ms
                    or use.simulator_time_ms - replay._route_clock_zero_ms != use.route_time_ms
                    or use.decision is None
                    or use.decision.encounter_elapsed_ms != use.route_time_ms - observed_cell.raid_start_ms):
                raise ContinuousRouteReplayV1Error("cooldown use outside its live cell")
            ledger.commit(use)
            previous = use.simulator_time_ms
    accepted = tuple(use for cell in outcome.cells for use in cell.accepted_cooldown_uses)
    if accepted != outcome.accepted_cooldown_uses:
        raise ContinuousRouteReplayV1Error("cooldown evidence differs from cell receipts")

    # Historical offsets may be enforced solely by the external ledger.
    # Reconstruct the native terminal clocks from exactly what v29 loaded.
    native = _OnlineCooldownLedgerV1(replay._bindings, lane.static_equipment, {}, {})
    for row in receipt.permissions:
        native.deadlines[row.resource_id] = initial.time_ms + row.native_remaining_ms
    for use in accepted:
        native._start(native.bindings[use.action], use.simulator_time_ms)
    final_clocks = {ActionRef.from_wire(row["action"]): row for row in final.cooldowns}
    for row in receipt.permissions:
        observed = final_clocks.get(row.action)
        expected = max(native.remaining(row.resource_id, final.time_ms))
        if (not observed or observed["cooldown_duration_ms"] != row.personal_ms
                or abs(observed["ready_in_ms"] - expected) > 1):
            raise ContinuousRouteReplayV1Error(f"terminal native clock mismatch for {row.resource_id}")


def _verify_native_ownership(
    outcome: ContinuousRouteReplayOutcomeV1, lane: FrozenContinuousRouteLaneV1, zero: int,
) -> None:
    """Reconstruct wave boundaries independently of scheduled starts and gate decisions."""
    receipts = outcome.death_gate_receipts
    state = outcome.final_state.get("route_death_gates", {})
    gates = state.get("gates", ())
    if len(receipts) != len(lane.cells) - 1 or len(gates) != len(receipts):
        raise ContinuousRouteReplayV1Error("online scoring requires every applied native death gate")
    if not receipts:
        return
    dead = {row["target_index"] for row in _target_states(outcome.final_state) if row.get("dead")}
    for index, (gate, raw) in enumerate(zip(receipts, gates, strict=True)):
        if (gate.gate_index != index or gate.status != ROUTE_GATE_APPLIED
                or not dead.issuperset(gate.predecessor_target_indexes)
                or gate.fired_at_ms != gate.unlock_at_ms
                or gate.triggered_at_ms + gate.gap_ms != gate.unlock_at_ms
                or tuple(raw["predecessor_target_indexes"]) != gate.predecessor_target_indexes
                or tuple(raw["unlock_target_indexes"]) != gate.unlock_target_indexes
                or any(raw.get(key) != getattr(gate, key) for key in (
                    "gate_index", "status", "gap_ms", "triggered_at_ms", "unlock_at_ms"
                ))):
            raise ContinuousRouteReplayV1Error("native death gate receipt differs from terminal state")
    for index, cell in enumerate(outcome.cells):
        pull = receipts[index - 1].fired_at_ms - zero if index else lane.cells[0].raid_start_ms
        members = (receipts[index - 1].unlock_target_indexes if index
                   else receipts[0].predecessor_target_indexes)
        end = receipts[index].triggered_at_ms if index < len(receipts) else outcome.elapsed_ms
        live = cell.entry_state.attackable_target_indexes
        if (cell.raid_start_ms != pull or index and cell.entry_state.time_ms < pull + zero
                or not live or not set(live).issubset(members)
                or index < len(receipts) and receipts[index].predecessor_target_indexes != members):
            raise ContinuousRouteReplayV1Error("online encounter ownership differs from native unlock")
        for operation in cell.receipts:
            if operation.get("accepted") and not (
                cell.entry_state.time_ms <= operation["state_time_before_ms"] <= end
            ):
                raise ContinuousRouteReplayV1Error("scheduled operation outside owned encounter")
        for use in cell.accepted_cooldown_uses:
            targets = use.decision.attackable_target_indexes if use.decision else ()
            if (use.simulator_time_ms > end or not targets or not set(targets).issubset(members)):
                raise ContinuousRouteReplayV1Error("cooldown activation outside owned encounter")


__all__ = (
    "AcceptedCooldownUseAuditV1",
    "ContinuousRouteCellOutcomeV1",
    "ContinuousRouteReplayOutcomeV1",
    "ContinuousRouteReplayStatusV1",
    "ContinuousRouteReplayV1",
    "ContinuousRouteReplayV1Error",
    "ExplicitPerSeedRouteStartResolverV1",
    "ExpectedAcceptedCooldownUseV1",
    "FrozenContinuousRouteCellV1",
    "FrozenContinuousRouteLaneV1",
    "NativeContinuousRouteReplayV1",
    "OnlineCooldownOpportunityV1",
    "RoutePlayerStateWitnessV1",
    "RouteCapabilityParityReceiptV1",
    "RouteResourcePermissionV1",
    "build_explicit_route_start_resolver_v1",
    "build_frozen_burst_route_lane_v1",
    "paired_route_timing_observation_from_outcomes_v1",
    "evaluate_continuous_held_out_route_v1",
)
