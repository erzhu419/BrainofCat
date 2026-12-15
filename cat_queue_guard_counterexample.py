"""Isolated arithmetic check of two source-derived queue guards.

This is NOT a WoW simulation, a full policy conformance test, or an explanation
of the measured 0.701% deficit. It evaluates formulas read at repository commit
57c5cec514894f46fcb722ff3d5384ae02fa5bec under one explicitly specified state.

Sources:
 o2o_dps/fury_expert_adapters.py : CatFurySourceAdapter._queue_proposal
 o2o_dps/cat2new_fury_cat_gap_policy_v1.py : FuryCatGapControllerV1._queue_operation

Other search dimensions do not affect this state: one target, no existing queue,
HP >= 20%, BT and WW already ready. All guards are evaluated before a GCD action.
"""
from __future__ import annotations
import json
from itertools import product
from pathlib import Path


def check() -> dict:
    state = {
        "weapon_mode": "TWO_HAND", "nearby_enemies": 1,
        "target_health_pct": 50, "rage": 80,
        "bloodthirst_known": True, "bloodthirst_ready_in_s": 0,
        "whirlwind_ready_in_s": 0, "heroic_strike_cost": 15,
        "whirlwind_cost": 25, "queued_swing": "KEEP_NO_EXISTING_QUEUE",
        "cat_dynamic_queue": True, "cat_whirlwind_enabled": True,
    }
    cat_reserve = 15 + state["heroic_strike_cost"] + 30 + state["whirlwind_cost"]
    cat_queues = state["rage"] > cat_reserve
    comparisons = []
    for base, margin, window_ms in product(range(35, 76, 5), range(4, 17, 2), range(800, 1801, 200)):
        # Both CDs are zero, hence inside every candidate reserve window.
        reserve = max(base, 30 + state["heroic_strike_cost"], state["whirlwind_cost"] + state["heroic_strike_cost"])
        queues = state["rage"] >= reserve
        comparisons.append((base, margin, window_ms, reserve, queues))
    assert len(comparisons) == 378
    assert cat_reserve == 85 and not cat_queues
    assert all(row[4] for row in comparisons)
    return {
        "scope": "ISOLATED_FORMULA_CHECK_NOT_FULL_POLICY_OR_DPS_EXPERIMENT",
        "commit": "57c5cec514894f46fcb722ff3d5384ae02fa5bec",
        "state": state, "cat_reserve": cat_reserve,
        "cat_queues_heroic_strike": cat_queues,
        "candidate_relevant_axis_combinations": len(comparisons),
        "candidate_reserve_min": min(row[3] for row in comparisons),
        "candidate_reserve_max": max(row[3] for row in comparisons),
        "candidate_combinations_that_queue": sum(row[4] for row in comparisons),
        "interpretation": "The 13-axis controller cannot reproduce Cat's no-new-queue choice at this state. This does not establish which choice has greater return or how often the state occurs.",
    }


if __name__ == "__main__":
    result = check()
    output = Path(__file__).with_name("cat_queue_guard_counterexample.json")
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
