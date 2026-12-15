from argparse import Namespace
from concurrent.futures import Future
from types import SimpleNamespace

import pytest

from o2o_dps.expert_policy import RawSink
from o2o_dps.sim_bridge import ActionRef, AvailableAction
from scripts import development_offline_route_d12_items_smoke_v1 as items


def _authorities():
    nominee = {"candidate_id": items.FROZEN_NOMINEE_ID, "fragment": [1]}
    selection = {"selection_receipt": {"frozen_candidate": nominee}}
    old = {"selection_contract": {"candidate_manifests": [
        {"candidate_id": "d12-full-source::CAT"}]}}
    new = {"selection_contract": {"candidate_manifests": [
        {"candidate_id": f"d12-native-inventory-full-source::{name}"}
        for name in ("CAT", "CONTRA_NEW", "CONTRA_DEPLOYED")]}}
    return selection, old, new


def _endpoint(candidate_id="test"):
    return {"candidate_id": candidate_id, "technical_valid": True,
            "actual_gate_unlock_ms": 1000,
            "route_terminal": {"status": "CLEARED", "elapsed_ms": 6000},
            "successor_cleared": True, "successor_focal_effective_damage": 3500,
            "successor_residual_required_health_fraction": 0}


def _receipts():
    return [
        {"kind": "OPTIONAL_OFF_GCD_EXECUTED", "state_time_ms": 100,
         "action": {"item_id": 22954}, "decision_index": 1},
        {"kind": "OPTIONAL_OFF_GCD_EXECUTED", "state_time_ms": 1100,
         "action": {"item_id": 23041}, "decision_index": 2},
        {"kind": "TERMINAL_GCD", "state_time_ms": 1100},
        {"kind": "QUEUE_SET", "state_time_ms": 1100},
    ]


def _available(item_id, legal, ready):
    return AvailableAction(1, ActionRef(item_id=item_id), "item", legal, ready, False)


def test_manifests_preserve_exact_nominee_and_independent_baselines():
    selection, old, new = _authorities()
    manifests = items.items_smoke_manifests_v1(selection, old, new)
    assert [row["candidate_id"] for row in manifests] == [
        items.FROZEN_NOMINEE_ID, "d12-full-source::CAT",
        "d12-native-inventory-full-source::CAT",
        "d12-native-inventory-full-source::CONTRA_NEW",
        "d12-native-inventory-full-source::CONTRA_DEPLOYED"]
    manifests[0]["fragment"].append(2)
    assert selection["selection_receipt"]["frozen_candidate"]["fragment"] == [1]


def test_manifests_refuse_reselected_nominee():
    selection, old, new = _authorities()
    selection["selection_receipt"]["frozen_candidate"]["candidate_id"] = "other"
    with pytest.raises(ValueError, match="original frozen D12 0096"):
        items.items_smoke_manifests_v1(selection, old, new)


def test_compact_diagnostic_separates_owned_predecessor_and_native_successor():
    observations = [
        (SimpleNamespace(visibility_cutoff_ms=100), [_available(23041, False, 15_000)]),
        (SimpleNamespace(visibility_cutoff_ms=1000), [_available(23041, False, 14_100)]),
        (SimpleNamespace(visibility_cutoff_ms=1100), [_available(23041, True, 0)]),
    ]
    result = items.compact_items_diagnostic_v1(endpoint=_endpoint(),
        outcome=SimpleNamespace(receipts=_receipts()), observations=observations,
        wave_audits={"w70": [{"kind": "ROUTE_WAVE_SESSION_DIAGNOSTIC",
                                "domain_fallback_calls": 0}]},
        successor_wave_id="w70", successor_horizon_ms=6109,
        raw_source_calls=[{"state_time_ms": 1100, "api": "UseInventoryItem", "value": "13"}])
    assert result["accepted_item_events"][0]["route_owned"] is True
    assert result["accepted_item_events"][0]["wave_phase"] == "predecessor"
    assert result["accepted_item_events"][1]["relative_to_successor_ms"] == 100
    assert result["accepted_item_events"][1]["route_owned"] is False
    assert result["successor_accepted_off_gcd_count"] == 1
    assert result["successor_accepted_gcd_count"] == 1
    assert result["successor_accepted_queue_set_count"] == 1
    assert result["successor_domain_fallback_calls"] == 0
    assert result["successor_duration_ms"] == 5000
    assert result["successor_endpoint_within_horizon"] is True
    readiness = result["item_readiness"]["23041"]
    assert readiness["first_successor_checkpoint"]["ready_in_ms"] == 14_100
    assert readiness["first_successor_legal_checkpoint"]["state_time_ms"] == 1100
    assert readiness["successor_legal_checkpoint_count"] == 1
    assert result["raw_source_item_calls"][0]["relative_to_successor_ms"] == 100
    assert not {"observations", "endpoints", "receipts"}.intersection(result)


def test_transparent_item_tap_keeps_decision_and_restores_methods(monkeypatch):
    decision = SimpleNamespace(raw_sink_order=(RawSink("item", "UseInventoryItem", "13", "Cat:113"),))

    def original_propose(self, *args):
        return decision

    def original_call(self, observation, available):
        return items.CatFuryFullPolicyAdapterV4.propose(None, observation)

    monkeypatch.setattr(items.CatFuryFullPolicyAdapterV4, "propose", original_propose)
    monkeypatch.setattr(items.ImportedBaselineWaveProgramSessionV1, "__call__", original_call)
    session = object.__new__(items.ImportedBaselineWaveProgramSessionV1)
    calls = []
    with items.observe_raw_source_items_v1(calls):
        assert session(SimpleNamespace(visibility_cutoff_ms=555), []) is decision
    assert calls == [{"state_time_ms": 555, "api": "UseInventoryItem", "value": "13",
                      "source_ref": "Cat:113"}]
    assert items.CatFuryFullPolicyAdapterV4.propose is original_propose
    assert items.ImportedBaselineWaveProgramSessionV1.__call__ is original_call


def test_pool_uses_four_fork_workers_and_compact_ordered_results(monkeypatch):
    calls = {}

    class Pool:
        def __init__(self, max_workers, mp_context):
            calls.update(max_workers=max_workers, context=mp_context)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def submit(self, function, *args):
            future = Future()
            future.set_result(function(*args))
            return future

    def lane(*, args, base_compiled, manifest, diagnostic_callback):
        row = _endpoint(manifest["candidate_id"])
        diagnostic_callback(endpoint=row, outcome=SimpleNamespace(receipts=_receipts()),
            observations=[], wave_audits={"w70": [{"kind": "ROUTE_WAVE_SESSION_DIAGNOSTIC",
                                                   "domain_fallback_calls": 0}]})
        return row

    monkeypatch.setattr(items, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(items.multiprocessing, "get_context", lambda name: name)
    monkeypatch.setattr(items.native, "_run_lane_v1", lane)
    monkeypatch.setattr(items.smoke, "_smoke_progress_v1", lambda *args, **kwargs: None)
    manifests = items.items_smoke_manifests_v1(*_authorities())
    results = items.run_items_smoke_lanes_v1(Namespace(), object(), manifests,
        successor_wave_id="w70", successor_horizon_ms=6109)
    assert calls == {"max_workers": 4, "context": "fork"}
    assert [row["candidate_id"] for row in results] == [row["candidate_id"] for row in manifests]
    assert items._ITEMS_SMOKE_CONTEXT_V1 is None


def test_source_lane_requires_real_gcd_and_no_fallback(monkeypatch):
    def lane(*, args, base_compiled, manifest, diagnostic_callback):
        row = _endpoint(manifest["candidate_id"])
        diagnostic_callback(endpoint=row, outcome=SimpleNamespace(receipts=[]),
            observations=[], wave_audits={"w70": [{"kind": "ROUTE_WAVE_SESSION_DIAGNOSTIC",
                                                   "domain_fallback_calls": 0}]})
        return row

    context = items._ItemsSmokeContextV1(Namespace(), object(), ({"candidate_id": "nominee"},
        {"candidate_id": "source"}), "w70", 6109)
    monkeypatch.setattr(items, "_ITEMS_SMOKE_CONTEXT_V1", context)
    monkeypatch.setattr(items.native, "_run_lane_v1", lane)
    monkeypatch.setattr(items.smoke, "_smoke_progress_v1", lambda *args, **kwargs: None)
    with pytest.raises(RuntimeError, match="requires an accepted GCD"):
        items._run_items_smoke_lane_index_v1(1)


def test_invalid_native_row_reports_real_reason_without_compacting_missing_unlock(monkeypatch):
    def lane(*, args, base_compiled, manifest, diagnostic_callback):
        row = {"technical_valid": False, "actual_gate_unlock_ms": None,
               "technical_invalid_reason": "source_binding", "replay_invalid_reason": "unsupported_item"}
        diagnostic_callback(endpoint=row)
        return row

    context = items._ItemsSmokeContextV1(Namespace(), object(), ({"candidate_id": "source"},), "w70", 6109)
    monkeypatch.setattr(items, "_ITEMS_SMOKE_CONTEXT_V1", context)
    monkeypatch.setattr(items.native, "_run_lane_v1", lane)
    monkeypatch.setattr(items.smoke, "_smoke_progress_v1", lambda *args, **kwargs: None)
    with pytest.raises(RuntimeError, match="source_binding: unsupported_item"):
        items._run_items_smoke_lane_index_v1(0)
