"""Typed native death-gated route bridge on top of dynamic-v4 targets.

The successor wave is never unlocked by a historical absolute timestamp.  A
route gate is armed only after all native predecessor targets are dead, then
fires at that realized time plus its frozen gap. Route-owned armor changes
in v30 run on the realized unlock clock, with an optional absolute baseline.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .sim_bridge import SimBridgeProtocolError
from . import sim_bridge_dynamic_v2 as _v2
from . import sim_bridge_dynamic_v4 as _v4
from . import sim_bridge_dynamic_v5 as _v5


JSONMap = dict[str, Any]

ROUTE_DEATH_GATE_SCHEMA_V1 = "o2o_route_death_gates/v1"
ROUTE_DEATH_GATE_RECEIPT_SCHEMA_V1 = "o2o_route_death_gate_receipts/v1"
ROUTE_TARGET_LOCAL_TIMING_V1 = "TIME_ZERO_CONSTANT_ONLY"
ROUTE_FRESH_PULL_CHARGE_SCHEMA_V1 = "o2o_route_fresh_pull_charge/v1"

FRESH_PULL_SOURCE_INITIAL = "INITIAL_ROUTE_WAVE"
FRESH_PULL_SOURCE_SUCCESSOR = "SUCCESSOR_ROUTE_WAVE"
FRESH_PULL_CONSUMED_BY_CHARGE = "CHARGE_CAST"
FRESH_PULL_CONSUMED_BY_HOSTILE_RESULT = "FIRST_HOSTILE_RESULT"

ROUTE_GATE_WAITING = "WAITING_FOR_PREDECESSORS"
ROUTE_GATE_SCHEDULED = "SCHEDULED_AFTER_PREDECESSOR_DEATHS"
ROUTE_GATE_APPLIED = "UNLOCK_APPLIED"


class DynamicV6RouteConfigError(ValueError):
    """The route gate is ambiguous or conflicts with native v4 semantics."""


def _index_tuple(value: object, label: str) -> tuple[int, ...]:
    if not isinstance(value, tuple) or not value:
        raise DynamicV6RouteConfigError(f"{label} must be a nonempty tuple")
    if any(type(index) is not int or index < 0 for index in value):
        raise DynamicV6RouteConfigError(
            f"{label} must contain nonnegative integer indexes"
        )
    if tuple(sorted(set(value))) != value:
        raise DynamicV6RouteConfigError(
            f"{label} must be unique and strictly increasing"
        )
    return value


@dataclass(frozen=True)
class RouteDeathGateV1:
    gate_index: int
    predecessor_target_indexes: tuple[int, ...]
    unlock_target_indexes: tuple[int, ...]
    gap_ms: int
    successor_horizon_ms: int | None = None
    successor_fresh_pull: bool = False

    def __post_init__(self) -> None:
        if type(self.gate_index) is not int or self.gate_index < 0:
            raise DynamicV6RouteConfigError("gate_index must be nonnegative")
        predecessors = _index_tuple(
            self.predecessor_target_indexes,
            "predecessor_target_indexes",
        )
        unlocks = _index_tuple(
            self.unlock_target_indexes, "unlock_target_indexes"
        )
        if predecessors[-1] >= unlocks[0]:
            raise DynamicV6RouteConfigError(
                "predecessor and unlock indexes must be disjoint and ordered"
            )
        if type(self.gap_ms) is not int or self.gap_ms < 0:
            raise DynamicV6RouteConfigError("gap_ms must be nonnegative")
        if self.successor_horizon_ms is not None and (
            type(self.successor_horizon_ms) is not int
            or self.successor_horizon_ms <= 0
        ):
            raise DynamicV6RouteConfigError(
                "successor_horizon_ms must be None or a positive integer"
            )
        if not isinstance(self.successor_fresh_pull, bool):
            raise DynamicV6RouteConfigError(
                "successor_fresh_pull must be boolean"
            )

    def to_wire(self) -> JSONMap:
        result = {
            "gate_index": self.gate_index,
            "predecessor_target_indexes": list(
                self.predecessor_target_indexes
            ),
            "unlock_target_indexes": list(self.unlock_target_indexes),
            "gap_ms": self.gap_ms,
        }
        if self.successor_horizon_ms is not None:
            result["successor_horizon_ms"] = self.successor_horizon_ms
        if self.successor_fresh_pull:
            result["successor_fresh_pull"] = True
        return result


@dataclass(frozen=True)
class RouteDeathGateConfigV1:
    gates: tuple[RouteDeathGateV1, ...]
    initial_fresh_pull: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.initial_fresh_pull, bool):
            raise DynamicV6RouteConfigError(
                "initial_fresh_pull must be boolean"
            )
        if not isinstance(self.gates, tuple) or not self.gates or any(
            not isinstance(gate, RouteDeathGateV1) for gate in self.gates
        ):
            raise DynamicV6RouteConfigError(
                "gates must be a nonempty tuple of RouteDeathGateV1"
            )
        if tuple(gate.gate_index for gate in self.gates) != tuple(
            range(len(self.gates))
        ):
            raise DynamicV6RouteConfigError(
                "gate indexes must cover 0..N-1 in order"
            )
        predecessor_owner: dict[int, int] = {}
        unlock_owner: dict[int, int] = {}
        previous_unlock_maximum = -1
        for gate in self.gates:
            if (
                gate.successor_horizon_ms is not None
                and gate.gate_index != len(self.gates) - 1
            ):
                raise DynamicV6RouteConfigError(
                    "successor_horizon_ms is only valid on the final gate"
                )
            if gate.unlock_target_indexes[0] <= previous_unlock_maximum:
                raise DynamicV6RouteConfigError(
                    "unlock target ranges must be ordered"
                )
            previous_unlock_maximum = gate.unlock_target_indexes[-1]
            for target_index in gate.predecessor_target_indexes:
                if target_index in predecessor_owner:
                    raise DynamicV6RouteConfigError(
                        f"target {target_index} has duplicate predecessor owners"
                    )
                if (
                    target_index in unlock_owner
                    and unlock_owner[target_index] >= gate.gate_index
                ):
                    raise DynamicV6RouteConfigError(
                        f"target {target_index} is not unlocked before predecessor use"
                    )
                predecessor_owner[target_index] = gate.gate_index
            for target_index in gate.unlock_target_indexes:
                if target_index in unlock_owner:
                    raise DynamicV6RouteConfigError(
                        f"target {target_index} has duplicate unlock owners"
                    )
                unlock_owner[target_index] = gate.gate_index

    @property
    def owned_unlock_target_indexes(self) -> tuple[int, ...]:
        return tuple(
            target_index
            for gate in self.gates
            for target_index in gate.unlock_target_indexes
        )

    @property
    def fresh_pull_gate_count(self) -> int:
        return sum(gate.successor_fresh_pull for gate in self.gates)

    def validate_against(
        self, dynamic: _v4.DynamicTargetSemanticsConfigV4
    ) -> None:
        if not isinstance(dynamic, _v4.DynamicTargetSemanticsConfigV4):
            raise TypeError("dynamic must be DynamicTargetSemanticsConfigV4")
        target_count = len(dynamic.target_health)
        if any(
            target_index >= target_count
            for gate in self.gates
            for target_index in (
                *gate.predecessor_target_indexes,
                *gate.unlock_target_indexes,
            )
        ):
            raise DynamicV6RouteConfigError(
                "route gate references an unknown target index"
            )
        if any(
            gate.gap_ms > dynamic.idle_advance_horizon_ms
            for gate in self.gates
        ):
            raise DynamicV6RouteConfigError(
                "route gate gap exceeds the route horizon"
            )
        owned = self.owned_unlock_target_indexes
        if any(event.relative_to_wave_unlock and event.target_index not in owned
               for event in dynamic.effective_armor_events):
            raise DynamicV6RouteConfigError(
                "relative armor requires a route-owned unlock target"
            )
        for target_index in owned:
            events = tuple(
                event
                for event in dynamic.attackability_events
                if event.target_index == target_index
            )
            if len(events) != 1 or not (
                events[0].time_ms == 0 and events[0].attackable is False
            ):
                raise DynamicV6RouteConfigError(
                    f"route-owned unlock target {target_index} requires exactly "
                    "one time-zero attackable=false event"
                )
            if any(
                event.target_index == target_index and event.time_ms != 0
                and not event.relative_to_wave_unlock
                for event in dynamic.effective_armor_events
            ):
                raise DynamicV6RouteConfigError(
                    f"route-owned unlock target {target_index} cannot have "
                    "fixed nonzero-time armor semantics"
                )
            if any(
                event.target_index == target_index
                for event in dynamic.background_damage_events
            ):
                raise DynamicV6RouteConfigError(
                    f"route-owned unlock target {target_index} cannot have "
                    "fixed background damage"
                )

    def to_wire(self) -> JSONMap:
        result: JSONMap = {
            "schema": ROUTE_DEATH_GATE_SCHEMA_V1,
            "gates": [gate.to_wire() for gate in self.gates],
        }
        if self.initial_fresh_pull:
            result["initial_fresh_pull"] = True
        return result


@dataclass(frozen=True)
class RouteDeathGateLoadReceiptV1:
    schema: str
    environment_generation: int
    gate_count: int
    owned_unlock_target_count: int
    target_local_timing_mode: str
    initial_fresh_pull: bool
    fresh_pull_gate_count: int


@dataclass(frozen=True)
class RouteDeathGateEntryStateV1:
    gate_index: int
    predecessor_target_indexes: tuple[int, ...]
    unlock_target_indexes: tuple[int, ...]
    gap_ms: int
    status: str
    triggered_at_ms: int | None
    unlock_at_ms: int | None
    canceled_responsive_wake_id: str | None
    canceled_responsive_wake_time_ms: int | None
    successor_horizon_ms: int | None
    successor_horizon_at_ms: int | None
    successor_horizon_reached_at_ms: int | None
    successor_fresh_pull: bool


@dataclass(frozen=True)
class RouteDeathGateStateV1:
    schema: str
    environment_generation: int
    next_gate_index: int
    receipts_processed: int
    gates: tuple[RouteDeathGateEntryStateV1, ...]


@dataclass(frozen=True)
class RouteDeathGateTransitionReceiptV1:
    gate_index: int
    predecessor_target_indexes: tuple[int, ...]
    unlock_target_indexes: tuple[int, ...]
    gap_ms: int
    triggered_at_ms: int
    unlock_at_ms: int
    fired_at_ms: int
    status: str
    retargeted_to: int | None
    canceled_responsive_wake_id: str | None
    canceled_responsive_wake_time_ms: int | None
    successor_horizon_ms: int | None
    successor_horizon_at_ms: int | None
    successor_horizon_reached_at_ms: int | None
    successor_fresh_pull: bool
    fresh_pull_charge_armed: bool


@dataclass(frozen=True)
class RouteFreshPullChargeStateV1:
    schema: str
    available: bool
    armed_at_ms: int | None
    source: str | None
    gate_index: int | None
    consumed_at_ms: int | None
    consumption_cause: str | None


@dataclass(frozen=True)
class RouteDeathGateReceiptBatchV1:
    schema: str
    environment_generation: int
    cursor: int
    next_cursor: int
    schedule_complete: bool
    receipts: tuple[RouteDeathGateTransitionReceiptV1, ...]


@dataclass(frozen=True)
class DynamicRouteLoadResultV1:
    dynamic_receipt: _v4.DynamicLoadReceiptV4
    route_receipt: RouteDeathGateLoadReceiptV1
    state: JSONMap


def _optional_nonnegative_int(
    value: object, label: str
) -> int | None:
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise SimBridgeProtocolError(f"{label} must be null or nonnegative integer")
    return value


def _optional_nonempty_text(value: object, label: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise SimBridgeProtocolError(f"{label} must be null or nonempty text")
    return value


def _bool(value: Mapping[str, Any], field: str) -> bool:
    result = value.get(field)
    if not isinstance(result, bool):
        raise SimBridgeProtocolError(f"{field} must be boolean")
    return result


def _fresh_pull_charge_state(
    raw: object,
    *,
    config: RouteDeathGateConfigV1,
    route_state: RouteDeathGateStateV1,
) -> RouteFreshPullChargeStateV1:
    if not isinstance(raw, Mapping):
        raise SimBridgeProtocolError("state lacks fresh_pull_charge")
    required = {"schema", "available"}
    optional = {
        "armed_at_ms",
        "source",
        "gate_index",
        "consumed_at_ms",
        "consumption_cause",
    }
    if not required.issubset(raw) or set(raw) - required - optional:
        raise SimBridgeProtocolError(
            "fresh-pull Charge state field set differs"
        )
    state = RouteFreshPullChargeStateV1(
        schema=_v2._text_field(raw, "schema"),
        available=_bool(raw, "available"),
        armed_at_ms=_optional_nonnegative_int(
            raw.get("armed_at_ms"), "armed_at_ms"
        ),
        source=_optional_nonempty_text(raw.get("source"), "source"),
        gate_index=_optional_nonnegative_int(
            raw.get("gate_index"), "gate_index"
        ),
        consumed_at_ms=_optional_nonnegative_int(
            raw.get("consumed_at_ms"), "consumed_at_ms"
        ),
        consumption_cause=_optional_nonempty_text(
            raw.get("consumption_cause"), "consumption_cause"
        ),
    )
    if state.schema != ROUTE_FRESH_PULL_CHARGE_SCHEMA_V1:
        raise SimBridgeProtocolError(
            "fresh-pull Charge state schema differs"
        )
    if state.source is None:
        if (
            state.available
            or state.armed_at_ms is not None
            or state.gate_index is not None
            or state.consumed_at_ms is not None
            or state.consumption_cause is not None
        ):
            raise SimBridgeProtocolError(
                "unarmed fresh-pull Charge state contains lifecycle evidence"
            )
        return state
    if state.armed_at_ms is None:
        raise SimBridgeProtocolError(
            "armed fresh-pull Charge state lacks armed_at_ms"
        )
    if state.available:
        if state.consumed_at_ms is not None or state.consumption_cause is not None:
            raise SimBridgeProtocolError(
                "available fresh-pull Charge state is already consumed"
            )
    elif (
        state.consumed_at_ms is None
        or state.consumption_cause
        not in {
            FRESH_PULL_CONSUMED_BY_CHARGE,
            FRESH_PULL_CONSUMED_BY_HOSTILE_RESULT,
        }
        or state.consumed_at_ms < state.armed_at_ms
    ):
        raise SimBridgeProtocolError(
            "consumed fresh-pull Charge state lacks valid consumption evidence"
        )
    if state.source == FRESH_PULL_SOURCE_INITIAL:
        if (
            not config.initial_fresh_pull
            or state.gate_index is not None
            or state.armed_at_ms != 0
        ):
            raise SimBridgeProtocolError(
                "initial fresh-pull Charge state differs from route binding"
            )
    elif state.source == FRESH_PULL_SOURCE_SUCCESSOR:
        if state.gate_index is None or state.gate_index >= len(config.gates):
            raise SimBridgeProtocolError(
                "successor fresh-pull Charge state has unknown gate"
            )
        gate = config.gates[state.gate_index]
        gate_state = route_state.gates[state.gate_index]
        if (
            not gate.successor_fresh_pull
            or gate_state.status != ROUTE_GATE_APPLIED
            or gate_state.unlock_at_ms != state.armed_at_ms
        ):
            raise SimBridgeProtocolError(
                "successor fresh-pull Charge state differs from route binding"
            )
    else:
        raise SimBridgeProtocolError(
            "fresh-pull Charge state source is unsupported"
        )
    return state


def _route_load_receipt(
    raw: object,
    *,
    generation: int,
    config: RouteDeathGateConfigV1,
) -> RouteDeathGateLoadReceiptV1:
    if not isinstance(raw, Mapping):
        raise SimBridgeProtocolError(
            "load_dynamic_v6 lacks route_death_gate_load receipt"
        )
    expected = {
        "schema",
        "environment_generation",
        "gate_count",
        "owned_unlock_target_count",
        "target_local_timing_mode",
        "initial_fresh_pull",
        "fresh_pull_gate_count",
    }
    if set(raw) != expected:
        raise SimBridgeProtocolError(
            "route death gate load receipt field set differs"
        )
    receipt = RouteDeathGateLoadReceiptV1(
        schema=_v2._text_field(raw, "schema"),
        environment_generation=_v2._positive_int_field(
            raw, "environment_generation"
        ),
        gate_count=_v2._nonnegative_int(raw.get("gate_count"), "gate_count"),
        owned_unlock_target_count=_v2._nonnegative_int(
            raw.get("owned_unlock_target_count"),
            "owned_unlock_target_count",
        ),
        target_local_timing_mode=_v2._text_field(
            raw, "target_local_timing_mode"
        ),
        initial_fresh_pull=_bool(raw, "initial_fresh_pull"),
        fresh_pull_gate_count=_v2._nonnegative_int(
            raw.get("fresh_pull_gate_count"), "fresh_pull_gate_count"
        ),
    )
    if (
        receipt.schema != ROUTE_DEATH_GATE_SCHEMA_V1
        or receipt.environment_generation != generation
        or receipt.gate_count != len(config.gates)
        or receipt.owned_unlock_target_count
        != len(config.owned_unlock_target_indexes)
        or receipt.target_local_timing_mode != ROUTE_TARGET_LOCAL_TIMING_V1
        or receipt.initial_fresh_pull != config.initial_fresh_pull
        or receipt.fresh_pull_gate_count != config.fresh_pull_gate_count
    ):
        raise SimBridgeProtocolError(
            "route death gate load receipt differs from request binding"
        )
    return receipt


def _route_state(
    raw: object,
    *,
    generation: int,
    config: RouteDeathGateConfigV1,
) -> RouteDeathGateStateV1:
    if not isinstance(raw, Mapping):
        raise SimBridgeProtocolError("state lacks route_death_gates")
    expected = {
        "schema",
        "environment_generation",
        "next_gate_index",
        "receipts_processed",
        "gates",
    }
    if set(raw) != expected:
        raise SimBridgeProtocolError("route death gate state field set differs")
    rows = raw.get("gates")
    if not isinstance(rows, list) or len(rows) != len(config.gates):
        raise SimBridgeProtocolError("route death gate state count differs")
    parsed: list[RouteDeathGateEntryStateV1] = []
    for position, (value, gate) in enumerate(zip(rows, config.gates)):
        if not isinstance(value, Mapping):
            raise SimBridgeProtocolError(
                f"route death gate state row {position} must be an object"
            )
        required = {
            "gate_index",
            "predecessor_target_indexes",
            "unlock_target_indexes",
            "gap_ms",
            "status",
            "successor_fresh_pull",
        }
        if not required.issubset(value) or set(value) - (
            required
            | {
                "triggered_at_ms",
                "unlock_at_ms",
                "canceled_responsive_wake_id",
                "canceled_responsive_wake_time_ms",
                "successor_horizon_ms",
                "successor_horizon_at_ms",
                "successor_horizon_reached_at_ms",
            }
        ):
            raise SimBridgeProtocolError(
                f"route death gate state row {position} field set differs"
            )
        predecessors = value.get("predecessor_target_indexes")
        unlocks = value.get("unlock_target_indexes")
        if not isinstance(predecessors, list) or not isinstance(unlocks, list):
            raise SimBridgeProtocolError("route gate state indexes must be lists")
        row = RouteDeathGateEntryStateV1(
            gate_index=_v2._nonnegative_int(
                value.get("gate_index"), "gate_index"
            ),
            predecessor_target_indexes=tuple(predecessors),
            unlock_target_indexes=tuple(unlocks),
            gap_ms=_v2._nonnegative_int(value.get("gap_ms"), "gap_ms"),
            status=_v2._text_field(value, "status"),
            triggered_at_ms=_optional_nonnegative_int(
                value.get("triggered_at_ms"), "triggered_at_ms"
            ),
            unlock_at_ms=_optional_nonnegative_int(
                value.get("unlock_at_ms"), "unlock_at_ms"
            ),
            canceled_responsive_wake_id=_optional_nonempty_text(
                value.get("canceled_responsive_wake_id"),
                "canceled_responsive_wake_id",
            ),
            canceled_responsive_wake_time_ms=_optional_nonnegative_int(
                value.get("canceled_responsive_wake_time_ms"),
                "canceled_responsive_wake_time_ms",
            ),
            successor_horizon_ms=_optional_nonnegative_int(
                value.get("successor_horizon_ms"), "successor_horizon_ms"
            ),
            successor_horizon_at_ms=_optional_nonnegative_int(
                value.get("successor_horizon_at_ms"),
                "successor_horizon_at_ms",
            ),
            successor_horizon_reached_at_ms=_optional_nonnegative_int(
                value.get("successor_horizon_reached_at_ms"),
                "successor_horizon_reached_at_ms",
            ),
            successor_fresh_pull=_bool(value, "successor_fresh_pull"),
        )
        if (
            row.gate_index != gate.gate_index
            or row.predecessor_target_indexes
            != gate.predecessor_target_indexes
            or row.unlock_target_indexes != gate.unlock_target_indexes
            or row.gap_ms != gate.gap_ms
            or row.status
            not in {
                ROUTE_GATE_WAITING,
                ROUTE_GATE_SCHEDULED,
                ROUTE_GATE_APPLIED,
            }
            or ((row.triggered_at_ms is None) != (row.unlock_at_ms is None))
            or (
                (row.canceled_responsive_wake_id is None)
                != (row.canceled_responsive_wake_time_ms is None)
            )
            or (
                row.triggered_at_ms is not None
                and row.unlock_at_ms != row.triggered_at_ms + row.gap_ms
            )
            or row.successor_horizon_ms != gate.successor_horizon_ms
            or row.successor_fresh_pull != gate.successor_fresh_pull
            or (
                gate.successor_horizon_ms is None
                and (
                    row.successor_horizon_at_ms is not None
                    or row.successor_horizon_reached_at_ms is not None
                )
            )
            or (
                gate.successor_horizon_ms is not None
                and row.triggered_at_ms is None
                and (
                    row.successor_horizon_at_ms is not None
                    or row.successor_horizon_reached_at_ms is not None
                )
            )
            or (
                gate.successor_horizon_ms is not None
                and row.triggered_at_ms is not None
                and row.successor_horizon_at_ms
                != row.unlock_at_ms + gate.successor_horizon_ms
            )
            or (
                row.successor_horizon_reached_at_ms is not None
                and row.successor_horizon_reached_at_ms
                != row.successor_horizon_at_ms
            )
        ):
            raise SimBridgeProtocolError(
                f"route death gate state row {position} differs from binding"
            )
        parsed.append(row)
    state = RouteDeathGateStateV1(
        schema=_v2._text_field(raw, "schema"),
        environment_generation=_v2._positive_int_field(
            raw, "environment_generation"
        ),
        next_gate_index=_v2._nonnegative_int(
            raw.get("next_gate_index"), "next_gate_index"
        ),
        receipts_processed=_v2._nonnegative_int(
            raw.get("receipts_processed"), "receipts_processed"
        ),
        gates=tuple(parsed),
    )
    if (
        state.schema != ROUTE_DEATH_GATE_SCHEMA_V1
        or state.environment_generation != generation
        or state.next_gate_index > len(config.gates)
        or state.receipts_processed
        != sum(
            1
            for row, gate in zip(state.gates, config.gates)
            if row.status == ROUTE_GATE_APPLIED
            and (
                gate.successor_horizon_ms is None
                or row.successor_horizon_reached_at_ms is not None
            )
        )
    ):
        raise SimBridgeProtocolError(
            "route death gate state differs from environment binding"
        )
    return state


def _route_receipt_batch(
    raw: object,
    *,
    generation: int,
    config: RouteDeathGateConfigV1,
    cursor: int,
) -> RouteDeathGateReceiptBatchV1:
    if not isinstance(raw, Mapping):
        raise SimBridgeProtocolError("route gate receipt response lacks batch")
    expected = {
        "schema",
        "environment_generation",
        "cursor",
        "next_cursor",
        "schedule_complete",
        "receipts",
    }
    if set(raw) != expected:
        raise SimBridgeProtocolError("route gate receipt batch field set differs")
    rows = raw.get("receipts")
    # Go encodes its nil receipt slice as JSON null before the first gate
    # fires.  That is the empty stream at the requested cursor, not a malformed
    # batch.
    if rows is None:
        rows = []
    if not isinstance(rows, list):
        raise SimBridgeProtocolError("route gate receipts must be a list")
    receipts: list[RouteDeathGateTransitionReceiptV1] = []
    for position, value in enumerate(rows):
        if not isinstance(value, Mapping):
            raise SimBridgeProtocolError(
                f"route gate receipt {position} must be an object"
            )
        required = {
            "gate_index",
            "predecessor_target_indexes",
            "unlock_target_indexes",
            "gap_ms",
            "triggered_at_ms",
            "unlock_at_ms",
            "fired_at_ms",
            "status",
            "successor_fresh_pull",
            "fresh_pull_charge_armed",
        }
        if not required.issubset(value) or set(value) - (
            required
            | {
                "retargeted_to",
                "canceled_responsive_wake_id",
                "canceled_responsive_wake_time_ms",
                "successor_horizon_ms",
                "successor_horizon_at_ms",
                "successor_horizon_reached_at_ms",
            }
        ):
            raise SimBridgeProtocolError(
                f"route gate receipt {position} field set differs"
            )
        gate_index = _v2._nonnegative_int(
            value.get("gate_index"), "gate_index"
        )
        if gate_index >= len(config.gates):
            raise SimBridgeProtocolError("route gate receipt index is unknown")
        gate = config.gates[gate_index]
        predecessors = value.get("predecessor_target_indexes")
        unlocks = value.get("unlock_target_indexes")
        if not isinstance(predecessors, list) or not isinstance(unlocks, list):
            raise SimBridgeProtocolError("route gate receipt indexes must be lists")
        receipt = RouteDeathGateTransitionReceiptV1(
            gate_index=gate_index,
            predecessor_target_indexes=tuple(predecessors),
            unlock_target_indexes=tuple(unlocks),
            gap_ms=_v2._nonnegative_int(value.get("gap_ms"), "gap_ms"),
            triggered_at_ms=_v2._nonnegative_int(
                value.get("triggered_at_ms"), "triggered_at_ms"
            ),
            unlock_at_ms=_v2._nonnegative_int(
                value.get("unlock_at_ms"), "unlock_at_ms"
            ),
            fired_at_ms=_v2._nonnegative_int(
                value.get("fired_at_ms"), "fired_at_ms"
            ),
            status=_v2._text_field(value, "status"),
            retargeted_to=_optional_nonnegative_int(
                value.get("retargeted_to"), "retargeted_to"
            ),
            canceled_responsive_wake_id=_optional_nonempty_text(
                value.get("canceled_responsive_wake_id"),
                "canceled_responsive_wake_id",
            ),
            canceled_responsive_wake_time_ms=_optional_nonnegative_int(
                value.get("canceled_responsive_wake_time_ms"),
                "canceled_responsive_wake_time_ms",
            ),
            successor_horizon_ms=_optional_nonnegative_int(
                value.get("successor_horizon_ms"), "successor_horizon_ms"
            ),
            successor_horizon_at_ms=_optional_nonnegative_int(
                value.get("successor_horizon_at_ms"),
                "successor_horizon_at_ms",
            ),
            successor_horizon_reached_at_ms=_optional_nonnegative_int(
                value.get("successor_horizon_reached_at_ms"),
                "successor_horizon_reached_at_ms",
            ),
            successor_fresh_pull=_bool(value, "successor_fresh_pull"),
            fresh_pull_charge_armed=_bool(
                value, "fresh_pull_charge_armed"
            ),
        )
        if (
            receipt.predecessor_target_indexes
            != gate.predecessor_target_indexes
            or receipt.unlock_target_indexes != gate.unlock_target_indexes
            or receipt.gap_ms != gate.gap_ms
            or receipt.unlock_at_ms
            != receipt.triggered_at_ms + receipt.gap_ms
            or receipt.fired_at_ms != receipt.unlock_at_ms
            or receipt.status != ROUTE_GATE_APPLIED
            or (
                (receipt.canceled_responsive_wake_id is None)
                != (receipt.canceled_responsive_wake_time_ms is None)
            )
            or receipt.successor_horizon_ms != gate.successor_horizon_ms
            or receipt.successor_fresh_pull != gate.successor_fresh_pull
            or receipt.fresh_pull_charge_armed
            != gate.successor_fresh_pull
            or (
                gate.successor_horizon_ms is None
                and (
                    receipt.successor_horizon_at_ms is not None
                    or receipt.successor_horizon_reached_at_ms is not None
                )
            )
            or (
                gate.successor_horizon_ms is not None
                and (
                    receipt.successor_horizon_at_ms
                    != receipt.unlock_at_ms + gate.successor_horizon_ms
                    or receipt.successor_horizon_reached_at_ms
                    != receipt.successor_horizon_at_ms
                )
            )
        ):
            raise SimBridgeProtocolError(
                f"route gate receipt {position} differs from binding"
            )
        receipts.append(receipt)
    batch = RouteDeathGateReceiptBatchV1(
        schema=_v2._text_field(raw, "schema"),
        environment_generation=_v2._positive_int_field(
            raw, "environment_generation"
        ),
        cursor=_v2._nonnegative_int(raw.get("cursor"), "cursor"),
        next_cursor=_v2._nonnegative_int(
            raw.get("next_cursor"), "next_cursor"
        ),
        schedule_complete=_bool(raw, "schedule_complete"),
        receipts=tuple(receipts),
    )
    if (
        batch.schema != ROUTE_DEATH_GATE_RECEIPT_SCHEMA_V1
        or batch.environment_generation != generation
        or batch.cursor != cursor
        or batch.next_cursor != cursor + len(batch.receipts)
    ):
        raise SimBridgeProtocolError(
            "route gate receipt batch differs from request binding"
        )
    return batch


def _execution_horizon_ms_v6(
    dynamic: _v4.DynamicTargetSemanticsConfigV4,
    route_state: RouteDeathGateStateV1,
) -> int:
    """Mirror Go's route-relative responsive-wake horizon exactly."""

    realized = route_state.gates[-1].successor_horizon_at_ms
    return (
        dynamic.idle_advance_horizon_ms
        if realized is None
        else realized
    )


class SimulatorBridgeDynamicV6(_v5.SimulatorBridgeDynamicV5):
    """One native route load with death-gated successor attackability."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._route_binding: tuple[int, RouteDeathGateConfigV1] | None = None

    def _clear_dynamic_bindings(self) -> None:
        super()._clear_dynamic_bindings()
        self._route_binding = None

    def _armor_unlock_times_ms(self) -> Mapping[int, int] | None:
        if self._route_binding is None:
            return None
        _, config = self._route_binding
        times: dict[int, int] = {}
        for gate in self.route_death_gate_receipts().receipts:
            for target in gate.unlock_target_indexes:
                if target in times:
                    raise SimBridgeProtocolError("duplicate armor unlock gate")
                times[target] = gate.fired_at_ms
        # Go defers the last gate's receipt until a declared successor
        # horizon. Its applied state already carries the realized unlock.
        final = config.gates[-1]
        if final.successor_horizon_ms is not None and final.unlock_target_indexes[0] not in times:
            state = self.route_death_gate_state().gates[-1]
            if state.status == ROUTE_GATE_APPLIED and state.unlock_at_ms is not None:
                times.update(dict.fromkeys(state.unlock_target_indexes, state.unlock_at_ms))
        return times

    def load_dynamic_v6(
        self,
        request: Mapping[str, Any],
        seed: int,
        dynamic: _v4.DynamicTargetSemanticsConfigV4,
        route_gates: RouteDeathGateConfigV1,
        player_state: _v5.PlayerStateCheckpointV1 | None = None,
    ) -> DynamicRouteLoadResultV1:
        self._clear_dynamic_bindings()
        if not isinstance(dynamic, _v4.DynamicTargetSemanticsConfigV4):
            raise TypeError("dynamic must be DynamicTargetSemanticsConfigV4")
        if not isinstance(route_gates, RouteDeathGateConfigV1):
            raise TypeError("route_gates must be RouteDeathGateConfigV1")
        if player_state is not None and not isinstance(
            player_state, _v5.PlayerStateCheckpointV1
        ):
            raise TypeError("player_state must be PlayerStateCheckpointV1 or None")
        route_gates.validate_against(dynamic)
        request_copy = _v2._strict_json_object_v2(
            request, "RaidSimRequest"
        )
        _v4._validate_request_binding_v4(request_copy, dynamic)
        payload: JSONMap = {
            "request": request_copy,
            "seed": _v2._signed_int64(seed, "seed"),
            "dynamic": dynamic.to_wire(),
            "route_gates": route_gates.to_wire(),
        }
        if player_state is not None:
            payload["player_state"] = player_state.to_wire()
        response = self._request("load_dynamic_v6", **payload)
        raw_dynamic = response.get("dynamic_load")
        if not isinstance(raw_dynamic, Mapping):
            raise SimBridgeProtocolError(
                "load_dynamic_v6 lacks dynamic_load receipt"
            )
        dynamic_receipt = _v4._dynamic_load_receipt_v4(
            raw_dynamic, dynamic
        )
        generation = _v2._positive_int_field(
            response, "environment_generation"
        )
        if generation != dynamic_receipt.environment_generation:
            raise SimBridgeProtocolError(
                "load_dynamic_v6 generation differs from dynamic receipt"
            )
        route_receipt = _route_load_receipt(
            response.get("route_death_gate_load"),
            generation=generation,
            config=route_gates,
        )
        state = _v2._state_field(response, "load_dynamic_v6")
        route_state = _route_state(
            state.get("route_death_gates"),
            generation=generation,
            config=route_gates,
        )
        _v4._validate_dynamic_state_binding_v4(
            state,
            generation=generation,
            config=dynamic,
            execution_horizon_ms=_execution_horizon_ms_v6(
                dynamic, route_state
            ),
        )
        fresh_pull = _fresh_pull_charge_state(
            state.get("fresh_pull_charge"),
            config=route_gates,
            route_state=route_state,
        )
        if route_gates.initial_fresh_pull:
            if (
                not fresh_pull.available
                or fresh_pull.source != FRESH_PULL_SOURCE_INITIAL
            ):
                raise SimBridgeProtocolError(
                    "load_dynamic_v6 did not arm declared initial fresh pull"
                )
        elif fresh_pull.source is not None:
            raise SimBridgeProtocolError(
                "load_dynamic_v6 fabricated initial fresh-pull evidence"
            )
        if player_state is not None:
            _v5._validate_player_state_at_load(state, player_state)
        self._dynamic_binding = (
            generation,
            dynamic_receipt.config_digest,
            dynamic,
        )
        self._route_binding = (generation, route_gates)
        return DynamicRouteLoadResultV1(
            dynamic_receipt=dynamic_receipt,
            route_receipt=route_receipt,
            state=state,
        )

    def _validate_bound_state(self, state: Mapping[str, Any]) -> None:
        if self._route_binding is not None:
            generation, route_gates = self._route_binding
            route_state = _route_state(
                state.get("route_death_gates"),
                generation=generation,
                config=route_gates,
            )
            dynamic, dynamic_generation = self._require_v4_binding("state")
            if dynamic_generation != generation:
                raise SimBridgeProtocolError(
                    "dynamic-v6 route and target generations differ"
                )
            _v4._validate_dynamic_state_binding_v4(
                state,
                generation=generation,
                config=dynamic,
                execution_horizon_ms=_execution_horizon_ms_v6(
                    dynamic, route_state
                ),
            )
            _fresh_pull_charge_state(
                state.get("fresh_pull_charge"),
                config=route_gates,
                route_state=route_state,
            )
            return
        super()._validate_bound_state(state)

    def parsed_dynamic_state(
        self, state: Mapping[str, Any] | None = None
    ) -> _v4.ParsedDynamicStateV4 | Any:
        if self._route_binding is None:
            return super().parsed_dynamic_state(state)
        generation, route_gates = self._route_binding
        dynamic, dynamic_generation = self._require_v4_binding(
            "parsed_dynamic_state"
        )
        if dynamic_generation != generation:
            raise SimBridgeProtocolError(
                "dynamic-v6 route and target generations differ"
            )
        current = self.state() if state is None else state
        route_state = _route_state(
            current.get("route_death_gates"),
            generation=generation,
            config=route_gates,
        )
        return _v4._validate_dynamic_state_binding_v4(
            current,
            generation=generation,
            config=dynamic,
            execution_horizon_ms=_execution_horizon_ms_v6(
                dynamic, route_state
            ),
        )

    def route_death_gate_state(
        self, state: Mapping[str, Any] | None = None
    ) -> RouteDeathGateStateV1:
        if self._route_binding is None:
            raise SimBridgeProtocolError("bridge is not route-v6 bound")
        generation, route_gates = self._route_binding
        current = self.state() if state is None else state
        return _route_state(
            current.get("route_death_gates"),
            generation=generation,
            config=route_gates,
        )

    def fresh_pull_charge_state(
        self, state: Mapping[str, Any] | None = None
    ) -> RouteFreshPullChargeStateV1:
        if self._route_binding is None:
            raise SimBridgeProtocolError("bridge is not route-v6 bound")
        generation, route_gates = self._route_binding
        current = self.state() if state is None else state
        route_state = _route_state(
            current.get("route_death_gates"),
            generation=generation,
            config=route_gates,
        )
        return _fresh_pull_charge_state(
            current.get("fresh_pull_charge"),
            config=route_gates,
            route_state=route_state,
        )

    def route_death_gate_receipts(
        self, *, cursor: int = 0
    ) -> RouteDeathGateReceiptBatchV1:
        if self._route_binding is None:
            raise SimBridgeProtocolError("bridge is not route-v6 bound")
        generation, route_gates = self._route_binding
        normalized_cursor = _v2._nonnegative_int(cursor, "cursor")
        response = self._request(
            "route_death_gate_receipts", cursor=normalized_cursor
        )
        return _route_receipt_batch(
            response.get("route_death_gate_receipts"),
            generation=generation,
            config=route_gates,
            cursor=normalized_cursor,
        )


__all__ = (
    "DynamicRouteLoadResultV1",
    "DynamicV6RouteConfigError",
    "FRESH_PULL_CONSUMED_BY_CHARGE",
    "FRESH_PULL_CONSUMED_BY_HOSTILE_RESULT",
    "FRESH_PULL_SOURCE_INITIAL",
    "FRESH_PULL_SOURCE_SUCCESSOR",
    "ROUTE_DEATH_GATE_RECEIPT_SCHEMA_V1",
    "ROUTE_DEATH_GATE_SCHEMA_V1",
    "ROUTE_FRESH_PULL_CHARGE_SCHEMA_V1",
    "ROUTE_TARGET_LOCAL_TIMING_V1",
    "RouteDeathGateConfigV1",
    "RouteDeathGateEntryStateV1",
    "RouteDeathGateLoadReceiptV1",
    "RouteDeathGateReceiptBatchV1",
    "RouteDeathGateStateV1",
    "RouteDeathGateTransitionReceiptV1",
    "RouteDeathGateV1",
    "RouteFreshPullChargeStateV1",
    "SimulatorBridgeDynamicV6",
)
