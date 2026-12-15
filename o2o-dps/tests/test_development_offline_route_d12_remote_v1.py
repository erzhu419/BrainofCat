from copy import deepcopy
from dataclasses import replace
import json

import pytest

from o2o_dps.offline_route_campaign_profile_v1 import (
    D6_PROFILE, D11_PROFILE, D12_BASELINE_PROFILE, D12_GENERATION_PROFILES, D12_RERANK_PROFILE,
)
from o2o_dps.offline_wave_feedback_fragment_library_v1 import build_fury_source_fragment_library_v1
from o2o_dps.offline_wave_feedback_fragments_v1 import FragmentWaveProgramV1
from scripts import development_offline_route_d12_remote_v1 as runner
from test_offline_route_d7_campaign_authority_v1 import _base_authority


def _manifest(program):
    return {"candidate_id": program.program_id, "role": "SEARCHED",
            "behavior_key": program.behavior_key(), "program": program.to_dict()}


def _inputs():
    normal, execute, contra = build_fury_source_fragment_library_v1()[:3]
    preferred = [_manifest(FragmentWaveProgramV1(f"d11-fragment-candidate-{index:04d}", fragments,
        contra, source_refs=(f"preferred:{index}",))) for index, fragments in (
            (29, (normal, execute)), (59, (execute, normal)), (0, (normal, contra, execute)))]
    duplicate = deepcopy(preferred[0])
    duplicate["candidate_id"] = duplicate["program"]["program_id"] = "offline-duplicate"
    donors = [_manifest(FragmentWaveProgramV1(f"offline-parent-{index}", (
        replace(normal, max_elapsed_ms=6000 + index * 100), execute), contra,
        source_refs=(f"chronicle:source:{index}",))) for index in range(8)]
    d11 = {"selection_contract": {"candidate_manifests": preferred}}
    pool = {"fragments": [row.to_dict() for row in build_fury_source_fragment_library_v1()],
            "parent_manifests": [duplicate, *donors], "coverage": {"observed_actor_count": 8}}
    return d11, pool


def _install_inputs(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    results = tmp_path / runner.remote.RESULTS_RELATIVE
    d11, pool = _inputs()
    for filename, value in ((D6_PROFILE.authority_filename, _base_authority()),
                            (D11_PROFILE.authority_filename, d11),
                            (runner.SOURCE_POOL_FILENAME, pool)):
        runner._write(results / filename, value)
    baseline_manifests = [_manifest(FragmentWaveProgramV1(f"fixed-source-{index}", (), fragment))
                          for index, fragment in enumerate(build_fury_source_fragment_library_v1()[:3])]
    runner._write(results / runner.BASELINE_PANEL_FILENAME,
                  {"manifests": baseline_manifests, "coverage": {"fixed_source_count": 3}})
    return results


def _selection_output(plan, authority, *, retain=False):
    profile = runner.remote._profile_for_plan_v1(plan)
    manifests = authority["selection_contract"]["candidate_manifests"]
    summaries = [{"candidate_id": row["candidate_id"],
                  "behavior_key": row["behavior_key"],
                  "all_seed_endpoints_technically_valid": True,
                  "mean_successor_focal_effective_damage": 3000 if index == 0 else (
                      3000 - index if retain else 5000 - index),
                  "comparison_vs_retention": {"feasible_vs_retention": True}}
                 for index, row in enumerate(manifests)]
    selected_index = 0 if retain else 1
    return {"schema": profile.selection_output_schema, "status": profile.selection_status,
        "implementation_revision": profile.implementation_revision,
        "campaign_id": profile.campaign_id, "campaign_profile_id": profile.profile_id,
        "selection_receipt": {
            "frozen_candidate": deepcopy(manifests[selected_index]),
            "selection_score": summaries[selected_index], "retention_score": summaries[0],
            "candidate_summaries": summaries,
            "mean_nomination_eligible_candidate_ids": [] if retain else [row["candidate_id"] for row in manifests[1:]],
            "nomination_decision": "RETENTION_FROZEN" if retain else "SEARCHED_CANDIDATE_FROZEN_FOR_HELDOUT"},
        "runtime_summary": {"technical_invalid_lane_count": 0},
        "coordinator_phase_wall_seconds": 1.0,
        "full_output_remote_path": f"/server/results/{profile.selection_output_filename}",
        "full_output_sha256": f"mock-full-output-{profile.profile_id}"}


def test_plan_training_reuses_32_pairs_and_rerank_and_512_confirmation_are_fresh():
    plan = runner.campaign_plan_v1()
    train = [row["phase_plans"]["selection"] for row in plan["training_generations"]]
    assert len(train) == 3
    assert all(row["seed_pairs"] == train[0]["seed_pairs"] for row in train)
    assert all(row["seed_pair_count"] == 32 and row["lane_count_per_seed"] == 129 for row in train)
    assert len({row["expansion_id"] for row in train}) == 3
    rerank = plan["rerank_and_confirmation"]["phase_plans"]["selection"]
    heldout = plan["rerank_and_confirmation"]["phase_plans"]["heldout"]
    assert rerank["seed_pair_count"] == 128 and rerank["lane_count_per_seed"] == 9
    assert heldout["seed_pair_count"] == 512 and heldout["lane_count_per_seed"] == 2
    cohorts = [train[0]["seed_pairs"], rerank["seed_pairs"], heldout["seed_pairs"]]
    for component in ("simulator_seed", "teammate_seed"):
        for left in range(3):
            for right in range(left + 1, 3):
                assert {row[component] for row in cohorts[left]}.isdisjoint(row[component] for row in cohorts[right])
    assert plan["training_seed_reuse_is_adaptive_search_not_independent_evidence"] is True
    assert plan["mean_evaluation_protocol"]["training_significance_gate"] is False
    assert plan["mean_evaluation_protocol"]["heldout_seed_pair_count"] == 512


def test_initial_parents_prefer_exact_three_then_deduplicated_sources_without_mutation():
    d11, pool = _inputs()
    before = deepcopy((d11, pool))
    parents = runner.initial_parents_v1(d11, pool)
    assert (d11, pool) == before
    assert parents[:3] == d11["selection_contract"]["candidate_manifests"]
    assert [row["candidate_id"] for row in parents[3:]] == [f"offline-parent-{index}" for index in range(5)]
    assert len(parents) == len({row["behavior_key"] for row in parents}) == 8
    pool["parent_manifests"] = pool["parent_manifests"][:2]
    with pytest.raises(ValueError, match="eight distinct"):
        runner.initial_parents_v1(d11, pool)


def test_global_rerank_retains_best_earlier_generation_not_only_last():
    _, pool = _inputs()
    manifests, summaries = [], []
    for generation in (1, 2, 3):
        rows = []
        for index, source in enumerate(pool["parent_manifests"][1:]):
            program = deepcopy(source["program"])
            program["program_id"] = f"g{generation}-candidate-{index}"
            program["fragments"][0]["max_elapsed_ms"] += generation * 1000
            from o2o_dps.offline_wave_feedback_fragments_v1 import fragment_wave_program_from_dict_v1
            manifest = _manifest(fragment_wave_program_from_dict_v1(program))
            manifests.append(manifest)
            rows.append({"candidate_id": manifest["candidate_id"],
                "all_seed_endpoints_technically_valid": True,
                "mean_successor_focal_effective_damage": 10000 - generation * 1000 - index,
                "comparison_vs_retention": {"feasible_vs_retention": True}})
        summaries.append({"selection_receipt": {"candidate_summaries": rows}})
    before = deepcopy((summaries, manifests))
    panel = runner.rerank_panel_v1(summaries, manifests)
    assert (summaries, manifests) == before
    assert panel["manifests"][0]["candidate_id"] == "g1-candidate-0"
    assert len(panel["manifests"]) == 8
    assert panel["generation"] == "fresh-rerank"


@pytest.mark.parametrize("retain", (False, True))
def test_execute_pipeline_freezes_one_rerank_nominee_for_confirmation_or_stops(tmp_path, monkeypatch, retain):
    results = _install_inputs(tmp_path, monkeypatch)
    calls, staged = [], []
    monkeypatch.setattr(runner.compact, "_stage_inputs_parallel_v1",
        lambda scheduler, profile, **kwargs: staged.append((profile, kwargs)))

    def execute(scheduler, plan, **kwargs):
        calls.append((plan, deepcopy(kwargs)))
        if plan.phase == runner.remote.SELECTION:
            return _selection_output(plan, kwargs["authority"], retain=retain and plan.profile_id == D12_RERANK_PROFILE.profile_id)
        assert plan.profile_id == D12_RERANK_PROFILE.profile_id
        assert plan.seed_count == 512 and plan.lane_count == 2
        assert kwargs["selection_sha256"] == f"mock-full-output-{D12_RERANK_PROFILE.profile_id}"
        return {"heldout_receipt": {"promotion_decision": "NOT_PROMOTED", "heldout_can_reselect": False},
                "runtime_summary": {"technical_invalid_lane_count": 0}, "coordinator_phase_wall_seconds": 2}

    monkeypatch.setattr(runner.compact, "_execute_remote_phase_v1", execute)

    class ComparisonScheduler:
        def run_on(self, node, command, **kwargs):
            assert calls[-1][0].profile_id == D12_BASELINE_PROFILE.profile_id
            assert "reduce_source_comparisons_on_node_v1" in command
            frozen_id = runner._read(runner.compact._summary_path_v1(
                results / D12_RERANK_PROFILE.selection_output_filename))["selection_receipt"]["frozen_candidate"]["candidate_id"]
            return 0, json.dumps({"frozen_candidate_id": frozen_id,
                "nominee_reselection_allowed": False, "primary_retention_promotion_decision": "NOT_PROMOTED"}), ""

    result = runner.execute_campaign_v1(ComparisonScheduler(), resume=True)
    expected_profiles = [*D12_GENERATION_PROFILES, D12_RERANK_PROFILE]
    assert [plan.profile_id for plan, _ in calls[:4]] == [profile.profile_id for profile in expected_profiles]
    assert all(plan.phase == runner.remote.SELECTION for plan, _ in calls[:4])
    assert [profile for profile, _ in staged] == (expected_profiles if retain else [*expected_profiles, D12_BASELINE_PROFILE])
    assert all(kwargs["extra_source_relatives"] == runner.EXTRA_SOURCES for _, kwargs in staged)
    assert all(kwargs["resume"] is True for _, kwargs in calls)
    assert all(kwargs["selection_sha256"] is None for _, kwargs in calls[:4])
    assert len(result["completed_stages"]) == (4 if retain else 5)
    assert all((results / profile.authority_filename).exists() for profile in expected_profiles)
    authority = runner._read(results / D12_RERANK_PROFILE.authority_filename)
    selection = runner._read(runner.compact._summary_path_v1(results / D12_RERANK_PROFILE.selection_output_filename))
    frozen = selection["selection_receipt"]["frozen_candidate"]
    assert frozen in authority["selection_contract"]["candidate_manifests"]
    assert runner._read(results / runner.CAMPAIGN_RECEIPT_FILENAME) == result
    if retain:
        assert len(calls) == 4
        assert result["status"] == "D12_RERANK_RETAINED_BASELINE_HELDOUT_NOT_STARTED"
        assert not runner.compact._summary_path_v1(results / D12_RERANK_PROFILE.heldout_output_filename).exists()
    else:
        assert len(calls) == 6
        assert calls[-2][0].phase == runner.remote.HELDOUT
        assert calls[-2][1]["authority"] == authority
        assert calls[-1][0].profile_id == D12_BASELINE_PROFILE.profile_id
        assert calls[-1][0].phase == runner.remote.SELECTION
        assert calls[-1][0].seed_pairs == calls[-2][0].seed_pairs
        assert calls[-1][0].lane_count == 4
        assert result["status"] == "D12_FROZEN_HELDOUT_AND_SOURCE_COMPARISONS_COMPLETE"
        assert result["heldout_receipt"]["heldout_can_reselect"] is False
        assert result["source_baselines_can_change_nominee"] is False
        assert result["source_comparison"]["frozen_candidate_id"] == frozen["candidate_id"]
        assert result["source_comparison"]["primary_retention_promotion_decision"] == result["heldout_receipt"]["promotion_decision"]


def _source_comparison_receipts():
    pairs = D12_RERANK_PROFILE.heldout.seed_pairs(D12_RERANK_PROFILE.partner_seed_offset)

    def score(candidate_id, damage, role="SEARCHED"):
        return {"candidate_id": candidate_id, "role": role,
                "all_seed_endpoints_technically_valid": True,
                "technical_invalid_seed_count": 0,
                "successor_clear_count": 512, "successor_completion_rate": 1.0,
                "mean_successor_residual_required_health_fraction": 0.0,
                "mean_successor_focal_effective_damage": float(damage),
                "paired_seed_endpoints": [{"simulator_seed": sim, "teammate_seed": teammate,
                    "technical_valid": True, "successor_cleared": True,
                    "successor_residual_required_health_fraction": 0.0,
                    "successor_focal_effective_damage": float(damage)} for sim, teammate in pairs]}

    retention = score("retention", 3200, "RETENTION")
    heldout = {"frozen_candidate_score": score("frozen-nominee", 3600),
               "retention_score": retention, "promotion_decision": "PROMOTED"}
    sources = {"retention_score": deepcopy(retention), "candidate_summaries": [
        score("cat", 3500), score("contra", 3400), score("contra_new", 3700)]}
    return heldout, sources


def test_fixed_source_comparison_uses_same_512_pairs_without_reselection(monkeypatch):
    from o2o_dps import offline_route_mean_selection_v1 as mean

    original = mean._bootstrap_mean_support
    monkeypatch.setattr(mean, "_bootstrap_mean_support", lambda comparison, protocol:
        original(comparison, {**protocol, "bootstrap_draw_count": 32}))
    heldout, sources = _source_comparison_receipts()
    before = deepcopy((heldout, sources))
    result = runner.compare_frozen_sources_v1(heldout, sources)
    assert (heldout, sources) == before
    assert result["frozen_candidate_id"] == "frozen-nominee"
    assert result["nominee_reselection_allowed"] is False
    assert result["primary_retention_promotion_decision"] == "PROMOTED"
    assert result["paired_seed_count"] == 512
    assert [row["baseline_id"] for row in result["comparisons"]] == ["cat", "contra", "contra_new"]
    assert [row["paired_mean_damage_support"]["mean_damage_delta"] for row in result["comparisons"]] == [100, 200, -100]
    assert [row["paired_mean_damage_support"]["gate_passed"] for row in result["comparisons"]] == [True, True, False]


def test_fixed_source_comparison_rejects_changed_control_or_confirmation_pairs():
    heldout, sources = _source_comparison_receipts()
    sources["retention_score"]["paired_seed_endpoints"][0]["successor_focal_effective_damage"] += 1
    with pytest.raises(ValueError, match="exact retention endpoints"):
        runner.compare_frozen_sources_v1(heldout, sources)
    heldout, sources = _source_comparison_receipts()
    sources["candidate_summaries"][0]["paired_seed_endpoints"][0]["simulator_seed"] += 1
    with pytest.raises(ValueError, match="confirmation pairs differ"):
        runner.compare_frozen_sources_v1(heldout, sources)
    heldout, sources = _source_comparison_receipts()
    heldout["retention_score"]["paired_seed_endpoints"].pop()
    sources["retention_score"] = deepcopy(heldout["retention_score"])
    with pytest.raises(ValueError, match="all 512"):
        runner.compare_frozen_sources_v1(heldout, sources)


def test_invalid_fixed_source_remains_invalid_without_mean_or_endpoint_imputation(monkeypatch):
    from o2o_dps import offline_route_mean_selection_v1 as mean

    heldout, sources = _source_comparison_receipts()
    source = sources["candidate_summaries"][0]
    source.update(all_seed_endpoints_technically_valid=False, successor_clear_count=None,
                  technical_invalid_seed_count=1,
                  successor_completion_rate=None, mean_successor_residual_required_health_fraction=None,
                  mean_successor_focal_effective_damage=None)
    source["paired_seed_endpoints"][0]["technical_valid"] = False
    before = deepcopy(source)
    monkeypatch.setattr(mean, "_bootstrap_mean_support", lambda comparison, protocol: {"gate_passed": True})
    result = runner.compare_frozen_sources_v1(heldout, sources)
    assert source == before
    invalid = result["comparisons"][0]
    assert invalid["baseline_id"] == "cat"
    assert invalid["baseline_mean_effective_damage"] is None
    assert invalid["paired_mean_damage_support"] is None
    assert invalid["comparison"]["feasible_vs_retention"] is False


def test_prepare_only_never_stages_or_executes_remote_and_changed_authority_is_rejected(tmp_path, monkeypatch):
    results = _install_inputs(tmp_path, monkeypatch)

    def never(*args, **kwargs):
        raise AssertionError("prepare-only must not stage or run remote jobs")

    monkeypatch.setattr(runner.compact, "_stage_inputs_parallel_v1", never)
    monkeypatch.setattr(runner.compact, "_execute_remote_phase_v1", never)
    first = runner.execute_campaign_v1(None, prepare_only=True)
    assert first["status"] == "D12_FIRST_GENERATION_AUTHORITY_FROZEN"
    assert runner.execute_campaign_v1(None, resume=True, prepare_only=True) == first
    assert not (results / D12_GENERATION_PROFILES[1].authority_filename).exists()
    pool = runner._read(results / runner.SOURCE_POOL_FILENAME)
    pool["coverage"]["observed_actor_count"] += 1
    runner._write(results / runner.SOURCE_POOL_FILENAME, pool)
    with pytest.raises(ValueError, match="existing frozen authority differs"):
        runner.execute_campaign_v1(None, prepare_only=True)


def test_global_rerank_does_not_invent_eight_finalists_if_training_lacks_them():
    d11, _ = _inputs()
    manifests = d11["selection_contract"]["candidate_manifests"]
    summary = {"selection_receipt": {"candidate_summaries": [
        {"candidate_id": row["candidate_id"], "all_seed_endpoints_technically_valid": True,
         "mean_successor_focal_effective_damage": 4000,
         "comparison_vs_retention": {"feasible_vs_retention": True}} for row in manifests]}}
    with pytest.raises(ValueError, match="eight valid"):
        runner.rerank_panel_v1([summary], manifests)


def test_d12_small_lane_stages_fill_node_budget_without_changing_old_campaign_limits():
    plan = runner.campaign_plan_v1()
    training = plan["training_generations"][0]["phase_plans"]["selection"]
    rerank = plan["rerank_and_confirmation"]["phase_plans"]["selection"]
    heldout = plan["rerank_and_confirmation"]["phase_plans"]["heldout"]
    assert training["maximum_concurrent_seed_processes_per_node"] == 1
    assert training["maximum_concurrent_candidate_processes_per_node"] == 64
    assert rerank["maximum_concurrent_seed_processes_per_node"] == 7
    assert rerank["maximum_concurrent_candidate_processes_per_node"] == 63
    assert heldout["maximum_concurrent_seed_processes_per_node"] == 32
    assert heldout["maximum_concurrent_candidate_processes_per_node"] == 64
    baseline = runner.remote.plan_receipt_v1((runner.remote.SELECTION,), profile=D12_BASELINE_PROFILE)
    assert baseline["phase_plans"]["selection"]["maximum_concurrent_candidate_processes_per_node"] == 64
    assert baseline["phase_plans"]["selection"]["maximum_concurrent_seed_processes_per_node"] == 16
    old = runner.remote.plan_receipt_v1((runner.remote.SELECTION, runner.remote.HELDOUT), profile=D11_PROFILE)
    assert old["phase_plans"]["selection"]["maximum_concurrent_seed_processes_per_node"] == 1
    assert old["phase_plans"]["heldout"]["maximum_concurrent_seed_processes_per_node"] == 8


@pytest.mark.parametrize("profile,phase,limit", (
    (D12_RERANK_PROFILE, "selection", 7),
    (D12_RERANK_PROFILE, "heldout", 32),
    (D12_BASELINE_PROFILE, "selection", 16),
))
def test_d12_node_batches_have_repeated_bounded_waits_and_empty_resume_pid_lists(profile, phase, limit):
    remote = runner.remote
    plan = remote.campaign_plans_v1(profile)[phase]
    specs = tuple(spec for spec in remote.build_seed_shard_specs_v1(plan) if spec.node == remote.NODES[0])
    command = remote.build_node_batch_command_v1(plan, specs,
        authority_sha256="a" * 64, selection_receipt_sha256="b" * 64 if phase == "heldout" else None)
    barrier = "for pid in $pids; do wait $pid || status=1; done"
    assert command.count(barrier) == len(specs) // limit + 1
    assert command.count("pids=''") == len(specs) // limit + 1
    chunks = command.split(barrier)
    launches = [chunk.count(' & pids="$pids $!"') for chunk in chunks]
    assert sum(launches) == len(specs)
    assert max(launches) <= limit
    # Existing nonempty results skip their launches. Empty pids are safe at
    # every barrier, including the final barrier when every shard was resumed.
    # Retried batches recheck under the per-seed lock after the fast resume check.
    assert command.count("if test ! -s ") == 2 * len(specs)
    assert command.count("flock -x ") == len(specs)
    assert command.index("pids=''") < command.index(' & pids="$pids $!"')
    assert all("pids=''" in chunk for chunk in chunks[:-1])


def test_d12_resume_with_no_existing_nonempty_outputs_does_not_drop_pending_shards():
    remote = runner.remote
    plan = remote.campaign_plans_v1(D12_RERANK_PROFILE)[remote.HELDOUT]
    specs = remote.build_seed_shard_specs_v1(plan)
    expected = {spec.job_id: {"campaign_profile_id": plan.profile_id, "simulator_seed": spec.simulator_seed}
                for spec in specs}
    calls = []

    class EmptyScheduler:
        def run_on(self, node, command, **kwargs):
            calls.append((node, command, kwargs))
            return 0, "", ""

    before = deepcopy(expected)
    remote._resume_preflight_v1(EmptyScheduler(), plan, specs, expected)
    assert expected == before
    assert len(calls) == 1
    assert all(remote._seed_result_path(plan, spec) in calls[0][1] for spec in specs)


@pytest.mark.parametrize("prepare_only", (False, True))
def test_main_records_failed_campaign_without_hiding_error(tmp_path, monkeypatch, prepare_only):
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(runner.sys, "argv", ["d12", "--prepare-only"] if prepare_only else ["d12", "--resume"])
    monkeypatch.setitem(runner.sys.modules, "scheduler", object())
    progress_path = tmp_path / runner.remote.RESULTS_RELATIVE / runner.CAMPAIGN_RECEIPT_FILENAME
    progress = {"status": "D12_TRAINING_STARTED", "completed_stages": [],
                "active_profile_id": D12_GENERATION_PROFILES[0].profile_id, "active_phase": "selection"}
    runner._write(progress_path, progress)

    def fail(*args, **kwargs):
        raise RuntimeError("shard compute failed")

    monkeypatch.setattr(runner, "execute_campaign_v1", fail)
    with pytest.raises(RuntimeError, match="shard compute failed"):
        runner.main()
    saved = runner._read(progress_path)
    if prepare_only:
        assert saved == progress
    else:
        assert saved == {**progress, "status": "D12_CAMPAIGN_FAILED", "error": "shard compute failed"}


def test_status_includes_failed_coordinator_progress(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    progress = {"status": "D12_CAMPAIGN_FAILED", "completed_stages": [{"profile_id": "g1"}],
                "active_profile_id": "g2", "active_phase": "selection", "error": "worker failed"}
    runner._write(tmp_path / runner.remote.RESULTS_RELATIVE / runner.CAMPAIGN_RECEIPT_FILENAME, progress)

    class Scheduler:
        def run_on(self, node, command, **kwargs):
            return 0, json.dumps({"stages": []} if "status_on_node_v1" in command
                                 else {"loadavg": [0, 0, 0], "native_bridge_processes": 0}), ""

    result = runner.campaign_status_v1(Scheduler())
    assert result["coordinator_progress"] == {
        key: value for key, value in progress.items() if key != "completed_stages"
    } | {"completed_stage_count": 1}
