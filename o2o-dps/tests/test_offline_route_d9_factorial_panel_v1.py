from dataclasses import replace
from itertools import permutations, product

import pytest

from o2o_dps.offline_route_d9_factorial_panel_v1 import (
    OfflineRouteD9FactorialPanelV1Error,
    build_d9_factorial_panel_v1,
)
from o2o_dps.offline_wave_searched_program_v1 import (
    SearchedWaveGapBehaviorV1,
    SearchedWaveProgramV1,
    SearchedWaveStepKindV1,
    SearchedWaveStepV1,
    SearchedWaveTargetKindV1,
    SearchedWaveTargetV1,
    searched_wave_program_from_dict_v1,
)
from o2o_dps.sim_bridge import ActionRef


def _step(step_id, at_ms, key, spell_id, lane):
    return SearchedWaveStepV1(
        step_id=step_id,
        kind=SearchedWaveStepKindV1.ACTION,
        at_or_after_ms=at_ms,
        max_lateness_ms=500,
        proposal_source="CHRONICLE_OTHER_FURY_START_GUIDE",
        action_key=key,
        action_ref=ActionRef(spell_id=spell_id),
        lane=lane,
        target=SearchedWaveTargetV1(SearchedWaveTargetKindV1.CURRENT),
    )


def _inputs():
    retention = SearchedWaveProgramV1(
        program_id="d900-wave70-retention",
        parent_program_id=None,
        source_refs=("retention-source",),
        applied_edit_ids=(),
        gap_behavior=SearchedWaveGapBehaviorV1.TAIL_FILL_UNTIL_STEP,
        steps=(
            _step("ret-bt", 900, "warrior.bloodthirst", 23894, "gcd"),
            _step("ret-charge", 1200, "warrior.charge", 11578, "gcd"),
        ),
        tail_gcd_priority=("warrior.charge", "warrior.bloodthirst", "warrior.execute"),
        tail_queue_priority=("warrior.heroic_strike",),
        tail_off_gcd_once=("warrior.battle_stance", "warrior.berserker_stance"),
    )
    donor_steps = (
        _step("donor-ww", 2344, "warrior.whirlwind", 1680, "gcd"),
        _step("donor-br", 4797, "warrior.bloodrage", 2687, "off_gcd"),
        _step("donor-cleave", 5359, "warrior.cleave", 11608, "queue"),
        _step("donor-exec", 6094, "warrior.execute", 20662, "gcd"),
    )
    wait = SearchedWaveProgramV1(
        program_id=retention.program_id + "::d8-candidate-0007",
        parent_program_id=retention.program_id,
        source_refs=("chronicle:wave-70:donor",),
        applied_edit_ids=("d8-source-time-wait",),
        gap_behavior=SearchedWaveGapBehaviorV1.WAIT_UNTIL_STEP,
        steps=donor_steps,
        tail_gcd_priority=(
            "warrior.whirlwind",
            "warrior.execute",
            "warrior.charge",
            "warrior.bloodthirst",
        ),
        tail_queue_priority=("warrior.cleave", "warrior.heroic_strike"),
        tail_off_gcd_once=(
            "warrior.bloodrage",
            "warrior.battle_stance",
            "warrior.berserker_stance",
        ),
    )
    tail = replace(
        wait,
        program_id=retention.program_id + "::d8-candidate-0008",
        gap_behavior=SearchedWaveGapBehaviorV1.TAIL_FILL_UNTIL_STEP,
        applied_edit_ids=("d8-source-time-tail",),
    )
    return retention, tail, wait


def _programs(panel):
    return [
        searched_wave_program_from_dict_v1(row["program"])
        for row in panel["manifests"]
    ]


def test_d9_factorial_covers_24_distinct_tail_combinations_and_exact_diagnostics():
    retention, tail, wait = _inputs()
    panel = build_d9_factorial_panel_v1(retention, tail, wait)
    programs = _programs(panel)
    assert panel["candidate_count"] == 26
    assert len(programs) == 26
    assert panel["coverage"]["distinct_behavior_count_including_retention"] == 27
    assert programs[0].behavior_key() == tail.behavior_key()
    assert programs[1].behavior_key() == wait.behavior_key()
    assert all(program.steps == tail.steps for program in programs)
    assert all(
        program.gap_behavior is SearchedWaveGapBehaviorV1.TAIL_FILL_UNTIL_STEP
        for program in programs[2:]
    )
    actual = {
        (
            program.tail_gcd_priority,
            program.tail_queue_priority,
            program.tail_off_gcd_once,
        )
        for program in programs[2:]
    }
    expected = {
        (gcd + ("warrior.charge",), queue, off)
        for gcd, queue, off in product(
            permutations(
                ("warrior.whirlwind", "warrior.bloodthirst", "warrior.execute")
            ),
            (
                ("warrior.heroic_strike", "warrior.cleave"),
                ("warrior.cleave", "warrior.heroic_strike"),
            ),
            (tail.tail_off_gcd_once, retention.tail_off_gcd_once),
        )
    }
    assert actual == expected
    assert len({program.behavior_key() for program in (retention, *programs)}) == 27


def test_d9_adds_no_route_owned_action_and_preserves_donor_step_timing():
    retention, tail, wait = _inputs()
    programs = _programs(build_d9_factorial_panel_v1(retention, tail, wait))
    source_actions = {
        *(step.action_key for step in (*retention.steps, *tail.steps)),
        *retention.tail_gcd_priority,
        *retention.tail_queue_priority,
        *retention.tail_off_gcd_once,
        *tail.tail_gcd_priority,
        *tail.tail_queue_priority,
        *tail.tail_off_gcd_once,
    }
    for program in programs:
        assert program.steps == tail.steps
        assert {
            *program.tail_gcd_priority,
            *program.tail_queue_priority,
            *program.tail_off_gcd_once,
        } <= source_actions
        assert all(
            step.at_or_after_ms == original.at_or_after_ms
            and step.action_ref == original.action_ref
            and step.target == original.target
            for step, original in zip(program.steps, tail.steps)
        )


def test_d9_rejects_duplicate_retention_behavior():
    retention, tail, wait = _inputs()
    duplicated = replace(
        retention,
        steps=tail.steps,
        tail_gcd_priority=(
            "warrior.whirlwind",
            "warrior.bloodthirst",
            "warrior.execute",
            "warrior.charge",
        ),
        tail_queue_priority=("warrior.heroic_strike", "warrior.cleave"),
    )
    with pytest.raises(OfflineRouteD9FactorialPanelV1Error, match="duplicate behavior"):
        build_d9_factorial_panel_v1(duplicated, tail, wait)


def test_d9_requires_matching_d8_diagnostic_steps():
    retention, tail, wait = _inputs()
    changed_wait = replace(wait, steps=(replace(wait.steps[0], at_or_after_ms=2000), *wait.steps[1:]))
    with pytest.raises(OfflineRouteD9FactorialPanelV1Error, match="differ only"):
        build_d9_factorial_panel_v1(retention, tail, changed_wait)
