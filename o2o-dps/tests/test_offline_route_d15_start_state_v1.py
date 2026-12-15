from copy import deepcopy

import pytest

from o2o_dps.offline_route_d15_start_state_v1 import (
    capture_d15_native_carried_start_state_v1, d15_controlled_start_state_v1,
    d15_historical_start_state_evidence_v1,
)
from o2o_dps.sim_bridge import ActionRef, AvailableAction
from o2o_dps.sim_bridge_dynamic_v5 import CooldownCheckpointV1, PlayerCheckpointError, PlayerStateCheckpointV1
from o2o_dps.historical_fury_source_bound_prefix_checkpoint_v1 import compile_checkpoint_row
from tests.test_brainofcat_shadow_checkpoint_v1 import _base
from tests.test_historical_fury_source_bound_prefix_checkpoint_v1 import _evidence, _coverage


def _checkpoint(*, rage=0, gcd=0, mh=500, oh=900, bt=0):
    return PlayerStateCheckpointV1(rage, "BERSERKER", gcd,
        (CooldownCheckpointV1(23894, bt),), mh, oh, "NONE")


@pytest.mark.parametrize("checkpoint", [_checkpoint(), _checkpoint(rage=35, gcd=700, mh=900, oh=400, bt=1200)])
def test_explicit_start_profiles_preserve_every_supported_input_without_historical_claim(checkpoint):
    buffs = {"battleShout": "TristateEffectRegular"}
    result = d15_controlled_start_state_v1(checkpoint, profile_id="controlled", raid_buff_context=buffs)
    assert result["player_state"] == checkpoint.to_wire()
    fields = result["fields"]
    assert fields["player.rage_current"]["value"] == checkpoint.rage_current
    assert fields["timers.gcd_remaining_ms"]["value"] == checkpoint.gcd_remaining_ms
    assert fields["timers.cooldowns_remaining_ms"]["value"][0]["remaining_ms"] == checkpoint.cooldowns[0].remaining_ms
    assert fields["timers.main_hand_swing_remaining_ms"]["value"] == checkpoint.mh_swing_remaining_ms
    assert fields["timers.off_hand_swing_remaining_ms"]["value"] == checkpoint.oh_swing_remaining_ms
    assert all(field["quality"] == "CONTROLLED_INPUT" for field in fields.values())
    assert fields["player.self_auras_and_procs"]["scope"] == "EXPLICIT_EMPTY_RESTORE_PAYLOAD"
    assert result["historical_state_observed"] is False
    result["raid_buff_context"]["value"].clear()
    assert buffs == {"battleShout": "TristateEffectRegular"}


@pytest.mark.parametrize("change", [{"queued_next_swing": "CLEAVE"},
    {"self_auras_and_procs": ({"spell_id": 12970},)},
    {"candidate_owned_debuffs": ({"spell_id": 11597},)},
])
def test_nonrestorable_actual_queue_or_proc_is_not_silently_dropped(change):
    values = {"rage_current": 35, "stance": "BERSERKER", "gcd_remaining_ms": 700,
              "cooldowns": (), "mh_swing_remaining_ms": 900, "oh_swing_remaining_ms": 400,
              "queued_next_swing": "NONE", **change}
    with pytest.raises(PlayerCheckpointError):
        d15_controlled_start_state_v1(PlayerStateCheckpointV1(**values), profile_id="unsupported", raid_buff_context={})


def _carried(*, time=25906, status="UNLOCK_APPLIED"):
    return {"time_ms": time, "power": {"type": "rage", "current": 47.5},
        "stance": "BERSERKER", "gcd_remaining_ms": 700,
        "mh_swing_remaining_ms": 350, "oh_swing_remaining_ms": 650,
        "swing_queue": {"kind": "CLEAVE", "status": "ACTIVE"},
        "autoattack_active": True, "current_cast": None,
        "auras": [{"action": {"spell_id": 25289}, "label": "Battle Shout", "remaining_ms": -1, "stacks": 0},
                  {"action": {"spell_id": 12970}, "label": "Flurry", "remaining_ms": 1500, "stacks": 2}],
        "target_auras": [{"action": {"spell_id": 11597}, "label": "Sunder Armor", "remaining_ms": 10000, "stacks": 5}],
        "target_index": 3, "target_health_known": True, "target_health_max": 20000, "target_health": 17000,
        "route_death_gates": {"environment_generation": 7, "gates": [
            {"gate_index": 0, "status": status, "unlock_at_ms": 25906, "unlock_target_indexes": [3]}]}}


def test_69_to_70_observable_native_carry_keeps_rage_queue_proc_and_timers_not_reset_to_100():
    state = _carried()
    original = deepcopy(state)
    actions = (AvailableAction(0, ActionRef(spell_id=23894), "Bloodthirst", False, 1200, True,
                               cooldown_duration_ms=6000),)
    result = capture_d15_native_carried_start_state_v1(state, actions, wave_id="wave70", gate_index=0)
    fields = result["fields"]
    assert result["environment_generation"] == 7
    assert result["boundary"] == {"gate_index": 0, "observed_at_ms": 25906, "unlock_at_ms": 25906,
        "observation_delay_ms": 0, "at_exact_native_unlock": True, "native_target_indexes": [3]}
    assert fields["player.rage_current"]["value"] == 47.5
    assert fields["queue.next_swing"]["value"] == {"kind": "CLEAVE", "status": "ACTIVE"}
    assert fields["player.self_auras_and_procs"]["value"][0]["remaining_ms"] == -1
    assert fields["player.self_auras_and_procs"]["value"][1]["stacks"] == 2
    cd = fields["timers.cooldowns_remaining_ms"]
    assert cd["value"][0]["remaining_ms"] == 1200
    assert cd["value"][0]["cooldown_duration_ms"] == 6000
    assert cd["own_and_shared_timers_separately_observed"] is False
    assert fields["target.candidate_owned_existing_debuffs"]["quality"] == "PARTIAL"
    assert fields["target.max_health"]["value"] == 20000
    assert fields["target.current_health"]["value"] == 17000
    assert result["player_state"] is None and result["historical_state_observed"] is False
    result["fields"]["player.self_auras_and_procs"]["value"].clear()
    assert state == original


def test_delayed_first_successor_observation_does_not_claim_exact_unlock_checkpoint():
    result = capture_d15_native_carried_start_state_v1(_carried(time=26606), (), wave_id="wave70", gate_index=0)
    assert result["boundary"]["observation_delay_ms"] == 700
    assert result["boundary"]["at_exact_native_unlock"] is False


@pytest.mark.parametrize("state", [_carried(status="WAITING_FOR_PREDECESSORS"), _carried(time=25000)])
def test_predecessor_or_future_unlock_cannot_be_mislabeled_as_successor_start(state):
    with pytest.raises(ValueError):
        capture_d15_native_carried_start_state_v1(state, (), wave_id="wave70", gate_index=0)


def test_absent_native_fields_and_unknown_hp_do_not_become_zero_or_empty_truth():
    state = _carried()
    del state["power"]
    del state["auras"]
    state["target_health_known"] = False
    state["oh_swing_remaining_ms"] = None  # Explicit two-hand absence is observed, not missing.
    fields = capture_d15_native_carried_start_state_v1(state, (), wave_id="wave70", gate_index=0)["fields"]
    for name in ("player.rage_current", "player.self_auras_and_procs", "target.max_health", "target.current_health"):
        assert fields[name]["quality"] == "MISSING" and fields[name]["value"] is None
    assert fields["timers.off_hand_swing_remaining_ms"]["quality"] == "NATIVE_OBSERVATION"
    assert fields["timers.off_hand_swing_remaining_ms"]["value"] is None


@pytest.mark.parametrize("row", [_base(), compile_checkpoint_row(_evidence(), state_rows=[], stream_coverage=_coverage())])
def test_historical_missing_and_partial_fields_are_retained_without_loadable_checkpoint(row):
    original = deepcopy(row)
    result = d15_historical_start_state_evidence_v1(row)
    assert result["fields"] == row["fields"]
    assert result["player_state"] is None
    assert "timers.gcd_remaining_ms" in result["blocking_fields"]
    assert result["canonical_snapshot_restore_supported"] is False
    result["fields"]["player.stance"].clear()
    assert row == original
