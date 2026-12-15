from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock

import pytest

from o2o_dps.offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, FragmentWaveProgramV1, GuardedActionV1,
    fragment_wave_program_from_dict_v1,
)
from o2o_dps.sim_bridge import ActionRef
from o2o_dps.offline_route_d6_selection_v1 import SUCCESSOR_CLEAR, build_d6_two_wave_endpoint_row_v1
from scripts.development_offline_route_d12_smoke_v1 import (
    SPENT_SEED, compact_diagnostic_v1, compact_endpoint_v1, smoke_args_v1, smoke_manifests_v1,
    run_smoke_lanes_v1,
)
from scripts import development_offline_route_d12_smoke_v1 as smoke


def _mock_fork_pool(monkeypatch):
    """Exercise worker structure on Windows without starting native rollouts."""
    fork_context = object()

    def get_context(method):
        assert method == "fork"
        return fork_context

    class MockProcessPool:
        def __init__(self, *, max_workers, mp_context):
            assert max_workers == 4 and mp_context is fork_context
            self.pool = ThreadPoolExecutor(max_workers=max_workers)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return self.pool.__exit__(*args)

        def submit(self, function, index):
            assert function is smoke._run_smoke_lane_index_v1
            assert type(index) is int
            return self.pool.submit(function, index)

    monkeypatch.setattr(smoke, "ProcessPoolExecutor", MockProcessPool)
    monkeypatch.setattr(smoke.multiprocessing, "get_context", get_context)


def _manifest(candidate_id):
    fragment = FeedbackFragmentV1("finite", gcd_rules=(GuardedActionV1(ActionRef(spell_id=23894)),))
    program = FragmentWaveProgramV1(candidate_id, (fragment,), fragment)
    return {"candidate_id": candidate_id, "role": "SEARCHED", "program": program.to_dict(),
            "behavior_key": program.behavior_key()}


def test_only_known_actual_parent_and_labeled_diagnostic_clone_are_used():
    parent = _manifest("d12-g1-fragment-candidate-0002")
    control = _manifest("d10-fragment-candidate-0042")
    authority = {"selection_contract": {"candidate_manifests": [
        {"candidate_id": "old-retention", "role": "RETENTION"}, parent]}}
    old = {"selection_contract": {"candidate_manifests": [control]}}
    retention, actual, previous, probe = smoke_manifests_v1(authority, old)
    assert retention["role"] == "RETENTION"
    assert actual == parent and previous == control
    assert probe["candidate_id"].startswith("diagnostic-only-")
    program = fragment_wave_program_from_dict_v1(probe["program"])
    assert program.fragments[0].entry_guard.target_hp_pct_lte == 20
    assert parent["program"]["fragments"][0].get("entry_guard") is None
    control["behavior_key"] = "changed"
    with pytest.raises(ValueError, match="behavior"):
        smoke_manifests_v1(authority, old)


def test_native_arguments_use_spent_pair_one_worker_and_native_v6_bridge(tmp_path):
    args = smoke_args_v1(tmp_path / "authority.json", {"selection_contract": {"campaign_id": "diagnostic"}})
    assert args.simulator_seed == SPENT_SEED
    assert args.teammate_seed == SPENT_SEED + 100_000
    assert args.lane_workers == 1 and args.expected_lane_count == 7
    assert "route-fresh-pull" in str(args.bridge)
    assert args.compact_output_only


def test_compaction_reports_accepted_events_actual_wait_and_transition_values_only():
    outcome = SimpleNamespace(elapsed_ms=800, receipts=(
        {"kind": "TERMINAL_GCD", "state_time_ms": 100, "decision_index": 0},
        {"kind": "TERMINAL_WAIT", "state_time_ms": 100, "wait_ms": 500, "decision_index": 1},
        {"kind": "TERMINAL_WAIT", "state_time_ms": 600, "wait_ms": 100, "decision_index": 2},
        {"kind": "QUEUE_SET", "state_time_ms": 701, "decision_index": 3},
        {"kind": "TERMINAL_GCD", "state_time_ms": 800, "decision_index": 4},
    ))
    observations = [(SimpleNamespace(visibility_cutoff_ms=ms), ()) for ms in (0, 100, 600, 700, 701)]
    guard = {"kind": "FRAGMENT_ENTRY_SKIPPED", "fragment_index": 0, "state_time_ms": 501,
        "failed_predicates": ["target_hp_pct_lte"], "observed": {"target_hp_pct": 100},
        "guard": {"full_wire": "not needed"}}
    brief = compact_diagnostic_v1(endpoint={"actual_gate_unlock_ms": 500}, outcome=outcome,
        observations=observations, wave_audits={"successor": [guard,
            {"kind": "ROUTE_WAVE_SESSION_DIAGNOSTIC", "domain_fallback_calls": 0}]},
        successor_wave_id="successor")
    assert brief["accepted_gcd_count"] == 1 and brief["accepted_queue_set_count"] == 1
    assert brief["successor_actual_terminal_wait_ms"] == 200
    assert brief["guard_transition_counts"] == {"FRAGMENT_ENTRY_SKIPPED": 1}
    assert brief["successor_domain_fallback_calls"] == 0
    assert brief["guard_transition_reasons"][0]["observed"] == {"target_hp_pct": 100}
    assert not {"observations", "receipts", "exact_trace", "candidate_damage_capture"} & set(brief)
    assert "guard" not in brief["guard_transition_reasons"][0]


def test_endpoint_compaction_uses_actual_native_nested_terminal_contract():
    row = build_d6_two_wave_endpoint_row_v1(cohort="selection", candidate_id="smoke", behavior_key="test",
        simulator_seed=SPENT_SEED, teammate_seed=SPENT_SEED + 100_000, technical_valid=True,
        replay_status="COMPLETE", successor_cleared=True, successor_residual_required_health_fraction=0,
        successor_focal_effective_damage=3000, route_terminal_status=SUCCESSOR_CLEAR,
        route_terminal_elapsed_ms=800, actual_predecessor_all_dead_ms=100, actual_gate_unlock_ms=500)
    brief = compact_endpoint_v1(row)
    assert brief["route_terminal_status"] == SUCCESSOR_CLEAR
    assert brief["route_terminal_elapsed_ms"] == 800
    assert brief["successor_focal_effective_damage"] == 3000


def test_smoke_lanes_run_four_at_once_keep_order_and_own_callback_context(monkeypatch, capsys):
    _mock_fork_pool(monkeypatch)
    barrier, lock = Barrier(4), Lock()
    active, peak = 0, 0
    callbacks = []
    args, base = SimpleNamespace(), object()

    def fake_native(*, args, base_compiled, manifest, diagnostic_callback):
        nonlocal active, peak
        index = int(manifest["candidate_id"].split("-")[-1])
        assert base_compiled is base
        with lock:
            active += 1
            peak = max(peak, active)
            callbacks.append(diagnostic_callback)
        if index < 4:
            barrier.wait(timeout=3)
        endpoint = {"candidate_id": manifest["candidate_id"], "technical_valid": True,
            "route_terminal": {"status": SUCCESSOR_CLEAR, "elapsed_ms": 1000},
            "successor_cleared": True, "successor_focal_effective_damage": float(index),
            "successor_residual_required_health_fraction": 0,
            "actual_gate_unlock_ms": 500}
        outcome = SimpleNamespace(elapsed_ms=1000, receipts=tuple(
            {"kind": "TERMINAL_GCD", "state_time_ms": 600, "decision_index": 0}
            for _ in range(index + 1)))
        diagnostic_callback(endpoint=endpoint, outcome=outcome,
            observations=[(SimpleNamespace(visibility_cutoff_ms=500), ())],
            wave_audits={"successor": [{"kind": "ROUTE_WAVE_SESSION_DIAGNOSTIC", "domain_fallback_calls": 0}]})
        if index < 4:
            barrier.wait(timeout=3)
        with lock:
            active -= 1
        return endpoint

    monkeypatch.setattr(smoke.native, "_run_lane_v1", fake_native)
    manifests = [{"candidate_id": f"lane-{i}"} for i in range(7)]
    lanes = run_smoke_lanes_v1(args, base, manifests, successor_wave_id="successor")
    assert 2 <= peak <= 4 and active == 0
    assert [row["candidate_id"] for row in lanes] == [f"lane-{i}" for i in range(7)]
    assert [row["accepted_gcd_count"] for row in lanes] == list(range(1, 8))
    assert len({id(callback) for callback in callbacks}) == 7
    assert smoke._SMOKE_CONTEXT_V1 is None
    stderr = capsys.readouterr().err
    assert stderr.count("D12_NATIVE_SMOKE_LANE_STARTED") == 7
    assert stderr.count("D12_NATIVE_SMOKE_LANE_COMPLETE") == 7


@pytest.mark.parametrize("gcd_count,fallback_count", [(0, 0), (1, 1)])
def test_parallel_source_baseline_gate_and_exception_name_are_preserved(monkeypatch, gcd_count, fallback_count):
    _mock_fork_pool(monkeypatch)
    def fake_native(*, manifest, diagnostic_callback, **_kwargs):
        return {"candidate_id": manifest["candidate_id"], "technical_valid": True,
            "route_terminal": {"status": SUCCESSOR_CLEAR, "elapsed_ms": 1000},
            "successor_cleared": True, "successor_focal_effective_damage": 1000,
            "successor_residual_required_health_fraction": 0, "actual_gate_unlock_ms": 500}

    def fake_compact(*, successor_wave_id, **_kwargs):
        return {"accepted_gcd_count": gcd_count, "successor_domain_fallback_calls": fallback_count}

    # The direct native fake supplies the callback just as a completed lane does.
    def fake_with_callback(*, diagnostic_callback, **kwargs):
        diagnostic_callback()
        return fake_native(diagnostic_callback=diagnostic_callback, **kwargs)

    monkeypatch.setattr(smoke.native, "_run_lane_v1", fake_with_callback)
    monkeypatch.setattr(smoke, "compact_diagnostic_v1", fake_compact)
    with pytest.raises(RuntimeError, match="candidate lane-4 failed.*source baseline"):
        run_smoke_lanes_v1(SimpleNamespace(), object(),
            [{"candidate_id": f"lane-{i}"} for i in range(5)], successor_wave_id="successor")
    assert smoke._SMOKE_CONTEXT_V1 is None
