from dataclasses import replace

import pytest

from o2o_dps.causal_action_program_v1 import ProgramOriginV1
from o2o_dps.causal_guard_v1 import ObservableCausalGuardV1
from o2o_dps.offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, FragmentWaveProgramV1, GuardedActionV1, GuardedQueueV1,
)
from o2o_dps.offline_wave_feedback_fragment_runtime_v1 import (
    FragmentWaveProgramSessionV1, FragmentWaveRuntimeV1Error,
    build_fragment_wave_program_runtime_v1,
)
from o2o_dps.offline_wave_policy_v1 import OfflineWaveRuntimeBindingV1
from o2o_dps.policy_observation_causal_projection_v1 import CausalLiveStateProjectionV1
from o2o_dps.sim_bridge import ActionRef, AvailableAction
from o2o_dps.wave_action_schedule_v1 import QueueLaneOp


BT = ActionRef(spell_id=23894)
WW = ActionRef(spell_id=1680)
HS = ActionRef(spell_id=25286, tag=1)
BR = ActionRef(spell_id=2687)


def _fragment(action=BT, **fields):
    return FeedbackFragmentV1("fragment", gcd_rules=(GuardedActionV1(action),), **fields)


def _session(*fragments, tail=None):
    return FragmentWaveProgramSessionV1(FragmentWaveProgramV1("test", fragments,
        tail or _fragment(WW)), OfflineWaveRuntimeBindingV1("wave", ("Mob-A",), (10,)))


def _obs(ms, rage=50, queue=None, target_map=(10,), hp=100):
    return CausalLiveStateProjectionV1(state={
        "time_ms": ms, "target_index": target_map.index(10),
        "power": {"type": "rage", "current": rage, "maximum": 100},
        "precombat": {"active": False}, "swing_queue": queue or {"kind": "NONE", "status": "NONE"},
        "dynamic_target_semantics": {"targets": [
            {"target_index": i, "maximum_health": 100, "current_health": hp if native == 10 else 100,
             "attackable": True, "dead": False} for i, native in enumerate(target_map)]},
    }, policy_to_simulator_target_index=target_map, visibility_cutoff_ms=ms)


def _available(*actions, illegal=()):
    return tuple(AvailableAction(i, action, "test", action not in illegal, 0,
        action not in (HS, BR)) for i, action in enumerate(actions))


def _receipt(kind, action=None):
    return {"kind": kind, **({"action": action.to_wire()} if action else {}), "state_time_ms": 1}


def _accept(session, decision, kind="TERMINAL_GCD", action=None):
    session.record_last_execution_receipt_v1(decision,
        (_receipt(kind, action or decision.gcd_action or decision.queue_action),))


def test_accepted_gcd_is_only_progress_and_tail_cannot_preempt_fragment():
    session = _session(_fragment(max_elapsed_ms=8000))
    first = session(_obs(0), _available(BT, WW, illegal=(BT,)))
    assert first.gcd_action is None and first.wait_ms == 100
    _accept(session, first, "TERMINAL_WAIT")
    assert session.accepted_gcd_count == 0
    assert session.fragment_index == 0
    retry = session(_obs(100), _available(BT, WW))
    assert retry.gcd_action == BT
    session.record_last_execution_receipt_v1(retry, (_receipt("TERMINAL_GCD", WW),))
    assert session.accepted_gcd_count == 0
    final = session(_obs(200), _available(BT, WW))
    _accept(session, final)
    assert session.accepted_gcd_count == 1
    tail = session(_obs(201), _available(BT, WW))
    assert tail.gcd_action == WW and session.fragment_index == 1


def test_duplicate_gcd_rows_count_once_and_duplicate_callback_cannot_count():
    session = _session(_fragment(accepted_gcd_limit=2))
    decision = session(_obs(0), _available(BT, WW))
    row = _receipt("TERMINAL_GCD", BT)
    session.record_last_execution_receipt_v1(decision, (row, dict(row)))
    assert session.accepted_gcd_count == 1
    assert len(session.audit_events[-1]["accepted_actions"]) == 1
    with pytest.raises(FragmentWaveRuntimeV1Error, match="no pending"):
        session.record_last_execution_receipt_v1(decision, (row,))
    assert session.accepted_gcd_count == 1


def test_elapsed_expiry_uses_entry_time_not_offline_source_absolute_time():
    session = _session(_fragment(max_elapsed_ms=200))
    first = session(_obs(7000), _available(WW))
    _accept(session, first, "TERMINAL_WAIT")
    last = session(_obs(7199), _available(WW))
    assert last.gcd_action is None
    _accept(session, last, "TERMINAL_WAIT")
    tail = session(_obs(7200), _available(WW))
    assert tail.gcd_action == WW
    completed = [row for row in session.audit_events if row["kind"] == "FRAGMENT_COMPLETED"]
    assert completed[0]["reason"] == "LOCAL_ELAPSED_LIMIT"
    assert completed[0]["accepted_gcd_count"] == 0


def test_rage_reservation_wait_does_not_fill_ready_whirlwind():
    reserve = FeedbackFragmentV1("reserve", gcd_rules=(GuardedActionV1(BT,
        ObservableCausalGuardV1(rage_gte=30)),), max_elapsed_ms=2000)
    session = _session(reserve)
    wait = session(_obs(0, rage=25), _available(BT, WW))
    assert wait.gcd_action is None
    rejected = [row for row in session.audit_events if row["kind"] == "FRAGMENT_GUARD_REJECTED"]
    assert rejected[0]["failed_predicates"] == ["rage_gte"]
    assert rejected[0]["observed"]["rage"] == 25
    _accept(session, wait, "TERMINAL_WAIT")
    ready = session(_obs(100, rage=35), _available(BT, WW))
    assert ready.gcd_action == BT


def test_queue_acceptance_does_not_progress_and_same_queue_is_kept():
    fragment = replace(_fragment(), queue_rules=(GuardedQueueV1(HS),))
    session = _session(fragment)
    queue = session(_obs(0), _available(BT, HS, illegal=(BT,)))
    assert queue.queue_op is QueueLaneOp.SET
    _accept(session, queue, "QUEUE_SET")
    assert session.accepted_gcd_count == 0
    unchanged = session(_obs(1, queue={"kind": "HEROIC_STRIKE", "status": "PENDING"}),
        _available(BT, HS, illegal=(BT,)))
    assert unchanged.queue_op is QueueLaneOp.KEEP
    assert unchanged.gcd_action is None


def test_queue_cancel_precedes_reserved_gcd_then_recomputes():
    fragment = replace(_fragment(), queue_rules=(GuardedQueueV1(None),))
    session = _session(fragment)
    cancel = session(_obs(0, queue={"kind": "HEROIC_STRIKE", "status": "PENDING"}),
        _available(BT, HS))
    assert cancel.queue_op is QueueLaneOp.CANCEL and cancel.gcd_action is None
    _accept(session, cancel, "QUEUE_CANCEL")
    assert session.accepted_gcd_count == 0
    gcd = session(_obs(1), _available(BT, HS))
    assert gcd.queue_op is QueueLaneOp.KEEP and gcd.gcd_action == BT


def test_cancel_already_clear_is_confirmed_without_gcd_progress():
    session = _session(replace(_fragment(), queue_rules=(GuardedQueueV1(None),)))
    cancel = session(_obs(0, queue={"kind": "HEROIC_STRIKE", "status": "PENDING"}), _available(BT, HS))
    _accept(session, cancel, "QUEUE_CANCEL_ALREADY_CLEAR")
    assert session.audit_events[-1]["kind"] == "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED"
    assert session.accepted_gcd_count == 0
    assert session(_obs(1), _available(BT, HS)).gcd_action == BT


def test_one_gcd_fragment_executes_queue_first_then_fresh_legal_gcd():
    fragment = replace(_fragment(), queue_rules=(GuardedQueueV1(HS),))
    session = _session(fragment)
    queued = session(_obs(0), _available(BT, HS))
    assert queued.queue_op is QueueLaneOp.SET and queued.gcd_action is None
    _accept(session, queued, "QUEUE_SET")
    assert session.accepted_gcd_count == 0 and session.fragment_index == 0
    pending = {"kind": "HEROIC_STRIKE", "status": "PENDING"}
    # Native legality changed because of queue reservation: do not combine
    # the GCD selected from the old snapshot with the SET operation.
    blocked = session(_obs(1, queue=pending), _available(BT, HS, illegal=(BT,)))
    assert blocked.queue_op is QueueLaneOp.KEEP and blocked.gcd_action is None
    _accept(session, blocked, "TERMINAL_WAIT")
    gcd = session(_obs(100, queue=pending), _available(BT, HS))
    assert gcd.queue_op is QueueLaneOp.KEEP and gcd.gcd_action == BT
    _accept(session, gcd)
    assert session.accepted_gcd_count == 1
    tail = session(_obs(101, queue=pending), _available(BT, HS, WW))
    assert tail.gcd_action == WW and session.fragment_index == 1


def test_off_gcd_is_separate_and_once_per_fragment_occurrence():
    fragment = replace(_fragment(), off_gcd_once=(GuardedActionV1(BR),))
    session = _session(fragment, tail=replace(_fragment(WW), off_gcd_once=(GuardedActionV1(BR),)))
    off = session(_obs(0), _available(BR, BT, HS))
    assert off.gcd_action is None and off.queue_op is QueueLaneOp.KEEP
    assert off.optional_off_gcd_prefixes[0].action == BR
    _accept(session, off, "OPTIONAL_OFF_GCD_EXECUTED", BR)
    assert session.accepted_gcd_count == 0
    gcd = session(_obs(1), _available(BR, BT, WW))
    assert gcd.gcd_action == BT
    _accept(session, gcd)
    tail_off = session(_obs(2), _available(BR, BT, WW))
    assert tail_off.optional_off_gcd_prefixes[0].action == BR
    _accept(session, tail_off, "OPTIONAL_OFF_GCD_EXECUTED", BR)
    tail = session(_obs(3), _available(BR, BT, WW))
    assert tail.gcd_action == WW and not tail.optional_off_gcd_prefixes


def test_repeated_stance_dance_across_fragment_occurrences_is_not_suppressed():
    battle, berserker = ActionRef(spell_id=2457), ActionRef(spell_id=2458)
    fragments = tuple(replace(_fragment(), fragment_id=f"stance-{i}",
        off_gcd_once=(GuardedActionV1(stance),))
        for i, stance in enumerate((battle, berserker, battle)))
    session = _session(*fragments)
    for i, stance in enumerate((battle, berserker, battle)):
        off = session(_obs(i * 2), _available(battle, berserker, BT))
        assert off.optional_off_gcd_prefixes[0].action == stance
        _accept(session, off, "OPTIONAL_OFF_GCD_EXECUTED", stance)
        gcd = session(_obs(i * 2 + 1), _available(battle, berserker, BT))
        assert gcd.gcd_action == BT
        _accept(session, gcd)


def test_off_gcd_guard_is_retained_for_immediate_bridge_recheck():
    source_guard = ObservableCausalGuardV1(rage_lte=60, target_index=0, target_hp_pct_gte=50)
    fragment = replace(_fragment(), off_gcd_once=(GuardedActionV1(BR, source_guard),))
    session = _session(fragment)
    decision = session(_obs(0, target_map=(20, 10)), _available(BR, BT))
    actual_guard = decision.optional_off_gcd_prefixes[0].guard
    assert actual_guard.rage_lte == 60 and actual_guard.target_hp_pct_gte == 50
    assert actual_guard.target_index == 1 and actual_guard.action_ready == BR


def test_target_guard_remaps_local_wave_index_to_policy_compact_index():
    fragment = FeedbackFragmentV1("execute-check", gcd_rules=(GuardedActionV1(BT,
        ObservableCausalGuardV1(target_index=0, target_hp_pct_lte=20)),))
    session = _session(fragment)
    # Bound native target 10 occupies policy index 1 while another route target is visible.
    decision = session(_obs(0, target_map=(20, 10), hp=15), _available(BT))
    assert decision.gcd_action == BT and decision.target_index == 1


def test_tail_is_continuous_even_after_count_and_elapsed_limits():
    session = _session(tail=_fragment(max_elapsed_ms=1))
    first = session(_obs(0), _available(BT))
    _accept(session, first)
    second = session(_obs(5000), _available(BT))
    assert second.gcd_action == BT
    _accept(session, second)
    assert session.fragment_index == 0 and session.accepted_gcd_count == 2
    assert not any(row["kind"] == "FRAGMENT_COMPLETED" for row in session.audit_events)


def test_replaced_decision_and_rejected_attempt_do_not_commit_fragment():
    session = _session(_fragment())
    proposed = session(_obs(0), _available(BT))
    actual = replace(proposed, gcd_action=WW)
    session.record_last_execution_receipt_v1(actual, (_receipt("TERMINAL_GCD", WW),))
    assert session.accepted_gcd_count == 0
    retry = session(_obs(1), _available(BT))
    session.reject_last_execution_v1("native refusal")
    assert session.accepted_gcd_count == 0
    assert retry.gcd_action == BT


def test_binding_opens_fresh_independent_sessions():
    original = _session(_fragment())
    program, binding = build_fragment_wave_program_runtime_v1(original.program, original.runtime_binding)
    assert program.origin is ProgramOriginV1.SEARCHED_REACTIVE
    assert binding.open_session() is not binding.open_session()
    assert binding.source_policy_id == "test"


def test_false_entry_skips_all_lanes_and_selects_next_fragment_same_epoch():
    skipped = replace(_fragment(),
        entry_guard=ObservableCausalGuardV1(target_index=0, target_hp_pct_lte=20),
        queue_rules=(GuardedQueueV1(HS),), off_gcd_once=(GuardedActionV1(BR),))
    session = _session(skipped, _fragment(WW))
    decision = session(_obs(7000, hp=80), _available(BT, WW, HS, BR))
    assert decision.gcd_action == WW
    assert decision.queue_op is QueueLaneOp.KEEP and not decision.optional_off_gcd_prefixes
    assert session.fragment_index == 1 and session.accepted_gcd_count == 0
    event = next(row for row in session.audit_events if row["kind"] == "FRAGMENT_ENTRY_SKIPPED")
    assert event["failed_predicates"] == ["target_hp_pct_lte"]
    assert event["observed"]["target_hp_pct"] == 80
    assert event["state_time_ms"] == 7000
    _accept(session, decision)
    assert session.accepted_gcd_count == 1


def test_active_fragment_does_not_recheck_entry_after_resource_changes():
    guarded = _fragment(accepted_gcd_limit=2,
        entry_guard=ObservableCausalGuardV1(rage_gte=50))
    session = _session(guarded)
    first = session(_obs(0, rage=60), _available(BT, WW))
    _accept(session, first)
    second = session(_obs(1500, rage=30), _available(BT, WW))
    assert second.gcd_action == BT and session.fragment_index == 0
    assert not any(row["kind"] == "FRAGMENT_ENTRY_SKIPPED" for row in session.audit_events)


def test_exit_guard_preempts_queue_and_off_gcd_at_current_checkpoint():
    guarded = _fragment(accepted_gcd_limit=3,
        exit_guard=ObservableCausalGuardV1(target_index=0, target_hp_pct_lte=20),
        queue_rules=(GuardedQueueV1(HS, ObservableCausalGuardV1(rage_gte=70)),),
        off_gcd_once=(GuardedActionV1(BR),))
    session = _session(guarded, _fragment(WW))
    wait = session(_obs(0, hp=50), _available(BT, WW, illegal=(BT,)))
    _accept(session, wait, "TERMINAL_WAIT")
    next_decision = session(_obs(100, rage=90, hp=19), _available(BT, WW, HS, BR))
    assert next_decision.gcd_action == WW and session.fragment_index == 1
    assert next_decision.queue_op is QueueLaneOp.KEEP and not next_decision.optional_off_gcd_prefixes
    assert session.accepted_gcd_count == 0
    event = next(row for row in session.audit_events if row["kind"] == "FRAGMENT_EXIT_GUARD_SATISFIED")
    assert event["satisfied"] and event["observed"]["target_hp_pct"] == 19
    assert event["accepted_gcd_count"] == 0 and event["failed_predicates"] == []
    completed = next(row for row in session.audit_events if row["kind"] == "FRAGMENT_COMPLETED")
    assert completed["reason"] == "EXIT_GUARD"


def test_entry_action_ready_uses_native_legality_not_just_cooldown():
    guarded = _fragment(entry_guard=ObservableCausalGuardV1(action_ready=BT))
    session = _session(guarded)
    decision = session(_obs(0), _available(BT, WW, illegal=(BT,)))
    assert decision.gcd_action == WW and session.fragment_index == 1
    event = next(row for row in session.audit_events if row["kind"] == "FRAGMENT_ENTRY_SKIPPED")
    assert event["observed"] == {"action_ready_in_ms": 0, "action_legal": False}


def test_transition_target_guard_maps_source_wave_index_to_current_policy_index():
    guarded = _fragment(entry_guard=ObservableCausalGuardV1(target_index=0, target_hp_pct_lte=20))
    session = _session(guarded)
    decision = session(_obs(0, target_map=(20, 10), hp=18), _available(BT, WW))
    assert decision.gcd_action == BT and decision.target_index == 1
    assert session.fragment_index == 0


def test_tail_transition_guards_are_not_executed_and_cannot_end_suffix():
    tail = _fragment(entry_guard=ObservableCausalGuardV1(rage_gte=90),
        exit_guard=ObservableCausalGuardV1(rage_lte=80), max_elapsed_ms=1)
    session = _session(tail=tail)
    first = session(_obs(0, rage=50), _available(BT))
    _accept(session, first)
    second = session(_obs(5000, rage=50), _available(BT))
    assert second.gcd_action == BT and session.fragment_index == 0
    assert not any(row["kind"] in {"FRAGMENT_ENTRY_SKIPPED", "FRAGMENT_EXIT_GUARD_SATISFIED"}
                   for row in session.audit_events)
