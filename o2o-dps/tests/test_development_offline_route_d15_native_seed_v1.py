from copy import deepcopy
from dataclasses import replace
import json
from types import SimpleNamespace
from contextlib import nullcontext
from unittest.mock import patch

import pytest

from o2o_dps.offline_wave_feedback_fragments_v1 import FeedbackFragmentV1, FragmentWaveProgramV1, GuardedActionV1
from o2o_dps.offline_wave_source_fragment_program_v1 import SourceFragmentWaveProgramV1
from o2o_dps.sim_bridge import ActionRef
from o2o_dps.sim_bridge_dynamic_v5 import CooldownCheckpointV1, PlayerStateCheckpointV1
from o2o_dps.wave_action_sequence_search_v1 import ReplayStatusV1, ScheduleReplayOutcomeV1
from scripts import development_offline_route_d15_native_seed_v1 as worker
from scripts.development_offline_route_d15_scenarios_v1 import D15WaveScenarioV1, NORMAL_SHOUT
from test_development_offline_route_d15_scenarios_v1 import _standalone
from test_offline_route_baseline_program_v1 import _fixture


BT = ActionRef(spell_id=23894)


def _frozen(checkpoint=None):
    fixed, case, actionability = _standalone("wave70", count=2, duration_ms=17000)
    if checkpoint is not None:
        request = deepcopy(case.request)
        request["raid"]["parties"][0]["players"][0]["warrior"]["options"]["startingRage"] = checkpoint.rage_current
        case = replace(case, request=request)
    return D15WaveScenarioV1("scene-a", "wave70", NORMAL_SHOUT, case, fixed, actionability,
        {"same_gear": True}, player_checkpoint=checkpoint, start_profile_id="controlled" if checkpoint else None).frozen_case_v1()


def _guide(index=0):
    fragment = FeedbackFragmentV1(f"fragment-{index}", gcd_rules=(GuardedActionV1(BT),))
    program = FragmentWaveProgramV1(f"guide-{index}", (fragment,), fragment)
    return {"candidate_id": program.program_id, "program": program.to_dict(), "behavior_key": program.behavior_key()}


def _checkpoint():
    return PlayerStateCheckpointV1(35, "BERSERKER", 700, (CooldownCheckpointV1(23894, 1200),), 900, 400, "NONE")


def test_frozen_scene_restores_current_health_registry_and_isolated_runtime():
    frozen = _frozen()
    first, second = (worker.restore_frozen_d15_native_scene_v1(frozen) for _ in range(2))
    assert first.case.request == frozen["request"]
    assert first.case.receipt == frozen["responsive_case_receipt"]
    assert first.case.runtime.health == {"mob-0": 9000, "mob-1": 9001}
    first.case.runtime.health["mob-0"] = 1
    first.case.request["raid"]["buffs"]["battleShout"] = "changed"
    assert second.case.runtime.health["mob-0"] == 9000
    assert second.case.request == frozen["request"]
    assert first.fixed_registry_view.occurrence_index_registry[1].target_guid == "mob-1"
    assert first.player_checkpoint is None


def test_declared_checkpoint_restores_typed_gcd_cd_and_swing_fields_without_100_rage_replacement():
    frozen = _frozen(_checkpoint())
    assert worker.restore_frozen_d15_native_scene_v1(frozen).player_checkpoint == _checkpoint()
    frozen["request"]["raid"]["parties"][0]["players"][0]["warrior"]["options"]["startingRage"] = 100
    with pytest.raises(ValueError, match="rage differs"):
        worker.restore_frozen_d15_native_scene_v1(frozen)


def test_unrestorable_observed_queue_is_not_discarded_during_scene_restore():
    frozen = _frozen(_checkpoint())
    frozen["summary"]["player_start_state"]["player_state"]["queued_next_swing"] = "HEROIC_STRIKE"
    with pytest.raises(ValueError, match="not restorable"):
        worker.restore_frozen_d15_native_scene_v1(frozen)


@pytest.mark.parametrize("kind", ("imported", "fragment", "source-fragment"))
def test_all_three_native_program_kinds_dispatch_to_their_real_builders(kind):
    source, binding, _, _ = _fixture()
    fragment = FeedbackFragmentV1("short", gcd_rules=(GuardedActionV1(BT),))
    if kind == "imported":
        candidate = source
    elif kind == "fragment":
        candidate = FragmentWaveProgramV1("independent", (fragment,), fragment)
    else:
        candidate = SourceFragmentWaveProgramV1("source-composed", source, (fragment,))
    manifest = {"candidate_id": candidate.program_id, "program": candidate.to_dict()}
    causal, resolver, independent, label = worker.build_d15_native_candidate_runtime_v1(manifest, binding)
    assert causal.selector.binding_id == resolver.binding_id
    assert independent is (kind == "fragment")
    assert label == {"imported": source.baseline_id, "fragment": "INDEPENDENT_FRAGMENT",
                     "source-fragment": "SOURCE_FRAGMENT"}[kind]
    if independent:
        with patch.object(worker.ImportedBaselineWaveProgramSessionV1, "__init__", side_effect=AssertionError("imported resolver forbidden")):
            assert resolver.resolver_factory().program == candidate


def test_hit_summary_uses_applied_not_requested_damage_and_bounds_head():
    hits = [{"time_ms": i, "target_index": i % 2, "action": ActionRef(other_id=1).to_wire(),
        "outcome": "MISS" if i % 3 == 0 else "HIT", "status": "APPLIED",
        "applied_damage": 0 if i % 3 == 0 else 5, "requested_damage": 999} for i in range(30)]
    compact = worker.compact_d15_native_hits_v1(hits)
    assert compact["focal_effective_damage"] == 100
    assert compact["actual_damage_event_count"] == 30
    assert compact["actual_damage_outcome_counts"] == {"MISS": 10, "HIT": 20}
    assert compact["landed_hit_counts_by_action"] == {"other:1:tag:0": 20}
    assert len(compact["first_damage_events"]) == 12


def _campaign(tmp_path, manifests):
    context = {"wave_id": "wave70", "build_identity": {"gear": "explicit"},
        "start_context": {"rage": 35, "checkpoint": _checkpoint().to_wire()},
        "horizon_ms": 17000, "horizon_semantics": worker.selection.HISTORICAL_BOUNDARY}
    frozen = _frozen(_checkpoint())
    frozen["responsive_case_receipt"]["source"]["source_membership_evidence"] = {"model_training_held_out": True}
    campaign = {"campaign_id": "campaign-test", "runtime_inputs": {
        "runtime_store": "remote-store", "result_sha256": "existing-result", "model_sha256": "existing-model",
        "stage5_content_sha256": "a" * 64, "component_id": "component",
        "max_decisions": 2000, "failed_diagnostics_directory": str(tmp_path / "private")},
        "scenes": [{"scene_id": "scene-a", "frozen_case_v1": frozen,
            "evaluation_context": context, "panel": {"manifests": manifests},
            "contract": {"campaign_id": "campaign-test", "scenario_id": "scene-a", "evaluation_context": context}}]}
    path = tmp_path / "campaign.json"
    path.write_text(json.dumps(campaign), encoding="utf-8")
    return path


def test_seed_shard_opens_model_once_keeps_valid_waits_and_retains_invalid_rows(monkeypatch, tmp_path, capsys):
    manifests = [_guide(i) for i in range(3)]
    path = _campaign(tmp_path, manifests)
    calls, closes, model_opens = [], [], []
    loaded = SimpleNamespace(model=SimpleNamespace(close=lambda: closes.append(True)))

    def open_model(*args, **kwargs):
        model_opens.append((args, kwargs))
        return loaded

    def replay(**kwargs):
        calls.append(kwargs)
        index = len(calls) - 1
        if index == 1:
            raise RuntimeError("native parse failure")
        state = {"time_ms": 17000, "dynamic_target_semantics": {"targets": [
            {"target_index": i, "current_health": 0 if index == 0 else 4500,
             "dead": index == 0, "death_time_ms": 2000 if index == 0 else None} for i in range(2)]}}
        outcome = ScheduleReplayOutcomeV1(kwargs["simulator_seed"], ReplayStatusV1.COMPLETE, state)
        hits = worker.compact_d15_native_hits_v1(())
        return outcome, hits, SimpleNamespace(audit_events=(), domain_fallback_calls=0), "INDEPENDENT_FRAGMENT", {}

    monkeypatch.setattr(worker, "open_responsive_team_runtime_store_v1", open_model)
    monkeypatch.setattr(worker, "_run_candidate_v1", replay)
    output = tmp_path / "compact.json"
    result = worker.run_d15_native_scene_seed_v1(campaign_path=path, scene_id="scene-a",
        simulator_seed=2026120001, teammate_seed=2026220001, output_path=output)
    assert len(model_opens) == len(closes) == 1
    assert len(calls) == 3 and all(call["loaded"] is loaded for call in calls)
    assert all(call["simulator_seed"] == 2026120001 and call["teammate_seed"] == 2026220001 for call in calls)
    assert all(call["restored"].player_checkpoint == _checkpoint() for call in calls)
    assert result["candidate_count"] == 3 and result["technically_valid_candidate_count"] == 2
    cleared, invalid, censored = result["rows"]
    assert cleared["technical_valid"] and cleared["focal_effective_dps"] == 0
    assert cleared["native_execution_summary"]["accepted_action_count"] == 0
    assert cleared["successor_execution_phenotype"]["accepted_action_count"] == 0
    assert cleared["captured_sequence_key"] == censored["captured_sequence_key"]
    assert invalid["replay_status"] == "INVALID" and "native parse failure" in invalid["technical_invalid_reason"]
    assert invalid["successor_focal_effective_damage"] is None
    assert censored["killclock_right_censored"] and censored["actual_successor_killclock_ms"] is None
    assert censored["successor_residual_required_health_fraction"] == 9000 / 18001
    assert len(list((tmp_path / "private").glob("*.native.json"))) == 1
    assert json.loads(output.read_text()) == result
    assert 'SCHEDULEURM_PROGRESS {"current": 0, "total": 3' in capsys.readouterr().out


def test_complete_replay_without_measured_hit_receipts_is_invalid_not_zero_imputed(monkeypatch, tmp_path):
    path = _campaign(tmp_path, [_guide()])
    monkeypatch.setattr(worker, "open_responsive_team_runtime_store_v1", lambda *args, **kwargs:
        SimpleNamespace(model=SimpleNamespace(close=lambda: None)))
    monkeypatch.setattr(worker, "_run_candidate_v1", lambda **kwargs: (
        ScheduleReplayOutcomeV1(1, ReplayStatusV1.COMPLETE, {}), {},
        SimpleNamespace(audit_events=()), "INDEPENDENT_FRAGMENT", {}))
    result = worker.run_d15_native_scene_seed_v1(campaign_path=path, scene_id="scene-a", simulator_seed=1, teammate_seed=2)
    row = result["rows"][0]
    assert row["replay_status"] == "COMPLETE" and not row["technical_valid"]
    assert "not captured" in row["technical_invalid_reason"]
    assert row["successor_focal_effective_damage"] is None


def test_four_lane_pool_reuses_child_model_and_restores_manifest_order(monkeypatch, tmp_path):
    manifests = [_guide(i) for i in range(5)]
    path = _campaign(tmp_path, manifests)
    model_opens, finalize_calls, pool_options = [], [], []
    loaded = SimpleNamespace(model=SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(worker, "_open_model_v1", lambda *args: model_opens.append(args) or loaded)
    monkeypatch.setattr(worker, "Finalize", lambda *args, **kwargs: finalize_calls.append((args, kwargs)))

    class Claim:
        value = False

        def get_lock(self):
            return nullcontext()

    process_context = SimpleNamespace(Value=lambda *args: Claim())
    monkeypatch.setattr(worker.multiprocessing, "get_context", lambda method:
        process_context if method == "fork" else pytest.fail("node worker must fork once"))
    evaluated = []

    def evaluate(context, manifest):
        evaluated.append((context, manifest))
        assert context.loaded is loaded and context.restored.player_checkpoint == _checkpoint()
        return {"candidate_id": manifest["candidate_id"], "technical_valid": True}

    monkeypatch.setattr(worker, "_evaluate_candidate_v1", evaluate)

    class Future:
        def __init__(self, fn, arg):
            self.fn, self.arg = fn, arg

        def result(self):
            return self.fn(self.arg)

    class Pool:
        def __init__(self, **kwargs):
            pool_options.append(kwargs)
            kwargs["initializer"](*kwargs["initargs"])

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def submit(self, fn, index):
            return Future(fn, index)

    monkeypatch.setattr(worker, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(worker, "as_completed", lambda futures: reversed(futures))
    result = worker.run_d15_native_scene_seed_v1(campaign_path=path, scene_id="scene-a",
        simulator_seed=17, teammate_seed=19, lane_workers=4)
    assert pool_options[0]["max_workers"] == 4 and pool_options[0]["mp_context"] is process_context
    assert len(model_opens) == len(finalize_calls) == 1
    assert [manifest["candidate_id"] for _, manifest in evaluated] == [f"guide-{i}" for i in reversed(range(5))]
    assert [row["candidate_id"] for row in result["rows"]] == [f"guide-{i}" for i in range(5)]
    assert result["lane_workers"] == 4 and result["technically_valid_candidate_count"] == 5


def test_native_candidate_replay_resets_runtime_and_preserves_checkpoint_seed_and_prefix_projector(monkeypatch):
    restored = worker.restore_frozen_d15_native_scene_v1(_frozen(_checkpoint()))
    source, _, _, _ = _fixture()
    fragment = FeedbackFragmentV1("short", gcd_rules=(GuardedActionV1(BT),))
    programs = (source, FragmentWaveProgramV1("independent", (fragment,), fragment),
                SourceFragmentWaveProgramV1("composed", source, (fragment,)))
    cases, wrappers, projectors, seeds, sessions = [], [], [], [], []
    imported_constructions = []

    def imported_init(self, program, *, runtime_binding):
        # This test exercises the replay glue, not the unrelated fixture's
        # original target registry. The independent branch still poisons this
        # constructor and must never reach it.
        self.program, self.runtime_binding = program, runtime_binding
        imported_constructions.append((program, runtime_binding))

    monkeypatch.setattr(worker.ImportedBaselineWaveProgramSessionV1, "__init__", imported_init)

    class Bridge:
        def __init__(self, *args, **kwargs):
            assert kwargs["environment"] == {"GOMAXPROCS": "1"}

    def wrapper(**kwargs):
        wrappers.append(kwargs)
        return SimpleNamespace(**kwargs)

    def projector(fixed, current, *, authoritative_attackability):
        projectors.append((fixed, current, authoritative_attackability))
        return "causal-current-prefix"

    class Replay:
        def __init__(self, **kwargs):
            self.options = kwargs

        def replay(self, seed, program, *, max_decisions):
            seeds.append(seed)
            case = self.options["case_factory"](seed)
            cases.append(case)
            assert case.runtime.health["mob-0"] == 9000
            case.runtime.health["mob-0"] = 1
            assert self.options["observation_projector_factory"](case) == "causal-current-prefix"
            self.options["bridge_factory"]()
            sessions.append(self.options["imported_bindings"][0].resolver_factory())
            return ScheduleReplayOutcomeV1(seed, ReplayStatusV1.COMPLETE, {})

    monkeypatch.setattr(worker, "SimulatorBridgeDynamicV5", Bridge)
    monkeypatch.setattr(worker, "IncantagosDevelopmentDrivenBridgeV1", wrapper)
    monkeypatch.setattr(worker, "build_incantagos_v4_prefix_projector_v1", projector)
    monkeypatch.setattr(worker, "NativeDynamicV4ResponsiveActionProgramReplayV1", Replay)
    loaded = object()
    for program in programs:
        outcome, _, session, _, _ = worker._run_candidate_v1(restored=restored,
            manifest={"candidate_id": program.program_id, "program": program.to_dict()}, loaded=loaded,
            runtime_inputs={"bridge": "node-native", "simulator_root": "node-sim", "max_decisions": 3000},
            simulator_seed=2026120101, teammate_seed=2026220101)
        assert session is sessions[-1] and outcome.status is ReplayStatusV1.COMPLETE
    assert len({id(case.runtime) for case in cases}) == 3
    assert restored.case.runtime.health["mob-0"] == 9000
    assert all(row["loaded_model"] is loaded and row["player_state"] == _checkpoint()
               and row["teammate_seed"] == 2026220101 for row in wrappers)
    assert seeds == [2026120101] * 3
    assert len(imported_constructions) == 2
    assert all(row[0] is restored.fixed_registry_view and row[2] is True for row in projectors)
