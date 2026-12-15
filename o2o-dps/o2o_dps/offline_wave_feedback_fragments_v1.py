"""Short feedback programs and source-guided block replacement neighborhoods.

Fragments use current-state rules.  Their only clocks are elapsed time since
entry and counts of accepted GCDs; source event timestamps are not schedules.
The tail runs continuously, and a neighborhood always starts with the exact
parent so searching cannot remove the incumbent from the comparison.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import product
import json
import math
from typing import Any, Iterator, Mapping, Sequence

from .causal_guard_v1 import (
    ObservableCausalGuardV1,
    _action,
    observable_causal_guard_from_dict_v1,
)
from .sim_bridge import ActionRef


FRAGMENT_SCHEMA = "offline_wave_feedback_fragment/v1"
PROGRAM_SCHEMA = "offline_wave_fragment_program/v1"


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be nonempty text")
    return value


def _positive(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _object(value: object, fields: set[str], name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != fields:
        raise ValueError(f"{name} has unsupported fields")
    return value


def _refs(values: tuple[str, ...]) -> None:
    if not isinstance(values, tuple):
        raise TypeError("source_refs must be a tuple")
    for value in values:
        _text(value, "source_ref")


def _guard(value: ObservableCausalGuardV1 | None) -> None:
    if value is not None and not isinstance(value, ObservableCausalGuardV1):
        raise TypeError("guard must be ObservableCausalGuardV1 or None")


def _guard_from_wire(value: object) -> ObservableCausalGuardV1 | None:
    return None if value is None else observable_causal_guard_from_dict_v1(value)


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


@dataclass(frozen=True)
class GuardedActionV1:
    action_ref: ActionRef
    guard: ObservableCausalGuardV1 | None = None

    def __post_init__(self) -> None:
        _action(self.action_ref, "fragment action")
        _guard(self.guard)

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_ref": self.action_ref.to_wire(),
            "guard": None if self.guard is None else self.guard.to_dict(),
        }


@dataclass(frozen=True)
class GuardedQueueV1:
    """An action sets the next-swing queue; None cancels it.

    An absent or unmatched queue rule means KEEP, including when a guard is
    false.  Queue acceptance does not count as an accepted GCD.
    """

    action_ref: ActionRef | None = None
    guard: ObservableCausalGuardV1 | None = None

    def __post_init__(self) -> None:
        if self.action_ref is not None:
            _action(self.action_ref, "fragment queue action")
        _guard(self.guard)

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_ref": None if self.action_ref is None else self.action_ref.to_wire(),
            "guard": None if self.guard is None else self.guard.to_dict(),
        }


def _action_rule(value: object) -> GuardedActionV1:
    raw = _object(value, {"action_ref", "guard"}, "action rule")
    return GuardedActionV1(ActionRef.from_wire(raw["action_ref"]), _guard_from_wire(raw["guard"]))


def _queue_rule(value: object) -> GuardedQueueV1:
    raw = _object(value, {"action_ref", "guard"}, "queue rule")
    ref = None if raw["action_ref"] is None else ActionRef.from_wire(raw["action_ref"])
    return GuardedQueueV1(ref, _guard_from_wire(raw["guard"]))


@dataclass(frozen=True)
class FeedbackFragmentV1:
    fragment_id: str
    gcd_rules: tuple[GuardedActionV1, ...] = ()
    queue_rules: tuple[GuardedQueueV1, ...] = ()
    off_gcd_once: tuple[GuardedActionV1, ...] = ()
    accepted_gcd_limit: int = 1
    max_elapsed_ms: int = 5_000
    source_refs: tuple[str, ...] = ()
    entry_guard: ObservableCausalGuardV1 | None = None
    exit_guard: ObservableCausalGuardV1 | None = None

    def __post_init__(self) -> None:
        _text(self.fragment_id, "fragment_id")
        _positive(self.accepted_gcd_limit, "accepted_gcd_limit")
        _positive(self.max_elapsed_ms, "max_elapsed_ms")
        _refs(self.source_refs)
        _guard(self.entry_guard)
        _guard(self.exit_guard)
        for name, expected in (
            ("gcd_rules", GuardedActionV1),
            ("queue_rules", GuardedQueueV1),
            ("off_gcd_once", GuardedActionV1),
        ):
            rules = getattr(self, name)
            if not isinstance(rules, tuple) or any(not isinstance(rule, expected) for rule in rules):
                raise TypeError(f"{name} must be a tuple of {expected.__name__}")
        if not (self.gcd_rules or self.queue_rules or self.off_gcd_once):
            raise ValueError("fragment needs at least one lane rule")

    def behavior_dict(self) -> dict[str, Any]:
        result = {
            "gcd_rules": [rule.to_dict() for rule in self.gcd_rules],
            "queue_rules": [rule.to_dict() for rule in self.queue_rules],
            "off_gcd_once": [rule.to_dict() for rule in self.off_gcd_once],
            "accepted_gcd_limit": self.accepted_gcd_limit,
            "max_elapsed_ms": self.max_elapsed_ms,
        }
        # Omission preserves the exact wire and behavior keys of the frozen
        # D10/D11 programs; these predicates only exist on new proposals.
        for name in ("entry_guard", "exit_guard"):
            guard = getattr(self, name)
            if guard is not None:
                result[name] = guard.to_dict()
        return result

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": FRAGMENT_SCHEMA,
            "fragment_id": self.fragment_id,
            "source_refs": list(self.source_refs),
            **self.behavior_dict(),
        }


def feedback_fragment_from_dict_v1(value: object) -> FeedbackFragmentV1:
    required = {
        "schema", "fragment_id", "source_refs", "gcd_rules", "queue_rules",
        "off_gcd_once", "accepted_gcd_limit", "max_elapsed_ms",
    }
    if not isinstance(value, Mapping) or not required <= set(value) or not set(value) <= (
        required | {"entry_guard", "exit_guard"}
    ):
        raise ValueError("feedback fragment has unsupported fields")
    raw = value
    if raw["schema"] != FRAGMENT_SCHEMA:
        raise ValueError("unsupported feedback fragment schema")
    return FeedbackFragmentV1(
        fragment_id=raw["fragment_id"],
        gcd_rules=tuple(_action_rule(rule) for rule in raw["gcd_rules"]),
        queue_rules=tuple(_queue_rule(rule) for rule in raw["queue_rules"]),
        off_gcd_once=tuple(_action_rule(rule) for rule in raw["off_gcd_once"]),
        accepted_gcd_limit=raw["accepted_gcd_limit"],
        max_elapsed_ms=raw["max_elapsed_ms"],
        source_refs=tuple(raw["source_refs"]),
        entry_guard=_guard_from_wire(raw.get("entry_guard")),
        exit_guard=_guard_from_wire(raw.get("exit_guard")),
    )


@dataclass(frozen=True)
class FragmentWaveProgramV1:
    program_id: str
    fragments: tuple[FeedbackFragmentV1, ...]
    tail: FeedbackFragmentV1
    parent_program_id: str | None = None
    source_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _text(self.program_id, "program_id")
        if self.parent_program_id is not None:
            _text(self.parent_program_id, "parent_program_id")
        _refs(self.source_refs)
        if not isinstance(self.fragments, tuple) or any(
            not isinstance(fragment, FeedbackFragmentV1) for fragment in self.fragments
        ):
            raise TypeError("fragments must be a tuple of feedback fragments")
        if not isinstance(self.tail, FeedbackFragmentV1):
            raise TypeError("tail must be a feedback fragment")

    def action_refs(self) -> frozenset[ActionRef]:
        return frozenset(
            rule.action_ref
            for fragment in (*self.fragments, self.tail)
            for rule in (*fragment.gcd_rules, *fragment.queue_rules, *fragment.off_gcd_once)
            if rule.action_ref is not None
        )

    def behavior_dict(self) -> dict[str, Any]:
        tail = self.tail.behavior_dict()
        # Tail termination settings are not executed: it owns the whole suffix.
        tail.pop("accepted_gcd_limit")
        tail.pop("max_elapsed_ms")
        # A continuous suffix has no entry/exit transition to another fragment.
        tail.pop("entry_guard", None)
        tail.pop("exit_guard", None)
        return {"fragments": [fragment.behavior_dict() for fragment in self.fragments], "tail": tail}

    def behavior_key(self) -> str:
        return _canonical(self.behavior_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": PROGRAM_SCHEMA,
            "program_id": self.program_id,
            "parent_program_id": self.parent_program_id,
            "source_refs": list(self.source_refs),
            "fragments": [fragment.to_dict() for fragment in self.fragments],
            "tail": self.tail.to_dict(),
        }


def fragment_wave_program_from_dict_v1(value: object) -> FragmentWaveProgramV1:
    raw = _object(value, {
        "schema", "program_id", "parent_program_id", "source_refs", "fragments", "tail",
    }, "fragment wave program")
    if raw["schema"] != PROGRAM_SCHEMA:
        raise ValueError("unsupported fragment wave program schema")
    return FragmentWaveProgramV1(
        program_id=raw["program_id"],
        fragments=tuple(feedback_fragment_from_dict_v1(fragment) for fragment in raw["fragments"]),
        tail=feedback_fragment_from_dict_v1(raw["tail"]),
        parent_program_id=raw["parent_program_id"],
        source_refs=tuple(raw["source_refs"]),
    )


def build_feedback_fragment_variants_v1(
    fragment: FeedbackFragmentV1,
) -> tuple[FeedbackFragmentV1, ...]:
    """Original plus small executable changes to rule order and feedback.

    Each variant changes one order, guarded resource threshold, or fragment
    termination condition.  Action identities remain sourced from the original.
    """

    if not isinstance(fragment, FeedbackFragmentV1):
        raise TypeError("fragment must be FeedbackFragmentV1")
    variants = [fragment]
    seen = {_canonical(fragment.behavior_dict())}

    def add(label: str, **changes: Any) -> None:
        proposal = replace(
            fragment,
            fragment_id=f"{fragment.fragment_id}::variant-{len(variants):04d}",
            source_refs=tuple(dict.fromkeys((*fragment.source_refs, f"fragment-variant:{label}"))),
            **changes,
        )
        key = _canonical(proposal.behavior_dict())
        if key not in seen:
            seen.add(key)
            variants.append(proposal)

    for left in range(len(fragment.gcd_rules) - 1):
        rules = list(fragment.gcd_rules)
        rules[left], rules[left + 1] = rules[left + 1], rules[left]
        add(f"gcd-swap-{left}-{left + 1}", gcd_rules=tuple(rules))
    for lane in ("gcd_rules", "queue_rules", "off_gcd_once"):
        original = getattr(fragment, lane)
        for index, rule in enumerate(original):
            guard = rule.guard
            if guard is None or guard.rage_gte is None and guard.rage_lte is None:
                continue
            for shift in (-10, 10):
                thresholds = {
                    name: max(0, min(100, value + shift))
                    for name in ("rage_gte", "rage_lte")
                    if (value := getattr(guard, name)) is not None
                }
                rules = list(original)
                rules[index] = replace(rule, guard=replace(guard, **thresholds))
                add(f"{lane}-rage-{index}-{shift:+d}", **{lane: tuple(rules)})
    for duration in (1_500, 3_000, 5_000):
        add(f"elapsed-{duration}", max_elapsed_ms=duration)
    for count in (1, 2, 3):
        add(f"accepted-gcd-{count}", accepted_gcd_limit=count)
    return tuple(variants)


def build_state_guard_fragment_variants_v1(
    fragment: FeedbackFragmentV1, *, target_index: int = 0,
) -> tuple[FeedbackFragmentV1, ...]:
    """Original plus current-state entry and early-exit alternatives.

    Entry is checked once: false skips the finite fragment without executing
    any of its lanes. Exit is checked on each active decision checkpoint:
    true advances before queue/off-GCD actions. The continuous tail ignores
    both transition guards. Existing action guards remain unchanged.
    """

    if not isinstance(fragment, FeedbackFragmentV1):
        raise TypeError("fragment must be FeedbackFragmentV1")
    variants = [fragment]
    seen = {_canonical(fragment.behavior_dict())}

    def add(label: str, **changes: Any) -> None:
        proposal = replace(fragment,
            fragment_id=f"{fragment.fragment_id}::state-variant-{len(variants):04d}",
            source_refs=tuple(dict.fromkeys((*fragment.source_refs,
                                          f"fragment-state-variant:{label}"))),
            **changes)
        key = _canonical(proposal.behavior_dict())
        if key not in seen:
            seen.add(key)
            variants.append(proposal)

    for index, rule in enumerate(fragment.gcd_rules):
        add(f"entry-action-ready-{index}", entry_guard=ObservableCausalGuardV1(
            action_ready=rule.action_ref))
        if rule.guard is not None and rule.guard.rage_gte is not None and rule.guard.rage_gte > 0:
            add(f"exit-insufficient-rage-{index}", exit_guard=ObservableCausalGuardV1(
                rage_lte=math.nextafter(rule.guard.rage_gte, -math.inf)))

    execute_rules = tuple(rule for rule in fragment.gcd_rules
        if rule.action_ref.spell_id == 20662 or (
            rule.guard is not None and rule.guard.target_hp_pct_lte is not None
            and rule.guard.target_hp_pct_lte <= 20))
    if execute_rules:
        guard = next((rule.guard for rule in execute_rules
                      if rule.guard is not None and rule.guard.target_index is not None), None)
        source_index = guard.target_index if guard is not None else target_index
        add("entry-execute-phase", entry_guard=ObservableCausalGuardV1(
            target_index=source_index, target_hp_pct_lte=20))
        add("exit-above-execute-phase", exit_guard=ObservableCausalGuardV1(
            target_index=source_index, target_hp_pct_gte=math.nextafter(20.0, math.inf)))
    elif fragment.gcd_rules:
        guard = next((rule.guard for rule in fragment.gcd_rules
                      if rule.guard is not None and rule.guard.target_index is not None), None)
        source_index = guard.target_index if guard is not None else target_index
        add("exit-entered-execute-phase", exit_guard=ObservableCausalGuardV1(
            target_index=source_index, target_hp_pct_lte=20))
    return tuple(variants)


def build_fragment_neighborhood_v1(
    parent: FragmentWaveProgramV1,
    library: Sequence[FeedbackFragmentV1],
    *,
    max_candidates: int = 256,
) -> tuple[FragmentWaveProgramV1, ...]:
    """Parent plus block replacements, swaps, insertions, deletions and tail edits.

    The operation families are interleaved so a finite budget does not get
    consumed by every replacement at the first position.  Two-fragment edits
    are evaluated jointly as a whole program, without testing an intermediate.
    """

    if not isinstance(parent, FragmentWaveProgramV1):
        raise TypeError("parent must be FragmentWaveProgramV1")
    _positive(max_candidates, "max_candidates")
    pool: list[FeedbackFragmentV1] = []
    pool_keys: set[str] = set()
    for fragment in library:
        if not isinstance(fragment, FeedbackFragmentV1):
            raise TypeError("library must contain feedback fragments")
        key = _canonical(fragment.behavior_dict())
        if key not in pool_keys:
            pool_keys.add(key)
            pool.append(fragment)
    original = parent.fragments

    def replace_blocks(width: int) -> Iterator[tuple[tuple[FeedbackFragmentV1, ...], FeedbackFragmentV1, str]]:
        # Visit every position before spending the budget on the next donor
        # choice. A large library otherwise leaves later fragments untouched.
        for block in product(pool, repeat=width):
            for start in range(len(original) - width + 1):
                yield original[:start] + block + original[start + width:], parent.tail, f"replace-{start}-{width}"

    def swaps() -> Iterator[tuple[tuple[FeedbackFragmentV1, ...], FeedbackFragmentV1, str]]:
        for left in range(len(original)):
            for right in range(left + 1, len(original)):
                changed = list(original)
                changed[left], changed[right] = changed[right], changed[left]
                yield tuple(changed), parent.tail, f"swap-{left}-{right}"

    def inserts() -> Iterator[tuple[tuple[FeedbackFragmentV1, ...], FeedbackFragmentV1, str]]:
        for fragment in pool:
            for position in range(len(original) + 1):
                yield original[:position] + (fragment,) + original[position:], parent.tail, f"insert-{position}"

    def deletes() -> Iterator[tuple[tuple[FeedbackFragmentV1, ...], FeedbackFragmentV1, str]]:
        for width in (1, 2):
            for start in range(len(original) - width + 1):
                yield original[:start] + original[start + width:], parent.tail, f"delete-{start}-{width}"

    families = [replace_blocks(1), replace_blocks(2), swaps(), inserts(), deletes(),
                iter((original, fragment, "replace-tail") for fragment in pool)]
    programs = [parent]
    seen = {parent.behavior_key()}
    while families and len(programs) < max_candidates:
        pending = []
        for family in families:
            try:
                fragments, tail, operation = next(family)
            except StopIteration:
                continue
            pending.append(family)
            proposal = replace(
                parent,
                program_id=f"{parent.program_id}::fragment-candidate-{len(programs):04d}",
                parent_program_id=parent.program_id,
                fragments=fragments,
                tail=tail,
                source_refs=tuple(dict.fromkeys((
                    *parent.source_refs, f"fragment-neighborhood:{operation}",
                    *(ref for fragment in (*fragments, tail) for ref in fragment.source_refs),
                ))),
            )
            key = proposal.behavior_key()
            if key not in seen:
                seen.add(key)
                programs.append(proposal)
                if len(programs) == max_candidates:
                    break
        families = pending
    return tuple(programs)
