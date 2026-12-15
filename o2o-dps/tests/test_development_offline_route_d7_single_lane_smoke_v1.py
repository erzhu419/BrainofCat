from __future__ import annotations

from types import SimpleNamespace
import shlex

from o2o_dps.offline_route_campaign_profile_v1 import D7_PROFILE
from scripts import development_offline_route_d7_single_lane_smoke_v1 as smoke


def test_node_worker_runs_only_requested_frozen_candidate(monkeypatch):
    seed = D7_PROFILE.selection.first_seed
    authority = {
        "selection_contract": {
            "retention_candidate_id": "retention-id",
            "candidate_manifests": [
                {"candidate_id": "retention-id"},
                {"candidate_id": "searched-id"},
            ],
            "route": {
                "predecessor_wave_id": "wave69",
                "successor_wave_id": "wave70",
                "gate_gap_ms": 10375,
                "successor_horizon_ms": 6109,
            },
        },
        "native_route_case": {},
    }
    compiled = SimpleNamespace(
        dependent_wave_start=SimpleNamespace(
            predecessor_wave_id="wave69", successor_wave_id="wave70"
        ),
        route_gates=SimpleNamespace(
            gates=[SimpleNamespace(gap_ms=10375, successor_horizon_ms=6109)]
        ),
    )
    called = []
    monkeypatch.setattr(smoke.native, "_load_json_with_sha256_v1", lambda *_: authority)
    monkeypatch.setattr(
        smoke.remote, "validate_campaign_authority_v1", lambda value, **_: value
    )
    monkeypatch.setattr(smoke.native, "_seed_is_in_cohort_v1", lambda *_: True)
    monkeypatch.setattr(
        smoke.native, "restore_native_route_case_authority_v1", lambda *_: compiled
    )

    def fake_lane(*, args, base_compiled, manifest):
        called.append((args, base_compiled, manifest))
        return {
            "candidate_id": manifest["candidate_id"],
            "behavior_key": "large frozen program text",
            "successor_execution_phenotype": {"status": "CAPTURED"},
        }

    monkeypatch.setattr(smoke.native, "_run_lane_v1", fake_lane)
    command = smoke._remote_command_v1(seed, "searched-id", "a" * 64)
    words = shlex.split(command)
    assert words[0] == "PYTHONDONTWRITEBYTECODE=1"
    assert words[1].startswith("PYTHONPATH=")
    assert words[3] == smoke.REMOTE_SCRIPT
    assert "--expected-lane-count 1" in command
    assert "--lane-workers 1" in command
    assert smoke.SMOKE_AUTHORITY in command

    assert smoke._node_worker_v1(words[5:]) == {
        "candidate_id": "searched-id",
        "successor_execution_phenotype": {"status": "CAPTURED"},
    }
    assert len(called) == 1
    assert called[0][2] == authority["selection_contract"]["candidate_manifests"][1]
    assert called[0][0].simulator_seed == seed
    assert called[0][0].teammate_seed == seed + D7_PROFILE.partner_seed_offset


def test_causal_probe_captures_current_observation_and_action_audit(monkeypatch):
    original_select = smoke.replay_module._select_decision
    original_execute = smoke.replay_module._execute_decision
    observation = SimpleNamespace(
        visibility_cutoff_ms=2300,
        policy_to_simulator_target_index=(0, 1),
        state={
            "time_ms": 2300,
            "stance": "BERSERKER",
            "power": {"current": 45},
            "target_index": 1,
            "gcd_remaining_ms": 0,
            "mh_swing_remaining_ms": 850,
            "swing_queue": {"status": "NONE"},
            "dynamic_target_semantics": {
                "targets": [
                    {"current_health": 0, "maximum_health": 100, "attackable": False, "dead": True},
                    {"current_health": 90, "maximum_health": 100, "attackable": True, "dead": False},
                ]
            },
            "dynamic_team_background": {
                "prefix_damage_rate": {"combined_damage_per_second": 300.0}
            },
        },
    )
    available = (
        SimpleNamespace(action=SimpleNamespace(spell_id=11578), legal=False,
                        ready_in_ms=400, label="Charge"),
        SimpleNamespace(action=SimpleNamespace(spell_id=23894), legal=True,
                        ready_in_ms=0, label="Bloodthirst"),
    )
    decision = SimpleNamespace(
        gcd_action=SimpleNamespace(to_wire=lambda: {"spell_id": 23894}),
        queue_op=SimpleNamespace(value="KEEP"), queue_action=None,
        optional_off_gcd_prefixes=(), target_index=1, wait_ms=None,
        start_attack=False, stop_cast=False,
    )

    def select(_program, _observation, _available, _bindings, receipts, decision_index):
        receipts.append({
            "decision_index": decision_index, "kind": "QUEUE_GCD_BLOCK_GUARD",
            "alternative_id": "bt-now", "matched": True,
            "evaluation": {"failed_predicates": []},
        })
        return decision

    def execute(*_args, **kwargs):
        kwargs["receipts"].append({
            "decision_index": kwargs["decision_index"], "kind": "TERMINAL_GCD",
            "action": {"spell_id": 23894}, "state_time_ms": 2300,
        })
        return {"time_ms": 2300}

    monkeypatch.setattr(smoke.replay_module, "_select_decision", select)
    monkeypatch.setattr(smoke.replay_module, "_execute_decision", execute)
    with smoke._causal_probe_tap_v1({1}) as probe:
        receipts = []
        selected = smoke.replay_module._select_decision(
            None, observation, available, {}, receipts, 7
        )
        smoke.replay_module._execute_decision(
            None, None, selected, decision_index=7, receipts=receipts
        )

    assert probe["status"] == "CAPTURED"
    assert len(probe["steps"]) == 1
    step = probe["steps"][0]
    assert step["observation"]["rage"] == 45
    assert step["observation"]["targets"][1]["current_health"] == 90
    assert step["observation"]["action_readiness"]["charge"]["ready_in_ms"] == 400
    assert step["observation"]["action_readiness"]["bloodthirst"]["legal"] is True
    assert step["chosen"]["gcd_action"] == {"spell_id": 23894}
    assert step["selection_audit"]["rows"][0]["alternative_id"] == "bt-now"
    assert step["execution_audit"]["rows"][0]["kind"] == "TERMINAL_GCD"
    assert smoke.replay_module._select_decision is select
    assert smoke.replay_module._execute_decision is execute
    monkeypatch.setattr(smoke.replay_module, "_select_decision", original_select)
    monkeypatch.setattr(smoke.replay_module, "_execute_decision", original_execute)


def test_remote_probe_switch_is_opt_in():
    command = smoke._remote_command_v1(
        D7_PROFILE.selection.first_seed, "retention", "a" * 64,
        causal_probe=True,
    )
    words = shlex.split(command)
    assert words[4:8] == ["--node-worker", "--candidate-id", "retention", "--causal-probe"]
    assert "--causal-probe" not in smoke._remote_command_v1(
        D7_PROFILE.selection.first_seed, "retention", "a" * 64
    )


def test_candidate_short_id_resolves_to_frozen_manifest():
    manifest = {"candidate_id": "retention-id::d7-candidate-0169"}
    authority = {
        "selection_contract": {
            "retention_candidate_id": "retention-id",
            "candidate_manifests": [
                {"candidate_id": "retention-id"}, manifest,
            ],
        }
    }
    assert smoke._candidate_v1(authority, "d7-candidate-0169") is manifest


def test_causal_probe_counts_omitted_idle_waits(monkeypatch):
    observation = SimpleNamespace(
        visibility_cutoff_ms=1000,
        policy_to_simulator_target_index=(0,),
        state={
            "target_index": 0,
            "dynamic_target_semantics": {"targets": [{
                "attackable": True, "current_health": 50,
                "maximum_health": 100, "dead": False,
            }]},
        },
    )
    index = 0

    def select(*_args):
        nonlocal index
        index += 1
        return SimpleNamespace(
            gcd_action=(
                SimpleNamespace(to_wire=lambda: {"spell_id": 23894})
                if index == 3 else None
            ),
            queue_op=SimpleNamespace(value="KEEP"), queue_action=None,
            optional_off_gcd_prefixes=(), target_index=0,
            wait_ms=(None if index == 3 else 100),
            start_attack=False, stop_cast=False,
        )

    monkeypatch.setattr(smoke.replay_module, "_select_decision", select)
    monkeypatch.setattr(smoke.replay_module, "_execute_decision", lambda *_a, **_k: None)
    with smoke._causal_probe_tap_v1({0}) as probe:
        for decision_index in range(3):
            smoke.replay_module._select_decision(
                None, observation, (), {}, [], decision_index
            )
    assert len(probe["steps"]) == 2
    assert probe["steps"][1]["omitted_idle_decisions_since_previous"] == 1
    assert probe["steps"][1]["omitted_idle_wait_ms_since_previous"] == 100
