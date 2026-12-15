from o2o_dps.policy_observation_causal_projection_v1 import CausalLiveStateProjectionV1
from o2o_dps.sim_bridge import ActionRef, AvailableAction
from o2o_dps.wave_action_sequence_search_v1 import ReplayStatusV1, ScheduleReplayOutcomeV1
from scripts.development_offline_route_fragment_diagnostic_v1 import (
    build_remote_command_v1, project_decision_observation_v1, reduce_lane_diagnostic_v1,
)

BT = ActionRef(spell_id=23894)
HS = ActionRef(spell_id=25286, tag=1)


def _observation(at, hp=100):
    return CausalLiveStateProjectionV1({
        "time_ms": at, "power": {"current": 50}, "gcd_remaining_ms": 0,
        "swing_queue": {"status": "NONE", "kind": "NONE"},
        "dynamic_target_semantics": {"targets": [{"target_index": 0,
            "maximum_health": 100, "current_health": hp, "attackable": True, "dead": False}]},
        "remaining_ms": 99999, "future_damage_schedule": [99999],
    }, (3,), at)


def test_projector_keeps_only_current_causal_fields():
    row = project_decision_observation_v1(_observation(100), ())
    assert row["time_ms"] == 100
    assert row["targets"][0]["current_health"] == 100
    assert "remaining_ms" not in row and "future_damage_schedule" not in row


def test_waits_and_queue_sets_are_not_gcd_and_wait_duration_is_actual():
    observations = [(_observation(at, hp), (
        AvailableAction(0, BT, "BT", True, 0, True),
    )) for at, hp in ((50, 100), (100, 90), (125, 80), (650, 30))]
    outcome = ScheduleReplayOutcomeV1(1, ReplayStatusV1.COMPLETE, {"time_ms": 700}, receipts=(
        {"decision_index": 0, "kind": "TERMINAL_GCD", "action": BT.to_wire(), "state_time_ms": 50},
        {"decision_index": 1, "kind": "TERMINAL_WAIT", "wait_ms": 100, "state_time_ms": 125},
        {"decision_index": 2, "kind": "QUEUE_SET", "action": HS.to_wire(), "state_time_ms": 125},
        {"decision_index": 3, "kind": "TERMINAL_GCD", "action": BT.to_wire(), "state_time_ms": 650},
    ))
    selected = [{"kind": "ROUTE_DECISION_SELECTED", "proposal_index": i, "owner_kind": "WAVE_PROGRAM"}
        for i in range(4)]
    audit = [{"kind": "FRAGMENT_DECISION_SELECTED", "state_time_ms": at,
        "reason": "WAIT" if at == 100 else "ACTION", "fragment_index": 0}
        for at in (100, 125, 650)]
    reduced = reduce_lane_diagnostic_v1(endpoint={"actual_gate_unlock_ms": 100},
        outcome=outcome, observations=observations, route_audit=selected,
        wave_audits={"wave": audit}, candidate_damage_capture={"receipts": [{
            "time_ms": 500, "target_index": 3, "action": {"spell_id": 25286, "tag": 0},
            "applied_damage": 123.0, "outcome": "HIT", "status": "APPLIED", "execution_id": 1,
        }]},
        successor_wave_id="wave", successor_target_indexes=(3,))
    assert reduced["accepted_gcd_count"] == 1
    assert reduced["accepted_queue_set_count"] == 1
    assert reduced["wait_groups"][0]["requested_wait_ms"] == 100
    assert reduced["wait_groups"][0]["actual_wait_ms"] == 25
    assert list(reduced["wait_groups"][0]["ready_actions_ignored"].values()) == [1]
    assert [row["time_ms"] for row in reduced["observation_bins_500ms"]] == [100, 650]
    assert reduced["observation_bins_500ms"][0]["targets"][0]["current_health"] == 90
    assert reduced["native_damage_by_action"][0]["action"] == {"spell_id": 25286}
    assert reduced["native_damage_by_action"][0]["applied_damage"] == 123.0
    assert reduced["native_damage_events"][0]["offset_from_unlock_ms"] == 400


def test_deferred_native_wait_uses_next_observation_and_terminal_completion():
    observations = [(_observation(at, hp), ()) for at, hp in ((100, 90), (200, 70))]
    outcome = ScheduleReplayOutcomeV1(1, ReplayStatusV1.COMPLETE, {"time_ms": 300}, receipts=tuple(
        {"decision_index": i, "kind": "TERMINAL_WAIT", "wait_ms": 100, "state_time_ms": at}
        for i, at in enumerate((100, 200))))
    selected = [{"kind": "ROUTE_DECISION_SELECTED", "proposal_index": i, "owner_kind": "WAVE_PROGRAM"}
        for i in range(2)]
    audit = [{"kind": "FRAGMENT_DECISION_SELECTED", "state_time_ms": at,
        "reason": "NO_GUARDED_ACTION_READY", "fragment_index": i}
        for i, at in enumerate((100, 200))]
    reduced = reduce_lane_diagnostic_v1(endpoint={"actual_gate_unlock_ms": 100},
        outcome=outcome, observations=observations, route_audit=selected,
        wave_audits={"wave": audit}, candidate_damage_capture={"receipts": []},
        successor_wave_id="wave", successor_target_indexes=(3,))
    assert [row["actual_wait_ms"] for row in reduced["wait_groups"]] == [100, 100]
    assert reduced["accepted_gcd_count"] == 0
    assert [row["time_ms"] for row in reduced["wait_checkpoints"]] == [100, 200]
    assert [row["targets"][0]["current_health"] for row in reduced["wait_checkpoints"]] == [90, 70]


def test_command_uses_d10_bridge_frozen_inputs_and_heldout_seed():
    command = build_remote_command_v1(2026102593, "a" * 64)
    assert "--phase heldout" in command
    assert "--seed 2026102593" in command
    assert "--candidate-id d10-fragment-candidate-0042" in command
    assert "route-fresh-pull" in command
    assert "--seed-count" not in command
