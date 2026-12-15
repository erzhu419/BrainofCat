"""Frozen tail-order factorial around the D8 same-wave Fury donor guide.

The donor STARTs guide the explicit steps.  The 24 tail orders below are
counterfactual proposals, not actions observed in the Chronicle source.
"""

from __future__ import annotations

from dataclasses import replace
from itertools import permutations, product
from typing import Any

from .offline_wave_searched_program_v1 import (
    SearchedWaveGapBehaviorV1,
    SearchedWaveProgramV1,
)


SCHEMA = "offline_route_d9_factorial_panel/v1"
SEARCHED_COUNT = 26
GCD_ACTIONS = (
    "warrior.whirlwind",
    "warrior.bloodthirst",
    "warrior.execute",
)
CHARGE_ACTION = "warrior.charge"
QUEUE_ORDERS = (
    ("warrior.heroic_strike", "warrior.cleave"),
    ("warrior.cleave", "warrior.heroic_strike"),
)
BLOODRAGE_ACTION = "warrior.bloodrage"


class OfflineRouteD9FactorialPanelV1Error(ValueError):
    pass


def _manifest(program: SearchedWaveProgramV1) -> dict[str, Any]:
    return {
        "candidate_id": program.program_id,
        "behavior_key": program.behavior_key(),
        "role": "SEARCHED",
        "program": program.to_dict(),
    }


def _diagnostic(
    program: SearchedWaveProgramV1,
    *,
    candidate_id: str,
    parent_id: str,
    label: str,
) -> SearchedWaveProgramV1:
    return replace(
        program,
        program_id=candidate_id,
        parent_program_id=parent_id,
        source_refs=tuple(dict.fromkeys((*program.source_refs, label))),
    )


def build_d9_factorial_panel_v1(
    retention: SearchedWaveProgramV1,
    d8_tail_program: SearchedWaveProgramV1,
    d8_wait_program: SearchedWaveProgramV1,
) -> dict[str, Any]:
    """Return 24 tail variants plus exact D8 TAIL/WAIT diagnostic lanes."""

    if any(
        not isinstance(program, SearchedWaveProgramV1)
        for program in (retention, d8_tail_program, d8_wait_program)
    ):
        raise TypeError("D9 inputs must be searched wave programs")
    if not d8_tail_program.program_id.endswith("::d8-candidate-0008") or not (
        d8_wait_program.program_id.endswith("::d8-candidate-0007")
    ):
        raise OfflineRouteD9FactorialPanelV1Error(
            "D9 needs the exact D8 TAIL0008 and WAIT0007 candidates"
        )
    if (
        d8_tail_program.parent_program_id != retention.program_id
        or d8_wait_program.parent_program_id != retention.program_id
        or d8_tail_program.gap_behavior
        is not SearchedWaveGapBehaviorV1.TAIL_FILL_UNTIL_STEP
        or d8_wait_program.gap_behavior
        is not SearchedWaveGapBehaviorV1.WAIT_UNTIL_STEP
        or d8_tail_program.steps != d8_wait_program.steps
        or d8_tail_program.tail_gcd_priority != d8_wait_program.tail_gcd_priority
        or d8_tail_program.tail_queue_priority != d8_wait_program.tail_queue_priority
        or d8_tail_program.tail_off_gcd_once != d8_wait_program.tail_off_gcd_once
    ):
        raise OfflineRouteD9FactorialPanelV1Error(
            "D8 TAIL and WAIT must differ only in gap behavior"
        )
    available = {
        *(step.action_key for step in (*retention.steps, *d8_tail_program.steps)
          if step.action_key is not None),
        *retention.tail_gcd_priority,
        *d8_tail_program.tail_gcd_priority,
    }
    if not set((*GCD_ACTIONS, CHARGE_ACTION)) <= available:
        raise OfflineRouteD9FactorialPanelV1Error(
            "D9 GCD actions must already occur in the source guide or retention"
        )
    if not set(QUEUE_ORDERS[0]) <= set(d8_tail_program.tail_queue_priority):
        raise OfflineRouteD9FactorialPanelV1Error(
            "D8 donor queue tail must include Heroic Strike and Cleave"
        )
    if (
        not d8_tail_program.tail_off_gcd_once
        or d8_tail_program.tail_off_gcd_once[0] != BLOODRAGE_ACTION
        or BLOODRAGE_ACTION in retention.tail_off_gcd_once
    ):
        raise OfflineRouteD9FactorialPanelV1Error(
            "off-GCD axis needs donor Bloodrage first and retention without it"
        )

    prefix = f"{retention.program_id}::d9-candidate-"
    programs = [
        _diagnostic(
            d8_tail_program,
            candidate_id=f"{prefix}0000",
            parent_id=retention.program_id,
            label="D8_EXACT_TAIL_DIAGNOSTIC",
        ),
        _diagnostic(
            d8_wait_program,
            candidate_id=f"{prefix}0001",
            parent_id=retention.program_id,
            label="D8_EXACT_WAIT_DIAGNOSTIC",
        ),
    ]
    for gcd_order, queue_order, (off_label, off_order) in product(
        permutations(GCD_ACTIONS),
        QUEUE_ORDERS,
        (
            ("DONOR_BLOODRAGE_FIRST", d8_tail_program.tail_off_gcd_once),
            ("RETENTION_NO_BLOODRAGE", retention.tail_off_gcd_once),
        ),
    ):
        candidate_id = f"{prefix}{len(programs):04d}"
        programs.append(
            replace(
                d8_tail_program,
                program_id=candidate_id,
                parent_program_id=retention.program_id,
                source_refs=tuple(
                    dict.fromkeys(
                        (*d8_tail_program.source_refs, "D9_COUNTERFACTUAL_TAIL_ORDER")
                    )
                ),
                applied_edit_ids=(
                    "d9-gcd-" + "-".join(key.rsplit(".", 1)[1] for key in gcd_order),
                    "d9-queue-" + "-".join(key.rsplit(".", 1)[1] for key in queue_order),
                    "d9-off-" + off_label.lower(),
                ),
                tail_gcd_priority=(*gcd_order, CHARGE_ACTION),
                tail_queue_priority=queue_order,
                tail_off_gcd_once=off_order,
            )
        )
    if len(programs) != SEARCHED_COUNT:
        raise AssertionError("D9 factorial size differs")
    behaviors = [program.behavior_key() for program in (retention, *programs)]
    if len(set(behaviors)) != len(behaviors):
        raise OfflineRouteD9FactorialPanelV1Error(
            "D9 includes a duplicate behavior"
        )
    return {
        "schema": SCHEMA,
        "candidate_count": SEARCHED_COUNT,
        "manifests": [_manifest(program) for program in programs],
        "coverage": {
            "distinct_behavior_count_including_retention": len(behaviors),
            "exact_d8_diagnostic_count": 2,
            "counterfactual_tail_variant_count": 24,
            "gcd_order_count": 6,
            "queue_order_count": 2,
            "off_gcd_order_count": 2,
            "source_steps_preserved": True,
            "source_starts_are_guides_not_counterfactual_outcomes": True,
            "route_owned_actions_added": False,
        },
    }


__all__ = (
    "OfflineRouteD9FactorialPanelV1Error",
    "SEARCHED_COUNT",
    "build_d9_factorial_panel_v1",
)
