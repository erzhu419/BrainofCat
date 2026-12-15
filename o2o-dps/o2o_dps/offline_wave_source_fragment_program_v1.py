"""Finite GCD/queue replacements over an unchanged full-source controller.

The complete imported source remains the suffix, the control/item owner, and
an exact zero-edit candidate. A finite block owns both combat lanes even when
it deliberately waits, so source fallback cannot spend its reserved rage.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
import json
from typing import Any, Mapping, Sequence

from .causal_action_program_v1 import (
    CausalActionProgramV1, ImportedReactiveProgramBindingV1,
    ImportedReactiveSelectorV1, ProgramDecisionV1,
    ProgramOriginV1, ProgramPrefixOperationKindV1,
)
from .causal_guard_v1 import (
    ObservableCausalGuardV1, evaluate_observable_guard_v1,
    observable_causal_guard_from_dict_v1,
)
from .offline_route_baseline_program_v1 import (
    ImportedBaselineWaveProgramV1, ImportedBaselineWaveProgramSessionV1,
    imported_baseline_wave_program_from_dict_v1,
)
from .offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, FragmentWaveProgramV1, feedback_fragment_from_dict_v1,
)
from .offline_wave_feedback_fragment_runtime_v1 import FragmentWaveProgramSessionV1
from .offline_wave_policy_v1 import OfflineWaveRuntimeBindingV1
from .policy_observation_causal_projection_v1 import CausalLiveStateProjectionV1
from .sim_bridge import ActionRef, AvailableAction
from .upper_kara_imported_incumbent_program_v1 import OBSERVATION_CONTRACT_ID_V1
from .wave_action_schedule_v1 import QueueLaneOp


SOURCE_FRAGMENT_PROGRAM_SCHEMA_V1 = "offline_wave_source_fragment_program/v1"
_QUEUE_KINDS = frozenset((ProgramPrefixOperationKindV1.QUEUE_KEEP,
                         ProgramPrefixOperationKindV1.QUEUE_SET,
                         ProgramPrefixOperationKindV1.QUEUE_CANCEL))
_OUTCOME_KINDS = frozenset(("SEARCHED_PROPOSAL_EXECUTION_CONFIRMED",
                          "SEARCHED_PROPOSAL_ACTION_NOT_EXECUTED",
                          "SEARCHED_PROPOSAL_REPLACED_BEFORE_EXECUTION",
                          "SEARCHED_PROPOSAL_EXECUTION_REJECTED"))


def _text(value: object, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be nonempty text")


@dataclass(frozen=True)
class SourceFragmentBlockEntryV1:
    after_accepted_gcd_count: int = 0
    guard: ObservableCausalGuardV1 | None = None

    def __post_init__(self) -> None:
        if (isinstance(self.after_accepted_gcd_count, bool)
                or not isinstance(self.after_accepted_gcd_count, int)
                or self.after_accepted_gcd_count < 0):
            raise ValueError("after_accepted_gcd_count must be a nonnegative integer")
        if self.guard is not None and not isinstance(self.guard, ObservableCausalGuardV1):
            raise TypeError("guard must be ObservableCausalGuardV1 or None")

    def to_dict(self) -> dict[str, Any]:
        return {"after_accepted_gcd_count": self.after_accepted_gcd_count,
                "guard": self.guard.to_dict() if self.guard is not None else None}

    @classmethod
    def from_dict(cls, value: object) -> SourceFragmentBlockEntryV1:
        if not isinstance(value, Mapping) or set(value) != {"after_accepted_gcd_count", "guard"}:
            raise ValueError("unsupported source-fragment block entry")
        return cls(value["after_accepted_gcd_count"],
                   None if value["guard"] is None else observable_causal_guard_from_dict_v1(value["guard"]))


@dataclass(frozen=True)
class SourceFragmentWaveProgramV1:
    program_id: str
    source_program: ImportedBaselineWaveProgramV1
    fragments: tuple[FeedbackFragmentV1, ...] = ()
    source_refs: tuple[str, ...] = ()
    parent_program_id: str | None = None
    block_entries: tuple[SourceFragmentBlockEntryV1, ...] = ()

    def __post_init__(self) -> None:
        _text(self.program_id, "program_id")
        if not isinstance(self.source_program, ImportedBaselineWaveProgramV1):
            raise TypeError("source_program must be a complete imported baseline program")
        if self.parent_program_id is not None:
            _text(self.parent_program_id, "parent_program_id")
        if not isinstance(self.source_refs, tuple):
            raise TypeError("source_refs must be a tuple")
        for value in self.source_refs:
            _text(value, "source_ref")
        if not isinstance(self.fragments, tuple) or any(
                not isinstance(fragment, FeedbackFragmentV1) for fragment in self.fragments):
            raise TypeError("fragments must be a tuple of feedback fragments")
        if not isinstance(self.block_entries, tuple) or any(
                not isinstance(entry, SourceFragmentBlockEntryV1) for entry in self.block_entries):
            raise TypeError("block_entries must be a tuple of source-fragment block entries")
        if self.block_entries:
            if len(self.block_entries) != len(self.fragments):
                raise ValueError("block_entries must align one per fragment")
            counts = tuple(entry.after_accepted_gcd_count for entry in self.block_entries)
            if counts != tuple(sorted(counts)):
                raise ValueError("block_entries accepted GCD counts must be nondecreasing")
        owned = frozenset(self.source_program.route_owned_action_refs)
        for fragment in self.fragments:
            if fragment.off_gcd_once:
                raise ValueError("source replacement blocks may only own GCD/queue lanes")
            if any(rule.action_ref in owned for rule in (*fragment.gcd_rules, *fragment.queue_rules)
                   if rule.action_ref is not None):
                raise ValueError("source replacement block contains a route-owned action")

    def action_refs(self) -> frozenset[ActionRef]:
        return frozenset(self.source_program.action_refs()) | frozenset(
            rule.action_ref for fragment in self.fragments
            for rule in (*fragment.gcd_rules, *fragment.queue_rules)
            if rule.action_ref is not None)

    def behavior_key(self) -> str:
        if not self.fragments:
            return self.source_program.behavior_key()
        behavior = {"source": json.loads(self.source_program.behavior_key()),
                    "fragments": [fragment.behavior_dict() for fragment in self.fragments]}
        if self.block_entries:
            behavior["block_entries"] = [entry.to_dict() for entry in self.block_entries]
        return json.dumps(behavior,
                          ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)

    def to_dict(self) -> dict[str, Any]:
        value = {"schema": SOURCE_FRAGMENT_PROGRAM_SCHEMA_V1,
                "program_id": self.program_id,
                "source_program": self.source_program.to_dict(),
                "fragments": [fragment.to_dict() for fragment in self.fragments],
                "source_refs": list(self.source_refs),
                "parent_program_id": self.parent_program_id}
        if self.block_entries:
            value["block_entries"] = [entry.to_dict() for entry in self.block_entries]
        return value


def source_fragment_wave_program_from_dict_v1(value: object) -> SourceFragmentWaveProgramV1:
    fields = {"schema", "program_id", "source_program", "fragments", "source_refs", "parent_program_id"}
    if (not isinstance(value, Mapping) or set(value) not in (fields, fields | {"block_entries"})
            or value["schema"] != SOURCE_FRAGMENT_PROGRAM_SCHEMA_V1):
        raise ValueError("unsupported source-fragment wave program")
    return SourceFragmentWaveProgramV1(
        program_id=value["program_id"],
        source_program=imported_baseline_wave_program_from_dict_v1(value["source_program"]),
        fragments=tuple(feedback_fragment_from_dict_v1(row) for row in value["fragments"]),
        source_refs=tuple(value["source_refs"]), parent_program_id=value["parent_program_id"],
        block_entries=tuple(SourceFragmentBlockEntryV1.from_dict(row)
                            for row in value.get("block_entries", ())))


@dataclass(frozen=True)
class _PendingSourceFragmentV1:
    decision: ProgramDecisionV1
    proposal_index: int
    active_block: bool
    fragment_index: int | None
    selected_target: int


class SourceFragmentWaveProgramSessionV1:
    """Keep source prefixes, replace finite combat lanes, then resume source."""

    def __init__(self, program: SourceFragmentWaveProgramV1,
                 runtime_binding: OfflineWaveRuntimeBindingV1) -> None:
        if not isinstance(program, SourceFragmentWaveProgramV1):
            raise TypeError("program must be SourceFragmentWaveProgramV1")
        if not isinstance(runtime_binding, OfflineWaveRuntimeBindingV1):
            raise TypeError("runtime_binding must be OfflineWaveRuntimeBindingV1")
        self.program, self.runtime_binding = program, runtime_binding
        self.source_session = ImportedBaselineWaveProgramSessionV1(
            program.source_program, runtime_binding=runtime_binding)
        self.fragment_session = (FragmentWaveProgramSessionV1(FragmentWaveProgramV1(
            program_id=f"{program.program_id}::finite-blocks", fragments=program.fragments,
            tail=program.fragments[-1], source_refs=program.source_refs), runtime_binding)
            if program.fragments and not program.block_entries else None)
        self._scheduled_fragment_sessions: list[tuple[int, FragmentWaveProgramSessionV1]] = []
        self._scheduled_fragment_index = 0
        self._accepted_gcd_count = 0
        self._source_accepted_gcd_count = 0
        self._proposal_count = 0
        self._pending: _PendingSourceFragmentV1 | None = None
        self._audit: list[dict[str, Any]] = []

    @property
    def audit_events(self) -> tuple[dict[str, Any], ...]:
        if not self.program.fragments:
            return self.source_session.audit_events
        # The route/native join needs exactly one outcome per child proposal.
        # Retain child diagnostics under distinct kinds without duplicate joins.
        children = []
        fragment_children = ([(index, child.audit_events)
                              for index, child in self._scheduled_fragment_sessions]
                             if self.program.block_entries else
                             [(0, self.fragment_session.audit_events)])
        for label, index, events in (("SOURCE_CHILD_", None, self.source_session.audit_events),
                *(("FRAGMENT_CHILD_", index, events) for index, events in fragment_children)):
            for event in events:
                if self.program.block_entries and index is not None and "fragment_index" in event:
                    event["fragment_index"] += index
                if event.get("kind") in _OUTCOME_KINDS:
                    event["kind"] = label + event["kind"]
                children.append(event)
        return (*deepcopy(self._audit), *children)

    @property
    def domain_fallback_calls(self) -> int:
        return self.source_session.domain_fallback_calls + (
            sum(child.domain_fallback_calls for _, child in self._scheduled_fragment_sessions)
            if self.program.block_entries else
            self.fragment_session.domain_fallback_calls if self.fragment_session is not None else 0)

    @property
    def accepted_gcd_count(self) -> int:
        return self._accepted_gcd_count

    @property
    def source_accepted_gcd_count(self) -> int:
        return self._source_accepted_gcd_count

    def _scheduled_block_v1(self, observation: CausalLiveStateProjectionV1,
                            available: tuple[AvailableAction, ...],
                            selected_target: int) -> ProgramDecisionV1 | None:
        while self._scheduled_fragment_index < len(self.program.fragments):
            index = self._scheduled_fragment_index
            if self.fragment_session is None:
                entry = self.program.block_entries[index]
                fragment = self.program.fragments[index]
                if self._accepted_gcd_count < entry.after_accepted_gcd_count:
                    return None
                # An entry condition selects when to intervene, not a WAIT
                # plan. The full source continues until it becomes true.
                for guard in (entry.guard, fragment.entry_guard):
                    if guard is None:
                        continue
                    bound = (replace(guard, target_index=selected_target)
                             if guard.target_index is not None else guard)
                    if not evaluate_observable_guard_v1(bound, observation.state, available).satisfied:
                        return None
                active = replace(fragment, entry_guard=None)
                self.fragment_session = FragmentWaveProgramSessionV1(FragmentWaveProgramV1(
                    program_id=f"{self.program.program_id}::block-{index}", fragments=(active,),
                    tail=active, source_refs=self.program.source_refs), self.runtime_binding)
                self._scheduled_fragment_sessions.append((index, self.fragment_session))
                self._audit.append({"kind": "SOURCE_FRAGMENT_BLOCK_ACTIVATED",
                    "state_time_ms": observation.visibility_cutoff_ms,
                    "fragment_index": index, "fragment_id": fragment.fragment_id,
                    "accepted_gcd_count": self._accepted_gcd_count,
                    "source_accepted_gcd_count": self._source_accepted_gcd_count,
                    "after_accepted_gcd_count": entry.after_accepted_gcd_count,
                    "guard": entry.guard.to_dict() if entry.guard is not None else None,
                    "target_index": selected_target})
            block = self.fragment_session.propose_finite_v1(observation, available)
            if block is not None:
                return block
            self.fragment_session = None
            self._scheduled_fragment_index += 1
        return None

    def __call__(self, observation: CausalLiveStateProjectionV1,
                 available: tuple[AvailableAction, ...]) -> ProgramDecisionV1:
        if not self.program.fragments:
            return self.source_session(observation, available)
        if self._pending is not None:
            raise RuntimeError("source-fragment proposal needs execution feedback before reentry")
        source = self.source_session(observation, available)
        selected = source.target_index if source.target_index is not None else observation.state["target_index"]
        locked_state = deepcopy(observation.state)
        locked_state["target_index"] = selected
        locked = CausalLiveStateProjectionV1(locked_state,
            observation.policy_to_simulator_target_index, observation.visibility_cutoff_ms)
        try:
            block = (self._scheduled_block_v1(locked, available, selected)
                     if self.program.block_entries else
                     self.fragment_session.propose_finite_v1(locked, available))
            if block is not None:
                if block.target_index is not None and block.target_index != selected:
                    raise RuntimeError("finite source replacement attempted a different target")
                queue_kind = {QueueLaneOp.KEEP: ProgramPrefixOperationKindV1.QUEUE_KEEP,
                              QueueLaneOp.SET: ProgramPrefixOperationKindV1.QUEUE_SET,
                              QueueLaneOp.CANCEL: ProgramPrefixOperationKindV1.QUEUE_CANCEL}[block.queue_op]
                merged = replace(source, gcd_action=block.gcd_action, wait_ms=block.wait_ms,
                    queue_op=block.queue_op, queue_action=block.queue_action,
                    prefix_order=tuple(queue_kind if kind in _QUEUE_KINDS else kind
                                       for kind in source.prefix_order))
                if merged.target_index is None and (
                        merged.gcd_action is not None or merged.queue_action is not None):
                    # A source WAIT/KEEP has no target sink, but replacing its
                    # combat lanes needs a native target receipt. Select the
                    # same current enemy; leave every source prefix in order.
                    merged = replace(merged, target_index=selected,
                        prefix_order=(ProgramPrefixOperationKindV1.SET_TARGET,
                                      *merged.prefix_order))
            else:
                merged = source
        except Exception:
            self.source_session.reject_last_execution_v1("SOURCE_FRAGMENT_COMPOSITION_FAILED")
            if self.fragment_session is not None:
                self.fragment_session.reject_last_execution_v1("SOURCE_FRAGMENT_COMPOSITION_FAILED")
            raise
        ordinal = self._proposal_count
        self._proposal_count += 1
        fragment_index = ((self._scheduled_fragment_index if self.program.block_entries else
                           self.fragment_session.fragment_index) if block is not None else None)
        self._pending = _PendingSourceFragmentV1(merged, ordinal, block is not None,
                                                fragment_index, selected)
        self._audit.append({"kind": "SOURCE_FRAGMENT_DECISION_SELECTED",
            "state_time_ms": observation.visibility_cutoff_ms, "proposal_index": ordinal,
            "active_block": block is not None, "fragment_index": fragment_index,
            "source_gcd_action": source.gcd_action.to_wire() if source.gcd_action else None,
            "source_queue_action": source.queue_action.to_wire() if source.queue_action else None,
            "decision": merged.to_dict()})
        return merged

    def record_last_executed_decision_v1(self, actual_decision: ProgramDecisionV1) -> None:
        self.record_last_execution_receipt_v1(actual_decision, ())

    def record_last_execution_receipt_v1(self, actual_decision: ProgramDecisionV1,
                                       execution_receipts: Sequence[Mapping[str, Any]]) -> None:
        if not self.program.fragments:
            self.source_session.record_last_execution_receipt_v1(actual_decision, execution_receipts)
            self._count_accepted_gcds_v1(execution_receipts, active_block=False)
            return
        pending = self._pending
        if pending is None:
            raise RuntimeError("execution feedback has no pending source-fragment proposal")
        indexes = {row["decision_index"] for row in execution_receipts if "decision_index" in row}
        if len(indexes) > 1 or indexes and next(iter(indexes)) != pending.proposal_index:
            raise ValueError("source-fragment receipt decision ordinal differs")
        audit = {"proposal_index": pending.proposal_index,
                 "execution_decision_index": next(iter(indexes)) if indexes else None,
                 "proposal_kind": "SEARCHED_PROGRAM_STEP" if pending.active_block else "IMPORTED_BASELINE",
                 "active_block": pending.active_block, "fragment_index": pending.fragment_index}
        if actual_decision != pending.decision:
            self.source_session.reject_last_execution_v1("SOURCE_FRAGMENT_REPLACED_BEFORE_EXECUTION")
            if pending.active_block:
                self.fragment_session.reject_last_execution_v1("SOURCE_FRAGMENT_REPLACED_BEFORE_EXECUTION")
            self._pending = None
            self._audit.append({"kind": "SEARCHED_PROPOSAL_REPLACED_BEFORE_EXECUTION", **audit})
            return
        forwarded = tuple({key: deepcopy(value) for key, value in row.items()
                           if key != "decision_index"} for row in execution_receipts)
        if pending.active_block:
            self.source_session.record_last_replaced_execution_receipt_v1(actual_decision, forwarded)
            self.fragment_session.record_last_lane_replacement_receipt_v1(actual_decision, forwarded)
        else:
            self.source_session.record_last_execution_receipt_v1(actual_decision, forwarded)
        self._count_accepted_gcds_v1(execution_receipts, active_block=pending.active_block)
        if self.program.block_entries:
            audit.update(accepted_gcd_count=self._accepted_gcd_count,
                         source_accepted_gcd_count=self._source_accepted_gcd_count)
        self._pending = None
        accepted, terminal = [], False
        for row in execution_receipts:
            kind = row.get("kind")
            if kind in {"TERMINAL_GCD", "QUEUE_SET", "OPTIONAL_OFF_GCD_EXECUTED"}:
                owner = ("SOURCE_PREFIX" if kind == "OPTIONAL_OFF_GCD_EXECUTED" else
                         ("FRAGMENT_" if pending.active_block else "SOURCE_") +
                         ("GCD" if kind == "TERMINAL_GCD" else "QUEUE"))
                accepted.append({"kind": kind, "action": ActionRef.from_wire(row["action"]).to_wire(),
                    "state_time_ms": row.get("state_time_ms"),
                    "target_index": pending.selected_target, "owner_kind": owner,
                    "action_owner": owner})
            if kind == "TERMINAL_GCD" or kind in {"TERMINAL_WAIT", "TERMINAL_WAIT_EXTERNAL_PRESS_ABSTAIN"}:
                terminal = True
        self._audit.append({"kind": "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED" if terminal
                           else "SEARCHED_PROPOSAL_ACTION_NOT_EXECUTED",
                           **audit, "accepted_actions": accepted})

    def _count_accepted_gcds_v1(self, execution_receipts: Sequence[Mapping[str, Any]], *,
                              active_block: bool) -> None:
        count = sum(row.get("kind") == "TERMINAL_GCD" for row in execution_receipts)
        self._accepted_gcd_count += count
        if not active_block:
            self._source_accepted_gcd_count += count

    def reject_last_execution_v1(self, reason: str) -> None:
        if not self.program.fragments:
            self.source_session.reject_last_execution_v1(reason)
            return
        pending = self._pending
        if pending is None:
            return
        self.source_session.reject_last_execution_v1(reason)
        if pending.active_block:
            self.fragment_session.reject_last_execution_v1(reason)
        self._pending = None
        self._audit.append({"kind": "SEARCHED_PROPOSAL_EXECUTION_REJECTED",
            "proposal_index": pending.proposal_index,
            "proposal_kind": "SEARCHED_PROGRAM_STEP" if pending.active_block else "IMPORTED_BASELINE",
            "active_block": pending.active_block, "fragment_index": pending.fragment_index,
            "reason": reason})


def build_source_fragment_wave_program_runtime_v1(program: SourceFragmentWaveProgramV1,
        runtime_binding: OfflineWaveRuntimeBindingV1
        ) -> tuple[CausalActionProgramV1, ImportedReactiveProgramBindingV1]:
    binding_id = f"source-fragment-wave::{program.program_id}::{runtime_binding.runtime_wave_id}"
    binding = ImportedReactiveProgramBindingV1(binding_id=binding_id,
        source_policy_id=program.program_id, observation_contract_id=OBSERVATION_CONTRACT_ID_V1,
        resolver_factory=lambda: SourceFragmentWaveProgramSessionV1(program, runtime_binding))
    causal = CausalActionProgramV1(program_id=f"source-fragment-runtime::{program.program_id}",
        selector=ImportedReactiveSelectorV1(binding_id=binding_id,
            source_policy_id=program.program_id, observation_contract_id=OBSERVATION_CONTRACT_ID_V1),
        origin=ProgramOriginV1.SEARCHED_REACTIVE,
        source_refs=tuple(dict.fromkeys((SOURCE_FRAGMENT_PROGRAM_SCHEMA_V1,
            program.program_id, program.source_program.program_id, *program.source_refs))))
    return causal, binding


__all__ = ("SOURCE_FRAGMENT_PROGRAM_SCHEMA_V1", "SourceFragmentBlockEntryV1", "SourceFragmentWaveProgramV1",
           "SourceFragmentWaveProgramSessionV1", "source_fragment_wave_program_from_dict_v1",
           "build_source_fragment_wave_program_runtime_v1")
