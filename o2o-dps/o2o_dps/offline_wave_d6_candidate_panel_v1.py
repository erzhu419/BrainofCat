"""Frozen whole-program candidates for one D6 route wave.

The Stage-5-derived program is only an initial guide.  This module rebuilds
complete searched programs so the search may change the explicit action
sequence itself (delete, repeat, or reorder actions), not merely tune a Cat or
Contra threshold.  Candidate programs are generated once and are shared by
all simulator seeds.

Only syntax already present in the guide is reused: action identities, lanes,
targets, guards, waits, and tail vocabularies are copied from the parent.  The
builder has no outcome, simulator-state, or seed input.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import product
import json
from typing import Any, Callable, Mapping, Sequence

from .offline_wave_policy_v1 import LANE_GCD, LANE_OFF_GCD, LANE_QUEUE
from .offline_wave_searched_program_v1 import (
    MAX_SUPPORTED_EDITS,
    SearchedWaveGapBehaviorV1,
    SearchedWaveProgramV1,
    SearchedWaveProgramV1Error,
    SearchedWaveStepKindV1,
    SearchedWaveStepV1,
    searched_wave_program_from_dict_v1,
)


JSONMap = dict[str, Any]

SCHEMA = "offline_wave_d6_candidate_panel/v1"
CANDIDATE_SCHEMA = f"{SCHEMA}/candidate"
COVERAGE_SCHEMA = f"{SCHEMA}/coverage"
DEFAULT_CANDIDATE_BUDGET = 256
MIN_CANDIDATE_BUDGET = 8

_D6_SOURCE = "D6_INDEPENDENT_WHOLE_WAVE_PROGRAM_SEARCH_V1"
_LANES = (LANE_GCD, LANE_QUEUE, LANE_OFF_GCD)
_CONTRACT = {
    "candidate_program_frozen_before_seed_evaluation": True,
    "candidate_program_shared_by_all_seeds": True,
    "future_outcome_or_state_input_allowed": False,
    "cat_fallback_allowed": False,
    "complete_action_sequence_is_searchable": True,
    "direct_program_construction_bypasses_edit_batch_size": True,
    "source_action_target_guard_vocabulary_only": True,
    "finite_prefix_gap_behavior_stratified": True,
}


class OfflineWaveD6CandidatePanelV1Error(ValueError):
    """The source guide or requested D6 candidate panel is invalid."""


def _positive_int(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise OfflineWaveD6CandidatePanelV1Error(
            f"{label} must be a positive integer"
        )
    return value


def _candidate_prefix(value: object) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or "::" in value
    ):
        raise OfflineWaveD6CandidatePanelV1Error(
            "candidate_id_prefix must be a non-empty local identifier"
        )
    return value


def _canonical(value: object) -> str:
    return json.dumps(
        value,
        ensure_ascii=True,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _action_payload(step: SearchedWaveStepV1) -> JSONMap:
    if step.kind is not SearchedWaveStepKindV1.ACTION:
        raise TypeError("action payload requires an ACTION step")
    wire = step.behavior_dict()
    wire.pop("at_or_after_ms")
    wire.pop("max_lateness_ms")
    return wire


def _action_signature(step: SearchedWaveStepV1) -> str:
    return _canonical(_action_payload(step))


@dataclass(frozen=True)
class _PlannedStep:
    """One output slot and the parent step whose payload occupies it."""

    slot: SearchedWaveStepV1
    payload: SearchedWaveStepV1


@dataclass(frozen=True)
class _Structure:
    kind: str
    steps: tuple[_PlannedStep, ...]


@dataclass(frozen=True)
class _TimeMode:
    name: str
    numerator: int = 1
    denominator: int = 1
    shift_ms: int = 0

    def apply(self, value: int, horizon_ms: int) -> int:
        projected = (value * self.numerator) // self.denominator
        return min(horizon_ms, max(0, projected + self.shift_ms))


_TIME_MODES = (
    _TimeMode("SOURCE"),
    _TimeMode("HALF", 1, 2),
    _TimeMode("THREE_QUARTERS", 3, 4),
    _TimeMode("FIVE_QUARTERS", 5, 4),
    _TimeMode("PLUS_125", shift_ms=125),
    _TimeMode("MINUS_125", shift_ms=-125),
    _TimeMode("PLUS_250", shift_ms=250),
    _TimeMode("MINUS_250", shift_ms=-250),
    _TimeMode("PLUS_500", shift_ms=500),
    _TimeMode("MINUS_500", shift_ms=-500),
)


def _source_lateness(step: SearchedWaveStepV1, _ordinal: int) -> int:
    return step.max_lateness_ms


def _uniform_lateness(value: int) -> Callable[[SearchedWaveStepV1, int], int]:
    return lambda _step, _ordinal: value


def _lane_lateness(step: SearchedWaveStepV1, ordinal: int) -> int:
    if step.kind is not SearchedWaveStepKindV1.ACTION:
        return step.max_lateness_ms
    values = {LANE_GCD: 750, LANE_QUEUE: 250, LANE_OFF_GCD: 1_000}
    return values[step.lane] + (ordinal % 2) * 125


_LATENESS_MODES: tuple[
    tuple[str, Callable[[SearchedWaveStepV1, int], int]], ...
] = (
    ("SOURCE", _source_lateness),
    ("ZERO", _uniform_lateness(0)),
    ("UNIFORM_125", _uniform_lateness(125)),
    ("UNIFORM_250", _uniform_lateness(250)),
    ("UNIFORM_500", _uniform_lateness(500)),
    ("UNIFORM_750", _uniform_lateness(750)),
    ("UNIFORM_1000", _uniform_lateness(1_000)),
    ("LANE_STAGGERED", _lane_lateness),
)


def _base_structure(parent: SearchedWaveProgramV1) -> _Structure:
    return _Structure(
        kind="SOURCE_SEQUENCE",
        steps=tuple(_PlannedStep(step, step) for step in parent.steps),
    )


def _is_idempotent_stance_action(step: SearchedWaveStepV1) -> bool:
    return (
        step.kind is SearchedWaveStepKindV1.ACTION
        and step.action_key is not None
        and "stance" in step.action_key.casefold()
    )


def _repeat_slot(
    steps: Sequence[SearchedWaveStepV1],
    position: int,
    horizon_ms: int,
) -> SearchedWaveStepV1 | None:
    """Return a causally later slot without crossing the following step."""

    source = steps[position]
    if _is_idempotent_stance_action(source):
        return None
    upper = (
        steps[position + 1].at_or_after_ms
        if position + 1 < len(steps)
        else horizon_ms
    )
    if upper <= source.at_or_after_ms:
        return None
    repeat_at = source.at_or_after_ms + max(
        1, (upper - source.at_or_after_ms) // 2
    )
    return replace(source, at_or_after_ms=min(upper, repeat_at))


def _structures(
    parent: SearchedWaveProgramV1,
    horizon_ms: int,
) -> tuple[_Structure, ...]:
    base = _base_structure(parent)
    result: list[_Structure] = [base]
    action_positions = tuple(
        index
        for index, step in enumerate(parent.steps)
        if step.kind is SearchedWaveStepKindV1.ACTION
    )

    if len(action_positions) > 1:
        for position in action_positions:
            result.append(
                _Structure(
                    kind="DELETE_ACTION",
                    steps=tuple(
                        planned
                        for index, planned in enumerate(base.steps)
                        if index != position
                    ),
                )
            )

    for position in action_positions:
        repeat_slot = _repeat_slot(parent.steps, position, horizon_ms)
        if repeat_slot is None:
            continue
        rows = list(base.steps)
        rows.insert(
            position + 1,
            _PlannedStep(slot=repeat_slot, payload=rows[position].payload),
        )
        result.append(_Structure(kind="REPEAT_ACTION", steps=tuple(rows)))

    # Reordering changes payloads while retaining the parent's causal time
    # slots.  Targets and guards travel with the copied action payload.
    action_steps = tuple(parent.steps[index] for index in action_positions)
    payload_signatures = tuple(_action_signature(step) for step in action_steps)
    seen_orders: set[tuple[str, ...]] = {payload_signatures}
    permutations: list[tuple[int, ...]] = []
    for left in range(len(action_steps) - 1):
        order = list(range(len(action_steps)))
        order[left], order[left + 1] = order[left + 1], order[left]
        signature = tuple(payload_signatures[index] for index in order)
        if signature not in seen_orders:
            seen_orders.add(signature)
            permutations.append(tuple(order))
    for offset in range(1, len(action_steps)):
        order = tuple(range(offset, len(action_steps))) + tuple(range(offset))
        signature = tuple(payload_signatures[index] for index in order)
        if signature not in seen_orders:
            seen_orders.add(signature)
            permutations.append(order)
    reverse = tuple(reversed(range(len(action_steps))))
    reverse_signature = tuple(payload_signatures[index] for index in reverse)
    if reverse_signature not in seen_orders:
        permutations.append(reverse)

    for order in permutations:
        rows = list(base.steps)
        for slot_ordinal, payload_ordinal in enumerate(order):
            position = action_positions[slot_ordinal]
            rows[position] = _PlannedStep(
                slot=parent.steps[position],
                payload=action_steps[payload_ordinal],
            )
        result.append(_Structure(kind="REORDER_ACTIONS", steps=tuple(rows)))

    # Structure identity excludes IDs/provenance but includes source slots and
    # payload order.  This removes repeated-action no-op swaps.
    unique: list[_Structure] = []
    keys: set[str] = set()
    for structure in result:
        key = _canonical(
            [
                {
                    "slot_kind": row.slot.kind.value,
                    "slot_time": row.slot.at_or_after_ms,
                    "slot_lateness": row.slot.max_lateness_ms,
                    "payload": (
                        _action_payload(row.payload)
                        if row.payload.kind is SearchedWaveStepKindV1.ACTION
                        else row.payload.behavior_dict()
                    ),
                }
                for row in structure.steps
            ]
        )
        if key not in keys:
            keys.add(key)
            unique.append(structure)
    return tuple(unique)


def _orders(values: tuple[str, ...]) -> tuple[tuple[str, ...], ...]:
    if len(values) <= 1:
        return (values,)
    result: list[tuple[str, ...]] = [values, tuple(reversed(values))]
    result.extend(values[offset:] + values[:offset] for offset in range(1, len(values)))
    for left in range(len(values) - 1):
        swapped = list(values)
        swapped[left], swapped[left + 1] = swapped[left + 1], swapped[left]
        result.append(tuple(swapped))
    return tuple(dict.fromkeys(result))


def _tail_variants(
    parent: SearchedWaveProgramV1,
) -> tuple[tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]], ...]:
    by_lane = (
        _orders(parent.tail_gcd_priority),
        _orders(parent.tail_queue_priority),
        _orders(parent.tail_off_gcd_once),
    )
    base = tuple(values[0] for values in by_lane)
    preferred = [base]
    for lane, variants in enumerate(by_lane):
        for variant in variants[1:]:
            row = list(base)
            row[lane] = variant
            preferred.append(tuple(row))
    width = max(len(values) for values in by_lane)
    for offset in range(1, width):
        preferred.append(
            tuple(values[offset % len(values)] for values in by_lane)
        )
    preferred.extend(product(*by_lane))
    return tuple(dict.fromkeys(preferred))


def _rebuild_program(
    parent: SearchedWaveProgramV1,
    *,
    candidate_id: str,
    structure: _Structure,
    time_mode: _TimeMode,
    lateness_mode: tuple[str, Callable[[SearchedWaveStepV1, int], int]],
    tail: tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]],
    gap_behavior: SearchedWaveGapBehaviorV1,
    horizon_ms: int,
) -> SearchedWaveProgramV1:
    lateness_name, lateness_fn = lateness_mode
    rebuilt: list[SearchedWaveStepV1] = []
    for ordinal, planned in enumerate(structure.steps):
        slot = planned.slot
        payload = planned.payload
        at_ms = time_mode.apply(slot.at_or_after_ms, horizon_ms)
        max_lateness_ms = (
            lateness_fn(payload, ordinal)
            if payload.kind is SearchedWaveStepKindV1.ACTION
            else payload.max_lateness_ms
        )
        common: JSONMap = {
            "step_id": f"d6-step-{ordinal:04d}",
            "kind": payload.kind,
            "at_or_after_ms": at_ms,
            "max_lateness_ms": max_lateness_ms,
            "proposal_source": _D6_SOURCE,
        }
        if payload.kind is SearchedWaveStepKindV1.ACTION:
            common.update(
                {
                    "action_key": payload.action_key,
                    "action_ref": payload.action_ref,
                    "lane": payload.lane,
                    "target": payload.target,
                    "guard": payload.guard,
                }
            )
        else:
            common["wait_ms"] = payload.wait_ms
        rebuilt.append(SearchedWaveStepV1(**common))

    # Every time transform is monotone.  Equal-time steps retain structure
    # order, which matters for an explicit action sequence.
    if [step.at_or_after_ms for step in rebuilt] != sorted(
        step.at_or_after_ms for step in rebuilt
    ):
        raise AssertionError("D6 time projection is not monotone")
    source_refs = tuple(dict.fromkeys((*parent.source_refs, _D6_SOURCE)))
    direct_edit = (
        f"direct-{structure.kind.casefold().replace('_', '-')}-"
        f"{time_mode.name.casefold().replace('_', '-')}-"
        f"{lateness_name.casefold().replace('_', '-')}"
    )
    return SearchedWaveProgramV1(
        program_id=candidate_id,
        parent_program_id=parent.program_id,
        source_refs=source_refs,
        applied_edit_ids=(direct_edit,),
        gap_behavior=gap_behavior,
        steps=tuple(rebuilt),
        tail_gcd_priority=tail[0],
        tail_queue_priority=tail[1],
        tail_off_gcd_once=tail[2],
    )


def _fallback_repeat_structure(
    parent: SearchedWaveProgramV1,
    repeat_count: int,
    horizon_ms: int,
) -> _Structure:
    base = list(_base_structure(parent).steps)
    positions = [
        index
        for index, row in enumerate(base)
        if row.payload.kind is SearchedWaveStepKindV1.ACTION
        and not _is_idempotent_stance_action(row.payload)
    ]
    position = next(
        (
            index
            for index in reversed(positions)
            if (
                base[index + 1].slot.at_or_after_ms
                if index + 1 < len(base)
                else horizon_ms
            )
            - base[index].slot.at_or_after_ms
            >= repeat_count
        ),
        None,
    )
    if position is None:
        raise OfflineWaveD6CandidatePanelV1Error(
            "exact candidate budget requires more distinct repeat slots"
        )
    repeated = base[position]
    upper = (
        base[position + 1].slot.at_or_after_ms
        if position + 1 < len(base)
        else horizon_ms
    )
    repeats = [
        _PlannedStep(
            slot=replace(
                repeated.slot,
                at_or_after_ms=repeated.slot.at_or_after_ms + ordinal,
            ),
            payload=repeated.payload,
        )
        for ordinal in range(1, repeat_count + 1)
    ]
    base[position + 1 : position + 1] = repeats
    return _Structure(kind="REPEAT_ACTION_FALLBACK", steps=tuple(base))


def _action_behavior(program: SearchedWaveProgramV1) -> tuple[str, ...]:
    return tuple(
        _action_signature(step)
        for step in program.steps
        if step.kind is SearchedWaveStepKindV1.ACTION
    )


def _action_times(program: SearchedWaveProgramV1) -> tuple[int, ...]:
    return tuple(
        step.at_or_after_ms
        for step in program.steps
        if step.kind is SearchedWaveStepKindV1.ACTION
    )


def _action_lateness(program: SearchedWaveProgramV1) -> tuple[int, ...]:
    return tuple(
        step.max_lateness_ms
        for step in program.steps
        if step.kind is SearchedWaveStepKindV1.ACTION
    )


def _has_same_action_same_window_repeat(
    program: SearchedWaveProgramV1,
) -> bool:
    actions = tuple(
        step
        for step in program.steps
        if step.kind is SearchedWaveStepKindV1.ACTION
    )
    return any(
        _action_signature(left) == _action_signature(right)
        and left.at_or_after_ms == right.at_or_after_ms
        and left.max_lateness_ms == right.max_lateness_ms
        for left, right in zip(actions, actions[1:])
    )


def _tail_signature(
    program: SearchedWaveProgramV1,
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    return (
        program.tail_gcd_priority,
        program.tail_queue_priority,
        program.tail_off_gcd_once,
    )


def _transformation_receipt(
    parent: SearchedWaveProgramV1,
    candidate: SearchedWaveProgramV1,
    structure_kind: str,
) -> JSONMap:
    parent_actions = _action_behavior(parent)
    candidate_actions = _action_behavior(candidate)
    same_action_count = len(parent_actions) == len(candidate_actions)
    return {
        "structure_kind": structure_kind,
        "action_count_changed": len(parent_actions) != len(candidate_actions),
        "action_order_changed": (
            same_action_count and parent_actions != candidate_actions
        ),
        "action_timing_changed": (
            same_action_count and _action_times(parent) != _action_times(candidate)
        ),
        "action_lateness_changed": (
            same_action_count
            and _action_lateness(parent) != _action_lateness(candidate)
        ),
        "tail_order_changed": _tail_signature(parent) != _tail_signature(candidate),
        "gap_behavior_changed": parent.gap_behavior is not candidate.gap_behavior,
    }


def _candidate_manifest(
    parent: SearchedWaveProgramV1,
    candidate: SearchedWaveProgramV1,
    *,
    ordinal: int,
    structure_kind: str,
) -> JSONMap:
    return {
        "schema": CANDIDATE_SCHEMA,
        "candidate_id": candidate.program_id,
        "candidate_ordinal": ordinal,
        "behavior_key": candidate.behavior_key(),
        "transformation": _transformation_receipt(
            parent, candidate, structure_kind
        ),
        "program": candidate.to_dict(),
    }


def _coverage(
    parent: SearchedWaveProgramV1,
    manifests: Sequence[Mapping[str, Any]],
) -> JSONMap:
    transformations = [row["transformation"] for row in manifests]
    distinct_structures = sorted(
        {str(row["structure_kind"]) for row in transformations}
    )
    reorder_available = len(set(_action_behavior(parent))) > 1
    tail_reorder_available = any(
        len(values) > 1 for values in _tail_signature(parent)
    )
    checks = {
        "action_count_changed": any(
            row["action_count_changed"] for row in transformations
        ),
        "action_order_changed": any(
            row["action_order_changed"] for row in transformations
        ),
        "action_timing_changed": any(
            row["action_timing_changed"] for row in transformations
        ),
        "action_lateness_changed": any(
            row["action_lateness_changed"] for row in transformations
        ),
        "tail_order_changed": any(
            row["tail_order_changed"] for row in transformations
        ),
        "gap_behavior_changed": any(
            row["gap_behavior_changed"] for row in transformations
        ),
    }
    required = {
        **checks,
        "action_order_changed": (
            checks["action_order_changed"] if reorder_available else True
        ),
        "tail_order_changed": (
            checks["tail_order_changed"] if tail_reorder_available else True
        ),
    }
    programs = [
        searched_wave_program_from_dict_v1(row["program"])
        for row in manifests
    ]
    gap_counts = {
        gap.value: sum(program.gap_behavior is gap for program in programs)
        for gap in SearchedWaveGapBehaviorV1
    }
    gap_balance_satisfied = (
        all(count > 0 for count in gap_counts.values())
        and max(gap_counts.values()) - min(gap_counts.values()) <= 1
    )
    required["gap_behavior_stratified"] = gap_balance_satisfied
    return {
        "schema": COVERAGE_SCHEMA,
        "candidate_count": len(manifests),
        "distinct_behavior_count": len(
            {str(row["behavior_key"]) for row in manifests}
        ),
        "distinct_structure_kinds": distinct_structures,
        "action_reorder_available_from_source": reorder_available,
        "tail_reorder_available_from_source": tail_reorder_available,
        "variation_observed": checks,
        "gap_behavior_candidate_counts": gap_counts,
        "gap_behavior_candidate_fractions": {
            gap: count / len(manifests) for gap, count in gap_counts.items()
        },
        "gap_behavior_balance_max_count_difference": (
            max(gap_counts.values()) - min(gap_counts.values())
        ),
        "gap_behavior_stratification_satisfied": gap_balance_satisfied,
        "all_available_variation_covered": all(required.values()),
        "future_outcome_or_state_fields_consumed": False,
        "seed_conditioned_candidate_fields_present": False,
        "max_applied_edit_id_count": max(
            len(
                searched_wave_program_from_dict_v1(row["program"])
                .applied_edit_ids
            )
            for row in manifests
        ),
    }


def _candidate_specs(
    structures: Sequence[_Structure],
    tails: Sequence[tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]],
    parent_gap: SearchedWaveGapBehaviorV1,
) -> tuple[
    tuple[
        _Structure,
        _TimeMode,
        tuple[str, Callable[[SearchedWaveStepV1, int], int]],
        tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]],
        SearchedWaveGapBehaviorV1,
    ],
    ...,
]:
    other_gap = next(
        value for value in SearchedWaveGapBehaviorV1 if value is not parent_gap
    )
    base_structure = structures[0]
    base_tail = tails[0]
    base_core = (
        base_structure,
        _TIME_MODES[0],
        _LATENESS_MODES[0],
        base_tail,
    )
    representatives: list[tuple[Any, ...]] = [base_core]
    for kind in ("DELETE_ACTION", "REPEAT_ACTION", "REORDER_ACTIONS"):
        structure = next(
            (value for value in structures if value.kind == kind), None
        )
        if structure is not None:
            representatives.append(
                (
                    structure,
                    _TIME_MODES[0],
                    _LATENESS_MODES[0],
                    base_tail,
                )
            )
    # Put one representative from every independent degree of freedom before
    # their remaining variants.  The minimum eight-candidate panel therefore
    # does not spend its entire budget on timing alone.
    if len(_TIME_MODES) > 1:
        representatives.append(
            (
                base_structure,
                _TIME_MODES[1],
                _LATENESS_MODES[0],
                base_tail,
            )
        )
    if len(_LATENESS_MODES) > 1:
        representatives.append(
            (
                base_structure,
                _TIME_MODES[0],
                _LATENESS_MODES[1],
                base_tail,
            )
        )
    if len(tails) > 1:
        representatives.append(
            (
                base_structure,
                _TIME_MODES[0],
                _LATENESS_MODES[0],
                tails[1],
            )
        )

    # The finite panel is the experiment, not the (much larger) Cartesian
    # product.  Put both gap behaviors at its front and then alternate them
    # across the independent representatives.  This prevents gap from being
    # an effectively outermost dimension in a 256-candidate prefix.
    preferred: list[tuple[Any, ...]] = [
        (*base_core, parent_gap),
        (*base_core, other_gap),
    ]
    for core in representatives[1:]:
        preferred.append(
            (*core, (parent_gap, other_gap)[len(preferred) % 2])
        )

    def append_gap_pair(core: tuple[Any, ...]) -> None:
        first = (parent_gap, other_gap)[len(preferred) % 2]
        second = other_gap if first is parent_gap else parent_gap
        preferred.extend(((*core, first), (*core, second)))

    remaining_cores: list[tuple[Any, ...]] = []
    remaining_cores.extend(
        (
            base_structure,
            mode,
            _LATENESS_MODES[0],
            base_tail,
        )
        for mode in _TIME_MODES[2:]
    )
    remaining_cores.extend(
        (
            base_structure,
            _TIME_MODES[0],
            mode,
            base_tail,
        )
        for mode in _LATENESS_MODES[2:]
    )
    remaining_cores.extend(
        (
            base_structure,
            _TIME_MODES[0],
            _LATENESS_MODES[0],
            tail,
        )
        for tail in tails[2:]
    )
    remaining_cores.extend(representatives)
    for core in remaining_cores:
        append_gap_pair(core)

    # Diagonal indices prevent a finite prefix from exhausting timing variants
    # under a single sequence shape.
    core_total = (
        len(structures)
        * len(_TIME_MODES)
        * len(_LATENESS_MODES)
        * len(tails)
    )
    for ordinal in range(core_total):
        core = (
                structures[ordinal % len(structures)],
                _TIME_MODES[(ordinal // len(structures)) % len(_TIME_MODES)],
                _LATENESS_MODES[
                    (ordinal // (len(structures) * len(_TIME_MODES)))
                    % len(_LATENESS_MODES)
                ],
                tails[
                    (
                        ordinal
                        // (
                            len(structures)
                            * len(_TIME_MODES)
                            * len(_LATENESS_MODES)
                        )
                    )
                    % len(tails)
                ],
        )
        append_gap_pair(core)
    return tuple(preferred)


def build_d6_single_wave_candidate_panel_v1(
    parent: SearchedWaveProgramV1,
    *,
    horizon_ms: int,
    candidate_budget: int = DEFAULT_CANDIDATE_BUDGET,
    candidate_id_prefix: str = "d6-candidate",
) -> JSONMap:
    """Build exactly ``candidate_budget`` frozen, behavior-unique programs."""

    if not isinstance(parent, SearchedWaveProgramV1):
        raise TypeError("parent must be SearchedWaveProgramV1")
    horizon = _positive_int(horizon_ms, "horizon_ms")
    budget = _positive_int(candidate_budget, "candidate_budget")
    id_prefix = _candidate_prefix(candidate_id_prefix)
    if budget < MIN_CANDIDATE_BUDGET:
        raise OfflineWaveD6CandidatePanelV1Error(
            f"candidate_budget must be at least {MIN_CANDIDATE_BUDGET}"
        )
    if any(step.at_or_after_ms > horizon for step in parent.steps):
        raise OfflineWaveD6CandidatePanelV1Error(
            "parent has an explicit step after horizon_ms"
        )

    structures = _structures(parent, horizon)
    tails = _tail_variants(parent)
    specs = _candidate_specs(structures, tails, parent.gap_behavior)
    manifests: list[JSONMap] = []
    behaviors: set[str] = set()

    def admit(
        structure: _Structure,
        time_mode: _TimeMode,
        lateness_mode: tuple[
            str, Callable[[SearchedWaveStepV1, int], int]
        ],
        tail: tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]],
        gap: SearchedWaveGapBehaviorV1,
    ) -> None:
        if len(manifests) >= budget:
            return
        ordinal = len(manifests)
        candidate_id = f"{parent.program_id}::{id_prefix}-{ordinal:04d}"
        candidate = _rebuild_program(
            parent,
            candidate_id=candidate_id,
            structure=structure,
            time_mode=time_mode,
            lateness_mode=lateness_mode,
            tail=tail,
            gap_behavior=gap,
            horizon_ms=horizon,
        )
        if (
            structure.kind.startswith("REPEAT_ACTION")
            and _has_same_action_same_window_repeat(candidate)
        ):
            return
        key = candidate.behavior_key()
        if key in behaviors:
            return
        behaviors.add(key)
        manifests.append(
            _candidate_manifest(
                parent,
                candidate,
                ordinal=ordinal,
                structure_kind=structure.kind,
            )
        )

    for spec in specs:
        admit(*spec)
        if len(manifests) == budget:
            break

    # A minimal valid parent can have one action and three one-entry tails.
    # Increasing repeat count is still a real sequence-structure change and
    # guarantees an exact finite budget without inventing an action identity.
    gap_counts = {
        gap: sum(
            searched_wave_program_from_dict_v1(row["program"]).gap_behavior
            is gap
            for row in manifests
        )
        for gap in SearchedWaveGapBehaviorV1
    }
    repeat_count = 1
    while len(manifests) < budget:
        fallback_gap = min(
            SearchedWaveGapBehaviorV1,
            key=lambda value: (gap_counts[value], value is not parent.gap_behavior),
        )
        before = len(manifests)
        admit(
            _fallback_repeat_structure(parent, repeat_count, horizon),
            _TIME_MODES[0],
            _LATENESS_MODES[0],
            tails[0],
            fallback_gap,
        )
        if len(manifests) > before:
            gap_counts[fallback_gap] += 1
        repeat_count += 1

    panel: JSONMap = {
        "schema": SCHEMA,
        "horizon_ms": horizon,
        "candidate_budget": budget,
        "parent_program": parent.to_dict(),
        "parent_behavior_key": parent.behavior_key(),
        "manifests": manifests,
        "coverage_receipt": _coverage(parent, manifests),
        "contract": dict(_CONTRACT),
    }
    return validate_d6_single_wave_candidate_panel_v1(panel)


def _is_permutation(values: Sequence[str], parent: Sequence[str]) -> bool:
    return len(values) == len(parent) and set(values) == set(parent)


def validate_d6_single_wave_candidate_panel_v1(
    value: Mapping[str, Any],
) -> JSONMap:
    """Validate exact count, provenance, vocabulary, and behavior uniqueness."""

    expected = {
        "schema",
        "horizon_ms",
        "candidate_budget",
        "parent_program",
        "parent_behavior_key",
        "manifests",
        "coverage_receipt",
        "contract",
    }
    if not isinstance(value, Mapping) or set(value) != expected:
        raise OfflineWaveD6CandidatePanelV1Error(
            "D6 candidate panel has the wrong fields"
        )
    if value.get("schema") != SCHEMA or value.get("contract") != _CONTRACT:
        raise OfflineWaveD6CandidatePanelV1Error(
            "D6 candidate panel schema or contract is unsupported"
        )
    horizon = _positive_int(value.get("horizon_ms"), "horizon_ms")
    budget = _positive_int(value.get("candidate_budget"), "candidate_budget")
    if budget < MIN_CANDIDATE_BUDGET:
        raise OfflineWaveD6CandidatePanelV1Error(
            f"candidate_budget must be at least {MIN_CANDIDATE_BUDGET}"
        )
    try:
        parent = searched_wave_program_from_dict_v1(value.get("parent_program"))
    except (SearchedWaveProgramV1Error, TypeError, ValueError) as error:
        raise OfflineWaveD6CandidatePanelV1Error(
            "parent_program is invalid"
        ) from error
    if value.get("parent_behavior_key") != parent.behavior_key():
        raise OfflineWaveD6CandidatePanelV1Error(
            "parent_behavior_key differs from parent_program"
        )
    raw_manifests = value.get("manifests")
    if not isinstance(raw_manifests, list) or len(raw_manifests) != budget:
        raise OfflineWaveD6CandidatePanelV1Error(
            "candidate manifests do not fulfill the exact budget"
        )

    manifest_fields = {
        "schema",
        "candidate_id",
        "candidate_ordinal",
        "behavior_key",
        "transformation",
        "program",
    }
    transform_fields = {
        "structure_kind",
        "action_count_changed",
        "action_order_changed",
        "action_timing_changed",
        "action_lateness_changed",
        "tail_order_changed",
        "gap_behavior_changed",
    }
    parent_payloads = {
        _action_signature(step)
        for step in parent.steps
        if step.kind is SearchedWaveStepKindV1.ACTION
    }
    ids: set[str] = set()
    behaviors: set[str] = set()
    copied: list[JSONMap] = []
    first_manifest = raw_manifests[0]
    if not isinstance(first_manifest, Mapping):
        raise OfflineWaveD6CandidatePanelV1Error(
            "candidate manifest 0 has the wrong fields"
        )
    first_id = first_manifest.get("candidate_id")
    identity_root = f"{parent.program_id}::"
    first_suffix = "-0000"
    if (
        not isinstance(first_id, str)
        or not first_id.startswith(identity_root)
        or not first_id.endswith(first_suffix)
    ):
        raise OfflineWaveD6CandidatePanelV1Error(
            "candidate manifest 0 has invalid identity/order"
        )
    id_prefix = _candidate_prefix(
        first_id[len(identity_root) : -len(first_suffix)]
    )
    for ordinal, raw in enumerate(raw_manifests):
        if not isinstance(raw, Mapping) or set(raw) != manifest_fields:
            raise OfflineWaveD6CandidatePanelV1Error(
                f"candidate manifest {ordinal} has the wrong fields"
            )
        candidate_id = raw.get("candidate_id")
        expected_id = f"{parent.program_id}::{id_prefix}-{ordinal:04d}"
        if (
            raw.get("schema") != CANDIDATE_SCHEMA
            or candidate_id != expected_id
            or raw.get("candidate_ordinal") != ordinal
            or candidate_id in ids
        ):
            raise OfflineWaveD6CandidatePanelV1Error(
                f"candidate manifest {ordinal} has invalid identity/order"
            )
        ids.add(candidate_id)
        try:
            program = searched_wave_program_from_dict_v1(raw.get("program"))
        except (SearchedWaveProgramV1Error, TypeError, ValueError) as error:
            raise OfflineWaveD6CandidatePanelV1Error(
                f"candidate {candidate_id!r} has an invalid program"
            ) from error
        if (
            program.program_id != candidate_id
            or program.parent_program_id != parent.program_id
            or not set(parent.source_refs).issubset(program.source_refs)
            or _D6_SOURCE not in program.source_refs
            or len(program.applied_edit_ids) > MAX_SUPPORTED_EDITS
        ):
            raise OfflineWaveD6CandidatePanelV1Error(
                f"candidate {candidate_id!r} does not preserve source provenance"
            )
        behavior = program.behavior_key()
        if raw.get("behavior_key") != behavior or behavior in behaviors:
            raise OfflineWaveD6CandidatePanelV1Error(
                "candidate executable behaviors must be unique"
            )
        behaviors.add(behavior)
        if any(step.at_or_after_ms > horizon for step in program.steps):
            raise OfflineWaveD6CandidatePanelV1Error(
                f"candidate {candidate_id!r} has a step after horizon"
            )
        candidate_payloads = {
            _action_signature(step)
            for step in program.steps
            if step.kind is SearchedWaveStepKindV1.ACTION
        }
        if not candidate_payloads.issubset(parent_payloads):
            raise OfflineWaveD6CandidatePanelV1Error(
                f"candidate {candidate_id!r} invents an action/target/guard"
            )
        if not all(
            _is_permutation(candidate, source)
            for candidate, source in zip(
                _tail_signature(program), _tail_signature(parent), strict=True
            )
        ):
            raise OfflineWaveD6CandidatePanelV1Error(
                f"candidate {candidate_id!r} invents or drops tail vocabulary"
            )
        transformation = raw.get("transformation")
        if (
            not isinstance(transformation, Mapping)
            or set(transformation) != transform_fields
            or not isinstance(transformation.get("structure_kind"), str)
        ):
            raise OfflineWaveD6CandidatePanelV1Error(
                f"candidate {candidate_id!r} transformation receipt is invalid"
            )
        expected_transformation = _transformation_receipt(
            parent, program, str(transformation["structure_kind"])
        )
        if dict(transformation) != expected_transformation:
            raise OfflineWaveD6CandidatePanelV1Error(
                f"candidate {candidate_id!r} transformation receipt differs"
            )
        if (
            str(transformation["structure_kind"]).startswith("REPEAT_ACTION")
            and _has_same_action_same_window_repeat(program)
        ):
            raise OfflineWaveD6CandidatePanelV1Error(
                f"candidate {candidate_id!r} repeats an action in the same window"
            )
        copied.append(dict(raw))

    expected_coverage = _coverage(parent, copied)
    if value.get("coverage_receipt") != expected_coverage:
        raise OfflineWaveD6CandidatePanelV1Error(
            "D6 coverage receipt is inconsistent"
        )
    if not expected_coverage["all_available_variation_covered"]:
        raise OfflineWaveD6CandidatePanelV1Error(
            "D6 panel lacks required whole-program variation"
        )
    return {
        "schema": SCHEMA,
        "horizon_ms": horizon,
        "candidate_budget": budget,
        "parent_program": parent.to_dict(),
        "parent_behavior_key": parent.behavior_key(),
        "manifests": copied,
        "coverage_receipt": expected_coverage,
        "contract": dict(_CONTRACT),
    }


__all__ = (
    "CANDIDATE_SCHEMA",
    "COVERAGE_SCHEMA",
    "DEFAULT_CANDIDATE_BUDGET",
    "MIN_CANDIDATE_BUDGET",
    "OfflineWaveD6CandidatePanelV1Error",
    "SCHEMA",
    "build_d6_single_wave_candidate_panel_v1",
    "validate_d6_single_wave_candidate_panel_v1",
)
