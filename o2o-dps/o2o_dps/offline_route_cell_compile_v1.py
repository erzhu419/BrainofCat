"""Compile adjacent independent wave programs into responsive route cells.

The compact route inventory is an admission aid only.  Runtime behavior is
compiled from the full Stage-5 wave record, whose strict-prefix transitions
preserve the observed player action sequence and target changes.  A frozen D5
candidate is restored from its searched-program wire; neither path opens a Cat
fallback.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from .offline_route_program_v1 import FrozenResponsiveRouteCellV1
from .offline_route_wave_inventory_v1 import (
    FOCAL_ACTIONS_OBSERVED,
    WAVE_SCHEMA as INVENTORY_WAVE_SCHEMA,
)
from .offline_team_wave_policy_v1 import (
    compile_offline_team_wave_feedback_policy_v1,
)
from .offline_wave_policy_v1 import (
    OfflineWaveFeedbackPolicyV1,
    OfflineWaveRuntimeBindingV1,
)
from .offline_wave_searched_program_v1 import (
    SearchedWaveProgramV1,
    searched_wave_program_from_dict_v1,
    searched_wave_program_from_offline_policy_v1,
)


JSONMap = dict[str, Any]
COMPILE_SCHEMA = "offline_route_cell_compile/v1"


class OfflineRouteCellCompileV1Error(ValueError):
    """A source record, frozen winner, or route binding is inconsistent."""


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise OfflineRouteCellCompileV1Error(f"{label} must be nonempty text")
    return value.strip()


def _indexes(values: Sequence[int], label: str) -> tuple[int, ...]:
    if isinstance(values, (str, bytes, bytearray)):
        raise TypeError(f"{label} must be a sequence of indexes")
    result = tuple(values)
    if (
        not result
        or any(
            isinstance(value, bool) or not isinstance(value, int) or value < 0
            for value in result
        )
        or len(set(result)) != len(result)
    ):
        raise OfflineRouteCellCompileV1Error(
            f"{label} must contain unique nonnegative indexes"
        )
    return result


def _mapping(value: object, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise OfflineRouteCellCompileV1Error(f"{label} must be an object")
    return value


def _inventory_action_signature(
    inventory_summary: Mapping[str, Any],
) -> tuple[tuple[int, str], ...]:
    rows = inventory_summary.get("focal_controllable_start_actions")
    if not isinstance(rows, list):
        raise OfflineRouteCellCompileV1Error(
            "inventory focal_controllable_start_actions must be an array"
        )
    result: list[tuple[int, str]] = []
    for index, value in enumerate(rows):
        row = _mapping(value, f"inventory action {index}")
        at_ms = row.get("at_ms")
        action_key = row.get("action_key")
        if (
            isinstance(at_ms, bool)
            or not isinstance(at_ms, int)
            or at_ms < 0
            or not isinstance(action_key, str)
            or not action_key
        ):
            raise OfflineRouteCellCompileV1Error(
                f"inventory action {index} lacks a causal time/action key"
            )
        result.append((at_ms, action_key))
    return tuple(result)


def _validate_inventory_summary_v1(
    inventory_summary: Mapping[str, Any],
    *,
    policy: OfflineWaveFeedbackPolicyV1,
    player_guid: str,
) -> None:
    """Cross-check a compact summary without injecting it into runtime state."""

    if inventory_summary.get("schema") != INVENTORY_WAVE_SCHEMA:
        raise OfflineRouteCellCompileV1Error(
            "inventory summary has an unsupported schema"
        )
    if inventory_summary.get("status") != FOCAL_ACTIONS_OBSERVED:
        raise OfflineRouteCellCompileV1Error(
            "inventory summary does not contain focal controllable actions"
        )
    if inventory_summary.get("wave_id") != policy.source_wave_id:
        raise OfflineRouteCellCompileV1Error(
            "inventory summary names a different wave"
        )
    if inventory_summary.get("instance_id") != policy.source_instance_id:
        raise OfflineRouteCellCompileV1Error(
            "inventory summary names a different instance"
        )
    focal = _mapping(inventory_summary.get("focal"), "inventory focal")
    requested = focal.get("requested_guid")
    if not isinstance(requested, str) or requested.casefold() != player_guid.casefold():
        raise OfflineRouteCellCompileV1Error(
            "inventory summary names a different focal player"
        )
    summary_signature = _inventory_action_signature(inventory_summary)
    policy_signature = tuple(
        (action.at_or_after_ms, action.action_key) for action in policy.actions
    )
    if summary_signature != policy_signature:
        raise OfflineRouteCellCompileV1Error(
            "inventory summary action sequence differs from the Stage-5 record"
        )


@dataclass(frozen=True)
class CompiledStage5RouteCellV1:
    """One independently executable Pi_D-derived searched route cell."""

    source_policy: OfflineWaveFeedbackPolicyV1
    searched_program: SearchedWaveProgramV1
    cell: FrozenResponsiveRouteCellV1
    inventory_summary_validated: bool

    def __post_init__(self) -> None:
        if not isinstance(self.source_policy, OfflineWaveFeedbackPolicyV1):
            raise TypeError("source_policy must be OfflineWaveFeedbackPolicyV1")
        if not isinstance(self.searched_program, SearchedWaveProgramV1):
            raise TypeError("searched_program must be SearchedWaveProgramV1")
        if not isinstance(self.cell, FrozenResponsiveRouteCellV1):
            raise TypeError("cell must be FrozenResponsiveRouteCellV1")
        if self.cell.searched_program != self.searched_program:
            raise OfflineRouteCellCompileV1Error(
                "route cell does not contain the compiled searched program"
            )
        if self.source_policy.source_wave_id != self.cell.wave_id:
            raise OfflineRouteCellCompileV1Error(
                "source policy and route cell name different waves"
            )

    def to_dict(self) -> JSONMap:
        return {
            "schema": COMPILE_SCHEMA,
            "kind": "STAGE5_PI_D_SEARCHED_BASE_ROUTE_CELL",
            "source_policy_id": self.source_policy.policy_id,
            "source_wave_id": self.source_policy.source_wave_id,
            "source_action_count": len(self.source_policy.actions),
            "inventory_summary_validated": self.inventory_summary_validated,
            "cell": self.cell.to_dict(),
            "contract": {
                "full_stage5_record_is_runtime_source": True,
                "inventory_summary_is_admission_only": True,
                "cat_fallback_allowed": False,
                "future_wave_fields_visible": False,
                "searched_base_is_seed_invariant": True,
            },
        }


@dataclass(frozen=True)
class CompiledAdjacentRouteCellsV1:
    """Frozen D5 winner followed by an independent next-wave searched base."""

    frozen_winner_id: str
    first_cell: FrozenResponsiveRouteCellV1
    next_wave: CompiledStage5RouteCellV1

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "frozen_winner_id",
            _text(self.frozen_winner_id, "frozen_winner_id"),
        )
        if not isinstance(self.first_cell, FrozenResponsiveRouteCellV1):
            raise TypeError("first_cell must be FrozenResponsiveRouteCellV1")
        if not isinstance(self.next_wave, CompiledStage5RouteCellV1):
            raise TypeError("next_wave must be CompiledStage5RouteCellV1")
        if self.first_cell.wave_id == self.next_wave.cell.wave_id:
            raise OfflineRouteCellCompileV1Error(
                "adjacent route cells must name different waves"
            )
        first_targets = frozenset(self.first_cell.runtime_binding.target_indexes)
        next_targets = frozenset(
            self.next_wave.cell.runtime_binding.target_indexes
        )
        if first_targets & next_targets:
            raise OfflineRouteCellCompileV1Error(
                "adjacent route cells must own disjoint target indexes"
            )

    @property
    def cells(self) -> tuple[FrozenResponsiveRouteCellV1, ...]:
        return (self.first_cell, self.next_wave.cell)

    def to_dict(self) -> JSONMap:
        return {
            "schema": COMPILE_SCHEMA,
            "kind": "D5_WINNER_PLUS_STAGE5_PI_D_ROUTE_CELLS",
            "frozen_winner_id": self.frozen_winner_id,
            "cells": [cell.to_dict() for cell in self.cells],
            "next_wave_compile": self.next_wave.to_dict(),
            "contract": {
                "one_independent_program_per_wave": True,
                "cat_fallback_allowed": False,
                "future_wave_fields_visible": False,
                "route_cells_are_seed_invariant": True,
            },
        }


def compile_stage5_pi_d_searched_route_cell_v1(
    team_wave_record: Mapping[str, Any],
    *,
    player_guid: str,
    build_segment_ref: str,
    runtime_target_indexes: Sequence[int],
    program_id: str | None = None,
    policy_id: str | None = None,
    encounter_name: str | None = None,
    expected_wave_id: str | None = None,
    inventory_summary: Mapping[str, Any] | None = None,
    action_max_lateness_ms: int = 500,
) -> CompiledStage5RouteCellV1:
    """Compile a full Stage-5 wave record into a no-fallback searched base."""

    player = _text(player_guid, "player_guid")
    indexes = _indexes(runtime_target_indexes, "runtime_target_indexes")
    policy = compile_offline_team_wave_feedback_policy_v1(
        team_wave_record,
        player_guid=player,
        build_segment_ref=_text(build_segment_ref, "build_segment_ref"),
        policy_id=policy_id,
        encounter_name=encounter_name,
    )
    if expected_wave_id is not None and policy.source_wave_id != _text(
        expected_wave_id, "expected_wave_id"
    ):
        raise OfflineRouteCellCompileV1Error(
            "Stage-5 record names a different wave than expected"
        )
    if len(indexes) != len(policy.source_target_guids):
        raise OfflineRouteCellCompileV1Error(
            "runtime target indexes do not match source target cardinality"
        )
    summary_validated = inventory_summary is not None
    if inventory_summary is not None:
        _validate_inventory_summary_v1(
            _mapping(inventory_summary, "inventory_summary"),
            policy=policy,
            player_guid=player,
        )
    searched = searched_wave_program_from_offline_policy_v1(
        policy,
        program_id=(
            _text(program_id, "program_id")
            if program_id is not None
            else f"pi-d-searched-base::{policy.source_wave_id}"
        ),
        action_max_lateness_ms=action_max_lateness_ms,
    )
    binding = OfflineWaveRuntimeBindingV1(
        runtime_wave_id=policy.source_wave_id,
        source_target_guids=policy.source_target_guids,
        target_indexes=indexes,
    )
    cell = FrozenResponsiveRouteCellV1(
        wave_id=policy.source_wave_id,
        searched_program=searched,
        runtime_binding=binding,
    )
    return CompiledStage5RouteCellV1(
        source_policy=policy,
        searched_program=searched,
        cell=cell,
        inventory_summary_validated=summary_validated,
    )


def compile_frozen_d5_winner_route_cell_v1(
    frozen_winner_wire: Mapping[str, Any],
    *,
    runtime_binding: OfflineWaveRuntimeBindingV1,
    expected_candidate_id: str | None = None,
) -> tuple[str, FrozenResponsiveRouteCellV1]:
    """Restore one frozen D5 winner as a route cell, without any resolver."""

    winner = _mapping(frozen_winner_wire, "frozen_winner_wire")
    candidate_id = _text(winner.get("candidate_id"), "candidate_id")
    if expected_candidate_id is not None and candidate_id != _text(
        expected_candidate_id, "expected_candidate_id"
    ):
        raise OfflineRouteCellCompileV1Error(
            "frozen D5 winner has an unexpected candidate ID"
        )
    program = searched_wave_program_from_dict_v1(
        _mapping(winner.get("program"), "frozen winner program")
    )
    if program.program_id != candidate_id:
        raise OfflineRouteCellCompileV1Error(
            "frozen candidate ID differs from its searched program ID"
        )
    behavior_key = winner.get("behavior_key")
    if not isinstance(behavior_key, str) or behavior_key != program.behavior_key():
        raise OfflineRouteCellCompileV1Error(
            "frozen D5 behavior key differs from its searched program"
        )
    if not any(
        source_ref.endswith(runtime_binding.runtime_wave_id)
        for source_ref in program.source_refs
    ):
        raise OfflineRouteCellCompileV1Error(
            "frozen D5 winner provenance does not name the bound wave"
        )
    return candidate_id, FrozenResponsiveRouteCellV1(
        wave_id=runtime_binding.runtime_wave_id,
        searched_program=program,
        runtime_binding=runtime_binding,
    )


def compile_d5_plus_stage5_route_cells_v1(
    frozen_winner_wire: Mapping[str, Any],
    *,
    d5_runtime_binding: OfflineWaveRuntimeBindingV1,
    next_team_wave_record: Mapping[str, Any],
    next_player_guid: str,
    next_build_segment_ref: str,
    next_runtime_target_indexes: Sequence[int],
    expected_d5_candidate_id: str | None = None,
    next_program_id: str | None = None,
    next_policy_id: str | None = None,
    next_encounter_name: str | None = None,
    expected_next_wave_id: str | None = None,
    next_inventory_summary: Mapping[str, Any] | None = None,
    action_max_lateness_ms: int = 500,
) -> CompiledAdjacentRouteCellsV1:
    """Compile the D5 wave and its adjacent Stage-5 wave into route inputs."""

    winner_id, first_cell = compile_frozen_d5_winner_route_cell_v1(
        frozen_winner_wire,
        runtime_binding=d5_runtime_binding,
        expected_candidate_id=expected_d5_candidate_id,
    )
    next_wave = compile_stage5_pi_d_searched_route_cell_v1(
        next_team_wave_record,
        player_guid=next_player_guid,
        build_segment_ref=next_build_segment_ref,
        runtime_target_indexes=next_runtime_target_indexes,
        program_id=next_program_id,
        policy_id=next_policy_id,
        encounter_name=next_encounter_name,
        expected_wave_id=expected_next_wave_id,
        inventory_summary=next_inventory_summary,
        action_max_lateness_ms=action_max_lateness_ms,
    )
    return CompiledAdjacentRouteCellsV1(
        frozen_winner_id=winner_id,
        first_cell=first_cell,
        next_wave=next_wave,
    )


__all__ = (
    "COMPILE_SCHEMA",
    "CompiledAdjacentRouteCellsV1",
    "CompiledStage5RouteCellV1",
    "OfflineRouteCellCompileV1Error",
    "compile_d5_plus_stage5_route_cells_v1",
    "compile_frozen_d5_winner_route_cell_v1",
    "compile_stage5_pi_d_searched_route_cell_v1",
)
