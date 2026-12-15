"""Accepted-action-driven runtime for independent short strategy fragments."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, replace
from typing import Any, Callable, Mapping, Sequence

from .causal_action_program_v1 import (
    CausalActionProgramV1, ImportedReactiveProgramBindingV1,
    ImportedReactiveSelectorV1, OptionalOffGcdPrefixV1, ProgramDecisionV1,
    ProgramOriginV1,
)
from .causal_guard_v1 import (
    GuardEvaluationV1, ObservableCausalGuardV1, SKIP_PLAN,
    evaluate_observable_guard_v1,
)
from .offline_wave_feedback_fragments_v1 import FragmentWaveProgramV1, FeedbackFragmentV1
from .offline_wave_policy_v1 import OfflineWaveRuntimeBindingV1, _ACTION_REF_BY_KEY
from .policy_observation_causal_projection_v1 import CausalLiveStateProjectionV1
from .sim_bridge import ActionRef, AvailableAction
from .upper_kara_imported_incumbent_program_v1 import OBSERVATION_CONTRACT_ID_V1
from .wave_action_schedule_v1 import QueueLaneOp


RUNTIME_SCHEMA = "offline_wave_feedback_fragment_runtime/v1"


class FragmentWaveRuntimeV1Error(RuntimeError):
    """A fragment cannot be evaluated on its bound causal wave."""


@dataclass(frozen=True)
class _PendingV1:
    decision: ProgramDecisionV1
    proposal_index: int
    fragment_index: int
    kind: str
    expected_kind: str
    action: ActionRef | None


class FragmentWaveProgramSessionV1:
    """Execute fragments until accepted GCD counts, elapsed limits or exit guards.

    No fallback priority runs while a finite fragment reserves rage or waits
    for its guarded action. Queue and off-GCD sinks execute alone so the next
    epoch selects its terminal GCD from a fresh native legality snapshot.
    """

    def __init__(self, program: FragmentWaveProgramV1,
                 runtime_binding: OfflineWaveRuntimeBindingV1, *,
                 domain_fallback: Callable[..., ProgramDecisionV1] | None = None) -> None:
        if not isinstance(program, FragmentWaveProgramV1):
            raise TypeError("program must be FragmentWaveProgramV1")
        if not isinstance(runtime_binding, OfflineWaveRuntimeBindingV1):
            raise TypeError("runtime_binding must be OfflineWaveRuntimeBindingV1")
        self.program = program
        self.runtime_binding = runtime_binding
        self._domain_fallback = domain_fallback
        self._domain_fallback_calls = 0
        self._fragment_index = 0
        self._fragment_started_at_ms: int | None = None
        self._accepted_gcd_count = 0
        self._used_off_gcd: set[tuple[int, ActionRef]] = set()
        self._proposal_count = 0
        self._pending: _PendingV1 | None = None
        self._audit: list[dict[str, Any]] = []

    @property
    def audit_events(self) -> tuple[dict[str, Any], ...]:
        return tuple(deepcopy(self._audit))

    @property
    def domain_fallback_calls(self) -> int:
        return self._domain_fallback_calls

    @property
    def fragment_index(self) -> int:
        return self._fragment_index

    @property
    def accepted_gcd_count(self) -> int:
        return self._accepted_gcd_count

    def _fragment(self) -> FeedbackFragmentV1:
        if self._fragment_index < len(self.program.fragments):
            return self.program.fragments[self._fragment_index]
        return self.program.tail

    def _bound_guard(self, guard: ObservableCausalGuardV1,
                     observation: CausalLiveStateProjectionV1) -> ObservableCausalGuardV1 | None:
        if guard.target_index is not None:
            # Frozen rule indexes are source-wave local; policy indexes are
            # compacted whenever native targets die or new route cells unlock.
            source_index = guard.target_index
            if source_index >= len(self.runtime_binding.target_indexes):
                raise FragmentWaveRuntimeV1Error("guard target is outside bound wave")
            simulator_index = self.runtime_binding.target_indexes[source_index]
            try:
                policy_index = observation.policy_to_simulator_target_index.index(simulator_index)
            except ValueError:
                return None
            guard = replace(guard, target_index=policy_index)
        return guard

    def _guard(self, guard: ObservableCausalGuardV1 | None,
               observation: CausalLiveStateProjectionV1,
               available: tuple[AvailableAction, ...],
               action_ref: ActionRef | None = None) -> bool:
        if guard is None:
            return True
        evaluation = self._evaluate_guard(guard, observation, available)
        if evaluation is None or not evaluation.satisfied:
            self._audit.append({"kind": "FRAGMENT_GUARD_REJECTED",
                "state_time_ms": observation.visibility_cutoff_ms,
                "fragment_index": self._fragment_index, "fragment_id": self._fragment().fragment_id,
                "action": action_ref.to_wire() if action_ref is not None else None,
                "failed_predicates": list(evaluation.failed_predicates) if evaluation is not None
                    else ["TARGET_NOT_VISIBLE"],
                "observed": evaluation.observed if evaluation is not None else {}})
            return False
        return True

    def _evaluate_guard(self, guard: ObservableCausalGuardV1,
                        observation: CausalLiveStateProjectionV1,
                        available: tuple[AvailableAction, ...]) -> GuardEvaluationV1 | None:
        bound = self._bound_guard(guard, observation)
        return (evaluate_observable_guard_v1(bound, observation.state, available)
                if bound is not None else None)

    def _audit_transition_guard(self, kind: str, guard: ObservableCausalGuardV1,
                               evaluation: GuardEvaluationV1 | None,
                               now: int) -> None:
        self._audit.append({"kind": kind, "state_time_ms": now,
            "fragment_id": self._fragment().fragment_id,
            "fragment_index": self._fragment_index,
            "accepted_gcd_count": self._accepted_gcd_count,
            "guard": guard.to_dict(),
            "satisfied": evaluation.satisfied if evaluation is not None else False,
            "failed_predicates": list(evaluation.failed_predicates) if evaluation is not None
                else ["TARGET_NOT_VISIBLE"],
            "observed": evaluation.observed if evaluation is not None else {}})

    def _advance_fragment(self) -> None:
        self._fragment_index += 1
        self._accepted_gcd_count = 0
        self._fragment_started_at_ms = None

    def _propose(self, decision: ProgramDecisionV1,
                 observation: CausalLiveStateProjectionV1, *,
                 expected_kind: str, action: ActionRef | None = None,
                 reason: str) -> ProgramDecisionV1:
        proposal_index = self._proposal_count
        self._proposal_count += 1
        kind = ("SEARCHED_PROGRAM_STEP" if self._fragment_index < len(self.program.fragments)
                else "SEARCHED_TAIL_FILL")
        self._pending = _PendingV1(decision, proposal_index, self._fragment_index,
                                   kind, expected_kind, action)
        self._audit.append({
            "kind": "FRAGMENT_DECISION_SELECTED", "state_time_ms": observation.visibility_cutoff_ms,
            "proposal_index": proposal_index, "fragment_index": self._fragment_index,
            "fragment_id": self._fragment().fragment_id,
            "accepted_gcd_count": self._accepted_gcd_count,
            "proposal_kind": kind, "reason": reason,
        })
        return decision

    def _wait(self, observation: CausalLiveStateProjectionV1, target: int | None,
              reason: str, *, wait_ms: int = 100) -> ProgramDecisionV1:
        return self._propose(ProgramDecisionV1(target_index=target,
            start_attack=target is not None, wait_ms=max(1, min(500, wait_ms))),
            observation, expected_kind="TERMINAL_WAIT", reason=reason)

    def __call__(self, observation: CausalLiveStateProjectionV1,
                 available: tuple[AvailableAction, ...]) -> ProgramDecisionV1:
        decision = self._decision_v1(observation, available, finite_only=False)
        assert decision is not None
        return decision

    def propose_finite_v1(self, observation: CausalLiveStateProjectionV1,
                         available: tuple[AvailableAction, ...]) -> ProgramDecisionV1 | None:
        """Propose only finite blocks; return None before entering the tail."""
        return self._decision_v1(observation, available, finite_only=True)

    def _decision_v1(self, observation: CausalLiveStateProjectionV1,
                     available: tuple[AvailableAction, ...], *,
                     finite_only: bool) -> ProgramDecisionV1 | None:
        if not isinstance(observation, CausalLiveStateProjectionV1):
            raise TypeError("fragment requires CausalLiveStateProjectionV1")
        if observation.state.get("time_ms") != observation.visibility_cutoff_ms:
            raise FragmentWaveRuntimeV1Error("observation time differs from cutoff")
        if self._pending is not None:
            self.reject_last_execution_v1("NEXT_DECISION_WITHOUT_EXECUTION_CONFIRMATION")
        if finite_only and self._fragment_index >= len(self.program.fragments):
            return None
        semantics = observation.state.get("dynamic_target_semantics", {})
        rows = semantics.get("targets", []) if isinstance(semantics, Mapping) else []
        target_map = observation.policy_to_simulator_target_index
        visible = [row for row in rows if isinstance(row, Mapping)
                   and isinstance(row.get("target_index"), int)
                   and 0 <= row["target_index"] < len(target_map)
                   and target_map[row["target_index"]] in self.runtime_binding.target_indexes]
        active = tuple(row["target_index"] for row in visible
                       if row.get("attackable") is True and row.get("dead") is not True)
        current = observation.state.get("target_index")
        target = current if current in active else active[0] if active else None
        if not active:
            precombat = observation.state.get("precombat", {})
            if (isinstance(precombat, Mapping) and precombat.get("active") is True) or (
                visible and all(row.get("dead") is True for row in visible)
            ):
                return self._wait(observation, None, "SUPPORTED_WAVE_NOT_ATTACKABLE")
            self._domain_fallback_calls += 1
            if self._domain_fallback is None:
                raise FragmentWaveRuntimeV1Error("no supported active target")
            decision = self._domain_fallback(observation, available)
            return self._propose(decision, observation,
                expected_kind="TERMINAL_GCD" if decision.gcd_action else "TERMINAL_WAIT",
                action=decision.gcd_action, reason="DOMAIN_FALLBACK")

        now = observation.visibility_cutoff_ms
        while self._fragment_index < len(self.program.fragments):
            fragment = self._fragment()
            # Entry predicates select a branch, not a resource-consuming plan.
            # Once entered they are not rechecked if resources/readiness change.
            if self._fragment_started_at_ms is None:
                if fragment.entry_guard is not None:
                    entry = self._evaluate_guard(fragment.entry_guard, observation, available)
                    if entry is None or not entry.satisfied:
                        self._audit_transition_guard("FRAGMENT_ENTRY_SKIPPED",
                                                     fragment.entry_guard, entry, now)
                        self._advance_fragment()
                        continue
                self._fragment_started_at_ms = now

            count_done = self._accepted_gcd_count >= fragment.accepted_gcd_limit
            time_done = now - self._fragment_started_at_ms >= fragment.max_elapsed_ms
            exit_done = False
            if not count_done and not time_done and fragment.exit_guard is not None:
                exit_evaluation = self._evaluate_guard(fragment.exit_guard, observation, available)
                exit_done = exit_evaluation is not None and exit_evaluation.satisfied
                if exit_done:
                    self._audit_transition_guard("FRAGMENT_EXIT_GUARD_SATISFIED",
                                                 fragment.exit_guard, exit_evaluation, now)
            if not count_done and not time_done and not exit_done:
                break
            self._audit.append({"kind": "FRAGMENT_COMPLETED", "state_time_ms": now,
                "fragment_id": fragment.fragment_id, "fragment_index": self._fragment_index,
                "accepted_gcd_count": self._accepted_gcd_count,
                "reason": "ACCEPTED_GCD_LIMIT" if count_done else
                    "LOCAL_ELAPSED_LIMIT" if time_done else "EXIT_GUARD"})
            self._advance_fragment()
        if finite_only and self._fragment_index >= len(self.program.fragments):
            return None
        if self._fragment_started_at_ms is None:
            self._fragment_started_at_ms = now
        fragment = self._fragment()
        by_action = {row.action: row for row in available}
        if len(by_action) != len(available):
            raise FragmentWaveRuntimeV1Error("native action surface repeats an identity")

        def ready(action: ActionRef) -> bool:
            row = by_action.get(action)
            return row is not None and row.legal and row.ready_in_ms == 0

        for rule in fragment.off_gcd_once:
            if (self._fragment_index, rule.action_ref) in self._used_off_gcd or not ready(rule.action_ref):
                continue
            if not self._guard(rule.guard, observation, available, rule.action_ref):
                continue
            # Preserve the fragment's conditions at the bridge's immediate
            # pre-execution recheck, rather than flattening to action-ready.
            prefix_guard = (self._bound_guard(rule.guard, observation) if rule.guard is not None
                            else ObservableCausalGuardV1(target_index=target, target_attackable_is=True))
            prefix_guard = replace(prefix_guard, action_ready=rule.action_ref, false_semantics=SKIP_PLAN)
            decision = ProgramDecisionV1(target_index=target, start_attack=True,
                optional_off_gcd_prefixes=(OptionalOffGcdPrefixV1(rule.action_ref, prefix_guard),),
                wait_ms=1)
            return self._propose(decision, observation,
                expected_kind="OPTIONAL_OFF_GCD_EXECUTED", action=rule.action_ref,
                reason="GUARDED_OFF_GCD_ONCE")

        queue = observation.state.get("swing_queue", {})
        queue = queue if isinstance(queue, Mapping) else {}
        chosen_queue = next((rule for rule in fragment.queue_rules
            if self._guard(rule.guard, observation, available, rule.action_ref)
            and (rule.action_ref is None or ready(rule.action_ref))), None)
        # A reservation fragment must be able to release a pending queue even
        # if that reservation currently makes its GCD illegal.
        if chosen_queue is not None and chosen_queue.action_ref is None and queue.get("status") in {"PENDING", "ACTIVE"}:
            return self._propose(ProgramDecisionV1(target_index=target, start_attack=True,
                queue_op=QueueLaneOp.CANCEL, wait_ms=1), observation,
                expected_kind="QUEUE_CANCEL", reason="GUARDED_QUEUE_CANCEL")

        # Queue before the terminal GCD, as in source action plans. Otherwise
        # a one-GCD fragment advances before its queue rule ever participates.
        # SET consumes no fragment progress; the next epoch recomputes native
        # GCD legality after its reservation cost and keeps an identical queue.
        if chosen_queue is not None and chosen_queue.action_ref is not None:
            action = chosen_queue.action_ref
            same = queue.get("action") == action.to_wire() or (
                queue.get("kind") in {"HEROIC_STRIKE", "CLEAVE"}
                and action == _ACTION_REF_BY_KEY.get("warrior." + queue["kind"].lower()))
            if not (same and queue.get("status") in {"PENDING", "ACTIVE"}):
                return self._propose(ProgramDecisionV1(target_index=target, start_attack=True,
                    queue_op=QueueLaneOp.SET, queue_action=action, wait_ms=1), observation,
                    expected_kind="QUEUE_SET", action=action, reason="GUARDED_QUEUE_SET")

        for rule in fragment.gcd_rules:
            if ready(rule.action_ref) and self._guard(rule.guard, observation, available, rule.action_ref):
                return self._propose(ProgramDecisionV1(target_index=target, start_attack=True,
                    gcd_action=rule.action_ref), observation, expected_kind="TERMINAL_GCD",
                    action=rule.action_ref, reason="GUARDED_GCD")

        remaining = (fragment.max_elapsed_ms - (now - self._fragment_started_at_ms)
                     if self._fragment_index < len(self.program.fragments) else 100)
        return self._wait(observation, target, "NO_GUARDED_ACTION_READY", wait_ms=min(100, remaining))

    def record_last_executed_decision_v1(self, actual_decision: ProgramDecisionV1) -> None:
        self.record_last_execution_receipt_v1(actual_decision, ())

    def record_last_lane_replacement_receipt_v1(
            self, actual_decision: ProgramDecisionV1,
            execution_receipts: Sequence[Mapping[str, Any]]) -> None:
        """Confirm this block's lanes inside a source-prefix merged decision.

        Source controls/items are not owned by the finite block. The native
        receipt, not the proposed block, determines accepted GCD progress.
        """
        pending = self._pending
        if pending is None:
            raise FragmentWaveRuntimeV1Error("replacement feedback has no pending fragment proposal")
        proposed = pending.decision
        if (actual_decision.target_index is not None and actual_decision.target_index != proposed.target_index
                or actual_decision.gcd_action != proposed.gcd_action
                or actual_decision.wait_ms != proposed.wait_ms
                or actual_decision.queue_op != proposed.queue_op
                or actual_decision.queue_action != proposed.queue_action):
            raise FragmentWaveRuntimeV1Error("merged decision changed the fragment's target or lanes")
        receipts = tuple(row for row in execution_receipts
                         if row.get("kind") != "OPTIONAL_OFF_GCD_EXECUTED")
        self.record_last_execution_receipt_v1(proposed, receipts)

    def record_last_execution_receipt_v1(self, actual_decision: ProgramDecisionV1,
                                       execution_receipts: Sequence[Mapping[str, Any]]) -> None:
        pending = self._pending
        if pending is None:
            raise FragmentWaveRuntimeV1Error("execution feedback has no pending fragment proposal")
        self._pending = None
        indexes = {row["decision_index"] for row in execution_receipts if "decision_index" in row}
        if len(indexes) > 1 or indexes and next(iter(indexes)) != pending.proposal_index:
            raise FragmentWaveRuntimeV1Error("receipt decision ordinal differs from fragment proposal")
        audit = {"proposal_index": pending.proposal_index,
            "execution_decision_index": next(iter(indexes)) if indexes else None,
            "proposal_kind": pending.kind, "fragment_index": pending.fragment_index,
            "step_id": self._fragment().fragment_id}
        if actual_decision != pending.decision:
            self._audit.append({"kind": "SEARCHED_PROPOSAL_REPLACED_BEFORE_EXECUTION", **audit})
            return
        accepted = []
        confirmed = False
        for row in execution_receipts:
            kind = row.get("kind")
            if kind in {"TERMINAL_GCD", "QUEUE_SET", "OPTIONAL_OFF_GCD_EXECUTED"}:
                action = ActionRef.from_wire(row["action"])
                normalized = {"kind": kind, "action": action.to_wire(),
                    "state_time_ms": row.get("state_time_ms"),
                    "target_index": actual_decision.target_index}
                if normalized not in accepted:
                    accepted.append(normalized)
                if kind == pending.expected_kind and action == pending.action:
                    confirmed = True
            elif kind == pending.expected_kind or (
                pending.expected_kind == "TERMINAL_WAIT" and kind == "TERMINAL_WAIT_EXTERNAL_PRESS_ABSTAIN"
            ) or (
                pending.expected_kind == "QUEUE_CANCEL" and kind == "QUEUE_CANCEL_ALREADY_CLEAR"
            ):
                confirmed = True
        if confirmed and pending.expected_kind == "TERMINAL_GCD":
            self._accepted_gcd_count += 1
        if confirmed and pending.expected_kind == "OPTIONAL_OFF_GCD_EXECUTED":
            self._used_off_gcd.add((pending.fragment_index, pending.action))
        self._audit.append({"kind": "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED" if confirmed
            else "SEARCHED_PROPOSAL_ACTION_NOT_EXECUTED", **audit,
            "accepted_actions": accepted, "accepted_gcd_count": self._accepted_gcd_count})

    def reject_last_execution_v1(self, reason: str) -> None:
        if self._pending is None:
            return
        pending, self._pending = self._pending, None
        self._audit.append({"kind": "SEARCHED_PROPOSAL_EXECUTION_REJECTED",
            "proposal_index": pending.proposal_index, "proposal_kind": pending.kind,
            "fragment_index": pending.fragment_index, "reason": reason})


def build_fragment_wave_program_runtime_v1(program: FragmentWaveProgramV1,
        runtime_binding: OfflineWaveRuntimeBindingV1) -> tuple[CausalActionProgramV1, ImportedReactiveProgramBindingV1]:
    binding_id = f"fragment-wave::{program.program_id}::{runtime_binding.runtime_wave_id}"
    binding = ImportedReactiveProgramBindingV1(binding_id=binding_id,
        source_policy_id=program.program_id, observation_contract_id=OBSERVATION_CONTRACT_ID_V1,
        resolver_factory=lambda: FragmentWaveProgramSessionV1(program, runtime_binding))
    causal = CausalActionProgramV1(program_id=f"fragment-runtime::{program.program_id}",
        selector=ImportedReactiveSelectorV1(binding_id=binding_id,
            source_policy_id=program.program_id, observation_contract_id=OBSERVATION_CONTRACT_ID_V1),
        origin=ProgramOriginV1.SEARCHED_REACTIVE,
        source_refs=tuple(dict.fromkeys((RUNTIME_SCHEMA, program.program_id, *program.source_refs))))
    return causal, binding
