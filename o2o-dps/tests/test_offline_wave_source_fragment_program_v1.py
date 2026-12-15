from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from o2o_dps.causal_action_program_v1 import (
    OptionalOffGcdPrefixV1, ProgramDecisionV1, ProgramPrefixOperationKindV1 as Prefix,
    _execute_decision,
)
from o2o_dps.causal_guard_v1 import ObservableCausalGuardV1, SKIP_PLAN
from o2o_dps.offline_route_baseline_program_v1 import ImportedBaselineWaveProgramSessionV1
from o2o_dps.offline_route_execution_phenotype_v1 import (
    build_successor_execution_phenotype_v1,
)
from o2o_dps.offline_route_program_v1 import (
    FrozenResponsiveRouteCellV1, FrozenResponsiveRouteProgramV1,
    ResponsiveRouteProgramSessionV1, route_wave_behavior_key_v1,
    route_wave_program_from_dict_v1,
)
from o2o_dps.offline_wave_d2_panel_v1 import CAT, CONTRA_DEPLOYED, CONTRA_NEW
from o2o_dps.offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, GuardedActionV1, GuardedQueueV1,
)
from o2o_dps.offline_wave_policy_v1 import OfflineWaveRuntimeBindingV1
from o2o_dps.offline_wave_execution_trace_v1 import project_offline_wave_execution_trace_v1
from o2o_dps.offline_wave_source_fragment_program_v1 import (
    SourceFragmentBlockEntryV1, SourceFragmentWaveProgramSessionV1, SourceFragmentWaveProgramV1,
    source_fragment_wave_program_from_dict_v1,
)
from o2o_dps.sim_bridge import ActionRef, AvailableAction
from o2o_dps.wave_action_schedule_v1 import QueueLaneOp
from o2o_dps.wave_action_sequence_search_v1 import ReplayStatusV1, ScheduleReplayOutcomeV1
from test_offline_route_baseline_program_v1 import (
    _cat_inventory_fixture, _fixture, _item_action,
)


BT = ActionRef(spell_id=23894)
WW = ActionRef(spell_id=1680)
HS = ActionRef(spell_id=25286, tag=1)
CLEAVE = ActionRef(spell_id=20569, tag=1)
CREST = ActionRef(item_id=23041)
KISS = ActionRef(item_id=22954)
BERSERKER = ActionRef(spell_id=2458)


def _at(observation, ms, *, rage=80, queue=None):
    state = deepcopy(observation.state)
    state["time_ms"] = ms
    state["power"]["current"] = rage
    if queue is not None:
        state["swing_queue"] = queue
    return replace(observation, state=state, visibility_cutoff_ms=ms)


def _available(*refs, illegal=()):
    return tuple(AvailableAction(100 + index, ref, "test native action", ref not in illegal,
        0, ref not in (HS, CLEAVE, CREST, KISS, BERSERKER))
        for index, ref in enumerate(refs))


def _receipt(kind, action=None):
    return {"kind": kind, "state_time_ms": 1,
            **({"action": action.to_wire()} if action is not None else {})}


def _accept_all(session, decision):
    rows = []
    if decision.start_attack:
        rows.append(_receipt("START_ATTACK"))
    rows.extend(_receipt("OPTIONAL_OFF_GCD_EXECUTED", row.action)
                for row in decision.optional_off_gcd_prefixes)
    if decision.queue_op is QueueLaneOp.SET:
        rows.append(_receipt("QUEUE_SET", decision.queue_action))
    elif decision.queue_op is QueueLaneOp.CANCEL:
        rows.append(_receipt("QUEUE_CANCEL"))
    rows.append(_receipt("TERMINAL_GCD", decision.gcd_action)
                if decision.gcd_action is not None else _receipt("TERMINAL_WAIT"))
    session.record_last_execution_receipt_v1(decision, rows)


def _fragment(*, gcd=WW, queue=None, guard=None, **changes):
    return FeedbackFragmentV1("replace-block", gcd_rules=(GuardedActionV1(gcd, guard),),
        queue_rules=() if queue is None else (GuardedQueueV1(queue),),
        **changes)


def _wrapper(*fragments, baseline=CONTRA_NEW, owned=(), entries=()):
    source, wave, observation, _ = _fixture(baseline, owned=owned)
    program = SourceFragmentWaveProgramV1("wrapped-source", source, tuple(fragments),
        source_refs=("offline-player:block",), parent_program_id=source.program_id,
        block_entries=entries)
    return SourceFragmentWaveProgramSessionV1(program, wave), wave, observation


def _source_proposal(session, *, owned=False):
    """A full source macro with deliberately interleaved prefix operations."""
    refs = (CREST, KISS, BERSERKER) if owned else (CREST, BERSERKER)
    prefixes = tuple(OptionalOffGcdPrefixV1(ref, ObservableCausalGuardV1(
        action_ready=ref, target_index=0, target_attackable_is=True,
        false_semantics=SKIP_PLAN)) for ref in refs)
    order = (Prefix.SET_TARGET, Prefix.OPTIONAL_OFF_GCD, Prefix.START_ATTACK,
        Prefix.STOP_CAST, Prefix.QUEUE_SET,
        *(Prefix.OPTIONAL_OFF_GCD for _ in refs[1:]))

    def propose(_observation, _available_actions):
        session.source_session._source.last_gcd_action = "warrior.bloodthirst"
        controls = getattr(session.source_session._source, "_controls", None)
        if controls is not None:
            controls.autoattack_active = True
        return ProgramDecisionV1(target_index=0, start_attack=True, stop_cast=True,
            optional_off_gcd_prefixes=prefixes, queue_op=QueueLaneOp.SET,
            queue_action=HS, gcd_action=BT, prefix_order=order)

    return patch.object(session.source_session, "_source_call", side_effect=propose)


class _ReceiptBridge:
    """Execute the real decision sink against an already-selected target."""

    def __init__(self, observation, actions):
        self.observation, self.available = observation, actions
        self.state = deepcopy(observation.state)
        self.state["target_index"] = observation.simulator_target_index(
            observation.state["target_index"])
        self.calls = []

    def actions(self):
        return self.available

    def project(self, state, _actions):
        projected = deepcopy(state)
        projected["target_index"] = self.observation.policy_to_simulator_target_index.index(
            state["target_index"])
        return replace(self.observation, state=projected,
            visibility_cutoff_ms=state["time_ms"])

    def set_target(self, target_index):
        changed = self.state["target_index"] != target_index
        self.state["target_index"] = target_index
        self.calls.append("SET_TARGET")
        return SimpleNamespace(state=deepcopy(self.state), target_index=target_index, changed=changed)

    def start_attack(self):
        self.calls.append("START_ATTACK")
        return SimpleNamespace(state=deepcopy(self.state), accepted=True, consumes_decision=False)

    def stop_cast(self):
        self.calls.append("STOP_CAST")
        return SimpleNamespace(state=deepcopy(self.state), accepted=True, consumes_decision=False)

    def act(self, action, *, attempt_id=None):
        row = next(row for row in self.available if row.action == action)
        self.calls.append(action)
        if action in (HS, CLEAVE):
            self.state["swing_queue"] = {"status": "PENDING", "action": action.to_wire()}
        return SimpleNamespace(state=deepcopy(self.state), casted=True,
            consumes_decision=row.triggers_gcd)

    def wait(self, wait_ms):
        self.calls.append("WAIT")
        self.state["time_ms"] += wait_ms
        return deepcopy(self.state)


@pytest.mark.parametrize("baseline", (CAT, CONTRA_NEW, CONTRA_DEPLOYED))
def test_zero_fragment_is_exact_source_at_every_checkpoint_and_feedback(baseline):
    if baseline == CAT:
        source, wave, observation, actions = _cat_inventory_fixture()
    else:
        source, wave, observation, actions = _fixture(baseline)
    direct = ImportedBaselineWaveProgramSessionV1(source, runtime_binding=wave)
    wrapped = SourceFragmentWaveProgramSessionV1(
        SourceFragmentWaveProgramV1("zero-edit", source), wave)
    assert wrapped.fragment_session is None
    assert wrapped.program.behavior_key() == source.behavior_key()
    for index in range(6):
        current = _at(observation, 4000 + 100 * index)
        available = actions + (_item_action(legal=index != 1,
            ready_in_ms=119900 if index == 1 else 0),)
        expected = direct(current, available)
        actual = wrapped(current, available)
        assert actual == expected
        if index == 2:
            direct.reject_last_execution_v1("native rejected")
            wrapped.reject_last_execution_v1("native rejected")
        elif index == 1:
            direct.record_last_execution_receipt_v1(expected, ())
            wrapped.record_last_execution_receipt_v1(actual, ())
        else:
            _accept_all(direct, expected)
            _accept_all(wrapped, actual)
        assert wrapped.source_session._source.last_gcd_action == direct._source.last_gcd_action
        if baseline == CONTRA_DEPLOYED:
            assert vars(wrapped.source_session._source._source) == vars(direct._source._source)
        else:
            assert vars(wrapped.source_session._source._controls) == vars(direct._source._controls)
        assert wrapped.source_session.audit_events == direct.audit_events


@pytest.mark.parametrize("baseline", (CAT, CONTRA_NEW, CONTRA_DEPLOYED))
def test_source_prefix_order_and_target_survive_queue_and_gcd_replacement(baseline):
    session, _, observation = _wrapper(_fragment(queue=CLEAVE), baseline=baseline)
    actions = _available(BT, WW, HS, CLEAVE, CREST, BERSERKER)
    with _source_proposal(session):
        queue = session(_at(observation, 0), actions)
        assert queue.target_index == 1
        assert queue.start_attack and queue.stop_cast
        assert queue.queue_op is QueueLaneOp.SET and queue.queue_action == CLEAVE
        assert queue.gcd_action is None and queue.wait_ms == 1
        assert tuple(row.action for row in queue.optional_off_gcd_prefixes) == (CREST, BERSERKER)
        assert queue.prefix_order == (Prefix.SET_TARGET, Prefix.OPTIONAL_OFF_GCD,
            Prefix.START_ATTACK, Prefix.STOP_CAST, Prefix.QUEUE_SET, Prefix.OPTIONAL_OFF_GCD)
        assert all(row.guard.target_index == 1 for row in queue.optional_off_gcd_prefixes)
        _accept_all(session, queue)
        assert session.fragment_session.accepted_gcd_count == 0
        assert session.source_session._source.last_gcd_action == ""
        controls = getattr(session.source_session._source, "_controls", None)
        if controls is not None:
            assert controls.autoattack_active
        pending = {"kind": "CLEAVE", "status": "PENDING", "action": CLEAVE.to_wire()}
        gcd = session(_at(observation, 1, queue=pending), actions)
        assert gcd.gcd_action == WW and gcd.queue_op is QueueLaneOp.KEEP
        assert gcd.target_index == 1
        assert gcd.prefix_order == (Prefix.SET_TARGET, Prefix.OPTIONAL_OFF_GCD,
            Prefix.START_ATTACK, Prefix.STOP_CAST, Prefix.QUEUE_KEEP, Prefix.OPTIONAL_OFF_GCD)
        _accept_all(session, gcd)
        assert session.fragment_session.accepted_gcd_count == 1
        assert session.source_session._source.last_gcd_action == "warrior.whirlwind"
        restored = session(_at(observation, 2, queue=pending), actions)
        assert restored.gcd_action == BT and restored.queue_action == HS
        _accept_all(session, restored)
        assert session.source_session._source.last_gcd_action == "warrior.bloodthirst"
        outcomes = [row for row in session.audit_events
            if row["kind"] == "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED"]
        assert len(outcomes) == 3
        assert {row["owner_kind"] for row in outcomes[1]["accepted_actions"]} == {
            "SOURCE_PREFIX", "FRAGMENT_GCD"}
        assert all(row["target_index"] == 1 for row in outcomes[1]["accepted_actions"])


@pytest.mark.parametrize("baseline", (CAT, CONTRA_NEW, CONTRA_DEPLOYED))
@pytest.mark.parametrize("queue", (None, CLEAVE), ids=("gcd", "queue-and-wait"))
def test_source_wait_keep_target_replacement_emits_real_target_receipt_and_phenotype(baseline, queue):
    """A source WAIT must not leave newly accepted block actions unattributed."""
    session, _, observation = _wrapper(_fragment(queue=queue), baseline=baseline)
    observation = _at(observation, 100)
    actions = _available(WW, CLEAVE)
    # A no-action source WAIT legitimately leaves its existing target implicit.
    # This order also catches accidentally rearranging source control operations.
    source = ProgramDecisionV1(start_attack=True, stop_cast=True, wait_ms=100,
        prefix_order=(Prefix.STOP_CAST, Prefix.QUEUE_KEEP, Prefix.START_ATTACK))
    with patch.object(session.source_session, "_source_call", return_value=source):
        decision = session(observation, actions)
    queue_kind = Prefix.QUEUE_KEEP if queue is None else Prefix.QUEUE_SET
    assert decision.target_index == observation.state["target_index"] == 1
    assert decision.prefix_order == (
        Prefix.SET_TARGET, Prefix.STOP_CAST, queue_kind, Prefix.START_ATTACK)
    assert decision.gcd_action == (WW if queue is None else None)
    assert decision.queue_action == queue
    if queue is not None:
        assert decision.wait_ms == 1

    bridge = _ReceiptBridge(observation, actions)
    receipts = []
    final_state = _execute_decision(bridge, bridge.state, decision,
        decision_index=0, projector=bridge.project, receipts=receipts,
        result_bearing_action_refs=frozenset())
    # These receipts come from the production execution sink, not _accept_all.
    # Re-selecting an unchanged current target still supplies target provenance.
    assert receipts[0]["kind"] == "SET_TARGET"
    assert receipts[0]["policy_target_index"] == 1
    assert receipts[0]["simulator_target_index"] == 3
    assert receipts[0]["changed"] is False
    assert [row["kind"] for row in receipts] == [
        "SET_TARGET", "STOP_CAST", queue_kind.value, "START_ATTACK",
        "TERMINAL_GCD" if queue is None else "TERMINAL_WAIT"]
    session.record_last_execution_receipt_v1(decision, receipts)
    assert session.fragment_session.accepted_gcd_count == (1 if queue is None else 0)
    assert session.source_session._source.last_gcd_action == (
        "warrior.whirlwind" if queue is None else "")
    accepted = [row for row in session.audit_events
        if row["kind"] == "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED"][0]["accepted_actions"]
    assert len(accepted) == 1
    assert accepted[0]["target_index"] == 1
    assert accepted[0]["owner_kind"] == ("FRAGMENT_GCD" if queue is None else "FRAGMENT_QUEUE")

    proposal = {"kind": "IMPORTED_REACTIVE_INCUMBENT_SELECTED", "decision_index": 0,
        "state_time_ms": 100, "binding_id": "source-block-test",
        "source_policy_id": session.program.program_id}
    outcome = ScheduleReplayOutcomeV1(seed=17, status=ReplayStatusV1.COMPLETE,
        state=final_state, receipts=(proposal, *receipts))
    trace = project_offline_wave_execution_trace_v1(outcome)
    block = trace["blocks"][0]
    assert block["accepted_target"]["simulator_target_index"] == 3
    assert [row["lane"] for row in block["guide_actions"]] == [
        "gcd" if queue is None else "queue"]
    phenotype = build_successor_execution_phenotype_v1(outcome, session.audit_events,
        successor_unlock_ms=100)
    assert phenotype["status"] == "CAPTURED"
    assert phenotype["accepted_action_count"] == phenotype["accepted_explicit_action_count"] == 1
    assert phenotype["accepted_other_action_count"] == 0


def test_guarded_block_pure_wait_does_not_add_target_operation():
    """A block which accepts no action must retain source WAIT/control semantics."""
    session, _, observation = _wrapper(_fragment(guard=ObservableCausalGuardV1(rage_gte=90)))
    source = ProgramDecisionV1(start_attack=True, stop_cast=True, wait_ms=100,
        prefix_order=(Prefix.STOP_CAST, Prefix.QUEUE_KEEP, Prefix.START_ATTACK))
    with patch.object(session.source_session, "_source_call", return_value=source):
        decision = session(_at(observation, 0, rage=40), _available(WW))
    assert decision == source
    _accept_all(session, decision)
    assert session.fragment_session.accepted_gcd_count == 0


def test_guarded_fragment_wait_reserves_rage_instead_of_using_source_ready_gcd():
    session, _, observation = _wrapper(_fragment(guard=ObservableCausalGuardV1(rage_gte=90)))
    with _source_proposal(session):
        decision = session(_at(observation, 0, rage=40), _available(BT, WW, HS, CREST, BERSERKER))
        assert decision.gcd_action is None and decision.wait_ms == 100
        assert decision.queue_op is QueueLaneOp.KEEP
        assert decision.target_index == 1
        assert tuple(row.action for row in decision.optional_off_gcd_prefixes) == (CREST, BERSERKER)
        _accept_all(session, decision)
        assert session.fragment_session.accepted_gcd_count == 0
        assert session.source_session._source.last_gcd_action == ""


@pytest.mark.parametrize("baseline", (CAT, CONTRA_NEW, CONTRA_DEPLOYED))
def test_only_accepted_replacement_gcd_commits_progress_and_actual_source_history(baseline):
    session, _, observation = _wrapper(_fragment(accepted_gcd_limit=2), baseline=baseline)
    actions = _available(BT, WW, HS, CREST, BERSERKER)
    with _source_proposal(session):
        decision = session(_at(observation, 0), actions)
        session.reject_last_execution_v1("native refusal")
        assert session.fragment_session.accepted_gcd_count == 0
        assert session.source_session._source.last_gcd_action == ""
        decision = session(_at(observation, 1), actions)
        session.record_last_execution_receipt_v1(decision, ())
        assert session.fragment_session.accepted_gcd_count == 0
        assert session.source_session._source.last_gcd_action == ""
        decision = session(_at(observation, 2), actions)
        _accept_all(session, decision)
        assert session.fragment_session.accepted_gcd_count == 1
        assert session.source_session._source.last_gcd_action == "warrior.whirlwind"
        decision = session(_at(observation, 3), actions)
        session.reject_last_execution_v1("second attempt refused")
        assert session.fragment_session.accepted_gcd_count == 1
        assert session.source_session._source.last_gcd_action == "warrior.whirlwind"


def test_finite_block_expires_back_to_complete_source_not_partial_tail():
    session, _, observation = _wrapper(_fragment(max_elapsed_ms=200))
    actions = _available(BT, WW, HS, CREST, BERSERKER, illegal=(WW,))
    with _source_proposal(session):
        wait = session(_at(observation, 7000), actions)
        assert wait.gcd_action is None
        _accept_all(session, wait)
        restored = session(_at(observation, 7200), actions)
        assert restored.gcd_action == BT and restored.queue_action == HS
        assert tuple(row.action for row in restored.optional_off_gcd_prefixes) == (CREST, BERSERKER)


def test_route_owned_kiss_is_not_reintroduced_by_source_block_composition():
    session, _, observation = _wrapper(_fragment(), owned=(KISS,))
    assert KISS not in session.program.action_refs()
    with _source_proposal(session, owned=True):
        decision = session(_at(observation, 0), _available(BT, WW, HS, CREST, KISS, BERSERKER))
        assert tuple(row.action for row in decision.optional_off_gcd_prefixes) == (CREST, BERSERKER)
        assert decision.prefix_order.count(Prefix.OPTIONAL_OFF_GCD) == 2


def test_source_selected_target_wins_over_fragment_current_target_in_two_mob_wave():
    source, _, observation, _ = _fixture()
    guids = json.loads(source.adapter_authority_json)["native_target_guids"]
    wave = OfflineWaveRuntimeBindingV1("wave70", tuple(guids), (3, 4))
    state = deepcopy(observation.state)
    state["target_index"] = 2
    state["total_target_count"] = 3
    for name in ("dynamic_target_semantics", "dynamic_team_background"):
        rows = state[name]["targets"]
        second = deepcopy(rows[1])
        second["target_index"] = 2
        rows.append(second)
    observation = replace(observation, state=state, policy_to_simulator_target_index=(0, 3, 4))
    program = SourceFragmentWaveProgramV1("source-target-lock", source, (_fragment(),))
    session = SourceFragmentWaveProgramSessionV1(program, wave)
    with _source_proposal(session):
        decision = session(_at(observation, 0), _available(BT, WW, HS, CREST, BERSERKER))
        assert decision.target_index == 1 and decision.gcd_action == WW
        assert all(row.guard.target_index == 1 for row in decision.optional_off_gcd_prefixes)


def test_roundtrip_behavior_refs_and_route_child_session_are_connected():
    session, wave, observation = _wrapper(_fragment(queue=CLEAVE), owned=(KISS,))
    program = session.program
    assert source_fragment_wave_program_from_dict_v1(program.to_dict()) == program
    assert route_wave_program_from_dict_v1(program.to_dict()) == program
    assert route_wave_behavior_key_v1(program) == program.behavior_key()
    assert replace(program, program_id="renamed").behavior_key() == program.behavior_key()
    assert {BT, WW, HS, CLEAVE} <= set(program.action_refs())
    assert KISS not in program.action_refs()
    source = program.source_program
    guids = json.loads(source.adapter_authority_json)["native_target_guids"]
    predecessor = OfflineWaveRuntimeBindingV1("wave69", (guids[1],), (0,))
    successor = replace(wave, target_indexes=(1,))
    route = FrozenResponsiveRouteProgramV1("source-block-route", ("offline-player:block",),
        (FrozenResponsiveRouteCellV1("wave69", source, predecessor),
         FrozenResponsiveRouteCellV1(wave.runtime_wave_id, program, successor)), (KISS,))
    assert route_wave_program_from_dict_v1(route.to_dict()["cells"][1]["searched_program"]) == program
    route_session = ResponsiveRouteProgramSessionV1(route)
    assert isinstance(route_session.wave_sessions[1], SourceFragmentWaveProgramSessionV1)
    child = route_session.wave_sessions[1]
    with _source_proposal(child):
        decision = route_session(replace(_at(observation, 0), policy_to_simulator_target_index=(0, 1)),
            _available(BT, WW, HS, CLEAVE, CREST, BERSERKER))
        assert decision.queue_action == CLEAVE and decision.target_index == 1


def test_source_blocks_reject_off_gcd_donor_rules():
    source, _, _, _ = _fixture()
    donor = _fragment(off_gcd_once=(GuardedActionV1(CREST),))
    with pytest.raises(ValueError, match="GCD/queue"):
        SourceFragmentWaveProgramV1("no-donor-burst", source, (donor,))


def test_old_prefix_wire_and_behavior_are_exact_when_entries_are_empty():
    session, _, _ = _wrapper(_fragment())
    program = session.program
    expected = {"schema": "offline_wave_source_fragment_program/v1",
        "program_id": program.program_id, "source_program": program.source_program.to_dict(),
        "fragments": [fragment.to_dict() for fragment in program.fragments],
        "source_refs": list(program.source_refs), "parent_program_id": program.parent_program_id}
    assert program.to_dict() == expected
    assert program.behavior_key() == json.dumps({
        "source": json.loads(program.source_program.behavior_key()),
        "fragments": [fragment.behavior_dict() for fragment in program.fragments]},
        ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    assert source_fragment_wave_program_from_dict_v1({**expected, "block_entries": []}).to_dict() == expected


def test_scheduled_entry_roundtrip_and_behavior_include_activation_conditions():
    entry = SourceFragmentBlockEntryV1(2, ObservableCausalGuardV1(rage_gte=50))
    assert SourceFragmentBlockEntryV1.from_dict(entry.to_dict()) == entry
    session, _, _ = _wrapper(_fragment(), entries=(entry,))
    program = session.program
    assert program.to_dict()["block_entries"] == [entry.to_dict()]
    assert source_fragment_wave_program_from_dict_v1(program.to_dict()) == program
    assert route_wave_program_from_dict_v1(program.to_dict()) == program
    assert replace(program, program_id="renamed").behavior_key() == program.behavior_key()
    assert replace(program, block_entries=(SourceFragmentBlockEntryV1(3),)).behavior_key() != program.behavior_key()
    assert replace(program, block_entries=()).behavior_key() != program.behavior_key()


@pytest.mark.parametrize("value", (-1, True, 1.5))
def test_block_entry_rejects_invalid_accepted_count(value):
    with pytest.raises(ValueError, match="nonnegative integer"):
        SourceFragmentBlockEntryV1(value)


def test_block_entries_must_align_and_have_nondecreasing_counts():
    session, _, _ = _wrapper(_fragment())
    with pytest.raises(ValueError, match="align"):
        replace(session.program, block_entries=(SourceFragmentBlockEntryV1(), SourceFragmentBlockEntryV1()))
    with pytest.raises(ValueError, match="nondecreasing"):
        replace(session.program, fragments=(_fragment(), _fragment()),
            block_entries=(SourceFragmentBlockEntryV1(3), SourceFragmentBlockEntryV1(1)))


@pytest.mark.parametrize("baseline", (CAT, CONTRA_NEW, CONTRA_DEPLOYED))
def test_midwave_block_starts_only_after_two_actual_source_gcds(baseline):
    session, _, observation = _wrapper(_fragment(), baseline=baseline,
        entries=(SourceFragmentBlockEntryV1(2),))
    actions = _available(BT, WW, HS, CREST, BERSERKER)
    with _source_proposal(session):
        for index in range(2):
            decision = session(_at(observation, index), actions)
            assert decision.gcd_action == BT and decision.queue_action == HS
            assert session.fragment_session is None
            _accept_all(session, decision)
            assert session.accepted_gcd_count == session.source_accepted_gcd_count == index + 1
        block = session(_at(observation, 2), actions)
        assert block.gcd_action == WW and block.target_index == 1
        assert tuple(row.action for row in block.optional_off_gcd_prefixes) == (CREST, BERSERKER)
        assert block.prefix_order == (Prefix.SET_TARGET, Prefix.OPTIONAL_OFF_GCD,
            Prefix.START_ATTACK, Prefix.STOP_CAST, Prefix.QUEUE_KEEP, Prefix.OPTIONAL_OFF_GCD)
        _accept_all(session, block)
        assert session.accepted_gcd_count == 3 and session.source_accepted_gcd_count == 2
        restored = session(_at(observation, 3), actions)
        assert restored.gcd_action == BT and restored.queue_action == HS
        _accept_all(session, restored)
    activated = [row for row in session.audit_events if row["kind"] == "SOURCE_FRAGMENT_BLOCK_ACTIVATED"]
    assert len(activated) == 1
    assert activated[0]["accepted_gcd_count"] == activated[0]["source_accepted_gcd_count"] == 2
    assert activated[0]["fragment_index"] == 0 and activated[0]["state_time_ms"] == 2


def test_false_entry_guard_keeps_source_running_without_skipping_or_starting_timer():
    session, _, observation = _wrapper(_fragment(max_elapsed_ms=200), entries=(
        SourceFragmentBlockEntryV1(1, ObservableCausalGuardV1(rage_gte=90, false_semantics=SKIP_PLAN)),))
    actions = _available(BT, WW, HS, CREST, BERSERKER)
    with _source_proposal(session):
        for ms in (0, 1000, 5000):
            decision = session(_at(observation, ms, rage=40), actions)
            assert decision.gcd_action == BT
            _accept_all(session, decision)
            assert session.fragment_session is None
        waiting = session(_at(observation, 10_000, rage=90), _available(
            BT, WW, HS, CREST, BERSERKER, illegal=(WW,)))
        assert waiting.gcd_action is None
        assert session.fragment_session._fragment_started_at_ms == 10_000
        _accept_all(session, waiting)
        block = session(_at(observation, 10_100, rage=20), actions)
        # The entry guard is latched after activation; action rules own any
        # subsequent resource reservation and eligibility.
        assert block.gcd_action == WW
        _accept_all(session, block)
    assert not any(row["kind"] == "FRAGMENT_ENTRY_SKIPPED" for row in session.audit_events)
    activated = [row for row in session.audit_events if row["kind"] == "SOURCE_FRAGMENT_BLOCK_ACTIVATED"]
    assert len(activated) == 1 and activated[0]["accepted_gcd_count"] == 3


def test_existing_fragment_entry_guard_also_delays_scheduled_activation():
    session, _, observation = _wrapper(_fragment(entry_guard=ObservableCausalGuardV1(rage_gte=90)),
        entries=(SourceFragmentBlockEntryV1(),))
    actions = _available(BT, WW, HS, CREST, BERSERKER)
    with _source_proposal(session):
        decision = session(_at(observation, 0, rage=40), actions)
        assert decision.gcd_action == BT
        _accept_all(session, decision)
        decision = session(_at(observation, 10_000, rage=90), actions)
        assert decision.gcd_action == WW
        _accept_all(session, decision)
    assert not any(row["kind"] == "FRAGMENT_ENTRY_SKIPPED" for row in session.audit_events)


def test_rejected_queued_wait_and_replaced_proposals_do_not_activate_block():
    session, _, observation = _wrapper(_fragment(), entries=(SourceFragmentBlockEntryV1(1),))
    actions = _available(BT, WW, HS, CREST, BERSERKER)
    with _source_proposal(session):
        decision = session(_at(observation, 0), actions)
        session.reject_last_execution_v1("native rejected")
        decision = session(_at(observation, 1), actions)
        session.record_last_execution_receipt_v1(decision, ())
        decision = session(_at(observation, 2), actions)
        session.record_last_execution_receipt_v1(decision, (
            _receipt("QUEUE_SET", HS), _receipt("TERMINAL_WAIT")))
        decision = session(_at(observation, 3), actions)
        session.record_last_execution_receipt_v1(replace(decision, gcd_action=WW),
            (_receipt("TERMINAL_GCD", WW),))
        assert session.accepted_gcd_count == session.source_accepted_gcd_count == 0
        assert session.fragment_session is None
        decision = session(_at(observation, 4), actions)
        assert decision.gcd_action == BT
        _accept_all(session, decision)
        assert session.accepted_gcd_count == 1
        decision = session(_at(observation, 5), actions)
        assert decision.gcd_action == WW
        _accept_all(session, decision)


def test_two_blocks_resume_source_between_entries_and_keep_global_audit_indexes():
    first = replace(_fragment(), fragment_id="first-block")
    second = replace(_fragment(gcd=BT), fragment_id="second-block")
    session, _, observation = _wrapper(first, second,
        entries=(SourceFragmentBlockEntryV1(1), SourceFragmentBlockEntryV1(3)))
    actions = _available(BT, WW, HS, CREST, BERSERKER)
    with _source_proposal(session):
        decisions = []
        for index in range(5):
            decision = session(_at(observation, index), actions)
            decisions.append(decision.gcd_action)
            _accept_all(session, decision)
    assert decisions == [BT, WW, BT, BT, BT]
    outcomes = [row for row in session.audit_events
        if row["kind"] == "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED"]
    assert [row["fragment_index"] for row in outcomes] == [None, 0, None, 1, None]
    activated = [row for row in session.audit_events if row["kind"] == "SOURCE_FRAGMENT_BLOCK_ACTIVATED"]
    assert [row["fragment_index"] for row in activated] == [0, 1]
    assert [row["accepted_gcd_count"] for row in activated] == [1, 3]
    assert [row["source_accepted_gcd_count"] for row in activated] == [1, 2]
    children = [row for row in session.audit_events if row["kind"] == "FRAGMENT_DECISION_SELECTED"]
    assert [row["fragment_index"] for row in children] == [0, 1]
    assert session.accepted_gcd_count == 5 and session.source_accepted_gcd_count == 3


def test_scheduled_block_reserves_rage_only_after_activation():
    session, _, observation = _wrapper(_fragment(guard=ObservableCausalGuardV1(rage_gte=90)),
        entries=(SourceFragmentBlockEntryV1(1),))
    actions = _available(BT, WW, HS, CREST, BERSERKER)
    with _source_proposal(session):
        source = session(_at(observation, 0, rage=40), actions)
        assert source.gcd_action == BT
        _accept_all(session, source)
        waiting = session(_at(observation, 1, rage=40), actions)
        assert waiting.gcd_action is None and waiting.queue_action is None
        _accept_all(session, waiting)
        assert session.accepted_gcd_count == 1
        block = session(_at(observation, 2, rage=90), actions)
        assert block.gcd_action == WW
        _accept_all(session, block)
        assert session.accepted_gcd_count == 2


def test_entry_target_guard_uses_same_source_target_not_other_visible_mob():
    source, _, observation, _ = _fixture()
    guids = json.loads(source.adapter_authority_json)["native_target_guids"]
    wave = OfflineWaveRuntimeBindingV1("wave70", tuple(guids), (3, 4))
    state = deepcopy(observation.state)
    state["target_index"] = 2
    state["total_target_count"] = 3
    for name in ("dynamic_target_semantics", "dynamic_team_background"):
        second = deepcopy(state[name]["targets"][1])
        second["target_index"] = 2
        state[name]["targets"].append(second)
    for row in state["dynamic_target_semantics"]["targets"]:
        row["maximum_health"] = 1000
        row["current_health"] = 200 if row["target_index"] == 2 else 800
    observation = replace(observation, state=state, policy_to_simulator_target_index=(0, 3, 4))
    # Serialized target 1 refers to the other source-wave mob, but an entry
    # cannot activate on that mob or redirect the source's selected target.
    entry = SourceFragmentBlockEntryV1(0, ObservableCausalGuardV1(target_index=1,
        target_hp_pct_lte=30))
    session = SourceFragmentWaveProgramSessionV1(SourceFragmentWaveProgramV1(
        "same-target-entry", source, (_fragment(),), block_entries=(entry,)), wave)
    actions = _available(BT, WW, HS, CREST, BERSERKER)
    with _source_proposal(session):
        decision = session(_at(observation, 0), actions)
        assert decision.gcd_action == BT and decision.target_index == 1
        _accept_all(session, decision)
        state = deepcopy(observation.state)
        state["dynamic_target_semantics"]["targets"][1]["current_health"] = 250
        state["dynamic_target_semantics"]["targets"][2]["current_health"] = 1000
        decision = session(_at(replace(observation, state=state), 1), actions)
        assert decision.gcd_action == WW and decision.target_index == 1
        _accept_all(session, decision)


def test_entry_guard_wire_cannot_request_future_information():
    wire = SourceFragmentBlockEntryV1(1, ObservableCausalGuardV1(rage_gte=50)).to_dict()
    wire["guard"]["all_of"]["future_death_time"] = 12345
    with pytest.raises(ValueError):
        SourceFragmentBlockEntryV1.from_dict(wire)
