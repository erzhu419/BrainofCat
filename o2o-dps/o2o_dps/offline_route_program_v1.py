"""Continuous causal runtime for independently searched wave programs.

Each route cell owns a complete searched wave program.  A route session opens
one fresh child session per cell, but keeps those children and the optional
route-level cooldown sessions inside one resolver lifetime.  The native
responsive replay can therefore load the simulator once per seed while rage,
swing clocks, queues, auras, procs, and cooldowns remain native state.

The dispatcher advances only from currently visible target semantics.  It
does not use source end times or future-wave fields to decide when a cell is
complete.  Long-cooldown actions assigned to the route planner must first be
removed from every cell program, which gives each resource exactly one owner.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
from typing import Any, Mapping, Protocol, Sequence

from .causal_action_program_v1 import (
    CausalActionProgramV1,
    ImportedReactiveProgramBindingV1,
    ImportedReactiveSelectorV1,
    ProgramDecisionV1,
    ProgramOriginV1,
)
from .offline_wave_policy_v1 import (
    OfflineWaveRuntimeBindingV1,
    _ACTION_REF_BY_KEY,
)
from .offline_route_cooldown_opportunity_v1 import (
    OfflineRouteCooldownResourceV1,
    OfflineRouteCooldownSessionV1,
)
from .offline_wave_searched_program_v1 import (
    SearchedWaveProgramV1,
    SearchedWaveStepKindV1,
    searched_wave_behavior_key_v1,
    searched_wave_program_from_dict_v1,
)
from .offline_wave_feedback_fragments_v1 import (
    FragmentWaveProgramV1,
    fragment_wave_program_from_dict_v1,
)
from .offline_wave_feedback_fragment_runtime_v1 import FragmentWaveProgramSessionV1
from .offline_route_baseline_program_v1 import (
    IMPORTED_BASELINE_WAVE_PROGRAM_SCHEMA_V1,
    ImportedBaselineWaveProgramV1, ImportedBaselineWaveProgramSessionV1,
    imported_baseline_wave_program_from_dict_v1,
)
from .offline_wave_source_fragment_program_v1 import (
    SOURCE_FRAGMENT_PROGRAM_SCHEMA_V1, SourceFragmentWaveProgramV1,
    SourceFragmentWaveProgramSessionV1, source_fragment_wave_program_from_dict_v1,
)
from .offline_wave_searched_runtime_v1 import SearchedWaveProgramSessionV1
from .policy_observation_causal_projection_v1 import CausalLiveStateProjectionV1
from .sim_bridge import ActionRef, AvailableAction
from .upper_kara_imported_incumbent_program_v1 import OBSERVATION_CONTRACT_ID_V1


JSONMap = dict[str, Any]
ROUTE_PROGRAM_SCHEMA = "offline_route_program/v1"
WaveProgramV1 = (SearchedWaveProgramV1 | FragmentWaveProgramV1 |
                 ImportedBaselineWaveProgramV1 | SourceFragmentWaveProgramV1)


def route_wave_program_from_dict_v1(value: object) -> WaveProgramV1:
    if isinstance(value, Mapping) and value.get("schema") == SOURCE_FRAGMENT_PROGRAM_SCHEMA_V1:
        return source_fragment_wave_program_from_dict_v1(value)
    if isinstance(value, Mapping) and value.get("schema") == IMPORTED_BASELINE_WAVE_PROGRAM_SCHEMA_V1:
        return imported_baseline_wave_program_from_dict_v1(value)
    if isinstance(value, Mapping) and value.get("schema") == "offline_wave_fragment_program/v1":
        return fragment_wave_program_from_dict_v1(value)
    return searched_wave_program_from_dict_v1(value)


def route_wave_behavior_key_v1(program: WaveProgramV1) -> str:
    if isinstance(program, (FragmentWaveProgramV1, ImportedBaselineWaveProgramV1,
                            SourceFragmentWaveProgramV1)):
        return program.behavior_key()
    return searched_wave_behavior_key_v1(program)


class OfflineRouteProgramV1Error(RuntimeError):
    """The frozen route or its visible runtime state is inconsistent."""


class RouteCooldownSessionV1(Protocol):
    """Minimal interface for a stateful, route-owned cooldown resource."""

    def propose(
        self,
        wave_id: str,
        wave_elapsed_ms: int,
        observation: CausalLiveStateProjectionV1,
        available_actions: tuple[AvailableAction, ...],
    ) -> ProgramDecisionV1 | None: ...

    def record_last_execution_receipt_v1(
        self,
        actual_decision: ProgramDecisionV1,
        execution_receipts: Sequence[Mapping[str, Any]],
    ) -> None: ...

    def reject_last_execution_v1(self, reason: str) -> None: ...


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be nonempty text")
    return value.strip()


def _program_action_refs(program: WaveProgramV1) -> frozenset[ActionRef]:
    if isinstance(program, (FragmentWaveProgramV1, ImportedBaselineWaveProgramV1,
                            SourceFragmentWaveProgramV1)):
        return frozenset(program.action_refs())
    refs = {
        step.action_ref
        for step in program.steps
        if step.kind is SearchedWaveStepKindV1.ACTION
    }
    for key in (
        *program.tail_gcd_priority,
        *program.tail_queue_priority,
        *program.tail_off_gcd_once,
    ):
        action = _ACTION_REF_BY_KEY.get(key)
        if action is None:
            raise OfflineRouteProgramV1Error(
                f"searched tail contains unknown action key {key!r}"
            )
        refs.add(action)
    return frozenset(refs)


def strip_route_owned_actions_v1(
    program: SearchedWaveProgramV1,
    route_owned_action_refs: Sequence[ActionRef],
    *,
    new_program_id: str,
) -> SearchedWaveProgramV1:
    """Compile a cell program with route-owned resource actions removed.

    The original search edit provenance is retained.  Resource stripping is a
    route compilation operation, not another bounded search edit, so it does
    not consume the searched program's edit budget.
    """

    if not isinstance(program, SearchedWaveProgramV1):
        raise TypeError("program must be SearchedWaveProgramV1")
    owned = tuple(route_owned_action_refs)
    if any(not isinstance(action, ActionRef) for action in owned):
        raise TypeError("route_owned_action_refs must contain ActionRef values")
    if len(set(owned)) != len(owned):
        raise ValueError("route_owned_action_refs must be unique")
    owned_set = frozenset(owned)

    def keep_tail(key: str) -> bool:
        action = _ACTION_REF_BY_KEY.get(key)
        if action is None:
            raise OfflineRouteProgramV1Error(
                f"searched tail contains unknown action key {key!r}"
            )
        return action not in owned_set

    compiled = replace(
        program,
        program_id=_text(new_program_id, "new_program_id"),
        parent_program_id=program.program_id,
        source_refs=tuple(
            dict.fromkeys(
                (*program.source_refs, ROUTE_PROGRAM_SCHEMA, "ROUTE_RESOURCE_OWNER_STRIP")
            )
        ),
        steps=tuple(
            step
            for step in program.steps
            if step.kind is not SearchedWaveStepKindV1.ACTION
            or step.action_ref not in owned_set
        ),
        tail_gcd_priority=tuple(
            key for key in program.tail_gcd_priority if keep_tail(key)
        ),
        tail_queue_priority=tuple(
            key for key in program.tail_queue_priority if keep_tail(key)
        ),
        tail_off_gcd_once=tuple(
            key for key in program.tail_off_gcd_once if keep_tail(key)
        ),
    )
    overlap = _program_action_refs(compiled) & owned_set
    if overlap:
        raise OfflineRouteProgramV1Error(
            "route-owned action remains in compiled cell program"
        )
    return compiled


@dataclass(frozen=True)
class FrozenResponsiveRouteCellV1:
    wave_id: str
    searched_program: WaveProgramV1
    runtime_binding: OfflineWaveRuntimeBindingV1

    def __post_init__(self) -> None:
        object.__setattr__(self, "wave_id", _text(self.wave_id, "wave_id"))
        if not isinstance(self.searched_program, (
            SearchedWaveProgramV1, FragmentWaveProgramV1, ImportedBaselineWaveProgramV1,
            SourceFragmentWaveProgramV1,
        )):
            raise TypeError("route cell requires a searched, fragment, imported baseline or source-fragment program")
        if not isinstance(self.runtime_binding, OfflineWaveRuntimeBindingV1):
            raise TypeError("runtime_binding must be OfflineWaveRuntimeBindingV1")
        if self.runtime_binding.runtime_wave_id != self.wave_id:
            raise ValueError("runtime binding names a different wave")

    def to_dict(self) -> JSONMap:
        return {
            "wave_id": self.wave_id,
            "searched_program": self.searched_program.to_dict(),
            "runtime_binding": self.runtime_binding.to_dict(),
        }


@dataclass(frozen=True)
class FrozenResponsiveRouteProgramV1:
    route_program_id: str
    source_refs: tuple[str, ...]
    cells: tuple[FrozenResponsiveRouteCellV1, ...]
    route_owned_action_refs: tuple[ActionRef, ...] = ()
    cooldown_resources: tuple[OfflineRouteCooldownResourceV1, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "route_program_id",
            _text(self.route_program_id, "route_program_id"),
        )
        if not isinstance(self.source_refs, tuple):
            raise TypeError("source_refs must be a tuple")
        refs = tuple(_text(value, "source_ref") for value in self.source_refs)
        if len(set(refs)) != len(refs):
            raise ValueError("source_refs must be unique")
        object.__setattr__(self, "source_refs", refs)
        if (
            not isinstance(self.cells, tuple)
            or len(self.cells) < 2
            or any(not isinstance(cell, FrozenResponsiveRouteCellV1) for cell in self.cells)
        ):
            raise TypeError("cells must contain at least two responsive route cells")
        wave_ids = [cell.wave_id for cell in self.cells]
        if len(set(wave_ids)) != len(wave_ids):
            raise ValueError("route wave IDs must be unique")
        target_indexes = [
            target
            for cell in self.cells
            for target in cell.runtime_binding.target_indexes
        ]
        if len(set(target_indexes)) != len(target_indexes):
            raise ValueError("responsive route cells must own disjoint target indexes")
        if set(target_indexes) != set(range(len(target_indexes))):
            raise ValueError(
                "responsive route target indexes must cover the compact policy "
                "registry 0..N-1"
            )
        if not isinstance(self.route_owned_action_refs, tuple) or any(
            not isinstance(action, ActionRef)
            for action in self.route_owned_action_refs
        ):
            raise TypeError("route_owned_action_refs must contain ActionRef values")
        if len(set(self.route_owned_action_refs)) != len(
            self.route_owned_action_refs
        ):
            raise ValueError("route_owned_action_refs must be unique")
        if not isinstance(self.cooldown_resources, tuple) or any(
            not isinstance(resource, OfflineRouteCooldownResourceV1)
            for resource in self.cooldown_resources
        ):
            raise TypeError(
                "cooldown_resources must contain OfflineRouteCooldownResourceV1"
            )
        resource_ids = [resource.resource_id for resource in self.cooldown_resources]
        if len(set(resource_ids)) != len(resource_ids):
            raise ValueError("route cooldown resource IDs must be unique")
        cell_index = {cell.wave_id: index for index, cell in enumerate(self.cells)}
        owned = frozenset(self.route_owned_action_refs)
        action_owner: dict[ActionRef, str] = {}
        for resource in self.cooldown_resources:
            prior: tuple[int, int] | None = None
            for opportunity in resource.opportunities:
                if opportunity.wave_id not in cell_index:
                    raise ValueError(
                        f"cooldown opportunity names unknown wave {opportunity.wave_id!r}"
                    )
                position = (cell_index[opportunity.wave_id], opportunity.window_start_ms)
                if prior is not None and position < prior:
                    raise ValueError(
                        "cooldown opportunities must follow route and window order"
                    )
                prior = position
                if opportunity.action_ref not in owned:
                    raise OfflineRouteProgramV1Error(
                        "cooldown opportunity action lacks route ownership"
                    )
                prior_owner = action_owner.setdefault(
                    opportunity.action_ref, resource.resource_id
                )
                if prior_owner != resource.resource_id:
                    raise OfflineRouteProgramV1Error(
                        "one action cannot belong to multiple route cooldown resources"
                    )
        for cell in self.cells:
            overlap = _program_action_refs(cell.searched_program) & owned
            if overlap:
                raise OfflineRouteProgramV1Error(
                    f"cell {cell.wave_id!r} still contains a route-owned action"
                )

    def to_dict(self) -> JSONMap:
        return {
            "schema": ROUTE_PROGRAM_SCHEMA,
            "route_program_id": self.route_program_id,
            "source_refs": list(self.source_refs),
            "cells": [cell.to_dict() for cell in self.cells],
            "route_owned_action_refs": [
                action.to_wire() for action in self.route_owned_action_refs
            ],
            "cooldown_resources": [
                resource.to_dict() for resource in self.cooldown_resources
            ],
            "contract": {
                "one_native_session_per_seed": True,
                "one_independent_program_per_wave": True,
                "cat_fallback_allowed": False,
                "future_wave_fields_visible": False,
                "wave_completion_from_visible_target_death_only": True,
                "route_resource_has_single_owner": True,
                "seed_indexed_program_shape_allowed": False,
            },
        }


@dataclass(frozen=True)
class _PendingRouteDecisionV1:
    decision: ProgramDecisionV1
    proposal_index: int
    cell_index: int
    owner_kind: str
    owner: Any | None


class ResponsiveRouteProgramSessionV1:
    """One fresh-seed dispatcher across complete independent wave programs."""

    def __init__(
        self,
        route_program: FrozenResponsiveRouteProgramV1,
        *,
        cooldown_sessions: Sequence[RouteCooldownSessionV1] = (),
    ) -> None:
        if not isinstance(route_program, FrozenResponsiveRouteProgramV1):
            raise TypeError("route_program must be FrozenResponsiveRouteProgramV1")
        sessions = tuple(cooldown_sessions)
        if len(sessions) != len(route_program.cooldown_resources):
            raise ValueError(
                "cooldown session count must match frozen route resources"
            )
        for expected_resource, session in zip(
            route_program.cooldown_resources, sessions, strict=True
        ):
            if not all(
                callable(getattr(session, name, None))
                for name in (
                    "propose",
                    "record_last_execution_receipt_v1",
                    "reject_last_execution_v1",
                )
            ):
                raise TypeError("cooldown session does not implement route protocol")
            if getattr(session, "resource", None) != expected_resource:
                raise ValueError(
                    "cooldown session resource/order must match frozen route resources"
                )
        self.route_program = route_program
        self._wave_sessions = tuple(
            SourceFragmentWaveProgramSessionV1(cell.searched_program, cell.runtime_binding)
            if isinstance(cell.searched_program, SourceFragmentWaveProgramV1)
            else ImportedBaselineWaveProgramSessionV1(cell.searched_program, runtime_binding=cell.runtime_binding)
            if isinstance(cell.searched_program, ImportedBaselineWaveProgramV1)
            else (FragmentWaveProgramSessionV1 if isinstance(cell.searched_program, FragmentWaveProgramV1)
                  else SearchedWaveProgramSessionV1)(cell.searched_program, cell.runtime_binding)
            for cell in route_program.cells
        )
        self._cooldown_sessions = sessions
        self._active_cell_index = 0
        self._wave_started_at_ms: dict[int, int] = {}
        self._completed_cell_indexes: set[int] = set()
        self._pending: _PendingRouteDecisionV1 | None = None
        self._proposal_count = 0
        self._audit: list[JSONMap] = []

    @property
    def active_wave_id(self) -> str | None:
        if self._active_cell_index >= len(self.route_program.cells):
            return None
        return self.route_program.cells[self._active_cell_index].wave_id

    @property
    def completed_wave_ids(self) -> tuple[str, ...]:
        return tuple(
            cell.wave_id
            for index, cell in enumerate(self.route_program.cells)
            if index in self._completed_cell_indexes
        )

    @property
    def domain_fallback_calls(self) -> int:
        return sum(session.domain_fallback_calls for session in self._wave_sessions)

    @property
    def audit_events(self) -> tuple[JSONMap, ...]:
        return tuple(deepcopy(row) for row in self._audit)

    @property
    def wave_sessions(self) -> tuple[
        SearchedWaveProgramSessionV1 | FragmentWaveProgramSessionV1 |
        ImportedBaselineWaveProgramSessionV1 | SourceFragmentWaveProgramSessionV1, ...
    ]:
        return self._wave_sessions

    def _record(
        self,
        kind: str,
        observation: CausalLiveStateProjectionV1 | None = None,
        **values: Any,
    ) -> None:
        self._audit.append(
            {
                "kind": kind,
                "state_time_ms": (
                    observation.visibility_cutoff_ms
                    if observation is not None
                    else None
                ),
                **values,
            }
        )

    @staticmethod
    def _visible_by_index(
        observation: CausalLiveStateProjectionV1,
    ) -> dict[int, Mapping[str, Any]]:
        semantics = observation.state.get("dynamic_target_semantics")
        rows = semantics.get("targets") if isinstance(semantics, Mapping) else None
        if not isinstance(rows, list):
            raise OfflineRouteProgramV1Error(
                "causal observation lacks visible target semantics"
            )
        policy_to_simulator = observation.policy_to_simulator_target_index
        if (
            len(policy_to_simulator) != len(rows)
            or any(
                isinstance(index, bool) or not isinstance(index, int) or index < 0
                for index in policy_to_simulator
            )
            or len(set(policy_to_simulator)) != len(policy_to_simulator)
        ):
            raise OfflineRouteProgramV1Error(
                "policy-to-simulator target map differs from visible targets"
            )
        result: dict[int, Mapping[str, Any]] = {}
        for raw in rows:
            if not isinstance(raw, Mapping):
                raise OfflineRouteProgramV1Error("visible target must be an object")
            policy_index = raw.get("target_index")
            if (
                isinstance(policy_index, bool)
                or not isinstance(policy_index, int)
                or policy_index < 0
                or policy_index >= len(policy_to_simulator)
            ):
                raise OfflineRouteProgramV1Error(
                    "visible target lacks an in-range policy target_index"
                )
            simulator_index = policy_to_simulator[policy_index]
            if simulator_index in result:
                raise OfflineRouteProgramV1Error(
                    "visible target semantics repeat simulator target_index"
                )
            result[simulator_index] = raw
        if set(result) != set(policy_to_simulator):
            raise OfflineRouteProgramV1Error(
                "visible target rows do not cover the policy-to-simulator map"
            )
        return result

    @staticmethod
    def _cell_state(
        cell: FrozenResponsiveRouteCellV1,
        visible: Mapping[int, Mapping[str, Any]],
    ) -> str:
        rows = [
            visible[index]
            for index in cell.runtime_binding.target_indexes
            if index in visible
        ]
        if len(rows) == len(cell.runtime_binding.target_indexes) and all(
            row.get("dead") is True for row in rows
        ):
            return "COMPLETE"
        if any(
            row.get("attackable") is True and row.get("dead") is not True
            for row in rows
        ):
            return "ACTIVE"
        return "PENDING"

    def _set_pending(
        self,
        decision: ProgramDecisionV1,
        *,
        cell_index: int,
        owner_kind: str,
        owner: Any | None,
        observation: CausalLiveStateProjectionV1,
    ) -> ProgramDecisionV1:
        proposal_index = self._proposal_count
        self._proposal_count += 1
        self._pending = _PendingRouteDecisionV1(
            decision=decision,
            proposal_index=proposal_index,
            cell_index=cell_index,
            owner_kind=owner_kind,
            owner=owner,
        )
        self._record(
            "ROUTE_DECISION_SELECTED",
            observation,
            proposal_index=proposal_index,
            wave_id=(
                self.route_program.cells[cell_index].wave_id
                if cell_index < len(self.route_program.cells)
                else None
            ),
            owner_kind=owner_kind,
        )
        return decision

    def _route_wait(
        self,
        observation: CausalLiveStateProjectionV1,
        *,
        cell_index: int,
        reason: str,
    ) -> ProgramDecisionV1:
        decision = ProgramDecisionV1(wait_ms=100)
        self._record(
            "ROUTE_WAIT",
            observation,
            wave_id=(
                self.route_program.cells[cell_index].wave_id
                if cell_index < len(self.route_program.cells)
                else None
            ),
            reason=reason,
        )
        return self._set_pending(
            decision,
            cell_index=cell_index,
            owner_kind="ROUTE_WAIT",
            owner=None,
            observation=observation,
        )

    def _propose_route_cooldown(
        self,
        *,
        cell_index: int,
        wave_elapsed_ms: int,
        observation: CausalLiveStateProjectionV1,
        available: tuple[AvailableAction, ...],
    ) -> ProgramDecisionV1 | None:
        cell = self.route_program.cells[cell_index]
        for cooldown_session in self._cooldown_sessions:
            decision = cooldown_session.propose(
                cell.wave_id,
                wave_elapsed_ms,
                observation,
                available,
            )
            if decision is None:
                continue
            if not isinstance(decision, ProgramDecisionV1):
                raise TypeError(
                    "route cooldown session must return ProgramDecisionV1 or None"
                )
            return self._set_pending(
                decision,
                cell_index=cell_index,
                owner_kind="ROUTE_COOLDOWN",
                owner=cooldown_session,
                observation=observation,
            )
        return None

    def __call__(
        self,
        observation: CausalLiveStateProjectionV1,
        available: tuple[AvailableAction, ...],
    ) -> ProgramDecisionV1:
        if not isinstance(observation, CausalLiveStateProjectionV1):
            raise TypeError("route program requires CausalLiveStateProjectionV1")
        if not isinstance(available, tuple) or any(
            not isinstance(row, AvailableAction) for row in available
        ):
            raise TypeError("available must contain AvailableAction values")
        if observation.state.get("time_ms") != observation.visibility_cutoff_ms:
            raise OfflineRouteProgramV1Error(
                "causal observation time differs from visibility cutoff"
            )
        if self._pending is not None:
            self.reject_last_execution_v1(
                "NEXT_ROUTE_DECISION_WITHOUT_EXECUTION_CONFIRMATION"
            )
        visible = self._visible_by_index(observation)

        while self._active_cell_index < len(self.route_program.cells):
            cell_index = self._active_cell_index
            cell = self.route_program.cells[cell_index]
            state = self._cell_state(cell, visible)
            if state == "COMPLETE":
                self._completed_cell_indexes.add(cell_index)
                self._active_cell_index += 1
                self._record(
                    "ROUTE_WAVE_COMPLETED",
                    observation,
                    wave_id=cell.wave_id,
                    next_wave_id=self.active_wave_id,
                )
                continue
            if state == "PENDING":
                precombat = observation.state.get("precombat")
                if (
                    cell_index == 0
                    and isinstance(precombat, Mapping)
                    and precombat.get("active") is True
                ):
                    relative = precombat.get("relative_time_ms")
                    if relative is not None:
                        if (
                            isinstance(relative, bool)
                            or not isinstance(relative, int)
                            or relative > 0
                        ):
                            raise OfflineRouteProgramV1Error(
                                "active precombat relative_time_ms must be an "
                                "integer at or before pull"
                            )
                        decision = self._propose_route_cooldown(
                            cell_index=cell_index,
                            wave_elapsed_ms=relative,
                            observation=observation,
                            available=available,
                        )
                        if decision is not None:
                            return decision
                return self._route_wait(
                    observation,
                    cell_index=cell_index,
                    reason=(
                        "FIRST_WAVE_PRECOMBAT"
                        if cell_index == 0
                        and isinstance(precombat, Mapping)
                        and precombat.get("active") is True
                        else "CURRENT_WAVE_NOT_YET_ATTACKABLE"
                    ),
                )

            started = self._wave_started_at_ms.setdefault(
                cell_index, observation.visibility_cutoff_ms
            )
            elapsed = observation.visibility_cutoff_ms - started
            cooldown_decision = self._propose_route_cooldown(
                cell_index=cell_index,
                wave_elapsed_ms=elapsed,
                observation=observation,
                available=available,
            )
            if cooldown_decision is not None:
                return cooldown_decision

            wave_session = self._wave_sessions[cell_index]
            decision = wave_session(observation, available)
            return self._set_pending(
                decision,
                cell_index=cell_index,
                owner_kind="WAVE_PROGRAM",
                owner=wave_session,
                observation=observation,
            )

        return self._route_wait(
            observation,
            cell_index=len(self.route_program.cells),
            reason="ROUTE_CELLS_COMPLETE",
        )

    def record_last_executed_decision_v1(
        self, actual_decision: ProgramDecisionV1
    ) -> None:
        self.record_last_execution_receipt_v1(actual_decision, ())

    def record_last_execution_receipt_v1(
        self,
        actual_decision: ProgramDecisionV1,
        execution_receipts: Sequence[Mapping[str, Any]],
    ) -> None:
        if not isinstance(actual_decision, ProgramDecisionV1):
            raise TypeError("actual_decision must be ProgramDecisionV1")
        if not isinstance(execution_receipts, Sequence) or isinstance(
            execution_receipts, (str, bytes, bytearray)
        ):
            raise TypeError("execution_receipts must be a sequence")
        pending = self._pending
        if pending is None:
            raise OfflineRouteProgramV1Error(
                "execution feedback has no pending route proposal"
            )
        self._pending = None
        decision_indexes = {
            row.get("decision_index")
            for row in execution_receipts
            if isinstance(row, Mapping)
            and isinstance(row.get("decision_index"), int)
            and not isinstance(row.get("decision_index"), bool)
        }
        if len(decision_indexes) > 1:
            raise OfflineRouteProgramV1Error(
                "one route proposal received receipts from multiple decisions"
            )
        bridge_index = next(iter(decision_indexes)) if decision_indexes else None
        if bridge_index is not None and bridge_index != pending.proposal_index:
            raise OfflineRouteProgramV1Error(
                "route proposal ordinal differs from bridge decision_index"
            )

        # A child wave starts its proposal ordinal at zero, whereas the bridge
        # decision ordinal spans route gaps and all prior waves.  The route
        # audit owns that global join; child receipts deliberately omit it.
        forwarded = tuple(
            {key: deepcopy(value) for key, value in row.items() if key != "decision_index"}
            for row in execution_receipts
            if isinstance(row, Mapping)
        )
        if pending.owner_kind in {"WAVE_PROGRAM", "ROUTE_COOLDOWN"}:
            pending.owner.record_last_execution_receipt_v1(
                actual_decision, forwarded
            )
        self._record(
            "ROUTE_DECISION_EXECUTION_RECORDED",
            proposal_index=pending.proposal_index,
            bridge_decision_index=bridge_index,
            wave_id=(
                self.route_program.cells[pending.cell_index].wave_id
                if pending.cell_index < len(self.route_program.cells)
                else None
            ),
            owner_kind=pending.owner_kind,
            proposed_decision_executed=actual_decision == pending.decision,
            receipt_kinds=[
                str(row.get("kind"))
                for row in execution_receipts
                if isinstance(row, Mapping)
            ],
        )

    def reject_last_execution_v1(self, reason: str) -> None:
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("execution rejection reason must be nonempty")
        pending = self._pending
        if pending is None:
            return
        self._pending = None
        if pending.owner_kind in {"WAVE_PROGRAM", "ROUTE_COOLDOWN"}:
            pending.owner.reject_last_execution_v1(reason)
        self._record(
            "ROUTE_DECISION_EXECUTION_REJECTED",
            proposal_index=pending.proposal_index,
            wave_id=(
                self.route_program.cells[pending.cell_index].wave_id
                if pending.cell_index < len(self.route_program.cells)
                else None
            ),
            owner_kind=pending.owner_kind,
            reason=reason.strip(),
        )


def build_responsive_route_program_runtime_v1(
    route_program: FrozenResponsiveRouteProgramV1,
) -> tuple[CausalActionProgramV1, ImportedReactiveProgramBindingV1]:
    """Bind a frozen multi-wave route as one fresh-seed reactive resolver."""

    if not isinstance(route_program, FrozenResponsiveRouteProgramV1):
        raise TypeError("route_program must be FrozenResponsiveRouteProgramV1")
    binding_id = f"responsive-route::{route_program.route_program_id}"

    def open_session() -> ResponsiveRouteProgramSessionV1:
        return ResponsiveRouteProgramSessionV1(
            route_program,
            cooldown_sessions=tuple(
                OfflineRouteCooldownSessionV1(resource)
                for resource in route_program.cooldown_resources
            ),
        )

    binding = ImportedReactiveProgramBindingV1(
        binding_id=binding_id,
        source_policy_id=route_program.route_program_id,
        observation_contract_id=OBSERVATION_CONTRACT_ID_V1,
        resolver_factory=open_session,
    )
    program = CausalActionProgramV1(
        program_id=f"responsive-route-runtime::{route_program.route_program_id}",
        selector=ImportedReactiveSelectorV1(
            binding_id=binding_id,
            source_policy_id=route_program.route_program_id,
            observation_contract_id=OBSERVATION_CONTRACT_ID_V1,
        ),
        origin=ProgramOriginV1.SEARCHED_REACTIVE,
        source_refs=tuple(
            dict.fromkeys(
                (
                    ROUTE_PROGRAM_SCHEMA,
                    route_program.route_program_id,
                    *route_program.source_refs,
                    *(cell.searched_program.program_id for cell in route_program.cells),
                )
            )
        ),
    )
    return program, binding


__all__ = (
    "FrozenResponsiveRouteCellV1",
    "FrozenResponsiveRouteProgramV1",
    "OfflineRouteProgramV1Error",
    "ROUTE_PROGRAM_SCHEMA",
    "ResponsiveRouteProgramSessionV1",
    "RouteCooldownSessionV1",
    "build_responsive_route_program_runtime_v1",
    "strip_route_owned_actions_v1",
)
