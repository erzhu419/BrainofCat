from copy import deepcopy

import pytest

from o2o_dps.offline_route_campaign_profile_v1 import (
    D6_PROFILE, D13_PROFILE, D13_RERANK_PROFILE,
    D14_GENERATION_PROFILES, D14_RERANK_PROFILE, D14_BASELINE_PROFILE,
)
from o2o_dps.offline_route_mean_selection_v1 import MEAN_SELECTION_PROTOCOL_V1
from scripts import development_offline_route_d14_remote_v1 as runner
from test_offline_route_d13_search_v1 import _inputs, _ranked_summary
from test_offline_route_d7_campaign_authority_v1 import _base_authority


def _install(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    results = tmp_path / runner.remote.RESULTS_RELATIVE
    baselines, pool, nominee, retention = _inputs()
    old_panel = runner.d13.build_d13_source_block_panel_v1(baselines, pool, nominee, retention)
    values = {
        D6_PROFILE.authority_filename: _base_authority(),
        runner.d12.SOURCE_POOL_FILENAME: pool,
        runner.items.PANEL_FILENAME: baselines,
        runner.d13.PANEL_FILENAME: old_panel,
        runner.compact._summary_path_v1(results / D13_PROFILE.selection_output_filename).name:
            _ranked_summary(old_panel),
        # These exposed results must never influence D14 parent selection.
        D13_RERANK_PROFILE.heldout_output_filename: {"untouched": "heldout"},
        runner.compact._summary_path_v1(results / D13_RERANK_PROFILE.selection_output_filename).name:
            {"untouched": "rerank"},
    }
    for name, value in values.items():
        runner.d12._write(results / name, value)
    return results, {name: (results / name).read_bytes() for name in values}


def _smoke():
    return {"status": "D14_SPENT_SEED_NATIVE_CHECKPOINT_SMOKE_PASS",
        "technical_valid_lane_count": 5, "technical_invalid_lane_count": 0,
        "cat_empty_native_endpoints_equal": True, "cat_empty_accepted_execution_sequence_equal": True,
        "midwave_activation_verified": True,
        "multiple_blocks_verified": True, "independent_log_program_verified": True}


def _preflight(digest):
    profile = D14_GENERATION_PROFILES[0]
    spec = runner.remote.build_seed_shard_specs_v1(runner.remote.campaign_plans_v1(profile)["selection"])[0]
    return {"status": "D14_FIRST_TRAINING_SHARD_PREFLIGHT_PASS",
        "campaign_profile_id": profile.profile_id, "campaign_authority_sha256": digest,
        "executed_seed_pair": {"simulator_seed": spec.simulator_seed, "teammate_seed": spec.teammate_seed},
        "lane_count": 131, "technical_valid_lane_count": 131,
        "technical_invalid_lane_count": 0, "captured_phenotype_count": 131,
        "training_shard_reused": True, "endpoint_details_returned_to_coordinator": False}


def _patch_prepare(monkeypatch):
    staged, invoked = [], []
    monkeypatch.setattr(runner.items, "stage_sources_v1",
        lambda scheduler, profile, **kwargs: staged.append(profile))
    monkeypatch.setattr(runner.items, "_invoke", lambda scheduler, module, function:
        invoked.append(function) or _smoke())

    def preflight(scheduler):
        p = runner.ROOT / runner.remote.RESULTS_RELATIVE / D14_GENERATION_PROFILES[0].authority_filename
        return _preflight(runner.remote._sha256_file_v1(p))
    monkeypatch.setattr(runner, "preflight_v1", preflight)
    return staged, invoked


def test_profiles_fresh_cohorts_mean_protocol_and_bounded_native_concurrency():
    plans = [runner.remote.campaign_plans_v1(p) for p in D14_GENERATION_PROFILES]
    train = plans[0]["selection"]
    rerank = runner.remote.campaign_plans_v1(D14_RERANK_PROFILE)["selection"]
    heldout = runner.remote.campaign_plans_v1(D14_RERANK_PROFILE)["heldout"]
    assert len(plans) == 3
    assert all(p["selection"].first_seed == train.first_seed for p in plans)
    assert (train.seed_count, train.lane_count) == (64, 131)
    assert (rerank.seed_count, rerank.lane_count) == (256, 11)
    assert (heldout.seed_count, heldout.lane_count) == (512, 2)
    cohorts = [set(range(p.first_seed, p.first_seed + p.seed_count)) for p in (train, rerank, heldout)]
    for left in range(3):
        for right in range(left + 1, 3):
            assert cohorts[left].isdisjoint(cohorts[right])
    exposed = set(range(2026114001, 2026114513))
    assert all(cohort.isdisjoint(exposed) for cohort in cohorts)
    assert runner.remote._concurrent_seed_limit_v1(train) == 1
    assert runner.remote._concurrent_seed_limit_v1(rerank) == 5
    assert runner.remote._concurrent_seed_limit_v1(heldout) == 32
    fixed = runner.remote.campaign_plans_v1(D14_BASELINE_PROFILE)["selection"]
    assert runner.remote._concurrent_seed_limit_v1(fixed) == 21


def test_freeze_uses_only_training_preserves_old_artifacts_and_registers_mean_protocol(tmp_path, monkeypatch):
    results, originals = _install(tmp_path, monkeypatch)
    reads = []
    read = runner.d12._read
    monkeypatch.setattr(runner.d12, "_read", lambda path: reads.append(path.name) or read(path))
    panel, authority = runner.freeze_initial_panel_v1()
    assert len(panel["manifests"]) == 131
    assert authority["mean_evaluation_protocol"] == MEAN_SELECTION_PROTOCOL_V1
    assert runner.remote.validate_campaign_authority_v1(authority, profile=D14_GENERATION_PROFILES[0])
    assert not any("heldout" in name or "rerank-selection" in name for name in reads)
    assert all((results / name).read_bytes() == old for name, old in originals.items())
    assert runner.freeze_initial_panel_v1() == (panel, authority)


@pytest.mark.parametrize("field", ("midwave_activation_verified", "multiple_blocks_verified",
    "independent_log_program_verified", "cat_empty_native_endpoints_equal",
    "cat_empty_accepted_execution_sequence_equal"))
def test_invalid_smoke_cannot_start_training(tmp_path, monkeypatch, field):
    results, _ = _install(tmp_path, monkeypatch)
    _patch_prepare(monkeypatch)
    proof = _smoke()
    proof[field] = False
    monkeypatch.setattr(runner.items, "_invoke", lambda *args: proof)
    monkeypatch.setattr(runner.compact, "_execute_remote_phase_v1",
        lambda *args, **kwargs: pytest.fail("bad native smoke launched training"))
    with pytest.raises(ValueError, match="native checkpoint"):
        runner.execute_v1(object())
    assert not (results / runner.SMOKE_FILENAME).exists()


@pytest.mark.parametrize("field,value", (("technical_valid_lane_count", 130),
    ("technical_invalid_lane_count", 1), ("captured_phenotype_count", 130),
    ("endpoint_details_returned_to_coordinator", True), ("campaign_authority_sha256", "wrong")))
def test_first_shard_requires_valid_full_panel_and_exact_authority(field, value):
    proof = _preflight("authority")
    proof[field] = value
    with pytest.raises(ValueError, match="131 valid captured"):
        runner.validate_first_shard_v1(proof, "authority")


def test_prepare_reuses_compact_native_proofs(tmp_path, monkeypatch):
    results, _ = _install(tmp_path, monkeypatch)
    _staged, invoked = _patch_prepare(monkeypatch)
    first = runner.prepare_v1(object())
    assert first["preflight"]["training_shard_reused"] is True
    monkeypatch.setattr(runner, "preflight_v1", lambda *args: pytest.fail("repeated native computation"))
    second = runner.prepare_v1(object())
    assert first == second
    assert len(invoked) == 1


def _selection(profile, authority, *, retain=False):
    panel = {"manifests": authority["selection_contract"]["candidate_manifests"]}
    summary = _ranked_summary(panel)
    receipt = summary["selection_receipt"]
    summaries = receipt["candidate_summaries"]
    for index, score in enumerate(summaries):
        score["all_seed_endpoints_technically_valid"] = True
        score["mean_successor_focal_effective_damage"] = 3000 if index == 0 else 4000 - index
    winner = 0 if retain else 6
    receipt.update(frozen_candidate=deepcopy(panel["manifests"][winner]),
        selection_score=summaries[winner], retention_score=summaries[0],
        mean_nomination_eligible_candidate_ids=[] if retain else [summaries[winner]["candidate_id"]],
        nomination_decision="RETENTION_FROZEN" if retain else "SEARCHED_CANDIDATE_FROZEN_FOR_HELDOUT")
    summary["runtime_equivalence_groups"]["runtime_equivalence_group_count"] = len(summary["runtime_equivalence_groups"]["groups"])
    summary.update(runtime_summary={"seed_shard_count": profile.selection.seed_count,
        "technical_valid_lane_count": profile.selection.seed_count * profile.selection.lane_count,
        "technical_invalid_lane_count": 0}, coordinator_phase_wall_seconds=1,
        full_output_remote_path="/server/full-output.json", full_output_sha256=profile.profile_id)
    summary.update(schema=profile.selection_output_schema, status=profile.selection_status,
        implementation_revision=profile.implementation_revision, campaign_id=profile.campaign_id,
        campaign_profile_id=profile.profile_id)
    return summary


def test_three_generations_then_rerank_retained_cat_does_not_run_confirmation(tmp_path, monkeypatch):
    results, _ = _install(tmp_path, monkeypatch)
    _patch_prepare(monkeypatch)
    executed = []

    def execute(scheduler, plan, **kwargs):
        profile = runner.remote._profile_for_plan_v1(plan)
        executed.append((profile, plan.phase))
        assert plan.phase == "selection"
        return _selection(profile, kwargs["authority"], retain=profile == D14_RERANK_PROFILE)
    monkeypatch.setattr(runner.compact, "_execute_remote_phase_v1", execute)
    progress = runner.execute_v1(object())
    assert progress["status"] == "D14_COMPLETE_FULL_CAT_RETAINED_NO_IMPROVEMENT"
    assert [p for p, _phase in executed] == [*D14_GENERATION_PROFILES, D14_RERANK_PROFILE]
    assert not (results / D14_BASELINE_PROFILE.authority_filename).exists()
    assert progress["earlier_confirmation_pairs_used_for_tuning"] is False


def test_frozen_nominee_confirmation_then_fixed_sources_cannot_reselect(tmp_path, monkeypatch):
    results, _ = _install(tmp_path, monkeypatch)
    _patch_prepare(monkeypatch)
    executed, selected_ids = [], []

    def execute(scheduler, plan, **kwargs):
        profile = runner.remote._profile_for_plan_v1(plan)
        executed.append((profile, plan.phase))
        if plan.phase == "heldout":
            assert kwargs["selection_sha256"] == D14_RERANK_PROFILE.profile_id
            return {"heldout_receipt": {"promotion_decision": "NOT_PROMOTED"},
                "runtime_summary": {"seed_shard_count": 512,
                    "technical_valid_lane_count": 1024, "technical_invalid_lane_count": 0},
                "coordinator_phase_wall_seconds": 1}
        if profile == D14_BASELINE_PROFILE:
            assert tuple(row["candidate_id"] for row in kwargs["authority"]["selection_contract"]["candidate_manifests"]) == runner.FULL_SOURCE_IDS
            return {"runtime_summary": {"seed_shard_count": 512,
                "technical_valid_lane_count": 1536, "technical_invalid_lane_count": 0},
                "coordinator_phase_wall_seconds": 1}
        summary = _selection(profile, kwargs["authority"])
        if profile == D14_RERANK_PROFILE:
            selected_ids.append(summary["selection_receipt"]["frozen_candidate"]["candidate_id"])
        return summary

    invoke = runner.items._invoke
    monkeypatch.setattr(runner.items, "_invoke", lambda scheduler, module, function:
        {"primary_cat_promotion_decision": "NOT_PROMOTED", "nominee_reselection_allowed": False}
        if function == "reduce_comparison_on_node_v1" else invoke(scheduler, module, function))
    monkeypatch.setattr(runner.compact, "_execute_remote_phase_v1", execute)
    progress = runner.execute_v1(object())
    assert progress["status"] == "D14_FROZEN_CONFIRMATION_AND_SOURCE_COMPARISONS_COMPLETE"
    assert progress["frozen_candidate_id"] == selected_ids[0]
    assert executed[-2:] == [(D14_RERANK_PROFILE, "heldout"), (D14_BASELINE_PROFILE, "selection")]
    assert progress["source_comparison"]["nominee_reselection_allowed"] is False
    assert (results / runner.COMPARISON_FILENAME).exists()
