"""Causal route-level opportunities for one finite cooldown resource.

The route planner may nominate several ordered wave opportunities for a long
cooldown.  This runtime considers only the caller-confirmed current wave, the
wave-relative clock, the causal policy observation and the bridge's current
``AvailableAction`` rows.  A nomination consumes the resource only after the
native executor returns the matching accepted action receipt.

This module deliberately does not infer wave boundaries, target deaths or any
other future route fact.  It is an independent macro-resource interface; the
per-wave controller remains responsible for all other actions.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from .causal_action_program_v1 import (
    OptionalOffGcdPrefixV1,
    ProgramDecisionV1,
)
from .causal_guard_v1 import (
    SKIP_PLAN,
    ObservableCausalGuardV1,
    evaluate_observable_guard_v1,
    observable_causal_guard_from_dict_v1,
)
from .policy_observation_causal_projection_v1 import CausalLiveStateProjectionV1
from .sim_bridge import ActionRef, AvailableAction, SimBridgeProtocolError


JSONMap = dict[str, Any]

RESOURCE_SCHEMA_V1 = "offline_route_cooldown_resource/v1"
SESSION_SCHEMA_V1 = "offline_route_cooldown_session/v1"
ORDERED_WAVE_OPPORTUNITIES = "ORDERED_WAVE_OPPORTUNITIES"
NO_USE = "NO_USE"
CURRENT_OBSERVATION_CONTRACT_V1 = (
    "CALLER_CONFIRMED_WAVE_AND_CURRENT_CAUSAL_OBSERVATION_ONLY"
)
NATIVE_RECEIPT_COMMIT_CONTRACT_V1 = (
    "MATCHING_NATIVE_ACCEPTED_EXECUTION_RECEIPT_ONLY"
)


class OfflineRouteCooldownOpportunityV1Error(RuntimeError):
    """A route cooldown opportunity cannot be evaluated or committed."""


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be nonempty text")
    return value.strip()


def _integer(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be an integer")
    return value


def _action(value: object, label: str) -> ActionRef:
    if not isinstance(value, ActionRef):
        raise TypeError(f"{label} must be ActionRef")
    identities = (value.spell_id, value.item_id, value.other_id)
    if any(
        isinstance(field, bool) or not isinstance(field, int) or field < 0
        for field in (*identities, value.tag)
    ) or sum(field > 0 for field in identities) != 1:
        raise ValueError(f"{label} has an invalid exact identity")
    return value


def _exact_mapping(
    value: object, fields: set[str], label: str
) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{label} must be an object")
    if set(value) != fields:
        raise ValueError(
            f"{label} fields differ: expected {sorted(fields)}, "
            f"got {sorted(value)}"
        )
    return value


@dataclass(frozen=True)
class RouteCooldownOpportunityV1:
    """One current-observation attempt to spend a resource in one wave."""

    opportunity_id: str
    wave_id: str
    action_ref: ActionRef
    window_start_ms: int
    window_end_ms: int
    guard: ObservableCausalGuardV1

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "opportunity_id", _text(self.opportunity_id, "opportunity_id")
        )
        object.__setattr__(self, "wave_id", _text(self.wave_id, "wave_id"))
        _action(self.action_ref, "action_ref")
        _integer(self.window_start_ms, "window_start_ms")
        _integer(self.window_end_ms, "window_end_ms")
        if self.window_start_ms > self.window_end_ms:
            raise ValueError("window_start_ms cannot exceed window_end_ms")
        if not isinstance(self.guard, ObservableCausalGuardV1):
            raise TypeError("guard must be ObservableCausalGuardV1")
        if self.guard.false_semantics != SKIP_PLAN:
            raise ValueError(
                "opportunity guard must use SKIP_PLAN because false advances "
                "to the next opportunity"
            )

    def to_dict(self) -> JSONMap:
        return {
            "opportunity_id": self.opportunity_id,
            "wave_id": self.wave_id,
            "action_ref": self.action_ref.to_wire(),
            "window_start_ms": self.window_start_ms,
            "window_end_ms": self.window_end_ms,
            "guard": self.guard.to_dict(),
        }


def route_cooldown_opportunity_from_dict_v1(
    value: object,
) -> RouteCooldownOpportunityV1:
    raw = _exact_mapping(
        value,
        {
            "opportunity_id",
            "wave_id",
            "action_ref",
            "window_start_ms",
            "window_end_ms",
            "guard",
        },
        "route cooldown opportunity",
    )
    try:
        action = ActionRef.from_wire(raw["action_ref"])
    except (TypeError, ValueError, SimBridgeProtocolError) as error:
        raise ValueError(f"invalid opportunity action_ref: {error}") from error
    return RouteCooldownOpportunityV1(
        opportunity_id=raw["opportunity_id"],
        wave_id=raw["wave_id"],
        action_ref=action,
        window_start_ms=raw["window_start_ms"],
        window_end_ms=raw["window_end_ms"],
        guard=observable_causal_guard_from_dict_v1(
            raw["guard"], label="route cooldown opportunity guard"
        ),
    )


@dataclass(frozen=True)
class OfflineRouteCooldownResourceV1:
    """Frozen ordered opportunity plan for exactly one finite resource."""

    resource_id: str
    opportunities: tuple[RouteCooldownOpportunityV1, ...]
    selection: str = ORDERED_WAVE_OPPORTUNITIES

    def __post_init__(self) -> None:
        object.__setattr__(self, "resource_id", _text(self.resource_id, "resource_id"))
        if not isinstance(self.opportunities, tuple) or any(
            not isinstance(row, RouteCooldownOpportunityV1)
            for row in self.opportunities
        ):
            raise TypeError(
                "opportunities must be a tuple of RouteCooldownOpportunityV1"
            )
        if self.selection not in {ORDERED_WAVE_OPPORTUNITIES, NO_USE}:
            raise ValueError("selection must be ORDERED_WAVE_OPPORTUNITIES or NO_USE")
        if self.selection == NO_USE and self.opportunities:
            raise ValueError("NO_USE cannot contain opportunities")
        if self.selection == ORDERED_WAVE_OPPORTUNITIES and not self.opportunities:
            raise ValueError("ordered opportunity selection cannot be empty")
        opportunity_ids = [row.opportunity_id for row in self.opportunities]
        if len(opportunity_ids) != len(set(opportunity_ids)):
            raise ValueError("opportunity_id values must be unique")
        last_window_start_by_wave: dict[str, int] = {}
        for opportunity in self.opportunities:
            previous_start = last_window_start_by_wave.get(opportunity.wave_id)
            if (
                previous_start is not None
                and opportunity.window_start_ms < previous_start
            ):
                raise ValueError(
                    "opportunities within one wave must have nondecreasing "
                    "window_start_ms"
                )
            last_window_start_by_wave[opportunity.wave_id] = (
                opportunity.window_start_ms
            )

    @classmethod
    def no_use(cls, resource_id: str) -> "OfflineRouteCooldownResourceV1":
        return cls(resource_id=resource_id, opportunities=(), selection=NO_USE)

    def open_session(self) -> "OfflineRouteCooldownSessionV1":
        return OfflineRouteCooldownSessionV1(self)

    def to_dict(self) -> JSONMap:
        return {
            "schema": RESOURCE_SCHEMA_V1,
            "resource_id": self.resource_id,
            "selection": self.selection,
            "opportunities": [row.to_dict() for row in self.opportunities],
            "observation_contract": CURRENT_OBSERVATION_CONTRACT_V1,
            "commit_contract": NATIVE_RECEIPT_COMMIT_CONTRACT_V1,
        }


def offline_route_cooldown_resource_from_dict_v1(
    value: object,
) -> OfflineRouteCooldownResourceV1:
    raw = _exact_mapping(
        value,
        {
            "schema",
            "resource_id",
            "selection",
            "opportunities",
            "observation_contract",
            "commit_contract",
        },
        "offline route cooldown resource",
    )
    if raw["schema"] != RESOURCE_SCHEMA_V1:
        raise ValueError("offline route cooldown resource schema is unsupported")
    if raw["observation_contract"] != CURRENT_OBSERVATION_CONTRACT_V1:
        raise ValueError("route cooldown observation contract differs from v1")
    if raw["commit_contract"] != NATIVE_RECEIPT_COMMIT_CONTRACT_V1:
        raise ValueError("route cooldown commit contract differs from v1")
    opportunities = raw["opportunities"]
    if not isinstance(opportunities, list):
        raise ValueError("route cooldown opportunities must be an array")
    return OfflineRouteCooldownResourceV1(
        resource_id=raw["resource_id"],
        selection=raw["selection"],
        opportunities=tuple(
            route_cooldown_opportunity_from_dict_v1(row)
            for row in opportunities
        ),
    )


@dataclass(frozen=True)
class _PendingCooldownOpportunityV1:
    opportunity_index: int
    decision: ProgramDecisionV1
    expected_receipt_kind: str


class OfflineRouteCooldownSessionV1:
    """Stateful use-once runtime for one frozen resource plan."""

    def __init__(self, resource: OfflineRouteCooldownResourceV1) -> None:
        if not isinstance(resource, OfflineRouteCooldownResourceV1):
            raise TypeError("resource must be OfflineRouteCooldownResourceV1")
        self.resource = resource
        self._cursor = 0
        self._pending: _PendingCooldownOpportunityV1 | None = None
        self._committed_opportunity_id: str | None = None
        self._audit: list[JSONMap] = []

    @property
    def committed_opportunity_id(self) -> str | None:
        return self._committed_opportunity_id

    @property
    def resource_consumed(self) -> bool:
        return self._committed_opportunity_id is not None

    @property
    def audit_events(self) -> tuple[JSONMap, ...]:
        return tuple(deepcopy(row) for row in self._audit)

    def _record(
        self,
        kind: str,
        opportunity: RouteCooldownOpportunityV1,
        **values: Any,
    ) -> None:
        self._audit.append(
            {
                "kind": kind,
                "resource_id": self.resource.resource_id,
                "opportunity_id": opportunity.opportunity_id,
                "wave_id": opportunity.wave_id,
                **values,
            }
        )

    def _advance_without_use(
        self,
        kind: str,
        opportunity: RouteCooldownOpportunityV1,
        **values: Any,
    ) -> None:
        self._record(kind, opportunity, **values)
        self._cursor += 1

    def _current_wave_position(self, wave_id: str) -> int | None:
        for index in range(self._cursor, len(self.resource.opportunities)):
            if self.resource.opportunities[index].wave_id == wave_id:
                return index
        return None

    @staticmethod
    def _available_row(
        action: ActionRef, available_actions: Sequence[AvailableAction]
    ) -> AvailableAction | None:
        matches: list[AvailableAction] = []
        for row in available_actions:
            if not isinstance(row, AvailableAction):
                raise TypeError("available_actions must contain AvailableAction")
            if row.action == action:
                matches.append(row)
        if len(matches) > 1:
            raise OfflineRouteCooldownOpportunityV1Error(
                "available_actions repeats the opportunity action"
            )
        return matches[0] if matches else None

    @staticmethod
    def _decision(
        opportunity: RouteCooldownOpportunityV1, available: AvailableAction
    ) -> tuple[ProgramDecisionV1, str]:
        if available.triggers_gcd:
            return ProgramDecisionV1(gcd_action=opportunity.action_ref), "TERMINAL_GCD"
        readiness_guard = ObservableCausalGuardV1(
            action_ready=opportunity.action_ref,
            timeout_ms=1,
            check_interval_ms=1,
            false_semantics=SKIP_PLAN,
        )
        return (
            ProgramDecisionV1(
                optional_off_gcd_prefixes=(
                    OptionalOffGcdPrefixV1(
                        action=opportunity.action_ref,
                        guard=readiness_guard,
                    ),
                ),
                wait_ms=1,
            ),
            "OPTIONAL_OFF_GCD_EXECUTED",
        )

    def propose(
        self,
        wave_id: str,
        wave_elapsed_ms: int,
        observation: CausalLiveStateProjectionV1,
        available_actions: Sequence[AvailableAction],
    ) -> ProgramDecisionV1 | None:
        """Return this resource's action proposal, or abstain for this epoch.

        ``wave_id`` and ``wave_elapsed_ms`` are explicit control-plane inputs
        from the route runner.  They are not read from policy state and are not
        inferred from target lifetimes or any future schedule suffix.
        """

        current_wave_id = _text(wave_id, "wave_id")
        elapsed = _integer(wave_elapsed_ms, "wave_elapsed_ms")
        if not isinstance(observation, CausalLiveStateProjectionV1):
            raise TypeError("observation must be CausalLiveStateProjectionV1")
        if isinstance(available_actions, (str, bytes, bytearray)) or not isinstance(
            available_actions, Sequence
        ):
            raise TypeError("available_actions must be a sequence")
        if self._pending is not None:
            raise OfflineRouteCooldownOpportunityV1Error(
                "a new opportunity was requested before execution feedback"
            )
        if self.resource.selection == NO_USE or self.resource_consumed:
            return None

        wave_position = self._current_wave_position(current_wave_id)
        if wave_position is None:
            return None
        while self._cursor < wave_position:
            missed = self.resource.opportunities[self._cursor]
            self._advance_without_use(
                "OPPORTUNITY_WAVE_MISSED",
                missed,
                observed_wave_id=current_wave_id,
            )

        while self._cursor < len(self.resource.opportunities):
            opportunity = self.resource.opportunities[self._cursor]
            if opportunity.wave_id != current_wave_id:
                return None
            if elapsed < opportunity.window_start_ms:
                return None
            if elapsed > opportunity.window_end_ms:
                self._advance_without_use(
                    "OPPORTUNITY_WINDOW_MISSED",
                    opportunity,
                    wave_elapsed_ms=elapsed,
                )
                continue

            available = self._available_row(
                opportunity.action_ref, available_actions
            )
            if (
                available is None
                or available.legal is not True
                or available.ready_in_ms != 0
            ):
                self._advance_without_use(
                    "OPPORTUNITY_ACTION_UNAVAILABLE",
                    opportunity,
                    wave_elapsed_ms=elapsed,
                    available=(
                        None
                        if available is None
                        else {
                            "legal": available.legal,
                            "ready_in_ms": available.ready_in_ms,
                        }
                    ),
                )
                continue

            evaluation = evaluate_observable_guard_v1(
                opportunity.guard,
                observation.state,
                tuple(available_actions),
            )
            if not evaluation.satisfied:
                self._advance_without_use(
                    "OPPORTUNITY_GUARD_FALSE",
                    opportunity,
                    wave_elapsed_ms=elapsed,
                    evaluation=evaluation.to_dict(),
                )
                continue

            decision, expected_receipt_kind = self._decision(
                opportunity, available
            )
            self._pending = _PendingCooldownOpportunityV1(
                opportunity_index=self._cursor,
                decision=decision,
                expected_receipt_kind=expected_receipt_kind,
            )
            self._record(
                "OPPORTUNITY_PROPOSED",
                opportunity,
                wave_elapsed_ms=elapsed,
                expected_receipt_kind=expected_receipt_kind,
            )
            return decision
        return None

    __call__ = propose

    @staticmethod
    def _decision_contains(
        decision: ProgramDecisionV1, action: ActionRef, receipt_kind: str
    ) -> bool:
        if receipt_kind == "TERMINAL_GCD":
            return decision.gcd_action == action
        if receipt_kind == "OPTIONAL_OFF_GCD_EXECUTED":
            return any(
                prefix.action == action
                for prefix in decision.optional_off_gcd_prefixes
            )
        return False

    def record_last_execution_receipt_v1(
        self,
        actual_decision: ProgramDecisionV1,
        execution_receipts: Sequence[Mapping[str, Any]],
    ) -> None:
        """Commit only an exact native accepted-action receipt."""

        if not isinstance(actual_decision, ProgramDecisionV1):
            raise TypeError("actual_decision must be ProgramDecisionV1")
        if isinstance(execution_receipts, (str, bytes, bytearray)) or not isinstance(
            execution_receipts, Sequence
        ):
            raise TypeError("execution_receipts must be a sequence")
        pending = self._pending
        if pending is None:
            raise OfflineRouteCooldownOpportunityV1Error(
                "execution feedback has no pending cooldown opportunity"
            )
        self._pending = None
        opportunity = self.resource.opportunities[pending.opportunity_index]

        decision_contains = self._decision_contains(
            actual_decision,
            opportunity.action_ref,
            pending.expected_receipt_kind,
        )
        matching_receipt: Mapping[str, Any] | None = None
        observed_kinds: list[str] = []
        for receipt in execution_receipts:
            if not isinstance(receipt, Mapping):
                raise OfflineRouteCooldownOpportunityV1Error(
                    "execution receipt must be an object"
                )
            observed_kinds.append(str(receipt.get("kind")))
            if receipt.get("kind") != pending.expected_receipt_kind:
                continue
            if receipt.get("accepted") is False:
                continue
            action_wire = receipt.get("action")
            if not isinstance(action_wire, Mapping):
                continue
            try:
                receipt_action = ActionRef.from_wire(action_wire)
            except SimBridgeProtocolError as error:
                raise OfflineRouteCooldownOpportunityV1Error(
                    f"native execution receipt has invalid action identity: {error}"
                ) from error
            if receipt_action == opportunity.action_ref:
                matching_receipt = receipt
                break

        if decision_contains and matching_receipt is not None:
            self._committed_opportunity_id = opportunity.opportunity_id
            self._cursor = len(self.resource.opportunities)
            self._record(
                "RESOURCE_USE_COMMITTED",
                opportunity,
                receipt_kind=pending.expected_receipt_kind,
                receipt_state_time_ms=matching_receipt.get("state_time_ms"),
            )
            return

        self._cursor = pending.opportunity_index + 1
        self._record(
            "OPPORTUNITY_PROPOSAL_NOT_ACCEPTED",
            opportunity,
            actual_decision_contains_action=decision_contains,
            expected_receipt_kind=pending.expected_receipt_kind,
            observed_receipt_kinds=observed_kinds,
        )

    def record_last_executed_decision_v1(
        self, actual_decision: ProgramDecisionV1
    ) -> None:
        # A decision alone is not proof that the native action was accepted.
        self.record_last_execution_receipt_v1(actual_decision, ())

    def reject_last_execution_v1(self, reason: str) -> None:
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("execution rejection reason must be nonempty")
        pending = self._pending
        if pending is None:
            return
        self._pending = None
        opportunity = self.resource.opportunities[pending.opportunity_index]
        self._cursor = pending.opportunity_index + 1
        self._record(
            "OPPORTUNITY_PROPOSAL_NOT_ACCEPTED",
            opportunity,
            rejection_reason=reason.strip(),
        )

    def to_dict(self) -> JSONMap:
        next_opportunity_id = (
            self.resource.opportunities[self._cursor].opportunity_id
            if self._cursor < len(self.resource.opportunities)
            else None
        )
        pending_opportunity_id = (
            self.resource.opportunities[
                self._pending.opportunity_index
            ].opportunity_id
            if self._pending is not None
            else None
        )
        return {
            "schema": SESSION_SCHEMA_V1,
            "resource_id": self.resource.resource_id,
            "selection": self.resource.selection,
            "next_opportunity_id": next_opportunity_id,
            "pending_opportunity_id": pending_opportunity_id,
            "committed_opportunity_id": self._committed_opportunity_id,
            "resource_consumed": self.resource_consumed,
            "exhausted": (
                self.resource.selection == NO_USE
                or self.resource_consumed
                or self._cursor >= len(self.resource.opportunities)
            ),
        }


__all__ = [
    "CURRENT_OBSERVATION_CONTRACT_V1",
    "NATIVE_RECEIPT_COMMIT_CONTRACT_V1",
    "NO_USE",
    "ORDERED_WAVE_OPPORTUNITIES",
    "OfflineRouteCooldownOpportunityV1Error",
    "OfflineRouteCooldownResourceV1",
    "OfflineRouteCooldownSessionV1",
    "RouteCooldownOpportunityV1",
    "offline_route_cooldown_resource_from_dict_v1",
    "route_cooldown_opportunity_from_dict_v1",
]
