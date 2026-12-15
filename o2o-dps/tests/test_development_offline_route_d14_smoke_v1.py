from argparse import Namespace
from contextlib import nullcontext
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Barrier, Lock
from types import SimpleNamespace

import pytest

from o2o_dps.offline_wave_feedback_fragments_v1 import (
    FeedbackFragmentV1, GuardedActionV1, fragment_wave_program_from_dict_v1,
)
from o2o_dps.offline_wave_feedback_fragment_runtime_v1 import FragmentWaveProgramSessionV1
from o2o_dps.offline_wave_source_fragment_program_v1 import source_fragment_wave_program_from_dict_v1
from o2o_dps.sim_bridge import ActionRef
from scripts import development_offline_route_d14_smoke_v1 as smoke
from test_development_offline_route_d13_smoke_v1 import _endpoint, _observation, _receipts
from test_offline_route_baseline_program_v1 import _fixture
from test_offline_wave_feedback_fragment_runtime_v1 import _available, _obs


def _authority():
    source = _fixture("CAT")[0]
    manifest = smoke._manifest(source)
    pool = {"fragments": [FeedbackFragmentV1(f"chronicle:raid:spell-{spell}",
        source_refs=(f"chronicle:raid:confirmed-GO:{spell}",),
        gcd_rules=(GuardedActionV1(ActionRef(spell_id=spell)),)).to_dict()
        for spell in (45961, 11597, 23894, 1680)]}
    return {"selection_contract": {"candidate_manifests": [manifest]}}, pool


def _action(ms, spell, owner, index=None):
    return {"state_time_ms": ms, "action": {"spell_id": spell},
            "owner_kind": owner, "fragment_index": index}


def _activation(index, ms, accepted, source):
    return {"fragment_index": index, "fragment_id": f"block-{index}", "state_time_ms": ms,
            "accepted_gcd_count": accepted, "source_accepted_gcd_count": source,
            "after_accepted_gcd_count": accepted}


def _diagnostic(receipts=None, audit=None):
    return smoke.capture_checkpoint_diagnostic_v1(endpoint=_endpoint(),
        outcome=SimpleNamespace(receipts=_receipts() if receipts is None else receipts),
        observations=[(_observation(), ())], raw_source_calls=[], successor_wave_id="wave70",
        successor_horizon_ms=6109, wave_audits={"wave70": [
            {"kind": "ROUTE_WAVE_SESSION_DIAGNOSTIC", "domain_fallback_calls": 0}, *(audit or [])]})


def _pass_lanes():
    raw = {**smoke.common.compact_endpoint_v1(_endpoint("Cat")), **_diagnostic()}
    empty, late, separated, independent = (deepcopy(raw) for _ in range(4))
    for name, row in (("empty", empty), ("late", late), ("separated", separated), ("independent", independent)):
        row["candidate_id"] = name
    late["block_activations"] = [_activation(0, 2500, 1, 1)]
    late["accepted_gcd_actions"] = [
        _action(1100, 23894, "SOURCE_GCD"), _action(2600, 45961, "FRAGMENT_GCD", 0)]
    separated["block_activations"] = [_activation(0, 2500, 1, 1), _activation(1, 5500, 3, 2)]
    separated["accepted_gcd_actions"] = [
        _action(1100, 23894, "SOURCE_GCD"), _action(2600, 11597, "FRAGMENT_GCD", 0),
        _action(4100, 1680, "SOURCE_GCD"), _action(5600, 45961, "FRAGMENT_GCD", 1)]
    independent["accepted_gcd_actions"] = [_action(1100, 45961, "SEARCHED_PROGRAM_STEP", 0)]
    return [raw, empty, late, separated, independent]


def test_manifests_exercise_real_midwave_and_separated_entries_from_offline_donors():
    authority, pool = _authority()
    before = deepcopy((authority, pool))
    rows = smoke.checkpoint_smoke_manifests_v1(authority, pool)
    assert len(rows) == 5 and (authority, pool) == before
    assert rows[0] == authority["selection_contract"]["candidate_manifests"][0]
    empty, late, separated = (source_fragment_wave_program_from_dict_v1(row["program"])
                              for row in rows[1:4])
    assert not empty.fragments and not empty.block_entries
    assert empty.behavior_key() == rows[0]["behavior_key"]
    assert late.block_entries[0].after_accepted_gcd_count == 1
    assert late.block_entries[0].guard.action_ready == ActionRef(spell_id=45961)
    assert [entry.after_accepted_gcd_count for entry in separated.block_entries] == [1, 3]
    assert [fragment.gcd_rules[0].action_ref.spell_id for fragment in separated.fragments] == [11597, 45961]
    assert all(not fragment.off_gcd_once and not fragment.queue_rules
               for fragment in (*late.fragments, *separated.fragments))
    independent = fragment_wave_program_from_dict_v1(rows[4]["program"])
    assert independent.fragments[0].gcd_rules[0].action_ref.spell_id == 45961
    assert [rule.action_ref.spell_id for rule in independent.tail.gcd_rules] == [23894, 1680, 45961]
    assert all(ref.startswith("chronicle:") for ref in independent.source_refs)


@pytest.mark.parametrize("missing_spell", (45961, 11597, 23894, 1680))
def test_probes_require_confirmed_source_pool_donors(missing_spell):
    authority, pool = _authority()
    pool["fragments"] = [row for row in pool["fragments"]
                         if row["gcd_rules"][0]["action_ref"]["spell_id"] != missing_spell]
    with pytest.raises(ValueError, match=f"confirmed-GO donor for {missing_spell}"):
        smoke.checkpoint_smoke_manifests_v1(authority, pool)


def test_capture_joins_compact_block_activation_and_actions_to_native_acceptance():
    activation = {"kind": "SOURCE_FRAGMENT_BLOCK_ACTIVATED", **_activation(0, 1100, 1, 1)}
    audit = [activation, {"kind": "SOURCE_CHILD_DIAGNOSTIC"},
        {"kind": "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED", "fragment_index": 0,
         "accepted_actions": [{**_receipts()[1], "owner_kind": "FRAGMENT_GCD"}]}]
    result = _diagnostic(audit=audit)
    assert result["block_activations"] == [_activation(0, 1100, 1, 1)]
    assert result["accepted_gcd_actions"] == [_action(1100, 45961, "FRAGMENT_GCD", 0)]
    assert result["source_child_audit_count"] == 1
    audit[-1]["accepted_actions"][0]["action"] = {"spell_id": 11597}
    with pytest.raises(RuntimeError, match="absent from native receipts"):
        _diagnostic(audit=audit)


def test_capture_identifies_independent_fragment_without_source_ownership():
    result = _diagnostic(audit=[{"kind": "SEARCHED_PROPOSAL_EXECUTION_CONFIRMED",
        "proposal_kind": "SEARCHED_PROGRAM_STEP", "fragment_index": 0,
        "accepted_actions": [_receipts()[1]]}])
    assert result["accepted_gcd_actions"][0]["owner_kind"] == "SEARCHED_PROGRAM_STEP"
    assert result["source_child_audit_count"] == 0


def test_adjudication_strips_node_private_execution_and_is_never_promotion_evidence():
    lanes = _pass_lanes()
    result = smoke.adjudicate_checkpoint_smoke_v1(lanes)
    assert result["status"] == "D14_SPENT_SEED_NATIVE_CHECKPOINT_SMOKE_PASS"
    assert result["technical_valid_lane_count"] == 5 and result["technical_invalid_lane_count"] == 0
    assert result["simulator_seed"] == 2026113001 and result["maximum_parallel_lanes"] == 4
    assert all(result[name] for name in ("cat_empty_native_endpoints_equal",
        "cat_empty_accepted_execution_sequence_equal", "midwave_activation_verified",
        "multiple_blocks_verified", "independent_log_program_verified"))
    assert not result["fresh_evaluation_evidence"] and not result["selection_or_promotion_allowed"]
    assert all(not set(smoke._PRIVATE_FIELDS).intersection(row) for row in result["lanes"])
    assert all(set(smoke._PRIVATE_FIELDS).issubset(row) for row in lanes)


@pytest.mark.parametrize("private_field", smoke._PRIVATE_FIELDS)
def test_equal_damage_does_not_hide_changed_empty_wrapper(private_field):
    lanes = _pass_lanes()
    if private_field == smoke._PRIVATE_FIELDS[0]:
        lanes[1][private_field]["actual_gate_unlock_ms"] += 1
    else:
        lanes[1][private_field][-1]["action"] = {"spell_id": 23894}
    with pytest.raises(RuntimeError, match="Cat empty checkpoint wrapper changed"):
        smoke.adjudicate_checkpoint_smoke_v1(lanes)


@pytest.mark.parametrize("failure", ("early_activation", "no_real_source_before", "no_Slam",
    "missing_second_block", "second_too_early", "no_source_separator", "no_second_Slam",
    "whole_invokes_source", "whole_no_fragment", "item_dropped"))
def test_changed_checkpoint_must_actually_execute_and_resume_source(failure):
    lanes = _pass_lanes()
    if failure == "early_activation":
        lanes[2]["block_activations"][0]["source_accepted_gcd_count"] = 0
    elif failure == "no_real_source_before":
        lanes[2]["accepted_gcd_actions"].pop(0)
    elif failure == "no_Slam":
        lanes[2]["accepted_gcd_actions"][-1]["action"] = {"spell_id": 23894}
    elif failure == "missing_second_block":
        lanes[3]["block_activations"].pop()
    elif failure == "second_too_early":
        lanes[3]["block_activations"][-1]["accepted_gcd_count"] = 2
    elif failure == "no_source_separator":
        lanes[3]["accepted_gcd_actions"].pop(2)
    elif failure == "no_second_Slam":
        lanes[3]["accepted_gcd_actions"].pop()
    elif failure == "whole_invokes_source":
        lanes[4]["source_child_audit_count"] = 1
    elif failure == "whole_no_fragment":
        lanes[4]["accepted_gcd_actions"][0]["owner_kind"] = "SOURCE_GCD"
    elif failure == "item_dropped":
        lanes[3]["accepted_item_count_by_id"] = {}
    with pytest.raises(RuntimeError):
        smoke.adjudicate_checkpoint_smoke_v1(lanes)


def test_independent_whole_controller_executes_when_imported_source_resolver_is_poisoned():
    authority, pool = _authority()
    program = fragment_wave_program_from_dict_v1(smoke.checkpoint_smoke_manifests_v1(authority, pool)[4]["program"])
    _, binding, _, _ = _fixture("CAT")
    with smoke.forbid_successor_source_resolver_v1("wave70"):
        with pytest.raises(RuntimeError, match="invoked an imported source resolver"):
            smoke.ImportedBaselineWaveProgramSessionV1(_fixture("CAT")[0], runtime_binding=binding)
        session = FragmentWaveProgramSessionV1(program, binding)
        decision = session(_obs(0, target_map=(3, 10)), _available(ActionRef(spell_id=45961)))
        assert decision.gcd_action == ActionRef(spell_id=45961)
        session.record_last_execution_receipt_v1(decision, ({"kind": "TERMINAL_GCD",
            "action": decision.gcd_action.to_wire(), "state_time_ms": 0},))
        assert session.accepted_gcd_count == 1 and session.domain_fallback_calls == 0


def test_four_node_local_workers_keep_lane_order_and_private_capture(monkeypatch):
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
    monkeypatch.setattr(smoke, "forbid_successor_source_resolver_v1", lambda _: nullcontext())
    monkeypatch.setattr(smoke.native, "_run_lane_v1", lane)
    monkeypatch.setattr(smoke.common, "_smoke_progress_v1", lambda *args, **kwargs: None)
    rows = smoke.run_checkpoint_smoke_lanes_v1(Namespace(), object(),
        [{"candidate_id": f"lane-{index}"} for index in range(5)],
        successor_wave_id="wave70", successor_horizon_ms=6109)
    assert peak == 4 and active == 0
    assert [row["candidate_id"] for row in rows] == [f"lane-{index}" for index in range(5)]
    assert all(set(smoke._PRIVATE_FIELDS).issubset(row) for row in rows)
    assert smoke._CHECKPOINT_SMOKE_CONTEXT_V1 is None
