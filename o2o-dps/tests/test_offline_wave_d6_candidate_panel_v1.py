from __future__ import annotations

from copy import deepcopy
from collections import Counter, defaultdict
from dataclasses import replace
import inspect

import pytest

from o2o_dps.offline_wave_d6_candidate_panel_v1 import (
    DEFAULT_CANDIDATE_BUDGET,
    OfflineWaveD6CandidatePanelV1Error,
    build_d6_single_wave_candidate_panel_v1,
    validate_d6_single_wave_candidate_panel_v1,
)
from o2o_dps.offline_wave_policy_v1 import LANE_GCD, LANE_OFF_GCD, LANE_QUEUE
from o2o_dps.offline_wave_searched_program_v1 import (
    MAX_SUPPORTED_EDITS,
    SearchedWaveGapBehaviorV1,
    SearchedWaveProgramV1,
    SearchedWaveStepKindV1,
    SearchedWaveStepV1,
    SearchedWaveTargetKindV1,
    SearchedWaveTargetV1,
    searched_wave_program_from_dict_v1,
)
from o2o_dps.sim_bridge import ActionRef


HORIZON_MS = 4_800


def _action(
    ordinal: int,
    at_ms: int,
    key: str,
    action_ref: ActionRef,
    lane: str,
    *,
    self_target: bool = False,
) -> SearchedWaveStepV1:
    return SearchedWaveStepV1(
        step_id=f"source-step-{ordinal:04d}",
        kind=SearchedWaveStepKindV1.ACTION,
        at_or_after_ms=at_ms,
        max_lateness_ms=500,
        proposal_source="OFFLINE_POLICY_ACTION_GUIDE",
        action_key=key,
        action_ref=action_ref,
        lane=lane,
        target=SearchedWaveTargetV1(
            SearchedWaveTargetKindV1.SELF
            if self_target
            else SearchedWaveTargetKindV1.INDEX,
            None if self_target else 3,
        ),
    )


def _parent(*, maxed_edit_history: bool = False) -> SearchedWaveProgramV1:
    rows = (
        _action(0, 100, "warrior.charge", ActionRef(spell_id=11578), LANE_GCD),
        _action(
            1,
            900,
            "warrior.bloodrage",
            ActionRef(spell_id=2687),
            LANE_OFF_GCD,
            self_target=True,
        ),
        _action(
            2,
            1_400,
            "warrior.bloodthirst",
            ActionRef(spell_id=23894),
            LANE_GCD,
        ),
        _action(
            3,
            2_700,
            "warrior.heroic_strike",
            ActionRef(spell_id=25286, tag=1),
            LANE_QUEUE,
        ),
        _action(
            4,
            3_200,
            "warrior.whirlwind",
            ActionRef(spell_id=1680),
            LANE_GCD,
        ),
        _action(
            5,
            4_100,
            "warrior.execute",
            ActionRef(spell_id=20662),
            LANE_GCD,
        ),
    )
    return SearchedWaveProgramV1(
        program_id="pi-d-searched-base::wave-70",
        parent_program_id=None,
        source_refs=("chronicle.pi_d::wave-70", "stage5::full-wave-record"),
        applied_edit_ids=(
            tuple(f"prior-edit-{index}" for index in range(MAX_SUPPORTED_EDITS))
            if maxed_edit_history
            else ()
        ),
        gap_behavior=SearchedWaveGapBehaviorV1.TAIL_FILL_UNTIL_STEP,
        steps=rows,
        tail_gcd_priority=(
            "warrior.execute",
            "warrior.whirlwind",
            "warrior.bloodthirst",
        ),
        tail_queue_priority=("warrior.heroic_strike", "warrior.cleave"),
        tail_off_gcd_once=("warrior.bloodrage", "item.kiss_of_the_spider"),
    )


def _programs(panel: dict[str, object]) -> list[SearchedWaveProgramV1]:
    return [
        searched_wave_program_from_dict_v1(row["program"])
        for row in panel["manifests"]
    ]


def _recursive_keys(value: object):
    if isinstance(value, dict):
        for key, child in value.items():
            yield str(key).casefold().replace("-", "_")
            yield from _recursive_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from _recursive_keys(child)


def test_default_budget_is_exact_deterministic_and_behavior_unique() -> None:
    panel = build_d6_single_wave_candidate_panel_v1(
        _parent(), horizon_ms=HORIZON_MS
    )

    assert panel["candidate_budget"] == DEFAULT_CANDIDATE_BUDGET == 256
    assert len(panel["manifests"]) == 256
    assert len({row["candidate_id"] for row in panel["manifests"]}) == 256
    assert len({row["behavior_key"] for row in panel["manifests"]}) == 256
    assert panel == build_d6_single_wave_candidate_panel_v1(
        _parent(), horizon_ms=HORIZON_MS
    )
    assert validate_d6_single_wave_candidate_panel_v1(panel) == panel
    coverage = panel["coverage_receipt"]
    assert coverage["gap_behavior_candidate_counts"] == {
        "WAIT_UNTIL_STEP": 128,
        "TAIL_FILL_UNTIL_STEP": 128,
    }
    assert coverage["gap_behavior_candidate_fractions"] == {
        "WAIT_UNTIL_STEP": 0.5,
        "TAIL_FILL_UNTIL_STEP": 0.5,
    }
    assert coverage["gap_behavior_balance_max_count_difference"] == 0
    assert coverage["gap_behavior_stratification_satisfied"] is True


def test_panel_searches_sequence_count_order_time_lateness_and_lane_tails() -> None:
    parent = _parent()
    panel = build_d6_single_wave_candidate_panel_v1(
        parent, horizon_ms=HORIZON_MS
    )
    coverage = panel["coverage_receipt"]
    observed = coverage["variation_observed"]

    assert observed == {
        "action_count_changed": True,
        "action_order_changed": True,
        "action_timing_changed": True,
        "action_lateness_changed": True,
        "tail_order_changed": True,
        "gap_behavior_changed": True,
    }
    assert coverage["all_available_variation_covered"] is True
    assert {"DELETE_ACTION", "REPEAT_ACTION", "REORDER_ACTIONS"}.issubset(
        coverage["distinct_structure_kinds"]
    )

    transforms = [row["transformation"] for row in panel["manifests"]]
    assert any(row["action_count_changed"] for row in transforms)
    assert any(row["action_order_changed"] for row in transforms)
    assert any(row["action_timing_changed"] for row in transforms)
    assert any(row["action_lateness_changed"] for row in transforms)
    assert any(row["tail_order_changed"] for row in transforms)

    parent_sources = set(parent.source_refs)
    for program in _programs(panel):
        assert program.parent_program_id == parent.program_id
        assert parent_sources.issubset(program.source_refs)
        assert len(program.applied_edit_ids) == 1
        assert max(step.at_or_after_ms for step in program.steps) <= HORIZON_MS


def test_repeat_actions_use_distinct_later_windows_and_do_not_repeat_stances() -> None:
    parent = _parent()
    panel = build_d6_single_wave_candidate_panel_v1(
        parent, horizon_ms=HORIZON_MS
    )
    parent_counts = Counter(
        step.action_key
        for step in parent.steps
        if step.kind is SearchedWaveStepKindV1.ACTION
    )
    repeats = [
        row
        for row in panel["manifests"]
        if row["transformation"]["structure_kind"] == "REPEAT_ACTION"
    ]
    assert repeats
    for row in repeats:
        program = searched_wave_program_from_dict_v1(row["program"])
        windows = defaultdict(list)
        for step in program.steps:
            if step.kind is SearchedWaveStepKindV1.ACTION:
                windows[step.action_key].append(
                    (step.at_or_after_ms, step.max_lateness_ms)
                )
        repeated_keys = [
            key for key, values in windows.items() if len(values) > parent_counts[key]
        ]
        assert len(repeated_keys) == 1
        repeated_windows = windows[repeated_keys[0]]
        assert len(repeated_windows) == len(set(repeated_windows))

    stance_parent = replace(
        parent,
        steps=(
            replace(
                parent.steps[0],
                action_key="warrior.battle_stance",
                action_ref=ActionRef(spell_id=2457),
            ),
            *parent.steps[1:],
        ),
    )
    stance_panel = build_d6_single_wave_candidate_panel_v1(
        stance_parent, horizon_ms=HORIZON_MS
    )
    assert all(
        sum(
            step.action_key == "warrior.battle_stance"
            for step in program.steps
            if step.kind is SearchedWaveStepKindV1.ACTION
        )
        <= 1
        for program in _programs(stance_panel)
    )


def test_generator_has_no_seed_future_outcome_or_runtime_state_input() -> None:
    signature = inspect.signature(build_d6_single_wave_candidate_panel_v1)
    assert tuple(signature.parameters) == (
        "parent",
        "horizon_ms",
        "candidate_budget",
        "candidate_id_prefix",
    )
    panel = build_d6_single_wave_candidate_panel_v1(
        _parent(), horizon_ms=HORIZON_MS
    )
    forbidden = {
        "seed",
        "seed_id",
        "simulator_seed",
        "teammate_seed",
        "future_outcome",
        "future_state",
        "runtime_state",
    }
    assert not (set(_recursive_keys(panel)) & forbidden)
    assert panel["contract"]["future_outcome_or_state_input_allowed"] is False
    assert panel["contract"]["candidate_program_shared_by_all_seeds"] is True
    assert panel["contract"]["cat_fallback_allowed"] is False
    assert panel["coverage_receipt"][
        "future_outcome_or_state_fields_consumed"
    ] is False
    assert panel["coverage_receipt"][
        "seed_conditioned_candidate_fields_present"
    ] is False


def test_candidate_identity_prefix_can_distinguish_a_new_authority() -> None:
    panel = build_d6_single_wave_candidate_panel_v1(
        _parent(),
        horizon_ms=HORIZON_MS,
        candidate_budget=8,
        candidate_id_prefix="d7-candidate",
    )
    assert [row["candidate_id"] for row in panel["manifests"]] == [
        f"pi-d-searched-base::wave-70::d7-candidate-{ordinal:04d}"
        for ordinal in range(8)
    ]
    assert validate_d6_single_wave_candidate_panel_v1(panel) == panel


def test_direct_rebuild_does_not_inherit_the_eight_edit_materialization_limit() -> None:
    parent = _parent(maxed_edit_history=True)
    assert len(parent.applied_edit_ids) == MAX_SUPPORTED_EDITS

    panel = build_d6_single_wave_candidate_panel_v1(
        parent,
        horizon_ms=HORIZON_MS,
        candidate_budget=8,
    )
    assert len(panel["manifests"]) == 8
    assert panel["coverage_receipt"]["max_applied_edit_id_count"] == 1
    assert all(len(program.applied_edit_ids) == 1 for program in _programs(panel))


def test_minimal_valid_program_still_fulfills_an_exact_finite_budget() -> None:
    source = _parent()
    minimal = replace(
        source,
        program_id="minimal-stage5-guide",
        steps=(source.steps[0],),
        tail_gcd_priority=("warrior.charge",),
        tail_queue_priority=(),
        tail_off_gcd_once=(),
    )
    panel = build_d6_single_wave_candidate_panel_v1(
        minimal,
        horizon_ms=HORIZON_MS,
        candidate_budget=8,
    )

    assert len(panel["manifests"]) == 8
    assert len({row["behavior_key"] for row in panel["manifests"]}) == 8
    assert panel["coverage_receipt"]["action_reorder_available_from_source"] is False
    assert panel["coverage_receipt"]["tail_reorder_available_from_source"] is False
    assert panel["coverage_receipt"]["all_available_variation_covered"] is True
    assert panel["coverage_receipt"]["gap_behavior_candidate_counts"] == {
        "WAIT_UNTIL_STEP": 4,
        "TAIL_FILL_UNTIL_STEP": 4,
    }


def test_validator_rejects_duplicate_behavior_and_builder_rejects_late_source() -> None:
    panel = build_d6_single_wave_candidate_panel_v1(
        _parent(), horizon_ms=HORIZON_MS, candidate_budget=8
    )
    duplicate = deepcopy(panel)
    duplicate_program = deepcopy(duplicate["manifests"][0]["program"])
    duplicate_program["program_id"] = duplicate["manifests"][1]["candidate_id"]
    duplicate["manifests"][1]["program"] = duplicate_program
    duplicate["manifests"][1]["behavior_key"] = duplicate["manifests"][0][
        "behavior_key"
    ]
    with pytest.raises(
        OfflineWaveD6CandidatePanelV1Error,
        match="behaviors must be unique",
    ):
        validate_d6_single_wave_candidate_panel_v1(duplicate)

    late = _parent()
    late = replace(
        late,
        steps=(
            *late.steps[:-1],
            replace(late.steps[-1], at_or_after_ms=HORIZON_MS + 1),
        ),
    )
    with pytest.raises(
        OfflineWaveD6CandidatePanelV1Error,
        match="after horizon",
    ):
        build_d6_single_wave_candidate_panel_v1(late, horizon_ms=HORIZON_MS)


def test_validator_rejects_a_false_gap_stratification_receipt() -> None:
    panel = build_d6_single_wave_candidate_panel_v1(
        _parent(), horizon_ms=HORIZON_MS, candidate_budget=9
    )
    assert sorted(
        panel["coverage_receipt"]["gap_behavior_candidate_counts"].values()
    ) == [4, 5]
    assert panel["coverage_receipt"][
        "gap_behavior_balance_max_count_difference"
    ] == 1
    assert panel["coverage_receipt"]["gap_behavior_stratification_satisfied"] is True

    false_receipt = deepcopy(panel)
    false_receipt["coverage_receipt"]["gap_behavior_candidate_counts"] = {
        "WAIT_UNTIL_STEP": 1,
        "TAIL_FILL_UNTIL_STEP": 8,
    }
    with pytest.raises(
        OfflineWaveD6CandidatePanelV1Error,
        match="coverage receipt is inconsistent",
    ):
        validate_d6_single_wave_candidate_panel_v1(false_receipt)
