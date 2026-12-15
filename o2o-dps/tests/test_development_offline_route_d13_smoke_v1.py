from argparse import Namespace
from contextlib import nullcontext
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Barrier, Lock
from types import SimpleNamespace

import pytest

from o2o_dps.offline_wave_feedback_fragments_v1 import FeedbackFragmentV1, GuardedActionV1
from o2o_dps.offline_wave_source_fragment_program_v1 import SourceFragmentWaveProgramV1
from o2o_dps.policy_observation_causal_projection_v1 import CausalLiveStateProjectionV1
from o2o_dps.sim_bridge import ActionRef
from scripts import development_offline_route_d13_smoke_v1 as smoke
from test_offline_route_baseline_program_v1 import _fixture


def _authority():
    raw = []
    for baseline in smoke.BASELINES:
        source = _fixture(baseline)[0]
        raw.append({"candidate_id": source.program_id, "role": "RETENTION" if baseline == "CAT" else "SEARCHED",
                    "behavior_key": source.behavior_key(), "program": source.to_dict()})
    donor = FeedbackFragmentV1("chronicle:raid:wave:player:gcd-0", source_refs=("chronicle:raid:trace:5",),
        gcd_rules=(GuardedActionV1(ActionRef(spell_id=45961)),), max_elapsed_ms=500)
    source = _fixture("CAT")[0]
    program = SourceFragmentWaveProgramV1("frozen-candidate-0001", source_program=source, fragments=(donor,))
    return {"selection_contract": {"candidate_manifests": [*raw, smoke._manifest(program)]}}, {
        "fragments": [donor.to_dict()]}


def _endpoint(candidate_id="test"):
    return {"candidate_id": candidate_id, "technical_valid": True,
        "actual_gate_unlock_ms": 1000, "actual_predecessor_all_dead_ms": 100,
        "route_terminal": {"status": "SUCCESSOR_CLEAR", "elapsed_ms": 6000},
        "successor_cleared": True, "successor_focal_effective_damage": 3500,
        "successor_residual_required_health_fraction": 0}


def _observation(ms=1100, rage=30):
    return CausalLiveStateProjectionV1(
        {"time_ms": ms, "target_index": 0, "power": {"current": rage, "type": "rage", "maximum": 100}},
        (5,), ms)


def _receipts():
    return [{"kind": "OPTIONAL_OFF_GCD_EXECUTED", "state_time_ms": 1100,
             "action": {"item_id": 23041}, "decision_index": 0},
            {"kind": "TERMINAL_GCD", "state_time_ms": 1100,
             "action": {"spell_id": 45961}, "decision_index": 0}]


def _diagnostic(receipts=None, audit=None):
    return smoke.capture_source_block_diagnostic_v1(endpoint=_endpoint(),
        outcome=SimpleNamespace(receipts=_receipts() if receipts is None else receipts),
        observations=[(_observation(), ())], raw_source_calls=[], successor_wave_id="wave70",
        successor_horizon_ms=6109, wave_audits={"wave70": [
            {"kind": "ROUTE_WAVE_SESSION_DIAGNOSTIC", "domain_fallback_calls": 0}, *(audit or [])]})


def _pass_lanes():
    raw = [{**smoke.smoke.compact_endpoint_v1(_endpoint(baseline)), **_diagnostic()}
           for baseline in smoke.BASELINES]
    empty = [deepcopy(row) for row in raw]
    for row in empty:
        row["candidate_id"] = "diagnostic-only-empty-" + row["candidate_id"]
    donor = deepcopy(raw[0])
    donor["accepted_action_count_by_owner"] = {"FRAGMENT_GCD::TERMINAL_GCD": 1,
                                              "SOURCE_PREFIX::OPTIONAL_OFF_GCD_EXECUTED": 1}
    wait = deepcopy(raw[0])
    wait.update(block_native_wait_count=3, block_native_gcd_count=0, first_block_rage=30)
    return [*raw, *empty, donor, wait]


def test_manifest_selection_preserves_sources_and_uses_only_frozen_donor():
    authority, pool = _authority()
    before = deepcopy(authority)
    manifests = smoke.source_block_smoke_manifests_v1(authority, pool)
    assert len(manifests) == 8 and authority == before
    assert manifests[:3] == tuple(authority["selection_contract"]["candidate_manifests"][:3])
    for index in range(3):
        empty = manifests[index + 3]
        assert empty["program"]["fragments"] == []
        assert empty["program"]["source_program"] == manifests[index]["program"]
        assert empty["behavior_key"] == manifests[index]["behavior_key"]
    assert manifests[6] == authority["selection_contract"]["candidate_manifests"][3]
    wait = manifests[7]["program"]["fragments"][0]
    assert wait["max_elapsed_ms"] == 300 and wait["off_gcd_once"] == []
    assert wait["queue_rules"][0]["action_ref"] == {"spell_id": 25286, "tag": 1}
    manifests[0]["program"]["route_owned_action_refs"].append({"item_id": 1})
    assert authority == before


def test_donor_must_exist_in_confirmed_pool_and_frozen_authority():
    authority, pool = _authority()
    with pytest.raises(ValueError, match="confirmed-GO Slam donor"):
        smoke.source_block_smoke_manifests_v1(authority, {"fragments": []})
    authority["selection_contract"]["candidate_manifests"].pop()
    with pytest.raises(ValueError, match="lacks its Cat"):
        smoke.source_block_smoke_manifests_v1(authority, pool)


def test_execution_sequence_ignores_ordinals_but_retains_controls_action_time_and_native_target():
    receipts = [
        {"kind": "SET_TARGET", "state_time_ms": 1100, "decision_index": 0,
         "simulator_target_index": 8, "policy_target_index": 1, "changed": True},
        {"kind": "START_ATTACK", "state_time_ms": 1100, "decision_index": 0, "accepted": True},
        {"kind": "QUEUE_KEEP", "state_time_ms": 1100, "decision_index": 0},
        {"kind": "TERMINAL_GCD", "state_time_ms": 1100, "decision_index": 0,
         "action": {"spell_id": 45961}, "attempt_id": "irrelevant"},
    ]
    sequence = smoke.accepted_execution_sequence_v1(receipts, [(_observation(), ())])
    assert [row["kind"] for row in sequence] == ["SET_TARGET", "START_ATTACK", "TERMINAL_GCD"]
    assert all(row["simulator_target_index"] == 8 for row in sequence)
    assert not any("decision_index" in row or "attempt_id" in row for row in sequence)
    altered = deepcopy(receipts)
    altered[-1]["action"] = {"spell_id": 23894}
    assert smoke.accepted_execution_sequence_v1(altered, [(_observation(), ())]) != sequence


def test_diagnostic_ownership_is_proven_from_real_native_acceptance_and_wait_does_not_leak_gcd():
    receipts = [*_receipts(), {"kind": "TERMINAL_WAIT", "state_time_ms": 1200, "decision_index": 1}]
    audit = [
        {"kind": "SOURCE_FRAGMENT_DECISION_SELECTED", "active_block": True,
         "state_time_ms": 1200, "proposal_index": 1},
        {"kind": "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED", "accepted_actions": [
            {**_receipts()[0], "owner_kind": "SOURCE_PREFIX"},
            {**_receipts()[1], "owner_kind": "SOURCE_GCD"}]},
    ]
    diagnostic = _diagnostic(receipts, audit)
    assert diagnostic["accepted_action_count_by_owner"] == {
        "SOURCE_PREFIX::OPTIONAL_OFF_GCD_EXECUTED": 1, "SOURCE_GCD::TERMINAL_GCD": 1}
    assert diagnostic["accepted_item_count_by_id"] == {"23041": 1}
    assert diagnostic["block_native_wait_count"] == 1 and diagnostic["block_native_gcd_count"] == 0
    # The active checkpoint must be among actual observations to provide its rage.
    assert diagnostic["first_block_rage"] is None
    audit[-1]["accepted_actions"].append({"kind": "TERMINAL_GCD", "state_time_ms": 1200,
        "action": {"spell_id": 23894}, "owner_kind": "FRAGMENT_GCD"})
    with pytest.raises(RuntimeError, match="absent from native receipts"):
        _diagnostic(receipts, audit)


def test_native_block_gcd_counts_use_joined_acceptance_even_if_bridge_time_advances():
    receipts = _receipts()
    receipts[-1]["state_time_ms"] = 1150
    audit = [{"kind": "SOURCE_FRAGMENT_DECISION_SELECTED", "active_block": True,
              "state_time_ms": 1100, "proposal_index": 0},
             {"kind": "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED", "active_block": True,
              "accepted_actions": [{**receipts[-1], "owner_kind": "FRAGMENT_GCD"}]}]
    diagnostic = _diagnostic(receipts, audit)
    assert diagnostic["block_native_gcd_count"] == 1
    assert diagnostic["first_block_rage"] == 30


def test_adjudication_returns_counts_and_bools_without_endpoints_or_sequences():
    lanes = _pass_lanes()
    result = smoke.adjudicate_source_block_smoke_v1(lanes)
    assert result["technical_valid_lane_count"] == 8
    assert result["maximum_parallel_lanes"] == 4
    assert not result["selection_or_promotion_allowed"] and not result["fresh_evaluation_evidence"]
    assert all(row["native_endpoints_equal"] and row["accepted_execution_sequence_equal"]
               for row in result["zero_block_source_equivalence"])
    assert all(not set(smoke._PRIVATE_FIELDS).intersection(row) for row in result["lanes"])
    assert all(set(smoke._PRIVATE_FIELDS).issubset(row) for row in lanes)


@pytest.mark.parametrize("private_field", smoke._PRIVATE_FIELDS)
def test_equal_damage_does_not_mask_changed_native_endpoint_or_accepted_action_sequence(private_field):
    lanes = _pass_lanes()
    if private_field == smoke._PRIVATE_FIELDS[0]:
        lanes[3][private_field]["actual_predecessor_all_dead_ms"] += 1
    else:
        lanes[3][private_field][-1]["action"] = {"spell_id": 23894}
    with pytest.raises(RuntimeError, match="CAT empty wrapper changed"):
        smoke.adjudicate_source_block_smoke_v1(lanes)


@pytest.mark.parametrize("failure", ["no_block_gcd", "wait_source_gcd", "wait_started_at_100", "item_dropped"])
def test_probe_failure_prevents_pass(failure):
    lanes = _pass_lanes()
    if failure == "no_block_gcd":
        lanes[6]["accepted_action_count_by_owner"] = {}
    elif failure == "wait_source_gcd":
        lanes[7]["block_native_gcd_count"] = 1
    elif failure == "wait_started_at_100":
        lanes[7]["first_block_rage"] = 100
    else:
        lanes[7]["accepted_item_count_by_id"] = {}
    with pytest.raises(RuntimeError):
        smoke.adjudicate_source_block_smoke_v1(lanes)


def test_four_fork_workers_keep_order_and_private_capture_without_native_simulation(monkeypatch):
    barrier, lock = Barrier(4), Lock()
    active, peak = 0, 0

    class Pool:
        def __init__(self, max_workers, mp_context):
            assert max_workers == 4 and mp_context == "fork"
            self.pool = ThreadPoolExecutor(max_workers=max_workers)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return self.pool.__exit__(*args)

        def submit(self, function, index):
            return self.pool.submit(function, index)

    def lane(*, manifest, diagnostic_callback, **_kwargs):
        nonlocal active, peak
        index = int(manifest["candidate_id"].split("-")[-1])
        with lock:
            active += 1
            peak = max(peak, active)
        if index < 4:
            barrier.wait(timeout=3)
        endpoint = _endpoint(manifest["candidate_id"])
        diagnostic_callback(endpoint=endpoint, outcome=SimpleNamespace(receipts=_receipts()),
            observations=[(_observation(), ())], wave_audits={"wave70": [
                {"kind": "ROUTE_WAVE_SESSION_DIAGNOSTIC", "domain_fallback_calls": 0}]})
        with lock:
            active -= 1
        return endpoint

    monkeypatch.setattr(smoke, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(smoke.multiprocessing, "get_context", lambda name: name)
    monkeypatch.setattr(smoke.items, "observe_raw_source_items_v1", lambda _: nullcontext())
    monkeypatch.setattr(smoke.native, "_run_lane_v1", lane)
    monkeypatch.setattr(smoke.smoke, "_smoke_progress_v1", lambda *args, **kwargs: None)
    rows = smoke.run_source_block_smoke_lanes_v1(Namespace(), object(),
        [{"candidate_id": f"lane-{index}"} for index in range(8)],
        successor_wave_id="wave70", successor_horizon_ms=6109)
    assert peak == 4 and active == 0
    assert [row["candidate_id"] for row in rows] == [f"lane-{index}" for index in range(8)]
    assert all(set(smoke._PRIVATE_FIELDS).issubset(row) for row in rows)
    assert smoke._SOURCE_BLOCK_SMOKE_CONTEXT_V1 is None


def test_invalid_lane_reports_native_reason_before_missing_endpoint_compaction(monkeypatch):
    def lane(*, diagnostic_callback, **_kwargs):
        row = {"technical_valid": False, "technical_invalid_reason": "source-binding",
               "replay_invalid_reason": "unsupported-item"}
        diagnostic_callback(endpoint=row)
        return row

    context = smoke._SourceBlockSmokeContextV1(Namespace(), object(),
        ({"candidate_id": "invalid-source"},), "wave70", 6109)
    monkeypatch.setattr(smoke, "_SOURCE_BLOCK_SMOKE_CONTEXT_V1", context)
    monkeypatch.setattr(smoke.native, "_run_lane_v1", lane)
    monkeypatch.setattr(smoke.smoke, "_smoke_progress_v1", lambda *args, **kwargs: None)
    with pytest.raises(RuntimeError, match="invalid-source.*source-binding: unsupported-item"):
        smoke._run_source_block_smoke_lane_index_v1(0)
